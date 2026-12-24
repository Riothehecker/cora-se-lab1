# CORA Engineering Increments and QA Gate Record

This file records each build increment of CORA, who owned it, which branch and commit delivered it, what evidence verified it, and whether the independent Project Lead / QA gate passed. Updates are made by the Docs specialist as steps pass QA.

- **Last updated:** 2026-12-24
- **Repository state recorded here:** `main` is still at the baseline skeleton (`463b9b2`); Steps 1–3 passed QA on stacked branches; Step 4 documentation is committed on `feature/docs` and awaits QA.

---

## 1. QA gate workflow

CORA is built by specialist bots coordinated by MausBot (Chief of Staff). Every step follows the same gate:

```text
1. MausBot assigns a step and a feature branch to the owning specialist.
2. Specialist edits only owned files, verifies locally, commits on that feature branch.
   (No switching branches, no pushing, no merging to main.)
3. Project Lead / QA independently verifies the committed result against the step
   requirements and scope, on a separate qa/step-N branch, and commits a report to qa/step-N.md.
4. Gate outcome:
   • PASS → the next step is unblocked; the next step's branch starts from the QA pass commit.
   • FAIL → concrete, reproducible rework is returned to the owning specialist;
            the owner fixes only its own files and resubmits for re-verification.
5. main is never updated by a bot. Merging verified work into main requires the owner's approval.
```

**Gate criteria applied by QA**

1. Commit scope matches the owner's file ownership and contains no other bot's files, config edits or `.env`.
2. `.env` is ignored and untracked; no secret material is present in the commit tree; QA never prints the key.
3. Every step requirement is demonstrated by committed code plus offline tests and, where required, a live run.
4. Automated tests genuinely mock the network and cover both valid and invalid paths.
5. Diff hygiene (`git diff --check`), clean working tree, and no temporary artifacts.
6. Known non-blocking notes are recorded without being counted as defects.

**Ownership at a glance**

| Owner | Owned files |
|---|---|
| Data & Analysis | `analysis.py`, `data/sample_reviews.csv`, `tests/test_analysis.py` |
| Backend & API | `app.py`, `db.py`, `tests/test_api.py`, `tests/conftest.py`, `tests/test_skeleton.py` |
| Frontend | `templates/index.html`, `static/css/styles.css`, `static/js/dashboard.js`, `static/js/vendor/*` |
| Docs | `README.md`, `docs/**` |
| Project Lead / QA | `qa/**` reports (on `qa/step-N` branches) |
| MausBot (Chief of Staff) | Assignments, coordination, integration; no product edits |

---

## 2. Branch and commit map (verified with `git log --all --graph --oneline --decorate`)

```text
* 6cb1f3f (qa/step-3)   docs(qa): pass Step 3 frontend dashboard gate
* 77e811a (feature/frontend)          feat(frontend): build CORA dashboard with intake, analysis and Chart.js results
* 466b699 (qa/step-2)                 docs(qa): pass Step 2 API and SQLite persistence gate
* abd0c58 (feature/backend)           feat(backend): wire review intake, analysis and results API
* c625ee6 (qa/step-1)                 docs(qa): pass Step 1 after live Gemini verification
* 58ffbe3                             docs(qa): add Step 1 analysis pipeline QA report
* afdbafd (feature/data-analysis)     feat(analysis): add Gemini review pipeline with strict validation and tests
* 463b9b2 (main)                      chore: baseline skeleton before CORA team build
```

Current `feature/docs` tip = Step 4 documentation commit, parent `6cb1f3f`; identify with `git log feature/docs -1`.

| Step | Owner | Feature branch | Feature commit | QA branch head | QA verdict | QA report |
|---|---|---|---|---|---|---|
| Baseline | Team | `main` | `463b9b2fff4812c7dbbd89cfdabaee4889101dad` | — | — | — |
| Step 1 — Data & Analysis | Data & Analysis | `feature/data-analysis` | `afdbafd6af7d5416312dc355c1931240ea7d4cb3` | `qa/step-1` @ `c625ee69299b968b67041afebc0852bb30f240c1` | FAIL `58ffbe3` → **PASS** `c625ee6` | [qa/step-1.md](../qa/step-1.md) |
| Step 2 — Backend & API | Backend & API | `feature/backend` | `abd0c58c8de774975d4519ac434ca39f7c62600f` | `qa/step-2` @ `466b699b7df54540cde9d9ff87ce6ce581924129` | **PASS** | [qa/step-2.md](../qa/step-2.md) |
| Step 3 — Frontend | Frontend | `feature/frontend` | `77e811a36b7098b55a9c36661cb0449e1a25d09c` | `qa/step-3` @ `6cb1f3f160f28241f339da50b88ea7f8fc4f9e97` | **PASS** | [qa/step-3.md](../qa/step-3.md) |
| Step 4 — Documentation & Demo | Docs | `feature/docs` | Pending (this commit; read with `git log feature/docs -1`) | Pending QA | Pending | Pending |
| Merge to `main` | Owner (approval) | — | — | — | **Not merged** | — |

All branches are local; nothing has been pushed.

---

## 3. Baseline — project skeleton

- **Commit:** `463b9b2fff4812c7dbbd89cfdabaee4889101dad` — `chore: baseline skeleton before CORA team build`
- **State:** `main` (and only `main`; every later branch is stacked on this commit).
- **Contents (13 files):** `app.py` Flask app skeleton, `db.py` initial SQLite/bootstrap code, placeholder `analysis.py`, `templates/index.html`, `static/css/styles.css` and `static/js/dashboard.js` starter shells (service-status check only), `data/sample_reviews.csv` seed, `requirements.txt`, `.env.example`, `.gitignore`, baseline `README.md`, and initial tests (`tests/conftest.py`, `tests/test_skeleton.py`).
- **Known gaps carried into Step 1:** the skeleton had a placeholder analysis module, a `review_text` sample header that did not match the shared contract, and a stale skeleton assertion expecting `["review_text"]`; these were addressed in Steps 1–2.
- **Merge status:** `main` remains unchanged at this commit; no feature work has been merged.

---

## 4. Step 1 — Data & Analysis pipeline

| Field | Record |
|---|---|
| **Owner** | Data & Analysis |
| **Branch** | `feature/data-analysis` |
| **Feature commit** | `afdbafd6af7d5416312dc355c1931240ea7d4cb3` — `feat(analysis): add Gemini review pipeline with strict validation and tests` |
| **Parent** | `463b9b2` (baseline) |
| **Scope (only these files)** | `M analysis.py`, `M data/sample_reviews.csv`, `A tests/test_analysis.py` |
| **QA branch / report** | `qa/step-1` — [qa/step-1.md](../qa/step-1.md) |
| **QA verdict** | **FAIL** initially at `58ffbe3` → **PASS** at `c625ee69` |

**What changed**

- Implemented the Gemini analysis pipeline in `analysis.py`: strict-JSON prompt, `generateContent` request with `responseMimeType: application/json`, a response schema, `temperature: 0`, and `maxOutputTokens: 8192`.
- Added strict parsing and contract validation: exactly six keys per review (`review_id, text, sentiment, score, themes, urgency`), exact input order, exact text echo, enum checks, finite score in `[-1, 1]`, non-empty theme strings, complete/duplicate coverage.
- Added `summarize()`, the public `load_reviews` / `analyze_reviews` / `analyze_csv` API for Backend, structured `AnalysisError` codes, key redaction, and a CLI (`python analysis.py [csv_path] [--model MODEL]`).
- Replaced the sample CSV with 20 varied reviews (`R001`–`R020`) under the exact header `review_id,text`.
- Added 70 mocked tests covering valid and invalid pipeline behavior, error paths and CLI behavior.

**Test and live evidence**

| Check | Result |
|---|---|
| `.venv\Scripts\python.exe -m pytest tests/test_analysis.py -q` | `70 passed in 0.35s` |
| Live CLI `.venv\Scripts\python.exe analysis.py data/sample_reviews.csv` | Exit code `0` on first attempt; 20 valid review objects; observed summary `{"positive":6,"neutral":4,"negative":10,"avg_score":-0.09}`; scores `-1.0`–`0.9`; urgencies high=6, low=10, medium=4; stderr empty |
| Full suite at gate | `1 failed, 73 passed` — the only failure was the earlier skeleton test still expecting header `["review_text"]`; recorded as a non-blocking note for Backend (fixed in Step 2) |
| Secret handling | `.env` ignored by `.gitignore`; not tracked or committed; key never printed |

**Rework / gate history**

- **Initial FAIL (`58ffbe3`, "docs(qa): add Step 1 analysis pipeline QA report"):** the only blocker was that the live Gemini CLI could not be demonstrated because `GEMINI_API_KEY` was not configured in the environment. No code defect was established; the offline suite of 70 tests passed.
- **Resolution:** the coordinator configured the key locally; QA ran the live CLI on the sample CSV, validated the output against the shared contract, and found no defects. `.env` remained ignored and untracked.
- **PASS (`c625ee6`, "docs(qa): pass Step 1 after live Gemini verification"):** all eight step requirements verified; Step 2 unblocked.

**Merge status:** `feature/data-analysis` and `qa/step-1` unmerged; Step 2 branched from the QA pass state.

---

## 5. Step 2 — Backend API and SQLite persistence

| Field | Record |
|---|---|
| **Owner** | Backend & API |
| **Branch** | `feature/backend` |
| **Feature commit** | `abd0c58c8de774975d4519ac434ca39f7c62600f` — `feat(backend): wire review intake, analysis and results API` |
| **Parent** | `c625ee6` (`qa/step-1`) |
| **Scope (only these files)** | `app.py`, `db.py`, `A tests/conftest.py`, `A tests/test_api.py`, `M tests/test_skeleton.py` |
| **QA branch / report** | `qa/step-2` — [qa/step-2.md](../qa/step-2.md) |
| **QA verdict** | **PASS** at `466b699b` |

**What changed**

- Wired Flask routes: `GET /`, `GET /api/health`, `POST /api/reviews`, `POST /api/analyze`, `GET /api/results`.
- Added multipart CSV intake (field `file`, exact header `review_id,text`) and raw JSON list intake; validation for empty/malformed input, missing fields, wrong header, duplicate IDs within and across uploads, size limit (`MAX_UPLOAD_MB`, default 1 MB) and batch limit (`MAX_REVIEWS_PER_BATCH`, default 200).
- Implemented the SQLite `reviews` schema in `db.py` with `CHECK` constraints, `UNIQUE(review_id)`, `analyzed_at`-based pending/analyzed state, legacy skeleton schema rebuild (drops old `reviews`/`batches` tables), all-or-none insert transactions and all-or-none analysis-save transactions.
- `POST /api/analyze` selects only pending rows in upload order, serializes runs with an in-process lock, calls `analysis.analyze_reviews`, re-validates pipeline output, saves atomically, and returns `{"processed": 0}` when nothing is pending.
- All API errors return `{"error":"message"}` with 400 or 500, including unknown `/api` routes, wrong methods and unexpected exceptions; key redaction added for error text.
- Added 87 API tests and rewrote the 5 skeleton tests (fixing the stale header assertion).

**Test and live evidence**

| Check | Result |
|---|---|
| `.venv\Scripts\python.exe -m pytest -q` | `162 passed in 1.95s` (70 analysis + 87 API + 5 skeleton) |
| Offline-proof run with dummy key | `87 passed in 1.75s` with `GEMINI_API_KEY='qa-dummy-invalid-key-0000'`; no live network call |
| Live HTTP flow on temp DB (31/31 checks) | `/` 200; health 200; empty results 200 zero state; CSV upload 201 `{"count":20}`; pending rows hidden; first analyze hit a real transient Gemini `503` → `500` JSON error and **no partial save**; retry after 5 s → `200 {"processed":20}` in 11.3 s; second analyze `{"processed":0}`; results validated (`problems=[]`) |
| Observed live summary (20 rows) | `{"positive":6,"neutral":4,"negative":10,"avg_score":-0.1}`; urgencies high=7, medium=3, low=10; scores `-1.0`–`1.0`; 3–4 themes per review |
| Error cases verified live | Existing ID, duplicate within CSV, wrong header `id,text`, blank row, malformed JSON, missing text, JSON object, empty body, unknown route, wrong method — all 400 JSON `{"error": ...}` with rows/payload unchanged |
| JSON list live flow on fresh temp DB | 2-review upload `{"count":2}`; duplicate and blank-text errors; analyze `{"processed":2}`; results summary `positive=1, neutral=0, negative=1, avg_score=0.0`; repeat analyze `0` |
| Persistence | Temp DB had 20 rows/20 analyzed, `user_version=1`; new server process returned identical results and `processed: 0` |
| Scope / secrets | Only 5 owned files changed; `.env` ignored, untracked, no key in commit tree; key redaction tests pass |
| Repo DB isolation | `data/cora.db` size and mtime unchanged |

**Defects:** none. Non-blocking notes recorded: CSV must be multipart field `file`; `avg_score` rounded to 2 decimals; analyze lock is single-process; transient 503 occurred once and was surfaced correctly; `data/cora.db` is a local untracked runtime file.

**QA pass commit:** `466b699b7df54540cde9d9ff87ce6ce581924129` — `docs(qa): pass Step 2 API and SQLite persistence gate`. Step 3 unblocked.

**Merge status:** `feature/backend` and `qa/step-2` unmerged; Step 3 branched from the QA pass state.

---

## 6. Step 3 — Frontend dashboard

| Field | Record |
|---|---|
| **Owner** | Frontend |
| **Branch** | `feature/frontend` |
| **Feature commit** | `77e811a36b7098b55a9c36661cb0449e1a25d09c` — `feat(frontend): build CORA dashboard with intake, analysis and Chart.js results` |
| **Parent** | `466b699b` (`qa/step-2`) |
| **Scope (only these files)** | `M templates/index.html`, `M static/css/styles.css`, `M static/js/dashboard.js`, `A static/js/vendor/README.md`, `A static/js/vendor/chart.umd.min.js` (5 files, +3360/−156) |
| **QA branch / report** | `qa/step-3` — [qa/step-3.md](../qa/step-3.md) |
| **QA verdict** | **PASS** at `6cb1f3f1` |

**What changed**

- Built the complete single-page dashboard in vanilla HTML/CSS/JS: hero, CSV upload with drag-and-drop, paste tab with live counter, analysis section, results section (six KPIs, sentiment doughnut, top-themes bar, feedback table).
- Implemented loading skeleton, empty, populated, initial error, stale-refresh banner, pending queue, analyze loading/success/failure/retry behaviors, client-side validation and duplicate-safe paste IDs.
- Added Chart.js 4.4.7 from the pinned jsDelivr CDN with a committed local fallback (`static/js/vendor/chart.umd.min.js`, SHA-256 `206b6e8b…57f5d0e`, MIT) loaded on CDN failure/timeout; explanatory overlays when both sources are unavailable; clean chart destroy/redraw across refreshes and theme changes.
- Added light/dark theme tokens via `prefers-color-scheme`, 360 px–desktop responsive layout with contained table scroll, accessible tabs/skip link/focus styles/ARIA live regions/canvas labels/reduced motion, and XSS-safe DOM rendering (`textContent`, no HTML sinks).
- Baseline stack unchanged: `requirements.txt` identical; no `package.json`, Node, React or build files; only external network URL is the pinned Chart.js CDN.

**Test and live evidence**

| Check | Result |
|---|---|
| Python regression suite | `162 passed in 2.00s` |
| Vendor integrity | 205,889 bytes, Chart.js v4.4.7, SHA-256 matches `static/js/vendor/README.md` |
| Static safety scan | No `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`eval`/`new Function`/`@latest`; only external URL is the pinned CDN |
| Independent offline browser suite (QA harness outside repo) | **95/95 checks passed** — loading/empty/populated states, analyze loading→500→retry→refresh, CSV/paste validation, unique paste IDs, hostile ID/text/theme/error XSS payloads, CDN-blocked local fallback (Chart 4.4.7 rendered both charts), both-blocked overlays, 360×740 and 1440×900 in light/dark, keyboard/ARIA/reduced motion, contrast tokens 6.03:1–16.96:1 |
| Independent live browser suite (real Flask + live Gemini, temp DB) | **63/63 checks passed** — 20-review CSV uploaded; live analysis succeeded on attempt 1 in 3.9 s; UI KPIs/charts/table/aria labels matched direct `GET /api/results`; two 1-review pastes brought total to 22 with unique IDs; duplicate CSV produced the 400 error inline with rows unchanged; server-stopped refresh showed stale banner while keeping 22 rows; 0 page errors on happy path; no Flask traceback |
| Observed live summaries (for reference only) | 20 rows: `{"positive":6,"neutral":5,"negative":9,"avg_score":-0.1}`, high urgency 6 (30%), top 8 of 42 distinct theme strings = delivery 4, product quality 4, refund 3, checkout 2, customer support 2, packaging 2, pricing 2, account compromise 1. After two pastes (22 rows): `{"positive":8,"neutral":5,"negative":9,"avg_score":-0.01}`, high urgency 6 (27.3%), top 8 = delivery 5, product quality 4, refund 4, packaging 3, checkout 2, customer service 2, customer support 2, pricing 2 |
| Repo DB isolation / hygiene | `data/cora.db` unchanged by QA; temp harnesses, screenshots and logs live outside the repo |

> **Live model output varies between runs.** The 20-row summary observed in Step 2 was 6/4/10; in Step 3 it was 6/5/9; the CLI in Step 1 was 6/4/10 with avg −0.09. The dashboard matched the direct `/api/results` payload at each moment in every run. Validated invariants are structural: 20 rows in order with exact six-field objects, counts equal actual sentiments, `avg_score` equals the rounded mean, and every UI figure matches the API response. QA recorded this as expected model behavior, not a defect.

**Defects:** none. Non-blocking notes: live output varies slightly; the 22-row checkpoint used two 1-review pastes; at 360 px the table intentionally shows the Review column first and scrolls sideways inside its region; if both chart sources are blocked, overlays replace charts while KPIs, legend and table remain.

**QA pass commit:** `6cb1f3f160f28241f339da50b88ea7f8fc4f9e97` — `docs(qa): pass Step 3 frontend dashboard gate`. Step 4 unblocked.

**Merge status:** `feature/frontend` and `qa/step-3` unmerged. Step 4 (`feature/docs`) was created from `6cb1f3f`.

---

## 7. Step 4 — Documentation and faculty demo (this branch; pending QA)

| Field | Record |
|---|---|
| **Owner** | Docs (Documentation & Demo Specialist) |
| **Branch** | `feature/docs`, created from `qa/step-3` at `6cb1f3f160f28241f339da50b88ea7f8fc4f9e97` |
| **Commit** | Pending at writing time; identify with `git log feature/docs -1 --format="%H %s"` |
| **Owned files changed** | `M README.md`; `A docs/ARCHITECTURE.md`, `A docs/TEST_CHECKLIST.md`, `A docs/INCREMENTS.md`, `A docs/DEMO_SCRIPT.md` |
| **QA verdict** | Pending Project Lead / QA review |

**What changed**

- Replaced the baseline skeleton README with the complete v1 guide: problem statement, feature scope, architecture diagram, stack, project structure, Windows PowerShell setup, configuration reference, dashboard usage, CSV format, API reference, analysis contract and validation rules, UI states/offline fallback, testing, QA workflow, security notes, troubleshooting, limitations and next steps.
- Added `docs/ARCHITECTURE.md`: component and data-flow diagrams, ownership boundaries, backend config/routes, pipeline request/validation, SQLite schema and persistence guarantees, request flows, validation/error strategy, frontend state/render/chart lifecycle, offline fallback, security/XSS approach and failure matrix.
- Added `docs/TEST_CHECKLIST.md`: offline vs live verification sections with exact commands and expected results, requirement traceability matrix, sign-off block.
- Added `docs/DEMO_SCRIPT.md`: timed 6–8 minute faculty demo walkthrough, pre-demo checklist, honest failure/fallback plan and Q&A preparation.
- Added this increment record.

**Verification performed by Docs before QA (offline; no live Gemini call)**

| Check | Result |
|---|---|
| `.venv\Scripts\python.exe -m pytest -q` | `162 passed in 1.94s` (70 analysis + 87 API + 5 skeleton) |
| Test suite with placeholder key env override | `162 passed in 1.87s`; no live Gemini call |
| Temp-DB app import, `GET /`, `/api/health`, `/api/results` | 200 HTML; `{"ok":true,...}`; empty zero state; temp DB deleted after check; `data/cora.db` untouched |
| Offline temp-server API examples (placeholder key env override, port 5097/5098/5099) | Verified CSV `201 {"count":20}`, JSON list `201 {"count":1}`, duplicate `400 {"error":"Review ID 'R001' already exists."}`, wrong header, raw/empty/object JSON errors, 201-row and >1 MB limits, unknown route, `DELETE` method, missing multipart field, `/.env` 404, missing-key analyze `500` with results still empty and DB `total=1, analyzed=0`, hostile ID error echoed literally in JSON |
| CLI offline error paths | Missing placeholder key → `Error [MISSING_API_KEY]`, exit 1; missing file → `Error [INVALID_INPUT]`, exit 1 |
| Frontend static sink scan | 0 matches for `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function` |
| Docs commands / scripts sanity | Checklist commands for DB inspection, legacy rebuild, 201-row/oversize uploads and results validation were executed on temp files outside the repo |

**Docs accuracy notes for QA**

- The implementation calls Gemini's REST API through `requests`; `google-genai` is not a dependency. Docs describe the actual implementation.
- No automatic retry exists; docs state that transient Gemini errors require manual retry via the **Retry analysis** button or a repeated `POST /api/analyze`.
- `POST /api/reviews` returns **201** on success; `POST /api/analyze` returns **200**; unknown `/api` routes or methods return **400** JSON errors.
- `LLM_PROVIDER` is present in `.env.example` but not read by the code; docs mark it informational.
- `GEMINI_TIMEOUT` (default 60 s) is supported by `analysis.py` but not listed in `.env.example`; docs list it as optional.

**QA checklist for this increment:** run `docs/TEST_CHECKLIST.md` CHK-01 and CHK-14, confirm `git diff --name-only 6cb1f3f..feature/docs` lists only `README.md` and `docs/*.md`, confirm no key material in tracked docs, and spot-check the API examples on a temporary database.

---

## 8. Cross-step evidence summary

| Evidence | Step 1 | Step 2 | Step 3 | Step 4 |
|---|---|---|---|---|
| Analysis tests (`tests/test_analysis.py`) | 70 passed | 70 passed | 70 passed | 70 passed |
| API tests (`tests/test_api.py`) | not yet added | 87 passed | 87 passed | 87 passed |
| Skeleton tests (`tests/test_skeleton.py`) | 1 stale failure in full run | 5 passed | 5 passed | 5 passed |
| Full Python suite | `1 failed, 73 passed` | `162 passed` | `162 passed` | `162 passed` |
| Live Gemini evidence | CLI on 20 sample reviews | Live API on temp DB: 20 CSV + 2 JSON reviews (retry after 503) | Live UI: 20 CSV + 2 pasted reviews = 22 rows | Not required (offline verification only) |
| Browser QA evidence | — | — | 95/95 offline + 63/63 live | Pending QA |
| QA verdict | FAIL → PASS | PASS | PASS | Pending |

**Live output variation log (observed; not deterministic):**

| Run | Rows | Positive | Neutral | Negative | avg_score |
|---|---|---|---|---|---|
| Step 1 CLI | 20 | 6 | 4 | 10 | −0.09 |
| Step 2 API (after 503 retry) | 20 | 6 | 4 | 10 | −0.10 |
| Step 3 live UI | 20 | 6 | 5 | 9 | −0.10 |
| Step 3 live UI after two pastes | 22 | 8 | 5 | 9 | −0.01 |

Use structural expectations in tests and demos; do not hard-code sentiment counts from one run.

---

## 9. Merge status and owner decision

- `main` currently contains only the baseline skeleton commit `463b9b2fff4812c7dbbd89cfdabaee4889101dad`.
- No feature branch or QA branch has been merged or pushed.
- After Step 4 passes QA, the owner decides whether to merge the verified chain into `main`. Until then, the full working application exists on `feature/docs` (which includes all passed Steps 1–3 code, QA reports and documentation) and on the respective feature/QA branches.
- Per standing Git rules, Bots never switch branches, merge to `main` or push; the Docs specialist only committed documentation on `feature/docs`.

---

## 10. Template for future increments

When a new step passes QA, add a row/section here with:

- Step name, owner bot, feature branch and full commit hash, parent commit.
- Only-owned files changed and a concise summary of behavior added.
- Automated test counts and any live/manual evidence with observed results.
- QA branch, report path, verdict, pass commit hash; any FAIL → rework → re-test history.
- Non-blocking notes and merge status (unmerged until owner approval).

*Recorded by Docs on `feature/docs`, 2026-12-24.*
