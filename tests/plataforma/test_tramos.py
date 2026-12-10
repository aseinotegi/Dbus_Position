"""Recorrido de un vehículo hasta tu parada (``planificador.tramos``): siempre por el trazado de su viaje."""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import tramos as tr
from plataforma.planificador.api import crear_app

H = 3600
LAT = 43.30
DLON = 0.001            # ~81 m de longitud a esta latitud


def red_con_lazo():
    """Línea que va hacia el este por una calle, da la vuelta y vuelve por la misma calle (como un fondo de saco).

    Paradas: A (x=0) → B (x=4) → C (x=8, fondo) → D (x=4, a la vuelta, junto a B) → E (x=0, junto a A).
    """
    ida = [[LAT, -1.98 + DLON * i] for i in range(0, 9)]
    vuelta = [[LAT + 0.0001, -1.98 + DLON * i] for i in range(8, -1, -1)]     # 11 m al norte: la otra acera
    pos = {'A': 0, 'B': 4, 'C': 8}
    paradas = {f'x:{k}': {'nombre': k, 'lat': LAT, 'lon': -1.98 + DLON * i} for k, i in pos.items()}
    paradas['x:D'] = {'nombre': 'D', 'lat': LAT + 0.0001, 'lon': -1.98 + DLON * 4}
    paradas['x:E'] = {'nombre': 'E', 'lat': LAT + 0.0001, 'lon': -1.98}
    salidas = [8 * H + 60 * k for k in range(5)]
    return {'paradas': paradas, 'trazados': {'x:T': ida + vuelta}, 'patrones': [
        {'id': 'x:0', 'operador': 'x', 'linea': '1', 'destino': 'E', 'trazado': 'x:T',
         'paradas': ['x:A', 'x:B', 'x:C', 'x:D', 'x:E'],
         'viajes': [{'id': 'v1', 'llegadas': salidas, 'salidas': salidas}]}]}


class TestTramo(unittest.TestCase):
    def setUp(self):
        self.red = red_con_lazo()
        self.indice = tr.Indice(self.red)

    def test_por_el_recorrido_y_no_por_el_atajo(self):
        # Bus entre A y B (ida); tu parada es D (vuelta), a 11 m de B: el camino pasa por el fondo C, no salta
        t = tr.tramo(self.red, self.indice, 'v1', 'x:D', LAT, -1.98 + DLON * 2, 8 * H + 30)
        lons = [round((p[1] + 1.98) / DLON) for p in t['puntos']]
        self.assertEqual(max(lons), 8)                          # llega al fondo de saco
        self.assertAlmostEqual(t['metros'], 81 * 10, delta=60)  # 6 tramos de ida + 4 de vuelta
        self.assertEqual(t['paradas'], 3)                       # B, C y D

    def test_la_parada_se_situa_en_su_paso_y_no_en_el_de_ida(self):
        m = self.indice.metros_paradas(self.red['patrones'][0])
        self.assertTrue(m[1] < m[2] < m[3])                     # B (ida) < C < D (vuelta), aunque B y D casi coinciden
        self.assertGreater(m[3] - m[1], 500)

    def test_bus_ya_pasado_o_viaje_desconocido(self):
        self.assertIsNone(tr.tramo(self.red, self.indice, 'v1', 'x:B', LAT, -1.98 + DLON * 6, 8 * H + 130))
        self.assertIsNone(tr.tramo(self.red, self.indice, 'otro', 'x:E', LAT, -1.98, 8 * H))

    def test_bus_retrasado_manda_su_posicion(self):
        # Regresión 3/12/2026: el horario decía que ya había pasado por la parada y no se dibujaba nada,
        # aunque el bus seguía por detrás. Ahora manda la posición; el horario solo desempata pasos repetidos.
        t = tr.tramo(self.red, self.indice, 'v1', 'x:B', LAT, -1.98 + DLON * 1, 9 * H)
        self.assertIsNotNone(t)
        self.assertAlmostEqual(t['metros'], 81 * 3, delta=30)
        self.assertFalse(t['aproximado'])

    def test_bus_lejos_del_trazado_sale_de_la_ultima_parada(self):
        # GPS a 2 km: no se fía de él; el recorrido empieza en la última parada por la que pasó (A)
        t = tr.tramo(self.red, self.indice, 'v1', 'x:C', LAT + 0.02, -1.98, 8 * H + 30)
        self.assertAlmostEqual(t['puntos'][0][0], LAT, places=6)
        self.assertAlmostEqual(t['puntos'][0][1], -1.98, places=6)
        self.assertTrue(t['aproximado'])

    def test_sin_trazado_va_por_las_paradas(self):
        self.red['patrones'][0]['trazado'] = None
        t = tr.tramo(self.red, tr.Indice(self.red), 'v1', 'x:D', LAT, -1.98 + DLON * 2, 8 * H + 30)
        self.assertTrue(any(abs(q[1] - (-1.98 + DLON * 8)) < 1e-6 for q in t['puntos']))   # pasa por C


class TestProgramado(unittest.TestCase):
    """Viaje sin posición (Lurraldebus, urbanos): el trazado según horario hasta la parada."""

    def setUp(self):
        self.red = red_con_lazo()
        self.indice = tr.Indice(self.red)

    def test_recorrido_programado_sin_posicion(self):
        # 08:01:30: debería estar pasada A y B... última parada pasada = B (salida 08:01); va a C
        t = tr.programado(self.red, self.indice, 'v1', 'x:C', 8 * H + 90)
        self.assertTrue(t['programado'])
        self.assertTrue(t['aproximado'])
        self.assertAlmostEqual(t['metros'], 81 * 4, delta=30)
        self.assertEqual(t['paradas'], 1)
        self.assertAlmostEqual(t['puntos'][-1][1], -1.98 + DLON * 8, places=5)

    def test_antes_de_salir_empieza_en_cabecera(self):
        t = tr.programado(self.red, self.indice, 'v1', 'x:B', 8 * H - 600)
        self.assertAlmostEqual(t['puntos'][0][1], -1.98, places=6)

    def test_ya_paso_o_desconocido(self):
        self.assertIsNone(tr.programado(self.red, self.indice, 'v1', 'x:B', 8 * H + 130))
        self.assertIsNone(tr.programado(self.red, self.indice, 'otro', 'x:B', 8 * H))
        self.assertIsNone(tr.programado(self.red, self.indice, 'v1', 'x:Z', 8 * H))

    def test_con_posicion_no_es_programado(self):
        self.assertIs(tr.tramo(self.red, self.indice, 'v1', 'x:C', LAT, -1.98, 8 * H + 30).get('programado', 'falta'), False)


class TestEncadenado(unittest.TestCase):
    """El bus que vendrá a tu parada aún hace su viaje anterior (va a la cabecera y da la vuelta)."""

    def red(self):
        r = red_con_lazo()
        # Dos viajes del mismo coche: ida A → B → C y, al llegar, vuelta C → D → E (otro patrón)
        pat = r['patrones'][0]
        ida = dict(pat, id='x:ida', paradas=['x:A', 'x:B', 'x:C'], trazado=None,
                   viajes=[{'id': 'ida', 'llegadas': [8 * H, 8 * H + 120, 8 * H + 240], 'salidas': [8 * H, 8 * H + 120, 8 * H + 240]}])
        vuelta = dict(pat, id='x:vuelta', paradas=['x:C', 'x:D', 'x:E'], trazado=None,
                      viajes=[{'id': 'vuelta', 'llegadas': [8 * H + 600, 8 * H + 720, 8 * H + 840], 'salidas': [8 * H + 600, 8 * H + 720, 8 * H + 840]}])
        r['patrones'] = [ida, vuelta]
        return r

    def test_por_el_final_de_su_viaje_y_el_principio_del_siguiente(self):
        r = self.red()
        t = tr.tramo(r, tr.Indice(r), 'vuelta', 'x:D', LAT, -1.98 + DLON * 2, 8 * H + 60, desde='ida')
        self.assertAlmostEqual(t['metros'], 81 * 6 + 11 + 81 * 4, delta=40)       # hasta C y de C a D
        self.assertEqual(t['paradas'], 3)                                          # B, C (vuelta) y D
        self.assertFalse(t['aproximado'])

    def test_desde_desconocido_o_igual(self):
        r = self.red()
        self.assertIsNone(tr.tramo(r, tr.Indice(r), 'vuelta', 'x:D', LAT, -1.98, 8 * H, desde='otro'))
        self.assertIsNotNone(tr.tramo(r, tr.Indice(r), 'vuelta', 'x:D', LAT, -1.98 + DLON * 8, 8 * H + 650, desde='vuelta'))


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_tramo_y_limites(self):
        self.servicio.tramo.return_value = {'puntos': [[43.3, -1.98], [43.31, -1.97]], 'metros': 1300, 'paradas': 3,
                                            'aproximado': False}
        p = {'viaje': 'ES:Euskotren:Journey:15602700:', 'parada': 'euskotren:ES:Euskotren:Quay:1', 'lat': 43.3, 'lon': -1.98}
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=p).json()['metros'], 1300)
        self.cliente.get('/api/v1/tramo', params=dict(p, desde='18100029000110150101'))
        self.assertEqual(self.servicio.tramo.call_args.kwargs.get('desde'), '18100029000110150101')
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=dict(p, viaje='<x>')).status_code, 422)
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=dict(p, lat=100)).status_code, 422)
        self.servicio.tramo.return_value = None
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=p).status_code, 404)

    def test_tramo_programado_sin_lat_lon(self):
        self.servicio.tramo.return_value = {'puntos': [[43.3, -1.98], [43.31, -1.97]], 'metros': 900, 'paradas': 2,
                                            'aproximado': True, 'programado': True}
        p = {'viaje': 'v1', 'parada': 'x:C'}
        r = self.cliente.get('/api/v1/tramo', params=p)
        self.assertEqual((r.status_code, r.json().get('programado')), (200, True))
        self.assertIsNone(self.servicio.tramo.call_args.args[2] if len(self.servicio.tramo.call_args.args) > 2 else None)
        self.servicio.tramo.return_value = None
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=p).status_code, 404)      # ya pasó
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=dict(p, lat=43.3)).status_code, 422)
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=dict(p, lon=-1.9)).status_code, 422)
        self.assertEqual(self.cliente.get('/api/v1/tramo', params=dict(p, desde='v0')).status_code, 422)


if __name__ == '__main__':
    unittest.main()
