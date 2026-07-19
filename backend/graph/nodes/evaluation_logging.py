"""Evaluation/logging node (PRD 8.1): records the full trajectory (nodes
visited, SQL queries, tools called, retrieval hits) to LangSmith and the
evaluation store. LangSmith capture is automatic via its LangChain/LangGraph
callback integration whenever LANGSMITH_TRACING is set (backend/config.py);
this node's own job is persisting the durable, queryable transcript that
backs GET /api/sessions/{id}/history.
"""
import uuid

from backend.db.models import ConversationMessage
from backend.db.session import session_scope
from backend.graph.state import ConversationState


def evaluation_logging(state: ConversationState) -> dict:
    session_id = state["session_id"]
    raw_user_id = state.get("user_id")
    user_id = uuid.UUID(raw_user_id) if raw_user_id else None

    with session_scope() as db:
        db.add(
            ConversationMessage(
                session_id=session_id,
                user_id=user_id,
                role="user",
                content=state["current_message"],
                intent=state.get("intent"),
            )
        )
        db.add(
            ConversationMessage(
                session_id=session_id,
                user_id=user_id,
                role="assistant",
                content=state.get("final_answer") or "",
                intent=state.get("intent"),
            )
        )

    return {"trajectory": ["evaluation_logging"]}
