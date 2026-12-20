"""Try a finished Mac or Windows app as a person would, with nothing from this computer's own setup.

    python tests/packaged.py "/Applications/Plan2tour.app/Contents/Resources"
    python tests/packaged.py "%LOCALAPPDATA%\\Programs\\Plan2tour"

Needs Playwright with Chromium. It is not part of the normal tests.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main(inside):
    windows = os.name == 'nt'
    python = inside / ('python/python.exe' if windows else 'python/bin/python3.13')
    node = inside / ('python/Lib/site-packages/playwright/driver/node.exe' if windows else 'node')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder) / 'Büro’s folder'
        keep = ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR', 'LOCALAPPDATA', 'USERPROFILE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'HOME')
        env = {k: os.environ[k] for k in keep if k in os.environ}
        env.update(PATH=f'{os.environ["SYSTEMROOT"]}\\System32' if windows else '/usr/bin:/bin:/usr/sbin:/sbin', PLAN2TOUR_HOME=str(home),
                   MPLCONFIGDIR=str(Path(folder) / 'matplotlib'), PLAN2TOUR_TRACE=str(inside / ('trace.exe' if windows else 'trace')), NODE=str(node))
        with open(Path(folder) / 'log.txt', 'w+', encoding='utf-8') as log, \
                subprocess.Popen([python, '-s', '-E', '-B', '-u', '-X', 'utf8', 'build.py', '--studio', '--app'], cwd=inside / 'program', env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=log, text=True, encoding='utf-8') as studio:
            try:
                use(re.search(r'http\S+', studio.stdout.readline())[0])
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


def use(url):
    def job(page):
        began = time.monotonic()
        expect(page.locator('#jobStop')).to_be_visible()
        expect(page.locator('#jobStop')).to_be_hidden(timeout=900000)
        said = page.locator('#jobText').inner_text()
        print(f'{time.monotonic() - began:.0f} s: {said}', *page.locator('#jobProblems li').all_inner_texts(), sep='\n  ')
        page.click('#closeJob')
        return said
    with sync_playwright() as runtime:
        page = runtime.chromium.launch().new_page()
        page.set_default_timeout(180000)
        page.on('dialog', lambda dialog: dialog.accept())
        page.goto(url + 'p/reef-house/')
        page.click('#save')
        page.fill('#saveName', 'Villa “Büro”')
        page.click('#saveGo')
        page.wait_for_url('**/p/villa*/')
        page.click('#roomImages')
        page.select_option('#renderRoom', label='Every room')
        page.select_option('#renderKind', 'both')
        page.select_option('#renderQuality', 'draft')
        page.click('#renderNow')
        assert '20 pictures are ready' in job(page)
        page.click('#buildFiles')
        expect(page.locator('#buildCheck')).to_be_visible(timeout=180000)
        print(page.locator('#buildStatus').inner_text())
        page.click('#buildCheck')
        assert 'Everything works' in job(page)
        page.click('#buildFiles')                          # again, over the files of the first build
        expect(page.locator('#buildStatus')).to_contain_text('files are ready', timeout=180000)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
