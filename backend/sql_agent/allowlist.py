"""Table/view allowlist the SQL Agent is allowed to see and query.

Physical DB permissions (backend/db/grants.py) are the real enforcement
mechanism; this allowlist additionally restricts what LangChain's
SQLDatabaseToolkit introspects, so the LLM never even sees `orders` or
`order_items` in its schema context -- only the per-user-scoped views.
"""

# Everything the SQL Agent's SQLDatabase wrapper is allowed to introspect
# and query. Order matters only for readability.
ALLOWED_TABLES = ["products", "reviews", "my_orders", "my_order_items"]

# Base tables the read-only role gets a direct SELECT grant on.
DIRECT_GRANT_TABLES = ["products", "reviews"]

# Views scoped by the `app.current_user_id` session variable (see
# backend/db/views.py and backend/sql_agent/toolkit.py). The role gets
# SELECT on these views but NOT on the underlying `orders` / `order_items`
# base tables, so a query that bypasses the view entirely is refused by
# Postgres itself, independent of the keyword denylist below.
USER_SCOPED_VIEWS = ["my_orders", "my_order_items"]

# Tables that exist in the schema but must never be reachable by the SQL
# Agent under any name -- kept here so a future ALLOWED_TABLES edit is
# reviewed against this list too.
NEVER_ALLOWED = ["users", "orders", "order_items", "user_preferences", "knowledge_chunks", "conversation_messages", "eval_runs"]
