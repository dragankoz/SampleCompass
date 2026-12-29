"""Download the Essentia models stage 2 uses for genre, mood, instruments and style similarity.

They come from their authors (essentia.upf.edu/models, CC BY-NC-SA 4.0) and are checked against the versions that were
tested. Run once per clone, with any Python 3: python scripts/fetch_essentia_models.py
"""
import hashlib
import http.client
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://essentia.upf.edu/models/"
TARGET = Path(__file__).resolve().parents[1] / "analyzer" / "models" / "essentia"
FILES = {
    "feature-extractors/discogs-effnet/discogs-effnet-bsdynamic-1.onnx": "a280825b334797cf677939db8cd5762c0392aedd0ca6415dbc1cd083f045e43c",
    "classification-heads/mtg_jamendo_moodtheme/mtg_jamendo_moodtheme-discogs-effnet-1.onnx": "7d6270acaa5f4bba4b115a0d6849aca05ed6bd153dcb6d9da4f6ab9f99ef10ff",
    "classification-heads/mtg_jamendo_instrument/mtg_jamendo_instrument-discogs-effnet-1.onnx": "9ae2d9e763d66bd8eed654d1ac3aa171e6539cb8a0e11f3dcd53df1428980802",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str) -> bytes:
    for wait in (5, 20, 60, None):  # a busy server often answers a little later
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:
            if wait is None or getattr(e, "code", 500) in (403, 404):
                raise
            print(f"{url}: {e}; trying again in {wait} s", file=sys.stderr, flush=True)
            time.sleep(wait)
    raise AssertionError


def main() -> int:
    TARGET.mkdir(parents=True, exist_ok=True)
    new = 0
    for name, digest in FILES.items():
        target = TARGET / Path(name).name
        if target.exists() and sha256(target.read_bytes()) == digest:
            continue
        data = download(BASE + name)
        if sha256(data) != digest:
            print(f"{BASE + name} is not the tested version; it was not saved", file=sys.stderr)
            return 1
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        new += 1
    print(f"Essentia models: {new} downloaded, {len(FILES) - new} already there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
