"""#444 (dato de la dirección del 20/12): fuera el bloque «Cuánto acertamos» de Información (el título, el «8 de cada 10» y la línea
del GPS y el modelo), que vuelve a empezar por «Sobre el proyecto»; y en los textos de la app no van dos puntos, solo puntos y comas,
en castellano, euskera e inglés. No cuentan las horas («17:40»), las URL ni los marcadores ({hora})."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# Las claves (el castellano) y los valores de euskera e inglés, tal como los lee la app
VOLCAR = r"""
const fs = require('fs'), vm = require('vm'), dir = process.argv[1];
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n') + '\nglobalThis.__d = { eu: EU, en: EN };', ctx);
console.log(JSON.stringify(ctx.__d));
"""
# Lo que no es texto: horas, URL, correos y marcadores
NO_ES_TEXTO = re.compile(r'\d{1,2}:\d\d|https?://\S+|mailto:\S+|\{\w+\}')
SOBRE = {'es': 'Sobre el proyecto', 'eu': 'Proiektuari buruz', 'en': 'About the project'}
QUITADO = {'es': ('Cuánto acertamos', '8 de cada 10', 'aprendido de semanas'),
           'eu': ('Zenbat asmatzen dugu', '10etik 8', 'ikasitako eredu'),
           'en': ('How accurate we are', '8 out of 10', 'model trained on')}


def con_dos_puntos(textos):
    return [t for t in textos if ':' in NO_ES_TEXTO.sub('', t)]


def texto_visible(html):
    """Texto y atributos que se leen o se oyen (sin comentarios, scripts ni estilos)."""
    html = re.sub(r'<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>', '', html, flags=re.S)
    attrs = re.findall(r'\b(?:aria-label|title|placeholder|alt)="([^"]*)"', html)
    nodos = [t.strip() for t in re.findall(r'>([^<]+)<', html) if t.strip()]
    return attrs + nodos


class TestTextosSinDosPuntos444(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        assert node, 'hace falta Node (la CI de GitHub lo trae)'
        r = subprocess.run([node, '-e', VOLCAR, str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        assert r.returncode == 0, r.stderr[-2000:]
        cls.d = json.loads(r.stdout)
        cls.html = (FRONTAL / 'index.html').read_text(encoding='utf-8')

    def test_castellano_del_catalogo_sin_dos_puntos(self):
        self.assertEqual(con_dos_puntos(self.d['eu'].keys()), [])

    def test_castellano_de_los_modulos_sin_dos_puntos(self):
        # Lo que el JS pide a t(), tr() o tn() aunque no tenga traducción: sale en castellano
        textos = []
        for f in sorted(FRONTAL.glob('*.js')):
            textos += re.findall(r"\b(?:t|tr|tn)\((?:[^,()']*,\s*)?'((?:[^'\\]|\\.)*)'", f.read_text(encoding='utf-8'))
        self.assertGreater(len(textos), 200)
        self.assertEqual(con_dos_puntos(textos), [])

    def test_euskera_sin_dos_puntos(self):
        self.assertEqual(con_dos_puntos(self.d['eu'].values()), [])

    def test_ingles_sin_dos_puntos(self):
        self.assertEqual(con_dos_puntos(self.d['en'].values()), [])

    def test_la_pagina_sin_dos_puntos(self):
        # Las horas, las URL y los marcadores no cuentan; una frase con dos puntos, sí
        self.assertEqual(con_dos_puntos(['Sale a las 17:40', 'https://dbus.eus/', '{hora}', 'Datos: Open Data']), ['Datos: Open Data'])
        # index.html entero, también Información y sus tres lenguas
        self.assertEqual(con_dos_puntos(texto_visible(self.html)), [])


class TestInformacionSinPrecision444(unittest.TestCase):
    def setUp(self):
        self.info = (FRONTAL / 'index.html').read_text(encoding='utf-8').split('id="vista-info"')[1].split('</section>')[0]

    def comprobar(self, idioma):
        div = self.info.split(f'<div lang="{idioma}">')[1].split('</div>')[0]
        for texto in QUITADO[idioma]:
            self.assertNotIn(texto, div, f'{idioma}: fuera «{texto}»')
        self.assertTrue(div.lstrip().startswith(f'<h2>{SOBRE[idioma]}</h2>'), f'{idioma}: Información empieza por «{SOBRE[idioma]}»')

    def test_castellano_sin_el_bloque(self):
        self.comprobar('es')

    def test_euskera_sin_el_bloque(self):
        self.comprobar('eu')

    def test_ingles_sin_el_bloque(self):
        self.comprobar('en')

    def test_sin_clases_ni_estilos_del_bloque(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        for clase in ('info-cifra', 'info-como'):
            self.assertNotIn(clase, self.info + css, f'fuera .{clase}')


if __name__ == '__main__':
    unittest.main()
