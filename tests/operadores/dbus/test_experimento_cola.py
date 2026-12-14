"""Experimento #260 (cola de errores de llegada) con datos sintéticos: mide lo mismo que la evaluación oficial y
ajusta cada día sin mirarlo."""

import random
import unittest
from datetime import timedelta

from experimentos.cola_llegada import combinado as cl
from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico.postgres import Retrasos
from operadores.dbus.backend.prediccion import evaluacion as ev
from tests.operadores.dbus.test_evaluacion import FECHA, SALIDA, Gtfs

FECHAS = (FECHA, '20261124', '20261125')              # lunes, martes y miércoles


def puntos(rec, salida, retraso_s, velocidad, cada_s=60, espera_cabecera_s=0):
    """GPS cada ``cada_s`` de un bus que sale ``retraso_s`` tarde a ``velocidad`` m/s; se recibe 100 s después."""
    salida_real = salida + timedelta(seconds=retraso_s)
    t = salida_real - timedelta(seconds=espera_cabecera_s)
    lista = []
    while True:
        metros = max(0.0, (t - salida_real).total_seconds()) * velocidad
        if metros > rec.largo:
            return lista
        lat, lon = rec.punto_en(metros)
        lista.append((t, lat, lon, None, t + timedelta(seconds=100)))
        t += timedelta(seconds=cada_s)


def historico(g):
    """Tres días del viaje T: distinto retraso, ritmo y espera en cabecera cada día."""
    viajes, retrasos = {}, []
    for k, (fecha, retraso, velocidad, espera) in enumerate(zip(FECHAS, (180, 0, 60), (5.0, 4.0, 6.0), (0, 240, 60))):
        salida = SALIDA + timedelta(days=k)
        pts = puntos(g._rec, salida, retraso, velocidad, espera_cabecera_s=espera)
        viajes[f'T|{fecha}'] = {'trip': 'T', 'fecha': fecha, 'linea': '99', 'puntos': pts}
        retrasos.append(('T', fecha, pts[0][0] - timedelta(minutes=5), 0))
    return viajes, Retrasos(retrasos)


def sinteticas(filas):
    """Previsiones a mano: cada fila (fecha, linea, parada, cabecera, h_prev, e_c, e_d[, rest_d])."""
    prev = cl.Previsiones()
    for fila in filas:
        fecha, linea, parada, cab, h, e_c, e_d = fila[:7]
        prev.anadir(fecha=fecha, linea=linea, parada=parada, en_cabecera=cab, dia='L', franja='07–10', h_real=h,
                    h_prev=h, rest_d=fila[7] if len(fila) > 7 else h, e_c=e_c, e_d=e_d)
    return prev


def mae(errores):
    return sum(abs(e) for e in errores) / len(errores)


class TestMismaMedidaQueLaEvaluacion(unittest.TestCase):
    def test_c_y_d_coinciden_con_evaluar(self):
        # Si el experimento midiera distinto que la evaluación oficial, cualquier mejora sería un espejismo
        g = Gtfs()
        viajes, retrasos = historico(g)
        pasos = hist.calcular_pasos(g, viajes)
        modelos = ev.modelos_validacion_cruzada(g, viajes, pasos)
        oficial = ev.evaluar(g, viajes, pasos, retrasos, modelos)
        prev = cl.extraer(g, viajes, pasos, retrasos, modelos)
        self.assertEqual(len(prev), oficial.contadores['comparadas'])
        self.assertGreater(len(prev), 10)
        self.assertEqual(cl.metricas(prev.e_c), oficial.metricas('total', '', 'retraso_actual'))
        self.assertEqual(cl.metricas(prev.e_d), oficial.metricas('total', '', 'tramos'))
        self.assertEqual(sorted(set(prev.fechas)), sorted(FECHAS))
        self.assertIn(1, prev.sit, 'hay previsiones en cabecera')

    def test_sin_retraso_de_dbus_no_se_compara(self):
        g = Gtfs()
        viajes, _ = historico(g)
        pasos = hist.calcular_pasos(g, viajes)
        prev = cl.extraer(g, viajes, pasos, Retrasos([]), ev.modelos_validacion_cruzada(g, viajes, pasos))
        self.assertEqual(len(prev), 0)

    def test_metricas_iguales_a_las_oficiales(self):
        rnd = random.Random(7)
        errores = [rnd.gauss(-5, 90) for _ in range(997)]
        res = ev.Resultados()
        for e in errores:
            res.anotar('x', e)
        from array import array
        self.assertEqual(cl.metricas(array('f', errores)), cl.metricas(errores))
        oficial = res.metricas('total', '', 'x')
        propio = cl.metricas(res.grupos[('total', '', 'x')])
        self.assertEqual(propio, oficial)


class TestCubos(unittest.TestCase):
    def test_limites(self):
        self.assertEqual([cl.cubo(s) for s in (-30, 0, 179, 180, 599, 600, 2399, 2400, 5000)],
                         [0, 0, 0, 1, 2, 3, 4, 5, 5])


class TestValidacionCruzada(unittest.TestCase):
    def test_mezcla_aprende_quien_acierta_en_cada_situacion(self):
        # En ruta acierta D y en cabecera acierta C: H1 debe ganar a los dos
        rnd = random.Random(1)
        filas = []
        for f in FECHAS:
            for _ in range(300):
                filas.append((f, '1', 'P', False, 400, rnd.gauss(0, 120), rnd.gauss(0, 20)))
                filas.append((f, '1', 'P', True, 400, rnd.gauss(0, 20), rnd.gauss(0, 120)))
        prev = sinteticas(filas)
        errores, parametros = cl.validacion_cruzada(prev, mostrar=lambda *_: None)
        self.assertLess(mae(errores['H1']), mae(errores['C']) * 0.7)
        self.assertLess(mae(errores['H1']), mae(errores['D']) * 0.7)
        pesos = parametros[FECHA]['pesos_h1']
        self.assertGreaterEqual(pesos[str((0, cl.cubo(400), 0))], 0.9)       # en ruta, casi todo D
        self.assertLessEqual(pesos[str((1, cl.cubo(400), 0))], 0.1)          # en cabecera, casi todo C

    def test_cada_dia_se_ajusta_sin_mirarlo(self):
        # Solo el primer día acierta D; los otros dos, C. El peso del primer día sale de los otros: C pura
        filas = []
        for f in FECHAS:
            buena_d = f == FECHA
            for k in range(200):
                ruido = 100 if k % 2 else -100
                filas.append((f, '1', 'P', False, 400, 0 if not buena_d else ruido, ruido if not buena_d else 0))
        prev = sinteticas(filas)
        _errores, parametros = cl.validacion_cruzada(prev, con_h3=False, mostrar=lambda *_: None)
        self.assertEqual(parametros[FECHA]['pesos_h1'][str((0, cl.cubo(400), 0))], 0.0)
        self.assertEqual(parametros['20261124']['pesos_h1'][str((0, cl.cubo(400), 0))], 0.0)

    def test_correccion_por_parada(self):
        # La parada X tiene +300 s de sesgo todos los días; Y no tiene sesgo y Z pocas observaciones
        rnd = random.Random(3)
        filas = []
        for f in FECHAS:
            for _ in range(100):
                filas.append((f, '46', 'X', False, 300, 300 + rnd.gauss(0, 30), 300 + rnd.gauss(0, 30)))
                filas.append((f, '46', 'Y', False, 300, rnd.gauss(0, 30), rnd.gauss(0, 30)))
            for _ in range(10):
                filas.append((f, '46', 'Z', False, 300, 300.0, 300.0))
        prev = sinteticas(filas)
        errores, _ = cl.validacion_cruzada(prev, con_h3=False, mostrar=lambda *_: None)
        en = {p: [i for i in range(len(prev)) if prev.paradas[prev.parada[i]] == f'46|{p}'] for p in 'XYZ'}
        x_h1 = mae([errores['H1'][i] for i in en['X']])
        x_h2 = mae([errores['H1+H2'][i] for i in en['X']])
        self.assertLess(x_h2, x_h1 * 0.6)                    # encogido: no lo quita entero, pero casi
        self.assertAlmostEqual(mae([errores['H1+H2'][i] for i in en['Z']]),
                               mae([errores['H1'][i] for i in en['Z']]), places=3)   # < 50: no se toca

    def test_factor_de_tramos(self):
        # D se queda un 10 % corto en el tiempo restante; C falla al azar: H3 debe acercar el factor a 1,1
        rnd = random.Random(5)
        filas = []
        for f in FECHAS:
            for _ in range(400):
                real = rnd.uniform(1300, 2300)
                prevista_d = real / 1.1
                filas.append((f, '33', 'P', False, 1500, rnd.gauss(0, 200), prevista_d - real, prevista_d))
        prev = sinteticas(filas)
        errores, parametros = cl.validacion_cruzada(prev, mostrar=lambda *_: None)
        factores = parametros[FECHA]['factor_h3']
        self.assertAlmostEqual(next(iter(factores.values())), 1.10, delta=0.021)
        self.assertLess(mae(errores['H1+H3']), mae(errores['H1']) * 0.5)

    def test_resumen_y_criterios(self):
        rnd = random.Random(9)
        filas = [(f, ln, 'P', False, 400, rnd.gauss(0, 100), rnd.gauss(0, 40))
                 for f in FECHAS for ln in ('1', '2') for _ in range(200)]
        prev = sinteticas(filas)
        errores, _ = cl.validacion_cruzada(prev, mostrar=lambda *_: None)
        res = cl.resumir(prev, errores)
        c = res['comprobacion']['H1']
        self.assertEqual(c['dias'], 3)
        self.assertEqual(c['dias_gana_p90'], 3)
        self.assertLess(c['delta_p90_s'], 0)
        self.assertEqual(c['lineas_que_empeoran'], [])
        self.assertIn('| H1 |', cl.informe(res))


if __name__ == '__main__':
    unittest.main()
