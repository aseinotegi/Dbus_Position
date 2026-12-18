"""Medidas de la ficha E-2026-12-17-P3 (#358): paradas en rachas de semáforos, esperas largas en semáforo (sin que
un avance mínimo las parta), esperas en parada y saltos al cambiar de viaje con los viajes encadenados por vehículo.
"""

import json
import os
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.prediccion import evaluacion_navegador as nav
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from plataforma.red_de_transporte.recorrido import Recorrido

LAT, LON0 = 43.31, -1.99
PASO_LON = 0.000618                       # ~50 m
PUNTOS = [[LAT, LON0 + i * PASO_LON] for i in range(101)]
REC = Recorrido(PUNTOS, [(f'P{k}', {'lat': LAT, 'lon': LON0 + k * 4 * PASO_LON}) for k in range(25)])
T0 = 1_765_270_800.0
PARADAS = [0.0, 1000.0, 2000.0, 3000.0]
PARADAS_REC = [d for _, d in REC.paradas]


def muestras_de(perfil, t0=T0):
    """[(t, m)] cada segundo desde una lista de metros."""
    return [(t0 + i, m) for i, m in enumerate(perfil)]


def recorrido(tramos):
    """Perfil de metros por segundo: [(segundos, velocidad m/s)] encadenados desde el metro 0."""
    m, perfil = 0.0, [0.0]
    for seg, v in tramos:
        for _ in range(seg):
            m += v
            perfil.append(m)
    return perfil


class TestRachas(unittest.TestCase):
    def test_rachas_con_huecos_de_menos_de_80_m_y_dos_o_mas(self):
        sems = [500.0, 500.4, 560.0, 630.0, 900.0, 1200.0, 1279.0]
        self.assertEqual(nav.rachas_de_semaforos(sems), [(470.0, 660.0), (1170.0, 1309.0)])
        self.assertEqual(nav.rachas_de_semaforos([500.0, 580.0]), [])           # 80 m justos: no es racha

    def medir(self, perfil, sems):
        rachas = nav.rachas_de_semaforos(sems)
        N = nav.MedidaNavegador('plan')
        N.rachas(muestras_de(perfil), rachas, 'd')
        return N.c

    def test_cuenta_cada_pausa_en_el_tramo_una_vez(self):
        # racha 500-620 (tramo 470-650): para 10 s en 500, 560 y 620; a 10 m/s entre medias
        perfil = recorrido([(50, 10), (10, 0), (6, 10), (10, 0), (6, 10), (10, 0), (40, 10)])
        c = self.medir(perfil, [500.0, 560.0, 620.0])
        self.assertEqual((c['racha_cruces'], c['racha_paradas']), (1, 3))
        self.assertAlmostEqual(c['racha_metros'], 180.0)
        r = nav._por_km(c)
        self.assertAlmostEqual(r, round(3 / 0.18, 2))

    def test_cruce_sin_pararse_y_salto_que_atraviesa(self):
        c = self.medir(recorrido([(100, 10)]), [500.0, 560.0])
        self.assertEqual((c['racha_cruces'], c['racha_paradas'], c['racha_cruces_salto']), (1, 0, 0))
        salto = [0.0] * 5 + [2000.0] * 5                      # una recolocación de 2 km atraviesa el tramo
        c = self.medir(salto, [500.0, 560.0])
        self.assertEqual((c['racha_cruces'], c['racha_paradas'], c['racha_cruces_salto']), (1, 0, 1))

    def test_solo_cruces_enteros(self):
        # empieza dentro del tramo: no cuenta
        perfil = [520.0 + 10 * i for i in range(30)]
        self.assertEqual(self.medir(perfil, [500.0, 560.0])['racha_cruces'], 0)


class TestEsperas(unittest.TestCase):
    def medir(self, perfil, recibido=T0 + 100, sems=(1500.0,), paradas=PARADAS):
        anclas = nav.anclas_de_espera(paradas, list(sems))
        N = nav.MedidaNavegador('plan')
        seg = [(T0, T0 + len(perfil), None, recibido)]
        N.esperas(muestras_de(perfil), seg, anclas, 'd', lambda t: None)
        return N

    def test_un_avance_minimo_no_parte_la_espera(self):
        # 90 s parado en el semáforo de 1500 con un avance de 1 m a los 45 s (al rehacerse el plan)
        perfil = recorrido([(150, 10)])[:151]
        perfil += [1500.0] * 45 + [1501.0] + [1501.0] * 45 + [1501.0 + 10 * i for i in range(1, 20)]
        N = self.medir(perfil)
        self.assertEqual(N.esperas_s['semaforo'], [90])
        self.assertEqual(N.c['espera_sem_tope'], 1)

    def test_avanzar_mas_de_5_m_acaba_la_espera(self):
        perfil = recorrido([(150, 10)])[:151] + [1500.0] * 30 + [1508.0] * 30 + [1508.0 + 10 * i for i in range(1, 5)]
        N = self.medir(perfil)
        self.assertEqual(N.esperas_s['semaforo'], [30, 29])          # el segundo que avanza 8 m no es pausa
        self.assertEqual(N.c['espera_sem_tope'], 0)

    def test_la_retencion_no_cuenta_y_se_publica(self):
        # el GPS vigente tiene ya más de 240 s: los 60 s de espera son retención
        perfil = recorrido([(150, 10)])[:151] + [1500.0] * 60 + [1510.0, 1520.0, 1540.0]
        N = self.medir(perfil, recibido=T0 - 100)
        self.assertEqual(N.c['espera_sem_tope'], 0)
        self.assertEqual(N.c['espera_sem_45_retencion'], 1)

    def test_semaforo_junto_a_parada_y_esperas_en_parada(self):
        perfil = recorrido([(100, 10)])[:101] + [1000.0] * 70 + [1000.0 + 10 * i for i in range(1, 100)]
        perfil += [1990.0 + 0 * i for i in range(20)] + [2000.0 + 10 * i for i in range(1, 5)]
        N = self.medir(perfil, sems=(1990.0,))
        self.assertEqual(N.esperas_s['parada'], [70])
        self.assertEqual(N.esperas_s['semaforo_junto_parada'], [20])
        self.assertEqual(N.c['espera_sem_tope'], 0)                 # la parada no tiene tope

    def test_espera_total_por_km_suma_paradas_y_semaforos(self):
        # adenda 1: 70 s en parada + 20 s en el semáforo junto a ella, sobre los metros hacia delante del dibujo
        perfil = recorrido([(100, 10)])[:101] + [1000.0] * 70 + [1000.0 + 10 * i for i in range(1, 100)]
        perfil += [1990.0] * 20 + [2000.0 + 10 * i for i in range(1, 5)]
        r = nav.resumen(self.medir(perfil, sems=(1990.0,)))['P3']
        self.assertEqual(r['espera_total_s_por_km'], round(90 / ((2040.0 - perfil[0]) / 1000), 1))

    def test_espera_total_por_km_cuenta_los_metros_sin_anclas_y_no_los_retrocesos(self):
        anclas = nav.anclas_de_espera(PARADAS, [1500.0])
        N = nav.MedidaNavegador('plan')
        sin_anclas = [500.0 + 10 * i for i in range(51)]
        N.esperas(muestras_de(sin_anclas), [(T0, T0 + 51, None, T0)], [], 'd', lambda t: None)
        perfil = recorrido([(150, 10)])[:151] + [1500.0] * 30 + [1490.0] + [1490.0 + 10 * i for i in range(1, 6)]
        N.esperas(muestras_de(perfil), [(T0, T0 + len(perfil), None, T0 + 100)], anclas, 'd', lambda t: None)
        metros = 500.0 + (1500.0 - perfil[0]) + 50.0
        self.assertEqual(nav.resumen(N)['P3']['espera_total_s_por_km'], round(sum(N.esperas_s['semaforo']) / (metros / 1000), 1))
        self.assertEqual(nav.resumen(nav.MedidaNavegador('plan'))['P3']['espera_total_s_por_km'], None)

    def test_sin_esperas_en_semaforo_no_se_sabe_si_hay_ninguna_larga(self):
        # PR #369, revisor: sin esperas medidas, «ninguna de más de 46 s» no es verdadero sino desconocido
        self.assertIsNone(nav.resumen(nav.MedidaNavegador('plan'))['P3']['ESPERA_SEM_46_ninguna'])
        solo_parada = recorrido([(100, 10)])[:101] + [1000.0] * 70 + [1000.0 + 10 * i for i in range(1, 50)]
        r = nav.resumen(self.medir(solo_parada), por_dia=True)
        self.assertEqual(r['P3']['esperas_s']['parada']['max'], 70)
        self.assertIsNone(r['P3']['ESPERA_SEM_46_ninguna'])
        self.assertIsNone(r['por_dia']['d']['ESPERA_SEM_46_ninguna'])
        corta = recorrido([(150, 10)])[:151] + [1500.0] * 20 + [1510.0, 1530.0]
        r = nav.resumen(self.medir(corta), por_dia=True)
        self.assertIs(r['P3']['ESPERA_SEM_46_ninguna'], True)
        self.assertIs(r['por_dia']['d']['ESPERA_SEM_46_ninguna'], True)

    def test_cabecera_y_final_no_cuentan(self):
        anclas = nav.anclas_de_espera(PARADAS, [20.0, 1500.0, 2990.0])
        self.assertEqual(anclas, [(1000.0, 'parada'), (1500.0, 'semaforo'), (2000.0, 'parada')])

    def test_resumen_sin_recuentos_de_viajes(self):
        N = self.medir(recorrido([(150, 10)])[:151] + [1500.0] * 50 + [1510.0, 1530.0])
        r = nav.resumen(N)['P3']
        self.assertFalse(r['ESPERA_SEM_46_ninguna'])
        self.assertEqual(r['esperas_sem_mas_46_pc'], 100.0)
        self.assertFalse([k for k, v in r.items() if isinstance(v, int) and not isinstance(v, bool)])
        self.assertEqual(r['esperas_s']['semaforo']['max'], 50)


class TestDesdeLaMedidaDelServidor(unittest.TestCase):
    def test_los_intervalos_del_servidor_llevan_la_recepcion_y_se_miden_las_esperas(self):
        situados = viaje(6)
        segmentos = []
        M = ep.MedidaPausas()
        ep.medir_viaje_pausas(M, ep.dibujo_mapa, Pred(), 'S', REC, None, situados, [], '13', '20261209',
                              segmentos=segmentos, clave='v|x')
        self.assertEqual(len(segmentos[0][0]), 4)                    # (visto, siguiente, dibujo, recibido)
        self.assertEqual(segmentos[0][0][3], situados[0][2][4].timestamp())
        N = nav.MedidaNavegador('plan')
        sems = [PARADAS_REC[3] + 100]
        N.viaje(segmentos, ep.real_en(situados), PARADAS_REC, sems, '20261209', 'v|x')
        r = nav.resumen(N)['P3']
        self.assertIn('ESPERA_SEM_46_ninguna', r)
        self.assertIsNotNone(r['esperas_s'])

T = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)


class Pred:
    def tiempo_tramo(self, shape, rec, k, t):
        return (rec.paradas[k + 1][1] - (rec.paradas[k][1] if k >= 0 else 0.0)) / 5.0, 'prueba'


def viaje(n, t0=T, cada_s=60, m0=10.0):
    return [(t0 + timedelta(seconds=cada_s * i), m0 + 300.0 * i,
             (None,) * 4 + (t0 + timedelta(seconds=cada_s * i + 5),)) for i in range(n)]


class TestCambioDeViaje(unittest.TestCase):
    def test_primer_dibujo_recibe_el_punto_anterior_y_se_devuelve_el_ultimo(self):
        ctxs = []

        def fabrica(ctx):
            ctxs.append(ctx)
            return ep.dibujo_mapa(ctx)
        res = ep.medir_viaje_pausas(ep.MedidaPausas(), fabrica, Pred(), 'S', REC, None, viaje(5), [], '13',
                                    '20261209', clave='v|x')
        self.assertIsInstance(res, dict)                             # sin punto anterior también devuelve los extremos
        self.assertEqual(len(ctxs), 5)
        ctxs.clear()
        M = ep.MedidaPausas()
        res = ep.medir_viaje_pausas(M, fabrica, Pred(), 'S', REC, None, viaje(5), [], '13', '20261209',
                                    clave='v|x', punto_anterior=(LAT, LON0))
        self.assertEqual(ctxs[0]['punto_anterior'], (LAT, LON0))
        self.assertTrue(all(c['punto_anterior'] is None for c in ctxs[1:]))
        self.assertEqual(res['primero'][0], viaje(5)[0][2][4])
        self.assertEqual(res['ultimo']['t_gps'], viaje(5)[-1][0])
        self.assertEqual(len(ctxs), 5)                               # los 4 intervalos y el último GPS

    def test_pares_sin_depender_del_dibujo(self):
        puntos, vistos = ep.vistos_del_viaje(viaje(3, t0=T + timedelta(minutes=9)), 'v2|x', 0)
        ultimo = {'t_gps': T, 'recibido': T + timedelta(seconds=5), 'visto': T, 'dibujo': None}
        previo = {'recibido_ultimo': T + timedelta(seconds=5), 'ultimo': ultimo}
        par = ep.cambio_de_viaje(previo, puntos, vistos, REC)
        self.assertTrue(par['hay_p'])                                  # visto a 545 s de la hora del último GPS
        self.assertEqual(par['visto'], T + timedelta(minutes=9, seconds=5))
        lejos, vl = ep.vistos_del_viaje(viaje(3, t0=T + timedelta(minutes=12)), 'v2|x', 0)
        self.assertFalse(ep.cambio_de_viaje(previo, lejos, vl, REC)['hay_p'])   # más de 600 s: ya no se dibuja
        tarde, vt = ep.vistos_del_viaje(viaje(3, t0=T + timedelta(minutes=16)), 'v2|x', 0)
        self.assertIsNone(ep.cambio_de_viaje(previo, tarde, vt, REC))         # hueco de más de 15 min
        self.assertIsNone(ep.cambio_de_viaje(None, tarde, vt, REC))

    def test_el_fichero_de_cambios_solo_lo_lee_quien_mide(self):
        # llevan claves y fechas (PR #369, revisor): 0600, también si el fichero ya existía abierto a otros
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'cambios.jsonl'
            ruta.write_text('viejo\n', encoding='utf-8')
            os.chmod(ruta, 0o644)
            ep.escribir_cambios(ruta, [{'clave': 'v|x', 'fecha': '20261209', 'salto_m': 12.5}])
            self.assertEqual(stat.S_IMODE(os.stat(ruta).st_mode), 0o600)
            self.assertEqual([json.loads(x) for x in ruta.read_text(encoding='utf-8').splitlines()],
                             [{'clave': 'v|x', 'fecha': '20261209', 'salto_m': 12.5}])

    def test_sin_semaforos_el_candidato_con_plan_no_se_mide(self):
        with self.assertRaises(RuntimeError):
            ep.comprobar_semaforos_del_candidato(ep.dibujo_plan, cargar=lambda **k: [])
        ep.comprobar_semaforos_del_candidato(ep.dibujo_plan, cargar=lambda **k: [(43.3, -1.9)])
        ep.comprobar_semaforos_del_candidato(ep.dibujo_mapa, cargar=lambda **k: [])     # la referencia no los usa

    def test_comparar_con_la_poblacion_de_la_referencia(self):
        def fila(i, dist, salto, hay_p=True, fecha='d1'):
            return {'par': [f'a{i}', f'b{i}'], 'fecha': fecha, 'linea': '13', 'hay_p': hay_p, 'dist_m': dist,
                    'salto_m': salto}
        ref = [fila(0, 100, 469), fila(1, 100, 50), fila(2, 400, 900), fila(3, None, None, hay_p=False)]
        # el candidato tiene su P a 500 m en el par 1 (fuera de su propia población), pero cuenta: manda la referencia
        cand = [fila(0, 100, 20), fila(1, 500, 400), fila(2, 400, 200), fila(3, None, None, hay_p=False)]
        r = ep.comparar_cambios(ref, cand)
        self.assertEqual(r['referencia']['SALTO_CAMBIO_pc'], 50.0)
        self.assertEqual(r['candidato']['SALTO_CAMBIO_pc'], 50.0)
        self.assertAlmostEqual(r['referencia']['SALTO_CAMBIO_TODOS_pc'], 66.67)
        self.assertAlmostEqual(r['candidato']['SALTO_CAMBIO_TODOS_pc'], 33.33)
        propio = ep.resumen_cambios(cand)
        self.assertEqual(propio['SALTO_CAMBIO_pc'], 0.0)                 # con su P propio saldría mejor
        self.assertNotIn('por_dia', propio)
        self.assertIn('d1', ep.resumen_cambios(cand, por_dia=True)['por_dia'])



class TestVariantesDeP3(unittest.TestCase):
    """El candidato de P3 en la medida: los ajustes de cada variante y la interfaz del servidor (PR #365)."""

    def test_plan_con_variante_lleva_sus_ajustes_y_el_anclaje(self):
        from operadores.dbus.backend.prediccion.perfil_movimiento import VARIANTES_P3
        clase = ep.DibujoPlanV2
        for nombre, ajustes in VARIANTES_P3.items():
            fab = ep.cargar_candidato(f'plan:{nombre}')
            self.assertIsInstance(fab, clase)
            self.assertIs(fab.ajustes, ajustes)
            self.assertTrue(fab.anclaje)
        self.assertIsNot(ep.cargar_candidato('plan:V1'), ep.cargar_candidato('plan:V1'))     # una por medida
        self.assertIs(ep.cargar_candidato('plan'), ep.dibujo_plan)                            # M no cambia
        with self.assertRaises(ValueError):
            ep.cargar_candidato('plan:V4')                                                    # no hay V4
        with self.assertRaises(RuntimeError):                                                 # sin semáforos, no
            ep.comprobar_semaforos_del_candidato(ep.cargar_candidato('plan:V2'), cargar=lambda **k: [])

    def test_arranque_al_empezar_el_viaje_y_espera_desde_dentro_del_viaje(self):
        from operadores.dbus.backend.prediccion.perfil_movimiento import VARIANTES_P3

        class Dib:
            def __init__(self, n):
                self.n = n

            def posicion(self, t):
                return 0.0

            def quieto_desde(self, t):
                return ('quieto', self.n, t)

        class PredV2:
            def __init__(self):
                self.llamadas = []

            def dibujo(self, *args, **kw):
                self.llamadas.append((args, kw))
                return Dib(len(self.llamadas))
        pred = PredV2()
        fab = ep.DibujoPlanV2(VARIANTES_P3['V3'])
        v1, v2, v3 = (T + timedelta(seconds=s) for s in (5, 65, 125))
        comun = {'pred': pred, 'shape': 'S', 'rec': REC, 'm0': 10.0, 'salida': T, 'recibido': T, 'retener_s': 240,
                 'tope': None}
        # primer GPS del viaje, con el punto del viaje anterior sobre el trazado: arranque encadenado
        fab({**comun, 'base': None, 'visto': v1, 'punto_anterior': (LAT, LON0 + PASO_LON)})
        kw = pred.llamadas[-1][1]
        self.assertIs(kw['ajustes'], VARIANTES_P3['V3'])
        self.assertTrue(kw['marcha'])
        self.assertAlmostEqual(kw['arranque'][0], 50.0, delta=2)
        self.assertEqual(kw['arranque'][1], v1)
        self.assertIsNone(kw['espera_desde'])
        # siguiente GPS del mismo viaje: espera_desde del dibujo anterior en su visto, sin arranque
        fab({**comun, 'base': 120.0, 'visto': v2, 'punto_anterior': None})
        kw = pred.llamadas[-1][1]
        self.assertEqual(kw['espera_desde'], ('quieto', 1, v2))
        self.assertIsNone(kw['arranque'])
        # viaje nuevo con el punto anterior lejos del trazado (> 150 m): ni arranque ni espera
        fab({**comun, 'base': None, 'visto': v3, 'punto_anterior': (LAT + 0.01, LON0)})
        kw = pred.llamadas[-1][1]
        self.assertIsNone(kw['arranque'])
        self.assertIsNone(kw['espera_desde'])



class TestHuellaDeSemaforos(unittest.TestCase):
    """Adenda 2 de P3: la medida B y el tope del candidato tienen que usar la misma lista de semáforos."""
    PUNTOS = [[43.2769058, -2.1243756], [43.0851539, -2.3180639], [43.31, -1.98]]

    def escribir(self, d, nombre, datos):
        ruta = Path(d) / nombre
        ruta.write_text(json.dumps(datos), encoding='utf-8')
        return ruta

    def test_misma_lista_en_dos_formatos_y_otro_orden(self):
        with tempfile.TemporaryDirectory() as d:
            medida = self.escribir(d, 'p1.json', self.PUNTOS)
            pred = self.escribir(d, 'sem.json', {'fuente': 'x', 'semaforos': [[43.31000000001, -1.98]] + self.PUNTOS[:2]})
            h = ep.huellas_de_semaforos(medida, pred)
            self.assertTrue(h['iguales'])
            self.assertEqual(h['medida']['sha256_puntos'], h['candidato']['sha256_puntos'])
            self.assertNotEqual(h['medida']['sha256_fichero'], h['candidato']['sha256_fichero'])
            self.assertEqual(len(h['medida']['sha256_fichero']), 64)

    def test_un_semaforo_de_mas_o_sin_fichero_no_son_iguales(self):
        with tempfile.TemporaryDirectory() as d:
            medida = self.escribir(d, 'p1.json', self.PUNTOS)
            otra = self.escribir(d, 'sem.json', {'semaforos': self.PUNTOS + [[43.3, -1.9]]})
            self.assertFalse(ep.huellas_de_semaforos(medida, otra)['iguales'])
            sin = ep.huellas_de_semaforos(medida, Path(d) / 'no-existe.json')
            self.assertFalse(sin['iguales'])
            self.assertIsNone(sin['candidato']['sha256_puntos'])

    def test_una_variante_de_p3_no_se_mide_con_listas_distintas(self):
        distintas = {'iguales': False}
        with self.assertRaises(RuntimeError):
            ep.comprobar_misma_lista(ep.cargar_candidato('plan:V1'), distintas)
        ep.comprobar_misma_lista(ep.cargar_candidato('plan:V1'), {'iguales': True})
        ep.comprobar_misma_lista(ep.dibujo_plan, distintas)          # M y P2: se mide y la huella queda anotada
        ep.comprobar_misma_lista(ep.dibujo_mapa, distintas)

    def test_la_salida_de_la_medida_lleva_las_huellas_y_corta_antes_de_medir(self):
        import contextlib
        import io
        import sys
        from unittest import mock
        from operadores.dbus.backend.prediccion import semaforos as sem
        with tempfile.TemporaryDirectory() as d:
            medida = self.escribir(d, 'p1.json', self.PUNTOS)
            pred = self.escribir(d, 'sem.json', {'semaforos': self.PUNTOS})
            otra = self.escribir(d, 'otra.json', {'semaforos': self.PUNTOS[:2]})
            argv = ['evaluar-posicion', '--pausas', str(medida), '--candidato', 'plan:V1']
            salida = io.StringIO()
            with mock.patch.object(sem, 'RUTA', pred), mock.patch.object(sys, 'argv', argv), \
                    mock.patch.object(ep, 'ejecutar_pausas', return_value={'error_mediano_m': 1.0}) as medir, \
                    contextlib.redirect_stdout(salida):
                ep.main()
            medir.assert_called_once()
            r = json.loads(salida.getvalue())
            self.assertIn('semaforos', r)
            self.assertTrue(r['semaforos']['iguales'])
            self.assertEqual(r['semaforos']['medida']['sha256_puntos'], r['semaforos']['candidato']['sha256_puntos'])
            with mock.patch.object(sem, 'RUTA', otra), mock.patch.object(sys, 'argv', argv), \
                    mock.patch.object(ep, 'ejecutar_pausas') as medir:
                with self.assertRaises(RuntimeError):
                    ep.main()
                medir.assert_not_called()


if __name__ == '__main__':
    unittest.main()
