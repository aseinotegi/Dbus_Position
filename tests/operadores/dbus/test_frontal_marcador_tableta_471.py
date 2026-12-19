"""#471 (revisor de #469): entre 601 y 899 px (tableta en vertical), el marcador plegado de la repetición ocupaba menos del 60 % del ancho
(min(360 px, 100 % − 90 px)), margenesTapados no lo contaba como algo que tapa y podía quedar encima del bus seguido. Ahora, plegado, ocupa
el 75 % del ancho en ese tramo, como en el móvil, y cuenta."""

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
const { margenesTapados } = await import(url.pathToFileURL(process.argv[2] + '/centrar.js'));
const caja = { top: 0, left: 0, right: 768, bottom: 1000, width: 768, height: 1000 };
const ancho = Number(process.argv[3]);
const marcador = { top: 96, left: 10, right: 10 + ancho, bottom: 140, width: ancho, height: 44 };
console.log(JSON.stringify(margenesTapados(caja, [marcador])));
"""


def ancho_plegado_768(css):
    """El ancho del marcador plegado a 768 px según estilo.css: la última regla que aplique en ese ancho."""
    ancho = 360                                               # min(360px, 100% − 90px) a 768 px
    for m in re.finditer(r'@media \(min-width: (\d+)px\) and \(max-width: (\d+)px\) \{ \.marcador:not\(\[open\]\) \{ width: (\d+)%; \} \}', css):
        if int(m.group(1)) <= 768 <= int(m.group(2)):
            ancho = round(768 * int(m.group(3)) / 100)
    return ancho


class TestMarcadorTableta471(unittest.TestCase):
    def test_a_768_el_marcador_plegado_cuenta_como_lo_que_tapa(self):
        ancho = ancho_plegado_768((FRONTAL / 'estilo.css').read_text(encoding='utf-8'))
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(f), str(FRONTAL), str(ancho)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        m = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(m['arriba'], 140, f'el marcador de {ancho} px a 768 debe contar por arriba ({m})')


if __name__ == '__main__':
    unittest.main()
