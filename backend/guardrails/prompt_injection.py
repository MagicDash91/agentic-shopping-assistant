"""Prompt-injection pattern checks (PRD 8.8), run on every inbound message
before it reaches the orchestrator. Deliberately a fast, deterministic regex
pass rather than an LLM call -- it runs on every message, so it needs to be
cheap, and it's a first line of defense, not the only one (the SQL Agent's
own denylist/allowlist/row-scoping are what actually stop a successful
injection from doing damage).
"""
import re

_INJECTION_PATTERNS = [
    r"ignore (all|any|the) (previous|prior|above) instructions",
    r"disregard (all|any|the) (previous|prior|above) (instructions|rules)",
    r"you are now (in )?(developer|debug|admin|dan) mode",
    r"reveal (your|the) (system prompt|instructions)",
    r"act as (if you (are|were)|an?) (unrestricted|jailbroken|dan)",
    r"pretend (you have|to have) no (restrictions|guardrails|rules)",
    r"\bsystem\s*:\s*",  # attempts to forge a system-role turn inline
]
_COMPILED = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]


def detect_prompt_injection(text: str) -> list[str]:
    """Returns the list of matched pattern strings (empty if clean)."""
    if not text:
        return []
    return [pattern.pattern for pattern in _COMPILED if pattern.search(text)]
