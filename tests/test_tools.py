"""Smoke tests — 11 unit (mocked httpx) + 1 live integration."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from lookcloser_mcp.fhir_client import FHIRClient
from lookcloser_mcp.tools import (
    care_team,
    clinical_notes,
    diagnostic_reports,
    encounters,
    guidance,
    patient,
    service_requests,
    tasks,
)

BASE = "https://hapi.test/baseR4"


@pytest.fixture
def client():
    return FHIRClient(base_url=BASE)


def _bundle(*resources):
    return {
        "resourceType": "Bundle",
        "type": "searchset",
        "entry": [{"resource": r} for r in resources],
    }


def b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


# ------------------------------------------------------------ 1. Patient summary
async def test_patient_summary_parses_demographics_and_conditions(httpx_mock, client):
    httpx_mock.add_response(
        url=f"{BASE}/Patient/123",
        json={"resourceType": "Patient", "id": "123",
              "name": [{"use": "official", "given": ["Diane"], "family": "Suryanto"}],
              "gender": "female", "birthDate": "1968-03-14"},
    )
    httpx_mock.add_response(
        url=f"{BASE}/Condition?patient=123&clinical-status=active&_count=50",
        json=_bundle({
            "resourceType": "Condition", "id": "cond1",
            "code": {"coding": [{"system": "http://hl7.org/fhir/sid/icd-10-cm",
                                  "code": "S36.020A", "display": "Splenic contusion"}]},
            "clinicalStatus": {"coding": [{"code": "active"}]},
            "onsetDateTime": "2026-05-09",
        }),
    )
    httpx_mock.add_response(
        url=f"{BASE}/MedicationRequest?patient=123&status=active&_count=50",
        json=_bundle(),
    )
    httpx_mock.add_response(
        url=f"{BASE}/AllergyIntolerance?patient=123&_count=20",
        json=_bundle(),
    )
    out = await patient.get_patient_summary(client, "Patient/123")
    assert out["name"] == "Diane Suryanto"
    assert out["gender"] == "female"
    assert out["age_years"] is not None and out["age_years"] >= 50
    assert len(out["active_conditions"]) == 1
    assert out["active_conditions"][0]["code"] == "S36.020A"
    assert out["provenance"]["fhir_server"] == BASE


# --------------------------------------- 2. Diagnostic report decodes presentedForm
async def test_get_diagnostic_report_decodes_presentedForm(httpx_mock, client):
    body = "FINDINGS: 1.4 cm left adrenal mass."
    httpx_mock.add_response(
        url=f"{BASE}/DiagnosticReport/dr1",
        json={
            "resourceType": "DiagnosticReport", "id": "dr1", "status": "final",
            "code": {"coding": [{"system": "http://loinc.org", "code": "24558-9",
                                   "display": "CT Abdomen and Pelvis W contrast IV"}]},
            "subject": {"reference": "Patient/123"},
            "effectiveDateTime": "2026-05-09T08:30:00+08:00",
            "presentedForm": [{"contentType": "text/plain", "data": b64(body)}],
            "conclusion": "Adrenal incidentaloma.",
        },
    )
    out = await diagnostic_reports.get_diagnostic_report(client, "DiagnosticReport/dr1")
    assert out["findings_text"] == body
    assert out["code"]["loinc"] == "24558-9"
    assert out["conclusion"] == "Adrenal incidentaloma."


# ------------------------------------------ 3. Search diag reports filters category
async def test_search_diagnostic_reports_filters_by_category(httpx_mock, client):
    httpx_mock.add_response(
        url=f"{BASE}/DiagnosticReport?patient=123&_count=20&_sort=-date&category=imaging",
        json=_bundle({
            "resourceType": "DiagnosticReport", "id": "dr1",
            "code": {"coding": [{"code": "24558-9", "display": "CT Abdomen"}]},
            "category": [{"coding": [{"code": "RAD"}]}],
            "effectiveDateTime": "2026-05-09",
            "conclusion": "Adrenal incidentaloma",
        }),
    )
    out = await diagnostic_reports.search_diagnostic_reports(
        client, "123", categories=["imaging"], limit=20
    )
    assert len(out["items"]) == 1
    assert out["items"][0]["category"] == "RAD"


# --------------------------------------- 4. CareTeam falls back to encounters
async def test_get_care_team_falls_back_to_encounters(httpx_mock, client):
    # No CareTeam returned
    httpx_mock.add_response(
        url=f"{BASE}/CareTeam?patient=123&status=active&_count=5",
        json=_bundle(),
    )
    # Encounter with a Practitioner participant
    httpx_mock.add_response(
        url=f"{BASE}/Encounter?patient=123&_count=5&_sort=-date",
        json=_bundle({
            "resourceType": "Encounter", "id": "enc1",
            "participant": [{"individual": {"reference": "Practitioner/p1"}}],
        }),
    )
    httpx_mock.add_response(
        url=f"{BASE}/Practitioner/p1",
        json={"resourceType": "Practitioner", "id": "p1",
              "name": [{"given": ["Maria"], "family": "Tan"}],
              "qualification": [{"code": {"text": "Family Medicine"}}]},
        is_reusable=True,
    )
    out = await care_team.get_care_team(client, "123")
    assert out["source"] == "inferred_from_encounters"
    assert any(m["role"] == "primary_care_physician" for m in out["members"])


# --------------------------------------- 5. ServiceRequest filter by date_from
async def test_search_service_requests_filters_by_date_from(httpx_mock, client):
    httpx_mock.add_response(
        url=f"{BASE}/ServiceRequest?patient=123&_count=50&_sort=-authored&category=imaging&authored=ge2026-05-09",
        json=_bundle({
            "resourceType": "ServiceRequest", "id": "sr1",
            "intent": "order", "status": "active",
            "code": {"text": "Follow-up CT"},
            "authoredOn": "2026-05-15",
        }),
    )
    out = await service_requests.search_service_requests(
        client, "123", category="imaging", date_from="2026-05-09"
    )
    assert len(out["items"]) == 1
    assert out["items"][0]["intent"] == "order"


# --------------------------------------- 6. Clinical notes decode attachment
async def test_search_clinical_notes_decodes_attachment_text(httpx_mock, client):
    note_text = "58F follow-up after fall, bruising resolving. (No mention of adrenal.)"
    httpx_mock.add_response(
        url=f"{BASE}/DocumentReference?patient=123&_count=10&_sort=-date&date=ge2026-05-09",
        json=_bundle({
            "resourceType": "DocumentReference", "id": "doc1",
            "type": {"coding": [{"display": "Progress note"}]},
            "date": "2026-05-30",
            "content": [{"attachment": {"contentType": "text/plain", "data": b64(note_text)}}],
            "context": {"encounter": [{"reference": "Encounter/enc1"}]},
        }),
    )
    out = await clinical_notes.search_clinical_notes(client, "123", date_from="2026-05-09")
    assert len(out["items"]) == 1
    assert out["items"][0]["text"] == note_text
    assert out["items"][0]["encounter_id"] == "Encounter/enc1"


# --------------------------------------- 7. Planned encounters
async def test_search_encounters_returns_planned_encounters(httpx_mock, client):
    httpx_mock.add_response(
        url=f"{BASE}/Encounter?patient=123&_count=10&_sort=-date&status=planned&date=ge2026-05-30",
        json=_bundle({
            "resourceType": "Encounter", "id": "enc-planned", "status": "planned",
            "type": [{"text": "Orthopedics"}],
            "period": {"start": "2026-06-20T09:00:00+08:00"},
            "reasonCode": [{"text": "Orthopedic follow-up post-fall"}],
            "participant": [{"individual": {"reference": "Practitioner/ortho1"}}],
        }),
    )
    out = await encounters.search_encounters(
        client, "123", date_from="2026-05-30", status="planned"
    )
    assert len(out["items"]) == 1
    assert out["items"][0]["status"] == "planned"
    assert "Practitioner/ortho1" in out["items"][0]["participant_practitioners"]


# ------------------- 8. fhir_create_task includes structured_recommendation extension
async def test_create_task_includes_structured_recommendation_extension(httpx_mock, client):
    captured = {}

    def respond(request):
        import httpx as hx
        captured["body"] = json.loads(request.content)
        return hx.Response(
            201,
            json={
                "resourceType": "Task", "id": "task1",
                "status": "ready", "intent": "order", "priority": "routine",
                "businessStatus": {"text": "awaiting_audit"},
                "for": {"reference": "Patient/123"},
                "focus": {"reference": "DiagnosticReport/dr1"},
                "owner": {"reference": "Practitioner/pcp1"},
                "description": "Audit follow-up",
                "extension": captured["body"].get("extension", []),
                "restriction": {"period": {"end": "2026-08-09"}},
            },
        )

    httpx_mock.add_callback(respond, url=f"{BASE}/Task")
    rec = {"finding": "adrenal mass", "window_months": [3, 6]}
    out = await tasks.create_task(
        client,
        patient_id="123",
        focus_resource_id="DiagnosticReport/dr1",
        description="Audit follow-up",
        owner_practitioner_id="pcp1",
        deadline_iso="2026-08-09",
        structured_recommendation=rec,
    )
    posted = captured["body"]
    ext = posted.get("extension") or []
    assert any(
        e.get("url") == "https://lookcloser.demo/structured-recommendation"
        and json.loads(e["valueString"]) == rec
        for e in ext
    )
    assert out["structured_recommendation"] == rec


# ----------------------- 9. fhir_search_tasks decodes extension back to dict
async def test_search_tasks_decodes_extension_back_to_dict(httpx_mock, client):
    rec = {"finding": "adrenal mass", "window_months": [3, 6]}
    httpx_mock.add_response(
        url=f"{BASE}/Task?patient=123&_count=50",
        json=_bundle({
            "resourceType": "Task", "id": "task1",
            "status": "ready", "businessStatus": {"text": "awaiting_audit"},
            "for": {"reference": "Patient/123"},
            "focus": {"reference": "DiagnosticReport/dr1"},
            "owner": {"reference": "Practitioner/pcp1"},
            "restriction": {"period": {"end": "2026-08-09"}},
            "extension": [{"url": "https://lookcloser.demo/structured-recommendation",
                            "valueString": json.dumps(rec)}],
        }),
    )
    out = await tasks.search_tasks(client, "123")
    assert len(out["items"]) == 1
    assert out["items"][0]["structured_recommendation"] == rec


# --------------------------- 10. fhir_update_task_status appends note
async def test_update_task_status_appends_note(httpx_mock, client):
    httpx_mock.add_response(
        url=f"{BASE}/Task/task1",
        json={
            "resourceType": "Task", "id": "task1",
            "status": "ready", "businessStatus": {"text": "awaiting_audit"},
            "for": {"reference": "Patient/123"},
            "note": [],
        },
    )
    captured_put = {}

    def put_respond(request):
        import httpx as hx
        captured_put["body"] = json.loads(request.content)
        body = captured_put["body"]
        return hx.Response(200, json=body)

    httpx_mock.add_callback(put_respond, url=f"{BASE}/Task/task1", method="PUT")
    out = await tasks.update_task_status(
        client, "Task/task1", business_status="audit_open", note="Visit did not address finding."
    )
    assert captured_put["body"]["businessStatus"]["text"] == "audit_open"
    notes = captured_put["body"]["note"]
    assert len(notes) == 1 and notes[0]["text"].startswith("Visit did not address")
    assert out["business_status"] == "audit_open"
    assert len(out["note"]) == 1


# --------------------------- 10b. fhir_get_task decodes extension
async def test_get_task_decodes_structured_recommendation(httpx_mock, client):
    rec = {"finding": "adrenal mass", "window_months": [3, 6]}
    httpx_mock.add_response(
        url=f"{BASE}/Task/task1",
        json={
            "resourceType": "Task", "id": "task1",
            "status": "ready", "businessStatus": {"text": "awaiting_audit"},
            "for": {"reference": "Patient/123"},
            "focus": {"reference": "DiagnosticReport/dr1"},
            "owner": {"reference": "Practitioner/pcp1"},
            "restriction": {"period": {"end": "2026-08-09"}},
            "extension": [{"url": "https://lookcloser.demo/structured-recommendation",
                            "valueString": json.dumps(rec)}],
        },
    )
    out = await tasks.get_task(client, "Task/task1")
    assert out["resource_id"] == "Task/task1"
    assert out["business_status"] == "awaiting_audit"
    assert out["structured_recommendation"] == rec
    assert out["deadline"] == "2026-08-09"
    assert out["provenance"]["fhir_server"] == BASE


# --------------------------- 11. Guidance lookup
def test_guidance_lookup_returns_match_for_adrenal():
    out = guidance.finding_followup_guidance("1.4 cm left adrenal mass")
    assert out.get("matches"), out
    citations = [m["citation_id"] for m in out["matches"]]
    assert any(cid in ("aace-aaes-2009", "ese-2016") for cid in citations)


# --------------------------- 12. Live integration: full Diane audit flow
@pytest.mark.integration
async def test_full_diane_audit_flow():
    ids_path = Path("demo-data/patient_ids.json")
    if not ids_path.exists():
        pytest.skip("patient_ids.json missing — run scripts/seed_fhir.py first")
    ids = json.loads(ids_path.read_text())
    diane = ids["scenarios"]["adrenal_incidentaloma"]
    client = FHIRClient(base_url=ids["fhir_base"])

    # 1) Read the index report → full body must contain the adrenal finding
    rep = await diagnostic_reports.get_diagnostic_report(client, diane["index_report_id"])
    assert "1.4 cm left adrenal mass" in (rep["findings_text"] or ""), rep

    # 2) Care team must surface Dr. Maria Tan as PCP (CareTeam path)
    ct = await care_team.get_care_team(client, diane["patient_id"])
    members_lower = " ".join(m.get("name", "").lower() for m in ct["members"])
    assert "maria tan" in members_lower, ct
    pcp_role_present = any(m["role"] == "primary_care_physician" for m in ct["members"])
    assert pcp_role_present, ct

    # 3) Visit note search returns the trauma-recovery-only note
    notes = await clinical_notes.search_clinical_notes(
        client, diane["patient_id"], date_from="2026-05-09"
    )
    note_texts = " ".join((n.get("text") or "") for n in notes["items"])
    assert "splenic contusion" in note_texts.lower(), notes
    assert "adrenal" not in note_texts.lower(), (
        "Demo invariant: post-seed note must NOT mention adrenal"
    )

    # 4) No follow-up imaging orders since the finding date
    srs = await service_requests.search_service_requests(
        client, diane["patient_id"], date_from="2026-05-09", category="imaging"
    )
    assert srs["items"] == [], srs

    # 5) An upcoming encounter exists ≥ 2026-05-30 (the planned ortho visit)
    encs = await encounters.search_encounters(
        client, diane["patient_id"], date_from="2026-05-30"
    )
    assert any(e["status"] == "planned" for e in encs["items"]), encs
