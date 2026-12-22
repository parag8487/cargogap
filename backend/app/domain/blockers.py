"""Reasons an assessment cannot be completed, phrased for the reviewer who must fix them."""

from __future__ import annotations

from dataclasses import dataclass

from .terms import Role


@dataclass(frozen=True, slots=True)
class Blocker:
    code: str
    message: str
    remedy: str
    role: Role | None = None
    field: str | None = None
