# QA Report — Step 2: Backend API and SQLite Persistence

- **Verdict:** **PASS**
- **Owner:** Backend
- **Commit under test:** `abd0c58c8de774975d4519ac434ca39f7c62600f` (`feat(backend): wire review intake, analysis and results API`)
- **QA branch:** `qa/step-2` (created at Backend's commit; this report committed on `qa/step-2` only)
- **Report date:** 2026-12-24 (IST)

## Commands run and observed results

| Check | Command | Observed result |
|---|---|---|
| Branch / working tree before report | `git status --porcelain=v1 -b` | `## qa/step-2` only; clean tree |
| Commit scope | `git diff --name-only abd0c58^ abd0c58` | `app.py`, `db.py`, `tests/conftest.py`, `tests/test_api.py`, `tests/test_skeleton.py` only (5 owned files) |
| Diff hygiene | `git diff --check abd0c58^ abd0c58` | No output (clean) |
| `.env` handling | `git check-ignore -v .env`; `git ls-files --error-unmatch .env`; `git ls-tree -r --name-only abd0c58` | Ignored by `.gitignore:2:.env`; not tracked (`error: pathspec '.env' did not match any file(s) known to git`); no `.env` in commit tree |
| Secret scan of commit | In-memory read of `.env` key, substring scan of every file in `abd0c58` tree (key never printed) | `key_configured= True`; `key_in_commit_file_hits= []` |
| Full test suite | `.venv\Scripts\python.exe -m pytest -q` | **`162 passed in 1.95s`** |
| API route tests | `.venv\Scripts\python.exe -m pytest -q tests/test_api.py` | `87 passed in 1.85s` |
| Analysis tests | `.venv\Scripts\python.exe -m pytest -q tests/test_analysis.py` | `70 passed in 0.12s` |
| Skeleton tests | `.venv\Scripts\python.exe -m pytest -q tests/test_skeleton.py` | `5 passed in 0.13s` (old stale skeleton test has been rewritten and passes) |
| Offline-proof run of route tests | `$env:GEMINI_API_KEY='qa-dummy-invalid-key-0000'; .venv\Scripts\python.exe -m pytest -q tests/test_api.py` | `87 passed in 1.75s`; no live Gemini call is made by route tests |
| Live end-to-end HTTP check | Standalone script in temp folder (outside repo) launching the Flask app in a real server subprocess on temporary SQLite DBs (`DATABASE` override), live key loaded by the app from `.env`, client using `requests` over `127.0.0.1` | **31/31 checks passed; failures=0** (details below) |
| Repo DB isolation | Temp DBs only; `data/cora.db` size + mtime compared before/after | Unchanged (`repo data/cora.db untouched by QA live run :: exists=True`) |

### Live end-to-end evidence (all 20 rows of `data/sample_reviews.csv`, temporary DB)

1. `GET /` → `200`, `text/html; charset=utf-8`, 2308 bytes, contains `CORA` and `dashboard.js`.
2. `GET /api/health` → `200` `{"ok":true,"data":{"status":"ok","service":"CORA"}}`.
3. `GET /api/results` (empty DB) → `200` `{"summary":{"positive":0,"neutral":0,"negative":0,"avg_score":0.0},"reviews":[]}`.
4. `POST /api/reviews` multipart CSV upload (`file=sample_reviews.csv`) → `201` `{"count":20}`.
5. `GET /api/results` before analysis → empty zero state (pending rows are not exposed).
6. First `POST /api/analyze` → `500` `{"error":"Gemini API request failed with HTTP 503: This model is currently experiencing high demand..."}` (genuine transient Gemini 503; JSON error shape, no partial results). One allowed retry after 5 s → `200` `{"processed":20}` in 11.3 s.
7. `GET /api/results` → `200`. Independent validation (contract, input echo, order, summary math) returned `problems=[]`:
   - 20 reviews in input order `R001`…`R020`; exact six keys `review_id,text,sentiment,score,themes,urgency` on each; texts exactly equal to CSV input.
   - Sentiments all in `positive|neutral|negative`; scores `-1.0`…`1.0` (mean `-0.100000`); themes lists of 3–4 non-empty strings; urgencies `low=10, high=7, medium=3`.
   - Summary `{"positive":6,"neutral":4,"negative":10,"avg_score":-0.1}`; counts match actual sentiments and `avg_score` matches the score mean (rounded to 2 decimals by `analysis.summarize`).
8. Second `POST /api/analyze` → `200` `{"processed":0}`.
9. Duplicate/validation errors (all JSON `{"error":"..."}`, status `400`, no rows added; results payload compared identical afterwards):
   - Duplicate existing ID `R001` via JSON → `400` `{"error":"Review ID 'R001' already exists."}`
   - Duplicate ID within CSV (`R900`) → `400` `{"error":"Duplicate review_id in upload: 'R900'."}`
   - Wrong CSV header (`id,text`) → `400` `{"error":"CSV upload must have exactly the header: review_id,text (got id,text)."}`
   - CSV with valid first row and blank second row → `400` validation error, no partial insert
   - Malformed JSON, missing `text`, JSON object instead of list, empty body → each `400` JSON error
   - `GET /api/unknown` → `400` `{"error":"API endpoint not found: /api/unknown"}`; `DELETE /api/reviews` → `400` `{"error":"Method DELETE is not allowed for /api/reviews."}`
10. Direct SQLite inspection of temp DB after server stop: `20` rows, `20` analyzed, all analysis columns populated, `user_version=1`.
11. Server restarted as a new process on the same temp DB: `GET /api/results` returned the identical 20-review payload; `POST /api/analyze` returned `{"processed":0}` (persistence across processes/connections proven).

### Live end-to-end evidence (JSON list, fresh temporary DB)

1. `POST /api/reviews` with 2-review JSON list → `201` `{"count":2}`.
2. Duplicate `J1` JSON upload → `400` `{"error":"Review ID 'J1' already exists."}`; blank text `J3` → `400` validation error.
3. `GET /api/results` before analysis → empty zero state.
4. `POST /api/analyze` (live Gemini) → `200` `{"processed":2}`.
5. `GET /api/results` → validated `problems=[]`: order `J1,J2`, exact texts, `J1` negative `-0.9` high urgency, `J2` positive `0.9` low urgency, summary `{"positive":1,"neutral":0,"negative":1,"avg_score":0.0}`.
6. Second `POST /api/analyze` → `200` `{"processed":0}`.

## Requirements verification

1. **Scope and ownership:** PASS. Commit `abd0c58` touches only Backend-owned `app.py`, `db.py`, `tests/conftest.py`, `tests/test_api.py`, `tests/test_skeleton.py`. `requirements.txt`, `.env.example`, `analysis.py`, `data/sample_reviews.csv`, docs, QA and frontend files are untouched. Tree is clean, no `.env` or key material committed.
2. **`POST /api/reviews` (CSV or JSON list):** PASS. Multipart CSV (`file` field) and raw JSON list both return `201 {"count": int}` with exact key set (live 20-row CSV and 2-row JSON runs; `app.py:265-286`).
3. **Intake validation, duplicates, bad inputs, limits:** PASS. Rejects empty/malformed/non-list JSON, missing/blank/non-string fields, duplicate IDs within and across uploads atomically, bad CSV header/encoding/columns/rows, missing multipart file, oversize uploads and batch-count limit with `400 {"error":"..."}` (`app.py:76-191`, `db.py:138-174`; covered by live checks and `tests/test_api.py` validation/limit tests).
4. **`POST /api/analyze` pending-only semantics:** PASS. Processes only `analyzed_at IS NULL` rows in upload order, returns `{"processed": int}`, returns `200 {"processed":0}` with no pending rows and does not call the pipeline then (`app.py:288-331`, `db.py:177-189`; live reruns and mocked route tests).
5. **Analysis failure handling and atomicity:** PASS. Pipeline `AnalysisError`/unexpected errors become `500 {"error":...}`; results are schema-validated before any write; saving is one transaction guarded by `analyzed_at IS NULL` with rollback if any update misses, so no partial results (`app.py:304-327`, `db.py:192-334`; live 503 left all 20 pending and the retry processed 20; error/rollback tests pass).
6. **`GET /api/results` exact envelope:** PASS. Returns exactly `summary` (`positive`,`neutral`,`negative`,`avg_score`) and `reviews`; each review has exactly the six contract keys, exact input text, score in `[-1,1]`, valid enums, non-empty themes; analysed rows in upload order; sensible empty state `avg_score: 0.0` (`app.py:333-341`, `db.py:337-369`; live 20-review and JSON runs validated with zero problems; summary math tests pass).
7. **All API errors JSON 400/500:** PASS. API HTTP errors, unknown routes/wrong methods, validation errors, DB/load/save errors and unexpected exceptions all return `{"error":"message"}` with 400 or 500 and key redaction (`app.py:218-255`; live malformed/duplicate/unknown-route checks and route tests).
8. **SQLite persistence and schema:** PASS. Real SQLite file persists upload → analyze → results across separate requests, connections and a full server process restart; legacy skeleton `reviews`/`batches` schema is rebuilt on `init_db`; CHECK constraints enforce score range, enums, non-empty themes JSON and all-or-nothing analyzed columns (`db.py:41-75,123-135`; live restart + DB file inspection; `test_skeleton.py` and `test_database_constraints_enforce_contract_ranges` pass).
9. **Tests are genuine offline mocks with valid + invalid coverage:** PASS. `tests/conftest.py` builds apps with temporary DBs. Route tests monkeypatch `analysis.analyze_reviews` via `install_fake_analysis` (valid happy paths, order restoration, summary math, pending-only, failure/rollback, invalid pipeline output) and still pass 87/87 in 1.75 s with an invalid dummy `GEMINI_API_KEY` override, proving no live network dependency. Invalid input/limit/error-shape cases are extensively covered.
10. **Live 20-review API flow with live Gemini key:** PASS. Full CSV upload → live analyze → results validation succeeded on the single allowed retry after one transient Gemini 503; all 20 sample reviews returned in order with exact texts, valid contract fields and consistent summary.

## Defects and blockers

- **None.** No Step 2 requirement is unmet and no rework is required from Backend.

## Non-blocking notes

- **CSV intake is multipart upload:** CSV must be sent as `multipart/form-data` in the field named `file`; a raw `text/csv` body is rejected with `400` (`app.py:148-160`, tested at `tests/test_api.py:665-679`). This matches "CSV upload" and the app docstring. Frontend should send `FormData` with field `file`; docs/demo curl examples should use `-F "file=@data/sample_reviews.csv"`.
- **`avg_score` rounding:** `analysis.summarize` (Step 1 code, unchanged) rounds the mean to 2 decimals; observed live `avg_score=-0.1` for exact mean `-0.100000`. Consistent with the results.
- **Single-process analyze lock:** `_ANALYZE_LOCK` (`app.py:39`) serialises analyze within one process. The stack runs Flask's single-process dev server, so this is fine for scope; multi-worker deployment would need a DB-level claim/lease. Not a Step 2 defect.
- **Runtime DB file:** `data/cora.db` exists locally as an untracked, git-ignored runtime file (24,576 bytes, mtime 16:45:44). It is not committed; the QA live run used temporary DBs and left it unchanged.
- **Transient Gemini 503:** occurred once during the first live analyze attempt; the API surfaced it correctly as `500 {"error":...}` and the single retry processed all 20 rows. Not a Backend defect.

## Gate decision

**PASS for Step 2.** Every must-have requirement is demonstrated by the committed code, 162 passing tests, and the independently executed live HTTP flows on temporary databases. The working branch `qa/step-2` contains only this QA report on top of Backend's commit `abd0c58`. Step 3 may be unblocked.
