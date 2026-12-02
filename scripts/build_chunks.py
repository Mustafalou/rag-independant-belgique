"""Lit data/raw/, extrait le texte, découpe en morceaux et écrit data/processed/chunks.jsonl.

Usage :  python scripts/build_chunks.py [--max-words 300] [--overlap 50]
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from rag_be.ingest.chunking import chunk_document
from rag_be.ingest.extract import extract
from rag_be.ingest.pdf_extract import extract_pdf

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "chunks.jsonl"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-words", type=int, default=300)
    parser.add_argument("--overlap", type=int, default=50)
    args = parser.parse_args()

    manifest = json.loads((RAW_DIR / "manifest.json").read_text(encoding="utf-8"))
    all_chunks = []
    for entry in manifest:
        if entry.get("status") != 200 or not entry.get("file"):
            continue
        path = RAW_DIR / entry["file"]
        if path.suffix == ".pdf":
            doc = extract_pdf(path)
        else:
            doc = extract(path.read_text(encoding="utf-8", errors="replace"))
        langue = entry.get("langue") or "fr"
        chunks = chunk_document(
            doc, entry["id"], entry["url"], args.max_words, args.overlap, langue=langue
        )
        all_chunks += chunks
        words = sum(c.n_words for c in chunks)
        print(f"{len(chunks):3d} morceaux  {words:5d} mots  {langue}  {entry['id']}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps({**asdict(c), "n_words": c.n_words}, ensure_ascii=False) + "\n")
    sizes = sorted(c.n_words for c in all_chunks)
    print(f"\n{len(all_chunks)} morceaux au total, taille médiane {sizes[len(sizes) // 2]} mots")
    print(f"Écrit dans {OUT}")


if __name__ == "__main__":
    main()
