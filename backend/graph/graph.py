"""Builds the LangGraph state graph (PRD 8.1) wiring every node together.

Routing summary:
  intent_router -[blocked]-> guardrails -> END
  intent_router -[else]----> memory_read -> {sql_query_node|retrieval|direct_answer|delegate_to_crew|tool_use}
  retrieval -[low confidence, first try]-> self_correction -> direct_answer
  retrieval -[else]-------------------------------------------> direct_answer
  {sql_query_node|direct_answer|delegate_to_crew|tool_use} -> guardrails
  guardrails -[blocked]-> END
  guardrails -[else]----> memory_write -[preference proposed]-> hitl_interrupt -> evaluation_logging
  memory_write -[nothing proposed]------------------------------------------> evaluation_logging
  evaluation_logging -> END

The SQL node is registered as "sql_query_node", not "sql_query" -- LangGraph
rejects a node name that collides with a ConversationState key
(ValueError: 'sql_query' is already being used as a state key), and
`sql_query` is also the `intent` classification's value for this path.

RETRIEVAL_CONFIDENCE_THRESHOLD is a heuristic (PRD 8.3: self-correction
triggers "when retrieval confidence is low"); tune once real query/result
data exists.
"""
from langgraph.graph import END, StateGraph

from backend.graph.nodes.delegate_to_crew import delegate_to_crew
from backend.graph.nodes.direct_answer import direct_answer
from backend.graph.nodes.evaluation_logging import evaluation_logging
from backend.graph.nodes.guardrails import guardrails
from backend.graph.nodes.hitl_interrupt import hitl_interrupt
from backend.graph.nodes.intent_router import intent_router
from backend.graph.nodes.memory_read import memory_read
from backend.graph.nodes.memory_write import memory_write
from backend.graph.nodes.retrieval import retrieval
from backend.graph.nodes.self_correction import self_correction
from backend.graph.nodes.sql_query import sql_query as sql_query_node
from backend.graph.nodes.tool_use import tool_use
from backend.graph.state import ConversationState

RETRIEVAL_CONFIDENCE_THRESHOLD = 0.01

_INTENT_TO_NODE = {
    "sql_query": "sql_query_node",
    "retrieval": "retrieval",
    "direct_answer": "direct_answer",
    "delegate_to_crew": "delegate_to_crew",
    "tool_use": "tool_use",
}


def _route_after_intent(state: ConversationState) -> str:
    return "guardrails" if state.get("intent") == "blocked_by_guardrails" else "memory_read"


def _route_after_memory_read(state: ConversationState) -> str:
    return _INTENT_TO_NODE.get(state.get("intent"), "direct_answer")


def _route_after_retrieval(state: ConversationState) -> str:
    confidence = state.get("retrieval_confidence") or 0.0
    if confidence < RETRIEVAL_CONFIDENCE_THRESHOLD and not state.get("self_correction_attempted"):
        return "self_correction"
    return "direct_answer"


def _route_after_guardrails(state: ConversationState) -> str:
    return END if state.get("intent") == "blocked_by_guardrails" else "memory_write"


def _route_after_memory_write(state: ConversationState) -> str:
    return "hitl_interrupt" if state.get("proposed_preference") else "evaluation_logging"


def build_graph():
    builder = StateGraph(ConversationState)

    builder.add_node("intent_router", intent_router)
    builder.add_node("memory_read", memory_read)
    builder.add_node("sql_query_node", sql_query_node)
    builder.add_node("retrieval", retrieval)
    builder.add_node("self_correction", self_correction)
    builder.add_node("direct_answer", direct_answer)
    builder.add_node("delegate_to_crew", delegate_to_crew)
    builder.add_node("tool_use", tool_use)
    builder.add_node("guardrails", guardrails)
    builder.add_node("memory_write", memory_write)
    builder.add_node("hitl_interrupt", hitl_interrupt)
    builder.add_node("evaluation_logging", evaluation_logging)

    builder.set_entry_point("intent_router")

    builder.add_conditional_edges("intent_router", _route_after_intent, ["guardrails", "memory_read"])
    builder.add_conditional_edges(
        "memory_read",
        _route_after_memory_read,
        ["sql_query_node", "retrieval", "direct_answer", "delegate_to_crew", "tool_use"],
    )
    builder.add_conditional_edges("retrieval", _route_after_retrieval, ["self_correction", "direct_answer"])
    builder.add_edge("self_correction", "direct_answer")

    for node in ("sql_query_node", "direct_answer", "delegate_to_crew", "tool_use"):
        builder.add_edge(node, "guardrails")

    builder.add_conditional_edges("guardrails", _route_after_guardrails, [END, "memory_write"])
    builder.add_conditional_edges("memory_write", _route_after_memory_write, ["hitl_interrupt", "evaluation_logging"])
    builder.add_edge("hitl_interrupt", "evaluation_logging")
    builder.add_edge("evaluation_logging", END)

    return builder


def compile_graph(checkpointer):
    """`checkpointer` is a context-managed resource (backend.memory.
    checkpointer.get_checkpointer) -- callers compile a fresh graph inside
    that `with` block for each invocation rather than caching the compiled
    graph across requests.
    """
    return build_graph().compile(checkpointer=checkpointer)
