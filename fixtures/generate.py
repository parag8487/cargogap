"""Rebuild every synthetic fixture. Output is byte-for-byte reproducible.

The encrypted sample is the exception: it uses a random salt, so an existing copy is kept.

Run from the repository root:  uv run --project backend python -m fixtures.generate
"""

import csv
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer

from .documents import (
    ALTERNATES,
    GOLDEN,
    NOTICE,
    PORT,
    SALE,
    SOF_GOLDEN,
    SOF_HEADER,
    SOF_VARIANTS,
    VESSEL,
    Document,
)

ROOT = Path(__file__).parent

BODY = ParagraphStyle("body", fontName="Times-Roman", fontSize=11, leading=15, alignment=TA_LEFT)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Times-Bold", spaceBefore=12, spaceAfter=5)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Times-Bold", fontSize=17, leading=22)
SMALL = ParagraphStyle("small", parent=BODY, fontName="Helvetica", fontSize=8, leading=11)


def render(document: Document) -> bytes:
    """Lay one agreement out as a numbered-clause text PDF."""
    gap = Spacer(1, 7)
    story: list[Flowable] = [
        Paragraph(NOTICE, SMALL),
        Spacer(1, 14),
        Paragraph(escape(document.title), TITLE),
        Spacer(1, 10),
        Paragraph(escape(f"{document.version}. {document.status}"), BODY),
        gap,
        Paragraph(escape(f"Between {document.parties}"), BODY),
        gap,
        Paragraph(escape(f"Cargo reference: {document.cargo}. Vessel: {VESSEL}."), BODY),
        gap,
        Paragraph(escape(f"Discharge port: {document.port}."), BODY),
        gap,
    ]
    for number, (heading, paragraphs) in enumerate(document.clauses, start=1):
        story.append(Paragraph(escape(f"{number}. {heading}"), HEAD))
        for text in paragraphs:
            story += [Paragraph(escape(text), BODY), gap]
    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=26 * mm,
        rightMargin=26 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=document.title,
        author="CargoGap synthetic fixtures",
        invariant=1,
    ).build(story)
    return buffer.getvalue()


def scanned(source: bytes) -> bytes:
    """Rasterise a document so that it has pages but no text layer."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=A4, invariant=1)
    with pymupdf.open(stream=source, filetype="pdf") as original:
        for page in original:
            pixels = page.get_pixmap(dpi=60, colorspace=pymupdf.csGRAY)
            canvas.drawImage(ImageReader(io.BytesIO(pixels.tobytes("png"))), 0, 0, *A4)
            canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def encrypted(source: bytes) -> bytes:
    """Password-protect a document."""
    with pymupdf.open(stream=source, filetype="pdf") as original:
        return bytes(
            original.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="fixture",
                user_pw="fixture",
            )
        )


def statement_of_facts(cargo: str, changes: dict[str, str | None]) -> list[dict[str, str]]:
    rows = []
    for event, (timestamp, remark) in SOF_GOLDEN.items():
        value = changes.get(event, timestamp)
        if value is not None:
            rows.append(dict(zip(SOF_HEADER, (cargo, PORT, event, value, remark), strict=True)))
    return rows


def write(path: str, content: bytes) -> None:
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)


def main() -> None:
    for document in (*GOLDEN, *ALTERNATES):
        write(document.path, render(document))

    sale = render(SALE)
    write("alternates/sale-scanned.pdf", scanned(sale))
    write("alternates/sale-truncated.pdf", sale[: len(sale) // 3])
    write("alternates/not-a-pdf.pdf", b"This is a text file with a PDF extension.\n")
    if not (ROOT / "alternates/sale-encrypted.pdf").exists():
        write("alternates/sale-encrypted.pdf", encrypted(sale))

    for name, (cargo, changes) in SOF_VARIANTS.items():
        rows = statement_of_facts(cargo, changes)
        text = io.StringIO()
        writer = csv.DictWriter(text, SOF_HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        write(f"{name}.csv", text.getvalue().encode())
    golden = statement_of_facts("CG-001", {})
    write("golden/statement-of-facts.json", (json.dumps(golden, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()
