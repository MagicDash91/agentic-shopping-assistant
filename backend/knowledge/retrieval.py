"""Hybrid dense-vector + keyword retrieval over product descriptions and
reviews (PRD 8.3), used by the LangGraph retrieval node for queries that
don't map cleanly onto a SQL filter (e.g. "something good for creative work").

Combines pgvector cosine-distance ranking with Postgres full-text search via
reciprocal rank fusion (RRF) -- a simple, well-known way to merge two
differently-scaled rankings without hand-tuning a weight between them.
"""
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import KnowledgeChunk
from backend.knowledge.embeddings import get_embedder

RRF_K = 60  # standard RRF damping constant


@dataclass
class RetrievedChunk:
    chunk_id: UUID
    product_id: UUID
    chunk_text: str
    score: float


def _dense_candidates(db: Session, query_vector: list[float], top_k: int) -> list[UUID]:
    stmt = (
        select(KnowledgeChunk.chunk_id)
        .order_by(KnowledgeChunk.embedding.cosine_distance(query_vector))
        .limit(top_k)
    )
    return list(db.execute(stmt).scalars())


def _keyword_candidates(db: Session, query_text: str, top_k: int) -> list[UUID]:
    tsquery = func.plainto_tsquery("english", query_text)
    tsvector = func.to_tsvector("english", KnowledgeChunk.chunk_text)
    stmt = (
        select(KnowledgeChunk.chunk_id)
        .where(tsvector.op("@@")(tsquery))
        .order_by(func.ts_rank(tsvector, tsquery).desc())
        .limit(top_k)
    )
    return list(db.execute(stmt).scalars())


def hybrid_search(db: Session, query_text: str, top_k: int = 5, candidate_pool: int = 20) -> list[RetrievedChunk]:
    query_vector = get_embedder().embed_one(query_text)

    dense_ids = _dense_candidates(db, query_vector, candidate_pool)
    keyword_ids = _keyword_candidates(db, query_text, candidate_pool)

    fused_scores: dict[UUID, float] = {}
    for rank, chunk_id in enumerate(dense_ids):
        fused_scores[chunk_id] = fused_scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank + 1)
    for rank, chunk_id in enumerate(keyword_ids):
        fused_scores[chunk_id] = fused_scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank + 1)

    if not fused_scores:
        return []

    top_ids = sorted(fused_scores, key=lambda cid: fused_scores[cid], reverse=True)[:top_k]
    rows = db.query(KnowledgeChunk).filter(KnowledgeChunk.chunk_id.in_(top_ids)).all()
    rows_by_id = {row.chunk_id: row for row in rows}

    return [
        RetrievedChunk(
            chunk_id=cid,
            product_id=rows_by_id[cid].product_id,
            chunk_text=rows_by_id[cid].chunk_text,
            score=fused_scores[cid],
        )
        for cid in top_ids
        if cid in rows_by_id
    ]


def retrieval_confidence(results: list[RetrievedChunk]) -> float:
    """Cheap confidence proxy for the self-correction node: the top RRF
    score, which saturates near 1/RRF_K per contributing ranker. Not a
    calibrated probability -- just enough signal to trigger a retry."""
    if not results:
        return 0.0
    return results[0].score
