"""DraftTour, called plan2tour until December 2026."""
import os

for _name in [n for n in os.environ if n.startswith('PLAN2TOUR_')]:       # settings with the old name still count
    os.environ.setdefault('DRAFTTOUR_' + _name[10:], os.environ[_name])
