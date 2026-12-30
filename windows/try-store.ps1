# Install the package for the Microsoft Store as the Store would, and try it: the window, pictures, light and files, and taking it away again.
# Used by .github/workflows/windows.yml. Run it with Windows PowerShell, on a computer that is thrown away afterwards: it makes a certificate
# for this trial and lets the computer trust it. Only a copy of the package is signed with it.
$ErrorActionPreference = 'Stop'
if (-not $env:GITHUB_ACTIONS) { throw 'This changes which certificates the computer trusts. It is only for GitHub''s computers.' }
Set-Location (Join-Path $PSScriptRoot '..')
. "$PSScriptRoot\window.ps1"
$package = @(Get-ChildItem dist -Filter '*-store.msix')
if ($package.Count -ne 1) { throw "There are $($package.Count) packages for the Store" }
$copy = Join-Path $env:RUNNER_TEMP 'trial.msix'
Copy-Item $package[0].FullName $copy
$publisher = ([xml](Get-Content windows\AppxManifest.xml -Raw)).Package.Identity.Publisher
$made = New-SelfSignedCertificate -Type Custom -Subject $publisher -KeyUsage DigitalSignature -CertStoreLocation Cert:\CurrentUser\My -TextExtension '2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}'
Export-Certificate -Cert $made -FilePath "$env:RUNNER_TEMP\trial.cer" | Out-Null
Import-Certificate -FilePath "$env:RUNNER_TEMP\trial.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
$signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\signtool.exe" | Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
& $signtool.FullName sign /fd SHA256 /sha1 $made.Thumbprint $copy
if ($LASTEXITCODE) { throw 'The copy could not be signed' }
Add-AppxPackage -Path $copy
$app = Get-AppxPackage -Name OrcaMediaGroup.DraftTour
if (-not $app) { throw 'The package is not installed' }
"$($app.PackageFullName) in $($app.InstallLocation)"
$own = "$env:LOCALAPPDATA\Packages\$($app.PackageFamilyName)"
$log = "$own\LocalCache\Local\DraftTour\log.txt"

function Inside { @(Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$($app.InstallLocation)\*" }) }
$other = "$env:LOCALAPPDATA\DraftTour\log.txt"               # the installed app was tried before and left its log
if (Test-Path $other) { Remove-Item $other }
Start-Process "shell:AppsFolder\$($app.PackageFamilyName)!DraftTour"
$url = $null
foreach ($i in 1..120) {
    Start-Sleep 1
    if ((Test-Path $log) -and ((Get-Content $log -Raw -Encoding utf8) -match 'Open (http://127\.0\.0\.1:\d+/\S*) ')) { $url = $Matches[1]; break }
}
if (-not $url) { throw "Studio did not start, or its log is not in $log" }
if ((Invoke-WebRequest $url -UseBasicParsing).StatusCode -ne 200) { throw 'No answer' }
$running = @(Get-Process DraftTour)[0]
$window = Main $running "DraftTour $([char]0xB7) Projects"
Start-Sleep 3
Picture $window 'store-window'
Close-It $window
if (-not $running.WaitForExit(15000)) { throw 'The app does not quit' }
Start-Sleep 1
if ((Inside).Count) { throw 'Studio goes on after quitting' }
if (Test-Path $other) { throw 'It wrote outside its own folder' }
Write-Host 'The window of the Store app: starting and quitting work.'

# Everything else as in the installed app, but as the package: it may not write where it is installed.
$said = Join-Path (Get-Location) 'dist\store.txt'
$done = Join-Path $env:RUNNER_TEMP 'store-done.txt'
$python = (Get-Command python).Source
Set-Content "$env:RUNNER_TEMP\trial.cmd" -Encoding ascii @"
@echo off
cd /d "$(Get-Location)"
set PYTHONUTF8=1
"$python" -u tests\packaged.py "$($app.InstallLocation)" > "$said" 2>&1
> "$done" echo %errorlevel%
"@
Invoke-CommandInDesktopPackage -PackageFamilyName $app.PackageFamilyName -AppId DraftTour -Command "$env:WINDIR\System32\cmd.exe" -Args "/c `"$env:RUNNER_TEMP\trial.cmd`"" -PreventBreakaway
$end = ''                                                    # Windows makes the file first and writes the number a moment later
foreach ($i in 1..2700) { if (Test-Path $done) { $end = "$(Get-Content $done -Raw)".Trim() }; if ($end) { break }; Start-Sleep 1 }
if (Test-Path $said) { Get-Content $said -Encoding utf8 }
if (-not $end) { throw 'The trial of the package did not end' }
if ($end -ne '0') { throw 'The trial of the package failed' }

Remove-AppxPackage -Package $app.PackageFullName
Start-Sleep 5
if (Get-AppxPackage -Name OrcaMediaGroup.DraftTour) { throw 'Not removed' }
if (Test-Path "$own\LocalCache\Local\DraftTour") { throw 'It left files behind' }
Get-ChildItem Cert:\LocalMachine\TrustedPeople, Cert:\CurrentUser\My | Where-Object Thumbprint -eq $made.Thumbprint | Remove-Item
Write-Host 'The package installs, works and goes away again.'
