"""Lance le jeu d'évaluation et affiche les scores.

Usage :  python scripts/evaluate.py --label "base"
         python scripts/evaluate.py --label "base" --no-judge   (plus rapide, sans juge)

Résultats : eval/results/<date>_<label>.jsonl (détail par question)
            eval/results/summary.csv            (une ligne par lancement, pour comparer)
Coût : environ 0,10 à 0,20 € par lancement complet avec le juge.
"""

import argparse
import csv
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import yaml

from rag_be.azure_clients import openai_client
from rag_be.config import get_settings
from rag_be.evaluation import judge_faithfulness, score, summarize
from rag_be.rag import ask

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "eval" / "questions.yaml"
RESULTS = ROOT / "eval" / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="sans-nom", help="nom du réglage testé")
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    questions = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    settings = get_settings()
    judge = None
    if not args.no_judge:
        client = openai_client()
        judge = lambda a: judge_faithfulness(client, settings.chat_deployment, a)

    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    detail_path = RESULTS / f"{stamp}_{args.label}.jsonl"
    scores = []
    with detail_path.open("w", encoding="utf-8") as f:
        for q in questions:
            answer = ask(q["question"])  # page en français : la langue doit être détectée
            s = score(q, answer, judge)
            scores.append(s)
            f.write(
                json.dumps(
                    {
                        **asdict(s),
                        "question": q["question"],
                        "reponse": answer.text,
                        "morceaux": [h["chunk_id"] for h in answer.retrieved],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            flag = "ok " if s.refusal_ok and s.faithful is not False else "!! "
            print(f"{flag}{q['id']}  {q['question'][:70]}")

    summary = {"date": stamp, "label": args.label, **summarize(scores)}
    summary_path = RESULTS / "summary.csv"
    # On réécrit tout le fichier : si une nouvelle mesure apparaît, les anciennes
    # lignes gardent une case vide dans la nouvelle colonne.
    rows = []
    if summary_path.exists():
        with summary_path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    rows.append(summary)
    fieldnames = list(summary) + [k for k in rows[0] if k not in summary]
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, restval="")
        writer.writeheader()
        writer.writerows(rows)

    print("\n" + "\n".join(f"{k:>18} : {v}" for k, v in summary.items()))
    print(f"\nDétail : {detail_path}")


if __name__ == "__main__":
    main()
