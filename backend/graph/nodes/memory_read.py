"""Memory node, read half (PRD 8.1/8.7): loads the shopper's confirmed
long-term preferences so downstream nodes can ground answers in them (e.g.
"you mentioned preferring Orison last time"). Skipped entirely on the
blocked-by-guardrails path -- see graph.py's conditional edge from
intent_router.
"""
import uuid

from backend.db.session import session_scope
from backend.graph.state import ConversationState
from backend.memory.long_term import get_confirmed_preferences


def memory_read(state: ConversationState) -> dict:
    user_id = state.get("user_id")
    if not user_id:
        return {"confirmed_preferences": [], "trajectory": ["memory_read"]}

    with session_scope() as db:
        preferences = get_confirmed_preferences(db, uuid.UUID(user_id))
        preferences_data = [{"type": p.preference_type, "value": p.preference_value} for p in preferences]

    return {"confirmed_preferences": preferences_data, "trajectory": ["memory_read"]}
