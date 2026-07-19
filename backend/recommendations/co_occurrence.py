"""Signal 2 (PRD 8.5): products frequently bought together with items in the
user's order history, computed from order_items across ALL users' orders.
"""
from collections import Counter
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from backend.db.models import Order, OrderItem, Product


@dataclass
class CoOccurrenceScore:
    product: Product
    score: int


def _user_product_ids(db: Session, user_id: UUID) -> set[UUID]:
    rows = (
        db.query(OrderItem.product_id)
        .join(Order, Order.order_id == OrderItem.order_id)
        .filter(Order.user_id == user_id)
        .distinct()
        .all()
    )
    return {row[0] for row in rows}


def co_occurrence_candidates(db: Session, user_id: UUID, exclude_ids: set[UUID], top_k: int = 10) -> list[CoOccurrenceScore]:
    user_product_ids = _user_product_ids(db, user_id)
    if not user_product_ids:
        return []

    # Every order (by any user) that contains at least one product this
    # user has also bought.
    co_order_ids_subq = (
        db.query(OrderItem.order_id).filter(OrderItem.product_id.in_(user_product_ids)).distinct().subquery()
    )
    co_items = (
        db.query(OrderItem.product_id)
        .filter(OrderItem.order_id.in_(db.query(co_order_ids_subq.c.order_id)))
        .filter(~OrderItem.product_id.in_(exclude_ids | user_product_ids))
        .all()
    )
    counts = Counter(row[0] for row in co_items)
    if not counts:
        return []

    top_ids = [product_id for product_id, _ in counts.most_common(top_k)]
    products = {p.product_id: p for p in db.query(Product).filter(Product.product_id.in_(top_ids)).all()}
    return [CoOccurrenceScore(product=products[pid], score=counts[pid]) for pid in top_ids if pid in products]
