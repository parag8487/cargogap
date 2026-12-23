"""Parse or render one untrusted PDF in a throwaway process.

Run by path with ``python -I``, so it imports nothing from the application. It reads the PDF from
stdin and writes a single result to stdout. Exit code 3 means the file was understood and refused.
"""

import json
import re
import sys

import pymupdf

MEMORY_LIMIT_BYTES = 1024**3
REJECTED = 3
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


class RejectedError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def limit_resources(cpu_seconds: int) -> None:
    """Cap memory and CPU where the platform supports it (Linux, so also the container)."""
    if sys.platform == "win32":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))


def open_document(data: bytes) -> pymupdf.Document:
    if not data.startswith(b"%PDF-"):
        raise RejectedError("not_a_pdf")
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError, ValueError):
        raise RejectedError("damaged_pdf") from None
    if document.needs_pass:
        raise RejectedError("encrypted_pdf")
    # A repaired file has lost its index, so pages may be missing without any visible sign.
    if document.is_repaired or document.page_count == 0:
        raise RejectedError("damaged_pdf")
    return document


def extract(document: pymupdf.Document, max_pages: int) -> bytes:
    if document.page_count > max_pages:
        raise RejectedError("too_many_pages")
    paragraphs = []
    for number, page in enumerate(document, start=1):
        width, height = page.rect.width, page.rect.height
        # Text comes in the page's own coordinates, but the page is shown as rotated.
        shown = page.rotation_matrix
        offset = 0
        ordinal = 0
        for x0, y0, x1, y1, raw, _, kind in page.get_text("blocks", sort=True):
            text = " ".join(CONTROL_CHARACTERS.sub(" ", raw).split()) if kind == 0 else ""
            if not text:
                continue
            ordinal += 1
            x0, y0, x1, y1 = pymupdf.Rect(x0, y0, x1, y1) * shown
            paragraphs.append(
                {
                    "page": number,
                    "ordinal": ordinal,
                    "char_start": offset,
                    "char_end": offset + len(text),
                    "text": text,
                    "x0": max(0.0, x0 / width),
                    "y0": max(0.0, y0 / height),
                    "x1": min(1.0, x1 / width),
                    "y1": min(1.0, y1 / height),
                }
            )
            offset += len(text) + 1
    if not paragraphs:
        raise RejectedError("no_text_layer")
    return json.dumps({"page_count": document.page_count, "paragraphs": paragraphs}).encode()


def render(document: pymupdf.Document, page: int) -> bytes:
    if not 1 <= page <= document.page_count:
        raise RejectedError("no_such_page")
    return bytes(document[page - 1].get_pixmap(dpi=130).tobytes("png"))


def main() -> int:
    command, argument, cpu_seconds = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    limit_resources(cpu_seconds)
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        document = open_document(sys.stdin.buffer.read())
        result = extract(document, argument) if command == "extract" else render(document, argument)
    except RejectedError as rejection:
        sys.stderr.write(rejection.code)
        return REJECTED
    sys.stdout.buffer.write(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
