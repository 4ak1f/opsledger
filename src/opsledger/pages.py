"""Show a finding on the original: the page as a picture, with the position of every line."""

import io
from typing import Any

import pdfplumber
from PIL import Image

from .reader import IMAGE_FORMATS, ExtractError, Row, read_rows

DPI = 110


def picture(name: str, data: bytes, page: int) -> bytes | None:
    """A PNG of one page, or None for plain text, which is shown as text."""
    lower = name.lower()
    if lower.endswith(".pdf"):
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if not 1 <= page <= len(pdf.pages):
                return None
            image: Image.Image = pdf.pages[page - 1].to_image(resolution=DPI).original
    elif lower.endswith((".png", ".jpg", ".jpeg")) and page == 1:
        image = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
        image.thumbnail((1400, 2000))
    else:
        return None
    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG")
    return out.getvalue()


def _page_sizes(name: str, data: bytes) -> dict[int, tuple[float, float]]:
    """Width and height of each page in the units that word positions use."""
    lower = name.lower()
    if lower.endswith(".pdf"):
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return {n: (float(p.width), float(p.height)) for n, p in enumerate(pdf.pages, start=1)}
    if lower.endswith((".png", ".jpg", ".jpeg")):
        image = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
        width = 8.27 * 72  # photographs are read as if A4 wide
        return {1: (width, width * image.height / image.width)}
    return {}


def _box(row: Row, size: tuple[float, float]) -> list[float] | None:
    """Left, top, width, height as fractions of the page."""
    if not row.words:
        return None
    left, right = min(w.x0 for w in row.words), max(w.x1 for w in row.words)
    top, bottom = min(w.top for w in row.words), max(w.bottom for w in row.words)
    width, height = size
    return [left / width, top / height, (right - left) / width, (bottom - top) / height]


def lines(name: str, data: bytes) -> list[dict[str, Any]]:
    try:
        rows = read_rows(name, data)
    except ExtractError:
        return []
    sizes = _page_sizes(name, data)
    return [
        {"page": r.page, "line": r.line, "text": r.text,
         "box": _box(r, sizes[r.page]) if r.page in sizes else None}
        for r in rows
    ]
