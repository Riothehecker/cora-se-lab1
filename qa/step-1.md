# QA Report — Step 1: Data & Analysis Pipeline

- **Verdict:** **FAIL — blocked on live Gemini verification; no owner code defect established in reviewed scope**
- **Owner:** Data & Analysis
- **Commit under test:** `afdbafd6af7d5416312dc355c1931240ea7d4cb3` (`feat(analysis): add Gemini review pipeline with strict validation and tests`)
- **QA branch:** `qa/step-1` (same commit as `feature/data-analysis`, branched from `main` baseline `463b9b2`)
- **Report date:** 2026-12-24 (IST)

## Commands run and observed results

| Check | Command | Observed result |
|---|---|---|
| Branch / working tree | `git status --short --branch` | `qa/step-1`; clean working tree before QA report creation |
| Commit scope | `git diff --name-status afdbafd^ afdbafd` | `M analysis.py`, `M data/sample_reviews.csv`, `A tests/test_analysis.py` only |
| Whitespace / diff check | `git diff --check afdbafd^ afdbafd` | No output (clean) |
| Step 1 tests | `.venv\Scripts\python.exe -m pytest tests/test_analysis.py -q` | `70 passed in 0.34s` |
| CLI on sample CSV | `.venv\Scripts\python.exe analysis.py data/sample_reviews.csv` | Exit code `1`; stderr: `Error [MISSING_API_KEY]: GEMINI_API_KEY is not set. Add GEMINI_API_KEY=<your Gemini key> to .env (see .env.example) and run the command again.` |
| Importable API / sample count | `.venv\Scripts\python.exe -c "import analysis; ..."` | `load_reviews`, `analyze_reviews`, `analyze_csv`, `summarize` all callable; `rows 20 unique_ids 20 unique_texts 20` |
| Full repository tests | `.venv\Scripts\python.exe -m pytest -q` | `1 failed, 73 passed in 0.73s` |
| Secret / `.env` check | `git ls-tree -r --name-only afdbafd`, `Test-Path .env`, `git grep` for key/private-key patterns | `.env` absent; no `.env` or secret material committed; only `.env.example` (unchanged baseline) and non-secret test fake key exist |

## Requirements verification

### Met with offline evidence

1. **Scope and ownership:** PASS. Commit `afdbafd` touches only `analysis.py`, `data/sample_reviews.csv`, and `tests/test_analysis.py`. No `.env`, product dependency change, or another bot's file was committed. Working tree was clean.
2. **Strict-JSON Gemini prompt:** PASS by inspection. `analysis.py:178-204` requires a single strict JSON object with the six contract keys, exact enums and score range; `analysis.py:263-268` configures `responseMimeType: application/json` and a response schema. `analysis.py:59-90` defines the response schema.
3. **Strict shared-contract validation:** PASS under mocked HTTP. `analysis.py:299-311` rejects empty, malformed, fenced or prose-wrapped JSON. `analysis.py:314-413` enforces exactly the six keys, non-empty `review_id`, exact input `text`, `sentiment` in `positive|neutral|negative`, finite numeric `score` in `[-1, 1]` (rejecting bool/string/NaN), `themes` as a list of non-empty strings, `urgency` in `low|medium|high`, exact input coverage, no duplicates and input order. `summarize` (`analysis.py:504-518`) returns the shared summary shape.
4. **Clear malformed-JSON / API / input error handling:** PASS under offline tests. `AnalysisError` with stable codes is raised for `INVALID_JSON`, `VALIDATION_ERROR`, `API_ERROR`, `API_TIMEOUT`, `API_RESPONSE`, `MISSING_API_KEY`, `INVALID_INPUT` and `INVALID_MODEL`; CLI prints a concise error without a traceback and exits `1`. API key redaction is implemented at `analysis.py:102-109` and tested.
5. **20 unique varied sample reviews:** PASS. `data/sample_reviews.csv` has exact header `review_id,text`, 20 rows, 20 unique IDs, 20 unique non-empty texts, and varied topics/sentiment/urgency cues (delivery, refunds, product quality, billing, app failure, support, account compromise, etc.).
6. **Usable importable API for Backend:** PASS offline. Public functions are importable and callable, and the CLI's JSON shape matches the `/api/results` envelope (`summary` + `reviews`). Backend route integration itself is outside Step 1 and remains to be exercised in Step 2.
7. **Tests genuinely mock network and cover valid + invalid paths:** PASS. `tests/test_analysis.py:34-45` implements a call-recording `FakePost`; `tests/test_analysis.py:94-97` monkeypatches `analysis.requests.post`; `tests/test_analysis.py:78-83` supplies a fake environment and disables `.env` loading. Valid cases include input-order restoration, request schema/prompt checks, boundary/integral scores, summary math, thought-part filtering, and mocked CLI output for all 20 sample reviews (`tests/test_analysis.py:172-239, 525-589`). Invalid cases cover malformed JSON/prose/fences, bad score/sentiment/urgency/themes, text/ID mismatches, missing/duplicate/extra fields, top-level shape, missing/placeholder key, HTTP errors with key redaction, timeout/connection errors, unusable Gemini payloads, and CLI errors (`tests/test_analysis.py:247-522, 592-617`).

### Blocking must-have not demonstrated

**B1 — Live Google Gemini CLI execution was not demonstrated (severity: Blocker for Step 1 gate)**

- **Files/lines:** `analysis.py:251-296` (`call_gemini`), `analysis.py:416-463` (`analyze_reviews`), `analysis.py:539-555` (`main`).
- **Expected:** With a real `GEMINI_API_KEY` in the local untracked `.env`, running `.venv\Scripts\python.exe analysis.py data/sample_reviews.csv` completes a live Google Gemini request, exits `0`, and prints validated JSON containing 20 review analyses plus the summary.
- **Actual:** `.env` is absent and `GEMINI_API_KEY` is unset. The CLI exits `1` at `analysis.py:147-151` with `Error [MISSING_API_KEY]`. All positive pipeline and CLI tests intercept HTTP with mocks, so they do not prove Google's live endpoint accepts the request/model/response schema or returns parseable output for the sample CSV.
- **Rework/evidence needed:** Configure the real `GEMINI_API_KEY` only in the local untracked `.env` (never commit or paste it into chat/report), then run the exact CLI command above and provide the observed exit code and output summary. QA must re-run the live CLI and confirm exit `0`, 20 analysis objects with exactly the six contract keys, valid enum/range values, and a matching summary. No product-code change is requested unless the live run exposes a failure.

## Non-blocking note (not a Step 1 defect)

- **Stale skeleton test:** Full `pytest` fails only `tests/test_skeleton.py:58`, which expects the old header `["review_text"]` instead of the shared contract header `review_id,text`. Per the assignment, this earlier skeleton test is stale and belongs to Backend for Step 2; it is reported but not counted against Step 1. Full suite observed: `1 failed, 73 passed`.
- **Minor strictness observation:** `analysis.py:377-384` rejects an empty `themes` list. This is stricter than the bare shared type `list[string]`, but matches the prompt rule at `analysis.py:196` requiring 1–5 topics and is not treated as a defect.

## Gate decision

**FAIL for Step 1** until the live Gemini CLI run is evidenced. The reviewed owner code shows no established defect in scope, and the offline suite is strong and genuinely network-mocked; however, the Step 1 must-have "CLI pipeline using Google Gemini" has not been demonstrated working end-to-end, so the gate cannot PASS.
