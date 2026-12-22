"""The firm's own name, logo and disclaimer, set once for every project that has no brand of its own."""
import re
from types import SimpleNamespace as NS

import yaml

from . import brand, model, workspace


def load(folder):
    """The profile as a brand, or {} if there is none yet."""
    file = folder / 'firm.yaml'
    if not file.is_file():
        return {}
    try:
        return brand.read(dict(brand=model.read_yaml(file.read_text(encoding='utf-8'))), file, folder)
    except (OSError, ValueError, yaml.YAMLError, model.PlanError) as e:
        raise ValueError(f'The firm profile cannot be used. Correct it on the Projects page, or in {file}: {e}') from e


def save(folder, job):
    """job: firm, disclaimer, site_check, and logo as a data address. Without logo the picture stays, an empty one takes it away."""
    new = {k: ' '.join(str(job[k]).split()) for k in ('firm', 'disclaimer') if str(job.get(k) or '').strip()}
    if job.get('site_check') is False:
        new['site_check'] = False
    logo, content = job.get('logo'), None
    if logo is None:
        try:
            logo = load(folder).get('logo')
        except ValueError:
            logo = None
    elif logo:
        content = brand.embedded(logo)
        if not content:
            raise ValueError('Choose a PNG, JPEG or WebP logo.')
    if logo:
        new['logo'] = logo
    brand.read(dict(brand=new), folder / 'firm.yaml', folder)                # nothing is written unless all of it is right
    folder.mkdir(parents=True, exist_ok=True)
    if content:
        new['logo'] = brand.file_name(logo, content)
        workspace.put(folder / new['logo'], content)
    workspace.put(folder / 'firm.yaml', yaml.safe_dump(new, allow_unicode=True, sort_keys=False).encode())
    for old in folder.glob('logo-*'):
        if old.name != new.get('logo') and re.fullmatch(r'logo-[0-9a-f]{10}\.(png|jpeg|webp)', old.name):
            old.unlink()


def use(m, profile):
    """Put the profile on a plan without a brand of its own. A plan never mixes the two, so one firm's name cannot get another's logo."""
    for f in m.floors:
        if not f.brand or f.brand.get('inherited'):
            f.brand = dict(profile, inherited=True) if profile else {}
    return m


def public(mark):
    """What a page needs to show a brand."""
    return dict(firm=mark.get('firm', ''), disclaimer=mark.get('disclaimer', ''), logo=brand.data_uri(NS(brand=mark)), site_check=mark.get('site_check', True))
