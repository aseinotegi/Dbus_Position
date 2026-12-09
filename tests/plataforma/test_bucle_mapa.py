"""El hilo del mapa con --origen postgres no debe morir por una excepción en un paso (Q24.1)."""

import contextlib
import io
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import types
import unittest
from datetime import datetime, timezone
from unittest import mock

from operadores.dbus.backend.mapa import servidor


class OrigenFalso:
    def __init__(self):
        self.lecturas = 0

    def ultima_recepcion(self):
        return None

    def lotes(self, desde, ahora):
        self.lecturas += 1
        return [(r, g) for r, g in self.pendientes if desde is None or r > desde]

    pendientes = ()

    def retrasos(self, ahora):
        return {}


def motor_con_origen():
    motor = object.__new__(servidor.Motor)
    motor.sim = None
    motor.origen = OrigenFalso()
    motor.args = types.SimpleNamespace(intervalo=0)
    motor.parar = threading.Event()
    motor.lock = threading.Lock()
    motor.fuentes = {'PostgreSQL': servidor.EstadoFuente('PostgreSQL')}
    motor.ultimo_lote = None
    motor.lineas = []
    motor.ronda = 0
    motor.ultima_ronda_ok = None
    motor.fusion = types.SimpleNamespace(olvidar=lambda *a: None)
    motor.fallos_bucle = motor.fallos_bucle_seguidos = 0
    motor.intentos_lote = {}
    motor.lotes_descartados = motor.fallos_vehiculo = 0
    motor.ultimo_fallo_vehiculo_tipo = None
    motor.reloj = datetime.now(timezone.utc)
    motor.reloj_marca = 0.0
    motor.retrasos = {}
    motor.modo = 'vivo'
    motor.ultimo_fallo_bucle = motor.ultimo_fallo_bucle_tipo = None
    return motor


class BucleProtegido(unittest.TestCase):
    def ejecutar(self, motor, hasta):
        hilo = threading.Thread(target=motor.bucle, daemon=True)
        salida = io.StringIO()
        with mock.patch.object(servidor, 'MIRAR_LOTE_S', 0.01), contextlib.redirect_stdout(salida), \
                contextlib.redirect_stderr(salida):
            hilo.start()
            hecho = threading.Event()
            for _ in range(300):
                if hasta():
                    hecho.set()
                    break
                hilo.join(0.01)
            vivo = hilo.is_alive()
            motor.parar.set()
            hilo.join(2)
        return vivo, hecho.is_set(), salida.getvalue()

    def test_excepcion_al_evaluar_no_mata_el_hilo(self):
        motor = motor_con_origen()
        llamadas = []

        def evaluar():
            llamadas.append(1)
            if len(llamadas) == 1:
                raise RuntimeError('fallo interno con /ruta/secreta')

        motor._evaluar_y_predecir = evaluar
        vivo, hecho, salida = self.ejecutar(motor, lambda: len(llamadas) >= 3)
        self.assertTrue(hecho, 'el bucle dejó de ejecutar rondas tras la excepción')
        self.assertTrue(vivo)
        self.assertEqual(motor.fallos_bucle, 1)
        self.assertEqual(motor.fallos_bucle_seguidos, 0)   # la ronda siguiente salió bien
        self.assertIn('RuntimeError', salida)
        self.assertIn('Traceback', salida)                 # queda la traza en el registro
        self.assertEqual(motor.ultimo_fallo_bucle_tipo, 'RuntimeError')
        self.assertIsInstance(motor.ultimo_fallo_bucle, datetime)
        self.assertEqual(motor.ultimo_fallo_bucle.tzinfo, timezone.utc)

    def test_excepcion_al_aplicar_un_lote_no_mata_el_hilo(self):
        motor = motor_con_origen()
        ahora = datetime.now(timezone.utc)
        motor.origen.pendientes = [(ahora, [])]
        motor._recordar_fechas = lambda regs: None
        motor._evaluar_y_predecir = lambda: None
        intentos = []

        def aplicar(*a):
            intentos.append(1)
            raise ValueError('lote corrupto')

        motor._aplicar = aplicar
        vivo, hecho, _ = self.ejecutar(motor, lambda: motor.lotes_descartados >= 1)
        self.assertTrue(hecho)
        self.assertTrue(vivo)
        self.assertEqual(motor.fallos_bucle, servidor.MAX_INTENTOS_LOTE - 1)   # los intentos quedaron contados

    def test_salud_expone_contadores_sin_detalles_internos(self):
        motor = motor_con_origen()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            motor._ronda_protegida(lambda: (_ for _ in ()).throw(KeyError('/etc/secreto')))
        self.assertEqual(motor.fallos_bucle_seguidos, 1)
        self.assertNotIn('secreto', motor.ultimo_fallo_bucle_tipo)

    def test_ronda_que_falla_al_evaluar_no_se_da_por_buena(self):
        motor = motor_con_origen()
        motor._evaluar_y_predecir = mock.Mock(side_effect=RuntimeError('x'))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            motor._ronda_protegida(motor._paso_postgres)
        self.assertIsNone(motor.ultima_ronda_ok)

    def test_lote_que_siempre_falla_se_salta_en_memoria_tras_varios_intentos(self):
        motor = motor_con_origen()
        t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
        t1 = datetime(2026, 12, 9, 10, 1, tzinfo=timezone.utc)
        motor.origen.pendientes = [(t0, []), (t1, [])]
        motor._recordar_fechas = lambda regs: None
        motor._evaluar_y_predecir = lambda: None
        aplicados = []

        def aplicar(est, regs, recepcion, lm):
            if recepcion == t0:
                raise ValueError('lote corrupto')
            aplicados.append(recepcion)

        motor._aplicar = aplicar
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
            for _ in range(servidor.MAX_INTENTOS_LOTE + 1):
                motor._ronda_protegida(motor._paso_postgres)
        self.assertEqual(motor.ultimo_lote, t1)           # ya no se relee el lote venenoso
        self.assertEqual(motor.lotes_descartados, 1)
        self.assertEqual(aplicados, [t1])                  # y el siguiente sí se aplicó
        self.assertEqual(motor.fallos_bucle, servidor.MAX_INTENTOS_LOTE - 1)
        self.assertIn('descartado', salida.getvalue())

    def test_lote_fallido_no_pone_a_cero_los_errores_de_la_fuente(self):
        motor = motor_con_origen()
        est = motor.fuentes['PostgreSQL']
        est.errores_consecutivos = 2
        motor.lineas = []
        motor.fusion = types.SimpleNamespace(aplicar=mock.Mock(side_effect=ValueError('x')))
        with self.assertRaises(ValueError):
            motor._aplicar(est, [], datetime.now(timezone.utc), None)
        self.assertEqual(est.errores_consecutivos, 2)
        self.assertEqual(est.correctas, 0)

    def test_un_vehiculo_roto_no_deja_sin_evaluar_a_los_demas(self):
        motor = motor_con_origen()
        gps = datetime.now(timezone.utc)
        motor.fusion = types.SimpleNamespace(vehiculos={
            'roto': {'gps': gps, 'viaje_id': 'v1', 'linea': 'L1'},
            'bueno': {'gps': gps, 'viaje_id': 'v2', 'linea': 'L1'}})
        motor.gtfs = types.SimpleNamespace(disponible=False)
        motor.bases = {'fantasma': {'gps': gps, 'viaje': 'v0', 'metros': 1.0}}
        motor.ritmos = {'fantasma': {}}

        def situar(v):
            if v['viaje_id'] == 'v1':
                raise ZeroDivisionError('vehículo roto')
            return None, None, None, None

        motor.situar = situar
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
            motor._evaluar_y_predecir()
        self.assertIn('bueno', motor.bases)               # el sano se evaluó
        self.assertNotIn('fantasma', motor.bases)         # y la limpieza se ejecutó
        self.assertNotIn('fantasma', motor.ritmos)
        self.assertEqual(motor.fallos_vehiculo, 1)

    def test_registro_acotado_en_una_racha_de_fallos_iguales(self):
        motor = motor_con_origen()
        motor._evaluar_y_predecir = mock.Mock(side_effect=RuntimeError('x'))
        motor.origen.pendientes = ()
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
            for _ in range(20):
                motor._ronda_protegida(motor._paso_postgres)
        self.assertEqual(salida.getvalue().count('Traceback'), 1)       # traza solo al empezar la racha
        self.assertLessEqual(salida.getvalue().count('Ronda fallida'), 2)   # 1 al empezar + 0 resúmenes
        motor._evaluar_y_predecir = mock.Mock(side_effect=KeyError('y'))
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
            motor._ronda_protegida(motor._paso_postgres)
        self.assertEqual(salida.getvalue().count('Traceback'), 2)       # otra traza al cambiar de error


class SaludHttp(unittest.TestCase):
    def pedir(self, motor):
        from plataforma.comun.limites import Limitador, Limites
        manejador = servidor.crear_manejador(motor, Limites(general=Limitador(600, 100)))
        http = ThreadingHTTPServer(('127.0.0.1', 0), manejador)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{http.server_address[1]}/salud', timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def motor(self, seguidos):
        return types.SimpleNamespace(
            modo='vivo', ronda=5, ultima_ronda_ok=datetime.now(timezone.utc), fallos_bucle=seguidos,
            fallos_bucle_seguidos=seguidos, ultimo_fallo_bucle=datetime.now(timezone.utc) if seguidos else None,
            ultimo_fallo_bucle_tipo='RuntimeError' if seguidos else None, lotes_descartados=0, fallos_vehiculo=0)

    def test_salud_ok_y_con_campos_nuevos(self):
        codigo, cuerpo = self.pedir(self.motor(0))
        self.assertEqual(codigo, 200)
        self.assertEqual(cuerpo['fallos_bucle_seguidos'], 0)
        self.assertIsNone(cuerpo['ultimo_fallo_bucle_tipo'])

    def test_salud_503_con_fallos_seguidos_aunque_la_ronda_reciente_fuera_buena(self):
        codigo, cuerpo = self.pedir(self.motor(servidor.MAX_FALLOS_SALUD))
        self.assertEqual(codigo, 503)
        self.assertFalse(cuerpo['ok'])
        self.assertEqual(cuerpo['ultimo_fallo_bucle_tipo'], 'RuntimeError')   # solo el tipo, sin mensaje
        self.assertIn('ultimo_fallo_bucle_utc', cuerpo)


if __name__ == '__main__':
    unittest.main()
