from __future__ import annotations

import os
from dataclasses import dataclass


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


def load_auth_from_env() -> XAuth:
    """
    Load credentials from environment variables.

    Required:
      X_AUTHORIZATION  — Bearer token from the ``authorization`` request header
      X_CSRF_TOKEN     — Same as cookie ``ct0`` (CSRF)
      X_AUTH_TOKEN     — Cookie ``auth_token``
      X_CT0            — Cookie ``ct0``

    Optional:
      X_PAGE_AUTH_TOKEN, X_PAGE_CT0 — Overrides for HTML/bootstrap fetch (defaults to main tokens)
      X_GUEST_ID       — Cookie ``guest_id`` for profile page fetch
      X_USER_AGENT     — Override Chrome UA string
    """
    auth = os.environ.get("X_AUTHORIZATION", "").strip()
    csrf = os.environ.get("X_CSRF_TOKEN", "").strip()
    tok = os.environ.get("X_AUTH_TOKEN", "").strip()
    ct0 = os.environ.get("X_CT0", "").strip()

    missing = [k for k, v in [
        ("X_AUTHORIZATION", auth),
        ("X_CSRF_TOKEN", csrf),
        ("X_AUTH_TOKEN", tok),
        ("X_CT0", ct0),
    ] if not v]
    if missing:
        raise OSError(
            "Missing required environment variables: "
            + ", ".join(missing)
            + ". See README for how to copy values from your browser."
        )

    page_auth = os.environ.get("X_PAGE_AUTH_TOKEN", "").strip() or tok
    page_ct0 = os.environ.get("X_PAGE_CT0", "").strip() or ct0
    guest = os.environ.get(
        "X_GUEST_ID",
        "v1:176356033430139941",
    ).strip()

    ua = os.environ.get("X_USER_AGENT", "").strip() or _DEFAULT_UA

    return XAuth(
        authorization=auth,
        csrf_token=csrf,
        auth_token=tok,
        ct0=ct0,
        page_auth_token=page_auth,
        page_ct0=page_ct0,
        guest_id=guest,
        user_agent=ua,
    )
