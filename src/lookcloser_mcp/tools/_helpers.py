"""Shared helpers for tool modules."""

from __future__ import annotations

import base64
import logging
import re
from datetime import date
from typing import Any

logger = logging.getLogger(__name__)


def humanize_name(name_field: list[dict] | None) -> str | None:
    """Pick the first 'official' or 'usual' HumanName and join given+family."""
    if not name_field:
        return None
    chosen = next(
        (n for n in name_field if n.get("use") in ("official", "usual")),
        name_field[0],
    )
    given = " ".join(chosen.get("given", []) or [])
    family = chosen.get("family", "") or ""
    full = f"{given} {family}".strip()
    return full or chosen.get("text")


def calc_age(birth_date: str | None, on: date | None = None) -> int | None:
    if not birth_date:
        return None
    try:
        bd = date.fromisoformat(birth_date[:10])
    except ValueError:
        return None
    today = on or date.today()
    age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
    return age


def codeable_concept_text(cc: dict | None) -> tuple[str | None, str | None, str | None]:
    """Return (code, display, system) preferring first coding then text."""
    if not cc:
        return (None, None, None)
    coding = (cc.get("coding") or [{}])[0]
    code = coding.get("code")
    display = coding.get("display") or cc.get("text")
    system = coding.get("system")
    return (code, display, system)


def reference(ref_field: dict | None) -> str | None:
    if not ref_field:
        return None
    return ref_field.get("reference") or ref_field.get("display")


def first_or_none(seq: list | None) -> Any:
    if not seq:
        return None
    return seq[0]


def strip_html(html: str) -> str:
    """Naive HTML tag stripper for FHIR narrative text.div."""
    if not html:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", html)
    text = re.sub(r"</p\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    # Collapse runs of whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def b64_decode_text(data: str) -> str:
    """base64-decode an attachment.data string into UTF-8 text."""
    raw = base64.b64decode(data)
    return raw.decode("utf-8", errors="replace")


def coding_code(coding_list: list[dict] | None) -> str | None:
    if not coding_list:
        return None
    return coding_list[0].get("code")
