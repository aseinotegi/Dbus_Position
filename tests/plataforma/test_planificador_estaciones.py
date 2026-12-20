"""Entrar y salir de las estaciones de Euskotren (#486, decisión del director del 20/12/2026).

En el Topo, entre la calle y el andén hay 2–4 min: se suman 3 min al entrar y 3 al salir en todas las estaciones de
Euskotren (``criterio.ACCESO_EUSKOTREN_S``, que aquí se fija a mano) y nada en Renfe, que va a pie de calle. Cuenta para salir de casa,
alcanzar el tren, los transbordos y la llegada, y sale en el itinerario como tramo propio («acceso»). Entre dos
trenes de la misma estación no se sale a la calle.

Redes sintéticas en la misma latitud: el origen en ``O``; la estación A a 50 m; B a 3 km; el destino, 50 m más allá.
"""

import unittest

from plataforma.planificador.api import itinerario_json
from plataforma.planificador.raptor import Planificador
from plataforma.red_multimodal.red import calcular_transbordos
from tests.plataforma.test_planificador_andar import LAT, al_oeste, hm

O = -1.950
ACC = 3 * 60                                    # decisión del director: 3 min al entrar y 3 al salir


def estacion(operador, nombre, lon, lat=LAT, modo='tren'):
    return {'nombre': nombre, 'lat': lat, 'lon': lon, 'operador': operador, 'modos': [modo]}


def linea(pid, operador, nombre, paradas, viajes, modo='tren'):
    return {'id': pid, 'operador': operador, 'linea': nombre, 'modo': modo, 'destino': paradas[-1],
            'paradas': paradas, 'viajes': [{'id': f'{pid}-{n}', 'llegadas': v, 'salidas': v, 'sube': None, 'baja': None}
                                           for n, v in enumerate(viajes)]}


def red(paradas, patrones):
    return {'fecha': '2026-12-21', 'paradas': paradas, 'patrones': patrones,
            'transbordos': calcular_transbordos(paradas)}


def directo(operador, viajes=((hm(8, 10), hm(8, 20)),)):
    paradas = {f'{operador}:A': estacion(operador, 'A', al_oeste(O, 50)),
               f'{operador}:B': estacion(operador, 'B', al_oeste(O, 3000))}
    return red(paradas, [linea(f'{operador}:1', operador, 'T', [f'{operador}:A', f'{operador}:B'],
                               [list(v) for v in viajes])])


def consultar(r, destino_m=3050, salida=hm(8, 0)):
    plan = Planificador(r)
    res = plan.opciones(LAT, O, LAT, al_oeste(O, destino_m), salida)
    return plan, [x for x in res if x.vehiculos]


def tipos(it):
    return [(t.tipo, getattr(t, 'accion', None)) for t in it.tramos]


class TestEntrarYSalir(unittest.TestCase):
    def test_euskotren_suma_entrar_y_salir(self):
        plan, res = consultar(directo('euskotren'))
        it = res[0]
        self.assertEqual(tipos(it), [('pie', None), ('acceso', 'entrar'), ('viaje', None), ('acceso', 'salir'),
                                     ('pie', None)])
        accesos = [t for t in it.tramos if t.tipo == 'acceso']
        self.assertEqual([t.llegada - t.salida for t in accesos], [ACC, ACC])
        self.assertEqual(accesos[0].llegada, hm(8, 10))                 # en el andén al salir el tren
        self.assertEqual(accesos[1].salida, hm(8, 20))                  # y fuera a las 8:23
        self.assertEqual(it.llegada, hm(8, 20) + ACC + it.tramos[-1].llegada - it.tramos[-1].salida)
        j = itinerario_json(plan.red, plan, it, (LAT, O, 'casa'), (LAT, al_oeste(O, 3050), 'destino'))
        entrar = [x for x in j['tramos'] if x.get('modo') == 'acceso'][0]
        self.assertEqual((entrar['tipo'], entrar['accion'], entrar['estacion'], entrar['estacion_id'],
                          entrar['duracion_s'], entrar['salida'], entrar['llegada']),
                         ('acceso', 'entrar', 'A', 'euskotren:A', ACC, '08:07', '08:10'))
        self.assertEqual(j['a_pie_inicio_s'], it.tramos[0].llegada - it.tramos[0].salida + ACC)

    def test_renfe_y_los_autobuses_de_euskotren_no(self):
        """Renfe va a pie de calle; un bus del propio feed de Euskotren no tiene andén. Mismo viaje que el de arriba,
        que en Euskotren tren sí lleva entrar y salir (por eso esta prueba falla sin el cambio)."""
        _plan, res = consultar(directo('euskotren'))
        self.assertIn(('acceso', 'entrar'), tipos(res[0]))
        _plan, res = consultar(directo('renfe-cercanias'))
        self.assertEqual(tipos(res[0]), [('pie', None), ('viaje', None), ('pie', None)])
        self.assertLess(res[0].llegada, hm(8, 21))
        paradas = {'euskotren:A': estacion('euskotren', 'A', al_oeste(O, 50), modo='bus'),
                   'euskotren:B': estacion('euskotren', 'B', al_oeste(O, 3000), modo='bus')}
        r = red(paradas, [linea('euskotren:1', 'euskotren', 'B1', ['euskotren:A', 'euskotren:B'],
                                [[hm(8, 10), hm(8, 20)]], modo='bus')])
        _plan, res = consultar(r)
        self.assertEqual(tipos(res[0]), [('pie', None), ('viaje', None), ('pie', None)])


class TestTrenJusto(unittest.TestCase):
    def test_con_el_acceso_ya_no_se_llega_al_tren_de_las_8_01(self):
        """A 50 m (52 s andando) se cogía el de las 8:01:30; con 3 min para bajar al andén, el siguiente."""
        _plan, res = consultar(directo('euskotren', [(hm(8, 1, 30), hm(8, 11)), (hm(8, 16), hm(8, 26))]))
        primeros = sorted(next(t for t in r.tramos if t.tipo == 'viaje').salida for r in res)
        self.assertEqual(primeros[0], hm(8, 16))


class TestTransbordos(unittest.TestCase):
    def test_tren_a_bus_con_la_salida(self):
        """Del Topo en B al bus en C (100 m): se sale de la estación antes de andar hasta el bus."""
        paradas = {'euskotren:A': estacion('euskotren', 'A', al_oeste(O, 50)),
                   'euskotren:B': estacion('euskotren', 'B', al_oeste(O, 3000)),
                   'bus:C': estacion('bus', 'C', al_oeste(O, 3100), modo='bus'),
                   'bus:D': estacion('bus', 'D', al_oeste(O, 6000), modo='bus')}
        r = red(paradas, [linea('euskotren:1', 'euskotren', 'T', ['euskotren:A', 'euskotren:B'],
                                [[hm(8, 10), hm(8, 20)]]),
                          linea('bus:2', 'bus', '2', ['bus:C', 'bus:D'], [[hm(8, 30), hm(8, 40)]], modo='bus')])
        _plan, res = consultar(r, destino_m=6050)
        it = res[0]
        self.assertEqual(tipos(it), [('pie', None), ('acceso', 'entrar'), ('viaje', None), ('acceso', 'salir'),
                                     ('pie', None), ('viaje', None), ('pie', None)])

    def test_tren_a_tren_en_la_misma_estacion_sin_salir(self):
        """B y B' son andenes de la misma estación (mismo nombre, 20 m): se cambia de tren sin salir a la calle."""
        paradas = {'euskotren:A': estacion('euskotren', 'A', al_oeste(O, 50)),
                   'euskotren:B': estacion('euskotren', 'B', al_oeste(O, 3000)),
                   'euskotren:B2': estacion('euskotren', 'B', al_oeste(O, 3000), lat=LAT + 0.00018),
                   'euskotren:D': estacion('euskotren', 'D', al_oeste(O, 6000))}
        r = red(paradas, [linea('euskotren:1', 'euskotren', 'T', ['euskotren:A', 'euskotren:B'],
                                [[hm(8, 10), hm(8, 20)]]),
                          linea('euskotren:2', 'euskotren', 'T2', ['euskotren:B2', 'euskotren:D'],
                                [[hm(8, 26), hm(8, 36)]])])
        _plan, res = consultar(r, destino_m=6050)
        it = res[0]
        self.assertEqual(tipos(it), [('pie', None), ('acceso', 'entrar'), ('viaje', None), ('pie', None),
                                     ('viaje', None), ('acceso', 'salir'), ('pie', None)])


if __name__ == '__main__':
    unittest.main()
