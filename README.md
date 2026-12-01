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

Puis ouvrir http://127.0.0.1:8000 (la page de la démo), http://127.0.0.1:8000/health
et http://127.0.0.1:8000/docs (la documentation de l'API).

La page appelle `POST /api/ask` avec `{"question": "..."}`. Il faut le fichier `.env`
et une connexion Azure (`az login`), voir [docs/azure-etape4.md](docs/azure-etape4.md).

## Limites de la démo publique

- 10 questions par visiteur et par jour, 300 pour tout le site (réglables dans `.env`).
- L'adresse IP n'est jamais gardée en clair : seulement une empreinte, en mémoire.
- Question limitée à 500 caractères. Les erreurs internes ne sont pas montrées au visiteur.

## Licence

MIT
