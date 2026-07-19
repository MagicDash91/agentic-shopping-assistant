"""Analysis crew (PRD 8.4): Extractor, Analyst, Critic. Triggered when a
query requires structured comparison or reasoning across multiple products'
specs.
"""
from crewai import Agent, Crew, Process, Task

from backend.crews.llm import get_crew_llm
from backend.crews.tools import crewai_tools


def build_analysis_crew() -> Crew:
    llm = get_crew_llm()
    tools = crewai_tools()

    extractor = Agent(
        role="Extractor",
        goal="Pull the exact specs needed to answer the comparison question from the catalog",
        backstory="You look up real product specs; you never estimate or invent a number.",
        tools=[tools["product_lookup"]],
        llm=llm,
        verbose=False,
    )
    analyst = Agent(
        role="Analyst",
        goal="Compare the extracted specs and determine what actually differs and why it matters",
        backstory="You reason over verified specs to produce a clear comparison.",
        tools=[tools["calculator"]],
        llm=llm,
        verbose=False,
    )
    critic = Agent(
        role="Critic",
        goal="Check the analysis only uses the extracted specs and isn't overstating a difference",
        backstory="You catch overreach before a comparison reaches the shopper.",
        llm=llm,
        verbose=False,
    )

    extract_task = Task(
        description="Extract the specs needed to answer: {question}",
        expected_output="Exact spec values per product, from the catalog only.",
        agent=extractor,
    )
    analyze_task = Task(
        description="Using only the extracted specs, answer: {question}",
        expected_output="A direct comparison with the deciding spec(s) called out.",
        agent=analyst,
        context=[extract_task],
    )
    critique_task = Task(
        description="Review the analysis for '{question}': does it only use the extracted specs? Fix any overreach, then give the final answer.",
        expected_output="A final, accurate comparison paragraph for the shopper.",
        agent=critic,
        context=[extract_task, analyze_task],
    )

    return Crew(
        agents=[extractor, analyst, critic],
        tasks=[extract_task, analyze_task, critique_task],
        process=Process.sequential,
        verbose=False,
    )


def run_analysis_crew(question: str) -> str:
    result = build_analysis_crew().kickoff(inputs={"question": question})
    return str(result)
