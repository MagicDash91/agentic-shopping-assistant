"""Node-level streaming for the WebSocket chat endpoint (PRD: "streamed
responses"). Runs `graph.stream(..., stream_mode="updates")` on a worker
thread and forwards each node's completion as a progress event, ending with
the final answer -- this streams per graph-node, not per LLM token; true
token-level streaming would need every node's LLM call wired through
`astream_events`, which is a reasonable v2 upgrade once the demo is proven
out, not a v1 requirement.
"""
import asyncio
from collections.abc import AsyncIterator
from typing import Any, Optional

from backend.app.graph_runner import build_initial_state, state_to_response
from backend.graph.graph import compile_graph
from backend.memory.checkpointer import get_checkpointer


async def stream_turn(
    session_id: str, message: str, user_id: Optional[str], user_name: Optional[str]
) -> AsyncIterator[dict[str, Any]]:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    SENTINEL = object()

    def _run() -> None:
        config = {"configurable": {"thread_id": session_id}}
        try:
            with get_checkpointer() as checkpointer:
                graph = compile_graph(checkpointer)
                final_state: dict[str, Any] = {}
                for update in graph.stream(
                    build_initial_state(session_id, message, user_id, user_name),
                    config=config,
                    stream_mode="updates",
                ):
                    for node_name, node_output in update.items():
                        # "updates" mode also yields a "__interrupt__" pseudo-
                        # entry when a node raises NodeInterrupt (hitl_interrupt.py)
                        # -- its value is a list of Interrupt objects, not a node's
                        # own dict return, so .update()-ing it crashes with
                        # "cannot convert dictionary update sequence element #0
                        # to a sequence". Not a real node, so no progress event either.
                        if node_name == "__interrupt__" or not isinstance(node_output, dict):
                            continue
                        for key, value in node_output.items():
                            # Mirrors ConversationState's Annotated[..., operator.add]
                            # fields (trajectory, tool_calls, messages): plain dict.update
                            # would overwrite instead of accumulate, so the streamed
                            # response's trajectory would only ever show the last
                            # node visited instead of the full path -- concatenate
                            # when both sides are lists, matching what graph.invoke()
                            # (backend/app/graph_runner.py's REST path) gets for free
                            # from LangGraph's own reducer.
                            if isinstance(final_state.get(key), list) and isinstance(value, list):
                                final_state[key] = final_state[key] + value
                            else:
                                final_state[key] = value
                        loop.call_soon_threadsafe(
                            queue.put_nowait, {"type": "progress", "node": node_name}
                        )
                final_state.setdefault("session_id", session_id)
                loop.call_soon_threadsafe(
                    queue.put_nowait, {"type": "answer", **state_to_response(final_state)}
                )
        except Exception as exc:  # pragma: no cover - surfaced to the client instead of crashing the socket
            loop.call_soon_threadsafe(queue.put_nowait, {"type": "error", "detail": str(exc)})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, SENTINEL)

    loop.run_in_executor(None, _run)

    while True:
        item = await queue.get()
        if item is SENTINEL:
            break
        yield item
