FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

# On installe le paquet (code + page web). Pas de données ni d'index dans l'image :
# l'app interroge Azure AI Search et Foundry au moment de chaque question.
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install .

# L'app ne tourne pas en root : si quelqu'un trouvait une faille, il aurait moins de droits.
RUN useradd --create-home app
USER app

EXPOSE 8000
CMD ["uvicorn", "rag_be.api:app", "--host", "0.0.0.0", "--port", "8000"]
