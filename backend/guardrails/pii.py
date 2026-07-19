"""PII detection/redaction (PRD 8.8): applied to input before it reaches the
orchestrator, and to anything written to logs or LangSmith traces. Built on
Microsoft Presidio, pinned to the lightweight en_core_web_sm spaCy model so
it doesn't require a separate large-model download in this demo footprint.
"""
from dataclasses import dataclass
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine

# Entity types worth redacting for a shopping-assistant conversation. Not
# NRP/LOCATION -- a user saying "I live in Austin" isn't sensitive here and
# over-redacting hurts the demo's readability for no safety benefit.
PII_ENTITIES = ["EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD", "US_SSN", "IBAN_CODE", "PERSON"]


@dataclass
class PiiFinding:
    entity_type: str
    start: int
    end: int
    score: float


@lru_cache
def _analyzer() -> AnalyzerEngine:
    config = {"nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}]}
    nlp_engine = NlpEngineProvider(nlp_configuration=config).create_engine()
    return AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])


@lru_cache
def _anonymizer() -> AnonymizerEngine:
    return AnonymizerEngine()


def detect_pii(text: str) -> list[PiiFinding]:
    if not text:
        return []
    results = _analyzer().analyze(text=text, language="en", entities=PII_ENTITIES)
    return [PiiFinding(r.entity_type, r.start, r.end, r.score) for r in results]


def redact_pii(text: str) -> str:
    """Returns `text` with detected PII spans replaced by `<ENTITY_TYPE>`.
    Used both as an input guardrail and before persisting any text to logs
    or LangSmith traces."""
    if not text:
        return text
    results = _analyzer().analyze(text=text, language="en", entities=PII_ENTITIES)
    if not results:
        return text
    anonymized = _anonymizer().anonymize(text=text, analyzer_results=results)
    return anonymized.text
