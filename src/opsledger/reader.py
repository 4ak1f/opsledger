"""Turn a file into rows of words. PDFs and scans keep horizontal positions; plain text does not."""

import io
import os
import shutil
from dataclasses import dataclass
from typing import Any

import pdfplumber
import pytesseract
from PIL import Image

MAX_PAGES = 20
IMAGE_FORMATS = ("PNG", "JPEG")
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


def _pdf(data: bytes) -> list[Row]:
    rows: list[Row] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise ExtractError(f"More than {MAX_PAGES} pages")
        for number, page in enumerate(pdf.pages, start=1):
            # Some PDFs fake bold by printing each letter twice.
            found = page.dedupe_chars().extract_words(x_tolerance=1.5)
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
                rows += _ocr(number, page.to_image(resolution=OCR_DPI).original)
    return rows


def read_rows(name: str, data: bytes) -> list[Row]:
    lower = name.lower()
    try:
        if lower.endswith(".pdf"):
            return _pdf(data)
        if lower.endswith((".png", ".jpg", ".jpeg")):
            picture: Image.Image = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
            # Treat a photographed page as A4 width, so distances mean the same as in a PDF.
            width = int(8.27 * OCR_DPI)
            image = picture.convert("L").resize((width, round(picture.height * width / picture.width)))
            return _ocr(1, image)
    except ExtractError:
        raise
    except Exception as error:
        raise ExtractError(f"{name}: not a readable PDF or image") from error
    try:
        pages = data.decode("utf-8").split("\f")
    except UnicodeDecodeError as error:
        raise ExtractError(f"{name}: only PDF, PNG, JPEG and UTF-8 text are supported") from error
    return [
        Row(page, line, " ".join(raw.split()))
        for page, text in enumerate(pages, start=1)
        for line, raw in enumerate(text.splitlines(), start=1)
    ]
