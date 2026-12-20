# Start the installed app as a person would and see that Studio starts, answers and stops. Used by .github/workflows/windows.yml.
$ErrorActionPreference = 'Stop'
$exe = "$env:LOCALAPPDATA\Programs\Plan2tour\Plan2tour.exe"
$log = "$env:LOCALAPPDATA\Plan2tour\log.txt"
function Inside { @(Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$env:LOCALAPPDATA\Programs\Plan2tour\*" }) }
function Address {
    foreach ($i in 1..120) {
        Start-Sleep 1
        if ((Test-Path $log) -and ((Get-Content $log -Raw -Encoding utf8) -match 'Open (http://127\.0\.0\.1:\d+/) ')) { return $Matches[1] }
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
function Picture($title, $name) {                           # the window itself, also when the browser covers it
    $w = Window $title
    $box = New-Object Win+Box
    [Win]::GetWindowRect($w, [ref]$box) | Out-Null
    $image = New-Object Drawing.Bitmap ($box.R - $box.L), ($box.B - $box.T)
    $g = [Drawing.Graphics]::FromImage($image)
    $dc = $g.GetHdc()
    [Win]::PrintWindow($w, $dc, 2) | Out-Null
    $g.ReleaseHdc($dc)
    $image.Save((Join-Path (Get-Location) "dist\$name.png"))
}
function Close-It { [Win]::PostMessage((Window 'Plan2tour'), 0x112, [IntPtr]0xF060, [IntPtr]::Zero) | Out-Null }    # the x of the window
function Answer($button) { [Win]::PostMessage((Window 'Quit Plan2tour?'), 0x111, [IntPtr]$button, [IntPtr]::Zero) | Out-Null }

$app = Start-Process $exe -PassThru
$url = Address
Start-Sleep 5
if ((Invoke-WebRequest $url -UseBasicParsing).StatusCode -ne 200) { throw 'No answer' }
Picture 'Plan2tour' 'window'
$second = Start-Process $exe -PassThru
if (-not $second.WaitForExit(10000)) { throw 'A second copy keeps running' }
if ((Inside).Count -ne 1) { throw "Studio runs $((Inside).Count) times" }
Stop-Process $app -Force                                    # a crash must not leave Studio behind
Start-Sleep 4
if ((Inside).Count) { throw 'Studio goes on after the app crashed' }
Remove-Item $log
$app = Start-Process $exe -PassThru
Address | Out-Null
Start-Sleep 3
Close-It
Picture 'Quit Plan2tour?' 'quit'
Answer 2                                                    # Cancel
Start-Sleep 2
if ($app.HasExited -or (Inside).Count -ne 1) { throw 'Cancel did not keep it running' }
Close-It
Answer 1                                                    # OK
if (-not $app.WaitForExit(15000)) { throw 'The app does not quit' }
Start-Sleep 1
if ((Inside).Count) { throw 'Studio goes on after quitting' }
Write-Host 'Starting, starting twice, a crash and quitting work.'
