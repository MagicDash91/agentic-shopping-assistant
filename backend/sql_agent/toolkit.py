"""Per-request, per-user connection to the SQL Agent's read-only DB role.

A fresh engine (NullPool) is created for every agent invocation and disposed
immediately after, and a `connect` event handler sets the `app.current_user_id`
session variable on every physical connection the engine opens -- this covers
the SQLDatabaseToolkit internally opening more than one connection during a
single agent run, which a one-off `SET` on a borrowed connection would miss.
"""
from contextlib import contextmanager
from typing import Iterator
from uuid import UUID

from langchain_community.utilities import SQLDatabase
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.pool import NullPool

from backend.config import get_settings
from backend.sql_agent.allowlist import ALLOWED_TABLES

settings = get_settings()


def _readonly_url() -> URL:
    """Same host/database as the app connection, credentials swapped for
    the dedicated read-only role (see infra/sql/init and the `database`
    Terraform module, which provisions this role in Aurora). The role's
    password is its own setting, not derived from the role name -- Aurora's
    role gets a random Terraform-generated password, so the two can't be
    assumed equal.

    Returns the URL object itself, not a string -- `str(url)` renders with
    the password masked as `***` by default (SQLAlchemy's built-in
    logging-safety behavior), which silently breaks the actual connection
    if passed to create_engine(). Passing the URL object directly avoids
    that string round-trip entirely.
    """
    url = make_url(settings.database_url)
    return url.set(username=settings.sql_agent_db_role, password=settings.sql_agent_db_password)


@contextmanager
def sql_agent_connection(user_id: UUID | None) -> Iterator[SQLDatabase]:
    engine = create_engine(
        _readonly_url(),
        poolclass=NullPool,
        future=True,
        connect_args={"options": f"-c statement_timeout={settings.sql_agent_timeout_seconds * 1000}"},
    )

    user_id_str = str(user_id) if user_id else ""

    @event.listens_for(engine, "connect")
    def _set_session_user(dbapi_connection, connection_record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("SET app.current_user_id = %s", (user_id_str,))
        cursor.close()

    try:
        # view_support=True is required -- LangChain's SQLDatabase only
        # includes plain tables in its schema reflection by default, and
        # my_orders/my_order_items (backend/db/views.py) are views, not
        # tables. Without this, include_tables validation raises
        # "not found in database" for both of them.
        db = SQLDatabase(
            engine=engine,
            include_tables=ALLOWED_TABLES,
            sample_rows_in_table_info=2,
            view_support=True,
        )
        yield db
    finally:
        engine.dispose()
