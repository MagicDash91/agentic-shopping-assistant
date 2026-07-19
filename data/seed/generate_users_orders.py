"""Generates seeded users, orders, order_items, reviews, and product_views
(PRD 7.3) so the recommendation engine and order-history use cases have real
data from day one. Deliberately gives each user a lopsided category/brand
preference so content-based similarity and co-occurrence signals have
something real to find (PRD risk: "recommendations feel generic with sparse
seeded data").

User.user_id and Order.order_id are assigned explicitly rather than left to
their column defaults, for the same reason as Product.product_id in
generate_catalog.py: this module reads `.user_id`/`.order_id` off those
objects (to build orders/order_items) before anything is ever flushed to the
database, and SQLAlchemy's Python-side `default=uuid.uuid4` doesn't populate
until INSERT time.
"""
import random
import uuid
from datetime import datetime, timedelta

from faker import Faker

from backend.db.models import Order, OrderItem, OrderStatus, Product, ProductView, Review, User

REVIEW_SNIPPETS_POSITIVE = [
    "Exactly what I needed, works great for {use_case}.",
    "Really happy with this purchase, battery life is solid.",
    "Great value for the price, would buy again.",
    "Performance has been excellent so far.",
]
REVIEW_SNIPPETS_MIXED = [
    "Does the job but nothing special.",
    "Good hardware, software could be better.",
    "Decent for the price but the camera is average.",
]


def generate_users(count: int = 40, seed: int = 42) -> list[User]:
    fake = Faker()
    Faker.seed(seed)
    users = []
    for _ in range(count):
        users.append(User(user_id=uuid.uuid4(), name=fake.name(), email=fake.unique.email()))
    return users


def _weighted_products_for_user(rng: random.Random, products: list[Product]) -> list[Product]:
    """Picks a preferred category + 1-2 preferred brands for a user, then
    returns a product pool weighted toward that preference so purchase
    history has a discoverable pattern."""
    preferred_category = rng.choice(list({p.category for p in products}))
    category_products = [p for p in products if p.category == preferred_category]
    preferred_brands = rng.sample(sorted({p.brand for p in category_products}), k=min(2, len({p.brand for p in category_products})))

    weighted = [p for p in category_products if p.brand in preferred_brands] * 4
    weighted += category_products
    weighted += products
    return weighted


def generate_orders_reviews_views(
    users: list[User],
    products: list[Product],
    seed: int = 42,
    max_orders_per_user: int = 6,
) -> dict:
    rng = random.Random(seed)
    fake = Faker()
    Faker.seed(seed)

    orders: list[Order] = []
    order_items: list[OrderItem] = []
    reviews: list[Review] = []
    views: list[ProductView] = []

    for user in users:
        pool = _weighted_products_for_user(rng, products)
        order_count = rng.randint(1, max_orders_per_user)

        for _ in range(order_count):
            order_date = datetime.utcnow() - timedelta(days=rng.randint(1, 720))
            item_count = rng.randint(1, 3)
            chosen = rng.sample(pool, k=min(item_count, len(pool)))

            order = Order(
                order_id=uuid.uuid4(),
                user_id=user.user_id,
                order_date=order_date,
                status=OrderStatus.completed,
                total_amount=0,
            )
            total = 0.0
            for product in chosen:
                quantity = rng.randint(1, 2)
                item = OrderItem(
                    order_id=order.order_id,
                    product_id=product.product_id,
                    quantity=quantity,
                    unit_price=product.price,
                )
                total += float(product.price) * quantity
                order_items.append(item)

                # Purchasers sometimes leave a review.
                if rng.random() < 0.5:
                    rating = rng.choices([3, 4, 5], weights=[1, 3, 4])[0]
                    template = rng.choice(REVIEW_SNIPPETS_POSITIVE if rating >= 4 else REVIEW_SNIPPETS_MIXED)
                    reviews.append(
                        Review(
                            product_id=product.product_id,
                            user_id=user.user_id,
                            rating=rating,
                            review_text=template.format(use_case="daily use"),
                            created_at=order_date + timedelta(days=rng.randint(2, 30)),
                        )
                    )

            order.total_amount = round(total, 2)
            orders.append(order)

        # Browsing signal beyond purchases: a handful of product_views,
        # also weighted toward the same preference pool.
        for _ in range(rng.randint(3, 12)):
            product = rng.choice(pool)
            views.append(
                ProductView(
                    user_id=user.user_id,
                    product_id=product.product_id,
                    viewed_at=datetime.utcnow() - timedelta(days=rng.randint(0, 720)),
                )
            )

    return {"orders": orders, "order_items": order_items, "reviews": reviews, "views": views}
