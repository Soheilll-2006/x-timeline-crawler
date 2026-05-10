"""
Parse X/Twitter session material from a text file.

Supports:
  * **Chrome extension exports** — JSON array (``Get cookies.txt LOCALLY``, Cookie-Editor, etc.)
  * Simple ``KEY=value`` lines (``#`` comments; optional ``AUTHORIZATION=`` for Bearer)
  * Netscape ``cookies.txt`` (tab-separated)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote


# Keys we accept in KEY=value form (case-insensitive → canonical)
_KEY_ALIASES: dict[str, str] = {
    "authorization": "authorization",
    "bearer": "authorization",
    "auth": "authorization",
    "x_authorization": "authorization",
    "auth_token": "auth_token",
    "authtoken": "auth_token",
    "auth-token": "auth_token",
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


def _maybe_url_unquote(val: str) -> str:
    if "%" not in val:
        return val
    try:
        return unquote(val)
    except Exception:
        return val


def _domain_relevant(domain: str) -> bool:
    """Accept cookies for X / Twitter domains (extension exports use ``.x.com``, ``x.com``)."""
    if not domain or not domain.strip():
        return True
    d = domain.lower()
    return "twitter" in d or "x.com" in d


def _ingest_named_cookie(name: str, value: str, domain: str, bag: dict[str, str]) -> None:
    if not _domain_relevant(domain):
        return
    n = name.strip().lower()
    v = str(value).strip()
    if not v:
        return
    if n == "auth_token":
        bag["auth_token"] = v
    elif n == "ct0":
        bag["ct0"] = v
    elif n == "guest_id" and not bag.get("guest_id"):
        bag["guest_id"] = _maybe_url_unquote(v)


def _loads_json_embedded(content: str) -> Any | None:
    """
    Parse JSON that may be followed by unrelated text (e.g. ``AUTHORIZATION=`` lines).

    Tries the whole string first, then the substring from the first ``[``/``{``
    to the last matching ``]``/``}``.
    """
    s = content.lstrip("\ufeff").strip()
    candidates: list[str] = [s]
    lb = s.find("[")
    if lb >= 0:
        rb = s.rfind("]")
        if rb > lb:
            candidates.append(s[lb : rb + 1])
    lc = s.find("{")
    if lc >= 0:
        rc = s.rfind("}")
        if rc > lc:
            candidates.append(s[lc : rc + 1])
    seen: set[str] = set()
    for c in candidates:
        if c in seen:
            continue
        seen.add(c)
        try:
            return json.loads(c)
        except json.JSONDecodeError:
            continue
    return None


def _parse_json_cookie_export(content: str, bag: dict[str, str]) -> bool:
    """
    Parse Chrome / extension JSON: root array, or ``{"cookies":[...]}``, or one object.

    Returns True if valid JSON was decoded (even when no matching cookies were found).
    """
    data = _loads_json_embedded(content)
    if data is None:
        return False

    rows: list[dict[str, Any]] = []

    if isinstance(data, list):
        rows = [x for x in data if isinstance(x, dict)]
    elif isinstance(data, dict):
        if "name" in data and "value" in data:
            rows = [data]
        else:
            for key in ("cookies", "cookie", "data", "items"):
                inner = data.get(key)
                if isinstance(inner, list):
                    rows = [x for x in inner if isinstance(x, dict)]
                    break

    for item in rows:
        name = item.get("name")
        if name is None:
            continue
        val = item.get("value")
        dom = str(item.get("domain") or "")
        _ingest_named_cookie(str(name), val if val is not None else "", dom, bag)

    return True


def _parse_key_value_lines(content: str, bag: dict[str, str]) -> None:
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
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
        _ingest_named_cookie(name, value, domain, bag)


def parse_session_file(path: str | Path) -> dict[str, str]:
    """
    Read a session/cookie file and return canonical keys:

    ``authorization``, ``auth_token``, ``ct0``, optional ``guest_id``, ``user_agent``.

    **Cookie-only exports** (JSON / Netscape) never include the ``Bearer`` token; set
    ``AUTHORIZATION=`` in the same file, or environment variable ``X_AUTHORIZATION``.
    """
    p = Path(path)
    if not p.is_file():
        raise OSError(f"Session file not found: {p}")
    raw = p.read_text(encoding="utf-8", errors="replace")
    bag: dict[str, str] = {}

    stripped = raw.lstrip("\ufeff")
    looks_json = p.suffix.lower() == ".json" or stripped.lstrip().startswith(("{", "["))

    if looks_json:
        _parse_json_cookie_export(raw, bag)

    # KEY=value lines (append AUTHORIZATION= below a JSON export, or use ENV)
    _parse_key_value_lines(raw, bag)

    if not bag.get("auth_token") or not bag.get("ct0"):
        _parse_netscape(raw, bag)
    if not bag.get("auth_token") or not bag.get("ct0"):
        _parse_json_cookie_export(raw, bag)

    _parse_key_value_lines(raw, bag)

    if bag.get("authorization"):
        bag["authorization"] = _ensure_bearer_header(bag["authorization"])

    if bag.get("guest_id"):
        bag["guest_id"] = _maybe_url_unquote(bag["guest_id"])

    return {k: v for k, v in bag.items() if v}


def session_dict_errors(d: dict[str, str]) -> list[str]:
    """Return list of missing canonical keys for a working session."""
    missing: list[str] = []
    if not d.get("authorization"):
        missing.append(
            "authorization — cookie exports never include this. "
            "Add a line AUTHORIZATION=Bearer … to the file, or set env X_AUTHORIZATION "
            "(DevTools → Network → request to api.x.com → Request Headers → authorization)."
        )
    if not d.get("auth_token"):
        missing.append("auth_token (cookie auth_token)")
    if not d.get("ct0"):
        missing.append("ct0 (cookie; same value as CSRF / x-csrf-token)")
    return missing
