from datetime import datetime
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal


class PatientCreate(BaseModel):
    name: str
    age: int
    gender: str
    weight_kg: float = 70.0
    height_cm: float = 170.0
    existing_conditions: str = ""


class PatientOut(PatientCreate):
    id: int

    class Config:
        from_attributes = True


class TelegramLinkUpsert(BaseModel):
    patient_id: int = Field(gt=0)


class TelegramLinkOut(BaseModel):
    chat_id: str
    patient_id: int

    class Config:
        from_attributes = True


class HealthRecordCreate(BaseModel):
    glucose: float = 100.0
    blood_pressure_sys: float = 120.0
    blood_pressure_dia: float = 80.0
    cholesterol: float = 190.0
    bmi: float = 24.0
    insulin: float = 80.0
    ecg_result: str = "normal"


class WearableCreate(BaseModel):
    heart_rate: float = 72.0
    spo2: float = 98.0
    steps: int = 4000
    sleep_hours: float = 7.0
    calories: float = 1800.0


class LifestyleUpdate(BaseModel):
    smoking: str = "never"
    alcohol: str = "never"
    exercise_level: str = "moderate"
    diet_quality: str = "average"
    stress_level: int = 5


class SimulationRequest(BaseModel):
    """
    What-if scenario the doctor wants to simulate on the digital twin.
    Any field left as None means 'keep current value'.
    """
    glucose_delta: Optional[float] = None
    bp_sys_delta: Optional[float] = None
    bp_dia_delta: Optional[float] = None
    cholesterol_delta: Optional[float] = None
    bmi_delta: Optional[float] = None
    medication_change: Optional[str] = None       # e.g. "reduce_insulin", "increase_bp_med"
    smoking_change: Optional[str] = None           # e.g. "quit"
    exercise_change: Optional[str] = None          # e.g. "active"
    exercise_days: Optional[int] = Field(None, ge=0, le=7)
    sleep_hours: Optional[float] = Field(None, ge=0, le=24)
    stress_delta: Optional[float] = Field(None, ge=-9, le=9)
    horizon_label: str = "6 months"


class FeatureImpact(BaseModel):
    feature: str
    feature_key: str
    impact: float
    direction: Literal["increases_risk", "decreases_risk", "neutral"]
    patient_value: Any
    method: Literal["shap", "feature_ablation"]


class FeatureImpactChange(BaseModel):
    feature: str
    feature_key: str
    before_impact: float
    after_impact: float
    impact_change: float
    direction: Literal["increases_risk", "decreases_risk", "neutral"]
    before_value: Optional[Any] = None
    after_value: Optional[Any] = None
    method: Literal["shap", "feature_ablation"]


class RiskScores(BaseModel):
    diabetes_risk: float
    heart_disease_risk: float
    stroke_risk: float
    overall_risk_band: str
    feature_explanations: Dict[str, List[FeatureImpact]] = Field(default_factory=dict)


class SimulationResult(BaseModel):
    horizon: str
    actions_applied: List[str]
    baseline_risk: RiskScores
    simulated_risk: RiskScores
    deltas: Dict[str, float]
    feature_impact_changes: Dict[str, List[FeatureImpactChange]]


class ExplanationOut(BaseModel):
    top_factors: List[Dict[str, Any]]


class ForecastPoint(BaseModel):
    horizon: str
    diabetes_risk: float
    heart_disease_risk: float
    stroke_risk: float


class SymptomNoteCreate(BaseModel):
    source: str = "text"   # text | voice | report_image | report_pdf | doctor
    content: str


class SymptomNoteOut(SymptomNoteCreate):
    id: int
    patient_id: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DigitalTwinState(BaseModel):
    patient: PatientOut
    latest_record: Optional[Dict[str, Any]]
    latest_wearable: Optional[Dict[str, Any]]
    lifestyle: Optional[Dict[str, Any]]
    risk: RiskScores
    twin_health_index: float
    status_color: str


class TwinParameters(BaseModel):
    age: int = Field(ge=0, le=120)
    gender: str
    bmi: float = Field(ge=0)
    glucose: float = Field(ge=0)
    bp_sys: float = Field(ge=0)
    bp_dia: float = Field(ge=0)
    cholesterol: float = Field(ge=0)
    smoking: Literal["never", "occasional", "regular"] = "never"
    alcohol: Literal["never", "occasional", "regular"] = "never"
    exercise: Literal["sedentary", "moderate", "active"] = "moderate"
    stress: int = Field(ge=1, le=10)
    family_history: bool = False
    heart_rate: float = Field(ge=0)
    spo2: float = Field(ge=0, le=100)


class TwinParameterOverrides(BaseModel):
    age: Optional[int] = Field(None, ge=0, le=120)
    gender: Optional[str] = None
    bmi: Optional[float] = Field(None, ge=0)
    glucose: Optional[float] = Field(None, ge=0)
    bp_sys: Optional[float] = Field(None, ge=0)
    bp_dia: Optional[float] = Field(None, ge=0)
    cholesterol: Optional[float] = Field(None, ge=0)
    smoking: Optional[Literal["never", "occasional", "regular"]] = None
    alcohol: Optional[Literal["never", "occasional", "regular"]] = None
    exercise: Optional[Literal["sedentary", "moderate", "active"]] = None
    stress: Optional[int] = Field(None, ge=1, le=10)
    family_history: Optional[bool] = None
    heart_rate: Optional[float] = Field(None, ge=0)
    spo2: Optional[float] = Field(None, ge=0, le=100)


class PatientTwinStateUpsert(BaseModel):
    baseline: Optional[TwinParameters] = None
    current: Optional[TwinParameterOverrides] = None


class PatientTwinState(BaseModel):
    id: int
    patient_id: int
    baseline: TwinParameters
    current: TwinParameters
    created_at: datetime

    class Config:
        from_attributes = True


class TwinSimulationRequest(BaseModel):
    overrides: TwinParameterOverrides
    horizon_label: str = "what-if"


class TwinRiskAssessment(RiskScores):
    risk_levels: Dict[str, str]


class TwinSimulation(BaseModel):
    id: int
    patient_id: int
    horizon_label: str
    overrides: Dict[str, Any]
    before_parameters: TwinParameters
    after_parameters: TwinParameters
    before: TwinRiskAssessment
    after: TwinRiskAssessment
    probability_changes: Dict[str, float]
    risk_level_changes: Dict[str, Dict[str, str]]
    feature_impact_changes: Dict[str, List[FeatureImpactChange]] = Field(default_factory=dict)
    created_at: datetime

    class Config:
        from_attributes = True
