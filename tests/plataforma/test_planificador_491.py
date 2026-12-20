"""Planificador de #491 sobre redes sintéticas: directos desde cerca (F3), topes de 1 h (F4) y salidas siguientes en
la API."""

import unittest

from plataforma.planificador import criterio
from plataforma.planificador.api import itinerario_json
from plataforma.planificador.raptor import Planificador
from plataforma.red_multimodal.red import RODEO, VELOCIDAD_PIE
from tests.plataforma.test_planificador_niveles import red_de, resumen

H8 = 8 * 3600
MIN = 60

# --- Directos desde cerca (F3), tope de la salida siguiente (F4) y salidas siguientes, sobre redes sintéticas ------

LAT, LON = 43.300, -1.950


def parada(pid, nombre, al_norte_m, al_este_m=0):
    return pid, (nombre, LAT + al_norte_m / 111_000, LON + al_este_m / 81_000, 'bus')


def red_sintetica(paradas, patrones):
    caso = {'paradas': dict(paradas), 'patrones': patrones}
    return red_de(caso)


class TestDirectosDesdeCerca(unittest.TestCase):
    def test_el_directo_desde_la_esquina_que_llega_2_min_despues(self):
        """F3 (Benta Berri → Intxaurrondo, 08:15: el 33 desde la esquina, que llega 2 min después que el Topo desde
        más lejos). X sale de A (300 m) cada 10 min a partir de las 08:10 y llega en 20 min; Y sale de B (40 m) a las
        08:04 y llega a las 08:32. RAPTOR se queda con X y, en la búsqueda siguiente (desde que sale X), Y ya se ha ido.
        Y anda mucho menos: va primera."""
        paradas = [parada('bus:A', 'A', 300), parada('bus:B', 'B', -40), parada('bus:D', 'D', 0, 6000)]
        patrones = [('X', 'bus', ['bus:A', 'bus:D'], [[H8 + (10 + 10 * k) * MIN, H8 + (30 + 10 * k) * MIN]
                                                      for k in range(8)]),
                    ('Y', 'bus', ['bus:B', 'bus:D'], [[H8 + 4 * MIN, H8 + 32 * MIN]])]
        plan = Planificador(red_sintetica(paradas, patrones))
        res = plan.opciones(LAT, LON, LAT, LON + 6000 / 81_000, H8, 3, None, ['bus:D'])
        self.assertEqual(resumen(plan, res)[0][:3], ('menos_a_pie', 'Y', 'B'), resumen(plan, res))


class TestTopes(unittest.TestCase):
    def test_ni_directos_ni_salidas_siguientes_mas_de_1_h_despues(self):
        """El directo desde B solo sale a las 20:00: no es candidato para las 08:00 (aparecían salidas siguientes
        de las 20:22 para un bus de las 08:27). Y las salidas siguientes, en la hora siguiente."""
        paradas = [parada('bus:A', 'A', 50), parada('bus:B', 'B', -60), parada('bus:D', 'D', 0, 6000)]
        patrones = [('5', 'bus', ['bus:A', 'bus:D'], [[H8 + 5 * MIN, H8 + 30 * MIN],
                                                      [H8 + 6 * MIN + criterio.SIGUIENTE_MAX_S, H8 + 90 * MIN]]),
                    ('Y', 'bus', ['bus:B', 'bus:D'], [[20 * 3600, 20 * 3600 + 25 * MIN]])]
        red = red_sintetica(paradas, patrones)
        plan = Planificador(red)
        d = (LAT, LON + 6000 / 81_000)
        res = plan.opciones(LAT, LON, *d, H8, 3, None, ['bus:D'])
        self.assertEqual([x[1] for x in resumen(plan, res)], ['5'])
        self.assertEqual(getattr(res[0], 'siguientes', None), [])


class TestTopeSiguiente(unittest.TestCase):
    def comodas(self, siguiente):
        """El bus L pasa por C (a 100 m) a las 08:00, cuando aún no se llega, y se alcanza en F (600 m) a las 08:12; el
        siguiente L desde C sale a ``siguiente``."""
        paradas = [parada('bus:C', 'C', 100), parada('bus:F', 'F', 600), parada('bus:D', 'D', 0, 6000)]
        patrones = [('L', 'bus', ['bus:C', 'bus:F', 'bus:D'],
                     [[H8, H8 + 12 * MIN, H8 + 40 * MIN], [siguiente, siguiente + 12 * MIN, siguiente + 40 * MIN]])]
        plan = Planificador(red_sintetica(paradas, patrones))
        d = (LAT, LON + 6000 / 81_000)
        consulta = (LAT, LON, *d, None, ['bus:D'])
        origen = plan.acceso(LAT, LON)
        alcanzado = next(r for r in plan.planificar(LAT, LON, *d, H8, paradas_d=['bus:D']) if r.vehiculos)
        return plan._comodas([alcanzado], consulta, H8, origen), alcanzado

    def test_la_siguiente_desde_la_parada_cercana_como_mucho_1_h_despues(self):
        """F4: para las 08:00 no se propone el L de la parada cercana si sale más de 1 h después (un 33 de las 22:41)."""
        dentro, alcanzado = self.comodas(H8 + criterio.SIGUIENTE_MAX_S)
        self.assertEqual([r.salida for r in dentro], [H8 + criterio.SIGUIENTE_MAX_S - round(100 * RODEO / VELOCIDAD_PIE)])
        self.assertIsNotNone(alcanzado.alcance)
        fuera, _ = self.comodas(H8 + criterio.SIGUIENTE_MAX_S + 5 * MIN)
        self.assertEqual(fuera, [])


class TestSiguientes(unittest.TestCase):
    def test_las_salidas_siguientes_del_mismo_recorrido_en_la_api(self):
        """El mismo bus desde la misma parada cada 15 min: una sola opción y, con ella, sus salidas siguientes
        (``siguientes`` en la API, campo nuevo y aditivo)."""
        paradas = [parada('bus:A', 'A', 50), parada('bus:D', 'D', 0, 6000)]
        patrones = [('5', 'bus', ['bus:A', 'bus:D'], [[H8 + (5 + 15 * k) * MIN, H8 + (30 + 15 * k) * MIN]
                                                      for k in range(6)])]
        red = red_sintetica(paradas, patrones)
        plan = Planificador(red)
        d = (LAT, LON + 6000 / 81_000)
        res = plan.opciones(LAT, LON, *d, H8, 3, None, ['bus:D'])
        self.assertEqual(len(res), 1)
        j = itinerario_json(red, plan, res[0], (LAT, LON, 'casa'), (*d, 'D'), con_tiempo_real=False)
        self.assertEqual(j['salida'][:5], '08:04')
        self.assertIn('siguientes', j)
        self.assertTrue(j['siguientes'])
        self.assertLessEqual(len(j['siguientes']), criterio.SIGUIENTES_MAX)
        self.assertEqual(j['siguientes'][0], {'salida': '08:19', 'llegada': '08:45', 'lineas': ['5']})
        for campo in ('rol', 'alcance', 'tramos', 'a_pie_total_s'):          # lo de antes sigue igual
            self.assertIn(campo, j)


if __name__ == '__main__':
    unittest.main()
