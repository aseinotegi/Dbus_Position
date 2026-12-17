"""Interruptor del plan del bus en producción (orden #350): ``MAPA_PLAN_DIBUJO`` da el valor por defecto de
``--plan-dibujo``. Con «1», «si» o «true» sale el plan; sin la variable, con «0» o con un valor raro, la respuesta de
``/api/datos`` es la de siempre. La opción de la línea de órdenes sigue encendiéndolo.
"""

import json
import unittest

from operadores.dbus.backend.mapa.servidor import PLAN_HORIZONTE_S, crear_parser
from tests.plataforma.test_plan_dibujo_mapa import GPS, RECIBIDO, A_250_M, motor, poner, vehiculo

ENCIENDEN = ('1', 'si', 'true', 'SI', 'True', ' 1 ', 'sí')
NO_ENCIENDEN = (None, '', '0', 'no', 'false', '2', 'yes', 'on', 'verdadero', '1;rm', 'tru')


def opcion(valor, argv=()):
    """Valor de ``plan_dibujo`` que tendría el servidor arrancado con ``MAPA_PLAN_DIBUJO=valor`` (None: sin ella)."""
    entorno = {} if valor is None else {'MAPA_PLAN_DIBUJO': valor}
    return crear_parser(entorno).parse_args(list(argv)).plan_dibujo


def respuesta(plan_dibujo):
    """JSON de ``datos()`` con un bus en marcha; ``plan_dibujo`` None es el Motor de hoy, sin el atributo."""
    m = motor(plan_dibujo)
    poner(m, vehiculo('c1', A_250_M, GPS, RECIBIDO))
    return m.datos()


class TestInterruptor(unittest.TestCase):
    def test_con_1_si_o_true_sale_el_plan_en_cada_bus_y_en_la_raiz(self):
        for valor in ENCIENDEN:
            with self.subTest(valor=valor):
                self.assertIs(opcion(valor), True)
                datos = respuesta(opcion(valor))
                self.assertIn('plan', datos)
                via = next(v for v in datos['vehiculos'] if v['id'] == 'c1')['via']
                self.assertEqual(len(via['plan']['metros']), PLAN_HORIZONTE_S + 1)

    def test_sin_ella_con_0_o_con_un_valor_raro_la_respuesta_es_identica_a_hoy(self):
        hoy = json.dumps(respuesta(None), sort_keys=True, default=str)
        self.assertNotIn('"plan"', hoy)
        for valor in NO_ENCIENDEN:
            with self.subTest(valor=valor):
                self.assertIs(opcion(valor), False)
                self.assertEqual(json.dumps(respuesta(opcion(valor)), sort_keys=True, default=str), hoy)

    def test_la_opcion_de_la_linea_de_ordenes_sigue_encendiendolo(self):
        for valor in (None, '0', 'raro'):
            with self.subTest(valor=valor):
                self.assertIs(opcion(valor, ['--plan-dibujo']), True)


if __name__ == '__main__':
    unittest.main()
