"""Telegram handlers for the WellWish Health Assistant."""

import asyncio
import logging
import math
import os
import tempfile
import uuid

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import api_client, config, report_analyzer, session_store, stt, tts


logger = logging.getLogger("wellwish-telegram-bot")
DISCLAIMER = (
    "For informational support only. This is not a diagnosis and does not "
    "replace advice from a qualified healthcare professional."
)
TELEGRAM_TEXT_LIMIT = 4000
MAX_REPORT_BYTES = 15 * 1024 * 1024
VITAL_LIMITS = {
    "glucose": (0, 1000),
    "bp_sys": (0, 300),
    "bp_dia": (0, 200),
    "cholesterol": (0, 1000),
    "bmi": (0, 100),
    "insulin": (0, 10000),
    "heart_rate": (0, 300),
    "spo2": (0, 100),
}
WHATIF_FLOAT_LIMITS = {
    "bmi": (0, 100),
    "glucose": (0, 1000),
    "bp_sys": (0, 300),
    "bp_dia": (0, 200),
    "cholesterol": (0, 1000),
    "heart_rate": (0, 300),
    "spo2": (0, 100),
}
WHATIF_INTEGER_LIMITS = {"age": (0, 120), "stress": (1, 10)}
WHATIF_OPTIONS = {
    "smoking": {"never", "occasional", "regular"},
    "alcohol": {"never", "occasional", "regular"},
    "exercise": {"sedentary", "moderate", "active"},
}
VITAL_USAGE = (
    "Usage: /vitals glucose=130 bp_sys=125 bp_dia=80 cholesterol=190 "
    "bmi=24 heart_rate=72 spo2=98 insulin=80\n"
    "You can provide one or more readings."
)
WHATIF_USAGE = (
    "Usage: /whatif <parameter>=<value> [...]\n"
    "Examples: /whatif glucose=130 exercise=active\n"
    "Supported: age, gender, bmi, glucose, bp_sys, bp_dia, cholesterol, "
    "smoking, alcohol, exercise, stress, family_history, heart_rate, spo2."
)


def _client(context: ContextTypes.DEFAULT_TYPE) -> api_client.ApiClient:
    return context.application.bot_data["api_client"]


async def _reply(update: Update, text: str) -> None:
    message = update.effective_message
    if message is not None:
        for offset in range(0, len(text), TELEGRAM_TEXT_LIMIT):
            await message.reply_text(text[offset:offset + TELEGRAM_TEXT_LIMIT])


async def _api_error_reply(update: Update, error: api_client.ApiError) -> None:
    logger.warning("HealthSync API request failed: %s", error)
    await _reply(
        update,
        "I couldn't complete that request with HealthSync right now. "
        "Please try again in a moment.",
    )


def _parse_assignments(args: list[str], allowed: set[str], limits: dict, integer_limits: dict = None) -> dict:
    if not args:
        raise ValueError("Provide at least one key=value pair.")
    parsed = {}
    integer_limits = integer_limits or {}
    for argument in args:
        if "=" not in argument:
            raise ValueError(f"Expected key=value, got {argument!r}.")
        key, raw_value = argument.split("=", 1)
        key = key.strip().lower()
        raw_value = raw_value.strip()
        if key not in allowed:
            raise ValueError(f"Unsupported field: {key or '(empty)'}.")
        if not raw_value:
            raise ValueError(f"Missing value for {key}.")
        if key in parsed:
            raise ValueError(f"Field {key} was provided more than once.")

        if key in integer_limits:
            try:
                value = int(raw_value)
            except ValueError as error:
                raise ValueError(f"{key} must be a whole number.") from error
            minimum, maximum = integer_limits[key]
        elif key in limits:
            try:
                value = float(raw_value)
            except ValueError as error:
                raise ValueError(f"{key} must be a number.") from error
            if not math.isfinite(value):
                raise ValueError(f"{key} must be a finite number.")
            minimum, maximum = limits[key]
        elif key == "family_history":
            normalized = raw_value.lower()
            if normalized not in {"true", "false"}:
                raise ValueError("family_history must be true or false.")
            value = normalized == "true"
            minimum = maximum = None
        elif key in WHATIF_OPTIONS:
            value = raw_value.lower()
            if value not in WHATIF_OPTIONS[key]:
                options = ", ".join(sorted(WHATIF_OPTIONS[key]))
                raise ValueError(f"{key} must be one of: {options}.")
            minimum = maximum = None
        elif key == "gender":
            value = raw_value
            if len(value) > 40:
                raise ValueError("gender must be 40 characters or fewer.")
            minimum = maximum = None
        else:
            raise ValueError(f"Unsupported field: {key}.")

        if minimum is not None and not minimum <= value <= maximum:
            raise ValueError(f"{key} must be between {minimum} and {maximum}.")
        parsed[key] = value
    return parsed


def _current_state_summary(state: dict) -> str:
    current = state["current"]
    fields = ("age", "bmi", "glucose", "bp_sys", "bp_dia", "cholesterol", "heart_rate", "spo2")
    return "\n".join(f"{field}: {current[field]}" for field in fields)


def _format_timestamp(value) -> str:
    return str(value).replace("T", " ")[:16] if value else "time unavailable"


async def _require_patient(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat is None:
        await _reply(update, "I couldn't identify this chat. Please try again in a private chat.")
        return None

    try:
        patient_id = await session_store.get_linked_patient_id(str(chat.id), _client(context))
    except (api_client.ApiError, session_store.SessionStoreError) as error:
        logger.warning("Could not retrieve Telegram patient link: %s", error)
        await _reply(update, "I couldn't load your patient link right now. Please try again.")
        return None

    if patient_id is None:
        await _reply(
            update,
            "This chat isn't linked to a patient yet. Use /link <patient_id> or /select <patient_id> "
            "with the patient ID provided by your care team.",
        )
        return None
    return patient_id


async def _send_generic_voice_notice(update: Update) -> None:
    """Speak only a generic notification; never send patient health text to gTTS."""
    audio_path = await asyncio.to_thread(tts.synthesize_reply)
    if audio_path is None:
        await _reply(update, "Voice playback is unavailable right now; the written response is above.")
        return

    try:
        with open(audio_path, "rb") as audio_file:
            await update.effective_message.reply_audio(
                audio=audio_file,
                filename="wellwish-notification.mp3",
                title="WellWish notification",
            )
    finally:
        try:
            os.remove(audio_path)
        except FileNotFoundError:
            pass


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply(
        update,
        "Hello, I'm WellWish Health Assistant.\n\n"
        "Link this chat with /link <patient_id>, then use:\n"
        "/select <patient_id> — switch this chat to another patient\n"
        "/summary — plain-language health summary\n"
        "/risk — current diabetes, heart disease, and stroke scores\n"
        "/explain [diabetes|heart_disease|stroke] — risk drivers\n"
        "/vitals [key=value ...] — view or save patient readings\n"
        "/whatif key=value [...] — simulate changes without saving them\n"
        "/history — recent twin snapshots and simulations\n"
        "/forecast — 30-day, 6-month, and 1-year projections\n"
        "/digitaltwin — Twin Health Index and latest readings\n\n"
        "You can also send a symptom as text, a voice note, a report photo, "
        "or a PDF lab report.",
    )


async def cmd_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) != 1:
        await _reply(update, "Usage: /link <patient_id> or /select <patient_id>")
        return

    try:
        patient_id = int(context.args[0])
        if patient_id <= 0:
            raise ValueError
    except ValueError:
        await _reply(update, "Patient ID must be a positive number. Usage: /link <patient_id>")
        return

    if update.effective_chat is None:
        await _reply(update, "I couldn't identify this chat. Please try again in a private chat.")
        return

    client = _client(context)
    try:
        patient = await client.get_patient(patient_id)
        await session_store.link_chat(str(update.effective_chat.id), patient_id, client)
    except api_client.ApiNotFoundError:
        await _reply(update, f"I couldn't find patient ID {patient_id}. Please check the ID with your care team.")
        return
    except (api_client.ApiError, session_store.SessionStoreError) as error:
        await _api_error_reply(update, error if isinstance(error, api_client.ApiError) else api_client.ApiError(str(error)))
        return

    await _reply(update, f"This chat is now linked to {patient['name']}'s HealthSync profile.")


async def cmd_summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    try:
        summary = await _client(context).get_summary(patient_id)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return

    await _reply(update, f"{summary}\n\n{DISCLAIMER}")
    await _send_generic_voice_notice(update)


async def cmd_risk(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    try:
        risk = await _client(context).get_risk(patient_id)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return

    await _reply(update, report_analyzer.format_risk_summary(risk))


async def cmd_explain(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    target = context.args[0].lower() if context.args else "heart_disease"
    if target not in {"diabetes", "heart_disease", "stroke"} or len(context.args) > 1:
        await _reply(update, "Usage: /explain [diabetes|heart_disease|stroke]")
        return
    try:
        explanation = await _client(context).get_explanation(patient_id, target)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return

    lines = [f"Top {target.replace('_', ' ')} risk drivers"]
    for factor in explanation.get("top_factors", [])[:5]:
        feature = factor.get("feature", factor.get("feature_key", "Feature"))
        impact = float(factor.get("impact", 0.0)) * 100
        direction = factor.get("direction", "neutral").replace("_", " ")
        lines.append(f"• {feature}: {impact:+.1f} percentage points ({direction})")
    if len(lines) == 1:
        lines.append("No feature contributions are available.")
    lines.extend(["", DISCLAIMER])
    await _reply(update, "\n".join(lines))


async def cmd_vitals(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    if not context.args:
        try:
            state = await _client(context).get_twin_state(patient_id)
        except api_client.ApiError as error:
            await _api_error_reply(update, error)
            return
        await _reply(
            update,
            "Current saved twin readings\n"
            f"{_current_state_summary(state)}\n\n{VITAL_USAGE}",
        )
        return

    try:
        values = _parse_assignments(context.args, set(VITAL_LIMITS), VITAL_LIMITS)
    except ValueError as error:
        await _reply(update, f"{error}\n{VITAL_USAGE}")
        return

    client = _client(context)
    saved_parts = []
    try:
        previous_risk = await client.get_risk(patient_id)
        twin = await client.get_digital_twin(patient_id)
        record_values = dict(twin["latest_record"])
        wearable_history = await client.get_wearable_history(patient_id)
        wearable_defaults = {
            "heart_rate": 72.0,
            "spo2": 98.0,
            "steps": 4000,
            "sleep_hours": 7.0,
            "calories": 1800.0,
        }
        latest_wearable = wearable_history[-1] if wearable_history else {}
        wearable_values = {
            field: latest_wearable.get(field, default)
            for field, default in wearable_defaults.items()
        }

        record_fields = {
            "glucose": "glucose",
            "bp_sys": "blood_pressure_sys",
            "bp_dia": "blood_pressure_dia",
            "cholesterol": "cholesterol",
            "bmi": "bmi",
            "insulin": "insulin",
        }
        state_updates = {}
        for field, value in values.items():
            if field in record_fields:
                record_values[record_fields[field]] = value
            if field in {"heart_rate", "spo2"}:
                wearable_values[field] = value
            if field != "insulin":
                state_updates[field] = value

        if any(field in values for field in record_fields):
            await client.add_health_record(patient_id, record_values)
            saved_parts.append("clinical record")
        if "heart_rate" in values or "spo2" in values:
            await client.add_wearable(patient_id, wearable_values)
            saved_parts.append("wearable readings")
        if state_updates:
            await client.update_twin_state(patient_id, state_updates)
            saved_parts.append("twin snapshot")
    except api_client.ApiError as error:
        logger.warning("Could not save all requested patient readings: %s", error)
        if saved_parts:
            await _reply(
                update,
                "Some readings were saved to the "
                + ", ".join(saved_parts)
                + ", but the remaining update did not complete. Please check /vitals and /risk before retrying.",
            )
        else:
            await _api_error_reply(update, error)
        return

    try:
        updated_risk = await client.get_risk(patient_id)
    except api_client.ApiError as error:
        logger.warning("Readings were saved but updated risk could not be calculated: %s", error)
        await _reply(
            update,
            "Readings were saved, but I couldn't calculate updated risk scores. Please try /risk again later.",
        )
        return

    targets = " and ".join(saved_parts) if saved_parts else "patient record"
    await _reply(
        update,
        f"Saved readings to the {targets}.\n\n"
        + report_analyzer.format_risk_summary(updated_risk, previous=previous_risk),
    )


async def cmd_whatif(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    allowed = (
        set(WHATIF_FLOAT_LIMITS)
        | set(WHATIF_INTEGER_LIMITS)
        | set(WHATIF_OPTIONS)
        | {"gender", "family_history"}
    )
    try:
        overrides = _parse_assignments(
            context.args,
            allowed,
            WHATIF_FLOAT_LIMITS,
            WHATIF_INTEGER_LIMITS,
        )
    except ValueError as error:
        await _reply(update, f"{error}\n{WHATIF_USAGE}")
        return
    try:
        result = await _client(context).simulate_twin(patient_id, overrides)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return
    await _reply(update, report_analyzer.format_simulation_result(result))


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    client = _client(context)
    try:
        states, simulations = await asyncio.gather(
            client.get_twin_state_history(patient_id),
            client.get_twin_simulation_history(patient_id),
        )
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return

    lines = ["Recent patient twin history"]
    if states:
        lines.append("Saved state snapshots:")
        for state in states:
            current = state["current"]
            lines.append(
                f"• {_format_timestamp(state.get('created_at'))}: glucose {current['glucose']:g}, "
                f"BP {current['bp_sys']:g}/{current['bp_dia']:g}, BMI {current['bmi']:g}"
            )
    else:
        lines.append("No saved twin snapshots.")
    if simulations:
        lines.append("What-if simulations:")
        for simulation in simulations:
            after = simulation["after"]
            lines.append(
                f"• {_format_timestamp(simulation.get('created_at'))}: "
                f"diabetes {after['diabetes_risk'] * 100:.0f}%, "
                f"heart disease {after['heart_disease_risk'] * 100:.0f}%, "
                f"stroke {after['stroke_risk'] * 100:.0f}%"
            )
    else:
        lines.append("No what-if simulations yet.")
    await _reply(update, "\n".join(lines))


async def cmd_forecast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    try:
        points = await _client(context).get_forecast(patient_id)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return

    lines = ["Projected risk scores"]
    for point in points:
        lines.append(
            f"• {point['horizon']}: diabetes {point['diabetes_risk'] * 100:.0f}%, "
            f"heart disease {point['heart_disease_risk'] * 100:.0f}%, "
            f"stroke {point['stroke_risk'] * 100:.0f}%"
        )
    lines.extend(["", DISCLAIMER])
    await _reply(update, "\n".join(lines))


def _health_status(index: float) -> str:
    if index >= 80:
        return "Healthy range"
    if index >= 60:
        return "Needs attention"
    if index >= 40:
        return "Elevated"
    return "Clinical review"


async def cmd_digitaltwin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None:
        return
    try:
        twin = await _client(context).get_digital_twin(patient_id)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return

    record = twin["latest_record"]
    wearable = twin["latest_wearable"]
    await _reply(
        update,
        f"Twin Health Index: {twin['twin_health_index']:.1f}/100 "
        f"({_health_status(twin['twin_health_index'])})\n"
        f"Glucose: {record['glucose']} mg/dL\n"
        f"Blood pressure: {record['blood_pressure_sys']}/{record['blood_pressure_dia']} mmHg\n"
        f"Cholesterol: {record['cholesterol']} mg/dL · BMI: {record['bmi']}\n"
        f"Resting heart rate: {wearable['heart_rate']} bpm · SpO₂: {wearable['spo2']}%\n\n"
        f"{DISCLAIMER}",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None or update.effective_message is None:
        return
    content = (update.effective_message.text or "").strip()
    if not content:
        return
    try:
        await _client(context).add_note(patient_id, source="text", content=content)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return
    await _reply(update, "Thanks, I added your message to the patient notes.")


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None or update.effective_message is None or update.effective_message.voice is None:
        return

    os.makedirs(config.SCRATCH_DIR, exist_ok=True)
    local_path = os.path.join(config.SCRATCH_DIR, f"voice_{uuid.uuid4().hex}.ogg")
    try:
        telegram_file = await update.effective_message.voice.get_file()
        await telegram_file.download_to_drive(custom_path=local_path)
        transcript = await asyncio.to_thread(stt.transcribe, local_path)
    except (OSError, RuntimeError) as error:
        logger.warning("Voice note transcription failed: %s", error)
        await _reply(update, "I couldn't process that voice note. Please try again or send your symptoms as text.")
        return
    finally:
        try:
            os.remove(local_path)
        except FileNotFoundError:
            pass

    if transcript is None:
        await _reply(
            update,
            "Local voice transcription isn't available because faster-whisper is not installed. "
            "Please send your symptoms as text.",
        )
        return
    if not transcript:
        await _reply(update, "I couldn't make out that voice note. Please try again or send your symptoms as text.")
        return

    try:
        await _client(context).add_note(patient_id, source="voice", content=transcript)
    except api_client.ApiError as error:
        await _api_error_reply(update, error)
        return
    await _reply(update, f"Transcript saved as a patient note:\n{transcript}")
    await _send_generic_voice_notice(update)


async def _download_report(update: Update, telegram_file, suffix: str) -> str:
    if telegram_file.file_size is not None and telegram_file.file_size > MAX_REPORT_BYTES:
        raise ValueError("This file is larger than the 15 MB report limit.")
    os.makedirs(config.SCRATCH_DIR, exist_ok=True)
    local_path = os.path.join(config.SCRATCH_DIR, f"report_{uuid.uuid4().hex}{suffix}")
    await telegram_file.download_to_drive(custom_path=local_path)
    return local_path


async def _handle_report(update: Update, context: ContextTypes.DEFAULT_TYPE, telegram_file, source: str, suffix: str, analyzer) -> None:
    patient_id = await _require_patient(update, context)
    if patient_id is None or update.effective_message is None:
        return

    local_path = None
    saved_readings = False
    try:
        local_path = await _download_report(update, telegram_file, suffix)
        await _reply(update, "I’m reading the report locally. Please wait.")
        analysis = await asyncio.to_thread(analyzer, local_path)
        report_text = report_analyzer.format_report(analysis)
        values = analysis.get("values", {})

        client = _client(context)
        previous_risk = None
        if values:
            try:
                previous_risk = await client.get_risk(patient_id)
            except api_client.ApiError as error:
                logger.warning("Could not retrieve pre-report risk scores: %s", error)
            twin = await client.get_digital_twin(patient_id)
            existing = twin["latest_record"]
            record_values = {
                "glucose": existing["glucose"],
                "blood_pressure_sys": existing["blood_pressure_sys"],
                "blood_pressure_dia": existing["blood_pressure_dia"],
                "cholesterol": existing["cholesterol"],
                "bmi": existing["bmi"],
                "insulin": existing.get("insulin", 80.0),
            }
            record_values.update(report_analyzer.to_health_record_values(values))
            await client.add_health_record(patient_id, record_values)
            saved_readings = True
            twin_values = report_analyzer.to_twin_state_values(values)
            if twin_values:
                await client.update_twin_state(patient_id, twin_values)

        await client.add_note(patient_id, source=source, content=report_text)
        if values:
            try:
                updated_risk = await client.get_risk(patient_id)
            except api_client.ApiError as error:
                logger.warning("Report readings were saved but risk refresh failed: %s", error)
                report_text += (
                    "\n\nThe report readings were saved, but updated risk scores could not be calculated. "
                    "Try /risk again later."
                )
            else:
                report_text += "\n\n" + report_analyzer.format_risk_summary(
                    updated_risk,
                    previous=previous_risk,
                )
        await _reply(update, report_text)
    except ValueError as error:
        await _reply(update, str(error))
    except report_analyzer.ReportDependencyError as error:
        logger.warning("Report dependency unavailable: %s", error)
        await _reply(update, f"{error}\n\n{DISCLAIMER}")
    except (api_client.ApiError, session_store.SessionStoreError) as error:
        logger.warning("Could not save report data: %s", error)
        if saved_readings:
            await _reply(
                update,
                "I read the report and saved its readings to the patient record, but couldn't complete "
                "all twin/report updates. Please check /vitals and /risk before retrying.\n\n"
                f"{DISCLAIMER}",
            )
            return
        await _reply(
            update,
            "I read the report, but couldn't save it to the patient record. "
            "Please try again later or share it with your care team.\n\n"
            f"{DISCLAIMER}",
        )
    except Exception:
        logger.exception("Could not process uploaded medical report")
        await _reply(
            update,
            "I couldn't read this file. Please try a clearer image or PDF, "
            "or ask a healthcare professional to review it.\n\n"
            f"{DISCLAIMER}",
        )
    finally:
        if local_path:
            try:
                os.remove(local_path)
            except FileNotFoundError:
                pass


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.photo:
        return
    photo_file = await message.photo[-1].get_file()
    await _handle_report(update, context, photo_file, "report_image", ".jpg", report_analyzer.analyze_image_file)


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    document = message.document if message else None
    if document is None:
        return
    if document.mime_type != "application/pdf":
        await _reply(update, "I can read PDF lab reports and report photos. Please upload a PDF or send an image.")
        return
    pdf_file = await document.get_file()
    await _handle_report(update, context, pdf_file, "report_pdf", ".pdf", report_analyzer.analyze_pdf_file)


async def _post_init(application: Application) -> None:
    application.bot_data["api_client"] = api_client.ApiClient()


async def _post_shutdown(application: Application) -> None:
    client = application.bot_data.get("api_client")
    if client is not None:
        await client.close()


async def _error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.error:
        logger.error(
            "Unhandled Telegram handler error: %s",
            context.error,
            exc_info=(type(context.error), context.error, context.error.__traceback__),
        )
    else:
        logger.error("Unhandled Telegram handler error without exception details")
    if isinstance(update, Update):
        await _reply(
            update,
            "I couldn't process that message. Please try again, or contact your care team if the problem continues.",
        )


def build_app() -> Application:
    if not config.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in the environment before starting the bot.")

    application = (
        Application.builder()
        .token(config.TELEGRAM_BOT_TOKEN)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )
    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("link", cmd_link))
    application.add_handler(CommandHandler("select", cmd_link))
    application.add_handler(CommandHandler("summary", cmd_summary))
    application.add_handler(CommandHandler("risk", cmd_risk))
    application.add_handler(CommandHandler("explain", cmd_explain))
    application.add_handler(CommandHandler("vitals", cmd_vitals))
    application.add_handler(CommandHandler("whatif", cmd_whatif))
    application.add_handler(CommandHandler("history", cmd_history))
    application.add_handler(CommandHandler("forecast", cmd_forecast))
    application.add_handler(CommandHandler("digitaltwin", cmd_digitaltwin))
    application.add_handler(MessageHandler(filters.VOICE, handle_voice))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    application.add_error_handler(_error_handler)
    return application
