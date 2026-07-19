"""Single entry point that seeds the whole dummy dataset: schema, pgvector
extension, per-user views, catalog, users/orders/reviews/views, product
ratings, knowledge-chunk embeddings, and the read-only role's grants.

Run locally with `python -m data.seed.seed_runner`. In EKS this same module
is invoked by the Kubernetes seed Job that the `seed` Terraform module
creates (PRD 12.1), so no manual reseeding step is needed after a fresh
`terraform apply`.
"""
import logging
from collections import defaultdict

from sqlalchemy import text

from backend.config import get_settings
from backend.db.grants import apply_readonly_grants
from backend.db.models import Base
from backend.db.session import engine, session_scope
from backend.db.views import create_user_scoped_views
from backend.knowledge.ingest import ingest_all
from data.seed.generate_catalog import generate_products
from data.seed.generate_users_orders import generate_orders_reviews_views, generate_users

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SEED = 42
PRODUCT_COUNT = 220
USER_COUNT = 40


def _ensure_extension() -> None:
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    except Exception:
        # Aurora: the `database` Terraform module already enables pgvector;
        # the app's role may not have CREATE EXTENSION privilege there.
        logger.info("Skipping CREATE EXTENSION (likely already enabled, or role lacks privilege).")


def _ensure_readonly_role() -> None:
    """Creates the SQL Agent's read-only role if it doesn't already exist.

    This runs from inside the cluster (this script, invoked by the seed
    Kubernetes Job) rather than from Terraform's `postgresql` provider,
    because Aurora's endpoint is only reachable from within the VPC --
    `terraform apply`, run on your own machine, structurally can't connect
    to it (confirmed on a real apply: "i/o timeout" against the private IP,
    not something a retry or VPN fixes). See the comment at the top of
    infra/modules/database/main.tf for the full story.

    Locally, infra/sql/init/01_extensions_and_roles.sql already creates
    this role via docker-entrypoint-initdb.d, so this is just a no-op there
    (IF NOT EXISTS). Role name/password come from trusted config (env vars
    this project controls), not user input, so direct interpolation here is
    fine -- there's no bind-parameter form for identifiers/literals inside
    a DO block's dynamic SQL anyway.
    """
    settings = get_settings()
    role = settings.sql_agent_db_role
    password = settings.sql_agent_db_password
    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '{role}') THEN
                        CREATE ROLE "{role}" LOGIN PASSWORD '{password}';
                    END IF;
                END
                $$;
                """
            )
        )


def _update_product_ratings(db, reviews) -> None:
    ratings_by_product: dict = defaultdict(list)
    for review in reviews:
        ratings_by_product[review.product_id].append(review.rating)

    from backend.db.models import Product

    products = {p.product_id: p for p in db.query(Product).all()}
    for product_id, ratings in ratings_by_product.items():
        product = products.get(product_id)
        if product is not None:
            product.rating = round(sum(ratings) / len(ratings), 2)


def run() -> None:
    settings = get_settings()

    logger.info("Ensuring pgvector extension...")
    _ensure_extension()

    logger.info("Ensuring %s role exists...", settings.sql_agent_db_role)
    _ensure_readonly_role()

    logger.info("Creating tables...")
    Base.metadata.create_all(engine)

    logger.info("Creating per-user-scoped SQL Agent views...")
    create_user_scoped_views(engine)

    logger.info("Generating %d products...", PRODUCT_COUNT)
    products = generate_products(count=PRODUCT_COUNT, seed=SEED)

    logger.info("Generating %d users, orders, reviews, and views...", USER_COUNT)
    users = generate_users(count=USER_COUNT, seed=SEED)
    behavior = generate_orders_reviews_views(users, products, seed=SEED)

    with session_scope() as db:
        for product in products:
            db.add(product)
        for user in users:
            db.add(user)
        db.flush()

        for order in behavior["orders"]:
            db.add(order)
        for item in behavior["order_items"]:
            db.add(item)
        for review in behavior["reviews"]:
            db.add(review)
        for view in behavior["views"]:
            db.add(view)
        db.flush()

        _update_product_ratings(db, behavior["reviews"])

    logger.info("Ingesting product descriptions and reviews into the knowledge store...")
    with session_scope() as db:
        stats = ingest_all(db)
        logger.info("Ingested %s", stats)

    logger.info("Granting SELECT on the allowlisted tables/views to %s...", settings.sql_agent_db_role)
    try:
        apply_readonly_grants(engine, settings.sql_agent_db_role)
    except Exception:
        logger.warning(
            "Could not apply read-only grants (role may not exist yet -- "
            "create it via infra/sql/init locally or the `database` "
            "Terraform module in Aurora).",
            exc_info=True,
        )

    logger.info("Seed complete: %d products, %d users.", len(products), len(users))


if __name__ == "__main__":
    run()
