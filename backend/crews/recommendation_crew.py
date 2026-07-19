"""Recommendation crew (PRD 8.4/8.5): History analyzer, Recommender.

Ranking itself stays deterministic (backend.recommendations.engine),
wrapped as a tool rather than left to the LLM, so a recommendation can never
cite a product the shopper didn't actually buy/co-purchase-adjacent to --
the crew's LLM work is presenting the precomputed, already-grounded
candidates, not inventing the ranking.
"""
from uuid import UUID

from crewai import Agent, Crew, Process, Task
from crewai.tools import tool as crewai_tool

from backend.crews.llm import get_crew_llm
from backend.db.session import session_scope
from backend.recommendations.engine import recommend_for_user


def _candidates_tool(user_id: UUID, user_name: str, captured: list):
    """`captured` is a plain list the caller already holds a reference to --
    a closure variable, not a pydantic field, since crewai_tool wraps a bare
    function rather than a BaseTool model. Populated as a side effect so
    run_recommendation_crew can return the structured ranking (for product
    cards) without computing it -- and its LLM explanations -- a second time.
    """

    @crewai_tool("get_recommendation_candidates")
    def get_recommendation_candidates() -> str:
        """Returns this shopper's ranked candidate products (content-based +
        co-occurrence signals) with pre-written, grounded explanations.
        Computed deterministically -- do not invent alternatives."""
        with session_scope() as db:
            recommendations = recommend_for_user(db, user_id, user_name, top_n=5)
        captured.clear()
        captured.extend(recommendations)
        if not recommendations:
            return "No recommendation candidates available (this shopper has no order/review history yet)."
        return "\n".join(
            f"{r['brand']} {r['model_name']} (${r['price']}, score {r['score']}): {r['explanation']}"
            for r in recommendations
        )

    return get_recommendation_candidates


def build_recommendation_crew(user_id: UUID, user_name: str, captured: list) -> Crew:
    llm = get_crew_llm()
    candidates_tool = _candidates_tool(user_id, user_name, captured)

    history_analyzer = Agent(
        role="History analyzer",
        goal="Pull the shopper's purchase-history-based candidate products",
        backstory="You retrieve the precomputed content-based and co-occurrence signals for this shopper; you never guess at their history.",
        tools=[candidates_tool],
        llm=llm,
        verbose=False,
    )
    recommender = Agent(
        role="Recommender",
        goal="Present the top candidates to the shopper in a short, natural response",
        backstory="You turn a ranked candidate list into a friendly, specific recommendation message.",
        llm=llm,
        verbose=False,
    )

    pull_task = Task(
        # Deliberately imperative and explicit ("call the tool now", "verbatim") --
        # a softer phrasing like "Pull this shopper's recommendation
        # candidates" reliably let DeepSeek (via litellm) skip the tool call
        # entirely and either narrate an intention to call it or hallucinate
        # generic, catalog-unrelated products instead (observed live: bags
        # and furniture recommended for an electronics storefront). This
        # phrasing was verified to force the actual tool call in testing.
        description=(
            "Call the get_recommendation_candidates tool right now with no "
            "arguments, then return its exact output verbatim as your final "
            "answer. Do not summarize, paraphrase, or answer without calling "
            "the tool first."
        ),
        expected_output="The exact, verbatim output of the get_recommendation_candidates tool.",
        agent=history_analyzer,
    )
    present_task = Task(
        description=(
            "Present the top 2-3 candidates from the previous task's output "
            "to the shopper as a short, natural recommendation message. Use "
            "ONLY the exact product names, prices, and explanations given -- "
            "never substitute, invent, or add a product not in that list."
        ),
        expected_output="A short, natural-language recommendation message.",
        agent=recommender,
        context=[pull_task],
    )

    return Crew(
        agents=[history_analyzer, recommender],
        tasks=[pull_task, present_task],
        process=Process.sequential,
        verbose=False,
    )


def run_recommendation_crew(user_id: UUID, user_name: str) -> dict:
    """Returns {"answer": <crew's natural-language message>, "products":
    <structured ranking, for the storefront UI's product cards>}."""
    captured: list = []
    result = build_recommendation_crew(user_id, user_name, captured).kickoff()
    return {"answer": str(result), "products": captured}
