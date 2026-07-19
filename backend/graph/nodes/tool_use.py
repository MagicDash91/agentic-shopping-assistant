"""Tool-use node (PRD 8.1/8.6): invokes external tools (web search,
calculator) as function calls, then writes a short answer grounded in the
tool's output.
"""
from backend.graph.state import ConversationState
from backend.llm import get_llm
from backend.tools.calculator import calculator
from backend.tools.web_search import web_search

_TOOLS = [calculator, web_search]
_TOOLS_BY_NAME = {t.name: t for t in _TOOLS}

_ANSWER_PROMPT = """You are a shopping assistant. A tool was run on the
shopper's behalf. Write a short, direct answer using ONLY the tool result
below.

Tool: {tool_name}
Tool result: {tool_result}

Question: {message}
"""


def tool_use(state: ConversationState) -> dict:
    # get_llm(), not with_fallback() -- RunnableWithFallbacks has no
    # .bind_tools() (AttributeError). See backend/llm.py's with_fallback
    # docstring for the other call sites this same constraint hits.
    llm_with_tools = get_llm().bind_tools(_TOOLS)
    message = state["current_message"]
    ai_message = llm_with_tools.invoke(message)

    tool_calls_made = []
    if not getattr(ai_message, "tool_calls", None):
        return {"final_answer": ai_message.content, "trajectory": ["tool_use"]}

    call = ai_message.tool_calls[0]
    tool = _TOOLS_BY_NAME.get(call["name"])
    tool_result = tool.invoke(call["args"]) if tool else f"Unknown tool: {call['name']}"
    tool_calls_made.append({"tool": call["name"], "args": call["args"], "result": tool_result})

    answer_response = with_fallback().invoke(
        _ANSWER_PROMPT.format(tool_name=call["name"], tool_result=tool_result, message=message)
    )
    answer = answer_response.content if hasattr(answer_response, "content") else str(answer_response)

    return {
        "final_answer": answer,
        "tool_calls": tool_calls_made,
        "trajectory": ["tool_use"],
    }
