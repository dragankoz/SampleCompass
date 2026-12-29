"""Stage 2: the heavy models, run on packs that stage 1 has finished.

  * Discogs-EffNet (ONNX, GPU): 1280-d embedding for every sample; Discogs genre/style, MTG-Jamendo
    mood/theme and instruments for loops (and long one-shots for mood/instruments).
  * MERT-v1-95M (GPU): 768-d music embedding for every sample.
  * Whisper large-v3-turbo (GPU): words + language for vocal samples. It also probes samples of 3 s or more whose
    category came from CLAP, not names: clear speech (old recordings CLAP takes for brass, film quotes) is relabeled
    as a spoken vocal one-shot, and its tempo, key and transcribed MIDI are dropped (see _relabel_speech). Clear
    words that CLAP hears as singing only make the sample a vocal; it keeps its type, tempo, key and MIDI
    (see _relabel_sung).
  * Basic Pitch (ONNX): MIDI transcription of melodic, bass and vocal loops and chordal one-shots,
    with a key estimate from the notes that is cross-checked against the decided key.
  * ADTOF (GPU): drum MIDI + a one-bar 16th-step pattern for drum loops.

Results are merged into each pack's metadata.json (written atomically); MIDI goes to
_analysis/midi/, embeddings to _analysis/embeddings/<pack>/{effnet,mert}.npy. A pack is skipped when its
metadata.json already lists stage 2, unless --redo. Samples a model missed because memory ran out are listed in their
record's 'stage2_missing'; the next run does only those again.

Speed: every other model is unloaded before Whisper runs (on the 8 GB card Whisper ran ~6x slower squeezed in
beside them), Whisper batches 32 clips (4 on the processor, where more only costs memory), and packs that are 80 % drums get no speech probe.

Run (on Windows with .venv\\Scripts\\python.exe): .venv-s2/bin/python -m sa.ml.stage2 [--root /mnt/j/Wav] [--only PACK ...] [--redo] [--from PACK]
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import numpy as np
import soundfile as sf
import soxr

from ..fields import F
from ..music import camelot, keys_related
from ..pack import ANALYSIS_DIR, NEW_META, log, summarize, write_json_atomic
from ..system import DEFAULT_ROOT, long_path, memory_gb, torch_device, utf8_output
from . import effnet as eff
from .mert_embed import MAX_S as MERT_MAX_S
from .mert_embed import SR as MERT_SR

STAGE2_VERSION = 1
MAX_LOAD_S = 60.0
CHUNK = 32
MELODIC_ONESHOT = {"chord", "pad", "keys", "piano", "strings", "brass", "guitar", "mallet", "pluck", "lead", "arp"}
DRUM_LOOP_CATS = {"drums", "percussion", "hihat", "kick", "snare", "clap", "cymbal", "tom"}
STAGE2_FIELDS = [("ml", "effnet_embedding"), ("ml", "mert_embedding"), ("ml", "genre"), ("ml", "mood_theme"),
                 ("ml", "instruments"), ("vocal", "lyrics"), ("pitch", "transcription"),
                 ("pitch", "key_from_transcription"), ("loop", "drum_transcription")]

# Speech probe. Thresholds from a dry run: real speech gave 16-83 words at confidence 0.89-0.99; the false hits
# (subtitle credits, "We'll be right back.") had 2-7 words.
NAME_SOURCES = ("filename", "folder", "pack")
PROBE_MIN_S = 3.0
SPEECH_MIN_WORDS = 10
SPEECH_MIN_CONF = 0.75
SPEECH_MIN_WPS = 0.4
# Speed: a pack that is mostly drums is not probed at all. Not tried again: skipping single drum samples (a sung
# vocal CLAP took for a clap was lost) and a Whisper small pre-filter (slower than turbo, whose decoder has 4 layers
# to small's 12, and it missed 10 of 39 non-English vocals in BestService_SpiritualVoices).
DRUM_PACK_SHARE = 0.8
WHISPER_BATCH = 32
WHISPER_BATCH_CPU = 4  # 32 in full precision needed over 6 GB on top of the model's 3
WHISPER_MAX_S = 30.0
# Exit codes for app/Runner.cs. Memory that ran out is only really free again in a new process, so without an NVIDIA card
# Runner starts lyrics detection separately (--lyrics later, then --lyrics now) and again when it asks for that.
INCOMPLETE = 3  # every pack is done, but some samples were missed because memory ran out
LYRICS_LEFT = 5  # --lyrics later: everything else is done
SMALLER_BATCH = 6  # --lyrics now: not even one batch fitted
START_AGAIN = 7  # --lyrics now: memory ran out after some batches
LYRICS_LEFT_FAILED = 8  # like LYRICS_LEFT, but a pack failed
# Singing vs speech. The word thresholds above also pass clear singing in vocal packs whose category CLAP got wrong
# (it called them lead, guitar or clap). CLAP's zero-shot singing-vs-speaking probability on the stored stage-1
# embedding tells them apart: on the 1,181 samples the first full redo relabeled spoken, >= 0.5 caught 135 of 138
# sung ones and 29 of 988 speech ones, mostly speech over a music bed, for which keeping the music fields is fine.
# Not used: also requiring steady pitch (pyin, >= 70 % of voiced frames on held notes) removed 18 of those 29 but
# lost 5 sung ones and costs ~1 s per hit.
SING_PROMPTS = ("a person singing", "a singer singing a song", "a woman singing a melody", "a man singing",
                "a choir singing", "a vocal melody sung with lyrics")
SPEAK_PROMPTS = ("a person speaking", "a man talking", "a woman talking", "dialogue from a movie", "a speech",
                 "a radio announcer speaking")
SUNG_MIN = 0.5


def is_drum(rec: dict) -> bool:
    return v(rec, "metadata", "role") == "drums" or v(rec, "metadata", "category") in DRUM_LOOP_CATS


def _from_names(fld: dict | None) -> bool:
    return bool(fld) and str(fld.get("source", "")).startswith(NAME_SOURCES)


def is_speech(t: dict, clip_s: float) -> bool:
    return (t["has_words"] and t["words"] >= SPEECH_MIN_WORDS and t["confidence"] >= SPEECH_MIN_CONF
            and t["words"] / max(clip_s, 1e-6) >= SPEECH_MIN_WPS)


MODELS = {
    "effnet": "essentia discogs-effnet-bsdynamic-1 (onnx) + mtg_jamendo_moodtheme/instrument heads",
    "mert": "m-a-p/MERT-v1-95M @12af15f",
    "whisper": "openai/whisper-large-v3-turbo",
    "basic_pitch": "spotify basic-pitch 0.4.0 icassp_2022 (onnx)",
    "adtof": "ADTOF Frame_RNN (pytorch port @85c192e)",
}


def v(rec: dict, sec: str, key: str):
    return (rec.get(sec) or {}).get(key, {}).get("value")


def out_of_memory(e: BaseException) -> bool:
    if e.__cause__ is not None and out_of_memory(e.__cause__):  # a ModelLoadError hides the reason
        return True
    return isinstance(e, MemoryError) or bool(re.search(
        r"unable to allocate|not enough memory|out of memory|bad.?alloc|failed to allocate|paging file", str(e), re.IGNORECASE))


def missed(model: str, recs: list[dict], e: BaseException) -> None:
    """Note in the records what a model could not do: to be done again if memory ran out, else as an error."""
    for r in recs:
        if out_of_memory(e):
            r["stage2_missing"] = sorted({*r.get("stage2_missing", []), model})
        else:
            r.setdefault("stage2_errors", []).append(f"{model}: {type(e).__name__}: {e}")


def to_retry(data: dict) -> dict[str, set[str]]:
    """Sample id -> the models that missed it in an earlier run for lack of memory."""
    todo = {r["id"]: set(r["stage2_missing"]) for r in data["samples"] if r.get("stage2_missing")}
    # The first installer (0.1.0) only counted failed Whisper batches: do every sample without lyrics again there.
    failures = ((data.get("summary") or {}).get("stage2") or {}).get("failures") or {}
    if failures.get("whisper") and not todo and not any(e.startswith("whisper") for r in data["samples"] for e in r.get("stage2_errors", [])):
        todo = {r["id"]: {"whisper"} for r in data["samples"]
                if not r.get("error") and "metadata" in r and "lyrics" not in (r.get("vocal") or {})}
    return todo


class Restart(Exception):
    """Lyrics detection needs a new process; the argument is the exit code. What it did so far is saved."""


class ModelLoadError(RuntimeError):
    """A model could not be loaded: the pack must not count as finished, or later runs would skip it."""


class Stage2:
    def __init__(self, root: Path, device: str | None = None, lyrics: str | None = None, whisper_batch: int | None = None):
        self.root = root
        self.analysis = root / ANALYSIS_DIR
        self.device = device or torch_device()
        log(f"stage 2 models run on: {self.device}")
        self._m: dict = {}
        self._load_error: ModelLoadError | None = None
        self._sing_text = None  # (prompt embeddings, logit scale), made on first use
        self._pack = ""
        self.missed = 0  # samples of all packs that a model missed for lack of memory
        self.lyrics = lyrics if self.device != "cuda" else None  # "later", "now" or None: in this process, after each pack
        self.whisper_batch = whisper_batch or (WHISPER_BATCH if self.device == "cuda" else WHISPER_BATCH_CPU)
        self.left = 0  # samples that wait for lyrics detection (--lyrics later)
        self._clap = None  # this pack's stage-1 CLAP vectors, loaded on first use

    def model(self, name: str):
        if name not in self._m:
            try:
                self._load_model(name)
            except Exception as e:  # noqa: BLE001
                # The per-model steps catch errors to keep going after a bad sample, so remember this one for run().
                self._load_error = ModelLoadError(f"{name} could not be loaded: {type(e).__name__}: {e}")
                raise self._load_error from e
        return self._m[name]

    def _load_model(self, name: str) -> None:
        t = time.time()
        if name == "effnet":
            self._m[name] = eff.EffNet(self.device)
        elif name == "mert":
            from .mert_embed import Mert
            self._m[name] = Mert(self.device)
        elif name == "whisper":
            from .whisper import Whisper
            self._m[name] = Whisper(self.device)
        elif name == "basic_pitch":
            from .transcribe import BasicPitch
            self._m[name] = BasicPitch(self.device)
        elif name == "adtof":
            from .transcribe import Adtof
            self._m[name] = Adtof(self.device)
        log(f"  loaded {name} in {time.time() - t:.0f}s")

    def _stop_if_model_failed(self) -> None:
        if self._load_error:
            e, self._load_error = self._load_error, None
            raise e

    def unload(self, keep: tuple[str, ...] = ()) -> None:
        """Free GPU memory: the 8 GB card cannot hold every model and still give Whisper room for its batches."""
        gone = [k for k in self._m if k not in keep]
        for k in gone:
            del self._m[k]
        if gone:
            self._free_memory()

    def _free_memory(self) -> None:
        import gc
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            elif self.device == "mps":
                torch.mps.empty_cache()
        except ImportError:
            pass

    # ------------------------------------------------------------------ audio
    def audio_path(self, rec: dict) -> Path:
        rel = Path(rec["path"].replace("\\", "/"))
        if rec.get("file", {}).get("decoded_from_rx2"):
            return self.analysis / "rex" / rel.with_suffix(".wav")
        return self.root / rel

    def load(self, rec: dict) -> dict:
        p = self.audio_path(rec)
        info = sf.info(str(p))
        x, sr = sf.read(str(p), dtype="float32", always_2d=True, frames=min(info.frames, int(MAX_LOAD_S * info.samplerate)))
        m = x.mean(axis=1)
        out = {"path": str(p), "sr": sr, "mono": m}
        out["a16"] = soxr.resample(m, sr, 16000).astype(np.float32)
        # MERT: the same loudest 10 s window CLAP used
        start = (rec.get("ml", {}).get("clap_embedding") or {}).get("window_start_s") or 0.0
        seg = m[int(start * sr): int((start + MERT_MAX_S) * sr)]
        if len(seg) < sr // 10:
            seg = m[: int(MERT_MAX_S * sr)]
        out["a24"] = soxr.resample(seg, sr, MERT_SR).astype(np.float32)
        return out

    # ------------------------------------------------------------------ pack
    def run(self, pack_dir: Path, redo: bool = False) -> dict | None:
        t0 = time.time()
        meta_path = pack_dir / NEW_META
        if not meta_path.exists():
            log(f"{pack_dir.name}: no metadata.json (stage 1 not done), skipping")
            return None
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        again: dict[str, set[str]] | None = None  # set when only samples missed earlier are done
        if 2 in data.get("stages_completed", []) and not redo:
            again = to_retry(data)
            if not again:
                log(f"{pack_dir.name}: stage 2 already done, skipping")
                return None
            if self.lyrics == "later" and all(models == {"whisper"} for models in again.values()):
                self.left += len(again)
                return None
        everything = [r for r in data["samples"] if not r.get("error") and "metadata" in r]
        recs = everything if again is None else [r for r in everything if r["id"] in again]
        for r in recs:
            if again is None:
                self._reset(r)
            else:
                r.pop("stage2_missing", None)
        log(f"{pack_dir.name}: stage 2 on {len(recs)} samples" + ("" if again is None else " that an earlier run missed"))
        emb_eff: dict[str, np.ndarray] = {}
        emb_mert: dict[str, np.ndarray] = {}
        counts = Counter()
        failures = Counter()
        if again is not None:
            before = data["summary"].get("stage2") or {}
            counts.update({k: n for k, n in before.items() if isinstance(n, int) and k != "speech_probe"})
            failures.update({m: n for m, n in (before.get("failures") or {}).items()
                             if not any(m in models for models in again.values())})
            emb_eff, emb_mert = (self._read_emb(pack_dir.name, m) for m in ("effnet", "mert"))
        self.timing = Counter()
        self._wq: list = []
        self._pack, self._clap = pack_dir.name, None
        drums = sum(is_drum(r) for r in everything)
        self._drum_pack = bool(everything) and drums / len(everything) >= DRUM_PACK_SHARE
        if self._drum_pack:
            log(f"  {drums}/{len(everything)} samples are drums: no speech probe for this pack")

        with ThreadPoolExecutor(4) as io_pool:
            chunks = [recs[i:i + CHUNK] for i in range(0, len(recs), CHUNK)]
            nxt = io_pool.map(lambda c: [self._safe_load(r) for r in c], chunks[:1])
            for ci, chunk in enumerate(chunks):
                audios = list(nxt)[0]
                if ci + 1 < len(chunks):
                    nxt = io_pool.map(lambda c: [self._safe_load(r) for r in c], chunks[ci + 1:ci + 2])
                pairs = [(r, a) for r, a in zip(chunk, audios) if a is not None]
                failures["load"] += len(chunk) - len(pairs)
                for name, fn in (("effnet", lambda p: self._effnet(p, emb_eff, counts, failures)),
                                 ("mert", lambda p: self._mert(p, emb_mert, failures)),
                                 ("whisper", lambda p: self._whisper(p, counts, failures)),
                                 ("basic_pitch", lambda p: self._basic_pitch(p, pack_dir, counts, failures)),
                                 ("adtof", lambda p: self._adtof(p, pack_dir, counts, failures))):
                    t = time.time()
                    fn(pairs if again is None else [(r, a) for r, a in pairs if name in again[r["id"]]])
                    self.timing[name] += time.time() - t
                    self._log_memory(name)
                    self._stop_if_model_failed()
                done = min((ci + 1) * CHUNK, len(recs))
                if done % 128 == 0 or done == len(recs):
                    log(f"  {done}/{len(recs)} samples  {done / (time.time() - t0):.1f}/s")
        self._log_memory("before unloading", always=True)
        self.unload()  # Whisper gets the whole card; the other models reload in ~5 s for the next pack
        self._log_memory("before Whisper", always=True)

        def save() -> None:
            data["review_queue"] = [{"id": r["id"], "path": r["path"], **item} for r in data["samples"] for item in r.get("review", [])]
            # Recount: the speech probe may have changed categories, types, tempos and keys.
            data["summary"] = summarize(data["samples"])
            data["summary"]["stage2"] = self._summary(everything, counts, failures)
            data["stages_completed"] = sorted(set(data.get("stages_completed", [1])) | {2})
            data.setdefault("models", {}).update(MODELS)
            data["stage2"] = {"version": STAGE2_VERSION, "finished": dt.datetime.now().isoformat(timespec="seconds")}
            write_json_atomic(meta_path, data)

        self._write_emb(pack_dir.name, "effnet", everything, emb_eff)
        self._write_emb(pack_dir.name, "mert", everything, emb_mert)
        if self._wq:
            # Whisper can take hours on a processor. Save first, with its samples noted as missing: if the window is closed
            # or Python crashes for lack of memory, the next run does only what Whisper hadn't done yet.
            for r, *_ in self._wq:
                r["stage2_missing"] = sorted({*r.get("stage2_missing", []), "whisper"})
            save()
        if self.lyrics == "later" and self._wq:
            self.left += len(self._wq)
            log(f"{pack_dir.name}: done except lyrics, {time.time() - t0:.0f}s; {len(self._wq)} samples wait for lyrics detection"
                f"  time: {', '.join(f'{k} {n:.0f}s' for k, n in self.timing.items())}")
            return data
        self._whisper_flush(counts, failures, save)
        self._log_memory("after Whisper", always=True)
        self._stop_if_model_failed()
        self.unload()
        save()
        review = data["review_queue"]
        log(f"{pack_dir.name}: stage 2 done, {len(review)} review items, {time.time() - t0:.0f}s "
            f"({', '.join(f'{k} {n}' for k, n in counts.items())}"
            f"{'; failures ' + str(dict(failures)) if sum(failures.values()) else ''})"
            f"  time: {', '.join(f'{k} {s:.0f}s' for k, s in self.timing.items())}")
        self.missed += sum(bool(r.get("stage2_missing")) for r in everything)
        return data

    @staticmethod
    def _log_memory(what: str, always: bool = False) -> None:
        if always or os.environ.get("SA_MEMORY"):
            used, free = memory_gb()
            log(f"  memory {what}: {used:.1f} GB used, {free:.1f} GB free")

    def _safe_load(self, rec: dict):
        try:
            return self.load(rec)
        except Exception as e:  # noqa: BLE001
            rec.setdefault("stage2_errors", []).append(f"load: {type(e).__name__}: {e}")
            return None

    def _clip16(self, rec: dict) -> np.ndarray:
        """The first 30 s at 16 kHz, for Whisper. Read when its batch comes: a pack's clips can be several GB together."""
        with sf.SoundFile(str(self.audio_path(rec))) as f:
            x = f.read(int(WHISPER_MAX_S * f.samplerate), dtype="float32", always_2d=True)
            return soxr.resample(x.mean(axis=1), f.samplerate, 16000).astype(np.float32)[: int(WHISPER_MAX_S * 16000)]

    # ------------------------------------------------------------------ models
    def _effnet(self, pairs, emb, counts, failures):
        if not pairs:
            return
        try:
            net = self.model("effnet")
            patches = [eff.mel_patches(a["a16"], loop=v(r, "metadata", "type") == "loop") for r, a in pairs]
            outs = net.run(patches)
        except Exception as e:  # noqa: BLE001
            failures["effnet"] += len(pairs)
            missed("effnet", [r for r, _ in pairs], e)
            log(f"  effnet failed: {type(e).__name__}: {e}")
            return
        for (r, a), (pe, pg) in zip(pairs, outs):
            vec = pe.mean(axis=0)
            emb[r["id"]] = (vec / (np.linalg.norm(vec) + 1e-9)).astype(np.float16)
            ml = r.setdefault("ml", {})
            ml["effnet_embedding"] = F("stored in _analysis/embeddings", 1.0, "essentia:discogs-effnet", dim=1280,
                                       patches=len(pe))
            is_loop = v(r, "metadata", "type") == "loop"
            dur = v(r, "technical", "duration_s") or 0
            if not (is_loop and dur >= 1.5) and dur < 4.0:
                continue
            c = net.classify(pe, pg)
            if is_loop and dur >= 1.5:
                top = [{"genre": g.split("---")[0], "style": g.split("---")[-1], "probability": round(p, 3)}
                       for g, p in c["genre"][:5]]
                conf = round(min(0.85, 0.15 + top[0]["probability"]), 3)
                fld = F(top, conf, "essentia:discogs-effnet (Discogs 400 styles)")
                named = v(r, "metadata", "genre_from_names")
                if named and any(named.lower().replace("-", " ") in t["style"].lower().replace("-", " ") for t in top[:3]):
                    fld["agreeing_sources"] = ["genre from names"]
                    fld["confidence"] = round(1 - (1 - conf) * (1 - 0.5 * (r["metadata"]["genre_from_names"]["confidence"])), 3)
                ml["genre"] = fld
                counts["genre"] += 1
            ml["mood_theme"] = F([{"tag": t, "score": round(p, 3)} for t, p in c["mood"][:5] if p >= 0.05], 0.4,
                                 "essentia:mtg_jamendo_moodtheme")
            ml["instruments"] = F([{"instrument": t, "score": round(p, 3)} for t, p in c["instrument"][:5] if p >= 0.1],
                                  0.45, "essentia:mtg_jamendo_instrument")

    def _mert(self, pairs, emb, failures):
        if not pairs:
            return
        try:
            mert = self.model("mert")
        except Exception as e:  # noqa: BLE001
            failures["mert"] += len(pairs)
            log(f"  MERT failed to load: {type(e).__name__}: {e}")
            return
        for r, a in pairs:
            try:
                emb[r["id"]] = mert.embed(a["a24"]).astype(np.float16)
                r.setdefault("ml", {})["mert_embedding"] = F("stored in _analysis/embeddings", 1.0, "mert:m-a-p/MERT-v1-95M",
                                                             dim=768, window_s=MERT_MAX_S)
            except Exception as e:  # noqa: BLE001
                failures["mert"] += 1
                missed("mert", [r], e)

    def _whisper(self, pairs, counts, failures):
        """Queue vocal clips; they are transcribed together at the end of the pack, sorted by length,
        so a batch's decoding isn't held up by one long clip."""
        for r, a in pairs:
            role = v(r, "metadata", "role")
            dur = v(r, "technical", "duration_s") or 0
            clap_top = (v(r, "ml", "clap_category_top3") or [{}])[0]
            clap_vocal = clap_top.get("category") == "vocal" and clap_top.get("probability", 0) >= 0.4
            clip_s = min(len(a["a16"]) / 16000, WHISPER_MAX_S)
            if (role == "vocal" or clap_vocal) and dur >= 0.4:
                self._wq.append((r, clip_s, role == "vocal", False))
            elif (dur >= PROBE_MIN_S and not _from_names(r["metadata"].get("category"))
                  and not self._drum_pack):
                self._wq.append((r, clip_s, False, True))  # speech probe

    def _whisper_flush(self, counts, failures, save):
        todo = sorted(self._wq, key=lambda x: x[1])
        self._wq = []
        counts["speech_probe"] += sum(1 for x in todo if x[3])
        if not todo:
            return
        t0 = time.time()
        try:
            w = self.model("whisper")
        except Exception as e:  # noqa: BLE001
            failures["whisper"] += len(todo)
            log(f"  Whisper failed to load: {type(e).__name__}: {e}")
            if out_of_memory(e):  # keep what the other models found; the next run does this part
                missed("whisper", [x[0] for x in todo], e)
                self._load_error = None
            return
        size = self.whisper_batch
        last = saved = t0
        i = 0
        while i < len(todo):
            batch = todo[i:i + size]
            longest = max(x for _, x, _, _ in batch)
            problem, no_memory = "", False
            try:
                # ~4 tokens per second of singing is plenty; longer output is a repeat loop.
                res = w.transcribe([self._clip16(r) for r, _, _, _ in batch], max_new_tokens=min(96, int(16 + 5 * longest)))
            except Exception as e:  # noqa: BLE001
                # Only the text: the exception itself would keep the batch in memory.
                problem, no_memory = f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}"[:300], out_of_memory(e)
            if no_memory:
                self._free_memory()
                if self.lyrics == "now" and (i or size > 1):
                    self._log_memory("when it ran out", always=True)
                    save()  # the samples from here on are still noted as missing
                    raise Restart(START_AGAIN if i else SMALLER_BATCH)
                if size > 1:
                    size = max(1, len(batch) // 2)
                    log(f"  not enough memory for Whisper; going on with {size} at a time")
                    continue
                failures["whisper"] += len(todo) - i
                log(f"  not enough memory for Whisper, even for one sample at a time: {len(todo) - i} samples missed ({problem})")
                break  # they are still noted as missing
            i += len(batch)
            for r, *_ in batch:
                left = [m for m in r.pop("stage2_missing", []) if m != "whisper"]
                if left:
                    r["stage2_missing"] = left
                if problem:
                    r.setdefault("stage2_errors", []).append(f"whisper: {problem}")
            if problem:
                failures["whisper"] += len(batch)
                log(f"  Whisper batch failed: {problem}")
                continue
            if time.time() - last > 60:
                last = time.time()
                log(f"  Whisper: {i}/{len(todo)} clips")
            for (r, clip_s, named_vocal, probe), t in zip(batch, res):
                sung = None
                if probe:
                    if not is_speech(t, clip_s):
                        continue  # nothing recorded: a few words from a non-vocal sample are usually invented
                    sung = self._sung_prob(r)
                    counts["sung" if sung is not None and sung >= SUNG_MIN else "speech"] += 1
                if t["has_words"]:
                    conf, note = t["confidence"], None
                elif t["vocables"]:
                    conf, note = 0.6, "wordless vocal: vocables only (la, da, oh, ...)"
                else:
                    conf, note = 0.4, "no intelligible words (wordless vocal, chop, effect, or not a vocal)"
                r.setdefault("vocal", {})["lyrics"] = F(
                    t["text"] or None, round(conf, 3), "whisper:large-v3-turbo",
                    language=t["language"], words=t["words"], has_words=t["has_words"], vocables=t["vocables"],
                    note=note, whisper_raw=t["raw"][:200] if not t["has_words"] and t["raw"] else None)
                counts["whisper"] += 1
                counts["with_words"] += int(t["has_words"])
                if probe:
                    if sung is not None and sung >= SUNG_MIN:
                        self._relabel_sung(r, t, sung)
                    else:
                        self._relabel_speech(r, t, sung)
                    continue
                if t["has_words"] and not named_vocal and t["confidence"] >= 0.75 and t["words"] >= 3:
                    r.setdefault("review", []).append({
                        "field": "category", "stage2": True,
                        "reason": f"category: decided {v(r, 'metadata', 'category')!r} but whisper hears words: {t['text'][:80]!r}"})
            if time.time() - saved > 300 and i < len(todo):
                save()
                saved = time.time()
        self.timing["whisper"] += time.time() - t0

    def _basic_pitch(self, pairs, pack_dir, counts, failures):
        todo = []
        for r, a in pairs:
            role, cat, typ = v(r, "metadata", "role"), v(r, "metadata", "category"), v(r, "metadata", "type")
            dur = v(r, "technical", "duration_s") or 0
            if dur < 0.3:
                continue
            if (typ == "loop" and role in ("melodic", "bass", "vocal")) or (typ != "loop" and cat in MELODIC_ONESHOT and dur >= 1.0):
                todo.append((r, a))
        if not todo:
            return
        try:
            bp = self.model("basic_pitch")
        except Exception as e:  # noqa: BLE001
            failures["basic_pitch"] += len(todo)
            log(f"  Basic Pitch failed to load: {type(e).__name__}: {e}")
            return
        for r, a in todo:
            rel = Path(r["path"].replace("\\", "/"))
            out = self.analysis / "midi" / rel.with_suffix(".notes.mid")
            try:
                res = bp.run(a["path"], v(r, "metadata", "bpm"), out)
            except Exception as e:  # noqa: BLE001
                failures["basic_pitch"] += 1
                missed("basic_pitch", [r], e)
                continue
            counts["basic_pitch"] += 1
            key = res.pop("key", None)
            res["midi"] = str(out.relative_to(self.root)).replace("/", "\\")
            pitch = r.setdefault("pitch", {})
            pitch["transcription"] = F(res, 0.6, "basic-pitch (audio to MIDI)",
                                       note="MIDI tempo = the loop's BPM, so it lines up with the audio in a DAW")
            if key and res.get("note_count", 0) >= 4:
                pitch["key_from_transcription"] = F(key["value"], key["confidence"], "basic-pitch notes, krumhansl-kessler",
                                                    runner_up=key["runner_up"])
                self._check_key(r, key, res.get("max_polyphony") or 0)

    @staticmethod
    def _check_key(r: dict, k: dict, poly: int) -> None:
        """Agreement confirms the key a little. Disagreement is not flagged: a key profile on a short
        bass or vocal line (a few notes) is unreliable; on the test packs it disagreed with correct
        filename keys more often than not."""
        dk = r["pitch"].get("key")
        if not dk or not dk.get("value"):
            return
        if keys_related(dk["value"], k["value"]) in ("same", "relative") and poly >= 2:
            dk["stage1_confidence"] = dk["confidence"]
            dk["agreeing_sources"] = (dk.get("agreeing_sources") or []) + ["basic-pitch notes"]
            dk["confidence"] = round(1 - (1 - dk["confidence"]) * (1 - 0.3 * k["confidence"]), 4)
            dk.setdefault("camelot", camelot(dk["value"]))

    def _sing_speak_text(self) -> tuple[np.ndarray, float]:
        """CLAP text embeddings of SING_PROMPTS + SPEAK_PROMPTS and the logit scale (CPU, once per process)."""
        if self._sing_text is None:
            import torch
            from transformers import ClapModel, ClapProcessor

            from .clap import MODEL_ID as CLAP_ID
            t0 = time.time()
            proc = ClapProcessor.from_pretrained(CLAP_ID)
            clap = ClapModel.from_pretrained(CLAP_ID).eval()
            with torch.no_grad():
                e = clap.get_text_features(**proc(text=list(SING_PROMPTS + SPEAK_PROMPTS), return_tensors="pt",
                                                  padding=True))
                e = e.pooler_output if hasattr(e, "pooler_output") else e
                txt = torch.nn.functional.normalize(e.float(), dim=-1).numpy()
            scale = float(clap.logit_scale_a.detach().exp()) if hasattr(clap, "logit_scale_a") else 30.0
            self._sing_text = (txt, scale)
            log(f"  loaded clap text prompts in {time.time() - t0:.0f}s")
        return self._sing_text

    def _sung_prob(self, r: dict) -> float | None:
        """CLAP's zero-shot probability that the sample is singing rather than speech, from its stored stage-1
        embedding (the loudest 10 s). None if the pack has no CLAP embedding for it."""
        if self._clap is None:
            d = self.analysis / "embeddings" / self._pack
            try:
                ids = json.loads((d / "clap.ids.json").read_text(encoding="utf-8"))["ids"]
                self._clap = ({sid: i for i, sid in enumerate(ids)}, np.load(d / "clap.npy"))
            except (OSError, ValueError, KeyError) as e:
                log(f"  no CLAP embeddings for the singing check: {type(e).__name__}: {e}")
                self._clap = ({}, None)
        idx, mat = self._clap
        i = idx.get(r["id"])
        if i is None or mat is None:
            return None
        txt, scale = self._sing_speak_text()
        logits = scale * (txt @ mat[i].astype(np.float32))
        p = np.exp(logits - logits.max())
        return float(p[:len(SING_PROMPTS)].sum() / p.sum())

    def _relabel_sung(self, r: dict, t: dict, sung: float) -> None:
        """The probe heard clear words and CLAP hears singing: a vocal whose category CLAP got wrong (it takes
        sung vocals for lead, guitar or clap). Only category and role change; type, tempo, key and MIDI are music
        and stay. The stage-1 sections are kept in 'stage2_relabel' for _reset."""
        r["stage2_relabel"] = {k: copy.deepcopy(r.get(k)) for k in ("metadata", "review")}
        r["review"] = [it for it in r.get("review", []) if it.get("field") != "category"]
        meta = r["metadata"]
        conf = round(min(0.9, t["confidence"]), 3)
        old = meta.get("category") or {}
        meta["category"] = F("vocal", conf, "whisper + clap: sung",
                             alternatives=[{k: old.get(k) for k in ("value", "confidence", "source")}] if old else None,
                             note=f"clear singing: {t['words']} words ({t['language']}), CLAP singing {sung:.2f}")
        meta["role"] = F("vocal", conf, "derived from category", note="drums / bass / melodic / vocal / fx")

    def _relabel_speech(self, r: dict, t: dict, sung: float | None = None) -> None:
        """The probe heard clear speech in a sample whose category was CLAP's guess: make it a spoken vocal
        one-shot. Tempo, key, root note, bars and transcribed MIDI make no sense for speech and are dropped,
        unless they came from the names. The stage-1 sections are kept in 'stage2_relabel' for _reset."""
        r["stage2_relabel"] = {k: copy.deepcopy(r.get(k)) for k in ("metadata", "loop", "pitch", "review")}
        # Stage-1 doubts about category, tempo, key or root note are moot once it is known to be speech.
        r["review"] = [it for it in r.get("review", []) if it.get("field") not in ("category", "type", "bpm", "key", "root_note", "bar_count", "swing_percent")]
        meta = r["metadata"]
        conf = round(min(0.9, t["confidence"]), 3)
        src = "whisper:speech probe"
        old = meta.get("category") or {}
        meta["category"] = F("vocal", conf, src, alternatives=[{k: old.get(k) for k in ("value", "confidence", "source")}] if old else None,
                             note=f"clear speech: {t['words']} words ({t['language']})"
                                  + (f", CLAP singing {sung:.2f}" if sung is not None else ""))
        meta["role"] = F("vocal", conf, "derived from category", note="drums / bass / melodic / vocal / fx")
        meta["variant"] = F("spoken", conf, src)
        if not _from_names(meta.get("type")):
            meta["type"] = F("one-shot", 0.7, src, note="speech, not a loop")
        if not _from_names(meta.get("bpm")):
            meta.pop("bpm", None)
        (r.get("ml") or {}).pop("genre", None)  # a music style for speech is noise (restored by _reset: stage-2 field)
        for sec, drop in (("loop", ("bar_count", "swing_percent", "groove_template", "drum_transcription")),
                          ("pitch", ("key", "root_note", "transcription", "key_from_transcription"))):
            d = r.get(sec) or {}
            for k in drop:
                if k in d and not _from_names(d[k]):
                    fld = d.pop(k)
                    val = fld.get("value")
                    midi = val.get("midi") if k in ("transcription", "drum_transcription") and isinstance(val, dict) else None
                    if isinstance(midi, str):  # MIDI file written by this run for a sample that turned out to be speech
                        (self.root / midi.replace("\\", "/")).unlink(missing_ok=True)
            if sec in r and not r[sec]:
                r.pop(sec)

    @staticmethod
    def _reset(r: dict) -> None:
        """Undo a previous stage-2 run on this record, so --redo gives the same result as a first run."""
        for k, saved in (r.pop("stage2_relabel", None) or {}).items():
            if saved is None:
                r.pop(k, None)
            else:
                r[k] = saved
        r["review"] =[it for it in r.get("review", []) if not it.get("stage2")
                       and "transcribed notes" not in it["reason"] and "whisper hears" not in it["reason"]]
        for sec, key in STAGE2_FIELDS:
            (r.get(sec) or {}).pop(key, None)
        if r.get("vocal") == {}:
            r.pop("vocal")
        r.pop("stage2_errors", None)
        r.pop("stage2_missing", None)
        dk = (r.get("pitch") or {}).get("key")
        if dk and "stage1_confidence" in dk:
            dk["confidence"] = dk.pop("stage1_confidence")
            dk["agreeing_sources"] = [s for s in dk.get("agreeing_sources") or [] if s != "basic-pitch notes"] or None

    def _adtof(self, pairs, pack_dir, counts, failures):
        todo = [(r, a) for r, a in pairs
                if v(r, "metadata", "type") == "loop"
                and (v(r, "metadata", "role") == "drums" or v(r, "metadata", "category") in DRUM_LOOP_CATS)]
        if not todo:
            return
        try:
            ad = self.model("adtof")
        except Exception as e:  # noqa: BLE001
            failures["adtof"] += len(todo)
            log(f"  ADTOF failed to load: {type(e).__name__}: {e}")
            return
        for r, a in todo:
            rel = Path(r["path"].replace("\\", "/"))
            out = self.analysis / "midi" / rel.with_suffix(".drums.mid")
            try:
                m44 = soxr.resample(a["mono"], a["sr"], 44100) if a["sr"] != 44100 else a["mono"]
                bars = v(r, "loop", "bar_count")
                res = ad.run(m44, v(r, "metadata", "bpm"), bars if isinstance(bars, (int, float)) else None, out,
                             beats_per_bar=(r.get("loop", {}).get("bar_count") or {}).get("beats_per_bar", 4))
            except Exception as e:  # noqa: BLE001
                failures["adtof"] += 1
                missed("adtof", [r], e)
                continue
            counts["adtof"] += 1
            res["midi"] = str(out.relative_to(self.root)).replace("/", "\\")
            r.setdefault("loop", {})["drum_transcription"] = F(res, 0.7, "adtof:frame_rnn (audio to drum MIDI)")

    # ------------------------------------------------------------------ output
    def _summary(self, recs, counts, failures) -> dict:
        styles = Counter()
        for r in recs:
            g = v(r, "ml", "genre")
            if g:
                styles[g[0]["style"]] += 1
        return {"genre_styles_top": dict(styles.most_common(8)), **{k: n for k, n in counts.items()},
                "failures": dict(failures)}

    def _read_emb(self, pack: str, model: str) -> dict[str, np.ndarray]:
        d = self.analysis / "embeddings" / pack
        if not (d / f"{model}.npy").exists():
            return {}
        ids = json.loads((d / f"{model}.ids.json").read_text(encoding="utf-8"))["ids"]
        return dict(zip(ids, np.load(d / f"{model}.npy")))

    def _write_emb(self, pack: str, model: str, recs: list[dict], emb: dict[str, np.ndarray]) -> None:
        ids = [r["id"] for r in recs if r["id"] in emb]
        if not ids:
            return
        d = self.analysis / "embeddings" / pack
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / f"{model}.npy", np.stack([emb[i] for i in ids]).astype(np.float16))
        write_json_atomic(d / f"{model}.ids.json", {"model": model, "dtype": "float16", "ids": ids})


def run_stage2(root: Path, folder: Path, redo: bool = False) -> dict | None:
    return Stage2(root).run(folder, redo=redo)


def main(argv: list[str] | None = None) -> int:
    utf8_output()
    ap = argparse.ArgumentParser(prog="sa.ml.stage2")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--only", nargs="*", help="pack folder names")
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--check", action="store_true", help="only load every model once (downloads missing ones)")
    ap.add_argument("--lyrics", choices=["later", "now"], help="for app/Runner.cs: leave lyrics detection to another process, "
                    "or be that process (see the exit codes at the top); no effect with an NVIDIA card")
    ap.add_argument("--whisper-batch", type=int, help="samples Whisper takes at a time")
    ap.add_argument("--from", dest="start", metavar="PACK", help="resume: skip the packs sorted before this one")
    a = ap.parse_args(argv)
    root = long_path(a.root)
    packs = [] if a.check else sorted(d for d in root.iterdir() if d.is_dir() and d.name != ANALYSIS_DIR and not d.name.startswith("."))
    if a.only:
        packs = [d for d in packs if d.name in set(a.only)]
    if a.start:
        names = [d.name for d in packs]
        if a.start not in names:
            ap.error(f"--from: no pack folder named {a.start!r}")
        packs = packs[names.index(a.start):]
    from .transcribe import ADTOF_WEIGHTS  # late: it loads torch

    if not ADTOF_WEIGHTS.exists() or not (Path(__file__).parent / "adtof" / "model.py").exists():
        print("the drum transcription model is missing: run scripts/fetch_adtof.py first", file=sys.stderr)
        return 1
    missing = [n for n in (eff.EFFNET, *eff.HEADS.values()) if not (eff.MODEL_DIR / f"{n}.onnx").exists()]
    if missing:
        print(f"Essentia models are missing ({', '.join(missing)}): run scripts/fetch_essentia_models.py first", file=sys.stderr)
        return 1
    s2 = Stage2(root, lyrics=a.lyrics, whisper_batch=a.whisper_batch)
    if a.check:
        bad = 0
        for name in MODELS:
            for left in (2, 1, 0):  # a download can fail once in a while
                try:
                    s2.model(name)
                    break
                except ModelLoadError as e:
                    log(f"  {'trying again in 15 s' if left else 'FAILED'}: {e}")
                    if left:
                        time.sleep(15)
                    bad += not left
            s2.unload()
        log(f"{len(MODELS) - bad} of {len(MODELS)} stage 2 models work")
        return 1 if bad else 0
    failed = 0
    t0 = time.time()
    for i, d in enumerate(packs, 1):
        log(f"[{i}/{len(packs)}] {d.name}")
        try:
            s2.run(d, redo=a.redo)
        except Restart as e:
            return e.args[0]
        except Exception as e:  # noqa: BLE001
            failed += 1
            log(f"  FAILED: {type(e).__name__}: {e}")
    log(f"stage 2 done in {(time.time() - t0) / 3600:.2f} h, {failed} packs failed")
    if s2.missed:
        log(f"INCOMPLETE: not enough memory to finish {s2.missed} samples. The next run does only those again.")
    if s2.left:
        return LYRICS_LEFT_FAILED if failed else LYRICS_LEFT
    return 1 if failed else INCOMPLETE if s2.missed else 0


if __name__ == "__main__":
    sys.exit(main())
