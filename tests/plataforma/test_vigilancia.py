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

    def test_sin_destino_solo_registra(self):
        n = Ntfy('', token='')
        self.assertFalse(n.activo)
        self.assertTrue(n('t', 'm'))


if __name__ == '__main__':
    unittest.main()
