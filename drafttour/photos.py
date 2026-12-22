"""Your own photos of the rooms, for the client packet. A room in the plan names its picture in the project folder."""
import hashlib
import io
from pathlib import Path

from PIL import ImageOps

from . import models, workspace

KINDS = ('.png', '.jpg', '.jpeg', '.webp')


def shrink(source, most=1920):
    """A JPEG of at most that many pixels a side. Nothing else of the file is kept, such as the place it was taken."""
    with models.open_image(source) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((most, most))
        out = io.BytesIO()
        image.save(out, 'JPEG', quality=88)
    return out.getvalue()


def find(name, home):
    """The file of a photo, which has to be inside the project folder."""
    home = Path(home).resolve()
    file = (home / str(name)).resolve()
    if home not in file.parents:
        raise ValueError(f'{name} has to be inside the project folder')
    if file.suffix.lower() not in KINDS:
        raise ValueError(f'{name} has to be a PNG, JPEG or WebP picture')
    if not file.is_file():
        raise ValueError(f'{name} was not found')
    return file


def add(project, content):
    """Keep a chosen photo in the project. Returns its name for the plan. A photo that is replaced stays, for undo and earlier versions."""
    if workspace.is_example(project):
        raise ValueError('The examples are not changed. Save this as a new project first.')
    small = shrink(io.BytesIO(content))
    name = f'photos/photo-{hashlib.sha256(small).hexdigest()[:12]}.jpg'
    (project / 'photos').mkdir(exist_ok=True)
    workspace.put(project / name, small)
    return name
