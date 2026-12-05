"""Synthetic health, wearable, and lifestyle rows with correlated disease labels.

Clinical values use common units: blood pressure in mmHg, glucose and lipids in
mg/dL, HbA1c in percent, and heart-rate variability in milliseconds.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FEATURE_COLUMNS: list[str] = [
    "age",
    "sex_male",
    "height_cm",
    "weight_kg",
    "bmi",
    "systolic_bp",
    "diastolic_bp",
    "heart_rate",
    "resting_heart_rate",
    "hrv_ms",
    "spo2",
    "fasting_glucose",
    "hba1c",
    "total_cholesterol",
    "hdl",
    "ldl",
    "triglycerides",
    "steps",
    "active_minutes",
    "calories",
    "wearable_sleep_hours",
    "cigarettes_per_day",
    "alcohol_drinks_per_week",
    "exercise_minutes_per_week",
    "diet_score",
    "sleep_hours",
    "stress_level",
    "smoking_code",
]

TARGET_COLUMNS: list[str] = ["diabetes", "heart_disease", "stroke"]


def _sigmoid(values: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-values))


def generate_dataset(n: int = 5000, seed: int = 42) -> pd.DataFrame:
    """Return one row per patient, joining health, wearable, and lifestyle fields."""
    if n < 1:
        raise ValueError("n must be at least 1")

    rng = np.random.default_rng(seed)
    unhealthy = rng.normal(0.0, 1.0, n)
    age = np.clip(rng.normal(54.0, 14.0, n) + unhealthy * 1.5, 18.0, 95.0)
    sex_male = rng.binomial(1, 0.48, n).astype(float)

    smoking_score = unhealthy * 0.7 + rng.normal(0.0, 1.0, n)
    smoking_code = np.where(smoking_score > 0.85, 2, np.where(smoking_score > -0.1, 1, 0)).astype(int)
    smoking_status = np.where(smoking_code == 2, "current", np.where(smoking_code == 1, "former", "never"))
    cigarettes_per_day = np.clip(
        np.where(smoking_code == 2, rng.normal(12.0, 6.0, n) + np.maximum(unhealthy, 0) * 2.0, 0.0),
        0.0,
        40.0,
    )

    exercise_minutes_per_week = np.clip(170.0 - unhealthy * 45.0 - (age - 50.0) * 0.6 + rng.normal(0.0, 45.0, n), 0.0, 600.0)
    steps = np.clip(7500.0 - unhealthy * 1400.0 + exercise_minutes_per_week * 6.0 + rng.normal(0.0, 1200.0, n), 200.0, 25000.0)
    active_minutes = np.clip(exercise_minutes_per_week / 7.0 + rng.normal(0.0, 8.0, n), 0.0, 240.0)
    diet_score = np.clip(6.4 - unhealthy * 1.1 + rng.normal(0.0, 1.1, n), 0.0, 10.0)
    sleep_hours = np.clip(7.1 - np.abs(unhealthy) * 0.35 + rng.normal(0.0, 0.7, n), 3.0, 11.0)
    wearable_sleep_hours = np.clip(sleep_hours + rng.normal(0.0, 0.35, n), 2.5, 12.0)
    stress_level = np.clip(np.rint(4.0 + unhealthy * 1.2 + rng.normal(0.0, 1.4, n)), 0.0, 10.0)
    alcohol_drinks_per_week = np.clip(rng.lognormal(1.1, 0.55, n) + np.maximum(unhealthy, 0.0) * 1.4, 0.0, 40.0)

    height_cm = np.clip(rng.normal(np.where(sex_male == 1.0, 176.0, 163.0), 7.0), 145.0, 205.0)
    bmi = np.clip(24.5 + unhealthy * 2.4 + (age - 40.0) * 0.04 + rng.normal(0.0, 2.6, n), 16.0, 48.0)
    weight_kg = bmi * (height_cm / 100.0) ** 2

    systolic_bp = np.clip(
        116.0 + (age - 40.0) * 0.45 + unhealthy * 6.0 + (bmi - 25.0) * 0.45 + (smoking_code == 2) * 4.0 + rng.normal(0.0, 9.0, n),
        90.0,
        210.0,
    )
    diastolic_bp = np.clip(68.0 + (systolic_bp - 120.0) * 0.38 + rng.normal(0.0, 5.5, n), 50.0, 130.0)
    resting_heart_rate = np.clip(66.0 + unhealthy * 3.0 - exercise_minutes_per_week * 0.018 + rng.normal(0.0, 5.5, n), 42.0, 115.0)
    heart_rate = np.clip(resting_heart_rate + rng.normal(8.0, 4.0, n), 48.0, 150.0)
    hrv_ms = np.clip(58.0 - (age - 40.0) * 0.35 - unhealthy * 4.0 + exercise_minutes_per_week * 0.02 + rng.normal(0.0, 7.0, n), 8.0, 120.0)
    spo2 = np.clip(98.0 - np.maximum(bmi - 32.0, 0.0) * 0.18 - np.maximum(unhealthy, 0.0) * 0.25 + rng.normal(0.0, 0.55, n), 88.0, 100.0)
    calories = np.clip(1400.0 + steps * 0.035 + active_minutes * 3.5 + sex_male * 200.0 + rng.normal(0.0, 80.0, n), 800.0, 4500.0)

    hdl = np.clip(
        56.0 - unhealthy * 5.0 - sex_male * 6.0 - (smoking_code == 2) * 4.0 + exercise_minutes_per_week * 0.012 + rng.normal(0.0, 7.0, n),
        20.0,
        110.0,
    )
    ldl = np.clip(108.0 + unhealthy * 14.0 + (age - 40.0) * 0.35 - diet_score * 2.2 + rng.normal(0.0, 16.0, n), 40.0, 280.0)
    triglycerides = np.clip(115.0 + unhealthy * 22.0 + (bmi - 25.0) * 3.2 - hdl * 0.35 + rng.normal(0.0, 22.0, n), 40.0, 520.0)
    total_cholesterol = np.clip(ldl + hdl + triglycerides / 5.0 + rng.normal(0.0, 4.0, n), 100.0, 420.0)

    fasting_glucose = np.clip(
        92.0
        + (bmi - 25.0) * 1.6
        + (age - 45.0) * 0.25
        + (5.5 - diet_score) * 3.5
        + (160.0 - exercise_minutes_per_week) * 0.04
        + unhealthy * 8.0
        + rng.normal(0.0, 12.0, n),
        65.0,
        320.0,
    )
    hba1c = np.clip(5.15 + (fasting_glucose - 90.0) * 0.016 + rng.normal(0.0, 0.28, n), 4.2, 14.0)

    diabetes_probability = np.clip(
        _sigmoid(
            -1.7
            + (fasting_glucose - 100.0) * 0.022
            + (hba1c - 5.6) * 0.55
            + (bmi - 27.0) * 0.05
            + (age - 50.0) * 0.015
            + (smoking_code == 2) * 0.2
            + (diet_score - 6.0) * -0.08
        ),
        0.02,
        0.95,
    )
    diabetes = rng.binomial(1, diabetes_probability).astype(int)

    heart_probability = np.clip(
        _sigmoid(
            -3.1
            + (age - 50.0) * 0.042
            + sex_male * 0.45
            + (systolic_bp - 120.0) * 0.028
            + (ldl - 100.0) * 0.012
            + (55.0 - hdl) * 0.02
            + (smoking_code == 2) * 0.65
            + diabetes * 0.7
            + (resting_heart_rate - 70.0) * 0.02
            + (45.0 - hrv_ms) * 0.012
            + (exercise_minutes_per_week - 150.0) * -0.002
        ),
        0.02,
        0.92,
    )
    heart_disease = rng.binomial(1, heart_probability).astype(int)

    stroke_probability = np.clip(
        _sigmoid(
            -3.9
            + (age - 58.0) * 0.05
            + (systolic_bp - 128.0) * 0.032
            + diabetes * 0.55
            + heart_disease * 0.75
            + (smoking_code == 2) * 0.5
            + (stress_level - 4.0) * 0.08
            + (resting_heart_rate - 72.0) * 0.015
            + sex_male * 0.15
        ),
        0.01,
        0.85,
    )
    stroke = rng.binomial(1, stroke_probability).astype(int)

    frame = pd.DataFrame(
        {
            "patient_id": np.arange(1, n + 1),
            "age": np.round(age, 1),
            "sex": np.where(sex_male == 1.0, "male", "female"),
            "sex_male": sex_male.astype(int),
            "height_cm": np.round(height_cm, 1),
            "weight_kg": np.round(weight_kg, 1),
            "bmi": np.round(bmi, 2),
            "systolic_bp": np.round(systolic_bp, 1),
            "diastolic_bp": np.round(diastolic_bp, 1),
            "heart_rate": np.round(heart_rate, 1),
            "resting_heart_rate": np.round(resting_heart_rate, 1),
            "hrv_ms": np.round(hrv_ms, 1),
            "spo2": np.round(spo2, 1),
            "fasting_glucose": np.round(fasting_glucose, 1),
            "hba1c": np.round(hba1c, 2),
            "total_cholesterol": np.round(total_cholesterol, 1),
            "hdl": np.round(hdl, 1),
            "ldl": np.round(ldl, 1),
            "triglycerides": np.round(triglycerides, 1),
            "steps": np.rint(steps).astype(int),
            "active_minutes": np.round(active_minutes, 1),
            "calories": np.round(calories, 1),
            "wearable_sleep_hours": np.round(wearable_sleep_hours, 2),
            "smoking_status": smoking_status,
            "smoking_code": smoking_code,
            "cigarettes_per_day": np.round(cigarettes_per_day, 1),
            "alcohol_drinks_per_week": np.round(alcohol_drinks_per_week, 1),
            "exercise_minutes_per_week": np.round(exercise_minutes_per_week, 1),
            "diet_score": np.round(diet_score, 2),
            "sleep_hours": np.round(sleep_hours, 2),
            "stress_level": stress_level.astype(int),
            "diabetes": diabetes,
            "heart_disease": heart_disease,
            "stroke": stroke,
        }
    )
    return frame


def generate_source_tables(n: int = 5000, seed: int = 42) -> dict[str, pd.DataFrame]:
    """Split a generated cohort into health, wearable, and lifestyle tables."""
    cohort = generate_dataset(n=n, seed=seed)
    health = cohort[
        [
            "patient_id",
            "age",
            "sex",
            "height_cm",
            "weight_kg",
            "bmi",
            "systolic_bp",
            "diastolic_bp",
            "heart_rate",
            "spo2",
            "fasting_glucose",
            "hba1c",
            "total_cholesterol",
            "hdl",
            "ldl",
            "triglycerides",
            "diabetes",
            "heart_disease",
            "stroke",
        ]
    ].copy()
    wearable = cohort[
        [
            "patient_id",
            "steps",
            "heart_rate",
            "resting_heart_rate",
            "hrv_ms",
            "wearable_sleep_hours",
            "spo2",
            "calories",
            "active_minutes",
        ]
    ].rename(columns={"wearable_sleep_hours": "sleep_hours"})
    lifestyle = cohort[
        [
            "patient_id",
            "smoking_status",
            "cigarettes_per_day",
            "alcohol_drinks_per_week",
            "exercise_minutes_per_week",
            "diet_score",
            "sleep_hours",
            "stress_level",
        ]
    ].copy()
    return {"health": health, "wearable": wearable, "lifestyle": lifestyle}


def main() -> None:
    cohort = generate_dataset()
    print(f"rows={len(cohort)}")
    print(cohort[TARGET_COLUMNS].mean().round(3).to_string())


if __name__ == "__main__":
    main()
