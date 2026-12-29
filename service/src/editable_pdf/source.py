"""The file somebody sends: what it is, which pages are wanted, and what each page looks like."""

import io
import re
from dataclasses import dataclass

import pypdfium2 as pdfium
from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import Refused

A4_POINTS = 842
#: A page larger than A1 would need too much memory as a picture.
LONGEST_SIDE = 2400
MAX_PIXELS = 40_000_000
PREVIEW_WIDTH = 1000


@dataclass
class Source:
    pdf: bytes
    pages: int


def open_source(data: bytes, wanted: str, max_pages: int) -> Source:
    if b"%PDF-" not in data[:1024]:
        data, wanted = _picture_as_pdf(data), ""
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        if "password" in str(error).lower():
            raise Refused("This PDF is protected with a password. Remove the password first.") from None
        raise Refused("This PDF is damaged and cannot be opened") from None
    try:
        total = len(document)
        if not total:
            raise Refused("This PDF has no pages")
        chosen = parse_pages(wanted, total)
        if len(chosen) > max_pages:
            raise Refused(f"Choose up to {max_pages} pages, for example 1-{max_pages}. This would be {len(chosen)}.")
        for number in chosen:
            if max(document.get_page_size(number - 1)) > LONGEST_SIDE:
                raise Refused(f"Page {number} is too large. Pages up to size A1 can be read.")
        if len(chosen) == total:
            return Source(data, total)
        part = pdfium.PdfDocument.new()
        part.import_pages(document, [number - 1 for number in chosen])
        made = io.BytesIO()
        part.save(made)
        part.close()
        return Source(made.getvalue(), len(chosen))
    except pdfium.PdfiumError:
        raise Refused("This PDF is damaged and cannot be read") from None
    finally:
        document.close()


def parse_pages(text: str, total: int) -> list[int]:
    """'1-3, 7' as [1, 2, 3, 7]; nothing at all means every page."""
    if not text.strip():
        return list(range(1, total + 1))
    found: set[int] = set()
    for part in text.split(","):
        match = re.fullmatch(r"\s*(\d{1,6})\s*(?:-\s*(\d{1,6})\s*)?", part)
        if not match:
            raise Refused("Write the pages like this: 1-3, 7")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise Refused(
                f"This document has the pages 1 to {total}" if total > 1 else "This document has only one page"
            )
        found |= set(range(first, last + 1))
    return sorted(found)


def _picture_as_pdf(data: bytes) -> bytes:
    try:
        image: Image.Image = Image.open(io.BytesIO(data), formats=["PNG", "JPEG"])
        if image.width * image.height > MAX_PIXELS:
            raise Refused(f"Choose a picture of up to {MAX_PIXELS // 1_000_000} megapixels")
        image = ImageOps.exif_transpose(image)
        if image.mode not in ("L", "RGB"):
            clear = image.convert("RGBA")
            image = Image.new("RGB", clear.size, "white")
            image.paste(clear, mask=clear.getchannel("A"))
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise Refused("Choose a PDF, or a JPG or PNG picture of a page") from None
    made = io.BytesIO()
    # As large as a sheet of A4, whatever the camera says.
    image.save(made, "PDF", resolution=max(image.size) * 72 / A4_POINTS, quality=92)
    return made.getvalue()


def draw_pages(pdf: bytes) -> list[bytes]:
    document = pdfium.PdfDocument(pdf)
    made = []
    try:
        for page in document:
            drawn = page.render(scale=PREVIEW_WIDTH / max(1, page.get_width())).to_pil().convert("RGB")
            if drawn.height > 3 * PREVIEW_WIDTH:
                drawn.thumbnail((PREVIEW_WIDTH, 3 * PREVIEW_WIDTH))
            file = io.BytesIO()
            drawn.save(file, "JPEG", quality=80)
            made.append(file.getvalue())
    finally:
        document.close()
    return made
