"""Favoritos en el ordenador: la pestaña vacía decía «Se guardan solo en este móvil» también en un ordenador, y los avisos
de error «No se pudo guardar … en este móvil». Lo guardado vive en el dispositivo (el navegador o la app), sea móvil u
ordenador: se dice «en este dispositivo», en las tres lenguas. Se pinta de verdad con favoritos.js en Node."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs'), url = await import('node:url');
const [dir, idioma] = process.argv.slice(2);
globalThis.localStorage = { getItem: (k) => (k === 'plataforma.idioma' ? idioma : null), setItem() {} };
Object.defineProperty(globalThis, 'navigator', { value: { languages: [idioma] }, configurable: true });
globalThis.document = { documentElement: { dataset: {}, classList: { add() {} } } };
for (const f of ['i18n-eu.js', 'i18n-en.js', 'i18n.js'].filter((f) => fs.existsSync(dir + '/' + f)))
  vm.runInThisContext(fs.readFileSync(dir + '/' + f, 'utf8') + '\n;if (typeof t === "function") Object.assign(globalThis, { t });', { filename: f });
const f = await import(url.pathToFileURL(dir + '/favoritos.js'));
const avisos = ['parada', 'línea'].map((x) => t(`No se pudo guardar la ${x} en este dispositivo`));
console.log(JSON.stringify({ vacio: f.htmlVacioTodo(), avisos }));
"""

MOVIL = re.compile(r'móvil|phone|mugikor', re.I)
DISPOSITIVO = {'es': 'dispositivo', 'eu': 'gailu', 'en': 'device'}


def pintar(test, idioma):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL), idioma], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestFavoritosEnCualquierDispositivo(unittest.TestCase):
    def test_favoritos_vacio_y_avisos_no_dicen_movil(self):
        for lengua in ('es', 'eu', 'en'):
            with self.subTest(lengua=lengua):
                r = pintar(self, lengua)
                for texto in [r['vacio'], *r['avisos']]:
                    self.assertNotRegex(texto, MOVIL, f'{lengua}: en un ordenador no es «este móvil»')
                    self.assertIn(DISPOSITIVO[lengua], texto.lower(), f'{lengua}: «este dispositivo», traducido')

    def test_ningun_aviso_de_guardar_dice_movil(self):
        for nombre in ('favoritos.js', 'favoritas.js', 'tusparadas.js'):
            codigo = (FRONTAL / nombre).read_text(encoding='utf-8')
            for texto in re.findall(r"t\('([^']*)'", codigo):
                self.assertNotRegex(texto, MOVIL, f'{nombre}: «{texto}»')


if __name__ == '__main__':
    unittest.main()
