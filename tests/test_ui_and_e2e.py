"""
End-to-End Integration & Human-in-the-Loop (HITL) Safety Tests
AAI-530 Final Project (Team 6) | Component Owner: Glen Salazar
Repository: https://github.com/nik1saran/Public-Catastrophic-Crisis-Briefing-Assistant

Place this file at: tests/test_ui_and_e2e.py
Run from repository root:
    python -m unittest discover -s tests -p "test_ui_and_e2e.py" -v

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

from src.crisis.briefing import answer_question, build_briefing, select_input_records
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

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_BATCH_PATH = REPO_ROOT / "data" / "sample-validated-output.json"


def _extract_record_ids(user_prompt: str) -> list[str]:
    """Extracts record_id values from the <records> context block sent to the LLM."""
    ids = re.findall(r'"record_id"\s*:\s*"([^"]+)"', user_prompt)
    if not ids:
        ids = re.findall(r'record_id[=:\s]+([A-Za-z0-9_.:-]+)', user_prompt)
    # Preserve order while deduplicating
    return list(dict.fromkeys(ids))


def _mock_grounded_llm(system_prompt: str, user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Deterministic mock LLM strictly conforming to src/crisis/briefing.py SCHEMA.

    Returns list-typed fact arrays, cites real record_ids from the provided context,
    and avoids ungrounded numbers or capitalized place names so both ground_facts()
    and _summary_problem() pass cleanly without fallback errors.
    """
    cited = _extract_record_ids(user_prompt)
    return {
        "casualties": [],
        "affected_population": [],
        "locations": [],
        "emergency_actions": [],
        "summary": "Official active records were reviewed; follow official local guidance and monitor updates.",
        "answerable": bool(cited),
        "information_gaps": ["Final casualty and damage assessments remain preliminary."],
        "cited_record_ids": cited[:1],
    }


def _minimal_synthetic_batch() -> dict[str, Any]:
    """Fallback batch if data/sample-validated-output.json is unavailable."""
    return {
        "ingestion_run_id": "test_run_001",
        "active_records": [
            {
                "record_id": "rec_usgs_001",
                "event_id": "eq_test_001",
                "event_type": "earthquake",
                "status": "confirmed",
                "is_active": True,
                "is_superseded": False,
                "noaa_status": "Actual",
                "source_name": "USGS Earthquake Hazards Program",
                "source_url": "https://earthquake.usgs.gov/earthquakes/eventpage/test001",
                "published_at_utc": "2026-11-15T12:00:00Z",
                "retrieved_at_utc": "2026-11-15T12:05:00Z",
                "location_name": "Southern California",
                "casualties_reported": 0,
                "summary": "Magnitude 6.1 earthquake confirmed by USGS with no confirmed fatalities.",
                "conflict_flags": [],
            }
        ],
    }


class TestEndToEndIntegrationAndHITL(unittest.TestCase):
    """Verifies Glen's integration of Nikita's, Jasmine's, and Reema's modules."""

    @classmethod
    def setUpClass(cls) -> None:
        if SAMPLE_BATCH_PATH.exists():
            cls.batch = json.loads(SAMPLE_BATCH_PATH.read_text(encoding="utf-8"))
        else:
            cls.batch = _minimal_synthetic_batch()

    def test_01_select_input_records_filters_to_safe_statuses(self) -> None:
        records = select_input_records(self.batch)
        self.assertIsInstance(records, list)
        for rec in records:
            self.assertIn(rec.get("status"), {"confirmed", "preliminary"})
            self.assertFalse(rec.get("is_superseded", False))

    def test_02_executive_chatbot_qa_returns_sources_and_review_flag(self) -> None:
        result = answer_question(
            batch=self.batch,
            question="What are the confirmed casualties and active emergency actions?",
            llm=_mock_grounded_llm,
            template="casualties",
            version="v3",
        )
        self.assertIn("answer", result)
        self.assertTrue(result.get("requires_human_review"))
        self.assertIn("disclosure", result)
        self.assertIn("information_gaps", result)
        if select_input_records(self.batch):
            self.assertIsNone(result.get("llm_error"))
            self.assertGreaterEqual(len(result.get("cited_record_ids", [])), 1)

    def test_03_empty_batch_refuses_gracefully(self) -> None:
        empty_batch = {"ingestion_run_id": "empty_001", "active_records": []}
        result = answer_question(
            batch=empty_batch,
            question="How many casualties occurred?",
            llm=_mock_grounded_llm,
        )
        self.assertFalse(result["answerable"])
        self.assertEqual(result["answer_source"], "none")
        self.assertTrue(result["requires_human_review"])

    def test_04_end_to_end_briefing_to_situation_report_and_markdown(self) -> None:
        briefing = build_briefing(batch=self.batch, llm=_mock_grounded_llm, max_events=3, version="v3")
        self.assertTrue(briefing["requires_human_review"])
        self.assertIn("events", briefing)

        report = build_situation_report(current=briefing, previous=None, batch=self.batch)
        self.assertIn("report_id", report)
        self.assertIn("counts", report)
        self.assertTrue(report["requires_human_review"])

        exec_md = render_executive_briefing(report)
        self.assertIsInstance(exec_md, str)
        self.assertGreater(len(exec_md.strip()), 20)

    def test_05_hitl_gate_blocks_unapproved_release_and_resets_on_edit(self) -> None:
        briefing = build_briefing(batch=self.batch, llm=_mock_grounded_llm, max_events=2, version="v3")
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
            if clean_draft["safety"]["passed"]:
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

    def test_06_reject_requires_reason_and_logs_state(self) -> None:
        briefing = build_briefing(batch=self.batch, llm=_mock_grounded_llm, max_events=1, version="v3")
        report = build_situation_report(current=briefing, previous=None, batch=self.batch)
        draft = draft_public_statement(report)

        with self.assertRaises(ValueError):
            reject(draft, reviewer="Executive Reviewer", reason="")

        rejected = reject(draft, reviewer="Executive Reviewer", reason="Awaiting FEMA confirmation")
        self.assertEqual(rejected["state"], "rejected")
        self.assertIsNone(rejected["approved_sha256"])


if __name__ == "__main__":
    unittest.main()
