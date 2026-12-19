"""Q17 (lanzamiento): Privacidad dice que la ubicación «se envía redondeada a unos 10 m», pero el viaje mandaba 5 decimales (~1 m) desde
e3bf8ca, mientras Cerca manda 4. Ahora todo «lat,lon» que sale hacia /api/plan/planificar (tu posición, una parada guardada, un punto) va a
4 decimales (~11 m), como Cerca; los id de paradas y lugares van tal cual."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const url = await import('node:url');
globalThis.t = (x) => x;
const { consultaPlan } = await import(url.pathToFileURL(process.argv[2] + '/viaje.js'));
const m = { fecha: '2099-01-01', hora: '18:00' };
const q = (d, h) => Object.fromEntries(new URLSearchParams(consultaPlan(d, h, m)));
console.log(JSON.stringify({ gps: q('43.312345,-1.987654', '43.30471,-1.97372'), ids: q('43.3,-1.98', 'L1'), parada: q('dbus:123', '43.31235,-1.98000') }));
process.exit(0);
"""


class TestPlanRedondeo(unittest.TestCase):
    def test_el_viaje_manda_las_coordenadas_a_4_decimales_como_cerca(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((s['gps']['desde'], s['gps']['hasta']), ('43.3123,-1.9877', '43.3047,-1.9737'))
        self.assertEqual((s['ids']['desde'], s['ids']['hasta']), ('43.3,-1.98', 'L1'))
        self.assertEqual((s['parada']['desde'], s['parada']['hasta']), ('dbus:123', '43.3124,-1.98'))
        # y la única petición del viaje pasa por consultaPlan
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'/api/plan/planificar', js)), len(re.findall(r'/api/plan/planificar\?\$\{consultaPlan\(', js)))


if __name__ == '__main__':
    unittest.main()
