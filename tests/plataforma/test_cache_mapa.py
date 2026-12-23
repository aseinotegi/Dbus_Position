"""Caché, gzip y tope de búsquedas del servidor del mapa (#529, prueba de carga #519).

Con 190 personas el directo y las capas del arranque salían sin comprimir y con ``no-store`` (unos 40 Mbit/s de
subida y 4,2 MB por apertura), y con ~100 personas en «Ir» el directo daba 503 porque cada búsqueda esperando al
planificador ocupaba uno de los 48 huecos del mapa.
"""

import gzip
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from plataforma.comun.limites import Limitador, Limites


class Planificador:
    """Planificador falso: cuenta lo que le piden, comprime si se lo piden y puede dejar colgadas las búsquedas."""

    def __init__(self):
        self.pedidas = []
        self.soltar = threading.Event()
        self.colgar = False
        self.fallar = set()
        dueno = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                ruta = self.path.split('?')[0].rsplit('/', 1)[1]
                dueno.pedidas.append((self.path, self.headers.get('Accept-Encoding')))
                if ruta in dueno.fallar:
                    cuerpo = b'{"detail": "preparando"}'
                    self.send_response(503)
                    self.send_header('Retry-After', '30')
                    self.send_header('Content-Length', str(len(cuerpo)))
                    self.end_headers()
                    self.wfile.write(cuerpo)
                    return
                if ruta == 'planificar' and dueno.colgar:
                    dueno.soltar.wait(10)
                cuerpo = json.dumps({'ruta': ruta, 'relleno': ['x' * 50] * 200}).encode()
                self.send_response(200)
                if 'gzip' in (self.headers.get('Accept-Encoding') or ''):
                    cuerpo = gzip.compress(cuerpo)
                    self.send_header('Content-Encoding', 'gzip')
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

        self.servidor = ThreadingHTTPServer(('127.0.0.1', 0), Manejador)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.servidor.server_address[1]}'

    def veces(self, ruta):
        return sum(1 for p, _ in self.pedidas if p.split('?')[0].endswith('/' + ruta))

    def cerrar(self):
        self.soltar.set()
        self.servidor.shutdown()
        self.servidor.server_close()


def motor_falso():
    vehiculos = [{'id': f'b{i}', 'linea': '5', 'lat': 43.3, 'lon': -1.98, 'via': {'plan': list(range(31))}}
                 for i in range(60)]
    respuesta = {'reloj_utc': '2026-12-22T10:00:00+00:00', 'ronda': 7, 'modo': 'vivo', 'vehiculos': vehiculos,
                 'plan': {'version': 1, 'paso_s': 1, 'horizonte_s': 30, 'edad_s': 0.0}}
    geojson = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'linea': '5'},
                                                          'geometry': {'type': 'LineString',
                                                                       'coordinates': [[-1.98, 43.3]] * 300}}]}
    return SimpleNamespace(
        modo='vivo', ultima_ronda_ok=None, ronda=7, lineas=('5',), geojson=geojson, gtfs=object(),
        catalogo=[{'linea': str(i), 'nombre': f'Línea {i}', 'gps': True} for i in range(80)],
        datos=lambda linea=None: dict(respuesta, plan=dict(respuesta['plan'])),
        recorrido=lambda s: {'shape': s, 'puntos': [[43.3, -1.98]] * 200, 'acum': list(range(200))} if s == 's1' else None,
        cercanas=lambda lat, lon, lineas: {'lat': lat, 'lon': lon, 'paradas': []},
        parada=lambda i, lineas: {'id': i, 'lineas': []})


class Base(unittest.TestCase):
    def setUp(self):
        self.plan = Planificador()
        self.addCleanup(self.plan.cerrar)
        entorno = patch.dict(os.environ, {'PLANIFICADOR_URL': self.plan.url})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.limites = Limites(general=Limitador(6000, 1000), caras=Limitador(6000, 1000))
        from operadores.dbus.backend.mapa.servidor import crear_manejador
        servidor = ThreadingHTTPServer(('127.0.0.1', 0), crear_manejador(motor_falso(), self.limites))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        self.base = f'http://127.0.0.1:{servidor.server_address[1]}'

    def pedir(self, ruta, cabeceras=None):
        """(código, cabeceras, cuerpo tal cual llega). urllib no descomprime: se ve lo que viaja."""
        try:
            with urllib.request.urlopen(urllib.request.Request(self.base + ruta, headers=cabeceras or {}),
                                        timeout=15) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()


class TestCacheControl(Base):
    def test_capas_fijas_del_mapa_publicas_con_huella_y_304(self):
        for ruta in ('/api/lineas', '/api/rutas', '/api/recorrido?shape=s1'):
            codigo, cab, _ = self.pedir(ruta)
            self.assertEqual(codigo, 200, ruta)
            self.assertEqual(cab['Cache-Control'], 'public, max-age=60, s-maxage=3600', ruta)
            self.assertTrue(cab['ETag'], ruta)
            codigo, cab2, cuerpo = self.pedir(ruta, {'If-None-Match': cab['ETag']})
            self.assertEqual((codigo, cuerpo), (304, b''), f'{ruta}: el cliente ya lo tiene')
            self.assertEqual(cab2['ETag'], cab['ETag'])

    def test_recorrido_desconocido_no_es_publico(self):
        codigo, cab, _ = self.pedir('/api/recorrido?shape=inventado')
        self.assertEqual((codigo, cab['Cache-Control']), (404, 'no-store'))

    def test_directo_publico_y_corto_para_cloudflare(self):
        codigo, cab, _ = self.pedir('/api/datos')
        self.assertEqual(codigo, 200)
        self.assertIn('public', cab['Cache-Control'])
        self.assertIn('s-maxage=5', cab['Cache-Control'])
        self.assertIn('max-age=0', cab['Cache-Control'], 'el navegador no reutiliza un directo viejo')

    def test_nada_con_ubicacion_ni_consulta_personal_es_publico(self):
        for ruta in ('/api/cercanas?lat=43.3&lon=-1.98', '/api/parada?id=123',
                     '/api/plan/planificar?desde=43.3,-1.98&hasta=a', '/api/plan/lugares?q=ama&cerca=43.3,-1.98',
                     '/api/plan/directos?grupo=renfe&desde=a&hasta=b&lat=43.3&lon=-1.98', '/api/plan/parada?id=a:b',
                     '/api/plan/avisos', '/api/plan/linea?operador=a&linea=1'):
            codigo, cab, _ = self.pedir(ruta)
            self.assertEqual(codigo, 200, ruta)
            self.assertEqual(cab['Cache-Control'], 'no-store', ruta)

    def test_capas_del_planificador_publicas_y_pedidas_una_vez(self):
        from operadores.dbus.backend.mapa import respuestas as rs
        mediodia = Reloj(datetime(2026, 12, 22, 12, 0, tzinfo=ZoneInfo('Europe/Madrid')))
        parche = patch.object(rs, 'datetime', mediodia.fecha)     # lejos de medianoche: sin depender de la hora
        parche.start()
        self.addCleanup(parche.stop)
        for ruta in ('/api/plan/vias', '/api/plan/bidegorris', '/api/plan/paradas', '/api/plan/lineas?grupo=dbus&dias=7',
                     '/api/plan/estaciones?grupo=renfe'):
            for _ in range(3):
                codigo, cab, _ = self.pedir(ruta)
                self.assertEqual(codigo, 200, ruta)
                self.assertRegex(cab['Cache-Control'], r'^public, max-age=\d+, s-maxage=\d+$', ruta)
                self.assertTrue(cab['ETag'], ruta)
                navegador, cdn = (int(x.split('=')[1]) for x in cab['Cache-Control'].split(', ')[1:])
                self.assertLessEqual((navegador, cdn), (60, 3600), ruta)
        for ruta in ('vias', 'bidegorris', 'paradas', 'lineas', 'estaciones'):
            self.assertEqual(self.plan.veces(ruta), 1, f'{ruta}: el mapa la guarda y no la vuelve a pedir')

    def test_variantes_inventadas_no_se_guardan(self):
        for _ in range(2):
            _, cab, _ = self.pedir('/api/plan/lineas?grupo=dbus&otro=1')
            self.assertEqual(cab['Cache-Control'], 'no-store')
        self.assertEqual(self.plan.veces('lineas'), 2)

    def test_error_del_planificador_no_se_guarda(self):
        self.plan.fallar.add('bidegorris')
        codigo, cab, _ = self.pedir('/api/plan/bidegorris')
        self.assertEqual((codigo, cab['Cache-Control'], cab['Retry-After']), (503, 'no-store', '30'))
        self.plan.fallar.clear()
        codigo, cab, _ = self.pedir('/api/plan/bidegorris')
        self.assertEqual(codigo, 200)
        self.assertTrue(cab['Cache-Control'].startswith('public'))

    def test_dia_hasta_medianoche(self):
        from operadores.dbus.backend.mapa import respuestas as rs
        tarde = datetime(2026, 12, 22, 23, 50, tzinfo=ZoneInfo('Europe/Madrid'))
        self.assertEqual(rs.max_age_fijo(True, tarde), 600, 'lo del día caduca a medianoche')
        self.assertEqual(rs.max_age_fijo(False, tarde), 3600)
        casi = datetime(2026, 12, 22, 23, 59, 50, tzinfo=ZoneInfo('Europe/Madrid'))
        self.assertEqual(rs.max_age_fijo(True, casi), 10, 'nunca más allá de medianoche (#548)')


class Reloj:
    """Reloj simulado: el monótono de la caché y la hora de Madrid avanzan juntos (``fecha`` sustituye a
    ``datetime`` en ``respuestas``, que es de donde sale la medianoche)."""

    def __init__(self, inicio):
        self.t = inicio
        reloj = self

        class Fecha(datetime):
            @classmethod
            def now(cls, tz=None):
                return reloj.t.astimezone(tz) if tz else reloj.t
        self.fecha = Fecha

    def monotono(self):
        return self.t.timestamp()

    def avanzar(self, **kw):
        from datetime import timedelta
        self.t += timedelta(**kw)


class _ConReloj:
    def setUp(self):
        from operadores.dbus.backend.mapa import respuestas as rs
        self.reloj = Reloj(datetime(2026, 12, 22, 23, 0, tzinfo=ZoneInfo('Europe/Madrid')))
        parche = patch.object(rs, 'datetime', self.reloj.fecha)
        parche.start()
        self.addCleanup(parche.stop)
        self.cache = rs.CacheFijas(reloj=self.reloj.monotono)
        self.pedidas = 0

    def pedir(self):
        self.pedidas += 1
        return 200, b'{"lineas": []}', {}

    def cache_control(self, del_dia):
        codigo, _, cache, _ = self.cache.obtener(('lineas', ()), self.pedir, del_dia=del_dia)
        self.assertEqual(codigo, 200)
        return dict(x.split('=') for x in cache.split(', ')[1:])


class TestCacheFijasConElTiempoQueQueda(_ConReloj, unittest.TestCase):
    """#548: la copia guardada sale con lo que le queda, no con lo que tenía al pedirla al planificador."""

    def test_lo_del_dia_guardado_a_las_23_sale_a_las_23_59_con_un_minuto(self):
        self.assertEqual(self.cache_control(True), {'max-age': '60', 's-maxage': '3600'})
        self.reloj.avanzar(minutes=59)
        cc = self.cache_control(True)
        self.assertEqual(self.pedidas, 1)                              # la misma copia, del mapa
        self.assertLessEqual(int(cc['s-maxage']), 60)
        self.assertLessEqual(int(cc['max-age']), int(cc['s-maxage']))
        self.reloj.avanzar(minutes=1, seconds=5)                       # 00:00:05: ya es otro día
        self.assertEqual(self.cache_control(True).get('s-maxage'), '3600')
        self.assertEqual(self.pedidas, 2)

    def test_mapa_mas_cloudflare_no_pasa_de_una_hora(self):
        self.reloj.t = self.reloj.t.replace(hour=10)
        self.cache_control(False)
        self.reloj.avanzar(minutes=50)
        cc = self.cache_control(False)
        self.assertEqual((cc.get('s-maxage'), cc.get('max-age')), ('600', '60'))   # 50 min en el mapa + 10 en Cloudflare
        self.reloj.avanzar(minutes=10)
        self.assertEqual(self.cache_control(False).get('s-maxage'), '3600')    # caducó: se pide otra vez
        self.assertEqual(self.pedidas, 2)


class TestCacheFijasGuardas(_ConReloj, unittest.TestCase):
    """Lo que no cambia con #548, y el último segundo del día."""

    def test_un_error_no_se_guarda(self):
        def falla():
            self.pedidas += 1
            return 503, b'{}', {'Retry-After': '30'}
        for _ in range(2):
            codigo, _, cache, extra = self.cache.obtener(('vias', ()), falla, del_dia=False)
            self.assertEqual((codigo, cache, extra), (503, 'no-store', {'Retry-After': '30'}))
        self.assertEqual(self.pedidas, 2)

    def test_en_el_ultimo_segundo_del_dia_no_se_guarda(self):
        self.reloj.t = self.reloj.t.replace(minute=59, second=59, microsecond=500000)
        self.assertEqual(self.cache_control(True), {'max-age': '0', 's-maxage': '0'})
        self.cache_control(True)
        self.assertEqual(self.pedidas, 2)


class TestErroresNuncaPublicos(Base):
    """Un error guardado en Cloudflare lo verían 5 s todos los del mismo centro de datos: solo los 200 son públicos."""

    def test_429_y_503_del_mapa_no_se_guardan(self):
        self.limites.general = Limitador(60, 1)
        self.pedir('/api/datos')
        for ruta in ('/api/datos', '/api/lineas', '/api/plan/vias'):
            codigo, cab, _ = self.pedir(ruta)
            self.assertEqual((codigo, cab.get_all('Cache-Control')), (429, ['no-store']), ruta)
        self.limites.general = Limitador(6000, 1000)
        # Se ocupan todos los huecos del mismo semáforo (cambiarlo por otro chocaría con el hilo de la petición
        # anterior, que suelta el suyo después de responder)
        ocupados = 0
        while self.limites.simultaneas.acquire(timeout=1):
            ocupados += 1
        try:
            codigo, cab, _ = self.pedir('/api/datos')
            self.assertEqual((codigo, cab.get_all('Cache-Control')), (503, ['no-store']))
        finally:
            for _ in range(ocupados):
                self.limites.simultaneas.release()

    def test_404_de_un_fichero_versionado_no_es_inmutable(self):
        codigo, cab, _ = self.pedir('/no-existe.js?v=abc')
        self.assertEqual((codigo, cab.get_all('Cache-Control')), (404, ['no-store']))


class TestFondo(Base):
    def setUp(self):
        super().setUp()
        import tempfile
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.datos = bytes(range(256)) * 40                          # 10.240 bytes
        ruta = os.path.join(carpeta.name, 'gipuzkoa.pmtiles')
        with open(ruta, 'wb') as f:
            f.write(self.datos)
        entorno = patch.dict(os.environ, {'FONDO_PMTILES': ruta})
        entorno.start()
        self.addCleanup(entorno.stop)

    def test_sin_range_se_sirve_entero_a_trozos(self):
        from plataforma.comun import rangos
        from operadores.dbus.backend.mapa import servidor
        with patch.object(rangos, 'MAX_TROZO', 1000):
            codigo, cab, cuerpo = self.pedir('/fondo/gipuzkoa.pmtiles')
            self.assertEqual(codigo, 200, 'Cloudflare lo pide entero para guardarlo')
            with patch.object(servidor, 'TROZO_ENVIO', 999):
                codigo, cab, cuerpo = self.pedir('/fondo/gipuzkoa.pmtiles')
        self.assertEqual((codigo, cuerpo), (200, self.datos))
        self.assertEqual(cab.get_all('Cache-Control'), ['public, max-age=86400'])

    def test_range_invalido_con_una_sola_cache_privada(self):
        codigo, cab, _ = self.pedir('/fondo/gipuzkoa.pmtiles', {'Range': 'bytes=99999-'})
        self.assertEqual((codigo, cab.get_all('Cache-Control')), (416, ['no-store']))

    def test_trozo_sigue_igual(self):
        codigo, cab, cuerpo = self.pedir('/fondo/gipuzkoa.pmtiles', {'Range': 'bytes=10-19'})
        self.assertEqual((codigo, cuerpo), (206, self.datos[10:20]))
        self.assertEqual(cab.get_all('Cache-Control'), ['public, max-age=86400'])


class TestGzip(Base):
    def test_directo_comprimido_solo_si_se_acepta(self):
        codigo, cab, cuerpo = self.pedir('/api/datos', {'Accept-Encoding': 'gzip, br'})
        self.assertEqual((codigo, cab['Content-Encoding']), (200, 'gzip'))
        self.assertIn('Accept-Encoding', cab['Vary'])
        datos = json.loads(gzip.decompress(cuerpo))
        self.assertEqual(len(datos['vehiculos']), 60)
        _, cab, cuerpo = self.pedir('/api/datos')
        self.assertIsNone(cab['Content-Encoding'])
        self.assertEqual(json.loads(cuerpo), datos)
        _, cab, _ = self.pedir('/api/datos', {'Accept-Encoding': 'gzip;q=0'})
        self.assertIsNone(cab['Content-Encoding'])

    def test_directo_y_capas_se_comprimen_una_vez(self):
        from operadores.dbus.backend.mapa import respuestas as rs
        real = gzip.compress
        with patch.object(rs.gzip, 'compress', side_effect=real) as comprimir:
            for _ in range(5):
                self.assertEqual(self.pedir('/api/datos', {'Accept-Encoding': 'gzip'})[1]['Content-Encoding'], 'gzip')
            self.assertEqual(comprimir.call_count, 1, 'la misma respuesta guardada: un gzip, no uno por petición')
            for _ in range(4):
                self.pedir('/api/plan/vias', {'Accept-Encoding': 'gzip'})
                self.pedir('/api/lineas', {'Accept-Encoding': 'gzip'})
            self.assertEqual(comprimir.call_count, 3)

    def test_respuesta_del_planificador_comprimida_se_pasa_tal_cual(self):
        codigo, cab, cuerpo = self.pedir('/api/plan/planificar?desde=a&hasta=b', {'Accept-Encoding': 'gzip'})
        self.assertEqual((codigo, cab['Content-Encoding']), (200, 'gzip'))
        self.assertEqual(json.loads(gzip.decompress(cuerpo))['ruta'], 'planificar')
        codigo, cab, cuerpo = self.pedir('/api/plan/planificar?desde=a&hasta=b')
        self.assertIsNone(cab['Content-Encoding'])
        self.assertEqual(json.loads(cuerpo)['ruta'], 'planificar')
        self.assertEqual([c for _, c in self.plan.pedidas], ['gzip', 'identity'])


class TestTopeBusquedas(Base):
    def _colgar_una(self):
        self.plan.colgar = True
        hilo = threading.Thread(target=self.pedir, args=('/api/plan/planificar?desde=a&hasta=b',), daemon=True)
        hilo.start()
        for _ in range(200):
            if self.plan.veces('planificar'):
                break
            time.sleep(0.02)
        self.addCleanup(hilo.join, 10)
        self.addCleanup(self.plan.soltar.set)

    def test_busquedas_por_encima_del_tope_ocupado_y_el_directo_sigue(self):
        self.limites.busquedas = threading.BoundedSemaphore(1)
        self._colgar_una()
        inicio = time.monotonic()
        codigo, cab, cuerpo = self.pedir('/api/plan/planificar?desde=c&hasta=d')
        self.assertEqual(codigo, 503, 'por encima del tope, «ocupado» al momento')
        self.assertLess(time.monotonic() - inicio, 2)
        self.assertEqual(cab['Retry-After'], '5')
        self.assertTrue(json.loads(cuerpo)['ocupado'])
        self.assertEqual(self.plan.veces('planificar'), 1, 'la segunda no llega al planificador')
        self.assertEqual(self.pedir('/api/datos')[0], 200, 'el directo sigue')
        self.assertEqual(self.pedir('/api/plan/lugares?q=ama')[0], 200, 'buscar un sitio no es buscar un viaje')

    def test_tope_de_todo_lo_que_espera_al_planificador(self):
        self.limites.planificador = threading.BoundedSemaphore(1)
        self._colgar_una()
        inicio = time.monotonic()
        codigo, _, cuerpo = self.pedir('/api/plan/avisos')
        self.assertEqual(codigo, 503)
        self.assertLess(time.monotonic() - inicio, 2)
        self.assertTrue(json.loads(cuerpo)['ocupado'])
        self.assertEqual(self.pedir('/api/datos')[0], 200, 'el directo sigue')


class TestEdadDelPlan(unittest.TestCase):
    """La respuesta guardada del directo cambia solo ``plan.edad_s``: en pasos de 0,2 s, para que haya como mucho
    cinco cuerpos por segundo que serializar y comprimir, haya las personas que haya."""

    def test_edad_en_pasos(self):
        from datetime import timedelta
        from operadores.dbus.backend.mapa.servidor import Motor
        m = object.__new__(Motor)
        m.ronda = 3
        reloj = datetime(2026, 12, 22, 10, 0, tzinfo=ZoneInfo('UTC'))
        m.respuestas = {None: (time.monotonic(), reloj, 3, {'plan': {'edad_s': 0.0}})}
        self.assertEqual(m._respuesta_guardada(None, reloj + timedelta(seconds=0.53))['plan']['edad_s'], 0.6)
        self.assertEqual(m._respuesta_guardada(None, reloj + timedelta(seconds=0.47))['plan']['edad_s'], 0.4)


if __name__ == '__main__':
    unittest.main()
