"""Génération de la réponse à partir des morceaux trouvés (le « G » de RAG).

Principe : on donne au modèle uniquement les passages trouvés, numérotés [1] à [5],
et des consignes strictes : répondre seulement avec ces passages, citer le numéro
de chaque passage utilisé, et refuser s'ils ne contiennent pas la réponse.
"""

import json
import re
from dataclasses import dataclass, field

from openai import OpenAI

REFUS = "Je ne trouve pas la réponse dans les documents officiels dont je dispose."
REFUS_EN = "I can't find the answer in the official documents I have."
REFUS_NL = "Ik vind het antwoord niet in de officiële documenten waarover ik beschik."
REFUSALS = {"fr": REFUS, "en": REFUS_EN, "nl": REFUS_NL}

# Pour le français et le néerlandais, les sources sont dans la langue de la question
# (pages officielles FR ou NL). Pour l'anglais, les sources sont en français : on traduit
# fidèlement et on garde le nom officiel français, que le visiteur retrouvera sur le site.
LANGUE = {
    "fr": "Réponds en français",
    "en": "Réponds en anglais. Les sources sont en français : traduis fidèlement, et la \
première fois qu'un terme officiel apparaît, garde-le en français entre parenthèses, \
par exemple « bridging right (droit passerelle) »",
    "nl": "Réponds en néerlandais. Les sources sont les pages officielles en néerlandais : \
reprends leurs termes officiels tels quels, par exemple « overbruggingsrecht »",
}


def system_prompt(lang: str = "fr") -> str:
    return f"""Tu es un assistant qui répond aux questions sur le statut \
d'indépendant en Belgique.

Règles strictes :
1. Réponds UNIQUEMENT à partir des sources numérotées fournies. N'utilise pas tes \
connaissances générales, même si tu penses connaître la réponse. N'écris jamais un \
chiffre, un taux ou un montant absent des sources, même avec « généralement ».
2. Après chaque phrase qui s'appuie sur une source, indique son numéro entre \
crochets, par exemple [1] ou [2][3].
3. Si les sources ne permettent pas de répondre à la question précise posée, \
réponds exactement : « {REFUSALS[lang]} » et rien d'autre. Ne donne pas une réponse \
partielle ou proche du sujet suivie d'un refus.
4. Recopie les montants, pourcentages et délais exactement comme dans la source. \
Si la source elle-même indique l'année d'un montant, précise-la. N'ajoute jamais \
une année que la source ne mentionne pas.
5. Si la réponse dépend de la situation (indépendant à titre principal, \
complémentaire, étudiant…), dis-le et donne les cas couverts par les sources. \
Quand la question porte sur un cas précis, donne seulement le montant de ce cas. \
Quand la source donne une liste de conditions, reprends-les toutes.
6. {LANGUE[lang]}, de façon claire et courte (5 à 10 phrases maximum), \
sans titre ni mise en forme compliquée.
7. Ne donne pas de conseil personnel : tu donnes une information générale."""


SYSTEM_PROMPT = system_prompt("fr")

PREPARE_PROMPT = """On te donne une question d'un visiteur. Sans y répondre :
1. indique sa langue : "fr", "nl", "en", ou "inconnue" si elle est trop courte ou ambiguë \
pour le savoir (par exemple « TVA ? ») ou dans une autre langue ;
2. donne la question en français (traduite si besoin, recopiée si elle l'est déjà).
Réponds uniquement en JSON : {"langue": "...", "francais": "..."}"""


def prepare_question(
    client: OpenAI, deployment: str, question: str, default_lang: str = "fr"
) -> tuple[str, str]:
    """Détecte la langue de la question et la traduit en français pour la recherche.

    Les documents sont en français : la recherche par mots ne trouverait pas
    « bridging right » dans un texte qui parle de « droit passerelle ».
    Si la langue n'est pas claire, on garde la langue choisie sur la page.
    Renvoie (langue de la réponse, question en français).
    """
    response = client.chat.completions.create(
        model=deployment,
        messages=[
            {"role": "system", "content": PREPARE_PROMPT},
            {"role": "user", "content": question},
        ],
        temperature=0,
        max_tokens=300,
        response_format={"type": "json_object"},
    )
    try:
        data = json.loads(response.choices[0].message.content or "{}")
    except json.JSONDecodeError:
        data = {}
    lang = data.get("langue")
    lang = lang if lang in REFUSALS else default_lang
    french = (data.get("francais") or "").strip() or question
    return lang, french


@dataclass
class Answer:
    question: str
    text: str
    refused: bool
    sources: list[dict] = field(default_factory=list)  # seulement les sources citées
    retrieved: list[dict] = field(default_factory=list)  # les 5 morceaux envoyés
    lang: str = "fr"  # langue de la réponse


def build_context(hits: list[dict]) -> str:
    """Numérote les morceaux pour que le modèle puisse les citer."""
    blocks = []
    for i, hit in enumerate(hits, start=1):
        blocks.append(f"[{i}] (source : {hit['url']})\n{hit['text']}")
    return "\n\n".join(blocks)


def build_messages(question: str, hits: list[dict], lang: str = "fr") -> list[dict]:
    return [
        {"role": "system", "content": system_prompt(lang)},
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
    text = text.lower().replace("’", "'")
    return any(r.lower().rstrip(".") in text for r in REFUSALS.values())


def generate(
    client: OpenAI, deployment: str, question: str, hits: list[dict], lang: str = "fr"
) -> Answer:
    if not hits:
        return Answer(question=question, text=REFUSALS[lang], refused=True, lang=lang)

    response = client.chat.completions.create(
        model=deployment,
        messages=build_messages(question, hits, lang),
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
        lang=lang,
    )
