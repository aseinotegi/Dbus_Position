"""Medida de P2 antes del veredicto (adenda 2 de la ficha E-2026-12-17-P2).

Tres cambios de método fijados antes de medir: el servidor ve cada GPS con un retraso de consulta de 0 a 20 s (igual
para la referencia y el candidato, en el servidor y en el navegador); el candidato arranca cada dibujo con el anclaje
de backend (#337); y la guarda de llegada compara las posiciones de parada antiguas con las corregidas contra la misma
verdad y sobre la misma población.
"""

import gzip
import os
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from unittest import mock

from operadores.dbus.backend.prediccion import evaluacion_llegada_paradas as ll
from operadores.dbus.backend.prediccion import evaluacion_navegador as nav
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from plataforma.red_de_transporte.recorrido import Recorrido

LAT, LON0 = 43.31, -1.99
PASO_LON = 0.000618                       # ~50 m
PUNTOS = [[LAT, LON0 + i * PASO_LON] for i in range(101)]
REC = Recorrido(PUNTOS, [(f'P{k}', {'lat': LAT, 'lon': LON0 + k * 4 * PASO_LON}) for k in range(25)])
T0 = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)
CLAVE = 'v1|20261209'


class Pred:
    def tiempo_tramo(self, shape, rec, k, t):
        return (rec.paradas[k + 1][1] - (rec.paradas[k][1] if k >= 0 else 0.0)) / 5.0, 'prueba'


def viaje(n, cada_s=60, retraso_s=5, v=5.0):
    return [(T0 + timedelta(seconds=cada_s * i), 10.0 + v * cada_s * i,
             (None,) * 4 + (T0 + timedelta(seconds=cada_s * i + retraso_s),)) for i in range(n)]


def medir(fabrica, situados, retraso_max_s, segmentos=None):
    M = ep.MedidaPausas()
    ep.medir_viaje_pausas(M, fabrica, Pred(), 'S', REC, None, situados, [], '13', '20261209', segmentos=segmentos,
                          clave=CLAVE, retraso_max_s=retraso_max_s)
    return M


class TestRetrasoDeConsulta(unittest.TestCase):
    def test_retraso_fijo_en_milesimas_con_la_clave_de_la_ficha(self):
        t = T0.timestamp() + 0.7
        r = nav.retraso_consulta(CLAVE, t)
        self.assertEqual(r, (zlib.crc32(f'retraso|{CLAVE}|{int(t)}'.encode()) % 20001) / 1000)
        valores = [nav.retraso_consulta(f'v{i}|x', t + i) for i in range(2000)]
        self.assertGreaterEqual(min(valores), 0)
        self.assertLessEqual(max(valores), 20)
        self.assertAlmostEqual(sum(valores) / len(valores), 10, delta=0.6)
        self.assertEqual(nav.vistos(CLAVE, [t, t + 5], 0), [t, t + 5])

    def test_un_gps_posterior_nunca_se_ve_antes_que_el_anterior(self):
        base = T0.timestamp()
        for k in range(500):
            t1 = base + 1000 * k
            if t1 + 5 + nav.retraso_consulta(CLAVE, t1 + 5) < t1 + nav.retraso_consulta(CLAVE, t1):
                break
        else:
            self.fail('sin caso de inversión')
        v1, v2 = nav.vistos(CLAVE, [t1, t1 + 5])
        self.assertEqual(v1, t1 + nav.retraso_consulta(CLAVE, t1))
        self.assertEqual(v2, v1)

    def test_cada_intervalo_empieza_cuando_el_servidor_ve_el_gps(self):
        situados = viaje(8)
        segmentos = []
        medir(ep.dibujo_mapa, situados, 20, segmentos)
        recibidos = [p[4].timestamp() for _t, _m, p in situados]
        vistos = nav.vistos(CLAVE, recibidos, 20)
        tramos = [s for seg in segmentos for s in seg]
        self.assertEqual([s[0] for s in tramos], [v for v, w in zip(vistos, vistos[1:]) if w > v])
        self.assertTrue(all(s[0] < s[1] for s in tramos))
        self.assertTrue(any(v > r for v, r in zip(vistos, recibidos)))

    def test_hasta_verlo_el_servidor_sigue_con_el_dibujo_anterior(self):
        # Con retraso, el error del primer instante de cada intervalo es el del dibujo nuevo en ``visto``, no en
        # ``recibido``: el número de instantes cambia y con 0 vuelve a ser el de P1
        situados = viaje(8)
        sin = medir(ep.dibujo_mapa, situados, 0)
        acc = ep.Acumulador()
        ep.evaluar_viaje(acc, Pred(), 'S', REC, None, situados, linea='13')
        self.assertEqual(sin.errores, list(acc.errores[ep.ESTRATEGIA_MAPA]))
        con = medir(ep.dibujo_mapa, situados, 20)
        self.assertNotEqual(con.errores, sin.errores)

    def test_un_gps_visto_a_la_vez_que_el_siguiente_no_se_dibuja(self):
        llamadas = []

        def fabrica(ctx):
            llamadas.append(ctx['m0'])
            return ep.dibujo_mapa(ctx)
        situados = viaje(6, cada_s=60)
        recibidos = [p[4].timestamp() for _t, _m, p in situados]
        with mock.patch.object(nav, 'vistos', return_value=[recibidos[0], recibidos[1] + 70, recibidos[2] + 10,
                                                            recibidos[3], recibidos[4], recibidos[5]]):
            medir(fabrica, situados, 20)
        self.assertNotIn(situados[1][1], llamadas)
        # el último GPS también se dibuja (el servidor lo muestra hasta MAX_ESTIMACION_S; ficha P3), sin medirse
        self.assertEqual(llamadas, [situados[i][1] for i in (0, 2, 3, 4, 5)])


class TestAnclaje(unittest.TestCase):
    def contextos(self, fabrica_base, anclaje):
        vistos_ctx = []

        def fabrica(ctx):
            d = fabrica_base(ctx)
            vistos_ctx.append((dict(ctx), d))
            return d
        fabrica.anclaje = anclaje
        situados = viaje(5)
        medir(fabrica, situados, 20)
        return situados, vistos_ctx

    def test_el_candidato_arranca_en_visto_con_la_base_y_la_retencion_de_backend(self):
        situados, ctxs = self.contextos(ep.dibujo_mapa, True)
        recibidos = [p[4] for _t, _m, p in situados]
        primero = ctxs[0][0]
        self.assertEqual(primero['recibido'], recibidos[0])         # sin dibujo anterior: como el servidor
        self.assertEqual(primero['retener_s'], ep.RETENER_S)
        self.assertIsNone(primero['base'])
        for (ctx, _d), (_ca, dib_anterior), recibido in zip(ctxs[1:], ctxs, recibidos[1:]):
            visto = ctx['visto']
            self.assertEqual(ctx['recibido'], visto)
            self.assertAlmostEqual(ctx['retener_s'], ep.RETENER_S - (visto - recibido).total_seconds())
            self.assertEqual(ctx['base'], dib_anterior(visto))

    def test_la_referencia_conserva_su_regla(self):
        situados, ctxs = self.contextos(ep.dibujo_mapa, False)
        recibidos = [p[4] for _t, _m, p in situados]
        for (ctx, _d), (_ca, dib_anterior), recibido in zip(ctxs[1:], ctxs, recibidos[1:]):
            self.assertEqual(ctx['recibido'], recibido)
            self.assertEqual(ctx['retener_s'], ep.RETENER_S)
            self.assertEqual(ctx['base'], dib_anterior(ctx['visto'] - timedelta(seconds=1)))

    def test_dibujo_plan_llama_al_predictor_como_el_servidor(self):
        class Dib:
            def posicion(self, t):
                return 42.0

        class PredPlan:
            def dibujo(self, *a, **k):
                self.llamada = (a, k)
                return Dib()
        p = PredPlan()
        ctx = {'pred': p, 'shape': 'S', 'rec': REC, 'm0': 10.0, 'salida': T0, 'recibido': T0, 'retener_s': 200.0,
               'tope': 900.0, 'base': 5.0}
        self.assertEqual(ep.dibujo_plan(ctx)(T0), 42.0)
        self.assertEqual(p.llamada, (('S', REC, 10.0, T0, T0, 200.0, 900.0, 5.0), {'marcha': True}))
        self.assertTrue(ep.dibujo_plan.anclaje)
        self.assertIs(ep.cargar_candidato('plan'), ep.dibujo_plan)


def fila(clave, emitida_s, idx, prevista_s, real_s, linea='13', fecha='20261209'):
    e = round((T0.timestamp() + emitida_s) * 1000)
    return (clave, e, idx, f'P{idx}'), (linea, fecha, e + prevista_s * 1000,
                                        None if real_s is None else e + real_s * 1000)


def datos(filas):
    return dict(filas)


class TestGuardaDeLlegada(unittest.TestCase):
    def test_las_dos_versiones_se_puntuan_con_el_paso_de_las_corregidas(self):
        # Antiguas: previsto 300 s, su propio paso a 300 s (error 0 contra sí misma). Corregidas: previsto 310 s y
        # paso a 310 s. Contra la verdad corregida, las antiguas fallan 10 s y las corregidas 0
        a = datos([fila('v', 0, 3, 300, 300)])
        c = datos([fila('v', 0, 3, 310, 310)])
        r = ll.comparar(a, c)
        self.assertEqual(r['error']['antiguas']['mediana_abs_s'], 10)
        self.assertEqual(r['error']['corregidas']['mediana_abs_s'], 0)
        self.assertTrue(r['pasa'])

    def test_solo_cuentan_los_pares_con_prevision_de_las_dos_y_paso_de_las_corregidas(self):
        a = datos([fila('v', 0, 3, 300, 300), fila('v', 0, 4, 400, 400), fila('v', 0, 6, 600, 600),
                   fila('v', 0, 7, 700, 700)])
        c = datos([fila('v', 0, 3, 300, 300), fila('v', 0, 5, 500, 900),
                   fila('v', 0, 6, 600, None),          # sin paso con las corregidas: fuera
                   fila('v', 0, 7, 700, 3700)])         # paso de las corregidas a más de 60 min: fuera
        r = ll.comparar(a, c)
        self.assertEqual((r['pares_comunes'], r['solo_corregidas']), (1, 1))
        self.assertEqual(r['error']['corregidas']['p90_abs_s'], 0)

    def test_entra_un_par_que_solo_tiene_paso_con_las_corregidas(self):
        # Las posiciones antiguas no detectan el paso (real vacío), pero dieron previsión: el par cuenta, con la
        # verdad de las corregidas
        a = datos([fila('v', 0, 3, 300, None)])
        c = datos([fila('v', 0, 3, 320, 330)])
        r = ll.comparar(a, c)
        self.assertEqual((r['pares_comunes'], r['solo_corregidas']), (1, 0))
        self.assertEqual(r['error']['antiguas']['mediana_abs_s'], 30)
        self.assertEqual(r['error']['corregidas']['mediana_abs_s'], 10)

    def test_falla_si_empeora_el_conjunto(self):
        a = datos([fila(f'v{i}', i, 3, 300, 300) for i in range(50)])
        c = datos([fila(f'v{i}', i, 3, 303, 300) for i in range(50)])
        r = ll.comparar(a, c)
        self.assertFalse(r['pasa'])
        self.assertTrue(any('error mediano' in f for f in r['fallos']))

    def test_lineas_con_umbral_solo_desde_300_en_la_poblacion_comun(self):
        pocas_a = [fila(f'p{i}', i, 3, 300, 300, linea='9') for i in range(299)]
        pocas_c = [fila(f'p{i}', i, 3, 340, 300, linea='9') for i in range(299)]
        muchas = [fila(f'm{i}', i, 3, 300, 300, linea='5') for i in range(3000)]
        r = ll.comparar(datos(pocas_a + muchas), datos(pocas_c + muchas))
        self.assertFalse(r['lineas']['9']['con_umbral'])
        self.assertTrue(r['lineas']['5']['con_umbral'])
        self.assertFalse(any('línea 9' in f for f in r['fallos']))
        mas = [fila(f'q{i}', i, 3, 300, 300, linea='9') for i in range(1)]
        r = ll.comparar(datos(pocas_a + muchas + mas), datos(pocas_c + muchas + mas))
        self.assertTrue(any('línea 9' in f for f in r['fallos']))

    def test_ll_antes_pareado_por_el_restante_de_la_referencia(self):
        # Restante de las antiguas 300 s (dentro de 2–10 min); las corregidas dicen 30 s (fuera), pero el par cuenta
        # igual. El bus pasa a 200 s: las antiguas llegan 100 s antes de lo dicho, las corregidas no
        a = datos([fila(f'v{i}', i, 3, 300, 200) for i in range(400)])
        c = datos([fila(f'v{i}', i, 3, 30, 200) for i in range(400)])
        r = ll.comparar(a, c)
        t = r['ll_antes']['total']['']
        self.assertEqual((t['n'], t['antiguas'], t['corregidas']), (400, 1.0, 0.0))
        # Si las corregidas dicen más tarde de lo que pasa, empeora y falla: total, día y línea
        a2 = datos([fila(f'v{i}', i, 3, 300, 280) for i in range(400)])
        c2 = datos([fila(f'v{i}', i, 3, 400, 280) for i in range(400)])
        r = ll.comparar(a2, c2)
        self.assertEqual(r['ll_antes']['total']['']['dif_pp'], 100.0)
        self.assertIn('13', r['ll_antes']['prioritaria'])
        self.assertTrue(any('LL-ANTES total' in f for f in r['fallos']))
        self.assertTrue(any('LL-ANTES fecha 20261209' in f for f in r['fallos']))

    def test_exportar_y_leer(self):
        filas = []

        def evaluar(gtfs, viajes, pasos, retrasos, modelos, tablas_cabeceras=None, registro=None):
            registro('v|20261209', T0, 3, 'P3', '13', '20261209', T0 + timedelta(seconds=300),
                     T0 + timedelta(seconds=310))
            registro('v|20261209', T0, 4, 'P4', '13', '20261209', T0 + timedelta(seconds=400), None)
            filas.append(1)
        from operadores.dbus.backend.prediccion import evaluacion as ev
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ev, 'preparar', return_value=(None,) * 8), \
                mock.patch.object(ev, 'evaluar', side_effect=evaluar):
            ruta = os.path.join(d, 'x.csv.gz')
            self.assertEqual(ll.exportar(3, T0, None, ruta, mostrar=lambda t: None), 2)
            leido = ll.leer(ruta)
            e = round(T0.timestamp() * 1000)
            self.assertEqual(leido, {('v|20261209', e, 3, 'P3'): ('13', '20261209', e + 300000, e + 310000),
                                     ('v|20261209', e, 4, 'P4'): ('13', '20261209', e + 400000, None)})
            r = ll.comparar_ficheros(ruta, ruta)
            self.assertEqual((r['pares_comunes'], r['solo_corregidas']), (1, 0))
            with gzip.open(ruta, 'wt') as f:
                f.write('otra,cabecera\n')
            with self.assertRaises(ValueError):
                ll.leer(ruta)



class TestRegistroDeEvaluar(unittest.TestCase):
    def test_registra_las_paradas_por_delante_aunque_no_tengan_paso(self):
        from operadores.dbus.backend.historico import pasos_por_parada as hist
        from operadores.dbus.backend.historico.postgres import Retrasos
        from operadores.dbus.backend.prediccion import evaluacion as ev
        from tests.operadores.dbus.test_evaluacion import FECHA, SALIDA, Gtfs, puntos_viaje
        g = Gtfs()
        clave = f'T|{FECHA}'
        viajes = {clave: {'trip': 'T', 'fecha': FECHA, 'linea': '99', 'puntos': puntos_viaje(g._rec, 180)}}
        pasos = hist.calcular_pasos(g, viajes)
        modelo = hist.modelo_desde_pasos(g, viajes, pasos)
        retrasos = Retrasos([('T', FECHA, SALIDA - timedelta(minutes=5), 0)])
        pasos[clave] = [p for p in pasos[clave] if p[0] != 2]     # el árbol no detecta el paso por P2
        filas = []
        con = ev.evaluar(g, viajes, pasos, retrasos, {FECHA: modelo}, registro=lambda *a: filas.append(a))
        sin = ev.evaluar(g, viajes, pasos, retrasos, {FECHA: modelo})
        self.assertEqual(con.contadores, sin.contadores)           # registrar no cambia lo que se puntúa
        sin_paso = [f for f in filas if f[2] == 2]
        self.assertTrue(sin_paso)
        self.assertTrue(all(f[7] is None and f[3] == 'P2' for f in sin_paso))
        self.assertTrue(any(f[7] is not None for f in filas))


if __name__ == '__main__':
    unittest.main()
