"""Backward-compatible prediction exports."""

try:
    from ..predict import (
        build_feature_row,
        generate_predictions,
        load_saved_models,
        models_available,
        predict_latest_risk,
        predict_patient,
        predict_risks,
    )
except ImportError:
    from predict import (
        build_feature_row,
        generate_predictions,
        load_saved_models,
        models_available,
        predict_latest_risk,
        predict_patient,
        predict_risks,
    )
