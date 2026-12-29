# Make the Windows app, its installer and, where the Windows SDK is, its package for the Microsoft Store in dist\. Needs uv, git, Inno Setup 6 and a C++ compiler (g++ or clang++).
# The app gets Cycles as well, which draws the room pictures. windows/cycles.ps1 makes it the first time, in dist\cycles, and needs more: see there.
# It works in a new temporary folder and deletes nothing: only what the app needs is copied into it.
# -Check <file>: also make, as that file, an app that tests/app_window.py can try. It runs beside the installed DraftTour.exe.
# $env:VERSION = '2026.12.25' names the version. Without it, it is today's date.
param([string]$Check)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Join-Path $PSScriptRoot '..')
$version = if ($env:VERSION) { $env:VERSION } else { Get-Date -Format 'yyyy.M.d' }
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'VERSION must be three numbers, such as 2026.12.25' }
if (-not (Test-Path 'dist\cycles')) { & "$PSScriptRoot\cycles.ps1" | Out-Host }
$made = Get-Content 'dist\cycles\made-from' -ErrorAction SilentlyContinue
if ($made -ne (& "$PSScriptRoot\cycles.ps1" -Which)) { throw 'dist\cycles was made by another version of windows\cycles.ps1. Move it away, and it is made again.' }
$work = Join-Path ([IO.Path]::GetTempPath()) ('drafttour-' + [guid]::NewGuid().ToString('N'))
$app = Join-Path $work 'app'
$dist = Join-Path (Get-Location) 'dist'
New-Item -ItemType Directory -Force $app, $dist | Out-Null

function Copy-Tree($from, $to, [string[]]$folders = @(), [string[]]$files = @()) {
    $more = @()
    if ($folders) { $more += '/XD'; $more += $folders }
    if ($files) { $more += '/XF'; $more += $files }
    $PSNativeCommandUseErrorActionPreference = $false      # robocopy says 1 when it copied something
    robocopy $from $to /E /NFL /NDL /NJH /NJS /NP @more | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Could not copy $from" }
    $global:LASTEXITCODE = 0
}

Write-Host 'Python and packages'
uv python install --quiet --no-bin --install-dir "$work\pythons" cpython-3.13-windows-x86_64
$python = (Get-ChildItem "$work\pythons" -Directory -Filter 'cpython-3.13.*' | Select-Object -First 1).FullName
uv pip install --quiet --link-mode copy --python "$python\python.exe" --target "$work\packages" -r requirements.txt
$lib = "$python\Lib"
Copy-Tree $python "$app\python" @("$python\include", "$python\libs", "$python\tcl", "$python\Scripts", "$python\share", "$lib\test", "$lib\idlelib", "$lib\tkinter", "$lib\turtledemo", "$lib\ensurepip", "$lib\site-packages", '__pycache__') @('tcl*.dll', 'tk*.dll', '_tkinter.pyd')
Copy-Tree "$work\packages" "$app\python\Lib\site-packages" @("$work\packages\bin", 'tests', '__pycache__')

Write-Host 'Program'                                        # only files in git, so nobody's own projects can get in
foreach ($file in (git -c core.quotepath=off ls-files build.py LICENSE drafttour projects/_starter projects/lagoon-apartment projects/reef-house)) {
    $to = Join-Path "$app\program" $file
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item -LiteralPath $file $to
}
$compiler = (Get-Command 'g++', 'clang++' -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $compiler) { throw 'Install a C++ compiler: g++ or clang++' }
& $compiler -O3 -std=c++17 -pthread -static drafttour/render/trace.cpp -o "$app\trace.exe"
Copy-Tree (Join-Path $dist 'cycles') "$app\cycles"
& "$app\python\python.exe" -m compileall -q --invalidation-mode unchecked-hash "$app\python\Lib" "$app\program\drafttour"
Push-Location "$app\program"
# The models of the collections are not in git. The app gets them inside it, so it never has to download one.
& "$app\python\python.exe" -s -E -B -m drafttour.packs --into drafttour\library
& "$app\python\python.exe" -s -E -B build.py --help | Out-Null
Pop-Location

Write-Host 'App'
foreach ($pair in @('icon', "$work\DraftTour.ico"), @('project', "$app\DraftTourProject.ico")) {      # of the app, and of a project file
    & "$app\python\python.exe" -c "import sys; from PIL import Image; big, small = map(Image.open, sys.argv[1:3]); sizes = (16, 24, 32, 48, 64, 128, 256); big.save(sys.argv[3], sizes=[(s, s) for s in sizes], append_images=[small.resize((s, s), Image.LANCZOS) for s in sizes if s <= 32])" "mac/$($pair[0]).png" "mac/$($pair[0])-small.png" $pair[1]
}
# WebView2 shows Studio's pages in the window. Windows has the browser part of it; this is Microsoft's small library that talks to it.
$webview = '1.0.4402.50'
Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$webview/microsoft.web.webview2.$webview.nupkg" -OutFile "$work\webview2.zip"
if ((Get-FileHash "$work\webview2.zip" -Algorithm SHA256).Hash -ne 'ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b') { throw 'The WebView2 library is not the file this script was written for.' }
Expand-Archive "$work\webview2.zip" "$work\webview2"
Copy-Item "$work\webview2\lib\net462\Microsoft.Web.WebView2.Core.dll", "$work\webview2\lib\net462\Microsoft.Web.WebView2.WinForms.dll", "$work\webview2\runtimes\win-x64\native\WebView2Loader.dll" $app
Copy-Item "$work\webview2\LICENSE.txt" "$app\WebView2 licence.txt"
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$how = '/nologo', '/codepage:65001', '/target:winexe', '/optimize', '/platform:x64', "/win32icon:$work\DraftTour.ico", "/resource:mac\icon.png,icon.png", "/r:$app\Microsoft.Web.WebView2.Core.dll", "/r:$app\Microsoft.Web.WebView2.WinForms.dll"
& $csc @how "/out:$app\DraftTour.exe" windows\DraftTour.cs
if ($Check) { & $csc @how /define:CHECK /r:System.Web.Extensions.dll "/out:$Check" windows\DraftTour.cs }

Write-Host 'Installer'
$inno = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $inno) { $inno = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $inno /Q "/DVersion=$version" "/DSource=$app" "/DWork=$work" "/DOutput=$dist" windows\DraftTour.iss
Get-ChildItem $dist -Filter '*.exe' | ForEach-Object { '{0}  {1:N0} MB' -f $_.FullName, ($_.Length / 1MB) }
Write-Host 'Package for the Microsoft Store'
& "$PSScriptRoot\store.ps1" -App $app -Version $version -Work $work
Write-Host "The working files are in $work. You can delete that folder."
