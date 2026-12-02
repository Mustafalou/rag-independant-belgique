"""Pose une question et affiche la réponse avec ses sources.

Usage :  python scripts/ask.py "Qu'est-ce que le droit passerelle ?"
         python scripts/ask.py --debug "..."   (affiche aussi les 5 morceaux envoyés)
         python scripts/ask.py "What is the bridging right?"   (répond en anglais)
"""

import argparse

from rag_be.rag import ask


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="+")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--lang", choices=["fr", "en", "nl"], default="fr", help="si doute")
    args = parser.parse_args()

    answer = ask(" ".join(args.question), lang=args.lang)
    print(f"\n{answer.text}\n")
    if answer.refused:
        print("(refus : aucune source suffisante)")
    for s in answer.sources:
        print(f"[{s['n']}] {s['title']} > {s['section']}\n    {s['url']}")
    if args.debug:
        print("\n--- Morceaux envoyés au modèle ---")
        for i, hit in enumerate(answer.retrieved, start=1):
            print(f"[{i}] {hit['chunk_id']}  {hit['text'][:120]!r}")


if __name__ == "__main__":
    main()
