"""«Parado en el mapa» desglosado por causa, línea y hora (#106).

El director ve en la calle buses que se quedan quietos en el mapa mientras el bus de verdad avanza. La medida
anterior solo daba un porcentaje (13 % el 9/12/2026) en el informe; aquí se comprueba que cada paso parado se
atribuye a su causa (cabecera, sin GPS reciente, regla de no retroceder, tope de paradas, final del recorrido o
tiempos de tramo que prevén el bus casi quieto), que llega al panel y que la fila diaria dice cuándo acabó.
"""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from operadores.dbus.backend.prediccion import analisis_diario as ad
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from operadores.dbus.backend.prediccion import panel
from plataforma.red_de_transporte.recorrido import Recorrido

LAT, LON0 = 43.31, -1.99
# ~5 km de recorrido recto, punto cada ~50 m y parada cada ~200 m (P0 … P24)
PUNTOS = [[LAT, LON0 + i * 0.000618] for i in range(101)]
REC = Recorrido(PUNTOS, [(f'P{k}', {'lat': LAT, 'lon': LON0 + k * 4 * 0.000618}) for k in range(25)])
T0 = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)     # 10:00 en hora local


class Pred:
    """Tiempos de tramo a velocidad constante."""
    def __init__(self, m_s):
        self.m_s = m_s

    def tiempo_tramo(self, shape, rec, k, t):
        return (rec.paradas[k + 1][1] - (rec.paradas[k][1] if k >= 0 else 0.0)) / self.m_s, 'prueba'


def viaje(velocidad, cada_s, retraso_s, n, m0=10.0):
    """GPS del bus real (velocidad constante) cada ``cada_s`` s, recibidos ``retraso_s`` s después."""
    return [(T0 + timedelta(seconds=cada_s * i), m0 + velocidad * cada_s * i,
             (None, None, None, None, T0 + timedelta(seconds=cada_s * i + retraso_s))) for i in range(n)]


def evaluar(pred_m_s, situados, horario=None, linea='13'):
    acc = ep.Acumulador()
    ep.evaluar_viaje(acc, Pred(pred_m_s), 'S', REC, horario, situados, linea=linea)
    return acc, ep.desglose_parado(acc)


class TestCausa(unittest.TestCase):
    def causa(self, **cambios):
        base = dict(tau=T0 + timedelta(seconds=100), recibido=T0 + timedelta(seconds=60), salida=T0, t_gps=T0,
                    base=None, crudo=500.0, estimado=500.0, tope=1000.0, final=1400.0)
        return ep.causa_parado(**{**base, **cambios})

    def test_cada_causa(self):
        self.assertEqual(self.causa(), 'estimacion_lenta')
        self.assertEqual(self.causa(salida=T0 + timedelta(seconds=200)), 'cabecera')
        self.assertEqual(self.causa(tau=T0 + timedelta(seconds=60 + ep.RETENER_S + 10)), 'sin_gps_reciente')
        self.assertEqual(self.causa(base=520.0), 'sin_retroceso')
        self.assertEqual(self.causa(estimado=1000.0, crudo=1000.0), 'tope_paradas')
        self.assertEqual(self.causa(estimado=1400.0, tope=1400.0, final=1400.0, crudo=1400.0), 'final_recorrido',
                         'cerca del final el tope es el final del recorrido: no es culpa del tope')

    def test_cabecera_ya_pasada_la_hora_no_cuenta_como_cabecera(self):
        self.assertEqual(self.causa(salida=T0 + timedelta(seconds=90)), 'estimacion_lenta')

    def test_lo_retenido_tras_cuatro_minutos_gana_al_tope(self):
        self.assertEqual(self.causa(tau=T0 + timedelta(seconds=60 + ep.RETENER_S + 10), estimado=1000.0,
                                    crudo=1000.0), 'sin_gps_reciente')


class TestDesglose(unittest.TestCase):
    def comprobar_suma(self, acc, d):
        # El desglose reparte exactamente el «parado en el mapa» de siempre: nada se pierde ni se cuenta dos veces
        p, n = acc.parado[ep.ESTRATEGIA_MAPA]
        self.assertEqual(d['n'], n)
        self.assertAlmostEqual(d['parado'], p / n, places=3)
        self.assertAlmostEqual(sum(d['causas'].values()), d['parado'], places=3)

    def test_tiempos_de_tramo_lentos(self):
        # El bus real va a 3,5 m/s y los tiempos de tramo prevén 0,1 m/s: el mapa lo deja casi quieto
        acc, d = evaluar(0.1, viaje(3.5, 60, 10, 10))
        self.comprobar_suma(acc, d)
        self.assertGreater(d['parado'], 0.9)
        self.assertEqual(max(d['causas'], key=d['causas'].get), 'estimacion_lenta')

    def test_sin_gps_nuevo_en_mas_de_cuatro_minutos(self):
        # GPS cada 290 s: pasados 240 s sin GPS nuevo la estimación se detiene aunque el bus siga
        acc, d = evaluar(3.2, viaje(3.2, 290, 0, 4))
        self.comprobar_suma(acc, d)
        self.assertGreater(d['causas']['sin_gps_reciente'], 0.1)
        self.assertEqual(max(d['causas'], key=d['causas'].get), 'sin_gps_reciente')

    def test_tope_de_paradas(self):
        # GPS que llega 3 min tarde y tiempos de tramo muy rápidos: la estimación se clava en el tope
        acc, d = evaluar(40, viaje(3.5, 60, 180, 10))
        self.comprobar_suma(acc, d)
        self.assertEqual(max(d['causas'], key=d['causas'].get), 'tope_paradas')

    def test_espera_para_no_retroceder(self):
        # Tiempos de tramo el doble de rápidos que el bus: el GPS nuevo queda por detrás de lo dibujado y el bus espera
        acc, d = evaluar(7, viaje(3.5, 60, 5, 10))
        self.comprobar_suma(acc, d)
        self.assertGreater(d['causas']['sin_retroceso'], 0.2)
        self.assertEqual(max(d['causas'], key=d['causas'].get), 'sin_retroceso')

    def test_cabecera(self):
        # En la primera parada, la hora de salida es 2 min después del GPS, pero el bus real ya ha salido
        situados = viaje(3.5, 60, 0, 6)
        acc, d = evaluar(3.5, situados, horario=[T0 + timedelta(seconds=120)])
        self.comprobar_suma(acc, d)
        self.assertGreater(d['causas']['cabecera'], 0)

    @mock.patch.object(ep, 'MIN_PARADO_LINEA', 20)
    def test_por_linea_y_por_hora(self):
        acc, d = evaluar(0.1, viaje(3.5, 60, 10, 10), linea='28')
        self.assertEqual(list(d['por_linea']), ['28'])
        self.assertEqual(d['por_linea']['28']['n'], d['n'])
        self.assertEqual(list(d['por_hora']), ['10'], 'hora local (9:00 UTC son las 10:00 en diciembre)')
        self.assertEqual(d['por_hora']['10']['causas'], d['causas'])
        # una línea con pocos pasos no se desglosa (cifras sin muestra suficiente)
        acc, d = evaluar(0.1, viaje(3.5, 60, 10, 3), linea='5')
        self.assertLess(d['n'], ep.MIN_PARADO_LINEA)
        self.assertEqual(d['por_linea'], {})

    def test_tiempo_dibujado_quieto_con_el_bus_realmente_parado(self):
        # Bus parado de verdad (dos GPS en el mismo sitio) y cabecera: el mapa acierta al dejarlo quieto
        situados = [(T0 + timedelta(seconds=60 * i), 10.0, (None,) * 4 + (T0 + timedelta(seconds=60 * i),))
                    for i in range(4)]
        acc, d = evaluar(3.5, situados, horario=[T0 + timedelta(seconds=600)])
        self.assertEqual(d['n'], 0)
        self.assertIsNone(d['parado'])
        self.assertEqual(d['dibujado_quieto']['realmente_parado'], 1.0)

    @mock.patch.object(ep, 'MIN_PARADO_LINEA', 20)
    def test_informe_y_metricas(self):
        acc, d = evaluar(0.1, viaje(3.5, 60, 10, 10))
        texto = '\n'.join(ep.informe_parado(d))
        self.assertIn('## Parado en el mapa: por qué', texto)
        self.assertIn(ep.NOMBRES_CAUSA['estimacion_lenta'], texto)
        self.assertIn('| 13 |', texto)
        json.dumps(d)                                   # va tal cual a la fila diaria y al panel


class TestPanelYFila(unittest.TestCase):
    PARADO = {'paso_s': 10, 'n': 1000, 'parado': 0.13, 'causas': {c: 0.13 / 6 for c in ep.CAUSAS_PARADO},
              'por_linea': {}, 'por_hora': {}, 'dibujado_quieto': {'n': 10}}

    def test_el_panel_lleva_el_desglose(self):
        llegadas = {'metodos': {}, 'resumen': [], 'fechas': []}
        p = panel.construir(llegadas, {'estrategias': {}, 'parado': self.PARADO}, None, dias=14, generado_utc='x')
        self.assertEqual(p['posicion']['parado'], self.PARADO)

    def test_la_fila_diaria_dice_cuando_empezo_y_cuando_acabo(self):
        # 14/12/2026: «generado_utc» siempre a las 03:30:00 exactas parecía una etiqueta inventada; es el inicio
        # de la pasada (las 04:30 locales del bucle). La fila dice también cuándo acabó y cuánto duró.
        inicio = datetime(2026, 12, 14, 3, 30, tzinfo=timezone.utc)
        fin = inicio + timedelta(seconds=2162)
        llegadas = {'fechas': ['20261213'], 'comparadas': 1, 'carpeta': '/x', 'margen': None, 'resumen': [],
                    'metodos': {'retraso_actual': {'mae_s': 1, 'dentro_2min': 1}, 'dbus': {'mae_s': 1},
                                'tramos': {'mae_s': 1}, 'horario': {'mae_s': 1}}}
        posicion = {'estrategias': {}, 'carpeta': '/y', 'por_linea': {}, 'parado': self.PARADO}
        with tempfile.TemporaryDirectory() as d:
            carpeta = Path(d)
            cambios = {'METRICAS': carpeta / 'm.jsonl', 'RESUMEN': carpeta / 'r.json', 'INFORMES': carpeta / 'i',
                       'CALIBRACION': carpeta / 'c.json', 'CABECERAS': carpeta / 'k.json',
                       'escribir_panel': lambda *a: None, 'mostrar': lambda *a: None}
            with mock.patch.multiple(ad, **cambios), \
                    mock.patch.object(ad.evaluacion, 'ejecutar', lambda **_: llegadas), \
                    mock.patch.object(ad.evaluacion_posicion, 'ejecutar', lambda **_: posicion), \
                    mock.patch.object(ad.evaluacion_pasos, 'ejecutar', lambda **_: None):
                ad.ejecutar(dias=14, conservar=30, ahora=inicio, reloj=lambda: fin)
            fila = json.loads((carpeta / 'm.jsonl').read_text(encoding='utf-8'))
        self.assertEqual(fila['fecha'], '2026-12-14')
        self.assertEqual(fila['generado_utc'], '2026-12-14T03:30:00+00:00')
        self.assertEqual(fila['terminado_utc'], '2026-12-14T04:06:02+00:00')
        self.assertEqual(fila['duracion_s'], 2162)
        self.assertEqual(fila['parado_mapa'], {'n': 1000, 'parado': 0.13, 'causas': self.PARADO['causas']})


if __name__ == '__main__':
    unittest.main()
