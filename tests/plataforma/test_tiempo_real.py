"""Aplicar horas previstas a la red multimodal y planificar con ellas."""

import types
import unittest
from datetime import timedelta
from unittest import mock

from plataforma.planificador.raptor import Planificador
from plataforma.tiempo_real import previsto
from tests.plataforma.test_planificador import H, red_prueba


class TestAplicar(unittest.TestCase):
    def setUp(self):
        self.red = red_prueba()                      # fecha 2026-12-02; bus 1: b1 08:00/08:10/08:20, b2 +30 min
        self.base = previsto.medianoche_utc(self.red['fecha'])
        self.ahora = self.base + timedelta(hours=7, minutes=50)

    def utc(self, segundos):
        return self.base + timedelta(seconds=segundos)

    def viaje(self, red, vid):
        return next(v for p in red['patrones'] for v in p['viajes'] if v['id'] == vid)

    def test_retraso_uniforme_y_programado_conservado(self):
        red = previsto.aplicar(self.red, {'bus': {'b1': {'retraso_s': 240, 'origen': 'GPS'}}}, self.ahora)
        b1 = self.viaje(red, 'b1')
        self.assertEqual(b1['salidas'], [8 * H + 240, 8 * H + 840, 8 * H + 1440])
        self.assertEqual(b1['salidas_prog'], [8 * H, 8 * H + 600, 8 * H + 1200])
        self.assertEqual(b1['tiempo_real'], 'GPS')
        self.assertNotIn('tiempo_real', self.viaje(red, 'b2'))           # sin previsión: programado
        self.assertEqual(red['tiempo_real']['viajes'], {'bus': 1})
        self.assertEqual(self.viaje(self.red, 'b1')['salidas'][0], 8 * H)  # la red original no se toca

    def test_hora_por_parada_y_monotonia(self):
        prev = {'tren': {'t1': {'retraso_s': 0, 'paradas': {'D': (self.utc(8 * H + 1500), self.utc(8 * H + 1500))}}}}
        red = previsto.aplicar(self.red, prev, self.ahora)
        t1 = self.viaje(red, 't1')
        self.assertEqual(t1['llegadas'], [8 * H + 900, 8 * H + 1500])
        # Una hora por parada anterior a la de la parada previa se corrige: el viaje no va hacia atrás
        prev = {'tren': {'t1': {'retraso_s': 600, 'paradas': {'D': (self.utc(8 * H + 1000), None)}}}}
        t1 = self.viaje(previsto.aplicar(self.red, prev, self.ahora), 't1')
        self.assertGreaterEqual(t1['llegadas'][1], t1['salidas'][0])

    def test_adelantamiento_separa_patrones(self):
        # b1 con 35 min de retraso pasa a ir detrás de b2: deben quedar en patrones distintos
        red = previsto.aplicar(self.red, {'bus': {'b1': {'retraso_s': 2100}}}, self.ahora)
        bus1 = [p for p in red['patrones'] if p['linea'] == '1']
        for p in bus1:
            for a, b in zip(p['viajes'], p['viajes'][1:]):
                self.assertTrue(all(x <= y for x, y in zip(a['salidas'], b['salidas'])))
        self.assertEqual(sum(len(p['viajes']) for p in bus1), 2)

    def test_planificar_con_retraso(self):
        # El bus 1 de las 08:00 va 10 min tarde: ya no llega al tren de las 08:15 y gana el bus 2 directo
        red = previsto.aplicar(self.red, {'bus': {'b1': {'retraso_s': 600}}}, self.ahora)
        res = Planificador(red).planificar(43.300, -1.980, 43.400, -1.900, 7 * H + 55 * 60)
        self.assertEqual(res[0].llegada // 60, (8 * H + 2400) // 60)



def proveedor(previsiones, **extra):
    """Un operador falso con tiempo real para ``previsto.recoger``."""
    return types.SimpleNamespace(__name__='falso', CARPETAS=('bus',), previsiones=lambda con, ahora: previsiones,
                                 **extra)


class TestRetrasoImposible(unittest.TestCase):
    """#515: el 491 aparcado anunciaba la B1 del domingo con 32 h de retraso; no puede mover un viaje de hoy."""

    def recoger(self, modulo):
        with mock.patch.object(previsto, 'proveedores', return_value=[(modulo.CARPETAS, modulo)]):
            return previsto.recoger(None, None)['bus']

    def test_bus_con_32_h_de_retraso_no_da_prevision(self):
        prev = self.recoger(proveedor({'buho': {'retraso_s': 116700}, 'b1': {'retraso_s': 1200}}))
        self.assertEqual(set(prev), {'b1'})

    def test_bus_adelantado_2_h_tampoco(self):
        self.assertEqual(self.recoger(proveedor({'b1': {'retraso_s': -7300}})), {})

    def test_retraso_normal_y_de_2_h_justas_siguen(self):
        prev = self.recoger(proveedor({'b1': {'retraso_s': 1200}, 'b2': {'retraso_s': 7200}, 'b3': {}}))
        self.assertEqual(set(prev), {'b1', 'b2', 'b3'})

    def test_operador_sin_limite_conserva_todo(self):
        prev = self.recoger(proveedor({'t1': {'retraso_s': 3 * 3600}}, MAX_RETRASO_S=None))
        self.assertEqual(set(prev), {'t1'})

    def test_dbus_usa_el_limite_y_los_trenes_no(self):
        from operadores.dbus.backend import tiempo_real as dbus
        from operadores.euskotren.backend import tiempo_real as euskotren
        from operadores.renfe.backend import tiempo_real as renfe
        self.assertEqual(getattr(dbus, 'MAX_RETRASO_S', previsto.MAX_RETRASO_S), 7200)
        self.assertIsNone(renfe.MAX_RETRASO_S)
        self.assertIsNone(euskotren.MAX_RETRASO_S)


if __name__ == '__main__':
    unittest.main()
