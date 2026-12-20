"""#331 (Premios, e2 multiplataforma): Información explica cómo instalar la app en iPhone y en Android sin tienda, añadiéndola a la
pantalla de inicio desde el navegador, en las tres lenguas. Lo que dice tiene que ser verdad: se abre «con su icono, como una app»
porque el manifiesto pide `standalone` y trae iconos, y el iPhone tiene su `apple-touch-icon`. No promete nada que no haya
(funcionar sin conexión, notificaciones, estar en las tiendas)."""

import json
import re
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# Desde iOS 26 Safari esconde Compartir en el menú ⋯ (probador de #417): el paso lo dice
TEXTOS = {
    'es': ('Cómo instalarla', 'Accesibilidad', ('En <b>iPhone o iPad</b> (Safari)', 'Compartir', 'si no lo ves, abre antes el menú ⋯', '«Añadir a pantalla de inicio»',
                                                'En <b>Android</b> (Chrome)', 'menú ⋮', '«Instalar aplicación»', 'con su icono, como una app')),
    'eu': ('Nola instalatu', 'Irisgarritasuna', ('<b>iPhone edo iPad</b> gailuan (Safari)', 'Partekatu', 'ez baduzu ikusten, ireki lehenik ⋯ menua', '«Gehitu hasierako pantailan»',
                                                 '<b>Android</b> gailuan (Chrome)', '⋮ menua', '«Instalatu aplikazioa»', 'bere ikonoarekin')),
    'en': ('How to install it', 'Accessibility', ('On <b>iPhone or iPad</b> (Safari)', 'Share', 'if you can’t see it, open the ⋯ menu first', '“Add to Home Screen”',
                                                  'On <b>Android</b> (Chrome)', '⋮ menu', '“Install app”', 'with its own icon, like an app')),
}
PROMESAS = re.compile(r'sin conexión|offline|konexiorik gabe|notificac|jakinarazpen|notification|Google Play|descarga|deskarga|download', re.I)


class TestComoInstalar331(unittest.TestCase):
    def setUp(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.html = html
        self.info = html.split('id="vista-info"')[1].split('</section>')[0]

    def test_pasos_de_iphone_y_android_en_tres_lenguas(self):
        for idioma, (titulo, siguiente, frases) in TEXTOS.items():
            div = self.info.split(f'<div lang="{idioma}">')[1].split('</div>')[0]
            self.assertIn(f'<h2>{titulo}</h2>', div, idioma)
            seccion = div.split(f'<h2>{titulo}</h2>')[1].split('<h2>')[0]
            for frase in frases:
                self.assertIn(frase, seccion, f'{idioma}: falta «{frase}»')
            self.assertEqual(seccion.count('<li>'), 2, f'{idioma}: un paso por sistema')
            self.assertIsNone(PROMESAS.search(re.sub(r'<[^>]+>', ' ', seccion)), f'{idioma}: no promete lo que no hay')
            self.assertLess(div.index(f'<h2>{titulo}</h2>'), div.index(f'<h2>{siguiente}</h2>'), f'{idioma}: antes de {siguiente}')

    def test_lo_que_dice_es_verdad(self):
        self.assertIn('<ul class="info-instalar">', self.info, 'Información explica cómo instalarla')
        manifiesto = json.loads((FRONTAL / 'manifest.webmanifest').read_text(encoding='utf-8'))
        self.assertEqual(manifiesto['display'], 'standalone', '«como una app»: sin la barra del navegador')
        for icono in manifiesto['icons']:
            self.assertTrue((FRONTAL / icono['src']).exists(), icono['src'])
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', self.html)
        self.assertIn('<link rel="apple-touch-icon" href="marca/apple-touch-icon.png">', self.html, 'el icono del iPhone')
        self.assertTrue((FRONTAL / 'marca' / 'apple-touch-icon.png').exists())

    def test_la_lista_tiene_su_estilo(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.info-instalar \{[^}]*padding-left')
        self.assertIn('<ul class="info-instalar">', self.info)


if __name__ == '__main__':
    unittest.main()
