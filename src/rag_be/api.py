"""API web de la démo : la page, les routes /api/ask et /api/feedback, et la route de santé."""

import json
import logging
import time
import uuid
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from rag_be import __version__
from rag_be.config import get_settings
from rag_be.generation import Answer
from rag_be.limits import DailyLimiter, LimitReached, visitor_id

log = logging.getLogger("rag_be")

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Assistant statut d'indépendant (démo RAG)", version=__version__)


class AskRequest(BaseModel):
    question: str = Field(min_length=3)
    lang: Literal["fr", "en", "nl"] = "fr"


class Source(BaseModel):
    n: int
    title: str
    section: str
    url: str


class AskResponse(BaseModel):
    id: str  # identifiant de la réponse, pour le vote 👍 / 👎
    answer: str
    lang: str  # langue de la réponse (celle de la question, ou celle de la page si doute)
    refused: bool
    sources: list[Source]
    remaining: int


class FeedbackRequest(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{12}$")
    vote: Literal["up", "down"]


def log_event(event: str, **fields) -> None:
    """Écrit une ligne JSON sur la sortie standard.

    Azure Container Apps envoie cette sortie dans Log Analytics : on peut ensuite relire
    les vraies questions des visiteurs pour améliorer l'assistant.
    Jamais d'adresse IP ni d'identifiant de visiteur dans ces lignes.
    """
    print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


@lru_cache
def get_limiter() -> DailyLimiter:
    s = get_settings()
    return DailyLimiter(s.daily_limit_per_visitor, s.daily_limit_total)


def get_asker():
    """Renvoie la fonction qui répond. Les tests la remplacent par une fausse,
    pour ne pas appeler Azure."""
    from rag_be.rag import ask

    return ask


def client_ip(request: Request) -> str:
    # Derrière Azure Container Apps, l'adresse du visiteur est dans X-Forwarded-For
    # (la première de la liste). En local, on prend l'adresse de la connexion.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "inconnu"


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict:
    """Répond si l'application tourne. Azure s'en servira pour vérifier le conteneur."""
    return {"status": "ok", "env": get_settings().app_env, "version": __version__}


@app.post("/api/ask", response_model=AskResponse)
def ask_route(
    body: AskRequest,
    request: Request,
    limiter: Annotated[DailyLimiter, Depends(get_limiter)],
    asker: Annotated[Callable[..., Answer], Depends(get_asker)],
) -> AskResponse:
    question = body.question.strip()
    if len(question) > get_settings().question_max_chars:
        raise HTTPException(422, "Question trop longue.")

    try:
        remaining = limiter.consume(visitor_id(client_ip(request)))
    except LimitReached as e:
        log_event("limit", scope=e.scope)
        detail = (
            "Vous avez atteint la limite de questions pour aujourd'hui. Revenez demain."
            if e.scope == "visiteur"
            else "La démo a atteint sa limite du jour. Revenez demain."
        )
        raise HTTPException(429, detail) from None

    start = time.perf_counter()
    try:
        answer = asker(question, lang=body.lang)
    except Exception:
        # On garde le détail dans les journaux, pas dans la réponse au visiteur.
        log.exception("Échec de la réponse")
        log_event("error", question=question)
        raise HTTPException(503, "Le service est momentanément indisponible.") from None

    answer_id = uuid.uuid4().hex[:12]
    log_event(
        "ask",
        id=answer_id,
        page_lang=body.lang,
        lang=answer.lang,
        question=question,
        answer=answer.text,
        refused=answer.refused,
        sources=[s["chunk_id"] for s in answer.sources if "chunk_id" in s],
        seconds=round(time.perf_counter() - start, 2),
    )

    return AskResponse(
        id=answer_id,
        answer=answer.text,
        lang=answer.lang,
        refused=answer.refused,
        sources=[
            Source(n=s["n"], title=s["title"], section=s["section"], url=s["url"])
            for s in answer.sources
        ],
        remaining=remaining,
    )


@app.post("/api/feedback")
def feedback_route(body: FeedbackRequest) -> dict:
    """Vote 👍 / 👎 d'un visiteur sur une réponse.

    On écrit seulement l'identifiant de la réponse et le vote : dans Log Analytics, on
    retrouve la question et la réponse correspondantes grâce à l'identifiant.
    """
    log_event("feedback", id=body.id, vote=body.vote)
    return {"ok": True}
