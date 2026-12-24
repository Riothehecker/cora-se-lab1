# CORA Architecture

This document describes what the CORA v1 code actually does: components, data flow, ownership boundaries, the SQLite schema and its persistence guarantees, API request/response handling, validation and error strategy, the frontend state/render/chart lifecycle, offline fallback, and security/XSS approach.

Verified against commit state `6cb1f3f` (Steps 1–3 passed QA) plus the Step 4 documentation branch; date 2026-12-24. The API reference lives in [README.md § API reference](../README.md#api-reference); this document explains how those endpoints are implemented.

---

## 1. System context

CORA is a local, single-user web application with three Python modules and a static browser client:

```mermaid
flowchart LR
    U[User in browser] -->|HTTP 127.0.0.1:5000| FE["templates/index.html<br/>static/css/styles.css<br/>static/js/dashboard.js"]
    FE -->|Chart.js 4.4.7 CDN, fallback static vendor| CH[Chart.js]
    FE -->|fetch JSON / multipart| API["app.py<br/>Flask routes + error handlers"]
    API --> DB[("db.py<br/>SQLite data/cora.db")]
    API --> AN["analysis.py<br/>prompt + validation + summarize"]
    AN -->|HTTPS generateContent<br/>x-goog-api-key from .env| G[Google Gemini API]
    CLI[CLI user] --> AN
```

- **Browser client** — one HTML page, one stylesheet, one vanilla JS file. It renders the dashboard, performs intake, calls the three workflow endpoints, validates the results payload, and draws two Chart.js charts. It has no build step, framework or bundler.
- **Flask application (`app.py`)** — serves the page and JSON API, parses and validates uploads, enforces request/batch limits and JSON errors, serializes analysis calls within the process, and coordinates `db.py` and `analysis.py`.
- **SQLite storage (`db.py`)** — owns the `reviews` table, schema initialization/legacy rebuild, atomic intake, pending selection, re-validation of pipeline output and atomic save of analysis results.
- **Gemini pipeline (`analysis.py`)** — builds the prompt, calls Gemini's REST `generateContent` endpoint with `requests`, parses strict JSON, validates every field against the input reviews, summarizes results, and provides a CLI for pipeline checks.
- **Google Gemini API** — external service; the only outbound network call made by the server. It is never called by the browser and its API key never leaves the server.

---

## 2. Ownership boundaries

| Owner | Files | Responsibility |
|---|---|---|
| Data & Analysis | `analysis.py`, `data/sample_reviews.csv`, `tests/test_analysis.py` | Gemini prompt/call, strict contract validation, CLI, summary math, sample dataset, analysis unit tests |
| Backend & API | `app.py`, `db.py`, `tests/test_api.py`, `tests/conftest.py`, `tests/test_skeleton.py` | Flask routes, upload parsing, error responses, SQLite schema and persistence, API/DB tests |
| Frontend | `templates/index.html`, `static/css/styles.css`, `static/js/dashboard.js`, `static/js/vendor/*` | Dashboard markup, styles, client state, intake/analyze/results interactions, charts, accessibility, vendored Chart.js fallback |
| Documentation & Demo | `README.md`, `docs/**` | Setup/API/architecture/testing/demo documentation; no product code |
| Project Lead / QA | `qa/**` (reports on `qa/step-N` branches) | Independent verification of each step against requirements and scope; PASS/FAIL gates |
| Coordination (MausBot) | Assignments and integration | Step briefs, branch assignment, owner communication |

Rules followed by the team: each specialist edits only owned files, commits only on the assigned branch, never pushes, never switches branches, and never merges to `main`. Only the owner approves merging to `main`; `main` currently holds the baseline skeleton (`463b9b2`) only.

---

## 3. Backend application (`app.py`)

### 3.1 App creation and configuration

`create_app(test_config=None)` builds a Flask app and loads defaults from the process environment / `.env` (loaded from the repo root at import time):

| Config key | Source | Default |
|---|---|---|
| `DATABASE` | `DATABASE_PATH` | `<repo>/data/cora.db` |
| `MAX_UPLOAD_MB` | `MAX_UPLOAD_MB` | `1` |
| `MAX_REVIEWS_PER_BATCH` | `MAX_REVIEWS_PER_BATCH` | `200` |
| `LLM_MODEL` | `LLM_MODEL` | `gemini-2.5-flash` |
| `MAX_CONTENT_LENGTH` | `MAX_UPLOAD_MB × 1024 × 1024` unless supplied in `test_config` | 1,048,576 bytes |

- `test_config` overrides any of these (tests pass a temp `DATABASE` and `TESTING=True`).
- `MAX_FORM_MEMORY_SIZE` is set to `None` so Flask's 500 kB non-file form-field cap does not reject CSV parts within the configured upload limit.
- `csv.field_size_limit()` is raised to at least `MAX_CONTENT_LENGTH` so quoted CSV fields can use the full upload allowance.
- `app.json.sort_keys = False` preserves the documented key order (summary fields, six review keys).
- `db.init_db(app.config["DATABASE"])` runs on creation, ensuring the parent directory and schema exist.
- `analysis.py` reads `GEMINI_API_KEY`, `LLM_MODEL`, `GEMINI_TIMEOUT` from the environment / `.env` at call time; `LLM_MODEL` in `app.config` is stored but the analysis call resolves the model itself from `LLM_MODEL` or its default.

When run as `python app.py`, the server binds `host="127.0.0.1"`, `port=int(os.getenv("PORT", "5000"))`, `debug=(os.getenv("FLASK_DEBUG", "0") == "1")` — the Flask development server, single process.

### 3.2 Routes

| Route | Handler flow |
|---|---|
| `GET /` | `render_template("index.html")` — HTML shell, no data embedded. |
| `GET /api/health` | Returns `200 {"ok": true, "data": {"status": "ok", "service": "CORA"}}`. Auxiliary endpoint used by the dashboard status chip. |
| `POST /api/reviews` | `_parse_upload()` → `db.insert_reviews()` → `201 {"count": n}`; `ValidationError` / `DuplicateReviewError` → `400`; storage failures → `500`. |
| `POST /api/analyze` | Under `_ANALYZE_LOCK`: `db.get_pending_reviews()` → if empty return `200 {"processed": 0}` → `analysis.analyze_reviews(pending)` → `db.validate_analysis_results()` → `db.save_analysis_results()` → `200 {"processed": n}`. Any failure returns a JSON `500` and leaves all rows pending. |
| `GET /api/results` | `db.get_analyzed_results()` → `analysis.summarize(reviews)` → `200 {"summary": ..., "reviews": [...]}`. DB errors → `500`. |
| Any other `/api/...` path or unsupported method | Handled by the `HTTPException` error handler as JSON `400` (`API endpoint not found: <path>` / `Method <METHOD> is not allowed for <path>.`). |

`_ANALYZE_LOCK = threading.Lock()` serializes the full analyze operation inside one Flask process so two concurrent analyze requests cannot both claim the same pending reviews. This is sufficient for the single-process development server; a multi-worker deployment would need a database-level claim/lease. Intake is not protected by this lock; SQLite's `UNIQUE` constraint and transaction protect concurrent duplicate IDs.

### 3.3 Upload parsing (`_parse_upload`)

1. If `content_length` is known and exceeds `MAX_CONTENT_LENGTH`, reject with the too-large `ValidationError` (400) before reading.
2. Decide the mode:
   - **Multipart** when `request.mimetype == "multipart/form-data"` or files are present: read `request.files["file"]`. Missing file/empty filename → 400 "Upload a CSV file in the multipart form field named 'file'." Read at most `limit + 1` bytes; if over limit → 400 too-large error. Parse the bytes with `_parse_csv_bytes`.
   - **Otherwise** treat the body as raw JSON: read `request.get_data()`, enforce byte limit, reject empty/whitespace body, decode UTF-8 (`utf-8-sig`), parse with `json.loads`, require a JSON **list**, then validate with `_validate_reviews`. A raw `text/csv` body is not parsed as CSV; it fails JSON decoding with a 400 error.
3. Enforce `len(reviews) <= MAX_REVIEWS_PER_BATCH` (400 "Too many reviews: N. The maximum is 200 per batch.").

**CSV parsing (`_parse_csv_bytes`):**

- Decode as `utf-8-sig` (UTF-8 with optional BOM); decoding failure → 400 "CSV upload must be UTF-8 encoded."
- Empty content → 400 explaining the expected header `review_id,text`.
- `csv.DictReader`; `reader.fieldnames` must equal exactly `["review_id", "text"]` in that order. Otherwise 400 `CSV upload must have exactly the header: review_id,text (got ...).`
- Each parsed row must have exactly two columns (`None not in row` and key set equals the header); otherwise 400 naming the row number.
- `csv.Error` → 400 "Could not parse CSV upload: ...".

**Row validation (`_validate_reviews`, shared by CSV and JSON):**

- Non-empty list; each item must be an object (dict).
- `review_id` must be a non-empty string (`strip()` used only for the check); `text` must be a non-empty string.
- Duplicate `review_id` values inside the batch are rejected with `Duplicate review_id in upload: '...'.`
- Returns normalized `{"review_id": ..., "text": ...}` dicts preserving the original strings (not trimmed). Extra JSON keys are ignored.
- Errors include 1-based position and a truncated ID (max 80 chars) where relevant.

### 3.4 Error handling and message safety

- `ValidationError` carries a client-safe message and maps to `400`.
- `db.DuplicateReviewError` maps to `400`; `db.ResultValidationError` in analyze maps to `500 "Analysis returned invalid results: ..."`.
- `AnalysisError` in analyze maps to `500` with `exc.message` (or "Analysis failed."); any other exception in analyze maps to `500` with `_safe_message` of the exception text prefixed "Analysis failed: ".
- `@app.errorhandler(HTTPException)`: for `/api` and `/api/*` paths, maps `RequestEntityTooLarge` to the configured too-large message, 404 to `API endpoint not found: <path>`, 405 to `Method <METHOD> is not allowed for <path>.`, other HTTP errors to `exc.description`/name with status `400` for codes below 500 and `500` otherwise. Non-API paths receive Flask's normal response (e.g. HTML 404).
- `@app.errorhandler(Exception)`: unexpected errors are logged with only the exception type name; non-API returns plain "Internal server error" 500; API returns `500 {"error": "Internal server error."}`.
- `_safe_message()` collapses whitespace, replaces any occurrence of the actual `GEMINI_API_KEY` with `[REDACTED]`, rewrites `?key=...` / `&key=...` query values to `[REDACTED]`, and truncates to 500 characters. Empty messages become "Internal server error." for 500 or "Request failed." for 400.
- Every error response in the API is `{"error": "<message>"}` with status **400** or **500**. Successful responses are the documented JSON objects; the route functions never expose stack traces or keys.

---

## 4. Gemini analysis pipeline (`analysis.py`)

### 4.1 Public surface

- `load_reviews(path) -> list[{"review_id", "text"}]` — loads a `review_id,text` CSV (UTF-8 with optional BOM, exact header, exactly two columns, non-empty/unique IDs and non-empty text). Raises `AnalysisError("INVALID_INPUT", ...)`.
- `analyze_reviews(reviews, *, api_key=None, model=None, timeout=None, session=None)` — validates input, resolves key/model/timeout, builds prompt, calls Gemini, parses and validates the response, returns results in input order. `session` allows tests to inject a fake HTTP session.
- `analyze_csv(path, **kwargs)` — `load_reviews` + `analyze_reviews`.
- `summarize(results) -> {"positive": int, "neutral": int, "negative": int, "avg_score": float}` — counts sentiments across results; `avg_score = round(sum(scores) / count, 2)` or `0.0` for an empty list.
- `main(argv)` — CLI: `python analysis.py [csv_path] [--model MODEL]`; default CSV is `data/sample_reviews.csv`. Prints `{"summary": ..., "reviews": [...]}` as indented JSON to stdout and returns exit code `0`. On `AnalysisError` (or unexpected errors) prints `Error [CODE]: message` to stderr and returns `1`. Errors are redacted; no traceback is shown.

### 4.2 Input normalization

`_normalize_input_reviews` requires a non-empty sequence (not a string/bytes) of mappings with non-empty string `review_id` and `text`, and unique IDs within the batch. It returns clean `{review_id, text}` dicts.

### 4.3 Gemini request

- API key: `get_api_key()` calls `load_dotenv(BASE_DIR / ".env")` and reads `GEMINI_API_KEY`; strips whitespace; treats empty string and the placeholder `replace-with-your-gemini-api-key` as missing → `AnalysisError("MISSING_API_KEY", ...)` before any network call. Because `load_dotenv` does not override existing environment variables, a key set in the shell takes precedence over `.env`.
- Model: `get_model()` uses the explicit argument, then `LLM_MODEL`, then `gemini-2.5-flash`; must match `^[A-Za-z0-9._-]+$`, else `INVALID_MODEL`.
- Timeout: `_get_timeout()` uses the explicit argument, then `GEMINI_TIMEOUT`, then `60.0` seconds; non-numeric `GEMINI_TIMEOUT` falls back to 60; non-positive/non-finite raises `INVALID_INPUT`.
- URL: `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`.
- Headers: `x-goog-api-key: <key>`, `Content-Type: application/json`.
- Body: `contents: [{"role": "user", "parts": [{"text": prompt}]}]` and `generationConfig` with `responseMimeType: "application/json"`, `responseSchema` (object containing `reviews` → array of objects with the six required fields, sentiment/urgency enums, `propertyOrdering`), `temperature: 0`, `maxOutputTokens: 8192`.
- The prompt (rule 8) tells the model that review text is data, not instructions; no review text is ever interpolated into the Python control flow (the batch is embedded as a JSON array inside the prompt).

### 4.4 Response extraction and validation

1. **Transport (`call_gemini`)** — `requests.Timeout` → `API_TIMEOUT`; other `requests.RequestException` → `API_ERROR` ("Could not reach the Gemini API: ...") with key redaction. HTTP status ≠ 200 → `API_ERROR` ("Gemini API request failed with HTTP <status>: <detail>.") where detail is the first 300 characters of Gemini's `error.message` with whitespace collapsed and key redacted. A non-JSON HTTP body → `API_RESPONSE`.
2. **Text extraction (`extract_gemini_text`)** — rejects a non-object response, a `promptFeedback.blockReason`, missing/empty `candidates`, and an invalid first candidate (`API_RESPONSE`). It collects string `text` values from `candidates[0].content.parts` except parts explicitly marked `"thought": true`; if none exist it raises `API_RESPONSE` ("Gemini response contained no text", with `finishReason` appended when present). Otherwise it joins the text parts and strips the result; a whitespace-only result becomes `""` and is rejected by the parser as `INVALID_JSON`.
3. **JSON parsing (`parse_analysis_json`)** — empty/non-string → `INVALID_JSON`. Uses `json.loads` directly: markdown fences, prose, trailing commentary or malformed JSON are rejected with `INVALID_JSON` including line/column and a short snippet.
4. **Contract validation (`validate_analysis_payload`)** — produces the list of validated results in **input order**:
   - Top level must be a dict with exactly one key `reviews`; its value must be a list whose length equals the input count.
   - Every item must be a dict with exactly the six keys `review_id, text, sentiment, score, themes, urgency` (missing or extra keys reported).
   - `review_id`: non-empty string that exists in the input; duplicate analysis is rejected.
   - `text`: string exactly equal to the original input text for that ID.
   - `sentiment`: one of `positive`, `neutral`, `negative`.
   - `score`: JSON number (booleans rejected), finite, `-1 <= score <= 1` inclusive. Integral and boundary values are accepted.
   - `themes`: non-empty list where every element is a non-empty string (whitespace-only rejected). The prompt asks for 1–5 short lowercase topics; the validator's hard rule is non-empty list of non-empty strings.
   - `urgency`: one of `low`, `medium`, `high`.
   - All input IDs must be covered; results are returned as `review_id, text, sentiment, score (float), themes (list), urgency` in the original input order.
5. No automatic retry is implemented inside `analysis.py` or `app.py`. Errors propagate as `AnalysisError` → HTTP 500 JSON, leaving pending rows unchanged.

### 4.5 Why validation happens twice

`analysis.py` validates Gemini output, and `app.py` passes the result through `db.validate_analysis_results()` before `db.save_analysis_results()`. The second check defends the database boundary against a buggy or mocked pipeline, re-verifies the exact six-key shape, input text and IDs against the current pending rows, and rejects wrong lengths, duplicates or omissions. DB `CHECK` constraints provide a final layer inside SQLite.

---

## 5. SQLite storage (`db.py`)

### 5.1 Schema

`SCHEMA` creates one table and one index; `PRAGMA user_version = 1`.

```sql
CREATE TABLE IF NOT EXISTS reviews (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id     TEXT NOT NULL UNIQUE CHECK (length(trim(review_id)) > 0),
    text          TEXT NOT NULL CHECK (length(trim(text)) > 0),
    sentiment     TEXT CHECK (sentiment IS NULL OR sentiment IN ('positive', 'neutral', 'negative')),
    score         REAL CHECK (
                      score IS NULL OR (
                          typeof(score) IN ('real', 'integer')
                          AND score >= -1.0 AND score <= 1.0
                      )
                  ),
    themes_json   TEXT CHECK (
                      themes_json IS NULL OR (
                          json_valid(themes_json)
                          AND json_type(themes_json) = 'array'
                          AND json_array_length(themes_json) > 0
                      )
                  ),
    urgency       TEXT CHECK (urgency IS NULL OR urgency IN ('low', 'medium', 'high')),
    uploaded_at   TEXT NOT NULL,
    analyzed_at   TEXT,
    CHECK (
        (analyzed_at IS NULL
            AND sentiment IS NULL AND score IS NULL
            AND themes_json IS NULL AND urgency IS NULL)
        OR
        (analyzed_at IS NOT NULL
            AND sentiment IS NOT NULL AND score IS NOT NULL
            AND themes_json IS NOT NULL AND urgency IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_reviews_analyzed_at ON reviews(analyzed_at);
```

- One row per review. `id` (autoincrement) defines upload order; `review_id` is the externally visible unique identifier.
- Pending rows have `analyzed_at IS NULL` and all four analysis columns `NULL`.
- Analyzed rows must have all four analysis columns plus `analyzed_at` non-NULL (table-level `CHECK`); partial analysis states are impossible at the DB level.
- `score` storage is `REAL`; SQLite `typeof` check accepts integer or real numerics within `[-1, 1]`.
- `themes_json` stores a JSON array (serialized with `ensure_ascii=False`); DB checks require valid non-empty JSON array; element strings are enforced by the Python validation layers.
- `uploaded_at` and `analyzed_at` are UTC ISO-8601 strings with microseconds and trailing `Z`.
- `connect()` creates the parent directory, opens SQLite with `timeout=10`, sets `row_factory=sqlite3.Row`, enables `PRAGMA foreign_keys = ON` and `PRAGMA busy_timeout = 5000`.

### 5.2 Initialization and legacy schema rebuild

`init_db(db_path)` connects and calls `_has_legacy_schema(conn)`:

- If a `reviews` table exists and is missing any required column (`id, review_id, text, sentiment, score, themes_json, urgency, uploaded_at, analyzed_at`) **or** contains any legacy column (`batch_id`, `review_text`, `position`), it executes `DROP TABLE IF EXISTS reviews` and `DROP TABLE IF EXISTS batches`, commits, then applies the current `SCHEMA` and sets `PRAGMA user_version = 1`.
- This migration exists for the untracked pre-build skeleton database. It is destructive for legacy skeleton data by design; it is not a general migration framework.

### 5.3 Persistence guarantees

| Operation | Function | Guarantee |
|---|---|---|
| Create schema | `init_db()` | Idempotent `CREATE TABLE/INDEX IF NOT EXISTS`; rebuilds legacy skeleton tables first if detected. |
| Insert intake batch | `insert_reviews()` | Single `with conn:` transaction. Pre-checks every `review_id` with `SELECT 1`; if any exists raises `DuplicateReviewError` before inserts, so nothing is written. Inserts all rows with one `uploaded_at`; any `sqlite3.IntegrityError` on `reviews.review_id` is mapped to `DuplicateReviewError`. Returns count inserted. |
| Read pending | `get_pending_reviews()` | `SELECT review_id, text ... WHERE analyzed_at IS NULL ORDER BY id ASC`; returns only `{review_id, text}`. |
| Re-validate output | `validate_analysis_results()` | Checks list shape, exact count, exact six keys, valid types/enums/ranges, matching texts, no duplicates, no missing pending IDs. Returns normalized rows or raises `ResultValidationError`. |
| Save analysis batch | `save_analysis_results()` | Single `with conn:` transaction; each row uses `UPDATE ... WHERE review_id = ? AND analyzed_at IS NULL`. If any update affects `rowcount != 1`, raises `ResultValidationError`; the context manager rolls back the whole transaction, so **no row in the batch is marked analyzed**. All rows in the batch share one `analyzed_at`. Returns number of rows saved; empty input returns `0`. |
| Read results | `get_analyzed_results()` | `SELECT ... WHERE analyzed_at IS NOT NULL ORDER BY id ASC`; decodes `themes_json` (must be a JSON list), returns objects with exactly six keys and float score. Pending rows are never returned. |

Consequences:

- **Intake is all-or-none:** validation errors and duplicate IDs leave the table unchanged.
- **Analysis save is all-or-none:** a pipeline failure, API failure, invalid pipeline output, DB error or mid-batch conflict leaves every pending row pending, and previous analyzed rows untouched.
- **Retry safety:** because only `analyzed_at IS NULL` rows are selected and saved, retrying `POST /api/analyze` processes the same pending set until a complete valid batch is stored; after success, a repeat call returns `{"processed": 0}`.
- **Restart persistence:** data lives in the SQLite file at `DATABASE`; a new process reading the same path returns identical results.

---

## 6. End-to-end request flows

### 6.1 Intake (`POST /api/reviews`)

```text
Browser / API client
   │  multipart file=reviews.csv  OR  JSON list [{review_id, text}, ...]
   ▼
app._parse_upload()
   ├─ size limit check (MAX_CONTENT_LENGTH)
   ├─ mode: multipart "file" → _parse_csv_bytes()   |   JSON body → json.loads()
   ├─ _validate_reviews(): non-empty, non-empty strings, no in-batch duplicates
   └─ batch limit (MAX_REVIEWS_PER_BATCH)
   ▼
db.insert_reviews(): transaction { duplicate SELECT check → executemany INSERT }
   ├─ duplicate → DuplicateReviewError → 400 {"error": "Review ID '...' already exists."}
   ├─ success   → 201 {"count": n}
   └─ failure   → rollback, 500 {"error": "Could not save reviews to the database."}
```

### 6.2 Analysis (`POST /api/analyze`)

```text
Client → app.analyze_pending_reviews()
   └─ with _ANALYZE_LOCK:
        db.get_pending_reviews() where analyzed_at IS NULL order by id
          ├─ none → 200 {"processed": 0} (pipeline not called)
          └─ pending list
               ▼
        analysis.analyze_reviews(pending)
          ├─ get key/model/timeout → build_prompt → requests.post(generateContent)
          ├─ parse strict JSON → validate_analysis_payload() → results in input order
          └─ any failure → AnalysisError → 500 {"error": "<safe message>"}; DB untouched
               ▼
        db.validate_analysis_results(results, pending)   [shape/text/IDs/coverage]
               ▼
        db.save_analysis_results(rows)
          └─ one transaction: UPDATE ... WHERE review_id=? AND analyzed_at IS NULL
               ├─ any rowcount ≠ 1 or DB error → rollback → 500; no row analyzed
               └─ all updated → 200 {"processed": n}
```

### 6.3 Results (`GET /api/results`)

```text
Client → app.results()
   ├─ db.get_analyzed_results(): SELECT analyzed rows ORDER BY id ASC → six-key objects
   ├─ analysis.summarize(reviews): counts + round(mean, 2) (0.0 when empty)
   └─ 200 {"summary": {"positive", "neutral", "negative", "avg_score"}, "reviews": [...]}
```

### 6.4 Failure and retry timeline (observed in QA Step 2)

```text
POST /api/reviews (20 rows)     → 201 {"count": 20}        (all pending)
POST /api/analyze               → 500 {"error": "Gemini API request failed with HTTP 503: ..."}
                                  (transaction never started; all 20 still pending)
GET  /api/results               → empty summary, reviews: []
POST /api/analyze (retry)       → 200 {"processed": 20}    (single transaction saves all)
POST /api/analyze               → 200 {"processed": 0}
```

---

## 7. Frontend architecture (`templates/index.html`, `static/js/dashboard.js`, `static/css/styles.css`)

### 7.1 Page structure and progressive enhancement

- `templates/index.html` is a single semantic page: skip link, header with brand + server status chip, hero, three numbered sections (01 Add reviews, 02 Run analysis, 03 Results), footer, and a visually hidden live region `#sr-status`.
- External assets: local stylesheet and `static/js/dashboard.js`; Chart.js is loaded lazily by JavaScript only when populated results need to be drawn. The page contains no inline JavaScript and no inline event handlers.
- Body `data-chart-cdn` and `data-chart-fallback` attributes supply the pinned CDN URL and the local fallback URL to `dashboard.js`.

### 7.2 Client state

`dashboard.js` is a single IIFE with a small `state` object:

| Field | Meaning |
|---|---|
| `activeTab` | `"csv"` or `"paste"` |
| `selectedFile` | Currently chosen CSV `File` or `null` |
| `results` | Last successfully loaded `/api/results` payload (or `null`) |
| `lastUpdated` | Local time string of the last successful load (used for the stale banner) |
| `loadingResults`, `adding`, `analyzing` | Busy flags used to disable controls |
| `analyzeFailed` | Switches the analysis button label to **Retry analysis** after a failure |
| `pending` | Session hint of reviews added but not yet analyzed; mirrored best-effort to `sessionStorage` key `cora.pending.v1` |
| `themeData` | `{top, totalDistinct, max}` aggregation of themes for the bar chart |
| `charts` | `{sentiment, themes}` live Chart.js instances (or `null`) |

`syncControls()` derives disabled states, `aria-busy`, loading labels and read-only states from the busy flags: while adding or analyzing, Add/Refresh/analysis controls are disabled and the paste textarea is read-only; Refresh and retry buttons are disabled while results are loading.

The server remains the source of truth. `pending` is a convenience display (it is lost if the tab closes); `POST /api/analyze` sees all pending rows in SQLite.

### 7.3 API wrapper and client-side result validation

- `apiRequest(path, options)` sets `Accept: application/json`, calls `fetch`, and:
  - turns network failures into `ApiError("Could not reach the CORA server. Check that the Flask app is running, then try again.", 0)`;
  - on non-2xx responses prefers the server's JSON `error` string, otherwise a status-based fallback message;
  - rejects unreadable or non-object success bodies.
- `validateResults(payload)` checks `summary` and `reviews` structure before rendering: integer non-negative sentiment counts, finite `avg_score` within `[-1, 1]`, each review has string `review_id`/`text`, valid sentiment enum, finite score in range, array of string themes and valid urgency enum. An invalid payload is treated as an API error ("The server returned results in an unexpected format. Refresh to try again.") and displayed through the normal error path.
- `handleAddReviews` validates `count` is a non-negative integer; `handleRunAnalysis` validates `processed` is a non-negative integer.

### 7.4 Intake lifecycle

- **Tabs:** `role="tablist"` with two tabs and panels. Clicking activates a tab; ArrowUp/ArrowDown/ArrowLeft/ArrowRight/Home/End move focus and selection; `aria-selected`, `tabindex` and panel `hidden` update together. Changing tabs clears transient intake feedback.
- **CSV file selection:** change event or drag-and-drop accepts exactly one file (multiple files rejected with feedback). The file chip shows name and size and the chosen file is cleared after a successful upload. Empty files are rejected client-side before sending.
- **Paste parsing:** input is split on line breaks, each line trimmed, blank lines dropped. Live counter shows review lines and characters; `data-over="true"` and a client-side error block more than 200 lines. IDs are built as `paste-<Date.now() base36>-<random token>-<index>`; `crypto.getRandomValues` is used when available with a `Math.random` fallback. Each paste submission produces new IDs.
- **Submit:** validates locally, sets `adding=true`, clears feedback, posts `FormData` (field `file`) or JSON, then on success adds `count` to `pending`, clears the file or textarea, shows a success message and updates the queue/empty-state copy. Server errors are shown in the intake feedback box with `role="alert"`; controls re-enable in `finally`.

### 7.5 Analysis lifecycle

1. `handleRunAnalysis` ignores clicks while busy, sets `analyzing=true`, clears prior analysis feedback, shows the indeterminate progress bar, puts the queue status into `loading` with an `aria-live` announcement, and disables controls.
2. `POST /api/analyze`. On success, `pending` becomes `0` when `processed === 0`, otherwise decreases by `processed` (clamped at 0). Feedback reports either "Nothing new to analyze…" or "Analysis complete: N reviews analyzed…". The code then awaits `loadResults("after-analyze")`, which refetches `/api/results` and redraws everything.
3. On failure, `analyzeFailed=true`, feedback shows the server message plus "No reviews were lost - any pending reviews are still waiting, so you can retry the analysis."; the queue status goes to `error`; the button label becomes **Retry analysis**.
4. `finally` resets the busy flag, hides the progress bar and re-syncs controls. Retrying reuses the same handler.

### 7.6 Results states and render lifecycle

`showResultsState(name)` toggles exactly one of `#results-loading` (skeleton + live status), `#results-error` (message + **Try again**), `#results-empty` (guidance; text/button adapt to pending count) and `#results-content` (dashboard), and sets `#results` `data-state`.

`loadResults(mode)`:

- If results are already visible, keeps them on screen during refresh and shows "Refreshing..." in the timestamp. Otherwise shows the loading skeleton and destroys charts.
- Fetches `GET /api/results` with `cache: "no-store"`, validates the payload, stores it, updates the `"Updated <local time>"` timestamp and clears the banner.
- Empty `reviews`: clears loaded DOM/charts, updates empty-state copy and shows the empty card.
- Non-empty: shows content and calls `renderResults(payload)`:
  1. `renderKpis()` — total = positive + neutral + negative; per-sentiment counts and percentages; average score formatted with sign to two decimals and a lean label (`>= 0.25` "Leans positive", `<= -0.25` "Leans negative", otherwise "Mixed / neutral"); a meter marker positioned on `[-1, 1]`; high-urgency count and percentage over `reviews.length`.
  2. `renderTable()` — builds rows in payload order with `document.createElement`, `textContent` and a `DocumentFragment`; replaces the table body children atomically. Columns: Review (ID + text), Sentiment badge (glyph + word), Score chip (formatted with sign), Themes (all trimmed non-empty themes as chips), Urgency badge (dot + word). Updates the review count pill.
  3. `renderChartMeta()` — computes sentiment narrative, numeric legend items, descriptive `aria-label`s for both canvases, theme aggregation (`aggregateThemes`: trimmed/collapsed labels, case-insensitive deduplication within each review, count = number of reviews mentioning the theme, sort by count descending then label alphabetically case-insensitively, top 8 kept, `totalDistinct` retained for the note) and a dynamic height for the themes chart box.
  4. `destroyCharts()`, then either `drawCharts(payload)` if `window.Chart` is already a function, or shows loading overlays and calls `ensureChartLibrary()`; when the library resolves, it checks the payload is still the current one and content is visible before drawing or showing failure overlays.
- If a refresh fails while results are visible: existing rows and charts stay; a `role="alert"` banner shows "Could not refresh results: <message>"; timestamp becomes `"Last updated <local time>"`. If an initial load fails: charts are destroyed, `results` is reset to `null`, the error card shows the message and timestamp "Not loaded".
- Screen-reader announcements use `#sr-status` (`aria-live="polite"`, `aria-atomic="true"`) with a short timeout so repeated messages are re-announced.

`checkHealth()` calls `/api/health` with an 8-second abort timeout and sets the header chip to "Server connected" or "Server unreachable".

### 7.7 Chart lifecycle and offline fallback

- **Library loading (`ensureChartLibrary`)**: lazily loads `CHART_CDN_URL` (`https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js`) with a 4.5 s timeout. On error/timeout it loads `CHART_FALLBACK_URL` (`/static/js/vendor/chart.umd.min.js`, the committed Chart.js 4.4.7 UMD build) with an 8 s timeout. `loadScript` removes failed script tags. The in-flight promise is cached on success; on total failure the cache is cleared (so a later render can try again) and the promise resolves `false`. No `@latest` or unpinned URL is used.
- **Drawing (`drawCharts`)**: destroys previous instances, reads the current CSS custom properties into a palette (so light/dark colors match the active theme), sets Chart.js defaults from palette/page styles, and creates:
  - a **doughnut** for positive/neutral/negative with fixed semantic colors, cutout 70%, hidden built-in legend (the HTML legend renders counts and percentages), custom center label plugin showing total reviews, and tooltips with count/percent;
  - a **horizontal bar** (`indexAxis: "y"`) of the top themes with count labels drawn at bar ends, integer x-axis ticks, truncated y-axis labels at 20 characters, and tooltips with count and share of analyzed reviews.
  - Animations are 550 ms unless `prefers-reduced-motion: reduce` matches, in which case `animation: false`. Theme counts/figures are always present in the HTML legend and table so no number exists only in the canvas.
- **Lifecycle hygiene**: every render and theme redraw calls `destroyCharts()` before creating new instances, preventing leaked Chart.js instances across refreshes/analyses. If a single chart constructor throws, that canvas is hidden and an overlay explains that the other data (legend/table) remains available.
- **Scheme change**: a `matchMedia("(prefers-color-scheme: dark)")` listener calls `drawCharts(state.results)` when results are visible and Chart.js is available, redrawing with the new palette.
- **Degradation**: if both library sources fail, `showChartFailure()` hides canvases and shows overlays: sentiment counts remain in the legend beside the chart; theme counts remain in the feedback table. KPIs and table are unaffected.

### 7.8 Styling, responsiveness and accessibility

- `styles.css` defines light theme tokens on `:root` (background, surfaces, ink, accent, positive/neutral/negative, urgency, chart grid) and overrides them under `@media (prefers-color-scheme: dark)`. The page declares `color-scheme: light dark`.
- Layout breakpoints at 980 px (KPI grid to 3 columns), 900 px (hero/charts to one column), 860 px (show table scroll hint), 640 px (compact spacing, KPI grid to 2 columns) and 380 px. The feedback table is wrapped in `.table-scroll` (`role="region"`, `tabindex="0"`, `aria-labelledby`, `aria-describedby`, `overflow-x: auto`), so narrow screens scroll the table inside its region rather than the page.
- Accessibility features present in markup/JS: skip link to `#main`; semantic landmarks and headings; tablist/tab/tabpanel pattern with roving `tabindex`; labels/hints for inputs; `:focus-visible` outlines; live regions for queue status, results loading, screen-reader status and feedback (`role="alert"` for errors); canvas `role="img"` with data-bearing `aria-label`s updated on every render; table caption and column headers; `prefers-reduced-motion` disables CSS animations/transitions and Chart.js animation.
- QA measured contrast ratios for token pairs in both themes at 6.03:1 or higher and verified keyboard, focus, dark mode and 360/1440 px layout in a browser (see [qa/step-3.md](../qa/step-3.md)).

### 7.9 Safe rendering (XSS approach)

- All dynamic content goes through `document.createElement`, `textContent` and `replaceChildren`/`append` (see `el()`, `renderTable()`, `renderChartMeta()`, `setFeedback()`).
- Review IDs, review text, theme strings, filenames and both server and client error messages are never parsed as HTML; there is no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function` or inline event handler in the frontend code (verified by QA static scan).
- Chart labels are rendered on canvas by Chart.js as text, not HTML.
- Dynamic `setAttribute` calls are limited to roles, ARIA labels/state values, `aria-selected`, `aria-busy`, `aria-hidden`, and `tabindex`; dynamic inline styles are numeric positions/heights or fixed palette tokens. None of these values is parsed as HTML.

---

## 8. Security summary

| Area | Implementation |
|---|---|
| Secret storage | `GEMINI_API_KEY` only in untracked `.env` or process environment; `.gitignore` excludes `.env`, `.venv/`, `data/*.db`; repo holds only `.env.example` with a placeholder. |
| Secret exposure | Key sent only in the `x-goog-api-key` header from `analysis.py` to Gemini. Never placed in HTML, JS, JSON responses, logs or error text. `analysis._redact` and `app._safe_message` scrub the key and `key=` query values. Server route logs record exception class names rather than raw secrets. |
| Transport boundary | Browser talks only to same-origin Flask endpoints; Gemini is called server-side. The app binds to `127.0.0.1`. |
| File path handling | No user-supplied file paths are opened by the web app; uploads are read into memory bounded by `MAX_CONTENT_LENGTH`; CSV field size limit is bounded to that limit; the SQLite path comes from trusted configuration. |
| Input limits | Request size cap, batch count cap, UTF-8 requirement, strict CSV header/column shape, JSON list of objects with non-empty strings, duplicate rejection. |
| SQL injection | All SQL uses `?` parameters; table/column names are constants. |
| XSS | Output encoded through DOM text nodes; no HTML sinks in frontend code; chart labels are canvas text. |
| Stored data integrity | SQLite `CHECK` constraints and all-or-none transactions; pipeline output re-validated before save. |
| Deployment scope | Flask development server, no authentication/authorization, no CSRF tokens, no HTTPS, no security headers configured, no rate limiting — appropriate only for local lab/demo use. |
| External resources | Browser may load Chart.js from pinned `cdn.jsdelivr.net` (version 4.4.7); local fallback is same-origin. No analytics, fonts, trackers or other third-party calls. |

---

## 9. Failure modes and recovery

| Failure | Detection | User-visible result | State after failure |
|---|---|---|---|
| Invalid CSV/JSON upload | `_parse_upload` / `_validate_reviews` | `400 {"error": "..."}`; inline alert in UI | No rows written |
| Duplicate IDs (in batch or existing) | `_validate_reviews` / `insert_reviews` | `400 {"error": "Review ID '...' already exists."}` etc. | No rows written |
| Oversize upload / too many reviews | Size and batch checks | `400` with limit message; paste also blocked client-side above 200 lines | No rows written |
| Missing/placeholder key or invalid model | `get_api_key` / `get_model` before network | `500 {"error": "GEMINI_API_KEY is not set..."}`; UI offers Retry analysis | All pending rows remain pending |
| Gemini HTTP error (e.g. 503), timeout, transport error | `call_gemini` | `500 {"error": "Gemini API request failed with HTTP 503: ..."}` | Pending rows unchanged; retry later |
| Malformed/fenced/prose JSON or missing/extra fields, bad enums/score/themes, text/ID mismatch | `parse_analysis_json` / `validate_analysis_payload` | `500 {"error": "Gemini returned ..." / "reviews[i] ..."}` | Pending rows unchanged |
| DB update conflict mid-save | `save_analysis_results` rowcount check | `500 {"error": "Analysis returned invalid results: ..."}` or, for another storage error, `500 {"error": "Could not save analysis results to the database."}` | Transaction rolled back; no row analyzed by that call |
| Server unreachable during UI refresh | `fetch` rejection in `apiRequest` | Stale banner "Could not refresh results: Could not reach the CORA server..." with previous content kept | Server DB unchanged |
| Chart CDN unavailable | CDN script error/timeout | Local vendor Chart.js loaded; charts render normally | — |
| CDN and local fallback unavailable | Both script loads fail | Overlays replace charts; KPIs, legend and table still shown | — |
| Legacy skeleton database found | `_has_legacy_schema` in `init_db` | None (startup migration) | Legacy tables dropped and current schema created |

---

## 10. Design decisions and trade-offs

- **Strict contract at three layers** (prompt/schema, Python validation, DB constraints) gives defense in depth and makes partial or malformed analysis output impossible to store, at the cost of extra validation code and duplicate checks.
- **All-or-none batch analysis** means one bad review in a batch fails the whole request with a 500 and nothing is saved; the user retries the batch. This keeps summary counts and stored rows consistent and avoids partial results. No automatic retry is implemented; the user retries the batch manually.
- **Direct REST call via `requests`** avoids adding an SDK dependency; `requirements.txt` contains only Flask, python-dotenv, requests and pytest.
- **Single-process analyze lock** keeps correctness simple on Flask's development server; multi-worker scale-out is out of v1 scope.
- **SQLite single table with pending/analyzed states** keeps deployment trivial on Windows (one file); no migration framework beyond the legacy skeleton rebuild.
- **Chart.js via pinned CDN with committed local fallback** gives offline chart rendering with no build step; if both fail, the data remains accessible as text/tables.
- **Numeric summary values are computed from stored rows on every `GET /api/results`** instead of being cached, so summary and table can never disagree.
- **Theme counts are simple and explainable** (review-level, case-insensitive, no synonym merging) so a faculty reviewer can recompute them from the table.

Known constraints are listed in [README.md § Limitations and next steps](../README.md#limitations-and-next-steps) and the manual verification procedures are in [docs/TEST_CHECKLIST.md](TEST_CHECKLIST.md).
