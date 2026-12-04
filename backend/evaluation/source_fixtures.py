"""Generate PDF bytes for source-evidence fixtures without external tools."""

from io import BytesIO

from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject, DictionaryObject, NameObject,
)

MIME_TYPES = {"image": "image/png", "native": "application/pdf", "scanned": "application/pdf"}


def make_document(kind, pages=(), *, password=None):
    buffer = BytesIO()
    if kind in {"image", "scanned"}:
        image = Image.new("RGB", (480, 240), "white")
        drawing = ImageDraw.Draw(image)
        drawing.text((25, 24), "Synthetic fixture", fill="black")
        for index, line in enumerate((pages or ((),))[0]):
            drawing.text((25, 60 + 20 * index), line, fill="black")
        image.save(buffer, format="PDF" if kind == "scanned" else "PNG")
        return buffer.getvalue(), MIME_TYPES[kind]
    if kind != "native":
        raise ValueError("Unknown synthetic document kind")

    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
    }))
    for lines in pages:
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        text = ["BT /F1 8 Tf 48 742 Td 19 TL"]
        for raw in lines:
            encoded = raw.encode("cp1252").hex()
            text.append(f"<{encoded}> Tj T*")
        text.append("ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(text).encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if password:
        writer.encrypt(password)
    writer.write(buffer)
    return buffer.getvalue(), MIME_TYPES[kind]
