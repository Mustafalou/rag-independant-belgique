# rag-independant-belgique

Démo d'assistant IA qui répond aux questions sur le statut d'indépendant en Belgique,
uniquement à partir de documents publics officiels, avec les sources citées.

Projet d'apprentissage et de démonstration (RAG sur Azure). En construction.

> Information générale, pas un conseil juridique. Vérifiez toujours auprès de votre caisse sociale.

## Lancer en local (Windows, PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
uvicorn rag_be.api:app --reload
```

Puis ouvrir http://127.0.0.1:8000/health et http://127.0.0.1:8000/docs.

## Licence

MIT
