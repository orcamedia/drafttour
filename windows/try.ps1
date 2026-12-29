# Start the installed app as a person would and see that Studio starts in its window, and stops. Used by .github/workflows/windows.yml.
$ErrorActionPreference = 'Stop'
$exe = "$env:LOCALAPPDATA\Programs\DraftTour\DraftTour.exe"
$log = "$env:LOCALAPPDATA\DraftTour\log.txt"
$projects = "DraftTour $([char]0xB7) Projects"              # what the window is called once Studio's first page is in it
function Inside { @(Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$env:LOCALAPPDATA\Programs\DraftTour\*" }) }
function Address {
    foreach ($i in 1..120) {
        Start-Sleep 1
        if ((Test-Path $log) -and ((Get-Content $log -Raw -Encoding utf8) -match 'Open (http://127\.0\.0\.1:\d+/\S*) ')) { return $Matches[1] }
    }
    throw 'Studio did not start'
}
. "$PSScriptRoot\window.ps1"
function Answer($button) { [Win]::PostMessage((Window 'Quit DraftTour?'), 0x111, [IntPtr]$button, [IntPtr]::Zero) | Out-Null }

$app = Start-Process $exe -PassThru
$url = Address
if ((Invoke-WebRequest $url -UseBasicParsing).StatusCode -ne 200) { throw 'No answer' }
$refused = $false                                           # without the key, as from another account of this PC
try { Invoke-WebRequest ($url -replace '\?.*$') -UseBasicParsing | Out-Null } catch { $refused = [int]$_.Exception.Response.StatusCode -eq 403 }
if (-not $refused) { throw 'Studio opens without its key' }
$window = Main $app $projects                               # Studio's page is in the window
Start-Sleep 3
Picture $window 'window'
$second = Start-Process $exe -PassThru
if (-not $second.WaitForExit(10000)) { throw 'A second copy keeps running' }
if ((Inside).Count -ne 1) { throw "Studio runs $((Inside).Count) times" }
Stop-Process $app -Force                                    # a crash must not leave Studio behind
Start-Sleep 4
if ((Inside).Count) { throw 'Studio goes on after the app crashed' }
Remove-Item $log
$app = Start-Process $exe -PassThru
Address | Out-Null
Close-It (Main $app $projects)                              # nothing would be lost, so it asks nothing
if (-not $app.WaitForExit(15000)) { throw 'The app does not quit' }
Start-Sleep 1
if ((Inside).Count) { throw 'Studio goes on after quitting' }
Write-Host 'In its window: starting, starting twice, a crash and quitting work.'

# Studio in the browser, as it was before and still is on a PC where WebView2 does not start. Quitting always asks there.
$env:DRAFTTOUR_BROWSER = '1'
Remove-Item $log
$app = Start-Process $exe -PassThru
Address | Out-Null
$window = Main $app 'DraftTour'
Start-Sleep 5
if ((Get-Content $log -Raw -Encoding utf8) -notmatch 'Studio opens in the browser') { throw 'The app did not turn to the browser' }
Picture $window 'browser'
Close-It $window
Picture (Window 'Quit DraftTour?') 'quit'
Answer 2                                                    # Cancel
Start-Sleep 2
if ($app.HasExited -or (Inside).Count -ne 1) { throw 'Cancel did not keep it running' }
Close-It $window
Answer 1                                                    # OK
if (-not $app.WaitForExit(15000)) { throw 'The app does not quit' }
Start-Sleep 1
if ((Inside).Count) { throw 'Studio goes on after quitting' }
Remove-Item Env:DRAFTTOUR_BROWSER
Write-Host 'In the browser: starting and quitting work.'
