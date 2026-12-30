#!/bin/bash
# Builds installer/output/SampleKompass-<version>-mac.pkg on a Mac, also on an Intel one. Needs the .NET 11 SDK, Xcode or its
# command line tools, uv and Git. The package is not signed: that needs a paid Apple Developer account.
set -euo pipefail
cd "$(dirname "$0")/.."

[ "$(uname -s)" = "Darwin" ] || { echo "this needs a Mac" >&2; exit 1; }
version=$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' app/SampleKompass.csproj)
payload=installer/payload
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
rm -rf "$payload"
mkdir -p "$payload/tools" installer/output

# The program, with .NET inside
dotnet publish app -c Release -r osx-arm64 --self-contained -p:DebugType=none -o "$payload"
find "$payload" \( -name '*.pdb' -o -name '*.dSYM' -o -name clap_text.onnx \) -prune -exec rm -rf {} +

# Files of this repository, only those in git: no downloaded code or models
git ls-files -z -- analyzer/sa analyzer/models analyzer/.python-version analyzer/scripts/export_clap_text.py \
    scripts/_download.py scripts/fetch_adtof.py scripts/fetch_essentia_models.py | while IFS= read -r -d '' f; do
    mkdir -p "$payload/$(dirname "$f")"
    cp "$f" "$payload/$f"
done
cp LICENSE "$payload/LICENSE.txt"
sed "s/{COMMIT}/$(git rev-parse HEAD)/" installer/THIRD-PARTY-mac.txt > "$payload/THIRD-PARTY.txt"

# The package lists, with the checksums PyPI gives for these versions now, so that setup accepts only the same files
for list in requirements-mac.txt requirements-stage2-mac.txt; do
    MACOSX_DEPLOYMENT_TARGET=15.0 uv pip compile -q --no-config --no-deps --generate-hashes --python-version 3.14 \
        --python-platform aarch64-apple-darwin --only-binary :all: --index-url https://pypi.org/simple \
        --no-header --no-annotate -o "$payload/analyzer/$list" "analyzer/$list"
done

# uv, which installs Python and the packages on the first start. From PyPI, so the checksum is in one place with the version.
curl -fsSL -o "$work/uv.zip" "https://files.pythonhosted.org/packages/4f/b6/53273f03693939d28b735d44d37dadd578187efefab8f91e1b3fdfb5dbfe/uv-0.14.0-py3-none-macosx_11_0_arm64.whl"
echo "facb765f1064d5831935155ff350e181a691aeb57671edac3df03e4fc19c43ee  $work/uv.zip" | shasum -a 256 -c - >/dev/null \
    || { echo "uv: unexpected checksum" >&2; exit 1; }
unzip -q -j "$work/uv.zip" '*/scripts/uv' -d "$payload/tools"
chmod 755 "$payload/tools/uv"

# The app: only a door to the program. Its files never change after the installation, so macOS keeps accepting it.
app="$work/apps/SampleKompass.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp installer/mac/SampleKompass.icns "$app/Contents/Resources/"
sed "s/{VERSION}/$version/" installer/mac/Info.plist > "$app/Contents/Info.plist"
clang -Os -Wall -Werror -arch arm64 -mmacosx-version-min=15.0 -o "$app/Contents/MacOS/SampleKompass" installer/mac/launcher.c
codesign --force --sign - "$app"

# Apple Silicon starts only programs with at least a signature without a name
for f in "$payload/SampleKompass" "$payload/tools/uv" "$app"; do codesign --verify "$f"; done

# Two parts, each for exactly one folder, so that the package says nothing about ~/Library itself. ~/Applications can be
# created by it; macOS makes that folder private, so it is private here too.
chmod 700 "$work/apps"
pkgbuild --analyze --root "$work/apps" "$work/apps.plist"
/usr/libexec/PlistBuddy -c "Set :0:BundleIsRelocatable false" -c "Set :0:BundleIsVersionChecked false" "$work/apps.plist"
pkgbuild --root "$work/apps" --component-plist "$work/apps.plist" --install-location /Applications \
    --identifier io.github.dragankoz.samplekompass.app --version "$version" "$work/app.pkg"
pkgbuild --root "$payload" --install-location "/Library/Application Support/SampleKompass" \
    --identifier io.github.dragankoz.samplekompass.program --version "$version" "$work/program.pkg"

mkdir "$work/resources"
cp LICENSE "$work/resources/LICENSE.txt"
cp installer/mac/conclusion.txt installer/mac/background-*.png "$work/resources/"
sed "s/{VERSION}/$version/g" installer/mac/distribution.xml > "$work/distribution.xml"
productbuild --distribution "$work/distribution.xml" --package-path "$work" --resources "$work/resources" \
    "installer/output/SampleKompass-$version-mac.pkg"
ls -l installer/output
