# Builds installer\output\SampleCompass-Setup-<version>.exe on Windows. Needs the .NET 11 SDK, Visual Studio or its Build
# Tools with C++ (for Microsoft's redistributable runtime files), Inno Setup 6.3 or later and Git.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repo = Split-Path $PSScriptRoot -Parent
$payload = "$PSScriptRoot\payload"
Set-Location $repo
if (Test-Path $payload) { Remove-Item $payload -Recurse -Force }

# The program, with .NET inside
dotnet publish app -c Release -r win-x64 --self-contained -p:DebugType=none -o $payload
if ($LASTEXITCODE) { throw "dotnet publish failed" }
Get-ChildItem $payload -Recurse -Include *.lib, *.pdb, clap_text.onnx | Remove-Item

# Files of this repository, only those in git: no downloaded code or models
$files = git ls-files -- analyzer/sa analyzer/models analyzer/.python-version analyzer/requirements-stage2-windows.txt `
    analyzer/scripts/export_clap_text.py scripts/_download.py scripts/fetch_adtof.py scripts/fetch_essentia_models.py `
    native/essentia-helper/bin native/essentia-helper/COPYING.txt
foreach ($f in $files) {
    New-Item -ItemType Directory -Force (Split-Path "$payload\$f") | Out-Null
    Copy-Item $f "$payload\$f"
}
Copy-Item LICENSE "$payload\LICENSE.txt"
(Get-Content installer\THIRD-PARTY.txt -Raw).Replace("{COMMIT}", (git rev-parse HEAD)) | Set-Content "$payload\THIRD-PARTY.txt"

# uv, which installs Python and the packages on the first start. From PyPI, so the checksum is in one place with the version.
$uvUrl = "https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl"
$zip = Join-Path ([IO.Path]::GetTempPath()) "uv-0.14.0.zip"
for ($try = 1; ; $try++) {
    try { Invoke-WebRequest $uvUrl -OutFile $zip -UseBasicParsing; break }
    catch { if ($try -eq 4) { throw }; Start-Sleep (10 * $try) }  # a dropped connection now and then
}
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne "bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3") { throw "uv: unexpected checksum" }
$tmp = Join-Path ([IO.Path]::GetTempPath()) "uv-0.14.0"
Expand-Archive $zip $tmp -Force
New-Item -ItemType Directory -Force "$payload\tools" | Out-Null
Copy-Item (Get-ChildItem $tmp -Recurse -Filter uv.exe).FullName "$payload\tools\uv.exe"

# Stage 1's packages exactly as in uv.lock, with checksums. PyTorch is left out: Setup.cs picks the NVIDIA or processor build.
& "$payload\tools\uv.exe" export --project analyzer --frozen --no-dev --no-emit-project --no-emit-package torch -q -o "$payload\analyzer\requirements-windows.txt"
if ($LASTEXITCODE) { throw "uv export failed" }

# Microsoft's C++ runtime next to the program (allowed by the Visual Studio licence); ONNX Runtime and PyTorch need it
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath
$crt = Get-ChildItem "$vs\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT" -Directory | Sort-Object { [version]$_.Parent.Parent.Name } | Select-Object -Last 1
if (-not $crt) { throw "Visual C++ redistributable files not found in $vs" }
Copy-Item "$($crt.FullName)\*.dll" $payload

# MaxTail: the longest path inside a finished installation; 160 in the first test (.github/workflows/windows.yml prints it)
$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $iscc /Qp /DMaxTail=170 "$PSScriptRoot\SampleCompass.iss"
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Get-ChildItem "$PSScriptRoot\output"
