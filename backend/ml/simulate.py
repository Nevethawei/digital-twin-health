"""
Digital Twin Simulation Engine (Novelty Feature #3).

Lets a doctor ask "what happens if..." questions - change a medicine,
change a lifestyle habit, change a vital - and immediately see the
predicted shift in risk scores, WITHOUT touching the real patient.

This is the core "digital twin" behaviour described in the source brief:
simulate treatments on the virtual patient before applying them for real.
"""
import copy
from ml.predict import build_feature_row, predict_risks
from ml.explain import compare_feature_impacts, explain_risks

MED_EFFECTS = {
    "reduce_insulin": {"glucose": +18},
    "increase_insulin": {"glucose": -15},
    "reduce_bp_medicine": {"bp_sys": +12, "bp_dia": +6},
    "increase_bp_medicine": {"bp_sys": -12, "bp_dia": -6},
    "start_statin": {"cholesterol": -25},
    "stop_statin": {"cholesterol": +20},
}

SMOKING_EFFECTS = {
    "quit": {"delta_smoking_level": -1},
    "relapse": {"delta_smoking_level": +1},
}

EXERCISE_EFFECTS = {
    "sedentary": 0,
    "moderate": 1,
    "active": 2,
}


class SimPatient:
    """Lightweight mutable clone of patient+record+lifestyle+wearable for simulation."""
    def __init__(self, patient, record, lifestyle, wearable):
        self.patient = patient
        self.record = copy.copy(record)
        self.lifestyle = copy.copy(lifestyle)
        self.wearable = copy.copy(wearable)


def apply_scenario(patient, record, lifestyle, wearable, scenario) -> dict:
    """
    scenario: schemas.SimulationRequest
    Returns before/after risk comparison plus narrative deltas applied.
    """
    baseline_row = build_feature_row(patient, record, lifestyle, wearable)
    baseline_risk = predict_risks(baseline_row)
    baseline_explanations = explain_risks(baseline_row, top_k=None)
    baseline_risk["feature_explanations"] = {
        target: factors[:5] for target, factors in baseline_explanations.items()
    }

    sim = SimPatient(patient, record, lifestyle, wearable)
    applied = []

    if scenario.glucose_delta:
        sim.record.glucose = max(50, sim.record.glucose + scenario.glucose_delta)
        applied.append(f"Glucose adjusted by {scenario.glucose_delta:+.0f} mg/dL")

    if scenario.bp_sys_delta:
        sim.record.blood_pressure_sys = max(80, sim.record.blood_pressure_sys + scenario.bp_sys_delta)
        applied.append(f"Systolic BP adjusted by {scenario.bp_sys_delta:+.0f} mmHg")

    if scenario.bp_dia_delta:
        sim.record.blood_pressure_dia = max(50, sim.record.blood_pressure_dia + scenario.bp_dia_delta)
        applied.append(f"Diastolic BP adjusted by {scenario.bp_dia_delta:+.0f} mmHg")

    if scenario.cholesterol_delta:
        sim.record.cholesterol = max(100, sim.record.cholesterol + scenario.cholesterol_delta)
        applied.append(f"Cholesterol adjusted by {scenario.cholesterol_delta:+.0f} mg/dL")

    if scenario.bmi_delta:
        sim.record.bmi = max(15, sim.record.bmi + scenario.bmi_delta)
        applied.append(f"BMI adjusted by {scenario.bmi_delta:+.1f}")

    if scenario.medication_change and scenario.medication_change in MED_EFFECTS:
        for field, delta in MED_EFFECTS[scenario.medication_change].items():
            if field == "glucose":
                sim.record.glucose = max(50, sim.record.glucose + delta)
            elif field == "bp_sys":
                sim.record.blood_pressure_sys = max(80, sim.record.blood_pressure_sys + delta)
            elif field == "bp_dia":
                sim.record.blood_pressure_dia = max(50, sim.record.blood_pressure_dia + delta)
            elif field == "cholesterol":
                sim.record.cholesterol = max(100, sim.record.cholesterol + delta)
        applied.append(f"Medication change simulated: {scenario.medication_change.replace('_', ' ')}")

    if scenario.smoking_change == "quit":
        sim.lifestyle.smoking = "never"
        applied.append("Patient simulated as having quit smoking")
    elif scenario.smoking_change == "relapse":
        sim.lifestyle.smoking = "regular"
        applied.append("Patient simulated as having relapsed into smoking")

    if scenario.exercise_change in EXERCISE_EFFECTS:
        sim.lifestyle.exercise_level = scenario.exercise_change
        applied.append(f"Exercise level changed to '{scenario.exercise_change}'")

    if scenario.exercise_days is not None:
        activity = "sedentary" if scenario.exercise_days <= 1 else "active" if scenario.exercise_days >= 5 else "moderate"
        sim.lifestyle.exercise_level = activity
        applied.append(f"Exercise set to {scenario.exercise_days} days per week ({activity} model category)")

    if scenario.stress_delta:
        current_stress = getattr(sim.lifestyle, "stress_level", 5)
        sim.lifestyle.stress_level = max(1, min(10, current_stress + scenario.stress_delta))
        applied.append(f"Stress level adjusted by {scenario.stress_delta:+g} points")

    if scenario.sleep_hours is not None:
        applied.append(
            f"Sleep set to {scenario.sleep_hours:g} hours per night "
            "(context only; not used by the trained risk models)"
        )

    sim_row = build_feature_row(sim.patient, sim.record, sim.lifestyle, sim.wearable)
    sim_risk = predict_risks(sim_row)
    simulated_explanations = explain_risks(sim_row, top_k=None)
    sim_risk["feature_explanations"] = {
        target: factors[:5] for target, factors in simulated_explanations.items()
    }

    deltas = {
        "diabetes_risk_change": round(sim_risk["diabetes_risk"] - baseline_risk["diabetes_risk"], 4),
        "heart_disease_risk_change": round(sim_risk["heart_disease_risk"] - baseline_risk["heart_disease_risk"], 4),
        "stroke_risk_change": round(sim_risk["stroke_risk"] - baseline_risk["stroke_risk"], 4),
    }

    return {
        "horizon": scenario.horizon_label,
        "actions_applied": applied or ["No changes specified - showing baseline"],
        "baseline_risk": baseline_risk,
        "simulated_risk": sim_risk,
        "deltas": deltas,
        "feature_impact_changes": compare_feature_impacts(
            baseline_explanations,
            simulated_explanations,
            top_k=5,
        ),
    }
