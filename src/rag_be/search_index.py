"""Structure de l'index Azure AI Search et recherche hybride."""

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
    - `embedding` est cherchable par similarité de sens (recherche vectorielle) ;
    - les autres champs servent à citer la source dans la réponse.
    """
    fields = [
        SimpleField(name="chunk_id", type=SearchFieldDataType.String, key=True),
        SimpleField(name="source_id", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="url", type=SearchFieldDataType.String),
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
) -> list[dict]:
    """Recherche hybride : mots-clés ET sens, combinés par Azure (fusion RRF).

    Les mots-clés trouvent les termes exacts (« article 37 », « PLCI »),
    les vecteurs trouvent les passages qui disent la même chose autrement.
    `knn` : nombre de voisins vectoriels considérés avant la fusion (plus large que `top`
    pour que la fusion ait plus de candidats parmi lesquels choisir).
    """
    results = client.search(
        search_text=question,
        vector_queries=[
            VectorizedQuery(
                vector=question_vector, k_nearest_neighbors=knn or top, fields="embedding"
            )
        ],
        select=["chunk_id", "source_id", "url", "title", "section", "text"],
        top=top,
    )
    return [{**r, "score": r["@search.score"]} for r in results]
