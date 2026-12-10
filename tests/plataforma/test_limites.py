"""Límites de peticiones del mapa público (``plataforma.comun.limites`` y su uso en el servidor del mapa)."""

import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

from plataforma.comun.limites import Limitador, Limites


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class TestLimitador(unittest.TestCase):
    def setUp(self):
        self.reloj = Reloj()
        self.lim = Limitador(por_minuto=60, rafaga=3, reloj=self.reloj)

    def test_rafaga_y_luego_espera(self):
        self.assertEqual([self.lim.permitir('a')[0] for _ in range(4)], [True, True, True, False])
        permitido, espera = self.lim.permitir('a')
        self.assertFalse(permitido)
        self.assertAlmostEqual(espera, 1.0, places=3)          # 60/min: una ficha por segundo

    def test_se_recupera_con_el_tiempo(self):
        for _ in range(3):
            self.lim.permitir('a')
        self.reloj.t += 2
        self.assertEqual([self.lim.permitir('a')[0] for _ in range(3)], [True, True, False])

    def test_cada_cliente_tiene_su_cubo(self):
        for _ in range(3):
            self.lim.permitir('a')
        self.assertTrue(self.lim.permitir('b')[0])

    def test_memoria_acotada(self):
        lim = Limitador(por_minuto=60, rafaga=1, max_clientes=100, reloj=self.reloj)
        for i in range(1000):
            lim.permitir(f'ip{i}')
        self.assertLessEqual(len(lim), 100)


class TestServidorMapa(unittest.TestCase):
    """El servidor del mapa responde 429 al pasarse y 503 si hay demasiadas peticiones a la vez."""

    def arrancar(self, limites):
        from operadores.dbus.backend.mapa.servidor import crear_manejador
        motor = SimpleNamespace(modo='simulacion', ultima_ronda_ok=None, ronda=0)
        servidor = ThreadingHTTPServer(('127.0.0.1', 0), crear_manejador(motor, limites))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        return f'http://127.0.0.1:{servidor.server_address[1]}'

    def pedir(self, url, cabeceras=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cabeceras or {}), timeout=5) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_429_con_reintento_y_por_cliente_de_cloudflare(self):
        base = self.arrancar(Limites(general=Limitador(60, 2), cabecera_ip='CF-Connecting-IP'))
        uno = {'CF-Connecting-IP': '203.0.113.7'}
        self.assertEqual([self.pedir(base + '/salud', uno)[0] for _ in range(2)], [200, 200])
        codigo, cab, cuerpo = self.pedir(base + '/salud', uno)
        self.assertEqual(codigo, 429)
        self.assertGreaterEqual(int(cab['Retry-After']), 1)
        self.assertIn('error', json.loads(cuerpo))
        # Otra persona detrás del mismo túnel no paga por la primera
        self.assertEqual(self.pedir(base + '/salud', {'CF-Connecting-IP': '198.51.100.9'})[0], 200)

    def test_planificar_tiene_limite_propio(self):
        # Planificador en un puerto cerrado: la primera se atiende (503 al instante), la segunda ya no llega
        with patch.dict(os.environ, {'PLANIFICADOR_URL': 'http://127.0.0.1:9'}):
            base = self.arrancar(Limites(general=Limitador(600, 100), caras=Limitador(60, 1)))
            self._planificar_dos_veces(base)

    def _planificar_dos_veces(self, base):
        self.assertNotEqual(self.pedir(base + '/api/plan/planificar?desde=a&hasta=b')[0], 429)
        self.assertEqual(self.pedir(base + '/api/plan/planificar?desde=a&hasta=b')[0], 429)
        self.assertEqual(self.pedir(base + '/salud')[0], 200)               # el resto sigue

    def test_demasiadas_a_la_vez(self):
        limites = Limites(general=Limitador(600, 100), simultaneas=1)
        base = self.arrancar(limites)
        limites.simultaneas.acquire()                                      # una petición en curso
        try:
            self.assertEqual(self.pedir(base + '/salud')[0], 503)
        finally:
            limites.simultaneas.release()
        self.assertEqual(self.pedir(base + '/salud')[0], 200)

    def test_cabecera_ip_ignorada_si_no_se_configura(self):
        base = self.arrancar(Limites(general=Limitador(60, 1)))
        self.assertEqual(self.pedir(base + '/salud', {'CF-Connecting-IP': '203.0.113.1'})[0], 200)
        self.assertEqual(self.pedir(base + '/salud', {'CF-Connecting-IP': '203.0.113.2'})[0], 429)   # misma IP real


if __name__ == '__main__':
    unittest.main()


class TestVersionesDelFrontal(unittest.TestCase):
    """Regresión 7/12/2026: Cloudflare guarda CSS y JS 4 h en el navegador; tras desplegar el logo nuevo se vio con
    el estilo viejo (enorme). La página enlaza cada fichero con la huella de su contenido."""
    arrancar = TestServidorMapa.arrancar
    pedir = TestServidorMapa.pedir

    def test_pagina_enlaza_estilo_y_js_con_su_huella(self):
        import hashlib
        base = self.arrancar(Limites(general=Limitador(60, 100)))
        codigo, cab, cuerpo = self.pedir(base + '/')
        html = cuerpo.decode('utf-8')
        self.assertEqual(codigo, 200)
        self.assertIn('no-cache', cab['Cache-Control'])
        for nombre in ('estilo.css', 'app.js'):
            servido = self.pedir(f'{base}/{nombre}')[2]            # la huella es la del contenido que se sirve
            huella = hashlib.sha256(servido).hexdigest()[:12]
            self.assertIn(f'"{nombre}?v={huella}"', html)
            self.assertNotIn(f'"{nombre}"', html)
        codigo, cab, _ = self.pedir(f'{base}/estilo.css?v=x')
        self.assertEqual((codigo, cab['Cache-Control']), (200, 'public, max-age=31536000, immutable'))
