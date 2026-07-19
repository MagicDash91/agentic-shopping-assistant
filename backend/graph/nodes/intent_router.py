"""Intent router (PRD 8.1): classifies each incoming message and selects a
path through the graph. Also runs the input guardrail check here, since
routing a prompt-injection attempt anywhere else in the graph is exactly
what to avoid -- a blocked message never reaches retrieval/SQL/crew/tool
nodes, it goes straight to the guardrails node for a refusal.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.graph.state import ConversationState
from backend.guardrails.pipeline import run_input_guardrails
from backend.llm import get_llm

Intent = Literal["sql_query", "retrieval", "direct_answer", "delegate_to_crew", "tool_use"]
CrewName = Literal["research", "analysis", "recommendation"]


class IntentClassification(BaseModel):
    intent: Intent = Field(description="Which path best answers the shopper's message")
    crew: Optional[CrewName] = Field(default=None, description="Required, and only set, when intent is delegate_to_crew")
    reasoning: str = Field(description="One short sentence of reasoning")


_CLASSIFICATION_PROMPT = """Classify the shopper's message into exactly one path:

- sql_query: a structured question answerable by filtering/aggregating the product catalog or the shopper's OWN order history (price, specs, stock, "what did I buy").
- retrieval: a fuzzy/semantic question about products or reviews that doesn't map to a clean SQL filter (e.g. "something good for creative work").
- direct_answer: small talk, or a question answerable without catalog/order data at all.
- delegate_to_crew: requires multi-step reasoning across products (spec comparison -> crew=analysis), external information not in the catalog (-> crew=research), or a personalized "what should I buy" recommendation (-> crew=recommendation).
- tool_use: a calculation (price/tax/discount) or a request better served by a single tool call.

Message: {message}
"""


def intent_router(state: ConversationState) -> dict:
    message = state["current_message"]
    input_guardrails = run_input_guardrails(message)

    if input_guardrails["blocked"]:
        return {
            "intent": "blocked_by_guardrails",
            "guardrail_flags": {"input": input_guardrails},
            "trajectory": ["intent_router"],
        }

    classifier = get_llm().with_structured_output(IntentClassification)
    result = classifier.invoke(_CLASSIFICATION_PROMPT.format(message=input_guardrails["redacted_text"]))

    return {
        "intent": result.intent,
        "crew": result.crew,
        "guardrail_flags": {"input": input_guardrails},
        "trajectory": ["intent_router"],
    }
