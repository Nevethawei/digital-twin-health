"""Environment-backed configuration for the WellWish Health Assistant."""

import os


TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()

BOT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BOT_DIR)
SCRATCH_DIR = os.path.join(BACKEND_DIR, "data", "telegram_files")
SESSION_STORE_PATH = os.environ.get(
    "TELEGRAM_SESSION_STORE_PATH",
    os.path.join(BACKEND_DIR, "data", "telegram_sessions.json"),
)
WHISPER_MODEL_SIZE = os.environ.get("WHISPER_MODEL_SIZE", "tiny")

NORMAL_RANGES = {
    "glucose": (70, 140, "mg/dL"),
    "systolic_bp": (90, 130, "mmHg"),
    "diastolic_bp": (60, 85, "mmHg"),
    "cholesterol": (125, 200, "mg/dL"),
    "bmi": (18.5, 25.0, "kg/m²"),
    "insulin": (16, 166, "µU/mL"),
}
