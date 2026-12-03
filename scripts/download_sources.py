"""Télécharge les pages listées dans data/sources.csv vers data/raw/.

Usage :  python scripts/download_sources.py                 (toutes les sources)
         python scripts/download_sources.py --only id1 id2  (seulement ces sources)

Pour chaque source, on garde le fichier brut (HTML ou PDF) et on note dans
data/raw/manifest.json l'URL, la date de collecte et le résultat. Ces fichiers
ne sont pas commités (voir .gitignore) : seule la liste des URL l'est.
"""

import argparse
import csv
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "sources.csv"
RAW_DIR = ROOT / "data" / "raw"
HEADERS = {"User-Agent": "rag-independant-belgique/0.1 (demo educative)"}
# Certains sites (fin.belgium.be) renvoient une page anti-robot avec un statut 200.
ANTI_ROBOT = ("testing whether you are a human", "what code is in the image")


def is_anti_robot(content: bytes) -> bool:
    text = content[:20000].decode("utf-8", errors="ignore").lower()
    return any(marker in text for marker in ANTI_ROBOT)


def extension_for(content_type: str) -> str:
    return ".pdf" if "pdf" in content_type else ".html"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="+", metavar="ID", help="ids de sources.csv à télécharger")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with SOURCES.open(encoding="utf-8") as f:
        sources = list(csv.DictReader(f))
    if args.only:
        unknown = set(args.only) - {s["id"] for s in sources}
        if unknown:
            raise SystemExit(f"Ids absents de sources.csv : {', '.join(sorted(unknown))}")
        sources = [s for s in sources if s["id"] in args.only]

    manifest = []
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=30) as client:
        for src in sources:
            entry = {**src, "collected_at": datetime.now(UTC).isoformat()}
            try:
                response = client.get(src["url"])
                entry["status"] = response.status_code
                entry["final_url"] = str(response.url)
                if response.status_code == 200 and is_anti_robot(response.content):
                    entry["status"] = "anti-robot"
                    entry["error"] = "page anti-robot : enregistrer la page depuis le navigateur"
                elif response.status_code == 200:
                    ext = extension_for(response.headers.get("content-type", ""))
                    path = RAW_DIR / f"{src['id']}{ext}"
                    path.write_bytes(response.content)
                    entry["file"] = path.name
                    entry["sha256"] = hashlib.sha256(response.content).hexdigest()
            except httpx.HTTPError as exc:
                entry["status"] = "erreur"
                entry["error"] = str(exc)
            manifest.append(entry)
            print(f"{entry['status']!s:>6}  {src['id']}")
            time.sleep(1)  # politesse envers les sites officiels

    manifest_path = RAW_DIR / "manifest.json"
    if args.only and manifest_path.exists():
        # On garde les entrées des autres sources et on remplace seulement celles téléchargées.
        done = {e["id"] for e in manifest}
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_all = [e for e in old if e["id"] not in done] + manifest
    else:
        manifest_all = manifest
    manifest_path.write_text(
        json.dumps(manifest_all, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ok = sum(1 for e in manifest if e["status"] == 200)
    print(f"\n{ok}/{len(manifest)} sources téléchargées dans {RAW_DIR}")


if __name__ == "__main__":
    main()
