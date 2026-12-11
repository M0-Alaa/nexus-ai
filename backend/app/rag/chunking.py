from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    content: str
    page_number: int | None
    char_start: int
    char_end: int


def _boundary(text: str, start: int, target_end: int) -> int:
    """Prefer paragraph/line/word boundaries near the end of a chunk."""
    minimum = start + (target_end - start) * 2 // 3
    for separator in ("\n\n", "\n", " "):
        candidate = text.rfind(separator, minimum, target_end)
        if candidate > start:
            return candidate
    return target_end


def chunk_pages(
    pages: list[tuple[int | None, str]],
    *,
    chunk_size: int,
    overlap: int,
) -> list[TextChunk]:
    if chunk_size < 1 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Chunk size must be positive and overlap must be smaller than chunk size")

    chunks: list[TextChunk] = []
    for page_number, text in pages:
        start = 0
        while start < len(text):
            target_end = min(start + chunk_size, len(text))
            end = _boundary(text, start, target_end) if target_end < len(text) else target_end
            if end <= start:
                end = target_end
            content = text[start:end].strip()
            if content:
                chunks.append(
                    TextChunk(
                        chunk_index=len(chunks),
                        content=content,
                        page_number=page_number,
                        char_start=start,
                        char_end=end,
                    )
                )
            if end >= len(text):
                break
            start = max(start + 1, end - overlap)
    return chunks
