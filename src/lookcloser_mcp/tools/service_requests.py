"""fhir_search_service_requests."""

from __future__ import annotations

import logging
from typing import Any

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import codeable_concept_text, reference

logger = logging.getLogger(__name__)


def _category_text(sr: dict) -> str | None:
    cats = sr.get("category") or []
    for cat in cats:
        _, display, _ = codeable_concept_text(cat)
        if display:
            return display
    return None


def _reason_text(sr: dict) -> str | None:
    rcs = sr.get("reasonCode") or []
    if rcs:
        _, display, _ = codeable_concept_text(rcs[0])
        return display
    refs = sr.get("reasonReference") or []
    if refs:
        return reference(refs[0])
    return None


async def search_service_requests(
    client: FHIRClient,
    patient_id: str,
    code: str | None = None,
    intent: str | None = None,
    status: str | None = None,
    category: str | None = None,
    date_from: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    _, pid = split_reference(normalize_reference(patient_id, "Patient"))
    provenance = make_provenance(client)
    params: dict[str, Any] = {"patient": pid, "_count": limit, "_sort": "-authored"}
    if code:
        params["code"] = code
    if intent:
        params["intent"] = intent
    if status:
        params["status"] = status
    if category:
        params["category"] = category
    if date_from:
        params["authored"] = f"ge{date_from}"
    try:
        results = await client.search("ServiceRequest", params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": f"Patient/{pid}",
            "provenance": provenance,
        }

    items: list[dict[str, Any]] = []
    for sr in results:
        code_block = sr.get("code") or {}
        code_val, display_val, _ = codeable_concept_text(code_block)
        performers = sr.get("performer") or []
        items.append(
            {
                "code": code_val,
                "display": display_val,
                "intent": sr.get("intent"),
                "status": sr.get("status"),
                "category": _category_text(sr),
                "authored_on": sr.get("authoredOn"),
                "requester": reference(sr.get("requester")),
                "performer": reference(performers[0]) if performers else None,
                "reason_code": _reason_text(sr),
                "resource_id": f"ServiceRequest/{sr.get('id')}",
            }
        )
    return {
        "patient_id": f"Patient/{pid}",
        "items": items,
        "provenance": provenance,
    }
