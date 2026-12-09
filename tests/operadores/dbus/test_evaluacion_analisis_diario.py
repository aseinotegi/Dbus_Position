"""Análisis diario (``prediccion.analisis_diario``): una línea rota en ``metricas_diarias.jsonl`` no lo para.

Antes, si la última línea quedaba cortada (apagón a mitad del append), ``json.loads`` fallaba cada noche y panel,
serie y resumen se quedaban parados con el latido sano (Q24.3, #96).
"""

import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from operadores.dbus.backend.prediccion import analisis_diario as ad

LLEGADAS = {'fechas': ['20261207', '20261208'], 'comparadas': 1000, 'carpeta': '/x/llegadas', 'margen': None,
            'resumen': [],
            'metodos': {'retraso_actual': {'mae_s': 100, 'dentro_2min': .8}, 'dbus': {'mae_s': 180},
                        'tramos': {'mae_s': 98}, 'horario': {'mae_s': 160}}}
POSICION = {'estrategias': {}, 'carpeta': '/x/posicion', 'por_linea': {}}
HOY = datetime(2026, 12, 10, 3, 30, tzinfo=timezone.utc)     # 2026-12-10 en hora local, fija
AYER = {'fecha': '2026-12-09', 'llegadas_gps_mae_s': 80}
ANTEAYER = {'fecha': '2026-12-08', 'llegadas_gps_mae_s': 80}


class TestMetricasDiarias(unittest.TestCase):

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.carpeta = Path(d.name)
        self.metricas = self.carpeta / 'metricas_diarias.jsonl'
        self.resumen = self.carpeta / 'resumen' / 'dbus.json'
        self.avisos = []
        evaluadores = SimpleNamespace(
            evaluacion=SimpleNamespace(ejecutar=lambda **_: LLEGADAS),
            evaluacion_posicion=SimpleNamespace(ejecutar=lambda **_: POSICION),
            evaluacion_pasos=SimpleNamespace(ejecutar=lambda **_: None))
        for nombre, valor in {'METRICAS': self.metricas, 'RESUMEN': self.resumen, 'INFORMES': self.carpeta / 'inf',
                              'CALIBRACION': self.carpeta / 'cal.json', 'CABECERAS': self.carpeta / 'cab.json',
                              'escribir_panel': lambda *a: None, 'mostrar': self.avisos.append,
                              **vars(evaluadores)}.items():
            p = mock.patch.object(ad, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def ejecutar(self):
        ad.ejecutar(dias=14, conservar=30, ahora=HOY)
        return json.loads(self.resumen.read_text(encoding='utf-8'))['texto']

    def test_ultima_linea_cortada_no_para_el_analisis_ni_se_borra(self):
        cortada = '{"fecha": "2026-12-09", "llegadas_gps_m'           # la de ayer, cortada
        original = json.dumps(ANTEAYER) + '\n' + cortada
        self.metricas.write_text(original, encoding='utf-8')
        texto_resumen = self.ejecutar()
        texto = self.metricas.read_text(encoding='utf-8')
        self.assertTrue(texto.startswith(original), 'la historia, también la línea rota, se conserva tal cual')
        lineas = texto.split('\n')
        self.assertEqual(lineas[1], cortada, 'la fila nueva no se pega a la línea cortada')
        self.assertEqual(json.loads(lineas[2]), {**json.loads(lineas[2]), 'fecha': '2026-12-10',
                                                 'llegadas_gps_mae_s': 100})
        self.assertEqual(lineas[3], '', 'acaba en salto de línea')
        # el resumen se escribe y compara con la última fila válida, que es de anteayer: no se llama «ayer»
        self.assertIn('+0:20 frente al 2026-12-08', texto_resumen)
        self.assertNotIn('ayer', texto_resumen)
        self.assertTrue(any('línea 2 inválida' in a for a in self.avisos), self.avisos)

    def test_con_la_fila_de_ayer_dice_ayer(self):
        self.metricas.write_text(json.dumps(ANTEAYER) + '\n' + json.dumps(AYER) + '\n', encoding='utf-8')
        self.assertIn('+0:20 frente a ayer', self.ejecutar())

    def test_repetir_el_mismo_dia_no_se_compara_consigo_mismo(self):
        hoy = {'fecha': '2026-12-10', 'llegadas_gps_mae_s': 90}       # un --ahora anterior, hoy mismo
        self.metricas.write_text(json.dumps(AYER) + '\n' + json.dumps(hoy) + '\n', encoding='utf-8')
        self.assertIn('+0:20 frente a ayer', self.ejecutar())
        self.assertEqual([f['fecha'] for f in ad.leer_metricas(self.metricas)],
                         ['2026-12-09', '2026-12-10', '2026-12-10'], 'la historia no se reescribe')

    def test_linea_rota_en_medio_se_avisa_y_se_sigue(self):
        self.metricas.write_text('basura\n' + json.dumps(AYER) + '\n\n[1, 2]\n', encoding='utf-8')
        self.assertEqual(ad.leer_metricas(self.metricas), [AYER])
        self.assertEqual(sum('se conserva' in a for a in self.avisos), 2)

    def test_sin_fichero_se_crea(self):
        self.assertNotIn('frente', self.ejecutar())
        self.assertEqual(len(ad.leer_metricas(self.metricas)), 1)

    def test_un_fallo_al_escribir_deja_el_fichero_como_estaba(self):
        original = json.dumps(AYER) + '\n'
        self.metricas.write_text(original, encoding='utf-8')
        with mock.patch.object(ad.os, 'replace', side_effect=OSError('disco lleno')), self.assertRaises(OSError):
            ad.anadir_metrica(self.metricas, {'fecha': '2026-12-09'})
        self.assertEqual(self.metricas.read_text(encoding='utf-8'), original)
        self.assertEqual([f for f in os.listdir(self.carpeta) if f.endswith('.tmp')], [], 'sin temporales sueltos')

    def test_conserva_los_permisos_del_fichero(self):
        self.metricas.write_text(json.dumps(AYER) + '\n', encoding='utf-8')
        self.metricas.chmod(0o640)
        ad.anadir_metrica(self.metricas, {'fecha': '2026-12-10'})
        self.assertEqual(self.metricas.stat().st_mode & 0o777, 0o640)

    def test_dos_ejecuciones_a_la_vez_no_pierden_filas(self):
        def escribir(quien):
            for i in range(25):
                ad.anadir_metrica(self.metricas, {'fecha': '2026-12-10', 'quien': quien, 'i': i})
        hilos = [threading.Thread(target=escribir, args=(q,)) for q in ('servicio', 'manual')]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        filas = ad.leer_metricas(self.metricas)
        self.assertEqual(len(filas), 50)
        self.assertEqual(self.avisos, [])

    def test_anadir_varias_veces_da_un_jsonl_valido(self):
        for dia in ('2026-12-07', '2026-12-08', '2026-12-09'):
            ad.anadir_metrica(self.metricas, {'fecha': dia, 'texto': 'ñ'})
        self.assertEqual([f['fecha'] for f in ad.leer_metricas(self.metricas)],
                         ['2026-12-07', '2026-12-08', '2026-12-09'])
        self.assertEqual(self.avisos, [])


if __name__ == '__main__':
    unittest.main()
