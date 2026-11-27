"""Tests del piloto. Ejecutar:  python -m unittest discover -s tests -v"""

from __future__ import annotations

import csv
import json
import shutil
import struct
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))

from operadores.dbus.backend.calidad_de_datos import analisis as analizar_dbus  # noqa: E402
from plataforma.ingesta.moveuskadi import read_gtfs, read_siri  # noqa: E402
from operadores.dbus.backend.seguimiento_flota.fusion import Fusion  # noqa: E402

T0 = datetime(2026, 11, 27, 8, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------- codificador protobuf mínimo
def _varint(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def _campo(num, valor):
    if isinstance(valor, int):
        return _varint(num << 3) + _varint(valor)
    if isinstance(valor, float):
        return _varint(num << 3 | 5) + struct.pack('<f', valor)
    if isinstance(valor, str):
        valor = valor.encode()
    return _varint(num << 3 | 2) + _varint(len(valor)) + valor


def _gtfs(entidades, ts=1795766400):
    header = _campo(1, '2.0') + _campo(3, ts)
    cuerpo = _campo(1, header)
    for e in entidades:
        trip = _campo(1, e['trip']) + _campo(5, e['route'])
        pos = _campo(1, e['lat']) + _campo(2, e['lon'])
        veh = _campo(1, trip) + _campo(2, pos) + _campo(5, e['ts']) + _campo(7, '36') + _campo(8, _campo(1, e['id']))
        if 'occ' in e:
            veh += _campo(9, e['occ'])
        cuerpo += _campo(2, _campo(1, e['id']) + _campo(4, veh))
    return cuerpo


SIRI = """<?xml version="1.0" encoding="UTF-8"?>
<Siri xmlns="http://www.siri.org.uk/siri"><ServiceDelivery><VehicleMonitoringDelivery>
<VehicleActivity><RecordedAtTime>2026-11-27T09:53:00+01:00</RecordedAtTime><VehicleMonitoringRef>824</VehicleMonitoringRef>
<MonitoredVehicleJourney><FramedVehicleJourneyRef><DatedVehicleJourneyRef>T1</DatedVehicleJourneyRef></FramedVehicleJourneyRef>
<RouteRef>8</RouteRef><VehicleLocation><Longitude>-1.98</Longitude><Latitude>43.31</Latitude></VehicleLocation>
<LocationRecordedAtTime>2026-11-27T09:53:00+01:00</LocationRecordedAtTime><Velocity>0</Velocity><Occupancy>empty</Occupancy>
<VehicleRef>824</VehicleRef><MonitoredCall><StopPointRef>36</StopPointRef></MonitoredCall></MonitoredVehicleJourney></VehicleActivity>
<VehicleActivity><MonitoredVehicleJourney><RouteRef>5</RouteRef><VehicleRef>1</VehicleRef></MonitoredVehicleJourney></VehicleActivity>
</VehicleMonitoringDelivery></ServiceDelivery></Siri>""".encode()


class TestLectores(unittest.TestCase):
    def test_gtfs_campos_y_ausentes(self):
        body = _gtfs([{'id': '824', 'trip': 'T1', 'route': '8', 'lat': 43.31, 'lon': -1.98, 'ts': 1795766000},
                      {'id': '1', 'trip': 'T2', 'route': '5', 'lat': 43.3, 'lon': -1.9, 'ts': 1795766000, 'occ': 0}])
        cab, regs = read_gtfs(body)
        self.assertEqual(len(regs), 2)
        r = regs[0]
        self.assertEqual((r['linea'], r['vehiculo_id'], r['viaje_id'], r['parada_ref']), ('8', '824', 'T1', '36'))
        self.assertAlmostEqual(r['latitud'], 43.31, places=4)
        self.assertIsNone(r['sentido'])          # direction_id ausente -> None, no '0'
        self.assertIsNone(r['velocidad'])
        self.assertIsNone(r['ocupacion'])
        self.assertEqual(regs[1]['ocupacion'], 'EMPTY')   # 0 presente -> EMPTY, distinto de ausente
        self.assertEqual(len(read_gtfs(body, ('8',))[1]), 1)
        self.assertIsNotNone(cab['hora_feed'])

    def test_siri(self):
        cab, regs = read_siri(SIRI, ('8',))
        self.assertEqual(len(regs), 1)
        r = regs[0]
        self.assertEqual(r['gps'], datetime(2026, 11, 27, 8, 53, tzinfo=timezone.utc))
        self.assertEqual((r['velocidad'], r['ocupacion'], r['viaje_id']), (0.0, 'empty', 'T1'))
        self.assertIsNone(r['sentido'])
        self.assertIsNone(cab['hora_feed'])      # este SIRI no publica ResponseTimestamp
        _, todos = read_siri(SIRI)
        self.assertIsNone(todos[1]['gps'])        # sin hora GPS: se conserva como None


def reg(veh='824', gps=T0, lat=43.31, lon=-1.98, viaje='T1', linea='8'):
    return {'vehiculo_id': veh, 'gps': gps, 'latitud': lat, 'longitud': lon, 'viaje_id': viaje, 'linea': linea}


class TestFusion(unittest.TestCase):
    def test_misma_lectura_dos_fuentes_un_marcador(self):
        f = Fusion()
        f.aplicar('GTFS-RT', [reg()], T0)
        r = f.aplicar('SIRI', [reg()], T0)
        self.assertEqual(len(f.vehiculos), 1)
        self.assertEqual(r['coincide_otra_fuente'], 1)
        self.assertEqual(f.vehiculos['824']['fuentes'], {'GTFS-RT', 'SIRI'})

    def test_nunca_retrocede(self):
        f = Fusion()
        f.aplicar('SIRI', [reg(gps=T0 + timedelta(seconds=120), lat=43.32)], T0)
        r = f.aplicar('GTFS-RT', [reg(gps=T0, lat=43.30)], T0)
        self.assertEqual(r['antigua_ignorada'], 1)
        self.assertEqual(f.vehiculos['824']['lat'], 43.32)

    def test_discrepancia_mantiene_punto(self):
        f = Fusion()
        f.aplicar('GTFS-RT', [reg()], T0)
        r = f.aplicar('SIRI', [reg(lat=43.3104)], T0)
        self.assertEqual(r['discrepancia'], 1)
        self.assertEqual(f.vehiculos['824']['lat'], 43.31)
        self.assertGreater(f.discrepancias[0]['distancia_m'], 40)

    def test_cambio_de_viaje_reinicia_rastro(self):
        f = Fusion()
        f.aplicar('GTFS-RT', [reg()], T0)
        f.aplicar('GTFS-RT', [reg(gps=T0 + timedelta(seconds=120), lat=43.311)], T0)
        self.assertEqual(len(f.vehiculos['824']['rastro']), 2)
        r = f.aplicar('GTFS-RT', [reg(gps=T0 + timedelta(seconds=240), viaje='T2')], T0)
        self.assertEqual(r['cambio_viaje'], 1)
        self.assertEqual(len(f.vehiculos['824']['rastro']), 1)

    def test_sin_hora_o_coordenada(self):
        f = Fusion()
        r = f.aplicar('SIRI', [reg(gps=None), reg(veh='2', lat=None), reg(veh='3', lat=0.0, lon=0.0)], T0)
        self.assertEqual((r['sin_hora_gps'], r['coordenada_invalida']), (1, 2))
        self.assertFalse(f.vehiculos)


class TestAnalisis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import subprocess
        subprocess.run([sys.executable, str(RAIZ / 'tests' / 'operadores' / 'dbus' / 'generar_muestra.py')], check=True, capture_output=True)
        cls.muestra = RAIZ / 'operadores' / 'dbus' / 'muestras' / 'muestra-sintetica'

    def test_detecta_casos_de_la_muestra(self):
        _, res = analizar_dbus.analizar(analizar_dbus.cargar_sesion(self.muestra), None)
        self.assertTrue(res['sesion']['muestra'])
        self.assertEqual(res['descargas']['SIRI']['error'], 3)
        self.assertEqual(res['descargas']['rondas_salvadas_por'], {'GTFS-RT': 3})
        self.assertEqual(res['actualizacion']['GTFS-RT']['retrocesos'], 1)
        self.assertEqual(res['concordancia']['desacuerdos'], 1)
        self.assertEqual(res['concordancia']['primero'].get('SIRI antes'), 1)
        self.assertEqual(res['concordancia']['mismo_gps_otro_viaje'], 0)
        self.assertEqual(res['combinar']['GTFS-RT']['mejoradas'], 1)
        self.assertEqual(res['cobertura']['GTFS-RT|29']['consultas_ok_sin_vehiculos'], 6)
        self.assertEqual(res['campos']['SIRI|velocidad_publicada']['distintos'], 1)

    def test_formato_v1(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            shutil.copy(self.muestra / 'consultas.csv', tmp)
            with (self.muestra / 'posiciones.csv').open(encoding='utf-8-sig', newline='') as f:
                filas = list(csv.DictReader(f))
            cols = analizar_dbus.CAMPOS_OPCIONALES
            v1 = [c for c in filas[0] if c not in {c for c, _ in cols[3:]}]
            with (tmp / 'posiciones.csv').open('w', encoding='utf-8-sig', newline='') as f:
                w = csv.DictWriter(f, v1, extrasaction='ignore')
                w.writeheader()
                w.writerows(filas)
            (tmp / 'sesion.json').write_text(json.dumps({'version_formato': 1, 'intervalo_s': 20,
                                                         'lineas': ['8', '9', '29']}), encoding='utf-8')
            inf, res = analizar_dbus.analizar(analizar_dbus.cargar_sesion(tmp), None)
            self.assertIn('no capturado (formato v1)', inf.texto())
            self.assertNotIn('SIRI|velocidad_publicada', res['campos'])
        finally:
            shutil.rmtree(tmp)


if __name__ == '__main__':
    unittest.main()
