"""Compare the stage-1 results of two copies of the same library, e.g. one analyzed in WSL and one on Windows.

  python scripts/compare_metadata.py <root A> <root B> [--details out.json]

Reads <root>/<pack>/metadata.json and the CLAP embeddings; changes nothing. Needs numpy.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

KEY_FIELDS = {"tempo": ("metadata", "bpm"), "key": ("pitch", "key"), "root note": ("pitch", "root_note"),
              "loop/one-shot": ("metadata", "type"), "category": ("metadata", "category"),
              "fingerprint": ("ml", "chromaprint"), "tags": ("ml", "tags"), "mood": ("ml", "mood")}


def flat(o, pre=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat(v, f"{pre}.{k}" if pre else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from flat(v, f"{pre}[{i}]")
    else:
        yield pre, o


def value(sample, sec, key):
    v = ((sample.get(sec) or {}).get(key) or {}).get("value")
    if isinstance(v, dict):  # root note: the note itself, not its cents
        return v.get("note") or v.get("pc")
    if isinstance(v, list):
        return [x.get("tag") if isinstance(x, dict) else x for x in v]
    return v


def embeddings(root, pack):
    d = root / "_analysis" / "embeddings" / pack
    if not (d / "clap.npy").exists():
        return {}
    ids = json.loads((d / "clap.ids.json").read_text(encoding="utf-8"))["ids"]
    return dict(zip(ids, np.load(d / "clap.npy").astype(np.float32)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--details", type=Path)
    o = ap.parse_args()
    details = {}
    for meta in sorted(o.a.glob("*/metadata.json")):
        pack = meta.parent.name
        A, B = ({s["id"]: s for s in json.loads((r / pack / "metadata.json").read_text(encoding="utf-8"))["samples"]}
                for r in (o.a, o.b))
        both = A.keys() & B.keys()
        n, sections = Counter(), Counter()
        for i in sorted(both, key=lambda i: A[i]["path"]):
            x, y = dict(flat(A[i])), dict(flat(B[i]))
            d = {k: [x.get(k), y.get(k)] for k in sorted(x.keys() | y.keys()) if x.get(k) != y.get(k)}
            d.pop("file.mtime", None)
            if d:
                n["any detail"] += 1
                sections.update({".".join(k.split("[")[0].split(".")[:2]) for k in d})
                details[A[i]["path"]] = d
            n["error"] += bool(A[i].get("error")) != bool(B[i].get("error"))
            for name, (sec, key) in KEY_FIELDS.items():
                n[name] += value(A[i], sec, key) != value(B[i], sec, key)
        ea, eb = embeddings(o.a, pack), embeddings(o.b, pack)
        cos = [float(ea[i] @ eb[i] / (np.linalg.norm(ea[i]) * np.linalg.norm(eb[i]) + 1e-9)) for i in ea.keys() & eb.keys()]
        print(f"\n{pack}: {len(both)} samples in both, {len(A.keys() ^ B.keys())} in only one")
        for name in ("error", *KEY_FIELDS, "any detail"):
            print(f"  {name + ' differs':24}{n[name]}")
        if cos:
            print(f"  CLAP embedding cosine   lowest {min(cos):.5f}, mean {np.mean(cos):.5f} ({len(cos)} samples)")
        print("  fields that differ:", ", ".join(f"{k} {c}" for k, c in sections.most_common(12)) or "none")
    if o.details:
        o.details.write_text(json.dumps(details, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
