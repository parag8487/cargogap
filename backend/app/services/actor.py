"""Who is acting, and which cases they may see."""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from app.config import AuthMode, Settings
from app.errors import UnauthenticatedError


@dataclass(frozen=True, slots=True)
class Actor:
    name: str
    workspace: str


LOCAL_WORKSPACE = "local"


def authenticate(settings: Settings, authorization: str | None) -> Actor:
    """Resolve the reviewer on the server. Clients never state who they are."""
    if settings.auth_mode is AuthMode.LOCAL:
        return Actor(settings.reviewer_name, LOCAL_WORKSPACE)
    scheme, _, presented = (authorization or "").partition(" ")
    if scheme.lower() == "bearer":
        for token, actor in parse_tokens(settings.access_tokens.get_secret_value()):
            if hmac.compare_digest(token.encode(), presented.strip().encode()):
                return actor
    raise UnauthenticatedError("unauthenticated", "A valid access token is required.")


def parse_tokens(raw: str) -> list[tuple[str, Actor]]:
    """Read the configured reviewers. Raises ``ValueError`` when an entry is incomplete."""
    entries = []
    for entry in filter(None, (part.strip() for part in raw.split(";"))):
        # Split at the last "=", because generated tokens often end in one.
        token, _, identity = entry.rpartition("=")
        name, _, workspace = identity.partition("@")
        if not (token.strip() and name.strip() and workspace.strip()):
            raise ValueError("CARGOGAP_ACCESS_TOKENS entries must look like token=name@workspace")
        entries.append((token.strip(), Actor(name.strip(), workspace.strip())))
    return entries
