# Public-Catastropic-Crisis-Briefing-Assistant

 **AAI-530 Final Team Project · Group 6 · University of San Diego · MS in Applied Artificial Intelligence**


## Project overview
We aim to build an assistant that will help executives brief the public on information regarding public catastrophies. This assistant will achieve this by relying on official communications and real time information only to generate briefings for exeutives. The information gathered and sent to our assistant will be form reliable sources to ensure that misinformation is not sent out to the public, with the goal of helping create faster responses during high pressure situations. 


## Team contributions

| Team member | Responsibility | Contributions |
|---|---|---|
| Nikita Saran | Data acquisition and verification | Source integration, retrieval of real time data, validation of source credibility |
| Jasmine Duong | LLM integration, prompt engineering, and briefing generation | Integrate LLM through API, develop system instructions and prompts to create briefings |
| Reema Eid | Crisis analysis, briefing generation and safety | Generate situation reports, compare current updates against previous updates, implement safeguards |
| Glen Salazar | UI, testing and documentation | Build chat interface or dashboard, display crisis information, develop testing framework and evaluate responses | 

## Repository Structure

```
Public-Catastrophic-Crisis-Briefing-Assistant/
├── README.md
├── requirements.txt                      # anthropic SDK (briefing module) + ipykernel (notebooks)
├── .gitignore                            # excludes .env (API key)
├── .github/
│   └── workflows/
│       └── validation.yml                # CI: pipeline validation + briefing and reporting unit tests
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
│   ├── run_reporting.py                  # briefing -> situation report, executive briefing, public draft
│   ├── run_validation.py                 # run the pipeline validation tests
│   ├── validate_schema.py                # check output against the JSON schema
│   ├── run_live_evidence.py              # one-command live evidence bundle
│   ├── run_briefing.py                   # generate a briefing from the command line
│   ├── run_prompt_experiment.py          # compare prompt versions
│   ├── prompt_questions.json             # question set for the prompt comparison
│   ├── test-matrix.md                    # test plan
│   └── test-results*.md / *.json         # saved test results and snapshots
│
├── docs/
│   ├── data-schema.md                    # data fields + briefing output format
│   ├── briefing-analysis-and-safety.md   # crisis analysis, public statement rules, safety checks, approval
│   ├── verification-policy.md            # how records are classified
│   ├── decision-logic.md                 # scoring and decision rules
│   ├── assumptions-register.md
│   ├── threat-model.md
│   ├── source-compliance-and-scope.md
│   ├── live-ingestion-readiness.md
│   ├── live-retrieval-evidence.md
│   ├── hardening-coverage-matrix.md
│   ├── runbook.md                        # how to run the system
│   └── submission-index.md
│
├── logs/
│   ├── live-fetch-log.jsonl              # log of live API fetches
│   └── run-manifest.jsonl                # record of pipeline runs
│
├── assets/
│   ├── data-flow.svg                     # data flow diagram
│   ├── checklist.pdf
│   └── data-sources-strategy.pdf
│
└── *.html               

```

---

## Setup

- Python 3.12

Setup:

```bash
# 1. Clone and enter the repo
git clone https://github.com/nik1saran/Public-Catastrophic-Crisis-Briefing-Assistant.git
cd Public-Catastrophic-Crisis-Briefing-Assistant

# 2. Install dependencies
pip install -r requirements.txt

```

### Environment variables

Create `.env` in the project root. Never commit real keys.

```dotenv
ANTHROPIC_API_KEY=your_key
```
Optional: To choose a different model or backend, add `CRISIS_LLM=anthropic:claude-haiku-5-5` to .env file.

## Usage

### Crisis analysis, situation reports and release safeguards

This step takes the grounded briefings from `briefing.py` and turns them into material an executive can use. It makes **no LLM calls**, so it needs no API key, the same input always gives the same report, and every number traces back to a verified source.

```bash
# Uses the two newest files in data/briefings/ (newest = current, the one before = previous)
python tests/run_reporting.py

# Or name the files, and optionally narrow the public statement to one area
python tests/run_reporting.py data/briefings/briefing-<run_id>.json \
    --previous data/briefings/briefing-<older_run_id>.json \
    --batch data/live/validated-output-live_<timestamp>.json \
    --area "Bay County"
```

Run `tests/run_briefing.py` first if `data/briefings/` is empty. The script prints what changed since the previous briefing and whether the public draft passed the safety checks, then writes three files to `data/reports/`:

- a **situation report** (JSON): events grouped as confirmed, preliminary or conflicting, plus priority events, information gaps and changes since the last update;
- an **executive briefing** (Markdown): bottom line, priority events, changes, and what is not yet known;
- a **public statement draft** (JSON), saved as `pending_review`. The script never releases anything.

**Safeguards:**
- Confirmed facts are attributed to their source. Preliminary information is hedged. Conflicting reports are never stated as fact.
- Casualty and population numbers appear only if they were verified. A draft is **blocked** if it contains an unverified number, a number about harm to people, or a vague estimate such as "dozens of victims".
- Release needs a named reviewer. Approval records a hash of the exact text, any edit cancels the approval, and the safety checks run again at release.
- Every action can be appended to a JSONL audit log.

`notebooks/briefing-analysis-demo.ipynb` walks through the full flow. `docs/briefing-analysis-and-safety.md` has the report fields, statement rules and known limitations, plus the list of functions the UI calls ("Functions for Person 4 (UI)").

### Running the tests

```bash
python -m unittest tests.test_briefing tests.test_reporting   # unit tests, no API key needed (install requirements.txt first)
python tests/run_validation.py                                # pipeline validation
```

CI (`.github/workflows/validation.yml`) runs these on every push to `main` and on pull requests that change code, tests, data, schemas or docs.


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
| `.env` | Local API key and optional model setting. Never committed. |

Actual files are generated when stages execute. The repository may omit source data or results to protect credentials, respect source terms, and keep submission size manageable.

# Limitations and Failure Modes
## Model and Prompt Behavior
* Run-to-run variation: the same question and prompt can give different wording, different details or an occasional fallback. The consistency check flags differences in detail seelction, not contradictions
* Haiku-only testing: all prompt comparisons and consistency runs used Haiku 5.5.
* v2 adds unsourced advice: it lacks v1's preliminary rule and v3's decline behavior
* Hedging about currency (v1 to v3): the model said it couldn't confirm which alerts were still in effect, v4 fixes this
* Summary `answerable` inconsistency (v4): the model sometimes declined when the data held only routine itmes. v5 fixes this for that question type only
* Ambiguous `emergency_actions` template: it can mean safety advice or evacuation orders

## Grounding and Safety Checks
* Spelled out numbers aren't checked in either layer. "Tweleve people were killed" passes safety checks, but "eight" passes the grounding checks.
* The check for location names only checks for made up proper nouns instead of checking for a match between the produced summary and the sources.
* A verbatim quote proves the text exists, not that the claim is right.
* v4's "records are current" rule depends on code filtering. If unfiltered records reach the model, it would present stale alerts ad current.

## Data Limitations
* No cross-source event matching: the same incident from USGS, NOAA, and FEMA can appear as separate events.
* Event matching by `event_id`: NOAA issues a new alert ID when it updates an alert, so an update shows as one ended event plus a new one.
* Casualties and affected population are almost always "not reported".
* History between runs isn't saved.

## Reporting Layer
* Trends mostly reflect alert turnover, not real escalation, when snapshots are minutes apart.
* Old briefing files can crash teh report.
* Very long event names from alerts that cover many zones.


