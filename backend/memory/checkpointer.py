"""Short-term memory (PRD 8.7): per-session conversation state via
LangGraph's Postgres-backed checkpointer, pointed at the same Aurora
cluster as everything else. Falls back to an in-memory checkpointer when
DATABASE_URL isn't reachable (e.g. quick unit tests) so graph construction
never hard-fails on a missing DB connection.
"""
import logging
from contextlib import contextmanager

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres import PostgresSaver

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def _psycopg_conninfo() -> str:
    """PostgresSaver wants a psycopg3 conninfo string, not a SQLAlchemy URL."""
    from sqlalchemy.engine import make_url

    url = make_url(settings.database_url)
    return f"postgresql://{url.username}:{url.password}@{url.host}:{url.port}/{url.database}"


@contextmanager
def get_checkpointer():
    """Yields a ready-to-use checkpointer. Callers should use this inside a
    `with` block for the lifetime of one graph invocation, per the
    PostgresSaver context-manager pattern.

    The connection/setup and the yield are deliberately in separate try
    blocks: wrapping `yield saver` itself in a broad `except Exception` would
    also catch exceptions the *caller* raises while using the checkpointer
    (e.g. a graph.invoke() error), and re-yielding MemorySaver() in response
    to that is a second yield from the same generator -- contextlib rejects
    that with "generator didn't stop after throw()". Only a failure to
    establish the connection should fall back to MemorySaver.
    """
    try:
        saver_cm = PostgresSaver.from_conn_string(_psycopg_conninfo())
        saver = saver_cm.__enter__()
        saver.setup()
    except Exception:
        logger.warning("PostgresSaver unavailable, falling back to in-memory checkpointing.", exc_info=True)
        yield MemorySaver()
        return

    try:
        yield saver
    finally:
        saver_cm.__exit__(None, None, None)
