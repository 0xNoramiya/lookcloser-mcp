"""finding_followup_guidance — small reference helper."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any


def _load_corpus() -> list[dict]:
    with resources.files("lookcloser_mcp.guidance").joinpath("corpus.json").open("r") as f:
        return json.load(f)


def finding_followup_guidance(finding_type: str) -> dict[str, Any]:
    needle = (finding_type or "").strip().lower()
    if not needle:
        return {
            "matches": [],
            "note": "Empty finding_type; supply the radiology finding (e.g. 'adrenal incidentaloma').",
        }
    corpus = _load_corpus()
    matches: list[dict] = []
    for entry in corpus:
        for kw in entry.get("finding_type_keywords") or []:
            if kw.lower() in needle or needle in kw.lower():
                matches.append(entry)
                break
    if not matches:
        return {
            "matches": [],
            "note": "No specific guidance entry; defer to report-stated recommendation.",
        }
    matches = matches[:3]
    return {"matches": matches}
