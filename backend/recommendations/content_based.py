"""Signal 1 (PRD 8.5): products in the same category/brand/price range as
items the user has previously purchased or reviewed 4 stars or higher.
"""
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from backend.db.models import Order, OrderItem, Product, Review

PRICE_BAND = 0.25  # +/-25% of the reference product's price


@dataclass
class ScoredProduct:
    product: Product
    score: float
    reason: str


def _reference_products(db: Session, user_id: UUID) -> list[Product]:
    purchased_ids = (
        db.query(OrderItem.product_id)
        .join(Order, Order.order_id == OrderItem.order_id)
        .filter(Order.user_id == user_id)
        .distinct()
    )
    highly_reviewed_ids = db.query(Review.product_id).filter(Review.user_id == user_id, Review.rating >= 4).distinct()

    ids = {row[0] for row in purchased_ids.all()} | {row[0] for row in highly_reviewed_ids.all()}
    if not ids:
        return []
    return db.query(Product).filter(Product.product_id.in_(ids)).all()


def content_based_candidates(db: Session, user_id: UUID, exclude_ids: set[UUID], top_k: int = 10) -> list[ScoredProduct]:
    references = _reference_products(db, user_id)
    if not references:
        return []

    scores: dict[UUID, ScoredProduct] = {}
    for ref in references:
        low, high = float(ref.price) * (1 - PRICE_BAND), float(ref.price) * (1 + PRICE_BAND)
        candidates = (
            db.query(Product)
            .filter(
                Product.category == ref.category,
                Product.brand == ref.brand,
                Product.price.between(low, high),
                ~Product.product_id.in_(exclude_ids),
                Product.product_id != ref.product_id,
            )
            .all()
        )
        for candidate in candidates:
            existing = scores.get(candidate.product_id)
            if existing is None:
                scores[candidate.product_id] = ScoredProduct(
                    product=candidate,
                    score=1.0,
                    reason=f"same brand and price range as your {ref.brand} {ref.model_name}",
                )
            else:
                existing.score += 1.0

    ranked = sorted(scores.values(), key=lambda sp: sp.score, reverse=True)
    return ranked[:top_k]
