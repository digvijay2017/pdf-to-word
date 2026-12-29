import io
import zipfile

from ..blocks import Document
from ..errors import Refused


def write_pictures(document: Document) -> bytes:
    pictures = document.pictures()
    if not pictures:
        raise Refused("No pictures were found in this document")
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as zipped:  # a PNG is compressed already
        for number, picture in enumerate(pictures, 1):
            zipped.writestr(f"picture-{number}-page-{picture.page}.png", picture.png)
    return made.getvalue()
