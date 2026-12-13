"""Opciones peores en todo (#252, Egia → Lasarte-Oria): «9 › 40 › T1» sale y llega como el T1 directo, con dos
transbordos más, para andar 7 min menos. Sobre una red sintética:

    B ─┐ 30 m                                   B a 1,3 km al norte de O
    B2 └──40──┐
    O=A ──9──B │  S2 ── 30 m ── S ──T1──────── D        S a «estacion_m» al oeste de O; D a 6 km
              └──────────────┘
"""

import unittest

from plataforma.planificador.raptor import Itinerario, Planificador, Tramo
from tests.plataforma.test_planificador_andar import LAT, al_oeste, hm, parada, patron, red_de

O = -1.950


def red_egia(estacion_m=600):
    s = al_oeste(O, estacion_m)
    paradas = {
        'bus:A': parada('bus', 'A', LAT, O),
        'bus:B': parada('bus', 'B', LAT + 0.012, O),
        'bus:B2': parada('bus', 'B2', LAT + 0.01227, O),             # 30 m de B
        'bus:S2': parada('bus', 'S2', LAT + 0.00027, s),              # 30 m de S
        'tren:S': parada('tren', 'S', LAT, s),
        'tren:D': parada('tren', 'D', LAT, al_oeste(O, 6000)),
    }
    return red_de(paradas, [
        patron('bus:9', '9', ['bus:A', 'bus:B'], [[hm(16, 44, 50), hm(16, 48)]]),
        patron('bus:40', '40', ['bus:B2', 'bus:S2'], [[hm(16, 50), hm(16, 52)]]),
        patron('tren:T1', 'T1', ['tren:S', 'tren:D'],
               [[hm(16, 55), hm(17, 20)], [hm(17, 10), hm(17, 35)], [hm(17, 25), hm(17, 50)]]),
    ])


def consultar(red):
    plan = Planificador(red)
    d = red['paradas']['tren:D']
    res = plan.opciones(LAT, O, d['lat'], d['lon'], hm(16, 40), 3, None, ['tren:D'])
    return [[plan.patrones[t.patron]['datos']['linea'] for t in r.tramos if t.tipo == 'viaje'] for r in res], res


class TestPeoresEnTodo(unittest.TestCase):
    def test_dos_transbordos_mas_para_andar_9_min_menos_no_se_ofrece(self):
        """El T1 directo sale a las 16:44:36 (600 m andando) y la cadena a las 16:44:50: el mismo minuto."""
        lineas, res = consultar(red_egia())
        self.assertNotIn(['9', '40', 'T1'], lineas)
        # el hueco lo ocupa otra salida del T1
        self.assertEqual([r.llegada for r in res], [hm(17, 20), hm(17, 35), hm(17, 50)])


class TestPeoresEnTodoLimites(unittest.TestCase):
    """Lo que ya se cumplía y se conserva."""

    def test_si_ahorra_5_min_a_pie_por_transbordo_se_ofrece(self):
        lineas, _ = consultar(red_egia(estacion_m=850))         # ahorra unos 13,7 min a pie con dos transbordos
        self.assertIn(['9', '40', 'T1'], lineas)


def it(salida, llegada, vehiculos, metros):
    tramos = [Tramo('pie', 'origen', 'a', salida, salida, metros=metros)]
    tramos += [Tramo('viaje', 'a', 'b', salida, llegada, i_sube=0, i_baja=3) for _ in range(vehiculos)]
    return Itinerario(salida, llegada, tramos)


class TestReglaEnMinutos(unittest.TestCase):
    def test_las_horas_se_comparan_en_minutos_como_se_ven(self):
        from plataforma.planificador.raptor import peor_en_todo
        directo = it(hm(16, 38, 20), hm(17, 10, 30), 1, 731)
        # sale 12 s después (el mismo minuto), un transbordo más y anda 4 min menos: sobra
        self.assertTrue(peor_en_todo(directo, it(hm(16, 38, 32), hm(17, 10, 0), 2, 500)))
        # anda 6 min menos: se ofrece
        self.assertFalse(peor_en_todo(directo, it(hm(16, 38, 32), hm(17, 10, 0), 2, 385)))
        # sale un minuto después: no es peor en todo
        self.assertFalse(peor_en_todo(directo, it(hm(16, 39, 0), hm(17, 10, 0), 2, 731)))


if __name__ == '__main__':
    unittest.main()
