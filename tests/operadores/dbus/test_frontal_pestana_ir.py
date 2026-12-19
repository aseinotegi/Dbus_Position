"""Decisión del director (19/12/2026): la pestaña «Cerca» pasa a llamarse «Ir» (euskera «Joan», inglés «Go»). El contenido no cambia: arriba
siguen las paradas y salidas de al lado, y los textos interiores sobre lo cercano se quedan como están."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n') + '\nglobalThis.__d = { eu: EU, en: EN };', ctx);
console.log(JSON.stringify({ eu: ctx.__d.eu['Ir'] ?? null, en: ctx.__d.en['Ir'] ?? null }));
"""


class TestPestanaIr(unittest.TestCase):
    def test_la_pestana_se_llama_ir_joan_go(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        boton = re.search(r'<button class="pestana-app" data-vista="cerca".*?</button>', html, re.S).group(0)
        self.assertEqual(re.search(r'<span>(.*?)</span>', boton).group(1), 'Ir')
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {'eu': 'Joan', 'en': 'Go'})


if __name__ == '__main__':
    unittest.main()
