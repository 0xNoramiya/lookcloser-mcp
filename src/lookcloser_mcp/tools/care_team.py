"""fhir_get_care_team with fallback to recent encounters."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import codeable_concept_text, humanize_name, reference

logger = logging.getLogger(__name__)

PCP_ROLE_CODES = {"LA27976-2", "PCP", "primary"}
PCP_KEYWORDS = ("primary", "family", "general practice", "internal medicine")


def _classify_role(role_label: str | None, specialty: str | None) -> str:
    haystack = " ".join(filter(None, [role_label, specialty])).lower()
    if any(kw in haystack for kw in PCP_KEYWORDS):
        return "primary_care_physician"
    return "specialist"


async def _resolve_practitioner(
    client: FHIRClient, ref_str: str
) -> dict[str, Any] | None:
    if not ref_str:
        return None
    rt, rid = split_reference(ref_str)
    if rt != "Practitioner":
        return None
    try:
        return await client.read("Practitioner", rid)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Practitioner read failed for %s: %s", ref_str, exc)
        return None


def _practitioner_specialty(p: dict) -> str | None:
    quals = p.get("qualification") or []
    for q in quals:
        _, display, _ = codeable_concept_text(q.get("code"))
        if display:
            return display
    return None


async def _care_team_path(
    client: FHIRClient, pid: str
) -> tuple[list[dict], str] | None:
    teams = await client.search(
        "CareTeam", {"patient": pid, "status": "active", "_count": 5}
    )
    if not teams:
        return None
    members_out: list[dict] = []
    for team in teams:
        for participant in team.get("participant") or []:
            ref_str = reference(participant.get("member"))
            role_cc = (participant.get("role") or [{}])[0]
            _, role_label, _ = codeable_concept_text(role_cc)
            role_code = ((role_cc.get("coding") or [{}])[0] or {}).get("code")

            pract = await _resolve_practitioner(client, ref_str or "")
            if not pract:
                # Some CareTeam.member references skip to RelatedPerson/Organization.
                continue
            specialty = _practitioner_specialty(pract)
            role = (
                "primary_care_physician"
                if (role_code in PCP_ROLE_CODES)
                else _classify_role(role_label, specialty)
            )
            members_out.append(
                {
                    "role": role,
                    "practitioner_id": f"Practitioner/{pract.get('id')}",
                    "name": humanize_name(pract.get("name")),
                    "specialty": specialty or role_label,
                    "active_period": participant.get("period")
                    or {"start": None, "end": None},
                }
            )
    if not members_out:
        return None
    return (members_out, "care_team_resource")


async def _encounter_fallback(
    client: FHIRClient, pid: str
) -> tuple[list[dict], str, dict | None]:
    encs = await client.search(
        "Encounter", {"patient": pid, "_count": 5, "_sort": "-date"}
    )
    pract_refs: list[str] = []
    seen: set[str] = set()
    for enc in encs:
        for part in enc.get("participant") or []:
            ref_str = reference(part.get("individual"))
            if ref_str and ref_str not in seen and ref_str.startswith("Practitioner/"):
                seen.add(ref_str)
                pract_refs.append(ref_str)
    pracs = await asyncio.gather(
        *[_resolve_practitioner(client, r) for r in pract_refs]
    )
    members: list[dict] = []
    for ref_str, p in zip(pract_refs, pracs):
        if not p:
            continue
        specialty = _practitioner_specialty(p)
        members.append(
            {
                "role": _classify_role(None, specialty),
                "practitioner_id": f"Practitioner/{p.get('id')}",
                "name": humanize_name(p.get("name")),
                "specialty": specialty,
                "active_period": {"start": None, "end": None},
            }
        )
    return (members, "inferred_from_encounters", encs[0] if encs else None)


async def get_care_team(client: FHIRClient, patient_id: str) -> dict[str, Any]:
    _, pid = split_reference(normalize_reference(patient_id, "Patient"))
    provenance = make_provenance(client)
    try:
        ct = await _care_team_path(client, pid)
        if ct is not None:
            members, source = ct
            most_recent_enc: dict | None = None
        else:
            members, source, most_recent_enc = await _encounter_fallback(client, pid)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": f"Patient/{pid}",
            "provenance": provenance,
        }

    ordering_provider: dict | None = None
    if most_recent_enc:
        for part in most_recent_enc.get("participant") or []:
            ref_str = reference(part.get("individual"))
            if ref_str and ref_str.startswith("Practitioner/"):
                pract = await _resolve_practitioner(client, ref_str)
                if pract:
                    ordering_provider = {
                        "practitioner_id": ref_str,
                        "name": humanize_name(pract.get("name")),
                        "context": "ordered the most recent DiagnosticReport",
                    }
                    break

    # Always also try the most recent DiagnosticReport's performer as ordering hint.
    if ordering_provider is None:
        try:
            recent_dr = await client.search(
                "DiagnosticReport", {"patient": pid, "_count": 1, "_sort": "-date"}
            )
        except Exception:
            recent_dr = []
        if recent_dr:
            perf_list = recent_dr[0].get("performer") or []
            if perf_list:
                perf_ref = reference(perf_list[0])
                if perf_ref and perf_ref.startswith("Practitioner/"):
                    p = await _resolve_practitioner(client, perf_ref)
                    if p:
                        ordering_provider = {
                            "practitioner_id": perf_ref,
                            "name": humanize_name(p.get("name")),
                            "context": "performer of most recent DiagnosticReport",
                        }

    return {
        "patient_id": f"Patient/{pid}",
        "members": members,
        "ordering_provider_recent": ordering_provider,
        "source": source,
        "provenance": provenance,
    }
