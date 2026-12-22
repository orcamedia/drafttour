"""Where projects are kept: outside the program, so that updating or replacing it cannot touch them."""
import os
import shutil
import tempfile
from pathlib import Path

from . import workspace


class NoAccess(Exception):
    pass


def data_folder():
    """DRAFTTOUR_HOME if it is set, else DraftTour in the person's Documents folder, or Plan2tour, its old name, if only that is there."""
    chosen = os.environ.get('DRAFTTOUR_HOME', '').strip()
    if chosen:
        return Path(chosen).expanduser().resolve()
    documents = Path.home() / 'Documents'
    if os.name == 'nt':                                    # it can be moved, for example into OneDrive
        import ctypes
        found = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, found) == 0:
            documents = Path(found.value)
    folder = (documents if documents.is_dir() else Path.home()) / 'DraftTour'
    old = folder.with_name('Plan2tour')
    return old if old.is_dir() and not folder.exists() else folder


class Shelf:
    """The person's own projects, and the folder that came with the program: its examples, and projects made before they were kept apart.

    Studio and build.py find, list and start projects only through this class."""

    def __init__(self, own, shared=None, firm=None, library=None):
        self.own, self.shared = Path(own), shared and Path(shared)
        self.firm = Path(firm) if firm else self.own / '.firm'     # the firm profile, see firm.py
        self.library = Path(library) if library else self.own / '.library'   # the studio's own models, see collection.py

    @classmethod
    def usual(cls):
        return cls(data_folder() / 'projects', workspace.HOME, data_folder() / 'firm', data_folder() / 'library')

    def roots(self):
        return [self.own] + [self.shared] * bool(self.shared)

    def check(self):
        """A folder that may not be read looks empty, so ask before showing it."""
        try:
            if self.own.exists():
                os.listdir(self.own)
        except OSError as error:
            raise NoAccess(f'Cannot open {self.own} ({error.strerror}). On a Mac, allow access under System Settings, Privacy & Security, Files and Folders. '
                           'Or set DRAFTTOUR_HOME to another folder.') from error

    def find(self, name):
        """The folder of a project, the person's own first, or None."""
        return next((root / name for root in self.roots() if (root / name / 'plan.yaml').is_file()), None)

    def rows(self):
        out, seen = [], set()
        for root in self.roots():
            rows = [r for r in workspace.projects(root) if r['folder'] not in seen]
            seen |= {r['folder'] for r in rows}
            out += rows
        return sorted(out, key=lambda r: -r['changed'])

    def left(self):
        """The person's projects that are still in the program's folder."""
        if not self.shared or self.shared.resolve() == self.own.resolve():
            return []
        return sorted(f.parent for f in self.shared.glob('*/plan.yaml') if not workspace.is_example(f.parent) and not f.parent.is_symlink())

    def taken(self, name):
        return any(os.path.lexists(root / name) for root in self.roots())

    def create(self, name, *draft):
        return workspace.create(self.own, name, *draft, taken=self.taken)

    def bring(self):
        """Move those projects over. Yields the old and the new folder of each."""
        for folder in self.left():
            self.own.mkdir(parents=True, exist_ok=True)
            to, n = self.own / folder.name, 2
            while os.path.lexists(to):
                to, n = self.own / f'{folder.name}-{n}', n + 1
            try:
                os.rename(folder, to)
            except OSError:                                # another disk: the original goes only when the copy is complete
                with tempfile.TemporaryDirectory(dir=self.own, prefix='.moving-') as part:
                    shutil.copytree(folder, Path(part) / 'copy', symlinks=True)
                    os.rename(Path(part) / 'copy', to)
                shutil.rmtree(folder)
            yield folder, to
