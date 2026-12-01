"""Réglages de l'application, lus depuis les variables d'environnement (ou le fichier .env)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"

    # Foundry (modèles). Ex. https://fdy-jobradar.openai.azure.com
    azure_openai_endpoint: str = ""
    embedding_deployment: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    chat_deployment: str = "gpt-4.1-mini"
    openai_api_version: str = "2024-10-21"

    # Azure AI Search. Ex. https://srch-ragbe-may.search.windows.net
    search_endpoint: str = ""
    search_index: str = "independant-fr"
    # Nombre de voisins cherchés par la recherche vectorielle avant la fusion hybride.
    # Mesuré le 01/12 : 5 rate q09, 50 rate q22, 15 trouve tout (faits_dans_contexte 1.0).
    search_knn: int = 15

    # Limites de la démo publique (protègent le budget Azure)
    daily_limit_per_visitor: int = 10  # questions par visiteur et par jour
    daily_limit_total: int = 300  # questions par jour pour tout le site
    question_max_chars: int = 500


@lru_cache
def get_settings() -> Settings:
    """Renvoie les réglages, lus une seule fois puis gardés en mémoire."""
    return Settings()
