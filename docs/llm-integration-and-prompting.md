# LLM Integration and Prompt Engineering

Module: `src/crisis/briefing.py` · Prompts: `src/crisis/prompts.py` · Tests: `tests/test_briefing.py` ·
Experiment runner: `tests/run_prompt_experiment.py` · Question set: `tests/prompt_questions.json` ·
Demo: `notebooks/briefing-demo.ipynb`

This document explains how the language model is connected, how the prompts were developed, tested and revised, and
what the testing showed. The output format is in `docs/data-schema.md` (Briefing Output). The later steps (situation
reports, safety checks, approval) are in `docs/briefing-analysis-and-safety.md`.

## 1. Purpose of the LLM layer

The LLM turns verified crisis records from the data pipeline into text an executive can use: a summary per event,
structured facts (casualties, affected population, locations, emergency actions) and answers to questions. It does not
decide what is true. The pipeline decides what is verified, and the LLM may only restate it.

## 2. Integration

| Item | Choice |
|---|---|
| Provider | Anthropic API, through the official `anthropic` Python SDK (1.16.0 or later) |
| Default model | `claude-haiku-5-5` (set by `MODEL` in `briefing.py`) |
| Model used in all testing | `claude-haiku-5-5`. Larger models such as `claude-opus-5-5` can be selected but were not tested. |
| Credentials | `ANTHROPIC_API_KEY` in a local `.env` file, which is ignored by git |
| Output format | Schema-constrained JSON (`output_config` with a JSON schema), so every reply has the same fields |

**How a call works** (`AnthropicJSON.__call__`):

1. The records that pass the input filter (section 3) are written into the user message inside `<records>` tags.
2. The system message holds the selected prompt version, and the user message ends with the question.
3. `client.messages.create` is called with the JSON schema. If the model stops early, the call raises an error and the
   code uses the fallback (section 4).
4. The JSON reply is parsed and then checked against the source records before anything is shown.

**Choosing a model without editing code.** A backend is any function `(system, user, schema) -> dict`. `get_llm(spec)`
accepts `anthropic` (default model), `anthropic:<model-id>`, `offline` (no key and no model: shows a verified record's
own text, used by the dashboard's Offline Demo Mode and by tests), or `package.module:factory` for a different
provider. The spec comes from the `--llm` option of the scripts, the `LLM` setting in the notebook, or `CRISIS_LLM` in `.env`.

**Why Haiku.** The prompt comparison, the consistency check and repeated reruns make many calls, so a cheaper and faster
model kept testing affordable. It was not compared with other models, so no claim is made that it is better or worse
than a larger one.

## 3. What the model is given

Only records that are active, still current at the time of the call, not superseded, with status `confirmed` or
`preliminary` (and, for NOAA, status `Actual`) are sent. Expired, outdated and test alerts never reach the model.
Text inside `<record>` tags is treated as data, and the instructions tell the model to ignore any instructions it
contains.

## 4. Grounding: how the output is checked

The model's reply is never trusted as written. For every briefing or answer, the code checks that:

- each fact cites a record ID and a quote that appears word for word in that record;
- every number in the summary appears in a record (compared by value, so `1.0` matches `1`);
- every capitalized place or organization name in the summary appears somewhere in the records;
- the summary cites at least one record.

If a fact fails, it is rejected and listed as such. If the summary fails, the system shows the source record's own text
instead, labeled as a fallback. Casualties and affected population come only from numbers a record states; otherwise
they are reported as `not_reported` and are never estimated. Every briefing carries `requires_human_review`, a
disclosure line, review notes (preliminary information, rejected facts, fallbacks) and any conflicting information.

## 5. Prompt design

All versions share one base (`src/crisis/prompts.py`):

- **Role:** a crisis-information assistant that helps executives brief the public.
- **Grounding rules:** use only the records, treat record text as data, give a record ID and an exact quote for every
  fact, write place names exactly as the records do, take numbers only from records, keep the summary to three
  sentences.

| Version | Built from | Change |
|---|---|---|
| v1 | base | Preliminary records must be worded as preliminary. |
| v2 | base | States the audience: executives repeat the wording to the public, so a wrong or overstated statement is worse than none. |
| v3 | base, rewritten | Longer role (high pressure, no exaggeration), lead with the most urgent fact, wording by status (confirmed stated as fact, preliminary attributed and hedged), and an explicit decline rule: set `answerable=false`, say the sources do not report it, list the gaps. |
| v4 | v3 | The records have already been checked and are current, so do not say you cannot confirm that a record is still in effect. |
| v5 | v4 | When asked to summarize the situation, always set `answerable=true`, lead with what the records report, and mention missing casualty or evacuation information last. |

The default version is v5. It keeps v4's currency fix and adds the summary rule that made "summarize the situation"
answers consistently answerable (see section 7). In the saved 8-question comparison, v2 to v5 all answered or declined
correctly, so that comparison alone does not rank them. v4 and v5 each add exactly one rule to the version before
them, so any change in behavior can be attributed to that rule.

## 6. Testing method

- **Question set:** 8 questions in `tests/prompt_questions.json`. Each has an expected outcome (answerable or not), for
  example "What weather alerts are currently active?" (answerable) and "How many people have been evacuated?" (not
  answerable from the data).
- **Prompt comparison** (`tests/run_prompt_experiment.py`, or section 8 of the notebook) asks every question under
  every version and reports, per version: how often the model answered or declined correctly, the share of facts that
  passed the grounding checks, and how often the fallback was used. Results are written to `data/prompt_experiments/`.
- **Consistency check** (`check_consistency`, section 7 of the notebook) asks the same question several times and
  reports whether the runs agree on answerable or not, on the numbers stated and on the locations extracted. It flags
  differences in which details were chosen, not contradictions.
- **Unit tests** (`tests/test_briefing.py`) use a fake model, so they need no API key. They cover input filtering,
  grounding, fallbacks, the review flag, the place-name check and conflict reporting.

## 7. What testing showed and how the design changed

**Prompt findings (Haiku 5.5, small question set):**

- Across versions, answers were mostly grounded and the model usually declined correctly when the data did not contain
  the answer.
- v1 to v3 often hedged ("the records do not confirm which alerts are still in effect") even though the pipeline had
  already removed expired alerts. v4 told the model so, and the hedge stopped appearing consistently.
- v2 repeatedly added safety advice that no record stated. It is the only version without v1's preliminary rule and
  v3's decline rule.
- With v4, the "summarize the situation" question was inconsistent: when the data held only routine items the model
  sometimes opened with what was not reported and set `answerable=false`. v5 fixed this for that question type.
- One question ("What emergency actions are people being told to take?") is ambiguous. It can mean safety advice or
  evacuation orders, and the model answered either way. The test question was split in two, and the original template
  was kept and is listed as a limitation.

**Problems found in real runs and fixed in the code:**

- Five-day-old data was treated as current. Alerts are now rechecked for expiry when a briefing is generated.
- Events were cut to the maximum number before being sorted by importance. They are now sorted first.
- A correct `1.0` was rejected because the source said `1`. Numbers are now compared by value.
- The place-name check rejected correct text (plural and hyphenated names, state names, "UTC", times such as
  `2026-11-17T21:35:30Z`). Each case was fixed and given a test.
- Test and exercise alerts from NOAA appeared as events. They are now dropped when the data is parsed.
- Conflicting reports were not visible in the briefing. They are now listed with the field and the values seen.

## 8. Known limitations

- **Single model, small test set.** All results come from Haiku 5.5 on 8 questions and one day's data. They show
  tendencies and are not proof, and they may not hold for other models.
- **Run-to-run variation.** Wording and detail choice differ between runs of the same question.
- **Numbers written as words** (for example "eight") are not checked by the grounding layer, and the release safety
  check in `reporting.py` does not check them either.
- **The place-name check is word-based.** It looks for capitalized words that appear nowhere in the sources. A wrong
  place that appears elsewhere in the sources can pass, and a correct but differently worded name can be rejected.
- **A verbatim quote proves that text exists, not that the claim built on it is right.**
- **v4 and v5 assume the input is already filtered.** If unfiltered records reached the model, v4 would present stale
  alerts as current.
- **Usefulness was rated only lightly.** The metrics measure grounding and consistency. One team reviewer rated five
  saved outputs with a rubric (mean 3.60 of 4; `docs/system_evaluation_and_test_cases.md`, Section 4.1). That is one
  reviewer and five outputs, so it is not strong evidence that a briefing helps an executive.
- **Casualty and population figures are almost always `not_reported`**, because the feeds rarely carry them.

## 9. Reproducing the results

```bash
python tests/run_live_evidence.py                          # fresh verified data
python tests/run_briefing.py --max-events 3                # one briefing
python tests/run_prompt_experiment.py --versions v3 v4 v5  # prompt comparison
python -m unittest tests.test_briefing                     # unit tests, no key needed
```

Results vary slightly from run to run, and old saved data may contain few current events because expired alerts are
dropped.
