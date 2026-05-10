"""fhir_search_encounters."""

from __future__ import annotations

import logging
from typing import Any

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import codeable_concept_text, reference

logger = logging.getLogger(__name__)


def _type_text(enc: dict) -> str | None:
    types = enc.get("type") or []
    if types:
        _, display, _ = codeable_concept_text(types[0])
        return display
    cls = enc.get("class") or {}
    return cls.get("display") or cls.get("code")


def _reason_text(enc: dict) -> str | None:
    rcs = enc.get("reasonCode") or []
    if rcs:
        _, display, _ = codeable_concept_text(rcs[0])
        return display
    refs = enc.get("reasonReference") or []
    if refs:
        return reference(refs[0])
    return None


async def search_encounters(
    client: FHIRClient,
    patient_id: str,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    _, pid = split_reference(normalize_reference(patient_id, "Patient"))
    provenance = make_provenance(client)
    params: dict[str, Any] = {"patient": pid, "_count": limit, "_sort": "-date"}
    if status:
        params["status"] = status
    date_clauses: list[str] = []
    if date_from:
        date_clauses.append(f"ge{date_from}")
    if date_to:
        date_clauses.append(f"le{date_to}")
    if date_clauses:
        params["date"] = date_clauses

    try:
        encs = await client.search("Encounter", params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": f"Patient/{pid}",
            "provenance": provenance,
        }

    items: list[dict[str, Any]] = []
    for enc in encs:
        period = enc.get("period") or {}
        practitioners = []
        for p in enc.get("participant") or []:
            ref_str = reference(p.get("individual"))
            if ref_str and ref_str.startswith("Practitioner/"):
                practitioners.append(ref_str)
        items.append(
            {
                "type": _type_text(enc),
                "reason": _reason_text(enc),
                "period_start": period.get("start"),
                "period_end": period.get("end"),
                "status": enc.get("status"),
                "participant_practitioners": practitioners,
                "resource_id": f"Encounter/{enc.get('id')}",
            }
        )
    return {
        "patient_id": f"Patient/{pid}",
        "items": items,
        "provenance": provenance,
    }
