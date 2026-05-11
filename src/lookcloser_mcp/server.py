"""FastMCP server exposing all 9 LookCloser FHIR tools."""

from __future__ import annotations

import logging
import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from .fhir_client import FHIRClient
from .tools import (
    care_team,
    clinical_notes,
    diagnostic_reports,
    encounters,
    guidance,
    patient,
    service_requests,
    tasks,
)

logger = logging.getLogger(__name__)

# Disable DNS-rebinding protection so the server can run on any host.
# (Public deploy means the Host header will be the deploy hostname, not localhost.
# This MCP exposes only public-sandbox FHIR data and TLS terminates upstream.)
_TRANSPORT_SECURITY = TransportSecuritySettings(
    enable_dns_rebinding_protection=False,
)

mcp = FastMCP("lookcloser-fhir", transport_security=_TRANSPORT_SECURITY)


def _client() -> FHIRClient:
    return FHIRClient()


@mcp.tool()
async def fhir_get_patient_summary(patient_id: str) -> dict:
    """Quick demographic + active problems snapshot for a patient.

    Always called first by any agent. Returns demographics, active conditions,
    active medications, and allergies in one round-trip.

    Args:
        patient_id: 'Patient/123' or '123' — both accepted.
    """
    return await patient.get_patient_summary(_client(), patient_id)


@mcp.tool()
async def fhir_get_diagnostic_report(report_id: str) -> dict:
    """Get a single DiagnosticReport with full text body.

    Used primarily by the Significance Classifier. The full body is decoded
    from presentedForm[0].data (base64) when available, else text.div, else conclusion.

    Args:
        report_id: 'DiagnosticReport/abc' or 'abc'.
    """
    return await diagnostic_reports.get_diagnostic_report(_client(), report_id)


@mcp.tool()
async def fhir_search_diagnostic_reports(
    patient_id: str,
    categories: list[str] | None = None,
    code: str | None = None,
    date_from: str | None = None,
    limit: int = 20,
) -> dict:
    """List recent DiagnosticReports. Used by the Auditor to find follow-up imaging.

    Lighter than fhir_get_diagnostic_report — returns metadata + conclusion only.

    Args:
        patient_id: 'Patient/123' or '123'.
        categories: optional list e.g. ['imaging', 'LAB'].
        code: optional LOINC/code.
        date_from: ISO date (e.g. '2026-05-09'), filters to reports on/after.
        limit: max items (default 20).
    """
    return await diagnostic_reports.search_diagnostic_reports(
        _client(), patient_id, categories=categories, code=code,
        date_from=date_from, limit=limit,
    )


@mcp.tool()
async def fhir_get_care_team(patient_id: str) -> dict:
    """Identify the patient's PCP and active specialists.

    Used by the Recipient Resolver. Falls back to recent Encounter participants
    when no formal CareTeam exists. Also returns the most recent ordering provider.
    """
    return await care_team.get_care_team(_client(), patient_id)


@mcp.tool()
async def fhir_search_service_requests(
    patient_id: str,
    code: str | None = None,
    intent: str | None = None,
    status: str | None = None,
    category: str | None = None,
    date_from: str | None = None,
    limit: int = 50,
) -> dict:
    """Search ServiceRequests (orders). Used by the Auditor to verify follow-up.

    Args:
        patient_id: 'Patient/123' or '123'.
        code: optional procedure/order code.
        intent: 'order' | 'plan' | 'proposal' etc.
        status: 'active' | 'completed' | 'revoked' etc.
        category: e.g. 'imaging', 'laboratory'.
        date_from: ISO date — filters by authored date.
        limit: max items.
    """
    return await service_requests.search_service_requests(
        _client(), patient_id, code=code, intent=intent, status=status,
        category=category, date_from=date_from, limit=limit,
    )


@mcp.tool()
async def fhir_search_clinical_notes(
    patient_id: str,
    encounter_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 10,
) -> dict:
    """Search visit notes (DocumentReference). LOAD-BEARING for the Auditor —
    used to determine whether a visit actually addressed the finding.

    Note text is decoded from attachment.data (base64), attachment.url, or
    description, in that order. Truncated to 8000 chars per note.
    """
    return await clinical_notes.search_clinical_notes(
        _client(), patient_id, encounter_id=encounter_id,
        date_from=date_from, date_to=date_to, limit=limit,
    )


@mcp.tool()
async def fhir_search_encounters(
    patient_id: str,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
    limit: int = 10,
) -> dict:
    """Recent or scheduled encounters.

    Used by the Auditor (past visits) and the Escalator (upcoming visits).
    For upcoming-visit queries set date_from=<now> and status='planned' or omit status.
    """
    return await encounters.search_encounters(
        _client(), patient_id, date_from=date_from, date_to=date_to,
        status=status, limit=limit,
    )


@mcp.tool()
async def fhir_create_task(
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
) -> dict:
    """Create a tracked Task on a FHIR resource (typically a DiagnosticReport).

    structured_recommendation is JSON-encoded into a Task.extension at
    https://lookcloser.demo/structured-recommendation so the Auditor can read it back.
    """
    return await tasks.create_task(
        _client(), patient_id=patient_id, focus_resource_id=focus_resource_id,
        description=description, owner_practitioner_id=owner_practitioner_id,
        deadline_iso=deadline_iso,
        requester_practitioner_id=requester_practitioner_id,
        intent=intent, priority=priority, business_status=business_status,
        structured_recommendation=structured_recommendation,
    )


@mcp.tool()
async def fhir_get_task(task_id: str) -> dict:
    """Get a single Task by ID.

    Returns the same shape as fhir_search_tasks items (including the decoded
    structured_recommendation extension, owner, focus, deadline, note history).

    Args:
        task_id: 'Task/abc' or 'abc'.
    """
    return await tasks.get_task(_client(), task_id)


@mcp.tool()
async def fhir_search_tasks(
    patient_id: str,
    status: str | None = None,
    business_status: str | None = None,
    deadline_before: str | None = None,
    focus: str | None = None,
    limit: int = 50,
) -> dict:
    """Search Tasks for a patient. Decodes structured_recommendation from extension."""
    return await tasks.search_tasks(
        _client(), patient_id=patient_id, status=status,
        business_status=business_status, deadline_before=deadline_before,
        focus=focus, limit=limit,
    )


@mcp.tool()
async def fhir_update_task_status(
    task_id: str, business_status: str, note: str | None = None
) -> dict:
    """Update a Task's businessStatus and optionally append a note.

    Use this to flip 'awaiting_audit' → 'audit_open' / 'audit_closed' / 'escalated'.
    """
    return await tasks.update_task_status(
        _client(), task_id=task_id, business_status=business_status, note=note
    )


@mcp.tool()
def finding_followup_guidance(finding_type: str) -> dict:
    """Look up guideline-grounded follow-up recommendations for a finding type.

    Naive substring match on the finding type (e.g. 'adrenal incidentaloma').
    Returns up to 3 matching snippets with citation IDs.
    """
    return guidance.finding_followup_guidance(finding_type)


def run_stdio() -> None:
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("LookCloser MCP server starting (stdio)")
    mcp.run()


def run_http(port: int = 8080, host: str = "0.0.0.0") -> None:
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("LookCloser MCP server starting (streamable-http) on %s:%s", host, port)
    mcp.settings.host = host
    mcp.settings.port = port
    mcp.run(transport="streamable-http")
