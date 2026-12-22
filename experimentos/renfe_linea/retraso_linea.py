"""Cómo cambia el retraso de Renfe C1 a lo largo de la línea (#537, punto B; ficha E-2026-12-22-B1).

Dos pasos: la lectura de la base (solo donde haya psycopg) y la medida, en Python puro, que se repite sin la base:

    # 1. Copia local de los datos (solo exp_investigacion; la cadena se lee de un fichero y no se imprime)
    python retraso_linea.py cargar --dsn FICH --desde 2026-11-27 --hasta 2026-12-16 --salida datos.pkl
    # 2. Muestras, validación cruzada por día y por mitades, tabla y franja
    python retraso_linea.py medir --datos datos.pkl --gtfs DIR --salida resultado.json

`--gtfs` es una carpeta con `stops.txt` y `stop_times61.txt` (viajes de la C1). La regla del paso real por cada
estación y el emparejamiento con el horario son los de la ficha E-2026-12-22-R1 (y del candidato de #527).
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import pickle
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

L = ZoneInfo('Europe/Madrid')
EDAD_GPS = 300        # GPS más viejo que esto: el instante no cuenta
VIVO = 600            # feed de previsiones sin respuesta correcta en 10 min: no hay dato de Renfe
PASO = 120            # rejilla de instantes (cada 2 min: basta y cabe en 4 GB)
HORIZONTE = 3600      # estaciones con paso real hasta 60 min después del instante
BANDAS = ((0, 300, '0–5'), (300, 900, '5–15'), (900, 1800, '15–30'), (1800, 3600, '>30'))
BANDAS5 = tuple((a, a + 300, f'{a // 60}–{a // 60 + 5}') for a in range(0, 3600, 300))
B_RETRASO = (-1e9, 60, 180, 360, 1e9)       # ≤ 1, 1–3, 3–6, > 6 min
B_GAP = (-1e9, 300, 600, 900, 1200, 1800, 2400, 1e9)
MINIMO = 30


# ---------------------------------------------------------------- 1. datos

def cargar(dsn_fich, desde, hasta, salida):
    import psycopg
    dsn = open(dsn_fich).read().strip()
    d0 = f"'{desde} 00:00:00+01'"
    d1 = f"'{(date.fromisoformat(hasta) + timedelta(days=1)).isoformat()} 00:00:00+01'"
    margen = f"{d0}::timestamptz - interval '1 day'"
    with psycopg.connect(dsn) as c:
        pos = c.execute(f'''SELECT viaje_id, extract(epoch from gps_utc)::bigint, extract(epoch from recepcion_utc)::float,
                   lat, lon, parada, estado_parada FROM renfe.posiciones
                   WHERE viaje_id IS NOT NULL AND gps_utc >= {margen} AND gps_utc < {d1}''').fetchall()
        prev = c.execute(f'''SELECT viaje_id, parada, extract(epoch from recepcion_utc)::float, retraso_viaje,
                   llegada_retraso, extract(epoch from llegada_utc)::bigint FROM renfe.previsiones
                   WHERE recepcion_utc >= {margen} AND recepcion_utc < {d1} ORDER BY viaje_id, recepcion_utc''').fetchall()
        oks = [r[0] for r in c.execute(f'''SELECT extract(epoch from recepcion_utc)::float FROM renfe.consultas
                   WHERE feed = 'previsiones' AND estado = 'ok' AND recepcion_utc >= {margen} AND recepcion_utc < {d1}
                   ORDER BY 1''').fetchall()]
    with open(salida, 'wb') as fh:
        pickle.dump(dict(pos=pos, prev=prev, oks=oks, desde=desde, hasta=hasta), fh)
    print('posiciones', len(pos), 'previsiones', len(prev), 'consultas ok', len(oks))


def _csv(f):
    with open(f, newline='') as fh:
        r = csv.reader(fh)
        h = [x.strip() for x in next(r)]
        for row in r:
            yield dict(zip(h, [x.strip() for x in row]))


def gtfs(carpeta):
    stops = {r['stop_id']: (float(r['stop_lat']), float(r['stop_lon']), r['stop_name']) for r in _csv(carpeta + '/stops.txt')}
    gt = defaultdict(list)
    for r in _csv(carpeta + '/stop_times61.txt'):
        h, m, s = map(int, r['arrival_time'].split(':'))
        h2, m2, s2 = map(int, r['departure_time'].split(':'))
        gt[r['trip_id']].append((int(r['stop_sequence']), r['stop_id'], h * 3600 + m * 60 + s, h2 * 3600 + m2 * 60 + s2))
    for k in gt:
        gt[k].sort()
    return stops, gt


def dist(a, b, c, d):
    return math.hypot((d - b) * 111320 * math.cos(math.radians(a)), (c - a) * 110540)


def fecha_viaje(t):
    return date(2026, 12, 18) + timedelta(days=int(t[2:4]) - 51)


def medianoche(d):
    return datetime(d.year, d.month, d.day, tzinfo=L).timestamp()


def preparar(pos, prev, stops, gt):
    """Horario de cada viaje y paso real por cada estación (regla de E-2026-12-22-R1)."""
    bynum = defaultdict(list)
    for k in gt:
        bynum[(k[4], k[5:])].append(k)
    implied = defaultdict(dict)
    tu = defaultdict(list)
    for v, p, rec, rv, lr, lu in prev:
        tu[v].append((rec, p, rv, lr, lu))
        if p != '*' and lr is not None and lu is not None:
            implied[v][p] = lu - lr
    P = defaultdict(list)
    for v, tg, tr, la, lo, par, est in pos:
        P[v].append((tg, tr, la, lo, par, est))
    for v in P:
        P[v].sort()
    sched = {}
    for v in set(P) | set(tu):
        m0 = medianoche(fecha_viaje(v))
        cand, kind = ([v], 'gtfs') if v in gt else (sorted(bynum.get((v[4], v[5:]), [])), 'map')
        ok = None
        for c in cand:
            sc = {s: (m0 + a, m0 + d) for _, s, a, d in gt[c]}
            imp = implied.get(v, {})
            bad = [s for s in imp if s in sc and abs(sc[s][0] - imp[s]) > 60] + [s for s in imp if s not in sc]
            if (not bad and imp) or kind == 'gtfs':
                ok = sc
                break
        if ok:
            sched[v] = ok
    arr = {}
    for v, pts in P.items():
        if v not in sched:
            continue
        a = {}
        for tg, tr, la, lo, par, est in pts:
            if est == 'STOPPED_AT' and par in stops and par not in a and dist(la, lo, *stops[par][:2]) < 600:
                a[par] = tg
        for s in sched[v]:
            if s in a or s not in stops:
                continue
            best = min(((dist(la, lo, *stops[s][:2]), tg) for tg, tr, la, lo, _, _ in pts), default=None)
            if best and best[0] < 150:
                a[s] = best[1]
        sc = sched[v]
        o = sorted(sc, key=lambda s: sc[s][0])
        t0 = sc[o[0]][1] - 300
        a = {s: A for s, A in a.items() if s in sc and abs(A - sc[s][0]) <= 2 * 3600 and A >= t0}
        keep = {}
        last = -1
        for s in o:
            if s in a and a[s] >= last:
                keep[s] = a[s]
                last = a[s]
        arr[v] = keep
    return sched, arr, tu, P


def linea_gps(pts, o, stops):
    """Tras cada GPS, en orden de recepción: (recepción, alcanzada, parado_en_ella, t_último_en_ella, t_gps)."""
    idx = {s: k for k, s in enumerate(o)}
    alc = -1
    t_ult = None
    out = []
    for tg, tr, la, lo, par, est in sorted(pts, key=lambda p: p[1]):
        cand = None
        if est == 'STOPPED_AT' and par in idx and par in stops and dist(la, lo, *stops[par][:2]) < 600:
            cand = idx[par]
        else:
            for k in range(max(alc, 0), min(alc + 4, len(o))):
                if o[k] in stops and dist(la, lo, *stops[o[k]][:2]) < 150:
                    cand = k
        if cand is not None and cand > alc:
            alc = cand
        if cand is not None and cand == alc:
            t_ult = tg
        out.append((tr, alc, t_ult == tg and alc >= 0, t_ult, tg))
    return out


# ---------------------------------------------------------------- 2. muestras

def muestras(datos, stops, gt):
    """Una fila por (instante de la rejilla, estación por delante con paso real en la hora siguiente)."""
    sched, arr, tu, P = preparar(datos['pos'], datos['prev'], stops, gt)
    oks = datos['oks']
    filas = []
    for v, a in arr.items():
        if not P.get(v) or len(a) < 2:
            continue
        sc = sched[v]
        o = sorted(sc, key=lambda s: sc[s][0])
        sentido = 'Irun' if stops.get(o[-1], (0, 0))[1] > stops.get(o[0], (0, 0))[1] else 'Brinkola'
        lg = linea_gps(P[v], o, stops)
        recs = [x[0] for x in lg]
        # lo publicado por Renfe para cada estación, en orden de recepción
        pub = defaultdict(list)
        for rec, p, rv, lr, lu in tu.get(v, []):
            if p == '*' or p not in sc:
                continue
            d = (lu - sc[p][0]) if lu is not None else lr
            if d is not None:
                pub[p].append((rec, d))
        lleg = [(k, a[s]) for k, s in enumerate(o) if s in a and k > 0]
        if not lleg:
            continue
        fin = max(A for _, A in lleg)
        T = recs[0] + 30
        while T < fin:
            i = bisect.bisect_right(recs, T) - 1
            T += PASO
            if i < 0:
                continue
            Tn = T - PASO
            _, alc, parado, t_ult, tg = lg[i]
            if alc < 0 or alc + 1 >= len(o) or Tn - tg > EDAD_GPS:
                continue
            si = o[alc]
            obs_g = max(Tn - sc[si][1], 0) if parado else t_ult + 10 - sc[si][1]
            # Renfe: lo último publicado para la siguiente estación, con el feed vivo
            sj = o[alc + 1]
            obs_r = None
            q = bisect.bisect_right(oks, Tn)
            if q and oks[q - 1] > Tn - VIVO and pub.get(sj):
                rr = [x for x in pub[sj] if x[0] <= Tn]
                if rr:
                    obs_r = rr[-1][1]
            for k, A in lleg:
                if k <= alc or not (Tn < A <= Tn + HORIZONTE):
                    continue
                s = o[k]
                prog = sc[s][0]
                filas.append(dict(
                    v=v, dia=datetime.fromtimestamp(prog, L).date().isoformat(),
                    hora=datetime.fromtimestamp(Tn, L).hour, sentido=sentido,
                    i=si, j=sj, s=s, gap=prog - sc[si][1], gapj=prog - sc[sj][0], falta=A - Tn,
                    real=A - prog, g=obs_g, r=obs_r, parado=parado))
    return filas


# ---------------------------------------------------------------- 3. patrones y medida

def bk(x, B):
    for j in range(len(B) - 1):
        if x < B[j + 1]:
            return j


def mediana(l):
    l = sorted(l)
    n = len(l)
    return l[n // 2] if n else None


CLAVES = {
    'b1': lambda f, o: (f['sentido'], bk(f['gap'] if o == 'g' else f['gapj'], B_GAP)),
    'b2': lambda f, o: (f['i'] if o == 'g' else f['j'], f['s']),
    'b3': lambda f, o: (f['i'] if o == 'g' else f['j'], f['s'], bk(f[o], B_RETRASO)),
}
RESERVA = {'b3': 'b2', 'b2': 'b1', 'b1': None}


def ajustar(filas, o):
    """Mediana del cambio de retraso (real − observado) por clave, para cada nivel."""
    t = {n: defaultdict(list) for n in CLAVES}
    for f in filas:
        if f[o] is None:
            continue
        for n, c in CLAVES.items():
            t[n][c(f, o)].append(f['real'] - f[o])
    return {n: {k: mediana(l) for k, l in d.items() if len(l) >= MINIMO} for n, d in t.items()}


def delta(mod, n, f, o):
    while n:
        x = mod[n].get(CLAVES[n](f, o))
        if x is not None:
            return x
        n = RESERVA[n]
    return 0


def resumen(e):
    a = sorted(abs(x) for x in e)
    n = len(a)
    if not n:
        return dict(n=0)
    return dict(n=n, sesgo=round(sum(e) / n, 1), med=a[n // 2], p80=a[int(n * .8)], p90=a[int(n * .9)],
                le2=round(100 * sum(x <= 120 for x in a) / n, 1), antes=round(100 * sum(x < -60 for x in e) / n, 1))


def banda(f, B=BANDAS):
    for a, b, nom in B:
        if a <= f['falta'] < b:
            return nom


def predecir_cv(filas, particiones, o):
    """Para cada fila con observación o: error de (a) y de b1–b3 ajustados sin su partición."""
    por = defaultdict(list)
    for f in filas:
        if f[o] is not None:
            por[particiones(f)].append(f)
    for p, test in por.items():
        mod = ajustar([f for q, l in por.items() if q != p for f in l], o)
        for f in test:
            f[f'e_{o}_a'] = f['real'] - f[o]
            for n in CLAVES:
                f[f'e_{o}_{n}'] = f['real'] - f[o] - delta(mod, n, f, o)


def tabla(filas, o, metodos, B=BANDAS):
    out = {}
    for _, _, nom in B:
        sel = [f for f in filas if f[o] is not None and banda(f, B) == nom and f'e_{o}_a' in f]
        out[nom] = {m: resumen([f[f'e_{o}_{m}'] for f in sel]) for m in metodos}
    return out


def por_dia(filas, o, m, nom='15–30'):
    d = defaultdict(list)
    for f in filas:
        if f[o] is not None and banda(f) == nom:
            d[f['dia']].append(f)
    gana = 0
    for dia, l in d.items():
        gana += resumen([f[f'e_{o}_{m}'] for f in l])['med'] < resumen([f[f'e_{o}_a'] for f in l])['med']
    return gana, len(d)


def franja(filas, o, m):
    """Cuantiles 10 y 90 del error por banda de 5 min, ajustados sin el día y medidos en él."""
    clave = f'e_{o}_{m}'
    sel = [f for f in filas if f[o] is not None and clave in f]
    por = defaultdict(list)
    for f in sel:
        por[f['dia']].append(f)
    acierto = defaultdict(list)
    anchos = defaultdict(list)
    for d, test in por.items():
        tr = defaultdict(list)
        for q, l in por.items():
            if q != d:
                for f in l:
                    tr[banda(f, BANDAS5)].append(f[clave])
        q = {}
        for b, l in tr.items():
            l.sort()
            q[b] = (l[int(len(l) * .1)], l[int(len(l) * .9)])
        for f in test:
            b = banda(f, BANDAS5)
            lo, hi = q[b]
            acierto[b].append(lo <= f[clave] <= hi)
            anchos[b].append(hi - lo)
    out = {}
    for _, _, b in BANDAS5:
        e = [f[clave] for f in sel if banda(f, BANDAS5) == b]
        e.sort()
        r = resumen(e)
        out[b] = dict(r, q10=e[int(len(e) * .1)], q90=e[int(len(e) * .9)],
                      ancho_cv=mediana(anchos[b]), acierto_cv=round(100 * sum(acierto[b]) / len(acierto[b]), 1))
    return out


def describir(filas, o):
    """Cambio de retraso (real − observado de GPS) por tramo, sentido y franja horaria, sin ajuste."""
    sel = [f for f in filas if f[o] is not None]
    g = defaultdict(list)
    for f in sel:
        g[('sentido', f['sentido'], banda(f))].append(f['real'] - f[o])
        h = '6–9' if f['hora'] < 9 else '9–14' if f['hora'] < 14 else '14–17' if f['hora'] < 17 else '17–20' if f['hora'] < 20 else '20–24'
        g[('hora', h, banda(f))].append(f['real'] - f[o])
        g[('retraso', bk(f[o], B_RETRASO), banda(f))].append(f['real'] - f[o])
    out = {}
    for k, l in sorted(g.items(), key=str):
        l.sort()
        out['|'.join(map(str, k))] = dict(n=len(l), q25=l[len(l) // 4], med=l[len(l) // 2], q75=l[3 * len(l) // 4],
                                          recupera=round(100 * sum(x < -60 for x in l) / len(l), 1),
                                          pierde=round(100 * sum(x > 60 for x in l) / len(l), 1))
    return out


def tramos(filas, o, stops, top=12):
    """Pares de estaciones contiguas en el horario: mediana del cambio entre la salida de una y la llegada a la otra."""
    g = defaultdict(list)
    for f in filas:
        if f[o] is not None and f['i'] != f['s'] and banda(f) in ('0–5', '5–15'):
            g[(f['sentido'], f['i'], f['s'])].append(f['real'] - f[o])
    out = []
    for (se, i, s), l in g.items():
        if len(l) >= 200:
            out.append(dict(sentido=se, de=stops[i][2], a=stops[s][2], n=len(l), med=mediana(l)))
    out.sort(key=lambda x: x['med'])
    return out[:top] + out[-top:]


def medir(datos_f, carpeta, salida):
    with open(datos_f, 'rb') as fh:
        datos = pickle.load(fh)
    stops, gt = gtfs(carpeta)
    filas = muestras(datos, stops, gt)
    filas = [f for f in filas if datos['desde'] <= f['dia'] <= datos['hasta']]
    dias = sorted({f['dia'] for f in filas})
    mitad = dias[len(dias) // 2]
    res = dict(datos=f"{datos['desde']}..{datos['hasta']}", dias=len(dias), filas=len(filas),
               viajes=len({f['v'] for f in filas}), mitades=[f'{dias[0]}..{mitad} (excl.)', f'{mitad}..{dias[-1]}'])
    met = ['a', 'b1', 'b2', 'b3']
    for o in ('r', 'g'):
        res[f'n_obs_{o}'] = sum(f[o] is not None for f in filas)
        predecir_cv(filas, lambda f: f['dia'], o)
        res[f'cv_dia_{o}'] = tabla(filas, o, met)
        res[f'dias_gana_{o}'] = {m: por_dia(filas, o, m) for m in met[1:]}
        res[f'cv_dia_{o}_5min'] = tabla(filas, o, met, BANDAS5)
        res[f'franja_{o}'] = {m: franja(filas, o, m) for m in ('a', 'b2', 'b3')}
        res[f'describe_{o}'] = describir(filas, o)
        res[f'tramos_{o}'] = tramos(filas, o, stops)
        predecir_cv(filas, lambda f: f['dia'] < mitad, o)      # ajuste en una mitad, medida en la otra
        for nom, cond in (('1a2', lambda f: f['dia'] >= mitad), ('2a1', lambda f: f['dia'] < mitad)):
            res[f'mitad_{nom}_{o}'] = tabla([f for f in filas if cond(f)], o, met)
    with open(salida, 'w') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ('datos', 'dias', 'filas', 'viajes', 'n_obs_r', 'n_obs_g')}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('orden', choices=('cargar', 'medir'))
    ap.add_argument('--dsn')
    ap.add_argument('--desde')
    ap.add_argument('--hasta')
    ap.add_argument('--datos')
    ap.add_argument('--gtfs')
    ap.add_argument('--salida', required=True)
    a = ap.parse_args()
    if a.orden == 'cargar':
        if a.hasta > '2026-12-16':
            raise SystemExit('Solo datos hasta el 16/12/2026: lo posterior es la reserva del evaluador (#527).')
        cargar(a.dsn, a.desde, a.hasta, a.salida)
    else:
        medir(a.datos, a.gtfs, a.salida)


if __name__ == '__main__':
    main()
