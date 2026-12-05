# Public Catastrophic Crisis Briefing Assistant

**AAI-530 Final Team Project · Group 6 · University of San Diego · MS in Applied Artificial Intelligence**


## Project overview

The Public Catastrophic Crisis Briefing Assistant helps executives brief the public during public catastrophes such as earthquakes, severe weather and federally declared disasters. It uses official communications and real-time information only (USGS, NOAA and FEMA), and it generates briefings, answers questions and drafts public statements that are grounded in that verified information. Relying on reliable sources keeps misinformation out of what is sent to the public, and the goal is faster, safer responses in high-pressure situations.

The assistant never releases anything on its own. Every briefing is flagged for human review, and a public statement can only be released after a named person approves the exact text.

**How it works**

```
Live sources (USGS, NOAA, FEMA)
        │  Nikita: fetch, normalize, verify (confirmed / preliminary / unverified, conflicts, expiry)
        ▼
Validated data  ──►  LLM briefing (Jasmine): grounded facts, summaries, Q&A
                              │
                              ▼
                     Reporting and safety (Reema): situation report, comparison with the
                     previous update, public statement draft, safety checks
                              │
                              ▼
                     Dashboard (Glen): feed, chatbot, briefings, human approval and release gate
```


## Team contributions

| Team member | Responsibility | Contributions |
|---|---|---|
| Nikita Saran | Data acquisition and verification | Source integration, retrieval of real-time data, validation of source credibility |
| Jasmine Duong | LLM integration, prompt engineering, and briefing generation | Integrate LLM through API, develop system instructions and prompts to create briefings |
| Reema Eid | Crisis analysis, briefing generation and safety | Generate situation reports, compare current updates against previous updates, implement safeguards |
| Glen Salazar | UI, testing and documentation | Build chat interface or dashboard, display crisis information, develop testing framework and evaluate responses |


## Model and API used

- **Provider and SDK:** the Anthropic API, called through the official `anthropic` Python SDK (version 1.16.0 or later). Requests use structured JSON output, so every answer arrives in a fixed schema (casualties, affected population, locations, emergency actions, summary, information gaps, cited records).
- **Default model:** `claude-haiku-5-5`.
- **Model used for testing:** `claude-haiku-5-5`, chosen because it is cheaper and faster for the many calls in the prompt comparison and consistency runs. **All prompt comparisons and consistency results in this project come from Haiku 5.5.** 
- **Changing the model:** no code edit is needed. Set `CRISIS_LLM` in `.env`, pass `--llm` to a script, or edit the `LLM` setting in the notebook. Accepted values are `anthropic` (default model), `anthropic:<model-id>`, `offline` (no key and no model: shows a verified record's own text, for demos and tests), or `package.module:factory` for your own backend (a function that takes `(system, user, schema)` and returns a dict).
- **Prompt versions:** `src/crisis/prompts.py` holds five system-instruction versions (`v1` to `v5`) and the question templates. The default is `v5`. `v4` and `v5` each add one rule to the previous version, so the effect of each change can be measured.
- **Grounding:** the model may use only the verified records it is given. Code then checks every fact (a record ID plus a verbatim quote, numbers compared against the sources, place names checked against the sources) and falls back to the source's own text when a check fails. The reporting step makes no LLM calls.


## Required tools and services

| Requirement | Used for | Needed for |
|---|---|---|
| Python 3.12 | Everything | All steps |
| `anthropic` package (in `requirements.txt`) | LLM calls | Briefings and Q&A |
| Anthropic API key | LLM calls | Briefings, Q&A, dashboard live mode, prompt experiments |
| `streamlit` (in `requirements.txt`) | Dashboard | `app.py` |
| `ipykernel` (in `requirements.txt`) | Notebooks | Notebooks only |
| Internet access | Fetching USGS, NOAA and FEMA data (public, no keys) | Live data pull |

The data pipeline and the reporting step use only the Python standard library. The unit tests use a fake LLM and need no key and no network.


## Repository structure

```
Public-Catastrophic-Crisis-Briefing-Assistant/
├── README.md
├── app.py                                # Streamlit dashboard: feed, chatbot, briefings, approval gate
├── requirements.txt                      # anthropic SDK, streamlit (dashboard), ipykernel (notebooks)
├── .gitignore                            # excludes .env (API key)
├── .github/
│   └── workflows/
│       └── validation.yml                # CI: briefing and reporting unit tests, pipeline validation, schema check
│
├── src/
│   └── crisis/
│       ├── __init__.py
│       ├── config.py                     # settings and paths
│       ├── source_catalog.py             # USGS / NOAA / FEMA source definitions
│       ├── connectors.py                 # API connections to the live sources
│       ├── live_evidence.py              # live fetch + parsers -> input claims
│       ├── normalization.py              # claims -> common record format
│       ├── verification.py               # scoring, conflicts, confirmed/preliminary/unverified
│       ├── pipeline.py                   # end-to-end data pipeline -> validated output
│       ├── audit.py                      # run manifests and logging
│       ├── briefing.py                   # LLM layer: filtering, grounding checks, briefings, Q&A
│       ├── prompts.py                    # system instructions (v1-v5) and question templates
│       └── reporting.py                  # situation reports, update comparison, public statements, safety checks, approval
│
├── schemas/
│   └── verified-crisis-batch.schema.json # schema for validated pipeline output
│
├── data/
│   ├── sample-validated-output.json      # small sample for demos and tests
│   ├── live/                             # live pulls: input claims, validated output, raw API responses
│   │   └── raw/<run_id>/                 # raw USGS / NOAA / FEMA responses per run
│   ├── briefings/                        # generated briefings
│   ├── reports/                          # situation reports, executive briefings, public-statement drafts
│   └── prompt_experiments/               # prompt-version comparison results
│
├── notebooks/
│   ├── validation-walkthrough.ipynb      # walks through the data pipeline
│   ├── briefing-demo.ipynb               # generates briefings, Q&A, consistency check, prompt comparison
│   └── briefing-analysis-demo.ipynb      # situation report, update comparison, public statement, approval flow
│
├── tests/
│   ├── fixtures/
│   │   └── input-claims.json             # test input data
│   ├── test_briefing.py                  # briefing unit tests (fake LLM, no API key needed)
│   ├── test_reporting.py                 # reporting and safety unit tests (no API key needed)
│   ├── test_ui_and_e2e.py                # end-to-end tests: briefing -> report -> approval and release gate
│   ├── run_validation.py                 # run the pipeline validation tests
│   ├── validate_schema.py                # check output against the JSON schema
│   ├── run_live_evidence.py              # one-command live evidence bundle
│   ├── run_briefing.py                   # generate a briefing from the command line
│   ├── run_reporting.py                  # briefing -> situation report, executive briefing, public draft
│   ├── run_prompt_experiment.py          # compare prompt versions
│   ├── prompt_questions.json             # question set for the prompt comparison
│   ├── test-matrix.md                    # test plan
│   └── test-results*.md / *.json         # saved test results and snapshots
│
├── docs/
│   ├── data-schema.md                    # data fields + briefing output format
│   ├── llm-integration-and-prompting.md  # how the LLM is called, prompt versions v1-v5, testing, findings
│   ├── briefing-analysis-and-safety.md   # crisis analysis, public statement rules, safety checks, approval
│   ├── verification-policy.md            # how records are classified
│   ├── decision-logic.md                 # scoring and decision rules
│   ├── assumptions-register.md
│   ├── threat-model.md
│   ├── source-compliance-and-scope.md
│   ├── live-ingestion-readiness.md
│   ├── live-retrieval-evidence.md
│   ├── hardening-coverage-matrix.md
│   ├── system_evaluation_and_test_cases.md  # test cases, results, six-dimension evaluation, rating rubric
│   ├── runbook.md                        # how to run the data pipeline
│   └── submission-index.md
│
├── logs/
│   ├── live-fetch-log.jsonl              # log of live API fetches
│   ├── run-manifest.jsonl                # record of pipeline runs
│   └── approval-audit.jsonl              # approvals, edits and releases from the dashboard (created on first use)
│
├── assets/
│   ├── data-flow.svg                     # data flow diagram
│   ├── checklist.pdf
│   └── data-sources-strategy.pdf
│
└── *.html                                # planning checklists from the project proposal
```

---

## Setup

Developed and tested with Python 3.12 (the version CI uses). `docs/runbook.md` lists Python 3.10 as the minimum for the data pipeline.

```bash
# 1. Clone and enter the repo
git clone https://github.com/nik1saran/Public-Catastrophic-Crisis-Briefing-Assistant.git
cd Public-Catastrophic-Crisis-Briefing-Assistant

# 2. Install dependencies
pip install -r requirements.txt
```

### Environment variables

Create a file named `.env` in the project root. Never commit real keys (`.env` is in `.gitignore`).

```dotenv
ANTHROPIC_API_KEY=your_key
```

Optional: to choose a different model or backend, add a line such as `CRISIS_LLM=anthropic:claude-haiku-5-5` to the `.env` file.


## Usage

Steps 1 to 3 build on each other: each one reads the output of the one before.

### 1. Pull verified data (no API key needed)

```bash
python tests/run_live_evidence.py
```

Fetches live USGS, NOAA and FEMA data, verifies it, checks the result against the JSON schema, and writes the files in `data/live/` (raw responses, input claims and a validated output file) plus a results report in `tests/`. Later steps read the newest `validated-output-*.json`.

**Data freshness:** the briefing step drops alerts that have expired and records that were superseded. Briefings built from old saved data (including the sample file) may therefore contain few or no events. Pull fresh data first.

### 2. Generate a briefing (needs an API key)

```bash
python tests/run_briefing.py
python tests/run_briefing.py --llm anthropic:claude-haiku-5-5 --max-events 5
```

Writes `data/briefings/briefing-<run_id>.json`. Each briefing has one entry per event with grounded facts (record ID plus verbatim quote), a review flag, a disclosure line and any conflicting information.

**Notebook (the easiest way to explore this step):** open `notebooks/briefing-demo.ipynb`, edit the Settings cell, then run all cells. Restart the kernel after changing any file in `src/`.

| Setting | Meaning | Value in the committed notebook |
|---|---|---|
| `REFRESH_DATA` | `True` pulls fresh live data first. `False` uses the newest saved file. | `False` |
| `LLM` | Model or backend (same format as `CRISIS_LLM`). | `anthropic:claude-haiku-5-5` |
| `MAX_EVENTS` | Number of events to brief. Each event is one LLM call. | `5` |
| `PROMPT_VERSION` | Prompt version, `v1` to `v5` (the code default is `v5`). | `v5` |
| `RUN_CONSISTENCY` / `RUN_COMPARISON` | Run the consistency check and the prompt-version comparison. Both make many API calls. | `True` |

### 3. Crisis analysis, situation reports and release safeguards

This step takes the grounded briefings from `briefing.py` and turns them into material an executive can use. It makes **no LLM calls**, so it needs no API key, the same input always gives the same report, and every number traces back to a verified source.

```bash
# 1. Install dependencies (ensure streamlit>=1.38.0 is listed in requirements.txt)
pip install -r requirements.txt

# 2. Configure environment variables in .env (do NOT commit .env)
# ANTHROPIC_API_KEY=your_anthropic_api_key
# CRISIS_LLM=anthropic:claude-haiku-5-5 # optional override

# 3. Launch the Streamlit Executive Dashboard & Chatbot
streamlit run app.py
```

> **Offline Demo Mode:** it is on by default when `ANTHROPIC_API_KEY` is not set. No API key or model is used: answers and briefings show each event's own verified source text instead of a model-written summary, so you can still try the Q&A, situation-report and Human-in-the-Loop (HITL) release flows without live API calls. Click **Fetch Live USGS / NOAA / FEMA** first (internet needed, no key). Saved batches and the sample file may contain no current events, because expired alerts are dropped.

#### UI & Integration Files (Team Member 4 — Glen Salazar)

- `app.py` — Unified Streamlit Executive Crisis Briefing Dashboard & Chatbot connecting live ingestion (`src/crisis/live_evidence.py`), grounded LLM Q&A and briefing generation (`src/crisis/briefing.py`, `prompts.py`), and deterministic situation reporting and human approval gates (`src/crisis/reporting.py`).
  - **Tab 1 (Real-Time Crisis Feed):** Displays active `confirmed` and `preliminary` records with clickable official source URLs, UTC publication/retrieval timestamps, casualty and affected-population figures, and conflict flags.
  - **Tab 2 (Executive Q&A Chatbot):** Free-form and template-guided Q&A (`summary`, `casualties`, `affected_population`, `locations`, `emergency_actions`, `area_actions`) across prompt versions `v1`–`v5`, surfacing cited sources, conflict warnings, and `information_gaps`.
  - **Tab 3 (Executive Briefings & Trends):** Generates situation reports, cross-run trend diffs, verified casualty tables, and downloadable Markdown executive briefings (`data/reports/`).
  - **Tab 4 (Human Approval & Release Gate):** Enforces `check_release_safety`, SHA-256 content integrity hashing, named reviewer approval/rejection, automatic `pending_review` reset on post-approval edits, and append-only audit logging (`logs/approval-audit.jsonl`).
- `tests/test_ui_and_e2e.py` — Offline end-to-end integration and HITL safety test suite (`unittest`) using a fake model and records built in code, so the tests always have current events. They verify record filtering, chatbot Q&A with sources and the review flag, empty-batch refusal, briefing-to-report chaining, fallback when the model names an ungrounded place, the offline demo backend, a made-up casualty figure being blocked, and approval resets after edits.

#### Running the End-to-End Integration & HITL Tests

```bash
python -m unittest tests.test_ui_and_e2e -v
```

CI (`.github/workflows/validation.yml`) runs the briefing tests, the reporting tests, the end-to-end tests, `run_validation.py` and `validate_schema.py` on every push to `main` and on pull requests that change code, tests, data, schemas or docs.


## Running the Project

**Without an API key** (everything here uses fake LLMs or no LLM at all):
1. `pip install -r requirements.txt`
2. Run the three test commands above. They cover the grounding checks, the reporting and safety checks, and the approval and release flow.
3. `python tests/run_live_evidence.py` pulls and verifies live public data (internet needed, no key).
4. `python tests/run_briefing.py --llm offline`, then `python tests/run_reporting.py`, builds a briefing and a situation report with no key. The offline backend shows each event's own source text instead of a model summary.
5. `streamlit run app.py` and leave **Offline Demo Mode** on to try the dashboard and approval gate.
6. Read `docs/briefing-analysis-and-safety.md`, `docs/data-schema.md` and `docs/verification-policy.md` for how information is verified, grounded and released.

**With an API key** (add it to `.env`; each call is a real, billed API request):
1. `python tests/run_live_evidence.py`, then `python tests/run_briefing.py --llm anthropic:claude-haiku-5-5 --max-events 3` (a small, inexpensive run).
2. `python tests/run_reporting.py`, then open the files it writes in `data/reports/`.
3. `streamlit run app.py` and turn **Offline Demo Mode** off to use the dashboard end to end with the model.
4. Open `notebooks/briefing-demo.ipynb` to see the briefings, the consistency check and the prompt-version comparison. Both `RUN_CONSISTENCY` and `RUN_COMPARISON` are `True` in the committed notebook and make many calls, so set them to `False` for a quick look.

**Where the evidence is:**

| Topic | Location |
|---|---|
| Prompt development and revisions (v1 to v5) | `docs/llm-integration-and-prompting.md`, `src/crisis/prompts.py` (comments explain each change), `data/prompt_experiments/` |
| Grounding and consistency checks | `src/crisis/briefing.py`, `tests/test_briefing.py` |
| Safety checks and human approval | `src/crisis/reporting.py`, `tests/test_reporting.py`, `docs/briefing-analysis-and-safety.md` |
| System evaluation (accuracy, usefulness, consistency, limitations, risks, fit) and test-case results | `docs/system_evaluation_and_test_cases.md` |
| Data verification and sources | `docs/verification-policy.md`, `docs/source-compliance-and-scope.md`, `tests/test-matrix.md` |
| Saved outputs | see the table below |


## Saved data and outputs

| File or folder | Purpose |
|---|---|
| `data/live/raw/<run_id>/` | Raw USGS, NOAA and FEMA API responses for one run. |
| `data/live/input-claims-live_<timestamp>.json` | Claims parsed from the raw responses. |
| `data/live/validated-output-live_<timestamp>.json` | Verified records with status, scores and conflicts. The briefing module reads this file. |
| `data/briefings/briefing-<run_id>.json` | Generated briefing: events, grounded facts with quotes, review flag, disclosure. |
| `data/reports/sitrep_<id>.json` | Situation report: events by certainty, priorities, gaps, changes since the previous briefing. |
| `data/reports/sitrep_<id>-executive.md` | Executive briefing in Markdown. |
| `data/reports/sitrep_<id>-public-draft.json` | Public statement draft with safety results, saved as `pending_review`. |
| `data/prompt_experiments/<timestamp>.json` | Prompt-version comparison results (v1–v5). |
| `data/sample-validated-output.json` | Small sample dataset for demos and tests. |
| `tests/live-test-results-<run_id>.json` / `.md` | Results of a live retrieval run. |
| `logs/live-fetch-log.jsonl` | Log of live API fetches. |
| `logs/run-manifest.jsonl` | Record of pipeline runs. |
| `logs/approval-audit.jsonl` | Approvals, edits, rejections and releases made in the dashboard. |
| `.env` | Local API key and optional model setting. Never committed. |

Files are generated when each stage runs. Earlier live pulls and the sample file are committed as examples. Generated briefings, reports and prompt-experiment results are created when you run the scripts, and not all of them are kept in the repository.


# Limitations and Failure Modes

## Model and Prompt Behavior
* Run-to-run variation: the same question and prompt can give different wording, different details or an occasional fallback. The consistency check flags differences in detail selection, not contradictions.
* Haiku-only testing: all prompt comparisons and consistency runs used Haiku 5.5, so the findings may not transfer to Opus.
* v2 adds unsourced advice: it lacks v1's preliminary rule and v3's decline behavior.
* Hedging about currency (v1 to v3): the model said it couldn't confirm which alerts were still in effect. v4 fixes this.
* Summary `answerable` inconsistency (v4): the model sometimes declined when the data held only routine items. v5 fixes this for that question type only.
* Ambiguous `emergency_actions` template: it can mean safety advice or evacuation orders.
* Small test set: the prompt comparison uses 8 questions on one day's data, so it shows tendencies, not proof. Usefulness was rated by one team reviewer on five saved outputs (mean 3.60 of 4; see `docs/system_evaluation_and_test_cases.md`, Section 4.1). That is a small, single-reviewer sample and the reviewer also built the dashboard, so it is not an independent measure.

## Grounding and Safety Checks
* Numbers written as words are not checked by either layer. "Twelve people were killed" passes the reporting safety check, and a spelled-out number such as "eight" passes the grounding check.
* The place-name check only looks for capitalized words that appear nowhere in the sources (made-up proper nouns). It does not check that a place belongs to the right event, so a wrong place that appears elsewhere in the sources can pass, and a correctly worded but unmatched name can be rejected.
* A verbatim quote proves the text exists, not that the claim is right.
* v4's "records are current" rule depends on code filtering. If unfiltered records reach the model, it would present stale alerts as current.
* A person must still review every output before release. The review flag, disclosure line and approval gate exist for that reason.

## Data Limitations
* No cross-source event matching: the same incident from USGS, NOAA and FEMA can appear as separate events.
* Event matching by `event_id`: NOAA issues a new alert ID when it updates an alert, so an update shows as one ended event plus a new one.
* Casualties and affected population are almost always "not reported", because the feeds rarely carry them. The system does not estimate them.
* History between runs is not saved automatically. Comparison with the previous update works only when two briefings are kept in `data/briefings/`.
* Data goes stale: alerts are rechecked for expiry when a briefing is generated, but nothing refreshes the data on its own.
* The JSON schema (`schemas/verified-crisis-batch.schema.json`) does not declare every field the pipeline produces: `casualties_reported`, `injuries_reported`, `displaced_reported`, `missing_reported`, `affected_population_reported` and `ingestion_key` are missing. Validation still passes, because the schema allows extra fields, but it does not check the types of those fields. `docs/data-schema.md` describes them.

## Reporting Layer and Dashboard
* Trends mostly reflect alert turnover, not real escalation, when snapshots are minutes apart.
* Alerts that cover many zones produce very long event names.
* The dashboard's Offline Demo Mode is not a language model. It shows each event's own source text, so it demonstrates the flow but not the quality of the model's summaries. The end-to-end tests also use a fake model, so they check the flow and the safeguards, not the quality of real model answers.


## AI use disclosure
AI was used as an assistant to produce this project, its tasks included aiding in the creation of code, and checking project completeness.

## Ethical considerations

Briefings may be repeated to the public during emergencies, so a wrong or overstated statement can cause real harm. The design reflects that: the model may use only verified official records, casualty and population figures appear only when a source states them, conflicting and preliminary information is labeled as such, missing information is reported as missing instead of being filled in, and nothing is released without a named human approving the exact text. These safeguards reduce risk but do not remove it. The listed limitations (especially unchecked spelled-out numbers and the word-based place check) show where an error could still pass, so human review remains essential.
