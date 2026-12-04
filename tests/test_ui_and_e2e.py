"""
End-to-End Integration & Human-in-the-Loop (HITL) Safety Tests
AAI-530 Final Project (Team 6) | Component Owner: Glen Salazar
Repository: https://github.com/nik1saran/Public-Catastrophic-Crisis-Briefing-Assistant

Run from repository root:
    python -m unittest tests.test_ui_and_e2e -v

Uses a deterministic, schema-compliant mock LLM so the entire integration chain
(verified batch -> briefing/chatbot -> situation report -> HITL approval & release gate)
runs offline without requiring live API keys or triggering grounding fallbacks.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from src.crisis.briefing import answer_question, build_briefing, get_llm, offline_llm, select_input_records
from src.crisis.reporting import (
    approve,
    build_situation_report,
    check_release_safety,
    draft_public_statement,
    edit_draft,
    reject,
    release,
    render_executive_briefing,
)
from tests.test_briefing import GOOD, rec
from tests.test_reporting import quake


def _grounded_llm(system_prompt: str, user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Fake LLM whose reply follows the briefing schema and is grounded in the Bay County flood record "a"."""
    return GOOD


def _ungrounded_llm(system_prompt: str, user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Fake LLM that names a place no record mentions."""
    return {**GOOD, "summary": "Officials report flooding in Miami and Bay County, FL."}


def _batch() -> dict[str, Any]:
    """Two current events: a preliminary flood alert (record "a") and a preliminary earthquake."""
    return {"ingestion_run_id": "e2e_run", "records": [rec("a"), quake()]}


class TestEndToEndIntegrationAndHITL(unittest.TestCase):
    """Verifies Glen's integration of Nikita's, Jasmine's, and Reema's modules."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.batch = _batch()

    def test_01_select_input_records_filters_to_safe_statuses(self) -> None:
        records = select_input_records(self.batch)
        self.assertEqual({r["record_id"] for r in records}, {"a", "q"})
        for r in records:
            self.assertIn(r.get("status"), {"confirmed", "preliminary"})
            self.assertFalse(r.get("is_superseded", False))
        unsafe = {"ingestion_run_id": "x", "records": [rec("u", status="unverified"), rec("s", is_superseded=True)]}
        self.assertEqual(select_input_records(unsafe), [])

    def test_02_executive_chatbot_qa_returns_sources_and_review_flag(self) -> None:
        result = answer_question(
            batch=self.batch,
            question="What is the situation?",
            llm=_grounded_llm,
            version="v3",
        )
        self.assertEqual(result["answer_source"], "llm")
        self.assertIn("Bay County", result["answer"])
        self.assertIn("NOAA", {s["source_name"] for s in result["sources"]})
        self.assertTrue(result.get("requires_human_review"))
        self.assertTrue(result["disclosure"])
        self.assertIn("information_gaps", result)
        if select_input_records(self.batch):
            self.assertIsNone(result.get("llm_error"))
            self.assertGreaterEqual(len(result.get("cited_record_ids", [])), 1)

    def test_03_empty_batch_refuses_gracefully(self) -> None:
        empty_batch = {"ingestion_run_id": "empty_001", "active_records": []}
        result = answer_question(
            batch=empty_batch,
            question="How many casualties occurred?",
            llm=_grounded_llm,
        )
        self.assertFalse(result["answerable"])
        self.assertEqual(result["answer_source"], "none")
        self.assertTrue(result["requires_human_review"])

    def test_04_end_to_end_briefing_to_situation_report_and_markdown(self) -> None:
        briefing = build_briefing(batch=self.batch, llm=_grounded_llm, max_events=3, version="v3")
        self.assertTrue(briefing["requires_human_review"])
        self.assertEqual(len(briefing["events"]), 2)

        report = build_situation_report(current=briefing, previous=None, batch=self.batch)
        self.assertIn("report_id", report)
        self.assertEqual(report["counts"]["events"], 2)
        self.assertTrue(report["requires_human_review"])

        exec_md = render_executive_briefing(report)
        self.assertIn("Executive Crisis Briefing", exec_md)
        self.assertIn("Bay County", exec_md)
        self.assertIn("requires human review", exec_md)

    def test_05_hitl_gate_blocks_unapproved_release_and_resets_on_edit(self) -> None:
        briefing = build_briefing(batch=self.batch, llm=_grounded_llm, max_events=2, version="v3")
        report = build_situation_report(current=briefing, previous=None, batch=self.batch)
        draft = draft_public_statement(report)

        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "approval-audit.jsonl"

            # 1. Releasing before approval MUST fail
            with self.assertRaises(Exception):
                release(draft, released_by="Glen Salazar", log_path=log_path)

            # 2. Introducing an unverified casualty figure MUST fail safety check
            tampered = edit_draft(
                draft,
                new_text=draft["text"] + "\nUnverified rumor: 987654 casualties confirmed.",
                editor="Test Editor",
                log_path=log_path,
            )
            safety = check_release_safety(tampered["text"], report)
            self.assertFalse(safety["passed"], "Ungrounded casualty number should fail safety check.")
            with self.assertRaises(Exception):
                approve(tampered, reviewer="Executive Approver", log_path=log_path)

            # 3. Clean draft -> approve -> edit MUST reset state to pending_review
            clean_draft = draft_public_statement(report)
            self.assertTrue(clean_draft["safety"]["passed"], clean_draft["safety"]["blocking"])
            approved = approve(clean_draft, reviewer="Executive Approver", note="Verified", log_path=log_path)
            self.assertEqual(approved["state"], "approved")

            edited_after_approval = edit_draft(
                approved,
                new_text=approved["text"] + "\nAdditional official contact info.",
                editor="Communications Lead",
                log_path=log_path,
            )
            self.assertEqual(edited_after_approval["state"], "pending_review")
            self.assertIsNone(edited_after_approval["approved_sha256"])

            # 4. Re-approve and release
            reapproved = approve(
                edited_after_approval,
                reviewer="Executive Approver",
                note="Re-verified after edit",
                log_path=log_path,
            )
            released = release(reapproved, released_by="Executive Approver", log_path=log_path)
            self.assertEqual(released["state"], "released")
            self.assertNotIn("_report", released)
            self.assertTrue(log_path.read_text(encoding="utf-8").strip())  # every action was logged

    def test_06_reject_requires_reason_and_logs_state(self) -> None:
        briefing = build_briefing(batch=self.batch, llm=_grounded_llm, max_events=1, version="v3")
        report = build_situation_report(current=briefing, previous=None, batch=self.batch)
        draft = draft_public_statement(report)

        with self.assertRaises(ValueError):
            reject(draft, reviewer="Executive Reviewer", reason="")

        rejected = reject(draft, reviewer="Executive Reviewer", reason="Awaiting FEMA confirmation")
        self.assertEqual(rejected["state"], "rejected")
        self.assertIsNone(rejected["approved_sha256"])

    def test_07_ungrounded_model_output_falls_back_and_is_flagged(self) -> None:
        """The dashboard must never show a model answer that names a place the records do not mention."""
        result = answer_question(self.batch, "What is the situation?", _ungrounded_llm, version="v3")
        self.assertEqual(result["answer_source"], "fallback")
        self.assertNotIn("Miami", result["answer"])
        self.assertIn("model output failed grounding checks; showing source text", result["review_notes"])

    def test_08_offline_demo_backend_runs_the_whole_chain_without_a_key(self) -> None:
        """Offline Demo Mode in the dashboard: no API key, no model, but a real briefing, report and draft."""
        self.assertIs(get_llm("offline"), offline_llm)
        briefing = build_briefing(batch=self.batch, llm=offline_llm, max_events=3, version="v3")
        self.assertEqual(len(briefing["events"]), 2)
        for event in briefing["events"]:
            self.assertEqual(event["summary_source"], "llm")
            self.assertTrue(event["summary"])
        report = build_situation_report(current=briefing, previous=None, batch=self.batch)
        draft = draft_public_statement(report)
        self.assertTrue(draft["safety"]["passed"], draft["safety"]["blocking"])
        self.assertEqual(draft["state"], "pending_review")


if __name__ == "__main__":
    unittest.main()
