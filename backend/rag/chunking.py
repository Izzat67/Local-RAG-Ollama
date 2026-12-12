"""Split pages into overlapping chunks.

A chunk never crosses a page, so its page number is always an exact citation.
Token counts are estimated from words, which avoids a tokenizer dependency.
"""

from dataclasses import dataclass

TOKENS_PER_WORD = 1.3
CHUNK_WORDS = int(500 / TOKENS_PER_WORD)
OVERLAP_WORDS = int(75 / TOKENS_PER_WORD)


@dataclass(frozen=True)
class Chunk:
    index: int
    page: int
    text: str


def chunk_pages(pages, size=CHUNK_WORDS, overlap=OVERLAP_WORDS):
    chunks = []
    for page in pages:
        words = page.text.split()
        start = 0
        while start < len(words):
            text = " ".join(words[start : start + size])
            chunks.append(Chunk(index=len(chunks), page=page.number, text=text))
            if start + size >= len(words):
                break
            start += size - overlap
    return chunks
