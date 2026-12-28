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

## Third-party parts

Essentia (AGPLv3; its models CC BY-NC-SA 4.0), FFTW (GPL), ADTOF (weights CC BY-NC-SA 4.0) and MERT's model code are
used or included. The built helper contains Essentia and FFTW; its source and exact versions are in
`native/essentia-helper/`.
