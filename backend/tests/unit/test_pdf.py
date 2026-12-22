"""PDF intake against the real fixture files, through the real worker process."""

from pathlib import Path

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
