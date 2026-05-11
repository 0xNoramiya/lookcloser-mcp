"""FHIR Task: create, search, update_status."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import reference

logger = logging.getLogger(__name__)

STRUCTURED_REC_EXTENSION = "https://lookcloser.demo/structured-recommendation"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode_structured_rec(extensions: list[dict] | None) -> dict | None:
    for ext in extensions or []:
        if ext.get("url") == STRUCTURED_REC_EXTENSION:
            v = ext.get("valueString")
            if not v:
                return None
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return {"raw": v}
    return None


def _task_to_item(task: dict) -> dict:
    period = (task.get("restriction") or {}).get("period") or {}
    business = (task.get("businessStatus") or {}).get("text") or (
        ((task.get("businessStatus") or {}).get("coding") or [{}])[0].get("code")
    )
    return {
        "resource_id": f"Task/{task.get('id')}",
        "status": task.get("status"),
        "business_status": business,
        "focus": reference(task.get("focus")),
        "owner": reference(task.get("owner")),
        "requester": reference(task.get("requester")),
        "deadline": period.get("end"),
        "structured_recommendation": _decode_structured_rec(task.get("extension")),
        "description": task.get("description"),
        "authored_on": task.get("authoredOn"),
        "for": reference(task.get("for")),
        "intent": task.get("intent"),
        "priority": task.get("priority"),
        "note": task.get("note") or [],
    }


async def create_task(
    client: FHIRClient,
    patient_id: str,
    focus_resource_id: str,
    description: str,
    owner_practitioner_id: str,
    deadline_iso: str,
    requester_practitioner_id: str | None = None,
    intent: str = "order",
    priority: str = "routine",
    business_status: str = "awaiting_audit",
    structured_recommendation: dict | None = None,
) -> dict[str, Any]:
    pat_ref = normalize_reference(patient_id, "Patient")
    owner_ref = normalize_reference(owner_practitioner_id, "Practitioner")
    requester_ref = (
        normalize_reference(requester_practitioner_id, "Practitioner")
        if requester_practitioner_id
        else None
    )
    provenance = make_provenance(client)

    resource: dict[str, Any] = {
        "resourceType": "Task",
        "status": "ready",
        "intent": intent,
        "priority": priority,
        "businessStatus": {"text": business_status},
        "for": {"reference": pat_ref},
        "focus": {"reference": focus_resource_id},
        "owner": {"reference": owner_ref},
        "description": description,
        "authoredOn": _now_iso(),
        "restriction": {"period": {"end": deadline_iso}},
    }
    if requester_ref:
        resource["requester"] = {"reference": requester_ref}
    if structured_recommendation:
        resource["extension"] = [
            {
                "url": STRUCTURED_REC_EXTENSION,
                "valueString": json.dumps(structured_recommendation),
            }
        ]

    try:
        created = await client.create(resource)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR Task create failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "provenance": provenance,
        }

    item = _task_to_item(created)
    item["provenance"] = provenance
    return item


async def get_task(client: FHIRClient, task_id: str) -> dict[str, Any]:
    _, tid = split_reference(normalize_reference(task_id, "Task"))
    provenance = make_provenance(client)
    try:
        task = await client.read("Task", tid)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR Task read failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "task_id": f"Task/{tid}",
            "provenance": provenance,
        }
    item = _task_to_item(task)
    item["provenance"] = provenance
    return item


async def search_tasks(
    client: FHIRClient,
    patient_id: str,
    status: str | None = None,
    business_status: str | None = None,
    deadline_before: str | None = None,
    focus: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    _, pid = split_reference(normalize_reference(patient_id, "Patient"))
    provenance = make_provenance(client)
    params: dict[str, Any] = {"patient": pid, "_count": limit}
    if status:
        params["status"] = status
    if business_status:
        params["business-status"] = business_status
    if focus:
        params["focus"] = focus
    try:
        tasks = await client.search("Task", params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": f"Patient/{pid}",
            "provenance": provenance,
        }

    items = [_task_to_item(t) for t in tasks]

    if deadline_before:
        cutoff = deadline_before
        items = [
            i for i in items if (i.get("deadline") or "") and i["deadline"] <= cutoff
        ]

    return {
        "patient_id": f"Patient/{pid}",
        "items": items,
        "provenance": provenance,
    }


async def update_task_status(
    client: FHIRClient,
    task_id: str,
    business_status: str,
    note: str | None = None,
) -> dict[str, Any]:
    _, tid = split_reference(normalize_reference(task_id, "Task"))
    provenance = make_provenance(client)
    # Read-modify-write — most reliable across HAPI versions.
    try:
        task = await client.read("Task", tid)
        task["businessStatus"] = {"text": business_status}
        if note:
            notes = task.get("note") or []
            notes.append({"text": note, "time": _now_iso()})
            task["note"] = notes
        updated = await client.update(task)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR Task update failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "task_id": f"Task/{tid}",
            "provenance": provenance,
        }
    item = _task_to_item(updated)
    item["provenance"] = provenance
    return item
