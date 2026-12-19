"""#306 (propuesta del probador de #440): con el teclado, el mapa dice cómo moverse por él.

Solo reciben el foco las marcas que se ven enteras; las demás se alcanzan moviendo el mapa con las flechas y acercándolo con +. Pero nada lo
decía: a 360 px y zoom 14 todas las pilas podían quedar fuera del orden y el Tab saltaba del mapa a la barra sin que la persona supiera por
qué. Google Maps, con el foco en el mapa, lo anuncia. Aquí, un texto que solo se ve con el foco del teclado en el mapa (con toques, no) y
que el lector de pantalla lee como descripción del mapa, en castellano, euskera e inglés.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

DICCIONARIOS = r"""
const fs = require('fs'), vm = require('vm');
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(process.argv[2] + '/' + f, 'utf8')).join('\n') + '\nthis.__d = { eu: EU, en: EN };', ctx);
console.log(JSON.stringify(ctx.__d));
"""


class TestAyudaDelTecladoEnElMapa(unittest.TestCase):
    def test_con_el_foco_en_el_mapa_dice_como_moverse_en_las_tres_lenguas(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        mapa = re.search(r'<div id="mapa"[^>]*>', html)
        self.assertIsNotNone(mapa)
        ref = re.search(r'aria-describedby="([^"]+)"', mapa.group(0))
        self.assertIsNotNone(ref, f'el mapa no tiene descripción para el lector de pantalla: {mapa.group(0)}')
        # #471: la frase larga (la descripción) va en un span de la ayuda; en el móvil se ve otra, corta
        ayuda = re.search(rf'<p [^>]*>\s*<span [^>]*id="{ref.group(1)}"[^>]*>([^<]+)</span>', html[mapa.end():])
        self.assertIsNotNone(ayuda, 'la ayuda va justo después del mapa (el CSS la enseña con «#mapa:focus-visible ~»)')
        self.assertIn('aria-hidden="true"', ayuda.group(0), 'el lector ya la lee como descripción del mapa: no dos veces')
        texto = ayuda.group(1).strip()
        self.assertIn('flechas', texto.lower())
        self.assertIn('+', texto)

        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'dic.cjs'
            guion.write_text(DICCIONARIOS, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        dic = json.loads(r.stdout)
        for lengua in ('eu', 'en'):
            self.assertTrue(dic[lengua].get(texto) and dic[lengua][texto] != texto, f'sin traducir al {lengua}: {texto}')
            self.assertIn('+', dic[lengua][texto])

        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        clase = re.search(r'class="([^"]+)"', ayuda.group(0)).group(1)
        base = re.search(rf'\.{clase}\s*\{{([^}}]*)\}}', css)
        self.assertIsNotNone(base)
        self.assertIn('display: none', base.group(1), 'con toques o con el foco en otra parte, no se ve')
        self.assertRegex(css, rf'#mapa:focus-visible:not\(\[data-puntero\]\)\s*~\s*\.{clase}\s*\{{\s*display:\s*block', 'solo con el foco del teclado en el mapa')


if __name__ == '__main__':
    unittest.main()
