"""Combines the individual guardrail checks into the two calls the LangGraph
Guardrails node makes (PRD 8.1: "validates input, output, and generated SQL
against safety, PII, and query-safety policies"). Returns plain dicts that
slot directly into the `guardrail_flags` field of ConversationState.
"""
from backend.guardrails.moderation import moderate_output
from backend.guardrails.pii import detect_pii, redact_pii
from backend.guardrails.prompt_injection import detect_prompt_injection


def run_input_guardrails(text: str) -> dict:
    injection_matches = detect_prompt_injection(text)
    pii_findings = detect_pii(text)
    return {
        "prompt_injection_detected": bool(injection_matches),
        "prompt_injection_patterns": injection_matches,
        "pii_detected": bool(pii_findings),
        "pii_entity_types": sorted({f.entity_type for f in pii_findings}),
        "redacted_text": redact_pii(text) if pii_findings else text,
        "blocked": bool(injection_matches),
    }


def run_output_guardrails(text: str) -> dict:
    """Moderation only -- deliberately does NOT PII-redact the text the
    shopper actually sees. PRD 8.8 scopes PII redaction to "before any data
    is written to logs or LangSmith traces" -- a different sink than
    `conversation_messages` (backend/db/models.py), which is shopper-facing
    product data (it backs GET /api/sessions/{id}/history, mirroring what
    the shopper already saw live), not an observability log. Redacting the
    live answer was tried and rejected after live testing showed the small
    spaCy NER model (en_core_web_sm) tagging the catalog's own fictional
    brand names ("Kestrel", "Orison") as PERSON at ~0.85 confidence,
    replacing real product names with `<PERSON>` in front of the shopper.
    """
    allowed, categories = moderate_output(text)
    return {
        "moderation_allowed": allowed,
        "moderation_categories": categories,
        "blocked": not allowed,
    }
