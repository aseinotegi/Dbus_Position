"""Servicio del planificador (red diaria automática) y respuesta de su API, sin PostgreSQL."""

import os
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

from plataforma.planificador import api
from plataforma.planificador.raptor import Planificador
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import paradas
from tests.plataforma.test_planificador import H, red_prueba
from tests.plataforma.test_red_multimodal import gtfs_bus, gtfs_tren


class TestServicio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.gtfs = raiz / 'gtfs'
        for servicio, crear in (('bus', gtfs_bus), ('tren', gtfs_tren)):
            ruta = self.gtfs / servicio / 'red' / 'gtfs' / servicio / '20261127-abc.zip'
            ruta.parent.mkdir(parents=True)
            crear(ruta)
        self.servicio = Servicio(carpeta_gtfs=self.gtfs, carpeta_red=raiz / 'red', tiempo_real=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_construye_y_no_repite(self):
        dia = date(2026, 12, 2)
        self.assertTrue(self.servicio.asegurar_red(dia))
        self.assertTrue(self.servicio.ruta(dia).exists())
        self.assertFalse(self.servicio.asegurar_red(dia))            # ya está al día
        red, plan = self.servicio.planificador(dia)
        self.assertIn('bus:A', red['paradas'])
        self.assertIsInstance(plan, Planificador)

    def test_reconstruye_si_llega_un_gtfs_nuevo(self):
        dia = date(2026, 12, 2)
        self.servicio.asegurar_red(dia)
        nuevo = next(self.gtfs.glob('bus/red/gtfs/bus/*.zip'))
        futuro = time.time() + 60
        os.utime(nuevo, (futuro, futuro))
        self.assertTrue(self.servicio.asegurar_red(dia))

    def test_sin_tiempo_real_usa_programado(self):
        red, _plan, info = self.servicio.con_previsiones(date(2026, 12, 2))
        self.assertIsNone(info)
        self.assertEqual(self.servicio.estado()['tiempo_real'], None)


class TestRespuesta(unittest.TestCase):
    def setUp(self):
        self.red = paradas.anotar(red_prueba())
        self.plan = Planificador(self.red)

    def test_colores(self):
        self.assertIsNone(api.color_linea('FFFFFF'))                  # Dbus declara sus líneas en blanco
        self.assertEqual(api.color_linea('da001c'), '#DA001C')
        self.assertIsNone(api.color_linea(''))

    def test_itinerario_json(self):
        it = self.plan.planificar(43.300, -1.980, 43.400, -1.900, 7 * H + 55 * 60)[-1]
        j = api.itinerario_json(self.red, self.plan, it, (43.300, -1.980, 'Casa'), (43.400, -1.900, 'Trabajo'))
        self.assertEqual(j['transbordos'], 1)
        self.assertEqual(j['vehiculos'], 2)
        self.assertEqual(j['con_tiempo_real'], 0)
        vehiculo = next(t for t in j['tramos'] if t['tipo'] == 'viaje')
        self.assertGreaterEqual(len(vehiculo['trazo']), 2)             # paradas para dibujar el tramo
        self.assertEqual(vehiculo['salida'], '08:00')
        self.assertIsNone(vehiculo['tiempo_real'])

    def test_resolver(self):
        lid = self.red['paradas']['bus:A']['lugar']
        self.assertEqual(api.resolver(None, self.red, lid)[3], self.red['lugares'][lid]['paradas'])
        self.assertEqual(api.resolver(None, self.red, '43.3,-1.98')[:2], (43.3, -1.98))


if __name__ == '__main__':
    unittest.main()
