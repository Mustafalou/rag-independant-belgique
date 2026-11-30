"""API web de la démo. Pour l'instant, seulement une route de santé."""

from fastapi import FastAPI

from rag_be import __version__
from rag_be.config import get_settings

app = FastAPI(title="Assistant statut d'indépendant (démo RAG)", version=__version__)


@app.get("/health")
def health() -> dict:
    """Répond si l'application tourne. Azure s'en servira pour vérifier le conteneur."""
    return {"status": "ok", "env": get_settings().app_env, "version": __version__}
