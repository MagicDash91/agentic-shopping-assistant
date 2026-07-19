"""Research crew (PRD 8.4): Researcher, Fact-checker, Summarizer. Triggered
when a query needs external information the internal catalog doesn't have
(e.g. real-world reliability reports).
"""
from crewai import Agent, Crew, Process, Task

from backend.crews.llm import get_crew_llm
from backend.crews.tools import crewai_tools


def build_research_crew() -> Crew:
    llm = get_crew_llm()
    tools = crewai_tools()

    researcher = Agent(
        role="Researcher",
        goal="Find current, relevant external information about the product(s) in question",
        backstory="You search the web for real-world information the internal catalog doesn't have.",
        tools=[tools["web_search"], tools["product_lookup"]],
        llm=llm,
        verbose=False,
    )
    fact_checker = Agent(
        role="Fact-checker",
        goal="Verify the researcher's findings are directly supported by the sources found, flagging anything unsupported",
        backstory="You cross-check claims against the actual search results before they reach the shopper.",
        llm=llm,
        verbose=False,
    )
    summarizer = Agent(
        role="Summarizer",
        goal="Write a concise, shopper-facing answer grounded only in fact-checked findings",
        backstory="You turn verified research into a short, clear answer for a shopper.",
        llm=llm,
        verbose=False,
    )

    research_task = Task(
        description="Research: {question}",
        expected_output="A list of relevant findings with sources.",
        agent=researcher,
    )
    fact_check_task = Task(
        description="Review the researcher's findings for '{question}' and remove or flag anything not directly supported by a source.",
        expected_output="A vetted list of findings, each backed by a source.",
        agent=fact_checker,
        context=[research_task],
    )
    summary_task = Task(
        description="Summarize the vetted findings into a short, direct answer to: {question}",
        expected_output="A concise, shopper-facing paragraph.",
        agent=summarizer,
        context=[fact_check_task],
    )

    return Crew(
        agents=[researcher, fact_checker, summarizer],
        tasks=[research_task, fact_check_task, summary_task],
        process=Process.sequential,
        verbose=False,
    )


def run_research_crew(question: str) -> str:
    result = build_research_crew().kickoff(inputs={"question": question})
    return str(result)
