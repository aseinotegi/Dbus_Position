"""Cobertura, aislamiento de fuentes, salud por cadencia y reintentos de persistencia."""

import argparse
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from localizacion_buses.recopilacion_red import catalogo, recolector, servicios
from localizacion_buses.recopilacion_red.salud import evaluar

P = catalogo.PREFIJO_PUBLICO
AHORA = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)


def indice_completo():
    datos = {}
    for grupo in catalogo.GIPUZKOA:
        carpetas = [grupo.rstrip('/') + '/pesa', grupo.rstrip('/') + '/tolosa'] if grupo.endswith('/') else [grupo]
        for carpeta in carpetas:
            datos[carpeta] = [{'format': 'GTFS', 'name': 'gtfs.zip', 'url': P + carpeta + '/gtfs.zip'}]
    datos['dbus-ajeno'] = [{'format': 'GTFS', 'name': 'gtfs.zip', 'url': P + 'dbus-ajeno/gtfs.zip'}]
    return {'data': datos}


class TestServicios(unittest.TestCase):
    def test_reparto_completo_exclusivo_y_migracion(self):
        indice = indice_completo()
        self.assertTrue(servicios.cobertura(indice)['ok'])
        for servicio in servicios.SERVICIOS:
            for feed in servicios.construir(indice, servicio):
                self.assertEqual(servicios.servicio_de(feed['operador']), servicio)
                if servicio != 'renfe':
                    self.assertFalse(feed['operador'].startswith('renfe'))
        self.assertEqual({f['operador'] for f in servicios.construir(indice, 'dbus')}, {'dbus'})

    def test_detecta_operador_sin_servicio_y_solapamiento(self):
        with patch.dict(servicios.SERVICIOS, {'intruso': 'dbus'}):
            self.assertTrue(servicios.cobertura(indice_completo())['repetidas'])
        with patch.object(catalogo, 'GIPUZKOA', catalogo.GIPUZKOA + ('dbus-ajeno',)):
            self.assertTrue(servicios.cobertura(indice_completo())['faltan'])

    def test_sin_nucleos_no_inyecta_renfe_rt(self):
        self.assertFalse(any(f['operador'] == 'renfe-cercanias-rt'
                            for f in servicios.construir(indice_completo(), 'renfe', ())))


class TestSalud(unittest.TestCase):
    def estado(self, segundos=20, antiguedad=10):
        return {'actualizado_utc': AHORA.isoformat(), 'almacen_ok': True,
                'feeds': [{'operador': 'a', 'tipo': 'gtfs', 'cadencia_s': segundos,
                           'ultimo_ok_utc': (AHORA - timedelta(seconds=antiguedad)).isoformat()}]}

    def test_estatico_y_vacio_correcto_no_son_fallo(self):
        self.assertTrue(evaluar(self.estado(43200, 43000), AHORA)['ok'])
        estado = self.estado()
        estado['feeds'][0]['entidades'] = 0
        self.assertTrue(evaluar(estado, AHORA)['ok'])

    def test_fallo_parcial_latido_y_persistencia(self):
        self.assertFalse(evaluar(self.estado(20, 1000), AHORA)['ok'])
        estado = self.estado()
        estado['feeds'].append(dict(estado['feeds'][0], ultimo_ok_utc=None))
        self.assertFalse(evaluar(estado, AHORA)['ok'])
        for campo, valor in [('almacen_ok', False), ('feeds', []), ('actualizado_utc', 'inválido')]:
            estado = self.estado()
            estado[campo] = valor
            self.assertFalse(evaluar(estado, AHORA)['ok'])


class TestReintentos(unittest.TestCase):
    def test_fallo_de_guardado_no_confirma_hash_ni_etag(self):
        with tempfile.TemporaryDirectory() as carpeta, patch.object(recolector, 'RED', Path(carpeta)):
            args = argparse.Namespace(servicio='dbus', almacen='sqlite', sin_brutos=False,
                                      renfe_nucleos='', con_siri_vm=False, con_netex=False)
            rec = recolector.Recolector(args)
            self.addCleanup(rec.almacen.con.close)
            with patch.object(catalogo, 'descargar_indice', return_value=indice_completo()):
                rec.actualizar_catalogo()
            feed = rec.feeds[0]
            with patch.object(recolector, 'descargar_condicional', return_value=(200, b'datos', 'v1', 'fecha')), \
                 patch.object(rec, 'procesar', side_effect=[OSError('disco no disponible'), (0, 0, None)]):
                rec.consultar(feed)
                self.assertIsNone(rec.estado[feed['url']]['sha256'])
                self.assertIsNone(rec.estado[feed['url']]['etag'])
                rec.consultar(feed)
                self.assertEqual(rec.estado[feed['url']]['etag'], 'v1')
                self.assertEqual(rec.estado[feed['url']]['consultas'], 2)
                self.assertEqual(rec.estado[feed['url']]['errores_seguidos'], 0)
            rec.almacen.con.close()
