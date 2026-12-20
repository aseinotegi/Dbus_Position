"""Horarios de otro día (C5): horario compacto por día, estado del servicio y API."""

import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta, timezone
from pathlib import Path
from unittest import mock
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import api as api_mod, horarios
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import red as red_mod
from tests.plataforma import test_reloj_fijo as reloj_fijo
from tests.plataforma.test_red_multimodal import gtfs_bus, gtfs_tren

MIERCOLES = date(2026, 12, 2)        # GTFS de prueba: 4 salidas de lunes a viernes, 1 el domingo, nada el sábado
                                     # y el martes 8 (festivo) sin servicio


class TestExtraer(unittest.TestCase):
    def test_horas_por_parada_del_dia_del_reloj_sin_la_final_ni_las_de_solo_bajar(self):
        """Regla de #480: cada salida va en el día del reloj en que ocurre. Las de 24:00 en adelante son del día
        siguiente y las del nocturno de la víspera que pasan de las 24:00 (``@ayer``) son de hoy, al principio."""
        red = {'fecha': '2026-12-02', 'paradas': {k: {'nombre': k.upper()} for k in 'abcd'}, 'patrones': [
            {'operador': 'op', 'linea': '1', 'destino': 'D', 'nombre': 'Uno', 'paradas': ['a', 'b', 'c', 'd'],
             'viajes': [{'salidas': [28800, 29100, 29400, 29700]},
                        {'salidas': [86100, 86460, 86700, 87000], 'sube': [True, False, True, True]}]},
            {'operador': 'op', 'linea': '1', 'destino': 'D', 'paradas': ['b', 'c', 'd'],
             'viajes': [{'salidas': [30000, 30300, 30600]}]},
            # nocturno de la víspera que pasa de las 24:00: sus salidas de después de medianoche son de hoy
            {'operador': 'op', 'linea': '1', 'destino': 'D', 'paradas': ['a', 'b', 'c', 'd'],
             'viajes': [{'id': 'n1@ayer', 'salidas': [-600, 300, 600, 900]}]},
            {'operador': 'op', 'linea': 'N', 'destino': 'D', 'paradas': ['a', 'd'],
             'viajes': [{'id': 'n2@ayer', 'salidas': [-300, 600]}]}]}
        h = horarios.extraer(red)
        sentido = h['lineas']['op:1']['sentidos'][0]
        self.assertEqual(sentido['viajes'], 4, 'los que salen alguna vez hoy, también el nocturno de la víspera')
        self.assertEqual([p[0] for p in sentido['paradas']], ['a', 'b', 'c', 'd'], 'recorrido principal')
        self.assertEqual(sentido['paradas'][0][2], [480, 1435], 'el de las 23:50 de la víspera no sale hoy de a')
        self.assertEqual(sentido['paradas'][1][2], [5, 485, 500], 'el de solo bajar no sale de b; el de ayer, sí')
        self.assertEqual(sentido['paradas'][2][2], [10, 490, 505], 'el «24:05» de hoy es de mañana')
        self.assertEqual(sentido['paradas'][3][2], [], 'en la final no se sale')
        self.assertEqual(horarios.hhmm(5), '00:05')
        self.assertEqual(horarios.resumen(h), {'op:1': 4}, 'la N no sale hoy de ninguna parada')

    def test_estado_de_cada_dia(self):
        dias = horarios.estado_dias([('d1', {'x': 100}), ('d2', {'x': 74}), ('d3', {}), ('d4', {'x': 75})], 'x')
        self.assertEqual([d['estado'] for d in dias], ['normal', 'reducido', 'sin_servicio', 'normal'])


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

    def test_dia_aun_no_preparado(self):
        with self.assertRaises(LookupError):
            self.servicio.horario('bus', '5', MIERCOLES, hoy=MIERCOLES)

    def test_siete_dias_con_servicio_reducido_y_sin_servicio(self):
        self.servicio.revisar_horarios(hoy=MIERCOLES)
        r = self.servicio.horario('bus', '5', MIERCOLES, hoy=MIERCOLES)
        self.assertEqual(r['estado'], 'normal')
        self.assertEqual([d['estado'] for d in r['dias']],
                         ['normal', 'normal', 'normal', 'sin_servicio', 'reducido', 'normal', 'sin_servicio'])
        self.assertEqual([d['salidas'] for d in r['dias']], [4, 4, 4, 0, 1, 4, 0])
        plaza = next(p for s in r['sentidos'] for p in s['paradas'] if p['id'] == 'bus:A')
        self.assertEqual(plaza['horas'], ['08:00', '08:10', '08:12', '23:50'])
        domingo = self.servicio.horario('bus', '5', MIERCOLES + timedelta(days=4), hoy=MIERCOLES)
        self.assertEqual(domingo['estado'], 'reducido')
        self.assertEqual(next(p for s in domingo['sentidos'] for p in s['paradas'] if p['id'] == 'bus:A')['horas'], ['09:00'])
        sabado = self.servicio.horario('bus', '5', MIERCOLES + timedelta(days=3), hoy=MIERCOLES)
        self.assertEqual((sabado['estado'], sabado['sentidos']), ('sin_servicio', []))
        self.assertIsNone(self.servicio.horario('bus', '99', MIERCOLES, hoy=MIERCOLES))

    def test_no_se_rehace_si_esta_al_dia_y_si_llega_un_gtfs_nuevo(self):
        self.assertTrue(self.servicio.asegurar_horario(MIERCOLES))
        self.assertFalse(self.servicio.asegurar_horario(MIERCOLES))
        nuevo = next(self.gtfs.glob('bus/red/gtfs/bus/*.zip'))
        futuro = time.time() + 60
        os.utime(nuevo, (futuro, futuro))
        self.assertTrue(self.servicio.asegurar_horario(MIERCOLES))

    def test_se_rehace_si_cambia_la_version_de_la_red(self):
        """#481 sube ``red.VERSION`` (Dbus a las 00:00): los horarios compactos ya hechos deben recogerlo."""
        self.assertTrue(self.servicio.asegurar_horario(MIERCOLES))
        self.assertFalse(self.servicio.asegurar_horario(MIERCOLES))
        with mock.patch.object(red_mod, 'VERSION', red_mod.VERSION + 1):
            self.assertTrue(self.servicio.asegurar_horario(MIERCOLES))
            self.assertFalse(self.servicio.asegurar_horario(MIERCOLES))

    def test_se_borran_los_dias_pasados(self):
        self.servicio.revisar_horarios(hoy=MIERCOLES)
        self.servicio.revisar_horarios(hoy=MIERCOLES + timedelta(days=1))
        nombres = sorted(p.name for p in self.servicio.carpeta_horarios.iterdir())
        self.assertNotIn('horario-20261202.json.gz', nombres)
        self.assertIn('horario-20261209.json.gz', nombres)
        self.assertEqual(len(nombres), 2 * horarios.DIAS)


class TestApi(unittest.TestCase):
    def setUp(self):
        # «hoy» de la API es el de Madrid (#480): la prueba y la API, con el mismo reloj, aunque la máquina esté en UTC
        reloj_fijo.fijar(self, reloj_fijo.UTC_2337, (sys.modules[__name__],), solo_datetime=(api_mod,),
                         zona=timezone.utc)
        self.hoy = date(2026, 12, 15)                   # 00:37 en Madrid; en la máquina (UTC), aún el 14
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))

    def test_fechas_fuera_de_rango(self):
        for fecha in (self.hoy - timedelta(days=1), self.hoy + timedelta(days=horarios.DIAS)):
            r = self.cliente.get('/api/v1/horario', params={'operador': 'dbus', 'linea': '13', 'fecha': fecha.isoformat()})
            self.assertEqual(r.status_code, 422, fecha)
        self.servicio.horario.assert_not_called()
        r = self.cliente.get('/api/v1/horario', params={'operador': 'dbus', 'linea': '13', 'fecha': 'mañana'})
        self.assertEqual(r.status_code, 422)

    def test_en_preparacion_desconocida_y_bien(self):
        q = {'operador': 'dbus', 'linea': '13'}
        self.servicio.horario.side_effect = LookupError('x')
        r = self.cliente.get('/api/v1/horario', params=q)
        self.assertEqual((r.status_code, r.headers.get('retry-after')), (503, '60'))
        self.servicio.horario.side_effect = None
        self.servicio.horario.return_value = None
        self.assertEqual(self.cliente.get('/api/v1/horario', params=q).status_code, 404)
        self.servicio.horario.return_value = {'operador': 'dbus', 'linea': '13', 'sentidos': [], 'estado': 'normal', 'dias': []}
        r = self.cliente.get('/api/v1/horario', params=q)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['operador_nombre'], 'Dbus')
        self.assertEqual(self.servicio.horario.call_args.args, ('dbus', '13', self.hoy))
        self.assertEqual(self.servicio.horario.call_args.kwargs, {'hoy': self.hoy})
        self.assertEqual(r.json()['hoy'], self.hoy.isoformat())


if __name__ == '__main__':
    unittest.main()
