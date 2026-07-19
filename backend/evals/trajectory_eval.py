"""Trajectory evaluation (PRD 8.9): compares the sequence of nodes an agent
run actually visited against the golden dataset's `expected_trajectory`,
closing the gap the PRD calls out from earlier agentic-AI project reviews
(answer-only scoring misses a run that reached the right answer via the
wrong path).
"""
from dataclasses import dataclass


@dataclass
class TrajectoryResult:
    example_id: str
    expected: list[str]
    actual: list[str]
    exact_match: bool
    similarity: float  # 1 - normalized edit distance


def _levenshtein(a: list[str], b: list[str]) -> int:
    if not a:
        return len(b)
    if not b:
        return len(a)

    prev = list(range(len(b) + 1))
    for i, item_a in enumerate(a, start=1):
        curr = [i] + [0] * len(b)
        for j, item_b in enumerate(b, start=1):
            cost = 0 if item_a == item_b else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def score_trajectory(example_id: str, expected: list[str], actual: list[str]) -> TrajectoryResult:
    distance = _levenshtein(expected, actual)
    longest = max(len(expected), len(actual), 1)
    similarity = 1 - (distance / longest)
    return TrajectoryResult(
        example_id=example_id,
        expected=expected,
        actual=actual,
        exact_match=(expected == actual),
        similarity=round(similarity, 3),
    )
