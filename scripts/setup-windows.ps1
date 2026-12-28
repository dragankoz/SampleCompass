# Set up the analyzer to run directly on Windows, without WSL: stage 1, and with -Stage2 also stage 2. Everything stays inside this repository:
# analyzer\.venv (Python 3.14 and packages, several GB because of PyTorch) and native\fpcalc. Needs uv
# (https://docs.astral.sh/uv/) and an NVIDIA driver; uv fetches Python itself if it is missing.
param([switch]$Stage2)
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repo = Split-Path $PSScriptRoot -Parent

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv not found: see https://docs.astral.sh/uv/" }
if (-not (Test-Path "$repo\native\essentia-helper\bin\essentia-helper.exe")) { throw "essentia-helper.exe is missing" }

$fpcalc = "$repo\native\fpcalc\fpcalc.exe"
if (-not (Test-Path $fpcalc) -or "$(& $fpcalc -version)" -notmatch "1\.6\.0") {
    # Chromaprint 1.6.0, the version Ubuntu 26.04 ships, so fingerprints compare
    $name = "chromaprint-fpcalc-1.6.0-windows-x86_64"
    $zip = Join-Path $env:TEMP "$name.zip"; $out = Join-Path $env:TEMP $name
    Invoke-WebRequest "https://github.com/acoustid/chromaprint/releases/download/v1.6.0/$name.zip" -OutFile $zip -UseBasicParsing
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne "30179D3D0DC4CC92F1A0995C1A2E523FB4867724C2EE6A6CEAE474F8E4D6937A") { throw "$zip has an unexpected checksum" }
    Expand-Archive $zip $out -Force
    New-Item -ItemType Directory -Force "$repo\native\fpcalc" | Out-Null
    Copy-Item "$out\$name\fpcalc.exe" $fpcalc
}

Push-Location "$repo\analyzer"
try {
    # PowerShell 5.1 treats redirected progress text as an error; the exit codes are checked instead
    $ErrorActionPreference = "Continue"
    uv sync --locked --inexact   # inexact: keep the stage 2 packages of an earlier -Stage2
    if ($LASTEXITCODE) { throw "uv sync failed" }
    & .\.venv\Scripts\python.exe -c "import torch; from sa import ess; import numpy as np; print('Essentia helper:', ess.onset_rate(np.zeros(44100, np.float32))[1], '| CUDA:', torch.cuda.is_available())"
    if ($LASTEXITCODE) { throw "the environment does not work" }
    if ($Stage2) {
        uv pip install --python .\.venv\Scripts\python.exe --no-deps -r requirements-stage2-windows.txt
        if ($LASTEXITCODE) { throw "installing the stage 2 packages failed" }
        foreach ($s in "fetch_adtof.py", "fetch_essentia_models.py") {   # drum transcription; genre, mood, instruments
            & .\.venv\Scripts\python.exe "..\scripts\$s"
            if ($LASTEXITCODE) { throw "$s failed" }
        }
        & .\.venv\Scripts\python.exe -m sa.ml.stage2 --check   # also downloads MERT and Whisper, about 2 GB
        if ($LASTEXITCODE) { throw "a stage 2 model does not work (see above)" }
    }
} finally { Pop-Location }
"Ready: SampleCompass.exe run --backend windows" + $(if ($Stage2) { " --stage2" })
