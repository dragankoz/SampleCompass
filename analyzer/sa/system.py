"""What differs between Linux, macOS and Windows: default paths, virtual environments, helper programs."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
if sys.platform == "darwin":
    # Before torch is imported: run the few operations Apple's GPU lacks on the processor instead of failing
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
REPO = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = r"J:\Wav" if WINDOWS else "/mnt/j/Wav"
MAX_WORKERS = 60 if WINDOWS else 1000  # Windows can wait on at most 63 process handles


def long_path(p: str | Path) -> Path:
    r"""On Windows, an absolute path in \\?\ form, so files deeper than 260 characters open; elsewhere unchanged."""
    if not WINDOWS:
        return Path(p)
    s = os.path.abspath(p)
    if s.startswith("\\\\?\\"):
        return Path(s)
    return Path("\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s)


def plain_path(p: str | Path) -> str:
    r"""The ordinary spelling of a \\?\ path when it is short enough for programs that don't know that form."""
    s = str(p)
    if WINDOWS and s.startswith("\\\\?\\") and not s.startswith("\\\\?\\UNC\\") and len(s) < 260:
        return s[4:]
    return s


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WINDOWS else "bin/python")


def torch_device() -> str:
    """Where PyTorch runs: "cuda" (NVIDIA) if there is one, else "cpu". SA_DEVICE forces another.

    On a Mac, SA_DEVICE=mps uses Apple's GPU. Not the default: no Mac with one was at hand to test it, and GitHub's Macs
    are virtual machines without a usable GPU."""
    if os.environ.get("SA_DEVICE"):
        return os.environ["SA_DEVICE"]
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def stage2_python() -> Path:
    """Stage 2 has its own environment (.venv-s2) on Linux; on Windows and Macs it shares stage 1's."""
    return venv_python(REPO / "analyzer" / (".venv-s2" if sys.platform == "linux" else ".venv"))


def fpcalc() -> str | None:
    """Chromaprint's fpcalc: SA_FPCALC, then native/fpcalc/ in this repository (setup-windows.ps1), then PATH."""
    if os.environ.get("SA_FPCALC"):
        return os.environ["SA_FPCALC"]
    local = REPO / "native" / "fpcalc" / ("fpcalc.exe" if WINDOWS else "fpcalc")
    return str(local) if local.exists() else shutil.which("fpcalc")


def utf8_output() -> None:
    """Pack names may hold any character; Windows would otherwise print in the local code page and fail."""
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
