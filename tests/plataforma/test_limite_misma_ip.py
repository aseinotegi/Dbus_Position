"""Límite por IP del mapa público con varias personas tras la misma IP (#318).

Un jurado de cinco personas en una oficina sale a internet con una sola IP. El perfil de una sesión se midió el
15/12/2026 en local (Chromium móvil 390x800 con los datos de prueba de humo.py, 3 min: mapa, Cerca y una parada):
- al abrir: 52 peticiones en los primeros 10 s (43 ficheros de la app y 9 de la API);
- después: 15/min en el mapa, 26/min en Cerca y 23/min con una parada abierta.
Se suman lo que la medida local no ve: el fondo propio (/fondo/gipuzkoa.pmtiles: HEAD, cabecera, directorios y
teselas; una pantalla de escritorio 1920x1080 son unas 20 teselas de 512 px) y el recorrido de los buses, que en
producción llegó a 59 peticiones en 2 min desde un solo móvil (#303)."""

import unittest

from plataforma.comun.limites import GENERAL_POR_MINUTO, Limites

PERSONAS = 5
ABRIR = 52 + 30                    # app y API medidas + fondo al abrir (cota alta)
ABRIR_S = 10
POR_MINUTO = 26 + 30 + 54          # Cerca + recorrido de #303 + fondo moviendo el mapa 6 veces por minuto (9 teselas)


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def repartir(lim, reloj, clave, peticiones, segundos):
    """``peticiones`` repartidas por igual en ``segundos``; devuelve cuántas se atendieron."""
    inicio, atendidas = reloj.t, 0
    for i in range(peticiones):
        reloj.t = inicio + segundos * i / peticiones
        atendidas += lim.permitir(clave)[0]
    reloj.t = inicio + segundos
    return atendidas


class CincoPersonasTrasLaMismaIP(unittest.TestCase):
    def setUp(self):
        self.reloj = Reloj()
        self.limites = Limites()                       # los valores de producción
        self.limites.general.reloj = self.reloj

    def test_cinco_personas_que_abren_la_app_a_la_vez_no_reciben_429(self):
        atendidas = repartir(self.limites.general, self.reloj, '203.0.113.7', PERSONAS * ABRIR, ABRIR_S)
        self.assertEqual(atendidas, PERSONAS * ABRIR)

    def test_y_siguen_usandola_diez_minutos_sin_429(self):
        total = PERSONAS * ABRIR + PERSONAS * POR_MINUTO * 10
        atendidas = repartir(self.limites.general, self.reloj, '203.0.113.7', PERSONAS * ABRIR, ABRIR_S)
        atendidas += repartir(self.limites.general, self.reloj, '203.0.113.7', PERSONAS * POR_MINUTO * 10, 600)
        self.assertEqual(atendidas, total)


class LaProteccionNoSeAfloja(unittest.TestCase):
    def setUp(self):
        self.reloj = Reloj()
        self.limites = Limites()
        self.limites.general.reloj = self.reloj

    def test_el_ritmo_sostenido_no_sube(self):
        self.assertLessEqual(GENERAL_POR_MINUTO, 600)

    def test_quien_pide_sin_parar_queda_en_el_ritmo_sostenido(self):
        # 50 peticiones por segundo durante 10 min: se atiende la ráfaga una vez y después el ritmo sostenido
        lim = self.limites.general
        atendidas = repartir(lim, self.reloj, '198.51.100.9', 50 * 600, 600)
        self.assertLessEqual(atendidas, lim.rafaga + GENERAL_POR_MINUTO * 10 + 1)
        self.assertLess(atendidas, 50 * 600 * 0.25)


if __name__ == '__main__':
    unittest.main()
