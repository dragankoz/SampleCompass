# Set up the analyzer (stage 1) to run directly on Windows, without WSL. Everything stays inside this repository:
# analyzer\.venv (Python 3.14 and packages, several GB because of PyTorch) and native\fpcalc. Needs uv
# (https://docs.astral.sh/uv/) and an NVIDIA driver; uv fetches Python itself if it is missing.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repo = Split-Path $PSScriptRoot -Parent

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv not found: see https://docs.astral.sh/uv/" }
if (-not (Test-Path "$repo\native\essentia-helper\bin\essentia-helper.exe")) { throw "essentia-helper.exe is missing" }

$fpcalc = "$repo\native\fpcalc\fpcalc.exe"
if (-not (Test-Path $fpcalc)) {
    # Chromaprint 1.5.1, the version Ubuntu ships, so fingerprints compare
    $name = "chromaprint-fpcalc-1.5.1-windows-x86_64"
    $zip = Join-Path $env:TEMP "$name.zip"; $out = Join-Path $env:TEMP $name
    Invoke-WebRequest "https://github.com/acoustid/chromaprint/releases/download/v1.5.1/$name.zip" -OutFile $zip -UseBasicParsing
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne "36B478E16AA69F757F376645DB0D436073A42C0097B6BB2677109E7835B59BBC") { throw "$zip has an unexpected checksum" }
    Expand-Archive $zip $out -Force
    New-Item -ItemType Directory -Force "$repo\native\fpcalc" | Out-Null
    Copy-Item "$out\$name\fpcalc.exe" $fpcalc
}

Push-Location "$repo\analyzer"
try {
    uv sync --locked
    if ($LASTEXITCODE) { throw "uv sync failed" }
    & .\.venv\Scripts\python.exe -c "import torch; from sa import ess; import numpy as np; print('Essentia helper:', ess.onset_rate(np.zeros(44100, np.float32))[1], '| CUDA:', torch.cuda.is_available())"
    if ($LASTEXITCODE) { throw "the environment does not work" }
    & .\.venv\Scripts\python.exe ..\scripts\fetch_adtof.py   # drum transcription, for stage 2
    if ($LASTEXITCODE) { throw "could not download ADTOF" }
} finally { Pop-Location }
"Ready: SampleCompass.exe run --backend windows"
