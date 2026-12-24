# CORA — Customer Opinion & Review Analytics

CORA is a local web app that takes customer reviews, asks Google Gemini to extract
**sentiment**, **themes** and **urgency**, and shows the results in a single-page
dashboard. It is built for Software Engineering Lab 1 at NMIMS.

- **Backend:** Python + Flask
- **Database:** SQLite (local file)
- **Frontend:** HTML + vanilla JavaScript (Chart.js for charts)
- **LLM:** Google Gemini API, key stored only in `.env`

> **Build status:** Step 2 of 6 (project skeleton) is complete. The Gemini pipeline,
> API routes, full dashboard and final setup guide are added in the next steps.

## Requirements

- Python 3.11 or newer (tested on Python 3.14) with `pip`
- A Gemini API key from Google AI Studio
- Windows, macOS or Linux

## Setup (current skeleton)

Open PowerShell in the project folder:

```powershell
cd cora
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Put your Gemini key in `.env` after `GEMINI_API_KEY=`. The `.env` file is
listed in `.gitignore` and must never be committed.

## Run (current skeleton)

```powershell
python app.py
```

Open <http://127.0.0.1:5000>. In another terminal, check the JSON health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

Check the database schema was created:

```powershell
python -c "import db; c = db.connect(); print([r['name'] for r in c.execute(\"SELECT name FROM sqlite_master WHERE type='table' ORDER BY name\")])"
```

Check the sample CSV loads 20 reviews:

```powershell
python -c "import csv; rows = list(csv.DictReader(open('data/sample_reviews.csv', encoding='utf-8'))); print(len(rows), 'reviews')"
```

## Project layout

```text
cora/
├─ app.py                  Flask app, page + JSON API routes, error handlers
├─ analysis.py             prompt, Gemini call, strict validation, CLI runner
├─ db.py                   SQLite schema and queries
├─ templates/index.html    single-page dashboard shell
├─ static/css/styles.css   styles
├─ static/js/dashboard.js  intake, states, results, Chart.js
├─ data/sample_reviews.csv 20 sample reviews
├─ tests/                  offline unit and route tests (added with pipeline/API)
├─ .env.example            configuration template
├─ requirements.txt
└─ README.md
```

## Planned v1 flow

1. Upload a CSV with a `review_text` column, or paste one review per line.
2. Run analysis; Gemini returns strict JSON that is validated before saving.
3. View sentiment and theme charts plus a feedback table on the dashboard.

The full setup, API and troubleshooting guide replaces the skeleton notes in step 6.
