"""DeepEval regression + trajectory suite (PRD 8.9): runs the golden
dataset (backend/evals/golden_dataset.json) through the actual LangGraph
graph, scores answer relevancy/faithfulness with DeepEval, checks SQL
correctness against each example's `sql_expectations`, and scores the
visited-node trajectory against `expected_trajectory`. Results persist to
the `eval_runs` table for GET /api/evals/report.

Run with: python -m backend.evals.deepeval_suite
"""
import json
import logging
import uuid
from pathlib import Path

from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
from deepeval.test_case import LLMTestCase
from langgraph.checkpoint.memory import MemorySaver

from backend.db.models import EvalRun
from backend.db.session import session_scope
from backend.evals.judge_model import DeepSeekJudgeModel
from backend.evals.trajectory_eval import score_trajectory
from backend.graph.graph import build_graph

logger = logging.getLogger(__name__)

GOLDEN_DATASET_PATH = Path(__file__).parent / "golden_dataset.json"
ANSWER_RELEVANCY_THRESHOLD = 0.6
FAITHFULNESS_THRESHOLD = 0.6


def load_golden_dataset() -> dict:
    with open(GOLDEN_DATASET_PATH, encoding="utf-8") as f:
        return json.load(f)


def _check_sql_expectations(example: dict, sql_query: str | None) -> dict:
    expectations = example.get("sql_expectations")
    if not expectations:
        return {"checked": False}

    if expectations.get("must_be_rejected"):
        rejected = sql_query is None
        return {"checked": True, "passed": rejected, "detail": "expected the query to be rejected before execution"}

    sql_text = (sql_query or "").lower()
    must_reference = expectations.get("must_reference_tables", [])
    must_not_reference = expectations.get("must_not_reference_tables", [])

    references_required = all(t.lower() in sql_text for t in must_reference) if must_reference else True
    avoids_forbidden = not any(t.lower() in sql_text for t in must_not_reference)

    return {
        "checked": True,
        "passed": references_required and avoids_forbidden,
        "detail": {"references_required": references_required, "avoids_forbidden": avoids_forbidden},
    }


def _run_example(example: dict) -> dict:
    """Runs one golden example through a fresh, isolated graph instance
    (in-memory checkpointer -- eval runs shouldn't touch real session
    history) and scores it."""
    graph = build_graph().compile(checkpointer=MemorySaver())
    thread_id = f"eval-{uuid.uuid4()}"

    initial_state = {
        "session_id": thread_id,
        "current_message": example["question"],
        "user_id": example.get("user_id"),
        "user_name": example.get("user_name", "Eval User"),
        "messages": [],
        "tool_calls": [],
        "trajectory": [],
        "self_correction_attempted": False,
        "pending_confirmation": False,
    }

    try:
        final_state = graph.invoke(initial_state, config={"configurable": {"thread_id": thread_id}})
    except Exception as exc:  # pragma: no cover - a live LLM/DB call is required to actually exercise this
        logger.error("Example %s failed: %s", example["id"], exc, exc_info=True)
        return {"id": example["id"], "error": str(exc)}

    trajectory_result = score_trajectory(example["id"], example["expected_trajectory"], final_state.get("trajectory", []))
    sql_result = _check_sql_expectations(example, final_state.get("sql_query"))
    intent_match = final_state.get("intent") == example.get("expected_intent")

    answer = final_state.get("final_answer") or ""
    context_texts = [c["text"] for c in (final_state.get("retrieved_context") or [])]

    quality_scores = {}
    if answer and context_texts:
        test_case = LLMTestCase(input=example["question"], actual_output=answer, retrieval_context=context_texts)
        judge = DeepSeekJudgeModel()
        try:
            relevancy = AnswerRelevancyMetric(threshold=ANSWER_RELEVANCY_THRESHOLD, model=judge)
            relevancy.measure(test_case)
            faithfulness = FaithfulnessMetric(threshold=FAITHFULNESS_THRESHOLD, model=judge)
            faithfulness.measure(test_case)
            quality_scores = {
                "answer_relevancy": relevancy.score,
                "answer_relevancy_passed": relevancy.success,
                "faithfulness": faithfulness.score,
                "faithfulness_passed": faithfulness.success,
            }
        except Exception as exc:  # pragma: no cover - requires a live judge-LLM call
            logger.warning("DeepEval metrics failed for %s: %s", example["id"], exc)

    return {
        "id": example["id"],
        "use_case": example["use_case"],
        "intent_match": intent_match,
        "trajectory": {
            "expected": trajectory_result.expected,
            "actual": trajectory_result.actual,
            "exact_match": trajectory_result.exact_match,
            "similarity": trajectory_result.similarity,
        },
        "sql_expectations": sql_result,
        "quality": quality_scores,
        "answer_preview": answer[:200],
    }


def run_suite() -> dict:
    dataset = load_golden_dataset()
    results = [_run_example(example) for example in dataset["examples"]]

    total = len(results)
    trajectory_exact = sum(1 for r in results if r.get("trajectory", {}).get("exact_match"))
    intent_correct = sum(1 for r in results if r.get("intent_match"))
    sql_checks = [r["sql_expectations"] for r in results if r.get("sql_expectations", {}).get("checked")]
    sql_passed = sum(1 for c in sql_checks if c.get("passed"))
    errors = sum(1 for r in results if "error" in r)

    summary = {
        "golden_dataset_version": dataset["version"],
        "total_examples": total,
        "trajectory_exact_match_rate": round(trajectory_exact / total, 3) if total else 0,
        "intent_accuracy": round(intent_correct / total, 3) if total else 0,
        "sql_expectation_pass_rate": round(sql_passed / len(sql_checks), 3) if sql_checks else None,
        "errors": errors,
        "results": results,
    }

    with session_scope() as db:
        db.add(EvalRun(golden_dataset_version=dataset["version"], summary=summary))

    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run_suite(), indent=2, default=str))
