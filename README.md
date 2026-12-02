# rag-independant-belgique

**Démo en ligne : https://independant.mynextgen.be**

Assistant IA qui répond aux questions sur le statut d'indépendant en Belgique, uniquement
à partir de 20 pages publiques officielles (INASTI, INAMI, SPF Économie, Sécurité sociale),
et de 2 documents officiels en PDF (le barème « Cotisations 2026 » de l'INASTI et la fiche
« Vos droits en tant qu'indépendant » du SPF Sécurité sociale), en français et en néerlandais,
avec les sources citées. S'il ne trouve pas la réponse dans ces documents, il le dit.

Projet personnel d'apprentissage et de démonstration : un RAG (Retrieval-Augmented Generation)
écrit à la main, sans framework, déployé sur Azure.

> Information générale, pas un conseil juridique. Vérifiez toujours auprès de votre caisse sociale.

## Comment ça marche

```mermaid
flowchart LR
    subgraph Préparation["Préparation (une fois, sur un PC)"]
        A[20 pages + 2 PDF officiels<br/>en FR et en NL] --> B[Extraction du texte<br/>tableaux, menus retirés]
        B --> C[Morceaux<br/>300 mots max]
        C --> D[Embeddings<br/>text-embedding-3-small]
        D --> E[(Azure AI Search<br/>index hybride)]
    end
    subgraph Question["À chaque question"]
        Q[Question] --> R[Recherche hybride<br/>mots + vecteurs, fusion RRF]
        E --> R
        R --> G[gpt-4.1-mini<br/>5 passages numérotés]
        G --> S[Réponse avec sources<br/>ou refus]
    end
```

- **Recherche hybride** : la recherche par mots trouve les termes exacts (« droit passerelle »),
  la recherche par vecteurs trouve les questions formulées autrement (« j'ai fait faillite »).
- **Pages web et PDF** : les pages HTML sont découpées par intertitre. Les PDF n'ont pas de
  balises : la structure est retrouvée avec la taille et la couleur du texte, chaque montant
  de la colonne de droite est rattaché à sa ligne, et la citation ouvre la bonne page (`#page=2`).
- **Génération encadrée** : le modèle ne voit que les 5 passages trouvés, doit citer
  chaque passage utilisé et refuser si la réponse n'y est pas.
- **Trois langues** : français, néerlandais et anglais. La langue de la question est
  détectée automatiquement (celle de la page sert seulement en cas de doute), et la réponse
  est rédigée dans cette langue. Une question en néerlandais est cherchée telle quelle dans
  les pages officielles en néerlandais (champ `text_nl`, analyseur néerlandais). Une question
  dans une autre langue est traduite en français et cherchée dans les pages en français ;
  la réponse garde alors le terme officiel français entre parenthèses.

## Évaluation

30 questions de test en français (`eval/questions.yaml`) : 22 factuelles, 4 en langage
familier, 4 hors sujet, plus 11 questions en anglais et en néerlandais.
Résultat sur les 41 questions (essai « docs-nl » du 02/12/2026) :

| Mesure | Score | Ce qu'elle vérifie |
| --- | --- | --- |
| Bonne page trouvée (hit@5) | 0,97 | une page attendue est dans les 5 passages trouvés |
| Faits dans le contexte | 0,97 | les passages trouvés contiennent bien la réponse |
| Faits trouvés | 1,00 | les chiffres attendus sont dans la réponse (FR et NL) |
| Refus corrects | 1,00 | refuse les questions hors sujet, et seulement celles-là |
| Fidélité (LLM juge) | 0,94 | chaque phrase est soutenue par les sources |
| Bonne langue | 1,00 | la réponse est dans la langue de la question |

La seule recherche ratée est une question familière en anglais (« i'm sick, who do i need
to tell? ») : elle trouve les pages sur les cotisations en cas de maladie au lieu de la page
sur la déclaration à la mutualité.

L'historique des essais est dans `eval/results/summary.csv`. Par exemple, chercher 50 voisins
au lieu de 15 faisait **baisser** la qualité, et un tableau mal extrait trompait le juge.

```powershell
python scripts/evaluate.py --label mon-essai
```

## Architecture Azure

- **Azure AI Search** (niveau gratuit) : index hybride `independant-fr`.
- **Azure AI Foundry** : `text-embedding-3-small` et `gpt-4.1-mini`.
- **Azure Container Apps** : l'API FastAPI et la page, de 0 à 1 copie (s'éteint sans visiteur).
- **Sans aucune clé** : identité managée pour l'app, OIDC pour GitHub Actions.
  L'app a seulement le droit de lire l'index.
- **CI/CD** : à chaque push, tests et ruff, image Docker sur ghcr.io, déploiement.
- **Protection du budget** : 10 questions par visiteur et par jour, 300 pour tout le site,
  alerte de budget Azure.
- **Journal des questions** : chaque question et sa réponse sont écrites dans Log Analytics
  (sans adresse IP), gardées 30 jours, pour repérer les questions mal traitées.

Guides : [docs/azure-etape4.md](docs/azure-etape4.md) (recherche) et
[docs/azure-etape9.md](docs/azure-etape9.md) (mise en ligne).

## Lancer en local (Windows, PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,ingest]"   # ingest = lecture des PDF (pdfplumber)
pytest
uvicorn rag_be.api:app --reload
```

Puis ouvrir http://127.0.0.1:8000. Il faut le fichier `.env` (voir `.env.example`)
et une connexion Azure (`az login`).

Reconstruire l'index depuis les sources :

```powershell
python scripts/download_sources.py
python scripts/build_chunks.py
python scripts/build_index.py
```

## Structure

```
src/rag_be/
  ingest/        extraction HTML et découpage en morceaux
  embeddings.py  vecteurs des textes
  search_index.py  index et recherche hybride
  generation.py  prompt, citations, refus
  rag.py         le pipeline complet
  evaluation.py  les mesures de qualité
  api.py         FastAPI : page, /api/ask, /health
  limits.py      limites par visiteur et par jour
scripts/         téléchargement, index, évaluation
eval/            questions de test et résultats
```

## Limites connues

- 20 sujets seulement : pas encore la mutualité, la TVA en détail ni les obligations comptables.
- Sources de dates différentes : la FAQ du SPF sur l'étudiant-indépendant donne encore les
  montants 2024 (8.430,73 EUR), alors que le barème INASTI donne ceux de 2026 (8.687,04 EUR).
  La recherche ramène la FAQ, pas le barème : l'assistant répond donc avec les chiffres 2024.
  Une règle « prends la source la plus récente » dans le prompt n'a rien changé (essai
  « regle-date ») : le modèle ne peut pas préférer une source qu'il ne reçoit pas.
- Les compteurs de limite sont en mémoire (une seule copie de l'app).
- Les documents ne sont pas mis à jour automatiquement.

## Licence

MIT. Les pages sources appartiennent à leurs organismes ; seules leurs adresses sont dans le dépôt.
