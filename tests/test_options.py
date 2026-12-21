from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from drafttour import editor, model

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / 'projects/_starter/plan.yaml'


class Options(unittest.TestCase):
    def test_invalid_alternatives(self):
        plan = model.read_yaml(START.read_text(encoding='utf-8'))
        for label, other in [('a', plan), ('B', {}), ('', plan), ('B', dict(plan, design_options={}))]:
            options = dict(active='A', alternatives=[dict(label=label, plan=other)])
            with self.subTest(label=label), self.assertRaises(model.PlanError):
                model.parse(dict(plan, design_options=options), START)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for the editor')
    def test_design_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / 'editor.html'
            path = Path(folder) / 'plan.yaml'
            editor.write(model.load(START), page)
            command = ['node', ROOT/'tests/editor.cjs', page, 'options']
            draft = subprocess.check_output(command, text=True, timeout=45)
            path.write_text(draft, encoding='utf-8')
            current = model.load(path)
            self.assertEqual(len(current.items), len(current.alternatives[0].items)+1)
            editor.write(current, page)
            switched = subprocess.check_output(command+['reopen'], text=True, timeout=45)
            other = model.parse(model.read_yaml(switched), path)
            self.assertEqual(len(other.items), len(current.items)-1)
            self.assertEqual(len(other.alternatives[0].items), len(current.items))
