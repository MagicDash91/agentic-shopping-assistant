"""Retrieval node (PRD 8.1/8.3): hybrid semantic search over product
descriptions and reviews for queries that don't map to a clean SQL filter.
"""
from backend.db.session import session_scope
from backend.graph.state import ConversationState
from backend.knowledge.retrieval import hybrid_search, retrieval_confidence


def retrieval(state: ConversationState) -> dict:
    with session_scope() as db:
        results = hybrid_search(db, state["current_message"])

    return {
        "retrieved_context": [{"product_id": str(r.product_id), "text": r.chunk_text, "score": r.score} for r in results],
        "retrieval_confidence": retrieval_confidence(results),
        "trajectory": ["retrieval"],
    }
