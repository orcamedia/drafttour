# Make the package for the Microsoft Store: dist\DraftTour-<version>-store.msix. windows/build.ps1 calls this with the app it made.
# Needs the Windows SDK. The package is not signed: the Store signs it when it publishes it. So it cannot be installed by a double click.
param([Parameter(Mandatory)][string]$App, [Parameter(Mandatory)][string]$Version, [Parameter(Mandatory)][string]$Work)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Join-Path $PSScriptRoot '..')
$tools = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
    Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1 -ExpandProperty DirectoryName
if (-not $tools) { Write-Host 'No package for the Store: the Windows SDK is not on this computer.'; return }
$package = Join-Path $Work 'store'
$names = Join-Path $Work 'names'                             # only the pictures and the manifest, so that nothing of the app is taken for a translation
New-Item -ItemType Directory $package, $names | Out-Null
Copy-Item "$App\*" $package -Recurse
$manifest = [xml](Get-Content windows\AppxManifest.xml -Raw -Encoding utf8)
$manifest.Package.Identity.Version = "$Version.0"            # the Store wants a fourth number, and wants it to be 0
$manifest.Save("$names\AppxManifest.xml")
& "$App\python\python.exe" windows\store_pictures.py mac\icon.png mac\icon-small.png "$names\Assets"
& "$tools\makepri.exe" createconfig /cf "$Work\names.xml" /dq en-US /pv 10.0.0 /o | Out-Null
$config = [xml](Get-Content "$Work\names.xml" -Raw)
$split = $config.SelectSingleNode('/resources/packaging')    # one package has the pictures for every screen
if ($split) { $split.ParentNode.RemoveChild($split) | Out-Null }
$config.Save("$Work\names.xml")
& "$tools\makepri.exe" new /pr $names /cf "$Work\names.xml" /mn "$names\AppxManifest.xml" /of "$names\resources.pri" /o | Out-Null
Copy-Item "$names\*" $package -Recurse
$file = Join-Path (Get-Location) "dist\DraftTour-$Version-store.msix"
& "$tools\makeappx.exe" pack /d $package /p $file /o | Select-Object -Last 2
'{0}  {1:N0} MB' -f $file, ((Get-Item $file).Length / 1MB)
