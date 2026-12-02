"""Calcule les embeddings des morceaux et les envoie dans l'index Azure AI Search.

Usage :  python scripts/build_index.py
Prérequis : `az login`, le fichier .env rempli, et data/processed/chunks.jsonl
(créé par scripts/build_chunks.py).
L'index est recréé à chaque lancement : c'est simple et le corpus est petit.
"""

import json
from pathlib import Path

from rag_be.azure_clients import openai_client, search_client, search_index_client
from rag_be.config import get_settings
from rag_be.embeddings import embed_texts
from rag_be.search_index import build_index

CHUNKS = Path(__file__).resolve().parent.parent / "data" / "processed" / "chunks.jsonl"
FIELDS = ["chunk_id", "source_id", "url", "title", "section", "text", "langue"]


def to_document(chunk: dict, vector: list[float]) -> dict:
    doc = {k: chunk.get(k, "fr") if k == "langue" else chunk[k] for k in FIELDS}
    # Le texte néerlandais va aussi dans `text_nl`, analysé par l'analyseur néerlandais.
    doc["text_nl"] = chunk["text"] if doc["langue"] == "nl" else ""
    doc["embedding"] = vector
    return doc


def main() -> None:
    settings = get_settings()
    chunks = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines()]
    print(f"{len(chunks)} morceaux à indexer")

    vectors = embed_texts(
        openai_client(), [c["text"] for c in chunks], settings.embedding_deployment
    )
    print(f"{len(vectors)} vecteurs de {len(vectors[0])} dimensions calculés")

    index_client = search_index_client()
    if settings.search_index in list(index_client.list_index_names()):
        index_client.delete_index(settings.search_index)
    index_client.create_index(build_index(settings.search_index, settings.embedding_dimensions))
    print(f"Index « {settings.search_index} » créé")

    documents = [to_document(c, v) for c, v in zip(chunks, vectors, strict=True)]
    results = search_client().upload_documents(documents)
    ok = sum(1 for r in results if r.succeeded)
    print(f"{ok}/{len(documents)} morceaux envoyés dans l'index")


if __name__ == "__main__":
    main()
