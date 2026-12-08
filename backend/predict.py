"""Load trained risk models and generate predictions from database records."""

import os
from typing import Iterable, Optional, Mapping, Any

import joblib
import pandas as pd

try:
    from .database import HealthRecord, LifestyleProfile, Patient, SessionLocal, WearableReading
except ImportError:
    from database import HealthRecord, LifestyleProfile, Patient, SessionLocal, WearableReading


BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BACKEND_DIR, "models")

SMOKING_MAP = {"never": 0, "occasional": 1, "regular": 2}
ALCOHOL_MAP = {"never": 0, "occasional": 1, "regular": 2}
EXERCISE_MAP = {"sedentary": 0, "moderate": 1, "active": 2}

_MODEL_CACHE = {}


def _load_model(filename: str):
    if filename not in _MODEL_CACHE:
        path = os.path.join(MODEL_DIR, filename)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Saved model not found: {path}")
        _MODEL_CACHE[filename] = joblib.load(path)
    return _MODEL_CACHE[filename]


def load_saved_models() -> dict:
    """Load the scaler, feature order, and all three trained classifiers."""
    features = _load_model("features.joblib")
    return {
        "features": features,
        "scaler": _load_model("scaler.joblib"),
        "diabetes": _load_model("diabetes_model.joblib"),
        "heart_disease": _load_model("heart_disease_model.joblib"),
        "stroke": _load_model("stroke_model.joblib"),
    }


def models_available() -> bool:
    required = (
        "features.joblib",
        "scaler.joblib",
        "diabetes_model.joblib",
        "heart_disease_model.joblib",
        "stroke_model.joblib",
    )
    return all(os.path.isfile(os.path.join(MODEL_DIR, name)) for name in required)


def build_feature_row_from_parameters(parameters: Mapping[str, Any]) -> pd.DataFrame:
    """Build one model-ready row from digital-twin parameter values."""
    features = _load_model("features.joblib")
    row = {
        "age": parameters["age"],
        "gender": 1 if str(parameters["gender"]).lower().startswith("m") else 0,
        "bmi": parameters["bmi"],
        "glucose": parameters["glucose"],
        "bp_sys": parameters["bp_sys"],
        "bp_dia": parameters["bp_dia"],
        "cholesterol": parameters["cholesterol"],
        "smoking": SMOKING_MAP.get(parameters["smoking"], 0),
        "alcohol": ALCOHOL_MAP.get(parameters["alcohol"], 0),
        "exercise": EXERCISE_MAP.get(parameters["exercise"], 1),
        "stress": parameters["stress"],
        "family_history": int(bool(parameters["family_history"])),
        "heart_rate": parameters["heart_rate"],
        "spo2": parameters["spo2"],
    }
    return pd.DataFrame([row])[features]


def build_feature_row(patient, record, lifestyle, wearable) -> pd.DataFrame:
    """Build one model-ready row using the persisted training feature order."""
    def value(item, attribute, default):
        result = getattr(item, attribute, None) if item is not None else None
        return default if result is None else result

    parameters = {
        "age": value(patient, "age", 45),
        "gender": value(patient, "gender", ""),
        "bmi": value(record, "bmi", 24.0),
        "glucose": value(record, "glucose", 100.0),
        "bp_sys": value(record, "blood_pressure_sys", 120.0),
        "bp_dia": value(record, "blood_pressure_dia", 80.0),
        "cholesterol": value(record, "cholesterol", 190.0),
        "smoking": value(lifestyle, "smoking", "never"),
        "alcohol": value(lifestyle, "alcohol", "never"),
        "exercise": value(lifestyle, "exercise_level", "moderate"),
        "stress": value(lifestyle, "stress_level", 5),
        "family_history": "family" in str(value(patient, "existing_conditions", "")).lower(),
        "heart_rate": value(wearable, "heart_rate", 72.0),
        "spo2": value(wearable, "spo2", 98.0),
    }
    return build_feature_row_from_parameters(parameters)


def predict_risks(feature_row: pd.DataFrame) -> dict:
    """Return probability scores and an overall risk band."""
    models = load_saved_models()
    scaled_row = models["scaler"].transform(feature_row)

    diabetes = float(models["diabetes"].predict_proba(scaled_row)[0, 1])
    heart = float(models["heart_disease"].predict_proba(scaled_row)[0, 1])
    stroke = float(models["stroke"].predict_proba(scaled_row)[0, 1])

    overall = (diabetes + heart + stroke) / 3
    if overall < 0.2:
        band = "low"
    elif overall < 0.45:
        band = "moderate"
    elif overall < 0.7:
        band = "elevated"
    else:
        band = "high"

    return {
        "diabetes_risk": round(diabetes, 4),
        "heart_disease_risk": round(heart, 4),
        "stroke_risk": round(stroke, 4),
        "overall_risk_band": band,
    }


def predict_patient(patient_id: int, session=None) -> dict:
    """Generate risk scores from the latest record, wearable, and lifestyle for one patient."""
    owns_session = session is None
    db = SessionLocal() if owns_session else session
    try:
        patient = db.query(Patient).filter(Patient.id == patient_id).first()
        if patient is None:
            raise ValueError(f"Patient {patient_id} not found")

        record = (
            db.query(HealthRecord)
            .filter(HealthRecord.patient_id == patient_id)
            .order_by(HealthRecord.created_at.desc(), HealthRecord.id.desc())
            .first()
        )
        lifestyle = db.query(LifestyleProfile).filter(LifestyleProfile.patient_id == patient_id).first()
        wearable = (
            db.query(WearableReading)
            .filter(WearableReading.patient_id == patient_id)
            .order_by(WearableReading.timestamp.desc(), WearableReading.id.desc())
            .first()
        )
        feature_row = build_feature_row(patient, record, lifestyle, wearable)
        try:
            from .ml.explain import explain_risks
        except ImportError:
            from ml.explain import explain_risks
        return {
            "patient_id": patient.id,
            "patient_name": patient.name,
            **predict_risks(feature_row),
            "feature_explanations": explain_risks(feature_row),
        }
    finally:
        if owns_session:
            db.close()


def generate_predictions(session=None, patient_ids: Optional[Iterable[int]] = None) -> list:
    """Generate predictions for all selected patients from their latest database records."""
    owns_session = session is None
    db = SessionLocal() if owns_session else session
    try:
        query = db.query(Patient)
        if patient_ids is not None:
            query = query.filter(Patient.id.in_(list(patient_ids)))
        return [predict_patient(patient.id, db) for patient in query.order_by(Patient.id).all()]
    finally:
        if owns_session:
            db.close()


predict_latest_risk = predict_patient
predict_database_records = generate_predictions
get_latest_predictions = generate_predictions
