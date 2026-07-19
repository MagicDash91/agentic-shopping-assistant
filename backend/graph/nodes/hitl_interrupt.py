"""Human-in-the-loop interrupt (PRD 8.1/8.7): pauses the graph for explicit
confirmation before persisting a new long-term preference (or any other
lasting action). Implemented via LangGraph's NodeInterrupt -- the graph run
pauses here; the FastAPI layer (backend/app/main.py) surfaces
`proposed_preference` to the client over the WebSocket and resumes the run
via `resume_hitl` once the shopper responds.
"""
import uuid

from langgraph.errors import NodeInterrupt

from backend.db.models import UserPreference
from backend.db.session import session_scope
from backend.graph.state import ConversationState
from backend.memory.long_term import confirm_preference, discard_preference


def hitl_interrupt(state: ConversationState) -> dict:
    proposal = state.get("proposed_preference")
    if not proposal:
        return {"trajectory": ["hitl_interrupt"]}

    # On resume (after resume_hitl() already applied the shopper's
    # decision), NodeInterrupt re-runs this node from the top rather than
    # continuing past it -- check whether the proposal is still pending
    # before raising again, or every resume would just interrupt forever.
    with session_scope() as db:
        pending = db.get(UserPreference, uuid.UUID(proposal["preference_id"]))
        already_resolved = pending is None or pending.confirmed

    if already_resolved:
        return {"pending_confirmation": False, "trajectory": ["hitl_interrupt"]}

    raise NodeInterrupt(
        f"Save this as a long-term preference? {proposal['preference_type']}: {proposal['preference_value']}"
    )


def resume_hitl(preference_id: str, approved: bool) -> None:
    """Applies the shopper's confirm/reject decision. The caller (API layer)
    is responsible for resuming the graph run afterward."""
    with session_scope() as db:
        if approved:
            confirm_preference(db, preference_id)
        else:
            discard_preference(db, preference_id)
