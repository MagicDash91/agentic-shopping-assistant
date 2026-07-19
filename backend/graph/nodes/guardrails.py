"""Guardrails node (PRD 8.1/8.8): validates input, output, and generated SQL
against safety, PII, and query-safety policies. Generated-SQL validation
already happened synchronously inside SafeQuerySQLDatabaseTool (backend/
sql_agent/agent.py) before any query executed; this node's job on the SQL
path is output validation of the agent's final answer text, same as every
other path.
"""
from backend.graph.state import ConversationState
from backend.guardrails.pipeline import run_output_guardrails

_REFUSAL_INPUT_BLOCKED = (
    "I can't help with that request. If you have a product question, "
    "order-history question, or need a recommendation, I'm happy to help."
)
_REFUSAL_OUTPUT_BLOCKED = (
    "I'm not able to share that response. Let me know if there's a product "
    "or order question I can help with instead."
)


def guardrails(state: ConversationState) -> dict:
    existing_flags = dict(state.get("guardrail_flags") or {})

    if state.get("intent") == "blocked_by_guardrails":
        return {
            "final_answer": _REFUSAL_INPUT_BLOCKED,
            "guardrail_flags": existing_flags,
            "trajectory": ["guardrails"],
        }

    answer = state.get("final_answer") or ""
    output_result = run_output_guardrails(answer)
    existing_flags["output"] = output_result

    final_answer = _REFUSAL_OUTPUT_BLOCKED if output_result["blocked"] else answer

    return {
        "final_answer": final_answer,
        "guardrail_flags": existing_flags,
        "trajectory": ["guardrails"],
    }
