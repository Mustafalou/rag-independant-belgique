from rag_be.evaluation import (
    context_recall,
    fact_recall,
    normalize,
    retrieval_hit,
    score,
    summarize,
)
from rag_be.generation import Answer

HITS = [{"source_id": "inasti-plci", "chunk_id": "inasti-plci-001", "url": "u", "text": "t"}]


def test_normalize_ignore_separateurs_et_espaces():
    assert normalize("75.024,54 €") == normalize("75 024,54 €")
    assert normalize("20,50 %") == normalize("20,50%")
    assert normalize("caisse d\u2019assurances") == normalize("caisse d'assurances")


def test_fact_recall_compte_les_faits_presents():
    assert fact_recall("Vous payez 8,5 % ou 9,58%.", ["8,5 %", "9,58 %"]) == 1.0
    assert fact_recall("Vous payez 8,5 %.", ["8,5 %", "9,58 %"]) == 0.5


def test_context_recall_cherche_les_faits_dans_les_morceaux():
    hits = [{"text": "Le taux est de 8,5 %."}, {"text": "Autre passage."}]
    a = Answer(question="?", text="", refused=True, retrieved=hits)
    assert context_recall(a, ["8,5 %"]) == 1.0
    assert context_recall(a, ["8,5 %", "9,58 %"]) == 0.5


def test_score_question_factuelle():
    q = {"id": "q13", "type": "factuelle", "sources": ["inasti-plci"], "faits": ["8,5 %"]}
    a = Answer(question="?", text="C'est 8,5 % [1].", refused=False, retrieved=HITS)
    s = score(q, a, judge=lambda _: (True, []))
    assert s.retrieval_hit and s.fact_recall == 1.0 and s.refusal_ok and s.faithful


def test_score_hors_corpus_attend_un_refus():
    q = {"id": "q27", "type": "hors_corpus"}
    refus = Answer(question="?", text="Je ne trouve pas…", refused=True, retrieved=HITS)
    invente = Answer(question="?", text="Le Comme chez Soi.", refused=False, retrieved=HITS)
    assert score(q, refus).refusal_ok
    assert not score(q, invente).refusal_ok
    assert score(q, refus).retrieval_hit is None


def test_summarize_ignore_les_valeurs_absentes():
    q1 = {"id": "a", "type": "factuelle", "sources": ["inasti-plci"], "faits": ["x"]}
    q2 = {"id": "b", "type": "hors_corpus"}
    a1 = Answer(question="?", text="x", refused=False, retrieved=HITS)
    a2 = Answer(question="?", text="refus", refused=True, retrieved=HITS)
    summary = summarize([score(q1, a1), score(q2, a2)])
    assert summary["recherche_hit@5"] == 1.0
    assert summary["refus_corrects"] == 1.0
    assert summary["fidelite"] is None


def test_la_page_neerlandaise_compte_comme_la_meme_source():
    answer = Answer("V?", "R", False, [], [{"source_id": "inasti-plci-nl", "text": ""}])
    assert retrieval_hit(answer, ["inasti-plci"])
    assert not retrieval_hit(answer, ["inasti-primostarter"])
