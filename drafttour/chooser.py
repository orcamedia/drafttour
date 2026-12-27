"""The system's own window to choose a folder. A web page is never told where a folder is, so Studio asks for it."""
import os
import shutil
import subprocess
import sys
import threading

ASKING = threading.Lock()
WAIT = 600                                                 # seconds: a window that was forgotten does not hold Studio for ever
WINDOWS = '''[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$top = New-Object System.Windows.Forms.Form -Property @{TopMost = $true; ShowInTaskbar = $false}
$ask = New-Object System.Windows.Forms.FolderBrowserDialog -Property @{Description = $env:DRAFTTOUR_ASK; ShowNewFolderButton = $false}
if ($ask.ShowDialog($top) -eq 'OK') { [Console]::Out.Write($ask.SelectedPath) }'''


class NoWindow(Exception):
    pass


def command(title):
    if sys.platform == 'darwin':
        return ['/usr/bin/osascript', '-e', 'on run asked', '-e', 'activate', '-e', 'POSIX path of (choose folder with prompt (item 1 of asked))', '-e', 'end run', title]
    if sys.platform == 'win32':
        return ['powershell.exe', '-NoProfile', '-STA', '-Command', WINDOWS]
    if shutil.which('zenity'):
        return ['zenity', '--file-selection', '--directory', '--title', title]
    if shutil.which('kdialog'):
        return ['kdialog', '--title', title, '--getexistingdirectory', os.path.expanduser('~')]
    raise NoWindow('This computer has no window to choose a folder. Type its address instead.')


def folder(title):
    """The folder that was chosen, or '' when the window was closed."""
    if not ASKING.acquire(blocking=False):
        raise NoWindow('A window to choose a folder is open already. It may be behind this one.')
    try:
        done = subprocess.run(command(title), stdin=subprocess.DEVNULL, capture_output=True, timeout=WAIT, env={**os.environ, 'DRAFTTOUR_ASK': title},
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        return ''
    except OSError:
        raise NoWindow('The window to choose a folder could not be opened. Type its address instead.')
    finally:
        ASKING.release()
    chosen = done.stdout.decode('utf-8', 'replace').strip('\r\n')
    if not chosen and done.returncode and b'-128' not in done.stderr and sys.platform != 'linux':      # -128: closed with Cancel
        raise NoWindow('The window to choose a folder could not be opened. Type its address instead.')
    return chosen
