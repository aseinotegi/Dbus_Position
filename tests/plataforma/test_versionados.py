"""Versionado de los ficheros del frontend (R1, #117): la caché de Cloudflare no debe mezclar versiones."""
import http.client
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from operadores.dbus.backend.mapa import servidor
from operadores.dbus.backend.mapa.servidor import modulo_con_versiones, pagina_con_versiones

IMPORT = "import { a } from './util.js';\n"


def _web(d, util='contenido util'):
    web = Path(d)
    for n in ('estilo.css', 'i18n.js', 'manifest.webmanifest'):
        (web / n).write_text(f'contenido {n}', encoding='utf-8')
    (web / 'util.js').write_text(util, encoding='utf-8')
    for n in ('app.js', 'planifica.js'):
        (web / n).write_text(IMPORT, encoding='utf-8')
    (web / 'index.html').write_text(
        '<script type="module" src="app.js"></script><script type="module" src="planifica.js"></script>',
        encoding='utf-8')
    return web


def _url(html, nombre):
    return re.search(rf'src="({re.escape(nombre)}\?v=[0-9a-f]{{12}})"', html).group(1)


class TestVersionados(unittest.TestCase):
    def test_modulos_e_imports_llevan_huella(self):
        with tempfile.TemporaryDirectory() as d:
            web = _web(d)
            html = pagina_con_versiones(web, version='x').decode('utf-8')
            url_app = _url(html, 'app.js')
            _url(html, 'planifica.js')
            for n in ('app.js', 'planifica.js'):
                self.assertRegex(modulo_con_versiones(web, n).decode(), r"from '\./util\.js\?v=[0-9a-f]{12}'")
            (web / 'util.js').write_text('otro util', encoding='utf-8')
            url_nueva = _url(pagina_con_versiones(web, version='x').decode('utf-8'), 'app.js')
        self.assertNotEqual(url_app, url_nueva, 'cambiar solo util.js debe cambiar la dirección de app.js')

    def test_servidor_sirve_el_modulo_reescrito_tambien_en_head(self):
        with tempfile.TemporaryDirectory() as d:
            web = _web(d)
            esperado = modulo_con_versiones(web, 'app.js')
            self.assertNotEqual(esperado, (web / 'app.js').read_bytes())
            with mock.patch.object(servidor, 'FRONTEND', web):
                http_ = ThreadingHTTPServer(('127.0.0.1', 0), servidor.crear_manejador(None))
            hilo = threading.Thread(target=http_.serve_forever, daemon=True)
            hilo.start()
            try:
                for metodo in ('GET', 'HEAD'):
                    con = http.client.HTTPConnection('127.0.0.1', http_.server_address[1], timeout=5)
                    con.request(metodo, '/app.js')
                    r = con.getresponse()
                    cuerpo = r.read()
                    self.assertEqual(r.status, 200)
                    self.assertEqual(int(r.getheader('Content-Length')), len(esperado), metodo)
                    self.assertEqual(cuerpo, esperado if metodo == 'GET' else b'')
                    con.close()
            finally:
                http_.shutdown()
                http_.server_close()
