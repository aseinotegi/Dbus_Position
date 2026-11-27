"""Tests de la recopilación multimodal: catálogo, lector GTFS-RT genérico y almacén de la red."""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from localizacion_buses.fuentes_abiertas import gtfs_rt  # noqa: E402
from localizacion_buses.recopilacion_red import catalogo  # noqa: E402
from localizacion_buses.recopilacion_red.almacen_red import AlmacenRed  # noqa: E402

T0 = datetime(2026, 11, 27, 8, 0, tzinfo=timezone.utc)
P = 'https://opendata.euskadi.eus/transport/moveuskadi/'


def _varint(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def _c(num, valor):
    if isinstance(valor, int):
        return _varint(num << 3) + _varint(valor & (2 ** 64 - 1))
    if isinstance(valor, float):
        return _varint(num << 3 | 5) + struct.pack('<f', valor)
    if isinstance(valor, str):
        valor = valor.encode()
    return _varint(num << 3 | 2) + _varint(len(valor)) + valor


def _texto(t, idioma='es'):
    return _c(1, _c(1, t) + _c(2, idioma))


INDICE = {'data': {
    'Dbus': [{'format': 'GTFS-RT', 'url': P + 'dbus/gtfsrt_dbus_vehicle_positions.pb', 'name': 'gtfsrt_dbus_vehicle_positions.pb'},
             {'format': 'GTFS-RT', 'url': P + 'dbus/gtfsrt_dbus_alerts.pb', 'name': 'gtfsrt_dbus_alerts.pb'},
             {'format': 'SIRI', 'url': P + 'dbus/siri_dbus_vehicle_monitoring.xml', 'name': 'siri_dbus_vehicle_monitoring.xml'},
             {'format': 'GTFS', 'url': P + 'dbus/gtfs_dbus.zip', 'name': 'gtfs_dbus.zip'},
             {'format': 'NETEX', 'url': P + 'dbus/netex_dbus.zip', 'name': 'netex_dbus.zip'}],
    'Errenteria Urbanoa': [{'format': 'GTFS-RT', 'url': P + 'errenteria/gtfsrt_errenteriako urbanoa_vehicle_positions.pb',
                            'name': 'gtfsrt_errenteriako urbanoa_vehicle_positions.pb'}],
    'Pesa (Lurraldebus)': [{'format': 'GTFS-RT', 'url': P + 'lurraldebus/pesa/gtfsrt_pesa_trip_updates.pb',
                            'name': 'gtfsrt_pesa_trip_updates.pb'}],
    'BizkaiBus': [{'format': 'GTFS-RT', 'url': P + 'bizkaibus/gtfsrt_bizkaibus_vehicle_positions.pb',
                   'name': 'gtfsrt_bizkaibus_vehicle_positions.pb'}],
    'AlavaBus': [{'format': 'GTFS-RT', 'url': P + 'alavabus/position.bin', 'name': 'position.bin'}],
}}


class TestCatalogo(unittest.TestCase):
    def test_seleccion_gipuzkoa_y_tipos(self):
        feeds = catalogo.construir(INDICE, 'gipuzkoa', ('61',))
        ops = {f['operador'] for f in feeds}
        self.assertIn('lurraldebus-pesa', ops)
        self.assertNotIn('bizkaibus', ops)
        tipos = {(f['operador'], f['tipo']) for f in feeds}
        self.assertIn(('dbus', 'alertas'), tipos)
        self.assertIn(('dbus', 'gtfs'), tipos)
        self.assertNotIn(('dbus', 'siri_vm'), tipos)             # redundante: solo con --con-siri-vm
        self.assertNotIn(('dbus', 'netex'), tipos)
        errenteria = next(f for f in feeds if f['operador'] == 'errenteria')
        self.assertIn('%20', errenteria['url'])                    # espacios codificados
        self.assertTrue(errenteria['url'].startswith(catalogo.PREFIJO_DIRECTO))
        renfe = [f for f in feeds if f['operador'] == 'renfe-cercanias-rt']
        self.assertEqual({f['tipo'] for f in renfe}, {'posiciones', 'previsiones', 'alertas'})
        self.assertEqual(next(f for f in renfe if f['tipo'] == 'posiciones')['filtro_viaje'], ('61',))

    def test_todos_y_sin_renfe(self):
        feeds = catalogo.construir(INDICE, 'todos', ())
        self.assertIn('bizkaibus', {f['operador'] for f in feeds})
        self.assertEqual(next(f for f in feeds if f['operador'] == 'alavabus')['tipo'], 'posiciones')
        self.assertFalse([f for f in feeds if f['operador'].startswith('renfe')])


class TestGtfsRt(unittest.TestCase):
    def test_actualizaciones_y_alertas(self):
        tu = _c(1, _c(1, 'V1') + _c(5, 'C1')) + _c(2, _c(1, 3) + _c(4, '11511') + _c(2, _c(1, -120))) \
            + _c(2, _c(1, 4) + _c(4, '11513') + _c(2, _c(1, 60) + _c(2, 1795766400)))
        alerta = _c(1, _c(1, 1795760000)) + _c(5, _c(2, '61T0001C1')) + _c(6, 9) + _c(7, 3) \
            + _c(10, _texto('Obras', 'es') + _texto('Lanak', 'eu')) + _c(11, _texto('Retrasos por obras'))
        feed = _c(1, _c(1, '2.0') + _c(3, 1795766400)) + _c(2, _c(1, 'e1') + _c(3, tu)) + _c(2, _c(1, 'a1') + _c(5, alerta))
        cab, ents = gtfs_rt.leer_feed(feed)
        filas = list(gtfs_rt.actualizaciones(ents))
        self.assertEqual([f['parada'] for f in filas], ['11511', '11513'])
        self.assertEqual(filas[0]['llegada_retraso'], -120)                 # adelanto (entero con signo)
        self.assertEqual(filas[1]['llegada'], datetime.fromtimestamp(1795766400, timezone.utc))
        a = next(gtfs_rt.alertas(ents))
        self.assertEqual((a['causa'], a['efecto'], a['cabecera']), ('MAINTENANCE', 'SIGNIFICANT_DELAYS', 'Obras'))
        self.assertEqual(a['textos']['cabecera']['eu'], 'Lanak')
        self.assertEqual(a['afectados'], [{'ruta': '61T0001C1'}])


class TestAlmacenRed(unittest.TestCase):
    def test_previsiones_y_alertas_solo_cambios(self):
        alm = AlmacenRed(Path(tempfile.mkdtemp()) / 'red.sqlite')
        fila = {'viaje_id': 'V1', 'parada': 'S1', 'ruta': 'C1', 'inicio': None, 'secuencia': 1, 'vehiculo_id': None,
                'hora': None, 'retraso_viaje': None, 'llegada_retraso': 60, 'llegada': None, 'salida_retraso': None,
                'salida': None, 'relacion_parada': 0}
        self.assertEqual(alm.previsiones('renfe', T0, [fila]), 1)
        self.assertEqual(alm.previsiones('renfe', T0.replace(minute=1), [fila]), 0)
        self.assertEqual(alm.previsiones('renfe', T0.replace(minute=2), [dict(fila, llegada_retraso=120)]), 1)
        alerta = {'alerta_id': 'A', 'causa': None, 'efecto': None, 'cabecera': 'x', 'descripcion': 'y', 'url': None,
                  'periodos': [], 'afectados': [], 'textos': {}}
        self.assertEqual(alm.alertas('renfe', T0, [alerta]), 1)
        self.assertEqual(alm.alertas('renfe', T0.replace(minute=5), [alerta]), 0)
        self.assertEqual(alm.alertas('renfe', T0.replace(minute=6), [dict(alerta, descripcion='z')]), 1)
        ultima = alm.con.execute("SELECT ultima_vista_utc FROM alertas WHERE descripcion = 'y'").fetchone()[0]
        self.assertTrue(ultima.startswith('2026-11-27T08:05'))
        alm.con.close()


if __name__ == '__main__':
    unittest.main()
