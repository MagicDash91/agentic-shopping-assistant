"""Central application settings, loaded from environment / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"

    # LLM providers
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "deepseek/deepseek-chat"

    # Embeddings
    embedding_provider: str = "hosted"
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_fallback_model: str = "all-MiniLM-L6-v2"

    # Tools
    tavily_api_key: str = ""

    # Data layer -- read-write, used by everything except the SQL Agent
    database_url: str = "postgresql+psycopg2://ecommerce:ecommerce@localhost:5432/ecommerce_agent"
    redis_url: str = "redis://localhost:6379/0"

    # SQL Agent connects as this dedicated read-only role instead of the
    # app's read-write user (backend/sql_agent/toolkit.py) -- password is
    # separate from database_url's, not derived from the role name.
    sql_agent_db_role: str = "sql_agent_readonly"
    sql_agent_db_password: str = "sql_agent_readonly"
    sql_agent_max_rows: int = 200
    sql_agent_timeout_seconds: int = 10

    # Observability
    langsmith_api_key: str = ""
    langsmith_project: str = "agentic-shopping-assistant"
    langsmith_tracing: bool = True

    # App
    rate_limit_per_minute: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
