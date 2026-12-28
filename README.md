# SampleCompass

Makes a large sample library (~137k files) searchable from Claude. It listens to every sample (tempo, key, root note,
loudness, sound category, lyrics, transcribed MIDI, audio embeddings), builds one SQLite index, and serves it to
Claude as the **sample-library** MCP server.

This repository combines [SampleIndex](https://github.com/dragankoz/SampleIndex) and
[sample-analyzer](https://github.com/dragankoz/sample-analyzer), with the full history of both. **It is work in
progress:** the aim is one program that installs on Windows and macOS without WSL or other preparation.

| Folder | What |
|---|---|
| `app/` | C#: commands, index, MCP server, RX2 decoding (was SampleIndex) |
| `analyzer/` | Python: the analysis, stage 1 and stage 2 (was sample-analyzer) |
| `native/essentia-helper/` | C++: Essentia's algorithms as a small Windows program, because Essentia has no Python package there |
| `scripts/setup-windows.ps1` | Sets up the analyzer to run directly on Windows |

## State

- `run` with the analyzer in WSL works as before and is still the default.
- `run --backend windows` runs stage 1 without WSL. New; compare it before relying on it.
- Stage 2 (genre, lyrics, MIDI) still needs WSL. Nothing has been tried on macOS.

## Build

```powershell
cd app; dotnet publish -c Release -o bin\publish    # needs the .NET 11 SDK
..\scripts\setup-windows.ps1                        # only for --backend windows; needs uv
bin\publish\SampleCompass.exe run --backend windows --pack "Some Pack"
```

`models\clap-text\clap_text.onnx` (501 MB) is not in git; see `app/AGENTS.md`. Details for developers: [AGENTS.md](AGENTS.md).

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
