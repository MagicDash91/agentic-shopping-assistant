"""Delegate-to-crew node (PRD 8.1): invokes the Research, Analysis, or
Recommendation crew (chosen by intent_router) and folds the result back
into graph state.
"""
import uuid

from backend.crews.analysis_crew import run_analysis_crew
from backend.crews.recommendation_crew import run_recommendation_crew
from backend.crews.research_crew import run_research_crew
from backend.graph.state import ConversationState


def delegate_to_crew(state: ConversationState) -> dict:
    crew_name = state.get("crew") or "research"
    question = state["current_message"]
    products: list = []

    if crew_name == "analysis":
        answer = run_analysis_crew(question)
    elif crew_name == "recommendation":
        user_id = state.get("user_id")
        user_name = state.get("user_name") or "there"
        if not user_id:
            answer = "I need to know which shopper you are to give a personalized recommendation."
        else:
            crew_output = run_recommendation_crew(uuid.UUID(user_id), user_name)
            answer = crew_output["answer"]
            products = crew_output["products"]
    else:
        answer = run_research_crew(question)

    return {
        "crew_result": {"crew": crew_name, "output": answer},
        "final_answer": answer,
        "products": products,
        "trajectory": ["delegate_to_crew"],
    }
