"""Deterministic uuid5 mapping for bundle fullUrls.

Strict FHIR validators (Firely, Microsoft FHIR, IBM FHIR) require urn:uuid: to be
an actual UUID per RFC 4122. HAPI sandbox is lax and accepts arbitrary tokens.
We use uuid5 from a fixed namespace so the same label always resolves to the
same UUID across the generator (build_bundles.py) and the seeder (seed_fhir.py).
"""

from __future__ import annotations

import uuid

# Fixed namespace; do not change — bundles in demo-data/ are computed from it.
NS = uuid.UUID("4e3f9a2c-7e0c-5b3a-9b1d-1a5c9e0b3a7e")


def label_uuid(label: str) -> str:
    return f"urn:uuid:{uuid.uuid5(NS, label)}"


# Every fullUrl label used in the demo bundles. Keep in sync with build_bundles.py.
LABELS = (
    # adrenal incidentaloma bundle
    "diane-patient",
    "dr-tan",
    "dr-wijaya",
    "dr-trauma-team",
    "diane-careteam",
    "diane-ed-enc",
    "diane-splenic-contusion",
    "diane-ct-study",
    "diane-dr-index",
    # pulmonary nodule bundle
    "hari-patient",
    "dr-hartono",
    "hari-careteam",
    "hari-dr-orig",
    "hari-sr-followup",
    "hari-dr-followup",
    # post-seed state bundle
    "dr-ortho",
    "diane-post-enc",
    "diane-post-note",
    "diane-planned-ortho-enc",
)
