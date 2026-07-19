"""Builds the LangChain SQL Agent used by the LangGraph SQL query node.

Every generated SQL string passes through `check_query` + `ensure_row_limit`
inside SafeQuerySQLDatabaseTool._run before it ever reaches `db.run_no_throw`
-- this is on top of, not instead of, the read-only role / table allowlist /
per-user views. Losing any one of these layers still leaves the others.
"""
from typing import Any, Optional, Sequence, Union
from uuid import UUID

from langchain_community.agent_toolkits.sql.base import create_sql_agent
from langchain_community.agent_toolkits.sql.prompt import SQL_PREFIX
from langchain_community.agent_toolkits.sql.toolkit import SQLDatabaseToolkit
from langchain_community.tools.sql_database.tool import QuerySQLDataBaseTool
from langchain_core.callbacks import CallbackManagerForToolRun
from langchain_core.language_models import BaseLanguageModel
from sqlalchemy import text

from backend.config import get_settings
from backend.db.models import Product
from backend.db.session import session_scope
from backend.sql_agent.query_checker import QueryRejected, check_query, ensure_row_limit
from backend.sql_agent.toolkit import sql_agent_connection

settings = get_settings()

# Nudges the agent to keep product_id in its SELECT whenever it queries
# products, even if the shopper didn't ask for it -- that's the only column
# run_sql_agent can use afterward to resolve results into product cards for
# the storefront UI (see _resolve_products below). Purely a prompt hint, not
# enforced -- if the agent omits it, run_sql_agent just returns no cards.
_CARD_HINT = (
    "\nWhen your final query selects from the products table, always "
    "include the product_id column in the SELECT list, even if the "
    "shopper didn't ask for it by name."
)


class SafeQuerySQLDatabaseTool(QuerySQLDataBaseTool):
    """Drop-in replacement for the toolkit's default query-execution tool
    that enforces the denylist/single-statement/row-limit checks first."""

    def _run(
        self,
        query: str,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> Union[str, Sequence[dict], object]:
        try:
            safe_query = check_query(query)
            safe_query = ensure_row_limit(safe_query, settings.sql_agent_max_rows)
        except QueryRejected as exc:
            return f"Query rejected by safety checker: {exc}"
        return self.db.run_no_throw(safe_query)


class SafeSQLDatabaseToolkit(SQLDatabaseToolkit):
    """Same four tools as SQLDatabaseToolkit, with `sql_db_query` swapped for
    SafeQuerySQLDatabaseTool. SQLDatabaseToolkit.get_tools() builds a fresh
    tool list from self.db/self.llm on every call rather than caching, so
    the swap has to happen inside an overridden get_tools(), not after."""

    def get_tools(self) -> list:
        tools = super().get_tools()
        return [
            SafeQuerySQLDatabaseTool(db=self.db, description=tool.description)
            if isinstance(tool, QuerySQLDataBaseTool)
            else tool
            for tool in tools
        ]


def _build_safe_toolkit(db, llm: BaseLanguageModel) -> SQLDatabaseToolkit:
    return SafeSQLDatabaseToolkit(db=db, llm=llm)


def _last_successful_query(intermediate_steps: list) -> Optional[str]:
    """Scans intermediate_steps in reverse for the last sql_db_query call
    that wasn't rejected by the safety checker -- that's the query whose
    results the agent actually reasoned from to write its final answer."""
    for action, observation in reversed(intermediate_steps or []):
        if getattr(action, "tool", None) != "sql_db_query":
            continue
        if isinstance(observation, str) and observation.startswith("Query rejected by safety checker"):
            continue
        tool_input = getattr(action, "tool_input", None)
        if isinstance(tool_input, dict):
            return tool_input.get("query")
        if isinstance(tool_input, str):
            return tool_input
    return None


def _rows_for_cards(query: str, user_id: Optional[UUID]) -> list[dict[str, Any]]:
    """Re-executes the agent's last successful query (through the same
    read-only, per-user-scoped connection) to get structured rows -- the
    agent's own tool call only returns a stringified result, not something
    a frontend can render as product cards."""
    try:
        safe_query = ensure_row_limit(check_query(query), settings.sql_agent_max_rows)
    except QueryRejected:
        return []

    with sql_agent_connection(user_id) as db:
        with db._engine.connect() as conn:
            result = conn.execute(text(safe_query))
            return [dict(row) for row in result.mappings()]


def _resolve_products(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """If the query's result rows include product_id, looks the full
    products up (real read-write session, not the SQL Agent's readonly
    role) so the storefront UI gets consistent card fields regardless of
    which columns the agent happened to SELECT."""
    id_column = next((col for col in (rows[0].keys() if rows else []) if col.lower() == "product_id"), None)
    if not id_column:
        return []

    # dict.fromkeys, not a set: preserves the agent's own result ordering
    # (e.g. "cheapest first") while still deduping repeated ids.
    product_ids = list(dict.fromkeys(row[id_column] for row in rows if row.get(id_column) is not None))
    if not product_ids:
        return []

    with session_scope() as db:
        products = db.query(Product).filter(Product.product_id.in_(product_ids)).all()
        # Preserve the agent's own result ordering (e.g. "cheapest first").
        by_id = {p.product_id: p for p in products}
        ordered = [by_id[pid] for pid in product_ids if pid in by_id]
        return [
            {
                "product_id": str(p.product_id),
                "brand": p.brand,
                "model_name": p.model_name,
                "price": float(p.price),
                "category": p.category.value,
                "rating": float(p.rating),
            }
            for p in ordered
        ]


def run_sql_agent(question: str, user_id: Optional[UUID], llm: BaseLanguageModel) -> dict:
    """Runs one natural-language question through the SQL Agent, scoped to
    `user_id` for any order/order_item access. Returns a dict with the
    agent's final answer text, whatever intermediate SQL was captured, and
    (when the query touched the products table) a `products` list of clean
    card data for the storefront UI.
    """
    with sql_agent_connection(user_id) as db:
        toolkit = _build_safe_toolkit(db, llm)
        agent_executor = create_sql_agent(
            llm=llm,
            toolkit=toolkit,
            agent_type="tool-calling",
            verbose=False,
            max_iterations=8,
            top_k=settings.sql_agent_max_rows,
            prefix=SQL_PREFIX + _CARD_HINT,
            # AgentExecutor.return_intermediate_steps defaults to False --
            # without this, result["intermediate_steps"] is always [], and
            # both _first_query_from_steps and _last_successful_query
            # silently find nothing to work with.
            agent_executor_kwargs={"return_intermediate_steps": True},
        )
        result = agent_executor.invoke({"input": question})

    intermediate_steps = result.get("intermediate_steps", [])
    last_query = _last_successful_query(intermediate_steps)
    products = _resolve_products(_rows_for_cards(last_query, user_id)) if last_query else []

    return {
        "answer": result.get("output", ""),
        "intermediate_steps": intermediate_steps,
        "products": products,
    }
