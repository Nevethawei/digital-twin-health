"""Extract lab measurements from local PDF and image files."""

import re
from typing import Optional

from . import config


DISCLAIMER = (
    "For informational support only. These observations are not a diagnosis "
    "and do not replace advice from a qualified healthcare professional."
)

FIELD_ALIASES = {
    "glucose": ("fasting blood glucose", "fasting glucose", "blood sugar", "glucose", "fbs"),
    "systolic_bp": ("systolic blood pressure", "systolic bp", "systolic", "bp sys"),
    "diastolic_bp": ("diastolic blood pressure", "diastolic bp", "diastolic", "bp dia"),
    "cholesterol": ("total cholesterol", "cholesterol"),
    "bmi": ("body mass index", "bmi"),
    "insulin": ("insulin",),
}

RECORD_FIELD_NAMES = {
    "systolic_bp": "blood_pressure_sys",
    "diastolic_bp": "blood_pressure_dia",
}
TWIN_FIELD_NAMES = {
    "systolic_bp": "bp_sys",
    "diastolic_bp": "bp_dia",
}

RISK_TARGETS = {
    "diabetes": ("diabetes_risk", "Diabetes"),
    "heart_disease": ("heart_disease_risk", "Heart disease"),
    "stroke": ("stroke_risk", "Stroke"),
}


class ReportDependencyError(RuntimeError):
    """Raised when an optional local PDF/OCR dependency is unavailable."""


def extract_text_from_image(image_path: str) -> str:
    try:
        from PIL import Image
        import pytesseract
    except ImportError as error:
        raise ReportDependencyError(
            "Image reading needs Pillow and pytesseract. Install the optional report dependencies."
        ) from error
    return pytesseract.image_to_string(Image.open(image_path))


def extract_text_from_pdf(pdf_path: str) -> str:
    try:
        import pdfplumber
    except ImportError as error:
        raise ReportDependencyError(
            "PDF reading needs pdfplumber. Install the optional report dependencies."
        ) from error

    text_parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def _find_value(text: str, aliases: tuple[str, ...]) -> Optional[float]:
    for alias in aliases:
        pattern = rf"{re.escape(alias)}\s*(?:[:=]\s*|\s+)?(\d{{1,4}}(?:\.\d+)?)"
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


def parse_lab_values(text: str) -> dict:
    """Extract the supported numeric lab values from OCR/PDF text."""
    return {
        field: value
        for field, aliases in FIELD_ALIASES.items()
        if (value := _find_value(text, aliases)) is not None
    }


def to_health_record_values(values: dict) -> dict:
    """Translate report field names to the backend HealthRecord schema."""
    return {RECORD_FIELD_NAMES.get(name, name): value for name, value in values.items()}


def to_twin_state_values(values: dict) -> dict:
    """Translate report field names to the saved twin parameter schema."""
    return {
        TWIN_FIELD_NAMES.get(name, name): value
        for name, value in values.items()
        if name != "insulin"
    }


def flag_values(values: dict) -> tuple[list[str], list[str]]:
    normal, flagged = [], []
    for field, value in values.items():
        if field not in config.NORMAL_RANGES:
            continue
        low, high, unit = config.NORMAL_RANGES[field]
        label = field.replace("_", " ").title()
        if low <= value <= high:
            normal.append(f"{label}: {value:g} {unit} (within the reference range)")
        else:
            direction = "above" if value > high else "below"
            flagged.append(
                f"{label}: {value:g} {unit} ({direction} the reference range of {low:g}–{high:g} {unit})"
            )
    return normal, flagged


def analyze_lab_text(text: str) -> dict:
    values = parse_lab_values(text)
    normal, flagged = flag_values(values)
    return {
        "type": "lab_report",
        "values": values,
        "normal_findings": normal,
        "flagged_findings": flagged,
        "disclaimer": DISCLAIMER,
    }


def analyze_image_file(image_path: str) -> dict:
    """Extract and analyze a photo locally; never send medical images to a cloud API."""
    text = extract_text_from_image(image_path)
    if text.strip():
        return analyze_lab_text(text)

    if config.ANTHROPIC_API_KEY:
        description = (
            "No readable lab text was found. For patient privacy, this bot does not "
            "upload medical images to external vision services. Please send a clearer "
            "lab-report photo or ask a qualified clinician to review the image."
        )
    else:
        description = (
            "No readable lab text was found in this image. Please send a clearer "
            "photo of the lab report or ask a qualified clinician to review it."
        )
    return {"type": "unreadable", "description": description, "disclaimer": DISCLAIMER}


def analyze_pdf_file(pdf_path: str) -> dict:
    text = extract_text_from_pdf(pdf_path)
    if not text.strip():
        return {
            "type": "unreadable",
            "description": (
                "No selectable text was found in this PDF. It may be a scanned document; "
                "please send a clear photo of the lab table or ask a clinician to review it."
            ),
            "disclaimer": DISCLAIMER,
        }
    return analyze_lab_text(text)


def format_report(analysis: dict) -> str:
    disclaimer = analysis.get("disclaimer", DISCLAIMER)
    if analysis["type"] == "unreadable":
        return f"{analysis['description']}\n\n{disclaimer}"

    values = analysis["values"]
    lines = ["Lab report summary"]
    if values:
        lines.append(f"Detected {len(values)} value(s):")
        lines.extend(f"• {field.replace('_', ' ').title()}: {value:g}" for field, value in values.items())
    else:
        lines.append("Text was available, but no supported lab values could be identified.")

    lines.append("")
    lines.append("Within reference range:")
    lines.extend(f"• {finding}" for finding in analysis["normal_findings"])
    if not analysis["normal_findings"]:
        lines.append("• None identified")

    lines.append("")
    lines.append("Outside reference range:")
    lines.extend(f"• {finding}" for finding in analysis["flagged_findings"])
    if not analysis["flagged_findings"]:
        lines.append("• None identified")

    if values:
        lines.append("")
        lines.append("Recognized values are copied to the patient record. Please verify them against the original report.")
    lines.extend(["", disclaimer])
    return "\n".join(lines)


def _format_drivers(explanations: dict, target: str, limit: int = 2) -> list[str]:
    factors = explanations.get(target, [])
    if not factors:
        return []

    formatted = []
    for factor in factors[:limit]:
        feature = factor.get("feature", factor.get("feature_key", "Feature"))
        impact = float(factor.get("impact", 0.0)) * 100
        formatted.append(f"{feature} ({impact:+.1f} percentage points)")
    return formatted


def format_risk_summary(risk: dict, previous: Optional[dict] = None) -> str:
    """Format risk estimates, SHAP drivers, and threshold/change alerts."""
    lines = ["Current model-estimated risk"]
    explanations = risk.get("feature_explanations", {})
    scores = {}
    for target, (key, label) in RISK_TARGETS.items():
        probability = float(risk[key])
        scores[key] = probability
        lines.append(f"{label}: {probability * 100:.0f}%")
        drivers = _format_drivers(explanations, target)
        if drivers:
            lines.append(f"  Top drivers: {', '.join(drivers)}")
    if risk.get("overall_risk_band"):
        lines.append(f"Overall risk band: {risk['overall_risk_band'].title()}")

    alerts = []
    high_targets = [
        label for key, label in RISK_TARGETS.values() if scores[key] >= 0.70
    ]
    elevated_targets = [
        label for key, label in RISK_TARGETS.values() if 0.45 <= scores[key] < 0.70
    ]
    if high_targets:
        alerts.append(
            "High model-estimated risk threshold reached for "
            + ", ".join(high_targets)
            + "; review these results with your care team."
        )
    elif elevated_targets:
        alerts.append(
            "Elevated model-estimated risk threshold reached for "
            + ", ".join(elevated_targets)
            + "; consider reviewing these results with your care team."
        )

    notable_changes = []
    if previous:
        for _, (score_key, label) in RISK_TARGETS.items():
            before = float(previous[score_key])
            delta = scores[score_key] - before
            if abs(delta) >= 0.05:
                direction = "increased" if delta > 0 else "decreased"
                notable_changes.append(
                    f"{label} estimate {direction} by {abs(delta) * 100:.0f} percentage points"
                )
    if notable_changes:
        alerts.append("Notable change after the latest readings: " + "; ".join(notable_changes) + ".")
    if alerts:
        lines.extend(["", "Attention"])
        lines.extend(f"• {alert}" for alert in alerts)

    lines.extend(["", DISCLAIMER])
    return "\n".join(lines)


def format_simulation_result(result: dict) -> str:
    """Summarize a non-mutating twin simulation and its feature-level changes."""
    lines = ["What-if simulation (hypothetical; saved patient state was not changed)"]
    for target, (key, label) in RISK_TARGETS.items():
        before = result["before"]
        after = result["after"]
        before_probability = float(before[key])
        after_probability = float(after[key])
        change = float(result["probability_changes"][key])
        before_level = before.get("risk_levels", {}).get(target, "unknown")
        after_level = after.get("risk_levels", {}).get(target, "unknown")
        lines.append(
            f"{label}: {before_probability * 100:.0f}% ({before_level}) → "
            f"{after_probability * 100:.0f}% ({after_level}) "
            f"({change * 100:+.1f} percentage points)"
        )
        drivers = result.get("feature_impact_changes", {}).get(target, [])
        if drivers:
            top = sorted(drivers, key=lambda item: abs(float(item.get("impact_change", 0))), reverse=True)[:3]
            changes = [
                f"{item.get('feature', item.get('feature_key', 'Feature'))} "
                f"({float(item.get('impact_change', 0)) * 100:+.1f} pp)"
                for item in top
            ]
            lines.append(f"  Main driver changes: {', '.join(changes)}")

    notable = [
        label
        for key, label in RISK_TARGETS.values()
        if abs(float(result["probability_changes"][key])) >= 0.05
    ]
    high_after = [
        label
        for key, label in RISK_TARGETS.values()
        if float(result["after"][key]) >= 0.70
    ]
    if notable or high_after:
        lines.extend(["", "Attention"])
        if notable:
            lines.append(
                "• The scenario changes at least one estimate by 5 percentage points or more: "
                + ", ".join(notable)
                + "."
            )
        if high_after:
            lines.append(
                "• The scenario reaches a high model-estimated risk threshold for "
                + ", ".join(high_after)
                + "; discuss any decisions with your care team."
            )
    lines.extend(["", DISCLAIMER])
    return "\n".join(lines)
