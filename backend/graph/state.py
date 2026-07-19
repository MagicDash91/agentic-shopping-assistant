"""LangGraph conversation state.

Fields marked "PRD 8.10" are the ones in the PRD's simplified checkpoint
schema; the rest are runtime-only fields an actual implementation needs to
drive routing and node-to-node handoff that the PRD's simplified table
doesn't enumerate. Fields using `Annotated[..., operator.add]` accumulate
across node returns instead of being overwritten -- e.g. every node appends
its own name to `trajectory` rather than replacing the whole list.
"""
import operator
from typing import Annotated, Any, Optional, TypedDict


class ConversationState(TypedDict, total=False):
    # --- PRD 8.10 fields ---
    session_id: str
    messages: Annotated[list[dict], operator.add]
    intent: Optional[str]
    retrieved_context: Optional[list[dict]]
    sql_query: Optional[str]
    sql_result: Optional[list[dict]]
    tool_calls: Annotated[list[dict], operator.add]
    crew_result: Optional[dict]
    guardrail_flags: dict
    pending_confirmation: bool

    # --- runtime-only fields ---
    user_id: Optional[str]
    user_name: Optional[str]
    current_message: str
    final_answer: Optional[str]
    crew: Optional[str]
    retrieval_confidence: Optional[float]
    self_correction_attempted: bool
    confirmed_preferences: list[dict]
    proposed_preference: Optional[dict[str, Any]]
    trajectory: Annotated[list[str], operator.add]
    # Structured product data for the storefront UI's card rendering --
    # populated by sql_query_node (backend/sql_agent/agent.py resolving
    # product_id-bearing query results) or delegate_to_crew (recommendation
    # crew's precomputed ranking). Empty for answers that aren't about
    # identifiable products (comparisons, research, order history).
    products: list[dict]
