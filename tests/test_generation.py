from types import SimpleNamespace

from rag_be.generation import REFUS, build_messages, cited_numbers, generate, is_refusal

HITS = [
    {"chunk_id": "a-000", "url": "https://a.be", "title": "A", "section": "S1", "text": "Texte A"},
    {"chunk_id": "b-000", "url": "https://b.be", "title": "B", "section": "S2", "text": "Texte B"},
]


def fake_client(reply: str):
    def create(**kwargs):
        fake_client.last_kwargs = kwargs
        message = SimpleNamespace(content=reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_les_sources_sont_numerotees_dans_le_message():
    user = build_messages("Q ?", HITS)[1]["content"]
    assert "[1] (source : https://a.be)\nTexte A" in user
    assert "[2] (source : https://b.be)\nTexte B" in user
    assert user.endswith("Question : Q ?")


def test_cited_numbers_ignore_doublons_et_numeros_inventes():
    assert cited_numbers("Oui [2]. Et aussi [1][2]. Voir [7].", n_sources=2) == [2, 1]


def test_generate_ne_garde_que_les_sources_citees():
    answer = generate(fake_client("C'est 20,50 % [2]."), "modele", "Q ?", HITS)
    assert not answer.refused
    assert [s["n"] for s in answer.sources] == [2]
    assert answer.sources[0]["url"] == "https://b.be"
    assert fake_client.last_kwargs["temperature"] == 0


def test_generate_detecte_le_refus():
    answer = generate(fake_client(REFUS), "modele", "Q ?", HITS)
    assert answer.refused
    assert answer.sources == []
    assert is_refusal("« " + REFUS + " »")


def test_generate_refuse_sans_appeler_le_modele_si_aucun_resultat():
    answer = generate(None, "modele", "Q ?", [])
    assert answer.refused
