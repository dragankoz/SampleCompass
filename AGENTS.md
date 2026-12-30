# SampleKompass

One repository for the sample library tools. Read the part you work on: `app/AGENTS.md` (C#: commands, index, MCP
server) and `analyzer/AGENTS.md` (Python: the analysis). They were written when these were two repositories
(SampleIndex and sample-analyzer), so paths such as `E:\Dev\SampleIndex` and `~/sample-analyzer` in them mean the
owner's existing installation, which stays in use until this one replaces it.

## What changed from the two repositories

- Up to version 0.1.6 this repository and the program were called SampleCompass. On Windows an update stays in the old
  folder, reads the old settings (`OldName` in `app/Setup.cs`) and replaces `SampleCompass.exe` by a copy of the new exe,
  because Claude's settings may start it. Never change `AppId` in `SampleKompass.iss`. On a Mac nothing is taken over.
- The program is `SampleKompass.exe`. The C# namespace is still `SampleIndex`; the MCP server is still `sample-library`.
- `run --backend wsl` (default) works as before. `run --backend windows` starts `analyzer\.venv\Scripts\python.exe -m sa.cli`
  in this repository (found by walking up from the exe, or `--analyzer PATH`). With `--stage2` it also runs
  `sa.ml.stage2` in the same environment, which needs `scripts\setup-windows.ps1 -Stage2` first: it installs
  `analyzer/requirements-stage2-windows.txt` on top of `uv.lock` and the models of the two `scripts/fetch_*.py`.
- `analyzer/sa/ess.py` is the only place that touches Essentia: the Python package on Linux and macOS, the helper
  program on Windows. `SA_ESSENTIA=helper|package` forces one, `SA_ESSENTIA_HELPER` picks another helper build.
- `analyzer/sa/system.py` holds the other platform differences: default root, `\\?\` long paths, `fpcalc`, UTF-8 output.
- ADTOF's code is not in the repository (no licence). Stage 2 needs `python scripts/fetch_adtof.py` once per clone; it
  puts the reviewed, checksummed version in `analyzer/sa/ml/adtof/` and the weights in `analyzer/models/adtof/`, both
  ignored by git. Never commit those files.
- Macs (Apple Silicon): `scripts/setup-mac.sh`, `requirements-mac.txt` + `requirements-stage2-mac.txt` (same versions as
  `uv.lock`, which only covers the CUDA build of PyTorch). Runs on the CPU unless `SA_DEVICE=mps`; no RX2.
- `scripts/smoke_test.py` checks a build from start to finish with sounds whose tempo and key are known; the workflow
  `mac.yml` runs it on GitHub's Macs. Never put real samples in the repository or in a workflow.
- The search filters from SampleIndex PR #1 (decay, brightness, tuning) are included.
- RX2 files met without the REX library get the error `RX2 not decoded` in `metadata.json`. Once they are decoded, the next
  `run` adds just those (`PackRunner.update`) and notes `stage2_missing`, so stage 2 also does only them.
- `run` also compares finished packs with the size and date of each file in `metadata.json`: new and changed files are
  analyzed, removed ones are dropped, the rest stays as it is. `--redo` or `--pack` analyzes from scratch.

## Windows installer

- `installer/build.ps1` (on Windows) publishes the program with .NET inside, collects the tracked analyzer files, uv and
  Microsoft's C++ runtime in `installer/payload/` and compiles `SampleKompass.iss` with Inno Setup. The workflow
  `windows.yml` does that and tests the result on a machine without the C++ runtime. GitHub has no NVIDIA machines for it.
- An installed copy is recognized by `tools\uv.exe` next to the exe (`Installed` in `app/Setup.cs`). There `--backend` is
  native by default, and everything `setup` downloads stays in the installation folder, which the uninstaller removes.
- `app/Setup.cs` picks PyTorch's NVIDIA build when the driver supports CUDA 13 and a test calculation works, else the
  processor build. Its `TorchVersion` must match `analyzer/uv.lock`. A changed package list makes the next `setup` install again.
- Without an NVIDIA card, `Runner.Stage2Here` runs lyrics detection (Whisper) in a process of its own after the other models,
  and in a new one when memory runs out, because Windows gets all memory back only from a process that ended. The exit codes
  are at the top of `stage2.py`. The `memory` job in `windows.yml` tests this with a memory limit.
- The installer must not start the program (`[Run]`): it would inherit Setup's RedirectionGuard, and uv can't use its Python
  folder link then (error 448). GitHub's machines and Windows Sandbox don't show this, because there everything runs as
  administrator. `installer/test-as-user.ps1`, run by `windows.yml`, tests the installer as an ordinary user.
- `app/Guide.cs` is the window the Start menu opens; `SampleKompass guide` runs the same with piped answers, for tests.
- Never bundle the REX library, the models or ADTOF's code. Ask the owner before publishing a release.

## Mac installer

- `installer/build-mac.sh` (on any Mac) makes `installer/output/SampleKompass-<version>-mac.pkg`; the workflow
  `mac-installer.yml` does that and tests it on macOS 15 and 26 without developer tools. It uses the same `Setup.cs`,
  `Guide.cs` and `ClaudeConfig.cs` as the Windows installer.
- It installs for the current user only: everything in `~/Library/Application Support/SampleKompass` (the program, and what
  `setup` downloads), plus `~/Applications/SampleKompass.app`, a small launcher (`installer/mac/launcher.c`) that opens the
  program in Terminal. The downloads are not in the app, because macOS protects apps against changes.
- A package and not a disk image, because files installed by a package are not quarantined: an unsigned program then needs
  the user's approval in System Settings once, for the package, and not for every program and library in it.
- `installer/mac/SampleKompass.icns` and `background-*.png` (the symbol in the installer window, for light and dark mode) are
  made from the logo's symbol. The `.pkg` file itself keeps macOS's standard icon.
- macOS has no uninstaller for packages: `app/MacUninstall.cs` (menu choice 6) removes both places.
- The package lists get their checksums from PyPI while building. PyTorch comes from PyPI; there is no choice of device.

## Essentia helper

`native/essentia-helper/build-windows.sh` cross-compiles `bin/essentia-helper.exe` on Ubuntu; the built exe is committed
so that setup needs no compiler. The pipe protocol is described at the top of `helper.cpp`; if it changes, bump
`PROTOCOL` in both `helper.cpp` and `ess.py`. Rebuild and commit the exe with any change to the source.

Small differences between runs are normal, with or without the helper: Essentia's beat tracker adds `rand()` noise
whose state depends on the files analyzed before, and PitchYinProbabilistic is not fully repeatable.

## Rules

- Write nothing inside pack folders except `metadata.json`; everything else goes in `<root>\_analysis\`.
- `metadata.json` (schema `sample-analyzer/1`) and the embedding files are the contract between `analyzer/` and `app/`.
- Don't commit model weights, databases or logs.
