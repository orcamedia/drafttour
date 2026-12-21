"""Try the window of the Mac app as a person would: Studio inside it, files in and out, and the questions before work is lost.

    mac/build.sh arm64 check                       # prints where the app is
    python tests/mac_window.py /path/to/Plan2tour.app

The app has to be built with "check". Only then can this script press its menus and answer its questions.
Its window shows on the screen meanwhile, without taking the keyboard. It is not part of the normal tests.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EL = 'const el=id=>document.getElementById(id);'


class Window:
    def __init__(self, app, folder):
        self.folder, self.box, self.saved = Path(folder), Path(folder) / 'check', Path(folder) / 'saved'
        self.box.mkdir()
        self.saved.mkdir()
        env = dict(os.environ, PLAN2TOUR_CHECK=str(self.box), PLAN2TOUR_HOME=str(self.folder / 'home'))
        self.process = subprocess.Popen([Path(app) / 'Contents/MacOS/Plan2tour'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def send(self, word, rest='', seconds=60):
        out = self.box / 'out'
        out.unlink(missing_ok=True)
        (self.box / 'in.part').write_text(word + '\n' + rest, encoding='utf-8')
        (self.box / 'in.part').rename(self.box / 'in')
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

    def js(self, body, word='js'):
        value = self.send(word, EL + body)
        if isinstance(value, dict) and 'error' in value:
            raise SystemExit(f'The page could not run: {body}\n{value["error"]}')
        return value

    def state(self):
        return self.send('state')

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

    def click(self, name, word='js', seconds=60):
        """Press a button once a person could: it is on the page, visible and not greyed out."""
        self.until(f'the button {name}', lambda: self.js(f'const b=el("{name}");return !!b&&b.offsetParent!==null&&!b.disabled', word), seconds)
        self.js(f'setTimeout(()=>el("{name}").click(),30)', word)

    def asked(self, kind):
        return [text for k, text in self.state()['asked'] if k == kind]

    def shot(self, name, word='shot'):
        path = self.folder / name
        if self.send(word, str(path)) is not True:
            raise SystemExit(f'No picture of the window: {name}')
        return path


def main(app, pictures=None):
    with tempfile.TemporaryDirectory() as folder:
        w = Window(app, folder)
        try:
            run(w, Path(pictures) if pictures else None)
        finally:
            if w.process.poll() is None:
                w.process.terminate()
                w.process.wait(15)


def run(w, pictures):
    def keep(name, word='shot'):
        path = w.shot(name, word)
        if pictures:
            pictures.mkdir(parents=True, exist_ok=True)
            (pictures / name).write_bytes(path.read_bytes())

    def said(text):
        print('ok  ' + text, flush=True)

    started = time.monotonic()
    first = w.state()
    assert first['waiting'] and first['status'] == 'Starting…', first
    keep('1-starting.png')
    w.until('the list of projects', lambda: not w.state()['waiting'], 90)
    state = w.state()
    assert state['title'] == 'Plan2tour · Projects' and state['url'].startswith('http://127.0.0.1:'), state
    assert 'Plan2tour' in w.js('return navigator.userAgent') and 'Chrome' not in w.js('return navigator.userAgent')
    assert w.js('return !!document.createElement("canvas").getContext("webgl2")'), 'no 3D in this window'
    keep('2-projects.png')
    said(f'Studio shows its projects in the window after {time.monotonic() - started:.1f} s')

    w.js('setTimeout(()=>{location.href="/p/reef-house/"},50)')    # a page that leaves at once may not answer
    w.click('save')
    w.until('the question for a name', lambda: w.js('return el("saveDialog").open'))
    w.js('el("saveName").value="Villa"')
    w.click('saveGo')
    w.until('the copy called Villa', lambda: w.js('return location.pathname==="/p/villa/"&&typeof unsavedWork==="function"&&document.readyState==="complete"'))
    assert w.js('return unsavedWork()') is False
    assert w.state()['title'] == 'Plan2tour · Drafting studio'
    time.sleep(1.5)
    keep('3-editor.png')
    said('a copy of the example opens in the editor')

    # a file chooser: upload a texture, which also changes the plan
    w.answers(open=[str(ROOT / 'docs/plan.png')])
    steps = w.js('return past.length')
    w.click('browseMaterials')
    w.click('uploadTexture')
    w.until('the uploaded texture on the plan', lambda: w.js('return unsavedWork()'))
    assert w.asked('open'), 'the page did not ask for a file'
    said('choosing a file works, and the plan knows that it changed')

    # leaving the plan asks first
    w.answers(leave=False)
    assert w.send('menu', 'Projects') == 'done'
    time.sleep(1)
    assert w.asked('leave') == ['Leave this plan? Its changes are not saved.'], w.state()
    assert w.js('return location.pathname') == '/p/villa/'
    said('going to Projects with unsaved changes asks, and Stay keeps the plan')

    # the keyboard and the Edit menu reach the plan's own undo
    w.click('closeMaterials')
    assert w.js('return past.length') == steps + 1
    w.send('key', 'z command 6')
    w.until('undo by ⌘Z', lambda: w.js('return past.length') == steps and w.js('return !unsavedWork()'), 5)
    w.send('key', 'z command shift 6')
    w.until('redo by ⇧⌘Z', lambda: w.js('return past.length') == steps + 1, 5)
    said('⌘Z and ⇧⌘Z undo and redo a step of the plan')
    assert w.send('menu', 'Undo') == 'done'
    w.until('undo from the menu', lambda: w.js('return past.length') == steps, 5)
    assert w.send('menu', 'Redo') == 'done'
    w.until('redo from the menu', lambda: w.js('return past.length') == steps + 1 and w.js('return unsavedWork()'), 5)
    said('Undo and Redo of the Edit menu work on the plan')

    # closing the window asks too
    w.answers(quit=False, leave=False)
    w.send('close')
    w.until('the question before closing', lambda: w.asked('quit'), 10)
    assert w.asked('quit')[-1] == 'Quit Plan2tour? Your plan has changes that are not saved.', w.asked('quit')
    time.sleep(0.5)
    assert w.state()['running'] and w.process.poll() is None
    said('closing the window with unsaved changes asks, and Cancel keeps everything')

    # downloads: a file the page makes, and files Studio built
    w.answers(save=str(w.saved))
    w.click('export')
    w.until('draft.yaml on disk', lambda: (w.saved / 'draft.yaml').exists() and (w.saved / 'draft.yaml').stat().st_size > 500, 15)
    w.click('save')
    w.until('the saved plan', lambda: w.js('return !unsavedWork()&&el("save").textContent==="Saved"'), 30)
    w.click('buildFiles')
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
    time.sleep(3)
    keep('5-tour.png', 'shot2')
    assert w.state()['previews'][0][1].startswith('blob:'), w.state()['previews']
    assert not w.js('return window.pageErrors||[]', 'js2'), w.js('return window.pageErrors', 'js2')
    w.send('close', '2')
    tour = w.js('return el("saveTour").download')
    (w.saved / tour).unlink(missing_ok=True)               # the built tour has the same name
    w.click('saveTour')
    w.until(f'{tour} on disk', lambda: (w.saved / tour).exists() and (w.saved / tour).stat().st_size > 100000, 30)
    w.js('el("closeTour").click()')
    said(f'“{opened}” and the tour open in their own windows, and {tour} downloads')

    # a web address goes to the browser
    assert w.send('menu', 'Plan2tour Help') == 'done'
    assert w.asked('outside') == ['https://github.com/orcamedia/plan2tour#readme'], w.asked('outside')
    said('a web address is handed to the browser')

    # quitting in the middle of a job asks
    w.click('roomImages')
    w.until('the choice of pictures', lambda: w.js('return el("renderNow").offsetParent!==null'))
    w.js('const pick=(id,text)=>{const s=el(id);s.value=[...s.options].find(o=>o.textContent.trim()===text).value;s.dispatchEvent(new Event("change",{bubbles:true}));};'
         'pick("renderRoom","Every room");el("renderQuality").value="draft"')
    w.click('renderNow')
    job = w.until('the job to start', lambda: w.state()['job'], 30)
    before = len(w.asked('quit'))
    assert w.send('menu', 'Quit Plan2tour') == 'done'
    w.until('the question before quitting', lambda: len(w.asked('quit')) > before, 10)
    assert w.asked('quit')[-1] == f'Quit Plan2tour? “{job}” is still running and stops here.', w.asked('quit')
    assert w.state()['running']
    w.click('jobStop')
    w.until('the job to stop', lambda: not w.state()['job'], 60)
    w.js('el("closeJob")?.click()')
    said(f'quitting during “{job}” asks, and the app hears when it has ended')

    assert not w.js('return window.pageErrors'), w.js('return window.pageErrors')

    # Studio stops by itself: the window says so and starts it again
    pid = w.state()['pid']
    os.kill(pid, signal.SIGKILL)
    w.until('the notice that Studio stopped', lambda: w.state()['waiting'] and w.state()['button'] == 'Start again', 15)
    assert w.state()['status'].startswith('Studio stopped. Your saved projects are safe.'), w.state()
    keep('6-stopped.png')
    w.send('again')
    w.until('Studio again', lambda: not w.state()['waiting'] and w.state()['pid'] not in (0, pid), 90)
    said('after Studio stops, Start again brings it back')

    # nothing to lose: quitting does not ask, and leaves nothing running
    pid, before = w.state()['pid'], len(w.asked('quit'))
    (w.box / 'in').write_text('menu\nQuit Plan2tour', encoding='utf-8')
    w.process.wait(15)
    time.sleep(0.5)
    try:
        os.kill(pid, 0)
        raise SystemExit('Studio is still running after the app quit.')
    except ProcessLookupError:
        pass
    said('quitting with everything saved asks nothing and stops Studio')
    print(f'The window works. {time.monotonic() - started:.0f} s.')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:3])
