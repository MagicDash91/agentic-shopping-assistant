"""Wraps DeepSeek as DeepEval's judge model, so the eval suite doesn't need
a separate OPENAI_API_KEY -- DeepEval's built-in metrics default to an
OpenAI judge model unless one is explicitly supplied.
"""
from deepeval.models.base_model import DeepEvalBaseLLM

from backend.llm import get_llm


class DeepSeekJudgeModel(DeepEvalBaseLLM):
    def load_model(self):
        return get_llm()

    def generate(self, prompt: str) -> str:
        response = self.model.invoke(prompt)
        return response.content if hasattr(response, "content") else str(response)

    async def a_generate(self, prompt: str) -> str:
        response = await self.model.ainvoke(prompt)
        return response.content if hasattr(response, "content") else str(response)

    def get_model_name(self) -> str:
        return "deepseek-chat (via backend.llm)"
