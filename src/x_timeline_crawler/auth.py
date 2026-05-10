from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from x_timeline_crawler.cookie_file import parse_session_file, session_dict_errors


@dataclass(frozen=True)
class XAuth:
    """Credentials copied from an authenticated browser session (see README)."""

    authorization: str
    csrf_token: str
    auth_token: str
    ct0: str
    page_auth_token: str
    page_ct0: str
    guest_id: str
    user_agent: str

    def api_headers(self) -> dict[str, str]:
        return {
            "authorization": self.authorization,
            "x-csrf-token": self.csrf_token,
            "user-agent": self.user_agent,
        }

    def api_cookies(self) -> dict[str, str]:
        return {
            "auth_token": self.auth_token,
            "ct0": self.ct0,
        }

    def page_cookies(self) -> dict[str, str]:
        return {
            "guest_id": self.guest_id,
            "auth_token": self.page_auth_token,
            "ct0": self.page_ct0,
        }


_DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _overlay_env_into(mapping: dict[str, str]) -> None:
    """Environment overrides non-empty keys on top of ``mapping``."""
    auth = os.environ.get("X_AUTHORIZATION", "").strip()
    if auth:
        mapping["authorization"] = auth if auth.lower().startswith("bearer ") else f"Bearer {auth}"

    csrf = os.environ.get("X_CSRF_TOKEN", "").strip()
    if csrf:
        mapping["ct0"] = csrf

    tok = os.environ.get("X_AUTH_TOKEN", "").strip()
    if tok:
        mapping["auth_token"] = tok

    ct0 = os.environ.get("X_CT0", "").strip()
    if ct0:
        mapping["ct0"] = ct0

    pa = os.environ.get("X_PAGE_AUTH_TOKEN", "").strip()
    if pa:
        mapping["page_auth_token"] = pa

    pc = os.environ.get("X_PAGE_CT0", "").strip()
    if pc:
        mapping["page_ct0"] = pc

    gid = os.environ.get("X_GUEST_ID", "").strip()
    if gid:
        mapping["guest_id"] = gid

    ua = os.environ.get("X_USER_AGENT", "").strip()
    if ua:
        mapping["user_agent"] = ua


def _mapping_to_auth(mapping: dict[str, str]) -> XAuth:
    missing = session_dict_errors(mapping)
    if missing:
        raise OSError(
            "Incomplete session. Missing:\n  - "
            + "\n  - ".join(missing)
            + "\nUse a session file (see README) or set the matching environment variables."
        )

    auth_token = mapping["auth_token"]
    ct0 = mapping["ct0"]

    page_auth = mapping.get("page_auth_token") or auth_token
    page_ct0 = mapping.get("page_ct0") or ct0
    guest = mapping.get("guest_id") or "v1:176356033430139941"
    ua = mapping.get("user_agent") or _DEFAULT_UA

    return XAuth(
        authorization=mapping["authorization"],
        csrf_token=ct0,
        auth_token=auth_token,
        ct0=ct0,
        page_auth_token=page_auth,
        page_ct0=page_ct0,
        guest_id=guest,
        user_agent=ua,
    )


def load_auth(
    *,
    cookie_file: str | Path | None = None,
    use_env: bool = True,
) -> XAuth:
    """
    Resolve credentials from an optional session file plus environment.

    Precedence when ``use_env`` is True: values present in the environment **override**
    the same keys loaded from the file (so you can keep cookies on disk and rotate Bearer).

    If ``cookie_file`` is omitted, ``X_SESSION_FILE`` is used when set.

    Typical session file mixes ``KEY=value`` lines with an exported ``cookies.txt``.
    """
    path = cookie_file
    if path is None:
        env_path = os.environ.get("X_SESSION_FILE", "").strip()
        path = env_path or None

    merged: dict[str, str] = {}
    if path:
        merged.update(parse_session_file(Path(path)))

    if use_env:
        _overlay_env_into(merged)

    return _mapping_to_auth(merged)


def load_auth_from_env() -> XAuth:
    """Session keys **only** from environment variables (ignores ``X_SESSION_FILE``)."""
    merged: dict[str, str] = {}
    _overlay_env_into(merged)
    return _mapping_to_auth(merged)
