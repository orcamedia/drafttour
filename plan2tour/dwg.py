"""Turn a DWG into a DXF with a converter that is installed on this computer.

DWG is a closed format, so this needs one of two free programs: the ODA File Converter or LibreDWG (dwg2dxf).
Neither comes with plan2tour. The drawing stays on this computer.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

WAIT = 120                                                 # seconds
INSTALL = ('To read a DWG, install the free ODA File Converter (opendesign.com) or LibreDWG and try again. '
           'You can also save the DWG as DXF in any CAD program.')


class DwgError(Exception):
    pass


def is_dwg(data):
    """By its first bytes: a drawing can have the wrong ending."""
    return data[:4] in (b'AC10', b'AC1.', b'AC2.')


def converter():
    """The program to use and its path, or None. ODA comes first: it reads the most drawings."""
    places = [shutil.which('ODAFileConverter')]
    if sys.platform == 'darwin':
        places += [str(base / 'ODAFileConverter.app/Contents/MacOS/ODAFileConverter') for base in (Path('/Applications'), Path.home() / 'Applications')]
    elif os.name == 'nt':
        for base in filter(None, (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'))):
            places += sorted(glob.glob(glob.escape(base) + r'\ODA\*\ODAFileConverter.exe'), reverse=True)
    for path in places:
        if path and Path(path).is_file():
            return 'oda', path
    path = shutil.which('dwg2dxf')
    return ('libredwg', path) if path else None


@lru_cache(maxsize=2)                                      # Studio reads the same drawing again for every changed layer
def to_dxf(data):
    """The bytes of a DWG as the bytes of a DXF."""
    if not is_dwg(data):
        raise DwgError('This file is not a DWG, although it is named like one. Save it as DXF in a CAD program.')
    found = converter()
    if not found:
        raise DwgError(INSTALL)
    kind, program = found
    with tempfile.TemporaryDirectory() as folder:
        there, back = Path(folder) / 'in', Path(folder) / 'out'
        there.mkdir()
        back.mkdir()
        source, result = there / 'drawing.dwg', back / 'drawing.dxf'
        source.write_bytes(data)
        if kind == 'oda':                                  # folders, version, type, subfolders, repair, which files
            command = [program, str(there), str(back), 'ACAD2018', 'DXF', '0', '1', 'drawing.dwg']
            if sys.platform.startswith('linux') and not os.environ.get('DISPLAY') and shutil.which('xvfb-run'):
                command = ['xvfb-run', '-a'] + command     # it wants a screen, even for this
        else:
            command = [program, '-y', '-o', str(result), str(source)]
        try:
            subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=WAIT)
        except subprocess.TimeoutExpired:
            raise DwgError(f'The DWG converter did not finish in {WAIT} seconds. Save the DWG as DXF in a CAD program.')
        except OSError:
            raise DwgError('The DWG converter could not be started. Open it once by hand, or save the DWG as DXF in a CAD program.')
        # Both can report a problem and still write a usable drawing, or the other way round. The file decides.
        if not result.is_file() or not result.stat().st_size:
            raise DwgError('The converter could not read this DWG. It may be damaged or locked. Save it as DXF in a CAD program.')
        return result.read_bytes()
