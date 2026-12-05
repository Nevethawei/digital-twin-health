"""Train diabetes, heart-disease, and stroke risk classifiers."""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_gen import FEATURE_COLUMNS, TARGET_COLUMNS, generate_dataset

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
MODEL_FILES = {
    "diabetes": "diabetes_model.joblib",
    "heart_disease": "heart_disease_model.joblib",
    "stroke": "stroke_model.joblib",
}


def train(n: int = 6000, seed: int = 42) -> None:
    cohort = generate_dataset(n=n, seed=seed)
    features = cohort[FEATURE_COLUMNS]
    targets = cohort[TARGET_COLUMNS]

    x_train, x_test, y_train, y_test = train_test_split(
        features,
        targets,
        test_size=0.2,
        random_state=seed,
        stratify=targets["diabetes"],
    )

    scaler = StandardScaler()
    x_train_scaled = scaler.fit_transform(x_train)
    x_test_scaled = scaler.transform(x_test)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    models: dict[str, GradientBoostingClassifier] = {}
    for target in TARGET_COLUMNS:
        model = GradientBoostingClassifier(
            n_estimators=120,
            learning_rate=0.08,
            max_depth=3,
            subsample=0.8,
            random_state=seed,
        )
        model.fit(x_train_scaled, y_train[target])
        probabilities = model.predict_proba(x_test_scaled)[:, 1]
        predictions = model.predict(x_test_scaled)
        accuracy = accuracy_score(y_test[target], predictions)
        roc_auc = roc_auc_score(y_test[target], probabilities)
        print(f"{target}: accuracy={accuracy:.3f} roc_auc={roc_auc:.3f}")
        joblib.dump(model, MODELS_DIR / MODEL_FILES[target])
        models[target] = model

    joblib.dump(scaler, MODELS_DIR / "scaler.joblib")
    joblib.dump(FEATURE_COLUMNS, MODELS_DIR / "features.joblib")
    del models


if __name__ == "__main__":
    train()
