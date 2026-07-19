"""Idempotently grants the SQL Agent's read-only role SELECT on its allowlisted
tables. Run once after tables exist (seed_runner calls this automatically).

Kept separate from models.py because it encodes a security decision — the
allowlist here MUST match backend/sql_agent/allowlist.py, which is what the
LangChain SQLDatabaseToolkit is told the schema even contains.
"""
from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.sql_agent.allowlist import ALLOWED_TABLES


def apply_readonly_grants(engine: Engine, role: str) -> None:
    with engine.begin() as conn:
        for table in ALLOWED_TABLES:
            conn.execute(text(f'GRANT SELECT ON {table} TO "{role}"'))
        # Sequences aren't needed for SELECT-only access; explicitly no
        # INSERT/UPDATE/DELETE/TRUNCATE grants are ever issued to this role.
