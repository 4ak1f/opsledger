"""Show a finding on the original: the page as a picture, with the position of every line."""

import io
from typing import Any

import pdfplumber
from PIL import Image

from . import isolate
from .reader import (
    IMAGE_SUFFIXES,
    OCR_DPI,
    ExtractError,
    Row,
    pictures,
    read_rows,
    resolution,
    scaled,
    upright,
)

DPI = 110


def _draw(data: bytes, page: int) -> Image.Image | None:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if not 1 <= page <= len(pdf.pages):
            return None
        found = pdf.pages[page - 1]
        dpi = min(DPI, resolution(found.width, found.height))
        image: Image.Image = found.to_image(resolution=dpi).original
        return image


def _pdf_sizes(data: bytes) -> dict[int, tuple[float, float]]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return {n: (float(p.width), float(p.height)) for n, p in enumerate(pdf.pages, start=1)}


def picture(name: str, data: bytes, page: int) -> bytes | None:
    """A PNG of one page, or None for plain text, which is shown as text."""
    lower = name.lower()
    image: Image.Image
    if lower.endswith(".pdf"):
        try:
            drawn = isolate.run(_draw, data, page)
        except isolate.Failed:
            return None
        if drawn is None:
            return None
        image = drawn
    elif lower.endswith(IMAGE_SUFFIXES):
        found = pictures(name, data)
        if not 1 <= page <= len(found):
            return None
        image = upright(scaled(found[page - 1]))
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
        try:
            found_sizes: dict[int, tuple[float, float]] = isolate.run(_pdf_sizes, data)
        except isolate.Failed:
            return {}
        return found_sizes
    if lower.endswith(IMAGE_SUFFIXES):
        sizes = {}
        for number, found in enumerate(pictures(name, data), start=1):
            image = upright(scaled(found))  # word positions are in points at the reading resolution
            sizes[number] = (image.width * 72 / OCR_DPI, image.height * 72 / OCR_DPI)
        return sizes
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
