"""Extract text from PDF, PPTX, DOCX and TXT while keeping page/slide numbers."""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation

VIRTUAL_PAGE_CHARS = 2500  # DOCX/TXT have no real pages, so we make "sections"


class ParseError(Exception):
    """The file could not be read."""


@dataclass
class Page:
    number: int
    text: str
    label: str  # "Page 3", "Slide 5", "Section 2", "Part 1"
    section: str = ""  # heading / slide title this page belongs to


@dataclass
class ParsedDocument:
    pages: list[Page]
    unit: str
    total_units: int

    @property
    def topics(self) -> list[str]:
        seen: list[str] = []
        for page in self.pages:
            if page.section and page.section not in seen:
                seen.append(page.section)
        return seen


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------- PDF
def _is_heading(text: str, size: float, body_size: float) -> bool:
    return (
        body_size > 0
        and size >= body_size * 1.15
        and 3 <= len(text) <= 90
        and any(ch.isalpha() for ch in text)
    )


def _parse_pdf(path: Path) -> ParsedDocument:
    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        raise ParseError(f"Could not open the PDF: {exc}")

    raw_pages: list[tuple[int, str, list[tuple[str, float]]]] = []
    sizes: Counter = Counter()
    try:
        if doc.needs_pass:
            raise ParseError("This PDF is password protected.")
        total = len(doc)
        for index, page in enumerate(doc, start=1):
            data = page.get_text("dict")
            block_texts: list[str] = []
            lines_info: list[tuple[str, float]] = []
            for block in data.get("blocks", []):
                if block.get("type") != 0:
                    continue
                parts: list[str] = []
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    text = "".join(s.get("text", "") for s in spans).strip()
                    if not text:
                        continue
                    size = round(max(s.get("size", 0) for s in spans), 1)
                    sizes[size] += len(text)
                    lines_info.append((text, size))
                    parts.append(text)
                if parts:
                    block_texts.append(" ".join(parts))
            raw_pages.append((index, "\n\n".join(block_texts), lines_info))
    except ParseError:
        raise
    except Exception as exc:
        raise ParseError(f"Could not read the PDF: {exc}")
    finally:
        doc.close()

    body_size = sizes.most_common(1)[0][0] if sizes else 0
    pages: list[Page] = []
    current_section = ""
    for index, text, lines_info in raw_pages:
        text = clean_text(text)
        if not text:
            continue
        heading = next(
            (t for t, sz in lines_info if _is_heading(t, sz, body_size)), ""
        )
        if heading:
            current_section = heading
        pages.append(Page(index, text, f"Page {index}", current_section))

    if not pages:
        raise ParseError(
            "No readable text found. This may be a scanned PDF (images only); "
            "OCR is not supported."
        )
    return ParsedDocument(pages, "Page", total)


# --------------------------------------------------------------- PPTX
def _iter_shapes(shapes):
    for shape in shapes:
        if hasattr(shape, "shapes"):  # group shape
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _shape_text(shape) -> list[str]:
    out: list[str] = []
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for para in shape.text_frame.paragraphs:
            line = "".join(run.text for run in para.runs).strip() or para.text.strip()
            if line:
                out.append(line)
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                out.append(" | ".join(cells))
    return out


def _parse_pptx(path: Path) -> ParsedDocument:
    try:
        prs = Presentation(str(path))
    except Exception as exc:
        raise ParseError(f"Could not open the PowerPoint file: {exc}")

    pages: list[Page] = []
    current_section = ""
    total = 0
    for index, slide in enumerate(prs.slides, start=1):
        total = index
        lines: list[str] = []
        for shape in _iter_shapes(slide.shapes):
            lines.extend(_shape_text(shape))

        title = ""
        try:
            if slide.shapes.title is not None:
                title = slide.shapes.title.text.strip()
        except Exception:
            title = ""
        if not title and lines and len(lines[0]) <= 90:
            title = lines[0]

        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    lines.append(f"Speaker notes: {notes}")
        except Exception:
            pass

        text = clean_text("\n".join(lines))
        if not text:
            continue
        if title:
            current_section = title
        pages.append(Page(index, text, f"Slide {index}", current_section))

    if not pages:
        raise ParseError("No readable text found in this presentation.")
    return ParsedDocument(pages, "Slide", total)


# --------------------------------------------------- DOCX / TXT helpers
def _paginate(blocks: list[tuple[str, bool]], unit: str) -> list[Page]:
    """Group (text, is_heading) blocks into virtual pages.

    A new page starts at every heading that follows body text, and whenever a
    page grows past ~2500 characters. Each page therefore belongs to exactly
    one heading, which keeps topics and retrieval accurate.
    """
    pages: list[Page] = []
    buf: list[str] = []
    size = 0
    has_body = False
    first_heading = ""
    start_section = ""
    current = ""

    def flush() -> None:
        nonlocal buf, size, has_body, first_heading, start_section
        if buf:
            number = len(pages) + 1
            pages.append(
                Page(
                    number,
                    clean_text("\n\n".join(buf)),
                    f"{unit} {number}",
                    first_heading or start_section,
                )
            )
        buf = []
        size = 0
        has_body = False
        first_heading = ""
        start_section = current

    for text, is_heading in blocks:
        if buf and (size + len(text) > VIRTUAL_PAGE_CHARS or (is_heading and has_body)):
            flush()
        if is_heading:
            heading = text[:90]
            if not first_heading:
                first_heading = heading
            current = heading
        else:
            has_body = True
        buf.append(text)
        size += len(text)
    flush()
    return pages


def _parse_docx(path: Path) -> ParsedDocument:
    try:
        doc = DocxDocument(str(path))
    except Exception as exc:
        raise ParseError(f"Could not open the Word file: {exc}")

    blocks: list[tuple[str, bool]] = []
    try:
        for child in doc.element.body.iterchildren():
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                para = Paragraph(child, doc)
                text = para.text.strip()
                if not text:
                    continue
                style = (para.style.name if para.style is not None else "") or ""
                style = style.lower()
                blocks.append((text, style.startswith("heading") or style == "title"))
            elif tag == "tbl":
                table = Table(child, doc)
                for row in table.rows:
                    texts: list[str] = []
                    for cell in row.cells:
                        value = cell.text.strip()
                        if value and (not texts or texts[-1] != value):
                            texts.append(value)
                    if texts:
                        blocks.append((" | ".join(texts), False))
    except Exception as exc:
        raise ParseError(f"Could not read the Word file: {exc}")

    pages = _paginate(blocks, "Section")
    if not pages:
        raise ParseError("No readable text found in this document.")
    return ParsedDocument(pages, "Section", len(pages))


_HEADING_WORDS = re.compile(
    r"^(chapter|unit|module|section|topic|lesson|part)\s+[\w.]+", re.IGNORECASE
)


def _looks_like_heading(paragraph: str) -> bool:
    if "\n" in paragraph or len(paragraph) > 90:
        return False
    if paragraph.startswith("#"):
        return True
    if _HEADING_WORDS.match(paragraph):
        return True
    return len(paragraph) <= 60 and paragraph.isupper() and any(c.isalpha() for c in paragraph)


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _parse_txt(path: Path) -> ParsedDocument:
    try:
        text = _decode(path.read_bytes())
    except OSError as exc:
        raise ParseError(f"Could not read the text file: {exc}")

    blocks: list[tuple[str, bool]] = []
    for paragraph in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        is_heading = _looks_like_heading(paragraph)
        if is_heading:
            paragraph = paragraph.lstrip("#").strip()
        blocks.append((paragraph, is_heading))

    pages = _paginate(blocks, "Part")
    if not pages:
        raise ParseError("The text file is empty.")
    return ParsedDocument(pages, "Part", len(pages))


# ------------------------------------------------------------- public
def parse_document(path: Path, file_type: str) -> ParsedDocument:
    parsers = {
        "pdf": _parse_pdf,
        "pptx": _parse_pptx,
        "docx": _parse_docx,
        "txt": _parse_txt,
    }
    parser = parsers.get(file_type)
    if parser is None:
        raise ParseError(f"Unsupported file type: {file_type}")
    return parser(path)