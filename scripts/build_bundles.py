"""Regenerate the 3 demo FHIR transaction Bundles.

Run:  python scripts/build_bundles.py

Uses scripts/_uuids.label_uuid for fullUrls so strict FHIR validators accept the
output (HAPI is lax, but Firely / Microsoft FHIR / IBM FHIR enforce RFC 4122).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from _uuids import label_uuid

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "demo-data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


# ----------------------------------------------------- report bodies (full text)
ADRENAL_BODY = """CT ABDOMEN AND PELVIS WITH CONTRAST

CLINICAL HISTORY: 58-year-old female, status post fall, evaluate for intra-abdominal injury.

TECHNIQUE: Multidetector CT of the abdomen and pelvis with IV contrast.

FINDINGS:
LIVER: No focal lesion, normal contour.
SPLEEN: A 2.3 cm hypodense lesion is identified in the splenic parenchyma consistent with grade II contusion. No active extravasation. No subcapsular hematoma.
PANCREAS: Normal.
KIDNEYS: Normal bilateral enhancement, no hydronephrosis.
ADRENAL GLANDS: Incidental note is made of a 1.4 cm left adrenal mass with mildly heterogeneous enhancement. The right adrenal gland is normal.
BOWEL: No pneumoperitoneum, no bowel wall thickening.
PELVIS: No fluid collection. Bladder unremarkable.
OSSEOUS STRUCTURES: No acute fracture.

IMPRESSION:
1. Grade II splenic contusion. No active extravasation.
2. Incidental 1.4 cm left adrenal mass with mildly heterogeneous enhancement. Recommend dedicated adrenal protocol CT and endocrine follow-up within 3 to 6 months.
"""
ADRENAL_IMPRESSION = (
    "1. Grade II splenic contusion. No active extravasation.\n"
    "2. Incidental 1.4 cm left adrenal mass with mildly heterogeneous enhancement. "
    "Recommend dedicated adrenal protocol CT and endocrine follow-up within 3 to 6 months."
)

NODULE_ORIG_BODY = """CT CHEST WITH CONTRAST

CLINICAL HISTORY: 61-year-old male, persistent cough, smoking history, evaluate.

TECHNIQUE: Multidetector CT of the chest with IV contrast.

FINDINGS:
LUNGS: A 6 mm solid pulmonary nodule is identified in the right upper lobe. No additional nodules. No mediastinal lymphadenopathy. No pleural effusion.
HEART AND GREAT VESSELS: Unremarkable.
BONES: No osseous lesions.

IMPRESSION:
1. 6 mm solid right upper lobe pulmonary nodule. Per Fleischner Society 2017 guidelines for low-to-intermediate risk patients, recommend follow-up CT chest in 3 months.
"""
NODULE_ORIG_IMPRESSION = (
    "1. 6 mm solid right upper lobe pulmonary nodule. Per Fleischner Society 2017 "
    "guidelines for low-to-intermediate risk patients, recommend follow-up CT chest in 3 months."
)

NODULE_FOLLOWUP_BODY = """CT CHEST WITH CONTRAST (3-MONTH FOLLOW-UP)

CLINICAL HISTORY: Follow-up for previously identified 6 mm right upper lobe pulmonary nodule.

TECHNIQUE: Multidetector CT of the chest with IV contrast.

FINDINGS:
LUNGS: The previously identified 6 mm right upper lobe pulmonary nodule is unchanged in size and morphology. No new nodules. No mediastinal lymphadenopathy.
HEART AND GREAT VESSELS: Unremarkable.

IMPRESSION:
1. 6 mm right upper lobe pulmonary nodule, stable since prior. No other findings. Recommend continued surveillance per Fleischner Society guidelines.
"""
NODULE_FOLLOWUP_IMPRESSION = (
    "1. 6 mm right upper lobe pulmonary nodule, stable since prior. No other findings. "
    "Recommend continued surveillance per Fleischner Society guidelines."
)

POST_VISIT_NOTE = (
    "58F seen for follow-up after fall 3 weeks ago. Splenic contusion managed "
    "conservatively, doing well. Bruising resolving. Pain controlled with "
    "acetaminophen. Will continue current activity restrictions, return in 4 weeks.\n"
)


def entry(full_url: str, resource: dict, method: str = "POST", url: str | None = None) -> dict:
    return {
        "fullUrl": full_url,
        "resource": resource,
        "request": {"method": method, "url": url or resource["resourceType"]},
    }


# ============================================================== Bundle 1: Diane
DIANE = label_uuid("diane-patient")
PCP = label_uuid("dr-tan")
RAD = label_uuid("dr-wijaya")
ED_DOC = label_uuid("dr-trauma-team")
CARETEAM = label_uuid("diane-careteam")
ED_ENC = label_uuid("diane-ed-enc")
COND = label_uuid("diane-splenic-contusion")
IMG_STUDY = label_uuid("diane-ct-study")
DR_INDEX = label_uuid("diane-dr-index")

bundle1 = {
    "resourceType": "Bundle",
    "type": "transaction",
    "entry": [
        entry(DIANE, {
            "resourceType": "Patient",
            "identifier": [{
                "system": "https://lookcloser.demo/patient-id",
                "value": "LOOKCLOSER-DEMO-001",
            }],
            "name": [{"use": "official", "given": ["Diane"], "family": "Suryanto"}],
            "gender": "female",
            "birthDate": "1968-03-14",
            "address": [{"city": "Banjarmasin", "country": "ID", "use": "home"}],
        }),
        entry(PCP, {
            "resourceType": "Practitioner",
            "name": [{"use": "official", "prefix": ["Dr."], "given": ["Maria"], "family": "Tan"}],
            "qualification": [{
                "code": {
                    "coding": [{"system": "http://nucc.org/provider-taxonomy",
                                "code": "207Q00000X", "display": "Family Medicine"}],
                    "text": "Family Medicine",
                },
            }],
        }),
        entry(RAD, {
            "resourceType": "Practitioner",
            "name": [{"use": "official", "prefix": ["Dr."], "given": ["Anita"], "family": "Wijaya"}],
            "qualification": [{
                "code": {
                    "coding": [{"system": "http://nucc.org/provider-taxonomy",
                                "code": "2085R0202X", "display": "Diagnostic Radiology"}],
                    "text": "Radiology",
                },
            }],
        }),
        entry(ED_DOC, {
            "resourceType": "Practitioner",
            "name": [{"use": "official", "prefix": ["Dr."], "given": ["Trauma"], "family": "Team"}],
            "qualification": [{
                "code": {
                    "coding": [{"system": "http://nucc.org/provider-taxonomy",
                                "code": "207P00000X", "display": "Emergency Medicine"}],
                    "text": "Emergency Medicine",
                },
            }],
        }),
        entry(CARETEAM, {
            "resourceType": "CareTeam",
            "status": "active",
            "subject": {"reference": DIANE},
            "participant": [{
                "role": [{
                    "coding": [{"system": "http://loinc.org", "code": "LA27976-2",
                                "display": "Patient's primary care provider"}],
                    "text": "Primary care provider",
                }],
                "member": {"reference": PCP, "display": "Dr. Maria Tan"},
            }],
        }),
        entry(ED_ENC, {
            "resourceType": "Encounter",
            "status": "finished",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                      "code": "EMER", "display": "emergency"},
            "subject": {"reference": DIANE},
            "participant": [{"individual": {"reference": ED_DOC, "display": "Dr. Trauma Team"}}],
            "period": {"start": "2026-05-09T07:45:00+08:00", "end": "2026-05-09T11:00:00+08:00"},
            "reasonCode": [{"text": "Fall with abdominal pain"}],
        }),
        entry(COND, {
            "resourceType": "Condition",
            "clinicalStatus": {"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                "code": "active",
            }]},
            "code": {
                "coding": [{"system": "http://hl7.org/fhir/sid/icd-10-cm",
                            "code": "S36.020A",
                            "display": "Contusion of spleen, initial encounter"}],
                "text": "Splenic contusion (grade II)",
            },
            "subject": {"reference": DIANE},
            "encounter": {"reference": ED_ENC},
            "onsetDateTime": "2026-05-09",
            "recordedDate": "2026-05-09",
        }),
        entry(IMG_STUDY, {
            "resourceType": "ImagingStudy",
            "status": "available",
            "subject": {"reference": DIANE},
            "encounter": {"reference": ED_ENC},
            "started": "2026-05-09T08:15:00+08:00",
            "modality": [{"system": "http://dicom.nema.org/resources/ontology/DCM", "code": "CT"}],
            "description": "CT abdomen and pelvis with IV contrast",
        }),
        entry(DR_INDEX, {
            "resourceType": "DiagnosticReport",
            "status": "final",
            "category": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                "code": "RAD", "display": "Radiology",
            }]}],
            "code": {
                "coding": [{"system": "http://loinc.org", "code": "24558-9",
                            "display": "CT Abdomen and Pelvis W contrast IV"}],
                "text": "CT Abdomen and Pelvis with contrast",
            },
            "subject": {"reference": DIANE},
            "encounter": {"reference": ED_ENC},
            "effectiveDateTime": "2026-05-09T08:30:00+08:00",
            "issued": "2026-05-09T09:00:00+08:00",
            "performer": [{"reference": RAD, "display": "Dr. Anita Wijaya"}],
            "imagingStudy": [{"reference": IMG_STUDY}],
            "presentedForm": [{
                "contentType": "text/plain",
                "data": b64(ADRENAL_BODY),
                "title": "Full radiology report",
            }],
            "conclusion": ADRENAL_IMPRESSION,
        }),
    ],
}

(OUT_DIR / "patient_adrenal_incidentaloma.json").write_text(json.dumps(bundle1, indent=2))


# =========================================================== Bundle 2: Hari (closed loop)
HARI = label_uuid("hari-patient")
HARI_PCP = label_uuid("dr-hartono")
HARI_CT = label_uuid("hari-careteam")
DR_ORIG = label_uuid("hari-dr-orig")
SR_FOLLOWUP = label_uuid("hari-sr-followup")
DR_FOLLOWUP = label_uuid("hari-dr-followup")

bundle2 = {
    "resourceType": "Bundle",
    "type": "transaction",
    "entry": [
        entry(HARI, {
            "resourceType": "Patient",
            "identifier": [{"system": "https://lookcloser.demo/patient-id",
                             "value": "LOOKCLOSER-DEMO-002"}],
            "name": [{"use": "official", "given": ["Hari"], "family": "Wibowo"}],
            "gender": "male",
            "birthDate": "1964-06-22",
            "address": [{"city": "Banjarmasin", "country": "ID", "use": "home"}],
        }),
        entry(HARI_PCP, {
            "resourceType": "Practitioner",
            "name": [{"use": "official", "prefix": ["Dr."], "given": ["Budi"], "family": "Hartono"}],
            "qualification": [{
                "code": {
                    "coding": [{"system": "http://nucc.org/provider-taxonomy",
                                "code": "207Q00000X", "display": "Family Medicine"}],
                    "text": "Family Medicine",
                },
            }],
        }),
        entry(HARI_CT, {
            "resourceType": "CareTeam",
            "status": "active",
            "subject": {"reference": HARI},
            "participant": [{
                "role": [{
                    "coding": [{"system": "http://loinc.org", "code": "LA27976-2",
                                "display": "Patient's primary care provider"}],
                    "text": "Primary care provider",
                }],
                "member": {"reference": HARI_PCP, "display": "Dr. Budi Hartono"},
            }],
        }),
        entry(DR_ORIG, {
            "resourceType": "DiagnosticReport",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                                       "code": "RAD", "display": "Radiology"}]}],
            "code": {
                "coding": [{"system": "http://loinc.org", "code": "30625-1",
                            "display": "CT Chest W contrast IV"}],
                "text": "CT Chest with contrast",
            },
            "subject": {"reference": HARI},
            "effectiveDateTime": "2026-02-01T10:30:00+08:00",
            "issued": "2026-02-01T11:00:00+08:00",
            "presentedForm": [{
                "contentType": "text/plain",
                "data": b64(NODULE_ORIG_BODY),
                "title": "Full radiology report",
            }],
            "conclusion": NODULE_ORIG_IMPRESSION,
        }),
        entry(SR_FOLLOWUP, {
            "resourceType": "ServiceRequest",
            "status": "completed",
            "intent": "order",
            "category": [{
                "coding": [{"system": "http://snomed.info/sct", "code": "363679005",
                             "display": "Imaging"}],
                "text": "Imaging",
            }],
            "code": {
                "coding": [{"system": "http://loinc.org", "code": "30625-1",
                            "display": "CT Chest W contrast IV"}],
                "text": "Follow-up CT chest",
            },
            "subject": {"reference": HARI},
            "authoredOn": "2026-02-05T09:00:00+08:00",
            "requester": {"reference": HARI_PCP, "display": "Dr. Budi Hartono"},
            "reasonCode": [{
                "text": "Follow-up of 6 mm right upper lobe pulmonary nodule per Fleischner",
            }],
        }),
        entry(DR_FOLLOWUP, {
            "resourceType": "DiagnosticReport",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                                       "code": "RAD", "display": "Radiology"}]}],
            "code": {
                "coding": [{"system": "http://loinc.org", "code": "30625-1",
                            "display": "CT Chest W contrast IV"}],
                "text": "CT Chest with contrast (3-month follow-up)",
            },
            "subject": {"reference": HARI},
            "basedOn": [{"reference": SR_FOLLOWUP}],
            "effectiveDateTime": "2026-05-01T10:30:00+08:00",
            "issued": "2026-05-01T11:00:00+08:00",
            "presentedForm": [{
                "contentType": "text/plain",
                "data": b64(NODULE_FOLLOWUP_BODY),
                "title": "Full radiology report",
            }],
            "conclusion": NODULE_FOLLOWUP_IMPRESSION,
        }),
    ],
}

(OUT_DIR / "patient_pulmonary_nodule.json").write_text(json.dumps(bundle2, indent=2))


# ===================================== Bundle 3: post-seed state for Diane (+21d)
# Uses placeholder Patient/PLACEHOLDER_DIANE_ID and Practitioner/PLACEHOLDER_PCP_ID
# which the seeder replaces at runtime once those IDs are known.
PLACEHOLDER_PATIENT = "Patient/PLACEHOLDER_DIANE_ID"
PLACEHOLDER_PCP = "Practitioner/PLACEHOLDER_PCP_ID"

POST_PCP_ENC = label_uuid("diane-post-enc")
POST_NOTE = label_uuid("diane-post-note")
PLANNED_ORTHO_ENC = label_uuid("diane-planned-ortho-enc")
ORTHO_PRACT = label_uuid("dr-ortho")

bundle3 = {
    "resourceType": "Bundle",
    "type": "transaction",
    "entry": [
        entry(ORTHO_PRACT, {
            "resourceType": "Practitioner",
            "name": [{"use": "official", "prefix": ["Dr."], "given": ["Sari"], "family": "Pranoto"}],
            "qualification": [{
                "code": {
                    "coding": [{"system": "http://nucc.org/provider-taxonomy",
                                "code": "207X00000X", "display": "Orthopaedic Surgery"}],
                    "text": "Orthopaedic Surgery",
                },
            }],
        }),
        entry(POST_PCP_ENC, {
            "resourceType": "Encounter",
            "status": "finished",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                      "code": "AMB", "display": "ambulatory"},
            "subject": {"reference": PLACEHOLDER_PATIENT},
            "participant": [{"individual": {"reference": PLACEHOLDER_PCP, "display": "Dr. Maria Tan"}}],
            "period": {"start": "2026-05-30T10:00:00+08:00", "end": "2026-05-30T10:25:00+08:00"},
            "reasonCode": [{"text": "Follow-up after fall"}],
        }),
        entry(POST_NOTE, {
            "resourceType": "DocumentReference",
            "status": "current",
            "type": {
                "coding": [{"system": "http://loinc.org", "code": "11506-3",
                             "display": "Progress note"}],
                "text": "Progress note",
            },
            "subject": {"reference": PLACEHOLDER_PATIENT},
            "date": "2026-05-30T10:25:00+08:00",
            "author": [{"reference": PLACEHOLDER_PCP, "display": "Dr. Maria Tan"}],
            "content": [{"attachment": {
                "contentType": "text/plain",
                "data": b64(POST_VISIT_NOTE),
                "title": "Visit note",
            }}],
            "context": {"encounter": [{"reference": POST_PCP_ENC}]},
            "description": "Follow-up after fall (visit note)",
        }),
        entry(PLANNED_ORTHO_ENC, {
            "resourceType": "Encounter",
            "status": "planned",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                      "code": "AMB", "display": "ambulatory"},
            "subject": {"reference": PLACEHOLDER_PATIENT},
            "participant": [{"individual": {"reference": ORTHO_PRACT, "display": "Dr. Sari Pranoto"}}],
            "period": {"start": "2026-06-20T09:00:00+08:00", "end": "2026-06-20T09:30:00+08:00"},
            "reasonCode": [{"text": "Orthopedic follow-up post-fall"}],
        }),
    ],
}

(OUT_DIR / "post_seed_state.json").write_text(json.dumps(bundle3, indent=2))


if __name__ == "__main__":
    print("Wrote bundles with proper uuid5 fullUrls:")
    for p in OUT_DIR.glob("*.json"):
        print(f"  {p.name}: {p.stat().st_size} bytes")
