# Find, picture and close the windows of the app. For try.ps1 and try-store.ps1.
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
