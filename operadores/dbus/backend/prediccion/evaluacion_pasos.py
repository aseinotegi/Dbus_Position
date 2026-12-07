"""¿Cuándo dice cada criterio que un bus «ha pasado» por una parada, y cuántas veces se adelanta? (7/12/2026)

Para cada paso real de un bus de Dbus por una parada (interpolado entre el GPS anterior y el posterior), el momento
en que cada criterio lo daría por pasado, con solo lo recibido hasta entonces:

- ``letrero``: llega un GPS más allá de la parada (lo que hace el letrero desde la v0.59.0: hasta entonces,
  «Pasando»);
- ``hora_60``: nuestra hora prevista (horario + retraso del último GPS) + 60 s (el letrero hasta la v0.58.2);
- ``mapa``: el bus dibujado (avance por tramos, tope de 2 paradas, retención) cruza la parada;
- ``dbus``: la hora prevista por Dbus (horario + su retraso publicado) + 60 s.

Diferencia = momento del «ha pasado» − paso real; negativa = antes de que pase (el error grave). La hora real tiene
±30 s de incertidumbre (interpolación entre GPS ~2 min): «antes» cuenta desde 30 s.

  python -m operadores.dbus evaluar-pasos --dias 8
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from operadores.dbus.backend.fuentes import cargar_gtfs
from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico import postgres as pg
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor
from plataforma.comun.config import DATOS

CRITERIOS = ('letrero', 'hora_60', 'mapa', 'dbus')
PASO_S = 10
CONFIRMA_M = 10
ANTES_S = 30


class Histograma:
    """Diferencias en segundos (−3600…3600) por segundo: con cientos de miles de pasos, sin listas en memoria."""

    def __init__(self):
        self.c = defaultdict(int)
        self.n = 0

    def add(self, x):
        self.c[max(-3600, min(3600, int(round(x))))] += 1
        self.n += 1

    def q(self, p):
        obj, acum = p * (self.n - 1), 0
        for k in sorted(self.c):
            acum += self.c[k]
            if acum > obj:
                return k
        return None

    def frac(self, cond):
        return round(sum(v for k, v in self.c.items() if cond(k)) / self.n, 4) if self.n else None

    def resumen(self):
        return {'n': self.n, 'antes_30s': self.frac(lambda k: k < -ANTES_S), 'antes_2min': self.frac(lambda k: k < -120),
                'mediana_s': self.q(.5), 'p90_s': self.q(.9)}


def dibujo_del_viaje(pred, shape, rec, hor, puntos):
    """[(instante, metros)] del bus dibujado cada PASO_S, como evaluar-posicion (desde la hora GPS, sin retroceder)."""
    salida_lista, visto = [], 0.0
    for i, (t_gps, m0, recibido) in enumerate(puntos):
        sig = puntos[i + 1][2] if i + 1 < len(puntos) else recibido + timedelta(seconds=ep.MAX_ESPERA_S)
        if sig <= recibido:
            continue
        salida = max(t_gps, hor[0]) if m0 <= rec.paradas[0][1] + ev.CABECERA_M else t_gps
        curva = ep.curva_avance(pred, shape, rec, m0, salida)
        if salida > t_gps:
            curva.insert(0, (t_gps, m0))
        tope2 = ep.paradas_delante(rec, m0, 2)
        tau, fin = recibido, min(sig, recibido + timedelta(seconds=ep.MAX_ESPERA_S))
        while tau < fin:
            ref = recibido + timedelta(seconds=min((tau - recibido).total_seconds(), ep.RETENER_S))
            visto = max(visto, max(m0, min(tope2, ep.en(curva, ref))))
            salida_lista.append((tau, visto))
            tau += timedelta(seconds=PASO_S)
    return salida_lista


def medir_viaje(h, clave, v, ps, gtfs, pred, retrasos):
    info = gtfs.viaje(v['trip'])
    rec = gtfs.recorrido_de_viaje(v['trip'])
    hor = ev.horario_del_viaje(gtfs, v['trip'], v['fecha'], rec) if info and rec else None
    if not hor:
        return
    _p, situados = hist.pasos_de_viaje(gtfs, v['trip'], v['puntos'])
    puntos = [(t, m, p[4] if len(p) > 4 and p[4] else t) for t, m, p in situados]
    if len(puntos) < 3:
        return
    dibujo = dibujo_del_viaje(pred, info['shape'], rec, hor, puntos)
    for idx, _sid, t_real in ps:
        if idx == 0:
            continue                                  # la cabecera: sale a su hora, no «pasa»
        d = rec.paradas[idx][1]
        conf = next((r for t, m, r in puntos if m > d + CONFIRMA_M), None)
        if conf is None:
            continue
        h['letrero'].add((conf - t_real).total_seconds())
        dec = None
        antes = [(t, m, r) for t, m, r in puntos if m <= d and r < conf]
        for j, (t, m, r) in enumerate(antes):
            hasta_r = antes[j + 1][2] if j + 1 < len(antes) else conf
            cand = max(r, hor[idx] + (t - ev.hora_programada_en(hor, rec, m)) + timedelta(seconds=60))
            if cand < hasta_r:
                dec = cand
                break
        h['hora_60'].add(((dec or conf) - t_real).total_seconds())
        dec_b = next((tau for tau, x in dibujo if x >= d), conf)
        h['mapa'].add((min(dec_b, conf) - t_real).total_seconds())
        tau = t_real - timedelta(minutes=15)
        while tau < t_real + timedelta(minutes=30):
            if hor[idx] + timedelta(seconds=(retrasos.vigente(clave, tau) or 0) + 60) < tau:
                h['dbus'].add((tau - t_real).total_seconds())
                break
            tau += timedelta(seconds=PASO_S)


def ejecutar(dias=8, dsn=None, mostrar=print):
    """{criterio: {n, antes_30s, antes_2min, mediana_s, p90_s}} con los últimos ``dias``."""
    hasta = datetime.now(timezone.utc)
    desde = hasta - timedelta(days=dias)
    gtfs = cargar_gtfs(DATOS)
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
        retrasos = pg.cargar_retrasos(con, desde, hasta)
    pasos = hist.calcular_pasos(gtfs, viajes)
    mostrar(f'Pasos por parada: {len(pasos)} viajes; modelos por día…')
    modelos = {f: Predictor(gtfs, m) for f, m in ev.modelos_validacion_cruzada(gtfs, viajes, pasos).items()}
    h = {c: Histograma() for c in CRITERIOS}
    for clave, ps in pasos.items():
        v = viajes[clave]
        pred = modelos.get(v['fecha'])
        if pred is not None:
            medir_viaje(h, clave, v, ps, gtfs, pred, retrasos)
    return {c: h[c].resumen() for c in CRITERIOS if h[c].n}


def main():
    import argparse
    import json
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dias', type=int, default=8)
    ap.add_argument('--dsn')
    args = ap.parse_args()
    print(json.dumps(ejecutar(args.dias, args.dsn, mostrar=lambda t: print(t, flush=True)), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
