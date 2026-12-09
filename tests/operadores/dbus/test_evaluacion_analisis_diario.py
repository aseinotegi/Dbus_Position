"""Análisis diario (``prediccion.analisis_diario``): una línea rota en ``metricas_diarias.jsonl`` no lo para.

Antes, si la última línea quedaba cortada (apagón a mitad del append), ``json.loads`` fallaba cada noche y panel,
serie y resumen se quedaban parados con el latido sano (Q24.3, #96).
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from operadores.dbus.backend.prediccion import analisis_diario as ad

LLEGADAS = {'fechas': ['20261207', '20261208'], 'comparadas': 1000, 'carpeta': '/x/llegadas', 'margen': None,
            'resumen': [],
            'metodos': {'retraso_actual': {'mae_s': 100, 'dentro_2min': .8}, 'dbus': {'mae_s': 180},
                        'tramos': {'mae_s': 98}, 'horario': {'mae_s': 160}}}
POSICION = {'estrategias': {}, 'carpeta': '/x/posicion', 'por_linea': {}}
AYER = {'fecha': '2026-12-08', 'llegadas_gps_mae_s': 80}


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

    def lineas(self):
        return self.metricas.read_bytes().decode('utf-8').split('\n')

    def test_ultima_linea_cortada_no_para_el_analisis_ni_se_borra(self):
        cortada = '{"fecha": "2026-12-09", "llegadas_gps_m'
        original = json.dumps(AYER) + '\n' + cortada
        self.metricas.write_text(original, encoding='utf-8')
        ad.ejecutar(dias=14, conservar=30)
        texto = self.metricas.read_text(encoding='utf-8')
        self.assertTrue(texto.startswith(original), 'la historia, también la línea rota, se conserva tal cual')
        lineas = texto.split('\n')
        self.assertEqual(lineas[1], cortada, 'la fila nueva no se pega a la línea cortada')
        self.assertEqual(json.loads(lineas[2])['llegadas_gps_mae_s'], 100)
        self.assertEqual(lineas[3], '', 'acaba en salto de línea')
        # el resumen se escribe y compara con la última fila válida (80 s → 100 s)
        self.assertIn('+0:20 frente a ayer', json.loads(self.resumen.read_text(encoding='utf-8'))['texto'])
        self.assertTrue(any('línea 2 inválida' in a for a in self.avisos), self.avisos)

    def test_linea_rota_en_medio_se_avisa_y_se_sigue(self):
        self.metricas.write_text('basura\n' + json.dumps(AYER) + '\n\n[1, 2]\n', encoding='utf-8')
        self.assertEqual(ad.leer_metricas(self.metricas), [AYER])
        self.assertEqual(sum('se conserva' in a for a in self.avisos), 2)

    def test_sin_fichero_se_crea(self):
        ad.ejecutar(dias=14, conservar=30)
        self.assertEqual(len(ad.leer_metricas(self.metricas)), 1)
        self.assertNotIn('frente a ayer', json.loads(self.resumen.read_text(encoding='utf-8'))['texto'])

    def test_un_fallo_al_escribir_deja_el_fichero_como_estaba(self):
        original = json.dumps(AYER) + '\n'
        self.metricas.write_text(original, encoding='utf-8')
        with mock.patch.object(ad.os, 'replace', side_effect=OSError('disco lleno')):
            with self.assertRaises(OSError):
                ad.anadir_metrica(self.metricas, {'fecha': '2026-12-09'})
        self.assertEqual(self.metricas.read_text(encoding='utf-8'), original)
        self.assertEqual(sorted(os.listdir(self.carpeta)), ['metricas_diarias.jsonl'], 'sin temporales sueltos')

    def test_anadir_varias_veces_da_un_jsonl_valido(self):
        for dia in ('2026-12-07', '2026-12-08', '2026-12-09'):
            ad.anadir_metrica(self.metricas, {'fecha': dia, 'texto': 'ñ'})
        self.assertEqual([f['fecha'] for f in ad.leer_metricas(self.metricas)],
                         ['2026-12-07', '2026-12-08', '2026-12-09'])
        self.assertEqual(self.avisos, [])


if __name__ == '__main__':
    unittest.main()
