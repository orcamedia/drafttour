"""Where the plans are that the tests read. tests/projects has plans that are for tests only, so that an example of the app can change
without them: its reef-house is a small house with walls at an angle, stairs and two floors, its lagoon-apartment a flat with a room of each kind."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def of(name):
    own = ROOT / 'tests/projects' / name / 'plan.yaml'
    return own if own.is_file() else ROOT / 'projects' / name / 'plan.yaml'
