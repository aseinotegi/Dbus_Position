"""Posición de los trenes para el mapa (``planificador.vehiculos``): GPS y estimada por el trazado."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import vehiculos as vh
from plataforma.planificador.api import crear_app

LAT = 43.31
LON = [-1.99, -1.98, -1.97]                       # tres estaciones hacia el este, ~810 m entre cada una
AHORA = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)


def red(tiempo_real=True):
    paradas = {f'euskotren:E{k}': {'nombre': f'Estación {k}', 'lat': LAT, 'lon': lon, 'operador': 'euskotren',
                                    'modos': ['tren']} for k, lon in enumerate(LON)}
    viaje = {'id': 'T1', 'llegadas': [0, 300, 600], 'salidas': [0, 360, 600], 'sube': None, 'baja': None}
    if tiempo_real:
        viaje.update(tiempo_real='Euskotren', retraso_s=120)
    renfe = {'id': '6135X26722C1', 'llegadas': [0, 900], 'salidas': [0, 900], 'sube': None, 'baja': None,
             'tiempo_real': 'Renfe', 'retraso_s': -30}
    paradas.update({'renfe-cercanias:R0': {'nombre': 'Gros', 'lat': LAT, 'lon': -1.97, 'operador': 'renfe-cercanias',
                                           'modos': ['tren']},
                    'renfe-cercanias:R1': {'nombre': 'Irun', 'lat': 43.34, 'lon': -1.80, 'operador': 'renfe-cercanias',
                                           'modos': ['tren']}})
    return {'paradas': paradas, 'trazados': {'euskotren:S': [[LAT, -1.99 + k * 0.005] for k in range(5)]},
            'patrones': [{'id': 'euskotren:0', 'operador': 'euskotren', 'linea': 'E2', 'destino': 'Hendaia',
                          'trazado': 'euskotren:S', 'paradas': list(paradas)[:3], 'viajes': [viaje]},
                         {'id': 'renfe:0', 'operador': 'renfe-cercanias', 'linea': 'C1', 'destino': 'Irun',
                          'trazado': None, 'paradas': ['renfe-cercanias:R0', 'renfe-cercanias:R1'],
                          'viajes': [renfe]}]}


class TestEstimados(unittest.TestCase):
    def pos(self, t, r=None):
        lista = vh.estimados(r or red(), t, {})
        return lista[0] if lista else None

    def test_entre_estaciones_por_el_trazado(self):
        p = self.pos(150)                                   # a mitad entre la 0 y la 1
        self.assertAlmostEqual(p['lon'], -1.985, places=3)
        self.assertAlmostEqual(p['lat'], LAT, places=5)
        self.assertEqual((p['linea'], p['destino'], p['grupo'], p['fuente']), ('E2', 'Hendaia', 'euskotren', 'estimada'))
        self.assertEqual(p['proxima'], 'Estación 1')
        self.assertTrue(p['tiempo_real'])
        self.assertEqual(p['retraso_s'], 120)
        self.assertEqual(p['viaje'], red()['patrones'][0]['viajes'][0]['id'])   # para saber qué tren va a tu parada

    def test_parado_en_la_estacion(self):
        p = self.pos(330)                                   # llegó a las 300, sale a las 360
        self.assertAlmostEqual(p['lon'], LON[1], places=4)
        self.assertEqual(p['proxima'], 'Estación 2')
        self.assertAlmostEqual(self.pos(480)['lon'], -1.975, places=3)   # a mitad del segundo tramo

    def test_fuera_de_servicio_no_aparece(self):
        self.assertIsNone(self.pos(-10))
        self.assertIsNone(self.pos(601))

    def test_sin_trazado_va_en_linea_recta(self):
        r = red()
        r['patrones'][0]['trazado'] = None
        self.assertAlmostEqual(self.pos(150, r)['lon'], -1.985, places=3)

    def test_solo_los_operadores_estimados(self):
        self.assertEqual({v['operador'] for v in vh.estimados(red(), 150, {})}, {'euskotren'})


class TestHaciaLaSiguiente(unittest.TestCase):
    def test_recorrido_del_tren_a_su_siguiente_estacion(self):
        # Para pintar en el mapa, de forma clara, por dónde va el tren hasta su próxima estación
        from plataforma.planificador.tramos import Indice
        r = red()
        trenes = vh.estimados(r, 150, {})                    # a mitad entre la estación 0 y la 1
        vh.con_siguiente(r, Indice(r), trenes, 150)
        t = trenes[0]
        self.assertEqual(t['proxima_id'], 'euskotren:E1')
        self.assertAlmostEqual(t['hacia_siguiente'][0][1], t['lon'], places=3)   # sale del tren…
        self.assertAlmostEqual(t['hacia_siguiente'][-1][1], LON[1], places=3)    # …y llega a la estación 1

    def test_sin_trazado_no_hay_recorrido(self):
        # Regresión 6/12/2026: sin trazado el tramo unía estaciones en línea recta (zigzag rojo en el mapa)
        from plataforma.planificador.tramos import Indice
        r = red()
        trenes = vh.con_gps(r, [('renfe', '26722', '6135X26722C1', LAT, -1.90, AHORA)], AHORA, 300)
        vh.con_siguiente(r, Indice(r), trenes, 300)
        self.assertEqual(trenes[0]['proxima_id'], 'renfe-cercanias:R1')
        self.assertIsNone(trenes[0]['hacia_siguiente'])

    def test_sin_viaje_conocido_no_hay_recorrido(self):
        from plataforma.planificador.tramos import Indice
        r = red()
        trenes = [{'id': 'renfe:99999', 'viaje': None, 'lat': 43.3, 'lon': -1.95}]
        vh.con_siguiente(r, Indice(r), trenes, 150)
        self.assertIsNone(trenes[0]['hacia_siguiente'])


class TestGps(unittest.TestCase):
    def test_gps_con_su_viaje_y_sin_el(self):
        filas = [('renfe', '26722', '6135X26722C1', 43.32, -1.96, AHORA - timedelta(seconds=90)),
                 ('renfe', '99999', 'desconocido', 43.30, -1.95, AHORA - timedelta(seconds=30)),
                 ('renfe', '18012', 'x', 40.4, -3.7, AHORA)]                     # Madrid: fuera de la zona
        lista = vh.con_gps(red(), filas, AHORA, 300)
        self.assertEqual(len(lista), 2)
        c1, otro = lista
        self.assertEqual((c1['linea'], c1['destino'], c1['grupo'], c1['fuente'], c1['edad_s'], c1['retraso_s']),
                         ('C1', 'Irun', 'renfe', 'gps', 90, -30))
        self.assertEqual(c1['proxima'], 'Irun')
        self.assertEqual(c1['viaje'], '6135X26722C1')                  # el id del tren es el vehículo; el viaje, aparte
        self.assertEqual((otro['linea'], otro['grupo'], otro['viaje']), (None, 'renfe', None))


class TestAPI(unittest.TestCase):
    def test_vehiculos(self):
        servicio = Mock()
        servicio.vehiculos = (AHORA, vh.estimados(red(), 150, {}))
        cliente = TestClient(crear_app(servicio))
        self.addCleanup(cliente.close)
        d = cliente.get('/api/v1/vehiculos').json()
        self.assertEqual(d['instante_utc'], '2026-12-02T10:00:00+00:00')
        self.assertEqual((d['vehiculos'][0]['linea'], d['vehiculos'][0]['operador']), ('E2', 'Euskotren'))
        servicio.vehiculos = (None, [])
        self.assertEqual(cliente.get('/api/v1/vehiculos').json(), {'instante_utc': None, 'vehiculos': []})


class TestViajeIncoherente(unittest.TestCase):
    def roto(self):
        r = red()
        v = r['patrones'][0]['viajes']
        v.append({**v[0], 'id': 'T2'})                               # un viaje sano al lado
        v[0]['salidas'] = [0, 360]                                   # 3 llegadas y 2 salidas
        return r

    def test_se_salta_y_el_resto_sigue(self):
        r, descartados = self.roto(), []
        lista = vh.estimados(r, 300, {}, incoherentes=descartados)
        self.assertEqual(descartados, [('euskotren', 'T1')])
        self.assertEqual([t['viaje'] for t in lista], ['T2'])

    def test_sin_lista_de_descartes_tampoco_falla(self):
        self.assertEqual(len(vh.estimados(self.roto(), 300, {})), 1)

    def test_salud_no_es_sana_si_se_repite(self):
        from plataforma.planificador.servicio import INCOHERENTES_SEGUIDOS, Servicio
        s = Servicio(carpeta_gtfs='/nonexistent', carpeta_red='/nonexistent', tiempo_real=False)
        self.assertTrue(s.estado()['sano'])
        s.incoherentes = (2, INCOHERENTES_SEGUIDOS)
        e = s.estado()
        self.assertFalse(e['sano'])
        self.assertEqual(e['viajes_incoherentes'], {'ultimo_refresco': 2, 'refrescos_seguidos': INCOHERENTES_SEGUIDOS})


class TestRefrescoConViajeIncoherente(unittest.TestCase):
    """Con la firma que ya existía (sin parámetros nuevos): un viaje roto no tumba ``estimados`` ni el refresco."""

    def roto(self):
        r = red()
        v = r['patrones'][0]['viajes']
        v.append({**v[0], 'id': 'T2'})
        for x in v:                                              # en marcha a las 23:59:59
            x['llegadas'], x['salidas'] = [0, 300, 86400], [0, 360, 86400]
        v[0]['llegadas'] = [0, 86399]                            # 2 llegadas y 3 salidas: lleg[i + 1] no existe
        v[0]['salidas'] = [0, 1, 86399]                          # solo falla al llegar a la última hora (23:59:59)
        return r

    def test_viaje_sano_en_su_ultima_llegada(self):
        """Regresión #103: con ahora_s igual a la última llegada, `lleg[i + 1]` se salía de la lista."""
        r = red()
        v = r['patrones'][0]['viajes'][0]
        p = vh.estimados(r, v['llegadas'][-1], {})[0]
        self.assertAlmostEqual(p['lon'], LON[2], places=4)             # en la última estación
        self.assertEqual(vh.estimados(r, v['salidas'][0], {})[0]['lon'], round(LON[0], 6))   # primera salida
        self.assertAlmostEqual(vh.estimados(r, v['salidas'][1], {})[0]['lon'], LON[1], places=4)  # salida intermedia

    def test_estimados_firma_antigua(self):
        lista = vh.estimados(self.roto(), 86399, {})
        self.assertEqual([t['viaje'] for t in lista], ['T2'])

    def test_refrescar_previsto_firma_antigua(self):
        from unittest.mock import patch
        from plataforma.planificador import servicio as sv
        s = sv.Servicio(carpeta_gtfs='/nonexistent', carpeta_red='/nonexistent', tiempo_real=True)
        r = self.roto()
        r['tiempo_real'] = {}
        reloj = Mock(now=Mock(return_value=datetime(2026, 12, 2, 22, 59, 59, tzinfo=timezone.utc)))   # 23:59:59 en Madrid
        with patch.object(s, 'red', return_value=r), patch('psycopg.connect'), patch.object(sv, 'datetime', reloj), \
                patch.object(sv.previsto, 'recoger', return_value={}), patch.object(sv.previsto, 'aplicar', return_value=r), \
                patch.object(sv.vehiculos_mod, 'leer_gps', return_value=[]), patch.object(sv, 'Planificador'), \
                patch.object(sv.vehiculos_mod, 'con_siguiente'), patch.object(sv, 'log'):
            s.refrescar_previsto()
        self.assertEqual([t['viaje'] for t in s.vehiculos[1]], ['T2'])


if __name__ == '__main__':
    unittest.main()
