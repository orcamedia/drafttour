"""The door for AI assistants: what it says over the pipe, what its tools do with a project, and what they may not do."""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image

from drafttour import cad, mcp, model, places, workspace

ROOT = Path(__file__).resolve().parents[1]
NOW = {'_meta': {mcp.META + 'protocolVersion': mcp.NEW[0], mcp.META + 'clientCapabilities': {}}}


class Assistant(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.own = Path(self.folder.name) / 'projects'; self.shelf = places.Shelf(self.own, ROOT / 'projects')
        self.said = []; self.server = mcp.Server(self.shelf, lambda line: self.said.append(json.loads(line))); self.addCleanup(self.server.close)

    def ask(self, method, key=1, **params):
        before = len(self.said)
        self.server.hear(json.dumps(dict(jsonrpc='2.0', id=key, method=method, params=params)))
        self.server.work.submit(lambda: None).result()
        self.assertEqual(len(self.said), before + 1); self.assertEqual(self.said[-1]['id'], key)
        return self.said[-1]

    def call(self, name, /, **given):
        r = self.ask('tools/call', name=name, arguments=given)['result']
        return r['isError'], '\n'.join(q['text'] for q in r['content'] if q['type'] == 'text')

    def good(self, name, /, **given):
        bad, text = self.call(name, **given); self.assertFalse(bad, text); return text

    def wrong(self, words, name, /, **given):
        bad, text = self.call(name, **given); self.assertTrue(bad, text); self.assertIn(words, text)
        if not any(self.folder.name in str(v) for v in given.values()): self.assertNotIn(self.folder.name, text)

    def version(self, project):
        return self.good('read_plan', project=project).split()[1]


class Protocol(Assistant):
    def test_the_new_way(self):
        r = self.ask('server/discover', **NOW)['result']
        self.assertEqual((r['resultType'], r['supportedVersions'][0], r['cacheScope'], r['capabilities']), ('complete', '2026-07-28', 'public', {'tools': {}}))
        self.assertEqual(r['_meta'][mcp.META + 'serverInfo']['name'], 'drafttour')
        self.assertEqual((self.ask('tools/list', **NOW)['result']['resultType'], self.ask('tools/call', name='projects', **NOW)['result']['resultType']), ('complete', 'complete'))
        e = self.ask('tools/list', _meta={mcp.META + 'protocolVersion': '1900-01-01'})['error']
        self.assertEqual((e['code'], e['data']['requested'], e['data']['supported'][0]), (-32022, '1900-01-01', '2026-07-28'))

    def test_the_way_before(self):
        for asked, given in (('2025-06-18', '2025-06-18'), ('2030-01-01', '2025-11-25'), (None, '2025-11-25')):
            r = self.ask('initialize', protocolVersion=asked, capabilities={}, clientInfo=dict(name='x', version='1'))['result']
            self.assertEqual((r['protocolVersion'], r['serverInfo']['name']), (given, 'drafttour'))
        self.server.hear(json.dumps(dict(jsonrpc='2.0', method='notifications/initialized'))); self.assertEqual(len(self.said), 3)
        self.assertEqual(self.ask('ping')['result'], {}); self.assertNotIn('resultType', self.ask('tools/list')['result'])

    def test_what_is_no_request(self):
        for line, code in (('{', -32700), ('[1]', -32600), ('{"id": 1}', -32600), ('{"id": {}, "method": "ping"}', -32600), ('{"id": 1, "method": "ping", "params": []}', -32600)):
            self.server.hear(line); self.assertEqual((self.said[-1]['id'], self.said[-1]['error']['code']), (None, code), line)
        self.assertEqual((self.ask('resources/list')['error']['code'], self.ask('tools/call', name='erase')['error']['code']), (-32601, -32602))

    def test_called_off(self):
        """An answer that nobody waits for is not sent, and a fault in a tool does not end the server."""
        go = threading.Event()
        with patch.object(self.server.tools, 'projects', lambda: go.wait(20) and 'done'):
            for key in (1, 2): self.server.hear(json.dumps(dict(jsonrpc='2.0', id=key, method='tools/call', params=dict(name='projects'))))
            self.server.hear(json.dumps(dict(jsonrpc='2.0', method='notifications/cancelled', params=dict(requestId=1)))); go.set()
            self.server.work.submit(lambda: None).result()
        self.assertEqual([q['id'] for q in self.said], [2])
        with patch.object(self.server.tools, 'projects', lambda: 1 / 0), patch('sys.stderr', io.StringIO()): self.assertEqual(self.ask('tools/call', name='projects')['error']['code'], -32603)
        self.good('projects')

    def test_the_list_of_tools(self):
        for t in mcp.TOOLS:
            self.assertRegex(t['name'], '^[a-z_]+$'); self.assertTrue(callable(getattr(mcp.Tools, t['name']))); self.assertLess(len(t['description']), 400)
            self.assertLessEqual({*t['inputSchema']['required']}, {*t['inputSchema']['properties']})
        self.assertEqual([t['name'] for t in mcp.TOOLS if not t['annotations']['readOnlyHint']], ['new_project', 'change_plan', 'build'])
        readme = (ROOT / 'README.md').read_text(encoding='utf-8').split('### Connect an AI assistant')[1].split('\n**To let')[0]
        for t in mcp.TOOLS: self.assertIn(f'`{t["name"]}`', readme)

    def test_over_the_pipe(self):
        """As an assistant's app starts it. Only messages come out of the pipe."""
        lines = [dict(jsonrpc='2.0', id=1, method='server/discover', params=NOW), dict(jsonrpc='2.0', id='zwei', method='tools/call', params=dict(name='new_project', arguments=dict(name='Café Žižka')))]
        r = subprocess.run([sys.executable, 'build.py', '--mcp', '--projects', str(self.own)], cwd=ROOT, input=''.join(json.dumps(q, ensure_ascii=False) + '\n' for q in lines).encode(), capture_output=True, timeout=120, env={**os.environ, 'DRAFTTOUR_OFF': 'download'})
        out = [json.loads(line) for line in r.stdout.decode('utf-8').splitlines()]
        self.assertEqual((r.returncode, [q['id'] for q in out], out[1]['result']['isError']), (0, [1, 'zwei'], False), r.stderr[-800:])
        self.assertIn('Café Žižka', next(self.own.glob('*/plan.yaml')).read_text(encoding='utf-8'))


class Projects(Assistant):
    def test_start_read_and_change(self):
        self.assertIn('Started the project home.', self.good('new_project', name='Home')); self.assertIn('home: Home', self.good('projects'))
        seen = self.version('home'); self.assertIn('ceiling: 2700', self.good('read_plan', project='home', part='ceiling')); self.assertIn('walls: ', self.good('read_plan', project='home', part='nothing'))
        text = self.good('change_plan', project='home', version=seen, edits=[dict(old='ceiling: 2700', new='ceiling: 2900'), dict(old='ceiling: 2900', new='ceiling: 3000')])
        self.assertIn('Saved.', text); self.assertIn(self.version('home'), text); self.assertEqual(model.load(self.own / 'home/plan.yaml').ceiling, 3000)
        self.assertIn('2700', next((self.own / 'home/backups').glob('*.yaml')).read_text(encoding='utf-8'))
        self.wrong('not the one you read', 'change_plan', project='home', version=seen, edits=[dict(old='ceiling: 3000', new='ceiling: 2500')])

    def test_a_wrong_change_is_not_saved(self):
        self.good('new_project', name='Home'); file = self.own / 'home/plan.yaml'; before, seen = file.read_bytes(), self.version('home')
        edit = lambda old, new: dict(project='home', version=seen, edits=[dict(old=old, new=new)])
        self.wrong('0 times', 'change_plan', **edit('ceiling: 1', 'x')); self.wrong('times', 'change_plan', **edit('0', 'x')); self.wrong('times', 'change_plan', **edit('', 'x'))
        self.wrong('Nothing was changed', 'change_plan', **edit('ceiling: 2700', 'ceiling: high')); self.wrong('Nothing was changed', 'change_plan', **edit('ceiling: 2700', 'ceiling: ['))
        self.wrong('line', 'new_project', name='X', plan='walls: [')
        self.wrong('Give edits', 'change_plan', project='home', version=seen)
        self.assertEqual(file.read_bytes(), before); self.assertFalse((self.own / 'home/backups').exists())

    def test_what_it_cannot_reach(self):
        self.good('new_project', name='Home'); outside = Path(self.folder.name) / 'secret'; outside.mkdir(); (outside / 'plan.yaml').write_text(workspace.EMPTY, encoding='utf-8')
        for name in ('../secret', str(outside), '..', '', 'nothing'): self.wrong('There is no project', 'read_plan', project=name)
        for name in ('change_plan', 'build'): self.wrong('example', name, project='_starter', **(dict(version='x', plan='a: 1') if name == 'change_plan' else {}))
        self.wrong('full path of a DXF', 'new_project', name='X', drawing=str(outside / 'plan.yaml')); self.assertEqual(len(list(self.own.glob('*/plan.yaml'))), 1)

    def test_copy_and_drawing(self):
        self.good('new_project', name='Mine', copy_of='_starter'); self.assertTrue((self.own / 'mine/plan.yaml').is_file())
        cad.draw(model.load(ROOT / 'projects/_starter/plan.yaml'), Path(self.folder.name), 'sheet')
        self.assertIn('Compare it with the drawing', self.good('new_project', name='Drawn', drawing=self.folder.name + '/sheet.dxf')); self.assertGreater(len(model.load(self.own / 'drawn/plan.yaml').rooms), 1)
        self.wrong('scale', 'new_project', name='X', drawing=str(Path(self.write('a.pdf')))); self.wrong('Give one of', 'new_project', name='X', plan='a: 1', copy_of='mine')

    def write(self, name):
        file = Path(self.folder.name) / name; file.write_bytes(b'%PDF-'); return file

    def test_arguments(self):
        for given, words in ((dict(), 'needs project'), (dict(project=3), 'has to be a string'), (dict(project='a', colour='red'), 'cannot have colour')): self.wrong(words, 'read_plan', **given)
        for views in ([], ['outside'] * 7, [3], [dict(stand=[1, 2])], [dict(stand=[1, 'a'], look=[1, 2])], [dict(stand=[1, 2], look=[float('inf'), 2])]): self.assertTrue(self.call('picture', project='_starter', views=views)[0], views)
        self.wrong('Floors are 1 to 1', 'picture', project='_starter', views=[dict(stand=[1, 2], look=[3, 4], floor=2)]); self.wrong('no outside', 'picture', project='_starter', views=['outside'])

    def test_guide_and_furniture(self):
        text = self.good('guide'); self.assertIn('\ndesign/kitchen\n', text); self.assertIn('\nCurved walls\n', text)
        self.assertIn('# Kitchens', self.good('guide', topic='design/kitchen')); self.assertIn('bow: 900', self.good('guide', topic='curved walls'))
        self.assertIn('Several chapters fit', self.good('guide', topic='windows')); self.assertIn('Nothing is called', self.good('guide', topic='xylophone'))
        for t in ('start', 'outside roof garden'): self.assertLess(len(self.good('guide', topic=t)), mcp.MOST + 200)
        rows = self.good('find_models', words='loveseat', type='sofa'); self.assertIn('birch_loveseat: sofa, 1472 wide, 870 deep, 833 high', rows); self.assertIn('Types: ', self.good('find_models', words='xylophone'))

    def test_check_picture_and_build(self):
        text = self.good('check_plan', project='_starter'); self.assertRegex(text, '(?m)^(problem|better|check): '); self.assertIn('Not measured', text)
        r = self.ask('tools/call', name='picture', arguments=dict(project='reef-house', views=['floor plan', 'site plan']))['result']['content']
        self.assertEqual([q['type'] for q in r], ['text', 'image'] * 3); self.assertEqual(Image.open(io.BytesIO(base64.b64decode(r[1]['data']))).width, 1400)
        self.good('new_project', name='Home'); text = self.good('build', project='home'); self.assertIn('home-tour.html', text); self.assertTrue((self.own / 'home/output/home-tour.html').is_file())


if __name__ == '__main__':
    unittest.main()
