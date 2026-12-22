"""Render a labelled document in one of several visually different layouts."""

from __future__ import annotations

import io
from collections.abc import Callable
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from .documents import Case, Layout

_SERIF = ParagraphStyle("serif", fontName="Times-Roman", fontSize=11, leading=15)
_SANS = ParagraphStyle("sans", fontName="Helvetica", fontSize=9.5, leading=13)
_MONO = ParagraphStyle("mono", fontName="Courier", fontSize=10, leading=14)
_NOTICE = "Synthetic document for software evaluation. Fictional parties and terms."
_MARGIN = 22 * mm


def render(case: Case) -> bytes:
    """Return the document as a text PDF."""
    columns = 2 if case.layout is Layout.COLUMNS else 1
    width = (A4[0] - 2 * _MARGIN - (columns - 1) * 8 * mm) / columns
    frames = [
        Frame(
            _MARGIN + index * (width + 8 * mm), _MARGIN, width, A4[1] - 2 * _MARGIN, id=str(index)
        )
        for index in range(columns)
    ]
    buffer = io.BytesIO()
    template = BaseDocTemplate(buffer, pagesize=A4, title=case.title, invariant=1)
    template.addPageTemplates(PageTemplate(frames=frames))
    template.build(_LAYOUTS[case.layout](case, width))
    return buffer.getvalue()


def _text(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text), style)


def _bold(text: str, style: ParagraphStyle, size: float | None = None) -> Paragraph:
    font = {"Times-Roman": "Times-Bold", "Helvetica": "Helvetica-Bold", "Courier": "Courier-Bold"}
    bold = ParagraphStyle(
        f"{style.name}-bold",
        parent=style,
        fontName=font[style.fontName],
        fontSize=size or style.fontSize,
        leading=(size or style.fontSize) * 1.35,
    )
    return _text(text, bold)


def _clauses(case: Case, _: float) -> list[Flowable]:
    story: list[Flowable] = [_text(_NOTICE, _SANS), Spacer(1, 12), _bold(case.title, _SERIF, 16)]
    for number, (heading, text) in enumerate(case.body, start=1):
        story += [Spacer(1, 12), _bold(f"{number}. {heading}", _SERIF), Spacer(1, 5)]
        story.append(_text(text, _SERIF))
    return story


def _letter(case: Case, _: float) -> list[Flowable]:
    story: list[Flowable] = [_text(_NOTICE, _SANS), Spacer(1, 26), _text("Dear Sirs", _SERIF)]
    story += [Spacer(1, 12), _bold(case.title, _SERIF)]
    for _heading, text in case.body:
        story += [Spacer(1, 11), _text(text, _SERIF)]
    return [*story, Spacer(1, 20), _text("Yours faithfully", _SERIF)]


def _recap(case: Case, _: float) -> list[Flowable]:
    story: list[Flowable] = [_text(_NOTICE, _MONO), Spacer(1, 12), _text(case.title, _MONO)]
    for heading, text in case.body:
        story += [Spacer(1, 9), _text(f"{heading}: {text}", _MONO)]
    return story


def _columns(case: Case, _: float) -> list[Flowable]:
    story: list[Flowable] = [_text(_NOTICE, _SANS), Spacer(1, 10), _bold(case.title, _SANS, 14)]
    for heading, text in case.body:
        story += [Spacer(1, 110), _bold(heading, _SANS), Spacer(1, 4), _text(text, _SANS)]
    return story


def _table(case: Case, width: float) -> list[Flowable]:
    rows = [[_bold(heading, _SANS), _text(text, _SANS)] for heading, text in case.body]
    table = Table(rows, colWidths=[width * 0.34, width * 0.66])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    return [
        _text(_NOTICE, _SANS),
        Spacer(1, 12),
        _bold(case.title, _SANS, 15),
        Spacer(1, 12),
        table,
    ]


def _boxes(case: Case, width: float) -> list[Flowable]:
    cells = [
        [_bold(heading, _SANS, 8), Spacer(1, 3), _text(text, _SANS)] for heading, text in case.body
    ]
    if len(cells) % 2:
        cells.append([Spacer(1, 1)])
    rows = [cells[index : index + 2] for index in range(0, len(cells), 2)]
    table = Table(rows, colWidths=[width / 2] * 2, rowHeights=[24 * mm] * len(rows))
    table.setStyle(
        TableStyle(
            [("GRID", (0, 0), (-1, -1), 0.8, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        )
    )
    return [
        _text(_NOTICE, _SANS),
        Spacer(1, 10),
        _bold(case.title, _SANS, 13),
        Spacer(1, 10),
        table,
    ]


_LAYOUTS: dict[Layout, Callable[[Case, float], list[Flowable]]] = {
    Layout.CLAUSES: _clauses,
    Layout.LETTER: _letter,
    Layout.RECAP: _recap,
    Layout.COLUMNS: _columns,
    Layout.TABLE: _table,
    Layout.BOXES: _boxes,
}
