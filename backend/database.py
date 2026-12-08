"""
Database layer for the AI Digital Twin platform.
Uses SQLite via SQLAlchemy so the whole project runs with zero external
database setup - perfect for a student / IEEE demo project.
"""
import os

from sqlalchemy import (
    create_engine, Column, Integer, String, Float, DateTime, ForeignKey, JSON, inspect, text
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from datetime import datetime

DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "digital_twin.db")
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String, nullable=False)
    weight_kg = Column(Float, default=70.0)
    height_cm = Column(Float, default=170.0)
    existing_conditions = Column(String, default="")  # comma separated
    created_at = Column(DateTime, default=datetime.utcnow)

    records = relationship("HealthRecord", back_populates="patient", cascade="all, delete-orphan")
    wearables = relationship("WearableReading", back_populates="patient", cascade="all, delete-orphan")
    lifestyle = relationship("LifestyleProfile", back_populates="patient", uselist=False, cascade="all, delete-orphan")
    simulations = relationship("SimulationLog", back_populates="patient", cascade="all, delete-orphan")
    twin_states = relationship("PatientTwinStateSnapshot", back_populates="patient", cascade="all, delete-orphan")
    twin_simulation_runs = relationship("TwinSimulationRun", back_populates="patient", cascade="all, delete-orphan")


class HealthRecord(Base):
    __tablename__ = "health_records"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    glucose = Column(Float, default=100.0)
    blood_pressure_sys = Column(Float, default=120.0)
    blood_pressure_dia = Column(Float, default=80.0)
    cholesterol = Column(Float, default=190.0)
    bmi = Column(Float, default=24.0)
    insulin = Column(Float, default=80.0)
    ecg_result = Column(String, default="normal")
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="records")


class WearableReading(Base):
    __tablename__ = "wearable_readings"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    heart_rate = Column(Float, default=72.0)
    spo2 = Column(Float, default=98.0)
    steps = Column(Integer, default=4000)
    sleep_hours = Column(Float, default=7.0)
    calories = Column(Float, default=1800.0)
    timestamp = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="wearables")


class LifestyleProfile(Base):
    __tablename__ = "lifestyle_profiles"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    smoking = Column(String, default="never")       # never, occasional, regular
    alcohol = Column(String, default="never")        # never, occasional, regular
    exercise_level = Column(String, default="moderate")  # sedentary, moderate, active
    diet_quality = Column(String, default="average")     # poor, average, good
    stress_level = Column(Integer, default=5)             # 1-10

    patient = relationship("Patient", back_populates="lifestyle")


class SimulationLog(Base):
    __tablename__ = "simulation_logs"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    scenario = Column(JSON)
    result = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="simulations")


class PatientTwinStateSnapshot(Base):
    __tablename__ = "patient_twin_state_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    baseline = Column(JSON, nullable=False)
    current = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    patient = relationship("Patient", back_populates="twin_states")


class TwinSimulationRun(Base):
    __tablename__ = "twin_simulation_runs"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False, index=True)
    horizon_label = Column(String, nullable=False)
    overrides = Column(JSON, nullable=False)
    before_parameters = Column(JSON, nullable=False)
    after_parameters = Column(JSON, nullable=False)
    before_risk = Column(JSON, nullable=False)
    after_risk = Column(JSON, nullable=False)
    probability_changes = Column(JSON, nullable=False)
    risk_level_changes = Column(JSON, nullable=False)
    feature_impact_changes = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    patient = relationship("Patient", back_populates="twin_simulation_runs")


class SymptomNote(Base):
    """
    Free-text / voice-transcribed / report-derived notes captured from the
    Telegram companion bot. Lets whatever a patient tells the bot show up
    in the doctor dashboard against the same patient record.
    """
    __tablename__ = "symptom_notes"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    source = Column(String, default="text")   # text | voice | report_image | report_pdf
    content = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient")


class TelegramLink(Base):
    """Maps a Telegram chat to a patient record in this system."""
    __tablename__ = "telegram_links"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String, unique=True, index=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient")


def init_db():
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("twin_simulation_runs")}
    if "feature_impact_changes" not in columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE twin_simulation_runs ADD COLUMN feature_impact_changes JSON"
            ))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
