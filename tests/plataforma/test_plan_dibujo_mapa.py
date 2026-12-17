"""Plan del navegador en el servidor del mapa (#326, orden #334): ``via.plan`` con el dibujo en marcha.

Con ``--plan-dibujo`` cada vehículo lleva dónde estará los próximos 30 s (contrato de la ficha del candidato M) y
``via.m`` sale del dibujo en marcha; sin la opción, la respuesta es la de siempre.
"""

import json
import threading
import types
import unittest
from collections import OrderedDict, deque
from datetime import datetime, timedelta, timezone
from unittest import mock

from operadores.dbus.backend.mapa import servidor
from operadores.dbus.backend.mapa.servidor import MAX_DIBUJOS, PLAN_HORIZONTE_S, PLAN_VERSION
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor
from tests.operadores.dbus.test_prediccion import LAT, LON0, GtfsFalso

RELOJ = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)      # lunes
V_MARCHA_MS = 9.0                                              # 32,4 km/h (ficha del candidato M)


class Gtfs(GtfsFalso):
    """Recorrido recto de ~1.600 m con 4 paradas cada ~500 m; 100 s por tramo (5 m/s de media, con esperas)."""
    resumen = {}
    mensaje = 'prueba'

    def __init__(self):
        super().__init__(tiempos=[0, 100, 200, 300])

    def parada(self, stop_id):
        return None


class PredictorContado(Predictor):
    """El Predictor real, contando cuántos dibujos hace."""
    def __init__(self, gtfs):
        super().__init__(gtfs, semaforos=[])
        self.dibujos_hechos = 0
        self.avances = 0

    def dibujo(self, *a, **k):
        self.dibujos_hechos += 1
        return super().dibujo(*a, **k)

    def avanzar(self, *a, **k):
        self.avances += 1
        return super().avanzar(*a, **k)


def vehiculo(vid, metros_lon, gps, recepcion, viaje='T1'):
    lon = LON0 + metros_lon
    return {'vehiculo_id': vid, 'linea': '99', 'viaje_id': viaje, 'parada_ref': None, 'gps': gps,
            'recepcion': recepcion, 'lat': LAT, 'lon': lon, 'fuentes': {'GPS'}, 'fuente_primera': 'GPS',
            'sentido_rt': None, 'rastro': deque([(gps, LAT, lon)]), 'vista': {'GPS': recepcion}}


def motor(plan_dibujo=None):
    """Motor con lo justo para ``datos()``: un recorrido de prueba, el Predictor real y la fusión a mano."""
    m = object.__new__(servidor.Motor)
    args = {'estimacion_desde': 'gps', 'umbral': 300, 'intervalo': 15}
    if plan_dibujo is not None:
        args['plan_dibujo'] = plan_dibujo
    m.args = types.SimpleNamespace(**args)
    m.lock = threading.Lock()
    m.gtfs = Gtfs()
    m.predictor = PredictorContado(m.gtfs)
    m.fusion = types.SimpleNamespace(vehiculos={}, contadores={}, discrepancias=deque())
    m.reloj, m.ritmo, m.reloj_marca = RELOJ, 0.0, 0.0            # ritmo 0: el reloj solo cambia a mano
    m.retrasos, m.ritmos, m.mostrado, m.dibujos, m.respuestas = {}, {}, {}, OrderedDict(), {}
    m.fuentes, m.modo, m.etiqueta, m.ronda, m.rondas_total = {}, 'vivo', 'prueba', 1, None
    m.previsiones = servidor.EstadoFuente('Previsiones')
    m.lineas, m.sim = ('99',), None
    m.horario = lambda *a: None
    m.salida_programada = lambda *a: None
    m.estado_prediccion = lambda: {}
    return m


def poner(m, *vehiculos):
    m.fusion.vehiculos = {v['vehiculo_id']: v for v in vehiculos}


def via(m, vid='c1', reloj=None, guardada=False):
    """``via`` del vehículo; sin ``guardada``, sin la respuesta guardada de la petición anterior (las pruebas cambian
    la fusión a mano sin pasar de ronda)."""
    if reloj is not None:
        m.reloj = reloj
    if not guardada:
        m.respuestas.clear()
    datos = m.datos()
    return datos, next(v for v in datos['vehiculos'] if v['id'] == vid)['via']


# Un bus a ~250 m (mitad del primer tramo) con un GPS de hace 60 s recibido hace 5 s
GPS = RELOJ - timedelta(seconds=60)
RECIBIDO = RELOJ - timedelta(seconds=5)
A_250_M = 4 * 0.00062


class TestContrato(unittest.TestCase):
    def test_el_plan_tiene_31_valores_no_baja_y_empieza_en_via_m(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        datos, v = via(m)
        plan = v['plan']
        self.assertEqual(plan['paso_s'], 1)
        self.assertEqual(len(plan['metros']), PLAN_HORIZONTE_S + 1)
        self.assertEqual(plan['metros'][0], v['m'])
        self.assertTrue(all(b >= a for a, b in zip(plan['metros'], plan['metros'][1:])), plan['metros'])
        self.assertGreater(v['m'], v['m_gps'], 'el dibujo avanza desde el GPS')
        self.assertEqual(datos['plan'], {'version': PLAN_VERSION, 'paso_s': 1, 'horizonte_s': PLAN_HORIZONTE_S,
                                         'edad_s': 0.0})

    def test_via_m_sale_del_dibujo_en_marcha_a_32_kmh_o_quieto_en_una_parada(self):
        # Tramos de 500 m en 100 s (5 m/s de media): en marcha va a 9 m/s y el tiempo que sobra lo espera en la
        # parada siguiente. Con la estimación de hoy iría a 5 m/s sin pararse
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        paradas = [d for _, d in m.gtfs._rec.paradas]
        recorrido = []
        for s in range(0, 120, 30):
            _d, v = via(m, reloj=RELOJ + timedelta(seconds=s))
            recorrido += v['plan']['metros'][:-1] if s < 90 else v['plan']['metros']
        pasos = [b - a for a, b in zip(recorrido, recorrido[1:])]
        en_marcha = [p for p in pasos if p > 0.05]
        self.assertGreater(len(en_marcha), 30)
        for i, p in enumerate(pasos):
            # el segundo en que arranca o se detiene recorre solo una parte
            junto_a_espera = any(q <= 0.05 for q in pasos[max(0, i - 1):i + 2])
            if p > 0.05 and not junto_a_espera:
                self.assertAlmostEqual(p, V_MARCHA_MS, delta=0.6, msg=f'en marcha a 9 m/s: {pasos}')
            self.assertLessEqual(p, V_MARCHA_MS + 0.6, pasos)
        for a, p in zip(recorrido, pasos):
            if p <= 0.05:
                self.assertLessEqual(min(abs(a - d) for d in paradas), 25, f'quieto solo en una parada: {a}')
        self.assertGreater(len(pasos) - len(en_marcha), 0, 'espera en la parada lo que sobra')
        self.assertEqual(m.predictor.avances, 0, 'con la opción no se usa la estimación de hoy')

    def test_el_plan_ocupa_poco(self):
        # 31 números de una cifra decimal: unos 300 bytes por vehículo como mucho
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        _d, v = via(m)
        self.assertLess(len(json.dumps(v['plan'], separators=(',', ':'))), 400)
        self.assertTrue(all(round(x, 1) == x for x in v['plan']['metros']))


class TestEncadenado(unittest.TestCase):
    def test_sin_gps_nuevo_el_segundo_plan_continua_el_primero_sin_rehacer_el_dibujo(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        _d, v1 = via(m, reloj=RELOJ)
        _d, v2 = via(m, reloj=RELOJ + timedelta(seconds=10))
        p1, p2 = v1['plan']['metros'], v2['plan']['metros']
        for i in range(PLAN_HORIZONTE_S + 1 - 10):
            self.assertAlmostEqual(p2[i], p1[i + 10], delta=0.11, msg=f'segundo {i}: {p1} / {p2}')
        self.assertEqual(m.predictor.dibujos_hechos, 1, 'un dibujo por GPS, no uno por petición')

    def test_con_gps_nuevo_rehace_el_dibujo_y_parte_de_lo_dibujado(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        _d, v1 = via(m, reloj=RELOJ)
        # GPS nuevo por detrás de lo que se dibuja (el bus real iba más despacio), recibido 10 s después
        nuevo = RELOJ + timedelta(seconds=10)
        poner(m, vehiculo('c1', A_250_M + 0.0006, nuevo - timedelta(seconds=60), nuevo))
        _d, v2 = via(m, reloj=nuevo)
        self.assertEqual(m.predictor.dibujos_hechos, 2)
        self.assertGreaterEqual(v2['m'], v1['plan']['metros'][9], 'nunca por detrás de lo que se dibujaba')
        self.assertTrue(all(b >= a for a, b in zip(v2['plan']['metros'], v2['plan']['metros'][1:])))
        self.assertEqual(v2['plan']['metros'][0], v2['m'])

    def test_un_gps_visto_20_s_tarde_no_deja_el_plan_por_detras_ni_al_bus_quieto_a_media_calle(self):
        # El servidor ve el GPS en la primera petición después de recibirlo (hasta --intervalo s). Entre medias el
        # navegador ha seguido el plan anterior: el nuevo tiene que empezar donde iba, no donde iba al recibirlo
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        dibujado = {}
        for s in (0, 15, 30, 45):
            _d, v = via(m, reloj=RELOJ + timedelta(seconds=s))
            dibujado.update({s + i: x for i, x in enumerate(v['plan']['metros'])})
        recibido = RELOJ + timedelta(seconds=50)
        poner(m, vehiculo('c1', A_250_M, recibido - timedelta(seconds=60), recibido))     # sigue detrás
        _d, v = via(m, reloj=recibido + timedelta(seconds=20))
        plan = v['plan']['metros']
        self.assertGreaterEqual(plan[0], dibujado[70] - 0.1, f'el navegador ya iba en {dibujado[70]}: {plan}')
        paradas = [d for _, d in m.gtfs._rec.paradas]
        for x, y in zip(plan, plan[1:]):
            self.assertGreaterEqual(y, x)
            if y - x < 0.05:
                self.assertLessEqual(min(abs(x - d) for d in paradas), 25, f'quieto fuera de una parada: {plan}')

    def test_otro_viaje_no_hereda_el_dibujo(self):
        m = motor(True)
        poner(m, vehiculo('c1', 0.006, GPS, RECIBIDO))                      # al final del recorrido
        via(m)
        poner(m, vehiculo('c1', 0.0, RELOJ, RELOJ + timedelta(seconds=1), viaje='T2'))
        _d, v = via(m, reloj=RELOJ + timedelta(seconds=1))
        self.assertLess(v['m'], 100, 'el viaje nuevo empieza en su cabecera, no donde acabó el anterior')


class TestMemoria(unittest.TestCase):
    def test_los_vehiculos_que_desaparecen_se_olvidan(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO), vehiculo('c2', A_250_M, GPS, RECIBIDO))
        via(m)
        self.assertEqual(set(m.dibujos), {'c1', 'c2'})
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        via(m)
        self.assertEqual(set(m.dibujos), {'c1'})

    def test_un_gps_viejo_suelta_su_dibujo(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        via(m)
        _d, v = via(m, reloj=GPS + timedelta(seconds=servidor.MAX_ESTIMACION_S + 1))
        self.assertNotIn('plan', v)
        self.assertEqual(len(m.dibujos), 0)

    def test_como_mucho_max_dibujos(self):
        self.assertLessEqual(MAX_DIBUJOS, 5000)
        m = motor(True)
        with mock.patch.object(servidor, 'MAX_DIBUJOS', 3):
            poner(m, *(vehiculo(f'c{k}', A_250_M, GPS, RECIBIDO) for k in range(6)))
            datos = m.datos()
        self.assertLessEqual(len(m.dibujos), 3)
        self.assertTrue(all('m' in v['via'] for v in datos['vehiculos']))


class TestRespuestaGuardada(unittest.TestCase):
    """Con la opción, /api/datos se reutiliza durante GUARDAR_RESPUESTA_S: 31 posiciones por bus dentro del candado
    en cada petición saturaban el servidor con la mitad de peticiones por segundo."""

    def test_dentro_del_segundo_se_reutiliza_con_su_edad_y_luego_se_recalcula(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        reloj_maquina = [1000.0]
        with mock.patch.object(servidor.time, 'monotonic', lambda: reloj_maquina[0]):
            d1, v1 = via(m, reloj=RELOJ)
            poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO), vehiculo('c2', A_250_M, GPS, RECIBIDO))
            reloj_maquina[0] += servidor.GUARDAR_RESPUESTA_S * 0.6
            d2, v2 = via(m, reloj=RELOJ + timedelta(seconds=0.6), guardada=True)
            self.assertEqual([v['id'] for v in d2['vehiculos']], ['c1'], 'la respuesta guardada, sin recalcular')
            self.assertEqual(d2['plan']['edad_s'], 0.6, 'el plan se calculó 0,6 s antes')
            self.assertEqual(d2['reloj_utc'], d1['reloj_utc'])
            self.assertEqual(d1['plan']['edad_s'], 0.0, 'la guardada no se modifica')
            reloj_maquina[0] += servidor.GUARDAR_RESPUESTA_S * 0.6
            d3, _v = via(m, reloj=RELOJ + timedelta(seconds=1.2), guardada=True)
            self.assertEqual([v['id'] for v in d3['vehiculos']], ['c1', 'c2'], 'pasado el segundo, se recalcula')
            self.assertEqual(d3['plan']['edad_s'], 0.0)

    def test_una_ronda_nueva_o_el_reloj_hacia_atras_no_usan_la_guardada(self):
        m = motor(True)
        poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
        with mock.patch.object(servidor.time, 'monotonic', lambda: 1000.0):
            via(m, reloj=RELOJ)
            poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO), vehiculo('c2', A_250_M, GPS, RECIBIDO))
            m.ronda += 1                                               # han llegado posiciones nuevas
            d, _v = via(m, reloj=RELOJ, guardada=True)
            self.assertEqual(len(d['vehiculos']), 2)
            poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
            d, _v = via(m, reloj=RELOJ - timedelta(seconds=1), guardada=True)  # simulación que vuelve a empezar
            self.assertEqual(len(d['vehiculos']), 1)


class TestSinOpcion(unittest.TestCase):
    def test_sin_la_opcion_la_respuesta_es_la_de_siempre(self):
        # Sin la opción (o sin el argumento: arranques antiguos y pruebas) no hay plan ni dibujos y via.m es la
        # estimación de hoy (Predictor.avanzar desde la hora del GPS)
        respuestas = []
        for opcion in (None, False):
            m = motor(opcion)
            poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
            datos, v = via(m)
            self.assertNotIn('plan', datos)
            self.assertEqual(list(v), ['shape', 'm_gps', 'm'])
            self.assertEqual(m.predictor.dibujos_hechos, 0)
            self.assertEqual(len(m.dibujos), 0)
            self.assertEqual(m.respuestas, {}, 'sin la opción no se guarda la respuesta')
            esperado, _f = m.predictor.avanzar('S1', m.gtfs._rec, v['m_gps'], GPS.astimezone(), 60, 1.0,
                                               m.gtfs._rec.largo)
            self.assertAlmostEqual(v['m'], esperado, delta=0.06)
            respuestas.append(json.dumps(datos, sort_keys=True, default=str))
        self.assertEqual(respuestas[0], respuestas[1])


if __name__ == '__main__':
    unittest.main()
