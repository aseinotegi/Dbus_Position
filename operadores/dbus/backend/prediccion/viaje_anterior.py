"""Retraso heredado del viaje anterior del mismo coche (para los viajes que aún no han salido).

Un viaje que todavía no ha empezado no tiene GPS propio: hasta ahora solo tenía la hora programada. Pero el autobús
que lo hará suele estar ya circulando en el viaje anterior. Si ese viaje va tarde, el siguiente saldrá tarde salvo
que el tiempo de espera en la cabecera lo absorba:

    retraso_salida = max(0, retraso_del_anterior − (colchón − vuelta_mínima))

``colchón`` es lo que el horario deja entre la llegada programada del anterior y la salida del siguiente;
``vuelta_mínima``, lo que el bus necesita como mínimo en la cabecera antes de volver a salir.

**Qué viaje hace después cada coche.** El GTFS de Dbus no trae ``block_id``, pero el ``trip_id`` (20 cifras) lo
codifica: ``SSSS RRRR CCCC HHMM SS VV`` = servicio, ruta, **coche**, hora de salida, sentido y variante. Los viajes
de un mismo servicio, ruta y coche, ordenados por hora, son la secuencia de ese autobús: en el GTFS del 27/11/2026 el
98 % de los pares consecutivos empieza en la parada donde terminó el anterior. Solo se encadenan esos pares.

Uso:  python -m operadores.dbus evaluar-viaje-anterior --dias 7
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.prediccion import evaluacion as ev

FORMATO_TRIP = re.compile(r'^\d{20}$')
MAX_COLCHON_S = 3600        # con más espera, el coche puede haber ido a cocheras: no se encadena
VUELTA_MIN_S = 60           # elegido con la evaluación del 1/12/2026 (ver docs/modelos/02-prevision-de-llegada.md)
SITUACION = 'viaje siguiente'   # situación con la que se calibra su margen de confianza
VUELTAS_EVALUADAS = (0, 60, 120, 180, 300)
COLCHONES = ((0, 2), (2, 5), (5, 10), (10, 20), (20, 61))
RETRASOS_ANTERIOR = ((-99, 1, '< 1 min'), (1, 3, '1–3 min'), (3, 6, '3–6 min'), (6, 999, '≥ 6 min'))


def coche(trip_id, servicio, ruta):
    """(servicio, ruta, coche) de un viaje de Dbus, o None si el trip_id no sigue el formato conocido."""
    if not trip_id or not FORMATO_TRIP.match(trip_id):
        return None
    return servicio, ruta, trip_id[8:12]


class Cadena:
    """Viaje anterior y siguiente de cada coche según el horario (``gtfs.resumen``: 'viajes' y 'tiempos')."""

    def __init__(self, gtfs, max_colchon_s=MAX_COLCHON_S):
        tiempos = gtfs.resumen.get('tiempos', {})
        grupos = defaultdict(list)
        for trip, v in gtfs.resumen.get('viajes', {}).items():
            t = tiempos.get(trip)
            clave = coche(trip, v[4] if len(v) > 4 else '', v[0])
            if t and len(t) >= 2 and clave:
                grupos[clave].append((t[0][1], t[-1][1], t[0][0], t[-1][0], trip))
        self.anterior = {}
        self.siguiente = {}
        self.colchon = {}            # trip siguiente -> segundos programados de espera en cabecera
        for lista in grupos.values():
            lista.sort()
            for a, b in zip(lista, lista[1:]):
                colchon = b[0] - a[1]
                if 0 <= colchon <= max_colchon_s and a[3] == b[2]:
                    self.anterior[b[4]] = a[4]
                    self.siguiente[a[4]] = b[4]
                    self.colchon[b[4]] = colchon


def retraso_heredado(retraso_anterior_s, colchon_s, vuelta_min_s=VUELTA_MIN_S):
    """Retraso con el que saldrá el viaje siguiente (s, nunca negativo: no sale antes de su hora)."""
    return max(0.0, retraso_anterior_s - max(0.0, colchon_s - vuelta_min_s))


def prever_siguiente(gtfs, cadena, trip_anterior, fecha, retraso_anterior_s, vuelta_min_s=VUELTA_MIN_S,
                     cabeceras=None):
    """(trip, retraso_s, horario_utc, recorrido) del viaje siguiente del mismo coche, o None.

    ``retraso_anterior_s`` es el retraso actual del viaje en curso, medido por GPS (regla de cabecera incluida).
    Con ``cabeceras`` (tabla de ``cabeceras.py``) se usa la espera aprendida en esa línea y cabecera; sin ella, la
    regla fija con ``vuelta_min_s``.
    """
    trip = cadena.siguiente.get(trip_anterior)
    info = gtfs.viaje(trip) if trip else None
    rec = gtfs.recorrido_de_viaje(trip) if info and info.get('shape') else None
    horario = ev.horario_del_viaje(gtfs, trip, fecha, rec) if rec else None
    if not horario:
        return None
    if cabeceras:
        from operadores.dbus.backend.prediccion import cabeceras as cab
        linea = gtfs.resumen.get('rutas', {}).get(info['ruta'], {}).get('corto', info['ruta'])
        retraso = cab.retraso_salida(cabeceras, linea, rec.paradas[0][0], retraso_anterior_s, cadena.colchon[trip])
    else:
        retraso = retraso_heredado(retraso_anterior_s, cadena.colchon[trip], vuelta_min_s)
    return trip, retraso, horario, rec


# ---------------------------------------------------------------------------------------------- evaluación
def cubo(valor, cubos, formato='{a}–{b} min'):
    for c in cubos:
        a, b = c[0], c[1]
        if a <= valor < b:
            return c[2] if len(c) > 2 else formato.format(a=a, b=b)
    return None


def evaluar(gtfs, viajes, pasos_por_viaje, retrasos, cadena, vueltas=VUELTAS_EVALUADAS, calibrador=None,
            tablas_cabeceras=None):
    """Errores (previsto − real) en las paradas del viaje SIGUIENTE, previstas con cada GPS del anterior.

    Métodos: ``horario`` (lo que hoy publica el feed para un viaje sin salir: nada, es decir, el horario),
    ``anterior_<v>`` (retraso heredado con vuelta mínima v s) y ``dbus`` (lo que Dbus publicaba para ese viaje en
    ese momento, solo donde publicaba algo). Se usan solo las posiciones recibidas antes de que el viaje siguiente
    pasara por su primera parada observada, y paradas a ≤ 60 min. Con ``calibrador`` se anotan los errores de
    la vuelta elegida (``VUELTA_MIN_S``) en la situación ``viaje siguiente`` para su margen de confianza.
    """
    res = ev.Resultados()
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    for clave_a, v_a in viajes.items():
        trip_b = cadena.siguiente.get(v_a['trip'])
        clave_b = f"{trip_b}|{v_a['fecha']}"
        if not trip_b or clave_b not in pasos_por_viaje:
            continue
        info_a, info_b = gtfs.viaje(v_a['trip']), gtfs.viaje(trip_b)
        rec_a = gtfs.recorrido_de_viaje(v_a['trip']) if info_a else None
        rec_b = gtfs.recorrido_de_viaje(trip_b) if info_b else None
        hor_a = ev.horario_del_viaje(gtfs, v_a['trip'], v_a['fecha'], rec_a) if rec_a else None
        hor_b = ev.horario_del_viaje(gtfs, trip_b, v_a['fecha'], rec_b) if rec_b else None
        if not (hor_a and hor_b):
            res.contadores['pares_sin_horario'] += 1
            continue
        res.contadores['pares'] += 1
        v_b = viajes.get(clave_b)
        vehiculo = 'desconocido'
        if v_b and v_b.get('vehiculo') and v_a.get('vehiculo'):
            vehiculo = 'mismo' if v_a['vehiculo'] == v_b['vehiculo'] else 'otro'
            res.contadores[f'pares_vehiculo_{vehiculo}'] += 1
        observado = {idx: t for idx, _sid, t in pasos_por_viaje[clave_b]}
        salida_real_b = observado[min(observado)]
        colchon = (hor_b[0] - hor_a[-1]).total_seconds()
        linea = nombre_linea.get(info_b['ruta'], info_b['ruta'])
        _, situados = hist.pasos_de_viaje(gtfs, v_a['trip'], v_a['puntos'])
        for t_gps, metros, punto in situados:
            emitida = punto[4] if len(punto) > 4 and punto[4] else t_gps
            if emitida >= salida_real_b:
                break
            retraso_a = (t_gps - ev.hora_programada_en(hor_a, rec_a, metros)).total_seconds()
            if metros <= rec_a.paradas[0][1] + ev.CABECERA_M:
                retraso_a = max(0.0, retraso_a)
            dbus = retrasos.vigente(clave_b, emitida)
            dims = {'colchon': cubo(colchon / 60, COLCHONES),
                    'retraso_anterior': cubo(retraso_a / 60, RETRASOS_ANTERIOR),
                    'linea': linea, 'fecha': v_a['fecha'], 'vehiculo': vehiculo}
            for idx, t_real in observado.items():
                horizonte = (t_real - emitida).total_seconds()
                if horizonte <= 0 or horizonte > ev.MAX_HORIZONTE_S:
                    continue
                res.contadores['previsiones'] += 1
                dims['horizonte'] = ev.cubo_horizonte(horizonte)
                prog = hor_b[idx]
                res.anotar('horario', (prog - t_real).total_seconds(), **dims)
                for vuelta in vueltas:
                    previsto = prog + timedelta(seconds=retraso_heredado(retraso_a, colchon, vuelta))
                    res.anotar(f'anterior_{vuelta}', (previsto - t_real).total_seconds(), **dims)
                if tablas_cabeceras is not None:
                    # Espera aprendida, ajustada sin el día evaluado (``tablas_cabeceras[fecha]``)
                    from operadores.dbus.backend.prediccion import cabeceras as cab
                    previsto = prog + timedelta(seconds=cab.retraso_salida(
                        tablas_cabeceras.get(v_a['fecha']), linea, rec_b.paradas[0][0], retraso_a, colchon))
                    res.anotar('cabeceras', (previsto - t_real).total_seconds(), **dims)
                else:
                    previsto = prog + timedelta(seconds=retraso_heredado(retraso_a, colchon, VUELTA_MIN_S))
                if calibrador is not None:
                    calibrador.anotar(v_a['fecha'], SITUACION, linea, (previsto - emitida).total_seconds() / 60,
                                      (previsto - t_real).total_seconds())
                if dbus is not None:
                    res.contadores['con_dbus'] += 1
                    res.anotar('dbus', (prog + timedelta(seconds=dbus) - t_real).total_seconds(), **dims)
                    res.anotar('horario_donde_dbus', (prog - t_real).total_seconds(), **dims)
                    res.anotar('anterior_donde_dbus', (prog + timedelta(seconds=retraso_heredado(
                        retraso_a, colchon, VUELTA_MIN_S)) - t_real).total_seconds(), **dims)
    return res


def informe(res, vueltas=VUELTAS_EVALUADAS):
    metodos = ['horario'] + [f'anterior_{v}' for v in vueltas]
    l = ['# Retraso heredado del viaje anterior · Dbus', '',
         ev.tabla(['Dato', 'Valor'], [[k, v] for k, v in sorted(res.contadores.items())]), '',
         'Error medio absoluto (m:ss) y % a ≤ 1 min de las paradas del viaje siguiente, previstas con cada GPS del '
         'anterior. `anterior_v`: vuelta mínima en cabecera de v s.', '']

    def fila(dim, valor, ms):
        celdas = [res.metricas(dim, valor, m) for m in ms]
        if not celdas[0]:
            return None
        return [valor or 'total', celdas[0]['n']] + [
            f"{ev.mmss(c['mae_s'])} ({ev.pct(c['dentro_1min'])}) sesgo {ev.mmss(c['sesgo_mediano_s'])}"
            if c else '—' for c in celdas]

    for dim, orden in (('total', ['']), ('horizonte', [f'{a}–{b} min' for a, b in ev.HORIZONTES]),
                       ('colchon', [f'{a}–{b} min' for a, b in COLCHONES]),
                       ('retraso_anterior', [c[2] for c in RETRASOS_ANTERIOR]),
                       ('vehiculo', ['mismo', 'otro', 'desconocido'])):
        filas = [f for v in orden if (f := fila(dim, v, metodos))]
        l += [f'## {dim}', '', ev.tabla([dim, 'n'] + metodos, filas), '']
    filas = [f for f in [fila('total', '', ['horario_donde_dbus', 'dbus', 'anterior_donde_dbus'])] if f]
    l += ['## Frente a Dbus (solo donde Dbus publicaba retraso del viaje siguiente)', '',
          ev.tabla(['', 'n', 'horario', 'dbus', f'anterior_{VUELTA_MIN_S}'], filas) if filas else 'Sin datos.', '']
    filas = [f for v in res.valores('linea') if (f := fila('linea', v, ['horario', f'anterior_{VUELTA_MIN_S}']))
             and f[1] >= 300]
    l += ['## Por línea (≥ 300 previsiones)', '', ev.tabla(['línea', 'n', 'horario', f'anterior_{VUELTA_MIN_S}'], filas)]
    return '\n'.join(l)


def ejecutar(dias=7, hasta=None, dsn=None, mostrar=print):
    from operadores.dbus.backend.fuentes import cargar_gtfs
    from operadores.dbus.backend.historico import postgres as pg
    from plataforma.comun.config import DATOS
    hasta = hasta or datetime.now(timezone.utc)
    desde = hasta - timedelta(days=dias)
    gtfs = cargar_gtfs(DATOS)
    if not gtfs.disponible:
        raise RuntimeError(gtfs.mensaje)
    cadena = Cadena(gtfs)
    mostrar(f'{len(cadena.siguiente)} pares de viajes encadenados por coche. Leyendo PostgreSQL…')
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
        retrasos = pg.cargar_retrasos(con, desde, hasta)
    mostrar(f'{len(viajes)} viajes. Reconstruyendo pasos por parada…')
    pasos = hist.calcular_pasos(gtfs, viajes)
    res = evaluar(gtfs, viajes, pasos, retrasos, cadena)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dias', type=int, default=7)
    ap.add_argument('--dsn')
    ap.add_argument('--json', help='guarda aquí las métricas')
    args = ap.parse_args()
    res = ejecutar(args.dias, dsn=args.dsn, mostrar=lambda t: print(t, flush=True))
    print(informe(res))
    if args.json:
        salida = [{'dimension': d, 'valor': v, 'metodo': m, **x} for (d, v, m) in res.grupos
                  if (x := res.metricas(d, v, m))]
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'contadores': dict(res.contadores), 'metricas': salida}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
