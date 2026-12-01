"""Connexions à Azure, sans aucune clé.

L'authentification passe par Microsoft Entra ID avec DefaultAzureCredential :
- en local, il utilise ta session `az login` ;
- sur Azure, il utilisera l'identité managée de la Container App.
Le code est le même dans les deux cas ; seuls les rôles Azure donnent l'accès.
"""

from functools import lru_cache
from urllib.parse import urlparse

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from openai import AzureOpenAI

from rag_be.config import get_settings


class NotConfigured(RuntimeError):
    """Une variable d'environnement nécessaire est vide."""


@lru_cache
def credential() -> DefaultAzureCredential:
    return DefaultAzureCredential()


def _require(value: str, name: str) -> str:
    if not value:
        raise NotConfigured(f"{name} n'est pas défini (voir .env.example)")
    return value


@lru_cache
def openai_client() -> AzureOpenAI:
    """Client Azure OpenAI sur le compte Foundry, authentifié par Entra ID.

    On utilise la route « classique » (/openai/deployments/<nom>/... + api-version) :
    en décembre 2026, la route /openai/v1/ refusait les embeddings avec un jeton
    Entra ID (erreur 401), alors que le chat y fonctionnait.
    """
    settings = get_settings()
    endpoint = _require(settings.azure_openai_endpoint, "AZURE_OPENAI_ENDPOINT")
    u = urlparse(endpoint.strip())
    token_provider = get_bearer_token_provider(
        credential(), "https://cognitiveservices.azure.com/.default"
    )
    return AzureOpenAI(
        azure_endpoint=f"{u.scheme}://{u.netloc}/",
        api_version=settings.openai_api_version,
        azure_ad_token_provider=token_provider,
    )


def search_index_client() -> SearchIndexClient:
    """Pour créer ou modifier la structure de l'index."""
    endpoint = _require(get_settings().search_endpoint, "SEARCH_ENDPOINT")
    return SearchIndexClient(endpoint, credential())


def search_client() -> SearchClient:
    """Pour envoyer des documents dans l'index et y faire des recherches."""
    settings = get_settings()
    endpoint = _require(settings.search_endpoint, "SEARCH_ENDPOINT")
    return SearchClient(endpoint, settings.search_index, credential())
