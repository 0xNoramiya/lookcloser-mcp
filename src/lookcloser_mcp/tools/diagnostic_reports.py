"""fhir_get_diagnostic_report and fhir_search_diagnostic_reports."""

from __future__ import annotations

import logging
from typing import Any

from ..fhir_client import FHIRClient, make_provenance, normalize_reference, split_reference
from ._helpers import b64_decode_text, codeable_concept_text, reference, strip_html

logger = logging.getLogger(__name__)


def _extract_findings(report: dict) -> str | None:
    """Find the full report body. Try presentedForm[0].data, then text.div, then conclusion."""
    pf = report.get("presentedForm") or []
    if pf:
        att = pf[0]
        data = att.get("data")
        if data:
            try:
                return b64_decode_text(data)
            except Exception as exc:  # noqa: BLE001
                logger.warning("presentedForm base64 decode failed: %s", exc)
    text_div = (report.get("text") or {}).get("div")
    if text_div:
        return strip_html(text_div)
    return report.get("conclusion")


def _category_text(report: dict) -> str | None:
    cats = report.get("category") or []
    for cat in cats:
        coding = cat.get("coding") or []
        for c in coding:
            if c.get("code"):
                return c.get("code")
    return None


def _performer_text(report: dict) -> str | None:
    perf = report.get("performer") or []
    if not perf:
        return None
    return reference(perf[0])


def _indication_text(report: dict) -> str | None:
    bo = report.get("basedOn") or []
    if bo:
        return reference(bo[0])
    cats = report.get("category") or []
    if cats:
        _, display, _ = codeable_concept_text(cats[0])
        return display
    return None


async def get_diagnostic_report(client: FHIRClient, report_id: str) -> dict[str, Any]:
    ref = normalize_reference(report_id, "DiagnosticReport")
    _, rid = split_reference(ref)
    provenance = make_provenance(client)
    try:
        report = await client.read("DiagnosticReport", rid)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "report_id": ref,
            "provenance": provenance,
        }

    code_block = report.get("code") or {}
    code_coding = (code_block.get("coding") or [{}])[0]
    return {
        "report_id": f"DiagnosticReport/{report.get('id')}",
        "code": {
            "loinc": code_coding.get("code"),
            "display": code_coding.get("display") or code_block.get("text"),
        },
        "category": _category_text(report),
        "status": report.get("status"),
        "effective_date": report.get("effectiveDateTime")
        or (report.get("effectivePeriod") or {}).get("start"),
        "performer": _performer_text(report),
        "subject": reference(report.get("subject")),
        "encounter": reference(report.get("encounter")),
        "indication": _indication_text(report),
        "findings_text": _extract_findings(report),
        "conclusion": report.get("conclusion"),
        "resource_id": f"DiagnosticReport/{report.get('id')}",
        "provenance": provenance,
    }


async def search_diagnostic_reports(
    client: FHIRClient,
    patient_id: str,
    categories: list[str] | None = None,
    code: str | None = None,
    date_from: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    _, pid = split_reference(normalize_reference(patient_id, "Patient"))
    provenance = make_provenance(client)
    params: dict[str, Any] = {"patient": pid, "_count": limit, "_sort": "-date"}
    if categories:
        params["category"] = ",".join(categories)
    if code:
        params["code"] = code
    if date_from:
        params["date"] = f"ge{date_from}"
    try:
        reports = await client.search("DiagnosticReport", params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("FHIR fetch failed: %s", exc)
        return {
            "error": "fhir_unavailable",
            "detail": str(exc),
            "patient_id": f"Patient/{pid}",
            "provenance": provenance,
        }

    items: list[dict[str, Any]] = []
    for r in reports:
        code_block = r.get("code") or {}
        code_coding = (code_block.get("coding") or [{}])[0]
        items.append(
            {
                "code": code_coding.get("code"),
                "display": code_coding.get("display") or code_block.get("text"),
                "conclusion": r.get("conclusion"),
                "effective_date": r.get("effectiveDateTime")
                or (r.get("effectivePeriod") or {}).get("start"),
                "category": _category_text(r),
                "resource_id": f"DiagnosticReport/{r.get('id')}",
            }
        )
    return {
        "patient_id": f"Patient/{pid}",
        "items": items,
        "provenance": provenance,
    }
