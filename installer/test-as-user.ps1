# Tests C:\work\setup.exe as a user without administrator rights; started by .github/workflows/windows.yml.
$ErrorActionPreference = "Stop"
$local = [Environment]::GetFolderPath("LocalApplicationData")
# The process may still have the variables of the account that started it.
$env:USERPROFILE = [Environment]::GetFolderPath("UserProfile")
$env:LOCALAPPDATA = $local
$env:APPDATA = [Environment]::GetFolderPath("ApplicationData")
$env:TEMP = $env:TMP = "$local\Temp"
$env:PATH = "C:\Windows\System32;C:\Windows;C:\Windows\System32\WindowsPowerShell\v1.0"
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$app = "$local\Programs\SampleCompass"

$me = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
"user $env:USERPROFILE, in $app"
if ($me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "this is an administrator" }

function Install {
    $p = Start-Process C:\work\setup.exe "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=C:\work\setup.log" -Wait -PassThru
    if ($p.ExitCode) { Get-Content C:\work\setup.log -Tail 40; throw "installer exit code $($p.ExitCode)" }
    Select-String "RedirectionGuard" C:\work\setup.log | ForEach-Object Line
}
function Program {
    # cmd joins the two outputs; Windows PowerShell would take a line on the error output for a failure
    cmd /c "`"`"$app\SampleCompass.exe`" $args 2>&1`""
    if ($LASTEXITCODE) { throw "SampleCompass $args`: exit code $LASTEXITCODE" }
}

Install
if (Get-Process SampleCompass -ErrorAction SilentlyContinue) { throw "the installer started the program" }
if (-not (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\SampleCompass.lnk")) { throw "not in the Start menu" }
Program setup
Program serve --selftest
"links: " + ((Get-ChildItem "$app\python" | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Name -join ", ")
Install   # an update, over the finished setup
Program setup
Start-Process "$app\unins000.exe" "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -Wait
Start-Sleep 5
if (Test-Path $app) { Get-ChildItem $app -Recurse | Select-Object -First 20 FullName; throw "files left behind" }
"passed" | Tee-Object C:\work\passed.txt
