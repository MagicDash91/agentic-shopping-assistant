"""Memory node, write half (PRD 8.1/8.7): detects durable preference
statements in the current turn and proposes them to long-term storage.
Writes are explicit and reviewable -- this node only ever creates an
*unconfirmed* proposal; confirmation happens in hitl_interrupt.py. If
nothing was stated, `proposed_preference` stays unset and the graph skips
straight past the HITL node (see graph.py's conditional edge).
"""
import uuid

from backend.db.session import session_scope
from backend.graph.state import ConversationState
from backend.memory.long_term import propose_preference
from backend.memory.preference_extraction import extract_preferences


def memory_write(state: ConversationState) -> dict:
    user_id = state.get("user_id")
    if not user_id:
        return {"trajectory": ["memory_write"]}

    extracted = extract_preferences(state["current_message"])
    if not extracted:
        return {"trajectory": ["memory_write"]}

    # Only the first extracted preference becomes a HITL proposal per turn --
    # keeps the confirmation prompt to the shopper unambiguous.
    preference = extracted[0]
    with session_scope() as db:
        pending = propose_preference(db, uuid.UUID(user_id), preference.preference_type, preference.preference_value)
        pending_id = str(pending.preference_id)

    return {
        "proposed_preference": {
            "preference_id": pending_id,
            "preference_type": preference.preference_type,
            "preference_value": preference.preference_value,
        },
        "pending_confirmation": True,
        "trajectory": ["memory_write"],
    }
