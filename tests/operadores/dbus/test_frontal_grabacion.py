"""#317 (premios): la repetición de una hora punta es una grabación y lo dice siempre, en su idioma, empezando por lo que separa: los
buses del mapa son una grabación, con el día y la hora de la grabación (su reloj, en la hora de Madrid), para que nadie la confunda
con el directo. Antes decía «SIMULACIÓN · …» solo en castellano, y después «Grabación, no es en directo · … · ahora 08:12», que
chocaba con el «en directo» de las horas de ahora y llamaba «ahora» a la hora de la grabación. Se ejecuta datos.js de verdad en Node.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
const d = await import(process.argv[2] + '/datos.js');
const TR = { eu: { 'Buses del mapa: grabación del {dia} a las {hora} (×{ritmo})': 'Mapako autobusak: {dia}, {hora}ko grabazioa (×{ritmo})', lunes: 'astelehena' },
  en: { 'Buses del mapa: grabación del {dia} a las {hora} (×{ritmo})': 'Map buses: recorded on {dia} at {hora} (×{ritmo})', lunes: 'Monday' } };
const tr = (l) => (s, p) => (TR[l]?.[s] ?? s).replace(/\{(\w+)\}/g, (_, k) => p[k]);
const sim = { modo: 'simulacion', etiqueta: 'Simulación con datos reales del lunes 14/12, 07:30–10:30', ritmo: 10, reloj_utc: '2026-12-14T07:12:00Z', fuentes: {},
  gtfs: { disponible: true }, simulacion: { inicio_utc: '2026-12-14T06:30:00Z', fin_utc: '2026-12-14T09:30:00Z', vuelta: 1 } };
const reloj = Date.parse('2026-12-14T07:12:00Z');
const out = {};
for (const l of ['es', 'eu', 'en']) out[l] = d.avisosModo(sim, null, reloj, tr(l)).avisos[0];
console.log(JSON.stringify(out));
"""


class TestGrabacionRotulada317(unittest.TestCase):
    _salidas = {}

    def salida(self, zona):
        if zona not in TestGrabacionRotulada317._salidas:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'grabacion.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False,
                                   env={**os.environ, 'TZ': zona})
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestGrabacionRotulada317._salidas[zona] = json.loads(r.stdout.strip().splitlines()[-1])
        return TestGrabacionRotulada317._salidas[zona]

    @property
    def s(self):
        return self.salida('Europe/Madrid')

    def test_el_dia_y_las_horas_son_los_de_madrid_desde_cualquier_zona(self):
        # Revisor (#419): con la zona del navegador, desde California salía «domingo 13/12, 22:30–01:30»
        self.assertEqual(self.salida('America/Los_Angeles')['es'], self.s['es'])

    def test_la_franja_es_una_banda_bajo_la_cabecera_y_no_flota_sobre_el_mapa(self):
        # Revisor (#419): flotando en el mapa la tapaban «Seleccionar en el mapa», «Activar ubicación» y los paneles según la pestaña
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        cabecera, modo, mapa = html.index('</header>'), html.index('id="modo"'), html.index('<main class="zona-mapa"')
        self.assertTrue(cabecera < modo < mapa, 'la franja del modo va entre la cabecera y la zona del mapa')

    def test_la_repeticion_dice_que_es_una_grabacion_con_su_dia_y_su_franja(self):
        # Probador de #445: empieza por lo que separa (los buses del mapa son la grabación) y su reloj no se llama «ahora», que es
        # lo del planificador: es la hora de la grabación
        self.assertEqual(self.s['es'], 'Buses del mapa: grabación del lunes 14/12 a las 08:12 (×10)')

    def test_en_euskera_y_en_ingles_tambien(self):
        self.assertEqual(self.s['eu'], 'Mapako autobusak: astelehena 14/12, 08:12ko grabazioa (×10)')
        self.assertEqual(self.s['en'], 'Map buses: recorded on Monday 14/12 at 08:12 (×10)')
        i18n = ''.join((FRONTAL / f).read_text(encoding='utf-8') for f in ('i18n.js', 'i18n-eu.js', 'i18n-en.js'))   # el catálogo partido (#424)
        for clave in ('Buses del mapa: grabación del {dia} a las {hora} (×{ritmo})', 'Horas y viajes: de ahora', 'lunes', 'domingo'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera y en inglés (el ICU de Chromium no trae el euskera)')


if __name__ == '__main__':
    unittest.main()
