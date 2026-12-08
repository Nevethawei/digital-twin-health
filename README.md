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
| Health summary | `/summary` | Plain-language digital twin report, sent as text |
| Risk scores | `/risk` | Diabetes / heart disease / stroke risk |
| Forecast | `/forecast` | 30-day / 6-month / 1-year projected risk |
| Twin snapshot | `/digitaltwin` | Twin Health Index + status |
| Free text | any message | Logged as a symptom note against the patient |
| Voice note | send a voice message | Transcribed locally (Whisper), logged as a note, followed by a text reply and generic spoken notification |
| Photo of a lab report | send a photo | OCR reads it, flags out-of-range values, can auto-update the health record |
| PDF lab report | send a PDF document | Same as above, extracted via `pdfplumber` |
| Image with no readable lab text | send a photo | Clear fallback to provide a more readable report; patient images are not sent to external vision services |

### Setup

```bash
cd backend
pip install -r requirements.txt      # now includes the bot's dependencies
```

You'll also need two system binaries on your machine:
- **ffmpeg** (for reading voice notes) - `brew install ffmpeg` / `apt install ffmpeg` / winget
- **tesseract-ocr** (for reading photographed reports) - `brew install tesseract` / `apt install tesseract-ocr`

Create a bot with [@BotFather](https://t.me/BotFather) on Telegram to get a token, then:

```bash
export TELEGRAM_BOT_TOKEN=your_token_here
export API_BASE_URL=http://127.0.0.1:8000   # only needed if not using the default
# optional; patient report images are never sent to external vision services:
export ANTHROPIC_API_KEY=your_key_here
```

Start the main backend first (`uvicorn main:app --reload --port 8000`), then in a
second terminal from `backend/`:

```bash
python -m telegram_bot.run_bot
```

Message your bot on Telegram, run `/link <patient_id>` (matching an ID already
created via the dashboard), then try `/summary`, a voice note, or a report photo.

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
