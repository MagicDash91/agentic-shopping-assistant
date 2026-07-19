"""Direct answer node (PRD 8.1): single-turn DeepSeek call, grounded in
retrieved context when available. Falls back to a caveated, explicitly
ungrounded answer if even the self-corrected retrieval came back empty --
never presents an ungrounded guess as if it were catalog fact.
"""
from backend.graph.state import ConversationState
from backend.llm import with_fallback

_GROUNDED_PROMPT = """You are a shopping assistant for an electronics storefront.
Answer the shopper's question using ONLY the context below. If the context
doesn't fully answer it, say what you don't know rather than guessing.

Shopper's known preferences: {preferences}

Context:
{context}

Question: {message}
"""

_UNGROUNDED_PROMPT = """You are a shopping assistant for an electronics storefront.
No relevant product context was found for this question, even after a
reformulated search. Answer briefly, clearly flag that you don't have
specific product data for this, and suggest the shopper rephrase or browse
the catalog. Do not invent specs or products.

Question: {message}
"""


def direct_answer(state: ConversationState) -> dict:
    context_items = state.get("retrieved_context") or []
    preferences = state.get("confirmed_preferences") or []
    preferences_text = "; ".join(f"{p['type']}: {p['value']}" for p in preferences) or "none stated yet"

    if context_items:
        context_text = "\n".join(f"- {c['text']}" for c in context_items)
        prompt = _GROUNDED_PROMPT.format(preferences=preferences_text, context=context_text, message=state["current_message"])
    else:
        prompt = _UNGROUNDED_PROMPT.format(message=state["current_message"])

    response = with_fallback().invoke(prompt)
    answer = response.content if hasattr(response, "content") else str(response)

    return {"final_answer": answer, "trajectory": ["direct_answer"]}
