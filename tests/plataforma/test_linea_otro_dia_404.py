"""Ficha de línea (#137): sin servicio en la ventana de 7 días sigue siendo 404 (no falla antes: ya era así)."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from plataforma.planificador import horarios as horarios_mod
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio

H = 3600


def red_dia(dia, patrones):
    paradas = {f'dbus:{x}': {'nombre': x, 'lat': 43.3, 'lon': -1.98, 'operador': 'dbus', 'modos': ['bus']}
               for x in 'ABC'}
    return {'fecha': dia.isoformat(), 'paradas': paradas, 'transbordos': {}, 'patrones': patrones}


def patron(linea, t0):
    s = [t0, t0 + 600, t0 + 1200]
    return {'id': f'dbus:{linea}', 'operador': 'dbus', 'linea': linea, 'modo': 'bus', 'destino': 'C',
            'paradas': ['dbus:A', 'dbus:B', 'dbus:C'],
            'viajes': [{'id': f'{linea}-1', 'llegadas': s, 'salidas': s, 'sube': None, 'baja': None}]}


class TestFichaSinServicio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.hoy = date.today()
        self.sabado = self.hoy + timedelta(days=3)
        self.s.redes[self.hoy] = red_dia(self.hoy, [patron('8', 8 * H)])
        self.s.redes[self.sabado] = red_dia(self.sabado, [patron('B1', 23 * H + 300)])
        for n in range(7):
            d = self.hoy + timedelta(days=n)
            salidas = {'dbus:8': 1}
            if d == self.sabado:
                salidas['dbus:B1'] = 1
            horarios_mod.guardar({'version': horarios_mod.VERSION, 'fecha': d.isoformat(), 'salidas': salidas},
                                 self.s.ruta_resumen(d))
        self.cliente = TestClient(crear_app(self.s))

    def tearDown(self):
        self.tmp.cleanup()

    def test_linea_sin_servicio_en_la_ventana_da_404(self):
        for linea in ('B9', 'B1'):
            if linea == 'B1':                         # B1 existe pero fuera de la ventana de 7 días
                self.s.redes.pop(self.sabado)
                for n in range(7):
                    horarios_mod.guardar({'version': horarios_mod.VERSION, 'fecha': 'x', 'salidas': {}},
                                         self.s.ruta_resumen(self.hoy + timedelta(days=n)))
            r = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': linea})
            self.assertEqual(r.status_code, 404)


if __name__ == '__main__':
    unittest.main()
