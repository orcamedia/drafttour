"""Where projects are kept: outside the program, so that updating or replacing it cannot touch them."""
import json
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
        self.elsewhere = True                              # whether projects in other folders of this computer are listed too. Not on a team's server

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
        return next((folder for folder in [*(root / name for root in self.roots()), *filter(None, [self.links().get(name)])] if (folder / 'plan.yaml').is_file()), None)

    def links(self):
        """Projects that were opened from other folders and stay there: {the name Studio uses for it: its folder}."""
        out = {}
        try:
            kept = json.loads((self.own / '.opened.json').read_text(encoding='utf-8')) if self.elsewhere else []
        except (OSError, ValueError):
            return out
        for path in kept if isinstance(kept, list) else []:
            if isinstance(path, str) and Path(path).is_absolute() and Path(path).name:
                base = Path(path).name.lstrip('.') or 'project'
                name, n = base, 2
                while name in out or any(os.path.lexists(root / name) for root in self.roots()):
                    name, n = f'{base}-{n}', n + 1
                out[name] = Path(path)
        return out

    def link(self, folder):
        """List a project that is in another folder. Returns the name Studio uses for it."""
        folder = Path(folder).expanduser()
        if not folder.is_absolute() or not (folder / 'plan.yaml').is_file():
            inside = folder.is_absolute() and folder.is_dir() and any(folder.glob('*/plan.yaml'))
            raise ValueError('There are several projects in this folder. Choose the folder of one of them.' if inside else 'There is no DraftTour project in this folder. Choose the folder that has plan.yaml in it.')
        folder = folder.resolve()
        for root in self.roots():
            if folder.parent == root.resolve():
                return folder.name                         # it is listed anyway
        links = self.links()
        if folder not in links.values():
            self.keep([*links.values(), folder])
        return next(name for name, path in self.links().items() if path == folder)

    def unlink(self, name):
        """Take it off the list. The project stays where it is."""
        self.keep([path for key, path in self.links().items() if key != name])

    def keep(self, paths):
        self.own.mkdir(parents=True, exist_ok=True)
        workspace.put(self.own / '.opened.json', json.dumps([str(p) for p in paths], ensure_ascii=False, indent=1).encode())

    def rows(self):
        out, seen = [], set()
        for root in self.roots():
            rows = [r for r in workspace.projects(root) if r['folder'] not in seen]
            seen |= {r['folder'] for r in rows}
            out += rows
        out += [workspace.row(folder) | dict(folder=name, at=str(folder), gone=not (folder / 'plan.yaml').is_file()) for name, folder in self.links().items()]
        return sorted(out, key=lambda r: -r['changed'])

    def left(self):
        """The person's projects that are still in the program's folder."""
        if not self.shared or self.shared.resolve() == self.own.resolve():
            return []
        return sorted(f.parent for f in self.shared.glob('*/plan.yaml') if not workspace.is_example(f.parent) and not f.parent.is_symlink())

    def taken(self, name):
        return any(os.path.lexists(root / name) for root in self.roots()) or name in self.links()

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
