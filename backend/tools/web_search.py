"""Web search tool (PRD 8.6): Tavily, used by the Research crew and general
"what's new" queries the internal catalog can't answer."""
from langchain_core.tools import tool

from backend.config import get_settings

settings = get_settings()


@tool("web_search")
def web_search(query: str) -> str:
    """Search the web for current, external information not in the product
    catalog -- e.g. real-world reliability reports or recent reviews."""
    if not settings.tavily_api_key:
        return "Web search is not configured (no TAVILY_API_KEY set)."

    from tavily import TavilyClient

    client = TavilyClient(api_key=settings.tavily_api_key)
    response = client.search(query, max_results=5)
    results = response.get("results", [])
    if not results:
        return "No web results found."

    lines = [f"- {r.get('title', '')}: {r.get('content', '')[:300]} ({r.get('url', '')})" for r in results]
    return "\n".join(lines)
