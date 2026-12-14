import json
import tempfile
import unittest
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
