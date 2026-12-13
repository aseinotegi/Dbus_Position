"""Validación HTTP antes de cargar redes o consultar el planificador."""

import unittest
from datetime import timedelta
from unittest.mock import Mock
from fastapi.testclient import TestClient
from plataforma.planificador import api as api_mod
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import RedEnPreparacion
from tests.plataforma import test_reloj_fijo as reloj_fijo


class TestLimitesAPI(unittest.TestCase):
    INSTANTE = reloj_fijo.MEDIODIA          # reloj fijo con zona (#214): «hoy» es el día de Madrid de ese instante

    def setUp(self):
        self.hoy = reloj_fijo.fijar(self, self.INSTANTE, (), solo_datetime=(api_mod,))
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_fecha_y_hora_invalidas_no_construyen_red(self):
        hoy = self.hoy
        for extra in ({'fecha': '2026-02-31'}, {'hora': '99:99'}, {'hora': '12:60'},
                      {'fecha': str(hoy - timedelta(days=1))}, {'fecha': str(hoy + timedelta(days=8))}):
            with self.subTest(extra=extra):
                r = self.cliente.get('/api/v1/planificar', params={'desde': '43,-2', 'hasta': '43,-1', **extra})
                self.assertEqual(r.status_code, 422)
        self.servicio.para_planificar.assert_not_called()

    def test_coordenadas_no_finitas_o_fuera_de_rango(self):
        self.servicio.para_planificar.return_value = ({}, Mock(), None)
        for desde in ('nan,0', 'inf,0', '1000,1000', '-91,0', '0,181'):
            with self.subTest(desde=desde):
                r = self.cliente.get('/api/v1/planificar', params={'desde': desde, 'hasta': '43,-1'})
                self.assertEqual(r.status_code, 422)

    def test_hoy_y_horizonte_inclusivo(self):
        plan = Mock()
        plan.opciones.return_value = []
        self.servicio.para_planificar.return_value = ({}, plan, None)
        for delta in (0, 7):
            r = self.cliente.get('/api/v1/planificar', params={'desde': '43,-2', 'hasta': '43,-1',
                'fecha': str(self.hoy + timedelta(days=delta)), 'hora': '7:09'})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()['hora'], '07:09')

    def test_red_en_preparacion_es_503_con_retry_after(self):
        self.servicio.para_planificar.side_effect = RedEnPreparacion('Red del día en preparación')
        r = self.cliente.get('/api/v1/planificar', params={'desde': '43,-2', 'hasta': '43,-1'})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.headers['Retry-After'], '30')

    def test_hora_y_fecha_llegan_al_servicio(self):
        plan = Mock()
        plan.opciones.return_value = []
        self.servicio.para_planificar.return_value = ({}, plan, None)
        dia = self.hoy + timedelta(days=2)
        r = self.cliente.get('/api/v1/planificar', params={'desde': '43,-2', 'hasta': '43,-1',
                                                           'fecha': str(dia), 'hora': '23:30'})
        self.assertEqual(r.status_code, 200)
        self.servicio.para_planificar.assert_called_once_with(dia, 23 * 3600 + 30 * 60)


# Los límites de fecha, repetidos donde una API con la zona equivocada da otro «hoy» (#214): a las 23:37 UTC (API en
# UTC) y a las 00:30 CEST del 31/10/2027 (API con +1 fijo, que aún estaría en el 30 y admitiría ayer).
_LIMITES = ['test_fecha_y_hora_invalidas_no_construyen_red', 'test_hoy_y_horizonte_inclusivo']
TestLimitesAPIA2337UTC = reloj_fijo.repetir(TestLimitesAPI, 'A2337UTC', reloj_fijo.UTC_2337, _LIMITES)
TestLimitesAPIVisperaDelHorarioDeInvierno = reloj_fijo.repetir(TestLimitesAPI, 'VisperaDelHorarioDeInvierno',
                                                               reloj_fijo.VISPERA_INVIERNO, _LIMITES)
