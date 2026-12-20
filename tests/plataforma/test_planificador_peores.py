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
    def test_la_cadena_desde_la_puerta_y_el_t1_andando_casi_empatan(self):
        """#491: el T1 directo sale a las 16:44:36 con 10,4 min a pie (779 m por la calle hasta la estación, 5,4 min
        con recargo) y la cadena a las 16:44:50 desde la puerta con dos transbordos (20 min de coste): cuestan lo mismo
        a una décima de minuto. Salen las dos, la que menos cuesta primero; las otras salidas del T1 no ocupan huecos
        (son el mismo recorrido). Con #486 la cadena no salía (cada transbordo contaba 9 min a pie)."""
        lineas, res = consultar(red_egia())
        self.assertEqual(sorted(lineas), [['9', '40', 'T1'], ['T1']])
        self.assertEqual([r.llegada for r in res], [hm(17, 20), hm(17, 20)])


class TestPeoresEnTodoLimites(unittest.TestCase):
    def test_con_la_estacion_a_850_m_va_la_cadena(self):
        """#491: con la estación a 850 m (14,7 min a pie, 9,7 de ellos con recargo) la cadena desde la puerta cuesta
        13 min menos y el T1, que anda 13,7 min más para llegar igual, no entra. Con #486 era al revés (#252)."""
        lineas, _ = consultar(red_egia(estacion_m=850))
        self.assertEqual(lineas, [['9', '40', 'T1']])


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


class TestAndarPocoSeJuzgaRetrasada(unittest.TestCase):
    """Donostizarra → Kursaal (#252) con las búsquedas fijadas: así se ve qué hace ``opciones`` con lo que encuentran.

    - A las 16:35 la búsqueda principal da el 27 desde W (sale a las 16:41:30, 600 m a pie, llega a las 17:09:50).
    - La de andar poco da el 31 desde C (16:40, 350 m, 17:09:40): peor en todo que el 27 (sale un minuto antes, llega
      el mismo minuto y anda solo 4,3 min menos).
    - Retrasado, el 31 se convierte en el 18 desde C a las 16:45 (420 m, 17:09:17), que no sale en ninguna otra
      búsqueda y es la mejor: sale 3,5 min después que el 27 y anda 180 m menos. Sin retrasarlo antes de juzgarlo, el 31
      cae y queda el 27."""

    def test_la_de_andar_poco_se_retrasa_antes_de_quitarla(self):
        d = al_oeste(O, 6000)                                            # 6 km: andando no se ofrece
        paradas = {'bus:C': parada('bus', 'C', LAT, O), 'bus:W': parada('bus', 'W', LAT, al_oeste(O, -600)),
                   'bus:D': parada('bus', 'D', LAT, d)}
        red = red_de(paradas, [patron(f'bus:{x}', x, ['bus:C', 'bus:D'], [[0, 1]]) for x in ('27', '31', '18')])

        def opcion(n, sale, sube, baja, metros):
            tramos = [Tramo('pie', 'origen', 'bus:W' if n == 0 else 'bus:C', sale, sube, metros=metros[0]),
                      Tramo('viaje', 'bus:W' if n == 0 else 'bus:C', 'bus:D', sube, baja, patron=n, viaje=0,
                            i_sube=0, i_baja=5),
                      Tramo('pie', 'bus:D', 'destino', baja, baja, metros=metros[1])]
            return Itinerario(sale, baja, tramos)
        q = opcion(0, hm(16, 41, 30), hm(16, 51), hm(17, 9, 50), (600, 0))
        p = opcion(1, hm(16, 40), hm(16, 40), hm(17, 9, 40), (0, 350))
        r = opcion(2, hm(16, 45), hm(16, 45), hm(17, 9, 17), (0, 420))
        retrasar_desde = hm(16, 41)                                      # el primer vehículo del 31 + 1 min

        class Fijado(Planificador):
            def _planificar(self, *args, andar_poco=True, **kw):
                desde = args[4]
                if desde == hm(16, 35):
                    return [q], [q, p]
                if desde == retrasar_desde:
                    return [r], [r]
                return [], []
        plan = Fijado(red)
        res = plan.opciones(LAT, O, LAT, d, hm(16, 35), 3, None, ['bus:D'])
        self.assertEqual([plan.patrones[t.patron]['datos']['linea'] for x in res for t in x.tramos
                          if t.tipo == 'viaje'], ['18'])


if __name__ == '__main__':
    unittest.main()
