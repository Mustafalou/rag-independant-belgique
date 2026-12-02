from types import SimpleNamespace

from rag_be.generation import (
    REFUS,
    REFUS_EN,
    REFUS_NL,
    build_messages,
    cited_numbers,
    generate,
    is_refusal,
    prepare_question,
)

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


def test_prompt_anglais_demande_une_reponse_en_anglais():
    system = build_messages("Q?", HITS, lang="en")[0]["content"]
    assert "Réponds en anglais" in system
    assert REFUS_EN in system


def test_generate_detecte_le_refus_en_anglais():
    answer = generate(fake_client(REFUS_EN), "modele", "Q?", HITS, lang="en")
    assert answer.refused and answer.lang == "en"
    assert generate(None, "modele", "Q?", [], lang="en").text == REFUS_EN


def test_prepare_question_detecte_la_langue_et_traduit():
    reply = '{"langue": "en", "francais": "Qu\'est-ce que le droit passerelle ?"}'
    lang, fr = prepare_question(fake_client(reply), "m", "What is the bridging right?", "fr")
    assert (lang, fr) == ("en", "Qu'est-ce que le droit passerelle ?")


def test_prepare_question_garde_la_langue_de_la_page_si_doute():
    lang, fr = prepare_question(
        fake_client('{"langue": "inconnue", "francais": ""}'), "m", "TVA ?", "nl"
    )
    assert (lang, fr) == ("nl", "TVA ?")
    lang, _ = prepare_question(fake_client("pas du json"), "m", "TVA ?", "en")
    assert lang == "en"


def test_refus_en_neerlandais():
    assert "Réponds en néerlandais" in build_messages("V?", HITS, lang="nl")[0]["content"]
    assert generate(fake_client(REFUS_NL), "modele", "V?", HITS, lang="nl").refused
