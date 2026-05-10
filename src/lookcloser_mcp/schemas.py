"""Pydantic v2 return models. Tools return plain dicts; these document shape."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Provenance(BaseModel):
    fhir_server: str
    fetched_at: str


class ConditionItem(BaseModel):
    code: str | None = None
    display: str | None = None
    system: str | None = None
    clinical_status: str | None = None
    onset_date: str | None = None
    recorded_date: str | None = None
    resource_id: str


class MedicationItem(BaseModel):
    name: str | None = None
    code: str | None = None
    dose: str | None = None
    frequency: str | None = None
    status: str | None = None
    authored_on: str | None = None
    resource_id: str


class AllergyItem(BaseModel):
    substance: str | None = None
    reaction: str | None = None
    severity: str | None = None
    resource_id: str


class PatientSummary(BaseModel):
    patient_id: str
    name: str | None = None
    birth_date: str | None = None
    age_years: int | None = None
    gender: str | None = None
    active_conditions: list[ConditionItem] = Field(default_factory=list)
    active_medications: list[MedicationItem] = Field(default_factory=list)
    allergies: list[AllergyItem] = Field(default_factory=list)
    provenance: Provenance


class DiagnosticReportItem(BaseModel):
    report_id: str
    code: dict[str, Any] | None = None
    category: str | None = None
    status: str | None = None
    effective_date: str | None = None
    performer: str | None = None
    subject: str | None = None
    encounter: str | None = None
    indication: str | None = None
    findings_text: str | None = None
    conclusion: str | None = None
    resource_id: str | None = None


class CareTeamMember(BaseModel):
    role: str
    practitioner_id: str
    name: str | None = None
    specialty: str | None = None
    active_period: dict[str, Any] | None = None


class ServiceRequestItem(BaseModel):
    code: str | None = None
    display: str | None = None
    intent: str | None = None
    status: str | None = None
    category: str | None = None
    authored_on: str | None = None
    requester: str | None = None
    performer: str | None = None
    reason_code: str | None = None
    resource_id: str


class ClinicalNoteItem(BaseModel):
    type: str | None = None
    encounter_id: str | None = None
    authored_on: str | None = None
    author: str | None = None
    text: str | None = None
    resource_id: str


class EncounterItem(BaseModel):
    type: str | None = None
    reason: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    status: str | None = None
    participant_practitioners: list[str] = Field(default_factory=list)
    resource_id: str


class TaskItem(BaseModel):
    resource_id: str
    status: str | None = None
    business_status: str | None = None
    focus: str | None = None
    owner: str | None = None
    requester: str | None = None
    deadline: str | None = None
    structured_recommendation: dict[str, Any] | None = None
    description: str | None = None
    authored_on: str | None = None
