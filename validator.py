# -*- coding: utf-8 -*-
"""
Local schema validator and routing simulator for the n8n lead qualification workflow.
Checks node graph integrity, IF branch completeness, credential-free hygiene,
and deterministic lead normalization without network calls.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WORKFLOW_PATH = BASE_DIR / "workflow.json"
DEFAULT_PAYLOADS_PATH = BASE_DIR / "samples" / "lead-payloads.json"

SUSPECT_SECRET_RE = re.compile(
    r"(?:\bsk-[A-Za-z0-9\-_]{20,}\b|\bghp_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bAKIA[0-9A-Z]{16}\b|"
    r"\bBearer\s+[A-Za-z0-9._\-]{20,}\b)"
)


def validate_workflow_graph(wf: dict[str, Any]) -> dict[str, Any]:
    """Validate n8n v1 workflow structure, connections, IF branches, and secret hygiene."""
    if not isinstance(wf, dict):
        raise ValueError("Workflow JSON must be an object")

    nodes = wf.get("nodes")
    connections = wf.get("connections")
    if not isinstance(nodes, list) or not isinstance(connections, dict):
        raise ValueError("Workflow must contain 'nodes' list and 'connections' object")

    node_names: list[str] = []
    node_ids: set[str] = set()
    for node in nodes:
        name = str(node.get("name") or "").strip()
        nid = str(node.get("id") or "").strip()
        if not name or not nid:
            raise ValueError("Every workflow node must define non-empty 'id' and 'name'")
        if name in node_names:
            raise ValueError(f"Duplicate node name: {name}")
        if nid in node_ids:
            raise ValueError(f"Duplicate node id: {nid}")
        node_names.append(name)
        node_ids.add(nid)

    name_set = set(node_names)
    edge_count = 0
    for src, outputs in connections.items():
        if src not in name_set:
            raise ValueError(f"Unknown connection source: {src}")
        for branch in outputs.get("main", []):
            for edge in branch:
                target = str(edge.get("node") or "")
                if target not in name_set:
                    raise ValueError(f"Unknown connection target: {target}")
                edge_count += 1

    if_nodes = [n for n in nodes if n.get("type") == "n8n-nodes-base.if"]
    for if_node in if_nodes:
        if_conn = connections.get(if_node["name"], {}).get("main", [])
        if len(if_conn) < 2 or not if_conn[0] or not if_conn[1]:
            raise ValueError(f"IF node '{if_node['name']}' must connect both true and false branches")

    serialized = json.dumps(wf, ensure_ascii=False)
    if SUSPECT_SECRET_RE.search(serialized):
        raise ValueError("Workflow JSON contains a literal API token or secret")

    return {
        "valid": True,
        "node_count": len(nodes),
        "edge_count": edge_count,
        "execution_order": (wf.get("settings") or {}).get("executionOrder", "unspecified"),
    }


def normalize_lead(raw: dict[str, Any], now_utc: datetime | None = None) -> dict[str, Any]:
    """Mirror the 'Normalize and Key Lead' n8n Code node in Python for local testing."""
    phone = re.sub(r"[^\d+]", "", str(raw.get("phone") or raw.get("from") or ""))
    email = str(raw.get("email") or "").strip().lower()
    if not phone and not email:
        raise ValueError("Missing both phone and email in inbound lead payload")

    channel = "missed_call" if raw.get("event_type") == "missed_call" else "web_form"
    stamp = (now_utc or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H")
    key_contact = phone or email
    return {
        "idempotencyKey": f"{channel}:{key_contact}:{stamp}",
        "channel": channel,
        "name": str(raw.get("name") or "Prospect").strip(),
        "phone": phone,
        "email": email,
        "serviceRequested": str(raw.get("service") or "General Inquiry").strip(),
        "notes": str(raw.get("message") or raw.get("voicemail_transcript") or "").strip(),
        "timezone": str(raw.get("timezone") or "America/New_York"),
    }


def parse_qualification_payload(lead: dict[str, Any], raw_content: str) -> dict[str, Any]:
    """Mirror the 'Parse Qualification JSON' n8n Code node with safe malformed-JSON fallback."""
    try:
        parsed = json.loads(raw_content)
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object")
    except (json.JSONDecodeError, ValueError):
        parsed = {
            "qualified": False,
            "score": 0,
            "urgency": "low",
            "service_category": "unparsed",
            "sms_reply": "Thanks for reaching out. Our team will follow up shortly.",
            "ask_slot": False,
        }

    score = int(parsed.get("score") or 0)
    qualified = bool(parsed.get("qualified")) and score >= 60
    return {
        **lead,
        "qualified": qualified,
        "score": score,
        "urgency": str(parsed.get("urgency") or "medium"),
        "serviceCategory": str(parsed.get("service_category") or lead["serviceRequested"]),
        "smsReply": str(parsed.get("sms_reply") or "")[:160],
        "askSlot": bool(parsed.get("ask_slot")),
    }


def route_lead(lead: dict[str, Any], model_score: int, model_qualified: bool) -> str:
    """Simulate the 'Is Lead Qualified' n8n IF node routing decision."""
    qualified = bool(model_qualified) and int(model_score) >= 60
    return "book_and_sms" if qualified else "log_low_intent"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate n8n lead workflow JSON and sample payloads")
    parser.add_argument("--workflow", type=Path, default=DEFAULT_WORKFLOW_PATH)
    parser.add_argument("--payloads", type=Path, default=DEFAULT_PAYLOADS_PATH)
    args = parser.parse_args(argv)

    wf = json.loads(args.workflow.read_text(encoding="utf-8"))
    graph_summary = validate_workflow_graph(wf)

    payloads = json.loads(args.payloads.read_text(encoding="utf-8"))
    normalized = [normalize_lead(item) for item in payloads]

    print(
        json.dumps(
            {
                "workflow": graph_summary,
                "sample_count": len(normalized),
                "normalized_channels": [row["channel"] for row in normalized],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
