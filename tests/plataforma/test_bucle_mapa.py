"""El hilo del mapa con --origen postgres no debe morir por una excepción en un paso (Q24.1)."""

import contextlib
import io
import threading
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
        return []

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
        motor.origen.lotes = lambda desde, ya: [(ahora, [])] if motor.origen.lecturas < 3 and \
            not setattr(motor.origen, 'lecturas', motor.origen.lecturas + 1) else []
        motor._recordar_fechas = lambda regs: None
        motor._evaluar_y_predecir = lambda: None
        intentos = []

        def aplicar(*a):
            intentos.append(1)
            raise ValueError('lote corrupto')

        motor._aplicar = aplicar
        vivo, hecho, _ = self.ejecutar(motor, lambda: motor.origen.lecturas >= 3 and motor.fallos_bucle >= 2)
        self.assertTrue(hecho)
        self.assertTrue(vivo)
        self.assertGreaterEqual(motor.fallos_bucle_seguidos, 2)   # fallos repetidos visibles

    def test_salud_expone_contadores_sin_detalles_internos(self):
        motor = motor_con_origen()
        motor.modo = 'vivo'
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            motor._ronda_protegida(lambda: (_ for _ in ()).throw(KeyError('/etc/secreto')))
        self.assertEqual(motor.fallos_bucle_seguidos, 1)
        self.assertNotIn('secreto', motor.ultimo_fallo_bucle_tipo)


if __name__ == '__main__':
    unittest.main()
