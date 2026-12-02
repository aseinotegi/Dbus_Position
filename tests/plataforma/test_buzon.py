import argparse
import hashlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from plataforma.ingesta import recolector
import json
import sys

from plataforma.ingesta import buzon as buzon_mod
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

    # Lo que publicó Euskotren a medianoche del 1/12/2026: cabecera GTFS-RT válida seguida de ceros
    BASURA_DE_LA_FUENTE = bytes.fromhex('0a0d0a03322e30100018f1a2bdd806') + bytes(12)

    def recolector(self):
        with patch.object(recolector, 'RED', self.ruta):
            rec = recolector.Recolector(argparse.Namespace(servicio='dbus', almacen='sqlite', sin_brutos=False))
        self.addCleanup(rec.almacen.con.close)
        return rec

    def test_cuerpo_invalido_de_la_fuente_no_pone_la_salud_en_rojo(self):
        rec = self.recolector()
        rec.buzon.encolar(FEED, self.BASURA_DE_LA_FUENTE, AHORA)
        with self.assertRaisesRegex(ValueError, 'cuarentena'):
            rec.reprocesar()
        estado = rec.buzon.estado()
        self.assertEqual((estado['cuarentena'], estado['cuarentena_fuente']), (0, 1))
        base = {'actualizado_utc': AHORA.isoformat(), 'feeds': [dict(operador='dbus', tipo='posiciones',
                cadencia_s=20, ultimo_ok_utc=AHORA.isoformat())]}
        self.assertTrue(evaluar(dict(base, cola=estado), AHORA)['ok'])
        # Un protobuf válido que el lector rechaza sí exige revisión
        rec.buzon.encolar(FEED, b'', AHORA.replace(second=5))
        with self.assertRaises(ValueError):
            rec.reprocesar()
        self.assertEqual(rec.buzon.estado()['cuarentena'], 1)
        self.assertFalse(evaluar(dict(base, cola=rec.buzon.estado()), AHORA)['ok'])

    def test_cuarentena_anterior_sin_origen_se_clasifica_al_leerla(self):
        ruta = self.buzon.encolar(dict(FEED, tipo='previsiones'), self.BASURA_DE_LA_FUENTE, AHORA)
        self.buzon.rechazar(ruta, 'ValueError: Campo GTFS-RT inválido')
        nota = next(self.buzon.ruta.glob('cuarentena/*/*.json'))
        nota.write_text(json.dumps({'motivo': 'ValueError: Campo GTFS-RT inválido'}), encoding='utf-8')   # como el 1/12
        self.assertEqual(self.buzon.estado()['cuarentena_fuente'], 1)

    def test_revisar_conserva_el_original_con_su_nota(self):
        ruta = self.buzon.encolar(FEED, b'original', AHORA)
        self.buzon.rechazar(ruta, 'checksum')
        en_cuarentena = next(self.buzon.ruta.glob('cuarentena/*/*.captura'))
        with self.assertRaisesRegex(ValueError, 'nota'):
            self.buzon.revisar(en_cuarentena, 'corto')
        with self.assertRaisesRegex(ValueError, 'cuarentena'):
            self.buzon.revisar(self.buzon.ruta / 'otro.captura', 'nota suficientemente larga')
        destino = self.buzon.revisar(en_cuarentena, 'Comprobado: corrupción en disco, sin datos útiles')
        self.assertEqual(self.buzon.leer(destino)[1], b'original')
        nota = json.loads(destino.with_suffix('.json').read_text(encoding='utf-8'))
        self.assertEqual((nota['motivo'], nota['revision']['nota'][:11]), ('checksum', 'Comprobado:'))
        self.assertEqual({k: self.buzon.estado()[k] for k in ('cuarentena', 'revisadas')}, {'cuarentena': 0, 'revisadas': 1})

    def test_orden_buzon(self):
        ruta = self.buzon.encolar(FEED, self.BASURA_DE_LA_FUENTE, AHORA)
        self.buzon.rechazar(ruta, 'Campo GTFS-RT inválido', 'fuente')
        nombre = next(self.buzon.ruta.glob('cuarentena/*/*.captura')).name
        with patch.object(recolector, 'RED', self.ruta),                 patch.object(sys, 'argv', ['buzon', '--revisar', nombre, '--nota', 'Fichero inválido de la fuente']):
            self.assertEqual(buzon_mod.main(), 0)
        self.assertEqual(Buzon(self.buzon.ruta).estado()['revisadas'], 1)

    def test_salud_detecta_cola_atrasada_y_cuarentena(self):
        estado = {'actualizado_utc': AHORA.isoformat(), 'feeds': [dict(operador='dbus', tipo='posiciones',
                  cadencia_s=20, ultimo_ok_utc=AHORA.isoformat())]}
        self.assertTrue(evaluar(estado, AHORA)['ok'])
        for cola in ({'cuarentena': 1}, {'mas_antigua_utc': '2026-12-01T09:00:00+00:00'}):
            self.assertFalse(evaluar(dict(estado, cola=cola), AHORA)['ok'])
