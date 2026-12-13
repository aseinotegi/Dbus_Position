"""Último tramo a pie y rodeos (#216, Intxaurrondo → Boulevard con 0.77.0), sobre redes sintéticas pequeñas.

    X ──T1 Hendaia── O ──T1 Lasarte── K           todas en la misma latitud: K a 2 km al oeste de O, X a 1,6 km al este
    │ 111 m                            │ 33 m
    X2 ──13 (lenta, vuelve al centro)  K2 ──bus── destino
"""

import unittest

from plataforma.planificador.raptor import Planificador
from plataforma.red_multimodal.red import calcular_transbordos

H = 3600
LAT = 43.320


def parada(operador, nombre, lat, lon):
    return {'nombre': nombre, 'lat': lat, 'lon': lon, 'operador': operador,
            'modos': ['tren' if operador == 'tren' else 'bus']}


def patron(pid, linea, paradas, horas):
    viajes = [{'id': f'{pid}-{n}', 'llegadas': h, 'salidas': h, 'sube': None, 'baja': None}
              for n, h in enumerate(horas)]
    return {'id': pid, 'operador': pid.split(':')[0], 'linea': linea, 'modo': 'bus', 'destino': paradas[-1],
            'paradas': paradas, 'viajes': viajes}


def hm(h, m, s=0):
    return h * H + m * 60 + s


def red_de(paradas, patrones):
    red = {'fecha': '2026-12-14', 'paradas': paradas, 'patrones': patrones}
    red['transbordos'] = calcular_transbordos(paradas)
    return red


class Base(unittest.TestCase):
    def lineas(self, plan, it):
        return [plan.patrones[t.patron]['datos']['linea'] for t in it.tramos if t.tipo == 'viaje']

    def consultar(self, red, destino, salida):
        """Del lugar «O» (su estación) al lugar del destino (su parada), como cuando se buscan por nombre."""
        plan = Planificador(red)
        o, d = red['paradas']['tren:O'], red['paradas'][destino]
        res = plan.opciones(o['lat'], o['lon'], d['lat'], d['lon'], salida, 3, ['tren:O'], [destino])
        return plan, res


class TestAndarElUltimoTramo(Base):
    """Bajarse del tren y andar 611 m llega antes que esperar un bus de una parada (Kontxa-Zentroa → Boulevard)."""

    def red(self):
        paradas = {
            'tren:O': parada('tren', 'O', LAT, -1.950),
            'tren:K': parada('tren', 'K', LAT, -1.975),
            'bus:K2': parada('bus', 'K2', LAT + 0.0003, -1.975),           # 33 m de K
            'bus:D': parada('bus', 'D', LAT + 0.0055, -1.975),             # 611 m de K, 578 m de K2
        }
        return red_de(paradas, [
            patron('tren:T1', 'T1', ['tren:O', 'tren:K'], [[hm(8, 19), hm(8, 25)]]),
            patron('bus:7', 'BU07', ['bus:K2', 'bus:D'], [[hm(8, 40), hm(8, 44)]]),
        ])

    def test_anda_desde_la_estacion_si_llega_antes(self):
        plan, res = self.consultar(self.red(), 'bus:D', hm(8, 15))
        self.assertTrue(res)
        primera = res[0]
        self.assertEqual(self.lineas(plan, primera), ['T1'])
        self.assertEqual([t.tipo for t in primera.tramos], ['viaje', 'pie'])
        self.assertLess(primera.llegada, hm(8, 37))                    # 08:25 + unos 10 min andando, no 08:44
        # La opción con el bus, que anda casi 600 m menos, se sigue ofreciendo como alternativa
        self.assertIn(['T1', 'BU07'], [self.lineas(plan, r) for r in res])


def red_rodeo(llegada_13=hm(8, 55)):
    paradas = {
        'tren:O': parada('tren', 'O', LAT, -1.950),
        'tren:K': parada('tren', 'K', LAT, -1.975),
        'tren:X': parada('tren', 'X', LAT, -1.930),
        'bus:K2': parada('bus', 'K2', LAT + 0.0003, -1.975),
        'bus:X2': parada('bus', 'X2', LAT + 0.0010, -1.930),           # 111 m de X
        'bus:D': parada('bus', 'D', LAT, -1.995),                      # 1,6 km de K: no se llega andando
    }
    return red_de(paradas, [
        patron('tren:T1', 'T1', ['tren:O', 'tren:K'], [[hm(8, 19), hm(8, 25)]]),
        patron('tren:T1h', 'T1', ['tren:O', 'tren:X'], [[hm(8, 21), hm(8, 26)]]),
        patron('bus:7', 'BU07', ['bus:K2', 'bus:D'], [[hm(8, 30), hm(8, 46)]]),
        patron('bus:13', '13', ['bus:X2', 'bus:D'], [[hm(8, 31), llegada_13]]),
    ])


class TestRodeo(Base):
    """T1 hacia Hendaia dos paradas y la 13 de vuelta al centro: sale 2 min después y llega 9 después."""

    def test_no_propone_el_rodeo(self):
        plan, res = self.consultar(red_rodeo(), 'bus:D', hm(8, 15))
        self.assertTrue(res)
        self.assertEqual(self.lineas(plan, res[0]), ['T1', 'BU07'])
        self.assertNotIn(['T1', '13'], [self.lineas(plan, r) for r in res])


class TestRodeoQueCompensa(Base):
    def test_un_rodeo_que_llega_10_min_antes_se_propone(self):
        plan, res = self.consultar(red_rodeo(llegada_13=hm(8, 35)), 'bus:D', hm(8, 15))
        self.assertEqual(self.lineas(plan, res[0]), ['T1', '13'])     # 11 min antes: el rodeo compensa


if __name__ == '__main__':
    unittest.main()
