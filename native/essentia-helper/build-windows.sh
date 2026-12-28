#!/bin/bash
# Cross-compile bin/essentia-helper.exe on Ubuntu or Debian (also in WSL).
# Needs: apt install mingw-w64 cmake libeigen3-dev python3 git, and dpkg-dev with deb-src enabled for FFTW's source.
set -euo pipefail
cd "$(dirname "$0")"
ESSENTIA_COMMIT=df27f949d7827a43b4afc216fd5c788454b0f8a4
H=x86_64-w64-mingw32; W=$PWD/build; mkdir -p "$W" bin
export PYTHONDONTWRITEBYTECODE=1

if [ ! -d "$W/essentia" ]; then
  git init -q "$W/essentia"
  git -C "$W/essentia" fetch -q --depth 1 https://github.com/MTG/essentia $ESSENTIA_COMMIT
  git -C "$W/essentia" checkout -q FETCH_HEAD
fi
if [ ! -f "$W/fftw/lib/libfftw3f.a" ]; then
  # FFTW 3.3.10, single precision, as Ubuntu 24.04 ships its source
  (cd "$W" && apt-get source -q --download-only fftw3=3.3.10-1ubuntu3 && mkdir -p fftw-src/b \
    && tar xf fftw3_3.3.10.orig.tar.gz -C fftw-src --strip-components=1 && cd fftw-src/b \
    && ../configure -q --host=$H --prefix="$W/fftw" --enable-float --enable-sse2 --disable-fortran --disable-doc \
         --with-our-malloc --disable-shared --enable-static CC=$H-gcc-posix >/dev/null \
    && make -s -j"$(nproc)" >/dev/null && make -s install >/dev/null)
fi
python3 gen_sources.py "$W/essentia" "$W/win/gen"
cmake -S . -B "$W/win" -DCMAKE_SYSTEM_NAME=Windows -DCMAKE_C_COMPILER=$H-gcc-posix -DCMAKE_CXX_COMPILER=$H-g++-posix \
  -DESSENTIA="$W/essentia" -DFFTW="$W/fftw" -DEIGEN=/usr/include/eigen3 >/dev/null
cmake --build "$W/win" -j"$(nproc)"
$H-strip -o bin/essentia-helper.exe "$W/win/essentia-helper.exe"
ls -l bin/essentia-helper.exe
