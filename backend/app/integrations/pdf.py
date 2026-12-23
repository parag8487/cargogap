"""Bounded access to the PDF worker process."""

from __future__ import annotations

import math
import subprocess
import sys
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

_WORKER = Path(__file__).with_name("pdf_worker.py")
_REJECTED = 3
#: Each worker may use a lot of memory, so only a few run at once and the others wait.
_SLOTS = threading.BoundedSemaphore(2)

REJECTION_MESSAGES: dict[str, str] = {
    "not_a_pdf": "This file is not a PDF.",
    "damaged_pdf": "This PDF is damaged or incomplete. Export it again and retry.",
    "encrypted_pdf": "This PDF is password-protected. Upload an unprotected copy.",
    "no_text_layer": "This PDF has no text layer. Scanned pages are not supported.",
    "too_many_pages": "This PDF has more pages than the configured limit.",
    "no_such_page": "This document does not have that page.",
    "server_busy": "The server is reading other documents. Try again in a minute.",
    "processing_timeout": "This PDF took too long to process and was stopped.",
}


class PdfRejectedError(Exception):
    """The file cannot be used, for a reason the reviewer can act on."""

    def __init__(self, code: str) -> None:
        self.code = code
        self.message = REJECTION_MESSAGES.get(code, REJECTION_MESSAGES["damaged_pdf"])
        super().__init__(self.message)


@dataclass(frozen=True, slots=True)
class PdfLimits:
    max_pages: int
    timeout_seconds: float


class ExtractedParagraph(BaseModel):
    page: int
    ordinal: int
    char_start: int
    char_end: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


class _Extraction(BaseModel):
    page_count: int
    paragraphs: list[ExtractedParagraph]


_EXTRACTION = TypeAdapter(_Extraction)


def extract_paragraphs(data: bytes, limits: PdfLimits) -> tuple[int, list[ExtractedParagraph]]:
    """Return the page count and every paragraph in reading order."""
    output = _run("extract", limits.max_pages, data, limits)
    result = _EXTRACTION.validate_json(output)
    return result.page_count, result.paragraphs


def render_page(data: bytes, page: int, limits: PdfLimits) -> bytes:
    """Render one page (counted from 1) as PNG."""
    return _run("render", page, data, limits)


#: Starting a worker takes about a second. The same bytes always give the same answer, so a few
#: answers are kept. This matters most for the sample, which every visitor opens.
@lru_cache(maxsize=16)
def _run(command: str, argument: int, data: bytes, limits: PdfLimits) -> bytes:
    cpu_seconds = max(1, math.ceil(limits.timeout_seconds))
    if not _SLOTS.acquire(timeout=2 * limits.timeout_seconds):
        raise PdfRejectedError("server_busy")
    try:
        completed = subprocess.run(  # noqa: S603  # fixed executable and script, integer arguments
            [sys.executable, "-I", str(_WORKER), command, str(argument), str(cpu_seconds)],
            input=data,
            capture_output=True,
            timeout=limits.timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise PdfRejectedError("processing_timeout") from None
    finally:
        _SLOTS.release()
    if completed.returncode == _REJECTED:
        raise PdfRejectedError(completed.stderr.decode(errors="replace").strip())
    if completed.returncode != 0:
        raise PdfRejectedError("damaged_pdf")
    return completed.stdout
