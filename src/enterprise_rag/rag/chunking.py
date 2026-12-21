# src/enterprise_rag/rag/chunking.py
"""Split blocks into overlapping chunks. A chunk never crosses a page or heading."""

from enterprise_rag.rag.parsing import Block


def split_text(text: str, size: int, overlap: int) -> list[str]:
    if not 0 <= overlap < size // 2:
        raise ValueError("overlap must be smaller than half of the chunk size")
    text = text.strip()
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            # prefer to cut at a line break or space in the second half of the window
            cut = max(
                text.rfind("\n", start + size // 2, end), text.rfind(" ", start + size // 2, end)
            )
            if cut != -1:
                end = cut
        pieces.append(text[start:end].strip())
        if end == len(text):
            break
        start = end - overlap
    return [p for p in pieces if p]


def chunk_blocks(blocks: list[Block], size: int, overlap: int) -> list[Block]:
    return [
        Block(piece, page=b.page, heading=b.heading)
        for b in blocks
        for piece in split_text(b.text, size, overlap)
    ]
