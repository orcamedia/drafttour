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
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices; using System.Text;
public static class Win {
    public struct Box { public int L, T, R, B; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string kind, string title);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr w, out Box b);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr w, IntPtr dc, uint how);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr w, uint message, IntPtr a, IntPtr b);
}
'@
function Window($title) {
    foreach ($i in 1..20) {
        $w = [Win]::FindWindow([NullString]::Value, $title)
        if ($w -ne [IntPtr]::Zero) { return $w }
        Start-Sleep 1
    }
    throw "No window called $title"
}
function Main($app, $title) {                               # the app's own window, once it has this name
    foreach ($i in 1..60) {
        $app.Refresh()
        if ($app.MainWindowHandle -ne [IntPtr]::Zero -and $app.MainWindowTitle -eq $title) { return $app.MainWindowHandle }
        Start-Sleep 1
    }
    throw "The window is called '$($app.MainWindowTitle)', not '$title'"
}
function Picture($w, $name) {                               # the window itself, also when another one covers it
    $box = New-Object Win+Box
    [Win]::GetWindowRect($w, [ref]$box) | Out-Null
    $image = New-Object Drawing.Bitmap ($box.R - $box.L), ($box.B - $box.T)
    $g = [Drawing.Graphics]::FromImage($image)
    $dc = $g.GetHdc()
    [Win]::PrintWindow($w, $dc, 2) | Out-Null
    $g.ReleaseHdc($dc)
    $image.Save((Join-Path (Get-Location) "dist\$name.png"))
}
function Close-It($w) { [Win]::PostMessage($w, 0x112, [IntPtr]0xF060, [IntPtr]::Zero) | Out-Null }    # the x of the window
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
