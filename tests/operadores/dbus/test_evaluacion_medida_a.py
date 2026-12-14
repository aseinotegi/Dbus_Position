"""Medidas de lo que duele al usuario (orden #264): LL-ANTES y MAPA-DETRÁS, el método de producción en el panel y
los días reservados fuera de su desglose por fecha.

Las pruebas leen, siempre que se puede, lo que ya existía en main (informe, fila diaria, ``escribir_panel``), para
que sobre main fallen por sus aserciones y no solo por un nombre que aún no existe.

LL-ANTES: de las previsiones con 2–10 min restantes según la previsión de producción (C), cuántas veces el bus pasa
más de 60 s antes de la hora prevista. MAPA-DETRÁS: cuántos instantes se dibuja el bus más de 150 m por detrás de
donde está. Definidas en ``docs/modelos/experimentos/README.md`` antes de ver ningún resultado.
"""

import importlib
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from operadores.dbus.backend.prediccion import analisis_diario as ad
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from operadores.dbus.backend.prediccion import panel
from plataforma.red_de_transporte.recorrido import Recorrido

LAT, LON0 = 43.31, -1.99
PUNTOS = [[LAT, LON0 + i * 0.000618] for i in range(101)]               # ~5 km, punto cada ~50 m
REC = Recorrido(PUNTOS, [(f'P{k}', {'lat': LAT, 'lon': LON0 + k * 4 * 0.000618}) for k in range(9)])
OCHO = datetime(2026, 12, 9, 8, 0, tzinfo=ev.LOCAL)                      # miércoles, laborable


class PredLento:
    """Tramos de 120 s cada uno (el doble de lo programado)."""
    def __init__(self, *a):
        pass

    def tiempo_tramo(self, shape, rec, k, t):
        return 120.0, 'prueba'


class TestLlegaAntes(unittest.TestCase):
    """Un único GPS a 50 m pasada P1, exactamente en hora (horario: una parada cada 60 s desde las 08:00). C prevé
    P2…P8 a 45, 105, 165, 225, 285, 345 y 405 s: la población (120–600 s) son P4…P8."""

    def evaluar(self, adelantos):
        return ev.Resultados.resumen_antes(self.resultados(adelantos))   # por la clase: falla limpio en main

    def resultados(self, adelantos):
        t_gps = OCHO + timedelta(seconds=75)
        paradas = [p[1] for p in REC.paradas]
        metros = paradas[1] + 0.25 * (paradas[2] - paradas[1])
        gtfs = SimpleNamespace(
            resumen={'rutas': {'R': {'corto': '13'}},
                     'tiempos': {'T': [(f'P{k}', 8 * 3600 + 60 * k) for k in range(9)]}},
            viaje=lambda trip: {'ruta': 'R', 'shape': 'S'}, recorrido_de_viaje=lambda trip: REC)
        pasos = [(k, f'P{k}', (OCHO + timedelta(seconds=60 * k - adelantos.get(k, 0))).astimezone(timezone.utc))
                 for k in range(2, 9)]
        viajes = {'v': {'trip': 'T', 'fecha': '20261209', 'puntos': []}}
        retrasos = SimpleNamespace(vigente=lambda clave, t: 0)
        situados = [(t_gps.astimezone(timezone.utc), metros, (None, None, None, None, None))]
        with mock.patch.object(ev, 'Predictor', PredLento), \
                mock.patch.object(ev.hist, 'pasos_de_viaje', lambda *a: (None, situados)):
            return ev.evaluar(gtfs, viajes, {'v': pasos}, retrasos, {'20261209': object()})

    def test_el_informe_diario_da_ll_antes_por_metodo(self):
        res = self.resultados({3: 300, 4: 90, 5: 60, 6: 90, 8: -30})
        texto = ev.construir_informe(res, {'desde': 'a', 'hasta': 'b', 'fechas': ['20261209'], 'lineas': 'todas',
                                           'viajes_con_pasos': 1})
        self.assertIn('LL-ANTES', texto)
        seccion = texto[texto.index('LL-ANTES'):]
        self.assertIn('| Horario + retraso medido por GPS | 40.0 % |', seccion)
        self.assertIn('| Modelo de tramos (histórico) | 100.0 % |', seccion)

    def test_cuenta_solo_mas_de_60_s_antes_y_con_2_a_10_min_restantes(self):
        # P3 (105 s, fuera de la población) llega 5 min antes: no cuenta. P4 y P6 llegan 90 s antes (cuentan);
        # P5, 60 s justos (no cuenta); P7 en hora; P8, 30 s tarde
        a = self.evaluar({3: 300, 4: 90, 5: 60, 6: 90, 8: -30})
        self.assertEqual(a['total']['n'], 5)
        self.assertEqual(a['total']['retraso_actual'], 0.4)
        self.assertEqual(a['total']['dbus'], 0.4, 'retraso de Dbus 0: igual que C')
        self.assertEqual(a['total']['tramos'], 1.0, 'misma población; los tramos, el doble de lentos, siempre tarde')
        self.assertEqual((a['umbral_s'], a['restante_s'], a['poblacion']), (60, [120, 600], 'retraso_actual'))
        self.assertEqual(a['linea']['13']['retraso_actual'], 0.4)
        self.assertEqual(a['franja']['07–10']['n'], 5)
        self.assertEqual(a['dia']['L']['n'], 5)

    def test_por_parada_con_minimo_y_peor_primero(self):
        with mock.patch.object(ev, 'MIN_ANTES_PARADA', 1, create=True):
            a = self.evaluar({4: 90, 6: 90})
        self.assertEqual(set(a['parada']), {f'13|P{k}' for k in range(4, 9)})
        self.assertEqual(list(a['parada'])[:2], ['13|P4', '13|P6'])
        self.assertEqual(a['parada']['13|P6']['retraso_actual'], 1.0)
        self.assertEqual(self.evaluar({4: 90})['parada'], {}, 'una sola previsión por parada no se publica')

    def test_informe(self):
        res = ev.Resultados()
        for _ in range(200):
            ev.Resultados.anotar_antes(res, {m: 90 for m in ev.METODOS}, linea='13', franja='07–10', dia='L', parada='13|P4')
        texto = '\n'.join(ev.seccion_antes(ev.Resultados.resumen_antes(res)))
        self.assertIn('LL-ANTES', texto)
        self.assertIn('100.0 %', texto)
        self.assertIn('| Franja (hora de paso prevista por C) | n |', texto)
        self.assertEqual(ev.seccion_antes(ev.Resultados.resumen_antes(ev.Resultados())), [])


class TestDibujadoDetras(unittest.TestCase):
    def evaluar(self, pred_m_s, retraso_s):
        class Pred:
            def tiempo_tramo(self, shape, rec, k, t):
                return 200 / pred_m_s, 'prueba'
        situados = [(OCHO + timedelta(seconds=60 * i), 10 + 210.0 * i,
                     (None,) * 4 + (OCHO + timedelta(seconds=60 * i + retraso_s),)) for i in range(8)]
        acc = ep.Acumulador()
        ep.evaluar_viaje(acc, Pred(), 'S', REC, None, situados, linea='13')
        return ep.resumen_detras(acc)

    def test_el_informe_de_posicion_da_mapa_detras(self):
        class Pred:
            def tiempo_tramo(self, shape, rec, k, t):
                return 400.0, 'prueba'
        situados = [(OCHO + timedelta(seconds=60 * i), 10 + 210.0 * i,
                     (None,) * 4 + (OCHO + timedelta(seconds=60 * i + 180),)) for i in range(8)]
        acc = ep.Acumulador()
        ep.evaluar_viaje(acc, Pred(), 'S', REC, None, situados, linea='13')
        texto = ep.informe(acc, {'desde': 'a', 'hasta': 'b', 'viajes': 1})
        self.assertIn('MAPA-DETRÁS', texto)
        self.assertIn('| Quieto en el último GPS |', texto[texto.index('MAPA-DETRÁS'):])

    def test_tramos_lentos_y_gps_tardio_dejan_el_bus_detras(self):
        d = self.evaluar(0.5, 180)
        self.assertGreater(d['mapa']['frac'], 0.9)
        self.assertEqual(d['estrategias'][ep.ESTRATEGIA_MAPA], d['mapa'])
        self.assertEqual(d['linea']['13'], d['mapa'])
        self.assertEqual(d['franja']['07–10'], d['mapa'])
        self.assertEqual(d['umbral_m'], 150)

    def test_tramos_a_la_velocidad_real_no_lo_dejan_detras(self):
        d = self.evaluar(3.5, 0)
        self.assertEqual(d['mapa']['frac'], 0.0)
        self.assertGreater(d['estrategias']['quieto']['n'], 0)

    def test_por_parada_siguiente_a_la_posicion_real(self):
        with mock.patch.object(ep, 'MIN_DETRAS_PARADA', 1, create=True):
            d = self.evaluar(0.5, 180)
        self.assertTrue(d['parada'])
        self.assertTrue(all(k.startswith('13|P') for k in d['parada']))
        self.assertEqual(sum(b['n'] for b in d['parada'].values()), d['mapa']['n'])
        texto = '\n'.join(ep.informe_detras(d))
        self.assertIn('MAPA-DETRÁS', texto)


class TestFechasOcultas(unittest.TestCase):
    def reservados(self):
        from operadores.dbus.backend.prediccion import evaluacion_reservados
        return evaluacion_reservados

    def test_oculta_desde_el_lunes_de_la_semana_anterior(self):
        fechas = self.reservados().ocultas(date(2026, 12, 23))           # miércoles
        self.assertEqual(min(fechas), '20261214')
        self.assertEqual(max(fechas), '20261223')
        self.assertEqual(len(fechas), 10)
        self.assertEqual(len(self.reservados().ocultas(date(2026, 12, 21))), 8, 'lunes: la semana anterior y hoy')

    def test_lo_ocultado_no_depende_de_ninguna_lista(self):
        # Con una lista de días reservados en un fichero o en el entorno, lo ocultado sería justo esa lista y la
        # diferencia con las fechas de la ventana la revelaría. Lo ocultado sale solo de la fecha de la pasada
        with tempfile.TemporaryDirectory() as d:
            lista = Path(d) / 'dias.json'
            lista.write_text(json.dumps({'reservados': [{'fecha': '2026-12-01', 'tipo': 'L'}]}), encoding='utf-8')
            sin_lista = self.reservados().ocultas(date(2026, 12, 23))
            with mock.patch.dict(os.environ, {'DBUS_RESERVADOS': str(lista)}):
                modulo = importlib.reload(self.reservados())
                con_lista = modulo.ocultas(date(2026, 12, 23))
            importlib.reload(modulo)
        self.assertEqual(con_lista, sin_lista)
        self.assertNotIn('20261201', con_lista)
        self.assertFalse(hasattr(modulo, 'RUTA') or hasattr(modulo, 'cargar'), 'sin modo lista')


FILAS = [{'dimension': 'fecha', 'valor': f, 'metodo': m, 'n': 10, 'mae_s': 70}
         for f in ('20261130', '20261213', '20261214') for m in panel.METODOS]
LLEGADAS = {'metodos': {}, 'resumen': FILAS, 'fechas': ['20261130', '20261213', '20261214'],
            'll_antes': {'total': {'n': 5, 'retraso_actual': 0.4}}}
POSICION = {'estrategias': {}, 'mapa_detras': {'mapa': {'n': 9, 'frac': 0.1}}}


class TestPanel(unittest.TestCase):
    def escribir(self, fecha, entorno=None):
        with tempfile.TemporaryDirectory() as d:
            carpeta = Path(d)
            gtfs = SimpleNamespace(parada=lambda sid: None)
            with mock.patch.multiple(ad, PANEL=carpeta / 'panel.json', SERIE_LINEAS=carpeta / 'lineas.jsonl',
                                     INFORMES=carpeta / 'informes'), \
                    mock.patch.dict(os.environ, entorno or {}), \
                    mock.patch('operadores.dbus.backend.fuentes.cargar_gtfs', lambda *a: gtfs):
                ad.escribir_panel(LLEGADAS, POSICION, None, 14, {'fecha': fecha, 'generado_utc': f'{fecha}T03:30:00+00:00'})
            return json.loads((carpeta / 'panel.json').read_text(encoding='utf-8'))

    def test_metodo_de_produccion_y_medidas_nuevas(self):
        p = self.escribir('2026-12-15')
        self.assertEqual((p.get('metodo_produccion') or {}).get('metodo'), 'retraso_actual')
        self.assertEqual((p.get('metodo_produccion') or {}).get('respaldo'), 'tramos')
        self.assertEqual(p.get('ll_antes'), LLEGADAS['ll_antes'])
        self.assertEqual(p['posicion'].get('detras'), POSICION['mapa_detras'])

    def test_el_desglose_por_fecha_oculta_los_dias_recientes_por_regla(self):
        # Pasada del martes 15/12: se ocultan del lunes 7/12 en adelante, haya o no días reservados entre ellos
        p = self.escribir('2026-12-15')
        self.assertEqual(list(p['desgloses']['fecha']), ['20261130'])
        self.assertEqual((p.get('fechas_ocultas') or {}).get('n'), 2)
        # Lo ocultado no cambia con una lista de reservados en el entorno
        self.assertEqual(self.escribir('2026-12-15', {'DBUS_RESERVADOS': '/tmp/no-se-usa.json'})['desgloses'],
                         p['desgloses'])
        # Dos semanas después, los mismos días ya se ven
        self.assertEqual(list(self.escribir('2026-12-28')['desgloses']['fecha']),
                         ['20261130', '20261213', '20261214'])


class TestFilaDiaria(unittest.TestCase):
    def test_la_fila_lleva_ll_antes_y_mapa_detras(self):
        llegadas = {'fechas': [], 'comparadas': 1, 'carpeta': '/x', 'margen': None, 'resumen': [],
                    'metodos': {'retraso_actual': {'mae_s': 1, 'dentro_2min': 1}, 'dbus': {'mae_s': 1},
                                'tramos': {'mae_s': 1}, 'horario': {'mae_s': 1}},
                    'll_antes': {'total': {'n': 5, 'retraso_actual': 0.4, 'tramos': 1.0, 'dbus': 0.4,
                                           'horario': 0.4}}}
        posicion = {'estrategias': {}, 'carpeta': '/y', 'por_linea': {},
                    'mapa_detras': {'estrategias': {ep.ESTRATEGIA_MAPA: {'n': 9, 'frac': 0.1}}}}
        with tempfile.TemporaryDirectory() as d:
            carpeta = Path(d)
            with mock.patch.multiple(ad, METRICAS=carpeta / 'm.jsonl', RESUMEN=carpeta / 'r.json',
                                     INFORMES=carpeta / 'i', CALIBRACION=carpeta / 'c.json',
                                     CABECERAS=carpeta / 'k.json', escribir_panel=lambda *a: None,
                                     mostrar=lambda *a: None), \
                    mock.patch.object(ad.evaluacion, 'ejecutar', lambda **_: llegadas), \
                    mock.patch.object(ad.evaluacion_posicion, 'ejecutar', lambda **_: posicion), \
                    mock.patch.object(ad.evaluacion_pasos, 'ejecutar', lambda **_: None):
                ad.ejecutar(dias=14, conservar=30, ahora=datetime(2026, 12, 15, 3, 30, tzinfo=timezone.utc))
            fila = json.loads((carpeta / 'm.jsonl').read_text(encoding='utf-8'))
        self.assertEqual(fila.get('ll_antes'), {'n': 5, 'retraso_actual': 0.4, 'tramos': 1.0, 'dbus': 0.4,
                                            'horario': 0.4})
        self.assertEqual(fila.get('mapa_detras'), {ep.ESTRATEGIA_MAPA: {'n': 9, 'frac': 0.1}})


if __name__ == '__main__':
    unittest.main()
