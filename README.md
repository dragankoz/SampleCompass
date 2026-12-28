# SampleCompass

**You have a huge sample library, but you don't know what's in it, and Claude can't help you find anything.**

SampleCompass listens to every sample you own and sorts the whole library automatically: what each sound is, whether it's
a loop or a one-shot, its tempo, key, root note and loudness. Then you ask Claude in plain words, and it finds the right
samples and tells you where they are, ready to drop into your DAW project.

Things you can ask:

- "What's in my sample library?"
- "Show me 124 BPM house drum loops."
- "Find kick one-shots with a short tail."
- "Find bass one-shots in F."
- "Which melodic loops fit with A minor at around 128 BPM? Half time is fine."
- "Give me 10 samples that sound like this one, from other packs."
- "Which of my packs have the most vocal loops?"
- "Find a warm, detuned analog pad." ¹
- "Find a crunchy breakbeat with vinyl noise." ¹
- "Find vocal loops with the word *love* in the lyrics." ²
- "Show me drum loops that are four on the floor and come with MIDI." ²
- "Load the best match into Ableton on a new audio track." ³

¹ Needs the optional CLAP text model. ² Needs the second analysis stage, which needs WSL2 on Windows. Both are under
[Optional downloads](#optional-downloads). ³ Needs a separate [DAW connector](#daw-connectors). Without one,
drag the file in yourself.

Your samples stay on your computer and are never changed. Claude sees only the search results, such as file names, tempo
and key, not the audio.

## About this repository

This repository combines [SampleIndex](https://github.com/dragankoz/SampleIndex) and
[sample-analyzer](https://github.com/dragankoz/sample-analyzer), with the full history of both. **It is work in
progress:** the aim is one program that installs on Windows and macOS without WSL or other preparation.

| Folder | What |
|---|---|
| `app/` | C#: commands, index, MCP server, RX2 decoding (was SampleIndex) |
| `analyzer/` | Python: the analysis, stage 1 and stage 2 (was sample-analyzer) |
| `native/essentia-helper/` | C++: Essentia's algorithms as a small Windows program, because Essentia has no Python package there |
| `scripts/setup-windows.ps1` | Sets up the analyzer to run directly on Windows |

## Quick start

| | Windows | macOS |
|---|---|---|
| Tempo, key, root note, loudness, sound category, tags (stage 1) | works, new | not yet |
| Genre, lyrics, transcribed MIDI, instruments (stage 2) | needs WSL | not yet |
| Searching from Claude | works | not yet |

There is no installer yet, so you build it from source.

### Windows

**Requirements**

- 64-bit Windows 10 or 11
- An NVIDIA graphics card with a current driver (analysis only; searching doesn't use it)
- [Git](https://git-scm.com/downloads), the [.NET 11 SDK](https://dotnet.microsoft.com/download/dotnet/11.0) and
  [uv](https://github.com/astral-sh/uv#installation), which also installs the right Python
- Several GB of free disk space, mostly for PyTorch
- **Not needed for the steps below: WSL2.** You need it only for stage 2, which adds genre, mood, instruments, lyrics and
  transcribed MIDI. See [Optional downloads](#optional-downloads).
- The Claude desktop app or Claude Code, to search the library
- Your samples in one folder, with each pack in its own folder directly under it, for example `D:\Samples\<pack>\...`.
  WAV, AIFF, MP3 and RX2 are read.

**Steps** (in PowerShell; replace `D:\Samples` with your folder)

```powershell
git clone https://github.com/dragankoz/SampleCompass
cd SampleCompass
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1    # Python, PyTorch, helper programs

cd app
dotnet publish -c Release -o bin\publish
bin\publish\SampleCompass.exe run --backend windows --root D:\Samples
```

`run` analyzes every pack that has no results yet, then builds the index `D:\Samples\samples.db`. The first run also
downloads the CLAP sound model. It never changes your audio: it adds a `metadata.json` to each pack and an `_analysis`
folder next to the packs. Try it on a folder with one or two packs first. To add packs later, run the same command again.

**Connect Claude Code** (still in the `app` folder)

```powershell
claude mcp add --scope user sample-library -- "$PWD\bin\publish\SampleCompass.exe" serve --root D:\Samples
```

For the Claude desktop app, add this to `%APPDATA%\Claude\claude_desktop_config.json` with your own paths, then restart it:

```json
{ "mcpServers": { "sample-library": {
    "command": "C:\\path\\to\\SampleCompass\\app\\bin\\publish\\SampleCompass.exe",
    "args": ["serve", "--root", "D:\\Samples"] } } }
```

Then ask Claude for something, such as one of the examples at the top of this page.

### macOS

**SampleCompass does not run on a Mac yet, so there is nothing to install.** The Mac version is planned, and this is what
it is expected to need:

- A Mac with Apple Silicon and macOS 15 or later. PyTorch no longer supports Intel Macs.
- The same tools as on Windows: Git, the .NET 11 SDK and uv. No WSL and no Essentia helper, because Essentia has a Mac package.

Still to do: a Mac build of the program, Mac file paths, Apple's GPU instead of NVIDIA's, and RX2 decoding.

### Optional downloads

Everything above works without these.

| Download | What it adds | Without it |
|---|---|---|
| REX Shared Library (Windows), by Reason Studios. It comes with some music programs. | RX2 files | RX2 files are listed as errors; the rest is analyzed |
| CLAP text model (made on your PC, 501 MB, see below) | Finding sounds by description, such as "warm detuned analog pad" | Filters, text search and "sounds like this one" still work |
| WSL2 with Ubuntu and the stage 2 environment ([how](analyzer/AGENTS.md#rebuilding-the-environments)) | Everything in the next four rows | Stage 1 results only |
| - Discogs-EffNet and MTG-Jamendo [models](https://essentia.upf.edu/models.html) | Genre, mood and instruments; similarity by style | |
| - MERT (downloads itself) | Similarity by musical content | |
| - Whisper (downloads itself) | Lyrics, language and spoken words | |
| - ADTOF (`python scripts/fetch_adtof.py`) | Drum MIDI and drum patterns | |

Basic Pitch, for melody and chord MIDI, is part of the stage 2 environment.

**REX library:** SampleCompass looks for it in `C:\Program Files\Common Files\Propellerhead Software\Rex\`; `--rex-dll PATH`
points it elsewhere. Reason Studios' free [ReCycle](https://reasonstudios.com/recycle) also reads REX files, but whether it
installs a library that SampleCompass can load is unconfirmed.

**CLAP text model:** after a first `run`, from the repository folder. Then publish again, so the model is copied next to the program.

```powershell
cd analyzer
uv run --with onnx --with onnxruntime python scripts\export_clap_text.py ..\app\models\clap-text
```

### DAW connectors

These separate projects let Claude control a DAW, so it can put a sample it found straight into your project. **None of
them has been tested with SampleCompass.** The table goes by what each project's own page said in December 2026.

| DAW | Connector | Loads an audio file into the project? |
|---|---|---|
| Ableton Live 12 | [LiveBridge](https://github.com/valentijnh/livebridge-ableton-mcp) (Windows, macOS) | Yes: into clip slots, the arrangement, Simpler or drum pads |
| REAPER | [reaper-mcp](https://github.com/TwelveTake-Studios/reaper-mcp) (Windows, macOS, Linux) | Yes: onto a track |
| Bitwig Studio 6 | [Agent Bridge for Bitwig](https://github.com/zkyron-de/agent-bridge-for-bitwig) (Windows, macOS, Linux) | Yes: into a new Sampler |
| Cubase Pro 16 | [cubase-mcp](https://github.com/johannhartmann/cubase-mcp) (Apple Silicon Macs only) | Yes: WAV and AIFF, onto a new track. Not usable with SampleCompass until it runs on a Mac |
| FL Studio | [flstudio-mcp](https://github.com/rosasynthesiz/flstudio-mcp) (Windows, macOS) | No: FL Studio doesn't allow it, so drag the file in |

The connectors we looked at for Logic Pro and Pro Tools don't mention loading audio files. We found none for Studio One,
and none for Reason that loads samples.

## State

- Analysis in WSL works as before and is still the default: without `--backend windows`, `run` uses WSL.
- `run --backend windows` runs stage 1 without WSL. On 1,496 WAV files it gave the same tempo, key, root
  note and type as WSL, and one different category. On 190 MP3 and AIFF files, six differed, mostly long sound effects
  that can also change between two WSL runs. RX2 is not tested this way yet.
- Stage 2 still needs WSL. Nothing has been tried on macOS.

Details for developers: [AGENTS.md](AGENTS.md).

## Licence

SampleCompass is free software under the GNU Affero General Public License, version 3 ([LICENSE](LICENSE)). That is
[Essentia](https://github.com/MTG/essentia)'s licence, and the Windows helper is built from Essentia.

Other people's parts keep their own terms:

- `native/essentia-helper/bin/essentia-helper.exe` contains Essentia (AGPLv3), FFTW (GPL) and Eigen (MPL 2.0). Its source
  and exact versions are in `native/essentia-helper/`.
- `analyzer/sa/ml/mert/` comes from [MERT-v1-95M](https://huggingface.co/m-a-p/MERT-v1-95M) and is not covered by the
  licence above.
- The drum transcription code, [ADTOF-pytorch](https://github.com/xavriley/ADTOF-pytorch), has no licence, so it is not
  included. `python scripts/fetch_adtof.py` downloads it from its author; stage 2 needs it.
- The models are downloaded separately and are not part of this repository. Essentia's models and the ADTOF weights are
  CC BY-NC-SA 4.0: non-commercial use only.
