"""Try a finished Mac or Windows app as a person would, with nothing from this computer's own setup.

    python tests/packaged.py "/Applications/DraftTour.app/Contents/Resources"
    python tests/packaged.py "%LOCALAPPDATA%\\Programs\\DraftTour"

Needs Playwright with Chromium. It is not part of the normal tests.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

import plans


def carried(inside):
    """The app has every model of the collections inside it, as the file that is known."""
    library = inside / 'program/drafttour/library'
    known = [(key, entry) for collection in json.loads((library / 'collections.json').read_text(encoding='utf-8')).values() for key, entry in collection['models'].items()]
    for key, entry in known:
        assert hashlib.sha256((library / f'{key}.glb').read_bytes()).hexdigest() == entry['sha256'], f'{key}.glb is not the known file'
    print(f'{len(known)} models of the collections are inside the app')


def reaches(python, inside, env):
    """The app's own Python trusts the address that offers more collections. Downloading one is the only thing an app ever takes
    from the internet, and a Python that trusts no certificate could not. Without a connection this cannot be told, and says so."""
    ask = 'from drafttour import packs\ntry:\n    print(len(packs.offered()), "collections are offered at", packs.source())\nexcept packs.Unreachable as error:\n    print("not read:", error)'
    done = subprocess.run([python, '-s', '-E', '-B', '-X', 'utf8', '-c', ask], cwd=inside / 'program', env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
    said = done.stdout.strip()
    assert done.returncode == 0 and said and not re.search('certificate|ssl', said, re.I), f'{said}\n{done.stderr[-2000:]}'
    print(said)


def small(python, inside, env, out):
    """The small renderer, which Studio does not use where Cycles is."""
    ask = ('import sys\nfrom pathlib import Path\nfrom drafttour import model, render\nhome = Path(sys.argv[2])\n'
           'print(len(render.run(model.load(home / "plan.yaml", home), Path(sys.argv[1]), [], True, True, 640, 4, engine=render.QUICK)), "pictures by the small renderer")')
    done = subprocess.run([python, '-s', '-E', '-B', '-X', 'utf8', '-c', ask, str(out), str(plans.of('reef-house').parent)], cwd=inside / 'program', env=env, capture_output=True, text=True, encoding='utf-8', timeout=900)
    assert done.stdout.strip().endswith('20 pictures by the small renderer'), done.stdout + done.stderr[-2000:]
    print(done.stdout.strip())


def main(inside):
    windows = os.name == 'nt'
    carried(inside)
    python = inside / ('python/python.exe' if windows else 'python/bin/python3.13')
    node = inside / ('python/Lib/site-packages/playwright/driver/node.exe' if windows else 'node')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder) / 'Büro’s folder'
        keep = ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR', 'LOCALAPPDATA', 'USERPROFILE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'HOME')
        env = {k: os.environ[k] for k in keep if k in os.environ}
        env.update(PATH=f'{os.environ["SYSTEMROOT"]}\\System32' if windows else '/usr/bin:/bin:/usr/sbin:/sbin', DRAFTTOUR_HOME=str(home),
                   MPLCONFIGDIR=str(Path(folder) / 'matplotlib'), DRAFTTOUR_TRACE=str(inside / ('trace.exe' if windows else 'trace')), NODE=str(node),
                   DRAFTTOUR_CYCLES=str(inside / ('cycles/cycles.exe' if windows else 'cycles/cycles')), XDG_CACHE_HOME=str(Path(folder) / 'cache'),       # the app for Intel Macs has none
                   **(dict(BLENDER='/not/there') if (inside / 'cycles').is_dir() else {}),        # its own renderer is what has to be tried
                   DRAFTTOUR_OFF='download')               # an app never has to download a model
        shutil.copytree(plans.of('reef-house').parent, home / 'projects/_house')     # its name makes it an example
        reaches(python, inside, {k: v for k, v in env.items() if k != 'DRAFTTOUR_OFF'})
        if windows: small(python, inside, env, Path(folder) / 'small')
        with open(Path(folder) / 'log.txt', 'w+', encoding='utf-8') as log, \
                subprocess.Popen([python, '-s', '-E', '-B', '-u', '-X', 'utf8', 'build.py', '--studio', '--app'], cwd=inside / 'program', env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8') as studio:
            try:
                use(re.search(r'http\S+', studio.stdout.readline())[0], (inside / 'cycles').is_dir())
                assert windows or not (inside / 'cycles').is_dir() or any((Path(folder) / 'cache').rglob('*')), 'the app has Cycles and did not draw with it'
                began = time.monotonic()
                studio.stdin.close()
                assert studio.wait(20) == 0
                print(f'stopped in {time.monotonic() - began:.1f} s')
            except BaseException:
                studio.kill()
                log.seek(0)
                print(''.join(q for q in log if '" 200 ' not in q)[-6000:])
                raise
        assert (home / 'projects/villa-buro/plan.yaml').is_file() or list((home / 'projects').glob('villa*/plan.yaml'))


def use(url, photo):
    def job(page):
        began = time.monotonic()
        expect(page.locator('#jobStop')).to_be_visible()
        expect(page.locator('#jobStop')).to_be_hidden(timeout=2700000)
        said = page.locator('#jobText').inner_text()
        print(f'{time.monotonic() - began:.0f} s: {said}', *page.locator('#jobProblems li').all_inner_texts(), sep='\n  ')
        page.click('#closeJob')
        return said
    with sync_playwright() as runtime:
        page = runtime.chromium.launch().new_page()
        page.set_default_timeout(180000)
        page.on('dialog', lambda dialog: dialog.accept())
        page.goto(url)                                     # the key in it lets this browser in
        page.goto(url.split('?')[0] + 'p/_house/')
        page.click('#save')
        page.fill('#saveName', 'Villa “Büro”')
        page.click('#saveGo')
        page.wait_for_url('**/p/villa*/')
        if photo: assert page.evaluate('DATA.studio.photo')
        page.click('#menuProject'); page.click('#roomImages')
        slow = page.evaluate('!!DATA.studio.slow')           # Cycles on the processor: one room is enough, as small() drew them all
        if slow: expect(page.locator('#renderStatus')).to_contain_text('processor')
        else: page.select_option('#renderRoom', label='Every room')
        page.select_option('#renderKind', 'both')
        page.select_option('#renderQuality', 'draft')
        page.click('#renderNow')
        assert f'{2 if slow else 20} pictures are ready' in job(page)
        page.click('#exportMenu'); page.click('#buildFiles')
        expect(page.locator('#buildCheck')).to_be_visible(timeout=180000)
        print(page.locator('#buildStatus').inner_text())
        page.click('#buildCheck')
        assert 'Everything works' in job(page)
        if photo:                                          # realistic light, without Blender
            page.click('#menuStyle'); page.click('#browseLighting')
            page.click('#makeLight')
            if slow: expect(page.locator('#bakeStatus')).to_contain_text('processor')
            page.select_option('#bakeQuality', 'quick')
            page.click('#bakeNow')
            assert 'light' in job(page).lower()
            page.click('#closeLighting')
        page.click('#exportMenu'); page.click('#buildFiles')                          # again, over the files of the first build
        expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=180000)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
