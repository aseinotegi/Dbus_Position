"""Del histórico de posiciones a pasos por parada y tiempos por tramo.

Para cada viaje:
1. Se toman sus posiciones GPS distintas (de cualquier fuente) en orden de hora.
2. Se sitúan sobre el recorrido del viaje (metros desde el origen). Se descartan los retrocesos.
3. El paso por cada parada se interpola entre los dos puntos GPS que la rodean, siempre que estén
   separados por menos de ``MAX_HUECO_S``. Con un GPS cada ~2 min el error típico es de decenas de segundos.
4. El tiempo de tramo es la diferencia entre los pasos por dos paradas consecutivas del mismo viaje.

El modelo guarda, por trazado y tramo, la mediana, p25, p75 y número de muestras por tipo de día y hora.
"""

from __future__ import annotations

import bisect
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from plataforma.ingesta.moveuskadi import iso
from ..prediccion.tiempos_de_tramo import clave_franja

MAX_HUECO_S = 330          # dos lotes de publicación (2 min) y un margen
MAX_DESVIO_M = 120         # punto demasiado lejos del recorrido: no se usa
MAX_TRAMO_S = 1800
VERSION_MODELO = 2          # 2: tramos por par de paradas ('A>B'), válido para todas las variantes de un trazado


def tramo_clave(parada_a, parada_b):
    """Clave de un tramo en el modelo: la misma en todas las variantes (paradas) de un trazado."""
    return f'{parada_a}>{parada_b}'


def parse_t(texto):
    return datetime.fromisoformat(texto.replace('Z', '+00:00')).astimezone(timezone.utc) if texto else None


def _pct(valores, q):
    s = sorted(valores)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def cargar_viajes(con, desde_utc=None, lineas=None):
    """{viaje_id: {'linea', 'vehiculo', 'puntos': [(gps, lat, lon, parada_ref)]}} sin duplicados de hora."""
    sql = 'SELECT viaje_id, linea, vehiculo_id, gps_utc, lat, lon, parada_ref FROM posiciones WHERE viaje_id IS NOT NULL'
    args = []
    if desde_utc:
        sql += ' AND gps_utc >= ?'
        args.append(iso(desde_utc))
    if lineas:
        sql += f' AND linea IN ({",".join("?" * len(lineas))})'
        args.extend(lineas)
    viajes = {}
    for viaje, linea, veh, gps, lat, lon, parada in con.execute(sql + ' ORDER BY viaje_id, gps_utc', args):
        v = viajes.setdefault(viaje, {'linea': linea, 'vehiculo': veh, 'puntos': {}})
        v['puntos'].setdefault(gps, (parse_t(gps), lat, lon, parada))
    for v in viajes.values():
        v['puntos'] = sorted(v['puntos'].values())
    return viajes


def pasos_de_viaje(gtfs, viaje_id, puntos):
    """[(indice_parada, stop_id, instante_utc)] interpolados, y la lista de puntos situados.

    Cada punto es ``(gps_utc, lat, lon, parada_ref, ...)``; lo que siga a los cuatro primeros campos (p. ej. la
    hora de recepción) se conserva en ``situados``: ``[(gps_utc, metros, punto_original)]``.
    """
    info = gtfs.viaje(viaje_id)
    rec = gtfs.recorrido_de_viaje(viaje_id) if info and info['shape'] else None
    if not rec or len(rec.paradas) < 2:
        return [], []
    situados = []
    for punto in puntos:
        t, lat, lon, parada = punto[:4]
        if lat is None or lon is None:
            continue
        m, _rumbo, dist = rec.situar(lat, lon, parada)
        if dist > MAX_DESVIO_M:
            continue
        if situados and m < situados[-1][1] - 50:
            continue                     # retroceso (ruido o salto a otra parte del recorrido)
        situados.append((t, max(m, situados[-1][1]) if situados else m, punto))
    pasos = []
    for (t1, m1, _), (t2, m2, _) in zip(situados, situados[1:]):
        hueco = (t2 - t1).total_seconds()
        if hueco <= 0 or hueco > MAX_HUECO_S or m2 <= m1:
            continue
        for idx, (sid, d) in enumerate(rec.paradas):
            if m1 <= d < m2:
                pasos.append((idx, sid, t1 + timedelta(seconds=hueco * (d - m1) / (m2 - m1))))
    return pasos, situados


def construir(con, gtfs, dias=28, lineas=None, ahora=None, con_esperas=False):
    """Devuelve (modelo, pasos_por_viaje). ``pasos_por_viaje``: {viaje: [(idx, stop, t)]}. ``con_esperas``: mide
    también la espera por parada (``Esperas``, apagado por defecto: aún sin medir con datos reales)."""
    ahora = ahora or datetime.now(timezone.utc)
    viajes = cargar_viajes(con, ahora - timedelta(days=dias), lineas)
    esperas = Esperas() if con_esperas else None
    pasos_por_viaje = calcular_pasos(gtfs, viajes, esperas)
    return modelo_desde_pasos(gtfs, viajes, pasos_por_viaje, ahora, dias, esperas), pasos_por_viaje


def calcular_pasos(gtfs, viajes, esperas=None):
    """{clave: [(idx, stop, t)]} de los viajes con algún paso. ``v['trip']`` (si existe) es el trip_id del GTFS;
    si no, la propia clave (el histórico SQLite usa el trip_id como clave). Con ``esperas`` (``Esperas``), aprovecha
    los puntos ya situados para medir la espera típica en cada parada."""
    salida = {}
    for clave, v in viajes.items():
        trip = v.get('trip', clave)
        pasos, situados = pasos_de_viaje(gtfs, trip, v['puntos'])
        if pasos:
            salida[clave] = pasos
            if esperas is not None:
                try:
                    esperas.anadir(gtfs.recorrido_de_viaje(trip), situados)
                except Exception as exc:   # noqa: BLE001 - una medida auxiliar no tira el modelo de tramos
                    print(f'Esperas: se omite el viaje {trip} ({type(exc).__name__}: {exc})', flush=True)
    return salida


class Esperas:
    """Espera típica en cada parada (subir y bajar), por franja, a partir del GPS (#326).

    Con un GPS cada ~2 min no se ve cada parada, pero sí cuánto tiempo pasan los buses junto a ella: cada punto vale
    el tiempo que representa (la mitad del hueco con el anterior más la mitad con el siguiente) y, como la hora del
    GPS no depende de dónde está el bus, la suma de lo que cae a menos de ``RADIO_M`` de una parada, dividida entre
    los pasos, es el tiempo medio que el bus pasa en esos ``2·RADIO_M`` metros. La espera es lo que sobra frente a lo
    que tardaría en recorrerlos a la velocidad del mismo viaje lejos de las paradas. Se guarda la **media** (cada paso
    da 0 o un hueco entero: la mediana no sirve) y el número de pasos."""

    RADIO_M = 25.0
    MAX_ESPERA_S = 90.0

    def __init__(self):
        self.suma = defaultdict(lambda: defaultdict(float))   # stop -> franja -> segundos de espera sumados
        self.n = defaultdict(lambda: defaultdict(int))

    def anadir(self, rec, situados):
        if not rec or len(rec.paradas) < 3 or len(situados) < 3:
            return
        tramo = [situados[0]]
        for p in situados[1:]:
            if (p[0] - tramo[-1][0]).total_seconds() > MAX_HUECO_S:
                self._tramo(rec, tramo)
                tramo = []
            tramo.append(p)
        self._tramo(rec, tramo)

    def _tramo(self, rec, puntos):
        if len(puntos) < 3:
            return
        ts = [p[0] for p in puntos]
        ms = [p[1] for p in puntos]
        peso = [((ts[min(i + 1, len(ts) - 1)] - ts[max(i - 1, 0)]).total_seconds()) / 2 for i in range(len(ts))]
        r = self.RADIO_M
        intermedias = [(sid, d) for sid, d in rec.paradas[1:-1] if ms[0] <= d - r and d + r <= ms[-1]]
        if not intermedias:
            return
        # Velocidad lejos de las paradas: segundos por metro fuera de sus zonas
        libre_t = sum(w for w, m in zip(peso, ms) if all(abs(m - d) > r for _s, d in rec.paradas))
        libre_m = (ms[-1] - ms[0]) - 2 * r * len(intermedias)
        if libre_t <= 0 or libre_m <= 4 * r:
            return
        ritmo = libre_t / libre_m
        for sid, d in intermedias:
            dentro = [(w, t) for w, t, m in zip(peso, ts, ms) if abs(m - d) <= r]
            espera = sum(w for w, _t in dentro) - 2 * r * ritmo
            espera = max(0.0, min(self.MAX_ESPERA_S, espera))
            k = bisect.bisect_left(ms, d)
            hora = ts[min(k, len(ts) - 1)].astimezone()
            for clave in (clave_franja(hora), '*'):
                self.suma[sid][clave] += espera
                self.n[sid][clave] += 1

    def resultado(self):
        """{stop_id: {franja: [segundos medios, pasos]}} (con la fila '*' de todas las franjas)."""
        return {sid: {k: [round(self.suma[sid][k] / n, 1), n] for k, n in por.items()}
                for sid, por in self.n.items()}


def modelo_desde_pasos(gtfs, viajes, pasos_por_viaje, ahora=None, dias=None, esperas=None):
    """Medianas por trazado, tramo, tipo de día y hora a partir de los pasos ya calculados."""
    ahora = ahora or datetime.now(timezone.utc)
    muestras = defaultdict(lambda: defaultdict(list))   # shape -> 'parada>parada' -> [(clave_franja, segundos)]
    desde = hasta = None
    total_pasos = 0
    for clave, pasos in pasos_por_viaje.items():
        v = viajes[clave]
        total_pasos += len(pasos)
        shape = gtfs.viaje(v.get('trip', clave))['shape']
        for (i1, s1, t1), (i2, s2, t2) in zip(pasos, pasos[1:]):
            dur = (t2 - t1).total_seconds()
            if i2 == i1 + 1 and 0 < dur < MAX_TRAMO_S:
                muestras[shape][tramo_clave(s1, s2)].append((clave_franja(t1.astimezone()), dur))
        t0, t1 = v['puntos'][0][0], v['puntos'][-1][0]
        desde = t0 if desde is None or t0 < desde else desde
        hasta = t1 if hasta is None or t1 > hasta else hasta
    tramos = {}
    for shape, por_tramo in muestras.items():
        for tramo, lista in por_tramo.items():
            grupos = defaultdict(list)
            for clave, dur in lista:
                grupos[clave].append(dur)
            fila = {k: [round(_pct(vs, .5), 1), round(_pct(vs, .25), 1), round(_pct(vs, .75), 1), len(vs)]
                    for k, vs in grupos.items()}
            todos = [d for _, d in lista]
            fila['*'] = [round(_pct(todos, .5), 1), round(_pct(todos, .25), 1), round(_pct(todos, .75), 1), len(todos)]
            tramos.setdefault(shape, {})[tramo] = fila
    modelo = {'version': VERSION_MODELO, 'generado_utc': iso(ahora), 'dias': dias,
              'desde': iso(desde), 'hasta': iso(hasta), 'viajes': len(pasos_por_viaje), 'pasos': total_pasos,
              'tramos': tramos}
    if esperas is not None:
        modelo['esperas'] = esperas.resultado()
    return modelo


def guardar_modelo(modelo, ruta):
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(modelo, ensure_ascii=False), encoding='utf-8')
    tmp.replace(ruta)
