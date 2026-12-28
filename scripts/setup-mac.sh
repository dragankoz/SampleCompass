#!/bin/bash
# Set up the analyzer on a Mac with Apple Silicon (macOS 15 or later): stage 1, and with --stage2 also stage 2.
# Everything stays inside this repository: analyzer/.venv and native/fpcalc. Needs uv; it fetches Python itself.
set -euo pipefail
cd "$(dirname "$0")/.."

[ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ] || { echo "this needs a Mac with Apple Silicon" >&2; exit 1; }
command -v uv >/dev/null || { echo "uv not found: see https://docs.astral.sh/uv/" >&2; exit 1; }

if ! native/fpcalc/fpcalc -version 2>/dev/null | grep -q "1\.6\.0"; then
    name=chromaprint-fpcalc-1.6.0-macos-universal
    tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
    curl -fsSL -o "$tmp/fpcalc.tar.gz" "https://github.com/acoustid/chromaprint/releases/download/v1.6.0/$name.tar.gz"
    echo "31f654cce8308fcb22869d043770eb66afffed95e8a548fd877f0e670c16d7ec  $tmp/fpcalc.tar.gz" | shasum -a 256 -c - >/dev/null \
        || { echo "fpcalc: unexpected checksum" >&2; exit 1; }
    tar -xzf "$tmp/fpcalc.tar.gz" -C "$tmp"
    mkdir -p native/fpcalc
    cp "$tmp/$name/fpcalc" native/fpcalc/
fi

cd analyzer
[ -x .venv/bin/python ] || uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python --no-deps -r requirements-mac.txt
.venv/bin/python -c "import essentia.standard, torch; from sa.system import torch_device; print('PyTorch', torch.__version__, 'on:', torch_device())"

if [ "${1:-}" = "--stage2" ]; then
    uv pip install --python .venv/bin/python --no-deps -r requirements-stage2-mac.txt
    .venv/bin/python ../scripts/fetch_adtof.py               # drum transcription
    .venv/bin/python ../scripts/fetch_essentia_models.py     # genre, mood, instruments
    .venv/bin/python -m sa.ml.stage2 --check                 # also downloads MERT and Whisper, about 2 GB
fi
echo "Ready: SampleCompass run --root <your sample folder>${1:+ $1}"
