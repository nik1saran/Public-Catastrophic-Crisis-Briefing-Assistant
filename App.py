"""
Public Catastrophic Crisis Briefing Assistant — Executive Dashboard & Chatbot
AAI-530 Final Project (Team 6) | Component Owner: Glen Salazar
Repository: https://github.com/nik1saran/Public-Catastrophic-Crisis-Briefing-Assistant

This file will connect all four team components into a unified Streamlit application:
  1. Nikita Saran  — Live data ingestion & verification (src/crisis/live_evidence.py, pipeline.py)
  2. Jasmine Duong — Grounded LLM Q&A & briefing generation (src/crisis/briefing.py, prompts.py)
  3. Reema Eid     — Situation reports, trend diffs & safety gates (src/crisis/reporting.py)
  4. Glen Salazar  — Executive dashboard, chatbot UI & Human-in-the-Loop (HITL) release gate

Setup:
    pip install -r requirements.txt streamlit>=1.38.0
    streamlit run app.py
"""

from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st

from src.crisis.briefing import (
    answer_question,
    build_briefing,
    get_llm,
    load_env,
    select_input_records,
)
from src.crisis.live_evidence import run_live_evidence_bundle
from src.crisis.prompts import DEFAULT_VERSION, PROMPT_VERSIONS, TEMPLATES
from src.crisis.reporting import (
    approve,
    build_situation_report,
    check_release_safety,
    draft_public_statement,
    edit_draft,
    information_status,
    reject,
    release,
    render_executive_briefing,
    verified_figures,
)

REPO_ROOT = Path(__file__).resolve().parent
DATA_DIR = REPO_ROOT / "data"
LIVE_DIR = DATA_DIR / "live"
BRIEFINGS_DIR = DATA_DIR / "briefings"
REPORTS_DIR = DATA_DIR / "reports"
APPROVAL_LOG_PATH = REPO_ROOT / "logs" / "approval-audit.jsonl"

STATUS_BADGE = {
    "confirmed": "🟢 Confirmed",
    "preliminary": "🟡 Preliminary",
    "conflicting": "🔴 Conflicting",
    "unverified": "⚪ Unverified",
}

# Helpers: loading saved artifacts & deterministic offline fallback LLM

def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _list_validated_batches() -> list[Path]:
    paths: list[Path] = []
    if LIVE_DIR.exists():
        paths.extend(sorted(LIVE_DIR.glob("validated-output-*.json"), reverse=True))
    sample = DATA_DIR / "sample-validated-output.json"
    if sample.exists():
        paths.append(sample)
    return paths


def _list_saved_briefings() -> list[Path]:
    if not BRIEFINGS_DIR.exists():
        return []
    return sorted(BRIEFINGS_DIR.glob("briefing-*.json"), reverse=True)


def _offline_demo_llm(system_prompt: str, user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Deterministic offline fallback when ANTHROPIC_API_KEY is not configured.

    Allows instructors and reviewers to exercise the full UI, briefing flow,
    and HITL approval gate without live API credentials.
    """
    return {
        "casualties": "Not reported in offline demo mode (configure ANTHROPIC_API_KEY for live extraction).",
        "affected_population": "See verified source records in the Real-Time Crisis Feed tab.",
        "locations": "Refer to active verified USGS, NOAA, and FEMA records.",
        "emergency_actions": "Follow official local emergency management, NOAA, USGS, and FEMA guidance.",
        "summary": (
            "Offline demo response: connect ANTHROPIC_API_KEY in .env to run live "
            "Claude structured extraction against the active verified crisis batch."
        ),
        "answerable": True,
        "information_gaps": ["Live LLM extraction disabled in offline demo mode."],
        "cited_record_ids": [],
    }


def _resolve_llm(use_offline_demo: bool, model_override: str) -> Any:
    if use_offline_demo:
        return _offline_demo_llm
    spec = model_override.strip() or None
    return get_llm(spec)


def _save_report_artifacts(report: dict[str, Any], exec_md: str, draft: dict[str, Any]) -> dict[str, Path]:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = report["report_id"]
    report_path = REPORTS_DIR / f"{stem}.json"
    exec_path = REPORTS_DIR / f"{stem}-executive.md"
    draft_path = REPORTS_DIR / f"{stem}-public-draft.json"

    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    exec_path.write_text(exec_md, encoding="utf-8")
    clean_draft = {k: v for k, v in draft.items() if not k.startswith("_")}
    draft_path.write_text(json.dumps(clean_draft, indent=2), encoding="utf-8")
    return {"report": report_path, "executive": exec_path, "draft": draft_path}


def _init_session_state() -> None:
    defaults = {
        "active_batch": None,
        "active_batch_label": None,
        "current_briefing": None,
        "previous_briefing": None,
        "situation_report": None,
        "executive_markdown": None,
        "public_draft": None,
        "chat_history": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# Sidebar: Data Source, Live Ingestion & Model Controls

def render_sidebar() -> tuple[bool, str, str]:
    st.sidebar.title("Crisis Command Controls")
    st.sidebar.caption("Team 6 • AAI-530 • USD Shiley-Marcos School of Engineering")

    # 1. Live Ingestion (Nikita's module)
    st.sidebar.subheader("1. Real-Time Data Ingestion")
    if st.sidebar.button("Fetch Live USGS / NOAA / FEMA", use_container_width=True, type="primary"):
        with st.sidebar.status("Fetching and verifying official feeds...", expanded=True) as status:
            try:
                bundle = run_live_evidence_bundle(REPO_ROOT)
                validated_path = Path(bundle["validated_output"])
                st.session_state.active_batch = _load_json(validated_path)
                st.session_state.active_batch_label = f"Live run: {bundle['run_id']}"
                status.update(
                    label=f"Loaded {bundle['record_count']} records ({bundle['run_id']})",
                    state="complete",
                )
            except Exception as exc:
                status.update(label=f"Live fetch failed: {exc}", state="error")

    batch_files = _list_validated_batches()
    if batch_files:
        labels = [p.relative_to(REPO_ROOT).as_posix() for p in batch_files]
        selected_idx = st.sidebar.selectbox(
            "Or load saved validated batch",
            options=range(len(batch_files)),
            format_func=lambda i: labels[i],
        )
        if st.sidebar.button("Load Selected Batch", use_container_width=True):
            chosen = batch_files[selected_idx]
            st.session_state.active_batch = _load_json(chosen)
            st.session_state.active_batch_label = labels[selected_idx]

        # Auto-load newest batch on first visit
        if st.session_state.active_batch is None:
            st.session_state.active_batch = _load_json(batch_files[0])
            st.session_state.active_batch_label = labels[0]
    else:
        st.sidebar.warning("No validated batch files found in data/. Run a live fetch.")

    st.sidebar.divider()

    # 2. LLM Settings (Jasmine's module)
    st.sidebar.subheader("2. LLM & Prompt Configuration")
    has_api_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    use_offline_demo = st.sidebar.toggle(
        "Offline Demo Mode (no API calls)",
        value=not has_api_key,
        help="Uses a deterministic mock LLM when ANTHROPIC_API_KEY is absent.",
    )
    if not has_api_key and not use_offline_demo:
        st.sidebar.error("ANTHROPIC_API_KEY is not set in .env or environment.")

    model_override = st.sidebar.text_input(
        "CRISIS_LLM override (optional)",
        value=os.environ.get("CRISIS_LLM", ""),
        placeholder="e.g. anthropic:claude-haiku-5-5",
    )
    prompt_version = st.sidebar.selectbox(
        "Prompt Version",
        options=list(PROMPT_VERSIONS.keys()) if isinstance(PROMPT_VERSIONS, dict) else list(PROMPT_VERSIONS),
        index=(
            list(PROMPT_VERSIONS.keys()).index(DEFAULT_VERSION)
            if isinstance(PROMPT_VERSIONS, dict) and DEFAULT_VERSION in PROMPT_VERSIONS
            else 0
        ),
    )

    st.sidebar.divider()

    # 3. Saved Briefings (quick load for Reema's reporting module)
    st.sidebar.subheader("3. Saved Briefings")
    saved_briefings = _list_saved_briefings()
    if saved_briefings:
        b_labels = [p.name for p in saved_briefings]
        b_idx = st.sidebar.selectbox(
            "Load saved briefing JSON",
            options=range(len(saved_briefings)),
            format_func=lambda i: b_labels[i],
        )
        if st.sidebar.button("Load Briefing into Report View", use_container_width=True):
            st.session_state.current_briefing = _load_json(saved_briefings[b_idx])
            if b_idx + 1 < len(saved_briefings):
                st.session_state.previous_briefing = _load_json(saved_briefings[b_idx + 1])
            report = build_situation_report(
                st.session_state.current_briefing,
                previous=st.session_state.previous_briefing,
                batch=st.session_state.active_batch,
            )
            st.session_state.situation_report = report
            st.session_state.executive_markdown = render_executive_briefing(report)
            st.session_state.public_draft = draft_public_statement(report)
            st.sidebar.success(f"Loaded {b_labels[b_idx]}")

    return use_offline_demo, model_override, prompt_version



# Tab 1: Real-Time Crisis Feed (Sources, Timestamps, Casualties, Conflicts)

def render_crisis_feed_tab(batch: dict[str, Any] | None) -> None:
    st.header("Real-Time Verified Crisis Feed")
    if not batch:
        st.info("Load a validated batch or run a live fetch from the sidebar to view crisis records.")
        return

    all_records = batch.get("active_records") or batch.get("records", [])
    safe_records = select_input_records(batch)

    confirmed_cnt = sum(1 for r in safe_records if r.get("status") == "confirmed")
    prelim_cnt = sum(1 for r in safe_records if r.get("status") == "preliminary")
    conflict_cnt = sum(1 for r in safe_records if r.get("conflict_flags") or r.get("has_conflict"))
    total_casualties = sum(
        int(r.get("casualties_reported") or 0)
        for r in safe_records
        if isinstance(r.get("casualties_reported"), (int, float))
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Active Verified Records", len(safe_records))
    c2.metric("Confirmed", confirmed_cnt)
    c3.metric("Preliminary", prelim_cnt)
    c4.metric("Conflicts Flagged", conflict_cnt)
    c5.metric("Reported Casualties", total_casualties if total_casualties > 0 else "None / N/A")

    st.caption(
        f"Batch source: `{st.session_state.active_batch_label}` | "
        f"Ingestion Run ID: `{batch.get('ingestion_run_id', 'N/A')}` | "
        f"Total raw records in batch: {len(all_records)}"
    )

    # Filters
    f1, f2 = st.columns(2)
    status_filter = f1.multiselect(
        "Filter by verification status",
        options=["confirmed", "preliminary"],
        default=["confirmed", "preliminary"],
    )
    sources_available = sorted({r.get("source_name", "Unknown") for r in safe_records})
    source_filter = f2.multiselect(
        "Filter by official source",
        options=sources_available,
        default=sources_available,
    )

    filtered = [
        r for r in safe_records
        if r.get("status") in status_filter and r.get("source_name", "Unknown") in source_filter
    ]

    if not filtered:
        st.warning("No records match the current filters.")
        return

    # Structured table showing sources, timestamps, locations, and casualty figures
    table_rows = []
    for r in filtered:
        table_rows.append(
            {
                "Status": STATUS_BADGE.get(r.get("status", "unverified"), r.get("status", "")),
                "Event Type": r.get("event_type", "unknown"),
                "Location": r.get("location_name") or r.get("region") or "Unspecified",
                "Casualties": r.get("casualties_reported") if r.get("casualties_reported") is not None else "Not reported",
                "Affected / Displaced": r.get("displaced_reported") or r.get("affected_population") or "Not reported",
                "Source": r.get("source_name", "Unknown"),
                "Published (UTC)": r.get("published_at_utc") or "N/A",
                "Retrieved (UTC)": r.get("retrieved_at_utc") or "N/A",
                "Source URL": r.get("source_url") or "",
                "Conflicts": ", ".join(r.get("conflict_flags", [])) if r.get("conflict_flags") else "None",
            }
        )

    st.dataframe(
        table_rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Source URL": st.column_config.LinkColumn("Source URL", display_text="Open Official Source"),
        },
    )

    with st.expander("Inspect Detailed Source Attribution & Record Claims"):
        for r in filtered[:25]:
            st.markdown(
                f"**{r.get('event_id', r.get('record_id', 'Record'))}** — "
                f"{STATUS_BADGE.get(r.get('status', ''), r.get('status', ''))} | "
                f"**Source:** [{r.get('source_name', 'Official Source')}]({r.get('source_url', '#')}) | "
                f"**Published:** `{r.get('published_at_utc', 'N/A')}` | "
                f"**Retrieved:** `{r.get('retrieved_at_utc', 'N/A')}`"
            )
            if r.get("summary") or r.get("headline") or r.get("description"):
                st.write(r.get("summary") or r.get("headline") or r.get("description"))
            st.divider()



# Tab 2: Executive Q&A Chatbot (Jasmine's briefing.answer_question)

def render_chatbot_tab(
    batch: dict[str, Any] | None,
    use_offline_demo: bool,
    model_override: str,
    prompt_version: str,
) -> None:
    st.header("Executive Crisis Q&A Assistant")
    st.caption(
        "Ask questions grounded strictly in verified official records. "
        "Every answer includes source citations, conflict warnings, and information gaps."
    )

    if not batch:
        st.info("Load a validated crisis batch from the sidebar to ask questions.")
        return

    # Quick executive template buttons
    col_t, col_a = st.columns([2, 1])
    template_options = ["Free-form question"] + list(TEMPLATES.keys())
    selected_template = col_t.selectbox("Optional Briefing Template", options=template_options)
    area_input = col_a.text_input(
        "Target Area (for area_actions)",
        placeholder="e.g. Southern California",
        disabled=(selected_template != "area_actions"),
    )

    # Display chat history
    for entry in st.session_state.chat_history:
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            _render_qa_response(entry["response"])

    user_q = st.chat_input("Ask an executive briefing question (e.g., What are the confirmed casualties and emergency actions?)")
    if user_q:
        with st.chat_message("user"):
            st.write(user_q)
        with st.chat_message("assistant"):
            with st.spinner("Generating verified executive response..."):
                llm = _resolve_llm(use_offline_demo, model_override)
                tpl = None if selected_template == "Free-form question" else selected_template
                fmt_kwargs = {"area": area_input} if tpl == "area_actions" and area_input.strip() else {}
                resp = answer_question(
                    batch=batch,
                    question=user_q,
                    llm=llm,
                    template=tpl,
                    version=prompt_version,
                    **fmt_kwargs,
                )
            _render_qa_response(resp)
            st.session_state.chat_history.append({"question": user_q, "response": resp})


def _render_qa_response(resp: dict[str, Any]) -> None:
    if resp.get("llm_error"):
        st.error(f"LLM Error: {resp['llm_error']}")

    st.markdown(resp.get("answer", "No response generated."))

    if resp.get("conflicts", {}).get("has_conflict"):
        flags = ", ".join(resp["conflicts"].get("flags", []))
        st.warning(f"Conflicting reports detected: {flags}")

    gaps = resp.get("information_gaps") or []
    if gaps:
        st.info("**Information Gaps / Uncertainty:** " + "; ".join(gaps))

    sources = resp.get("sources") or []
    if sources:
        with st.expander(f"Sources & Timestamps ({len(sources)} cited)"):
            for s in sources:
                st.markdown(
                    f"- [{s.get('source_name', 'Source')}]({s.get('source_url', '#')}) "
                    f"(`{s.get('status', 'unknown')}`) — Published: `{s.get('published_at_utc', 'N/A')}`, "
                    f"Retrieved: `{s.get('retrieved_at_utc', 'N/A')}`"
                )

    if resp.get("disclosure"):
        st.caption(f"Disclosure: {resp['disclosure']}")



# Tab 3: Executive Briefing & Situation Report (Jasmine + Reema)

def render_briefing_tab(
    batch: dict[str, Any] | None,
    use_offline_demo: bool,
    model_override: str,
    prompt_version: str,
) -> None:
    st.header("Executive Briefing & Situation Report")
    if not batch:
        st.info("Load a validated batch from the sidebar to generate a briefing.")
        return

    c1, c2 = st.columns([1, 2])
    max_events = c1.number_input("Max events to brief", min_value=1, max_value=25, value=5, step=1)
    area_focus = c2.text_input("Optional area focus for public draft", placeholder="Leave blank for all active events")

    if st.button("Generate Executive Briefing & Situation Report", type="primary"):
        with st.spinner("Running LLM briefing generation and deterministic situation analysis..."):
            llm = _resolve_llm(use_offline_demo, model_override)
            previous = st.session_state.current_briefing
            current = build_briefing(
                batch=batch,
                llm=llm,
                max_events=int(max_events),
                version=prompt_version,
            )
            report = build_situation_report(current=current, previous=previous, batch=batch)
            exec_md = render_executive_briefing(report)
            draft = draft_public_statement(report, area=area_focus.strip() or None)

            st.session_state.previous_briefing = previous
            st.session_state.current_briefing = current
            st.session_state.situation_report = report
            st.session_state.executive_markdown = exec_md
            st.session_state.public_draft = draft

            saved = _save_report_artifacts(report, exec_md, draft)
            st.success(f"Generated report `{report['report_id']}` and saved artifacts to `data/reports/`.")
            st.caption(f"Saved: `{saved['executive'].name}`, `{saved['report'].name}`, `{saved['draft'].name}`")

    report = st.session_state.situation_report
    if not report:
        st.caption("Click the button above (or load a saved briefing in the sidebar) to generate a report.")
        return

    counts = report.get("counts", {})
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Events", counts.get("events", 0))
    m2.metric("Priority Events", counts.get("priority", 0))
    m3.metric("Confirmed", counts.get("confirmed", 0))
    m4.metric("Preliminary", counts.get("preliminary", 0))
    m5.metric("Conflicting", counts.get("conflicting", 0))

    # Trends / diffs vs previous briefing
    change_summary = report.get("change_summary") or []
    if change_summary:
        st.subheader("Changes Since Previous Briefing")
        for line in change_summary:
            st.markdown(f"- {line}")

    # Verified figures per event
    events = (st.session_state.current_briefing or {}).get("events", [])
    if events:
        st.subheader("Verified Event Figures & Status")
        fig_rows = []
        for ev in events:
            figs = verified_figures(ev)
            fig_rows.append(
                {
                    "Event ID": ev.get("event_id", "N/A"),
                    "Status": STATUS_BADGE.get(information_status(ev), information_status(ev)),
                    "Verified Casualties": ", ".join(map(str, figs.get("casualties", []))) or "None reported",
                    "Affected Population": ", ".join(map(str, figs.get("affected_population", []))) or "None reported",
                }
            )
        st.dataframe(fig_rows, use_container_width=True, hide_index=True)

    # Full Markdown Executive Briefing
    st.subheader("Executive Briefing Document")
    st.markdown(st.session_state.executive_markdown or "")

    st.download_button(
        label="Download Executive Briefing (.md)",
        data=st.session_state.executive_markdown or "",
        file_name=f"{report['report_id']}-executive.md",
        mime="text/markdown",
    )



# Tab 4: Human-in-the-Loop (HITL) Public Release Approval Gate

def render_approval_tab() -> None:
    st.header("Human-in-the-Loop (HITL) Public Release Gate")
    st.caption(
        "No public crisis communication can be released without passing automated safety checks "
        "and receiving explicit named executive sign-off. Any edit after approval automatically "
        "resets the draft to pending_review."
    )

    draft = st.session_state.public_draft
    report = st.session_state.situation_report
    if not draft or not report:
        st.info("Generate or load an Executive Briefing first to create a public statement draft.")
        return

    # State & SHA-256 Integrity Banner
    state = draft.get("state", "pending_review")
    state_colors = {
        "pending_review": "🟡 PENDING HUMAN REVIEW",
        "approved": "🟢 APPROVED (Ready for Release)",
        "rejected": "🔴 REJECTED",
        "released": "✅ RELEASED TO PUBLIC",
    }
    st.subheader(f"Draft Status: {state_colors.get(state, state)}")
    st.caption(
        f"Draft ID: `{draft.get('draft_id')}` | Report ID: `{draft.get('report_id')}` | "
        f"Content SHA-256: `{draft.get('content_sha256', '')[:16]}...`"
    )

    # Safety Check Panel (Reema's check_release_safety)
    safety = draft.get("safety") or check_release_safety(draft.get("text", ""), report)
    if safety.get("passed"):
        st.success("Automated Release Safety Check: PASSED (no unverified casualty figures or ungrounded numbers).")
    else:
        st.error("Automated Release Safety Check: BLOCKED")
        for b in safety.get("blocking", []):
            st.markdown(f"- **Blocker:** {b}")

    for w in safety.get("warnings", []):
        st.warning(f"Warning: {w}")

    # Editable Draft Text
    edited_text = st.text_area(
        "Public Communication Draft",
        value=draft.get("text", ""),
        height=240,
        disabled=(state == "released"),
    )

    reviewer = st.text_input("Executive Reviewer / Approver Name", placeholder="e.g., Jane Doe, Director of Emergency Ops")
    review_note = st.text_input("Approval Note or Rejection Reason", placeholder="Optional for approval; required for rejection")

    col_edit, col_approve, col_reject, col_release = st.columns(4)

    # Save Edit (resets approval automatically)

    if col_edit.button("Save Edits", use_container_width=True, disabled=(state == "released")):
        if not reviewer.strip():
            st.error("Enter your name in 'Executive Reviewer / Approver Name' before saving edits.")
        else:
            APPROVAL_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            st.session_state.public_draft = edit_draft(
                draft=draft,
                new_text=edited_text,
                editor=reviewer.strip(),
                log_path=APPROVAL_LOG_PATH,
            )
            st.info("Draft updated and re-checked. Approval state reset to pending_review.")
            st.rerun()

    # Approve Draft

    can_approve = safety.get("passed", False) and state != "released" and edited_text == draft.get("text", "")
    if col_approve.button("Approve for Release", use_container_width=True, type="primary", disabled=not can_approve):
        if not reviewer.strip():
            st.error("Reviewer name is required to approve.")
        else:
            try:
                APPROVAL_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                st.session_state.public_draft = approve(
                    draft=draft,
                    reviewer=reviewer.strip(),
                    note=review_note.strip(),
                    log_path=APPROVAL_LOG_PATH,
                )
                st.success(f"Approved by {reviewer.strip()} at {datetime.now(timezone.utc).isoformat()}.")
                st.rerun()
            except Exception as exc:
                st.error(f"Approval blocked: {exc}")

    # Reject Draft

    if col_reject.button("Reject Draft", use_container_width=True, disabled=(state == "released")):
        if not reviewer.strip() or not review_note.strip():
            st.error("Both reviewer name and rejection reason are required.")
        else:
            APPROVAL_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            st.session_state.public_draft = reject(
                draft=draft,
                reviewer=reviewer.strip(),
                reason=review_note.strip(),
                log_path=APPROVAL_LOG_PATH,
            )
            st.warning("Draft rejected and logged.")
            st.rerun()

    # Release to Public (strictly gated behind approved state and matching SHA-256)
    can_release = (state == "approved") and safety.get("passed", False) and (edited_text == draft.get("text", ""))
    if col_release.button("Release Public Statement", use_container_width=True, disabled=not can_release):
        if not reviewer.strip():
            st.error("Enter the releasing executive's name.")
        else:
            try:
                APPROVAL_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                released_record = release(
                    draft=draft,
                    released_by=reviewer.strip(),
                    log_path=APPROVAL_LOG_PATH,
                )
                st.session_state.public_draft = released_record
                st.balloons()
                st.success(f"Public statement released by {reviewer.strip()} and archived to audit log.")
                st.rerun()
            except Exception as exc:
                st.error(f"Release blocked: {exc}")

    if edited_text != draft.get("text", ""):
        st.caption("Unsaved edits detected — click **Save Edits** to re-run safety verification before approving.")

    # Audit Trail

    history = draft.get("history") or []
    if history:
        with st.expander(f"Approval & Edit Audit Trail ({len(history)} events)"):
            st.json(history)


# Main Entry Point

def main() -> None:
    load_env(REPO_ROOT / ".env")
    st.set_page_config(
        page_title="Public Catastrophic Crisis Briefing Assistant",
        page_icon="🚨",
        layout="wide",
    )
    _init_session_state()

    st.title("Public Catastrophic Crisis Briefing Assistant")
    st.markdown(
        "Executive decision-support dashboard grounded strictly in verified official "
        "USGS, NOAA, and FEMA data — with mandatory human approval before public release."
    )

    use_offline_demo, model_override, prompt_version = render_sidebar()
    batch = st.session_state.active_batch

    tab_feed, tab_chat, tab_briefing, tab_approval = st.tabs(
        [
            "1. Real-Time Crisis Feed",
            "2. Executive Q&A Chatbot",
            "3. Executive Briefings & Trends",
            "4. Human Approval & Release Gate",
        ]
    )

    with tab_feed:
        render_crisis_feed_tab(batch)
    with tab_chat:
        render_chatbot_tab(batch, use_offline_demo, model_override, prompt_version)
    with tab_briefing:
        render_briefing_tab(batch, use_offline_demo, model_override, prompt_version)
    with tab_approval:
        render_approval_tab()


if __name__ == "__main__":
    main()
