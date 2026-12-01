"""Pose une question à l'index et affiche les 5 morceaux trouvés (sans LLM).

Usage :  python scripts/search.py "Combien de cotisations paie un indépendant ?"
"""

import sys

from rag_be.azure_clients import openai_client, search_client
from rag_be.config import get_settings
from rag_be.embeddings import embed_texts
from rag_be.search_index import hybrid_search


def main() -> None:
    question = " ".join(sys.argv[1:]) or "Combien de cotisations sociales dois-je payer ?"
    vector = embed_texts(openai_client(), [question], get_settings().embedding_deployment)[0]
    for i, hit in enumerate(hybrid_search(search_client(), question, vector), start=1):
        print(f"\n[{i}] score {hit['score']:.4f}  {hit['chunk_id']}")
        print(f"    {hit['url']}")
        print("    " + hit["text"][:300].replace("\n", " / "))


if __name__ == "__main__":
    main()
