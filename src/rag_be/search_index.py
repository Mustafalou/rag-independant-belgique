"""Structure de l'index Azure AI Search et recherche hybride."""

from dataclasses import dataclass

from azure.search.documents import SearchClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    LexicalAnalyzerName,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery

VECTOR_PROFILE = "vecteurs-hnsw"


def build_index(name: str, dimensions: int) -> SearchIndex:
    """Décrit les champs de l'index.

    - `text` est cherchable par mots-clés, avec l'analyseur français de Microsoft
      (il sait que « cotisation » et « cotisations » sont le même mot) ;
    - `text_nl` contient le même texte pour les pages en néerlandais (vide sinon),
      avec l'analyseur néerlandais (« bijdrage » et « bijdragen ») ;
    - `langue` permet de filtrer : chercher seulement dans les pages NL, ou seulement
      dans les autres ;
    - `embedding` est cherchable par similarité de sens (recherche vectorielle) ;
    - les autres champs servent à citer la source dans la réponse.
    """
    fields = [
        SimpleField(name="chunk_id", type=SearchFieldDataType.String, key=True),
        SimpleField(name="source_id", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="url", type=SearchFieldDataType.String),
        SimpleField(name="langue", type=SearchFieldDataType.String, filterable=True),
        SearchableField(
            name="title",
            type=SearchFieldDataType.String,
            analyzer_name=LexicalAnalyzerName.FR_MICROSOFT,
        ),
        SearchableField(
            name="section",
            type=SearchFieldDataType.String,
            analyzer_name=LexicalAnalyzerName.FR_MICROSOFT,
        ),
        SearchableField(
            name="text",
            type=SearchFieldDataType.String,
            analyzer_name=LexicalAnalyzerName.FR_MICROSOFT,
        ),
        SearchableField(
            name="text_nl",
            type=SearchFieldDataType.String,
            analyzer_name=LexicalAnalyzerName.NL_MICROSOFT,
        ),
        SearchField(
            name="embedding",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=dimensions,
            vector_search_profile_name=VECTOR_PROFILE,
        ),
    ]
    # HNSW : un algorithme qui retrouve vite les vecteurs les plus proches.
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name=VECTOR_PROFILE, algorithm_configuration_name="hnsw")],
    )
    return SearchIndex(name=name, fields=fields, vector_search=vector_search)


def hybrid_search(
    client: SearchClient,
    question: str,
    question_vector: list[float],
    top: int = 5,
    knn: int | None = None,
    filter: str | None = None,
    search_fields: list[str] | None = None,
    max_per_source: int = 0,
) -> list[dict]:
    """Recherche hybride : mots-clés ET sens, combinés par Azure (fusion RRF).

    Les mots-clés trouvent les termes exacts (« article 37 », « PLCI »),
    les vecteurs trouvent les passages qui disent la même chose autrement.
    `knn` : nombre de voisins vectoriels considérés avant la fusion (plus large que `top`
    pour que la fusion ait plus de candidats parmi lesquels choisir).
    `filter` et `search_fields` : voir `search_plan`.
    `max_per_source` : voir `diversify`. On demande alors plus de résultats pour pouvoir trier.
    """
    results = client.search(
        search_text=question,
        vector_queries=[
            VectorizedQuery(
                vector=question_vector, k_nearest_neighbors=knn or top, fields="embedding"
            )
        ],
        select=["chunk_id", "source_id", "url", "title", "section", "text", "langue"],
        filter=filter,
        search_fields=search_fields,
        top=top * 4 if max_per_source else top,
    )
    hits = [{**r, "score": r["@search.score"]} for r in results]
    return diversify(hits, top, max_per_source)


def diversify(hits: list[dict], top: int, max_per_source: int) -> list[dict]:
    """Garde les meilleurs passages, mais au plus `max_per_source` par page.

    Les passages restent dans l'ordre des scores : on saute seulement ceux d'une page
    déjà assez représentée, pour laisser de la place aux autres documents.
    """
    if not max_per_source:
        return hits[:top]
    kept: list[dict] = []
    per_source: dict[str, int] = {}
    for hit in hits:
        source = hit["source_id"]
        if per_source.get(source, 0) >= max_per_source:
            continue
        per_source[source] = per_source.get(source, 0) + 1
        kept.append(hit)
        if len(kept) == top:
            break
    return kept


@dataclass
class SearchPlan:
    query: str
    filter: str
    search_fields: list[str] | None


def search_plan(answer_lang: str, question: str, french: str) -> SearchPlan:
    """Où chercher, selon la langue de la question.

    - Question en néerlandais : on cherche la question telle quelle dans les pages
      officielles en néerlandais. Pas de traduction, donc rien ne se perd.
    - Toute autre langue : on cherche sa traduction française dans les autres pages.
    Les vecteurs suivent le même filtre : on ne mélange jamais les deux versions
    d'une même page, sinon les 5 places seraient prises par des doublons.
    """
    if answer_lang == "nl":
        return SearchPlan(question, "langue eq 'nl'", ["text_nl"])
    return SearchPlan(french, "langue ne 'nl'", None)
