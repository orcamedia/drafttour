"""Studio for a whole team on one server: a shared password, and one person at a time who changes a project."""
import base64
import hashlib
import hmac
import html
import json
import re
import secrets
import threading
import time
from pathlib import Path

from . import brand, languages, workspace

COOKIE = 'drafttour'
DAYS = 30
SHORTEST = 10
TRIES, PAUSE = 10, 60                                      # wrong passwords in a row, then seconds to wait
STALE = 150                                                # seconds without a sign of life. Browsers slow down hidden pages to one a minute


class TeamError(Exception):
    pass


def person(name):
    return ' '.join(re.sub(r'[\x00-\x1f\x7f]', ' ', str(name)).split())[:40]


class Team:
    def __init__(self, password, folder):
        if len(password) < SHORTEST:
            raise TeamError(f'Set DRAFTTOUR_PASSWORD to a password of at least {SHORTEST} characters. Everyone in the team signs in with it.')
        self.password = password
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / '.secret'                          # kept, so that a restart signs nobody out
        if not file.is_file():
            workspace.put(file, secrets.token_bytes(32))
            file.chmod(0o600)
        # the password is part of the key: a new password signs everybody out
        self.key = hashlib.scrypt(password.encode(), salt=file.read_bytes(), n=2 ** 14, r=8, p=1, dklen=32)
        self.lock, self.wrong, self.until = threading.Lock(), 0, 0

    def sign(self, text):
        return hmac.new(self.key, text.encode(), hashlib.sha256).hexdigest()

    def enter(self, password):
        """Is it right? Too many wrong ones make everyone who signs in wait. Who is signed in already is not affected."""
        with self.lock:
            if time.monotonic() < self.until:
                raise TeamError('Too many wrong passwords. Wait a minute, then try again.')
            if hmac.compare_digest(password.encode(), self.password.encode()):
                self.wrong = 0
                return True
            self.wrong += 1
            if self.wrong >= TRIES:
                self.wrong, self.until = 0, time.monotonic() + PAUSE
            return False

    def cookie(self, name, secure):
        text = base64.urlsafe_b64encode(json.dumps([person(name), int(time.time()) + DAYS * 86400]).encode()).decode()
        return f'{COOKIE}={text}.{self.sign(text)}; Path=/; HttpOnly; SameSite=Lax; Max-Age={DAYS * 86400}' + '; Secure' * secure

    def who(self, header):
        """The name of the person with this Cookie header, or None."""
        for part in (header or '').split(';'):             # by hand: SimpleCookie finds nothing when another cookie has a quote or a space in it
            key, _, value = part.strip().partition('=')
            if key != COOKIE:
                continue
            try:
                text, mark = value.strip('"').split('.')
                if hmac.compare_digest(mark.encode(), self.sign(text).encode()):
                    name, until = json.loads(base64.urlsafe_b64decode(text))
                    if until > time.time():
                        return name
            except ValueError:
                pass
        return None

    @staticmethod
    def page(to='/', wrong='', name=''):
        fill = dict(to=to, wrong=wrong, name=name)
        return re.sub(r'\{\{(\w+)\}\}', lambda q: html.escape(fill[q[1]]), languages.menu(brand.studio((Path(__file__).parent / 'editor/login.html').read_text(encoding='utf-8')))).encode()


class Seat:
    """Who changes a project now. Every open page has an id of its own, so this also keeps two windows of one person apart."""

    def __init__(self):
        self.lock, self.page, self.name, self.seen = threading.Lock(), None, '', 0

    def holder(self):
        return self.name if self.page and time.monotonic() - self.seen < STALE else ''

    def sit(self, page, name, current, take=False, was=''):
        """current: does this page show the plan as it is saved now? One that does not cannot get a free seat by itself.
        was: the page that this one came in place of, when the editor loaded itself again. It hands its seat on."""
        with self.lock:
            if was and self.page == was and self.name == name and self.holder(): self.page = page
            if take or self.page == page or not self.holder() and current:
                self.page, self.name, self.seen = page, name, time.monotonic()
            mine = self.page == page
            return dict(mine=mine, who='' if mine else self.holder())

    def leave(self, page):
        with self.lock:
            if self.page == page:
                self.page = None
