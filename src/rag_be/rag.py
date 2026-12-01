"""Le pipeline complet : question -> recherche -> réponse avec sources."""

from rag_be.azure_clients import openai_client, search_client
from rag_be.config import get_settings
from rag_be.embeddings import embed_texts
from rag_be.generation import Answer, generate
from rag_be.search_index import hybrid_search


def ask(question: str, top: int = 5) -> Answer:
    settings = get_settings()
    client = openai_client()
    vector = embed_texts(client, [question], settings.embedding_deployment)[0]
    hits = hybrid_search(search_client(), question, vector, top=top, knn=settings.search_knn)
    return generate(client, settings.chat_deployment, question, hits)
