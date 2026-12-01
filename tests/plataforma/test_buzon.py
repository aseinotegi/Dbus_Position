import argparse
import hashlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from plataforma.ingesta import recolector
from plataforma.ingesta.buzon import Buzon
from plataforma.ingesta.salud import evaluar

AHORA = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
FEED = {'url': 'https://fuente.example/rt', 'operador': 'dbus', 'tipo': 'posiciones', 'filtro_viaje': ('61',)}


class TestBuzon(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ruta = Path(self.tmp.name)
        self.buzon = Buzon(self.ruta / 'pendientes')

    def test_reinicio_conserva_captura_recepcion_y_filtros(self):
        ruta = self.buzon.encolar(FEED, b'original', AHORA)
        nuevo = Buzon(self.buzon.ruta)
        meta, cuerpo, recepcion = nuevo.leer(nuevo.pendientes()[0])
        self.assertEqual((cuerpo, recepcion, meta['feed']), (b'original', AHORA, FEED))
        self.assertEqual(nuevo.encolar(FEED, b'original', AHORA), ruta)
        self.assertEqual(len(nuevo.pendientes()), 1)
        self.assertEqual(nuevo.estado()['mas_antigua_utc'], AHORA.isoformat())
        nuevo.confirmar(ruta)
        self.assertFalse(nuevo.pendientes())

    def test_escritura_fallida_no_publica_un_registro_parcial(self):
        with patch('plataforma.ingesta.buzon.os.replace', side_effect=OSError('disco lleno')):
            with self.assertRaises(OSError):
                self.buzon.encolar(FEED, b'original', AHORA)
        self.assertFalse(self.buzon.pendientes())
        self.assertFalse(list(self.buzon.ruta.glob('*/*.tmp')))

    def test_checksum_y_cuarentena_conservan_evidencia(self):
        ruta = self.buzon.encolar(FEED, b'original', AHORA)
        ruta.write_bytes(ruta.read_bytes()[:-1] + b'X')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.buzon.leer(ruta)
        self.buzon.rechazar(ruta, 'checksum')
        self.assertFalse(self.buzon.pendientes())
        self.assertEqual(self.buzon.estado()['cuarentena'], 1)

    def test_persistencia_fallida_reintenta_en_orden_y_solo_confirma_al_final(self):
        with patch.object(recolector, 'RED', self.ruta):
            rec = recolector.Recolector(argparse.Namespace(servicio='dbus', almacen='sqlite', sin_brutos=False))
        self.addCleanup(rec.almacen.con.close)
        a = rec.buzon.encolar(FEED, b'A', AHORA)
        rec.buzon.encolar(FEED, b'B', AHORA.replace(second=1))
        rec.procesar = Mock(side_effect=OSError('base no disponible'))
        with self.assertRaises(OSError):
            rec.reprocesar()
        self.assertEqual(len(rec.buzon.pendientes()), 2)
        rec.procesar = Mock(return_value=(1, 1, AHORA))
        with patch.object(rec.almacen, 'consulta', side_effect=OSError('commit fallido')):
            with self.assertRaises(OSError):
                rec.reprocesar()
        self.assertTrue(a.exists())
        rec.procesar.reset_mock()
        rec.reprocesar()
        self.assertEqual([x.args[1] for x in rec.procesar.call_args_list], [b'A', b'B'])
        self.assertFalse(rec.buzon.pendientes())

    def test_feed_invalido_no_se_confirma_como_correcto(self):
        with patch.object(recolector, 'RED', self.ruta):
            rec = recolector.Recolector(argparse.Namespace(servicio='dbus', almacen='sqlite', sin_brutos=False))
        self.addCleanup(rec.almacen.con.close)
        rec.buzon.encolar(FEED, b'', AHORA)
        with self.assertRaisesRegex(ValueError, 'cuarentena'):
            rec.reprocesar()
        self.assertEqual(rec.buzon.estado()['cuarentena'], 1)
        self.assertTrue(list((self.ruta / 'brutos').glob('*/*/*.gz')))

    def test_salud_detecta_cola_atrasada_y_cuarentena(self):
        estado = {'actualizado_utc': AHORA.isoformat(), 'feeds': [dict(operador='dbus', tipo='posiciones',
                  cadencia_s=20, ultimo_ok_utc=AHORA.isoformat())]}
        self.assertTrue(evaluar(estado, AHORA)['ok'])
        for cola in ({'cuarentena': 1}, {'mas_antigua_utc': '2026-12-01T09:00:00+00:00'}):
            self.assertFalse(evaluar(dict(estado, cola=cola), AHORA)['ok'])
