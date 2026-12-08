"""Feature-level risk explanations for the trained digital-twin models."""

import logging

import numpy as np

try:
    from ..predict import load_saved_models
except ImportError:
    from predict import load_saved_models


logger = logging.getLogger(__name__)
TARGETS = ("diabetes", "heart_disease", "stroke")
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

_EXPLAINER_CACHE = {}


def _get_explainer(target, model, feature_count):
    if target not in _EXPLAINER_CACHE:
        try:
            import shap

            baseline = np.zeros((1, feature_count), dtype=float)
            _EXPLAINER_CACHE[target] = shap.TreeExplainer(
                model,
                data=baseline,
                feature_perturbation="interventional",
                model_output="probability",
            )
        except Exception as error:
            logger.warning(
                "SHAP TreeExplainer unavailable for %s (%s: %s); using feature ablation",
                target,
                type(error).__name__,
                error,
            )
            _EXPLAINER_CACHE[target] = None
    return _EXPLAINER_CACHE[target]


def _positive_class_values(values, feature_count):
    values = np.asarray(getattr(values, "values", values))
    if values.ndim == 3:
        if values.shape[0] == 1 and values.shape[-1] == 2:
            values = values[0, :, 1]
        elif values.shape[0] == 2 and values.shape[1] == 1:
            values = values[1, 0, :]
        else:
            raise ValueError(f"Unsupported SHAP output shape: {values.shape}")
    elif values.ndim == 2:
        if values.shape[0] != 1:
            raise ValueError(f"Expected one SHAP row, received shape: {values.shape}")
        values = values[0]
    if values.ndim != 1 or values.shape[0] != feature_count:
        raise ValueError(f"Expected {feature_count} feature impacts, received shape: {values.shape}")
    return values.astype(float)


def _feature_ablation(model, scaled_row):
    """Estimate probability changes by replacing each feature with its scaled mean."""
    full_probability = float(model.predict_proba(scaled_row)[0, 1])
    impacts = []
    for index in range(scaled_row.shape[1]):
        ablated = scaled_row.copy()
        ablated[0, index] = 0.0
        impacts.append(full_probability - float(model.predict_proba(ablated)[0, 1]))
    return np.asarray(impacts, dtype=float)


def explain_risk(target, feature_row, top_k=5):
    """Return signed, probability-scale feature impacts for one disease model."""
    if target not in TARGETS:
        raise ValueError(f"Unsupported risk target: {target}")
    models = load_saved_models()
    feature_names = models["features"]
    ordered_row = feature_row[feature_names]
    scaled_row = np.asarray(models["scaler"].transform(ordered_row), dtype=float)
    model = models[target]
    explainer = _get_explainer(target, model, len(feature_names))
    method = "shap"
    if explainer is not None:
        try:
            impacts = _positive_class_values(explainer.shap_values(scaled_row), len(feature_names))
        except Exception as error:
            logger.warning(
                "SHAP values unavailable for %s (%s: %s); using feature ablation",
                target,
                type(error).__name__,
                error,
            )
            _EXPLAINER_CACHE[target] = None
            explainer = None
    if explainer is None:
        method = "feature_ablation"
        impacts = _feature_ablation(model, scaled_row)

    ranked = sorted(
        zip(feature_names, impacts),
        key=lambda item: abs(float(item[1])),
        reverse=True,
    )
    if top_k is not None:
        ranked = ranked[:max(0, top_k)]
    return [
        {
            "feature": FRIENDLY_NAMES.get(name, name),
            "feature_key": name,
            "impact": round(float(impact), 6),
            "direction": "increases_risk" if impact > 0 else "decreases_risk" if impact < 0 else "neutral",
            "patient_value": float(ordered_row.iloc[0][name]),
            "method": method,
        }
        for name, impact in ranked
    ]


def explain_risks(feature_row, top_k=5):
    """Return ranked explanations for all three trained disease classifiers."""
    return {
        target: explain_risk(target, feature_row, top_k=top_k)
        for target in TARGETS
    }


def compare_feature_impacts(before, after, top_k=5):
    """Rank feature-level explanation changes between two risk assessments."""
    changes = {}
    for target in TARGETS:
        before_by_key = {item["feature_key"]: item for item in before.get(target, [])}
        after_by_key = {item["feature_key"]: item for item in after.get(target, [])}
        rows = []
        for feature_key in before_by_key.keys() | after_by_key.keys():
            before_item = before_by_key.get(feature_key, {})
            after_item = after_by_key.get(feature_key, {})
            before_impact = float(before_item.get("impact", 0.0))
            after_impact = float(after_item.get("impact", 0.0))
            impact_change = after_impact - before_impact
            rows.append({
                "feature": after_item.get("feature", before_item.get("feature", FRIENDLY_NAMES.get(feature_key, feature_key))),
                "feature_key": feature_key,
                "before_impact": round(before_impact, 6),
                "after_impact": round(after_impact, 6),
                "impact_change": round(impact_change, 6),
                "direction": "increases_risk" if impact_change > 0 else "decreases_risk" if impact_change < 0 else "neutral",
                "before_value": before_item.get("patient_value"),
                "after_value": after_item.get("patient_value"),
                "method": after_item.get("method", before_item.get("method", "feature_ablation")),
            })
        changes[target] = sorted(rows, key=lambda item: abs(item["impact_change"]), reverse=True)[:max(0, top_k)]
    return changes
