import json
import os
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from drafttour import bake, check, jobs, model, render, serve, studio, workspace

ROOT = Path(__file__).resolve().parents[1]
SLEEP = [sys.executable, '-uc', 'import os, time; print(os.getpid()); time.sleep(60)']


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


class JobTests(unittest.TestCase):
    def test_progress_only_goes_forward(self):
        job = jobs.Job()
        job.stretch(.5, 1)
        job.at(.5, 'Half of the second half')
        self.assertEqual(job.part, .75)
        job.at(0)
        self.assertEqual((job.part, job.text), (.75, 'Half of the second half'))

    def test_program_output(self):
        seen = []
        code, out, errors = jobs.Job().run([sys.executable, '-c', 'import sys; print("a"); print("b"); sys.stderr.write("x" * 300000); sys.exit(3)'], seen.append)
        self.assertEqual((code, out.split(), len(errors), seen), (3, ['a', 'b'], 300000, ['a', 'b']))

    @unittest.skipIf(os.name == 'nt', 'process ids')
    def test_stopping_ends_the_program(self):
        queue, pid, started = jobs.Jobs(), [], threading.Event()

        def line(text):
            pid.append(int(text))
            started.set()
        job = queue.start('render', 'Pictures', 1, lambda task: task.run(SLEEP, line))
        self.assertTrue(started.wait(10))
        with self.assertRaisesRegex(jobs.Busy, 'Pictures'):
            queue.start('light', 'Light', 2, lambda task: None)
        job.cancel()
        queue.thread.join(10)
        self.assertEqual((job.view()['state'], alive(pid[0])), ('cancelled', False))
        again = queue.start('light', 'Light', 2, lambda task: dict(n=1))
        queue.thread.join(10)
        self.assertEqual((again.view()['state'], again.result, queue.of(1)), ('done', dict(n=1), None))

    def test_the_app_hears_what_runs(self):
        queue, heard = jobs.Jobs(), []
        queue.tell = heard.append

        def fail(task): raise RuntimeError('no')
        queue.start('light', 'Light for every room', 1, lambda task: None)
        queue.thread.join(10)
        with patch('traceback.print_exc'):
            queue.start('render', 'Pictures', 1, fail)
            queue.thread.join(10)
        self.assertEqual(heard, ['Light for every room', '', 'Pictures', ''])   # '' when it ended, however it ended

    def test_errors(self):
        queue = jobs.Jobs()

        def fail(error):
            def work(task): raise error
            job = queue.start('light', 'Light', 1, work, (bake.BakeError,))
            queue.thread.join(10)
            return job
        self.assertEqual(fail(bake.BakeError('No Blender')).error, 'No Blender')
        with patch('traceback.print_exc') as shown:
            job = fail(RuntimeError('secret detail'))
        self.assertEqual((job.state, 'secret' in job.error, shown.called), ('failed', False, True))


class StudioJobs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shelf = Path(folder.name)
        for name in ('flat', '_template'):
            (self.shelf / name).mkdir()
            (self.shelf / name / 'plan.yaml').write_text((ROOT / 'projects/_starter/plan.yaml').read_text(encoding='utf-8'))
        self.desk = studio.Desk(self.shelf, None)
        self.session = self.desk.studio('flat')
        self.job = json.dumps(dict(version=workspace.version(self.shelf / 'flat/plan.yaml'), quality='quick'))

    def test_light(self):
        self.assertEqual(self.session.light_check()['light'], 'none')

        def blender(plan, key, samples, shapes, job, title):
            self.assertEqual(samples, 64)
            return 'const LIGHT=' + json.dumps(dict(key=key)) + ';'
        with patch.object(bake, 'missing', return_value=''), patch.object(bake, 'run', blender):
            self.session.make_light(self.job)
            self.desk.jobs.thread.join(10)
            self.assertEqual(self.session.job()['state'], 'done')
            self.assertEqual(self.session.light_check()['light'], 'ready')
            with self.assertRaises(workspace.Conflict):
                self.session.make_light('{"version":"old","quality":"quick"}')
            with self.assertRaisesRegex(studio.StudioError, 'examples'):
                self.desk.studio('_template').make_light(self.job)
        with patch.object(bake, 'missing', return_value='Install Blender'), self.assertRaisesRegex(studio.StudioError, 'Install Blender'):
            self.session.make_light(self.job)

    def test_a_stopped_render_leaves_the_earlier_pictures(self):
        kept = self.shelf / 'flat/output/renders'
        kept.mkdir(parents=True)
        (kept / 'gallery.html').write_text('before', encoding='utf-8')
        ready = threading.Event()

        def slow(m, out, *_, job):
            (out / 'gallery.html').write_text('half', encoding='utf-8')
            ready.set()
            while True:
                job.check()
                time.sleep(.01)
        early = AssertionError('the cameras are found in the job, not while Studio answers')
        with patch.object(render, 'run', slow), patch.object(render, 'missing', return_value=''), patch.object(render, 'cameras', side_effect=early):
            with self.assertRaisesRegex(render.RenderError, "Unknown room 'Attic'"):      # refused at once all the same
                self.session.room_images(json.dumps(dict(draft=(self.shelf / 'flat/plan.yaml').read_text(encoding='utf-8'), room='Attic', kind='still', quality='draft')))
            self.session.room_images(json.dumps(dict(draft=(self.shelf / 'flat/plan.yaml').read_text(encoding='utf-8'), room='', kind='still', quality='draft')))
            self.assertTrue(ready.wait(10))
            with self.assertRaisesRegex(studio.StudioError, 'Wait until'):
                self.desk.bring()
            self.desk.jobs.close()
        self.assertEqual((self.session.job()['state'], (kept / 'gallery.html').read_text(encoding='utf-8')), ('cancelled', 'before'))
        with self.assertRaises(studio.StudioError):
            self.session.gallery()

    def built(self, page=b'built'):
        out = self.shelf / 'flat/output'
        out.mkdir(exist_ok=True)
        (out / 'flat-tour.html').write_bytes(page)
        self.session.files = ['flat-tour.html']

    def test_tour_check(self):
        with self.assertRaisesRegex(studio.StudioError, 'Build files'):
            self.session.check_tour('{"key":null}')
        with self.assertRaisesRegex(studio.StudioError, 'expired'):
            self.session.check_tour('{"key":"old"}')
        seen = []

        def look(page, shots, bad, views, job):
            seen.append(page.read_bytes())
            shots.mkdir()
            Image.new('RGB', (40, 30)).save(shots / 'a.png')
            views.append(('a.png', 'Room <1>'))
            bad.append('room "<b>": the visitor cannot move')
        self.built()
        kept = self.shelf / 'flat/output/check'
        kept.mkdir()
        (kept / 'gone.png').write_bytes(b'')
        self.session.page, self.session.key = b'generated', 'key'
        with patch.object(check, 'look', look):
            self.session.check_tour('{"key":null}')
            self.desk.jobs.thread.join(10)
            self.assertEqual(self.session.job()['result']['problems'], ['room "<b>": the visitor cannot move'])
            self.assertEqual(sorted(p.name for p in kept.iterdir()), ['a.png', 'check.html'])
            self.assertIn(b'Room &lt;1&gt;', self.session.gallery())
            self.session.check_tour('{"key":"key"}')       # a preview: nothing is written to the project
            self.desk.jobs.thread.join(10)
        self.assertNotIn('folder', self.session.job()['result'])
        self.assertEqual(seen, [b'built', b'generated'])
        with patch.object(check, 'look', side_effect=check.CheckError('No browser')):
            self.session.check_tour('{"key":null}')
            self.desk.jobs.thread.join(10)
        self.assertEqual((self.session.job()['state'], self.session.job()['error']), ('failed', 'No browser'))

    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_headset(self):
        self.built()
        self.session.page, self.session.key = b'generated', 'key'
        other = self.desk.studio('_template')
        other.page, other.key = b'other', 'key'
        self.addCleanup(self.desk.headset.stop)
        with patch.object(serve, 'address', return_value='127.0.0.1'), self.assertRaisesRegex(studio.StudioError, 'not connected'):
            self.session.show_headset('{"key":null}')
        with patch.object(serve, 'address', return_value='192.0.2.7'):
            url = self.session.show_headset('{"key":null}')['url']
            here = url.replace('192.0.2.7', '127.0.0.1')

            def get(path=''):
                with urllib.request.urlopen(here + path, context=ssl._create_unverified_context(), timeout=5) as answer:
                    return answer.read()
            self.assertEqual((get(), self.desk.headset.view(self.session)['visits']), (b'built', 1))
            with self.assertRaises(OSError):
                get('/plan.yaml')
            self.assertEqual(self.session.show_headset('{"key":"key"}'), dict(url=url, visits=0))
            self.assertEqual(get(), b'generated')
            other.show_headset('{"key":"key"}')            # replaces it, and only its own project can stop it
            self.assertEqual((get(), self.desk.headset.view(self.session)), (b'other', {}))
            self.desk.headset.stop(self.session)
            self.assertEqual(get(), b'other')
            self.desk.headset.stop(other)
        with self.assertRaises(OSError):
            get()

    def test_switched_off(self):
        with patch.dict(os.environ, DRAFTTOUR_OFF='Light, render check,headset'):
            session = studio.Studio(None, self.shelf / 'flat', None)
        self.assertIn(b'"off": ["light", "render", "check", "headset"]', session.editor())
        for call in (session.make_light, session.room_images, session.check_tour, session.show_headset):
            with self.assertRaisesRegex(studio.StudioError, 'switched off'):
                call('{}')

    def test_the_mac_app(self):
        with subprocess.Popen([sys.executable, '-u', 'build.py', '--studio', '--app', '--projects', str(self.shelf)], cwd=ROOT, env=os.environ | dict(BROWSER='false'),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8') as process:
            self.assertRegex(process.stdout.readline(), r'^Open http://127\.0\.0\.1:\d+/\?key=[\w-]{40,} ')     # mac/DraftTour.swift and windows/DraftTour.cs look for this
            self.assertRegex(process.stdout.readline(), r'^Projects are kept in .')             # and for this, to show the folder in Finder
            self.assertIsNone(process.poll())
            process.stdin.close()                          # the app quit or crashed
            self.assertEqual(process.wait(10), 0)

    def test_a_ready_renderer_needs_no_compiler(self):
        with patch.dict(os.environ, NODE=sys.executable, CXX='not-there'), patch.object(render, 'photographer', return_value=None):     # without Blender or Cycles, which need neither
            self.assertIn('Rendering needs', render.missing())
            with patch.dict(os.environ, DRAFTTOUR_TRACE=sys.executable):
                self.assertEqual(render.missing(), '')
            with patch.dict(os.environ, DRAFTTOUR_TRACE='/not/there'):
                self.assertIn('Rendering needs', render.missing())

    @unittest.skipIf(os.name == 'nt', 'signals')
    def test_closing_the_terminal_stops_the_program(self):
        code = f'''
import sys, time, threading
sys.path.insert(0, {str(ROOT)!r})
from drafttour import places, studio
studio.webbrowser.open = lambda url: None
class Desk(studio.Desk):
    def __init__(self, *a):
        super().__init__(*a)
        self.jobs.start('light', 'Light', 1, lambda task: task.run({SLEEP!r}, lambda text: print('PID', text, flush=True)))
studio.Desk = Desk
studio.run(places.Shelf({str(self.shelf)!r}), None)
'''
        for name in (signal.SIGHUP, signal.SIGTERM):
            with subprocess.Popen([sys.executable, '-uc', code], stdout=subprocess.PIPE, text=True, encoding='utf-8') as process:
                said = ''
                while 'PID' not in said or 'Projects are kept' not in said:
                    said += process.stdout.readline()
                pid = int(said.split('PID ')[1].split()[0])
                time.sleep(.3)
                process.send_signal(name)
                process.wait(10)
            self.assertFalse(alive(pid))


if __name__ == '__main__':
    unittest.main()
