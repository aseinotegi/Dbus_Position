"""Validación HTTP antes de cargar redes o consultar el planificador."""

import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock
from fastapi.testclient import TestClient
from plataforma.planificador.api import crear_app
from plataforma.tiempo_real.previsto import LOCAL


class TestLimitesAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_fecha_y_hora_invalidas_no_construyen_red(self):
        hoy = datetime.now(LOCAL).date()
        for extra in ({'fecha': '2026-02-31'}, {'hora': '99:99'}, {'hora': '12:60'},
                      {'fecha': str(hoy - timedelta(days=1))}, {'fecha': str(hoy + timedelta(days=8))}):
            with self.subTest(extra=extra):
                r = self.cliente.get('/api/v1/planificar', params={'desde': '43,-2', 'hasta': '43,-1', **extra})
                self.assertEqual(r.status_code, 422)
        self.servicio.con_previsiones.assert_not_called()

    def test_coordenadas_no_finitas_o_fuera_de_rango(self):
        self.servicio.con_previsiones.return_value = ({}, Mock(), None)
        for desde in ('nan,0', 'inf,0', '1000,1000', '-91,0', '0,181'):
            with self.subTest(desde=desde):
                r = self.cliente.get('/api/v1/planificar', params={'desde': desde, 'hasta': '43,-1'})
                self.assertEqual(r.status_code, 422)

    def test_hoy_y_horizonte_inclusivo(self):
        plan = Mock()
        plan.opciones.return_value = []
        self.servicio.con_previsiones.return_value = ({}, plan, None)
        for delta in (0, 7):
            r = self.cliente.get('/api/v1/planificar', params={'desde': '43,-2', 'hasta': '43,-1',
                'fecha': str(datetime.now(LOCAL).date() + timedelta(days=delta)), 'hora': '7:09'})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()['hora'], '07:09')
