"""What counts as readable text, for everything that people, files and models send in."""

from __future__ import annotations

import unicodedata


def single_line(value: str) -> str:
    """Refuse control characters. PostgreSQL cannot store some, and reviewers cannot see any."""
    if any(unicodedata.category(character) == "Cc" for character in value):
        raise ValueError("Remove line breaks and control characters.")
    return value


def multi_line(value: str) -> str:
    """Refuse control characters other than line breaks and tabs."""
    single_line(value.translate(dict.fromkeys(map(ord, "\n\r\t"))))
    return value
