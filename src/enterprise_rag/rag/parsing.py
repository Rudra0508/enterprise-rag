# src/enterprise_rag/rag/parsing.py
"""Turn a stored file into text blocks, keeping page and heading for citations."""

from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table
from pypdf import PdfReader


class ParseError(Exception):
    """The file itself is the problem, so retrying will not help."""


@dataclass
class Block:
    text: str
    page: int | None = None  # only PDFs have real page numbers
    heading: str | None = None


def _parse_pdf(path: Path) -> list[Block]:
    reader = PdfReader(path)
    return [Block(page.extract_text() or "", page=n) for n, page in enumerate(reader.pages, 1)]


def _parse_docx(path: Path) -> list[Block]:
    blocks: list[Block] = []
    heading: str | None = None
    lines: list[str] = []

    def flush() -> None:
        if lines:
            blocks.append(Block("\n".join(lines), heading=heading))
            lines.clear()

    for item in DocxDocument(str(path)).iter_inner_content():  # paragraphs and tables in order
        if isinstance(item, Table):
            lines.extend(" | ".join(c.text.strip() for c in row.cells) for row in item.rows)
        elif item.style is not None and item.style.name.startswith("Heading"):
            flush()
            heading = item.text.strip() or heading
            lines.append(item.text)
        else:
            lines.append(item.text)
    flush()
    return blocks


def parse_file(path: Path, extension: str) -> list[Block]:
    try:
        if extension == ".pdf":
            blocks = _parse_pdf(path)
        elif extension == ".docx":
            blocks = _parse_docx(path)
        else:
            blocks = [Block(path.read_text(encoding="utf-8-sig"))]
    except Exception as exc:
        raise ParseError("The file could not be read. It may be damaged or locked.") from exc

    blocks = [b for b in blocks if b.text.strip()]
    if not blocks:
        raise ParseError("No text was found. Scanned PDFs are not supported yet.")
    return blocks
