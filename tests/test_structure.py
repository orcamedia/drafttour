"""Columns, surrounds, cladding and the surroundings: a mistake in a plan is said in words, and Studio agrees with the build."""
import copy
import unittest
from pathlib import Path

import yaml

from drafttour import model, web

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'projects/_starter/plan.yaml'
RAW = yaml.safe_load(PLAN.read_text(encoding='utf-8'))


def plan(**o): return model.parse(copy.deepcopy(RAW) | o, PLAN)


class Structure(unittest.TestCase):
    def test_what_a_plan_may_say(self):
        m = plan(columns=[[2500, 3000, 300], [3500, 3000, 300, 500]], hoods=[dict(at=[500, -200, 1900, 150])], cladding=[[[0, 0], [600, 0], [600, 40]]],
                 context=dict(lines=[[-900, 0, -900, 5000]], rects=[[9000, 0, 9500, 900]], arcs=[[0, -900, 700, 0, 90]]))
        self.assertEqual(m.columns, [[2500, 3000, 300, 300], [3500, 3000, 300, 500]])
        self.assertEqual(web.data(m)['hoods'], [dict(at=[500, -200, 1900, 150], sill=250, head=2400)])
        self.assertEqual((len(m.cladding), len(m.context.lines), len(m.context.rects), len(m.context.arcs)), (1, 1, 1, 1))
        self.assertEqual(plan(cladding=None, context=None).cladding, [])

    def test_what_is_wrong_is_said(self):
        for o, words in ((dict(hoods=[dict(at=[0, 0, 900, 150], sill=2000, head=900)]), 'must be above sill'), (dict(cladding=[[[0, 0], [600, 0]]]), 'three or more points'), (dict(cladding=[[[0, 0], [600, 0], [600]]]), 'point 3'),
                         (dict(cladding='wood'), 'list of shapes'), (dict(context=dict(lines=[[0, 0, 1]])), 'context.lines 1'), (dict(context=dict(arcs=[[0, 0, 500, 0]])), 'context.arcs 1'), (dict(context=dict(rects=5)), 'context.rects')):
            with self.subTest(words=words), self.assertRaisesRegex(model.PlanError, words): plan(**o)


if __name__ == '__main__': unittest.main()
