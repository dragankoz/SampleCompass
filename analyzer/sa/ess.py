"""The Essentia algorithms stage 1 and the EffNet front end use, on every system.

Where Essentia's Python package is installed (Linux, macOS) it is used directly. Windows has no such package, so
there native/essentia-helper (the same C++ library, built as a small program) does the work over a pipe. Each worker
process starts its own helper once and keeps it. SA_ESSENTIA=helper|package forces one of the two;
SA_ESSENTIA_HELPER=<path> points at another helper build.
"""

from __future__ import annotations

import atexit
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 44100
PROTOCOL = 1
OPS = {"about": 0, "onsets": 1, "rhythm": 2, "key": 3, "pyin": 4, "yinfft": 5, "mel": 6}
_EXE = "essentia-helper.exe" if sys.platform == "win32" else "essentia-helper"
_DEFAULT_HELPER = Path(__file__).resolve().parents[2] / "native" / "essentia-helper" / "bin" / _EXE


class Helper:
    def __init__(self, path: Path):
        if not path.exists():
            raise FileNotFoundError(f"Essentia helper not found: {path}")
        self.proc = subprocess.Popen([str(path), "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        atexit.register(self.close)
        about, info = self.call("about", np.zeros(0, np.float32))
        if int(info[0][0]) != PROTOCOL:
            raise RuntimeError(f"{path} speaks protocol {int(info[0][0])}, expected {PROTOCOL}")
        self.about = about

    def _read(self, n: int) -> bytes:
        b = self.proc.stdout.read(n)
        if len(b) != n:
            raise RuntimeError(f"Essentia helper stopped (exit code {self.proc.poll()})")
        return b

    def _u32(self) -> int:
        return struct.unpack("<I", self._read(4))[0]

    def call(self, op: str, x: np.ndarray) -> tuple[str, list[np.ndarray]]:
        x = np.ascontiguousarray(x, dtype="<f4")
        self.proc.stdin.write(struct.pack("<II", OPS[op], x.size))
        self.proc.stdin.write(x.tobytes())
        self.proc.stdin.flush()
        status = self._u32()
        text = self._read(self._u32()).decode("utf-8", "replace")
        arrays = [np.frombuffer(self._read(4 * self._u32()), "<f4") for _ in range(self._u32())]
        if status:
            raise RuntimeError(f"essentia: {text}")
        return text, arrays

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


_helper: Helper | None = None
_use_helper: bool | None = None


def _package():
    """essentia.standard, or None when the helper is to be used."""
    global _use_helper
    if _use_helper is None:
        want = os.environ.get("SA_ESSENTIA", "")
        if want not in ("", "helper", "package"):
            raise ValueError(f"SA_ESSENTIA must be 'helper' or 'package', not {want!r}")
        _use_helper = want == "helper" or (want == "" and sys.platform == "win32")
    if _use_helper:
        return None
    import essentia.standard as es

    return es


def _ask(op: str, x: np.ndarray) -> tuple[str, list[np.ndarray]]:
    global _helper
    if _helper is None or _helper.proc.poll() is not None:  # first use, or it died on an earlier file
        _helper = Helper(Path(os.environ.get("SA_ESSENTIA_HELPER") or _DEFAULT_HELPER))
    return _helper.call(op, x)


def onset_rate(m44: np.ndarray) -> tuple[np.ndarray, float]:
    """Onset times (s) and onsets per second."""
    if es := _package():
        return es.OnsetRate()(m44)
    _, (onsets, rate) = _ask("onsets", m44)
    return onsets, float(rate[0])


def rhythm(m44: np.ndarray) -> tuple[float, np.ndarray, float]:
    """RhythmExtractor2013 multifeature: BPM, beat times (s), confidence (0..5.32)."""
    if es := _package():
        bpm, ticks, conf, _, _ = es.RhythmExtractor2013(method="multifeature")(m44)
        return bpm, ticks, conf
    _, (res, ticks) = _ask("rhythm", m44)
    return float(res[0]), ticks, float(res[1])


def key_edma(m44: np.ndarray) -> tuple[str, str, float]:
    """KeyExtractor with the EDMA profile: key, scale, strength."""
    if es := _package():
        return es.KeyExtractor(profileType="edma", sampleRate=SR)(m44)
    text, (strength,) = _ask("key", m44)
    k, scale = text.split(" ")
    return k, scale, float(strength[0])


def pitch_yin_probabilistic(m44: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pitch (Hz, 0 = unvoiced) and voiced probability per 256-sample hop."""
    if es := _package():
        return es.PitchYinProbabilistic(frameSize=2048, hopSize=256, sampleRate=SR, outputUnvoiced="zero")(m44)
    _, (pitch, prob) = _ask("pyin", m44)
    return pitch, prob


def pitch_yin_fft(m44: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pitch (Hz) and confidence per 1024-sample hop, 4096-sample frames."""
    if es := _package():
        yin, win, spec = es.PitchYinFFT(frameSize=4096, sampleRate=SR), es.Windowing(type="hann"), es.Spectrum()
        res = [yin(spec(win(fr))) for fr in es.FrameGenerator(m44, frameSize=4096, hopSize=1024, startFromZero=True)]
        return np.array([r[0] for r in res]), np.array([r[1] for r in res])
    _, (hz, conf) = _ask("yinfft", m44)
    return hz.astype(np.float64), conf.astype(np.float64)


def musicnn_mel(audio16: np.ndarray) -> np.ndarray:
    """(frames, 96) mel bands of 16 kHz audio, 512-sample frames with a 256 hop: the EffNet front end."""
    if es := _package():
        mel = es.TensorflowInputMusiCNN()
        return np.asarray([mel(fr) for fr in es.FrameGenerator(audio16, frameSize=512, hopSize=256, startFromZero=True,
                                                               lastFrameToEndOfFile=True)], dtype=np.float32)
    _, (bands,) = _ask("mel", audio16)
    return bands.reshape(-1, 96)
