"""
Trains the three risk-prediction models that power the Digital Twin:
  - Diabetes risk
  - Heart disease risk
  - Stroke risk

Each is a GradientBoostingClassifier (good accuracy + SHAP-friendly).
Run directly:  python ml/train_models.py
"""
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import joblib
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from ml.data_gen import load_or_generate

FEATURES = [
    "age", "gender", "bmi", "glucose", "bp_sys", "bp_dia", "cholesterol",
    "smoking", "alcohol", "exercise", "stress", "family_history",
    "heart_rate", "spo2",
]
TARGETS = ["diabetes", "heart_disease", "stroke"]

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")


def train_all():
    os.makedirs(MODEL_DIR, exist_ok=True)
    df = load_or_generate()
    X = df[FEATURES]

    scaler = StandardScaler().fit(X)
    joblib.dump(scaler, os.path.join(MODEL_DIR, "scaler.joblib"))
    joblib.dump(FEATURES, os.path.join(MODEL_DIR, "features.joblib"))

    Xs = scaler.transform(X)

    for target in TARGETS:
        y = df[target]
        X_train, X_test, y_train, y_test = train_test_split(
            Xs, y, test_size=0.2, random_state=42, stratify=y
        )
        clf = GradientBoostingClassifier(
            n_estimators=150, max_depth=3, learning_rate=0.08, random_state=42
        )
        clf.fit(X_train, y_train)
        auc = roc_auc_score(y_test, clf.predict_proba(X_test)[:, 1])
        print(f"[{target}] test AUC = {auc:.3f}")
        joblib.dump(clf, os.path.join(MODEL_DIR, f"{target}_model.joblib"))

    print("All models trained and saved to", MODEL_DIR)


if __name__ == "__main__":
    train_all()
