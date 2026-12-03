import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from rag_be.api import app, get_asker, get_limiter
from rag_be.generation import Answer
from rag_be.limits import DailyLimiter, LimitReached, visitor_id

SOURCE = {
    "n": 1,
    "chunk_id": "inasti-plci-001",
    "source_id": "inasti-plci",
    "title": "PLCI",
    "section": "PLCI > Montant",
    "url": "https://www.inasti.be/fr/plci",
    "text": "…",
}


def fake_ask(question: str, lang: str = "fr") -> Answer:
    fake_ask.lang = lang
    return Answer(
        question=question, text="C'est 8,5 % [1].", refused=False, sources=[SOURCE], lang="fr"
    )


@pytest.fixture
def client():
    limiter = DailyLimiter(per_visitor=2, total=100)
    app.dependency_overrides[get_asker] = lambda: fake_ask
    app.dependency_overrides[get_limiter] = lambda: limiter
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_repond_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_page_d_accueil(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "information générale" in response.text


def test_ask_renvoie_reponse_et_sources(client):
    data = client.post("/api/ask", json={"question": "Combien pour la PLCI ?"}).json()
    assert data["answer"] == "C'est 8,5 % [1]."
    assert data["sources"] == [
        {"n": 1, "title": "PLCI", "section": "PLCI > Montant", "url": SOURCE["url"]}
    ]
    assert data["remaining"] == 1
    assert data["lang"] == "fr"


def test_ask_limite_par_visiteur(client):
    for _ in range(2):
        assert client.post("/api/ask", json={"question": "Question ?"}).status_code == 200
    response = client.post("/api/ask", json={"question": "Question ?"})
    assert response.status_code == 429
    # Un autre visiteur peut encore poser des questions
    other = client.post(
        "/api/ask", json={"question": "Question ?"}, headers={"X-Forwarded-For": "203.0.113.7"}
    )
    assert other.status_code == 200


def test_ask_refuse_question_trop_longue(client):
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422


def test_ask_cache_les_erreurs_internes(client):
    def broken(*_, **__):
        raise RuntimeError("secret interne")

    app.dependency_overrides[get_asker] = lambda: broken
    response = client.post("/api/ask", json={"question": "Question ?"})
    assert response.status_code == 503
    assert "secret" not in response.text


def test_limiter_limite_globale_et_remise_a_zero():
    day = [date(2026, 12, 1)]
    limiter = DailyLimiter(per_visitor=5, total=2, today=lambda: day[0])
    limiter.consume("a")
    limiter.consume("b")
    with pytest.raises(LimitReached) as e:
        limiter.consume("c")
    assert e.value.scope == "site"
    day[0] = date(2026, 12, 2)
    assert limiter.consume("c") == 4


def test_visitor_id_ne_garde_pas_l_ip():
    assert "203.0.113.7" not in visitor_id("203.0.113.7")
    assert visitor_id("203.0.113.7") == visitor_id("203.0.113.7")


def test_ask_journalise_la_question_sans_ip(client, capsys):
    client.post(
        "/api/ask",
        json={"question": "Combien pour la PLCI ?"},
        headers={"X-Forwarded-For": "203.0.113.7"},
    )
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    event = next(e for e in lines if e["event"] == "ask")
    assert event["question"] == "Combien pour la PLCI ?"
    assert event["sources"] == ["inasti-plci-001"]
    assert "203.0.113.7" not in json.dumps(lines)


def test_ask_transmet_la_langue(client):
    client.post("/api/ask", json={"question": "What is the bridging right?", "lang": "en"})
    assert fake_ask.lang == "en"
    bad = client.post("/api/ask", json={"question": "Question ?", "lang": "de"})
    assert bad.status_code == 422


def test_feedback_journalise_le_vote(client, capsys):
    answer_id = client.post("/api/ask", json={"question": "C'est quoi la PLCI ?"}).json()["id"]
    capsys.readouterr()
    response = client.post("/api/feedback", json={"id": answer_id, "vote": "down"})
    assert response.status_code == 200
    line = json.loads(capsys.readouterr().out.strip())
    assert line == {"event": "feedback", "id": answer_id, "vote": "down"}


def test_feedback_refuse_un_vote_invalide(client):
    assert client.post("/api/feedback", json={"id": "abc", "vote": "up"}).status_code == 422
    assert client.post("/api/feedback", json={"id": "0" * 12, "vote": "bof"}).status_code == 422
