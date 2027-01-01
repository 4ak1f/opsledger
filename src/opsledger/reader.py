"""Turn a file into rows of words. PDFs and scans keep horizontal positions; plain text does not."""

import codecs
import csv
import hashlib
import io
import os
import shutil
from dataclasses import dataclass
from typing import Any

import pdfplumber
import pytesseract
from PIL import Image, ImageOps

from . import isolate

MAX_PAGES = 20
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")
# Only the decoder that matches the name is used. PNG and JPEG are often mislabelled as each other.
DECODERS = {".tif": ("TIFF",), ".tiff": ("TIFF",), ".webp": ("WEBP",), ".bmp": ("BMP",)}
MAX_PIXELS = 50_000_000  # as stored in the file
MAX_SCALED_PIXELS = 30_000_000  # as handed to OCR, about three A4 pages at 300 dpi
MIN_SCALED_WIDTH = 300
TRIAL_SIZE = 1400  # longest side of the copy used to find which way up a page is
OCR_DPI = 300
# Tesseract language codes, for example "eng+hin". More languages read more, but slower.
OCR_LANGUAGES = os.environ.get("OPSLEDGER_OCR_LANGUAGES", "eng")


def find_tesseract() -> str | None:
    """Look on PATH, then in the folders the Windows installer uses."""
    if found := shutil.which("tesseract"):
        return found
    for variable in ("PROGRAMFILES", "LOCALAPPDATA"):
        for folder in ("Tesseract-OCR", "Programs/Tesseract-OCR"):
            path = os.path.join(os.environ.get(variable, ""), folder, "tesseract.exe")
            if os.environ.get(variable) and os.path.isfile(path):
                return path
    return None


if _tesseract := find_tesseract():
    pytesseract.pytesseract.tesseract_cmd = _tesseract


class ExtractError(ValueError):
    """The document could not be understood; nothing is guessed."""


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float = 0
    bottom: float = 0


@dataclass(frozen=True)
class Row:
    page: int
    line: int
    text: str
    words: tuple[Word, ...] = ()


def _rows(page: int, boxes: list[tuple[float, float, Word]]) -> list[Row]:
    """Group (middle, height, word) boxes that sit on the same visual line."""
    groups: list[list[tuple[float, float, Word]]] = []
    for box in sorted(boxes, key=lambda b: b[0]):
        if groups and abs(box[0] - groups[-1][0][0]) <= max(box[1], groups[-1][0][1]) * 0.5:
            groups[-1].append(box)
        else:
            groups.append([box])
    rows = []
    for number, group in enumerate(groups, start=1):
        words = tuple(sorted((b[2] for b in group), key=lambda w: w.x0))
        rows.append(Row(page, number, " ".join(w.text for w in words), words))
    return rows


def pictures(name: str, data: bytes) -> list[Image.Image]:
    """Every page of a picture file, grey, the right way up as far as the file says, on white."""
    formats = DECODERS.get(os.path.splitext(name.lower())[1], ("PNG", "JPEG"))
    source = Image.open(io.BytesIO(data), formats=formats)
    if source.width * source.height > MAX_PIXELS:
        raise ExtractError(f"Picture is larger than {MAX_PIXELS // 1_000_000} million pixels")
    count = getattr(source, "n_frames", 1) if source.format == "TIFF" else 1
    if count > MAX_PAGES:
        raise ExtractError(f"More than {MAX_PAGES} pages")
    found = []
    for index in range(count):
        source.seek(index)
        if source.width * source.height > MAX_PIXELS:
            raise ExtractError(f"Picture is larger than {MAX_PIXELS // 1_000_000} million pixels")
        image: Image.Image = ImageOps.exif_transpose(source)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
        found.append(image.convert("L"))
    return found


def scaled(image: Image.Image) -> Image.Image:
    """Treat a photographed page as A4 width, so distances mean the same as in a PDF.

    A very long picture is read narrower, so that it cannot use up the memory.
    """
    ratio = image.height / image.width
    width = min(int(8.27 * OCR_DPI), int((MAX_SCALED_PIXELS / ratio) ** 0.5))
    if width < MIN_SCALED_WIDTH:
        raise ExtractError("Picture is too long and thin to read")
    return image.resize((width, max(1, round(width * ratio))))


_turns: dict[bytes, int] = {}  # reading a page twice to find which way up it is would be slow


def _confident_words(image: Image.Image) -> int:
    """How much of a page can be read this way up."""
    data = pytesseract.image_to_data(
        image, lang=OCR_LANGUAGES, config="--psm 4", output_type=pytesseract.Output.DICT, timeout=90
    )
    return sum(
        len(text.strip()) >= 3 and float(confidence) >= 70
        for text, confidence in zip(data["text"], data["conf"], strict=True)
    )


def upright(image: Image.Image) -> Image.Image:
    """Turn a page that was fed in sideways or upside down.

    A small copy is read all four ways, and the page is turned only if one way reads clearly more words
    than it does as it arrived. Tesseract's own orientation check was tried first and was wrong too often
    on real receipts.
    """
    key = hashlib.sha256(image.tobytes()).digest()
    if key not in _turns:
        small = image.copy()
        small.thumbnail((TRIAL_SIZE, TRIAL_SIZE))
        try:
            words = {
                turn: _confident_words(small.rotate(-turn, expand=True, fillcolor=255) if turn else small)
                for turn in (0, 90, 180, 270)
            }
        except pytesseract.TesseractNotFoundError as error:
            raise ExtractError("This is a scan. Install Tesseract to read it.") from error
        except (pytesseract.TesseractError, RuntimeError):
            words = {0: 0}
        best = max(words, key=lambda turn: words[turn])
        _turns[key] = best if words[best] >= 5 and words[best] > 1.5 * words[0] else 0
    return image.rotate(-_turns[key], expand=True, fillcolor=255) if _turns[key] else image


def _decode(data: bytes) -> str:
    """Text as Windows programs save it: UTF-8 with or without a mark, UTF-16, or Windows-1252."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if not any(c < " " and c not in "\t\r\n\f\v\x1a" for c in text):
            return text
    raise UnicodeError


def _csv(text: str) -> list[Row]:
    """One row per record, with each cell placed in its own column."""
    first = text[:4096]
    delimiter = max(",;\t|", key=first.count)
    rows = []
    for number, record in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter), start=1):
        words = []
        for column, cell in enumerate(record):
            offset = column * 200.0
            for part in cell.split():
                width = min(len(part) * 4.0, 20.0)
                words.append(Word(part, offset, offset + width))
                offset += width + 1
        filled = [cell.strip() for cell in record if cell.strip()]
        # "PO Number,PO-77" is a label and its value, like "PO Number: PO-77" on paper.
        line = ": ".join(filled) if len(filled) == 2 else " ".join(w.text for w in words)
        rows.append(Row(1, number, line, tuple(words)))
    return rows


def _ocr(page: int, image: Any) -> list[Row]:
    try:
        data = pytesseract.image_to_data(
            image, lang=OCR_LANGUAGES, config="--psm 4", output_type=pytesseract.Output.DICT, timeout=90
        )
    except pytesseract.TesseractNotFoundError as error:
        raise ExtractError("This is a scan. Install Tesseract to read it.") from error
    except RuntimeError as error:
        raise ExtractError("OCR failed or took too long") from error
    points = 72 / OCR_DPI
    boxes = []
    for index, text in enumerate(data["text"]):
        if not text.strip() or float(data["conf"][index]) < 0:
            continue
        left, top = data["left"][index], data["top"][index]
        width, height = data["width"][index], data["height"][index]
        word = Word(
            text.strip(), left * points, (left + width) * points, top * points, (top + height) * points
        )
        boxes.append(((top + height / 2) * points, height * points, word))
    return _rows(page, boxes)


def resolution(width: float, height: float) -> int:
    """Dots per inch for OCR of a page of this size in points: 300, less if the page is vast."""
    area = max(width * height, 1) / 72**2
    return min(OCR_DPI, max(1, int((MAX_SCALED_PIXELS / area) ** 0.5)))


def _level(page: Any) -> Any:
    """Leave out sideways text such as a watermark, unless most of the page is written that way."""
    sideways = sum(not c["upright"] for c in page.chars)
    if not 0 < sideways < len(page.chars) / 2:
        return page
    return page.filter(lambda o: o.get("object_type") != "char" or o["upright"])


def _pdf(data: bytes) -> list[Row]:
    rows: list[Row] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise ExtractError(f"More than {MAX_PAGES} pages")
        for number, page in enumerate(pdf.pages, start=1):
            # Some PDFs fake bold by printing each letter twice.
            found = _level(page.dedupe_chars()).extract_words(x_tolerance=1.5)
            if found:
                boxes = [
                    (
                        (w["top"] + w["bottom"]) / 2,
                        w["bottom"] - w["top"],
                        Word(w["text"], w["x0"], w["x1"], w["top"], w["bottom"]),
                    )
                    for w in found
                ]
                rows += _rows(number, boxes)
            else:
                rows += _ocr(number, page.to_image(resolution=resolution(page.width, page.height)).original)
    return rows


def read_rows(name: str, data: bytes) -> list[Row]:
    lower = name.lower()
    try:
        if lower.endswith(".pdf"):
            rows: list[Row] = isolate.run(_pdf, data)
            return rows
        if lower.endswith(IMAGE_SUFFIXES):
            return [
                row for number, image in enumerate(pictures(name, data), start=1)
                for row in _ocr(number, upright(scaled(image)))
            ]
    except ExtractError:
        raise
    except isolate.Failed as error:
        raise ExtractError(f"{name}: this PDF could not be read, {error}") from error
    except Exception as error:
        raise ExtractError(f"{name}: not a readable PDF or image") from error
    try:
        text = _decode(data)
        if lower.endswith(".csv"):
            return _csv(text)
    except (UnicodeError, csv.Error) as error:
        raise ExtractError(
            f"{name}: only PDF, picture (PNG, JPEG, TIFF, WEBP, BMP), CSV and text files are read. "
            "Save a Word or Excel document as PDF first."
        ) from error
    pages = text.split("\f")
    return [
        Row(page, line, " ".join(raw.split()))
        for page, text in enumerate(pages, start=1)
        for line, raw in enumerate(text.splitlines(), start=1)
    ]
