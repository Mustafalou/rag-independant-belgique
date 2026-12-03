"""Mesure de la qualité de l'assistant sur le jeu de questions (eval/questions.yaml).

Quatre mesures, de la moins chère à la plus chère :
- recherche  : une des pages attendues est-elle dans les 5 morceaux trouvés ? (hit@5)
- contexte   : part des faits attendus présents dans le texte des 5 morceaux trouvés.
               Plus sévère que hit@5 : la bonne page ne suffit pas, il faut le bon morceau.
- faits      : part des faits attendus présents dans la réponse (comparaison de texte)
- refus      : l'assistant refuse-t-il quand il faut, et seulement quand il faut ?
- fidélité   : chaque affirmation de la réponse est-elle soutenue par les sources ?
               (jugé par un second appel au modèle, le « juge »)
"""

import json
import re
from dataclasses import dataclass

from openai import OpenAI

from rag_be.generation import Answer, build_context


@dataclass
class Score:
    qid: str
    qtype: str
    retrieval_hit: bool | None  # None pour les questions hors corpus
    context_recall: float | None
    fact_recall: float | None
    refusal_ok: bool
    faithful: bool | None  # None si refus (rien à juger)
    unsupported: list[str]
    lang_ok: bool = True  # réponse dans la langue de la question


def normalize(text: str) -> str:
    """Rend la comparaison insensible à la casse, aux espaces, aux apostrophes et aux séparateurs de milliers."""
    text = text.lower().replace("\u2019", "'").replace(" ", " ").replace(" ", " ")
    text = re.sub(r"(?<=\d)[.\s](?=\d{3}\b)", "", text)  # 75.024,54 -> 75024,54
    return re.sub(r"\s+", "", text)


def fact_recall(answer_text: str, facts: list[str]) -> float:
    if not facts:
        return 1.0
    norm = normalize(answer_text)
    return sum(1 for f in facts if normalize(f) in norm) / len(facts)


def same_page(source_id: str) -> str:
    """La version néerlandaise d'une page (id terminé par -nl) compte comme la même page."""
    return source_id.removesuffix("-nl")


def retrieval_hit(answer: Answer, expected_sources: list[str]) -> bool:
    return any(same_page(hit["source_id"]) in expected_sources for hit in answer.retrieved)


def context_recall(answer: Answer, facts: list[str]) -> float:
    """Les faits attendus sont-ils dans les morceaux envoyés au modèle ?

    Si un fait manque ici, le modèle ne pouvait pas le donner : c'est la recherche
    qu'il faut améliorer, pas le prompt.
    """
    return fact_recall("\n".join(hit["text"] for hit in answer.retrieved), facts)


JUDGE_PROMPT = """Tu es un vérificateur strict. On te donne des SOURCES et une RÉPONSE.
Vérifie si chaque affirmation de la RÉPONSE est explicitement soutenue par les SOURCES.
Un chiffre, un délai ou une condition absent des sources n'est PAS soutenu, même s'il est vrai.
Réponds uniquement en JSON : {"fidele": true ou false, "non_soutenu": ["phrase", ...]}"""


def judge_faithfulness(client: OpenAI, deployment: str, answer: Answer) -> tuple[bool, list[str]]:
    response = client.chat.completions.create(
        model=deployment,
        messages=[
            {"role": "system", "content": JUDGE_PROMPT},
            {
                "role": "user",
                "content": f"SOURCES :\n\n{build_context(answer.retrieved)}\n\n"
                f"RÉPONSE :\n{answer.text}",
            },
        ],
        temperature=0,
        response_format={"type": "json_object"},
    )
    data = json.loads(response.choices[0].message.content or "{}")
    return bool(data.get("fidele")), list(data.get("non_soutenu", []))


def score(question: dict, answer: Answer, judge=None) -> Score:
    """`judge` : fonction answer -> (fidele, non_soutenu), ou None pour ne pas juger."""
    out_of_corpus = question["type"] == "hors_corpus"
    faithful, unsupported = None, []
    if judge is not None and not answer.refused:
        faithful, unsupported = judge(answer)
    return Score(
        qid=question["id"],
        qtype=question["type"],
        retrieval_hit=None if out_of_corpus else retrieval_hit(answer, question["sources"]),
        context_recall=None if out_of_corpus else context_recall(answer, question["faits"]),
        # Hors français, les mots et parfois les chiffres changent (20,50 % -> 20.50%) :
        # on ne compare pas le texte de la réponse, seulement le contexte.
        fact_recall=None
        if out_of_corpus or question.get("langue", "fr") == "en"
        else fact_recall(answer.text, question["faits"]),
        refusal_ok=answer.refused if out_of_corpus else not answer.refused,
        faithful=faithful,
        unsupported=unsupported,
        lang_ok=answer.lang == question.get("langue", "fr"),
    )


def summarize(scores: list[Score]) -> dict:
    def mean(values):
        values = [float(v) for v in values if v is not None]
        return round(sum(values) / len(values), 3) if values else None

    return {
        "questions": len(scores),
        "recherche_hit@5": mean(s.retrieval_hit for s in scores),
        "faits_dans_contexte": mean(s.context_recall for s in scores),
        "faits_trouves": mean(s.fact_recall for s in scores),
        "refus_corrects": mean(s.refusal_ok for s in scores),
        "fidelite": mean(s.faithful for s in scores),
        "bonne_langue": mean(s.lang_ok for s in scores),
    }
