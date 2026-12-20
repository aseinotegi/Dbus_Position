"""Esperas de transbordo y «solo a pie» (#251, Boulevard → Intxaurrondo a las 00:05), sobre redes sintéticas.

    O ──búho BI43G 00:27── X        X a 1,4 km al oeste de O; el destino D, a 2,5 km (43 min andando)
                           │ 30 m
                           X2 ──T1 05:20── D

Antes salía «búho + 4 h 40 min esperando al topo» como primera opción, y nunca «solo a pie» (más de 1,6 km).
"""

import unittest

from plataforma.planificador.raptor import Planificador
from tests.plataforma.test_planificador_andar import LAT, al_oeste, hm, parada, patron, red_de

O = -1.950
UNA_HORA = 3600


def espera_mas_larga(it):
    """De bajarse (o llegar andando a la parada) a subir al vehículo siguiente, la espera más larga del viaje."""
    tramos = it.tramos
    esperas = [b.salida - a.llegada for i, (a, b) in enumerate(zip(tramos, tramos[1:]))
               if b.tipo == 'viaje' and any(t.tipo == 'viaje' for t in tramos[:i + 1])]
    return max(esperas, default=0)


class Base(unittest.TestCase):
    def consultar(self, paradas, patrones, salida, destino='tren:D', n=3):
        red = red_de(paradas, patrones)
        plan = Planificador(red)
        o, d = paradas['bus:O'], paradas[destino]
        res = plan.opciones(o['lat'], o['lon'], d['lat'], d['lon'], salida, n, ['bus:O'], [destino])
        lineas = [[plan.patrones[t.patron]['datos']['linea'] for t in r.tramos if t.tipo == 'viaje'] for r in res]
        return res, lineas

    def assertSinEsperasLargas(self, res):
        self.assertEqual([r for r in res if espera_mas_larga(r) > UNA_HORA], [])


def noche(destino_m=2485, buhos=(hm(0, 27),)):
    x = al_oeste(O, destino_m - 1085)                            # de X al destino hay 1.085 m: no se llega andando
    paradas = {
        'bus:O': parada('bus', 'O', LAT, O),
        'bus:X': parada('bus', 'X', LAT, x),
        'tren:X2': parada('tren', 'X2', LAT + 0.00027, x),       # 30 m de X
        'tren:D': parada('tren', 'D', LAT, al_oeste(O, destino_m)),
    }
    patrones = [
        patron('bus:43', 'BI43G', ['bus:O', 'bus:X'], [[h, h + 13 * 60] for h in buhos]),
        patron('tren:T1', 'T1', ['tren:X2', 'tren:D'], [[hm(5, 20), hm(5, 30)]]),
    ]
    return paradas, patrones


class TestNocheSinEsperaLarga(Base):
    def test_no_propone_esperar_al_topo_y_ofrece_ir_a_pie(self):
        paradas, patrones = noche()
        res, lineas = self.consultar(paradas, patrones, hm(0, 5))
        self.assertSinEsperasLargas(res)
        self.assertTrue(res)
        andando = res[0]
        self.assertEqual(lineas[0], [])                                       # la primera: ir andando
        self.assertEqual((andando.salida, len(andando.tramos)), (hm(0, 5), 1))
        self.assertTrue(hm(0, 40) < andando.llegada < hm(0, 55))              # unos 43 min

    def test_el_buho_que_no_espera_y_no_43_min_a_pie(self):
        """#486: andando se llega a las 00:48 y en el búho a las 00:57; 43 min a pie para llegar 9 min antes ya no se
        ofrece (hace falta llegar 20 min antes). Antes salían los dos (#251)."""
        paradas, patrones = noche()
        paradas['bus:D2'] = parada('bus', 'D2', LAT + 0.0009, paradas['tren:D']['lon'])   # 100 m del destino
        patrones.append(patron('bus:N', 'N', ['bus:O', 'bus:D2'], [[hm(0, 40), hm(0, 55)]]))
        res, lineas = self.consultar(paradas, patrones, hm(0, 5))
        self.assertSinEsperasLargas(res)
        self.assertEqual(lineas, [['N']])

    def test_busca_la_salida_que_enlaza_sin_esperar_mas_de_una_hora(self):
        """Búhos cada media hora: solo los de las 04:27 y 04:57 enlazan con el primer topo. Andar no es opción
        (6 km, más de 90 min). Antes se paraba en los primeros búhos, todos con más de una hora de espera."""
        paradas, patrones = noche(destino_m=6000, buhos=[hm(0, 27) + 1800 * i for i in range(10)])
        res, lineas = self.consultar(paradas, patrones, hm(0, 5))
        self.assertSinEsperasLargas(res)
        self.assertIn(['BI43G', 'T1'], lineas)
        self.assertTrue(all(r.salida >= hm(4, 27) for r in res if r.vehiculos))


class TestDeDiaSinEsperaLarga(Base):
    def test_una_espera_de_70_min_no_se_propone(self):
        paradas, patrones = noche(destino_m=6000, buhos=[hm(10, 0)])
        patrones[1] = patron('tren:T1', 'T1', ['tren:X2', 'tren:D'], [[hm(11, 23), hm(11, 33)]])
        res, _ = self.consultar(paradas, patrones, hm(9, 55))
        self.assertSinEsperasLargas(res)


def corto(bus=(hm(8, 2), hm(8, 8))):
    """Un bus directo de O a D, a 1.150 m (20 min andando)."""
    paradas = {'bus:O': parada('bus', 'O', LAT, O), 'tren:D': parada('tren', 'D', LAT, al_oeste(O, 1150))}
    return paradas, [patron('bus:1', '1', ['bus:O', 'tren:D'], [list(bus)])]


class TestSoloAPie(Base):
    def test_andar_20_min_no_sale_si_el_bus_anda_menos_y_llega_antes(self):
        """#488: ir andando (20 min, 8:20) anda más y llega más tarde que el bus desde la puerta (8:08): está dominado y
        no se enseña. Antes se ofrecía en el último hueco."""
        res, lineas = self.consultar(*corto(), hm(8, 0))
        self.assertEqual(lineas, [['1']])


class TestSoloAPieLimites(Base):
    """Lo que ya se cumplía y se conserva."""

    def test_andar_43_min_no_se_ofrece_si_el_transporte_llega_antes(self):
        paradas, patrones = noche()
        patrones[1] = patron('tren:T1', 'T1', ['tren:X2', 'tren:D'], [[hm(0, 45), hm(0, 50)]])
        res, lineas = self.consultar(paradas, patrones, hm(0, 20))
        self.assertEqual(lineas, [['BI43G', 'T1']])

    def test_mas_de_90_min_andando_no_se_ofrece(self):
        paradas, patrones = noche(destino_m=6000, buhos=[])
        res, _ = self.consultar(paradas, patrones, hm(0, 5))
        self.assertEqual(res, [])

    def test_con_una_sola_opcion_va_la_de_menor_coste(self):
        res, lineas = self.consultar(*corto(), hm(8, 0), n=1)
        self.assertEqual(lineas, [['1']])


if __name__ == '__main__':
    unittest.main()
