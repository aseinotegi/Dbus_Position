"""Si la ruta directa del almacén de Moveuskadi falla (404 o red), se reintenta una vez por la URL pública (#314).

La ruta directa lleva el identificador interno del almacén S3, que puede cambiar; la pública
(opendata.euskadi.eus/transport/moveuskadi/) redirige a la buena. Sin red: un ``urlopen`` falso."""

import contextlib
import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from operadores.dbus.backend import fuentes
from plataforma.ingesta import catalogo, moveuskadi, recolector

DIRECTA = catalogo.PREFIJO_DIRECTO + 'dbus/gtfsrt_dbus_vehicle_positions.pb'
PUBLICA = 'https://opendata.euskadi.eus/transport/moveuskadi/dbus/gtfsrt_dbus_vehicle_positions.pb'


class _Respuesta:
    status = 200

    def __init__(self, cuerpo, cabeceras=None):
        self.cuerpo = cuerpo
        self.headers = cabeceras or {}

    def read(self, n=-1):
        return self.cuerpo

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Servidor:
    """Contesta según la URL: ``fallos`` da la excepción de cada URL; el resto, ``cuerpo``."""

    def __init__(self, fallos, cuerpo=b'datos', redirige=None):
        self.fallos, self.cuerpo, self.pedidas, self.cabeceras = fallos, cuerpo, [], []
        self.redirige = redirige or {}

    def __call__(self, peticion, timeout=None):
        url = peticion.full_url
        self.pedidas.append(url)
        self.cabeceras.append(dict(peticion.header_items()))
        fallo = self.fallos.get(url)
        if fallo is not None:
            raise fallo(url) if callable(fallo) else fallo
        respuesta = _Respuesta(self.cuerpo, {'ETag': '"e2"'})
        respuesta.url = self.redirige.get(url, url)
        return respuesta


def _http(codigo):
    return lambda url: HTTPError(url, codigo, 'x', {}, io.BytesIO(b''))


class RespaldoPorLaPublica(unittest.TestCase):
    def _sin_fallo(self, funcion, *args, **kw):
        try:
            return funcion(*args, **kw)
        except (OSError, moveuskadi.ErrorFuente) as exc:
            self.fail(f'no cayó a la pública: {type(exc).__name__}: {exc}')

    def test_un_404_de_la_directa_se_reintenta_por_la_publica_y_se_registra(self):
        servidor = _Servidor({DIRECTA: _http(404)})
        salida = io.StringIO()
        with patch.object(recolector, 'urlopen', servidor), contextlib.redirect_stdout(salida):
            http, cuerpo, etag, _ = self._sin_fallo(recolector.descargar_condicional, DIRECTA, etag='"e1"')
        self.assertEqual((http, cuerpo, etag), (200, b'datos', '"e2"'))
        self.assertEqual(servidor.pedidas, [DIRECTA, PUBLICA])
        # la petición condicional y el User-Agent viajan también por la pública
        self.assertEqual(servidor.cabeceras[1], servidor.cabeceras[0])
        self.assertIn('If-none-match', servidor.cabeceras[1])
        self.assertIn('404', salida.getvalue())
        self.assertIn(PUBLICA, salida.getvalue())

    def test_un_403_de_la_directa_tambien_y_se_registra_adonde_redirigio(self):
        # el almacén S3 da 403, no 404, por un fichero que no existe
        nueva = 'https://s3.itbatera.euskadi.eus/03-pro-otro-inet/transport/moveuskadi/dbus/gtfsrt_dbus_vehicle_positions.pb'
        servidor = _Servidor({DIRECTA: _http(403)}, redirige={PUBLICA: nueva})
        salida = io.StringIO()
        with patch.object(moveuskadi, 'urlopen', servidor), contextlib.redirect_stdout(salida):
            info = self._sin_fallo(moveuskadi.descargar, DIRECTA)
        self.assertEqual(info['cuerpo'], b'datos')
        self.assertEqual(servidor.pedidas, [DIRECTA, PUBLICA])
        self.assertIn('403', salida.getvalue())
        self.assertIn(nueva, salida.getvalue())

    def test_un_error_de_red_en_el_indice_se_reintenta_por_la_publica(self):
        servidor = _Servidor({catalogo.URL_INDICE: URLError('Name or service not known')}, b'{"data": {}}')
        with patch.object(catalogo, 'urlopen', servidor), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self._sin_fallo(catalogo.descargar_indice), {'data': {}})
        self.assertEqual(servidor.pedidas,
                         [catalogo.URL_INDICE, 'https://opendata.euskadi.eus/transport/moveuskadi/data-index.json'])

    def test_las_fuentes_de_dbus_tambien_caen_a_la_publica(self):
        url = fuentes.URL_TRIP_UPDATES
        servidor = _Servidor({url: TimeoutError('timed out')})
        with patch.object(moveuskadi, 'urlopen', servidor), contextlib.redirect_stdout(io.StringIO()):
            info = self._sin_fallo(moveuskadi.descargar, url)
        self.assertEqual(info['cuerpo'], b'datos')
        self.assertEqual(servidor.pedidas[1],
                         'https://opendata.euskadi.eus/transport/moveuskadi/dbus/gtfsrt_dbus_trip_updates.pb')

    def test_un_solo_reintento_si_la_publica_tambien_falla(self):
        servidor = _Servidor({DIRECTA: _http(404), PUBLICA: _http(404)})
        with patch.object(moveuskadi, 'urlopen', servidor), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(moveuskadi.ErrorFuente) as error:
                moveuskadi.descargar(DIRECTA)
        self.assertEqual(servidor.pedidas, [DIRECTA, PUBLICA])
        self.assertEqual(error.exception.args[1]['http'], 404)


class SinReintentoInnecesario(unittest.TestCase):
    def test_otros_codigos_no_se_reintentan(self):
        for codigo in (304, 401, 500, 503):
            servidor = _Servidor({DIRECTA: _http(codigo)})
            with patch.object(recolector, 'urlopen', servidor):
                if codigo == 304:
                    self.assertEqual(recolector.descargar_condicional(DIRECTA, etag='"e1"')[0], 304)
                else:
                    with self.assertRaises(HTTPError):
                        recolector.descargar_condicional(DIRECTA)
            self.assertEqual(servidor.pedidas, [DIRECTA], codigo)

    def test_una_url_ajena_a_moveuskadi_no_se_reintenta(self):
        url = 'https://gtfsrt.renfe.com/vehicle_positions.pb'
        servidor = _Servidor({url: URLError('caído')})
        with patch.object(recolector, 'urlopen', servidor):
            with self.assertRaises(URLError):
                recolector.descargar_condicional(url)
        self.assertEqual(servidor.pedidas, [url])

    def test_la_publica_es_la_misma_ruta(self):
        self.assertEqual(catalogo.url_publica(DIRECTA), PUBLICA)
        self.assertIsNone(catalogo.url_publica(PUBLICA))


if __name__ == '__main__':
    unittest.main()
