"""Seed HAPI FHIR with the LookCloser demo bundles.

Usage:
    python scripts/seed_fhir.py                       # all phases
    python scripts/seed_fhir.py --phase 1             # patients only
    python scripts/seed_fhir.py --phase 2             # post-seed state only
    python scripts/seed_fhir.py --base-url URL        # override FHIR base
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import httpx

# Local import (seed_fhir.py and _uuids.py both live in scripts/).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _uuids import label_uuid  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo-data"
IDS_FILE = DEMO / "patient_ids.json"
DEFAULT_BASE = os.environ.get("FHIR_BASE_URL", "https://hapi.fhir.org/baseR4")


def make_run_suffix() -> str:
    """Per-run unique suffix so Patient.identifier doesn't collide across seed runs."""
    return f"{int(time.time())}-{uuid.uuid4().hex[:6]}"


def stamp_identifiers(bundle: dict, suffix: str) -> dict:
    """Stamp Patient + Practitioner identifiers + Practitioner family-name with suffix.

    HAPI public sandbox aggressively dedupes Patient by identifier and Practitioner by
    name. We append a run suffix so each seed run creates fresh resources.
    """
    for entry in bundle.get("entry", []) or []:
        res = entry.get("resource") or {}
        rt = res.get("resourceType")
        if rt == "Patient":
            for ident in res.get("identifier") or []:
                if ident.get("system", "").startswith("https://lookcloser.demo"):
                    ident["value"] = f"{ident['value']}-{suffix}"
        elif rt == "Practitioner":
            res.setdefault("identifier", []).append({
                "system": "https://lookcloser.demo/practitioner-id",
                "value": f"{(res.get('name') or [{}])[0].get('family', 'unknown')}-{suffix}",
            })
            # Append suffix to family name so HAPI's name-based dedupe stops firing.
            for n in res.get("name") or []:
                if n.get("family"):
                    n["family"] = f"{n['family']}-{suffix[-6:]}"
    return bundle


def post_bundle(base: str, bundle: dict, timeout: float = 30.0) -> dict:
    headers = {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json",
    }
    r = httpx.post(base.rstrip("/") + "/", json=bundle, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r.json()


def harvest_locations(request_bundle: dict, response: dict) -> dict[str, str]:
    """Map original fullUrl (urn:uuid:...) -> assigned 'Type/id'.

    HAPI's transaction-response drops fullUrl on each entry but guarantees the
    response entries are index-aligned with the request, so we zip them.
    """
    out: dict[str, str] = {}
    req_entries = request_bundle.get("entry", []) or []
    resp_entries = response.get("entry", []) or []
    for req, resp in zip(req_entries, resp_entries):
        full = req.get("fullUrl")
        loc = (resp.get("response") or {}).get("location") or ""
        if not full or not loc:
            continue
        parts = loc.split("/")
        if len(parts) >= 2:
            out[full] = f"{parts[0]}/{parts[1]}"
    return out


def load_existing_ids() -> dict:
    if IDS_FILE.exists():
        return json.loads(IDS_FILE.read_text())
    return {"fhir_base": "", "scenarios": {}}


def write_ids(ids: dict) -> None:
    IDS_FILE.write_text(json.dumps(ids, indent=2))
    print(f"  → wrote {IDS_FILE}")


def phase_1(base: str) -> dict:
    print(f"=== PHASE 1: seeding patients to {base} ===")
    state = load_existing_ids()
    state["fhir_base"] = base
    state.setdefault("scenarios", {})
    suffix = make_run_suffix()
    state["seed_run_suffix"] = suffix
    print(f"  run suffix: {suffix}")

    # ---- adrenal incidentaloma ----
    bundle = stamp_identifiers(
        json.loads((DEMO / "patient_adrenal_incidentaloma.json").read_text()),
        suffix,
    )
    print("Posting Diane (adrenal incidentaloma)…")
    resp = post_bundle(base, bundle)
    locs = harvest_locations(bundle, resp)
    print(f"  → {len(locs)} resources created")
    diane = {
        "patient_id": locs.get(label_uuid("diane-patient")),
        "pcp_practitioner_id": locs.get(label_uuid("dr-tan")),
        "radiologist_practitioner_id": locs.get(label_uuid("dr-wijaya")),
        "ed_doc_practitioner_id": locs.get(label_uuid("dr-trauma-team")),
        "care_team_id": locs.get(label_uuid("diane-careteam")),
        "ed_encounter_id": locs.get(label_uuid("diane-ed-enc")),
        "splenic_condition_id": locs.get(label_uuid("diane-splenic-contusion")),
        "imaging_study_id": locs.get(label_uuid("diane-ct-study")),
        "index_report_id": locs.get(label_uuid("diane-dr-index")),
    }
    state["scenarios"]["adrenal_incidentaloma"] = diane
    print(f"  Diane = {diane['patient_id']}, index = {diane['index_report_id']}")

    # ---- pulmonary nodule ----
    bundle = stamp_identifiers(
        json.loads((DEMO / "patient_pulmonary_nodule.json").read_text()),
        suffix,
    )
    print("Posting Hari (pulmonary nodule, closed loop)…")
    resp = post_bundle(base, bundle)
    locs = harvest_locations(bundle, resp)
    print(f"  → {len(locs)} resources created")
    hari = {
        "patient_id": locs.get(label_uuid("hari-patient")),
        "pcp_practitioner_id": locs.get(label_uuid("dr-hartono")),
        "care_team_id": locs.get(label_uuid("hari-careteam")),
        "original_report_id": locs.get(label_uuid("hari-dr-orig")),
        "followup_order_id": locs.get(label_uuid("hari-sr-followup")),
        "followup_report_id": locs.get(label_uuid("hari-dr-followup")),
    }
    state["scenarios"]["pulmonary_nodule"] = hari
    print(f"  Hari = {hari['patient_id']}, followup = {hari['followup_report_id']}")

    write_ids(state)
    return state


def phase_2(base: str) -> dict:
    print(f"=== PHASE 2: seeding post-state for Diane to {base} ===")
    state = load_existing_ids()
    if not state.get("scenarios", {}).get("adrenal_incidentaloma", {}).get("patient_id"):
        sys.exit("Phase 2 requires phase 1 to have run first (no Diane patient_id).")
    diane = state["scenarios"]["adrenal_incidentaloma"]

    raw = (DEMO / "post_seed_state.json").read_text()
    raw = raw.replace("Patient/PLACEHOLDER_DIANE_ID", diane["patient_id"])
    raw = raw.replace("Practitioner/PLACEHOLDER_PCP_ID", diane["pcp_practitioner_id"])
    # (we keep Practitioner/PLACEHOLDER_ORTHO_ID unused; the ortho doc is in-bundle)
    bundle = json.loads(raw)
    print("Posting post-seed state (visit note + planned ortho)…")
    resp = post_bundle(base, bundle)
    locs = harvest_locations(bundle, resp)
    print(f"  → {len(locs)} resources created")
    diane["post_seed_visit_id"] = locs.get(label_uuid("diane-post-enc"))
    diane["post_seed_note_id"] = locs.get(label_uuid("diane-post-note"))
    diane["upcoming_ortho_encounter_id"] = locs.get(label_uuid("diane-planned-ortho-enc"))
    diane["ortho_practitioner_id"] = locs.get(label_uuid("dr-ortho"))
    state["scenarios"]["adrenal_incidentaloma"] = diane
    print(
        f"  visit = {diane['post_seed_visit_id']}, "
        f"note = {diane['post_seed_note_id']}, "
        f"ortho = {diane['upcoming_ortho_encounter_id']}"
    )
    write_ids(state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    parser.add_argument("--phase", choices=["1", "2", "all"], default="all")
    args = parser.parse_args()
    if args.phase in ("1", "all"):
        phase_1(args.base_url)
    if args.phase in ("2", "all"):
        phase_2(args.base_url)
    print("Done.")


if __name__ == "__main__":
    main()
