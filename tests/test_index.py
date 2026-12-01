from types import SimpleNamespace

from rag_be.embeddings import embed_texts
from rag_be.search_index import build_index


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
