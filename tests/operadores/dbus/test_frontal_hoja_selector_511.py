"""#511 (dirección): en «Ir», al abrir el desplegable de la hora o el de «Opciones», la hoja estaba a media altura y la barra de pestañas tapaba
casi toda la lista. Ahora la hoja sube entera mientras hay un desplegable abierto y vuelve a su altura al cerrarlo; el desplegable se mantiene
a la vista aunque llegue un plan nuevo. «Llegar a las…» propone dentro de una hora, redondeada al cuarto, y los campos de origen y destino no
pasan el corrector. Lo que se ve, en el humo (`comprobar_opciones_503`, también a 360×640 con Texto grande)."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
globalThis.t = (x) => x;
const v = await import(process.argv[2] + '/viaje.js');
const d = (fecha, hora) => v.llegadaPorDefecto({ fecha, hora });
console.log(JSON.stringify([d('2026-12-21', '09:28'), d('2026-12-21', '09:00'), d('2026-12-21', '09:01'), d('2026-12-21', '23:50'), d('2026-12-31', '23:10')]));
process.exit(0);
"""


class TestHojaSelector511(unittest.TestCase):
    def test_llegada_propone_dentro_de_una_hora_redondeada(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), [
            {'fecha': '2026-12-21', 'hora': '10:30'}, {'fecha': '2026-12-21', 'hora': '10:00'}, {'fecha': '2026-12-21', 'hora': '10:15'},
            {'fecha': '2026-12-22', 'hora': '01:00'}, {'fecha': '2027-01-01', 'hora': '00:15'}])
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertIn("if (v.cuando === 'llegada' && antes !== 'llegada') v.eleccion = llegadaPorDefecto(ahoraEn());", js)

    def test_con_un_desplegable_abierto_la_hoja_sube_entera_y_luego_vuelve(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.hoja-buses\.viajando\[data-abierta="true"\]:has\(#adv-hora-menu\[open\], #adv-ruta-menu\[open\]\) '
                              r'\{ height: calc\(100% - 8px\); max-height: calc\(100% - 8px\); \}')
        # al cerrarse, deja de aplicar: las clases de la altura de antes (mitad, baja) no se tocan
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertIn("[menu, $p('#adv-ruta-menu')].forEach((d) => d.addEventListener('toggle', () => aLaVista(d)));", js)
        self.assertRegex(js, r"const aLaPrimera = \(\) => \{ const d = \[menu, \$p\('#adv-ruta-menu'\)\]\.find\(\(x\) => x\.open\);")
        self.assertNotRegex(js[js.index('const aLaVista'):js.index('const aLaVista') + 400], r"classList\.(remove|add)\('mitad'")

    def test_origen_y_destino_sin_corrector(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        for campo in ('adv-desde', 'adv-hasta'):
            etiqueta = re.search(rf'<input id="{campo}"[^>]*>', html).group(0)
            for a in ('spellcheck="false"', 'autocorrect="off"', 'autocapitalize="off"'):
                self.assertIn(a, etiqueta, (campo, a))


if __name__ == '__main__':
    unittest.main()
