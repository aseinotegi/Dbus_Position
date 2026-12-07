"""Retraso heredado del viaje anterior del mismo coche: cadena, regla, evaluación y feed (ida y vuelta sintéticas).

El coche 0001 de la línea 99 hace la ida A (09:00, P0→P3, 100 s por tramo, llega 09:05) y la vuelta B (09:07, P3→P0):
dos minutos de colchón en cabecera. Si A sale 5 min tarde, B no puede salir a su hora.
"""

import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico.postgres import Retrasos
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion import margen
from operadores.dbus.backend.prediccion import viaje_anterior as va
from plataforma.red_de_transporte.recorrido import Recorrido
from tests.operadores.dbus.test_prediccion import PARADAS, PUNTOS

FECHA = '20261123'                                    # lunes
LOCAL = ev.LOCAL or timezone.utc
A = '18050099000109000101'                            # servicio 1805, ruta 0099, coche 0001, 09:00, ida
B = '18050099000109070102'                            # mismo coche, 09:07, vuelta
OTRO_COCHE = '18050099000209100101'                   # coche 0002: no es la continuación de A
TRAS_B = '18050099000109300101'                       # coche 0001, 09:30 desde P0, donde termina B
NUEVE = 9 * 3600


class Gtfs:
    disponible = True

    def __init__(self):
        paradas = [(s, PARADAS[s]) for s in sorted(PARADAS)]
        self._recs = {'IDA': Recorrido(PUNTOS, paradas), 'VUELTA': Recorrido(PUNTOS[::-1], paradas[::-1])}
        ida = [[f'P{k}', NUEVE + 100 * k] for k in range(4)]
        vuelta = [[f'P{3 - k}', NUEVE + 420 + 100 * k] for k in range(4)]
        self.resumen = {
            'rutas': {'99': {'corto': '99'}},
            'viajes': {A: ['99', 'Este', '0', 'IDA', '1805'], B: ['99', 'Oeste', '1', 'VUELTA', '1805'],
                       OTRO_COCHE: ['99', 'Este', '0', 'IDA', '1805'],
                       TRAS_B: ['99', 'Este', '0', 'IDA', '1805'],
                       'corto': ['99', 'Este', '0', 'IDA', '1805']},
            'tiempos': {A: ida, B: vuelta,
                        OTRO_COCHE: [[s, t + 600] for s, t in ida],
                        # B termina en P0 a las 09:12 y este empieza en P0 a las 09:30: sí se encadena
                        TRAS_B: [[s, t + 1800] for s, t in ida],
                        'corto': ida}}

    def viaje(self, trip):
        v = self.resumen['viajes'].get(trip or '')
        return {'ruta': v[0], 'destino': v[1], 'sentido': v[2], 'shape': v[3], 'servicio': v[4]} if v else None

    def recorrido(self, shape):
        return self._recs.get(shape)

    def recorrido_de_viaje(self, trip):
        v = self.viaje(trip)
        return self._recs.get(v['shape']) if v else None


def puntos(rec, salida, cada_s=30, velocidad=5.0, recepcion_s=100):
    """GPS de un bus que sale a ``salida`` y recorre ``rec`` a ``velocidad`` m/s (≈100 s por tramo)."""
    lista = []
    t = salida
    while True:
        metros = (t - salida).total_seconds() * velocidad
        if metros > rec.largo:
            break
        lat, lon = rec.punto_en(metros)
        lista.append((t, lat, lon, None, t + timedelta(seconds=recepcion_s)))
        t += timedelta(seconds=cada_s)
    return lista


class TestCadena(unittest.TestCase):
    def setUp(self):
        self.cadena = va.Cadena(Gtfs())

    def test_encadena_el_siguiente_viaje_del_mismo_coche(self):
        self.assertEqual(self.cadena.siguiente[A], B)
        self.assertEqual(self.cadena.anterior[B], A)
        self.assertEqual(self.cadena.colchon[B], 120)

    def test_no_encadena_otro_coche_ni_trip_id_desconocido(self):
        self.assertNotIn(OTRO_COCHE, self.cadena.anterior)
        self.assertNotIn('corto', self.cadena.siguiente)
        self.assertIsNone(va.coche('corto', '1805', '99'))

    def test_exige_que_empiece_donde_termino_el_anterior(self):
        # B termina en P0 y TRAS_B empieza en P0: encadena. Si empezara en otra parada, no.
        self.assertEqual(self.cadena.siguiente[B], TRAS_B)
        g = Gtfs()
        g.resumen['tiempos'][TRAS_B][0][0] = 'P1'
        self.assertNotIn(B, va.Cadena(g).siguiente)

    def test_no_encadena_con_demasiada_espera(self):
        self.assertNotIn(B, va.Cadena(Gtfs(), max_colchon_s=600).siguiente)


class TestRegla(unittest.TestCase):
    def test_retraso_heredado(self):
        self.assertEqual(va.retraso_heredado(300, 120, 60), 240)    # el colchón absorbe 1 min
        self.assertEqual(va.retraso_heredado(30, 120, 60), 0)       # absorbido del todo
        self.assertEqual(va.retraso_heredado(-120, 120, 60), 0)     # adelantado: no sale antes de su hora
        self.assertEqual(va.retraso_heredado(300, 0, 60), 300)      # sin colchón: hereda todo

    def test_prever_siguiente(self):
        g = Gtfs()
        trip, retraso, horario, rec = va.prever_siguiente(g, va.Cadena(g), A, FECHA, 300, vuelta_min_s=60)
        self.assertEqual((trip, retraso, len(horario)), (B, 240, 4))
        self.assertEqual(rec.paradas[0][0], 'P3')
        self.assertIsNone(va.prever_siguiente(g, va.Cadena(g), OTRO_COCHE, FECHA, 300))


class TestEvaluar(unittest.TestCase):
    def test_hereda_el_retraso_y_mejora_el_horario(self):
        g = Gtfs()
        hor_a = ev.horario_del_viaje(g, A, FECHA, g.recorrido('IDA'))
        hor_b = ev.horario_del_viaje(g, B, FECHA, g.recorrido('VUELTA'))
        # A sale 5 min tarde y llega a P3 a las 09:10; B sale tras 1 min de vuelta: 4 min tarde
        sale_a = hor_a[0] + timedelta(seconds=300)
        sale_b = sale_a + timedelta(seconds=300 + 60)
        self.assertEqual((sale_b - hor_b[0]).total_seconds(), 240)
        viajes = {f'{A}|{FECHA}': {'trip': A, 'fecha': FECHA, 'vehiculo': '601', 'puntos': puntos(g.recorrido('IDA'), sale_a)},
                  f'{B}|{FECHA}': {'trip': B, 'fecha': FECHA, 'vehiculo': '601',
                                   'puntos': puntos(g.recorrido('VUELTA'), sale_b)}}
        pasos = hist.calcular_pasos(g, viajes)
        calibrador = margen.Calibrador()
        res = va.evaluar(g, viajes, pasos, Retrasos(), va.Cadena(g), vueltas=(0, 60), calibrador=calibrador)
        self.assertEqual(res.contadores['pares'], 1)
        self.assertEqual(res.contadores['pares_vehiculo_mismo'], 1)
        self.assertGreater(res.contadores['previsiones'], 0)
        self.assertLess(res.metricas('total', '', 'anterior_60')['mae_s'], 30)
        self.assertGreater(res.metricas('total', '', 'horario')['mae_s'], 200)
        self.assertIsNone(res.metricas('total', '', 'dbus'))           # Dbus no publicó nada para B
        self.assertTrue(all(k[1] == va.SITUACION for k in calibrador.errores))
        self.assertIn('Retraso heredado', va.informe(res, vueltas=(0, 60)))

    def test_solo_usa_lo_sabido_antes_de_que_salga(self):
        # Si B ya salió, las posiciones posteriores de A (imposibles en la realidad) no cuentan
        g = Gtfs()
        hor_a = ev.horario_del_viaje(g, A, FECHA, g.recorrido('IDA'))
        viajes = {f'{A}|{FECHA}': {'trip': A, 'fecha': FECHA, 'puntos': puntos(g.recorrido('IDA'), hor_a[0])},
                  f'{B}|{FECHA}': {'trip': B, 'fecha': FECHA, 'puntos': puntos(g.recorrido('VUELTA'), hor_a[0])}}
        res = va.evaluar(g, viajes, hist.calcular_pasos(g, viajes), Retrasos(), va.Cadena(g))
        self.assertEqual(res.contadores['previsiones'], 0)


class TestAnalisisDiario(unittest.TestCase):
    def test_seccion_del_informe(self):
        x = {'n': 1200, 'mae_s': 95, 'dentro_1min': .45, 'dentro_2min': .7, 'sesgo_mediano_s': -11}
        texto = ev.seccion_siguiente({'horario': dict(x, mae_s=112), 'anterior': x, 'pares': 7869})
        self.assertIn('Viajes que aún no han salido', texto)
        self.assertIn('7.869 pares', texto)
        self.assertIn('1:35', texto)
        self.assertEqual(ev.seccion_siguiente({'horario': None, 'anterior': None, 'pares': 0}), '')

    def test_margen_propio_y_cobertura_por_situacion(self):
        cal = margen.Calibrador()
        for k in range(300):
            for fecha in ('20261123', '20261124'):
                cal.anotar(fecha, 'en ruta', '99', 5, (k % 10) * 6 - 30)            # ±30 s
                cal.anotar(fecha, va.SITUACION, '99', 5, (k % 10) * 24 - 120)       # ±2 min: más incierto
        tabla = cal.calibrar(excluir='20261124')
        self.assertLess(tabla['situacion']['en ruta']['4–6'][2], tabla['situacion'][va.SITUACION]['4–6'][2])
        comprobacion = cal.comprobar(tabla, '20261124')
        self.assertEqual(set(comprobacion['por_situacion']), {'en ruta', va.SITUACION})


class TestFeedDelMapa(unittest.TestCase):
    """``Motor.feed_previsiones`` con un bus haciendo A: publica A y también B, que aún no ha salido."""

    def motor(self, retraso_a_s):
        from operadores.dbus.backend.mapa.servidor import Motor
        g = Gtfs()
        rec = g.recorrido('IDA')
        hor_a = ev.horario_del_viaje(g, A, FECHA, rec)
        gps = hor_a[1] + timedelta(seconds=retraso_a_s)                  # en P1 con ese retraso
        lat, lon = rec.punto_en(rec.paradas[1][1])
        m = Motor.__new__(Motor)
        m.gtfs, m.cadena, m.lock = g, va.Cadena(g), threading.Lock()
        m.fusion = SimpleNamespace(vehiculos={'601': {'viaje_id': A, 'vehiculo_id': '601', 'gps': gps, 'lat': lat,
                                                      'lon': lon, 'parada_ref': None, 'linea': '99', 'rastro': []}})
        m.fecha_viaje, m.inicio_viaje, m.horarios = {A: FECHA}, {A: f'{FECHA} 09:00:00'}, {}
        m.reloj, m.reloj_marca, m.ritmo = gps + timedelta(seconds=100), time.monotonic(), 0.0
        m.feed_cache, m.margen, m.margen_revisado = (0.0, None), None, time.monotonic()
        m.cabeceras, m.cabeceras_revisado = None, time.monotonic()
        return m, hor_a

    def test_publica_el_viaje_siguiente_con_el_retraso_heredado(self):
        m, _ = self.motor(300)
        _ts, entidades = m.feed_previsiones()
        por_viaje = {e['trip_update']['trip']['trip_id']: e['trip_update'] for e in entidades}
        self.assertEqual(set(por_viaje), {A, B})
        self.assertAlmostEqual(por_viaje[A]['delay'], 300, delta=15)
        self.assertAlmostEqual(por_viaje[B]['delay'], 240, delta=15)
        self.assertEqual(len(por_viaje[B]['stop_time_update']), 4)
        self.assertEqual(por_viaje[B]['trip']['start_time'], '09:07:00')
        self.assertNotIn('vehicle', por_viaje[B])          # aún no lo hace ningún bus: no se afirma cuál

    def test_retraso_absorbido_por_el_colchon(self):
        m, _ = self.motor(60)
        por_viaje = {e['trip_update']['trip']['trip_id']: e['trip_update'] for e in m.feed_previsiones()[1]}
        self.assertEqual(por_viaje[B]['delay'], 0)

    def test_un_viaje_con_bus_propio_no_se_hereda(self):
        m, _ = self.motor(300)
        otro = dict(m.fusion.vehiculos['601'], viaje_id=B, vehiculo_id='602')
        m.fusion.vehiculos['602'] = otro
        self.assertNotIn(B, m.previsiones_siguientes(m.reloj_actual()))

    def test_usa_la_espera_aprendida_en_la_cabecera(self):
        # Línea 99 en P3: sale siempre 2 min tarde (base 120 s) aunque el anterior llegue a tiempo
        m, _ = self.motor(0)
        m.cabeceras = {'version': 1, 'cabeceras': {'99|P3': [120, 60, 50]}, 'lineas': {}, 'global': [0, 60, 0]}
        self.assertEqual(m.previsiones_siguientes(m.reloj_actual())[B]['retraso_s'], 120)

    def test_bus_parado_en_cabecera_con_la_base_aprendida(self):
        m, hor_a = self.motor(0)
        v = m.fusion.vehiculos['601']
        lat, lon = m.gtfs.recorrido('IDA').punto_en(0)
        v.update(lat=lat, lon=lon, gps=hor_a[0] - timedelta(minutes=2))               # esperando en P0
        rec, metros, _r, _o = m.situar(v)
        self.assertEqual(m.retraso_gps(v, rec, metros, hor_a), 0)
        m.cabeceras = {'version': 1, 'cabeceras': {'99|P0': [90, 60, 50]}, 'lineas': {}, 'global': [0, 60, 0]}
        self.assertEqual(m.retraso_gps(v, rec, metros, hor_a), 90)

    def test_dos_buses_en_el_mismo_viaje(self):
        # Visto en vivo el 1/12: el bus 740, sustituido, seguía anunciando el viaje del 829 con un GPS de hace 8 min.
        # Un viaje solo puede aparecer una vez en GTFS-RT: manda el GPS más reciente, también para heredar.
        m, _ = self.motor(300)
        viejo = dict(m.fusion.vehiculos['601'], vehiculo_id='740', gps=m.fusion.vehiculos['601']['gps']
                     - timedelta(minutes=6), lat=m.gtfs.recorrido('IDA').punto_en(0)[0],
                     lon=m.gtfs.recorrido('IDA').punto_en(0)[1])
        m.fusion.vehiculos['740'] = viejo
        entidades = m.feed_previsiones()[1]
        a = [e['trip_update'] for e in entidades if e['trip_update']['trip']['trip_id'] == A]
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]['vehicle']['id'], '601')
        self.assertAlmostEqual(m.previsiones_siguientes(m.reloj_actual())[B]['retraso_s'], 240, delta=15)
        self.assertEqual(m.feed_cobertura['fuera_del_feed'], {'otro bus más reciente en el mismo viaje': 1})
        self.assertEqual(m.feed_cobertura['cobertura'], 1.0)

    def test_estado_del_feed(self):
        m, _ = self.motor(300)
        m.modo, m.feed_cobertura, m.feed_validado = 'vivo', None, (None, None)
        e = m.estado_feed()
        self.assertTrue(e['validacion']['ok'], e['validacion'])
        self.assertEqual((e['buses_en_ruta'], e['viajes_con_bus'], e['viajes_sin_salir'], e['cobertura']),
                         (1, 1, 1, 1.0))
        self.assertEqual(e['validacion']['viajes'], 2)
        # Un bus cuyo viaje no está en el GTFS cuenta como en ruta pero fuera del feed
        m.fusion.vehiculos['999'] = dict(m.fusion.vehiculos['601'], viaje_id='desconocido', vehiculo_id='999')
        m.feed_cache = (0.0, None)
        e = m.estado_feed()
        self.assertEqual(e['cobertura'], 0.5)
        self.assertEqual(e['fuera_del_feed'], {'viaje que no está en el GTFS': 1})

    def test_el_feed_es_gtfs_rt_valido(self):
        from google.transit import gtfs_realtime_pb2
        from plataforma.tiempo_real.gtfs_rt_salida import feed_trip_updates
        m, _ = self.motor(300)
        oficial = gtfs_realtime_pb2.FeedMessage()
        oficial.ParseFromString(feed_trip_updates(*m.feed_previsiones()))
        self.assertTrue(oficial.IsInitialized())
        self.assertEqual({e.trip_update.trip.trip_id for e in oficial.entity}, {A, B})


class TestProveedorPlanificador(unittest.TestCase):
    """``operadores.dbus.backend.tiempo_real.previsiones``: horas previstas que usa el planificador."""

    def previsiones(self, retraso_a_s, ahora_tras_s=100):
        from operadores.dbus.backend import tiempo_real
        g = Gtfs()
        rec = g.recorrido('IDA')
        hor_a = ev.horario_del_viaje(g, A, FECHA, rec)
        gps = hor_a[1] + timedelta(seconds=retraso_a_s)
        lat, lon = rec.punto_en(rec.paradas[1][1])
        fila = (A, f'{FECHA} 09:00:00', gps, gps + timedelta(seconds=90), lat, lon, None)
        con = SimpleNamespace(execute=lambda *_a: SimpleNamespace(fetchall=lambda: [fila]))
        return tiempo_real.previsiones(con, gps + timedelta(seconds=ahora_tras_s), gtfs=g)

    def test_incluye_el_viaje_siguiente(self):
        from operadores.dbus.backend.tiempo_real import ORIGEN, ORIGEN_SIGUIENTE
        p = self.previsiones(300)
        self.assertEqual(p[A]['origen'], ORIGEN)
        self.assertAlmostEqual(p[A]['retraso_s'], 300, delta=15)
        self.assertEqual(p[B]['origen'], ORIGEN_SIGUIENTE)
        self.assertAlmostEqual(p[B]['retraso_s'], 240, delta=15)

    def test_solo_el_viaje_inmediato(self):
        # Lo evaluado es un salto: el viaje que el coche hará después de B no se prevé todavía
        self.assertNotIn(TRAS_B, self.previsiones(300))

    def test_no_prevee_viajes_que_empiezan_dentro_de_mas_de_una_hora(self):
        self.assertNotIn(B, self.previsiones(300, ahora_tras_s=-3 * 3600))


if __name__ == '__main__':
    unittest.main()


class TestPosicionSinRitmo(unittest.TestCase):
    """``Motor.estimacion``: la posición del mapa no usa el ritmo del bus.

    Regresión 7/12/2026: con 22.134 viajes (29/11–7/12), aplicar el ritmo empeoraba la posición (153 m de error
    mediano frente a 135 m sin él). El ritmo se sigue usando para las llegadas."""

    def test_avanza_con_factor_1_aunque_el_bus_vaya_lento(self):
        from unittest.mock import Mock
        from operadores.dbus.backend.mapa.servidor import Motor
        g = Gtfs()
        rec = g.recorrido('IDA')
        gps = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
        m = Motor.__new__(Motor)
        m.args = SimpleNamespace(estimacion_desde='gps')
        m.mostrado = {}
        m.ritmos = {'601': {'viaje': A, 'factor': 2.0}}            # va el doble de lento de lo normal
        m.predictor = Mock()
        m.predictor.avanzar.return_value = (rec.paradas[1][1] + 200, 'histórico')
        m.salida_programada = Mock(return_value=None)
        m.horario = Mock(return_value=None)                       # sin horario: no entra el «pasado según letrero»
        v = {'vehiculo_id': '601', 'viaje_id': A, 'gps': gps, 'recepcion': gps + timedelta(seconds=100)}
        e = m.estimacion(v, {'shape': 'IDA'}, rec, rec.paradas[1][1], gps + timedelta(seconds=150))
        factor_usado = m.predictor.avanzar.call_args.args[5]
        self.assertEqual(factor_usado, 1.0)
        self.assertEqual(e['factor'], 1.0)
        self.assertEqual(m.factor('601', A), 2.0, 'el ritmo se conserva para las llegadas')


class TestBusPasadoSegunElLetrero(unittest.TestCase):
    """Regresión 8/12/2026 (usuario): el letrero de la parada ya daba el bus por pasado («14 min», el siguiente) y
    el mapa lo seguía dibujando antes de la parada. El letrero manda: si la hora prevista de una parada + 60 s (lo
    mismo que usa el planificador para quitarlo) ya pasó, el bus se dibuja pasada esa parada."""

    def motor(self, reloj, gps):
        from unittest.mock import Mock
        from operadores.dbus.backend.mapa.servidor import Motor
        g = Gtfs()
        rec = g.recorrido('IDA')
        m = Motor.__new__(Motor)
        m.args = SimpleNamespace(estimacion_desde='gps')
        m.mostrado, m.ritmos = {}, {}
        m.predictor = Mock()
        m.predictor.avanzar.side_effect = lambda shape, rec, metros, *a, **k: (metros + 1, 'histórico')   # casi quieto
        m.salida_programada = Mock(return_value=None)
        # Horario: una parada cada 2 min desde el GPS; sin retraso
        m.horario = Mock(return_value=[gps + timedelta(minutes=2 * k) for k in range(len(rec.paradas))])
        m.retraso_gps = Mock(return_value=0.0)
        return m, rec

    def test_pasada_la_hora_de_la_parada_el_bus_ya_la_ha_pasado(self):
        gps = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
        m, rec = self.motor(None, gps)
        metros = rec.paradas[0][1] + 10                     # justo después de la primera parada
        v = {'vehiculo_id': '601', 'viaje_id': A, 'gps': gps, 'recepcion': gps + timedelta(seconds=100)}
        reloj = gps + timedelta(minutes=2, seconds=70)       # la 2.ª parada estaba prevista a las 9:02: +70 s
        e = m.estimacion(v, {'shape': 'IDA'}, rec, metros, reloj)
        self.assertIsNotNone(e)
        self.assertGreater(e['avance_m'] + metros, rec.paradas[1][1], 'dibujado pasada la 2.ª parada')
        self.assertTrue(e['pasado_por_hora'])

    def test_si_aun_no_toca_no_se_adelanta(self):
        gps = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
        m, rec = self.motor(None, gps)
        metros = rec.paradas[0][1] + 10
        v = {'vehiculo_id': '601', 'viaje_id': A, 'gps': gps, 'recepcion': gps + timedelta(seconds=100)}
        e = m.estimacion(v, {'shape': 'IDA'}, rec, metros, gps + timedelta(minutes=2, seconds=30))   # dentro de los 60 s
        self.assertTrue(e is None or e['avance_m'] + metros < rec.paradas[1][1])
