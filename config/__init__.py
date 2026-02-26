"""Config package — exports a lazily-instantiated Settings singleton."""

from __future__ import annotations

from functools import lru_cache

from config.settings import Settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()


__all__ = ["Settings", "get_settings"]
