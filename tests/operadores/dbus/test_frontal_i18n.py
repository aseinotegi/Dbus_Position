"""Catálogo de textos partido: i18n.js estaba a 399 de 400 líneas y frenaba cualquier texto nuevo. Ahora el motor (i18n.js) va
aparte de sus diccionarios, uno por lengua (i18n-eu.js, i18n-en.js), sin cambiar el comportamiento: index.html los carga como
scripts clásicos antes que el motor, que los usa como `DICCIONARIOS`. Las pruebas de claves de test_frontal.py leen los tres."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'
DICCIONARIOS = {'eu': 'i18n-eu.js', 'en': 'i18n-en.js'}

# Los tres ficheros, en el orden de index.html, en un contexto con lo mínimo del navegador (como el arnés de #400)
ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const [dir, idioma, ...ficheros] = process.argv.slice(2);
const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? idioma : null), setItem() {} },
  navigator: { languages: [idioma] }, document: { documentElement: { dataset: {}, classList: { add() {} } } } };
ctx.globalThis = ctx;
vm.createContext(ctx);
let error = null;
try {
  for (const f of ficheros) vm.runInContext(fs.readFileSync(dir + '/' + f, 'utf8'), ctx, { filename: f });
  vm.runInContext("globalThis.__r = { mapa: t('Mapa'), lineas: tn(3, '1 aviso', '{n} avisos'), idioma, n: Object.keys(DICCIONARIOS.eu).length + Object.keys(DICCIONARIOS.en).length };", ctx);
} catch (e) { error = String(e).slice(0, 200); }
console.log(JSON.stringify({ ...(ctx.__r || {}), error }));
"""


def ejecutar(test, idioma, *ficheros):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL), idioma, *ficheros], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestCatalogoPartido(unittest.TestCase):
    def test_cada_lengua_en_su_fichero_y_el_motor_aparte(self):
        motor = (FRONTAL / 'i18n.js').read_text(encoding='utf-8')
        for lengua, nombre in DICCIONARIOS.items():
            self.assertTrue((FRONTAL / nombre).is_file(), f'{nombre}: el diccionario de «{lengua}» en su fichero')
            texto = (FRONTAL / nombre).read_text(encoding='utf-8')
            self.assertEqual(len(re.findall(r'^const (\w+) = \{', texto, re.M)), 1, f'{nombre}: un solo diccionario')
            self.assertIn(f'const {lengua.upper()} = {{', texto)
            self.assertNotIn(f'const {lengua.upper()} = {{', motor, 'el motor ya no lleva diccionarios')
            self.assertLess(len(texto.splitlines()), 400, f'{nombre}: bajo el tope de líneas, con sitio para crecer')
        self.assertLess(len(motor.splitlines()), 120, 'i18n.js, solo el motor')
        self.assertIn('const DICCIONARIOS = { eu: EU, en: EN };', motor)

    def test_index_carga_los_diccionarios_antes_que_el_motor(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        orden = [html.find(f'<script src="{f}"></script>') for f in ('i18n-eu.js', 'i18n-en.js', 'i18n.js')]
        self.assertTrue(all(i >= 0 for i in orden), orden)
        self.assertEqual(orden, sorted(orden), 'euskera, inglés y después el motor')
        self.assertLess(orden[-1], html.index('<script type="module" src="app.js"></script>'))

    def test_se_comporta_igual_en_cada_lengua(self):
        for f in DICCIONARIOS.values():
            self.assertTrue((FRONTAL / f).is_file(), f)
        orden = ('i18n-eu.js', 'i18n-en.js', 'i18n.js')
        r = {l: ejecutar(self, l, *orden) for l in ('es', 'eu', 'en')}
        self.assertEqual({l: (x['error'], x['idioma'], x['mapa'], x['lineas']) for l, x in r.items()},
                         {'es': (None, 'es', 'Mapa', '3 avisos'), 'eu': (None, 'eu', 'Mapa', '3 ohar'), 'en': (None, 'en', 'Map', '3 alerts')})
        self.assertGreater(r['es']['n'], 700, 'los dos diccionarios enteros (377 claves cada uno al partirlo)')
        self.assertIn('EU is not defined', ejecutar(self, 'eu', 'i18n.js')['error'], 'sin los diccionarios delante, el motor no arranca')

    def test_cada_diccionario_lleva_su_huella_de_version(self):
        # La caché de Cloudflare no debe mezclar un diccionario viejo con el motor nuevo (R1, #117): el servidor pone ?v=<huella> a
        # todo .js del frontal que nombre index.html, también a estos
        for f in DICCIONARIOS.values():
            self.assertTrue((FRONTAL / f).is_file(), f)
        from operadores.dbus.backend.mapa.servidor import pagina_con_versiones
        html = pagina_con_versiones(FRONTAL, version='x').decode('utf-8')
        for f in ('i18n-eu.js', 'i18n-en.js', 'i18n.js'):
            self.assertRegex(html, rf'<script src="{re.escape(f)}\?v=[0-9a-f]{{12}}"></script>', f)


if __name__ == '__main__':
    unittest.main()
