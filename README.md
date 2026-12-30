<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/logo-dark.svg">
    <img alt="SampleKompass" src="docs/logo/logo-light.svg" width="480">
  </picture>
</h1>

**You have a huge sample library, but you don't know what's in it, and Claude can't help you find anything.**

SampleKompass listens to every sample you own and sorts the whole library automatically: what each sound is, whether it's
a loop or a one-shot, its tempo, key, root note and loudness. Then you ask Claude in plain words, and it finds the right
samples and tells you where they are, ready to drop into your DAW project. (Until December 2026 it was called SampleCompass.)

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

¹ Needs the optional CLAP text model. ² Needs the second analysis stage. Both are under
[Optional downloads](#optional-downloads). ³ Needs a separate [DAW connector](#daw-connectors). Without one,
drag the file in yourself. The full list is under [Everything you can search on](#everything-you-can-search-on).

Your samples stay on your computer and are never changed. Claude sees only the search results, such as file names, tempo
and key, not the audio.

## Your library can keep changing

Run SampleKompass again whenever something changed. It does only what is new and leaves finished results alone:

- **New packs** are analyzed.
- **Added or replaced files** in a finished pack are analyzed, just those, not the whole pack.
- **Removed files** disappear from the search.
- **RX2 files** that were skipped because the REX library was missing are added once it is installed.
- **Interrupted?** Finished packs stay finished. Lyrics detection, the slowest part, goes on where it stopped.

If you ever want a clean start, you can have one pack or the whole library analyzed from scratch.

## Everything you can search on

SampleKompass works out all of this for each sample, where it applies: a kick has no lyrics and a loop has no root note.
You can combine them: "dark bass loops in F minor at 174 BPM, longer than 4 bars".

**What it is**

| Characteristic | What is stored | Ask, for example |
|---|---|---|
| Type | loop or one-shot | "Only one-shots, no loops." |
| Category | kick, snare, clap, hihat, cymbal, tom, percussion, drums, bass, lead, pad, pluck, chord, keys, piano, guitar, strings, brass, woodwind, mallet, arp, synth, melodic, vocal, riser, downlifter, impact, sweep, atmosphere, foley, fx | "Find risers and impacts for a drop." |
| Role | drums, bass, melodic, vocal or fx | "Show me everything melodic in this pack." |
| Variant | open or closed hi-hat, sub bass, vocal chop; spoken voice ² | "Find open hi-hats." / "Find spoken voice samples." ² |
| Genre | from the pack, folder and file names, otherwise from the sound ² | "Find Deep House chord loops." |
| Instruments ² | up to three, such as acoustic guitar, Rhodes, saxophone, violin | "Which loops have a saxophone in them?" ² |
| Mood | happy, sad, dark, energetic, chill, aggressive, dreamy or tense; plus themes such as epic, romantic or space ² | "Find dreamy pads." / "Find something epic for a trailer." ² |
| Sound tags | such as warm, cold, bright, punchy, distorted, lo-fi, airy, metallic, detuned, evolving | "Find punchy, distorted kicks." |
| Names | words in the pack, folder and file name | "Find samples with *vinyl* in the name." |

**Tempo, rhythm and pitch**

| Characteristic | What is stored | Ask, for example |
|---|---|---|
| Tempo | BPM; half and double time can count too | "Find bass loops between 170 and 176 BPM." |
| Length | seconds, and bars for loops | "Find 4-bar loops." / "Find one-shots under half a second." |
| Swing | how late the off-beat 16ths fall, in percent | "Which hi-hat loops have the most swing?" |
| Drum pattern ² | kick, snare and hi-hat on 16 steps, and four on the floor or not | "Find drum loops with a kick on steps 1, 7 and 11." ² |
| Hits | how many separate hits or notes | "Find busy percussion loops with lots of hits." |
| Key | such as A minor or 8A, and the keys that mix well with it | "Find pads in 8A or a compatible key." |
| Root note | note, octave and how far out of tune it is | "Find 808s I can tune to F by at most 2 semitones." |
| MIDI | MIDI files that came with the pack; MIDI made from the audio, with number of notes, range and most notes at once ² | "Which loops came with a MIDI file?" / "Find melodic loops with MIDI that never play more than one note at once." ² |

**Voice** ²

| Characteristic | What is stored | Ask, for example |
|---|---|---|
| Lyrics ² | the words that are sung or spoken | "Find vocals that say *tonight*." ² |
| Real words or not ² | words, or only sounds such as "ooh" and "la la" | "Find wordless vocals, only oohs and aahs." ² |
| Language ² | the language of the words | "Find Spanish vocals." ² |

Lyrics are written down by a speech model (Whisper), so expect an occasional wrong or missing word.

**How it sounds**

| Characteristic | What is stored | Ask, for example |
|---|---|---|
| Shape | attack, decay, tail and sustain level | "Find pads with a slow attack." / "Find kicks with a decay under 300 ms." |
| Brightness | from 0 (dark) to 1 (bright), and where the highs roll off | "Find the darkest hi-hats." |
| Frequency balance | share of sub, low, low mid, mid, presence and air | "Find kicks with a lot of sub." |
| Noisy or tonal | noisiness, and how percussive or tonal it is | "Find percussion that is more noise than tone." |
| Reverb | dry, room, hall or long tail (rough estimate) | "Find dry snares." |
| Saturation | low, medium or high (rough estimate) | "Find bass one-shots with high saturation." |
| Loudness | LUFS, peak level, RMS and crest factor (how punchy or squashed) | "Find drum loops louder than -10 LUFS." |
| Stereo | mono or stereo, width, left/right correlation and how well it survives in mono | "Find wide pads that still work in mono." |

**The file, and your library**

| Characteristic | What is stored | Ask, for example |
|---|---|---|
| Format | WAV, AIFF, MP3 or RX2, sample rate, bit depth, channels, file size | "Which packs have 24-bit, 96 kHz files?" |
| Problems | clipping, silence at the start or end, DC offset, missing highs, a click where the loop repeats, files that can't be read | "Which loops click when they repeat?" / "Which one-shots start with silence?" |
| Duplicates | the same or nearly the same sound elsewhere in the library | "Which samples do I have more than once?" |
| Certainty | how sure it is of type, category, genre, tempo, key and root note, and samples where its sources disagree | "Only loops where you're sure of the key." / "Which samples should I check myself?" |
| Packs | contents, main tempos, keys and genres of each pack | "Which packs are mostly Techno?" |

**By ear:** besides these, you can describe a sound in your own words ¹, or ask for samples like one you already have: alike in
overall sound, in style ² or in musical content ².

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

| | Windows | macOS (Apple Silicon) |
|---|---|---|
| Tempo, key, root note, loudness, sound category, tags (stage 1) | works, new | works, little tested |
| Genre, lyrics, transcribed MIDI, instruments (stage 2) | works, new | works, little tested |
| Searching from Claude | works | works, little tested |
| RX2 files | with a free extra download | not yet |

Installers for Windows and macOS that bring everything they need are being tested and not published yet (`installer/`). Until
then, you build it from source.

### Windows

**Requirements**

- 64-bit Windows 10 or 11
- An NVIDIA graphics card with a current driver (analysis only; searching doesn't use it)
- [Git](https://git-scm.com/downloads), the [.NET 11 SDK](https://dotnet.microsoft.com/download/dotnet/11.0) and
  [uv](https://github.com/astral-sh/uv#installation), which also installs the right Python
- 8 GB of memory; without an NVIDIA card, lyrics detection may not work with less.
- About 10 GB of free disk space, mostly for PyTorch and the models. WSL is not needed.
- The Claude desktop app or Claude Code, to search the library
- Your samples in one folder, with each pack in its own folder directly under it, for example `D:\Samples\<pack>\...`.
  WAV, AIFF and MP3 are read, and RX2 with [one more file](#optional-downloads).

**Steps** (in PowerShell; replace `D:\Samples` with your folder)

```powershell
git clone https://github.com/dragankoz/SampleKompass
cd SampleKompass
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1    # Python, PyTorch, helper programs

cd app
dotnet publish -c Release -o bin\publish
bin\publish\SampleKompass.exe run --backend windows --root D:\Samples
```

For genre, mood, instruments, lyrics and MIDI (stage 2), add `-Stage2` to the setup command and `--stage2` to `run`.

`run` analyzes every pack that has no results yet, then builds the index `D:\Samples\samples.db`. The first run also
downloads the CLAP sound model. It never changes your audio: it adds a `metadata.json` to each pack and an `_analysis`
folder next to the packs. Try it on a folder with one or two packs first. When packs or files
were added, changed or removed, run the same command again. Add `--pack "NAME"` to analyze one pack from scratch, or `--redo` for all.

**Connect Claude Code** (still in the `app` folder)

```powershell
claude mcp add --scope user sample-library -- "$PWD\bin\publish\SampleKompass.exe" serve --root D:\Samples
```

For the Claude desktop app, add this to `%APPDATA%\Claude\claude_desktop_config.json` with your own paths, then restart it:

```json
{ "mcpServers": { "sample-library": {
    "command": "C:\\path\\to\\SampleKompass\\app\\bin\\publish\\SampleKompass.exe",
    "args": ["serve", "--root", "D:\\Samples"] } } }
```

Then ask Claude for something, such as one of the examples at the top of this page.

### macOS

**Little tested so far:** it passed an automatic test with a few generated sounds and one speech clip on Apple Silicon
Macs with macOS 15 and macOS 26.
Nobody has used it on a real library or with Claude on a Mac yet. Try it on one or two packs first.

**Requirements**

- A Mac with Apple Silicon (M1 or later) and macOS 15 or later. Intel Macs can't run it: PyTorch no longer supports them.
- Git, the [.NET 11 SDK](https://dotnet.microsoft.com/download/dotnet/11.0) and
  [uv](https://github.com/astral-sh/uv#installation), which also installs the right Python
- About 10 GB of free disk space
- The Claude desktop app or Claude Code, to search the library
- Your samples in one folder, with each pack in its own folder directly under it. WAV, AIFF and MP3 are read.

**Steps** (in Terminal; replace `~/Samples` with your folder)

```bash
git clone https://github.com/dragankoz/SampleKompass
cd SampleKompass
scripts/setup-mac.sh --stage2      # leave out --stage2 for tempo, key and categories only

cd app
dotnet publish -c Release -o bin/publish
bin/publish/SampleKompass run --root ~/Samples --stage2
claude mcp add --scope user sample-library -- "$PWD/bin/publish/SampleKompass" serve --root ~/Samples
```

The last line connects Claude Code. For the Claude desktop app, add the same block as on Windows, with your Mac paths, to
`~/Library/Application Support/Claude/claude_desktop_config.json`.

The analysis runs on the processor, which is slower than on Windows with an NVIDIA card. `SA_DEVICE=mps` in front of the
`run` command tries Apple's GPU instead; that has never been tested.

### Optional downloads

Everything above works without these.

| Download | What it adds | Without it |
|---|---|---|
| REX library, free with [Kontakt 8 Player](https://www.native-instruments.com/products/kontakt-player) | RX2 files | RX2 files are listed as errors; the rest is analyzed |
| CLAP text model (made on your PC, 501 MB, see below) | Finding sounds by description, such as "warm detuned analog pad" | Filters, text search and "sounds like this one" still work |
| Stage 2 (`scripts\setup-windows.ps1 -Stage2`, on a Mac `scripts/setup-mac.sh --stage2`; about 2.5 GB) | Everything in the next five rows | Stage 1 results only |
| - Discogs-EffNet and MTG-Jamendo [models](https://essentia.upf.edu/models.html) | Genre, mood and instruments; similarity by style | |
| - MERT | Similarity by musical content | |
| - Whisper | Lyrics, language and spoken words | |
| - Basic Pitch | MIDI of melodies and chords | |
| - ADTOF | Drum MIDI and drum patterns | |

**REX library:** at each run, SampleKompass says whether RX2 files can be read. It doesn't include the library, but on Windows
it finds the copy that some music programs install:

- **Free: [Kontakt 8 Player](https://www.native-instruments.com/products/kontakt-player)** by Native Instruments installs it.
  Kontakt 7 does too.
- **Ableton Live comes with it** in the [Standard and Suite editions](https://www.ableton.com/live/compare-editions/), not in
  Intro.

RX2 files have been read with the copies from Live 12 Suite and Kontakt 7. Kontakt 8 Player's copy has the same version, 1.8.1,
but hasn't been tried yet. If yours is somewhere else, add `--rex-dll PATH`. Got the library after a pack was analyzed? The next `run` adds the RX2 files that were skipped.

**CLAP text model:** after a first `run`, from the repository folder. Then publish again, so the model is copied next to the program.

```powershell
cd analyzer
uv run --with onnx --with onnxruntime python scripts\export_clap_text.py ..\app\models\clap-text
```

On a Mac, after `setup-mac.sh --stage2`: `cd analyzer`, then
`.venv/bin/python scripts/export_clap_text.py ../app/models/clap-text`.

### DAW connectors

These separate projects let Claude control a DAW, so it can put a sample it found straight into your project. **None of
them has been tested with SampleKompass.** The table goes by what each project's own page said in December 2026.

| DAW | Connector | Loads an audio file into the project? |
|---|---|---|
| Ableton Live 12 | [LiveBridge](https://github.com/valentijnh/livebridge-ableton-mcp) (Windows, macOS) | Yes: into clip slots, the arrangement, Simpler or drum pads |
| REAPER | [reaper-mcp](https://github.com/TwelveTake-Studios/reaper-mcp) (Windows, macOS, Linux) | Yes: onto a track |
| Bitwig Studio 6 | [Agent Bridge for Bitwig](https://github.com/zkyron-de/agent-bridge-for-bitwig) (Windows, macOS, Linux) | Yes: into a new Sampler |
| Cubase Pro 16 | [cubase-mcp](https://github.com/johannhartmann/cubase-mcp) (Apple Silicon Macs only) | Yes: WAV and AIFF, onto a new track |
| FL Studio | [flstudio-mcp](https://github.com/rosasynthesiz/flstudio-mcp) (Windows, macOS) | No: FL Studio doesn't allow it, so drag the file in |

The connectors we looked at for Logic Pro and Pro Tools don't mention loading audio files. We found none for Studio One,
and none for Reason that loads samples.

## State

- `run --backend windows` analyzes without WSL. The older way through WSL still works and is still the default when you
  leave `--backend` out.
- Compared with WSL on one PC: of 1,496 WAV files, one got a different category and none a different tempo, key, root note
  or type. Of 190 MP3 and AIFF files, six differed, mostly long sound effects that can also change between two WSL runs.
  62 RX2 files had no differences there. In stage 2, the top genre, mood and instruments, categories and drum patterns of
  1,652 files were the same; three lyrics and two MIDI note counts differed.
- Nobody has followed the quick start on a clean PC yet, and a whole large library has not been analyzed this way.
- macOS: see [above](#macos). `.github/workflows/mac.yml` tests it with `scripts/smoke_test.py`.

Details for developers: [AGENTS.md](AGENTS.md).

## Licence

SampleKompass is free software under the GNU Affero General Public License, version 3 ([LICENSE](LICENSE)). That is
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
