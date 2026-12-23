import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

from plataforma.vigilancia import estado
from plataforma.vigilancia.avisos import Ntfy
from plataforma.vigilancia.vigilante import Vigilante

AHORA = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)


def flujo(ultimas_24h=100, reciente=True, esperado=True, ultima=AHORA - timedelta(minutes=2)):
    return {'ultima_utc': ultima, 'ultima_hora': 10, 'ultimas_24h': ultimas_24h, 'serie_48h': [1] * 48,
            'reciente': reciente, 'esperado_ahora': esperado, 'dias_referencia': 4, 'dias_con_datos': 4}


def servicio(s='dbus', ok=True, posiciones=None, previsiones=None):
    return {'servicio': s, 'nombre': s.capitalize(), 'salud': {'ok': ok, 'motivos': [] if ok else ['latido caducado']},
            'flujos': {'posiciones': posiciones or flujo(), 'previsiones': previsiones or flujo()},
            'alertas_vigentes': 0, 'consultas_24h': {'total': 10, 'errores': 0}, 'bytes': 1}


def revision(servicios, copias=None, disco=None):
    r = {'generado_utc': AHORA, 'servicios': servicios, 'base_de_datos_bytes': 1 << 20,
         'copias': copias or {'disponible': False}, 'disco': disco}
    r['alertas'] = estado.alertas(r)
    return r


class TestAlertas(unittest.TestCase):
    def test_copia_externa_no_configurada_y_caducada(self):
        self.assertIn('Copia externa: sin configurar', estado.resumen(revision([])))
        for externa in ({'configurada': True, 'ok': False},
                        {'configurada': True, 'ok': True, 'fin_utc': '2026-11-28T00:00:00Z'}):
            r = revision([], {'externa': externa})
            self.assertEqual(r['alertas'][0]['clave'], 'copia:externa')

    def test_todo_bien(self):
        self.assertEqual(estado.alertas(revision([servicio()])), [])

    def test_recolector_caido(self):
        a = estado.alertas(revision([servicio(ok=False)]))
        self.assertEqual([x['clave'] for x in a], ['salud:dbus'])

    def test_sin_datos_solo_si_otros_dias_llegaban(self):
        callado = flujo(reciente=False, esperado=True, ultima=AHORA - timedelta(hours=1))
        a = estado.alertas(revision([servicio(posiciones=callado)]))
        self.assertEqual([x['clave'] for x in a], ['sin-datos:dbus:posiciones'])
        # De noche (otros días tampoco había datos a esta hora): sin alerta
        noche = flujo(reciente=False, esperado=False)
        self.assertEqual(estado.alertas(revision([servicio(posiciones=noche)])), [])

    def test_avisa_si_el_gps_llega_mucho_mas_tarde_de_lo_normal(self):
        # Usuario (9/12/2026): saber si Dbus empieza a publicar el GPS más tarde (lo normal, ~1:45)
        def con_retraso(actual, n=90):
            s = servicio()
            s['retraso_gps'] = {'posiciones': n, 'actual_s': actual, 'normal_s': 105, 'posiciones_normal': 40000}
            return s
        a = estado.alertas(revision([con_retraso(170)]))
        self.assertEqual([x['clave'] for x in a], ['retraso-gps:dbus'])
        self.assertIn('el GPS llega con 2:50 de retraso', a[0]['texto'])
        self.assertIn('1:45', a[0]['texto'])
        self.assertEqual(estado.alertas(revision([con_retraso(124)])), [], 'el episodio del 9/12 a las 8 h no avisa')
        self.assertEqual(estado.alertas(revision([con_retraso(300, n=5)])), [], 'pocas posiciones: sin aviso')
        self.assertIn('Dbus: 100 posiciones · 100 previsiones (24 h), GPS publicado con 1:45 de retraso',
                      estado.resumen(revision([con_retraso(110)])))

    def test_copias_y_disco(self):
        base = {'disponible': True, 'ficheros': []}
        self.assertEqual(estado.alertas(revision([], dict(base, ultima=None)))[0]['clave'], 'copia:ninguna')
        vieja = {'ok': True, 'fin_utc': '2026-11-29T05:00:00Z', 'bytes': 1, 'total': 5}
        self.assertEqual(estado.alertas(revision([], dict(base, ultima=vieja)))[0]['clave'], 'copia:antigua')
        fallida = {'ok': False, 'fin_utc': '2026-11-30T03:30:00Z', 'error': 'pg_dump falló'}
        self.assertEqual(estado.alertas(revision([], dict(base, ultima=fallida)))[0]['clave'], 'copia:fallida')
        reciente = dict(vieja, fin_utc='2026-11-30T03:30:00Z')
        self.assertEqual(estado.alertas(revision([], dict(base, ultima=reciente))), [])
        lleno = {'fraccion': 0.9, 'total': 10, 'usado': 9, 'libre': 1}
        self.assertEqual(estado.alertas(revision([], disco=lleno))[0]['clave'], 'disco')

    def test_resumen(self):
        texto = estado.resumen(revision([servicio(), servicio('hernani', posiciones=flujo(0), previsiones=flujo(0))]))
        self.assertIn('Todo en orden.', texto)
        self.assertIn('Dbus: 100 posiciones · 100 previsiones (24 h)', texto)
        self.assertIn('Sin datos publicados (feeds vacíos): 1 operadores', texto)

    def test_leer_copias(self):
        with tempfile.TemporaryDirectory() as d:
            carpeta = Path(d)
            (carpeta / 'transporte-20261130-0330.dump').write_bytes(b'x' * 10)
            (carpeta / 'ultima.json').write_text(json.dumps({'ok': True, 'fin_utc': '2026-11-30T03:31:00Z'}))
            copias = estado.leer_copias(carpeta)
            self.assertTrue(copias['ultima']['ok'])
            self.assertEqual(copias['ficheros'], [{'fichero': 'transporte-20261130-0330.dump', 'bytes': 10}])
            self.assertGreater(estado.leer_disco(carpeta)['total'], 0)
        self.assertEqual(estado.leer_copias(Path(d) / 'no-existe'), {'disponible': False})


class TestAnalisisDiario(unittest.TestCase):
    """#106: el análisis diario murió dos noches por memoria y nadie se enteró; el vigilante debe avisar."""

    def alertas(self, contenido=None, carpeta_como_fichero=False):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'metricas_diarias.jsonl'
            if carpeta_como_fichero:
                ruta.mkdir()
            elif contenido is not None:
                ruta.write_text(contenido, encoding='utf-8')
            analisis = estado.leer_analisis(f'dbus={ruta}')
        r = revision([])
        r['analisis'] = analisis
        return [a for a in estado.alertas(r) if a['clave'] == 'analisis:dbus']

    @staticmethod
    def fila(horas):
        return json.dumps({'dia': '2026-11-29', 'generado_utc': (AHORA - timedelta(hours=horas)).isoformat()}) + '\n'

    def test_fila_reciente_no_avisa_aunque_haya_lineas_rotas(self):
        # Una línea cortada por un apagón (incluso la última) no tapa la fila buena anterior
        self.assertEqual(self.alertas(self.fila(50) + '{"generado_utc": "roto\n' + self.fila(5) + '{"dia": "2026-11-'), [])
        self.assertEqual(self.alertas(self.fila(5) + '[1, 2]\n{"generado_utc": null}\n\n'), [])

    def test_sin_fila_en_26_horas_avisa(self):
        alerta, = self.alertas(self.fila(80) + self.fila(27))
        self.assertEqual(alerta['nivel'], 'critico')
        self.assertIn('desde hace 27 h', alerta['texto'])
        self.assertEqual(self.alertas(self.fila(25)), [])

    def test_fichero_ausente_ilegible_o_sin_filas_validas_avisa(self):
        self.assertIn('no existe', self.alertas()[0]['texto'])
        self.assertIn('no se puede leer', self.alertas(carpeta_como_fichero=True)[0]['texto'])
        self.assertIn('sin ninguna fila válida', self.alertas('{"roto\n[]\n')[0]['texto'])

    def test_sin_configurar_no_vigila(self):
        self.assertEqual(estado.leer_analisis(''), [])


class TestVigilante(unittest.TestCase):
    def setUp(self):
        self.enviados = []
        self.v = Vigilante(lambda *a: self.enviados.append(a) or True, hora_resumen='09:00')

    def test_avisa_tras_dos_rondas_recuerda_y_resuelve(self):
        alerta = [{'clave': 'salud:dbus', 'nivel': 'critico', 'texto': 'Dbus: latido caducado'}]
        self.assertEqual(self.v.procesar(alerta, AHORA), [])  # un fallo puntual no avisa
        self.assertEqual(self.v.procesar(alerta, AHORA + timedelta(minutes=5)), [('alerta', 'salud:dbus')])
        self.assertEqual(self.v.procesar(alerta, AHORA + timedelta(minutes=10)), [])
        self.assertEqual(self.v.procesar(alerta, AHORA + timedelta(hours=6, minutes=6)),
                         [('recordatorio', 'salud:dbus')])
        self.assertEqual(self.v.procesar([], AHORA + timedelta(hours=7)), [('resuelto', 'salud:dbus')])
        self.assertEqual(len(self.enviados), 3)

    def test_fallo_puntual_no_avisa_ni_resuelve(self):
        alerta = [{'clave': 'x', 'nivel': 'critico', 'texto': 'x'}]
        self.v.procesar(alerta, AHORA)
        self.assertEqual(self.v.procesar([], AHORA + timedelta(minutes=5)), [])
        self.assertEqual(self.enviados, [])

    def test_reintenta_si_el_envio_falla(self):
        v = Vigilante(lambda *a: False)
        alerta = [{'clave': 'x', 'nivel': 'critico', 'texto': 'x'}]
        v.procesar(alerta, AHORA)
        self.assertEqual(v.procesar(alerta, AHORA + timedelta(minutes=5)), [])
        self.assertFalse(v.activas['x']['avisada'])

    def test_resumen_una_vez_al_dia(self):
        local = estado.LOCAL
        dia = datetime(2026, 12, 1, 9, 2, tzinfo=local).astimezone(timezone.utc)
        self.assertFalse(self.v.toca_resumen(dia - timedelta(minutes=10)))
        self.assertTrue(self.v.toca_resumen(dia))
        self.assertFalse(self.v.toca_resumen(dia + timedelta(minutes=5)))
        self.assertTrue(self.v.toca_resumen(dia + timedelta(days=1)))

    def test_arranque_tarde_espera_al_dia_siguiente(self):
        tarde = datetime(2026, 12, 1, 18, 0, tzinfo=estado.LOCAL).astimezone(timezone.utc)
        self.assertFalse(self.v.toca_resumen(tarde))
        self.assertTrue(self.v.toca_resumen(tarde + timedelta(hours=15, minutes=5)))


class TestNtfy(unittest.TestCase):
    def test_peticion(self):
        n = Ntfy('https://ntfy.sh/tema-secreto/', token='')
        p = n.peticion('Título', 'Mensaje ñ', 5, ['warning'])
        self.assertEqual(p.full_url, 'https://ntfy.sh')
        cuerpo = json.loads(p.data.decode('utf-8'))
        self.assertEqual(cuerpo, {'topic': 'tema-secreto', 'title': 'Título', 'message': 'Mensaje ñ',
                                  'priority': 5, 'tags': ['warning']})

    def test_se_presenta_con_el_user_agent_comun(self):
        """#276: el servicio de avisos ve la app con su nombre público, el mismo que el resto de peticiones."""
        from plataforma.comun import identidad
        p = Ntfy('https://ntfy.sh/tema-secreto', token='').peticion('t', 'm')
        self.assertEqual(p.get_header('User-agent'), identidad.USER_AGENT)

    def test_sin_destino_solo_registra(self):
        n = Ntfy('', token='')
        self.assertFalse(n.activo)
        self.assertTrue(n('t', 'm'))


if __name__ == '__main__':
    unittest.main()


def _cargar_falla_antes():
    import importlib.util
    ruta = Path(__file__).resolve().parents[2] / '.github' / 'falla_antes.py'
    spec = importlib.util.spec_from_file_location('falla_antes', ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class TestFallaAntes(unittest.TestCase):
    """#109: el workflow de las ramas */prueba-* no puede dar verdes falsos (revisión del PR #110)."""

    fa = _cargar_falla_antes()
    T = 'tests.plataforma.test_x.C.test_nueva'

    def veredicto(self, por_prueba, objetivos=(T,), problemas=()):
        return self.fa.veredicto(list(problemas), list(objetivos), por_prueba)[0]

    def test_solo_admite_anadir_o_cambiar_ficheros_de_prueba(self):
        ficheros, problemas = self.fa.comprobar_ficheros(
            'A\ttests/plataforma/test_x.py\nM\ttests/test_y.py\nM\tplataforma/api.py\nM\ttests/verificar.py\n'
            'A\ttests/plataforma/ayuda.py\nD\ttests/test_z.py\nR100\ttests/test_a.py\ttests/test_b.py\n')
        self.assertEqual(ficheros, ['tests/plataforma/test_x.py', 'tests/test_y.py'])
        self.assertEqual(len(problemas), 5, problemas)

    def test_solo_cuentan_los_metodos_nuevos_o_cambiados(self):
        main = 'class C:\n    def test_a(self):\n        assert 1\n    def test_b(self):\n        assert 1\n'
        rama = main.replace('def test_b(self):\n        assert 1', 'def test_b(self):\n        assert 2')
        rama += 'class D:\n    def test_c(self):\n        pass\n    def ayuda(self):\n        pass\n'
        self.assertEqual(self.fa.pruebas_cambiadas(main, rama), ['C.test_b', 'D.test_c'])
        self.assertEqual(self.fa.pruebas_cambiadas(None, main), ['C.test_a', 'C.test_b'])

    def test_errores_permitidos_solo_de_nombres_que_faltan_en_el_codigo(self):
        import types
        permitido = self.fa.error_permitido
        self.assertTrue(permitido(ImportError('x', name='plataforma.api')))
        self.assertTrue(permitido(AttributeError('x', obj=types.ModuleType('operadores.dbus.modelo'))))
        self.assertFalse(permitido(ModuleNotFoundError('x', name='psycopg')))
        self.assertFalse(permitido(AttributeError('x', obj=types.ModuleType('json'))))
        self.assertFalse(permitido(AttributeError('x')))
        self.assertFalse(permitido(NameError('errata')))
        self.assertFalse(permitido(ConnectionError('base caida')))

    def test_verde_solo_si_cada_prueba_nueva_falla(self):
        otra = 'tests.plataforma.test_x.C.test_otra'
        self.assertTrue(self.veredicto({self.T: [('falla', 'AssertionError', '')]}))
        self.assertTrue(self.veredicto({self.T: [('falta-en-main', 'ImportError', '')]}))
        casos = {
            'error de base': {self.T: [('error', 'ConnectionError', '')]},
            'errata': {self.T: [('error', 'NameError', '')]},
            'una pasa': {self.T: [('falla', 'AssertionError', '')], otra: [('pasa', '', '')]},
            'omitida': {self.T: [('falla', 'AssertionError', '')], otra: [('omitida', 'motivo', '')]},
            'fallo esperado': {self.T: [('fallo-esperado', 'AssertionError', '')], otra: [('falla', 'x', '')]},
            'exito inesperado': {self.T: [('exito-inesperado', '', '')], otra: [('falla', 'x', '')]},
            'sin ejecutar': {otra: [('falla', 'AssertionError', '')]},
            'fixture rota': {self.T: [('falla', 'x', '')], 'setUpClass (C)': [('error', 'OSError', '')]},
        }
        for nombre, por_prueba in casos.items():
            with self.subTest(nombre):
                self.assertFalse(self.veredicto(por_prueba, objetivos=(self.T, otra)))
        self.assertFalse(self.veredicto({}, objetivos=()), 'sin pruebas nuevas')
        self.assertFalse(self.veredicto({self.T: [('falla', 'x', '')]}, problemas=['otro fichero']))

    def test_registra_el_estado_real_de_cada_prueba(self):
        class Caso(unittest.TestCase):
            def test_asercion(self):
                self.assertEqual(1, 2)

            def test_errata(self):
                nombre_inexistente  # noqa: F821, B018

            @unittest.skip('motivo')
            def test_omitida(self):
                pass

            @unittest.expectedFailure
            def test_esperada(self):
                self.fail()

            def test_subprueba(self):
                with self.subTest(1):
                    self.fail()

        resultado = self.fa.Resultado()
        unittest.defaultTestLoader.loadTestsFromTestCase(Caso).run(resultado)
        estados = {i.rsplit('.', 1)[1]: [(e, t) for e, t, _ in v] for i, v in resultado.por_prueba.items()}
        self.assertEqual(estados, {
            'test_asercion': [('falla', 'AssertionError')], 'test_errata': [('error', 'NameError')],
            'test_omitida': [('omitida', 'motivo')], 'test_esperada': [('fallo-esperado', 'AssertionError')],
            'test_subprueba': [('falla', 'AssertionError')]})


# --------------------------------------------------------------------------- prueba de carga (#519)

def _carga():
    from plataforma.vigilancia import carga     # dentro: el resto del fichero no depende de este módulo
    return carga


class _ServidorFalso:
    """Servidor del mapa de mentira en 127.0.0.1: la página, un módulo, datos y paradas públicas inventadas. Con
    ``salud_ok`` a False, /salud da 503; con ``fallar_desde`` = N, todo lo demás da 500 a partir de la petición N
    (la preparación del escenario va antes). Anota la IP de cada petición."""

    def __init__(self):
        import http.server
        import threading
        self.salud_ok, self.fallar_desde, self.n, self.ips = True, None, 0, set()
        falso = self
        datos = {'vehiculos': [{'viaje_id': 'v1', 'parada': {'id': '7'}, 'lat': 43.31, 'lon': -1.98,
                                'via': {'shape': 's1'}}]}
        paradas = {'campos': ['id', 'nombre', 'municipio', 'lat', 'lon'],
                   'paradas': [['dbus:7', 'Parada Uno', 'Donostia', 43.31, -1.98],
                               ['dbus:8', 'Parada Dos', 'Donostia', 43.33, -1.95],
                               ['x:9', 'Parada Tres', 'Tolosa', 43.13, -2.07]]}
        cuerpos = {'/': b'<link href="estilo.css?v=aa"><script src="app.js?v=bb"></script>',
                   '/app.js': b"import { x } from './util.js?v=cc';", '/api/datos': json.dumps(datos).encode(),
                   '/api/plan/paradas': json.dumps(paradas).encode()}

        class Manejador(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                ruta = self.path.split('?')[0]
                falso.ips.add(self.headers.get('CF-Connecting-IP'))
                if ruta == '/salud':
                    codigo = 200 if falso.salud_ok else 503
                else:
                    falso.n += 1
                    codigo = 500 if falso.fallar_desde is not None and falso.n > falso.fallar_desde else 200
                cuerpo = cuerpos.get(ruta, b'{}')
                self.send_response(codigo)
                self.send_header('Content-Length', str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

        self.servidor = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Manejador)
        self.base = f'http://127.0.0.1:{self.servidor.server_address[1]}'
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def cerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


class TestCargaUnidades(unittest.TestCase):
    """#519: lo que decide la prueba de carga antes y durante la medida."""

    def test_escalones_crecientes_y_con_tope_antes_de_empezar(self):
        c = _carga()
        self.assertEqual(c.escalones('5,10,20', 20), [5, 10, 20])
        for malo in ('10,5', '5,5', '0,5', 'a', '', '5,-1'):
            with self.assertRaises(ValueError, msg=malo):
                c.escalones(malo, 100)
        with self.assertRaisesRegex(ValueError, 'tope'):
            c.escalones('5,500', 300)

    def test_ventana_nocturna_con_margen(self):
        c = _carga()
        dia = datetime(2026, 12, 22, tzinfo=c.LOCAL)
        self.assertTrue(c.pisa_ventana_nocturna(dia.replace(hour=3), 25 * 60))        # llega a las 03:25
        self.assertTrue(c.pisa_ventana_nocturna(dia.replace(hour=4, minute=10), 60))
        self.assertFalse(c.pisa_ventana_nocturna(dia.replace(hour=3), 10 * 60))       # acaba a las 03:10
        self.assertFalse(c.pisa_ventana_nocturna(dia.replace(hour=10), 3600))

    def test_ips_simuladas_unicas_y_de_pruebas(self):
        import ipaddress
        c = _carga()
        red = ipaddress.ip_network('198.18.0.0/15')
        ips = [c.ip_simulada(n) for n in (0, 1, 255, 256, 65535, 65536, 100000)]
        self.assertEqual(len(set(ips)), len(ips))
        self.assertTrue(all(ipaddress.ip_address(ip) in red for ip in ips), ips)
        with self.assertRaises(ValueError):
            c.ip_simulada(2 ** 17)

    def test_los_429_no_son_errores_y_la_tasa_solo_decide_con_muestra(self):
        c = _carga()
        P = c.Peticion
        peticiones = [P(0, 'datos', 200, 0.1, 10), P(0, 'datos', 429, 0.0, 0), P(0, 'plan', 503, 1.0, 0),
                      P(0, 'datos', 0, 30.0, 0), P(0, 'datos', 404, 0.0, 0)]
        r = c.resumen(peticiones, 10)
        self.assertEqual((r['errores'], r['limitadas_429'], r['otros_4xx']), (2, 1, 1))
        self.assertEqual(r['mediana_s'], 0.1)        # los tiempos, solo de las atendidas
        self.assertIsNone(c.decidir_parada(peticiones, 0.05))              # 5 peticiones: no es una tasa
        sanas = [P(0, 'datos', 200, 0.1, 1)] * 95
        self.assertIsNone(c.decidir_parada(sanas + [P(0, 'datos', 500, 0.1, 0)] * 5, 0.05))
        self.assertIn('errores', c.decidir_parada(sanas + [P(0, 'datos', 500, 0.1, 0)] * 6, 0.05))
        self.assertIsNone(c.decidir_parada(sanas + [P(0, 'datos', 429, 0.1, 0)] * 50, 0.05))

    def test_vigia_para_con_fallos_seguidos_y_olvida_tras_uno_bueno(self):
        v = _carga().Vigia(2)
        self.assertIsNone(v.anotar(0, 503, 1))
        self.assertIsNone(v.anotar(5, 200, 0.1))
        self.assertIsNone(v.anotar(10, 0, 5))
        self.assertIn('/salud', v.anotar(15, 503, 1))

    def test_viajes_variados_entre_paradas_alejadas(self):
        import random
        c = _carga()
        esc = c.Escenario(paradas=[('a', 'A', 43.31, -1.98), ('b', 'B', 43.3105, -1.98), ('c', 'C', 43.20, -2.0)])
        vistos = set()
        for i in range(30):
            desde, hasta = c.viaje_al_azar(esc, random.Random(i))
            a, b = (tuple(map(float, x.split(','))) for x in (desde, hasta))
            self.assertGreaterEqual(c.distancia_m(a, b), 1000)
            vistos.add((desde, hasta))
        self.assertGreater(len(vistos), 1)

    def test_cuerpo_con_longitud_troceado_y_hasta_el_cierre(self):
        import asyncio
        c = _carga()

        def leer(datos, cab):
            async def uno():
                lector = asyncio.StreamReader()
                lector.feed_data(datos)
                lector.feed_eof()
                return await c.Cliente._cuerpo(lector, cab)
            return asyncio.run(uno())
        self.assertEqual(leer(b'hola', {'content-length': '4'}), 4)
        self.assertEqual(leer(b'4\r\nhola\r\n3;x=1\r\nabc\r\n0\r\n\r\n', {'transfer-encoding': 'chunked'}), 7)
        self.assertEqual(leer(b'hasta el cierre', {}), 15)
        with self.assertRaises(asyncio.IncompleteReadError):
            leer(b'ho', {'content-length': '4'})

    def test_localiza_cada_contenedor_por_su_proceso_y_mide_su_cgroup(self):
        c = _carga()
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            procesos = {'10': ('python -m operadores.dbus mapa --origen=postgres --intervalo=15', 'docker-a.scope'),
                        '11': ('python -m operadores.dbus mapa --simular=auto', 'docker-b.scope'),
                        '12': ('cloudflared tunnel run --token-file /run/secrets/tunel_token', 'docker-c.scope'),
                        '13': ('cloudflared tunnel run --token-file /run/secrets/otro', 'docker-d.scope'),
                        '14': ('postgres: lector transporte 172.0.0.1(1) idle', 'docker-e.scope'),
                        '15': ('postgres: lector transporte 172.0.0.1(2) idle', 'docker-e.scope'),
                        '16': ('uvicorn plataforma.planificador.api:app', 'docker-f.scope'),
                        '17': ('uvicorn plataforma.planificador.api:app', 'docker-g.scope')}   # ambiguo
            for pid, (linea, grupo) in procesos.items():
                (raiz / 'proc' / pid).mkdir(parents=True)
                (raiz / 'proc' / pid / 'cmdline').write_bytes(linea.replace(' ', '\0').encode())
                (raiz / 'proc' / pid / 'cgroup').write_text(f'0::/system.slice/{grupo}\n')
            (raiz / 'proc' / 'self').mkdir()
            encontrados = c.localizar_cgroups(raiz / 'proc', raiz / 'cg')
            self.assertEqual({k: v.name for k, v in encontrados.items()},
                             {'mapa': 'docker-a.scope', 'simulacion': 'docker-b.scope', 'tunel': 'docker-c.scope',
                              'postgres': 'docker-e.scope'})
            grupo = encontrados['mapa']
            grupo.mkdir(parents=True)
            (grupo / 'cpu.stat').write_text('usage_usec 1000000\nnr_throttled 0\n')
            (grupo / 'memory.current').write_text(str(300 * 2 ** 20))
            m = c.Muestreo({'mapa': grupo})
            m.muestra(0)
            (grupo / 'cpu.stat').write_text('usage_usec 99000000\nnr_throttled 3\n')   # mucho uso en poco tiempo
            m.muestra(1)
            self.assertEqual(m.muestras[0]['mapa_mem_mb'], 300)
            self.assertEqual(m.muestras[0]['mapa_frenado'], 3)
            self.assertGreater(m.muestras[0]['mapa_cpu_pct_nucleo'], 100)


class TestCargaContraServidor(unittest.TestCase):
    """#519: el guion entero contra un servidor de mentira, con escalones de un segundo."""

    def setUp(self):
        from unittest import mock
        c = _carga()
        self.servidor = _ServidorFalso()
        self.addCleanup(self.servidor.cerrar)
        for nombre in ('CADA_SALUD_S', 'CADA_ERRORES_S', 'CADA_MUESTRA_S'):
            parche = mock.patch.object(c, nombre, 0.05)
            parche.start()
            self.addCleanup(parche.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.salida = Path(self.tmp.name) / 'carga.json'

    def lanzar(self, *extra):
        import contextlib
        import io
        c = _carga()
        with contextlib.redirect_stdout(io.StringIO()):
            c.main(['--base', self.servidor.base, '--ip-simulada', '--escalones', '1,3', '--duracion', '1',
                    '--rampa', '0', '--recuperacion', '0.2', '--salida', str(self.salida), *extra])
        return json.loads(self.salida.read_text())

    def test_sube_por_escalones_con_una_ip_por_usuario(self):
        informe = self.lanzar()
        self.assertIsNone(informe['motivo_parada'])
        self.assertEqual([r['usuarios'] for r in informe['resultados']], [1, 3])
        for r in informe['resultados']:
            self.assertEqual(r['errores'], 0, r)
            self.assertGreater(r['peticiones'], 0)
        self.assertEqual(informe['escenario']['estaticos'], 6)    # estilo, app, util (importado) y 3 imágenes
        usuarios = {ip for ip in self.servidor.ips if ip and ip.startswith('198.18.')}
        self.assertGreaterEqual(len(usuarios), 3, self.servidor.ips)
        self.assertNotIn(None, self.servidor.ips)                   # con --ip-simulada, todas la llevan

    def test_para_sola_si_salud_falla(self):
        self.servidor.salud_ok = False
        informe = self.lanzar('--escalones', '1,2,3', '--duracion', '2')
        self.assertIn('/salud', informe['motivo_parada'])
        self.assertLess(len(informe['resultados']), 3)
        self.assertIsNone(informe['recuperacion']['salud_ok_a_los_s'])

    def test_para_sola_si_los_errores_pasan_del_umbral(self):
        self.servidor.fallar_desde = 10
        informe = self.lanzar('--escalones', '4,5', '--duracion', '2')   # 4 × 18 peticiones al abrir: hay muestra
        self.assertIn('errores', informe['motivo_parada'])
        self.assertEqual(len(informe['resultados']), 1)

    def test_no_se_lanza_si_pisa_la_ventana_nocturna(self):
        from unittest import mock
        c = _carga()

        class Madrugada(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 22, 3, 19, tzinfo=tz)   # 2,2 s de prueba + 2 min de margen
        with mock.patch.object(c, 'datetime', Madrugada), self.assertRaisesRegex(SystemExit, 'nocturno'):
            self.lanzar()
        self.assertFalse(self.salida.exists())
        self.assertEqual(self.servidor.ips, set())                   # ni una petición

    def test_solo_vigilar_no_necesita_servidor(self):
        from unittest import mock
        c = _carga()
        salida = Path(self.tmp.name) / 'recursos.json'
        with mock.patch.object(c, 'localizar_cgroups', return_value={}):
            c.main(['--solo-vigilar', '0.3', '--salida', str(salida)])
        informe = json.loads(salida.read_text())
        self.assertGreaterEqual(len(informe['muestras']), 1)
        self.assertIn('cpu_host_pct', informe['muestras'][0])
        self.assertEqual(self.servidor.ips, set())

    def test_juntar_maquinas_que_se_pararon_en_escalones_distintos(self):
        c = _carga()

        def escalon(usuarios, tiempos, errores=0):
            return {'usuarios': usuarios, 'por_s': 1.0, 'peticiones': len(tiempos) + errores, 'errores': errores,
                    'limitadas_429': 0, 'tiempos_ms': tiempos, 'abrir_app_s': {'mediana': 1.0, 'p95': 2.0},
                    'cache': {'HIT': 1}, 'inicio_epoch': 10}
        completa = {'resultados': [escalon(2, [100, 200]), escalon(5, [300])], 'motivo_parada': None}
        parada = {'resultados': [escalon(2, [400], errores=1)], 'motivo_parada': 'errores 6 %'}
        junta = c.juntar([completa, parada])
        self.assertEqual([(r['usuarios'], r['maquinas']) for r in junta['resultados']], [(4, 2), (5, 1)])
        self.assertEqual(junta['resultados'][0]['mediana_s'], 0.2)
        self.assertEqual(junta['resultados'][0]['errores'], 1)
        self.assertEqual(junta['resultados'][0]['cache'], {'HIT': 2})
        self.assertEqual(junta['motivo_parada'], 'errores 6 %')


    def test_tabla_separa_el_directo_recibido_de_ver_los_buses(self):
        # Si el directo llega a 1 s y los buses a 8 s, el retraso es de la app, no del servidor: la tabla lo enseña.
        r = {'usuarios': 5, 'por_s': 1.0, 'mediana_s': 0.1, 'p95_s': 0.2, 'errores': 0, 'tasa_errores': 0.0,
             'limitadas_429': 0, 'abrir_app_s': {'mediana': 1.0, 'p95': 2.0}, 'recursos': {},
             'navegadores': [{'carga_s': 0.9, 'datos_s': 1.1, 'buses_s': 8.4, 'error': None},
                             {'carga_s': None, 'datos_s': None, 'buses_s': None, 'error': 'TimeoutError'}]}
        ultima = _carga().tabla_markdown({'resultados': [r]}).splitlines()[-1]
        self.assertTrue(ultima.endswith('| 1.1 / 8.4 s |'), ultima)


class TestCargaRed(unittest.TestCase):
    def test_red_solo_cuenta_interfaces_fisicas(self):
        texto = ('Inter-|   Receive |  Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes\n'
                 '    lo: 900 1 0 0 0 0 0 0 900 1 0 0 0 0 0 0\n'
                 '  eth0: 1000 1 0 0 0 0 0 0 5000 1 0 0 0 0 0 0\n'
                 ' wlan0: 10 1 0 0 0 0 0 0 20 1 0 0 0 0 0 0\n'
                 'docker0: 7 1 0 0 0 0 0 0 7 1 0 0 0 0 0 0\n'
                 'veth1a: 7 1 0 0 0 0 0 0 7 1 0 0 0 0 0 0\n'
                 '   wg0: 7 1 0 0 0 0 0 0 7 1 0 0 0 0 0 0\n')
        self.assertEqual(_carga().red_bytes(texto), (1010, 5020))


# ---------------------------------------------------------------- vigía de contenedores fuera de Docker (#547)

RUTA_VIGIA = Path(__file__).resolve().parents[2] / 'plataforma' / 'despliegue' / 'vigia'
CORREO = {'VIGIA_SMTP_SERVIDOR': 'smtp.ejemplo.org', 'VIGIA_SMTP_PUERTO': '587', 'VIGIA_SMTP_USUARIO': 'avisos@ejemplo.org',
          'VIGIA_SMTP_CLAVE': 'clave-de-aplicacion', 'VIGIA_CORREO_PARA': 'director@ejemplo.org'}
PERMANENTES = ('postgres', 'backend', 'dbus', 'dbus-mapa', 'fondo-mapa', 'copias')


def importar_vigia():
    import importlib
    return importlib.import_module('plataforma.despliegue.vigia.mugituz_vigia')


class Raspberry:
    """Docker, la web pública, el reloj, el correo y el móvil simulados para el vigía."""

    def __init__(self, mv, cfg, correo=CORREO, tema=None):
        self.mv, self.cfg = mv, cfg
        self.reloj = AHORA
        self.conf_correo = dict(correo or {})
        self.contenedores = {n: {'State': 'running', 'Health': 'healthy', 'ExitCode': 0} for n in PERMANENTES}
        self.contenedores['preparar-bd'] = {'State': 'exited', 'Health': '', 'ExitCode': 0}
        self.extra = []  # filas sueltas de `compose ps` (p. ej. un `compose run`)
        self.web = {url: (200, '{"ok": true}' if url.endswith('/salud') else '<title>Garaiz · Gipuzkoa</title>')
                    for url, _ in cfg.web}
        self.docker_roto = False
        self.correo_falla = False
        self.correos, self.moviles, self.registro = [], [], []
        if tema:
            (cfg.repo / '.env').write_text(f'AVISOS_NTFY={tema}\n')

    def orden(self, *args, timeout=60):
        if self.docker_roto:
            raise self.mv.Fallo('docker compose config: Cannot connect to the Docker daemon')
        if args[:3] == ('docker', 'compose', 'config'):
            servicios = {n: {'restart': 'unless-stopped', 'healthcheck': {'interval': '30s'}} for n in PERMANENTES}
            servicios['fondo-mapa']['healthcheck'] = {'interval': '30m0s'}
            servicios['copias']['healthcheck'] = {'interval': '5m0s'}
            servicios['preparar-bd'] = {'restart': 'no'}
            return json.dumps({'services': servicios})
        if args[:3] == ('docker', 'compose', 'ps'):
            filas = [{'Service': n, **c} for n, c in self.contenedores.items()] + self.extra
            return '\n'.join(json.dumps(f) for f in filas)
        raise AssertionError(f'orden inesperada: {args}')

    def http(self, url, timeout=20):
        return self.web[url]

    def ahora(self):
        return self.reloj

    def registrar(self, texto):
        self.registro.append(texto)

    def credenciales(self):
        return dict(self.conf_correo)

    def correo(self, conf, asunto, cuerpo):
        if self.correo_falla:
            return False
        self.correos.append((asunto, cuerpo))
        return True

    def movil(self, tema, asunto, cuerpo, urgente):
        self.moviles.append((asunto, urgente))
        return True

    def ronda(self, minutos=5):
        self.mv.revisar(self)
        self.reloj += timedelta(minutes=minutos)


class VigiaBase(unittest.TestCase):
    def setUp(self):
        self.mv = importar_vigia()
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        for carpeta in ('repo', 'estado', 'despliegue'):
            (raiz / carpeta).mkdir()
        self.cfg = self.mv.Config(repo=raiz / 'repo', estado=raiz / 'estado', despliegue=raiz / 'despliegue',
                                  entorno=raiz / 'vigia.env')

    def tearDown(self):
        self.tmp.cleanup()

    def raspberry(self, **kw):
        return Raspberry(self.mv, self.cfg, **kw)

    def estado(self):
        return json.loads((self.cfg.estado / 'estado.json').read_text())


class TestVigiaContenedores(VigiaBase):
    def test_contenedor_caido_avisa_a_la_segunda_revision_y_una_sola_vez(self):
        r = self.raspberry()
        r.contenedores['dbus'] = {'State': 'exited', 'Health': '', 'ExitCode': 137}
        r.ronda()
        self.assertEqual(r.correos, [], 'un fallo de una sola revisión no avisa')
        r.ronda()
        self.assertEqual(len(r.correos), 1)
        asunto, cuerpo = r.correos[0]
        self.assertEqual(asunto, 'Garaiz: problema en producción')
        self.assertIn('Contenedor dbus: exited (código 137)', cuerpo)
        r.ronda()
        r.ronda()
        self.assertEqual(len(r.correos), 1, 'mientras sigue, no repite cada 5 minutos')

    def test_contenedor_unhealthy_avisa(self):
        r = self.raspberry()
        r.contenedores['backend']['Health'] = 'unhealthy'
        r.ronda()
        r.ronda()
        self.assertEqual(len(r.correos), 1)
        self.assertIn('Contenedor backend: unhealthy', r.correos[0][1])

    def test_recuperado_avisa_de_que_se_resolvio_y_olvida_el_fallo(self):
        r = self.raspberry()
        r.contenedores['dbus-mapa']['Health'] = 'unhealthy'
        r.ronda()
        r.ronda()
        r.contenedores['dbus-mapa']['Health'] = 'healthy'
        r.ronda()
        self.assertEqual([a for a, _ in r.correos], ['Garaiz: problema en producción', 'Garaiz: resuelto'])
        self.assertIn('Contenedor dbus-mapa: unhealthy (duró unos 10 min)', r.correos[1][1])
        self.assertEqual(self.estado()['activas'], {})
        r.ronda()
        self.assertEqual(len(r.correos), 2)

    def test_web_caida_o_sin_la_app_avisa(self):
        r = self.raspberry()
        salud, portada = (u for u, _ in self.cfg.web)
        r.web[salud] = (502, '')
        r.web[portada] = (200, '<h1>Error 1033</h1>')
        r.ronda()
        r.ronda()
        cuerpo = r.correos[0][1]
        self.assertIn(f'Web pública {salud}: responde 502', cuerpo)
        self.assertIn(f'Web pública {portada}: responde 200 sin «Garaiz»', cuerpo)
        r.web[salud] = (0, 'URLError')
        r.ronda()
        self.assertEqual(len(r.correos), 1)  # sigue caída, ahora sin respuesta: es el mismo fallo
        self.assertIn('sin respuesta (URLError)', self.estado()['activas'][f'web:{salud}']['texto'])

    def test_fallo_puntual_no_avisa_ni_deja_rastro(self):
        r = self.raspberry()
        r.contenedores['postgres']['Health'] = 'unhealthy'
        r.web[self.cfg.web[0][0]] = (0, 'TimeoutError')
        r.ronda()
        r.contenedores['postgres']['Health'] = 'healthy'
        r.web[self.cfg.web[0][0]] = (200, '{"ok": true}')
        r.ronda()
        r.ronda()
        self.assertEqual((r.correos, r.moviles), ([], []))
        self.assertEqual(self.estado()['activas'], {})

    def test_recuerda_cada_seis_horas_mientras_dura(self):
        r = self.raspberry()
        r.contenedores['dbus']['State'] = 'restarting'
        for _ in range(12 * 6 + 2):  # algo más de 6 h de revisiones cada 5 min
            r.ronda()
        self.assertEqual([a for a, _ in r.correos],
                         ['Garaiz: problema en producción', 'Garaiz: sigue el problema en producción'])
        self.assertIn('(desde hace 6 h)', r.correos[1][1])

    def test_correo_que_no_sale_se_reintenta_en_la_siguiente_revision(self):
        r = self.raspberry()
        r.contenedores['dbus']['State'] = 'exited'
        r.correo_falla = True
        r.ronda()
        r.ronda()
        self.assertEqual(r.correos, [])
        self.assertIs(self.estado()['ultimo_envio']['correo'], False)
        r.correo_falla = False
        r.ronda()
        self.assertEqual([a for a, _ in r.correos], ['Garaiz: problema en producción'])
        r.contenedores['dbus']['State'] = 'running'
        r.correo_falla = True
        r.ronda()
        r.correo_falla = False
        r.ronda()
        self.assertEqual([a for a, _ in r.correos], ['Garaiz: problema en producción', 'Garaiz: resuelto'])

    def test_docker_que_no_responde_avisa(self):
        r = self.raspberry()
        r.docker_roto = True
        r.ronda()
        r.ronda()
        self.assertIn('Docker no responde', r.correos[0][1])

    def test_varios_fallos_a_la_vez_van_en_un_solo_correo_y_tambien_al_movil(self):
        r = self.raspberry(tema='https://ntfy.sh/tema-de-prueba')
        for n in ('dbus', 'backend', 'dbus-mapa'):
            r.contenedores[n]['State'] = 'exited'
        r.ronda()
        r.ronda()
        self.assertEqual(len(r.correos), 1)
        self.assertEqual(r.moviles, [('Garaiz: problema en producción', True)])

    def test_salud_lenta_tarea_de_una_vez_y_compose_run_no_son_fallos(self):
        r = self.raspberry()
        r.contenedores['fondo-mapa']['Health'] = 'starting'  # comprobación cada 30 min
        r.contenedores['copias']['Health'] = 'starting'      # cada 5 min, igual que el vigía
        r.contenedores['preparar-bd'] = {'State': 'exited', 'Health': '', 'ExitCode': 0}
        r.extra = [{'Service': 'copias', 'State': 'exited', 'Health': '', 'ExitCode': 0}]  # `compose run copias`
        r.ronda()
        r.ronda()
        self.assertEqual(r.correos, [])
        self.assertEqual(self.estado()['fallos_ahora'], [])
        r.contenedores['backend']['Health'] = 'starting'  # salud cada 30 s: arrancando 10 min no es normal
        r.ronda()
        r.ronda()
        self.assertIn('Contenedor backend: sigue arrancando (starting)', r.correos[0][1])

    def test_servicio_permanente_que_no_existe_avisa(self):
        r = self.raspberry()
        del r.contenedores['copias']
        r.ronda()
        r.ronda()
        self.assertIn('Contenedor copias: no existe', r.correos[0][1])

    def test_durante_el_despliegue_nocturno_no_revisa_ni_cuenta(self):
        r = self.raspberry()
        en_curso = {'resultado': 'en curso', 'inicio': (AHORA - timedelta(minutes=3)).isoformat()}
        (self.cfg.despliegue / 'ultimo.json').write_text(json.dumps(en_curso))
        r.contenedores['dbus']['Health'] = 'starting'
        r.ronda()
        r.ronda()
        self.assertEqual(r.correos, [])
        self.assertFalse((self.cfg.estado / 'estado.json').exists())
        # Un «en curso» de hace más de 4 h es un despliegue muerto: entonces sí revisa
        en_curso['inicio'] = (AHORA - timedelta(hours=5)).isoformat()
        (self.cfg.despliegue / 'ultimo.json').write_text(json.dumps(en_curso))
        r.ronda()
        r.ronda()
        self.assertEqual(len(r.correos), 1)

    def test_sin_correo_configurado_no_falla_y_lo_dice(self):
        r = self.raspberry(correo={})
        r.contenedores['dbus']['State'] = 'exited'
        r.ronda()
        r.ronda()
        self.assertEqual(r.correos, [])
        self.assertEqual(self.estado()['canales'], {'correo': False, 'movil': False})
        self.assertTrue(any('AVISO Garaiz: problema en producción' in t for t in r.registro))


class TestVigiaCorreo(VigiaBase):
    def test_probar_manda_un_correo_y_sin_configuracion_lo_dice(self):
        r = self.raspberry()
        with mock.patch('sys.stdout', io.StringIO()):
            self.assertEqual(self.mv.main(['mugituz-vigia', 'probar'], sistema=r), 0)
        self.assertEqual(r.correos[0][0], 'Garaiz: correo de prueba del vigía')
        r = self.raspberry(correo={**CORREO, 'VIGIA_SMTP_CLAVE': ''})
        with mock.patch('sys.stderr', io.StringIO()) as err:
            self.assertEqual(self.mv.main(['mugituz-vigia', 'probar'], sistema=r), 1)
        self.assertIn('VIGIA_SMTP_CLAVE', err.getvalue())
        self.assertEqual(r.correos, [])

    def test_smtp_siempre_con_tls_antes_de_dar_la_clave(self):
        s = self.mv.Sistema(self.cfg)
        s.registrar = lambda texto: None
        llamadas = []
        smtp = mock.MagicMock()
        smtp.__enter__.return_value = smtp
        smtp.starttls.side_effect = lambda **kw: llamadas.append('starttls')
        smtp.login.side_effect = lambda *a: llamadas.append('login')
        smtp.send_message.side_effect = lambda m: llamadas.append(('envio', m['To'], m['Subject']))
        with mock.patch.object(self.mv.smtplib, 'SMTP', return_value=smtp) as plano, \
                mock.patch.object(self.mv.smtplib, 'SMTP_SSL', return_value=smtp) as cifrado:
            self.assertTrue(s.correo(CORREO, 'Asunto', 'Cuerpo'))
            self.assertEqual(llamadas, ['starttls', 'login', ('envio', 'director@ejemplo.org', 'Asunto')])
            plano.assert_called_once()
            llamadas.clear()
            self.assertTrue(s.correo({**CORREO, 'VIGIA_SMTP_PUERTO': '465'}, 'A', 'B'))
            cifrado.assert_called_once()
            self.assertEqual(llamadas[0], 'login')  # 465: TLS desde la conexión
            smtp.starttls.side_effect = self.mv.smtplib.SMTPNotSupportedError('sin STARTTLS')
            llamadas.clear()
            self.assertFalse(s.correo(CORREO, 'A', 'B'))
            self.assertNotIn('login', llamadas, 'sin TLS no se manda la contraseña')

    def test_lee_la_configuracion_que_entrega_systemd_y_si_no_el_fichero(self):
        self.cfg.entorno.write_text('VIGIA_SMTP_SERVIDOR=desde-fichero\n')
        s = self.mv.Sistema(self.cfg)
        with mock.patch.dict(self.mv.os.environ, {}, clear=True):
            self.assertEqual(s.credenciales()['VIGIA_SMTP_SERVIDOR'], 'desde-fichero')
        credenciales = Path(self.tmp.name) / 'credenciales'
        credenciales.mkdir()
        (credenciales / 'vigia.env').write_text('VIGIA_SMTP_SERVIDOR="de-systemd"\n# comentario\n')
        with mock.patch.dict(self.mv.os.environ, {'CREDENTIALS_DIRECTORY': str(credenciales)}, clear=True):
            self.assertEqual(s.credenciales()['VIGIA_SMTP_SERVIDOR'], 'de-systemd')

    def test_identifica_la_web_con_el_user_agent_comun(self):
        from plataforma.comun import identidad
        self.assertEqual(self.mv.USER_AGENT, identidad.USER_AGENT)

    def test_solo_acepta_sus_ordenes_y_no_revisa_como_root(self):
        with mock.patch('sys.stderr', io.StringIO()):
            for argv in (['x'], ['x', 'borrar'], ['x', 'revisar', 'extra']):
                self.assertEqual(self.mv.main(argv), 64)
            with mock.patch.object(self.mv.os, 'geteuid', return_value=0):
                self.assertEqual(self.mv.main(['x', 'revisar']), 64)


class TestVigiaInstalacion(VigiaBase):
    def ejecutar(self, visudo_ok=True):
        with tempfile.TemporaryDirectory() as tmp:
            falsos, registro = Path(tmp) / 'bin', Path(tmp) / 'ordenes.log'
            falsos.mkdir()
            for orden in ('install', 'chown', 'chmod', 'mv', 'rm', 'systemctl', 'sudo', 'docker', 'visudo', 'id'):
                especial = {'id': 'case "$*" in "-u") echo 0;; "-nG as") echo "as docker";; esac\n',
                            'visudo': '' if visudo_ok else 'exit 1\n'}.get(orden, '')
                (falsos / orden).write_text(f'#!/bin/sh\necho "{orden} $*" >> "{registro}"\n{especial}exit 0\n')
                (falsos / orden).chmod(0o755)
            r = subprocess.run(['sh', str(RUTA_VIGIA / 'instalar.sh')], capture_output=True, text=True, timeout=60,
                               env={'PATH': f'{falsos}:/usr/bin:/bin', 'LANG': 'C.UTF-8'})
            return r, (registro.read_text() if registro.exists() else '').splitlines()

    def test_instala_guion_temporizador_y_correo_solo_para_root(self):
        r, ordenes = self.ejecutar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('install -o root -g root -m 0600 vigia.env.ejemplo /etc/mugituz-vigia/vigia.env', ordenes)
        self.assertIn('install -d -o root -g root -m 0700 /etc/mugituz-vigia', ordenes)
        self.assertIn('chmod 0600 /etc/mugituz-vigia/vigia.env', ordenes)
        self.assertIn('install -o root -g root -m 0755 mugituz_vigia.py /usr/local/sbin/mugituz-vigia', ordenes)
        self.assertIn('systemctl enable --now mugituz-vigia.timer', ordenes)
        self.assertLess(ordenes.index('visudo -cf /etc/sudoers.d/.040_mugituz-vigia.nuevo'),
                        ordenes.index('mv /etc/sudoers.d/.040_mugituz-vigia.nuevo /etc/sudoers.d/040_mugituz-vigia'))
        self.assertLess(ordenes.index('install -o root -g root -m 0644 mugituz-vigia.service mugituz-vigia.timer '
                                      '/etc/systemd/system/'), ordenes.index('systemctl enable --now mugituz-vigia.timer'))
        self.assertIn('sudo /usr/local/sbin/mugituz-vigia probar', r.stdout)  # sin correo aún: cómo probarlo
        self.assertFalse([o for o in ordenes if o.startswith('docker')], 'no toca Docker')

    def test_regla_de_sudo_invalida_no_se_activa(self):
        r, ordenes = self.ejecutar(visudo_ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse([o for o in ordenes if o.startswith('mv ') or o.startswith('systemctl')])

    def test_servicio_como_as_con_la_credencial_y_cada_cinco_minutos(self):
        servicio = (RUTA_VIGIA / 'mugituz-vigia.service').read_text()
        for linea in ('User=as', 'LoadCredential=vigia.env:/etc/mugituz-vigia/vigia.env',
                      'ExecStart=/usr/local/sbin/mugituz-vigia revisar', 'NoNewPrivileges=yes'):
            self.assertIn(linea, servicio.splitlines())
        tope = int(re.search(r'^TimeoutStartSec=(\d+)min$', servicio, re.M).group(1))
        self.assertIn('OnCalendar=*:0/5', (RUTA_VIGIA / 'mugituz-vigia.timer').read_text().splitlines())
        self.assertLess(tope, 5, 'una revisión colgada no se solapa con la siguiente')
        sudoers = (RUTA_VIGIA / 'sudoers').read_text()
        self.assertNotIn('probar', sudoers)  # solo root lee la contraseña
        visudo = shutil.which('visudo') or '/usr/sbin/visudo'
        r = subprocess.run([visudo, '-cf', str(RUTA_VIGIA / 'sudoers')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_el_ejemplo_de_configuracion_no_lleva_secretos(self):
        valores = {}
        for linea in (RUTA_VIGIA / 'vigia.env.ejemplo').read_text().splitlines():
            if linea and not linea.startswith('#'):
                clave, valor = linea.split('=', 1)
                valores[clave] = valor
        self.assertEqual({k for k, v in valores.items() if v}, {'VIGIA_SMTP_PUERTO'})
        self.assertTrue(set(CORREO) <= set(valores))
