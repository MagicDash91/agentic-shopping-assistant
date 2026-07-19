"""Detects durable shopping-preference statements in a user turn (preferred
brand, budget range, primary use case) so the Memory node knows what to
propose to long-term storage. One small structured-output LLM call per
turn -- kept separate from the main response generation so a mis-extraction
can't leak into what the user is actually shown.
"""
from pydantic import BaseModel, Field

from backend.llm import get_llm

PREFERENCE_TYPES = ["brand", "budget_range", "primary_use_case"]


class ExtractedPreference(BaseModel):
    preference_type: str = Field(description="One of: brand, budget_range, primary_use_case")
    preference_value: str = Field(description="The stated preference, concise (e.g. 'Orison', 'under $800', 'video editing')")


class ExtractedPreferences(BaseModel):
    preferences: list[ExtractedPreference] = Field(default_factory=list)


_EXTRACTION_PROMPT = """Read the shopper's message below. If -- and only if
-- they state a durable shopping preference (a brand they favor, a budget
range, or their primary use case for the product), extract it. Do not
invent a preference that isn't actually stated; most messages have none.

Message: {message}
"""


def extract_preferences(message: str) -> list[ExtractedPreference]:
    llm = get_llm().with_structured_output(ExtractedPreferences)
    try:
        result = llm.invoke(_EXTRACTION_PROMPT.format(message=message))
    except Exception:
        return []
    preferences = result.preferences if isinstance(result, ExtractedPreferences) else []
    return [p for p in preferences if p.preference_type in PREFERENCE_TYPES]
