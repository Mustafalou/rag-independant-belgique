"""Le pipeline complet : question -> recherche -> réponse avec sources."""

from rag_be.azure_clients import openai_client, search_client
from rag_be.config import get_settings
from rag_be.embeddings import embed_texts
from rag_be.generation import Answer, generate, prepare_question
from rag_be.search_index import hybrid_search, search_plan


def ask(question: str, top: int = 5, lang: str = "fr") -> Answer:
    """`lang` est la langue choisie sur la page : elle sert seulement si la langue
    de la question n'est pas claire. Sinon, on répond dans la langue de la question."""
    settings = get_settings()
    client = openai_client()
    answer_lang, french = prepare_question(client, settings.chat_deployment, question, lang)
    # Néerlandais : pages NL, question telle quelle. Autres langues : pages FR, en français.
    plan = search_plan(answer_lang, question, french)
    vector = embed_texts(client, [plan.query], settings.embedding_deployment)[0]
    hits = hybrid_search(
        search_client(),
        plan.query,
        vector,
        top=top,
        knn=settings.search_knn,
        filter=plan.filter,
        search_fields=plan.search_fields,
        max_per_source=settings.search_max_per_source,
    )
    return generate(client, settings.chat_deployment, question, hits, answer_lang)
