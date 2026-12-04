"""Bounded, optional native PDF text acquisition. No rendering or OCR."""

import asyncio
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
from threading import BoundedSemaphore

from pypdf import PdfReader, apply_configuration

from report_upload import MAX_FILE_BYTES, _inspect_pdf_pages

MAX_TEXT_PAGES = 24
MAX_PAGE_STREAM_BYTES = 192 * 1024
MAX_TEXT_CHARS = 64_000
MAX_PAGE_OPERATIONS = 4_000
TEXT_SECONDS = 2.0
_text_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="scanora-pdf-text")
_text_slots = BoundedSemaphore(2)
_SIMPLE_OPERATORS = {b"BT", b"ET", b"Tf", b"Td", b"TD", b"T*", b"TL", b"Tm", b"Tj", b"g", b"rg", b"q", b"Q", b"cm"}
_STANDARD_FONTS = {
    "/Helvetica", "/Helvetica-Bold", "/Helvetica-Oblique", "/Helvetica-BoldOblique",
    "/Times-Roman", "/Times-Bold", "/Times-Italic", "/Times-BoldItalic",
    "/Courier", "/Courier-Bold", "/Courier-Oblique", "/Courier-BoldOblique",
}


@dataclass(frozen=True)
class PageText:
    page: int
    text: str


@dataclass(frozen=True)
class DocumentText:
    pages: tuple[PageText, ...] = ()
    reason: str | None = None
    complete: bool = True
    page_count: int | None = None


def _text_from_page(page) -> str:
    # External objects, clipping, alternate layers and rendering modes can
    # make extracted text differ materially from what a reader sees.
    if page.rotation or "/Annots" in page:
        raise ValueError("unsupported_text_structure")
    stream = page.get_contents()
    if stream is None:
        return ""
    if len(stream.get_data()) > MAX_PAGE_STREAM_BYTES:
        raise ValueError("text_inspection_limit")
    operations = stream.operations
    if len(operations) > MAX_PAGE_OPERATIONS:
        raise ValueError("text_inspection_limit")
    operators = {operator for _, operator in operations}
    if not operators & {b"Tj", b"TJ", b"'", b'"'}:
        return ""
    if not operators <= _SIMPLE_OPERATORS:
        raise ValueError("unsupported_text_structure")
    resources = page.get("/Resources")
    fonts = resources.get_object().get("/Font") if resources else None
    if not fonts or any(
        (font := reference.get_object()).get("/Subtype") != "/Type1"
        or font.get("/BaseFont") not in _STANDARD_FONTS
        or font.get("/Encoding") not in {None, "/WinAnsiEncoding", "/MacRomanEncoding", "/StandardEncoding"}
        or any(key in font for key in ("/ToUnicode", "/FontDescriptor", "/Widths", "/Differences"))
        for reference in fonts.get_object().values()
    ):
        raise ValueError("unsupported_text_structure")

    x0, y0, x1, y1 = map(float, page.cropbox)
    boxes = []
    font_size = 0.0
    fonts_at_save = []

    def check_operator(operator, args, matrix, text_matrix):
        nonlocal font_size
        if operator == b"q":
            fonts_at_save.append(font_size)
        elif operator == b"Q":
            if not fonts_at_save:
                raise ValueError("unsupported_text_structure")
            font_size = fonts_at_save.pop()
        if operator == b"Tf":
            font_size = float(args[1])
            if not 5 <= font_size <= 36:
                raise ValueError("unsupported_text_structure")
        if ((operator == b"cm" and list(args) != [1, 0, 0, 1, 0, 0])
                or (operator == b"Tm" and list(args[:4]) != [1, 0, 0, 1])
                or (operator in {b"g", b"rg"} and any(not 0 <= float(value) <= 0.55 for value in args))):
            raise ValueError("unsupported_text_structure")
        if operator != b"Tj" or not args[0]:
            return
        if not font_size or len(boxes) >= 384:
            raise ValueError("text_inspection_limit")
        x, y = map(float, text_matrix[4:6])
        end = x + font_size * len(args[0]) * 1.1
        if not (all(map(math.isfinite, (x, y, end))) and x0 <= x <= end <= x1
                and y0 <= y - font_size * 0.3 and y + font_size * 1.1 <= y1):
            raise ValueError("unsupported_text_structure")
        if any(abs(y - other_y) < min(font_size, other_size) * 0.65 and x < other_end and other_x < end
               for other_x, other_y, other_end, other_size in boxes):
            raise ValueError("unsupported_text_structure")
        boxes.append((x, y, end, font_size))

    return page.extract_text(visitor_operand_before=check_operator)


def acquire_text(content: bytes, mime_type: str) -> DocumentText:
    if mime_type != "application/pdf":
        return DocumentText(reason="image_no_ocr")
    if len(content) > MAX_FILE_BYTES:
        return DocumentText(reason="text_inspection_limit", complete=False)

    deadline = time.monotonic() + TEXT_SECONDS
    pages = []
    remaining = MAX_TEXT_CHARS
    reason = None
    try:
        with apply_configuration(
            maximum_declared_stream_length=MAX_FILE_BYTES,
            zlib_maximum_output_length=MAX_PAGE_STREAM_BYTES,
            lzw_maximum_output_length=MAX_PAGE_STREAM_BYTES,
            run_length_maximum_output_length=MAX_PAGE_STREAM_BYTES,
            array_based_stream_maximum_output_length=MAX_PAGE_STREAM_BYTES,
            stream_decoding_work_maximum_length=2 * MAX_PAGE_STREAM_BYTES,
            jbig2dec_binary=None,
        ), PdfReader(BytesIO(content), strict=True) as pdf:
            if pdf.is_encrypted:
                return DocumentText(reason="encrypted_pdf", complete=False)
            if _inspect_pdf_pages(pdf):
                return DocumentText(reason="invalid_pdf_text", complete=False)
            if "/OCProperties" in pdf.root_object:
                return DocumentText(reason="unsupported_text_structure", complete=False)
            count = len(pdf.pages)
            if count > MAX_TEXT_PAGES:
                reason = "text_inspection_limit"
            for index in range(min(count, MAX_TEXT_PAGES)):
                if time.monotonic() >= deadline:
                    reason = "text_inspection_limit"
                    break
                try:
                    raw = _text_from_page(pdf.pages[index])
                except ValueError as error:
                    reported_reason = str(error)
                    reason = reported_reason if reported_reason in {"text_inspection_limit", "unsupported_text_structure"} else "invalid_pdf_text"
                    continue
                except Exception:
                    reason = "invalid_pdf_text"
                    continue
                if len(raw) > remaining:
                    reason = "text_inspection_limit"
                    break
                if raw.strip():
                    pages.append(PageText(index + 1, raw))
                    remaining -= len(raw)
    except Exception:
        return DocumentText(reason="invalid_pdf_text", complete=False)
    return DocumentText(tuple(pages), reason or (None if pages else "no_native_text"), reason is None, count)


async def acquire_report_text(content: bytes, mime_type: str) -> DocumentText:
    if mime_type != "application/pdf":
        return DocumentText(reason="image_no_ocr")
    if not _text_slots.acquire(blocking=False):
        return DocumentText(reason="text_inspection_busy", complete=False)
    try:
        job = _text_pool.submit(acquire_text, content, mime_type)
    except BaseException:
        _text_slots.release()
        raise
    job.add_done_callback(lambda _: _text_slots.release())
    try:
        async with asyncio.timeout(TEXT_SECONDS + 1):
            return await asyncio.wrap_future(job)
    except TimeoutError:
        return DocumentText(reason="text_inspection_limit", complete=False)
