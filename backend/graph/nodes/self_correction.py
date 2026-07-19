"""Self-correction node (PRD 8.1/8.3): reformulates and retries once when
retrieval confidence is low, before direct_answer falls back to a caveated,
ungrounded answer.
"""
from backend.db.session import session_scope
from backend.graph.state import ConversationState
from backend.knowledge.retrieval import hybrid_search, retrieval_confidence
from backend.llm import get_llm

_REFORMULATE_PROMPT = (
    "The shopper's question below returned low-confidence search results. "
    "Rewrite it as a more specific product-search query (mention likely "
    "product attributes) without inventing facts. Return ONLY the rewritten "
    "query, nothing else.\n\nQuestion: {message}"
)


def self_correction(state: ConversationState) -> dict:
    reformulated = get_llm().invoke(_REFORMULATE_PROMPT.format(message=state["current_message"]))
    reformulated_text = reformulated.content if hasattr(reformulated, "content") else str(reformulated)

    with session_scope() as db:
        results = hybrid_search(db, reformulated_text)

    return {
        "retrieved_context": [{"product_id": str(r.product_id), "text": r.chunk_text, "score": r.score} for r in results],
        "retrieval_confidence": retrieval_confidence(results),
        "self_correction_attempted": True,
        "trajectory": ["self_correction"],
    }
