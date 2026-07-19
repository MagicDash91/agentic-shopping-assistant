"""Thin re-export so the Guardrails node (PRD 8.1/8.8) can validate
generated SQL through the same `backend.guardrails` surface it uses for
input/output checks, without every caller needing to know the SQL Agent's
internal module layout. The actual checker lives in backend/sql_agent --
that's the module with DB/security context, this just exposes it here.
"""
from backend.sql_agent.query_checker import QueryRejected, check_query, ensure_row_limit

__all__ = ["QueryRejected", "check_query", "ensure_row_limit"]
