"""Combines content-based + co-occurrence signals into ranked, explained
recommendations (PRD 8.5). v1 deliberately skips a trained collaborative-
filtering/deep-learning model -- see PRD 4.2 (out of scope) and Goal G8: a
seeded demo dataset doesn't have enough interaction volume for a trained
model to beat these signals, and explainable signals are easier to defend
in an interview than a black-box model.
"""
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.orm import Session

from backend.db.models import Order, OrderItem, Product
from backend.llm import get_llm
from backend.recommendations.co_occurrence import co_occurrence_candidates
from backend.recommendations.content_based import content_based_candidates

CONTENT_WEIGHT = 1.0
CO_OCCURRENCE_WEIGHT = 1.5  # co-purchase is a stronger signal than same-brand/price proximity


@dataclass
class Recommendation:
    product: Product
    score: float
    signals: list[str] = field(default_factory=list)


def _already_owned(db: Session, user_id: UUID) -> set[UUID]:
    rows = (
        db.query(OrderItem.product_id)
        .join(Order, Order.order_id == OrderItem.order_id)
        .filter(Order.user_id == user_id)
        .distinct()
        .all()
    )
    return {row[0] for row in rows}


def rank_candidates(db: Session, user_id: UUID, top_n: int = 5) -> list[Recommendation]:
    owned = _already_owned(db, user_id)

    content = content_based_candidates(db, user_id, exclude_ids=owned)
    co_occurrence = co_occurrence_candidates(db, user_id, exclude_ids=owned)

    combined: dict[UUID, Recommendation] = {}
    for item in content:
        combined[item.product.product_id] = Recommendation(
            product=item.product, score=item.score * CONTENT_WEIGHT, signals=[item.reason]
        )
    for item in co_occurrence:
        reason = "frequently bought together with items in your order history"
        existing = combined.get(item.product.product_id)
        contribution = item.score * CO_OCCURRENCE_WEIGHT
        if existing:
            existing.score += contribution
            existing.signals.append(reason)
        else:
            combined[item.product.product_id] = Recommendation(product=item.product, score=contribution, signals=[reason])

    ranked = sorted(combined.values(), key=lambda r: r.score, reverse=True)
    return ranked[:top_n]


def explain_recommendation(user_name: str, recommendation: Recommendation) -> str:
    """Grounded, specific explanation (PRD 8.5). Falls back to a templated
    sentence built only from `signals` if the LLM call fails, so a
    recommendation never comes back with no reasoning even when both
    DeepSeek and OpenRouter are unavailable."""
    prompt = (
        f"In one short sentence, explain to {user_name} why the "
        f"{recommendation.product.brand} {recommendation.product.model_name} "
        f"is a good next purchase, grounded ONLY in these facts: "
        f"{'; '.join(recommendation.signals)}. Do not invent specs or reviews not mentioned."
    )
    try:
        response = get_llm().invoke(prompt)
        return response.content if hasattr(response, "content") else str(response)
    except Exception:
        return f"Recommended because it's {', '.join(recommendation.signals)}."


def recommend_for_user(db: Session, user_id: UUID, user_name: str, top_n: int = 5) -> list[dict]:
    ranked = rank_candidates(db, user_id, top_n=top_n)
    return [
        {
            "product_id": str(r.product.product_id),
            "brand": r.product.brand,
            "model_name": r.product.model_name,
            "price": float(r.product.price),
            "score": round(r.score, 3),
            "signals": r.signals,
            "explanation": explain_recommendation(user_name, r),
        }
        for r in ranked
    ]
