"""
Generates a realistic SYNTHETIC clinical dataset for demo/training purposes.

Why synthetic instead of downloading UCI/Pima/MIMIC-IV directly?
- Keeps the project 100% offline-runnable the moment you unzip it (no dataset
  download step, no broken links, no licensing friction for a student demo).
- The generation logic mirrors the well-known statistical relationships in the
  UCI Heart Disease dataset, the Pima Indians Diabetes dataset, and general
  stroke-risk literature (age, BMI, glucose, blood pressure, cholesterol,
  smoking, and activity level driving risk).

To use a REAL dataset instead (recommended before an IEEE submission):
  1. Download Pima Indians Diabetes / UCI Heart Disease / MIMIC-IV extracts.
  2. Drop the CSVs into backend/data/.
  3. Point `load_or_generate()` at those files instead of `_synthesize()`.
"""
import numpy as np
import pandas as pd
import os

RNG_SEED = 42
DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DATA_PATH = os.path.join(DATA_DIR, "synthetic_clinical_data.csv")


def _synthesize(n=4000, seed=RNG_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    age = rng.integers(18, 90, n)
    gender = rng.integers(0, 2, n)  # 0 female, 1 male
    bmi = np.clip(rng.normal(26, 5, n), 15, 50)
    glucose = np.clip(rng.normal(100, 25, n) + (age - 40) * 0.15, 60, 300)
    bp_sys = np.clip(rng.normal(122, 16, n) + (age - 40) * 0.25, 85, 220)
    bp_dia = np.clip(rng.normal(80, 10, n) + (age - 40) * 0.1, 50, 140)
    cholesterol = np.clip(rng.normal(195, 35, n) + (age - 40) * 0.3, 100, 400)
    smoking = rng.choice([0, 1, 2], n, p=[0.6, 0.2, 0.2])   # never/occasional/regular
    alcohol = rng.choice([0, 1, 2], n, p=[0.5, 0.3, 0.2])
    exercise = rng.choice([0, 1, 2], n, p=[0.3, 0.45, 0.25])  # sedentary/moderate/active
    stress = rng.integers(1, 11, n)
    family_history = rng.integers(0, 2, n)
    heart_rate = np.clip(rng.normal(75, 10, n) - exercise * 2, 45, 130)
    spo2 = np.clip(rng.normal(97, 1.5, n), 88, 100)

    # ---- Diabetes risk (logistic combination) ----
    diabetes_logit = (
        -9.0
        + 0.045 * glucose
        + 0.09 * bmi
        + 0.02 * age
        + 0.35 * family_history
        - 0.4 * (exercise == 2)
        + 0.3 * (diet := rng.choice([0, 1, 2], n, p=[0.3, 0.4, 0.3]) == 0)  # poor diet
    )
    diabetes_prob = 1 / (1 + np.exp(-diabetes_logit))
    diabetes = rng.binomial(1, diabetes_prob)

    # ---- Heart disease risk ----
    heart_logit = (
        -8.5
        + 0.03 * age
        + 0.02 * cholesterol
        + 0.025 * bp_sys
        + 0.5 * (smoking == 2)
        + 0.25 * (smoking == 1)
        + 0.4 * family_history
        + 0.35 * gender
        - 0.35 * (exercise == 2)
        + 0.06 * bmi
    )
    heart_prob = 1 / (1 + np.exp(-heart_logit))
    heart_disease = rng.binomial(1, heart_prob)

    # ---- Stroke risk ----
    stroke_logit = (
        -10.0
        + 0.05 * age
        + 0.02 * bp_sys
        + 0.45 * (smoking == 2)
        + 0.35 * diabetes
        + 0.3 * heart_disease
        + 0.04 * stress
    )
    stroke_prob = 1 / (1 + np.exp(-stroke_logit))
    stroke = rng.binomial(1, stroke_prob)

    df = pd.DataFrame({
        "age": age, "gender": gender, "bmi": bmi, "glucose": glucose,
        "bp_sys": bp_sys, "bp_dia": bp_dia, "cholesterol": cholesterol,
        "smoking": smoking, "alcohol": alcohol, "exercise": exercise,
        "stress": stress, "family_history": family_history,
        "heart_rate": heart_rate, "spo2": spo2,
        "diabetes": diabetes, "heart_disease": heart_disease, "stroke": stroke,
    })
    return df


def load_or_generate() -> pd.DataFrame:
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(DATA_PATH):
        return pd.read_csv(DATA_PATH)
    df = _synthesize()
    df.to_csv(DATA_PATH, index=False)
    return df


if __name__ == "__main__":
    d = load_or_generate()
    print(d.head())
    print(d[["diabetes", "heart_disease", "stroke"]].mean())
