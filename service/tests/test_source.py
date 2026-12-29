import io
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from PIL import Image
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas

from editable_pdf.errors import Refused
from editable_pdf.source import draw_pages, open_source, parse_pages


def pdf(pages: int = 1, size: tuple[float, float] = (300, 400), password: str = "") -> bytes:
    made = io.BytesIO()
    canvas = Canvas(made, pagesize=size, encrypt=StandardEncryption(password) if password else None)
    for number in range(1, pages + 1):
        canvas.drawString(50, 200, f"Page {number}")
        canvas.showPage()
    canvas.save()
    return made.getvalue()


@pytest.mark.parametrize(
    ("text", "pages"), [("", [1, 2, 3, 4, 5]), ("2", [2]), ("1-3, 5", [1, 2, 3, 5]), ("5,1 - 2,2", [1, 2, 5])]
)
def test_pages(text: str, pages: list[int]) -> None:
    assert parse_pages(text, 5) == pages


@pytest.mark.parametrize("text", ["0", "6", "3-1", "a", "1;2", "1-", "-2", ",", "1-99999999999"])
def test_pages_that_do_not_exist(text: str) -> None:
    with pytest.raises(Refused):
        parse_pages(text, 5)


def test_only_the_chosen_pages_are_kept() -> None:
    source = open_source(pdf(5), "2, 4-5", 10)
    texts = [page.get_textpage().get_text_range() for page in pdfium.PdfDocument(source.pdf)]
    assert source.pages == 3 and texts == ["Page 2", "Page 4", "Page 5"]


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (pdf(3), "Choose up to 2 pages"),
        (pdf(password="secret"), "password"),
        (b"%PDF-1.7 and nothing more", "damaged"),
        (b"hello", "Choose a PDF"),
        (b"", "Choose a PDF"),
        (pdf(size=(9000, 9000)), "too large"),
    ],
)
def test_refused(data: bytes, why: str) -> None:
    with pytest.raises(Refused, match=why):
        open_source(data, "", 2)


def test_more_pages_are_fine_when_few_are_chosen() -> None:
    assert open_source(pdf(9), "8-9", 2).pages == 2


def test_a_photo_becomes_a_sheet_that_stands_upright() -> None:
    made = io.BytesIO()
    turned = Image.Exif()
    turned[0x0112] = 6  # the camera was held on its side
    Image.new("RGB", (1600, 1200), "white").save(made, "JPEG", exif=turned)
    page = pdfium.PdfDocument(open_source(made.getvalue(), "", 1).pdf)[0]
    assert page.get_height() == pytest.approx(842, abs=2) and page.get_width() < page.get_height()


def test_a_clear_picture_gets_a_white_background() -> None:
    made = io.BytesIO()
    Image.new("RGBA", (200, 300), (0, 0, 0, 0)).save(made, "PNG")
    (drawn,) = draw_pages(open_source(made.getvalue(), "", 1).pdf)
    assert Image.open(io.BytesIO(drawn)).getpixel((50, 50)) == (255, 255, 255)


def test_previews(samples: Path) -> None:
    drawn = draw_pages((samples / "report.pdf").read_bytes())
    assert len(drawn) == 3 and Image.open(io.BytesIO(drawn[0])).width in (999, 1000, 1001)
