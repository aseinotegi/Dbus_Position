"""Panel de métricas: instantánea nocturna (``prediccion.panel``), lectura en el mapa y página ``/analitica``."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from operadores.dbus.backend.prediccion import panel


def fila(dimension, valor, metodo, n, mae, dos=0.5, sesgo=0.0):
    return {'dimension': dimension, 'valor': valor, 'metodo': metodo, 'n': n, 'mae_s': mae, 'mediana_abs_s': mae,
            'p90_abs_s': 2 * mae, 'sesgo_mediano_s': sesgo, 'dentro_1min': dos / 2, 'dentro_2min': dos}


FILAS = [
    fila('total', '', 'retraso_actual', 1000, 80), fila('total', '', 'dbus', 1000, 180),
    fila('linea', '13', 'retraso_actual', 600, 70, .8), fila('linea', '13', 'dbus', 600, 200),
    fila('linea', '13', 'horario', 600, 160),
    fila('parada', '13|P1', 'retraso_actual', 120, 30), fila('parada', '13|P1', 'dbus', 120, 90),
    fila('parada', '13|P2', 'retraso_actual', 200, 95), fila('parada', '13|P2', 'dbus', 200, 150),
    fila('parada', '13|P3', 'retraso_actual', 20, 300),           # pocas llegadas: no se opina
    fila('horizonte', '3–6 min', 'retraso_actual', 300, 60), fila('horizonte', '3–6 min', 'tramos', 300, 55),
]
LLEGADAS = {'resumen': FILAS, 'fechas': ['20261201', '20261202'], 'comparadas': 1000,
            'metodos': {'retraso_actual': {'mae_s': 80}, 'dbus': {'mae_s': 180}, 'tramos': {'mae_s': 78},
                        'horario': {'mae_s': 160}},
            'margen': {'fecha': '20261202', 'llegadas': 50, 'cobertura': .81, 'anchura_mediana_s': 140,
                       'por_tramo': {'0–3 min': .9}, 'por_situacion': {}},
            'siguiente': {'horario': {'mae_s': 120}, 'anterior': {'mae_s': 100}}}
POSICION = {'estrategias': {'continuo_sin_retroceso': {'error_mediano_m': 135, 'error_p90_m': 480}},
            'por_linea': {'13': {'n': 500, 'error_mediano_m': 120, 'error_p90_m': 400},
                          '28': {'n': 300, 'error_mediano_m': 150, 'error_p90_m': 500}}}
PASOS = {'letrero': {'n': 900, 'antes_30s': 0.0, 'antes_2min': 0.0, 'mediana_s': 180, 'p90_s': 400}}


class TestInstantanea(unittest.TestCase):
    def setUp(self):
        self.p = panel.construir(LLEGADAS, POSICION, PASOS, dias=14, generado_utc='2026-12-07T03:30:00+00:00',
                                 nombre_parada={'P1': 'Boulevard', 'P2': 'Easo'}.get)

    def test_lineas_con_dbus_horario_y_posicion(self):
        l13 = self.p['lineas']['13']
        self.assertEqual((l13['gps_mae_s'], l13['dbus_mae_s'], l13['horario_mae_s']), (70, 200, 160))
        self.assertEqual(l13['pos_mediana_m'], 120)
        # Una línea con posición pero sin llegadas comparables también sale (no desaparece del panel)
        self.assertEqual(self.p['lineas']['28']['pos_mediana_m'], 150)

    def test_paradas_peor_primero_con_nombre_y_minimo_de_llegadas(self):
        paradas = self.p['paradas']
        self.assertEqual([x['parada'] for x in paradas], ['P2', 'P1'])
        self.assertEqual(paradas[0]['nombre'], 'Easo')
        self.assertEqual((paradas[0]['linea'], paradas[0]['dbus_mae_s']), ('13', 150))

    def test_desgloses_volumen_y_json(self):
        self.assertEqual(self.p['desgloses']['horizonte']['3–6 min']['tramos']['mae_s'], 55)
        self.assertEqual(self.p['volumen'], {'llegadas_comparadas': 1000, 'dias_servicio': 2, 'pasos_medidos': 900,
                                             'posiciones_evaluadas': 800})
        self.assertEqual(self.p['siguiente'], {'horario': 120, 'anterior': 100, 'cabeceras': None})
        json.dumps(self.p)                                 # se guarda tal cual

    def test_sin_pasos_ni_posicion_por_linea(self):
        p = panel.construir(LLEGADAS, {'estrategias': {}}, None, dias=14, generado_utc='x')
        self.assertIsNone(p['volumen']['pasos_medidos'])
        self.assertEqual(p['paradas'][0]['nombre'], 'P2')  # sin nombre, el código de la parada


class TestSerieDeLineas(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree, self.tmp, True)
        informes = self.tmp / 'informes'
        for nombre, mae in (('evaluacion-20261203-0430', 99), ('evaluacion-20261203-1200', 90),
                            ('evaluacion-20261204-0430', 85)):
            (informes / nombre).mkdir(parents=True)
            with (informes / nombre / 'resumen.csv').open('w', encoding='utf-8-sig', newline='') as f:
                f.write('dimension,valor,metodo,n,mae_s,mediana_abs_s,p90_abs_s,sesgo_mediano_s,dentro_1min,dentro_2min\n'
                        f'linea,13,retraso_actual,500,{mae},60.0,200.0,5.0,0.5,0.75\nlinea,13,dbus,500,190.5,1,1,1,0,0\n')
        (informes / 'evaluacion-posicion-20261204-0430').mkdir()   # otro tipo de informe: se ignora
        self.informes = informes
        self.ruta = self.tmp / 'panel' / 'lineas.jsonl'

    def test_rellena_con_los_informes_y_anade_el_dia(self):
        panel.guardar_serie(self.ruta, panel.fila_serie('2026-12-05', FILAS, POSICION['por_linea']), informes=self.informes)
        serie = panel.leer_serie(self.ruta)
        self.assertEqual([d['fecha'] for d in serie], ['2026-12-03', '2026-12-04', '2026-12-05'])
        self.assertEqual(serie[0]['lineas']['13']['gps_mae_s'], 90, 'el último informe del día')
        self.assertEqual(serie[1]['lineas']['13']['dbus_mae_s'], 190.5)
        self.assertEqual(serie[2]['lineas']['13']['pos_mediana_m'], 120)

    def test_repetir_el_dia_lo_sustituye_y_no_vuelve_a_rellenar(self):
        panel.guardar_serie(self.ruta, panel.fila_serie('2026-12-05', FILAS), informes=self.informes)
        otra = panel.fila_serie('2026-12-05', [fila('linea', '13', 'retraso_actual', 10, 42)])
        panel.guardar_serie(self.ruta, otra, informes=self.informes)
        serie = panel.leer_serie(self.ruta)
        self.assertEqual(len(serie), 3)
        self.assertEqual(serie[-1]['lineas']['13']['gps_mae_s'], 42)
        self.assertFalse(list(self.ruta.parent.glob('*.tmp')))


class TestAnaliticaEnElMapa(unittest.TestCase):
    """El mapa lee el panel junto a la calibración (montado solo lectura) y lo sirve en /api/analitica."""

    def motor(self, carpeta):
        return SimpleNamespace(args=SimpleNamespace(calibracion=str(carpeta / 'calibracion_llegadas.json')),
                               analitica_cache=(None, None))

    def leer(self, motor):
        from operadores.dbus.backend.mapa.servidor import Motor
        return Motor.analitica(motor)

    def test_sin_panel_todavia(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(self.leer(self.motor(Path(d))))

    def test_une_panel_historia_y_lineas_y_se_relee_al_cambiar(self):
        with tempfile.TemporaryDirectory() as d:
            carpeta = Path(d)
            panel.guardar_panel(carpeta / 'panel' / 'panel.json', {'version': 1, 'ventana_dias': 14})
            (carpeta / 'metricas_diarias.jsonl').write_text(
                json.dumps({'fecha': '2026-12-06', 'llegadas_gps_mae_s': 80, 'informes': ['/app/x']}) + '\n'
                + 'línea rota\n', encoding='utf-8')
            m = self.motor(carpeta)
            datos = json.loads(self.leer(m))
            self.assertEqual(datos['panel']['ventana_dias'], 14)
            self.assertEqual(datos['historia'], [{'fecha': '2026-12-06', 'llegadas_gps_mae_s': 80}],
                             'sin rutas internas y sin tumbarse por una línea rota')
            self.assertEqual(datos['lineas'], [])
            panel.guardar_serie(carpeta / 'panel' / 'lineas.jsonl', {'fecha': '2026-12-06', 'lineas': {}})
            self.assertEqual(len(json.loads(self.leer(m))['lineas']), 1)

    def arrancar(self, cuerpo):
        from plataforma.comun.limites import Limitador, Limites
        from operadores.dbus.backend.mapa.servidor import crear_manejador
        motor = SimpleNamespace(modo='simulacion', ultima_ronda_ok=None, ronda=0, analitica=lambda: cuerpo)
        servidor = ThreadingHTTPServer(('127.0.0.1', 0), crear_manejador(motor, Limites(general=Limitador(600, 100))))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        return f'http://127.0.0.1:{servidor.server_address[1]}'

    def pedir(self, url):
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_rutas(self):
        base = self.arrancar(None)
        codigo, _cab, cuerpo = self.pedir(base + '/api/analitica')
        self.assertEqual(codigo, 404)
        self.assertIn('error', json.loads(cuerpo))
        codigo, cab, cuerpo = self.pedir(base + '/analitica')
        self.assertEqual(codigo, 200)
        self.assertIn('noindex', cab['X-Robots-Tag'])
        self.assertIn(b'/api/analitica', cuerpo)
        base = self.arrancar(b'{"panel": {}}')
        codigo, cab, cuerpo = self.pedir(base + '/api/analitica')
        self.assertEqual((codigo, cab['Cache-Control'], json.loads(cuerpo)), (200, 'no-store', {'panel': {}}))

    def test_la_aplicacion_no_enlaza_el_panel(self):
        from operadores.dbus.backend.mapa.servidor import FRONTEND
        for nombre in ('index.html', 'app.js', 'planifica.js', 'movil.html'):
            self.assertNotIn('analitica', (FRONTEND / nombre).read_text(encoding='utf-8'), nombre)


if __name__ == '__main__':
    unittest.main()
