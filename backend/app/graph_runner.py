"""Runs one turn of the LangGraph conversation graph and handles the
human-in-the-loop interrupt path (PRD 8.1/8.7). When a node raises
NodeInterrupt, LangGraph's `.invoke()` returns normally with the state as of
the pause (verified against this project's pinned langgraph==0.2.45) rather
than propagating an exception -- so the API layer just checks
`pending_confirmation` on the returned state instead of catching anything.
"""
from typing import Any, Optional

from backend.graph.graph import compile_graph
from backend.memory.checkpointer import get_checkpointer


def build_initial_state(session_id: str, message: str, user_id: Optional[str], user_name: Optional[str]) -> dict:
    return {
        "session_id": session_id,
        "current_message": message,
        "user_id": user_id,
        "user_name": user_name or "there",
        "messages": [],
        "tool_calls": [],
        "trajectory": [],
        "self_correction_attempted": False,
        "pending_confirmation": False,
    }


def state_to_response(final_state: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": final_state.get("session_id"),
        "answer": final_state.get("final_answer") or "",
        "intent": final_state.get("intent"),
        "trajectory": final_state.get("trajectory", []),
        "guardrail_flags": final_state.get("guardrail_flags", {}),
        "pending_confirmation": final_state.get("pending_confirmation", False),
        "proposed_preference": final_state.get("proposed_preference"),
        "products": final_state.get("products") or [],
    }


def run_turn(session_id: str, message: str, user_id: Optional[str], user_name: Optional[str]) -> dict[str, Any]:
    config = {"configurable": {"thread_id": session_id}}
    with get_checkpointer() as checkpointer:
        graph = compile_graph(checkpointer)
        final_state = graph.invoke(build_initial_state(session_id, message, user_id, user_name), config=config)
    return state_to_response(final_state)


def resume_turn(session_id: str) -> dict[str, Any]:
    """Resumes a graph paused at hitl_interrupt. The caller must have
    already applied the shopper's decision (backend.graph.nodes.
    hitl_interrupt.resume_hitl) before calling this."""
    config = {"configurable": {"thread_id": session_id}}
    with get_checkpointer() as checkpointer:
        graph = compile_graph(checkpointer)
        final_state = graph.invoke(None, config=config)
    return state_to_response(final_state)
