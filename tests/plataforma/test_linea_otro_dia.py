"""Ficha de línea sin servicio hoy (#137): el búho se abre con el horario del próximo día con servicio."""

import tempfile
import threading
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


class TestFichaOtroDia(unittest.TestCase):
    INSTANTE = reloj_fijo.UTC_2330

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.hoy = reloj_fijo.fijar(self, self.INSTANTE, (servicio_mod,))
        self.sabado = self.hoy + timedelta(days=3)
        self.s.redes[self.hoy] = red_dia(self.hoy, [patron('8', 8 * H)])
        # la red del sábado la dejó en disco asegurar_horario; la petición solo la lee
        red_mod.guardar(dict(red_dia(self.sabado, [patron('B1', 30 * 60), patron('B1', 23 * H + 300)]),
                             version=red_mod.VERSION), self.s.ruta(self.sabado))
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

    def test_buho_sin_servicio_hoy_abre_con_el_proximo_dia(self):
        r = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': 'B1'})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d['fecha'], self.sabado.isoformat())
        self.assertFalse(d['servicio_hoy'])
        self.assertEqual(d['sentidos'][0]['horario'], ['00:30', '23:05'])
        self.assertEqual([p['nombre'] for p in d['sentidos'][0]['paradas']], ['A', 'B', 'C'])
        # en otro día no hay «próximas»: un búho de las 00:30 no puede pintarse como «30 min»
        self.assertTrue(all(p['proximas'] == [] for p in d['sentidos'][0]['paradas']))

    def test_la_peticion_no_construye_ni_guarda_la_red(self):
        with mock.patch.object(red_mod, 'construir') as construir:
            self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': 'B1'})
            self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': 'B1'})
            self.s.ruta(self.sabado).unlink()          # sin red preparada: 503, no construcción
            getattr(self.s, '_fichas', {}).clear()
            r = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': 'B1'})
        construir.assert_not_called()
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.headers.get('retry-after'), '60')
        self.assertNotIn(self.sabado, self.s.redes)

    def test_red_mas_antigua_que_el_gtfs_da_503(self):
        with mock.patch.object(self.s, 'gtfs_mas_reciente', return_value=({'x': 1}, 2e10)):
            r = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': 'B1'})
        self.assertEqual(r.status_code, 503)

    def test_segunda_peticion_usa_la_ficha_en_cache(self):
        with mock.patch.object(red_mod, 'cargar', wraps=red_mod.cargar) as cargar:
            for _ in range(3):
                self.assertEqual(self.cliente.get('/api/v1/linea',
                                                  params={'operador': 'dbus', 'linea': 'B1'}).status_code, 200)
        self.assertEqual(cargar.call_count, 1)

    def test_asegurar_horario_guarda_la_red_que_construye(self):
        otro = self.hoy + timedelta(days=5)
        red = dict(red_dia(otro, [patron('B1', 3600)]), version=red_mod.VERSION)
        with mock.patch.object(self.s, 'gtfs_mas_reciente', return_value=({'x': 1}, 0)), \
                mock.patch.object(red_mod, 'construir', return_value=red) as construir:
            self.s.asegurar_horario(otro)
        construir.assert_called_once()
        self.assertTrue(self.s.ruta(otro).exists())

    def test_linea_de_hoy_lleva_fecha_y_servicio_hoy(self):
        d = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '8'}).json()
        self.assertEqual(d.get('fecha'), self.hoy.isoformat())
        self.assertIs(d.get('servicio_hoy'), True)


    def test_hoy_es_el_dia_de_madrid_del_instante_fijado(self):
        """A las 23:30 UTC en Madrid ya es mañana: la prueba y la API deben coincidir en el día."""
        self.assertEqual(self.hoy, self.INSTANTE.astimezone(reloj_fijo.MADRID).date())
        d = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '8'}).json()
        self.assertEqual(d.get('fecha'), self.hoy.isoformat())

    def test_sin_resumenes_aun_da_503_y_no_404(self):
        for n in range(1, 7):
            self.s.ruta_resumen(self.hoy + timedelta(days=n)).unlink()
        r = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': 'B1'})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.headers.get('retry-after'), '60')


class TestGuardarConcurrente(unittest.TestCase):
    def test_dos_escritores_dejan_una_red_valida_y_sin_temporales(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'red-20261212.json.gz'
            red = dict(red_dia(date(2026, 12, 12), [patron('B1', 3600)]), version=red_mod.VERSION)
            errores = []

            def escribir():
                try:
                    for _ in range(15):
                        red_mod.guardar(red, ruta)
                except BaseException as e:   # noqa: BLE001
                    errores.append(e)

            hilos = [threading.Thread(target=escribir) for _ in range(4)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()
            self.assertEqual(errores, [])
            self.assertEqual(red_mod.cargar(ruta)['fecha'], '2026-12-12')
            self.assertEqual([p.name for p in Path(tmp).iterdir()], [ruta.name])

    def test_si_falla_la_escritura_no_queda_temporal_ni_se_pisa_la_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'red-20261212.json.gz'
            red_mod.guardar({'fecha': 'buena'}, ruta)
            with self.assertRaises(TypeError):
                red_mod.guardar({'x': object()}, ruta)
            self.assertEqual(red_mod.cargar(ruta), {'fecha': 'buena'})
            self.assertEqual([p.name for p in Path(tmp).iterdir()], [ruta.name])


class TestFichaOtroDia0030(TestFichaOtroDia):
    INSTANTE = reloj_fijo.UTC_0030


if __name__ == '__main__':
    unittest.main()
