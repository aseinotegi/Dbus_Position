"""#368, punto 1: con la zona aproximada (una posición de ±5 km) no se enseñan distancias falsas.

En Cerca, la lista conserva las paradas y su orden, sin metros ni minutos a pie. En «¿A dónde vas?», el primer tramo a pie
(desde una salida que no se sabe) va sin minutos ni metros, el total a pie no lo cuenta y la opción de ir andando no da
duración ni distancia. Con una posición precisa, o desde un lugar elegido, todo sigue igual. Lo puro, en Node."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const c = await import(process.argv[2] + '/cerca.js');
const v = await import(process.argv[2] + '/viaje.js');
const texto = (h) => h.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const parada = { id: 'dbus:1', nombre: 'Boulevard 19', grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98, distancia_m: 100 };
const cerca = (modo) => ({ tarjeta: texto(c.htmlTarjetaCerca(parada, 0, modo)), lector: c.etiquetaCabCerca(parada, modo) });
const pie = (salida, llegada, minutos, metros, hasta) => ({ tipo: 'pie', salida, llegada, minutos, metros, desde: { nombre: 'origen' }, hasta: { nombre: hasta }, trazo: [] });
const bus = (salida, llegada) => ({ tipo: 'viaje', salida, llegada, linea: '28', color: null, operador: 'Dbus', destino_linea: 'Amara', paradas: 4,
  desde: { nombre: 'Okendo' }, hasta: { nombre: 'Gros' }, tiempo_real: null, trazo: [] });
const conBus = { salida: '18:00', llegada: '18:40', duracion_min: 40, vehiculos: 1,
  tramos: [pie('18:00', '18:12', 12, 900, 'Okendo'), bus('18:14', '18:34'), pie('18:34', '18:40', 6, 450, 'Destino')] };
const andando = { salida: '18:00', llegada: '18:30', duracion_min: 30, vehiculos: 0, caminando_m: 2100, tramos: [pie('18:00', '18:30', 30, 2100, 'Destino')] };
const viaje = (aprox) => ({ fila: texto(v.htmlFila(conBus, 0, [conBus], aprox)), andando: texto(v.htmlFila(andando, 1, [andando], aprox)),
  detalle: texto(v.htmlDetalle(conBus, 'Destino', aprox)), detalleAndando: texto(v.htmlDetalle(andando, 'Destino', aprox)), minutos: v.minutosAPie(conBus, aprox) });
const momento = { fecha: '2026-12-19', hora: '18:00' }, ahora = { fecha: '2026-12-19', hora: '18:05' };
const pasada = { aprox: v.salidaPasada(conBus, momento, ahora, true), precisa: v.salidaPasada(conBus, momento, ahora, false),
  aproxBusIdo: v.salidaPasada(conBus, momento, { fecha: '2026-12-19', hora: '18:15' }, true) };
console.log(JSON.stringify({ pasada, cerca: { gps: cerca(false), lugar: cerca(true), aprox: cerca('aprox') }, viaje: { preciso: viaje(false), aprox: viaje(true) } }));
"""


class TestZonaAproximada368(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestZonaAproximada368._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar cerca.js y viaje.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h368.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestZonaAproximada368._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestZonaAproximada368._salida

    def test_con_la_zona_aproximada_la_lista_de_cerca_no_da_metros_ni_minutos(self):
        aprox = self.s['cerca']['aprox']
        self.assertIn('Boulevard 19', aprox['tarjeta'], 'la parada se queda')
        self.assertNotIn('100 m', aprox['tarjeta'], f'±5 km y «100 m»: una distancia falsa ({aprox["tarjeta"]})')
        self.assertNotIn('a pie', aprox['tarjeta'])
        self.assertNotIn('100 m', aprox['lector'], f'tampoco para el lector ({aprox["lector"]})')
        self.assertTrue(aprox['lector'].startswith('Boulevard 19'), aprox['lector'])
        # Con posición precisa, o desde un lugar elegido, la distancia sigue (desde un lugar, sin «a pie»)
        self.assertIn('100 m', self.s['cerca']['gps']['tarjeta'])
        self.assertIn('a pie', self.s['cerca']['gps']['tarjeta'])
        self.assertIn('100 m', self.s['cerca']['lugar']['tarjeta'])
        self.assertNotIn('a pie', self.s['cerca']['lugar']['tarjeta'])

    def test_desde_la_zona_aproximada_el_primer_tramo_a_pie_va_sin_minutos_ni_metros(self):
        aprox = self.s['viaje']['aprox']
        self.assertIn('A pie Okendo', aprox['detalle'], aprox['detalle'])   # #553: «A pie» y, en la fila siguiente, la parada
        self.assertNotIn('12 min a pie', aprox['detalle'])
        self.assertNotIn('900 m', aprox['detalle'])
        self.assertIn('Camina 6 min (450 m) Destino', aprox['detalle'], 'el último tramo sale de una parada conocida: se queda')
        self.assertEqual(aprox['minutos'], 6, 'el total a pie solo cuenta lo que se sabe')
        self.assertNotIn('18:00', aprox['detalle'], 'ni la hora de salir: sale del paseo inventado (Q43)')
        # Q43 (#446, el director): la fila, «bus 18:14 → llegas 18:40», sin «Sal a las», duración ni minutos a pie (el «6 min a pie» que
        # quedaba era solo el último tramo y se leía como el total: probador)
        fila = aprox['fila']
        self.assertIn('llegas 18:40', fila)
        self.assertIn('18:14', fila, 'la hora del bus sí se sabe')
        for falso in ('Sal a las', '18:00', '40 min', 'min a pie'):
            self.assertNotIn(falso, fila, f'{falso!r} en {fila!r}')
        preciso = self.s['viaje']['preciso']             # con posición precisa, todo igual
        self.assertIn('Camina 12 min (900 m) Okendo', preciso['detalle'])
        self.assertEqual(preciso['minutos'], 18)
        self.assertIn('18 min a pie', preciso['fila'])
        self.assertIn('Sal a las', preciso['fila'])
        self.assertIn('40 min', preciso['fila'])

    def test_desde_la_zona_aproximada_ir_andando_no_da_duracion_ni_distancia(self):
        fila = self.s['viaje']['aprox']['andando']
        self.assertIn('A pie', fila)
        self.assertNotIn('30 min', fila, fila)
        self.assertNotIn('2,1 km', fila, fila)
        self.assertNotIn('2.1 km', fila, fila)
        self.assertNotIn('18:30', fila, f'«llegas 18:30» menos la hora de ahora da la duración que no se sabe (revisor de #434): {fila}')
        self.assertEqual(fila.replace('›', '').strip(), 'A pie', fila)
        detalle = self.s['viaje']['aprox']['detalleAndando']
        self.assertNotIn('18:30', detalle, f'al abrirla, tampoco la hora de llegada ({detalle})')
        self.assertIn('30 min', self.s['viaje']['preciso']['andando'], 'con posición precisa, la duración se queda')

    def test_desde_la_zona_aproximada_la_salida_pasada_es_la_del_primer_vehiculo(self):
        # Revisor de #447: salir de casa a las 18:00 (con el paseo inventado), el bus a las 18:14 y ahora las 18:05. Con la posición
        # precisa ya no da tiempo; desde la zona aproximada sí: no se tacha ni se dice «Algunas opciones ya no dan tiempo»
        p = self.s['pasada']
        self.assertTrue(p['precisa'])
        self.assertFalse(p['aprox'], 'desde la zona aproximada cuenta la salida del bus (18:14), no la de casa')
        self.assertTrue(p['aproxBusIdo'], 'a las 18:15 el bus ya salió: pasada también desde la zona aproximada')


    def test_el_aviso_del_viaje_va_en_una_fila_con_afinar_y_el_origen_plegado_es_corto(self):
        # Probador de #447: aviso y «Afinar» en dos filas ocupaban 90 px y la 3.ª opción quedaba bajo la barra a 360×640
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'<div class="adv-aprox-fila">\s*<p class="nota adv-aprox" id="adv-aprox" role="status"></p>\s*'
                               r'<button type="button" class="boton-borde adv-aprox-afinar" id="adv-aprox-afinar" hidden>')
        self.assertIn('<span class="adv-corto" id="adv-desde-corto" aria-hidden="true"></span>', html)
        plan = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertIn("$p('#adv-aprox').textContent = v.aprox ? t('Salida aproximada') : '';", plan)
        self.assertIn("$p('#adv-desde-corto').textContent = v.aprox ? t('≈ Tu zona') : '';", plan)
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertRegex(css, r'\.adv-aprox-fila \{ display: flex;')


if __name__ == '__main__':
    unittest.main()
