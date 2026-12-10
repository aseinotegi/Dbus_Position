"""Ficha de línea (#137): comportamientos que ya eran así en main y se conservan (no fallan antes)."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador import horarios as horarios_mod
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.planificador import servicio as servicio_mod
from plataforma.red_multimodal import red as red_mod
from tests.plataforma import test_reloj_fijo as reloj_fijo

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
    INSTANTE = reloj_fijo.UTC_2330

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.hoy = reloj_fijo.fijar(self, self.INSTANTE, (servicio_mod,))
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
        self.cliente = TestClient(crear_app(self.s), raise_server_exceptions=False)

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

    def test_asegurar_horario_no_guarda_la_red_de_hoy_ni_la_de_manana(self):
        for n in (0, 1):
            dia = self.hoy + timedelta(days=n)
            self.s.ruta(dia).unlink(missing_ok=True)
            red = dict(red_dia(dia, [patron('8', 3600)]), version=red_mod.VERSION)
            with mock.patch.object(self.s, 'gtfs_mas_reciente', return_value=({'x': 1}, 0)), \
                    mock.patch.object(red_mod, 'construir', return_value=red):
                self.s.asegurar_horario(dia)
            self.assertFalse(self.s.ruta(dia).exists(), 'esa red es de asegurar_red (un solo escritor)')

    def test_hoy_es_el_dia_de_madrid_del_instante_fijado(self):
        """A las 23:30 UTC en Madrid ya es mañana: la prueba y la API deben coincidir en el día."""
        self.assertEqual(self.hoy, self.INSTANTE.astimezone(reloj_fijo.MADRID).date())
        d = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '8'}).json()
        self.assertEqual(d.get('fecha'), self.hoy.isoformat())

    def test_fallo_interno_es_500_no_503(self):
        with mock.patch('plataforma.planificador.lineas.detalle', side_effect=KeyError('x')):
            r = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '8'})
        self.assertEqual(r.status_code, 500)


class TestFichaSinServicio0030(TestFichaSinServicio):
    INSTANTE = reloj_fijo.UTC_0030


if __name__ == '__main__':
    unittest.main()
