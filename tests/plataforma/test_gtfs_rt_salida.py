"""El feed GTFS-RT que publicamos se lee con nuestro propio lector (y con el oficial: ver la validación en el diario)."""

import unittest

from plataforma.ingesta import gtfs_rt
from plataforma.tiempo_real.gtfs_rt_salida import _varint, feed_trip_updates


class TestFeed(unittest.TestCase):
    def test_no_confunde_cuerpo_invalido_con_feed_vacio(self):
        for cuerpo in (b'', b'\x0a\x00'):
            with self.subTest(cuerpo=cuerpo), self.assertRaises(ValueError):
                gtfs_rt.leer_feed(cuerpo)

    def test_interoperabilidad_con_esquema_oficial(self):
        from google.transit import gtfs_realtime_pb2
        salida = feed_trip_updates(1796020100, [{'id': 'T1', 'trip_update': {
            'trip': {'trip_id': 'T1'}, 'delay': -45,
            'stop_time_update': [{'stop_id': 'S1', 'arrival': {'time': 1796020115, 'delay': -45}}]}}])
        oficial = gtfs_realtime_pb2.FeedMessage()
        oficial.ParseFromString(salida)
        self.assertTrue(oficial.IsInitialized())
        self.assertEqual(oficial.entity[0].trip_update.stop_time_update[0].arrival.delay, -45)
        oficial.header.incrementality = gtfs_realtime_pb2.FeedHeader.DIFFERENTIAL
        with self.assertRaisesRegex(ValueError, 'DIFFERENTIAL'):
            gtfs_rt.leer_feed(oficial.SerializeToString())

    def test_varint_negativo_en_diez_bytes(self):
        self.assertEqual(_varint(300), bytes([0xAC, 0x02]))
        self.assertEqual(len(_varint(-8)), 10)

    def test_ida_y_vuelta(self):
        entidades = [{'id': 'T1-20261130', 'trip_update': {
            'trip': {'trip_id': 'T1', 'route_id': '5', 'start_date': '20261130', 'start_time': '07:09:00'},
            'vehicle': {'id': '823', 'label': '823'}, 'timestamp': 1796020000, 'delay': -45,
            'stop_time_update': [
                {'stop_id': '48', 'arrival': {'time': 1796020115, 'delay': -45, 'uncertainty': 60},
                 'departure': {'time': 1796020115, 'delay': -45, 'uncertainty': 60}},
                {'stop_id': '47', 'arrival': {'time': 1796020235, 'delay': 155}}]}}]
        cabecera, ents = gtfs_rt.leer_feed(feed_trip_updates(1796020100, entidades))
        self.assertEqual(cabecera['version'], '2.0')
        self.assertEqual(int(cabecera['hora'].timestamp()), 1796020100)
        filas = list(gtfs_rt.actualizaciones(ents))
        self.assertEqual([f['parada'] for f in filas], ['48', '47'])
        self.assertEqual(filas[0]['viaje_id'], 'T1')
        self.assertEqual(filas[0]['ruta'], '5')
        self.assertEqual(filas[0]['vehiculo_id'], '823')
        self.assertEqual(filas[0]['retraso_viaje'], -45)
        self.assertEqual(filas[0]['llegada_retraso'], -45)
        self.assertEqual(int(filas[1]['llegada'].timestamp()), 1796020235)
        self.assertEqual(filas[0]['inicio'], '20261130 07:09:00')

    def test_feed_vacio(self):
        cabecera, ents = gtfs_rt.leer_feed(feed_trip_updates(1, []))
        self.assertEqual(ents, [])


if __name__ == '__main__':
    unittest.main()
