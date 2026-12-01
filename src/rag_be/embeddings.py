"""Transformation de textes en vecteurs (embeddings).

Un embedding est une liste de nombres (1536 pour text-embedding-3-small) qui
représente le sens d'un texte. Deux textes de sens proche donnent des vecteurs
proches, même s'ils n'utilisent pas les mêmes mots.
"""

from openai import OpenAI


def embed_texts(
    client: OpenAI, texts: list[str], deployment: str, batch_size: int = 64
) -> list[list[float]]:
    """Calcule les vecteurs par paquets (un appel API pour 64 textes au lieu de 64 appels)."""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        response = client.embeddings.create(model=deployment, input=batch)
        # L'API renvoie les vecteurs avec leur position : on les remet dans l'ordre.
        vectors += [item.embedding for item in sorted(response.data, key=lambda d: d.index)]
    return vectors
