import base64
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from drafttour import model, packet, schedule, web

ROOT = Path(__file__).resolve().parents[1]


class ClientPacket(unittest.TestCase):
    def test_packet(self):
        m = model.load(ROOT/'tests/projects/reef-house/plan.yaml')
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            path = out/'client.html'
            path.write_bytes(packet.studio_page(m))
            page = path.read_text(encoding='utf-8')
            payload = json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>', page)[1])
            self.assertEqual(len(payload['floors']), 2)
            self.assertEqual([r['area'] for r in payload['rooms']], [r['area'] for r in schedule.rows(m)])
            for f, sheet in zip(m.floors, payload['floors']):
                self.assertEqual(sheet['title'], f.title)
                self.assertTrue(base64.b64decode(sheet['image'].split(',')[1]).startswith(b'\x89PNG'))
                self.assertTrue(base64.b64decode(sheet['pdf'].split(',')[1]).startswith(b'%PDF'))
                self.assertEqual(len(sheet['items']), len(f.items))
            self.assertIn('const PLAN=', payload['tour'])
            self.assertNotIn('<script src=', page)
            if shutil.which('node'):
                subprocess.run(['node', ROOT/'tests/packet.cjs', path], check=True, timeout=25)

    def test_same_room_name_on_two_floors(self):
        m = model.load(ROOT/'tests/projects/reef-house/plan.yaml')
        m.floors[1].rooms[2].name = 'Study'
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            Image.new('RGB', (10, 8)).save(out/'plan.png')
            (out/'plan.pdf').write_bytes(b'%PDF')
            (out/'tour.html').write_text('tour', encoding='utf-8')
            args = m, out/'client.html', out/'tour.html', [(out, 'plan')]*2
            with self.assertRaisesRegex(ValueError, 'Ground floor / Study'):
                packet.write(*args, [('Study', out/'plan.png')])
            packet.write(*args, [('First floor / Study', out/'plan.png')])
            page = (out/'client.html').read_text(encoding='utf-8')
            payload = json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>', page)[1])
            self.assertEqual(list(payload['images']), ['7'])
            self.assertEqual((payload['rooms'][7]['floor'], payload['rooms'][7]['room']), ('First floor', 'Study'))

    def test_floors_share_one_scale(self):
        m = model.load(ROOT/'tests/projects/reef-house/plan.yaml')
        with patch.object(packet.cad, 'fit', side_effect=[50, 100]), patch.object(packet.cad, 'draw') as draw, \
                patch.object(packet, 'write', side_effect=lambda m, dest, *rest, **more: dest.write_bytes(b'page')):
            packet.studio_page(m)
        self.assertEqual([c.args[3] for c in draw.call_args_list], [100, 100])

    def test_explicit_photos(self):
        m = model.load(ROOT/'projects/_starter/plan.yaml')
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            image = out/'plan.png'
            Image.new('RGB', (10, 8)).save(image)
            (out/'plan.pdf').write_bytes(b'%PDF')
            tour = out/'tour.html'
            web.write(m, tour)
            args = m, out/'client.html', tour, [(out, 'plan')]
            with self.assertRaisesRegex(ValueError, 'Unknown photo'):
                packet.write(*args, [('Missing', image)])
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                packet.write(*args, [('Bedroom', image)]*2)
            m.name = '</script><img src=x>'
            packet.write(*args, [('Bedroom', image)])
            page = (out/'client.html').read_text(encoding='utf-8')
            self.assertNotIn(m.name, page)
            place = [r.name for r in m.rooms].index('Bedroom')
            self.assertTrue(f'"images":{{"{place}":"data:image/jpeg;base64,' in page)
