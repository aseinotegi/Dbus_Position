"""Espera real en cada cabecera aprendida del histórico (``cabeceras.py``)."""

import unittest
from datetime import timedelta

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico.postgres import Retrasos
from operadores.dbus.backend.prediccion import cabeceras as cab
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion import viaje_anterior as va
from tests.operadores.dbus.test_viaje_anterior import A, B, FECHA, Gtfs, puntos


def obs(linea, cabecera, fecha, llegada, colchon, salida):
    return {'linea': linea, 'cabecera': cabecera, 'fecha': fecha, 'colchon': colchon,
            'retraso_llegada': llegada, 'retraso_salida': salida}


def linea_lenta(n=60, fecha='20261123'):
    """Línea 19 en P0: sale 60 s tarde aunque llegue a tiempo y necesita 120 s de vuelta."""
    lista = []
    for k in range(n):
        llegada = (k % 10) * 60                       # 0 a 9 min tarde
        colchon = 180
        lista.append(obs('19', 'P0', fecha, llegada, colchon, cab.prever(60, 120, llegada, colchon)))
    return lista


class TestAjuste(unittest.TestCase):
    def test_aprende_base_y_vuelta_de_la_cabecera(self):
        tabla = cab.ajustar(linea_lenta())
        self.assertEqual(tabla['cabeceras']['19|P0'][:2], [60, 120])
        self.assertEqual(cab.retraso_salida(tabla, '19', 'P0', 0, 180), 60)        # a tiempo: sale 1 min tarde
        self.assertEqual(cab.retraso_salida(tabla, '19', 'P0', 300, 180), 240)     # 5 min tarde: recupera 1 min

    def test_respaldo_por_linea_y_global(self):
        tabla = cab.ajustar(linea_lenta(n=30) + linea_lenta(n=35, fecha='20261124'))
        self.assertIn('19', tabla['lineas'])
        self.assertEqual(cab.parametros(tabla, '19', 'OTRA'), tuple(tabla['lineas']['19'][:2]))
        self.assertEqual(cab.parametros(tabla, '99', 'X'), tuple(tabla['global'][:2]))
        self.assertEqual(cab.parametros(None, '19', 'P0'), (0, va.VUELTA_MIN_S))  # sin tabla: regla fija

    def test_comparacion_sin_el_dia_evaluado(self):
        datos = linea_lenta(fecha='20261123') + linea_lenta(fecha='20261124')
        r = cab.comparar(datos)
        self.assertLess(r['aprendida']['mae_s'], 1)
        self.assertGreater(r['fija']['mae_s'], 30)
        # Con un solo día no hay con qué ajustar sin trampas: la regla fija
        self.assertEqual(cab.ajustar(datos, excluir_fecha='20261123')['fechas'], ['20261124'])

    def test_guardar_y_cargar(self):
        import tempfile
        from pathlib import Path
        ruta = Path(tempfile.mkdtemp()) / 'cabeceras.json'
        cab.guardar(cab.ajustar(linea_lenta()), ruta)
        self.assertEqual(cab.cargar(ruta)['cabeceras']['19|P0'][:2], [60, 120])
        ruta.write_text('{"version": 99}', encoding='utf-8')
        self.assertIsNone(cab.cargar(ruta))
        self.assertIsNone(cab.cargar(ruta.with_name('no-existe.json')))


class TestBusParadoEnCabecera(unittest.TestCase):
    TABLA = {'version': 1, 'cabeceras': {'99|P0': [90, 60, 50]}, 'lineas': {}, 'global': [0, 60, 0]}

    def test_regla(self):
        self.assertEqual(cab.retraso_en_cabecera(None, '99', 'P0', -30), 0)           # sin tabla: no sale antes
        self.assertEqual(cab.retraso_en_cabecera(self.TABLA, '99', 'P0', -30), 90)    # la línea sale 90 s tarde
        self.assertEqual(cab.retraso_en_cabecera(self.TABLA, '99', 'P0', 200), 200)   # ya va más tarde

    def test_evaluacion_con_la_base_de_la_cabecera(self):
        from tests.operadores.dbus.test_evaluacion import FECHA as F, Gtfs as GtfsEv, puntos_viaje
        # Espera 4 min en cabecera y sale 90 s tarde: con la base aprendida, la previsión en cabecera acierta
        g = GtfsEv()
        viajes = {f'T|{F}': {'trip': 'T', 'fecha': F, 'linea': '99',
                             'puntos': puntos_viaje(g._rec, 90, espera_cabecera_s=240)}}
        pasos = hist.calcular_pasos(g, viajes)
        r = Retrasos([('T', F, viajes[f'T|{F}']['puntos'][0][0] - timedelta(minutes=10), 0)])
        sin = ev.evaluar(g, viajes, pasos, r, {F: None}).metricas('situacion', 'en cabecera', 'retraso_actual')
        con = ev.evaluar(g, viajes, pasos, r, {F: None}, tablas_cabeceras={F: self.TABLA}).metricas(
            'situacion', 'en cabecera', 'retraso_actual')
        self.assertLess(con['mae_s'], sin['mae_s'])
        self.assertLess(con['mae_s'], 30)


class TestConDatosSinteticos(unittest.TestCase):
    """A llega 5 min tarde; B sale con el retraso que fije la cabecera real (simulada)."""

    def viajes(self, vuelta_real):
        g = Gtfs()
        hor_a = ev.horario_del_viaje(g, A, FECHA, g.recorrido('IDA'))
        hor_b = ev.horario_del_viaje(g, B, FECHA, g.recorrido('VUELTA'))
        sale_a = hor_a[0] + timedelta(seconds=300)
        llega_a = sale_a + (hor_a[-1] - hor_a[0])
        sale_b = max(hor_b[0], llega_a + timedelta(seconds=vuelta_real))
        return g, {f'{A}|{FECHA}': {'trip': A, 'fecha': FECHA, 'vehiculo': '601',
                                    'puntos': puntos(g.recorrido('IDA'), sale_a)},
                   f'{B}|{FECHA}': {'trip': B, 'fecha': FECHA, 'vehiculo': '601',
                                    'puntos': puntos(g.recorrido('VUELTA'), sale_b)}}

    def test_observa_el_par(self):
        g, viajes = self.viajes(vuelta_real=120)
        o = cab.observaciones(g, viajes, hist.calcular_pasos(g, viajes), va.Cadena(g))
        self.assertEqual(len(o), 1)
        self.assertEqual((o[0]['linea'], o[0]['cabecera'], o[0]['colchon']), ('99', 'P3', 120))
        self.assertAlmostEqual(o[0]['retraso_llegada'], 300, delta=20)
        self.assertAlmostEqual(o[0]['retraso_salida'], 300, delta=30)      # 300 − (120 − 120); ±30 s de interpolación

    def test_evaluacion_con_espera_aprendida(self):
        g, viajes = self.viajes(vuelta_real=120)
        pasos = hist.calcular_pasos(g, viajes)
        tabla = {'version': 1, 'cabeceras': {'99|P3': [0, 120, 50]}, 'lineas': {}, 'global': [0, 60, 0]}
        res = va.evaluar(g, viajes, pasos, Retrasos(), va.Cadena(g), vueltas=(60,), tablas_cabeceras={FECHA: tabla})
        self.assertLess(res.metricas('total', '', 'cabeceras')['mae_s'],
                        res.metricas('total', '', 'anterior_60')['mae_s'])
        prev = va.prever_siguiente(g, va.Cadena(g), A, FECHA, 300, cabeceras=tabla)
        self.assertEqual(prev[1], 300)
        self.assertEqual(va.prever_siguiente(g, va.Cadena(g), A, FECHA, 300)[1], 240)      # regla fija


if __name__ == '__main__':
    unittest.main()
