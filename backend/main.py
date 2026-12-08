"""
AI-Powered Digital Twin for Patients - FastAPI backend.

Run:
  uvicorn main:app --reload --port 8000

Then open frontend/index.html (served automatically at /) in your browser.
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

import database as db
import schemas as sc
from predict import (
    build_feature_row,
    build_feature_row_from_parameters,
    predict_risks,
    models_available,
)
from ml.explain import compare_feature_impacts, explain_risk, explain_risks
from ml.simulate import apply_scenario
from ml.forecast import forecast_risk
from ml.genai_summary import generate_summary

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend")

app = FastAPI(title="AI Digital Twin for Patients", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

db.init_db()

if not models_available():
    print("⚠️  Models not found. Run `python ml/train_models.py` before starting the server.")


# ---------- helpers ----------

def _get_patient_or_404(db_session: Session, patient_id: int) -> db.Patient:
    patient = db_session.query(db.Patient).filter(db.Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


def _ensure_lifestyle(db_session, patient: db.Patient) -> db.LifestyleProfile:
    if patient.lifestyle:
        return patient.lifestyle
    lifestyle = db.LifestyleProfile(patient_id=patient.id)
    db_session.add(lifestyle)
    db_session.commit()
    db_session.refresh(lifestyle)
    return lifestyle


def _default_record(patient_id):
    return db.HealthRecord(
        patient_id=patient_id,
        glucose=100.0,
        blood_pressure_sys=120.0,
        blood_pressure_dia=80.0,
        cholesterol=190.0,
        bmi=24.0,
        insulin=80.0,
        ecg_result="normal",
    )


def _default_wearable(patient_id):
    return db.WearableReading(
        patient_id=patient_id,
        heart_rate=72.0,
        spo2=98.0,
        steps=4000,
        sleep_hours=7.0,
        calories=1800.0,
    )


# ---------- patient CRUD ----------

@app.post("/api/patients", response_model=sc.PatientOut)
def create_patient(payload: sc.PatientCreate, session: Session = Depends(db.get_db)):
    patient = db.Patient(**payload.dict())
    session.add(patient)
    session.commit()
    session.refresh(patient)
    _ensure_lifestyle(session, patient)
    return patient


@app.get("/api/patients", response_model=list[sc.PatientOut])
def list_patients(session: Session = Depends(db.get_db)):
    return session.query(db.Patient).all()


@app.get("/api/patients/{patient_id}", response_model=sc.PatientOut)
def get_patient(patient_id: int, session: Session = Depends(db.get_db)):
    return _get_patient_or_404(session, patient_id)


@app.delete("/api/patients/{patient_id}")
def delete_patient(patient_id: int, session: Session = Depends(db.get_db)):
    patient = _get_patient_or_404(session, patient_id)
    session.query(db.TelegramLink).filter(db.TelegramLink.patient_id == patient_id).delete(
        synchronize_session=False
    )
    session.delete(patient)
    session.commit()
    return {"deleted": True}


# ---------- Telegram chat links ----------

@app.put("/api/telegram-links/{chat_id}", response_model=sc.TelegramLinkOut)
def sync_telegram_link(
    chat_id: str,
    payload: sc.TelegramLinkUpsert,
    session: Session = Depends(db.get_db),
):
    _get_patient_or_404(session, payload.patient_id)
    link = session.query(db.TelegramLink).filter(db.TelegramLink.chat_id == chat_id).first()
    if link:
        link.patient_id = payload.patient_id
    else:
        link = db.TelegramLink(chat_id=chat_id, patient_id=payload.patient_id)
        session.add(link)
    session.commit()
    session.refresh(link)
    return link


@app.get("/api/telegram-links/{chat_id}", response_model=sc.TelegramLinkOut)
def get_telegram_link(chat_id: str, session: Session = Depends(db.get_db)):
    link = session.query(db.TelegramLink).filter(db.TelegramLink.chat_id == chat_id).first()
    if not link:
        raise HTTPException(status_code=404, detail="Telegram chat is not linked")
    return link


# ---------- health records ----------

@app.post("/api/patients/{patient_id}/records")
def add_record(patient_id: int, payload: sc.HealthRecordCreate, session: Session = Depends(db.get_db)):
    _get_patient_or_404(session, patient_id)
    record = db.HealthRecord(patient_id=patient_id, **payload.dict())
    session.add(record)
    session.commit()
    session.refresh(record)
    return {"id": record.id, **payload.dict()}


# ---------- wearable data ----------

@app.post("/api/patients/{patient_id}/wearable")
def add_wearable(patient_id: int, payload: sc.WearableCreate, session: Session = Depends(db.get_db)):
    _get_patient_or_404(session, patient_id)
    reading = db.WearableReading(patient_id=patient_id, **payload.dict())
    session.add(reading)
    session.commit()
    session.refresh(reading)
    return {"id": reading.id, **payload.dict()}


@app.get("/api/patients/{patient_id}/wearable/history")
def wearable_history(patient_id: int, session: Session = Depends(db.get_db)):
    _get_patient_or_404(session, patient_id)
    readings = (
        session.query(db.WearableReading)
        .filter(db.WearableReading.patient_id == patient_id)
        .order_by(db.WearableReading.timestamp)
        .all()
    )
    return [
        {
            "heart_rate": r.heart_rate, "spo2": r.spo2, "steps": r.steps,
            "sleep_hours": r.sleep_hours, "calories": r.calories,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in readings
    ]


# ---------- lifestyle ----------

@app.put("/api/patients/{patient_id}/lifestyle")
def update_lifestyle(patient_id: int, payload: sc.LifestyleUpdate, session: Session = Depends(db.get_db)):
    patient = _get_patient_or_404(session, patient_id)
    lifestyle = _ensure_lifestyle(session, patient)
    for k, v in payload.dict().items():
        setattr(lifestyle, k, v)
    session.commit()
    return payload.dict()


# ---------- risk / twin state ----------

def _gather_twin_inputs(session, patient_id):
    patient = _get_patient_or_404(session, patient_id)
    record = (
        session.query(db.HealthRecord)
        .filter(db.HealthRecord.patient_id == patient_id)
        .order_by(db.HealthRecord.created_at.desc(), db.HealthRecord.id.desc())
        .first()
        or _default_record(patient_id)
    )
    wearable = (
        session.query(db.WearableReading)
        .filter(db.WearableReading.patient_id == patient_id)
        .order_by(db.WearableReading.timestamp.desc(), db.WearableReading.id.desc())
        .first()
        or _default_wearable(patient_id)
    )
    lifestyle = _ensure_lifestyle(session, patient)
    return patient, record, wearable, lifestyle


def _current_twin_parameters(patient, record, wearable, lifestyle) -> sc.TwinParameters:
    return sc.TwinParameters(
        age=patient.age,
        gender=patient.gender,
        bmi=record.bmi,
        glucose=record.glucose,
        bp_sys=record.blood_pressure_sys,
        bp_dia=record.blood_pressure_dia,
        cholesterol=record.cholesterol,
        smoking=lifestyle.smoking,
        alcohol=lifestyle.alcohol,
        exercise=lifestyle.exercise_level,
        stress=lifestyle.stress_level,
        family_history="family" in (patient.existing_conditions or "").lower(),
        heart_rate=wearable.heart_rate,
        spo2=wearable.spo2,
    )


def _load_or_create_twin_state(session, patient_id):
    state = (
        session.query(db.PatientTwinStateSnapshot)
        .filter(db.PatientTwinStateSnapshot.patient_id == patient_id)
        .order_by(db.PatientTwinStateSnapshot.created_at.desc(), db.PatientTwinStateSnapshot.id.desc())
        .first()
    )
    if state is not None:
        return state

    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    parameters = _current_twin_parameters(patient, record, wearable, lifestyle).dict()
    state = db.PatientTwinStateSnapshot(
        patient_id=patient_id,
        baseline=parameters,
        current=parameters,
    )
    session.add(state)
    session.commit()
    session.refresh(state)
    return state


def _state_response(state):
    return {
        "id": state.id,
        "patient_id": state.patient_id,
        "baseline": state.baseline,
        "current": state.current,
        "created_at": state.created_at,
    }


def _risk_level(probability: float) -> str:
    if probability < 0.2:
        return "low"
    if probability < 0.45:
        return "moderate"
    if probability < 0.7:
        return "elevated"
    return "high"


def _risk_with_explanations(feature_row, top_k=5) -> dict:
    return {
        **predict_risks(feature_row),
        "feature_explanations": explain_risks(feature_row, top_k=top_k),
    }


def _assess_twin_risk(parameters: sc.TwinParameters, top_k=5) -> dict:
    feature_row = build_feature_row_from_parameters(parameters.dict())
    risks = _risk_with_explanations(feature_row, top_k=top_k)
    return {
        **risks,
        "risk_levels": {
            "diabetes": _risk_level(risks["diabetes_risk"]),
            "heart_disease": _risk_level(risks["heart_disease_risk"]),
            "stroke": _risk_level(risks["stroke_risk"]),
        },
    }


@app.put("/api/patients/{patient_id}/twin-state", response_model=sc.PatientTwinState)
def save_twin_state(
    patient_id: int,
    payload: sc.PatientTwinStateUpsert,
    session: Session = Depends(db.get_db),
):
    _get_patient_or_404(session, patient_id)
    previous = _load_or_create_twin_state(session, patient_id)
    baseline = payload.baseline or sc.TwinParameters(**previous.baseline)
    current_values = dict(previous.current)
    if payload.current is not None:
        current_values.update(payload.current.dict(exclude_unset=True, exclude_none=True))
    current = sc.TwinParameters(**current_values)

    snapshot = db.PatientTwinStateSnapshot(
        patient_id=patient_id,
        baseline=baseline.dict(),
        current=current.dict(),
    )
    session.add(snapshot)
    session.commit()
    session.refresh(snapshot)
    return _state_response(snapshot)


@app.get("/api/patients/{patient_id}/twin-state", response_model=sc.PatientTwinState)
def get_twin_state(patient_id: int, session: Session = Depends(db.get_db)):
    _get_patient_or_404(session, patient_id)
    return _state_response(_load_or_create_twin_state(session, patient_id))


@app.get("/api/patients/{patient_id}/twin-state/history", response_model=list[sc.PatientTwinState])
def twin_state_history(
    patient_id: int,
    limit: int = Query(50, ge=1, le=100),
    session: Session = Depends(db.get_db),
):
    _get_patient_or_404(session, patient_id)
    _load_or_create_twin_state(session, patient_id)
    return (
        session.query(db.PatientTwinStateSnapshot)
        .filter(db.PatientTwinStateSnapshot.patient_id == patient_id)
        .order_by(db.PatientTwinStateSnapshot.created_at.desc(), db.PatientTwinStateSnapshot.id.desc())
        .limit(limit)
        .all()
    )


@app.post("/api/patients/{patient_id}/twin-simulations", response_model=sc.TwinSimulation)
def run_twin_simulation(
    patient_id: int,
    payload: sc.TwinSimulationRequest,
    session: Session = Depends(db.get_db),
):
    _get_patient_or_404(session, patient_id)
    state = _load_or_create_twin_state(session, patient_id)
    before_parameters = sc.TwinParameters(**state.current)
    after_values = before_parameters.dict()
    overrides = payload.overrides.dict(exclude_unset=True, exclude_none=True)
    after_values.update(overrides)
    after_parameters = sc.TwinParameters(**after_values)
    before = _assess_twin_risk(before_parameters, top_k=None)
    after = _assess_twin_risk(after_parameters, top_k=None)
    feature_impact_changes = compare_feature_impacts(
        before["feature_explanations"],
        after["feature_explanations"],
        top_k=5,
    )
    before["feature_explanations"] = {
        target: factors[:5] for target, factors in before["feature_explanations"].items()
    }
    after["feature_explanations"] = {
        target: factors[:5] for target, factors in after["feature_explanations"].items()
    }
    probability_changes = {
        key: round(after[key] - before[key], 4)
        for key in ("diabetes_risk", "heart_disease_risk", "stroke_risk")
    }
    risk_level_changes = {
        key: {"before": before["risk_levels"][key], "after": after["risk_levels"][key]}
        for key in ("diabetes", "heart_disease", "stroke")
    }

    run = db.TwinSimulationRun(
        patient_id=patient_id,
        horizon_label=payload.horizon_label,
        overrides=overrides,
        before_parameters=before_parameters.dict(),
        after_parameters=after_parameters.dict(),
        before_risk=before,
        after_risk=after,
        probability_changes=probability_changes,
        risk_level_changes=risk_level_changes,
        feature_impact_changes=feature_impact_changes,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return {
        "id": run.id,
        "patient_id": run.patient_id,
        "horizon_label": run.horizon_label,
        "overrides": run.overrides,
        "before_parameters": run.before_parameters,
        "after_parameters": run.after_parameters,
        "before": run.before_risk,
        "after": run.after_risk,
        "probability_changes": run.probability_changes,
        "risk_level_changes": run.risk_level_changes,
        "feature_impact_changes": run.feature_impact_changes,
        "created_at": run.created_at,
    }


@app.get("/api/patients/{patient_id}/twin-simulations", response_model=list[sc.TwinSimulation])
def twin_simulation_history(
    patient_id: int,
    limit: int = Query(50, ge=1, le=100),
    session: Session = Depends(db.get_db),
):
    _get_patient_or_404(session, patient_id)
    runs = (
        session.query(db.TwinSimulationRun)
        .filter(db.TwinSimulationRun.patient_id == patient_id)
        .order_by(db.TwinSimulationRun.created_at.desc(), db.TwinSimulationRun.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": run.id,
            "patient_id": run.patient_id,
            "horizon_label": run.horizon_label,
            "overrides": run.overrides,
            "before_parameters": run.before_parameters,
            "after_parameters": run.after_parameters,
            "before": run.before_risk,
            "after": run.after_risk,
            "probability_changes": run.probability_changes,
            "risk_level_changes": run.risk_level_changes,
            "feature_impact_changes": run.feature_impact_changes or {},
            "created_at": run.created_at,
        }
        for run in runs
    ]


@app.get("/api/patients/{patient_id}/risk", response_model=sc.RiskScores)
def get_risk(patient_id: int, session: Session = Depends(db.get_db)):
    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    row = build_feature_row(patient, record, lifestyle, wearable)
    return _risk_with_explanations(row)


@app.get("/api/patients/{patient_id}/explain")
def get_explanation(patient_id: int, target: str = "heart_disease", session: Session = Depends(db.get_db)):
    if target not in {"diabetes", "heart_disease", "stroke"}:
        raise HTTPException(400, "target must be diabetes | heart_disease | stroke")
    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    row = build_feature_row(patient, record, lifestyle, wearable)
    return {"target": target, "top_factors": explain_risk(target, row)}


@app.post("/api/patients/{patient_id}/simulate", response_model=sc.SimulationResult)
def simulate(patient_id: int, scenario: sc.SimulationRequest, session: Session = Depends(db.get_db)):
    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    result = apply_scenario(patient, record, lifestyle, wearable, scenario)

    log = db.SimulationLog(patient_id=patient_id, scenario=scenario.dict(), result=result)
    session.add(log)
    session.commit()
    return result


@app.get("/api/patients/{patient_id}/forecast")
def forecast(patient_id: int, session: Session = Depends(db.get_db)):
    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    return forecast_risk(patient, record, lifestyle, wearable)


@app.get("/api/patients/{patient_id}/summary")
def summary(patient_id: int, session: Session = Depends(db.get_db)):
    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    row = build_feature_row(patient, record, lifestyle, wearable)
    risk = predict_risks(row)
    top_factors = explain_risk("heart_disease", row)
    text = generate_summary(patient, risk, top_factors)
    return {"summary": text}


@app.get("/api/patients/{patient_id}/digital-twin", response_model=sc.DigitalTwinState)
def digital_twin_state(patient_id: int, session: Session = Depends(db.get_db)):
    patient, record, wearable, lifestyle = _gather_twin_inputs(session, patient_id)
    row = build_feature_row(patient, record, lifestyle, wearable)
    risk = _risk_with_explanations(row)

    twin_health_index = round(100 * (1 - (risk["diabetes_risk"] + risk["heart_disease_risk"] + risk["stroke_risk"]) / 3), 1)
    if twin_health_index >= 80:
        color = "#2ecc71"
    elif twin_health_index >= 60:
        color = "#f1c40f"
    elif twin_health_index >= 40:
        color = "#e67e22"
    else:
        color = "#e74c3c"

    return {
        "patient": patient,
        "latest_record": {
            "glucose": record.glucose, "blood_pressure_sys": record.blood_pressure_sys,
            "blood_pressure_dia": record.blood_pressure_dia, "cholesterol": record.cholesterol,
            "bmi": record.bmi, "insulin": record.insulin,
        },
        "latest_wearable": {
            "heart_rate": wearable.heart_rate, "spo2": wearable.spo2,
            "steps": wearable.steps, "sleep_hours": wearable.sleep_hours,
        },
        "lifestyle": {
            "smoking": lifestyle.smoking, "alcohol": lifestyle.alcohol,
            "exercise_level": lifestyle.exercise_level, "diet_quality": lifestyle.diet_quality,
            "stress_level": lifestyle.stress_level,
        },
        "risk": risk,
        "twin_health_index": twin_health_index,
        "status_color": color,
    }


# ---------- symptom notes (used by the Telegram companion bot) ----------

@app.post("/api/patients/{patient_id}/notes", response_model=sc.SymptomNoteOut)
def add_note(patient_id: int, payload: sc.SymptomNoteCreate, session: Session = Depends(db.get_db)):
    _get_patient_or_404(session, patient_id)
    note = db.SymptomNote(patient_id=patient_id, **payload.dict())
    session.add(note)
    session.commit()
    session.refresh(note)
    return note


@app.get("/api/patients/{patient_id}/notes", response_model=list[sc.SymptomNoteOut])
def list_notes(patient_id: int, session: Session = Depends(db.get_db)):
    _get_patient_or_404(session, patient_id)
    return (
        session.query(db.SymptomNote)
        .filter(db.SymptomNote.patient_id == patient_id)
        .order_by(db.SymptomNote.created_at.desc())
        .all()
    )


# ---------- serve frontend ----------

@app.get("/")
def serve_index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

app.mount("/css", StaticFiles(directory=os.path.join(FRONTEND_DIR, "css")), name="css")
app.mount("/js", StaticFiles(directory=os.path.join(FRONTEND_DIR, "js")), name="js")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
