"""Does the analysis get through a larger pack on a computer with little memory? Generated sounds only.

  python scripts/memory_test.py make  <folder> [files]         write a pack of loops and one-shots of many lengths
  python scripts/memory_test.py limit <GB> <program> [args]    run a program with at most this much memory (Windows)
  python scripts/memory_test.py check <folder>                 every sample must have all its results
  python scripts/memory_test.py forget <folder> old|new        make it look as if Whisper had run out of memory, noted
                                                               the way installer 0.1.0 did, or as now for 5 samples
  python scripts/memory_test.py rx2 <folder> make|decode|check|edit|check-edit  a pack whose RX2 files can only be read later. "decode"
                                                               writes what the REX library would have (no real RX2 files);
                                                               "edit" adds, replaces and removes a file

Run it with the analyzer's Python.
"""
import json
import subprocess
import sys
from pathlib import Path

PACK, RX2_PACK = "Memory Test", "RX2 Test"
VOCALS = 16  # Whisper takes 10 to 30 s for each on a processor


def make(root: Path, count: int) -> None:
    import numpy as np
    import soundfile as sf

    rng = np.random.default_rng(2)
    d = root / PACK
    d.mkdir(parents=True)
    for i in range(count):
        kind = "vocal" if i < VOCALS else ("synth loop", "bass loop", "drum loop", "chord")[i % 4]
        s = float(rng.uniform(1.0, 30.0 if i < VOCALS else 16.0))
        x = np.arange(int(s * 44100)) / 44100
        f = 55 * 2 ** (rng.integers(0, 36) / 12)
        y = sum(np.sin(2 * np.pi * f * k * x) / k for k in range(1, 6)) * (0.6 + 0.4 * np.sin(2 * np.pi * 2 * x))
        y = np.stack([y, np.roll(y, 40)], 1) + rng.standard_normal((len(x), 2)) * (0.5 if "drum" in kind else 0.02)
        sf.write(d / f"{kind} {i:04d}.wav", (y / np.abs(y).max() * 0.8).astype(np.float32), 44100, subtype="PCM_16")
    print(f"{count} files in {d}")


def limit(gb: float, cmd: list[str]) -> int:
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("t1", ctypes.c_int64), ("t2", ctypes.c_int64), ("flags", wintypes.DWORD), ("minws", ctypes.c_size_t),
                    ("maxws", ctypes.c_size_t), ("active", wintypes.DWORD), ("affinity", ctypes.c_size_t),
                    ("priority", wintypes.DWORD), ("sched", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process", ctypes.c_size_t), ("job", ctypes.c_size_t),
                    ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    info = Extended()
    info.basic.flags = 0x200  # JOB_OBJECT_LIMIT_JOB_MEMORY: committed memory of all its processes together
    info.job = int(gb * 1e9)
    if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) or not k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
        raise ctypes.WinError(ctypes.get_last_error())
    rc = subprocess.run(cmd).returncode  # inherits the job
    k.QueryInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info), None)
    print(f"exit code {rc}, most memory used {info.peak_job / 1e9:.1f} GB of {gb:g} GB", flush=True)
    return rc


def check(root: Path) -> int:
    d = json.loads((root / PACK / "metadata.json").read_text(encoding="utf-8"))
    bad = [r["path"] for r in d["samples"] if r.get("error") or r.get("stage2_errors") or r.get("stage2_missing")]
    failures = {k: n for k, n in d["summary"]["stage2"]["failures"].items() if n}
    lyrics = sum("lyrics" in (r.get("vocal") or {}) for r in d["samples"])
    print(f"{len(d['samples'])} samples, {len(bad)} with errors, failures {failures}, {lyrics} heard by Whisper")
    probed = d["summary"]["stage2"].get("whisper", 0)
    return 1 if bad or failures or min(lyrics, probed) < VOCALS else 0


def forget(root: Path, how: str) -> None:
    p = root / PACK / "metadata.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    heard = [r for r in d["samples"] if "lyrics" in (r.get("vocal") or {})][:5 if how == "new" else None]
    for r in heard:
        del r["vocal"]["lyrics"]
        if how == "new":
            r["stage2_missing"] = ["whisper"]
    d["summary"]["stage2"]["failures"]["whisper"] = len(heard)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"{len(heard)} samples to do again")


def differences(a: dict, b: dict) -> list[str]:
    return [f"{k}: {str(a.get(k))[:300]} -> {str(b.get(k))[:300]}" for k in {*a, *b} if a.get(k) != b.get(k)]


def rx2(root: Path, step: str) -> int:
    import numpy as np
    import soundfile as sf

    d, out = root / RX2_PACK, root / "_analysis" / "rex" / RX2_PACK
    names, copy = ["synth loop 1", "drum loop 2", "vocal loop 3"], root / "_analysis" / "rx2-before.json"
    rng, x = np.random.default_rng(5), np.arange(4 * 44100) / 44100  # two bars at 120 BPM
    sounds = {n: sum(np.sin(2 * np.pi * f * k * x) / k for k in range(1, 6)) * np.exp(-(x % 0.5) * 6) * 0.3 + rng.standard_normal(len(x)) * 0.01
              for n, f in zip([*names, "bass loop"], (220, 60, 330, 55))}
    if step == "make":
        d.mkdir(parents=True)
        for n in names:
            (d / f"{n}.rx2").write_text("not a real one")
        sf.write(d / "bass loop.wav", sounds["bass loop"].astype(np.float32), 44100, subtype="PCM_16")
        return 0
    if step == "decode":
        copy.write_bytes((d / "metadata.json").read_bytes())
        out.mkdir(parents=True)
        for n in names:
            sf.write(out / f"{n}.wav", sounds[n].astype(np.float32), 44100, subtype="FLOAT")
            (out / f"{n}.json").write_text(json.dumps({"tempo": 120.0, "slices": 8, "beats": 8, "time_signature": "4/4", "bit_depth": 16}))
        return 0
    if step == "edit":
        copy.write_bytes((d / "metadata.json").read_bytes())
        sf.write(d / "pad 4.wav", sounds["bass loop"].astype(np.float32) * 0.5, 44100, subtype="PCM_16")
        sf.write(d / "bass loop.wav", np.tile(sounds["bass loop"], 2).astype(np.float32), 44100, subtype="PCM_16")
        (d / "drum loop 2.rx2").unlink()
        return 0
    old, new = (json.loads(p.read_text(encoding="utf-8")) for p in (copy, d / "metadata.json"))
    before, after = ({r["path"]: r for r in m["samples"]} for m in (old, new))
    problems = [f"{p}: {r.get('error') or r.get('stage2_missing') or r.get('stage2_errors')}" for p, r in after.items()
                if r.get("error") or r.get("stage2_missing") or r.get("stage2_errors")]
    for r in (*before.values(), *after.values()):
        r.get("ml", {}).pop("duplicates", None)  # may rightly change when other files come and go
    wav = f"{RX2_PACK}\\bass loop.wav"
    if step == "check-edit":
        added, gone, kept = f"{RX2_PACK}\\pad 4.wav", f"{RX2_PACK}\\drum loop 2.rx2", f"{RX2_PACK}\\vocal loop 3.rx2"
        if set(after) != {*before, added} - {gone}:
            problems.append(f"files: {sorted(before)} before, {sorted(after)} after")
        if before[kept] != after[kept]:
            problems.append(f"an unchanged file has other results: {differences(before[kept], after[kept])}")
        if after[wav]["technical"]["duration_s"]["value"] != 8.0:
            problems.append("the replaced file was not analyzed again")
    elif before[wav] != after[wav]:
        problems.append(f"the WAV has other results: {differences(before[wav], after[wav])}")
    elif set(before) != set(after) or sum("error" in r for r in before.values()) != len(names):
        problems.append(f"files: {sorted(before)} before, {sorted(after)} after")
    problems += [f"{p}: no tempo from the RX2 file" for p, r in after.items()
                 if p.endswith(".rx2") and (r.get("metadata", {}).get("bpm") or {}).get("value") != 120]
    for model in ("clap", "effnet", "mert"):
        ids = json.loads((root / "_analysis" / "embeddings" / RX2_PACK / f"{model}.ids.json").read_text(encoding="utf-8"))["ids"]
        if set(ids) != {r["id"] for r in after.values()}:
            problems.append(f"{model}: {len(ids)} embeddings for {len(after)} files")
    print("\n".join(problems) or "only the files that needed it were analyzed")
    return 1 if problems else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["make"]:
        make(Path(a[1]), int(a[2]) if len(a) > 2 else 600)
    elif a[:1] == ["limit"]:
        sys.exit(limit(float(a[1]), a[2:]))
    elif a[:1] == ["check"]:
        sys.exit(check(Path(a[1])))
    elif a[:1] == ["forget"]:
        forget(Path(a[1]), a[2])
    elif a[:1] == ["rx2"]:
        sys.exit(rx2(Path(a[1]), a[2]))
    else:
        sys.exit(__doc__)
