"""Ingests product descriptions and reviews into the pgvector knowledge
store. Called by the seed pipeline (bulk, at deploy time) and by
POST /api/knowledge/ingest (one row at a time, e.g. a newly added review).
"""
from uuid import UUID

from sqlalchemy.orm import Session

from backend.db.models import KnowledgeChunk, KnowledgeChunkSource, Product, Review
from backend.knowledge.chunking import chunk_text
from backend.knowledge.embeddings import get_embedder


def ingest_product_description(db: Session, product: Product) -> int:
    return ingest_text(db, product.product_id, KnowledgeChunkSource.product_description, product.description, source_id=None)


def ingest_review(db: Session, review: Review) -> int:
    return ingest_text(db, review.product_id, KnowledgeChunkSource.review, review.review_text, source_id=review.review_id)


def ingest_text(
    db: Session,
    product_id: UUID,
    source: KnowledgeChunkSource,
    text: str,
    source_id: UUID | None,
) -> int:
    chunks = chunk_text(text)
    if not chunks:
        return 0

    embedder = get_embedder()
    vectors = embedder.embed(chunks)

    for chunk, vector in zip(chunks, vectors):
        db.add(
            KnowledgeChunk(
                product_id=product_id,
                source=source,
                source_id=source_id,
                chunk_text=chunk,
                embedding=vector,
            )
        )
    return len(chunks)


def ingest_all(db: Session) -> dict:
    """Bulk ingestion for the seed pipeline: every product description and
    every review currently in the catalog."""
    product_chunks = 0
    review_chunks = 0

    for product in db.query(Product).all():
        product_chunks += ingest_product_description(db, product)

    for review in db.query(Review).all():
        review_chunks += ingest_review(db, review)

    db.commit()
    return {"product_chunks": product_chunks, "review_chunks": review_chunks}
