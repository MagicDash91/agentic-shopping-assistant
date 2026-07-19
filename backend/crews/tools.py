"""Tools CrewAI agents use to ground their work in real catalog data instead
of inventing specs. Wraps the existing LangChain @tool functions for CrewAI
via BaseTool.from_langchain, plus a DB-backed product lookup that crew
agents need but the LangGraph SQL Agent (scoped to the SQL query node, with
its own read-only role) doesn't expose to them.
"""
from crewai.tools import BaseTool
from langchain_core.tools import tool

from backend.db.models import Product
from backend.db.session import session_scope
from backend.tools.calculator import calculator as _calculator
from backend.tools.web_search import web_search as _web_search


@tool("product_lookup")
def product_lookup(query: str) -> str:
    """Look up products by brand and/or model name (case-insensitive
    partial match). Returns specs, price, and rating for up to 5 matches --
    use this instead of guessing at specs."""
    with session_scope() as db:
        pattern = f"%{query.strip()}%"
        products = (
            db.query(Product)
            .filter((Product.brand.ilike(pattern)) | (Product.model_name.ilike(pattern)))
            .limit(5)
            .all()
        )
        if not products:
            return f"No products found matching '{query}'."
        return "\n".join(
            f"{p.brand} {p.model_name} ({p.category.value}): ${p.price}, rating {p.rating}/5, specs: {p.specs}"
            for p in products
        )


def crewai_tools() -> dict[str, BaseTool]:
    return {
        "product_lookup": BaseTool.from_langchain(product_lookup),
        "calculator": BaseTool.from_langchain(_calculator),
        "web_search": BaseTool.from_langchain(_web_search),
    }
