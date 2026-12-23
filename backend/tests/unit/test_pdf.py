"""PDF intake against the real fixture files, through the real worker process."""

import subprocess
from pathlib import Path
from typing import Any

import pymupdf
import pytest

from app.config import REPOSITORY_ROOT
from app.integrations.pdf import PdfLimits, PdfRejectedError, extract_paragraphs, render_page

FIXTURES = REPOSITORY_ROOT / "fixtures"
LIMITS = PdfLimits(max_pages=60, timeout_seconds=20)


def read(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_paragraphs_keep_page_order_text_and_position() -> None:
    page_count, paragraphs = extract_paragraphs(read("golden/charterparty-v1.pdf"), LIMITS)

    assert page_count == 1
    assert [p.ordinal for p in paragraphs] == list(range(1, len(paragraphs) + 1))
    clause = next(p for p in paragraphs if "6 hours after a valid notice" in p.text)
    assert "\n" not in clause.text
    assert clause.char_end - clause.char_start == len(clause.text)
    assert 0 < clause.x0 < clause.x1 < 1
    assert 0 < clause.y0 < clause.y1 < 1


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("alternates/not-a-pdf.pdf", "not_a_pdf"),
        ("alternates/sale-truncated.pdf", "damaged_pdf"),
        ("alternates/sale-encrypted.pdf", "encrypted_pdf"),
        ("alternates/sale-scanned.pdf", "no_text_layer"),
    ],
)
def test_unusable_files_are_rejected_with_a_specific_reason(name: str, code: str) -> None:
    with pytest.raises(PdfRejectedError) as error:
        extract_paragraphs(read(name), LIMITS)

    assert error.value.code == code


def test_page_limit_is_enforced() -> None:
    with pytest.raises(PdfRejectedError) as error:
        extract_paragraphs(read("golden/charterparty-v1.pdf"), PdfLimits(0, 20))

    assert error.value.code == "too_many_pages"


def test_a_worker_that_overruns_is_stopped() -> None:
    with pytest.raises(PdfRejectedError) as error:
        extract_paragraphs(read("golden/charterparty-v1.pdf"), PdfLimits(60, 0.001))

    assert error.value.code == "processing_timeout"


def test_render_page_returns_a_png(tmp_path: Path) -> None:
    image = render_page(read("golden/charterparty-v1.pdf"), 1, LIMITS)

    assert image.startswith(b"\x89PNG")


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_a_rotated_page_keeps_paragraph_boxes_on_their_words(rotation: int) -> None:
    with pymupdf.open() as document:
        page = document.new_page(width=600, height=800)
        page.insert_text((60, 80), "Time allowed for discharge is 36 running hours.")
        page.set_rotation(rotation)
        data = document.tobytes()

    _, paragraphs = extract_paragraphs(data, LIMITS)
    image = pymupdf.Pixmap(render_page(data, 1, LIMITS))

    box = paragraphs[0]
    dark = [
        (x / image.width, y / image.height)
        for y in range(0, image.height, 3)
        for x in range(0, image.width, 3)
        if sum(image.pixel(x, y)) < 300
    ]
    assert dark
    margin = 0.02
    assert all(
        box.x0 - margin <= x <= box.x1 + margin and box.y0 - margin <= y <= box.y1 + margin
        for x, y in dark
    )


def test_the_same_file_is_read_once_and_a_failure_is_tried_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[str] = []
    run = subprocess.run

    def counted(arguments: list[str], **options: Any) -> subprocess.CompletedProcess[bytes]:
        commands.append(arguments[3])
        return run(arguments, **options)

    monkeypatch.setattr(subprocess, "run", counted)
    limits = PdfLimits(max_pages=7, timeout_seconds=20)

    first = extract_paragraphs(read("golden/sales-agreement-v1.pdf"), limits)
    first[1].clear()
    _, paragraphs = extract_paragraphs(read("golden/sales-agreement-v1.pdf"), limits)
    assert paragraphs, "changing one answer must not change the next"
    for _ in range(2):
        render_page(read("golden/sales-agreement-v1.pdf"), 1, limits)
        with pytest.raises(PdfRejectedError):
            extract_paragraphs(b"not a pdf", limits)

    assert commands == ["extract", "render", "extract", "extract"]
