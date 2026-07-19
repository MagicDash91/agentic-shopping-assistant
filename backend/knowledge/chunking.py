"""Chunks product descriptions and reviews for embedding. Source texts in
this domain are short (a few sentences), so this is a simple fixed-size
character splitter with overlap rather than anything semantic -- it exists
mainly to keep long reviews from blowing past an embedding model's input
limit, not to solve a hard chunking problem.
"""

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = end - overlap
    return [c for c in chunks if c]
