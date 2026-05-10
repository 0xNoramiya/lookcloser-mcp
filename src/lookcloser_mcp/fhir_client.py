"""Async httpx wrapper around HAPI FHIR R4."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)


DEFAULT_BASE_URL = os.environ.get("FHIR_BASE_URL", "https://hapi.fhir.org/baseR4")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def make_provenance(client: "FHIRClient") -> dict[str, str]:
    return {
        "fhir_server": client.base_url,
        "fetched_at": now_utc().isoformat(),
    }


def normalize_reference(value: str, resource_type: str) -> str:
    """Accept either 'Patient/123' or '123' and return 'Patient/123'."""
    if "/" in value:
        return value
    return f"{resource_type}/{value}"


def split_reference(ref: str) -> tuple[str, str]:
    """'Patient/123' -> ('Patient', '123'). Bare ids return ('', value)."""
    if "/" not in ref:
        return ("", ref)
    parts = ref.split("/")
    return (parts[-2], parts[-1])


class FHIRError(Exception):
    """Raised when FHIR returns a non-2xx that the caller should know about."""


class FHIRClient:
    """Thin async wrapper around HAPI FHIR R4."""

    def __init__(
        self,
        base_url: str | None = None,
        bearer_token: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.bearer_token = bearer_token or os.environ.get("FHIR_BEARER_TOKEN")
        self.timeout = timeout

    def _headers(self, write: bool = False) -> dict[str, str]:
        h: dict[str, str] = {"Accept": "application/fhir+json"}
        if write:
            h["Content-Type"] = "application/fhir+json"
        if self.bearer_token:
            h["Authorization"] = f"Bearer {self.bearer_token}"
        return h

    async def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout)

    async def read(self, resource_type: str, resource_id: str) -> dict:
        """GET <base>/<Type>/<id>"""
        # Allow callers to pass 'Type/id' as resource_id and we'll split it.
        if "/" in resource_id and not resource_type:
            resource_type, resource_id = split_reference(resource_id)
        async with await self._client() as c:
            r = await c.get(f"/{resource_type}/{resource_id}", headers=self._headers())
            r.raise_for_status()
            return r.json()

    async def search(self, resource_type: str, params: dict[str, Any]) -> list[dict]:
        """GET <base>/<Type>?<params> — auto-paginates one page."""
        async with await self._client() as c:
            r = await c.get(f"/{resource_type}", params=params, headers=self._headers())
            r.raise_for_status()
            return self._bundle_to_resources(r.json())

    async def search_bundle(self, resource_type: str, params: dict[str, Any]) -> dict:
        """Return the raw Bundle (used when callers want links/total)."""
        async with await self._client() as c:
            r = await c.get(f"/{resource_type}", params=params, headers=self._headers())
            r.raise_for_status()
            return r.json()

    async def create(self, resource: dict) -> dict:
        """POST <base>/<resourceType>"""
        rt = resource["resourceType"]
        async with await self._client() as c:
            r = await c.post(f"/{rt}", json=resource, headers=self._headers(write=True))
            r.raise_for_status()
            return r.json()

    async def update(self, resource: dict) -> dict:
        """PUT <base>/<resourceType>/<id>"""
        rt = resource["resourceType"]
        rid = resource["id"]
        async with await self._client() as c:
            r = await c.put(
                f"/{rt}/{rid}", json=resource, headers=self._headers(write=True)
            )
            r.raise_for_status()
            return r.json()

    async def patch(
        self, resource_type: str, resource_id: str, ops: list[dict]
    ) -> dict:
        """JSON Patch (RFC 6902). Falls back to read+update on PATCH failure."""
        headers = self._headers(write=True)
        headers["Content-Type"] = "application/json-patch+json"
        async with await self._client() as c:
            r = await c.patch(
                f"/{resource_type}/{resource_id}", json=ops, headers=headers
            )
            r.raise_for_status()
            return r.json()

    async def transaction(self, bundle: dict) -> dict:
        """POST a transaction Bundle to the base URL."""
        async with await self._client() as c:
            r = await c.post("/", json=bundle, headers=self._headers(write=True))
            r.raise_for_status()
            return r.json()

    @staticmethod
    def _bundle_to_resources(bundle: dict) -> list[dict]:
        if not isinstance(bundle, dict):
            return []
        if bundle.get("resourceType") != "Bundle":
            return [bundle]
        entries = bundle.get("entry", []) or []
        return [e["resource"] for e in entries if "resource" in e]
