"""
Explainable AI module (Novelty Feature #1).

Uses SHAP TreeExplainer on the GradientBoosting risk models so doctors and
patients can see *why* the Digital Twin predicted a given risk score, not
just the number. This directly addresses the IEEE-novelty suggestion of
adding explainability rather than a black-box risk score.
"""
import os
import joblib
import shap
import numpy as np

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")
_EXPLAINER_CACHE = {}

FRIENDLY_NAMES = {
    "age": "Age",
    "gender": "Gender",
    "bmi": "Body Mass Index",
    "glucose": "Blood Glucose",
    "bp_sys": "Systolic Blood Pressure",
    "bp_dia": "Diastolic Blood Pressure",
    "cholesterol": "Cholesterol",
    "smoking": "Smoking Habit",
    "alcohol": "Alcohol Use",
    "exercise": "Exercise Level",
    "stress": "Stress Level",
    "family_history": "Family History",
    "heart_rate": "Resting Heart Rate",
    "spo2": "Blood Oxygen (SpO2)",
}


def _get_explainer(target: str):
    if target not in _EXPLAINER_CACHE:
        model = joblib.load(os.path.join(MODEL_DIR, f"{target}_model.joblib"))
        _EXPLAINER_CACHE[target] = shap.TreeExplainer(model)
    return _EXPLAINER_CACHE[target]


def explain_risk(target: str, feature_row, top_k: int = 5) -> list:
    """
    Returns the top_k features driving this patient's risk score for `target`,
    each with a signed SHAP contribution ('increases_risk' / 'decreases_risk').
    """
    scaler = joblib.load(os.path.join(MODEL_DIR, "scaler.joblib"))
    Xs = scaler.transform(feature_row)

    explainer = _get_explainer(target)
    shap_values = explainer.shap_values(Xs)
    if isinstance(shap_values, list):
        shap_values = shap_values[1]  # positive class

    values = shap_values[0]
    cols = feature_row.columns.tolist()

    ranked = sorted(zip(cols, values), key=lambda t: abs(t[1]), reverse=True)[:top_k]

    result = []
    for name, val in ranked:
        result.append({
            "feature": FRIENDLY_NAMES.get(name, name),
            "impact": round(float(val), 4),
            "direction": "increases_risk" if val > 0 else "decreases_risk",
            "patient_value": float(feature_row.iloc[0][name]),
        })
    return result
