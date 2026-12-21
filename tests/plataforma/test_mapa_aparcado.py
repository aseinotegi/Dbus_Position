"""Servidor del mapa: un bus aparcado que sigue anunciando un viaje ya terminado no se pinta (#515).

El 21/12/2026 Dbus seguía publicando el vehículo 491 aparcado con el viaje de la B1 de la madrugada del domingo: GPS
fresco cada pocos minutos, el bus quieto y más de 32 h de «retraso». Ese bus no está haciendo la B1: no sale en el
mapa, ni en el feed de previsiones. Un bus que va 24 min tarde sí sigue saliendo.
"""

import unittest
from datetime import datetime, timedelta, timezone

from tests.plataforma.test_plan_dibujo_mapa import A_250_M, motor, poner, vehiculo

RELOJ = datetime(2026, 12, 21, 11, 55, tzinfo=timezone.utc)     # lunes 21/12, 12:55 en Gipuzkoa
GPS = RELOJ - timedelta(seconds=30)
BUHO = 'B1-domingo'          # B1 que sale a las 04:30 del domingo 20/12
NORMAL = 'L5-lunes'          # sale a las 12:30 del lunes 21/12


def tiempos(salida_s):
    return [(f'P{k}', salida_s + 100 * k) for k in range(4)]


def motor_con_horario():
    """El motor de las pruebas del plan, con el horario real de cada viaje según su fecha de servicio."""
    m = motor()
    del m.horario                                   # el de verdad: horario del viaje en su fecha de servicio
    m.gtfs.resumen = {'tiempos': {BUHO: tiempos(4 * 3600 + 30 * 60), NORMAL: tiempos(12 * 3600 + 30 * 60)}}
    m.fecha_viaje = {BUHO: '20261220', NORMAL: '20261221'}
    m.horarios = {}
    m.tabla_cabeceras = lambda: None
    m.reloj = RELOJ
    return m


def ids(m):
    m.respuestas.clear()
    return {v['id']: v for v in m.datos()['vehiculos']}


class TestBusAparcado(unittest.TestCase):
    def test_buho_del_domingo_con_gps_del_lunes_no_sale_en_el_mapa(self):
        m = motor_con_horario()
        m.retrasos = {BUHO: {'retraso_s': 116700}}
        poner(m, vehiculo('491', A_250_M, GPS, GPS, viaje=BUHO), vehiculo('402', A_250_M, GPS, GPS, viaje=NORMAL))
        self.assertNotIn('491', ids(m))
        self.assertIn('402', ids(m))

    def test_buho_aparcado_no_alimenta_el_feed_de_previsiones(self):
        m = motor_con_horario()
        poner(m, vehiculo('491', A_250_M, GPS, GPS, viaje=BUHO), vehiculo('402', A_250_M, GPS, GPS, viaje=NORMAL))
        por_viaje, _ = m.buses_por_viaje(RELOJ)
        self.assertEqual(set(por_viaje), {NORMAL})

    def test_aparcado_fuera_del_recorrido_con_el_retraso_de_dbus_no_sale(self):
        # En las cocheras el GPS queda lejos del trazado: no hay retraso por GPS y manda el que publica Dbus
        m = motor_con_horario()
        m.retrasos = {BUHO: {'retraso_s': 116700}}
        lejos = vehiculo('491', A_250_M, GPS, GPS, viaje=BUHO)
        lejos['lat'] += 0.01                                            # ~1,1 km al norte
        poner(m, lejos)
        self.assertNotIn('491', ids(m))


class TestRetrasoNormal(unittest.TestCase):
    def test_bus_con_24_min_de_retraso_sigue_saliendo_con_su_retraso(self):
        m = motor_con_horario()
        m.retrasos = {NORMAL: {'retraso_s': 1400}}
        poner(m, vehiculo('402', A_250_M, GPS, GPS, viaje=NORMAL))
        v = ids(m)['402']
        self.assertEqual(v['retraso_s'], 1400)
        self.assertAlmostEqual(v['retraso_gps_s'], 1420, delta=30)     # 12:54:30 frente a 12:30:50 programada
        por_viaje, _ = m.buses_por_viaje(RELOJ)
        self.assertEqual(set(por_viaje), {NORMAL})

    def test_fuera_del_recorrido_sin_retraso_de_dbus_sigue_saliendo(self):
        m = motor_con_horario()
        lejos = vehiculo('402', A_250_M, GPS, GPS, viaje=NORMAL)
        lejos['lat'] += 0.01
        poner(m, lejos)
        self.assertIn('402', ids(m))


if __name__ == '__main__':
    unittest.main()
