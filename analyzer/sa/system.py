"""What differs between Linux, macOS and Windows: default paths, virtual environments, helper programs."""

from __future__ import annotations

import os
import shutil
import subprocess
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


def memory_gb() -> tuple[float, float]:
    """This process's memory now and the computer's free memory, in GB. On Windows both count committed memory, because
    a program there gets a memory error when that runs out, even with RAM left. (0, 0) where it isn't known."""
    try:
        if WINDOWS:
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                    (n, ctypes.c_size_t) for n in ("peak_ws", "ws", "q1", "q2", "q3", "q4", "commit", "peak_commit")]

            class Status(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                    (n, ctypes.c_uint64) for n in ("ram", "ram_free", "commit_limit", "commit_free", "v", "v_free", "x")]

            c, s = Counters(), Status()
            c.cb, s.cb = ctypes.sizeof(c), ctypes.sizeof(s)
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetCurrentProcess.restype = wintypes.HANDLE
            k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
            if not k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb) or not k.GlobalMemoryStatusEx(ctypes.byref(s)):
                return 0.0, 0.0
            return c.commit / 1e9, s.commit_free / 1e9
        if sys.platform == "darwin":
            import ctypes

            info = (ctypes.c_uint64 * 64)()  # struct rusage_info_v0: a 16-byte id, then 64-bit numbers
            if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(os.getpid(), 0, info):
                return 0.0, 0.0
            stat = subprocess.run(["/usr/bin/vm_stat"], capture_output=True, text=True, check=True).stdout.splitlines()
            pages = {k: int(v.strip(" .")) for k, v in (x.split(":") for x in stat[1:] if ":" in x) if v.strip(" .").isdigit()}
            free = sum(pages[k] for k in ("Pages free", "Pages purgeable", "File-backed pages")) * os.sysconf("SC_PAGE_SIZE")
            return info[9] / 1e9, free / 1e9  # phys_footprint: what Activity Monitor shows, with compressed and swapped memory
        if sys.platform == "linux":
            used = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
            free = next(int(x.split()[1]) * 1024 for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable"))
            return used / 1e9, free / 1e9
    except (OSError, AttributeError, KeyError, StopIteration, ValueError, subprocess.SubprocessError):
        pass
    return 0.0, 0.0
