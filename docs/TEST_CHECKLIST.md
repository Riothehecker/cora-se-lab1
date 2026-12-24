# CORA Test Checklist

Manual and automated verification checklist for CORA v1. Use it to re-verify every requirement on Windows, whether or not you have a Gemini API key.

- **Last updated:** 2026-12-24
- **Baseline verified by QA:** Steps 1–3 passed ([qa/step-1.md](../qa/step-1.md), [qa/step-2.md](../qa/step-2.md), [qa/step-3.md](../qa/step-3.md)); Step 4 documentation (this checklist and [README.md](../README.md), [docs/ARCHITECTURE.md](ARCHITECTURE.md), [docs/INCREMENTS.md](INCREMENTS.md), [docs/DEMO_SCRIPT.md](DEMO_SCRIPT.md)) is pending Project Lead / QA review.
- **Reference environment:** Windows 11, Windows PowerShell 5.1, repo `.venv` on Python 3.14.3, Flask development server on `127.0.0.1:5000`.

## How to use this checklist

Run every section in order. Each item has an **expected result**; tick items only when the observed result matches.

| Tag | Meaning |
|---|---|
| **OFFLINE** | Works with no internet and no Gemini key. |
| **LIVE** | Needs a valid `GEMINI_API_KEY` in `.env` and internet access to Google Gemini. |
| **UI** | Manual browser observation at `http://127.0.0.1:5000`. |
| **QA evidence** | Already recorded in a committed QA report; re-run only if you want independent confirmation. |

**Protect your local files**

- Never open, print, copy or commit `.env`. The tests and UI never display the key.
- Keep `data/cora.db` untouched during verification. Use a temporary database for manual server runs:

```powershell
# Run from the repo root. Start the server in Terminal A with a temp DB:
$env:DATABASE_PATH = Join-Path $env:TEMP "cora-manual.db"
Remove-Item $env:DATABASE_PATH -ErrorAction SilentlyContinue   # start clean
.\.venv\Scripts\python.exe app.py                              # Ctrl+C to stop

# Cleanup after stopping the server (Ctrl+C):
Remove-Item Env:DATABASE_PATH
Remove-Item (Join-Path $env:TEMP "cora-manual.db") -ErrorAction SilentlyContinue
```

- Run verification commands in a second terminal **without** re-setting `DATABASE_PATH`; the server process already carries it.
- PowerShell 5.1 note: `Set-Content -Encoding UTF8` writes a UTF-8 BOM and `>` writes UTF-16. Files created with `Set-Content -Encoding UTF8` are readable by CORA and by Python with `encoding="utf-8-sig"`. Use `curl.exe -o file` (not `>`) when saving JSON responses for Python checks.
- To temporarily run the server without a live Gemini call, set a placeholder key in that terminal before starting it (the process environment takes precedence over `.env`): `$env:GEMINI_API_KEY = 'replace-with-your-gemini-api-key'`. Remove it with `Remove-Item Env:GEMINI_API_KEY` before starting a live run.

---

## CHK-00 · Setup and repository hygiene — OFFLINE

| # | Check | Command / step | Expected result |
|---|---|---|---|
| 0.1 | Branch and clean scope | `git status --short --branch` | Shows your assigned branch (e.g. `feature/docs` or `qa/step-4`); only intended files are modified/untracked. No `.env` or `data/cora.db` listed. |
| 0.2 | `.env` exists locally but is ignored and untracked | `Test-Path .env`; `git check-ignore -v .env`; `git ls-files --error-unmatch .env` | `True`; `.gitignore:2:.env	.env`; Git reports `error: pathspec '.env' did not match any file(s) known to git`. |
| 0.3 | Dependencies installed | `.venv\Scripts\python.exe --version`; `.venv\Scripts\python.exe -m pip check` | Python 3.14.3 (the validated reference version); `No broken requirements found.` |
| 0.4 | Dependency list matches the stack | `Get-Content requirements.txt` | Contains only Flask, python-dotenv, requests, pytest constraints. No `google-genai`, no Node/React tooling. |
| 0.5 | Chart.js fallback exists with pinned version | `Get-FileHash static\js\vendor\chart.umd.min.js -Algorithm SHA256` | SHA-256 `206b6e8bb00fc7bba2c7ee80ca41db3e9e05ba7be0aa35abeba9cfd5357f5d0e` (matches `static\js\vendor\README.md`, Chart.js 4.4.7). |
| 0.6 | Sample dataset | `.\.venv\Scripts\python.exe -c "import csv; rows = list(csv.DictReader(open('data/sample_reviews.csv', encoding='utf-8'))); print(len(rows), 'reviews;', len({r['review_id'] for r in rows}), 'unique ids')"` | `20 reviews; 20 unique ids`. |
| 0.7 | Temp-DB server starts and health is OK | Start server with temp `DATABASE_PATH` (see above), then `Invoke-RestMethod http://127.0.0.1:5000/api/health` | `ok : True`, `data : @{status=ok; service=CORA}`. |
| 0.8 | Dashboard page and empty results | `curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:5000/`; `curl.exe -s http://127.0.0.1:5000/api/results` | `200`; `{"summary":{"positive":0,"neutral":0,"negative":0,"avg_score":0.0},"reviews":[]}`. |
| 0.9 | `.env` is not served by Flask | `curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:5000/.env` | `404`. |

**QA evidence:** Steps 1–3 reports each record `.env` ignored/untracked, no secrets in commits, and the vendor hash. Step 4 docs verification is pending QA.

---

## CHK-01 · Automated test suite — OFFLINE

All 162 Python tests mock Gemini; none needs a key or network. Test fixtures use temporary SQLite databases and never touch `data/cora.db`.

| # | Check | Command | Expected result |
|---|---|---|---|
| 1.1 | Full suite | `.\.venv\Scripts\python.exe -m pytest -q` | `162 passed` (observed 2026-12-24: `162 passed in 1.94s`; timing varies). |
| 1.2 | Analysis tests | `.\.venv\Scripts\python.exe -m pytest -q tests\test_analysis.py` | `70 passed`. |
| 1.3 | API tests | `.\.venv\Scripts\python.exe -m pytest -q tests\test_api.py` | `87 passed`. |
| 1.4 | Skeleton tests | `.\.venv\Scripts\python.exe -m pytest -q tests\test_skeleton.py` | `5 passed`. |
| 1.5 | Suite is genuinely offline | `$env:GEMINI_API_KEY='qa-dummy-invalid-key-0000'; .\.venv\Scripts\python.exe -m pytest -q; Remove-Item Env:GEMINI_API_KEY` | Still `162 passed`; no live Gemini call is made. |

**What the tests cover**

- `tests/test_analysis.py` (70): sample CSV shape; strict prompt/request schema; valid responses in input order; boundary scores; summary math; malformed/fenced/prose JSON; invalid score/sentiment/urgency/themes; text and ID mismatches; missing/duplicate/extra reviews; top-level shape; missing/placeholder key; HTTP errors with key redaction; timeouts/transport errors; unusable Gemini payloads; thought-part filtering; CLI success and error paths.
- `tests/test_api.py` (87): JSON and CSV intake including BOM/CRLF/quotes/embedded newlines; validation failures with no partial inserts; duplicate IDs within and across uploads; size and count limits; multipart field rules; raw body must be JSON; pending-only analysis and zero-pending behavior; pipeline failure leaves rows pending; pipeline output validation; rollback when any update misses; key redaction in API errors; DB CHECK constraints; JSON errors for wrong routes/methods and simulated DB failures.
- `tests/test_skeleton.py` (5): health endpoint, dashboard page render, schema creation, legacy skeleton database rebuild, sample CSV content.

**QA evidence:** Step 2 `162 passed in 1.95s`; Step 3 `162 passed in 2.00s`. Step 1 observed `70 passed` for analysis tests and `1 failed, 73 passed` full-suite due only to a stale skeleton assertion later rewritten by Backend in Step 2.

---

## CHK-02 · Analysis pipeline CLI — OFFLINE and LIVE

| # | Tag | Check | Command / step | Expected result |
|---|---|---|---|---|
| 2.1 | OFFLINE | Missing-key error path without touching `.env` | `$env:GEMINI_API_KEY='replace-with-your-gemini-api-key'; .\.venv\Scripts\python.exe analysis.py data\sample_reviews.csv; "exit=$LASTEXITCODE"; Remove-Item Env:GEMINI_API_KEY` | Prints `Error [MISSING_API_KEY]: GEMINI_API_KEY is not set. Add GEMINI_API_KEY=<your Gemini key> to .env (see .env.example) and run the command again.` to stderr; `exit=1`; no traceback. |
| 2.2 | OFFLINE | Missing CSV file | `.\.venv\Scripts\python.exe analysis.py data\does_not_exist.csv; "exit=$LASTEXITCODE"` | `Error [INVALID_INPUT]: Reviews CSV file not found: data\does_not_exist.csv`; `exit=1`. |
| 2.3 | LIVE | Analyse the 20 sample reviews | `.\.venv\Scripts\python.exe analysis.py data\sample_reviews.csv \| Set-Content -Path "$env:TEMP\cora-cli.json" -Encoding UTF8; "exit=$LASTEXITCODE"` | `exit=0`; JSON written; seconds to tens of seconds depending on Gemini load. (Requires a valid key in `.env`; omit the placeholder override.) |
| 2.4 | LIVE | CLI output structure | `.\.venv\Scripts\python.exe -c "import json,sys; d=json.load(open(sys.argv[1],encoding='utf-8-sig')); r=d['reviews']; ks={'review_id','text','sentiment','score','themes','urgency'}; print(len(r), all(set(x)==ks for x in r), sorted(set(d)), d['summary'])" "$env:TEMP\cora-cli.json"` | `20 True ['reviews', 'summary'] {...}`; 20 reviews; every object has exactly six keys; summary has positive/neutral/negative/avg_score. Observed live summaries vary per run — see CHK-08. |
| 2.5 | LIVE | Transient Gemini failure | If the run prints `Error [API_ERROR]: Gemini API request failed with HTTP 503...`, wait 5–10 s and run 2.3 once more | First attempt exits `1` with an `Error [CODE]:` line and no traceback; retry normally exits `0`. No automatic retry exists. |
| 2.6 | OFFLINE | Invalid model name rejected before network | `$env:GEMINI_API_KEY='qa-dummy-invalid-key-0000'; $env:LLM_MODEL='bad model!'; .\.venv\Scripts\python.exe analysis.py data\sample_reviews.csv; "exit=$LASTEXITCODE"; Remove-Item Env:GEMINI_API_KEY, Env:LLM_MODEL` | `Error [INVALID_MODEL]: LLM_MODEL must contain only letters, digits, dots, dashes or underscores.`; `exit=1`; no network call is made. Verified. |
| 2.7 | OFFLINE | Key never printed | `Select-String -Path "$env:TEMP\cora-cli.json" -Pattern 'AIza'` (only if you saved output) and inspect any error lines | No key material appears. Automated tests cover redaction of keys in HTTP error details. |

**Reference:** `python analysis.py --help` shows the optional `csv_path` (default `data/sample_reviews.csv`) and `--model` option. QA Step 1 ran the live CLI on `data/sample_reviews.csv` successfully (exit 0, 20 validated reviews, observed summary `positive=6, neutral=4, negative=10, avg_score=-0.09`).

---

## CHK-03 · API contract and error responses — OFFLINE + LIVE

Run the server on a temp database (CHK-00 helper). Items 3.1–3.4 and 3.6–3.10 are OFFLINE; 3.5 is LIVE.

Items 3.1–3.8 run against one temp database. **Items 3.9–3.10 need a fresh temp database:** after 3.8, stop the server with `Ctrl+C`, delete the temp database file, start the server again with the CHK-00 helper, then continue with 3.9–3.10.

| # | Tag | Check | Command | Expected result |
|---|---|---|---|---|
| 3.1 | OFFLINE | Health shape | `curl.exe -s -w " [HTTP %{http_code}]" http://127.0.0.1:5000/api/health` | `{"ok":true,"data":{"status":"ok","service":"CORA"}} [HTTP 200]`. |
| 3.2 | OFFLINE | Zero-state results | `curl.exe -s http://127.0.0.1:5000/api/results` | `{"summary":{"positive":0,"neutral":0,"negative":0,"avg_score":0.0},"reviews":[]}`. |
| 3.3 | OFFLINE | CSV upload accepted | `curl.exe -s -w " [HTTP %{http_code}]" -F "file=@data/sample_reviews.csv" http://127.0.0.1:5000/api/reviews` | `{"count":20} [HTTP 201]`. |
| 3.4 | OFFLINE | Pending rows are not exposed | Repeat 3.2 | Still the empty zero state (uploaded rows are pending until analyzed). |
| 3.5 | LIVE | Analyze, then analyze again | `curl.exe -s -w " [HTTP %{http_code}]" -X POST http://127.0.0.1:5000/api/analyze`, then repeat it | First call `{"processed":20} [HTTP 200]` (allow one retry after a transient 503 error); second call `{"processed":0} [HTTP 200]`. |
| 3.6 | LIVE | Results envelope and contract validator | `curl.exe -s -o "$env:TEMP\cora-results.json" http://127.0.0.1:5000/api/results`, then run the validator snippet below | Prints `OK 20 {'positive': ..., 'neutral': ..., 'negative': ..., 'avg_score': ...}`. All assertions pass: exact top-level keys, exact summary keys, exact six keys per review, valid enums, score in `[-1,1]`, non-empty themes, counts match sentiments, `avg_score == round(mean, 2)`. |
| 3.7 | OFFLINE | Duplicate CSV rejected atomically | Re-run `curl.exe -s -w " [HTTP %{http_code}]" -F "file=@data/sample_reviews.csv" http://127.0.0.1:5000/api/reviews` | `{"error":"Review ID 'R001' already exists."} [HTTP 400]`; results/row count unchanged. |
| 3.8 | OFFLINE | Unknown route and wrong method are JSON 400 | `curl.exe -s -w " [HTTP %{http_code}]" http://127.0.0.1:5000/api/unknown`; `curl.exe -s -w " [HTTP %{http_code}]" -X DELETE http://127.0.0.1:5000/api/reviews` | `{"error":"API endpoint not found: /api/unknown"} [HTTP 400]`; `{"error":"Method DELETE is not allowed for /api/reviews."} [HTTP 400]`. |
| 3.9 | OFFLINE | JSON list intake on a fresh temp DB | Save `[{"review_id":"P001","text":"The delivery arrived early and the packaging was perfect."}]` to `$env:TEMP\cora-paste.json` (UTF-8), then `curl.exe -s -w " [HTTP %{http_code}]" -X POST -H "Content-Type: application/json" --data-binary "@$env:TEMP\cora-paste.json" http://127.0.0.1:5000/api/reviews` | `{"count":1} [HTTP 201]`. Repeating returns `{"error":"Review ID 'P001' already exists."} [HTTP 400]`. |
| 3.10 | LIVE | JSON list end-to-end | With the 1-review `P001` from 3.9, `POST /api/analyze` then `GET /api/results` | `{"processed":1} [HTTP 200]`; results contains only `P001` as a valid six-field object; summary counts match its sentiment and `avg_score` equals its score rounded to two decimals. QA Step 2 separately verified a fresh-DB 2-review JSON flow (`J1`,`J2`) with summary `{"positive":1,"neutral":0,"negative":1,"avg_score":0.0}`. |
| 3.11 | OFFLINE | Key never exposed in HTML | `curl.exe -s http://127.0.0.1:5000/ \| Select-String -Pattern 'AIza','GEMINI_API_KEY'` | No matches. The footer mentions `.env` but never the key. |

**Validator snippet for 3.6** (PowerShell 5.1 safe):

```powershell
.\.venv\Scripts\python.exe -c "import json,sys; d=json.load(open(sys.argv[1],encoding='utf-8-sig')); s=d['summary']; r=d['reviews']; ks={'review_id','text','sentiment','score','themes','urgency'}; assert set(d)=={'summary','reviews'}; assert set(s)=={'positive','neutral','negative','avg_score'}; assert all(set(x)==ks for x in r); assert all(x['sentiment'] in ('positive','neutral','negative') and isinstance(x['score'],(int,float)) and not isinstance(x['score'],bool) and -1<=x['score']<=1 and isinstance(x['themes'],list) and x['themes'] and all(isinstance(t,str) and t.strip() for t in x['themes']) and x['urgency'] in ('low','medium','high') for x in r); assert s['positive']==sum(x['sentiment']=='positive' for x in r) and s['neutral']==sum(x['sentiment']=='neutral' for x in r) and s['negative']==sum(x['sentiment']=='negative' for x in r); assert (s['avg_score']==round(sum(x['score'] for x in r)/len(r),2) if r else s['avg_score']==0.0); print('OK', len(r), s)" "$env:TEMP\cora-results.json"
```

**QA evidence:** Step 2 live HTTP flow 31/31 checks (CSV 20 rows, JSON 2 rows, zero state, duplicate/validation errors, persistence after restart, `/api/unknown`, `DELETE /api/reviews`, 503 retry). Step 3 live browser flow cross-checked UI against `GET /api/results`.

---

## CHK-04 · Intake validation, duplicates and limits — OFFLINE

Prepare test files in `$env:TEMP` as needed. Each failure must leave existing data unchanged.

| # | Case | How to trigger | Expected result |
|---|---|---|---|
| 4.1 | Missing multipart file field | Upload with a different field name, e.g. `-F "upload=@data/sample_reviews.csv"` | `400 {"error":"Upload a CSV file in the multipart form field named 'file'."}`. Verified. |
| 4.2 | Raw CSV body (not multipart) | `curl.exe -s -w " [HTTP %{http_code}]" -X POST -H "Content-Type: text/csv" --data-binary "@data/sample_reviews.csv" http://127.0.0.1:5000/api/reviews` | `400` JSON error starting `Request body must be a valid JSON list of reviews`; no rows added. |
| 4.3 | Wrong CSV header | CSV `id,text` / `id,text` + rows; upload with `-F "file=@..."` | `400 {"error":"CSV upload must have exactly the header: review_id,text (got id,text)."}`. Verified. |
| 4.4 | Wrong column count in a row | CSV with a row containing an extra comma or missing text column | `400` error naming the file line, e.g. `CSV row 2 must contain exactly two columns: review_id,text.` for the first data row (the header is line 1). No rows added. |
| 4.5 | Empty CSV / non-UTF-8 CSV | Zero-byte `.csv`, or a file saved in Windows-1252 with non-ASCII bytes | `400` JSON error (`CSV upload is empty...` / `CSV upload must be UTF-8 encoded.`). No rows added. |
| 4.6 | Blank `review_id` or `text` | CSV row `R1,` or JSON `{"review_id":"X1","text":"   "}` | `400` JSON error about a non-empty string; nothing inserted. |
| 4.7 | Duplicate ID inside one upload | CSV with two rows `R900` | `400 {"error":"Duplicate review_id in upload: 'R900'."}`. Verified by QA Step 2. |
| 4.8 | Duplicate ID against existing data | Upload `sample_reviews.csv` twice | Second upload `400 {"error":"Review ID 'R001' already exists."}`; no extra rows. Verified. |
| 4.9 | JSON body not a list | JSON file `{"review_id":"X","text":"Y"}` posted with `Content-Type: application/json` | `400 {"error":"JSON body must be a list of reviews, each with review_id and text."}`. Verified. |
| 4.10 | Malformed JSON / empty body | JSON file `[`; or `curl.exe -s -w " [HTTP %{http_code}]" -X POST http://127.0.0.1:5000/api/reviews` | `400` JSON error; empty body gives `{"error":"Request body is empty. Upload a CSV file in the multipart field 'file' or send a JSON list of reviews."}`. Verified. |
| 4.11 | Too many reviews (batch limit) | Build a 201-item JSON list (snippet below) and upload; or paste 201 lines in the UI | `400 {"error":"Too many reviews: 201. The maximum is 200 per batch."}`. In the UI paste tab, the request is blocked client-side with the same limit message. Verified via API. |
| 4.12 | Upload too large | Create a CSV > 1 MB (snippet below) and upload with `-F "file=@..."` | `400 {"error":"Upload is too large. The maximum request size is 1 MB."}`. Verified. |
| 4.13 | Limits are configurable | In `.env` set `MAX_REVIEWS_PER_BATCH=2` or `MAX_UPLOAD_MB=2`, restart server | Enforced limits change accordingly; cover this via tests (`test_review_count_limit_from_config_applies_to_json_and_csv`, `test_upload_size_limit_derived_from_max_upload_mb`). |

**201-row test file (PowerShell 5.1 safe):**

```powershell
$rows = 1..201 | ForEach-Object { @{ review_id = "L$_"; text = "Review number $_" } }
Set-Content -Path "$env:TEMP\cora-201.json" -Encoding UTF8 -Value (ConvertTo-Json -InputObject @($rows) -Compress)
curl.exe -s -w " [HTTP %{http_code}]" -X POST -H "Content-Type: application/json" --data-binary "@$env:TEMP\cora-201.json" http://127.0.0.1:5000/api/reviews
```

**Oversize test file (>1 MB CSV):**

```powershell
Set-Content -Path "$env:TEMP\cora-big.csv" -Encoding UTF8 -Value ("review_id,text`r`nB1,`"" + ('x' * 1100000) + "`"")
curl.exe -s -w " [HTTP %{http_code}]" -F "file=@$env:TEMP\cora-big.csv" http://127.0.0.1:5000/api/reviews
```

**QA evidence:** Step 2 validated each error case on a live server and verified the results payload was identical afterward; automated tests cover all cases above including CSV BOM/CRLF/quotes/embedded newlines acceptance.

---

## CHK-05 · Persistence and database guarantees — OFFLINE + LIVE

| # | Tag | Check | Command / step | Expected result |
|---|---|---|---|---|
| 5.1 | LIVE | Restart persistence | Analyze reviews (CHK-03 3.3–3.5), stop the server with `Ctrl+C`, start it again in the same terminal with the **same** `$env:DATABASE_PATH`, then `curl.exe -s http://127.0.0.1:5000/api/results` and `curl.exe -s -w " [HTTP %{http_code}]" -X POST http://127.0.0.1:5000/api/analyze` | Results payload is identical after restart; analyze returns `{"processed":0} [HTTP 200]`. |
| 5.2 | OFFLINE / LIVE | Inspect temp DB rows | With the server stopped: `.\.venv\Scripts\python.exe -c "import db,sys; c=db.connect(sys.argv[1]); print(dict(c.execute('SELECT COUNT(*) AS total, COALESCE(SUM(analyzed_at IS NOT NULL), 0) AS analyzed FROM reviews').fetchone())); print('user_version', c.execute('PRAGMA user_version').fetchone()[0])" "$env:TEMP\cora-manual.db"` | After upload only: `{'total': 20, 'analyzed': 0}`. After successful analysis: `{'total': 20, 'analyzed': 20}`. `user_version 1`. Verified pattern on a 2-row temp DB. |
| 5.3 | OFFLINE | Schema constraints present | `.\.venv\Scripts\python.exe -c "import db,sys; c=db.connect(sys.argv[1]); print(c.execute('SELECT sql FROM sqlite_master WHERE name=? AND type=?', ('reviews','table')).fetchone()[0])" "$env:TEMP\cora-manual.db"` | DDL shows `review_id TEXT NOT NULL UNIQUE`, `CHECK` rules for sentiment/urgency/score range/`themes_json` JSON array and the paired `analyzed_at`/analysis-columns `CHECK`. |
| 5.4 | OFFLINE | DB enforces contract | Automated: `test_database_constraints_enforce_contract_ranges` in `tests\test_api.py` | Direct SQL attempts with bad score/enum/partial analysis fail with `sqlite3.IntegrityError`. |
| 5.5 | OFFLINE | All-or-none save rollback | Automated: `test_save_analysis_results_rolls_back_when_any_update_misses`, `test_analyze_invalid_pipeline_output_returns_500_and_saves_nothing`, `test_analyze_save_error_returns_json_500_and_keeps_rows_pending` | A failed batch save leaves every row pending. Run the full suite (CHK-01) to execute them. |
| 5.6 | OFFLINE | Legacy skeleton DB rebuild | Automated: `test_init_db_rebuilds_legacy_skeleton_database`. Manual: `.\.venv\Scripts\python.exe -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.executescript('CREATE TABLE reviews (id INTEGER PRIMARY KEY, batch_id INTEGER, review_text TEXT, position INTEGER); CREATE TABLE batches (id INTEGER PRIMARY KEY);'); c.execute('INSERT INTO reviews (batch_id, review_text, position) VALUES (?, ?, ?)', (1, 'Legacy', 0)); c.commit()" "$env:TEMP\cora-legacy.db"` then `.\.venv\Scripts\python.exe -c "import db,sys; db.init_db(sys.argv[1]); c=db.connect(sys.argv[1]); print([r[0] for r in c.execute('SELECT name FROM sqlite_master WHERE type=? AND name NOT LIKE ?', ('table','sqlite_%'))]); print(c.execute('SELECT COUNT(*) FROM reviews').fetchone()[0]); print([r[1] for r in c.execute('PRAGMA table_info(reviews)')])" "$env:TEMP\cora-legacy.db"` | Tables `['reviews']` (no `batches`); count `0` (legacy rows dropped); columns include `review_id`, `text`, `score`, `themes_json`, `analyzed_at`, no `batch_id`/`review_text`. |

**QA evidence:** Step 2 live flow inspected temp DB (`20` rows, `20` analyzed, `user_version=1`) and restarted the server on the same DB with identical results and `processed: 0`. Step 3 verified the UI reloads persisted results after restart.

---

## CHK-06 · Gemini failure, no partial saves and retry — OFFLINE + LIVE

| # | Tag | Check | Steps | Expected result |
|---|---|---|---|---|
| 6.1 | OFFLINE | Missing-key analysis fails safely | Start server with temp DB and `$env:GEMINI_API_KEY='replace-with-your-gemini-api-key'`; upload 1 review (CHK-03 3.9); `curl.exe -s -w " [HTTP %{http_code}]" -X POST http://127.0.0.1:5000/api/analyze`; then `GET /api/results` and CHK-05 5.2 DB inspection | `500 {"error":"GEMINI_API_KEY is not set. Add GEMINI_API_KEY=<your Gemini key> to .env (see .env.example) and run the command again."} [HTTP 500]`; results remain the empty zero state; DB `{'total': 1, 'analyzed': 0}`. Verified. |
| 6.2 | LIVE | Recover after missing key | Stop server, `Remove-Item Env:GEMINI_API_KEY`, restart with the same temp DB and valid `.env` key; `POST /api/analyze` | `200 {"processed":1}`; results now contain the pending review. |
| 6.3 | LIVE | Real transient 503 handling | If Gemini returns 503 during analyze: observe `POST /api/analyze` response, `GET /api/results`, wait ~5 s, retry | API returns `500 {"error":"Gemini API request failed with HTTP 503: ..."}`; results unchanged (zero or previous rows); retry succeeds with `processed: n`. QA Step 2 observed exactly this on its first live attempt. |
| 6.4 | OFFLINE | Pipeline errors mapped to 500 JSON and rows kept pending | Automated: `test_analyze_pipeline_error_returns_500_json_and_leaves_rows_pending`, `test_analyze_surfaces_pipeline_analysis_errors_as_500_json` | Covered by the full suite. Every `AnalysisError` becomes `500 {"error": ...}`; rows remain pending. |
| 6.5 | OFFLINE | API key redacted from errors | Automated: `test_analyze_redacts_api_key_from_pipeline_and_unexpected_errors`, `test_http_error_is_reported_and_key_is_redacted` | A fake key placed in an error string is replaced with `[REDACTED]` in the response. |
| 6.6 | OFFLINE | Analyze lock serializes calls | Code inspection `app.py` (`_ANALYZE_LOCK`) and automated route tests | One analyze at a time per process; no duplicate analysis saves. |

**QA evidence:** Step 2 live run: first analyze returned `500 {"error":"Gemini API request failed with HTTP 503: This model is currently experiencing high demand..."}`; `GET /api/results` stayed empty; one retry after 5 s returned `{"processed":20}` in 11.3 s. Step 3 live UI run: analyze completed in 3.9 s on the first attempt.

---

## CHK-07 · Dashboard UI states and workflows — UI (some steps LIVE)

Start the server with a clean temp DB and a valid key unless a step says otherwise. Open `http://127.0.0.1:5000` in a current Chrome, Edge or Firefox window; keep DevTools open on Console for unexpected errors (a deliberate 400 shows a browser "Failed to load resource … 400" message, which is expected).

| # | Tag | Check | Steps | Expected result |
|---|---|---|---|---|
| 7.1 | OFFLINE | Initial load and empty state | Open the page with an empty temp DB. Optional: throttle network to see the loading state. | Header chip "Server connected"; Results section shows the empty card "Your dashboard will appear here" with **Add reviews**; no console errors. During slow load, loading skeleton is shown and other states hidden. |
| 7.2 | OFFLINE | CSV intake success | In **01 Add reviews**, choose `data/sample_reviews.csv`, click **Add reviews**. | File chip shows `sample_reviews.csv` and size/ready text; feedback "Added 20 reviews to the database. Run analysis in step 02 to label sentiment, themes and urgency for them."; file chip clears; queue status shows "20 reviews waiting for analysis…"; empty card changes to "20 reviews waiting for analysis" with **Run analysis now**; Results stays empty. |
| 7.3 | OFFLINE | CSV intake client validation | Click **Add reviews** with no file; then remove/choose a zero-byte CSV and click again. | No-file: inline error `Choose a CSV file first, then select Add reviews.` and the file input receives focus. Empty file: inline error `The selected CSV file is empty. Choose a CSV with the review_id,text header and at least one review.` No request is sent in either case. |
| 7.4 | OFFLINE | Bad CSV header error | Create `$env:TEMP\bad-header.csv` via `Set-Content -Path "$env:TEMP\bad-header.csv" -Encoding UTF8 -Value "id,text`r`nX1,Hello"`, choose it, click **Add reviews**. | Inline error in `role="alert"` box: `CSV upload must have exactly the header: review_id,text (got id,text).`; controls re-enable; queue/results unchanged. |
| 7.5 | OFFLINE | Duplicate upload error | With the 20 sample rows already added, choose `data/sample_reviews.csv` again and click **Add reviews**. | Inline error `Review ID 'R001' already exists.`; no rows added; queue/results unchanged. QA Step 3 verified this live with 22 rows still displayed. |
| 7.6 | OFFLINE | Paste intake, counter and uniqueness | Open **Paste reviews**; observe counter; paste two lines and click **Add reviews**; paste one line and add; repeat an identical paste. | Counter shows review-line and character counts; each non-empty line becomes one review; success message `Added 1 review to the database. Run analysis in step 02 to label sentiment, themes and urgency for it.` (or `Added 2 reviews ... for them.`); textarea clears; repeated identical pastes still succeed (fresh `paste-…` IDs each time); queue count increases accordingly. QA Step 3 verified two 1-review paste submissions with unique IDs, reaching 22 rows. |
| 7.7 | OFFLINE | Paste client-side limits | Submit empty paste; paste 201 short lines and click **Add reviews**. | Empty: "Paste at least one review first - one review per non-empty line." and focus returns to textarea. 201 lines: error "Too many reviews: 201. The maximum is 200 per batch. Remove 1 line and try again."; counter shows `data-over="true"`; no request sent (check Network tab). |
| 7.8 | LIVE | Analyze loading and success | With pending reviews, click **Run analysis**. | While running: button label "Analyzing...", disabled controls, visible indeterminate progress bar, queue/status text announces analysis via `aria-live="polite"`. On success: feedback "Analysis complete: N reviews analyzed. The results below are now up to date."; Results refetch and show KPIs/charts/table; queue returns to idle. Typically 10–30 s for 20 reviews. |
| 7.9 | OFFLINE + LIVE | Analyze failure and Retry | Start server with placeholder key (CHK-06 6.1) and add 2 pasted reviews; click **Run analysis**. Then restart with real key and click **Retry analysis**. | Failure: error feedback includes the server message + "No reviews were lost - any pending reviews are still waiting, so you can retry the analysis."; button label becomes **Retry analysis**; controls re-enable; queue state error; results unchanged. After restart: Retry runs analysis and succeeds; button returns to **Run analysis**. |
| 7.10 | OFFLINE | Analyze when nothing is pending | With all reviews analyzed, click **Run analysis** again. | Feedback "Nothing new to analyze - every uploaded review is already analyzed. Results were refreshed."; results reload and stay identical. |
| 7.11 | OFFLINE | Refresh success | Click **Refresh** in Results. | Timestamp updates to `Updated <local time>` (for example `Updated 4:05:06 PM`); charts redraw cleanly (no stacked canvases or console errors); table rows unchanged; no duplicate chart instances. |
| 7.12 | OFFLINE | Initial load error and Try again | With populated results visible, stop the server and reload the page. Then restart the server and click **Try again**. | While stopped: header chip "Server unreachable"; Results shows error card "We couldn't load the results" with the network message and **Try again**. After restart and click: results load normally. |
| 7.13 | OFFLINE | Stale refresh error | With populated results visible, stop the server, click **Refresh**; then restart the server and click **Refresh** again. | First click: banner "Could not refresh results: Could not reach the CORA server. Check that the Flask app is running, then try again."; timestamp changes to `Last updated <local time>`; old rows/charts remain visible; Refresh re-enables. After restart: banner clears, timestamp updates to `Updated <local time>`. QA Step 3 verified this live. |
| 7.14 | LIVE | Paste adds to existing results | After 20 CSV rows are analyzed, paste 1 review and run analysis; repeat once more. | Each paste adds 1 pending review; analysis processes only the new review(s); table grows to 21, then 22 rows; new rows appear at the end in upload order; summaries update consistently. QA Step 3 verified 22 rows (observed summary 8/5/9, avg -0.01). |

**QA evidence:** Step 3 offline browser suite 95/95 (loading/empty/populated, analyze loading→500→retry→refresh, CSV/paste validation, XSS, CDN fallback, responsive/dark/a11y) and live browser suite 63/63.

---

## CHK-08 · KPIs, charts and table accuracy — UI + LIVE (or saved results)

With populated results visible, compare the dashboard against `GET /api/results` (save it with `curl.exe -s -o "$env:TEMP\cora-results.json" http://127.0.0.1:5000/api/results`).

| # | Check | Expected result |
|---|---|---|
| 8.1 | Total reviewed KPI | Value equals `summary.positive + summary.neutral + summary.negative` and the table row count. |
| 8.2 | Sentiment counts and percentages | KPI counts equal `summary.positive/neutral/negative`; each sub-label is `(count / total) × 100`, rounded to 1 decimal (whole numbers shown without `.0`, e.g. `30%`, `36.4%`). Positive + neutral + negative equals total. |
| 8.3 | Average score and lean | Average KPI shows the summary value to two decimals with an explicit sign for non-zero values (`+0.25`, `-0.10`, `0.00`); sub-label is "Leans positive" when `>= 0.25`, "Leans negative" when `<= -0.25`, otherwise "Mixed / neutral"; meter marker sits at `(avg + 1) / 2`. |
| 8.4 | High urgency KPI | Count equals the number of table rows with urgency badge **High**; percentage is count / table row count, rounded to 1 decimal. |
| 8.5 | Sentiment doughnut | Chart labeled Positive/Neutral/Negative with data `[positive, neutral, negative]` in that order; center text is total; legend lists count and percentage per sentiment matching the KPIs. |
| 8.6 | Themes aggregation and top 8 | For each review: trim each theme, collapse internal whitespace, deduplicate case-insensitively within that review; a theme's count is the number of reviews mentioning it. Sort by count descending, then label alphabetical (case-insensitive); show the top 8. Compare the bar labels/values, legend-less bar values and note ("<Theme> is mentioned most, in N reviews." plus "Showing the top 8 of N themes." when more than 8 distinct themes exist) against your own count from the table. |
| 8.7 | Table completeness and order | Rows appear in upload order (same `review_id` sequence as `reviews` in `/api/results`); ID, text, sentiment word, formatted score, every theme chip and urgency word match each JSON object exactly; count pill shows `N reviews`. |
| 8.8 | Chart accessibility labels | Each canvas `aria-label` states the actual counts (doughnut) or theme label/count pairs (bar); no number appears only on the canvas — the sentiment legend and full table carry the same figures. |
| 8.9 | Cross-check after refresh | After **Refresh**, all above figures still match a fresh `GET /api/results`. |

**Model output varies — do not treat one run's counts as fixed.** Observed live runs in QA:

| Run | Rows | Summary observed | Notes |
|---|---|---|---|
| QA Step 1 — live CLI on `sample_reviews.csv` | 20 | `positive=6, neutral=4, negative=10, avg_score=-0.09` | Themes 3–4 per review; urgency high=6, low=10, medium=4. |
| QA Step 2 — live API on `sample_reviews.csv` | 20 | `positive=6, neutral=4, negative=10, avg_score=-0.1` | Urgency high=7, medium=3, low=10; one transient 503 before success. |
| QA Step 3 — live UI on `sample_reviews.csv` | 20 | `positive=6, neutral=5, negative=9, avg_score=-0.1` | High urgency 6 (30%); top 8 themes out of 42 distinct theme strings. |
| QA Step 3 — after two 1-review pastes | 22 | `positive=8, neutral=5, negative=9, avg_score=-0.01` | High urgency 6 (27.3%); top 8 themes shown. |

Expected **structural** invariants every time: 20 rows (or 22 after two pastes), each with exactly six valid fields; summary counts equal actual table sentiments; `avg_score` equals the rounded mean; the dashboard matches `/api/results` at that moment; theme counts equal an independent recount.

---

## CHK-09 · XSS and safe rendering — OFFLINE (+ LIVE for table)

| # | Tag | Check | Steps | Expected result |
|---|---|---|---|---|
| 9.1 | OFFLINE | Hostile text in an error message (no Gemini needed) | On a server with a temp DB and placeholder key, create `$env:TEMP\xss.csv` with `Set-Content -Path "$env:TEMP\xss.csv" -Encoding UTF8 -Value "review_id,text`r`n<img src=x onerror=window.__xss=1>,Hello"`. Upload it once (accepted, pending), then upload it again so the duplicate-ID error contains the hostile ID. Inspect the inline error in DevTools. | Error displays the hostile ID literally as text (`Review ID '<img src=x onerror=window.__xss=1>' already exists.` or truncated); no `img` element is created inside the feedback box; `window.__xss` in Console is `undefined`. |
| 9.2 | LIVE | Hostile text rendered in the table | With a valid key, paste `Review: <img src=x onerror="window.__xss=2"> and <script>window.__xss=3</script>` as one review; run analysis; inspect the table row and Console. | Review text appears literally; `window.__xss` remains `undefined`; no injected `img`/`script` nodes in `#feedback-body`. |
| 9.3 | OFFLINE | Frontend has no HTML injection sinks | `Select-String -Path templates\index.html,static\js\dashboard.js -Pattern 'innerHTML\|outerHTML\|insertAdjacentHTML\|document\.write\|eval\(\|new Function'` | No matches (observed 0 hits on 2026-12-24). Dynamic text uses `textContent`/DOM creation. |
| 9.4 | OFFLINE | Charts handle hostile labels | Covered by QA browser suite with hostile ID/text/theme strings and hostile error messages | Chart data holds strings only as labels; no execution. |

**QA evidence:** Step 3 offline browser suite rendered hostile review ID, text, themes and error messages literally with `window.__xss` undefined and zero injected `img/script/svg` nodes; live browser suite verified HTML-like paste text (`<b>delivery</b>`) displayed literally with zero `<b>` elements in the review cell.

---

## CHK-10 · Accessibility and keyboard — OFFLINE UI

Use a populated results view so charts and legends are present. Automated contrast math is QA evidence; the rest can be checked by hand.

| # | Check | Steps | Expected result |
|---|---|---|---|
| 10.1 | Skip link | Press `Tab` on page load. | First focusable element is the "Skip to main content" link with a visible solid focus outline. |
| 10.2 | Skip link activation | Press `Enter` on the skip link. | Focus moves to the main content region (`#main`). |
| 10.3 | Tab widget keyboard support | Focus the intake tab row; press `ArrowRight`, `ArrowLeft`, `Home`, `End`. | Focus and selection move between **Upload CSV** and **Paste reviews**; only the selected tab has `aria-selected="true"` and `tabindex="0"`; matching panel is visible and the other is hidden. |
| 10.4 | Visible focus on controls | `Tab` through file input, **Add reviews**, **Run analysis**, **Refresh**, table scroll region. | Every interactive control shows a visible focus outline; the dropzone shows a focus-within outline; nothing is skipped or trapped. |
| 10.5 | ARIA live regions | Inspect DOM or Screen Reader view for `#queue-status`, `#results-loading`, `#sr-status`, feedback boxes. | `aria-live="polite"` on queue status, loading state and screen-reader status; after an error, the active feedback box has `role="alert"`. |
| 10.6 | Charts and table semantics | Inspect canvas and table container. | Both canvases have `role="img"` and data-bearing `aria-label`s; table has a caption and column headers; `.table-scroll` has `role="region"`, `tabindex="0"`, `aria-labelledby` and `aria-describedby`. |
| 10.7 | Reduced motion | In DevTools Rendering, emulate `prefers-reduced-motion: reduce` and reload; trigger an analysis/refresh. | Chart animation disabled; spinner/progress animations complete essentially instantly; no functionality lost. |
| 10.8 | Colour contrast | QA evidence: relative-luminance calculation for token pairs in both themes. | Light theme pairs 6.03:1–16.96:1; dark theme 6.35:1–16.41:1; all ≥ 4.5:1. Re-check with a contrast tool if tokens change. |

**QA evidence:** Step 3 live/offline browser suites verified skip link, tab arrow/home/end behavior, focus outlines, aria-live regions, table scroll region, `role=img` canvas labels, reduced-motion behavior and contrast token ratios.

---

## CHK-11 · Responsive layout and dark mode — OFFLINE UI

| # | Check | Steps | Expected result |
|---|---|---|---|
| 11.1 | 360 px narrow viewport | DevTools device toolbar at 360 × 740 with populated results. Run `document.documentElement.scrollWidth <= window.innerWidth` and `document.body.scrollWidth <= window.innerWidth` in Console. | Both `true`; no page-level horizontal scroll; KPI cards form a 2-column grid; hero and charts stack in one column; no interactive control is clipped. |
| 11.2 | Narrow table scroll | At 360 px, inspect the feedback table. | Table scrolls horizontally inside `.table-scroll` with the hint "Scroll the table sideways to see every column." visible; the table region is keyboard-focusable; page itself does not scroll sideways. |
| 11.3 | Desktop 1440 px | Set viewport to 1440 × 900. | KPI cards sit in one 6-column row; charts sit side by side; table fits without horizontal scrolling. |
| 11.4 | Dark mode | In DevTools Rendering emulate `prefers-color-scheme: dark` (or switch OS theme) with populated results visible. | Background becomes dark (`#0f120f`), text light (`#f2efe7`); cards/tables remain legible; charts redraw with dark palette when the scheme changes live; no console errors. Toggle back to light → charts redraw light. |
| 11.5 | Zoom / text scaling | Browser zoom 125–150% at desktop width. | No overlapping or clipped controls; layout reflows at the responsive breakpoints. |

**QA evidence:** Step 3 verified 360×740 and 1440×900 in light and dark, no overflow, KPI 2 columns at 360 px and 6 at 1440 px, contained table scroll with hint, runtime dark-scheme switch destroying and redrawing charts once, and screenshots reviewed for visual polish.

---

## CHK-12 · Offline Chart.js fallback — OFFLINE UI

Requires populated results (analyzed data in the temp DB). If you have no Gemini key, rely on QA evidence or use a locally saved analyzed DB copy (kept outside version control).

| # | Check | Steps | Expected result |
|---|---|---|---|
| 12.1 | Pinned CDN URL | Inspect `templates/index.html` (`data-chart-cdn`) and `static/js/dashboard.js` (`CHART_CDN_URL`). | URL is `https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js`; no `@latest`. |
| 12.2 | CDN blocked → local fallback | DevTools → Network → Request blocking: add `https://cdn.jsdelivr.net/*`; reload with populated results. Check Console `Chart.version`. | The CDN request fails, `/static/js/vendor/chart.umd.min.js` loads (Network tab), `Chart.version` is `"4.4.7"`, both charts render with correct data; overlays hidden. |
| 12.3 | CDN and fallback both blocked | Also block `/static/js/vendor/chart.umd.min.js` (pattern `*chart.umd.min.js*`), reload. | No charts, but explanatory overlays appear ("Charts are unavailable right now. The sentiment counts are listed beside this chart." / "…Theme counts are listed in the feedback table below."); KPI cards, numeric sentiment legend and full table still render. |
| 12.4 | Local file integrity | `Get-FileHash static\js\vendor\chart.umd.min.js -Algorithm SHA256` | Matches `206b6e8b…57f5d0e` documented in `static/js/vendor/README.md`; header shows Chart.js v4.4.7. |

**QA evidence:** Step 3 aborted jsDelivr requests and observed fallback loading `Chart.version === "4.4.7"` with both charts rendered; blocking both sources produced the two overlays while KPIs, legend and all 6 fixture rows stayed visible.

---

## CHK-13 · Security and no-secrets checks — OFFLINE

| # | Check | Command / step | Expected result |
|---|---|---|---|
| 13.1 | `.env` ignored and untracked | `git check-ignore -v .env`; `git ls-files .env` | `.gitignore:2:.env .env`; `git ls-files .env` prints nothing. |
| 13.2 | No Google-style API key in tracked content | `git grep -nE "AIza[0-9A-Za-z_-]{20,}"` | No output (exit code 1). Applies to docs too. |
| 13.3 | No runtime DB tracked | `git ls-files data` | Lists only `data/sample_reviews.csv`; no `*.db`. `.gitignore` excludes `data/*.db`, `data/*.db-journal`, `data/*.sqlite3`. |
| 13.4 | Key not served over HTTP | With server running: `curl.exe -s http://127.0.0.1:5000/ \| Select-String -Pattern 'AIza','GEMINI_API_KEY'`; `curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:5000/.env` | No matches; `404`. Verified. |
| 13.5 | Key not echoed in API errors | Automated tests `test_analyze_redacts_api_key_from_pipeline_and_unexpected_errors`, `test_http_error_is_reported_and_key_is_redacted` | Key replaced with `[REDACTED]` in error messages; full suite passes. |
| 13.6 | No dangerous DOM sinks | `Select-String -Path templates\index.html,static\js\dashboard.js -Pattern 'innerHTML\|outerHTML\|insertAdjacentHTML\|document\.write\|eval\(\|new Function'` | No matches (observed 0). |
| 13.7 | Parameterized SQL | `Select-String -Path app.py,db.py,analysis.py -Pattern 'execute\('` and inspect | Queries use `?` placeholders or constant SQL; no user input interpolated into SQL strings. |
| 13.8 | Docs and demo contain no secrets | Read `README.md`, `docs\*.md`; search `Select-String -Path README.md,docs\*.md -Pattern 'AIza','GEMINI_API_KEY='` | `AIza` returns no matches; `GEMINI_API_KEY=` matches only placeholders such as `GEMINI_API_KEY=<your Google AI Studio key>` or documented shell overrides. No real key. |

**QA evidence:** Steps 1–3 reports each verified `.env` ignored/untracked and no secret material in commit trees; Step 2 redaction tests pass; Step 3 static safety scan found no dangerous sinks and XSS browser tests passed.

---

## CHK-14 · Documentation accuracy and QA gate record — OFFLINE

| # | Check | Command / step | Expected result |
|---|---|---|---|
| 14.1 | Documented files exist | `'README.md','docs/ARCHITECTURE.md','docs/TEST_CHECKLIST.md','docs/INCREMENTS.md','docs/DEMO_SCRIPT.md','qa/step-1.md','qa/step-2.md','qa/step-3.md','static/js/vendor/README.md','data/sample_reviews.csv','.env.example','.gitignore','requirements.txt','templates/index.html','static/css/styles.css','static/js/dashboard.js','static/js/vendor/chart.umd.min.js' \| ForEach-Object { "$_ -> $(Test-Path $_)" }` | Every line shows `True`. |
| 14.2 | Test counts in docs match reality | Compare CHK-01 output with `README.md`, `docs/INCREMENTS.md` | `162 passed`, split `70 / 87 / 5`. |
| 14.3 | Stack claims match code | `Get-Content requirements.txt`; `Select-String -Path analysis.py -Pattern '^import ','^from '` | `analysis.py` imports `requests` (direct Gemini REST call) and `dotenv`; no `google-genai` SDK. README and ARCHITECTURE describe this accurately. |
| 14.4 | API examples return documented results | CHK-03 steps 3.1–3.9 | Status codes and JSON shapes match README § API reference. |
| 14.5 | Endpoint/status accuracy | Compare `app.py` route decorators and `create_app` with README | Routes `/`, `/api/health`, `/api/reviews` (201), `/api/analyze` (200), `/api/results` (200); unknown `/api` routes/methods return JSON 400; unexpected errors 500 `{"error": ...}`. |
| 14.6 | Observed live summaries framed as observations, not guarantees | Read README § Testing and docs/TEST_CHECKLIST.md CHK-08 and docs/DEMO_SCRIPT.md | Docs explicitly say model output varies and distinguish QA-observed runs (20-row 6/4/10 and 6/5/9; 22-row 8/5/9) from structural invariants. |
| 14.7 | Docs-only diff scope | `git diff --name-only 6cb1f3f..HEAD` on `feature/docs` | Only `README.md` and `docs/*.md`; no product code, tests, config, `.env` or binary files. |
| 14.8 | QA gate history accurate | Compare `docs/INCREMENTS.md` with `qa/step-1.md`, `qa/step-2.md`, `qa/step-3.md` and `git log --oneline --all --decorate` | Matches commit hashes, branch names, verdicts and the Step 1 FAIL→PASS rework; notes `main` unmerged at baseline. |

**QA evidence:** Step 4 documentation commit is pending Project Lead / QA review. Independent QA should re-run CHK-01, CHK-14 and spot-check CHK-03 commands on a temp DB.

---

## Requirement traceability matrix

| Capability / requirement | Automated evidence (OFFLINE) | Live / QA evidence | Checklist sections |
|---|---|---|---|
| Windows setup, `.env` configuration, run the app | `test_skeleton.py` (page, health) | Verified QA Steps 2–3 startup on temp DB | CHK-00, CHK-14 |
| CSV and JSON list intake; paste intake in UI | `test_api.py` intake tests; `test_analysis.py` CSV loader | QA Step 2 live CSV/JSON; Step 3 live UI CSV + pastes | CHK-03, CHK-04, CHK-07 |
| Validation, duplicate rejection, size/count limits, atomic intake | `test_api.py` validation/limit/duplicate tests | QA Step 2 duplicate/validation errors left payload identical | CHK-04 |
| Strict Gemini prompt and six-field contract validation | `test_analysis.py` (70 tests) | QA Step 1 live CLI; Step 2/3 live API/UI validation | CHK-02, CHK-03, CHK-08 |
| API endpoints `/api/reviews`, `/api/analyze`, `/api/results`; JSON errors 400/500 | `test_api.py` + `test_skeleton.py` | QA Step 2 live HTTP flow 31/31 | CHK-03 |
| Pending-only analysis, zero when none pending | `test_api.py` pending/zero tests | QA Step 2 live second analyze returned `processed: 0` | CHK-03, CHK-07 |
| Gemini failure leaves no partial saves; manual retry | `test_api.py` pipeline error/rollback/redaction tests | QA Step 2 live 503 → all pending → retry saved all 20 | CHK-06 |
| SQLite persistence, constraints, legacy skeleton rebuild | `test_skeleton.py`, `test_api.py` constraints | QA Step 2 DB inspection + restart persistence; Step 3 reload | CHK-05 |
| Dashboard KPIs, doughnut, top-themes bar, table | Frontend logic verified by browser suite (not pytest) | QA Step 3 offline 95/95 + live 63/63 cross-checked with `/api/results` | CHK-07, CHK-08 |
| Loading, empty, error, populated and stale-refresh states | Browser suite (QA) | QA Step 3 offline state transitions + live server-stop banner | CHK-07 |
| Chart.js pinned CDN + local fallback + graceful overlay | Vendor hash; QA browser suite | QA Step 3 CDN-blocked fallback rendered charts; both blocked → overlays | CHK-12, CHK-00 |
| XSS safety | Static sink scan; QA browser suite | QA Step 3 hostile payload tests; live HTML-like text literal | CHK-09, CHK-13 |
| Accessibility, keyboard, ARIA, reduced motion, contrast | QA browser suite + contrast audit | QA Step 3 offline/live a11y checks | CHK-10 |
| Responsive 360 px / desktop, contained table scroll, dark mode | QA browser suite | QA Step 3 360/1440 light+dark + scheme-switch redraw | CHK-11 |
| Secrets never committed or exposed | Redaction tests; CHK-13 checks | QA Steps 1–3 `.env` ignore/untracked checks, commit scan | CHK-13 |
| QA gate workflow and increment history | — | `qa/step-1.md`, `qa/step-2.md`, `qa/step-3.md`; `docs/INCREMENTS.md` | CHK-14 |

---

## What still works without a Gemini key

- All 162 automated tests (Gemini mocked).
- Server startup, dashboard loading, health check, empty/error/stale-refresh UI states.
- CSV/paste intake and all client/server validation, duplicate and limit errors.
- Offline Chart.js fallback and every dashboard rendering check when the database already contains analyzed rows (for example a locally prepared analyzed database kept outside version control and never committed).
- CLI missing-key/invalid-input error paths.

**Requires a live key and internet:** `POST /api/analyze` on pending reviews, the CLI on a real CSV, the success path of **Run analysis**, and viewing freshly analyzed KPI/chart/table content on a brand-new database. QA has already recorded live evidence for these in the reports above; the demo script's fallback plan covers a Gemini outage.

---

## Sign-off

| Date | Tester / role | Scope | Verdict (PASS / FAIL) | Notes |
|---|---|---|---|---|
| 2026-12-24 | Project Lead / QA | Steps 1–3 (product code) | PASS | See `qa/step-1.md`, `qa/step-2.md`, `qa/step-3.md`. |
|  | Project Lead / QA | Step 4 documentation (`feature/docs`) |  |  |
|  | Faculty / evaluator | Manual demo and/or checklist |  |  |
