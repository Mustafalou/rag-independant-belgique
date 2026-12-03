"""Pose une question à l'index et affiche les 5 morceaux trouvés (sans LLM).

Usage :  python scripts/search.py "Combien de cotisations paie un indépendant ?"
"""

import sys

from rag_be.azure_clients import openai_client, search_client
from rag_be.config import get_settings
from rag_be.embeddings import embed_texts
from rag_be.search_index import hybrid_search, search_plan


def main() -> None:
    question = " ".join(sys.argv[1:]) or "Combien de cotisations sociales dois-je payer ?"
    settings = get_settings()
    # Mêmes réglages que l'assistant pour une question en français : knn 15, pages non NL,
    # même limite de passages par page. Différence : l'assistant cherche avec la question
    # reformulée par prepare_question, ici on cherche avec la question telle quelle.
    plan = search_plan("fr", question, question)
    vector = embed_texts(openai_client(), [plan.query], settings.embedding_deployment)[0]
    hits = hybrid_search(
        search_client(),
        plan.query,
        vector,
        knn=settings.search_knn,
        filter=plan.filter,
        search_fields=plan.search_fields,
        max_per_source=settings.search_max_per_source,
    )
    for i, hit in enumerate(hits, start=1):
        print(f"\n[{i}] score {hit['score']:.4f}  {hit['chunk_id']}")
        print(f"    {hit['url']}")
        print("    " + hit["text"][:300].replace("\n", " / "))


if __name__ == "__main__":
    main()
