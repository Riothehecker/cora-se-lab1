# CORA — Customer Opinion & Review Analytics

**CORA** is a local web application that turns raw customer reviews into a clear, review-level picture of customer opinion. It takes a CSV upload or pasted reviews, asks **Google Gemini** for sentiment, a score, themes and urgency, validates every field strictly, stores the result in **SQLite**, and presents the findings in a single-page dashboard with KPIs, charts and a feedback table.

Software Engineering Lab 1 · NMIMS · v1.0 · verified 2026-12-24

---

## Overview and problem statement

Customer feedback arrives as free text — survey exports, support inboxes, app-store comments — and reading it one review at a time is slow and inconsistent. CORA addresses this with a small, dependable pipeline:

1. **Capture** reviews through a CSV upload or a paste box.
2. **Analyze** each pending review with Google Gemini using a strict JSON contract.
3. **Present** the results as summary numbers, a sentiment distribution, the most-mentioned themes and a row-per-review table.

The project is deliberately scoped as a local, single-user v1 for a Windows machine. It has no React, no Node and no build step: Python Flask + SQLite on the back end, vanilla HTML/CSS/JavaScript and Chart.js on the front end.

> **Verified status (2026-12-24):** Steps 1–3 passed independent Project Lead / QA gates with 162 offline tests passing, 95/95 offline browser checks and 63/63 live browser checks. `main` still contains only the baseline skeleton; merging this work requires the owner's approval. See [docs/INCREMENTS.md](docs/INCREMENTS.md).

---

## What CORA does (v1 scope)

| Capability | Behaviour |
|---|---|
| **CSV intake** | Upload a UTF-8 CSV with the exact header `review_id,text` (multipart field `file`). Up to 200 reviews and 1 MB per request by default. |
| **Paste intake** | Paste one review per non-empty line; the UI sends a JSON list with unique `paste-…` IDs. Up to 200 lines per batch. |
| **Strict validation** | Inputs, Gemini output and database writes are validated against the shared contract; errors never leave half-saved data. |
| **Gemini analysis** | Pending reviews only, in upload order; every review gets exactly `review_id`, `text`, `sentiment`, `score`, `themes`, `urgency`. |
| **Atomic persistence** | Intake and analysis saves are all-or-none; a failed Gemini call leaves every pending review untouched and retryable. |
| **Dashboard** | Six KPI cards, a sentiment doughnut, a top-8 themes bar chart and a feedback table with sentiment, score, theme chips and urgency badges. |
| **Resilient UI** | Distinct loading, empty, error, populated and stale-refresh states; pinned Chart.js CDN with a committed local fallback; charts degrade to explanatory overlays if both fail. |
| **Accessible, responsive UI** | Works down to 360 px with contained table scroll, supports light/dark system themes, keyboard navigation, visible focus, ARIA live regions and reduced motion. |
| **Safe rendering** | All review text, IDs, themes and server error messages are inserted as text, never as HTML. |
| **JSON API** | `POST /api/reviews`, `POST /api/analyze`, `GET /api/results` (plus `GET /api/health`); every API error is `{"error":"message"}` with status 400 or 500. |

**Not in v1:** user accounts/authentication, multi-user deployment, editing or deleting reviews, re-analysis, batch history, exports, pagination, automatic retries/backoff and theme synonym merging. See [Limitations and next steps](#limitations-and-next-steps).

---

## Architecture at a glance

```text
 Browser (http://127.0.0.1:5000)
 ┌──────────────────────────────────────────────────────────────────────┐
 │ templates/index.html + static/css/styles.css + static/js/dashboard.js│
 │ • CSV upload (FormData "file") or paste (JSON list with unique IDs)  │
 │ • Analyze / Refresh buttons, loading + error + empty states          │
 │ • Chart.js 4.4.7 (pinned jsDelivr CDN → local vendor fallback)       │
 └───────────────┬──────────────────────────────────────────────────────┘
                 │ fetch JSON / multipart
 ┌───────────────▼──────────────────────────────────────────────────────┐
 │ app.py — Flask page + JSON API                                       │
 │ GET / · GET /api/health · POST /api/reviews · POST /api/analyze     │
 │ GET /api/results · JSON error handlers · key redaction               │
 └───────┬───────────────────────────────────────┬──────────────────────┘
         │ validated rows / pending reviews      │ pending reviews
 ┌───────▼──────────────────────┐      ┌─────────▼────────────────────┐
 │ db.py — SQLite (data/cora.db)│      │ analysis.py — Gemini pipeline│
 │ reviews table, CHECK rules,  │      │ prompt → REST generateContent│
 │ all-or-none transactions     │      │ → strict JSON validation →   │
 │                              │      │ summarize(); also a CLI      │
 └──────────────────────────────┘      └─────────┬────────────────────┘
                                                 │ HTTPS (server-side key)
                                        ┌────────▼─────────┐
                                        │ Google Gemini API│
                                        │ (Gemini model)   │
                                        └──────────────────┘
```

Detailed component flow, schema, ownership boundaries and failure handling are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Tech stack

| Layer | Technology | Notes |
|---|---|---|
| Back end | Python (validated on 3.14.3), Flask 3.x | `Flask>=3.1,<4`; single-process development server |
| Storage | SQLite (`data/cora.db`) | Python stdlib `sqlite3`; file is local and git-ignored |
| Analysis | Google Gemini REST API via `requests` | `requests>=2.32,<3`; `python-dotenv>=1.0,<2` loads `.env` |
| Front end | HTML5, vanilla CSS, vanilla JavaScript | No React, no Node, no build step |
| Charts | Chart.js 4.4.7 | Pinned jsDelivr CDN with committed local fallback `static/js/vendor/chart.umd.min.js` (MIT) |
| Tests | pytest | `pytest>=8.3,<10`; Gemini is mocked for all automated tests |

> The analysis pipeline calls Gemini's `generateContent` REST endpoint directly with `requests`; the `google-genai` SDK is **not** a dependency. Only `requirements.txt` packages are needed.

---

## Project structure

```text
cora/
├─ app.py                       Flask app: page, JSON API, validation, error handlers
├─ db.py                        SQLite schema, all-or-none inserts and result saves
├─ analysis.py                  Gemini prompt/call, strict validation, summarize, CLI
├─ templates/
│  └─ index.html                Single-page dashboard shell (semantic HTML, ARIA)
├─ static/
│  ├─ css/styles.css            Light/dark theme tokens, responsive layout, states
│  └─ js/
│     ├─ dashboard.js           Intake, state machine, rendering, Chart.js lifecycle
│     └─ vendor/
│        ├─ chart.umd.min.js    Chart.js 4.4.7 local fallback (SHA-256 in README)
│        └─ README.md           Vendored file provenance and update instructions
├─ data/
│  ├─ sample_reviews.csv        20 sample reviews (R001–R020) for demos and tests
│  └─ cora.db                   Local runtime DB (created on first run; git-ignored)
├─ tests/
│  ├─ conftest.py               Temp-DB Flask fixtures; never touches data/cora.db
│  ├─ test_analysis.py          70 tests: Gemini pipeline validation and CLI (mocked)
│  ├─ test_api.py               87 tests: intake, analyze, results, errors, limits
│  └─ test_skeleton.py          5 tests: health, page, schema, legacy rebuild, sample CSV
├─ qa/
│  ├─ step-1.md                 QA gate report: Data & Analysis pipeline
│  ├─ step-2.md                 QA gate report: Backend API and SQLite persistence
│  └─ step-3.md                 QA gate report: Frontend dashboard
├─ docs/
│  ├─ ARCHITECTURE.md           Components, data flow, schema, validation, frontend lifecycle
│  ├─ TEST_CHECKLIST.md         Automated + manual verification checklist
│  ├─ INCREMENTS.md             Engineering increment and QA gate history
│  └─ DEMO_SCRIPT.md            Timed 6–8 minute faculty demo walkthrough
├─ .env.example                 Configuration template (no secrets)
├─ .gitignore                   Ignores .env, .venv/, caches, runtime DB files
├─ requirements.txt             Flask, python-dotenv, requests, pytest
└─ README.md
```

`.env` (your key) and `data/cora.db` (your local data) exist only on your machine and are never tracked by Git.

---

## Windows setup

**Prerequisites**

- Windows 10/11 with PowerShell 5.1 or newer. Commands below are PowerShell.
- Python 3 (validated on Python 3.14.3) with `pip`.
- A Gemini API key from Google AI Studio.
- Internet access for the live Gemini call (tests and the UI with prior results work offline).
- Optional: `curl.exe` is built into Windows 10/11 and is used in the API examples.

**1. Create and activate a virtual environment** (skip creation if `.venv` already exists in the repo):

```powershell
cd C:\path\to\cora
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, allow it for this terminal only and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

**2. Install dependencies:**

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**3. Create your local `.env` from the template:**

```powershell
Copy-Item .env.example .env
notepad .env
```

Set your own key after `GEMINI_API_KEY=` and leave the other defaults unless you need to change them:

```dotenv
GEMINI_API_KEY=<your Google AI Studio key>
LLM_MODEL=gemini-2.5-flash
```

Never commit `.env`, paste its contents into chat, or include it in screenshots. It is listed in `.gitignore`; only `.env.example` belongs in Git. Keeping `FLASK_DEBUG=0` is recommended for normal use, and `PORT=5000` is the default.

**4. Run the app:**

```powershell
.\.venv\Scripts\python.exe app.py
```

(With the virtual environment activated, `python app.py` works too.) Keep this terminal open; press `Ctrl+C` to stop the server.

**5. Open the dashboard:** <http://127.0.0.1:5000>

The header status chip should read **Server connected**. If a fresh database is in place, the Results section shows the empty state until you add and analyze reviews.

---

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | none (required for analysis) | Server-side Gemini key. Missing or still equal to the placeholder → `/api/analyze` returns 500 and the CLI exits 1 with a clear message. A process environment variable takes precedence over `.env`. |
| `LLM_MODEL` | `gemini-2.5-flash` | Gemini model name. Only letters, digits, dots, dashes and underscores are accepted. |
| `GEMINI_TIMEOUT` | `60` | Optional timeout in seconds for one Gemini request. Read by `analysis.py`; not listed in `.env.example`. Invalid values fall back or raise `INVALID_INPUT`. |
| `DATABASE_PATH` | `data/cora.db` | SQLite file path, resolved relative to the repo root unless absolute. Set it to a temp path for demos/tests to keep `data/cora.db` untouched. |
| `MAX_UPLOAD_MB` | `1` | Maximum request size in MB (`MAX_CONTENT_LENGTH = MB × 1024 × 1024`). Applies to CSV and JSON bodies. |
| `MAX_REVIEWS_PER_BATCH` | `200` | Maximum reviews accepted in one CSV or JSON upload (also enforced client-side for paste). |
| `PORT` | `5000` | Port used when `python app.py` starts the server. |
| `FLASK_DEBUG` | `0` | `1` enables Flask debug mode for development only. |
| `LLM_PROVIDER` | `gemini` | Present in `.env.example` for clarity; the code always uses Gemini (only provider implemented). |

---

## Using the dashboard

1. **Add reviews** — Section **01**:
   - **Upload CSV**: choose or drop one `.csv` file, then click **Add reviews**. The browser sends `multipart/form-data` with the field named `file`.
   - **Paste reviews**: switch to the second tab, paste one review per non-empty line, then click **Add reviews**. The UI shows a live line/character counter, rejects empty input or more than 200 lines, trims each line and sends a JSON list with IDs like `paste-<time>-<random>-1`. IDs are unique across submissions, so the same text pasted twice creates two distinct reviews.
   - After success the UI reports how many reviews were saved and shows them as waiting for analysis. Nothing is sent to Gemini until you run analysis.
2. **Run analysis** — Section **02**: click **Run analysis**. The button and inputs are disabled with a progress bar and live status while `POST /api/analyze` works. Only pending reviews are sent. When it finishes, the UI reports how many reviews were analyzed and automatically refreshes results. Expect roughly 10–30 seconds for 20 reviews, depending on Gemini load.
3. **Read results** — Section **03**:
   - **KPI cards**: total analyzed, positive / neutral / negative counts with percentages, average score (`-1` to `+1`, formatted like `+0.25`, `-0.10`, `0.00`) with a lean label, and high-urgency count with percentage.
   - **Sentiment distribution**: doughnut chart of positive / neutral / negative, with a numeric legend beside it.
   - **Most mentioned themes**: horizontal bar chart of the top 8 themes counted as the number of analyzed reviews mentioning each theme (case-insensitive deduplication within one review, trimmed labels, sorted by count descending then label alphabetically). The table shows every theme for every review.
   - **Feedback table**: one row per analyzed review in upload order — review ID and text, sentiment badge, formatted score, theme chips and urgency badge. On narrow screens the table scrolls horizontally inside its own container.

**CSV format**

Header row exactly `review_id,text`, UTF-8 encoding (a UTF-8 BOM is accepted), each data row exactly two columns with non-empty `review_id` and `text`. Quote fields that contain commas, quotes or newlines using standard CSV rules.

```csv
review_id,text
R021,"The delivery arrived early and the packaging was perfect."
R022,"My order arrived late and the box was crushed."
```

`data/sample_reviews.csv` contains 20 varied reviews (`R001`–`R020`) covering delivery, refunds, product quality, billing, app failures, support, account security, events/pricing and packaging.

**Queue hint:** the dashboard remembers the pending count for the current browser tab in `sessionStorage` so the empty state can say "N reviews waiting for analysis". It is a convenience hint only; the server database is the source of truth.

---

## API reference

Base URL: `http://127.0.0.1:5000`. All API responses are JSON; `GET /` returns HTML. Every error response has the shape `{"error":"message"}` with HTTP status **400** or **500**. The API never returns the Gemini key, and error text is redacted for the key before being returned.

| Method & path | Success response | Purpose |
|---|---|---|
| `GET /` | `200` HTML dashboard | Serves the single-page UI. |
| `GET /api/health` | `200` `{"ok":true,"data":{"status":"ok","service":"CORA"}}` | Auxiliary health check used by the dashboard status chip. |
| `POST /api/reviews` | `201` `{"count":int}` | Store one batch of reviews as pending. Accepts either multipart CSV in field `file` or a raw JSON list. |
| `POST /api/analyze` | `200` `{"processed":int}` | Analyze all pending reviews; returns `0` when none are pending (pipeline is not called). |
| `GET /api/results` | `200` `{"summary":{...},"reviews":[...]}` | Summary plus every analyzed review in upload order. |

### `POST /api/reviews`

**CSV mode** — `multipart/form-data` with one file part named `file`:

```powershell
curl.exe -s -w " [HTTP %{http_code}]" -F "file=@data/sample_reviews.csv" http://127.0.0.1:5000/api/reviews
# {"count":20} [HTTP 201]
```

A raw `text/csv` request body is not accepted (400). Use multipart, as the UI does.

**JSON mode** — `Content-Type: application/json`, body is a JSON **array** of `{"review_id":"...","text":"..."}` objects. On Windows PowerShell 5.1, pass JSON to `curl.exe` from a UTF-8 file because direct quoting is unreliable; `Invoke-RestMethod` with `ConvertTo-Json` also works.

```powershell
$json = Join-Path $env:TEMP "cora-paste.json"
Set-Content -Path $json -Encoding UTF8 -Value '[{"review_id":"P001","text":"The delivery arrived early and the packaging was perfect."},{"review_id":"P002","text":"My order arrived three days late and the box was crushed."}]'
curl.exe -s -w " [HTTP %{http_code}]" -X POST -H "Content-Type: application/json" --data-binary "@$json" http://127.0.0.1:5000/api/reviews
# {"count":2} [HTTP 201]
```

**Intake rules (enforced before any database write):**

- At least one review is required; JSON must be a list of objects with non-empty string `review_id` and `text` (extra keys are ignored; strings are stored as sent, not trimmed).
- CSV must decode as UTF-8 (optional BOM), have the exact header `review_id,text`, and every data row must contain exactly two columns with non-empty `review_id` and `text`.
- Duplicate `review_id` values are rejected within one upload and against any review already in the database. Review IDs are globally unique across all uploads. IDs are not exposed as editable through the UI; retrying the same CSV therefore reports a duplicate.
- At most `MAX_REVIEWS_PER_BATCH` (default 200) reviews and `MAX_UPLOAD_MB` (default 1 MB) per request. Both CSV and JSON are checked.
- The whole batch is inserted in one SQLite transaction; if anything fails, no row from that upload is stored.

Typical 400 responses (messages may include the offending value):

| Situation | Example message |
|---|---|
| Duplicate ID already stored | `Review ID 'R001' already exists.` |
| Duplicate ID inside the upload | `Duplicate review_id in upload: 'R900'.` |
| Wrong CSV header | `CSV upload must have exactly the header: review_id,text (got id,text).` |
| Missing multipart field `file` | `Upload a CSV file in the multipart form field named 'file'.` |
| JSON object instead of list | `JSON body must be a list of reviews, each with review_id and text.` |
| Empty body or malformed JSON | `Request body is empty...` / `Request body must be a valid JSON list of reviews...` |
| Batch too large | `Too many reviews: 201. The maximum is 200 per batch.` |
| Request too large | `Upload is too large. The maximum request size is 1 MB.` |

### `POST /api/analyze`

No request body is required.

```powershell
curl.exe -s -w " [HTTP %{http_code}]" -X POST http://127.0.0.1:5000/api/analyze
# First run after uploading 20 reviews: {"processed":20} [HTTP 200]
# Running it again:                    {"processed":0} [HTTP 200]
```

- Selects only rows with `analyzed_at IS NULL` in upload order, calls Gemini once for the batch, validates every returned object against the pending reviews and the six-field contract, then saves all rows in one transaction.
- On success returns `{"processed": n}` where `n` is the number of rows saved.
- If nothing is pending, returns `200 {"processed":0}` without calling Gemini.
- If Gemini is unreachable, returns an HTTP error (for example a transient `503`), times out, returns malformed/invalid JSON, or the API key is missing: returns `500 {"error":"..."}` and **no review is marked analyzed**. Pending reviews stay in the database and can be retried. There is **no automatic retry**; the dashboard changes the button to **Retry analysis**.
- Only one analyze request runs at a time inside the Flask process (`threading.Lock`).

### `GET /api/results`

```powershell
curl.exe -s http://127.0.0.1:5000/api/results
```

Empty database response (also returned when reviews are uploaded but none are analyzed yet — pending rows are never exposed):

```json
{"summary":{"positive":0,"neutral":0,"negative":0,"avg_score":0.0},"reviews":[]}
```

Populated response: `summary` has exactly `positive`, `neutral`, `negative` (integer counts) and `avg_score` (mean of per-review scores rounded to 2 decimals; `0.0` when there are no analyzed reviews). `reviews` lists analyzed reviews in upload order, each with exactly the six contract keys.

### Unknown routes and methods

For any `/api/...` path that does not exist or uses an unsupported method, the app still returns a JSON 400 error rather than Flask's HTML error page:

```powershell
curl.exe -s -w " [HTTP %{http_code}]" http://127.0.0.1:5000/api/unknown
# {"error":"API endpoint not found: /api/unknown"} [HTTP 400]
```

Unsupported methods return messages such as `Method DELETE is not allowed for /api/reviews.` (400). Unexpected server failures return `500 {"error":"Internal server error."}` or a specific safe message.

---

## Analysis JSON contract and validation

Every analyzed review object has exactly these six keys:

```json
{
  "review_id": "R001",
  "text": "The delivery was two days early and the packaging was perfect. Really impressed.",
  "sentiment": "positive",
  "score": 0.8,
  "themes": ["delivery", "packaging"],
  "urgency": "low"
}
```

| Field | Type | Rules enforced by `analysis.py` (and again before saving in `db.py`) |
|---|---|---|
| `review_id` | string | Must match an input review exactly; non-empty; no duplicates, missing or extra reviews. |
| `text` | string | Must equal the original input text character for character. |
| `sentiment` | string enum | Exactly `positive`, `neutral` or `negative`. |
| `score` | number | Finite JSON number (not a boolean or numeric string) from `-1` to `1` inclusive. |
| `themes` | array of strings | Non-empty array where every item is a non-empty string. The prompt asks Gemini for 1–5 short lowercase topics (for example `delivery`, `refund`, `product quality`); the validator enforces the non-empty list-of-strings rule. |
| `urgency` | string enum | Exactly `low`, `medium` or `high`. |

**Gemini request and response handling**

- `analysis.py` sends one `generateContent` request to `https://generativelanguage.googleapis.com/v1beta/models/{LLM_MODEL}:generateContent` with the key in the server-side `x-goog-api-key` header, `temperature: 0`, `maxOutputTokens: 8192`, `responseMimeType: application/json` and a response schema for the six fields.
- The prompt asks for one strict JSON object `{"reviews":[...]}` with no markdown or commentary, in input order, and treats review text as data rather than instructions.
- The response is parsed as strict JSON (empty, fenced, prose-wrapped or malformed JSON is rejected). The top level must have exactly one key, `reviews`, whose array length equals the number of input reviews; each item must have exactly the six keys above.
- Validated results are returned in the original input order regardless of the order Gemini returned them.
- Gemini's extra "thought" parts are ignored when extracting text.
- Internal failure codes (`analysis.AnalysisError.code`): `MISSING_API_KEY`, `INVALID_MODEL`, `INVALID_INPUT`, `API_TIMEOUT`, `API_ERROR`, `API_RESPONSE`, `INVALID_JSON`, `VALIDATION_ERROR`. The JSON API returns the safe message with HTTP 500; the CLI prints `Error [CODE]: message` to stderr and exits 1.
- No automatic retry is implemented. A transient Gemini `503` ("model is currently experiencing high demand") is surfaced as a 500 JSON error; retrying later normally succeeds. This was observed and handled in QA (see [qa/step-2.md](qa/step-2.md)).

**Summary calculation:** `summary.positive`, `neutral`, `negative` count the stored sentiments; `avg_score` is the arithmetic mean of the stored scores rounded to two decimal places (`round(total / count, 2)`), or `0.0` for an empty list.

---

## Persistence and data model

A single SQLite table `reviews` stores one row per review:

- `review_id TEXT NOT NULL UNIQUE`, `text TEXT NOT NULL`, `uploaded_at TEXT NOT NULL`.
- Analysis columns `sentiment`, `score`, `themes_json`, `urgency` are `NULL` until analysis succeeds, plus `analyzed_at`.
- `CHECK` constraints enforce the contract at the database level: non-empty ID/text, allowed sentiment/urgency values, `score` numeric between `-1` and `1`, `themes_json` a non-empty JSON array, and an all-or-nothing rule — either `analyzed_at` and all four analysis columns are `NULL`, or `analyzed_at` and all four are set.
- `PRAGMA user_version = 1`; index `idx_reviews_analyzed_at`.
- On startup, `db.init_db()` creates the schema if missing. If it finds an older untracked skeleton database (tables/columns such as `batch_id`, `review_text`, `position`), it drops the legacy `reviews` and `batches` tables and recreates the current schema. This is intended for the pre-build skeleton only; it discards legacy rows.

Full details and transaction guarantees are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## UI states and resilience

| State / behaviour | What the user sees |
|---|---|
| **Initial loading** | Skeleton KPIs/charts/table with "Loading results..." and `data-state="loading"` while `GET /api/results` runs; the header chip shows server status. |
| **Empty** | Friendly empty card ("Your dashboard will appear here"). If reviews were added in this browser session and not yet analyzed, it says "N reviews waiting for analysis" and offers **Run analysis now**. |
| **Populated** | KPI cards, both charts, legend and the full feedback table for all analyzed reviews. |
| **Initial load error** | Error card with the server message and **Try again**. |
| **Refresh error with results already shown** | Existing rows and charts stay visible; a banner says "Could not refresh results: …" and the timestamp changes to "Last updated …". |
| **Analyze in progress** | Add/Refresh/analysis controls disabled, progress bar shown, queue status announced via `aria-live="polite"`, button label "Analyzing...". |
| **Analyze failure** | Error message shown with "No reviews were lost…" and the button becomes **Retry analysis**; pending reviews remain queued. |
| **Input / server errors** | Inline error feedback (`role="alert"`) with the exact server message, e.g. duplicate review ID or wrong CSV header. Controls are re-enabled. |
| **Chart.js offline fallback** | Chart.js 4.4.7 loads from the pinned jsDelivr CDN first (4.5 s timeout). If the CDN fails, `/static/js/vendor/chart.umd.min.js` is loaded (8 s timeout). If both fail, overlays explain that charts are unavailable while KPIs, sentiment legend and the full table still render. |
| **Dark mode** | Colours follow `prefers-color-scheme`; changing the OS/browser scheme redraws charts with the new palette. |
| **Responsive layout** | Tested at 360 px and 1440 px. At 360 px the KPI grid becomes two columns and the feedback table scrolls horizontally inside its own region with a visible hint; the page itself does not overflow. |
| **Accessibility** | Skip link, semantic landmarks, ARIA tab pattern with arrow/Home/End keys, visible focus outlines, `aria-live` announcements, error `role="alert"`, canvas `aria-label`s updated with actual counts, table caption and focusable scroll region, reduced-motion support (chart animation off). |
| **XSS safety** | Review text, IDs, themes and error messages are rendered with `textContent` / DOM creation only; there is no `innerHTML`, `eval` or `document.write`. Hostile markup is displayed literally. |

Environment note: the UI fetches same-origin `/api/...` endpoints, so it must be opened through Flask at `http://127.0.0.1:5000`, not by opening `templates/index.html` directly from disk.

---

## Testing

All automated tests run **offline** — Gemini is mocked, no network call is made, and test apps use temporary SQLite databases. `data/cora.db` is never touched.

```powershell
# From the repo root, using the project venv
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result (verified 2026-12-24):

```text
162 passed
```

Breakdown:

| Command | Tests | What it covers |
|---|---|---|
| `.venv\Scripts\python.exe -m pytest -q tests\test_analysis.py` | 70 passed | Sample CSV shape, strict Gemini request/prompt schema, valid and invalid responses (malformed JSON, fenced/prose output, bad score/sentiment/urgency/themes, text/ID mismatch, missing/extra/duplicate reviews), API/HTTP/timeout errors with key redaction, CLI output and error paths. |
| `.venv\Scripts\python.exe -m pytest -q tests\test_api.py` | 87 passed | JSON and CSV intake (BOM, CRLF, quotes, embedded newlines), validation and duplicates, size/count limits, pending-only analysis, zero-pending behavior, atomic rollback, results shape and summary math, DB constraints, JSON errors for bad routes/methods and simulated DB failures. |
| `.venv\Scripts\python.exe -m pytest -q tests\test_skeleton.py` | 5 passed | Health endpoint, dashboard HTML render, schema creation, legacy skeleton DB rebuild, sample CSV content. |

**Test the analysis pipeline from the command line** (live Gemini, uses your `.env` key, no database involved):

```powershell
# Live: prints {"summary": {...}, "reviews": [...]} as JSON to stdout
.\.venv\Scripts\python.exe analysis.py data\sample_reviews.csv
# Optional: override the model for one run
.\.venv\Scripts\python.exe analysis.py data\sample_reviews.csv --model gemini-2.5-flash
```

A successful run exits `0` and prints 20 validated review objects plus a summary. A missing key, network failure or invalid Gemini output prints `Error [CODE]: message` to stderr and exits `1` without a traceback. To check the missing-key path offline without touching `.env`:

```powershell
$env:GEMINI_API_KEY = 'replace-with-your-gemini-api-key'
.\.venv\Scripts\python.exe analysis.py data\sample_reviews.csv   # exits 1 with Error [MISSING_API_KEY]
Remove-Item Env:GEMINI_API_KEY
```

**Test the API against a running server** (use a temporary database so `data/cora.db` stays clean):

```powershell
$env:DATABASE_PATH = Join-Path $env:TEMP "cora-smoke.db"
Remove-Item $env:DATABASE_PATH -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe app.py
# In a second terminal:
Invoke-RestMethod http://127.0.0.1:5000/api/health
curl.exe -s -w " [HTTP %{http_code}]" -F "file=@data/sample_reviews.csv" http://127.0.0.1:5000/api/reviews
curl.exe -s -w " [HTTP %{http_code}]" -X POST http://127.0.0.1:5000/api/analyze
curl.exe -s http://127.0.0.1:5000/api/results
```

The upload returns `201 {"count":20}`, the analyze call returns `200 {"processed":20}` (or a retryable `500` if Gemini is transiently overloaded), and `/api/results` returns `summary` plus 20 six-field review objects. Stop the server and delete the temporary database when finished.

**What works without a Gemini key?**

| Without a key you can still… | You cannot… |
|---|---|
| Run all 162 offline tests (Gemini mocked) | Run a live `/api/analyze` or live CLI analysis |
| Start the app, load the dashboard, view previously analyzed data in SQLite | Analyze newly uploaded reviews |
| Upload CSV/paste reviews and test validation, duplicate and limit errors | See new results appear until analysis succeeds |
| Verify empty state, loading/error states, dark mode, responsive layout, keyboard/a11y and offline Chart.js fallback (charts appear when analyzed data exists) | Verify live KPI/chart content on a brand-new database without prior analyzed rows |

The complete manual + automated checklist, with exact commands and expected outcomes per requirement, is in [docs/TEST_CHECKLIST.md](docs/TEST_CHECKLIST.md).

---

## QA gate workflow and team

Work is split across specialist bots. Each specialist owns specific files and works only on an assigned feature branch; **Project Lead / QA** independently verifies the committed result on a separate `qa/step-N` branch and records a PASS or FAIL report under `qa/`. A PASS unblocks the next step; a FAIL returns concrete, reproducible rework to the owning specialist. Nothing merges to `main` without the owner's explicit approval, and no bot pushes or switches branches.

```text
Specialist implements on feature/<area> ──► commits ──► Project Lead / QA verifies on qa/step-N
                                                           │
                                    PASS ──► next step unblocked, report in qa/step-N.md
                                    FAIL ──► rework returned to the owning specialist
```

| Step | Owner | Branch | Deliverables | QA report / verdict |
|---|---|---|---|---|
| Baseline | Team | `main` | Flask/SQLite skeleton, template, README skeleton | — |
| Step 1 — Analysis pipeline | Data & Analysis | `feature/data-analysis` | `analysis.py`, `data/sample_reviews.csv`, `tests/test_analysis.py` | [qa/step-1.md](qa/step-1.md) — initially FAIL (live key missing), **PASS** after live verification |
| Step 2 — Backend API & persistence | Backend & API | `feature/backend` | `app.py`, `db.py`, API tests, fixture updates | [qa/step-2.md](qa/step-2.md) — **PASS** |
| Step 3 — Dashboard UI | Frontend | `feature/frontend` | `templates/index.html`, `static/css/styles.css`, `static/js/dashboard.js`, vendored Chart.js fallback | [qa/step-3.md](qa/step-3.md) — **PASS** |
| Step 4 — Documentation & demo | Docs | `feature/docs` | `README.md`, `docs/ARCHITECTURE.md`, `docs/TEST_CHECKLIST.md`, `docs/INCREMENTS.md`, `docs/DEMO_SCRIPT.md` | Pending Project Lead / QA verification |
| Coordination | MausBot (Chief of Staff) | — | Assignments, integration, owner communication | — |

QA evidence summary (details in the reports and [docs/INCREMENTS.md](docs/INCREMENTS.md)):

- **Step 1:** 70 mocked pipeline tests; live CLI returned 20 validated reviews from the sample CSV. Full suite at that gate showed `1 failed, 73 passed` due only to a stale skeleton test later rewritten in Step 2.
- **Step 2:** `162 passed`; live end-to-end HTTP flow on a temporary DB (20-review CSV, live Gemini retry after one transient 503, JSON list flow, duplicate/validation errors, restart persistence).
- **Step 3:** `162 passed`; independent browser checks **95/95 offline** (mocked API, CDN blocked fallback, XSS, 360 px/1440 px, dark mode, keyboard, reduced motion) and **63/63 live** (real Flask + live Gemini, 20 CSV reviews + two 1-review pastes = 22 rows, duplicate-upload recovery, stale-results banner).

**Current merge state:** `main` is still at the baseline skeleton commit `463b9b2`. All verified feature branches remain unmerged; merging to `main` needs the owner's approval.

---

## Security notes

- **The Gemini key lives only in `.env` (or the process environment) on the server.** `.env` is ignored by `.gitignore`, never committed, and included in no docs or QA output. Only `.env.example` with a placeholder is tracked.
- The key is sent only in the `x-goog-api-key` header of the server-to-Gemini request. It is never rendered into HTML, JavaScript or JSON API responses. Error messages are scrubbed of the key and `key=` query patterns before being returned or logged by the analysis layer; route logs record exception type names only.
- **Input validation** covers file size (`MAX_UPLOAD_MB`), batch count (`MAX_REVIEWS_PER_BATCH`), UTF-8 encoding, CSV header/columns, JSON shape, duplicate IDs and non-empty fields. SQL uses parameterized queries throughout.
- **XSS defence** is output handling: the frontend never assigns review content as HTML; it creates DOM nodes and sets `textContent`. QA verified hostile IDs, text, themes and error messages render literally with no script execution.
- **Local development scope:** the Flask development server has no authentication, no HTTPS and no CSRF protection; it binds to `127.0.0.1` and is intended for local demonstration only, not public deployment.
- `data/cora.db` and other SQLite runtime files are git-ignored. Do not attach your personal `.env` or runtime database to submissions or screenshots.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Error [MISSING_API_KEY]` in the CLI, or `/api/analyze` returns 500 with "GEMINI_API_KEY is not set…" | `.env` is missing, the key still equals the placeholder, or an environment variable overrides it with a placeholder | Create `.env` from `.env.example` and set `GEMINI_API_KEY`; remove stale shell overrides (`Remove-Item Env:GEMINI_API_KEY`) and retry. |
| Analysis fails with `HTTP 503` / "model is currently experiencing high demand" | Transient Gemini load or quota issue | Wait a few seconds and click **Retry analysis** (or call `POST /api/analyze` again). No reviews were lost; there is no automatic retry. |
| After clicking **Refresh**, a banner says "Could not refresh results: …" while old results stay on screen | Server stopped, restarted, or temporarily unavailable during refresh | Start/restart the Flask app, then click **Refresh** again. The banner is intentional stale-data protection. |
| Charts show "Charts are unavailable right now…" | Both the Chart.js CDN and the local `/static/js/vendor/chart.umd.min.js` failed to load (for example both blocked by network rules or a missing static file) | Restore `static/js/vendor/chart.umd.min.js` (SHA-256 in `static/js/vendor/README.md`) and reload. KPIs, the sentiment legend and the feedback table remain usable even then. |
| Charts are missing but no overlay appears | Results are empty or still loading | Analyze at least one review; the empty state has no chart data. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | PowerShell execution policy | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the same terminal, then activate. Or call `.\.venv\Scripts\python.exe` directly without activation. |
| `Address already in use` / port 5000 busy | Another process is using the port | Stop the other process or start with another port, e.g. `$env:PORT = "5001"; .\.venv\Scripts\python.exe app.py`, then open `http://127.0.0.1:5001`. |
| CSV upload returns "must have exactly the header: review_id,text" | Wrong or extra header columns (e.g. `id,text` or `review_text`) | Use exactly `review_id,text` as the first row. |
| CSV upload returns "must be UTF-8 encoded" | File saved in a legacy encoding (e.g. Windows-1252) | Re-save the CSV as UTF-8 (with or without BOM). |
| Duplicate review ID error when re-uploading | Review IDs are globally unique in the database | Use new IDs, or reset a dedicated demo database (see below). |
| Upload too large or "Too many reviews" | Exceeds `MAX_UPLOAD_MB` (1 MB) or `MAX_REVIEWS_PER_BATCH` (200) | Split the batch or raise the limits in `.env` deliberately. |
| Demo data looks stale or you want a clean slate | SQLite keeps data across restarts; keep `data/cora.db` for normal use, or point a session at a throwaway database | Stop the server, set `$env:DATABASE_PATH = Join-Path $env:TEMP "cora-demo.db"`, remove that temp file if desired, and start the app again. Do not delete `data/cora.db` unless you intend to lose local results. |
| Old skeleton database causes errors or is rebuilt on startup | `db.init_db()` detected the pre-build legacy schema and rebuilt the table | Expected migration for the untracked skeleton DB only; legacy rows are discarded. Use a fresh `DATABASE_PATH` if you need to preserve a separate database. |
| Browser opens but shows "Server unreachable" | Flask is not running, wrong port, or opened via `file://` | Start `app.py` and open `http://127.0.0.1:5000` (not the HTML file directly). |
| `curl.exe -d '[…]'` JSON fails in PowerShell 5.1 with a JSON parse error | PowerShell stripped the double quotes passed to the native `curl.exe` | Pass the JSON from a file with `--data-binary "@file"`, or use `Invoke-RestMethod` with `ConvertTo-Json` (see API examples). |

---

## Limitations and next steps

**v1 limitations**

- Single-user, local-only Flask development server on `127.0.0.1`; no authentication, roles or HTTPS.
- One SQLite file; no pagination or filtering, and the dashboard loads all analyzed reviews at once.
- Reviews cannot be edited or deleted in the UI; analysis processes each review once (`analyzed_at IS NULL`) and there is no re-analyze action. Changing a review's labels requires a fresh database or future feature work.
- No batch/upload history view; the session pending count resets when the browser tab closes, though the server still remembers pending rows.
- One Gemini request per `/api/analyze` call with no automatic retry, chunking or backoff; large batches are limited by `MAX_REVIEWS_PER_BATCH` (200) and `MAX_UPLOAD_MB` (1 MB). A transient 503 requires a manual retry.
- Sentiment counts, scores, themes and urgency are model-generated and vary slightly between live runs; CORA validates structure and consistency with the stored data, not the subjective judgement itself.
- Theme aggregation only trims whitespace and lowercases for counting; synonyms such as "support" and "customer support" remain separate themes.
- `avg_score` is rounded to two decimals; there is no trend-over-time, comparison or export feature.

**Possible next steps**

- Review management: list pending reviews, delete or re-run analysis for selected reviews, undo/import history.
- Robustness: automatic retry with exponential backoff for transient Gemini errors, chunking for larger batches, request timeouts surfaced clearly in the UI.
- Analytics: date filters, theme synonym grouping, CSV/PDF export, batch history.
- Deployment hardening: production WSGI server, authentication, HTTPS, database migrations beyond the v1 legacy rebuild, and a queue or DB-level claim if multiple workers are ever used.

---

## Documentation index

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, data flow, schema/persistence guarantees, validation/error strategy, frontend state and chart lifecycle, offline fallback, security.
- [docs/TEST_CHECKLIST.md](docs/TEST_CHECKLIST.md) — automated and manual verification checklist with commands, expected results and QA evidence mapping.
- [docs/INCREMENTS.md](docs/INCREMENTS.md) — baseline and Steps 1–3 increment record, QA gate history, ownership and merge status.
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — timed 6–8 minute faculty demo script, pre-demo checklist and fallback plan.
- [qa/step-1.md](qa/step-1.md), [qa/step-2.md](qa/step-2.md), [qa/step-3.md](qa/step-3.md) — independent QA gate reports.
- [static/js/vendor/README.md](static/js/vendor/README.md) — Chart.js fallback version, source, license and SHA-256.

*CORA v1.0 · Software Engineering Lab 1, NMIMS · documentation updated 2026-12-24.*
