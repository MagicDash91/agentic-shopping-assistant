"""SQL query node (PRD 8.1/8.2): the LangChain SQL Agent translates the
shopper's question into validated, read-only SQL against Aurora, scoped to
the current user for any order/order_item access.
"""
from backend.graph.state import ConversationState
from backend.llm import get_llm
from backend.sql_agent.agent import run_sql_agent


def sql_query(state: ConversationState) -> dict:
    user_id = state.get("user_id")
    # get_llm(), not with_fallback() -- create_sql_agent/SQLDatabaseToolkit
    # pydantic-validate `llm` as a real BaseLanguageModel, which the
    # RunnableWithFallbacks with_fallback() returns is not. This SQL Agent
    # call doesn't get automatic OpenRouter fallback as a result.
    result = run_sql_agent(state["current_message"], user_id, get_llm())

    return {
        "sql_query": _first_query_from_steps(result["intermediate_steps"]),
        "final_answer": result["answer"],
        "products": result.get("products", []),
        # "sql_query_node", matching the graph's registered node name
        # (backend/graph/graph.py) and the golden dataset's expected
        # trajectories -- not "sql_query", which is also the ConversationState
        # field name this same node populates one line above. Using the field
        # name here made every SQL-path trajectory silently mismatch the
        # golden dataset's expected_trajectory in the eval suite.
        "trajectory": ["sql_query_node"],
    }


def _first_query_from_steps(intermediate_steps) -> str | None:
    """Best-effort extraction of the generated SQL for the ConversationState
    `sql_query` field / eval logging -- purely informational, since the
    query was already validated and executed by SafeQuerySQLDatabaseTool."""
    for action, _observation in intermediate_steps or []:
        tool_input = getattr(action, "tool_input", None)
        if isinstance(tool_input, dict) and "query" in tool_input:
            return tool_input["query"]
        if isinstance(tool_input, str):
            return tool_input
    return None
