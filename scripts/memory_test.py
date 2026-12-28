"""Does the analysis get through a larger pack on a computer with little memory? Generated sounds only.

  python scripts/memory_test.py make  <folder> [files]         write a pack of loops and one-shots of many lengths
  python scripts/memory_test.py limit <GB> <program> [args]    run a program with at most this much memory (Windows)
  python scripts/memory_test.py check <folder>                 every sample must have all its results
  python scripts/memory_test.py forget <folder> old|new        make it look as if Whisper had run out of memory, noted
                                                               the way installer 0.1.0 did, or as now for 5 samples

Run it with the analyzer's Python.
"""
import json
import subprocess
import sys
from pathlib import Path

PACK = "Memory Test"
VOCALS = 40  # Whisper takes about 10 s for each on a processor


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
    else:
        sys.exit(__doc__)
