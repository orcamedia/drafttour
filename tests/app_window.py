"""Try the window of the Mac or Windows app as a person would: Studio inside it, files in and out, and the questions before work is lost.

    mac/build.sh arm64 check                       # prints where the app is
    python tests/app_window.py /path/to/DraftTour.app

    windows/build.ps1 -Check "$env:LOCALAPPDATA\\Programs\\DraftTour\\DraftTour-check.exe"       # beside the installed app
    python tests/app_window.py "$env:LOCALAPPDATA\\Programs\\DraftTour\\DraftTour-check.exe"

The app has to be built for this. Only then can this script press its buttons and answer its questions.
Its window shows on the screen meanwhile, without taking the keyboard. A second argument names a folder for pictures of it.
It is not part of the normal tests.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import plans

ROOT = Path(__file__).resolve().parents[1]
MAC = sys.platform == 'darwin'
KEY = 'command' if MAC else 'control'                      # the key that goes with Z to undo
EL = 'const el=id=>document.getElementById(id);'
HELP = 'https://github.com/orcamedia/drafttour#readme'
# A computer without a graphics card, such as GitHub's Intel Macs, gives the window a 3D context that is lost at once.
DRAWS = ('const g=document.createElement("canvas").getContext("webgl2");'
         'return !!g&&!g.isContextLost()&&!!g.getShaderPrecisionFormat(g.VERTEX_SHADER,g.HIGH_FLOAT)')
ON_PLAN = 'return location.pathname==="/p/villa/"&&typeof unsavedWork==="function"&&document.readyState==="complete"'
# Press a view button of the tour and say how much of the tour's own picture is lit while the view moves there, from 0 to 1, and
# whether the button is pressed. The picture is read right after the tour has drawn it, which is why each turn is asked for late:
# a moment later the browser may have cleared it. It ends as soon as enough is lit: a machine without a graphics card can need many
# seconds for its first picture.
LIT = ('const c=el("c"),s=document.createElement("canvas"),g=s.getContext("2d",{willReadFrequently:true});s.width=96;s.height=64;'
       'const turn=()=>new Promise(r=>{setTimeout(r,250);setTimeout(()=>requestAnimationFrame(r))});'
       'el("NAME").click();let most=0;for(const end=performance.now()+20000;performance.now()<end&&most<.2;){await turn();'
       'g.clearRect(0,0,96,64);g.drawImage(c,0,0,96,64);const d=g.getImageData(0,0,96,64).data;let n=0;'
       'for(let k=0;k<d.length;k+=4)if(d[k]+d[k+1]+d[k+2]>450)n++;most=Math.max(most,n/6144)}'
       'return [most,el("NAME").getAttribute("aria-pressed")]')


class Window:
    def __init__(self, app, folder):
        self.folder, self.box, self.saved = Path(folder), Path(folder) / 'check', Path(folder) / 'saved'
        self.box.mkdir(exist_ok=True)
        self.saved.mkdir(exist_ok=True)
        for old in ('in', 'out'):
            (self.box / old).unlink(missing_ok=True)
        self.answers()
        env = dict(os.environ, DRAFTTOUR_CHECK=str(self.box), DRAFTTOUR_HOME=str(self.folder / 'home'))
        program = Path(app) / 'Contents/MacOS/DraftTour' if MAC else Path(app)
        self.program, self.env = program, env
        self.process = subprocess.Popen([program], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def send(self, word, rest='', seconds=60):
        out = self.box / 'out'
        out.unlink(missing_ok=True)
        self.post(word, rest)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if out.exists():
                value = json.loads(out.read_text(encoding='utf-8'))
                out.unlink()
                return value
            if self.process.poll() is not None:
                raise SystemExit(f'The app stopped by itself during "{word}".')
            time.sleep(0.05)
        raise SystemExit(f'The app gave no answer to "{word}".')

    def post(self, word, rest=''):
        """Send without waiting for the answer: the app may quit over it."""
        (self.box / 'in.part').write_text(word + '\n' + rest, encoding='utf-8', newline='\n')     # Windows would end the word with two characters
        os.replace(self.box / 'in.part', self.box / 'in')

    def js(self, body, word='js'):
        value = self.send(word, EL + body)
        if isinstance(value, dict) and 'error' in value:
            raise SystemExit(f'The page could not run: {body}\n{value["error"]}')
        return value

    def state(self):
        state = self.send('state')
        if 'error' in state:
            raise SystemExit(f'The app could not say how it is: {state["error"]}')
        return state

    def answers(self, **answers):
        (self.box / 'answers.json').write_text(json.dumps(answers), encoding='utf-8')

    def until(self, what, check, seconds=60):
        end = time.monotonic() + seconds
        while True:
            try:
                value = check()
            except SystemExit:
                if self.process.poll() is not None:
                    raise
                value = None                               # the page is between two addresses
            if value:
                return value
            if time.monotonic() > end:
                raise SystemExit(f'Waited {seconds} s in vain for: {what}. The app says: {self.state()}')
            time.sleep(0.2)

    def click(self, name, word='js', seconds=60, via=None):
        """Press a button once a person could: it is on the page, visible and not greyed out. A button of the panel or of the Export menu can be out of sight, in a
        menu of the bar at the top: via names that menu, and it is opened first then."""
        if via and not self.js(f'const b=el("{name}");return !!b&&b.offsetParent!==null', word): self.click(via, word, seconds)
        self.until(f'the button {name}', lambda: self.js(f'const b=el("{name}");return !!b&&b.offsetParent!==null&&!b.disabled', word), seconds)
        self.js(f'setTimeout(()=>el("{name}").click(),30)', word)

    def asked(self, kind):
        return [text for k, text in self.state()['asked'] if k == kind]

    def shot(self, name, word='shot'):
        path = self.folder / name
        if self.send(word, str(path)) is not True:
            raise SystemExit(f'No picture of the window: {name}')
        return path

    def gone(self, seconds=15):
        """Wait until the app has quit by itself."""
        try:
            self.process.wait(seconds)
        except subprocess.TimeoutExpired:
            raise SystemExit(f'The app did not quit. It was asked: {self.asked("quit")}') from None


def runs(pid):
    if MAC:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    listed = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    return f' {pid} ' in listed


def stop(pid):
    """End Studio as a crash would."""
    os.kill(pid, signal.SIGKILL if MAC else signal.SIGTERM)


def main(app, pictures=None):
    pictures = Path(pictures) if pictures else None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        started = time.monotonic()
        for part in (run, again):
            w = Window(app, folder)
            try:
                part(w, pictures)
            except BaseException:
                told(w, pictures)
                raise
            finally:
                if w.process.poll() is None:
                    w.process.terminate()
                    w.process.wait(15)
        print(f'The window works. {time.monotonic() - started:.0f} s.')


def told(w, pictures):
    """After a failure: what the window looked like and what Studio said."""
    try:
        if pictures and w.process.poll() is None:
            pictures.mkdir(parents=True, exist_ok=True)
            (pictures / 'failed.png').write_bytes(w.shot('failed.png').read_bytes())
    except (SystemExit, OSError):
        pass
    log = Path.home() / 'Library/Logs/DraftTour.log' if MAC else w.box / 'data/log.txt'
    if log.exists():
        print('Studio said last:\n' + '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-25:]), flush=True)


def said(text):
    print('ok  ' + text, flush=True)


def run(w, pictures):
    def keep(name, word='shot'):
        """Keep a picture of a window: the fullest of three taken one after another. Where WebGPU draws a 3D view, WebKit holds the
        last three pictures of it, and a picture of the window shows the next of them in turn, also one that was never drawn into.
        The screen shows the newest. A view that is empty makes a far smaller file."""
        best = max((w.shot(name, word).read_bytes() for _ in range(3)), key=len)
        if pictures:
            pictures.mkdir(parents=True, exist_ok=True)
            (pictures / name).write_bytes(best)

    def upload(picture):
        """Choose a picture as a texture, which also changes the plan."""
        w.answers(open=[str(ROOT / picture)])
        before = len(w.asked('open'))
        w.click('browseMaterials', via='menuStyle')
        w.click('uploadTexture')
        w.until('the uploaded texture on the plan', lambda: w.js('return unsavedWork()'))
        assert len(w.asked('open')) > before, 'the page did not ask for a file'
        w.click('closeMaterials')

    started = time.monotonic()
    first = w.state()
    assert first['waiting'] and first['status'] == 'Starting…', first
    keep('1-starting.png')
    w.until('the list of projects', lambda: not w.state()['waiting'], 90)
    state = w.state()
    assert state['title'] == 'DraftTour · Projects' and state['url'].startswith('http://127.0.0.1:'), state
    agent = w.js('return navigator.userAgent')
    assert 'DraftTour' in agent and ('Chrome' not in agent if MAC else 'Edg/' in agent), agent
    assert w.js('return !!document.createElement("canvas").getContext("webgl2")'), 'no 3D in this window'
    draws = w.js(DRAWS)
    assert draws or os.environ.get('WINDOW_WITHOUT_3D') == '1', ('This window cannot draw 3D. On a computer without a graphics card, '
                                                                 'set WINDOW_WITHOUT_3D=1 to try everything else.')
    keep('2-projects.png')
    said(f'Studio shows its projects in the window after {time.monotonic() - started:.1f} s')

    shutil.copytree(plans.of('reef-house').parent, Path(state['projects']) / '_house')     # a small house that stays as it is. Its name makes it an example
    w.js('setTimeout(()=>{location.href="/p/_house/"},50)')    # a page that leaves at once may not answer
    w.click('save')
    w.until('the question for a name', lambda: w.js('return el("saveDialog").open'))
    w.js('el("saveName").value="Villa"')
    w.click('saveGo')
    w.until('the copy called Villa', lambda: w.js(ON_PLAN))
    assert w.js('return unsavedWork()') is False
    w.js('autosave=false')                               # the questions about changes that are not saved are tried below
    assert w.state()['title'] == 'DraftTour · Drafting studio'
    time.sleep(1.5)
    keep('3-editor.png')
    said('a copy of the example opens in the editor')

    steps = w.js('return past.length')
    upload('docs/plan.png')
    said('choosing a file works, and the plan knows that it changed')

    # leaving the plan asks first
    w.answers(leave=False)
    if MAC:
        assert w.send('menu', 'Projects') == 'done'
    else:
        w.click('home')
    w.until('the question before leaving', lambda: w.asked('leave'), 10)
    time.sleep(1)
    assert w.asked('leave') == ['Leave this plan? Its changes are not saved.'], w.state()
    assert w.js('return location.pathname') == '/p/villa/'
    said('going to Projects with unsaved changes asks, and staying keeps the plan')

    # the keyboard reaches the plan's own undo, and on a Mac the Edit menu does too
    assert w.js('return past.length') == steps + 1
    w.send('key', f'z {KEY} 6')
    w.until('undo by the keyboard', lambda: w.js('return past.length') == steps and w.js('return !unsavedWork()'), 5)
    w.send('key', f'z {KEY} shift 6')
    w.until('redo by the keyboard', lambda: w.js('return past.length') == steps + 1, 5)
    said(('⌘Z and ⇧⌘Z' if MAC else 'Ctrl+Z and Ctrl+Shift+Z') + ' undo and redo a step of the plan')
    if MAC:
        assert w.send('menu', 'Undo') == 'done'
        w.until('undo from the menu', lambda: w.js('return past.length') == steps, 5)
        assert w.send('menu', 'Redo') == 'done'
        w.until('redo from the menu', lambda: w.js('return past.length') == steps + 1 and w.js('return unsavedWork()'), 5)
        said('Undo and Redo of the Edit menu work on the plan')

    # closing the window asks too
    w.answers(quit=False, leave=False)
    w.send('close')
    w.until('the question before closing', lambda: w.asked('quit'), 10)
    assert w.asked('quit')[-1] == 'Quit DraftTour? Your plan has changes that are not saved.', w.asked('quit')
    time.sleep(0.5)
    assert w.state()['running'] and w.process.poll() is None
    said('closing the window with unsaved changes asks, and Cancel keeps everything')

    # downloads: a file the page makes, and files Studio built
    w.answers(save=str(w.saved))
    w.click('export', via='exportMenu')
    w.until('draft.yaml on disk', lambda: (w.saved / 'draft.yaml').exists() and (w.saved / 'draft.yaml').stat().st_size > 500, 15)
    w.click('save')
    w.until('the saved plan', lambda: w.js('return !unsavedWork()&&el("save").textContent==="Saved"'), 30)
    w.click('buildFiles', via='exportMenu')
    w.until('the built files', lambda: w.js('return !!document.querySelector(".built a[download]")'), 240)
    name = w.js('const a=document.querySelector(".built a[download]");a.click();return a.download')
    w.until(f'{name} on disk', lambda: (w.saved / name).exists() and (w.saved / name).stat().st_size > 1000, 30)
    said(f'downloads arrive: draft.yaml and {name}')

    # a built file and the tour open in a window of the app
    opened = w.js('const a=document.querySelector(".built a[target=_blank]");a.click();return a.getAttribute("aria-label")')
    w.until('a window for the built file', lambda: len(w.state()['previews']) == 1, 15)
    w.until('its content', lambda: w.js('return document.readyState==="complete"', 'js2'), 30)
    time.sleep(1)
    keep('4-built-file.png', 'shot2')
    w.send('close', '2')
    w.until('that window to close', lambda: not w.state()['previews'], 10)
    w.js('document.querySelector("dialog[open] button[id^=close]")?.click()')
    w.click('generateTour')
    w.until('the tour', lambda: w.js('return !el("tourReady").hidden'), 240)
    w.click('previewTour')
    w.until('a window for the tour', lambda: len(w.state()['previews']) == 1, 15)
    w.until('the tour in it', lambda: w.js('return document.readyState==="complete"&&!!document.querySelector("canvas")', 'js2'), 60)
    assert w.state()['previews'][0][1].startswith('blob:'), w.state()['previews']
    if draws:                                              # without 3D the tour has nothing to draw with, and its page says so
        w.until('the tour ready to draw', lambda: w.js('return !!window.__kit', 'js2'), 60)
        # without a graphics card the first picture can take longer than the app waits for an answer: ask again until it is there
        w.until('the first picture of the tour', lambda: w.js('if(!window.__kit||!el("say").hidden)return false;if(!window.__whole){tourReady.then(()=>{window.__whole=true});return false}for(let i=0;i<3;i++)await new Promise(requestAnimationFrame);return true', 'js2'), 90)
        for view, name in (('mPlan', 'Top down'), ('m3d', 'Overview')):
            lit, pressed = w.js(LIT.replace('NAME', view), 'js2')
            assert pressed == 'true', f'The tour did not turn to {name}'
            assert lit > .05, f'The tour drew next to nothing for {name}: {lit:.1%} of its picture is lit. Is its window covered by another?'
        assert not w.js('return window.pageErrors||[]', 'js2'), w.js('return window.pageErrors', 'js2')
        time.sleep(1.5)                                    # the view has arrived, drawn many times over
    else:
        time.sleep(3)
    keep('5-tour.png', 'shot2')
    w.send('close', '2')
    tour = w.js('return el("saveTour").download')
    (w.saved / tour).unlink(missing_ok=True)               # the built tour has the same name
    if MAC: (w.saved / tour).write_bytes(b'an older tour')  # it is replaced
    w.click('saveTour')
    w.until(f'{tour} on disk', lambda: (w.saved / tour).exists() and (w.saved / tour).stat().st_size > 100000, 30)
    w.js('el("closeTour").click()')
    said(f'“{opened}” and the tour open in their own windows, and {tour} downloads. '
         + ('The tour draws the plan from above and as a model' if draws else 'The tour could not draw: this computer has no 3D'))

    # a web address goes to the browser: from a link, from a link that wants a new tab, and on a Mac from the Help menu
    for tab in ('', '_blank'):
        w.js(f'const a=document.createElement("a");a.href="{HELP}";a.target="{tab}";document.body.append(a);setTimeout(()=>{{a.click();a.remove()}},30)')
        w.until('the address for the browser', lambda: len(w.asked('outside')) == (2 if tab else 1), 10)
    if MAC:
        assert w.send('menu', 'DraftTour Help') == 'done'
    assert set(w.asked('outside')) == {HELP} and w.js('return location.pathname') == '/p/villa/', w.asked('outside')
    assert not w.state()['previews']
    said('a web address is handed to the browser')

    # a project file that is double-clicked: the start screen shows what is in it, and opens it as a new project
    file = Path(w.folder) / 'From Ann.drafttour'
    with zipfile.ZipFile(file, 'w') as z:                  # made by hand: this test runs where the packages of DraftTour are not installed
        z.writestr('drafttour.json', '{"format": 1}')
        z.write(Path(state['projects']) / 'villa/plan.yaml', 'plan.yaml')
    if MAC:
        assert w.send('file', str(file)) == 'opened'
    else:                                                  # Windows starts the app once more, which tells the one that runs
        subprocess.run([w.program, str(file)], env=w.env, timeout=30, check=True)
    w.until('what is in the file', lambda: w.js('return location.pathname==="/"&&el("seenDialog").open&&el("seenPicture").naturalWidth>0'), 60)
    assert w.js('return [el("seenName").textContent,el("seenFile").textContent]') == ['Villa', 'From Ann.drafttour']
    keep('5b-project-file.png')
    w.click('seenGo')
    w.until('the project from the file', lambda: w.js('return location.pathname==="/p/villa-2/"&&typeof unsavedWork==="function"&&document.readyState==="complete"'), 60)
    w.js('setTimeout(()=>{location.href="/p/villa/"},50)')
    w.until('the plan again', lambda: w.js(ON_PLAN))
    said('a project file that is double-clicked shows what it is, and opens')

    # quitting in the middle of a job asks
    w.click('roomImages', via='menuProject')
    w.until('the choice of pictures', lambda: w.js('return el("renderNow").offsetParent!==null'))
    w.js('const pick=(id,text)=>{const s=el(id);s.value=[...s.options].find(o=>o.textContent.trim()===text).value;s.dispatchEvent(new Event("change",{bubbles:true}));};'
         'pick("renderRoom","Every room");el("renderQuality").value="draft"')
    w.click('renderNow')
    job = w.until('the job to start', lambda: w.state()['job'], 30)
    before = len(w.asked('quit'))
    if MAC:
        assert w.send('menu', 'Quit DraftTour') == 'done'
    else:
        w.send('close')
    w.until('the question before quitting', lambda: len(w.asked('quit')) > before, 10)
    assert w.asked('quit')[-1] == f'Quit DraftTour? “{job}” is still running and stops here.', w.asked('quit')
    assert w.state()['running']
    w.click('jobStop')
    w.until('the job to stop', lambda: not w.state()['job'], 60)
    w.js('el("closeJob")?.click()')
    said(f'quitting during “{job}” asks, and the app hears when it has ended')

    assert not w.js('return window.pageErrors'), w.js('return window.pageErrors')

    # Studio stops by itself: the window says so and starts it again
    pid = w.state()['pid']
    stop(pid)
    w.until('the notice that Studio stopped', lambda: w.state()['waiting'] and w.state()['button'] == 'Start again', 15)
    assert w.state()['status'].startswith('Studio stopped. Your saved projects are safe.'), w.state()
    keep('6-stopped.png')
    w.send('again')
    w.until('Studio again', lambda: not w.state()['waiting'] and w.state()['pid'] not in (0, pid), 90)
    said('after Studio stops, Start again brings it back')

    # Studio stops while the plan has changes: the plan stays, so that it can be exported
    w.js('setTimeout(()=>{location.href="/p/villa/"},50)')
    w.until('the plan again', lambda: w.js(ON_PLAN))
    w.js('autosave=false')
    upload('mac/icon.png')
    stop(w.state()['pid'])
    w.until('the notice that Studio stopped', lambda: w.asked('alert'), 15)
    assert w.asked('alert') == ['Studio stopped Your plan has changes that are not saved. Choose Export YAML to keep them, then close DraftTour and open it again.'], w.asked('alert')
    state = w.state()
    assert not state['waiting'] and not state['running'] and w.js('return unsavedWork()'), state
    keep('7-stopped-with-changes.png')
    before = len(w.asked('quit'))
    w.answers(save=str(w.saved), quit=False)
    w.send('close')
    w.until('the question before closing', lambda: len(w.asked('quit')) > before, 10)
    assert w.asked('quit')[-1] == 'Quit DraftTour? Your plan has changes that are not saved.', w.asked('quit')
    time.sleep(0.5)
    assert w.process.poll() is None
    (w.saved / 'draft.yaml').unlink()
    w.click('export', via='exportMenu')
    w.until('draft.yaml on disk', lambda: (w.saved / 'draft.yaml').exists() and (w.saved / 'draft.yaml').stat().st_size > 500, 15)
    w.post('close')                                        # the plan is exported: a question now would keep the app open
    w.gone()
    said('when Studio stops over unsaved changes, the plan stays, closing asks, and after Export YAML it closes')


def again(w, pictures):
    """A second start. With nothing to lose, quitting asks nothing and leaves nothing running."""
    w.until('the list of projects', lambda: not w.state()['waiting'], 90)
    pid = w.state()['pid']
    assert runs(pid)
    w.answers(quit=False)                                  # a question would keep the app open
    w.post('menu', 'Quit DraftTour') if MAC else w.post('close')
    w.gone()
    time.sleep(0.5)
    if runs(pid):
        raise SystemExit('Studio is still running after the app quit.')
    said('quitting with everything saved asks nothing and stops Studio')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:3])
