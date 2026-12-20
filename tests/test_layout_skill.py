from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from plan2tour import model


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / '.agents/skills/plan2tour-layout/scripts/layout.py'
STARTER = ROOT / 'projects/_starter/plan.yaml'


class LayoutSkill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', sys.path.copy()):
            cls.helper = runpy.run_path(str(SCRIPT))

    def test_starter_and_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            src, proposal, dest = path/'plan.yaml', path/'placements.yaml', path/'draft.yaml'
            original = STARTER.read_bytes()
            src.write_bytes(original)
            proposal.write_text('Living room: [[armchair, 3200, 1600, left]]\nBedroom: [[nightstand, 7300, 4900, left]]', encoding='utf-8')
            with patch.object(sys, 'argv', list(map(str, [SCRIPT, src, proposal, dest]))):
                self.helper['main']()
                built = model.load(dest)
                self.assertEqual([item.model for item in built.items[-2:]], ['armchair', 'nightstand'])
                self.assertTrue(all(item.solid for item in built.items[-2:]))
                dest.write_text('keep this', encoding='utf-8')
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    self.helper['main']()
                self.assertEqual(dest.read_text(encoding='utf-8'), 'keep this')
            self.assertEqual(src.read_bytes(), original)

    def test_rejects_bad_placements(self):
        for rows, reason in [
            ([['nightstand', 7200, 3900, 'left']], 'outside the room'),
            ([['nightstand', 700, 1600, 'left']], 'overlaps sofa'),
            ([['nightstand', 4400, 1550, 'left']], 'door approach'),
            ([['armchair', 3200, 1600, 'left']]*2, 'overlaps armchair'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.helper['propose'](STARTER, {'Living room': rows}, STARTER.parent)
