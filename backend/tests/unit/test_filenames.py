import pytest

from app.services.documents import safe_filename


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("sale.pdf", "sale.pdf"),
        ("..\\..\\etc/passwd\x00.pdf", "passwd.pdf"),
        ("C:\\Users\\a\\contract.pdf", "contract.pdf"),
        ("../..", "document.pdf"),
        ("", "document.pdf"),
        ("x" * 300 + ".pdf", "x" * 156 + ".pdf"),
    ],
)
def test_only_a_plain_display_name_survives(given: str, expected: str) -> None:
    assert safe_filename(given) == expected
