"""Work that takes minutes: one job at a time on this computer, with progress and a way to stop it."""
import os
import subprocess
import tempfile
import threading
import time
import traceback


class Cancelled(Exception):
    pass


class Busy(Exception):
    pass


class Job:
    """What a long function tells about itself. Made without arguments it is for the command line, where nobody looks at it."""

    def __init__(self, kind='', title='', owner=None):
        self.kind, self.title, self.owner = kind, title, owner
        self.state, self.text, self.error, self.part, self.result, self.data = 'running', '', '', 0, {}, None
        self.began, self.ended = time.monotonic(), None
        self._stop, self._process, self._lock = threading.Event(), None, threading.Lock()
        self._from, self._to = 0, 1

    def check(self):
        if self._stop.is_set():
            raise Cancelled

    def at(self, part, text=None):
        """part: how much of the present stretch is done, from 0 to 1."""
        self.check()
        self.part = max(self.part, min(1, self._from + (self._to - self._from) * part))
        if text is not None:
            self.text = text

    def stretch(self, a, b):
        """What follows counts as the part from a to b of the whole job."""
        self._from, self._to = a, b

    def cancel(self):
        self._stop.set()
        with self._lock:
            if self._process and self._process.poll() is None:
                self._process.kill()

    def run(self, args, line=None, cwd=None, env=None):
        """Run a program and hand over each line it prints. env: what it finds in its surroundings besides the usual. Returns its exit code, output and errors."""
        self.check()
        with tempfile.TemporaryFile('w+', encoding='utf-8', errors='replace') as errors:
            with subprocess.Popen(args, cwd=cwd, env=env and os.environ | env, stdout=subprocess.PIPE, stderr=errors, text=True, encoding='utf-8', errors='replace') as process:
                with self._lock:
                    self._process = process
                out = []
                try:
                    if self._stop.is_set():                # between the check above and here
                        process.kill()
                    for text in process.stdout:
                        out.append(text)
                        if line:
                            line(text.strip())
                except BaseException:                      # also Ctrl+C: never leave it running
                    process.kill()
                    raise
                finally:
                    process.wait()
                    with self._lock:
                        self._process = None
            self.check()
            errors.seek(0)
            return process.returncode, ''.join(out), errors.read()

    def view(self):
        return dict(kind=self.kind, title=self.title, state='stopping' if self.state == 'running' and self._stop.is_set() else self.state, text=self.text, part=round(self.part, 3),
                    seconds=round((self.ended or time.monotonic()) - self.began), error=self.error, result=self.result)


class Jobs:
    """The one job of this computer. The last one is remembered until the next starts."""

    def __init__(self):
        self.lock, self.job, self.thread = threading.Lock(), None, None
        self.tell = lambda title: None                     # hears the title when a job starts, and '' when it ends

    def running(self):
        return bool(self.job and self.job.state == 'running')

    def start(self, kind, title, owner, work, known=()):
        """work(job) returns what the page needs to know. known: errors whose message is written for people."""
        with self.lock:
            if self.running():
                raise Busy(f'Studio is already busy with “{self.job.title}”. Wait until it is ready, or stop it first.')
            job = self.job = Job(kind, title, owner)

            def go():
                try:
                    job.result = work(job) or {}
                    job.part, end = 1, 'done'
                except Cancelled:
                    end = 'cancelled'
                except known as error:
                    job.error, end = str(error), 'failed'
                except Exception:
                    traceback.print_exc()
                    job.error, end = 'This did not work. ' + (f'The details are in {log}.' if (log := os.environ.get('DRAFTTOUR_LOG')) else 'The Terminal window of Studio shows the details.'), 'failed'
                job.ended = time.monotonic()
                job.state = end
                self.tell('')
            self.tell(title)
            self.thread = threading.Thread(target=go, daemon=True)
            self.thread.start()
            return job

    def of(self, owner):
        return self.job if self.job and self.job.owner is owner else None

    def close(self):
        """Studio stops: so does its job."""
        if self.running():
            self.job.cancel()
            self.thread.join(5)
