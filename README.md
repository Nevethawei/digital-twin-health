# AI-Powered Digital Twin for Patients

A software-only, fully working implementation of a **virtual patient (digital twin)** system:
doctors can simulate treatments and lifestyle changes on an AI model of the patient
*before* applying them for real — with explainable predictions, multi-horizon
forecasting, and centralized disease-risk predictions.

Built to go beyond the "monitoring dashboard" version of this idea that most
existing digital-twin papers stop at.

---

## What makes this build different (IEEE novelty features)

| # | Feature | Where it lives |
|---|---------|-----------------|
| 1 | **Risk explainability** — SHAP probability contributions for all three disease models, with per-feature ablation fallback when an estimator is unsupported | `backend/ml/explain.py` |
| 2 | **GenAI-style plain-language health summary** (offline template, upgradeable to Claude API) | `backend/ml/genai_summary.py` |
| 3 | **Persistent patient twin state and what-if simulator** — timestamped state/run history with before/after disease-risk and feature-impact comparisons | `backend/main.py`, `backend/database.py` |
| 4 | **Centralized model inference** — the latest saved patient record is assembled and scored by the three trained classifiers | `backend/predict.py` |
| 5 | **Multi-horizon risk forecasting** — 30 days / 6 months / 1 year projections | `backend/ml/forecast.py` |
| 6 | **Twin Health Index** — single composite score + color-coded avatar for at-a-glance status | `backend/main.py` → `/digital-twin` |

All six were called out explicitly as gaps in existing digital-twin literature —
most systems focus on a single disease, use expensive clinical infrastructure,
or don't combine explainability + simulation + wearables in one place.

The patient twin API supports `PUT`/`GET /api/patients/{id}/twin-state`,
`GET /api/patients/{id}/twin-state/history`, `POST /api/patients/{id}/twin-simulations`,
and `GET /api/patients/{id}/twin-simulations`. State updates and simulated runs
are stored separately in `backend/digital_twin.db`; simulations never update the
patient's saved twin state.

---

## Architecture

```
Patient → Health Records / Wearable / Lifestyle
              │
              ▼
      Data Collection (FastAPI REST API)
              │
              ▼
      Feature Assembly (ml/predict.py)
              │
              ▼
  ┌───────────┼─────────────┬───────────────┐
  ▼           ▼              ▼               ▼
Risk Models  SHAP Explainer  What-If Sim   Forecast Engine
(GradientBoosting)
  │           │              │               │
  └───────────┴──────────────┴───────────────┘
                              │
                              ▼
                      Doctor Dashboard (frontend/)
```

- **Backend**: Python, FastAPI, SQLAlchemy (SQLite — zero setup), scikit-learn, SHAP
- **Frontend**: Plain HTML/CSS/JS + Chart.js (no build step, no npm required)
- **ML**: GradientBoostingClassifier per disease (diabetes / heart disease / stroke),
  trained on a statistically realistic **synthetic** dataset that mirrors the
  known relationships in UCI Heart Disease / Pima Diabetes / stroke-risk literature
  (see `backend/ml/data_gen.py` for exactly how, and how to swap in a real dataset)

---

## Quick Start (VS Code)

### 1. Open the folder
Open `digital-twin-health/` in VS Code.

### 2. Create a virtual environment (recommended)
```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Train the ML models (one-time, ~10 seconds)
```bash
python ml/train_models.py
```
This generates the synthetic training dataset and trains + saves the three
risk models into `backend/models/`.

### 5. Run the server
```bash
uvicorn main:app --reload --port 8000
```

### 6. Open the app
Go to **http://127.0.0.1:8000/** in your browser. That's it — one server, no
separate frontend build step.

---

## Using the app

1. Click **+ New Patient** and register a patient.
2. Fill in **Health Records**, **Wearable**, and **Lifestyle** tabs and save each —
   the Digital Twin updates live.
3. Check the **Explainable AI** panel to see which factors are driving risk.
4. Use the **What-If Simulator** to test a medicine or lifestyle change and see
   the predicted risk shift immediately, without touching real patient data.
5. View the **Multi-Horizon Forecast** to see projected risk trends.

---

## WellWish Health Assistant (Telegram)

The patient-facing bot talks to the same backend as the dashboard through its
HTTP API only. Chat-to-patient links are synchronized to the backend and cached
in a local JSON file.

| Function | Command / trigger | What it does |
|---|---|---|
| Link a chat to a patient | `/link <patient_id>` | Connects this Telegram chat to a patient record |
| Select a different patient | `/select <patient_id>` | Replaces the patient linked to this chat |
| Health summary | `/summary` | Plain-language digital twin report, sent as text |
| Risk scores and drivers | `/risk` | Diabetes / heart disease / stroke estimates, top drivers, and risk-threshold alerts |
| Explain one risk | `/explain [diabetes\|heart_disease\|stroke]` | Shows top contributing features for a disease |
| View or save readings | `/vitals` or `/vitals glucose=130 bp_sys=125` | Shows saved twin readings; submitted values update the clinical record and twin snapshot |
| What-if simulation | `/whatif glucose=130 exercise=active` | Compares before/after risks and feature drivers without changing saved patient state |
| Twin history | `/history` | Shows recent saved state snapshots and simulation runs |
| Forecast | `/forecast` | 30-day / 6-month / 1-year projected risk |
| Twin snapshot | `/digitaltwin` | Twin Health Index + status |
| Free text | any message | Logged as a symptom note against the patient |
| Voice note | send a voice message | Transcribed locally (Whisper), logged as a note, followed by a text reply and generic spoken notification |
| Photo of a lab report | send a photo | OCR reads it, flags out-of-range values, can auto-update the health record |
| PDF lab report | send a PDF document | Same as above, extracted via `pdfplumber` |
| Image with no readable lab text | send a photo | Clear fallback to provide a more readable report; patient images are not sent to external vision services |

### Setup

Run the API server in one terminal first, from `backend/`:

```bash
uvicorn main:app --reload --port 8000
```

In a second terminal, install the backend dependencies and configure the bot
token issued by Telegram's [@BotFather](https://t.me/BotFather). The bot is
optional and uses the same Python environment as the API:

```bash
cd backend
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS/Linux:
source venv/bin/activate
pip install -r requirements.txt
```

Set the environment variables and start the bot from `backend/`.

macOS / Linux:

```bash
export TELEGRAM_BOT_TOKEN=your_token_here
# Optional when the API is not at its default address:
export API_BASE_URL=http://127.0.0.1:8000
python -m telegram_bot.run_bot
```

Windows PowerShell:

```powershell
$env:TELEGRAM_BOT_TOKEN="your_token_here"
# Optional when the API is not at its default address:
$env:API_BASE_URL="http://127.0.0.1:8000"
python -m telegram_bot.run_bot
```

`API_BASE_URL` defaults to `http://127.0.0.1:8000`.

The chat-to-patient link is stored in the backend database and cached at
`backend/data/telegram_sessions.json`. To change the local cache location, set
`TELEGRAM_SESSION_STORE_PATH` before starting the bot. Patient IDs should be
provided by the care team; `/link` and `/select` both replace the active link
for the current Telegram chat.

Message the bot and use `/start` for the available commands. For example:

```text
/link 12
/vitals glucose=132 bp_sys=128 bp_dia=82 heart_rate=72 spo2=98
/risk
/whatif glucose=110 exercise=active
/history
```

`/vitals` appends readings to the patient's health/wearable records and saves a
corresponding twin-state snapshot; the model-risk response highlights high
thresholds and notable changes. `/whatif` only creates a simulation history
entry and never updates the saved readings or twin state. Both outputs are
informational, not a diagnosis.

Voice transcription requires **ffmpeg** (for example, `winget install Gyan.FFmpeg`
on Windows, `brew install ffmpeg` on macOS, or `apt install ffmpeg` on Debian /
Ubuntu). Photo-based lab report OCR requires **tesseract-ocr** (for example,
`winget install UB-Mannheim.TesseractOCR`, `brew install tesseract`, or
`apt install tesseract-ocr`). PDF text extraction uses `pdfplumber`. Voice
transcription runs locally; report images are not sent to external vision
services. Text-to-speech, when available, sends only a fixed generic notice.

Notes captured through the bot (text, voice transcripts, report analyses) are
stored in the same database and are queryable via `GET /api/patients/{id}/notes`,
so they're available to whoever is using the dashboard too.

## Swapping in a real dataset

The synthetic generator in `backend/ml/data_gen.py` exists so the project runs
offline immediately. Before an IEEE submission, replace it with real data:

1. Download UCI Heart Disease, Pima Indians Diabetes, and/or a stroke dataset from Kaggle.
2. Place the CSVs in `backend/data/`.
3. Edit `load_or_generate()` to load and merge those files into the same
   column schema used by `FEATURES` in `ml/train_models.py`.
4. Re-run `python ml/train_models.py`.

## Connecting a real LLM for the AI summary (optional)

Set an environment variable before starting the server:
```bash
export ANTHROPIC_API_KEY=your_key_here   # macOS/Linux
set ANTHROPIC_API_KEY=your_key_here      # Windows
pip install anthropic
```
`genai_summary.py` will automatically switch from the offline template to a
live Claude-generated narrative.

## Connecting real wearables

`WearableReading` in `database.py` and the `/api/patients/{id}/wearable`
endpoint are already shaped to accept live data — point an Apple Watch /
Fitbit / Mi Band export pipeline (or their APIs) at that endpoint instead of
the manual form.

---

## Project Modules Recap (matches original brief + upgrades)

- Module 1 — Patient Registration ✅
- Module 2 — Health Record Upload ✅
- Module 3 — Wearable Data ✅ (+ live history chart)
- Module 4 — Lifestyle Module ✅
- Module 5 — AI Prediction Engine ✅ (GradientBoosting, AUC ~0.75–0.81)
- Module 6 — Digital Twin Generator ✅ (`/digital-twin` composite state)
- Module 7 — Simulation ✅ (`ml/simulate.py`)
- Module 8 — Doctor Dashboard ✅ (`frontend/`)
- **NEW** — Explainable AI, GenAI summaries, and forecasting

## Limitations & Future Work (be upfront about these in your paper/defense)

- Risk models are trained on **synthetic data** — swap in real datasets before
  claiming clinical accuracy numbers.
- Forecast model uses a transparent drift heuristic, not a trained temporal
  model — a good "future work" line for an IEEE paper (LSTM/Transformer on
  longitudinal EHR data).
- This is a decision-support demo, not a certified medical device — always
  state clearly that it does not replace clinical judgment.

---

## Disclaimer
This project is for academic/research/demo purposes. It is not a certified
medical device and must not be used for real clinical decision-making without
proper regulatory validation.
