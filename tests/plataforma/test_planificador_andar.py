"""Último tramo a pie y rodeos (#216, Intxaurrondo → Boulevard con 0.77.0), sobre redes sintéticas pequeñas.

    X ──T1 Hendaia── O ──T1 Lasarte── K           todas en la misma latitud: K a 2 km al oeste de O, X a 1,6 km al este
    │ 111 m                            │ 33 m
    X2 ──13 (lenta, vuelve al centro)  K2 ──bus── destino
"""

import math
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

    def red(self, al_norte=0.0055):
        paradas = {
            'tren:O': parada('tren', 'O', LAT, -1.950),
            'tren:K': parada('tren', 'K', LAT, -1.975),
            'bus:K2': parada('bus', 'K2', LAT + 0.0003, -1.975),           # 33 m de K
            'bus:D': parada('bus', 'D', LAT + al_norte, -1.975),           # 611 m de K, 578 m de K2
        }
        return red_de(paradas, [
            patron('tren:T1', 'T1', ['tren:O', 'tren:K'], [[hm(8, 19), hm(8, 25)]]),
            patron('bus:7', 'BU07', ['bus:K2', 'bus:D'], [[hm(8, 40), hm(8, 44)]]),
        ])

    def test_el_bus_que_ahorra_mas_de_9_min_a_pie_va_primero(self):
        """#486: con D a 780 m de la estación, el tren y andar (13,5 min) llega 5,5 min antes que esperar al bus de
        una parada, que solo anda 34 s: el bus ahorra más de los 9 min a pie que compensan un transbordo (y de 1 min
        de empate), así que va primero, y llegar 5,5 min antes no basta para ofrecer además el paseo. Antes (#216) iba
        primero andar desde la estación. Con los 611 m de antes quedaba a 2 s del empate: se aleja del umbral."""
        plan, res = self.consultar(self.red(al_norte=0.0070), 'bus:D', hm(8, 15))
        self.assertEqual([self.lineas(plan, r) for r in res], [['T1', 'BU07']])
        self.assertEqual(res[0].rol, 'menos_a_pie')

    def test_andar_desde_la_estacion_si_el_bus_ahorra_menos_de_9_min(self):
        """El otro lado: con D a 500 m (unos 8,7 min a pie) el bus no ahorra ni los 9 min del transbordo: va primero
        bajarse del tren y andar, que además llega antes, y el bus no sale (llega después y no anda menos contando el
        transbordo)."""
        plan, res = self.consultar(self.red(al_norte=0.0045), 'bus:D', hm(8, 15))
        self.assertEqual([self.lineas(plan, r) for r in res], [['T1']])
        self.assertEqual([t.tipo for t in res[0].tramos], ['viaje', 'pie'])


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
    def test_un_rodeo_que_llega_bastante_antes_se_propone(self):
        plan, res = self.consultar(red_rodeo(llegada_13=hm(8, 35)), 'bus:D', hm(8, 15))
        self.assertEqual(self.lineas(plan, res[0]), ['T1', '13'])     # 11 min antes: el rodeo compensa


class TestSalidasGemelas(Base):
    """Dos salidas del mismo bus enlazan con el mismo tren y llegan a la misma hora: solo la que sale más tarde
    (revisión de #224: salía también la primera, «sal antes para llegar a la misma hora»)."""

    def test_solo_la_que_sale_mas_tarde(self):
        paradas = {
            'tren:O': parada('tren', 'O', LAT, -1.950),                    # el origen (lugar «O»)
            'bus:M': parada('bus', 'M', LAT, -1.965),
            'tren:M2': parada('tren', 'M2', LAT + 0.0003, -1.965),         # 33 m de M
            'tren:D': parada('tren', 'D', LAT, -2.000),
        }
        red = red_de(paradas, [
            patron('bus:1', '1', ['tren:O', 'bus:M'], [[hm(8, 0), hm(8, 8)], [hm(8, 10), hm(8, 18)]]),
            patron('tren:E', 'E1', ['tren:M2', 'tren:D'], [[hm(8, 30), hm(8, 45)]]),
        ])
        plan, res = self.consultar(red, 'tren:D', hm(7, 55))
        gemelas = [r for r in res if self.lineas(plan, r) == ['1', 'E1']]
        self.assertEqual([r.salida for r in gemelas], [hm(8, 10)])


M_LON = 111_320 * math.cos(math.radians(LAT))       # metros por grado de longitud a esta latitud


def al_oeste(lon, metros):
    return lon - metros / M_LON


class TestGemelaQueAndaPocoMenos(Base):
    """E1 de la batería (#228): salir 15 min antes para llegar igual y andar solo 140 m menos no se ofrece."""

    def test_solo_la_que_sale_mas_tarde(self):
        x1 = -1.975
        paradas = {
            'tren:O': parada('tren', 'O', LAT, -1.950),
            'bus:X1': parada('bus', 'X1', LAT, x1),
            'bus:X2': parada('bus', 'X2', LAT, al_oeste(x1, -140)),       # 140 m al este de X1
            'bus:D': parada('bus', 'D', LAT, -1.995),
        }
        red = red_de(paradas, [
            patron('bus:A', 'DG05', ['tren:O', 'bus:X1'], [[hm(8, 12), hm(8, 50)]]),
            patron('bus:A2', 'DG05A', ['tren:O', 'bus:X2'], [[hm(8, 27), hm(8, 55)]]),
            patron('bus:U', 'U', ['bus:X1', 'bus:D'], [[hm(9, 10), hm(9, 30)]]),
        ])
        plan = Planificador(red)
        o = paradas['tren:O']
        # destino a 350 m de D: las dos andan más de 400 m y el recargo por andar las desempata por coste
        res = plan.opciones(o['lat'], o['lon'], LAT, al_oeste(-1.995, 350), hm(7, 55), 3, ['tren:O'], None)
        llegan_igual = [r for r in res if self.lineas(plan, r)[-1:] == ['U']]
        self.assertEqual([r.salida for r in llegan_igual], [hm(8, 27)])


class TestRecargoPorAndarNoImponeTransbordo(Base):
    """E3 de la batería (#228, Azpeitia → Boulevard): andar 775 m desde la parada va antes que un transbordo para
    llegar menos de 3 min antes, como propone Google Maps. Con #486 el transbordo ya no sale: ahorra menos de 9 min a
    pie y llega menos de 10 min antes."""

    def test_directo_y_andar_antes_que_transbordo(self):
        k = -1.975
        destino = al_oeste(k, 775)
        paradas = {
            'tren:O': parada('tren', 'O', LAT, -1.900),
            'bus:K': parada('bus', 'K', LAT, k),
            'bus:K2': parada('bus', 'K2', LAT + 0.00027, k),               # 30 m de K
            'bus:Y': parada('bus', 'Y', LAT + 0.003, al_oeste(k, 220)),
            'bus:S': parada('bus', 'S', LAT, al_oeste(destino, -334)),     # 334 m del destino
        }
        red = red_de(paradas, [
            patron('bus:UK', 'UK01', ['tren:O', 'bus:K'], [[hm(7, 46), hm(8, 40)]]),
            patron('bus:33', '33', ['bus:K2', 'bus:Y', 'bus:S'], [[hm(8, 42), hm(8, 43, 30), hm(8, 45)]]),
        ])
        plan = Planificador(red)
        o = paradas['tren:O']
        res = plan.opciones(o['lat'], o['lon'], LAT, destino, hm(7, 30), 3, ['tren:O'], None)
        self.assertEqual(self.lineas(plan, res[0]), ['UK01'])
        self.assertNotIn(['UK01', '33'], [self.lineas(plan, r) for r in res])


if __name__ == '__main__':
    unittest.main()
