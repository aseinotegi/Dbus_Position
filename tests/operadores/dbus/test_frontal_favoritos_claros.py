"""#415 (punto 6 del repaso del probador) y #446: en Favoritos no se entendía qué hacían «En el mapa» ni «⤢» (un icono sin
texto). Las dos opciones de cada línea llevan texto visible y una casilla que se marca, con una nota que dice qué hace cada
una, y el nombre para el lector de pantalla contiene el texto que se ve (WCAG 2.5.3). Y, por decisión del director, «Pulsa
la ★» en lugar de «Toca la ★»: también se usa con ratón. En castellano, euskera e inglés."""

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
const [dir, idioma] = process.argv.slice(2);
globalThis.localStorage = { getItem: (k) => (k === 'plataforma.idioma' ? idioma : null), setItem() {} };
Object.defineProperty(globalThis, 'navigator', { value: { languages: [idioma] }, configurable: true });
globalThis.document = { documentElement: { dataset: {}, classList: { add() {} } } };
for (const f of ['i18n-eu.js', 'i18n-en.js', 'i18n.js'])
  vm.runInThisContext(fs.readFileSync(dir + '/' + f, 'utf8') + '\n;if (typeof t === "function") Object.assign(globalThis, { t });', { filename: f });
const claves = JSON.parse(process.argv[4]);
console.log(JSON.stringify(Object.fromEntries(claves.map((k) => [k, t(k, { l: '29' })]))));
"""

CLAVES = ['En el mapa', 'Línea {l} en el mapa', 'Recorrido completo', 'Recorrido completo de la línea {l}',
          'Marca «En el mapa» para ver solo esas líneas; sin ninguna, el mapa lo enseña todo. «Recorrido completo» añade todas sus paradas y autobuses.',
          'Pulsa la ★ en una parada para tenerla aquí.', 'Pulsa la ★ en la ficha de una línea para tenerla aquí.',
          'Pulsa la ★ de una parada o de una línea para tenerlas siempre a mano. Se guardan solo en este dispositivo.']
PULSA = {'es': 'Pulsa', 'eu': 'Sakatu', 'en': 'Press'}


def traducir(test, idioma):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL), idioma, json.dumps(CLAVES)], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestFavoritosQueSeEntienden415(unittest.TestCase):
    def test_las_dos_opciones_de_cada_linea_tienen_texto_visible_y_casilla(self):
        js = (FRONTAL / 'favoritas.js').read_text(encoding='utf-8')
        self.assertIn('<div class="tl-opciones">', js, 'las dos opciones, en su propia fila bajo la cabecera')
        opciones = js.split('<div class="tl-opciones">')[1].split('</div>')[0]
        mapa = re.search(r'<button class="tl-mapa"[^>]*>(.*?)</button>', opciones).group(1)
        completo = re.search(r'<button class="tl-completo"[^>]*>(.*?)</button>', opciones).group(1)
        self.assertEqual(mapa, "${CASILLA}${t('En el mapa')}")
        self.assertEqual(completo, "${CASILLA}${t('Recorrido completo')}", 'el ⤢ solo, sin texto, no se entendía')
        self.assertIn("""const CASILLA = '<span class="tl-casilla" aria-hidden="true"></span>'""", js)
        self.assertNotIn('⤢</button>', js)
        self.assertNotIn('title=', opciones, 'nada que solo se vea al pasar el ratón')

    def test_la_casilla_se_marca_con_aria_pressed_y_las_opciones_se_tocan_bien(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('[aria-pressed="true"] > .tl-casilla::after', css, 'marcada, con su ✓ dibujada')
        regla = re.search(r'\.tl-mapa, \.tl-completo \{([^}]*)\}', css).group(1)
        self.assertIn('min-height: 44px', regla, 'tamaño táctil')
        self.assertIn('width: 44px; height: 44px', re.search(r'\.tl-quitar \{([^}]*)\}', css).group(1))

    def test_en_cada_lengua_el_nombre_contiene_lo_que_se_ve_y_la_nota_explica_las_dos(self):
        for idioma in ('es', 'eu', 'en'):
            with self.subTest(idioma=idioma):
                t = traducir(self, idioma)
                if idioma != 'es':
                    for clave in CLAVES:
                        self.assertNotEqual(t[clave], clave, f'{idioma}: «{clave}» sin traducir')
                self.assertIn(t['En el mapa'].lower(), t['Línea {l} en el mapa'].lower())
                self.assertIn(t['Recorrido completo'].lower(), t['Recorrido completo de la línea {l}'].lower())
                self.assertIn('29', t['Recorrido completo de la línea {l}'])
                nota = t[CLAVES[4]]
                self.assertIn(t['En el mapa'], nota, f'{idioma}: la nota nombra «En el mapa» como se ve')
                self.assertIn(t['Recorrido completo'], nota, f'{idioma}: y «Recorrido completo»')

    def test_pulsa_la_estrella_en_las_tres_lenguas_y_nunca_toca(self):
        for idioma in ('es', 'eu', 'en'):
            with self.subTest(idioma=idioma):
                t = traducir(self, idioma)
                for clave in CLAVES[5:]:
                    self.assertTrue(t[clave].startswith(PULSA[idioma]), f'{idioma}: «{t[clave]}»')
        for f in FRONTAL.glob('*.js'):
            self.assertNotRegex(f.read_text(encoding='utf-8'), r'Toca la ★|Ukitu[^\']*★|Tap[^\']*★', f.name)


if __name__ == '__main__':
    unittest.main()
