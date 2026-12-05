"""Pydantic v2 request and response models for the digital twin API."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


class Sex(str, Enum):
    female = "female"
    male = "male"
    other = "other"
    unknown = "unknown"


class SmokingStatus(str, Enum):
    never = "never"
    former = "former"
    current = "current"


class RiskBand(str, Enum):
    low = "low"
    moderate = "moderate"
    high = "high"


class RiskCondition(str, Enum):
    cardiovascular = "cardiovascular"
    diabetes = "diabetes"
    hypertension = "hypertension"


class ForecastHorizon(str, Enum):
    days_30 = "30d"
    months_6 = "6m"
    year_1 = "1y"


class ForecastMetricName(str, Enum):
    systolic_bp = "systolic_bp"
    diastolic_bp = "diastolic_bp"
    fasting_glucose = "fasting_glucose"
    hba1c = "hba1c"
    bmi = "bmi"
    weight_kg = "weight_kg"
    resting_heart_rate = "resting_heart_rate"
    cardiovascular_risk = "cardiovascular_risk"
    diabetes_risk = "diabetes_risk"


class PatientCreate(APIModel):
    full_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date
    sex: Sex
    height_cm: float | None = Field(default=None, gt=0, le=300)
    weight_kg: float | None = Field(default=None, gt=0, le=500)


class PatientRead(ORMModel):
    id: int
    full_name: str
    date_of_birth: date
    sex: str
    height_cm: float | None = None
    weight_kg: float | None = None
    created_at: datetime
    updated_at: datetime


class HealthRecordCreate(APIModel):
    patient_id: int
    recorded_at: datetime | None = None
    systolic_bp: float | None = Field(default=None, ge=40, le=300)
    diastolic_bp: float | None = Field(default=None, ge=20, le=200)
    heart_rate: float | None = Field(default=None, ge=20, le=250)
    fasting_glucose: float | None = Field(default=None, ge=0)
    hba1c: float | None = Field(default=None, ge=0, le=25)
    total_cholesterol: float | None = Field(default=None, ge=0)
    hdl: float | None = Field(default=None, ge=0)
    ldl: float | None = Field(default=None, ge=0)
    triglycerides: float | None = Field(default=None, ge=0)
    bmi: float | None = Field(default=None, gt=0, le=100)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    spo2: float | None = Field(default=None, ge=0, le=100)
    source: str | None = Field(default=None, max_length=64)
    notes: str | None = None


class HealthRecordRead(ORMModel):
    id: int
    patient_id: int
    recorded_at: datetime
    systolic_bp: float | None = None
    diastolic_bp: float | None = None
    heart_rate: float | None = None
    fasting_glucose: float | None = None
    hba1c: float | None = None
    total_cholesterol: float | None = None
    hdl: float | None = None
    ldl: float | None = None
    triglycerides: float | None = None
    bmi: float | None = None
    weight_kg: float | None = None
    spo2: float | None = None
    source: str | None = None
    notes: str | None = None
    created_at: datetime


class WearableReadingCreate(APIModel):
    patient_id: int
    recorded_at: datetime | None = None
    steps: int | None = Field(default=None, ge=0)
    heart_rate: float | None = Field(default=None, ge=20, le=250)
    resting_heart_rate: float | None = Field(default=None, ge=20, le=220)
    hrv_ms: float | None = Field(default=None, ge=0)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    spo2: float | None = Field(default=None, ge=0, le=100)
    calories: float | None = Field(default=None, ge=0)
    active_minutes: float | None = Field(default=None, ge=0)
    source: str | None = Field(default=None, max_length=64)


class WearableReadingRead(ORMModel):
    id: int
    patient_id: int
    recorded_at: datetime
    steps: int | None = None
    heart_rate: float | None = None
    resting_heart_rate: float | None = None
    hrv_ms: float | None = None
    sleep_hours: float | None = None
    spo2: float | None = None
    calories: float | None = None
    active_minutes: float | None = None
    source: str | None = None
    created_at: datetime


class LifestyleProfileCreate(APIModel):
    patient_id: int
    smoking_status: SmokingStatus = SmokingStatus.never
    cigarettes_per_day: float | None = Field(default=None, ge=0)
    alcohol_drinks_per_week: float | None = Field(default=None, ge=0)
    exercise_minutes_per_week: float | None = Field(default=None, ge=0)
    diet_score: float | None = Field(default=None, ge=0, le=10)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    stress_level: int | None = Field(default=None, ge=0, le=10)
    recorded_at: datetime | None = None


class LifestyleProfileRead(ORMModel):
    id: int
    patient_id: int
    smoking_status: str
    cigarettes_per_day: float | None = None
    alcohol_drinks_per_week: float | None = None
    exercise_minutes_per_week: float | None = None
    diet_score: float | None = None
    sleep_hours: float | None = None
    stress_level: int | None = None
    recorded_at: datetime
    created_at: datetime


class SymptomNoteCreate(APIModel):
    patient_id: int
    symptom: str = Field(min_length=1, max_length=200)
    severity: int = Field(ge=1, le=10)
    onset_date: date | None = None
    notes: str | None = None
    recorded_at: datetime | None = None


class SymptomNoteRead(ORMModel):
    id: int
    patient_id: int
    symptom: str
    severity: int
    onset_date: date | None = None
    notes: str | None = None
    recorded_at: datetime
    created_at: datetime


class TelegramLinkRead(ORMModel):
    id: int
    patient_id: int
    telegram_user_id: int
    chat_id: int
    username: str | None = None
    is_active: bool
    linked_at: datetime


class RiskScore(APIModel):
    condition: RiskCondition
    probability: float = Field(ge=0, le=1)
    risk_band: RiskBand
    model_version: str
    computed_at: datetime


class RiskScoreSet(APIModel):
    patient_id: int
    scores: list[RiskScore]


class ShapFeature(APIModel):
    feature: str
    feature_value: float | str | None = None
    shap_value: float


class ShapExplanation(APIModel):
    patient_id: int
    condition: RiskCondition
    base_value: float
    output_value: float
    features: list[ShapFeature]
    model_version: str
    computed_at: datetime


class PredictedMetric(APIModel):
    name: ForecastMetricName
    value: float
    lower: float
    upper: float
    unit: str


class HorizonForecast(APIModel):
    horizon: ForecastHorizon
    metrics: list[PredictedMetric]


class ForecastSet(APIModel):
    """Point forecasts at 30 days, 6 months, and 1 year."""

    patient_id: int
    generated_at: datetime
    day_30: HorizonForecast
    month_6: HorizonForecast
    year_1: HorizonForecast

    @model_validator(mode="after")
    def horizons_match_slots(self) -> ForecastSet:
        expected = {
            "day_30": ForecastHorizon.days_30,
            "month_6": ForecastHorizon.months_6,
            "year_1": ForecastHorizon.year_1,
        }
        for slot, horizon in expected.items():
            actual = getattr(self, slot).horizon
            if actual != horizon:
                raise ValueError(f"{slot} must use horizon '{horizon.value}', got '{actual.value}'")
        return self


class WhatIfAdjustments(APIModel):
    systolic_bp: float | None = Field(default=None, ge=40, le=300)
    diastolic_bp: float | None = Field(default=None, ge=20, le=200)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    fasting_glucose: float | None = Field(default=None, ge=0)
    hba1c: float | None = Field(default=None, ge=0, le=25)
    exercise_minutes_per_week: float | None = Field(default=None, ge=0)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    alcohol_drinks_per_week: float | None = Field(default=None, ge=0)
    smoking_status: SmokingStatus | None = None
    stress_level: int | None = Field(default=None, ge=0, le=10)


class WhatIfSimulationCreate(APIModel):
    patient_id: int
    scenario_name: str = Field(min_length=1, max_length=200)
    adjustments: WhatIfAdjustments
    horizons: list[ForecastHorizon] = Field(
        default_factory=lambda: [
            ForecastHorizon.days_30,
            ForecastHorizon.months_6,
            ForecastHorizon.year_1,
        ]
    )


class WhatIfSimulationResult(APIModel):
    patient_id: int
    scenario_name: str
    adjustments: WhatIfAdjustments
    baseline_risks: list[RiskScore]
    scenario_risks: list[RiskScore]
    forecasts: ForecastSet
    generated_at: datetime


class SimulationLogRead(ORMModel):
    id: int
    patient_id: int
    scenario_name: str
    horizons: list[Any]
    changes: dict[str, Any]
    result: dict[str, Any]
    created_at: datetime


class PatientSummary(APIModel):
    patient: PatientRead
    lifestyle: LifestyleProfileRead | None = None
    latest_record: HealthRecordRead | None = None
    latest_wearable: WearableReadingRead | None = None
    recent_notes: list[SymptomNoteRead] = Field(default_factory=list)
    risks: list[RiskScore] = Field(default_factory=list)
    narrative: str
    generated_at: datetime


class FederatedClientMetric(APIModel):
    client_id: str
    num_samples: int = Field(ge=0)
    loss: float
    auc: float | None = Field(default=None, ge=0, le=1)


class FederatedLearningResult(APIModel):
    round_number: int = Field(ge=0)
    num_clients: int = Field(ge=0)
    participating_clients: int = Field(ge=0)
    global_loss: float
    global_auc: float | None = Field(default=None, ge=0, le=1)
    model_version: str
    completed_at: datetime
    clients: list[FederatedClientMetric] = Field(default_factory=list)
