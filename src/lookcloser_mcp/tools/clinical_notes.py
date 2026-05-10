"""fhir_search_clinical_notes — DocumentReference."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import b64_decode_text, codeable_concept_text, reference

logger = logging.getLogger(__name__)

MAX_NOTE_CHARS = 8000


async def _attachment_text(att: dict, timeout: float) -> str | None:
    data = att.get("data")
    if data:
        try:
            return b64_decode_text(data)
        except Exception as exc:  # noqa: BLE001
            logger.warning("attachment.data b64 decode failed: %s", exc)
    url = att.get("url")
    if url:
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.get(url)
                r.raise_for_status()
                return r.text
        except Exception as exc:  # noqa: BLE001
            logger.warning("attachment.url fetch failed for %s: %s", url, exc)
    return None


def _author_text(doc: dict) -> str | None:
    authors = doc.get("author") or []
    if authors:
        return reference(authors[0])
    return None


async def search_clinical_notes(
    client: FHIRClient,
    patient_id: str,
    encounter_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    _, pid = split_reference(normalize_reference(patient_id, "Patient"))
    provenance = make_provenance(client)
    params: dict[str, Any] = {"patient": pid, "_count": limit, "_sort": "-date"}
    if encounter_id:
        params["encounter"] = encounter_id
    date_clauses: list[str] = []
    if date_from:
        date_clauses.append(f"ge{date_from}")
    if date_to:
        date_clauses.append(f"le{date_to}")
    if date_clauses:
        params["date"] = date_clauses

    try:
        docs = await client.search("DocumentReference", params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": f"Patient/{pid}",
            "provenance": provenance,
        }

    items: list[dict[str, Any]] = []
    for d in docs:
        _, type_display, _ = codeable_concept_text(d.get("type"))
        content = d.get("content") or []
        text: str | None = None
        if content:
            att = content[0].get("attachment") or {}
            text = await _attachment_text(att, timeout=client.timeout)
        if text is None:
            text = d.get("description")
        if text and len(text) > MAX_NOTE_CHARS:
            text = text[:MAX_NOTE_CHARS] + "\n…(truncated)"
        ctx = d.get("context") or {}
        encounters = ctx.get("encounter") or []
        items.append(
            {
                "type": type_display,
                "encounter_id": reference(encounters[0]) if encounters else None,
                "authored_on": d.get("date"),
                "author": _author_text(d),
                "text": text,
                "resource_id": f"DocumentReference/{d.get('id')}",
            }
        )
    return {
        "patient_id": f"Patient/{pid}",
        "items": items,
        "provenance": provenance,
    }
