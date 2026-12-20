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
function Picture($name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $size = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $image = New-Object Drawing.Bitmap $size.Width, $size.Height
    [Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
    $image.Save((Join-Path (Get-Location) "dist\$name.png"))
}
$app = Start-Process $exe -PassThru
$url = Address
Start-Sleep 5
if ((Invoke-WebRequest $url -UseBasicParsing).StatusCode -ne 200) { throw 'No answer' }
Picture 'window'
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
$app.Refresh()
$app.CloseMainWindow() | Out-Null
Start-Sleep 2
Picture 'quit'
(New-Object -ComObject WScript.Shell).SendKeys('{ENTER}')   # Quit? OK
if (-not $app.WaitForExit(15000)) { throw 'The app does not quit' }
Start-Sleep 1
if ((Inside).Count) { throw 'Studio goes on after quitting' }
Write-Host 'Starting, starting twice, a crash and quitting work.'
