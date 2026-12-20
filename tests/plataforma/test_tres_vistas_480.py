"""La misma próxima salida en las tres vistas de una parada (#480).

#480 pide que la ficha de parada, el horario de línea e «Ir» den lo mismo a la misma hora. Para una misma parada y
línea, a las 23:55, 00:03 y 03:00 de cada cambio de día, se compara la próxima salida (en minutos desde la
medianoche del día del reloj, en Madrid) en:

- la ficha de parada del mapa de Dbus (``GtfsEstatico.salidas``, ventana de -20 a +120 min);
- la lista de salidas de la parada en «Ir» (``Servicio.salidas_parada``, próximas 2 h);
- el horario de línea (``/api/v1/horario``): la primera de «Hoy» desde la hora del reloj o, si no quedan, la primera
  de «Mañana».

Si las dos listas de parada no tienen nada en sus 2 h, el horario tampoco puede tener nada antes. Casos: Txara II
con el 9 y el B3 (GTFS que imita al de Dbus, de ``test_medianoche``) e Intxaurrondo con la T1 (como Euskotren, de
``test_horarios_noche``; esa parada no tiene ficha en el mapa de Dbus).
"""

import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from datetime import timedelta
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador import api as api_mod, servicio as srv
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_de_transporte.gtfs_estatico import GtfsEstatico, construir_resumen
from tests.plataforma import test_reloj_fijo as reloj_fijo
from tests.plataforma.test_horarios_noche import (DOMINGO as DOMINGO_T1, FESTIVO as FESTIVO_T1, SABADO as SABADO_T1,
                                                  VISPERA as VISPERA_T1, gtfs_euskotren, madrid, minutos)
from tests.plataforma.test_medianoche import NOCHES, gtfs_noches

VENTANA_MIN = 120


class TestTresVistas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = Path(cls.tmp.name)
        rutas = {}
        for carpeta, crear in (('euskotren', gtfs_euskotren), ('dbus', gtfs_noches)):
            ruta = raiz / 'gtfs' / carpeta / 'red' / 'gtfs' / carpeta / '20261213-abc.zip'
            ruta.parent.mkdir(parents=True)
            crear(ruta)
            rutas[carpeta] = ruta
        cls.gtfs = GtfsEstatico(construir_resumen(rutas['dbus']))
        cls.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        cls.s.arrancar = lambda: None                    # sin hilos de fondo: la prueba prepara redes y horarios
        cls.cliente = TestClient(crear_app(cls.s, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                           vias=mock.Mock()), raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        cls.cliente.close()
        cls.tmp.cleanup()

    @staticmethod
    @contextmanager
    def reloj(instante):
        falso_date, falso_datetime, _dia = reloj_fijo.reloj_en(instante)
        with ExitStack() as pila:
            pila.enter_context(mock.patch.object(srv, 'date', falso_date))
            pila.enter_context(mock.patch.object(srv, 'datetime', falso_datetime))
            pila.enter_context(mock.patch.object(api_mod, 'datetime', falso_datetime))
            yield

    def preparar(self, vispera):
        """Redes de la víspera y del día siguiente y horarios de la semana desde la víspera, como en producción."""
        with self.reloj(madrid(vispera, 12, 0)), mock.patch.object(srv, 'log'):
            for n in (0, 1):
                self.s.asegurar_red(vispera + timedelta(days=n))
            self.s.revisar_horarios(hoy=vispera)

    # ---- las tres vistas: próxima salida en minutos desde la medianoche del día del reloj (None: nada en 2 h)
    def en_mapa(self, instante, linea):
        medianoche = instante.replace(hour=0, minute=0, second=0)
        rutas = self.gtfs.resumen['rutas']
        res = [t for t, trip in self.gtfs.salidas('93', instante, antes_min=20, despues_min=VENTANA_MIN)
               if rutas[self.gtfs.viaje(trip)['ruta']]['corto'] == linea and t >= instante]
        return int((min(res) - medianoche).total_seconds()) // 60 if res else None

    def en_ir(self, instante, parada, linea):
        with self.reloj(instante):
            _p, grupos, ahora_s = self.s.salidas_parada(parada, instante)
        res = [p['salida_s'] for g in grupos if g['linea'] == linea for p in g['pasos'] if p['salida_s'] >= ahora_s]
        return min(res) // 60 if res else None

    def horario(self, instante, operador, linea, fecha=None):
        q = {'operador': operador, 'linea': linea, **({'fecha': fecha.isoformat()} if fecha else {})}
        with self.reloj(instante):
            r = self.cliente.get('/api/v1/horario', params=q)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    @staticmethod
    def horas(h, parada):
        return next((p['horas'] for s in h['sentidos'] for p in s['paradas'] if p['id'].endswith(f':{parada}')), [])

    def en_horario(self, instante, operador, linea, parada):
        ahora = instante.hour * 60 + instante.minute
        quedan = [minutos(x) for x in self.horas(self.horario(instante, operador, linea), parada)
                  if minutos(x) >= ahora]
        if quedan:
            return quedan[0]
        manana = self.horas(self.horario(instante, operador, linea, instante.date() + timedelta(days=1)), parada)
        return 1440 + minutos(manana[0]) if manana else None

    def comparar(self, instante, vistas, horario):
        """Las listas de parada dan lo mismo que el horario, o nada si el horario no tiene nada en sus 2 h."""
        ahora = instante.hour * 60 + instante.minute
        for nombre, valor in vistas.items():
            if valor is None:
                self.assertTrue(horario is None or horario - ahora > VENTANA_MIN,
                                f'{nombre}: nada en 2 h y el horario da {horario}')
            else:
                self.assertEqual(valor, horario, f'{nombre} frente al horario de línea')

    @staticmethod
    def instantes(vispera):
        siguiente = vispera + timedelta(days=1)
        return (madrid(vispera, 23, 55), madrid(siguiente, 0, 3), madrid(siguiente, 3, 0))

    def test_txara_ii_9_y_b3_mapa_ir_y_horario(self):
        for nombre, (vispera, _esperado) in NOCHES.items():
            self.preparar(vispera)
            for instante in self.instantes(vispera):
                for linea in ('9', 'B3'):
                    with self.subTest(noche=nombre, hora=instante.strftime('%H:%M'), linea=linea):
                        self.comparar(instante, {'mapa': self.en_mapa(instante, linea),
                                                 'ir': self.en_ir(instante, 'dbus:93', linea)},
                                      self.en_horario(instante, 'dbus', linea, '93'))

    def test_intxaurrondo_t1_ir_y_horario(self):
        for nombre, vispera in (('sábado a domingo', SABADO_T1), ('domingo a lunes', DOMINGO_T1),
                                ('víspera a festivo', VISPERA_T1)):
            self.preparar(vispera)
            for instante in self.instantes(vispera):
                with self.subTest(noche=nombre, hora=instante.strftime('%H:%M')):
                    self.comparar(instante, {'ir': self.en_ir(instante, 'euskotren:INT', 'T1')},
                                  self.en_horario(instante, 'euskotren', 'T1', 'INT'))
        self.assertEqual(FESTIVO_T1, VISPERA_T1 + timedelta(days=1))


if __name__ == '__main__':
    unittest.main()
