"""Download the drum transcription code and weights (ADTOF-pytorch) from its author's repository.

That repository has no licence, so its files are not part of this one. Each file is checked against the version that was
reviewed; nothing is written if one differs. Run once per clone, with any Python 3: python scripts/fetch_adtof.py
"""
import hashlib
import http.client
import sys
import time
import urllib.request
from pathlib import Path

COMMIT = "85c192e78f716ea0b111cc8a5ee4a8f6a3a4f8a9"
BASE = f"https://raw.githubusercontent.com/xavriley/ADTOF-pytorch/{COMMIT}/src/adtof_pytorch/"
ANALYZER = Path(__file__).resolve().parents[1] / "analyzer"
CODE, WEIGHTS = ANALYZER / "sa" / "ml" / "adtof", ANALYZER / "models" / "adtof"
FILES = {
    "audio.py": (CODE, "9aac619b430a3bd7551918bd1f187f53f0ad4e17cd615fbeb868cdf4c088cb0e"),
    "model.py": (CODE, "7537ddd224996fee8eeeade3c2965ba2d502465a724b27a38a41b97c85e62865"),
    "post_processing.py": (CODE, "b6b4a41fe5f13c61b35eb2dc4cad5e2fbc6c4ac47a9c9046cf9d0aced697db66"),
    "data/adtof_frame_rnn_pytorch_weights.pth": (WEIGHTS, "1bc986e596ec47ba0b44916f87cd4a39f0b2bec23596df3fb5d0e87749217320"),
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
    todo = {}
    for name, (folder, digest) in FILES.items():
        target = folder / Path(name).name
        if target.exists() and sha256(target.read_bytes()) == digest:
            continue
        data = download(BASE + name)
        if sha256(data) != digest:
            print(f"{BASE + name} is not the reviewed version; nothing was written", file=sys.stderr)
            return 1
        todo[target] = data
    for target, data in todo.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"ADTOF: {len(todo)} files downloaded, {len(FILES) - len(todo)} already there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
