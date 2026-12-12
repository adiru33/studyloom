import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from docx import Document as WordDocument
from docx.text.paragraph import Paragraph
from pptx import Presentation
from pypdf import PdfReader

from app.config import settings

FILE_TYPES = frozenset({"pdf", "docx", "pptx", "txt"})
OFFICE_PARTS = {"docx": "word/document.xml", "pptx": "ppt/presentation.xml"}
OFFICE_MAX_EXPANDED = 120 * 1024 * 1024


class InvalidDocument(ValueError):
    pass


@dataclass(frozen=True)
class Unit:
    text: str
    page: int | None = None
    section: str | None = None


def validate_file(path: Path, file_type: str):
    with path.open("rb") as file:
        header = file.read(1024)
    if file_type == "pdf":
        if not header.lstrip().startswith(b"%PDF-"):
            raise InvalidDocument("The file does not have a valid PDF signature.")
    elif file_type in OFFICE_PARTS:
        try:
            with ZipFile(path) as archive:
                members = archive.infolist()
                if (
                    len(members) > 5000
                    or sum(part.file_size for part in members) > OFFICE_MAX_EXPANDED
                    or any(part.flag_bits & 1 for part in members)
                    or OFFICE_PARTS[file_type] not in archive.namelist()
                    or "[Content_Types].xml" not in archive.namelist()
                ):
                    raise InvalidDocument("This Office file is invalid, encrypted, or too large.")
        except BadZipFile:
            raise InvalidDocument("The Office file is damaged.") from None
    else:
        try:
            text = path.read_text(encoding="utf-8-sig")
            if "\x00" in text or not text.strip():
                raise ValueError
        except (UnicodeError, ValueError):
            raise InvalidDocument("Upload a nonempty UTF-8 text file.") from None


def pdf_units(
    path: Path,
    meta: dict,
    ocr: Callable[[Path, int], str] | None = None,
) -> Iterator[Unit]:
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise InvalidDocument("Remove the PDF password before uploading.")
    meta["pages"] = len(reader.pages)
    if meta["pages"] > settings().max_document_units:
        raise InvalidDocument("The PDF exceeds the configured page limit.")
    if reader.metadata:
        for key in ("title", "author"):
            if value := getattr(reader.metadata, key, None):
                meta[key] = str(value)[:180]

    def headings(items, depth=0):
        if depth > 12:
            return
        for item in items:
            if isinstance(item, list):
                yield from headings(item, depth + 1)
            else:
                page = reader.get_destination_page_number(item)
                if page is not None and page >= 0:
                    yield page + 1, item.title

    outline = dict(headings(reader.outline))
    section = None
    for index, page in enumerate(reader.pages, 1):
        section = outline.get(index, section)
        text = page.extract_text()
        if not text.strip() and ocr is not None:
            text = ocr(path, index)
        yield Unit(text, index, section)


def word_units(path: Path, meta: dict) -> Iterator[Unit]:
    book = WordDocument(path)
    if book.core_properties.title:
        meta["title"] = book.core_properties.title[:180]
    if book.core_properties.author:
        meta["author"] = book.core_properties.author[:180]
    heading = None
    paragraphs: list[str] = []
    for block in book.iter_inner_content():
        if isinstance(block, Paragraph):
            style = block.style.name if block.style else ""
            if style.startswith("Heading") and block.text.strip():
                if paragraphs:
                    yield Unit("\n\n".join(paragraphs), section=heading)
                heading, paragraphs = block.text.strip(), []
            if block.text.strip():
                paragraphs.append(block.text)
        else:
            for row in block.rows:
                paragraphs.append(" | ".join(cell.text for cell in row.cells))
    if paragraphs:
        yield Unit("\n\n".join(paragraphs), section=heading)


def slide_units(path: Path, meta: dict) -> Iterator[Unit]:
    slides = Presentation(path)
    meta["slides"] = len(slides.slides)
    if meta["slides"] > settings().max_document_units:
        raise InvalidDocument("The presentation exceeds the configured slide limit.")
    if slides.core_properties.title:
        meta["title"] = slides.core_properties.title[:180]

    def text_from(shapes):
        for shape in shapes:
            if shape.has_text_frame:
                yield shape.text
            elif shape.has_table:
                for row in shape.table.rows:
                    yield " | ".join(cell.text for cell in row.cells)
            elif hasattr(shape, "shapes"):
                yield from text_from(shape.shapes)

    for number, slide in enumerate(slides.slides, 1):
        title = slide.shapes.title
        yield Unit("\n".join(text_from(slide.shapes)), number, title.text if title else None)


def plain_units(path: Path) -> Iterator[Unit]:
    section = None
    paragraphs: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if match := re.match(r"^#{1,6}\s+(.+)$", line):
            if paragraphs:
                yield Unit("\n".join(paragraphs), section=section)
            section, paragraphs = match[1], []
        paragraphs.append(line)
    if paragraphs:
        yield Unit("\n".join(paragraphs), section=section)


def extract(
    path: Path,
    file_type: str,
    ocr: Callable[[Path, int], str] | None = None,
) -> tuple[list[Unit], dict]:
    meta: dict = {}
    if file_type == "pdf":
        units = pdf_units(path, meta, ocr)
    elif file_type == "docx":
        units = word_units(path, meta)
    elif file_type == "pptx":
        units = slide_units(path, meta)
    else:
        units = plain_units(path)
    result = []
    total = 0
    cfg = settings()
    try:
        for index, unit in enumerate(units):
            if index >= cfg.max_document_units:
                raise InvalidDocument("The document exceeds the configured section limit.")
            text = unit.text.replace("\x00", "").strip()
            if not text:
                continue
            total += len(text)
            if total > cfg.max_document_chars:
                raise InvalidDocument("The document exceeds the extracted text limit.")
            section = unit.section.replace("\x00", "")[:200] if unit.section else None
            result.append(Unit(text, unit.page, section))
    except InvalidDocument:
        raise
    except Exception as exc:
        raise InvalidDocument(
            "The file could not be read. Verify the format and try again."
        ) from exc
    if not result:
        raise InvalidDocument("No text was found. For scanned PDFs, upload an OCR-processed copy.")
    return result, {**meta, "characters": total}
