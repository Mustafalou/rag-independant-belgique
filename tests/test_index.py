from types import SimpleNamespace

from rag_be.embeddings import embed_texts
from rag_be.search_index import build_index, diversify, search_plan


class FakeEmbeddings:
    """Imite le client OpenAI : renvoie [longueur du texte] et mélange l'ordre."""

    def __init__(self):
        self.calls = 0

    def create(self, model, input):
        self.calls += 1
        data = [SimpleNamespace(index=i, embedding=[float(len(t))]) for i, t in enumerate(input)]
        return SimpleNamespace(data=list(reversed(data)))


def test_embed_texts_par_paquets_et_dans_l_ordre():
    fake = FakeEmbeddings()
    client = SimpleNamespace(embeddings=fake)
    texts = ["a" * n for n in range(1, 11)]
    vectors = embed_texts(client, texts, "modele", batch_size=4)
    assert fake.calls == 3
    assert vectors == [[float(n)] for n in range(1, 11)]


def test_index_a_une_cle_et_un_champ_vectoriel():
    index = build_index("test", dimensions=1536)
    fields = {f.name: f for f in index.fields}
    assert fields["chunk_id"].key
    assert fields["embedding"].vector_search_dimensions == 1536
    assert fields["text"].analyzer_name == "fr.microsoft"


def test_index_a_un_champ_neerlandais_et_un_filtre_de_langue():
    fields = {f.name: f for f in build_index("test", dimensions=1536).fields}
    assert fields["text_nl"].analyzer_name == "nl.microsoft"
    assert fields["langue"].filterable


def test_question_neerlandaise_cherchee_telle_quelle_dans_les_pages_nl():
    plan = search_plan(
        "nl", "Wat is het overbruggingsrecht?", "Qu'est-ce que le droit passerelle ?"
    )
    assert plan.query == "Wat is het overbruggingsrecht?"
    assert plan.filter == "langue eq 'nl'"
    assert plan.search_fields == ["text_nl"]


def test_autres_langues_cherchees_en_francais_hors_pages_nl():
    plan = search_plan("en", "What is the bridging right?", "Qu'est-ce que le droit passerelle ?")
    assert plan.query == "Qu'est-ce que le droit passerelle ?"
    assert plan.filter == "langue ne 'nl'"
    assert plan.search_fields is None


def test_diversify_limite_les_passages_par_page():
    hits = [{"source_id": s} for s in ["a", "a", "a", "a", "b", "a", "c"]]
    kept = diversify(hits, top=3, max_per_source=2)
    assert [h["source_id"] for h in kept] == ["a", "a", "b"]
    assert diversify(hits, top=3, max_per_source=0) == hits[:3]
