"""Contrato de /api/v1/parada: cada línea trae ``operador_id``, el valor que espera /api/v1/linea (#155)."""

import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from plataforma.tiempo_real import previsto
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio

H = 3600
OPERADORES = ('dbus', 'lurraldebus-ejemplo')


def patron(op, linea):
    s = [8 * H + 600, 8 * H + 1200, 8 * H + 1800]
    return {'id': f'{op}:{linea}', 'operador': op, 'linea': linea, 'modo': 'bus', 'destino': 'C',
            'paradas': [f'{op}:A', f'{op}:B', f'{op}:C'],
            'viajes': [{'id': f'{op}-{linea}-1', 'llegadas': s, 'salidas': s, 'sube': None, 'baja': None}]}


class TestOperadorIdEnParada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        hoy = date.today()
        paradas = {f'{op}:{x}': {'nombre': x, 'lat': 43.3, 'lon': -1.98, 'operador': op, 'modos': ['bus']}
                   for op in OPERADORES for x in 'ABC'}
        self.s.redes[hoy] = {'fecha': hoy.isoformat(), 'paradas': paradas, 'transbordos': {},
                             'patrones': [patron('dbus', '24'), patron('lurraldebus-ejemplo', 'E11')]}
        fijo = datetime(hoy.year, hoy.month, hoy.day, 8, 0, tzinfo=previsto.LOCAL)
        salidas, linea = self.s.salidas_parada, self.s.linea
        self.s.salidas_parada = lambda pid: salidas(pid, ahora=fijo)
        self.s.linea = lambda op, lin: linea(op, lin, ahora=fijo)
        self.cliente = TestClient(crear_app(self.s), raise_server_exceptions=False)
        self.addCleanup(self.cliente.close)

    def test_operador_id_abre_la_ficha_de_linea(self):
        for op, linea in (('dbus', '24'), ('lurraldebus-ejemplo', 'E11')):
            with self.subTest(op=op):
                d = self.cliente.get('/api/v1/parada', params={'id': f'{op}:A'}).json()
                g = next(x for x in d['lineas'] if x['linea'] == linea)
                self.assertIn('operador_id', g)
                self.assertEqual(g['operador_id'], op)
                self.assertIn('operador', g)               # el texto de antes no cambia
                r = self.cliente.get('/api/v1/linea', params={'operador': g['operador_id'], 'linea': g['linea']})
                self.assertEqual(r.status_code, 200)
