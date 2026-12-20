"""Orden de la dirección #506: el único correo público es kaixo@garaiz.eus. Nada de lo que se sirve al navegador
(operadores/dbus/frontend: html, js, css, json, manifiesto, svg…) lleva otro correo, ni el personal del director ni ningún
@gmail.com, e Información (Accesibilidad y Aviso legal y contacto, en las tres lenguas) enlaza mailto:kaixo@garaiz.eus.
El correo personal no se escribe aquí: se busca cualquier dirección que no sea del dominio garaiz.eus."""

import re
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'
CORREO = 'kaixo@garaiz.eus'
DIRECCION = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
BINARIOS = {'.png', '.webp', '.jpg', '.jpeg', '.ico', '.woff', '.woff2', '.pyc'}


class TestCorreoPublico506(unittest.TestCase):
    def test_lo_que_se_sirve_no_lleva_otro_correo(self):
        ficheros = [p for p in FRONTAL.rglob('*') if p.is_file() and p.suffix.lower() not in BINARIOS
                    and '__pycache__' not in p.parts]
        self.assertGreater(len(ficheros), 40, 'se recorre todo el frontal')
        malos = {}
        for p in ficheros:
            texto = p.read_text(encoding='utf-8', errors='ignore')
            otros = sorted({d for d in DIRECCION.findall(texto) if not d.lower().endswith('@garaiz.eus')})
            gmail = re.findall(r'@gmail\.com', texto, re.I)
            if otros or gmail:
                # sin escribir la dirección: solo cuántas y de qué dominio
                malos[str(p.relative_to(FRONTAL))] = sorted({d.split('@')[1] for d in otros} | ({'gmail.com'} if gmail else set()))
        self.assertEqual(malos, {}, 'solo correos de garaiz.eus en lo que llega al navegador')

    def test_informacion_enlaza_el_correo_de_garaiz_en_las_tres_lenguas(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        info = html[html.index('id="vista-info"'):]
        self.assertEqual(info.count(f'href="mailto:{CORREO}"'), 6, 'Accesibilidad y Aviso legal y contacto, en es, eu y en')
        self.assertEqual(info.count(f'>{CORREO}</a>'), 6, 'el texto del enlace es el mismo correo')


if __name__ == '__main__':
    unittest.main()
