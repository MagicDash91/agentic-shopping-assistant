"""CrewAI requires its own `crewai.LLM` (litellm-backed) instance -- it does
not accept a LangChain BaseLanguageModel like backend.llm's ChatOpenAI. Same
DeepSeek model/key, different wrapper, since litellm has a native `deepseek/`
provider prefix.
"""
from crewai import LLM

from backend.config import get_settings

settings = get_settings()


def get_crew_llm(temperature: float = 0.3) -> LLM:
    return LLM(
        model=f"deepseek/{settings.deepseek_model}",
        api_key=settings.deepseek_api_key or "unset",
        temperature=temperature,
    )
