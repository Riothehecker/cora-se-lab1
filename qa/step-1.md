# QA Report — Step 1: Data & Analysis Pipeline

- **Verdict:** **PASS**
- **Owner:** Data & Analysis
- **Commit under test:** `afdbafd6af7d5416312dc355c1931240ea7d4cb3` (`feat(analysis): add Gemini review pipeline with strict validation and tests`)
- **QA branch:** `qa/step-1` (product commit `afdbafd`; QA report committed on `qa/step-1` only)
- **Report date:** 2026-12-24 (IST)

## Commands run and observed results

| Check | Command | Observed result |
|---|---|---|
| Branch / working tree | `git status --short --branch` | `qa/step-1`; clean working tree before report update |
| Commit scope | `git diff --name-status afdbafd^ afdbafd` | `M analysis.py`, `M data/sample_reviews.csv`, `A tests/test_analysis.py` only |
| Whitespace / diff check | `git diff --check afdbafd^ afdbafd` | No output (clean) |
| `.env` handling | `Test-Path .env`; `git check-ignore -v .env`; `git ls-files --error-unmatch .env`; `git ls-tree -r --name-only HEAD` | `.env exists`; ignored by `.gitignore:2:.env`; not tracked by Git and not present in the commit tree. Key contents were not read or printed. |
| Step 1 tests | `.venv\Scripts\python.exe -m pytest tests/test_analysis.py -q` | `70 passed in 0.35s` |
| Live CLI on sample CSV | `.venv\Scripts\python.exe analysis.py data/sample_reviews.csv` | **Exit code `0` on first attempt**; stdout `6568` chars; stderr empty |
| Live output contract check | Validated parsed CLI stdout against shared contract and input CSV | `contract_validation=PASS`; top-level keys `summary,reviews`; 20 reviews; 20 unique IDs `R001`–`R020` in input order; exact six keys; all texts match input; scores `-1.0` to `0.9`; themes 3–4 non-empty strings each; urgencies `high=6, low=10, medium=4`; summary `{"positive":6,"neutral":4,"negative":10,"avg_score":-0.09}` matches counts and score mean |
| Importable API / sample count | `.venv\Scripts\python.exe -c "import analysis; ..."` | `load_reviews`, `analyze_reviews`, `analyze_csv`, `summarize` all callable; `rows 20 unique_ids 20 unique_texts 20` |
| Full repository tests | `.venv\Scripts\python.exe -m pytest -q` | `1 failed, 73 passed in 0.73s` (stale skeleton test only; see note) |
| Secret check | Commit/tree inspection and pattern grep | No `.env` or secret material committed; only `.env.example` (unchanged baseline) and a non-secret test fake key exist |

## Requirements verification

1. **Scope and ownership:** PASS. Commit `afdbafd` touches only `analysis.py`, `data/sample_reviews.csv`, and `tests/test_analysis.py`. No `.env`, dependency change, or another bot's file was committed. Working tree is clean.
2. **Strict-JSON Gemini prompt:** PASS. `analysis.py:178-204` requires a single strict JSON object with the six shared keys, exact enums and score range; `analysis.py:263-268` configures `responseMimeType: application/json` and a response schema. `analysis.py:59-90` defines the response schema.
3. **Strict shared-contract validation:** PASS, verified offline and with live output. `analysis.py:299-311` rejects empty, malformed, fenced or prose-wrapped JSON. `analysis.py:314-413` enforces exactly the six keys, non-empty `review_id`, exact input `text`, `sentiment` in `positive|neutral|negative`, finite numeric `score` in `[-1, 1]` (rejecting bool/string/NaN), `themes` as a list of non-empty strings, `urgency` in `low|medium|high`, exact input coverage, no duplicates and input order. `summarize` (`analysis.py:504-518`) returns the shared summary shape. The live 20-review CLI output passed all these checks.
4. **Clear malformed-JSON / API / input error handling:** PASS. `AnalysisError` with stable codes is raised for `INVALID_JSON`, `VALIDATION_ERROR`, `API_ERROR`, `API_TIMEOUT`, `API_RESPONSE`, `MISSING_API_KEY`, `INVALID_INPUT` and `INVALID_MODEL`; CLI prints a concise error without a traceback and exits `1`. API key redaction is implemented at `analysis.py:102-109` and tested.
5. **20 unique varied sample reviews:** PASS. `data/sample_reviews.csv` has exact header `review_id,text`, 20 rows, 20 unique IDs, 20 unique non-empty texts, and varied topics/sentiment/urgency cues (delivery, refunds, product quality, billing, app failure, support, account compromise, etc.).
6. **Usable importable API for Backend:** PASS. Public functions are importable and callable, and the CLI's live JSON shape matches the `/api/results` envelope (`summary` + `reviews`). Backend route integration itself belongs to Step 2.
7. **Tests genuinely mock network and cover valid + invalid paths:** PASS. `tests/test_analysis.py:34-45` implements a call-recording `FakePost`; `tests/test_analysis.py:94-97` monkeypatches `analysis.requests.post`; `tests/test_analysis.py:78-83` supplies a fake environment and disables `.env` loading. Valid cases include input-order restoration, request schema/prompt checks, boundary/integral scores, summary math, thought-part filtering, and mocked CLI output for all 20 sample reviews (`tests/test_analysis.py:172-239, 525-589`). Invalid cases cover malformed JSON/prose/fences, bad score/sentiment/urgency/themes, text/ID mismatches, missing/duplicate/extra fields, top-level shape, missing/placeholder key, HTTP errors with key redaction, timeout/connection errors, unusable Gemini payloads, and CLI errors (`tests/test_analysis.py:247-522, 592-617`).
8. **Live Google Gemini CLI pipeline:** PASS. The independently executed live command exited `0` on its first attempt (no retry needed), with empty stderr, and returned strict JSON for all 20 sample reviews. The output was parsed and validated against the shared contract and input CSV as recorded in the table above. Live execution exercises `call_gemini` (`analysis.py:251-296`), `analyze_reviews` (`analysis.py:416-463`) and CLI entry point `main` (`analysis.py:539-555`).

## Defects and blockers

- **None open.** The earlier blocker B1 (live Gemini CLI not demonstrated because `GEMINI_API_KEY` was missing) was re-tested after the coordinator configured the key locally. The QA live run demonstrated the real Gemini path works end-to-end, and `.env` remains ignored and untracked. No owner code defect was established.

## Non-blocking notes (not Step 1 defects)

- **Stale skeleton test:** Full `pytest` still fails only `tests/test_skeleton.py:58`, which expects the old header `["review_text"]` instead of the shared contract header `review_id,text`. This earlier skeleton test belongs to Backend for Step 2; it is reported but not counted against Step 1. Full suite observed: `1 failed, 73 passed`.
- **Minor strictness observation:** `analysis.py:377-384` rejects an empty `themes` list. This is stricter than the bare shared type `list[string]`, but matches the prompt rule at `analysis.py:196` requiring 1–5 topics and is not treated as a defect.

## Gate decision

**PASS for Step 1.** Every must-have requirement is demonstrated working with offline tests plus the live Gemini CLI run, and the committed scope is clean with no secrets. The next step may be unblocked.
