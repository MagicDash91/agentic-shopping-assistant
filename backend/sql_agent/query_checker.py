"""Deterministic gate every generated SQL string passes through before it
reaches the database -- independent of (and in addition to) the read-only
DB role and the table allowlist. Pure functions, no LLM calls, so this is
the one SQL-agent module fully unit-testable offline.
"""
import re

DENYLIST_KEYWORDS = [
    "DROP",
    "DELETE",
    "UPDATE",
    "ALTER",
    "INSERT",
    "TRUNCATE",
    "GRANT",
    "REVOKE",
    "CREATE",
    "EXECUTE",
    "CALL",
    "COPY",
    "VACUUM",
    "REINDEX",
]

# Matches denylisted keywords as whole words only, so e.g. a product named
# "Updated Pro Max" in a string literal doesn't false-positive on UPDATE.
_DENYLIST_PATTERN = re.compile(r"\b(" + "|".join(DENYLIST_KEYWORDS) + r")\b", re.IGNORECASE)

_LEADING_KEYWORD_PATTERN = re.compile(r"^\s*(WITH|SELECT)\b", re.IGNORECASE)


class QueryRejected(Exception):
    """Raised when a generated SQL string fails the safety checks."""


def check_query(sql: str) -> str:
    """Validates `sql` and returns it unchanged if it passes.

    Enforces:
      - non-empty, single statement (no `;`-separated stacked queries)
      - starts with SELECT or WITH (read-only shape)
      - none of DENYLIST_KEYWORDS appear as a whole word anywhere
    Table/row-level enforcement is NOT this function's job -- that's the
    allowlist (backend/sql_agent/allowlist.py) plus the DB role/views.
    """
    if not sql or not sql.strip():
        raise QueryRejected("Empty query.")

    stripped = sql.strip()
    # Allow one optional trailing semicolon, reject anything after it.
    body = stripped[:-1] if stripped.endswith(";") else stripped
    if ";" in body:
        raise QueryRejected("Multiple statements are not allowed.")

    if not _LEADING_KEYWORD_PATTERN.match(body):
        raise QueryRejected("Only SELECT / WITH statements are allowed.")

    match = _DENYLIST_PATTERN.search(body)
    if match:
        raise QueryRejected(f"Query contains a disallowed keyword: {match.group(1).upper()}")

    return stripped


def ensure_row_limit(sql: str, max_rows: int) -> str:
    """Appends a LIMIT clause if the query doesn't already have one at the
    top level. Naive but sufficient for the SELECT/WITH shapes this agent
    is restricted to producing -- it does not attempt to parse subqueries.
    """
    body = sql.rstrip().rstrip(";")
    if re.search(r"\bLIMIT\s+\d+\s*$", body, re.IGNORECASE):
        return body
    return f"{body} LIMIT {max_rows}"
