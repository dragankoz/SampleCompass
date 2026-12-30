"""End-to-end check with generated sounds whose tempo, key and notes are known. No real samples needed.

  python scripts/smoke_test.py make  <folder>                    write a small sample library (downloads one speech clip)
  SampleKompass run --root <folder> [--stage2]
  python scripts/smoke_test.py check <folder> <SampleKompass>    compare the results and query the MCP server

Run it with the analyzer's Python (it uses numpy and soundfile).
"""
import hashlib
import io
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
PACK_A, PACK_B = "Test Drums", "Test Ünïcode パック"
# Eleven seconds of President Kennedy's 1961 inaugural address (public domain), from the test files of OpenAI's Whisper
SPEECH_URL = "https://raw.githubusercontent.com/openai/whisper/v20250625/tests/jfk.flac"
SPEECH_SHA256 = "63a4b1e4c1dc655ac70961ffbf518acd249df237e5a0152faae9a4a836949715"


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def t(s: float) -> np.ndarray:
    return np.arange(int(s * SR)) / SR


def kick() -> np.ndarray:
    x = t(0.3)
    return 0.9 * np.sin(2 * np.pi * (50 * x + 60 * (1 - np.exp(-x * 40)) / 40)) * np.exp(-x * 12)


def noise(s: float, decay: float, rng, high: bool = False) -> np.ndarray:
    x = rng.standard_normal(int(s * SR))
    if high:
        x = np.diff(x, prepend=0.0, n=2) * 0.4
    return 0.4 * x * np.exp(-np.arange(len(x)) / SR * decay)


def tone(midi: float, s: float, decay: float = 1.0) -> np.ndarray:
    x = t(s)
    y = sum(np.sin(2 * np.pi * hz(midi) * k * x) / k ** 1.5 for k in range(1, 8))
    fade = np.minimum(1, np.minimum(x, s - x) / 0.005)
    return 0.3 * y * np.exp(-x * decay) * fade


def put(out: np.ndarray, at: float, x: np.ndarray) -> None:
    i = int(round(at * SR))
    n = min(len(x), len(out) - i)
    out[i:i + n] += x[:n]


def drum_loop(bpm: float, bars: int, rng) -> np.ndarray:
    beat = 60 / bpm
    out = np.zeros(int(round(bars * 4 * beat * SR)))
    for b in range(bars * 4):
        put(out, b * beat, kick())
        put(out, (b + 0.5) * beat, noise(0.06, 70, rng, high=True))
        if b % 2:
            put(out, b * beat, noise(0.2, 25, rng))
    return out * 0.7


def chord_loop(bpm: float, chords: list[list[int]]) -> np.ndarray:
    beat = 60 / bpm
    out = np.zeros(int(round(len(chords) * 4 * beat * SR)))
    for i, c in enumerate(chords):
        for m in c:
            for b in range(4):
                put(out, (i * 4 + b) * beat, tone(m, beat, 2.0) * 0.4)
    return out


def make(root: Path) -> None:
    rng = np.random.default_rng(1)
    a, b = root / PACK_A, root / PACK_B
    (a / "Loops").mkdir(parents=True), (b / "Takes").mkdir(parents=True)

    def write(p: Path, x: np.ndarray, fmt: str, sub: str | None = None) -> None:
        sf.write(p, (x / max(1.0, np.abs(x).max() * 1.05)).astype(np.float32), SR, format=fmt, subtype=sub)

    write(a / "Loops" / "drum loop 120 bpm.wav", drum_loop(120, 4, rng), "WAV", "PCM_24")
    write(a / "Loops" / "beat loop 100 bpm.aif", drum_loop(100, 4, rng), "AIFF", "PCM_16")
    write(a / "Loops" / "beat loop 128 bpm.mp3", drum_loop(128, 4, rng), "MP3")
    write(a / "kick 01.wav", kick(), "WAV", "PCM_16")
    write(a / "closed hat 01.wav", noise(0.08, 60, rng, high=True), "WAV", "PCM_16")
    write(b / "Takes" / "bass one shot.wav", tone(29, 1.5), "WAV", "PCM_16")                       # F1
    am = [[57, 60, 64], [53, 57, 60], [50, 53, 57], [52, 56, 59]]                                # Am F Dm E
    write(b / "Takes" / "chords 120 bpm.wav", chord_loop(120, am), "WAV", "PCM_16")
    (b / "empty.aif").write_bytes(b"")
    with urllib.request.urlopen(SPEECH_URL, timeout=60) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != SPEECH_SHA256:
        raise SystemExit(f"{SPEECH_URL} is not the expected file")
    x, sr = sf.read(io.BytesIO(data), dtype="float32")
    sf.write(b / "Takes" / "track 07.wav", x, sr, subtype="PCM_16")  # a name that says nothing: the speech probe must find it
    print(f"{sum(1 for p in root.rglob('*') if p.is_file())} files in {root}")


class Mcp:
    def __init__(self, exe: str, root: Path):
        self.p = subprocess.Popen([exe, "serve", "--root", str(root)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  encoding="utf-8")
        self.n = 0
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, m: dict) -> None:
        self.p.stdin.write(json.dumps(m) + "\n")
        self.p.stdin.flush()

    def ask(self, method: str, params: dict) -> dict:
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        while line := self.p.stdout.readline():
            r = json.loads(line)
            if r.get("id") == self.n:
                if "error" in r:
                    raise RuntimeError(r["error"])
                return r["result"]
        raise RuntimeError("the server stopped")

    def tool(self, name: str, **args) -> dict:
        r = self.ask("tools/call", {"name": name, "arguments": args})
        text = r["content"][0]["text"]
        if r.get("isError"):
            raise RuntimeError(text)
        return json.loads(text)


def check(root: Path, exe: str) -> int:
    bad = 0

    def expect(what: str, got, ok: bool) -> None:
        nonlocal bad
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {what}: {got}")

    recs, stage2 = {}, False
    for pack in (PACK_A, PACK_B):
        d = json.loads((root / pack / "metadata.json").read_text(encoding="utf-8"))
        stage2 = 2 in d["stages_completed"]
        recs |= {r["path"].split("\\")[-1]: r for r in d["samples"]}
        for r in d["samples"]:
            if r.get("error") or r.get("stage2_errors"):
                expect(r["path"], r.get("error") or r["stage2_errors"], False)
        if pack == PACK_B:
            expect("not_audio", d["not_audio"], [x["not_audio"] for x in d["not_audio"]] == ["empty file"])

    def val(name: str, sec: str, key: str):
        return ((recs[name].get(sec) or {}).get(key) or {}).get("value")

    for name, bpm in (("drum loop 120 bpm.wav", 120), ("beat loop 100 bpm.aif", 100), ("beat loop 128 bpm.mp3", 128)):
        heard = val(name, "loop", "audio_tempo") or 0
        expect(f"{name} tempo heard", heard, any(abs(heard - bpm * f) < 2 for f in (0.5, 1, 2)))
        expect(f"{name} type", val(name, "metadata", "type"), val(name, "metadata", "type") == "loop")
    expect("120 bpm bars", val("drum loop 120 bpm.wav", "loop", "bar_count"), val("drum loop 120 bpm.wav", "loop", "bar_count") == 4)
    root_note = val("bass one shot.wav", "pitch", "root_note")
    expect("bass root note", root_note, bool(root_note) and root_note["pc"] == "F")
    key = val("chords 120 bpm.wav", "pitch", "key")
    expect("chords key", key, key in ("A minor", "C major"))
    expect("fingerprint", bool(val("drum loop 120 bpm.wav", "ml", "chromaprint")), bool(val("drum loop 120 bpm.wav", "ml", "chromaprint")))
    print("     categories heard:", {n: [val(n, "metadata", "category"), val(n, "ml", "clap_category_top3")] for n in recs})
    if stage2:
        d = val("drum loop 120 bpm.wav", "loop", "drum_transcription")
        expect("four on the floor", d, bool(d) and bool(d.get("four_on_the_floor")))
        n = val("chords 120 bpm.wav", "pitch", "transcription")
        expect("chord MIDI", n, bool(n) and n.get("note_count", 0) >= 12)
        expect("genre", val("drum loop 120 bpm.wav", "ml", "genre"), bool(val("drum loop 120 bpm.wav", "ml", "genre")))
        text, kind = str(val("track 07.wav", "vocal", "lyrics")), val("track 07.wav", "metadata", "variant")
        expect("speech", (kind, val("track 07.wav", "technical", "duration_s"), text), "country" in text.lower() and kind == "spoken")

    m = Mcp(exe, root)
    r = m.tool("search_samples", type="loop", bpm=120)
    files = [s["file"] for s in r["results"]]
    expect("search: 120 BPM loops", files, len(files) >= 2 and all(Path(f).is_file() for f in files))
    s = m.tool("get_sample", sample=files[0])
    expect("get_sample by full path", s.get("file"), s.get("file") == files[0])
    s = m.tool("similar_samples", sample=files[0])
    expect("similar_samples", [Path(x["file"]).name for x in s["results"]], len(s["results"]) > 0)
    if (Path(exe).resolve().parent / "models" / "clap-text" / "clap_text.onnx").exists():
        r = m.tool("describe_sound", description="a drum loop with a kick on every beat")
        top = r["results"][0]["file"]
        expect("describe_sound: drum loop", top, "loop" in Path(top).name)
    m.p.stdin.close()
    m.p.wait(20)
    print(f"{bad} checks failed" if bad else "all checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    if len(sys.argv) == 3 and sys.argv[1] == "make":
        make(Path(sys.argv[2]))
    elif len(sys.argv) == 4 and sys.argv[1] == "check":
        sys.exit(check(Path(sys.argv[2]), sys.argv[3]))
    else:
        sys.exit(__doc__)
