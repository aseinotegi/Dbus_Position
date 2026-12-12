"""Programar una salida (#202): búhos de la madrugada siguiente, red del día sin preparar y días en memoria."""

import tempfile
import threading
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import red as red_mod
from plataforma.red_multimodal.red import calcular_transbordos

H = 3600
A = '43.3000,-1.9800'          # junto a la parada A
C = '43.3200,-1.9800'          # junto a la parada C (2,2 km: andando no compite con el bus)


def red_dia(dia, patrones):
    paradas = {f'dbus:{x}': {'nombre': x, 'lat': lat, 'lon': -1.98, 'operador': 'dbus', 'modos': ['bus']}
               for x, lat in (('A', 43.300), ('B', 43.310), ('C', 43.320))}
    return {'fecha': dia.isoformat(), 'version': red_mod.VERSION, 'paradas': paradas,
            'transbordos': calcular_transbordos(paradas), 'patrones': patrones}


def patron(linea, viajes):
    return {'id': f'dbus:{linea}', 'operador': 'dbus', 'linea': linea, 'modo': 'bus', 'destino': 'C',
            'paradas': ['dbus:A', 'dbus:B', 'dbus:C'], 'viajes': viajes}


def viaje(i, t0, **extra):
    s = [t0, t0 + 600, t0 + 1200]
    return {'id': i, 'llegadas': s, 'salidas': list(s), 'sube': None, 'baja': None, **extra}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.s.arrancar = lambda: None                     # sin hilos de fondo: la prueba controla las redes
        self.cliente = TestClient(crear_app(self.s, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                            vias=mock.Mock()), raise_server_exceptions=False)
        self.addCleanup(self.cliente.close)
        self.hoy = date.today()

    def planificar(self, dia, hora):
        return self.cliente.get('/api/v1/planificar', params={'desde': A, 'hasta': C, 'fecha': dia.isoformat(),
                                                              'hora': hora})

    @staticmethod
    def lineas(respuesta):
        return [[(t['linea'], t['salida']) for t in it['tramos'] if t['tipo'] == 'viaje']
                for it in respuesta.json()['itinerarios']]


class TestMadrugada(Base):
    def setUp(self):
        super().setUp()
        # sábado (mañana): línea 8 de día; domingo (pasado mañana): el búho B1 a las 00:05, del servicio del domingo
        self.sabado, self.domingo = self.hoy + timedelta(days=1), self.hoy + timedelta(days=2)
        self.s.redes[self.sabado] = red_dia(self.sabado, [patron('8', [viaje('d1', 8 * H)])])
        self.s.redes[self.domingo] = red_dia(self.domingo, [patron('B1', [viaje('n1', 5 * 60), viaje('n2', 5 * H)])])

    def test_sabado_a_las_2330_sale_el_buho_de_las_0005(self):
        """Regresión: la red del sábado no tiene el búho de las 00:05 (es del día de servicio del domingo)."""
        r = self.planificar(self.sabado, '23:30')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn([('B1', '24:05')], self.lineas(r))
        self.assertEqual(r.json()['fecha'], self.sabado.isoformat())


class TestOtroDia(Base):
    def test_fecha_futura_sin_horas_previstas_ni_avisos(self):
        """Contrato: otro día solo da horario programado, aunque la red guardada traiga marcas de tiempo real."""
        dia = self.hoy + timedelta(days=2)
        self.s.redes[dia] = red_dia(dia, [patron('8', [viaje('d1', 8 * H, tiempo_real='gps',
                                                             salidas_prog=[8 * H, 8 * H + 600, 8 * H + 1200],
                                                             llegadas_prog=[8 * H, 8 * H + 600, 8 * H + 1200])])])
        r = self.planificar(dia, '07:30')
        self.assertEqual(r.status_code, 200, r.text)
        cuerpo = r.json()
        self.assertIsNone(cuerpo['tiempo_real'])
        self.assertNotIn('avisos', cuerpo)
        tramos = [t for it in cuerpo['itinerarios'] for t in it['tramos'] if t['tipo'] == 'viaje']
        self.assertEqual([t['linea'] for t in tramos], ['8'])
        self.assertFalse(any(t.get('tiempo_real') or 'retraso_salida_min' in t for t in tramos))
        self.assertEqual([it['con_tiempo_real'] for it in cuerpo['itinerarios']], [0])


class TestRedSinPreparar(Base):
    def test_red_del_dia_sin_preparar_da_503_y_no_se_construye_en_la_peticion(self):
        """Regresión: la petición construía la red (≈19 s) o fallaba con 500."""
        dia = self.hoy + timedelta(days=3)
        hilos = []
        hecho = threading.Event()

        def asegurar(dia_, forzar=False):
            hilos.append(threading.current_thread().name)
            hecho.set()

        with mock.patch.object(red_mod, 'construir') as construir, \
                mock.patch.object(self.s, 'asegurar_red', side_effect=asegurar):
            r = self.planificar(dia, '10:00')
            self.assertEqual(r.status_code, 503, r.text)
            self.assertTrue(hecho.wait(5))                  # se prepara aparte...
        self.assertEqual(r.headers.get('Retry-After'), '30')
        self.assertEqual(hilos, [f'red-{dia}'])             # ...en su hilo, no en el de la petición
        construir.assert_not_called()

    def test_red_de_version_antigua_da_503_sin_reconstruirla_en_la_peticion(self):
        dia = self.hoy + timedelta(days=3)
        red_mod.guardar(dict(red_dia(dia, []), version=red_mod.VERSION - 1), self.s.ruta(dia))
        peticion = []

        def asegurar(dia_, forzar=False):
            peticion.append(threading.current_thread().name)

        with mock.patch.object(red_mod, 'construir') as construir, \
                mock.patch.object(self.s, 'asegurar_red', side_effect=asegurar):
            r = self.planificar(dia, '10:00')
            self.assertEqual(r.status_code, 503, r.text)
            for _ in range(500):
                if peticion:
                    break
                time.sleep(0.01)
        self.assertEqual(peticion, [f'red-{dia}'])        # la reconstrucción va aparte
        construir.assert_not_called()

    def test_tras_prepararla_aparte_se_planifica(self):
        dia = self.hoy + timedelta(days=3)

        def construir(dia_, forzar=False):
            red_mod.guardar(red_dia(dia, [patron('8', [viaje('d1', 8 * H)])]), self.s.ruta(dia))

        with mock.patch.object(self.s, 'asegurar_red', side_effect=construir):
            self.assertEqual(self.planificar(dia, '07:30').status_code, 503)
            for _ in range(500):                           # el hilo de fondo termina en milisegundos
                if self.planificar(dia, '07:30').status_code == 200:
                    break
                time.sleep(0.01)
            r = self.planificar(dia, '07:30')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.lineas(r), [[('8', '08:00')]])


class TestDiasEnMemoria(Base):
    def test_como_mucho_hoy_manana_y_un_dia_mas(self):
        """Regresión: quedaban en memoria hasta 9 redes (de ayer a hoy+7) y el contenedor tiene 1 GiB."""
        for n in range(6):
            d = self.hoy + timedelta(days=n)
            red_mod.guardar(red_dia(d, [patron('8', [viaje('d1', 8 * H)])]), self.s.ruta(d))
        for n in range(6):
            r = self.planificar(self.hoy + timedelta(days=n), '07:30')
            self.assertEqual(r.status_code, 200, r.text)
        ultimo = self.hoy + timedelta(days=5)
        self.assertLessEqual(set(self.s.redes), {self.hoy, self.hoy + timedelta(days=1), ultimo})
        self.assertIn(ultimo, self.s.redes)
        self.assertLessEqual(set(self.s.planes), set(self.s.redes))
