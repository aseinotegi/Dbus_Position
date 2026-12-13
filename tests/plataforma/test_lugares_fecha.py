"""Un id de ``/api/plan/lugares`` vale para cualquier fecha que admite ``planificar`` (#210), y el mapa reenvía el
``Retry-After`` del planificador.

El buscador da ids de la red de hoy; ``planificar`` los resuelve en la red del día pedido, que puede tener otras
paradas (una estación sin servicio en domingo). Antes el id era el orden del lugar en la red de cada día: otro día
el mismo id era otro sitio o no existía (404 «No encuentro «L1494»»).
"""

import copy
import os
import tempfile
import threading
import unittest
from pathlib import Path
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from plataforma.comun.limites import Limitador, Limites
from plataforma.planificador import api, servicio as servicio_mod
from plataforma.red_multimodal import paradas
from tests.plataforma import test_reloj_fijo as reloj_fijo
from tests.plataforma.test_planificador import red_prueba


def red_del_dia(fecha, quitar=(), anadir=None):
    """Red de prueba de ``fecha``: sin las paradas de ``quitar`` y con ``anadir`` delante (cambia el orden)."""
    red = copy.deepcopy(red_prueba())
    red['fecha'] = fecha
    for pid in quitar:
        red['paradas'].pop(pid)
        for pat in red['patrones']:
            if pid in pat['paradas']:
                i = pat['paradas'].index(pid)
                pat['paradas'].pop(i)
                for v in pat['viajes']:
                    v['llegadas'].pop(i)
                    if v['salidas'] is not v['llegadas']:
                        v['salidas'].pop(i)
    if anadir:
        red['paradas'] = {**anadir, **red['paradas']}
    return paradas.anotar(red)


class Catalogo:
    """Doble del servicio: el buscador usa la red de hoy; un texto cualquiera encuentra una calle."""

    def __init__(self, red_hoy):
        self.red_hoy = red_hoy

    def lugar(self, lid):
        l = self.red_hoy['lugares'].get(lid)
        return dict(l, id=lid) if l else None

    def lugares(self, texto, n=8, red=None):
        return [{'id': None, 'valor': texto, 'nombre': 'Calle Cualquiera', 'municipio': 'Donostia',
                 'lat': 43.0, 'lon': -2.0, 'puntos': 1}]


def resolver_o_error(servicio, red, valor):
    try:
        return api.resolver(servicio, red, valor)
    except HTTPException as e:
        return e.status_code, e.detail


class TestIdEstableEntreDias(unittest.TestCase):
    def setUp(self):
        self.hoy = red_del_dia('2026-12-12')
        # Domingo: una parada nueva al principio (cambia el orden) y la estación D sin servicio
        nueva = {'bus:0': {'nombre': 'Aaa', 'lat': 43.250, 'lon': -1.950, 'operador': 'bus', 'modos': ['bus']}}
        self.domingo = red_del_dia('2026-12-13', quitar=['tren:D'], anadir=nueva)
        self.catalogo = Catalogo(self.hoy)

    def test_mismo_sitio_mismo_id(self):
        for pid in ('bus:A', 'bus:C', 'tren:B2'):
            self.assertEqual(self.hoy['paradas'][pid]['lugar'], self.domingo['paradas'][pid]['lugar'], pid)

    def test_un_id_de_hoy_es_el_mismo_sitio_otro_dia(self):
        for pid in ('bus:C', 'tren:B2'):
            lid = self.hoy['paradas'][pid]['lugar']
            r = resolver_o_error(self.catalogo, self.domingo, lid)
            self.assertEqual(len(r), 4, f'{pid}: {r}')
            self.assertEqual(r[:2], (self.hoy['lugares'][lid]['lat'], self.hoy['lugares'][lid]['lon']), pid)
            self.assertIn(pid, r[3], pid)

    def test_lugar_sin_paradas_ese_dia_va_por_sus_coordenadas(self):
        lid = self.hoy['paradas']['tren:D']['lugar']
        r = resolver_o_error(self.catalogo, self.domingo, lid)
        self.assertEqual(len(r), 4, r)
        self.assertEqual(r[:2], (self.hoy['lugares'][lid]['lat'], self.hoy['lugares'][lid]['lon']))
        self.assertIsNone(r[3])                     # sin paradas ese día: se sale andando desde el punto
        self.assertIn('D', r[2])

    def test_id_desconocido_es_un_404_definido_no_una_busqueda(self):
        r = resolver_o_error(self.catalogo, self.domingo, 'L1494')
        self.assertEqual(r[0], 404, r)
        self.assertIn('Lugar desconocido', r[1])
        r = resolver_o_error(self.catalogo, self.domingo, 'L0123456789')
        self.assertEqual(r[0], 404, r)
        # Un texto que no tiene forma de id se sigue buscando
        self.assertEqual(resolver_o_error(self.catalogo, self.domingo, 'Lasarte')[:2], (43.0, -2.0))


class TestCatalogoDelServicio(unittest.TestCase):
    def setUp(self):
        self.hoy = reloj_fijo.fijar(self, reloj_fijo.UTC_2337, (servicio_mod,))   # reloj fijo con zona (#214)

    def test_el_servicio_encuentra_un_id_del_buscador_aunque_se_pida_otro_dia(self):
        from plataforma.planificador.servicio import Servicio
        with tempfile.TemporaryDirectory() as tmp:
            servicio = Servicio(carpeta_gtfs=tmp, carpeta_red=Path(tmp) / 'red', tiempo_real=False)
            hoy = red_del_dia(self.hoy.isoformat())
            servicio.redes[self.hoy] = hoy
            lid = hoy['paradas']['tren:D']['lugar']
            lugar = getattr(servicio, 'lugar', None)
            self.assertIsNotNone(lugar, 'el servicio debe dar un lugar del buscador por su id')
            self.assertEqual((lugar(lid)['lat'], lugar(lid)['paradas']), (43.4, ['tren:D']))
            self.assertIsNone(lugar('L1494'))
            domingo = red_del_dia('2026-12-13', quitar=['tren:D'])
            r = resolver_o_error(servicio, domingo, lid)
            self.assertEqual(r[:2], (43.4, -1.9))


    def test_tambien_mira_la_red_prevista_de_hoy(self):
        """Tras un GTFS nuevo, ``asegurar_red`` saca hoy de ``redes`` hasta la siguiente carga; queda la prevista."""
        from plataforma.planificador.servicio import Servicio
        with tempfile.TemporaryDirectory() as tmp:
            servicio = Servicio(carpeta_gtfs=tmp, carpeta_red=Path(tmp) / 'red', tiempo_real=False)
            hoy = red_del_dia(self.hoy.isoformat())
            servicio.previsto = (self.hoy, dict(hoy), None, None, {})
            lid = hoy['paradas']['tren:D']['lugar']
            lugar = getattr(servicio, 'lugar', None)
            self.assertIsNotNone(lugar, 'el servicio debe dar un lugar del buscador por su id')
            l = lugar(lid)
            self.assertIsNotNone(l, 'el id del buscador debe encontrarse en la red prevista')
            self.assertEqual(l['paradas'], ['tren:D'])


class TestVariosGruposConElMismoNombre(unittest.TestCase):
    """Tres paradas «Plaza» lejos entre sí son tres lugares: el id lleva la parada de id más bajo de cada grupo."""

    PLAZAS = {f'bus:P{i}': {'nombre': 'Plaza', 'lat': 43.1 + i * 0.05, 'lon': -2.1, 'operador': 'bus', 'modos': ['bus']}
              for i in (1, 2, 3)}

    def lugares(self, *quitar):
        red = red_del_dia('2026-12-12', anadir={k: dict(v) for k, v in self.PLAZAS.items() if k not in quitar})
        return {pid: red['paradas'][pid]['lugar'] for pid in self.PLAZAS if pid not in quitar}

    def test_cada_grupo_su_id_y_estable_si_desaparece_otro(self):
        todos = self.lugares()
        self.assertEqual(len(set(todos.values())), 3)
        sin_p3 = self.lugares('bus:P3')
        self.assertEqual(sin_p3, {k: todos[k] for k in ('bus:P1', 'bus:P2')})

    def test_si_queda_un_solo_grupo_el_id_de_hoy_se_resuelve_por_el_buscador(self):
        hoy = red_del_dia('2026-12-12', anadir={k: dict(v) for k, v in self.PLAZAS.items()})
        otro = red_del_dia('2026-12-13', anadir={'bus:P1': dict(self.PLAZAS['bus:P1'])})
        lid = hoy['paradas']['bus:P1']['lugar']
        self.assertNotIn(lid, otro['lugares'])                     # un solo grupo: id sin ancla
        r = resolver_o_error(Catalogo(hoy), otro, lid)
        self.assertEqual(r[3], ['bus:P1'])


class PlanificadorOcupado(BaseHTTPRequestHandler):
    def do_GET(self):
        cuerpo = b'{"detail": "La red de ese d\\u00eda a\\u00fan se est\\u00e1 preparando"}'
        self.send_response(503)
        self.send_header('Retry-After', '30')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *a):
        pass


class TestProxyReenviaRetryAfter(unittest.TestCase):
    def servir(self, manejador):
        s = ThreadingHTTPServer(('127.0.0.1', 0), manejador)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return f'http://127.0.0.1:{s.server_address[1]}'

    def test_503_del_planificador_llega_con_su_retry_after(self):
        from operadores.dbus.backend.mapa.servidor import crear_manejador
        planificador = self.servir(PlanificadorOcupado)
        motor = SimpleNamespace(modo='simulacion', ultima_ronda_ok=None, ronda=0)
        with patch.dict(os.environ, {'PLANIFICADOR_URL': planificador}):
            mapa = self.servir(crear_manejador(motor, Limites(general=Limitador(600, 100))))
            try:
                urllib.request.urlopen(f'{mapa}/api/plan/planificar?desde=L1&hasta=L2&fecha=2026-12-13', timeout=5)
                self.fail('debía responder 503')
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 503)
                self.assertEqual(e.headers.get('Retry-After'), '30')
                self.assertIn('preparando', e.read().decode('utf-8'))


if __name__ == '__main__':
    unittest.main()
