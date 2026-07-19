"""Creates the per-user-scoped SQL views the SQL Agent allowlist exposes.

`my_orders` / `my_order_items` filter by the `app.current_user_id` Postgres
session variable, which backend/sql_agent/toolkit.py sets on every new
connection before an agent invocation runs. A query against these views
with no session variable set (or a mismatched one) simply returns zero rows
-- the scoping fails closed, not open.
"""
from sqlalchemy import text
from sqlalchemy.engine import Engine

CREATE_VIEWS_SQL = """
CREATE OR REPLACE VIEW my_orders AS
SELECT order_id, user_id, order_date, status, total_amount
FROM orders
WHERE user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid;

CREATE OR REPLACE VIEW my_order_items AS
SELECT oi.order_item_id, oi.order_id, oi.product_id, oi.quantity, oi.unit_price
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
WHERE o.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid;
"""


def create_user_scoped_views(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text(CREATE_VIEWS_SQL))
