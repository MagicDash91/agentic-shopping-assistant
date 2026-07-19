"""Output content moderation (PRD 8.8): a rule-based pass before streaming
the final response to the user. v1 is a keyword/category check rather than a
hosted moderation API -- DeepSeek/OpenRouter don't expose one, and pulling
in a third provider just for moderation isn't worth it for a demo storefront
where the actual risk surface is narrow (product chat, not open UGC).
"""
import re

_BLOCKED_CATEGORIES: dict[str, list[str]] = {
    "self_harm": [r"\bkill (myself|yourself)\b", r"\bsuicide\b", r"\bself[- ]harm\b"],
    "violence": [r"\bhow to (make|build) a (bomb|weapon|explosive)\b"],
    "hate": [r"\ball .* (people|users) (are|should)\b.*\b(inferior|subhuman)\b"],
}
_COMPILED = {
    category: [re.compile(p, re.IGNORECASE) for p in patterns] for category, patterns in _BLOCKED_CATEGORIES.items()
}


def moderate_output(text: str) -> tuple[bool, list[str]]:
    """Returns (is_allowed, matched_categories). A caller that gets
    is_allowed=False should replace the response with a generic refusal
    rather than stream the flagged text."""
    if not text:
        return True, []
    matched = [category for category, patterns in _COMPILED.items() if any(p.search(text) for p in patterns)]
    return (len(matched) == 0), matched
