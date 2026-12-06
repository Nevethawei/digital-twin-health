"""
Multi-Horizon Risk Forecasting (Novelty Feature #5).

Projects the patient's risk trajectory across 30 days, 6 months, and 1 year
if current lifestyle/vitals trends continue unchanged. Uses a physiologically
-informed drift model layered on top of the trained risk classifiers rather
than a naive linear extrapolation:
  - Unmanaged high glucose/BP/cholesterol trend slightly upward over time.
  - Healthy lifestyle (active + non-smoker) dampens drift; poor lifestyle
    amplifies it.
This is intentionally transparent/tunable so it can be swapped for a proper
longitudinal (e.g. LSTM/temporal) model once real time-series patient data
is available - noted in the README as a future-work extension.
"""
import copy
from ml.predict import build_feature_row, predict_risks

HORIZONS = [
    ("30 days", 30),
    ("6 months", 182),
    ("1 year", 365),
]


def _lifestyle_risk_multiplier(lifestyle) -> float:
    mult = 1.0
    if getattr(lifestyle, "smoking", "never") == "regular":
        mult += 0.35
    elif getattr(lifestyle, "smoking", "never") == "occasional":
        mult += 0.12
    if getattr(lifestyle, "exercise_level", "moderate") == "sedentary":
        mult += 0.2
    elif getattr(lifestyle, "exercise_level", "moderate") == "active":
        mult -= 0.15
    if getattr(lifestyle, "diet_quality", "average") == "poor":
        mult += 0.15
    elif getattr(lifestyle, "diet_quality", "average") == "good":
        mult -= 0.1
    stress = getattr(lifestyle, "stress_level", 5)
    mult += (stress - 5) * 0.015
    return max(0.5, mult)


def forecast_risk(patient, record, lifestyle, wearable) -> list:
    base_row = build_feature_row(patient, record, lifestyle, wearable)
    base = predict_risks(base_row)
    drift_mult = _lifestyle_risk_multiplier(lifestyle)

    results = []
    for label, days in HORIZONS:
        years = days / 365.0
        # Vitals drift gently worse over time under the multiplier, capped realistically.
        drifted_record = copy.copy(record)
        drifted_record.glucose = min(300, record.glucose * (1 + 0.03 * drift_mult * years))
        drifted_record.blood_pressure_sys = min(200, record.blood_pressure_sys * (1 + 0.02 * drift_mult * years))
        drifted_record.cholesterol = min(350, record.cholesterol * (1 + 0.025 * drift_mult * years))
        drifted_record.bmi = min(45, record.bmi * (1 + 0.01 * drift_mult * years))

        drifted_patient = copy.copy(patient)
        drifted_patient.age = patient.age + years

        row = build_feature_row(drifted_patient, drifted_record, lifestyle, wearable)
        risk = predict_risks(row)
        results.append({
            "horizon": label,
            "diabetes_risk": risk["diabetes_risk"],
            "heart_disease_risk": risk["heart_disease_risk"],
            "stroke_risk": risk["stroke_risk"],
        })

    return results
