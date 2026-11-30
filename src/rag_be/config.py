"""Réglages de l'application, lus depuis les variables d'environnement (ou le fichier .env)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"


@lru_cache
def get_settings() -> Settings:
    """Renvoie les réglages, lus une seule fois puis gardés en mémoire."""
    return Settings()
