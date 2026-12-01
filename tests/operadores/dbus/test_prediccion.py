"""Tests del histórico y la predicción con un recorrido sintético (sin red ni GTFS real)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))

from plataforma.ingesta.moveuskadi import iso  # noqa: E402
from operadores.dbus.backend.historico import pasos_por_parada as hist  # noqa: E402
from operadores.dbus.backend.historico.almacen import Almacen  # noqa: E402
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor  # noqa: E402
from plataforma.red_de_transporte.recorrido import Recorrido  # noqa: E402

# Recorrido recto hacia el este de ~2 km con 5 paradas cada ~500 m
LAT, LON0 = 43.31, -1.99
PUNTOS = [[LAT, LON0 + i * 0.000618] for i in range(33)]          # ~50 m entre puntos
PARADAS = {f'P{k}': {'nombre': f'Parada {k}', 'lat': LAT, 'lon': LON0 + k * 10 * 0.000618} for k in range(4)}
T0 = datetime(2026, 11, 23, 8, 0, tzinfo=timezone.utc)   # lunes


class GtfsFalso:
    disponible = True

    def __init__(self, tiempos=None):
        self._rec = Recorrido(PUNTOS, [(s, PARADAS[s]) for s in sorted(PARADAS)])
        self._tiempos = tiempos

    def viaje(self, trip):
        return {'ruta': '99', 'destino': 'Este', 'sentido': '0', 'shape': 'S1', 'servicio': 'X'} if trip else None

    def recorrido(self, shape):
        return self._rec if shape == 'S1' else None

    def recorrido_de_viaje(self, trip):
        return self._rec if trip else None

    def trazado(self, shape):
        return {'puntos': PUNTOS, 'paradas': sorted(PARADAS), 'tiempos': self._tiempos} if shape == 'S1' else None


class TestRecorrido(unittest.TestCase):
    def test_paradas_y_punto_en(self):
        rec = GtfsFalso()._rec
        self.assertEqual([s for s, _ in rec.paradas], ['P0', 'P1', 'P2', 'P3'])
        self.assertAlmostEqual(rec.paradas[1][1], 500, delta=10)
        la, lo = rec.punto_en(rec.paradas[2][1])
        self.assertAlmostEqual(lo, PARADAS['P2']['lon'], places=5)
        self.assertEqual(rec.tramo_de(rec.paradas[1][1] + 10), 1)
        _m, rumbo, _d = rec.situar(LAT, LON0 + 0.003)
        self.assertAlmostEqual(rumbo, 90, delta=2)                      # hacia el este


class TestPredictor(unittest.TestCase):
    def test_horario_y_velocidad(self):
        g = GtfsFalso(tiempos=[0, 100, 200, 300])                      # 100 s por tramo de ~500 m
        p = Predictor(g)
        rec = g._rec
        seg, fuente = p.tiempo_tramo('S1', rec, 1, T0)
        self.assertEqual((seg, fuente), (100.0, 'horario'))
        m, _ = p.avanzar('S1', rec, rec.paradas[0][1], T0, 150)       # 1,5 tramos
        self.assertAlmostEqual(m, rec.paradas[0][1] + 750, delta=15)
        eta, _ = p.eta('S1', rec, rec.paradas[0][1], T0, rec.paradas[3][1])
        self.assertAlmostEqual(eta, 300, delta=2)
        p2 = Predictor(GtfsFalso(tiempos=None))
        self.assertEqual(p2.tiempo_tramo('S1', rec, 1, T0)[1], 'velocidad media')

    def test_factor_de_trafico_y_tope(self):
        g = GtfsFalso(tiempos=[0, 100, 200, 300])
        p = Predictor(g)
        rec = g._rec
        inicio = rec.paradas[0][1]
        normal, _ = p.avanzar('S1', rec, inicio, T0, 100)
        lento, _ = p.avanzar('S1', rec, inicio, T0, 100, factor=2.0)       # atasco: va a la mitad
        self.assertAlmostEqual(lento - inicio, (normal - inicio) / 2, delta=10)
        eta_lento, _ = p.eta('S1', rec, inicio, T0, rec.paradas[2][1], factor=1.5)
        self.assertAlmostEqual(eta_lento, 300, delta=3)
        tope = rec.paradas[1][1]
        m, _ = p.avanzar('S1', rec, inicio, T0, 1000, limite_m=tope)       # nunca pasa del límite
        self.assertAlmostEqual(m, tope, delta=1)

    def test_historico_prioriza_franja(self):
        g = GtfsFalso(tiempos=[0, 100, 200, 300])
        modelo = {'version': hist.VERSION_MODELO,      # tramo P1→P2 (índice 1), por par de paradas
                  'tramos': {'S1': {'P1>P2': {'L|09': [240.0, 200, 260, 10], '*': [150.0, 120, 180, 30]}}}}
        p = Predictor(g, modelo)
        local = T0.replace(hour=9)
        self.assertEqual(p.tiempo_tramo('S1', g._rec, 1, local), (240.0, 'histórico'))
        self.assertEqual(p.tiempo_tramo('S1', g._rec, 1, T0.replace(hour=15)), (150.0, 'histórico'))
        self.assertEqual(p.tiempo_tramo('S1', g._rec, 2, local)[1], 'horario')


class TestHistorico(unittest.TestCase):
    def test_almacen_pasos_y_modelo(self):
        tmp = Path(tempfile.mkdtemp())
        alm = Almacen(tmp / 'h.sqlite')
        g = GtfsFalso(tiempos=[0, 100, 200, 300])
        rec = g._rec
        # 3 viajes que avanzan a 5 m/s con GPS cada 120 s
        for n in range(3):
            filas = []
            for k in range(6):
                t = T0 + timedelta(minutes=30 * n, seconds=120 * k)
                lat, lon = rec.punto_en(min(rec.largo, 600 * k))
                filas.append(('V1', iso(t), iso(t), '99', f'T{n}', None, lat, lon, None, None, None))
            self.assertEqual(alm.guardar_posiciones('GTFS-RT', filas), 6)
            self.assertEqual(alm.guardar_posiciones('GTFS-RT', filas), 0)     # sin duplicados
        con = alm.lector()
        viajes = hist.cargar_viajes(con)
        self.assertEqual(len(viajes), 3)
        pasos, _ = hist.pasos_de_viaje(g, 'T0', viajes['T0']['puntos'])
        self.assertEqual([p[1] for p in pasos], ['P0', 'P1', 'P2', 'P3'])
        # a 5 m/s, el paso por P1 (~500 m) es ~100 s después de salir
        self.assertAlmostEqual((pasos[1][2] - pasos[0][2]).total_seconds(), 100, delta=3)
        modelo, _ = hist.construir(con, g, dias=10000, ahora=T0 + timedelta(days=1))
        self.assertEqual(modelo['viajes'], 3)
        fila = modelo['tramos']['S1']['P0>P1']['*']
        self.assertEqual(fila[3], 3)
        self.assertAlmostEqual(fila[0], 100, delta=3)
        con.close()
        alm.con.close()

    def test_retrasos_solo_cambios(self):
        alm = Almacen(Path(tempfile.mkdtemp()) / 'h.sqlite')
        self.assertEqual(alm.guardar_retrasos('t1', {'A': {'retraso_s': 0, 'parada': '1'}}), 1)
        self.assertEqual(alm.guardar_retrasos('t2', {'A': {'retraso_s': 0, 'parada': '1'}}), 0)
        self.assertEqual(alm.guardar_retrasos('t3', {'A': {'retraso_s': 60, 'parada': '1'}}), 1)
        alm.con.close()


if __name__ == '__main__':
    unittest.main()
