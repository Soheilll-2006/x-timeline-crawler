"""
Parse X/Twitter session material from a text file.

Supports:
  * Simple ``KEY=value`` lines (``#`` comments, blank lines ignored)
  * Netscape ``cookies.txt`` (tab-separated export from many extensions)
  * JSON array of ``{name, value, domain?}`` objects (common cookie-editor exports)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


# Keys we accept in KEY=value form (case-insensitive → canonical)
_KEY_ALIASES: dict[str, str] = {
    "authorization": "authorization",
    "bearer": "authorization",
    "auth": "authorization",
    "x_authorization": "authorization",
    "auth_token": "auth_token",
    "authtoken": "auth_token",
    "ct0": "ct0",
    "csrf": "ct0",
    "x_csrf_token": "ct0",
    "guest_id": "guest_id",
    "guestid": "guest_id",
    "user_agent": "user_agent",
    "useragent": "user_agent",
    "x_user_agent": "user_agent",
}


def _ensure_bearer_header(value: str) -> str:
    v = value.strip()
    if not v:
        return ""
    if v.lower().startswith("bearer "):
        return v
    return f"Bearer {v}"


def _parse_key_value_lines(content: str, bag: dict[str, str]) -> None:
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        k = key.strip().lower()
        if k not in _KEY_ALIASES:
            continue
        canon = _KEY_ALIASES[k]
        val = val.strip().strip('"').strip("'")
        if canon == "authorization":
            bag[canon] = _ensure_bearer_header(val)
        else:
            bag[canon] = val


def _parse_netscape(content: str, bag: dict[str, str]) -> None:
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, _flag, _path, _secure, _expiry, name, value = parts[:7]
        if "twitter" not in domain.lower() and "x.com" not in domain.lower():
            continue
        n = name.strip().lower()
        if n == "auth_token":
            bag["auth_token"] = value.strip()
        elif n == "ct0":
            bag["ct0"] = value.strip()
        elif n == "guest_id" and not bag.get("guest_id"):
            bag["guest_id"] = value.strip()


def _parse_json_cookies(content: str, bag: dict[str, str]) -> None:
    content_stripped = content.strip()
    if not content_stripped.startswith("["):
        return
    try:
        data: Any = json.loads(content_stripped)
    except json.JSONDecodeError:
        return
    if not isinstance(data, list):
        return
    for item in data:
        if not isinstance(item, dict):
            continue
        name = (item.get("name") or "").strip().lower()
        value = str(item.get("value") or "").strip()
        dom = str(item.get("domain") or "")
        if dom and "twitter" not in dom.lower() and "x.com" not in dom.lower():
            continue
        if name == "auth_token":
            bag["auth_token"] = value
        elif name == "ct0":
            bag["ct0"] = value
        elif name == "guest_id":
            bag["guest_id"] = value


def parse_session_file(path: str | Path) -> dict[str, str]:
    """
    Read a session/cookie file and return canonical keys:

    ``authorization``, ``auth_token``, ``ct0``, optional ``guest_id``, ``user_agent``.
    """
    p = Path(path)
    if not p.is_file():
        raise OSError(f"Session file not found: {p}")
    raw = p.read_text(encoding="utf-8", errors="replace")
    bag: dict[str, str] = {}

    _parse_key_value_lines(raw, bag)
    if not bag.get("auth_token") or not bag.get("ct0"):
        _parse_netscape(raw, bag)
    if not bag.get("auth_token") or not bag.get("ct0"):
        _parse_json_cookies(raw, bag)

    # Second pass: KEY=value may appear after netscape block in same file
    _parse_key_value_lines(raw, bag)

    # Normalize authorization if user pasted raw token without Bearer
    if bag.get("authorization"):
        bag["authorization"] = _ensure_bearer_header(bag["authorization"])

    return {k: v for k, v in bag.items() if v}


def session_dict_errors(d: dict[str, str]) -> list[str]:
    """Return list of missing canonical keys for a working session."""
    missing: list[str] = []
    if not d.get("authorization"):
        missing.append("authorization (Bearer … from DevTools → Network → fetch to x.com/i/api/…)")
    if not d.get("auth_token"):
        missing.append("auth_token (cookie)")
    if not d.get("ct0"):
        missing.append("ct0 (cookie, same as CSRF)")
    return missing
