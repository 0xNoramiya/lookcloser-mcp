"""fhir_get_patient_summary."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import calc_age, codeable_concept_text, humanize_name

logger = logging.getLogger(__name__)


def _condition_to_item(c: dict) -> dict:
    code, display, system = codeable_concept_text(c.get("code"))
    clinical = (c.get("clinicalStatus") or {}).get("coding", [{}])
    clinical_status = (clinical[0] or {}).get("code") if clinical else None
    return {
        "code": code,
        "display": display,
        "system": system,
        "clinical_status": clinical_status,
        "onset_date": c.get("onsetDateTime"),
        "recorded_date": c.get("recordedDate"),
        "resource_id": f"Condition/{c.get('id')}",
    }


def _med_to_item(m: dict) -> dict:
    med = m.get("medicationCodeableConcept") or {}
    code, display, _ = codeable_concept_text(med)
    if not display and m.get("medicationReference"):
        display = (m.get("medicationReference") or {}).get("display")
    dosage = (m.get("dosageInstruction") or [{}])[0]
    dose_qty = (dosage.get("doseAndRate") or [{}])[0].get("doseQuantity") or {}
    dose = (
        f"{dose_qty.get('value')} {dose_qty.get('unit', '')}".strip()
        if dose_qty
        else dosage.get("text")
    )
    timing_text = (dosage.get("timing") or {}).get("code", {}).get("text")
    frequency = timing_text or dosage.get("text")
    return {
        "name": display,
        "code": code,
        "dose": dose,
        "frequency": frequency,
        "status": m.get("status"),
        "authored_on": m.get("authoredOn"),
        "resource_id": f"MedicationRequest/{m.get('id')}",
    }


def _allergy_to_item(a: dict) -> dict:
    _, substance, _ = codeable_concept_text(a.get("code"))
    rxn_list = a.get("reaction") or []
    reaction = None
    severity = None
    if rxn_list:
        first = rxn_list[0]
        manifests = first.get("manifestation") or []
        if manifests:
            _, reaction, _ = codeable_concept_text(manifests[0])
        severity = first.get("severity")
    return {
        "substance": substance,
        "reaction": reaction,
        "severity": severity,
        "resource_id": f"AllergyIntolerance/{a.get('id')}",
    }


async def get_patient_summary(client: FHIRClient, patient_id: str) -> dict[str, Any]:
    pid_ref = normalize_reference(patient_id, "Patient")
    _, pid = split_reference(pid_ref)
    provenance = make_provenance(client)

    try:
        patient_task = client.read("Patient", pid)
        cond_task = client.search(
            "Condition",
            {"patient": pid, "clinical-status": "active", "_count": 50},
        )
        med_task = client.search(
            "MedicationRequest",
            {"patient": pid, "status": "active", "_count": 50},
        )
        allergy_task = client.search(
            "AllergyIntolerance", {"patient": pid, "_count": 20}
        )
        patient, conditions, meds, allergies = await asyncio.gather(
            patient_task, cond_task, med_task, allergy_task, return_exceptions=False
        )
    except Exception as exc:  # pragma: no cover - network failure path
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": pid_ref,
            "provenance": provenance,
        }

    return {
        "patient_id": f"Patient/{patient.get('id')}",
        "name": humanize_name(patient.get("name")),
        "birth_date": patient.get("birthDate"),
        "age_years": calc_age(patient.get("birthDate")),
        "gender": patient.get("gender"),
        "active_conditions": [_condition_to_item(c) for c in conditions],
        "active_medications": [_med_to_item(m) for m in meds],
        "allergies": [_allergy_to_item(a) for a in allergies],
        "provenance": provenance,
    }
