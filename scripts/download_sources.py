"""Télécharge les pages listées dans data/sources.csv vers data/raw/.

Usage :  python scripts/download_sources.py

Pour chaque source, on garde le fichier brut (HTML ou PDF) et on note dans
data/raw/manifest.json l'URL, la date de collecte et le résultat. Ces fichiers
ne sont pas commités (voir .gitignore) : seule la liste des URL l'est.
"""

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


def extension_for(content_type: str) -> str:
    return ".pdf" if "pdf" in content_type else ".html"


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with SOURCES.open(encoding="utf-8") as f:
        sources = list(csv.DictReader(f))

    manifest = []
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=30) as client:
        for src in sources:
            entry = {**src, "collected_at": datetime.now(UTC).isoformat()}
            try:
                response = client.get(src["url"])
                entry["status"] = response.status_code
                entry["final_url"] = str(response.url)
                if response.status_code == 200:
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

    (RAW_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ok = sum(1 for e in manifest if e["status"] == 200)
    print(f"\n{ok}/{len(manifest)} sources téléchargées dans {RAW_DIR}")


if __name__ == "__main__":
    main()
