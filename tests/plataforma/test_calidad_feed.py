"""Validación del feed GTFS-RT publicado (``calidad_feed``) y su vigilancia (``vigilancia.estado``)."""

import io
import json
import unittest
from datetime import datetime, timezone

from plataforma.tiempo_real import calidad_feed as cf
from plataforma.tiempo_real.gtfs_rt_salida import feed_trip_updates
from plataforma.vigilancia import estado

AHORA = 1796124900
HORARIO = {'T1': ('R1', ['S1', 'S2', 'S3']), 'T2': ('R1', ['S3', 'S2', 'S1'])}


def viaje(trip='T1', fecha='20261201', inicio='12:00:00', ruta='R1', marca=AHORA - 60, paradas=None, eid=None):
    paradas = paradas if paradas is not None else [
        {'stop_id': f'S{k}', 'arrival': {'time': AHORA + 60 * k, 'delay': 30, 'uncertainty': 45},
         'departure': {'time': AHORA + 60 * k, 'delay': 30, 'uncertainty': 45}} for k in (1, 2, 3)]
    return {'id': eid or f'{trip}-{fecha}', 'trip_update': {
        'trip': {'trip_id': trip, 'route_id': ruta, 'start_date': fecha, 'start_time': inicio},
        'timestamp': marca, 'delay': 30, 'stop_time_update': paradas}}


def validar(entidades, cabecera=AHORA, ahora=AHORA, horario=HORARIO.get):
    return cf.validar(feed_trip_updates(cabecera, entidades), ahora, horario)


class TestValidar(unittest.TestCase):
    def test_feed_correcto(self):
        r = validar([viaje(), viaje('T2', paradas=[{'stop_id': 'S2', 'arrival': {'time': AHORA + 60, 'delay': 0}}])])
        self.assertTrue(r['ok'], r)
        self.assertEqual((r['viajes'], r['paradas'], r['con_incertidumbre']), (2, 4, 3))
        self.assertEqual(r['avisos'], {})
        self.assertEqual(cf.describir(r), 'sin errores')

    def test_feed_vacio_es_valido(self):
        self.assertTrue(validar([])['ok'])

    def comprobar(self, regla, entidades, **kw):
        r = validar(entidades, **kw)
        grupo = r['errores'] if cf.REGLAS[regla][1] == 'error' else r['avisos']
        self.assertIn(regla, grupo, r)
        self.assertTrue(r['ejemplos'][regla])
        return r

    def test_cada_regla_detecta_su_fallo(self):
        p = lambda sid, t, dt=0: {'stop_id': sid, 'arrival': {'time': t, 'delay': 0},     # noqa: E731
                                  'departure': {'time': t + dt, 'delay': 0}}
        self.comprobar('horas_no_crecientes', [viaje(paradas=[p('S1', AHORA + 120), p('S2', AHORA + 60)])])
        self.comprobar('salida_antes_de_llegada', [viaje(paradas=[p('S1', AHORA + 120, dt=-30)])])
        self.comprobar('paradas_desordenadas', [viaje(paradas=[p('S2', AHORA + 60), p('S1', AHORA + 120)])])
        self.comprobar('parada_desconocida', [viaje(paradas=[p('S9', AHORA + 60)])])
        self.comprobar('viaje_desconocido', [viaje('T9')])
        self.comprobar('ruta_no_coincide', [viaje(ruta='R2')])
        self.comprobar('fecha_mal_formada', [viaje(fecha='2026-12-01')])
        self.comprobar('hora_inicio_mal_formada', [viaje(inicio='9:00')])
        self.comprobar('viaje_mas_nuevo_que_cabecera', [viaje(marca=AHORA + 30)])
        self.comprobar('marca_no_posix', [viaje(marca=AHORA * 1000)])
        self.comprobar('entidad_repetida', [viaje(), viaje('T2', eid='T1-20261201')])
        self.comprobar('viaje_repetido', [viaje(), viaje(eid='otra')])
        self.comprobar('sin_paradas', [viaje(paradas=[])])
        self.comprobar('incertidumbre_negativa',
                       [viaje(paradas=[{'stop_id': 'S1', 'arrival': {'time': AHORA, 'uncertainty': -5}}])])

    def test_avisos_no_invalidan(self):
        r = self.comprobar('cabecera_antigua', [viaje(marca=AHORA - 200)], ahora=AHORA + 120)
        self.assertTrue(r['ok'])
        self.comprobar('viaje_muy_antiguo', [viaje(marca=AHORA - 900)])

    def test_bytes_ilegibles_o_sin_cabecera(self):
        self.assertIn('ilegible', cf.validar(b'\xff\xff\xff', AHORA)['errores'])
        self.assertIn('sin_cabecera', cf.validar(b'', AHORA)['errores'])
        r = validar([viaje(paradas=[{'stop_id': 'S2', 'arrival': {'time': AHORA + 60}},
                                    {'stop_id': 'S1', 'arrival': {'time': AHORA}}])])
        self.assertIn('E002', cf.describir(r))

    def test_sin_gtfs_no_comprueba_viajes_ni_paradas(self):
        self.assertTrue(cf.validar(feed_trip_updates(AHORA, [viaje('T9')]), AHORA)['ok'])


def estado_feed(**cambios):
    e = {'version': 1, 'operador': 'dbus', 'feed_timestamp': AHORA, 'buses_en_ruta': 80, 'viajes_con_bus': 70,
         'viajes_sin_salir': 30, 'cobertura': 0.9, 'fuera_del_feed': {'horario que no encaja con su trazado': 8},
         'validacion': {'ok': True, 'errores': {}, 'avisos': {}}}
    e.update(cambios)
    return e


class TestVigilancia(unittest.TestCase):
    ahora = datetime.fromtimestamp(AHORA + 20, timezone.utc)

    def claves(self, **cambios):
        return {a['clave'] for a in estado.alertas_feeds([{'nombre': 'dbus', 'url': 'u', 'error': None,
                                                           'estado': estado_feed(**cambios)}], self.ahora)}

    def test_feed_sano_no_alerta(self):
        self.assertEqual(self.claves(), set())

    def test_parado_invalido_y_cobertura(self):
        self.assertEqual(self.claves(feed_timestamp=AHORA - 600), {'feed:dbus:parado'})
        invalido = {'ok': False, 'errores': {'horas_no_crecientes': 3}, 'avisos': {}}
        alerta = estado.alertas_feeds([{'nombre': 'dbus', 'url': 'u', 'error': None,
                                        'estado': estado_feed(validacion=invalido)}], self.ahora)
        self.assertEqual(alerta[0]['clave'], 'feed:dbus:invalido')
        self.assertIn('E022', alerta[0]['texto'])
        self.assertEqual(self.claves(cobertura=0.5), {'feed:dbus:cobertura'})
        self.assertEqual(self.claves(cobertura=0.5, buses_en_ruta=4), set())        # de noche no cuenta

    def test_feed_que_no_responde(self):
        def abrir(url, timeout):
            raise OSError('conexión rechazada')
        feeds = estado.leer_feeds_publicados('dbus=http://dbus-mapa:8080/gtfs-rt/estado.json', abrir=abrir)
        self.assertEqual(feeds[0]['nombre'], 'dbus')
        self.assertIn('conexión rechazada', feeds[0]['error'])
        alertas = estado.alertas_feeds(feeds, self.ahora)
        self.assertEqual([a['clave'] for a in alertas], ['feed:dbus:caido'])
        self.assertEqual(estado.leer_feeds_publicados(''), [])

    def test_lee_el_estado(self):
        class Respuesta(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        feeds = estado.leer_feeds_publicados('a=http://x/e.json, b=http://y/e.json',
                                             abrir=lambda url, timeout: Respuesta(json.dumps(estado_feed()).encode()))
        self.assertEqual([f['nombre'] for f in feeds], ['a', 'b'])
        self.assertEqual(feeds[1]['estado']['cobertura'], 0.9)


if __name__ == '__main__':
    unittest.main()
