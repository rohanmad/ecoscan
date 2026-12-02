from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Every value can be overridden with an ECOSWAP_ environment variable."""

    model_config = SettingsConfigDict(env_prefix="ECOSWAP_", env_file=".env", extra="ignore")

    off_base_url: str = "https://world.openfoodfacts.org"
    off_search_url: str = "https://search.openfoodfacts.org"
    # Open Food Facts asks API users to identify themselves. Add a contact via ECOSWAP_USER_AGENT.
    user_agent: str = "EcoSwap/0.1 (personal project)"

    database_url: str = "sqlite:///./ecoswap.db"
    product_ttl_seconds: int = 7 * 24 * 3600
    category_ttl_seconds: int = 24 * 3600
    search_ttl_seconds: int = 24 * 3600

    # Throttling for outbound Open Food Facts requests.
    search_min_interval_seconds: float = 0.5
    product_min_interval_seconds: float = 0.5
    max_queue_wait_seconds: float = 10.0
    request_timeout_seconds: float = 10.0

    # An alternative must score at least this many Eco-Score points higher.
    min_eco_gain: int = 10
    # Share of the source's specific categories an alternative must also have.
    min_similarity: float = 0.5
    max_alternatives: int = 5

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
