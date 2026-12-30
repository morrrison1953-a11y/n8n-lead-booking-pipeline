# -*- coding: utf-8 -*-
"""Automated test suite for the n8n missed-call and web-form lead booking pipeline."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import validator  # noqa: E402


class TestLeadBookingPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.wf = json.loads((ROOT_DIR / "workflow.json").read_text(encoding="utf-8"))
        self.payloads = json.loads(
            (ROOT_DIR / "samples" / "lead-payloads.json").read_text(encoding="utf-8")
        )

    def test_workflow_graph_and_branches_valid(self) -> None:
        summary = validator.validate_workflow_graph(self.wf)
        self.assertTrue(summary["valid"])
        self.assertEqual(summary["node_count"], 10)
        self.assertEqual(summary["edge_count"], 10)
        self.assertEqual(summary["execution_order"], "v1")

    def test_sample_payloads_normalize_and_route(self) -> None:
        self.assertEqual(len(self.payloads), 3)
        fixed_now = datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc)

        hvac = validator.normalize_lead(self.payloads[0], now_utc=fixed_now)
        self.assertEqual(hvac["channel"], "missed_call")
        self.assertEqual(hvac["phone"], "+15125550148")
        self.assertEqual(hvac["idempotencyKey"], "missed_call:+15125550148:2026-12-29T14")
        self.assertEqual(validator.route_lead(hvac, 92, True), "book_and_sms")

        uk_form = validator.normalize_lead(self.payloads[1], now_utc=fixed_now)
        self.assertEqual(uk_form["channel"], "web_form")
        self.assertEqual(uk_form["phone"], "+447700900123")
        self.assertEqual(validator.route_lead(uk_form, 78, True), "book_and_sms")

        spam = validator.normalize_lead(self.payloads[2], now_utc=fixed_now)
        self.assertEqual(validator.route_lead(spam, 15, False), "log_low_intent")

    def test_malformed_ai_json_falls_back_safely(self) -> None:
        lead = validator.normalize_lead(self.payloads[0])
        res = validator.parse_qualification_payload(lead, "not-valid-json{{{")
        self.assertFalse(res["qualified"])
        self.assertEqual(res["score"], 0)
        self.assertEqual(res["serviceCategory"], "unparsed")

    def test_missing_contact_raises(self) -> None:
        with self.assertRaises(ValueError):
            validator.normalize_lead({"name": "No Contact", "message": "Hi"})

    def test_cli_smoke(self) -> None:
        rc = validator.main([])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
