"""Génération de la réponse à partir des morceaux trouvés (le « G » de RAG).

Principe : on donne au modèle uniquement les passages trouvés, numérotés [1] à [5],
et des consignes strictes : répondre seulement avec ces passages, citer le numéro
de chaque passage utilisé, et refuser s'ils ne contiennent pas la réponse.
"""

import re
from dataclasses import dataclass, field

from openai import OpenAI

REFUS = "Je ne trouve pas la réponse dans les documents officiels dont je dispose."

SYSTEM_PROMPT = f"""Tu es un assistant qui répond aux questions sur le statut \
d'indépendant en Belgique.

Règles strictes :
1. Réponds UNIQUEMENT à partir des sources numérotées fournies. N'utilise pas tes \
connaissances générales, même si tu penses connaître la réponse. N'écris jamais un \
chiffre, un taux ou un montant absent des sources, même avec « généralement ».
2. Après chaque phrase qui s'appuie sur une source, indique son numéro entre \
crochets, par exemple [1] ou [2][3].
3. Si les sources ne permettent pas de répondre à la question précise posée, \
réponds exactement : « {REFUS} » et rien d'autre. Ne donne pas une réponse \
partielle ou proche du sujet suivie d'un refus.
4. Recopie les montants, pourcentages et délais exactement comme dans la source. \
Si la source elle-même indique l'année d'un montant, précise-la. N'ajoute jamais \
une année que la source ne mentionne pas.
5. Si la réponse dépend de la situation (indépendant à titre principal, \
complémentaire, étudiant…), dis-le et donne les cas couverts par les sources. \
Quand la question porte sur un cas précis, donne seulement le montant de ce cas. \
Quand la source donne une liste de conditions, reprends-les toutes.
6. Réponds en français, de façon claire et courte (5 à 10 phrases maximum), \
sans titre ni mise en forme compliquée.
7. Ne donne pas de conseil personnel : tu donnes une information générale."""


@dataclass
class Answer:
    question: str
    text: str
    refused: bool
    sources: list[dict] = field(default_factory=list)  # seulement les sources citées
    retrieved: list[dict] = field(default_factory=list)  # les 5 morceaux envoyés


def build_context(hits: list[dict]) -> str:
    """Numérote les morceaux pour que le modèle puisse les citer."""
    blocks = []
    for i, hit in enumerate(hits, start=1):
        blocks.append(f"[{i}] (source : {hit['url']})\n{hit['text']}")
    return "\n\n".join(blocks)


def build_messages(question: str, hits: list[dict]) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Sources :\n\n{build_context(hits)}\n\nQuestion : {question}",
        },
    ]


def cited_numbers(text: str, n_sources: int) -> list[int]:
    """Numéros cités dans la réponse, dans l'ordre, sans doublon ni numéro inventé."""
    seen: list[int] = []
    for match in re.findall(r"\[(\d+)\]", text):
        n = int(match)
        if 1 <= n <= n_sources and n not in seen:
            seen.append(n)
    return seen


def is_refusal(text: str) -> bool:
    return REFUS.lower().rstrip(".") in text.lower()


def generate(client: OpenAI, deployment: str, question: str, hits: list[dict]) -> Answer:
    if not hits:
        return Answer(question=question, text=REFUS, refused=True)

    response = client.chat.completions.create(
        model=deployment,
        messages=build_messages(question, hits),
        temperature=0,  # réponses stables : même question, même réponse
        max_tokens=600,
    )
    text = (response.choices[0].message.content or "").strip()
    refused = is_refusal(text)
    numbers = [] if refused else cited_numbers(text, len(hits))
    return Answer(
        question=question,
        text=text,
        refused=refused,
        sources=[{"n": n, **hits[n - 1]} for n in numbers],
        retrieved=hits,
    )
