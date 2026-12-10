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


class TestVersionadoGenerico(unittest.TestCase):
    def _v(self, web, nombre, origen):
        return re.search(rf"'\./{re.escape(nombre)}\?v=([0-9a-f]{{12}})'", modulo_con_versiones(web, origen).decode())

    def test_cadena_de_tres_modulos(self):
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / 'app.js').write_text("import { b } from './b.js';\nexport * from \"./c.js\";\n", encoding='utf-8')
            (web / 'b.js').write_text("import { c } from './c.js';\n", encoding='utf-8')
            (web / 'c.js').write_text('export const c = 1;', encoding='utf-8')
            antes = (self._v(web, 'b.js', 'app.js').group(1), self._v(web, 'c.js', 'b.js').group(1))
            self.assertIn('"./c.js?v=', modulo_con_versiones(web, 'app.js').decode())
            (web / 'c.js').write_text('export const c = 22;', encoding='utf-8')
            despues = (self._v(web, 'b.js', 'app.js').group(1), self._v(web, 'c.js', 'b.js').group(1))
        self.assertNotEqual(antes[0], despues[0], 'cambiar c.js debe cambiar la URL de b.js en app.js')
        self.assertNotEqual(antes[1], despues[1])

    def test_ciclo_termina(self):
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / 'a.js').write_text("import './b.js';", encoding='utf-8')
            (web / 'b.js').write_text("import { a } from './a.js';", encoding='utf-8')
            self.assertIn("./b.js?v=", modulo_con_versiones(web, 'a.js').decode())
            self.assertIn("./a.js", modulo_con_versiones(web, 'b.js').decode())

    def test_nombres_fuera_de_la_lista_blanca_no_se_tocan(self):
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            fuente = "import './no_existe.js';\nimport '../util.js';\nimport './sub/x.js';\nimport 'https://x/y.js';\n"
            (web / 'app.js').write_text(fuente, encoding='utf-8')
            self.assertEqual(modulo_con_versiones(web, 'app.js').decode(), fuente)

    def test_cache_se_invalida_al_cambiar_un_fichero(self):
        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / 'app.js').write_text("import './b.js';", encoding='utf-8')
            (web / 'b.js').write_text('1', encoding='utf-8')
            uno = modulo_con_versiones(web, 'app.js')
            (web / 'b.js').write_text('22', encoding='utf-8')
            self.assertNotEqual(uno, modulo_con_versiones(web, 'app.js'))
