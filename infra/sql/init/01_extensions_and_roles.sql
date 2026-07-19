-- Runs once on first Postgres container init (local dev only).
-- Aurora equivalent of this is applied by the `database` Terraform module.

CREATE EXTENSION IF NOT EXISTS vector;

-- Dedicated read-only role for the LangChain SQL Agent. The application
-- connects as `ecommerce` for writes (seeding, checkpointing); the SQL
-- Agent connects as this role so it physically cannot write/update/delete.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'sql_agent_readonly') THEN
        CREATE ROLE sql_agent_readonly LOGIN PASSWORD 'sql_agent_readonly';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE ecommerce_agent TO sql_agent_readonly;
GRANT USAGE ON SCHEMA public TO sql_agent_readonly;

-- Table-level grants are applied after the app creates its tables, via
-- backend/db/grants.py (idempotent, run as part of `seed_runner`).
