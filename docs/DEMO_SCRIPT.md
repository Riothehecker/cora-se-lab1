# CORA Faculty Demo Script

**Audience:** Software Engineering Lab 1 faculty evaluator (NMIMS)
**Target length:** 6–8 minutes (core script ≈ 7:15, leaving buffer for questions)
**Format:** Live walkthrough on the local Windows machine at `http://127.0.0.1:5000`
**Verified basis:** QA Step 3 live browser run (63/63 checks) and QA Step 2 live API run (31/31 checks), 2026-12-24

> **Golden rule:** Show the running product, not slides of code. Keep the demo honest: model counts can vary between runs, a transient Gemini error is retried manually, and `main` is not merged yet.

---

## 1. Pre-demo checklist (start 15–30 minutes before)

### One-time / before the session

- [ ] Repo is on the branch containing all passed work plus docs: `feature/docs` (contains Steps 1–3 code, `qa/` reports and `docs/`). Confirm with `git status --short --branch` and `git log --oneline -8`.
- [ ] `.venv` exists and dependencies are installed:
  ```powershell
  cd C:\path\to\cora
  .\.venv\Scripts\python.exe -m pip check
  .\.venv\Scripts\python.exe -m pytest -q
  ```
  Expected: `No broken requirements found.` and `162 passed`.
- [ ] `.env` exists locally with a working `GEMINI_API_KEY` and `LLM_MODEL=gemini-2.5-flash`. **Do not open, project or read `.env` during the demo.** Check only indirectly through a live smoke test or the server's analyze response in rehearsal.
- [ ] Internet to Google Gemini is reachable (rehearse the live analysis once before the demo to confirm the key/quota works).
- [ ] Optional backup: during rehearsal, run the 20-review flow once and copy the resulting temp database to a safe location **outside the repo** as a fallback (e.g. `Copy-Item "$env:TEMP\cora-demo.db" "$env:TEMP\cora-demo-backup.db"` while the server is stopped). Never commit any `.db` file.

### Start clean, 5 minutes before

**Terminal A — run the app on a throwaway database** (keeps `data/cora.db` untouched and guarantees a clean 20-row story):

```powershell
cd C:\path\to\cora
.\.venv\Scripts\Activate.ps1
$env:DATABASE_PATH = Join-Path $env:TEMP "cora-demo.db"
Remove-Item $env:DATABASE_PATH -ErrorAction SilentlyContinue
python app.py
```

Expected terminal output: Flask dev-server startup on `http://127.0.0.1:5000`. Leave Terminal A running.

**Terminal B — sanity checks** (new PowerShell window in the same repo):

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
curl.exe -s http://127.0.0.1:5000/api/results
```

Expected: `ok : True` with `status=ok; service=CORA`, and the empty zero state `{"summary":{"positive":0,"neutral":0,"negative":0,"avg_score":0.0},"reviews":[]}`.

- [ ] Browser open at **http://127.0.0.1:5000** (Chrome/Edge), zoom 100%, notifications off, only one tab.
- [ ] Header status chip reads **Server connected** and Results shows the empty card "Your dashboard will appear here".
- [ ] `data/sample_reviews.csv` can be selected from the file picker.
- [ ] DevTools closed during the main flow (open Console only if you plan to show the offline fallback).
- [ ] Know your fallback plan (section 5) and where `qa/step-2.md`, `qa/step-3.md` are.

**Important numbers to remember honestly**

- 20 sample reviews; expect live analysis to take roughly **10–30 seconds** (UI status says it can take up to 30 seconds; QA observed 3.9 s and 11.3 s on two live runs). Talk through the pipeline while it runs.
- **Read the live numbers from the screen during the demo.** The figures below come from QA runs and are examples only. Sentiment counts and themes can differ between runs because they come from a language model. Quote a QA figure only as *"in our QA run"*; if the current run differs, present the current on-screen figures and note the variation.
- The QA Step 3 live run on 20 reviews observed: **positive 6, neutral 5, negative 9, average score −0.10, high urgency 6 (30%)**. QA Step 2 observed **6 / 4 / 10, average −0.10** for the same CSV, and the Step 1 CLI observed **6 / 4 / 10, average −0.09**.
- After two single-review pastes, the QA Step 3 live run observed 22 rows: **8 positive, 5 neutral, 9 negative, average −0.01, high urgency 6 (27.3%)**. Emphasise the structural expectations in section 3, not a fixed count.

---

## 2. Timed run sheet

| Time | Segment | Presenter action | Key line to say |
|---|---|---|---|
| 0:00–0:40 | Opening & problem | Stand by dashboard, empty state visible | "Reading hundreds of reviews by hand is slow and inconsistent. CORA turns raw feedback into sentiment, themes and urgency in one dashboard." |
| 0:40–1:20 | What it is / architecture | Point to hero steps 1–3 | "Flask and SQLite on the back end, vanilla JS and Chart.js in the browser, Google Gemini as the analyst. No React, no Node, no build step." |
| 1:20–2:05 | Intake: CSV upload | Choose `data/sample_reviews.csv`, click **Add reviews** | "Twenty reviews are stored in SQLite as pending. No AI call happens until I press Run analysis." |
| 2:05–2:50 | Run analysis + pipeline narrative | Click **Run analysis**; while loading, explain validation and error handling | "Gemini returns strict JSON; every field is validated before anything is saved. If Gemini fails, nothing partial is saved and I can retry." |
| 2:50–4:05 | Results walkthrough | Scroll through KPIs, charts, table | "KPIs, a sentiment doughnut, the top themes, and a row for every review. I'll read the numbers from this run; in QA the same CSV gave 6 / 5 / 9 with average −0.10, so model counts can vary slightly." |
| 4:05–4:55 | Paste 2 reviews | Switch to Paste tab, paste two lines, **Add reviews**, **Run analysis** | "Pasted lines get unique IDs, so repeats never collide. Two new reviews are analyzed; the dashboard is now at 22 rows." |
| 4:55–5:30 | Validation error | Re-upload `data/sample_reviews.csv` → duplicate error (or upload bad-header CSV) | "The server rejects the whole batch with a JSON 400 error; nothing changes in the table." |
| 5:30–6:00 | Persistence | Press `F5` / **Refresh** | "Results come straight back from SQLite — the data is not living in the browser." |
| 6:00–6:35 | Optional polish | Show one or two: DevTools mobile 360 px, dark mode, CDN-blocked local Chart.js fallback | "The dashboard is responsive, keyboard-accessible, follows dark mode, and charts still load from a local fallback if the CDN is blocked." |
| 6:35–7:20 | Architecture + QA workflow + close | Return to top or terminal | "162 offline tests pass; QA independently ran 95/95 offline browser checks and 63/63 live checks. Every step passed an independent QA gate on its own branch; nothing merges to main without the owner's approval." |

Times are targets; the only variable wait is the live Gemini call (roughly 10–30 seconds). If analysis finishes early, move on; if it is slow, use the pipeline narrative in segment 2:05–2:50 to fill the time.

---

## 3. Detailed script

### 0:00–0:40 · Opening and problem statement

**On screen:** dashboard top and the empty Results card.

**Say:**

> "Good morning. This is CORA — Customer Opinion and Review Analytics — for Software Engineering Lab 1. Businesses receive customer feedback as free text: delivery complaints, refund delays, product quality notes, support praise. Reading that manually is slow and subjective. CORA takes uploaded reviews, has Google Gemini label each one with sentiment, a score from −1 to +1, themes and urgency, stores everything in SQLite, and turns it into the dashboard you see here. Right now it is clean and empty, which is where we start."

### 0:40–1:20 · What CORA is / architecture in one breath

**On screen:** hero steps "1 Add · 2 Analyze · 3 Read".

**Say:**

> "The stack is simple: Python Flask with SQLite on the back end, vanilla HTML, CSS and JavaScript in the browser, and Chart.js for the two charts — no React, no Node, no build step. The browser talks only to our Flask API; the Gemini call happens server-side, and the API key stays in a local `.env` file that is never committed. The pipeline has three layers: intake validation, strict Gemini output validation, and database constraints with all-or-none saves."

### 1:20–2:05 · Upload the sample CSV

**Do:**

1. In **01 Add reviews**, click the dropzone and choose `data/sample_reviews.csv` (20 reviews, IDs `R001`–`R020`).
2. Point out the file chip: `sample_reviews.csv`, size and "ready to upload".
3. Click **Add reviews**.

**Expected on screen:**

- Green feedback: "Added 20 reviews to the database. Run analysis in step 02 to label sentiment, themes and urgency for them."
- The file chip clears.
- Queue status: "20 reviews waiting for analysis. Choose Run analysis to send them to Gemini."
- The empty Results card changes to "20 reviews waiting for analysis" with a **Run analysis now** button.
- Results still show no analyzed rows (pending rows are never exposed by `/api/results`).

**Say:**

> "The file is parsed strictly: the header must be exactly `review_id,text`, UTF-8, up to 200 reviews and 1 MB per batch. Everything is stored as pending in SQLite. Nothing has been sent to Gemini yet — analysis is a deliberate second step."

### 2:05–2:50 · Run analysis (and what happens if Gemini hiccups)

**Do:** Click **Run analysis**. While the spinner/progress bar is visible, keep talking.

**Expected loading state:** button label "Analyzing...", Add/Refresh/file controls disabled, progress bar visible, queue status announces "Analyzing pending reviews with Gemini..." via an ARIA live region.

**Say (while waiting, ~20–30 s):**

> "CORA sends all pending reviews in one request. Gemini is asked for strict JSON with exactly six fields per review: review ID, original text, sentiment, score between −1 and 1, themes and urgency. When the response comes back, every field is validated: exact IDs, exact original text, allowed enum values, score range, non-empty themes, no missing or duplicate reviews. If validation fails or Gemini is unavailable, the API returns a JSON 500 error, **nothing is saved**, and the reviews stay pending. The button becomes Retry analysis. There is no automatic retry; the app surfaces the error and lets me retry manually. Our QA API run actually hit a transient Gemini 503 once, retried, and then processed all 20."

**Expected success:** green feedback "Analysis complete: 20 reviews analyzed. The results below are now up to date."; queue returns to idle; results load automatically.

**If it fails with a 503 / high-demand message:** read the error line, point out "No reviews were lost - any pending reviews are still waiting...", wait 5–10 seconds, click **Retry analysis**. See section 5 if it fails again.

### 2:50–4:05 · Walk through the results

**On screen:** scroll slowly through section 03.

**Say and point (read the live figures currently on screen; the QA numbers quoted below are examples only):**

1. **KPI cards** — "Twenty reviews analyzed. I'll read this run's numbers: [read total, positive/neutral/negative counts and percentages, average score and lean label, high-urgency count and percentage]. In the QA run this CSV gave 6 positive, 5 neutral, 9 negative — 30%, 25%, 45% — average score −0.10 labelled 'Mixed / neutral', and 6 high-urgency reviews — 30%."
   - **Honesty note:** "Sentiment counts come from the model, so they can shift a little between runs; the QA API run gave 6 / 4 / 10 for the same file. What must hold every time is that the counts add to 20, the average equals the rounded mean of the review scores, and every figure matches `GET /api/results`."
2. **Sentiment distribution doughnut** — "Positive, neutral, negative with the numeric legend beside it. Colours are backed by labels, counts and glyphs, not colour alone."
3. **Most mentioned themes bar** — "Top eight themes counted by how many reviews mention each one. In the QA run, delivery and product quality appeared in 4 reviews each, refund in 3, checkout, customer support, packaging and pricing in 2 each, and account compromise in 1. The chart note names whichever theme leads; the full theme list stays in the table."
4. **Feedback table** — "One row per review in upload order: the original text, sentiment badge, formatted score like +0.80 or −0.90, all theme chips, and urgency. At narrow widths this table scrolls inside its own box."
5. **Refresh/persistence aside** — "The timestamp shows when results were last fetched."

### 4:05–4:55 · Paste two reviews and re-analyze

**Do:**

1. Click the **Paste reviews** tab.
2. Paste two lines, for example:
   ```text
   The delivery arrived early and the packaging was perfect.
   My order was three days late and the box was crushed.
   ```
   Point out the live counter ("2 review lines · N characters") and the hint that each non-empty line becomes one review.
3. Click **Add reviews**. Expected feedback: "Added 2 reviews to the database..."; pending count increases by 2; textarea clears.
4. Click **Run analysis** (it processes only the 2 pending reviews, not the first 20).

**Say:**

> "Pasting skips the CSV format and sends a JSON list. The browser generates collision-resistant IDs like `paste-…`, so pasting the same text twice never causes a duplicate-ID error. Analysis only touches the two pending reviews. The dashboard now shows 22 rows. I'll read the updated summary from the screen; in the QA run it moved to 8 positive, 5 neutral, 9 negative with average −0.01. Again, the exact counts are model output; the two pasted rows at the bottom and a summary consistent with all 22 rows are what matter."

**Expected on screen:** 22 rows, both pasted reviews at the end in order, KPIs/charts refreshed, feedback "Analysis complete: 2 reviews analyzed. The results below are now up to date."; the summary matches `GET /api/results`.

### 4:55–5:30 · Show validation error handling

**Do (choose one — option A is simplest):**

- **Option A — duplicate upload:** go back to **Upload CSV**, choose `data/sample_reviews.csv` again, click **Add reviews**.
  - Expected inline error in a red alert box: **`Review ID 'R001' already exists.`**
  - The 22 rows and charts stay visible; counts do not change.
- **Option B — bad header:** create a small file beforehand with the wrong header (e.g. `id,text` instead of `review_id,text`), upload it, and show:
  - **`CSV upload must have exactly the header: review_id,text (got id,text).`**

**Say:**

> "Intake is strict and atomic. Duplicate IDs are checked both inside the upload and against everything already stored; one bad row rejects the whole batch. All API errors use the same JSON shape — an `error` message with status 400 for bad input or 500 for server/AI failures. Nothing was partially inserted."

### 5:30–6:00 · Persistence after refresh

**Do:** Press `F5` (or click **Refresh**). Wait for the dashboard to reload.

**Expected on screen:** header "Server connected"; 22 rows, KPIs, charts all return; timestamp updates to `Updated <local time>`; no data re-entry needed.

**Say:**

> "Refreshing reloads from SQLite through `GET /api/results`. There is no client-side cache holding the results. In QA we also restarted the Flask server process on the same database and got the identical payload; pressing Run analysis again returned `processed: 0` because nothing is pending."

### 6:00–6:35 · Optional polish (pick one or two depending on time)

- **CDN-blocked offline fallback** (pre-arrange if possible): open DevTools → Network → Request blocking, block `https://cdn.jsdelivr.net/*`, reload. Charts still render because `static/js/vendor/chart.umd.min.js` (Chart.js 4.4.7, hash-verified) is loaded as fallback. If both are blocked, charts show friendly overlays while KPIs, sentiment legend and table remain.
- **Responsive 360 px:** toggle device toolbar at 360×740. No page-level horizontal scroll; table scrolls in its own region with a hint.
- **Dark mode:** switch DevTools Rendering to `prefers-color-scheme: dark`; palette changes and charts redraw.
- **Keyboard/a11y:** press `Tab` from the top to show the skip link; use arrow keys on the intake tabs; mention ARIA live regions and canvas labels.

### 6:35–7:20 · Closing: architecture and QA workflow

**Say:**

> "To close: the product is three Python modules — `analysis.py` for Gemini and strict validation, `db.py` for SQLite and all-or-none persistence, `app.py` for the Flask API — plus a vanilla JavaScript front end. Testing is layered: 162 offline Python tests with Gemini mocked, plus independent QA verification at each step. Data and Analysis passed Step 1 after a live CLI run; Backend passed Step 2 with a live 20-review API flow, including recovering from a real Gemini 503 with no partial save; Frontend passed Step 3 with 95 out of 95 offline browser checks and 63 out of 63 live browser checks. Every step was verified on its own branch by Project Lead & QA against the requirements; a pass unblocks the next step, and nothing merges to main without the owner's approval. Current v1 limits: local single-user only, no login, no delete or re-analyze, no automatic retry. Next steps would be review management, automatic backoff, and richer analytics. Thank you — happy to take questions."

**Likely Q&A quick answers**

| Question | Answer |
|---|---|
| How do you trust the AI output? | The prompt requests strict JSON with a response schema; `analysis.py` rejects non-JSON, prose/fences, wrong enums/ranges, mismatched IDs/text, missing/extra fields; `db.py` re-validates and SQLite `CHECK` constraints enforce the contract; saves are all-or-none. |
| What if Gemini fails halfway? | The API returns `500 {"error": ...}`; nothing is marked analyzed; pending rows stay queued; the UI keeps them and offers **Retry analysis**. No partial results. |
| Why Chart.js from a CDN? | It is pinned to 4.4.7 and loaded from jsDelivr first, with a committed local copy as an offline fallback; if both fail, KPIs, sentiment legend and table data remain. |
| Is the API key safe? | It lives only in the local git-ignored `.env`, used server-side in the request header, never sent to the browser or echoed in errors (redacted); this is a local lab app, not a public deployment. |
| Why no React or Node? | The lab stack is vanilla JS + HTML + Chart.js via CDN, no build step; the dashboard requirements are met without framework overhead. |
| Why did the counts differ from the last run? | Sentiment labels are model-generated; temperature 0 reduces but does not guarantee identical output. The validated structure and cross-check against `/api/results` are guaranteed, not a fixed count. |
| Is it merged to `main`? | Not yet — `main` holds only the baseline skeleton; merge requires the owner's approval. Step 4 docs are awaiting QA. |

---

## 4. What the dashboard should look like at each checkpoint

| Checkpoint | Expected state |
|---|---|
| Clean start | Empty Results card; "Server connected"; queue idle; 0 rows. |
| After CSV upload | Success feedback; queue "20 reviews waiting for analysis…"; empty card offers **Run analysis now**; Results still empty. |
| During analysis | Controls disabled; button "Analyzing..."; progress bar; queue status announcing; results area unchanged. |
| After 20-review analysis | Success feedback; 20 rows; KPIs/charts populated; in the QA run 6/5/9, avg −0.10, high urgency 6; values must match `GET /api/results`. |
| After two pasted reviews + analysis | 22 rows; two pasted reviews at the end; 2 reviews analyzed in the second run; summary matches API. |
| Duplicate upload | Inline red alert `Review ID 'R001' already exists.`; 22 rows stay rendered; controls re-enabled. |
| Refresh (F5) | Results persist from SQLite; timestamp updates; 22 rows and charts intact. |
| Server stopped + Refresh (optional) | Old results remain visible; banner "Could not refresh results: Could not reach the CORA server..."; timestamp "Last updated ...". Restart and Refresh clears the banner. |

---

## 5. Fallback plan if Gemini is down

**Step 1 — A single transient failure during the live demo**

1. Read the feedback aloud: it shows Gemini's message (often `HTTP 503 ... high demand`) plus "No reviews were lost - any pending reviews are still waiting, so you can retry the analysis."
2. Wait 5–10 seconds; click **Retry analysis** once (maximum twice).
3. If it succeeds, continue the script. If it fails again, move to Step 2 and say plainly: "Gemini is unavailable right now; the app handled it safely with no partial save. Let me show the verified evidence and the persisted results instead."

**Step 2 — Persistent outage, quota limit or no internet**

Choose the strongest option you prepared:

- **Option A — Backup database from rehearsal (best live-looking fallback):**
  1. Stop Terminal A with `Ctrl+C`.
  2. Copy the backup outside the repo: `Copy-Item "$env:TEMP\cora-demo-backup.db" "$env:TEMP\cora-demo-fallback.db"`.
  3. Point the server at the copy and restart: `$env:DATABASE_PATH = Join-Path $env:TEMP "cora-demo-fallback.db"; python app.py`.
  4. Reload `http://127.0.0.1:5000`. Results load from SQLite with no Gemini call. Demonstrate the KPIs, charts, table, refresh persistence, duplicate-upload error, 360 px/dark mode and CDN-blocked local Chart.js fallback. Do not click Run analysis for new reviews; if there are no pending rows, clicking it returns `processed: 0`. State clearly that the live Gemini step was verified earlier in QA and that this screen shows persisted analyzed data.
- **Option B — Offline automated evidence (no backup DB):**
  1. In Terminal B run `.\.venv\Scripts\python.exe -m pytest -q` → show `162 passed` and explain the mocked pipeline/API coverage.
  2. Open `qa/step-2.md` and `qa/step-3.md` in an editor: point to the recorded live runs (Step 2: 20-review CSV flow with one transient 503 then successful retry in 11.3 s, 31/31 checks, summary 6/4/10 avg −0.1; Step 3: 63/63 live browser checks, 20 rows analyzed in 3.9 s, 22 rows after pastes, summaries 6/5/9 avg −0.1 and 8/5/9 avg −0.01).
  3. Demonstrate everything that works offline on a fresh temp DB: ambient UI, CSV/paste intake validation, duplicate and bad-header errors (400 JSON), and CLI error paths. Do not claim the live analysis succeeded during this session; say it was verified in QA and why the failure path behaved correctly.

**Step 3 — No API key configured at all**

Same as Option B (plus Option A if a backup DB exists). The missing-key path returns a clear `500 {"error":"GEMINI_API_KEY is not set..."}` and leaves reviews pending — demonstrate that as evidence of safe failure handling.

---

## 6. Post-demo cleanup

1. Stop the Flask server with `Ctrl+C` in Terminal A.
2. Remove the temporary environment variable and demo database (also remove any fallback/backup copies you created):
   ```powershell
   Remove-Item Env:DATABASE_PATH
   Remove-Item (Join-Path $env:TEMP "cora-demo.db") -ErrorAction SilentlyContinue
   Remove-Item (Join-Path $env:TEMP "cora-demo-fallback.db") -ErrorAction SilentlyContinue
   Remove-Item (Join-Path $env:TEMP "cora-demo-backup.db") -ErrorAction SilentlyContinue
   ```
3. Never commit `.env`, `*.db`, screenshots with keys, or rehearsal backups. Check `git status --short` shows no unintended files.
4. Keep `data/cora.db` untouched unless you intentionally used it for your own data.

---

## 7. One-page cue card

1. **Problem:** manual review reading is slow; CORA labels sentiment, score, themes, urgency.
2. **Stack:** Flask + SQLite + vanilla JS + Chart.js (pinned CDN + local fallback) + Gemini server-side key in `.env`.
3. **Upload** `data/sample_reviews.csv` → 20 pending, nothing sent yet.
4. **Run analysis** (~20–30 s): strict six-field JSON validated before save; 500 + no partial save on failure; manual **Retry analysis**.
5. **Results:** 20 rows; QA run 6/5/9, avg −0.10, high urgency 6 — counts may vary by run; invariants always hold.
6. **Paste 2 lines** → unique `paste-…` IDs → run analysis → 22 rows (QA run 8/5/9, avg −0.01).
7. **Duplicate CSV** → `Review ID 'R001' already exists.` → nothing changed.
8. **F5** → results persist from SQLite.
9. **Optional:** 360 px / dark mode / CDN-blocked local Chart.js fallback.
10. **QA:** 162 offline tests; 95/95 offline browser; 63/63 live browser; 31/31 live API; independent QA gate per step; `main` unmerged pending owner approval.
11. **If Gemini fails:** retry once → else backup DB or 162 tests + `qa/step-2.md` / `qa/step-3.md`.
