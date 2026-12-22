"""Previsión propia de llegada de Renfe Cercanías con su GPS (#527, ficha E-2026-12-22-R1).

Candidato «tramos GPS»: el retraso con que el tren salió de la última estación que el GPS le vio (o, si sigue
parado en ella, el que llevará como pronto si sale ahora), más lo que de verdad cambia ese retraso de esa estación a
cada una de las siguientes (cuantil 0,45 de lo observado, por estación de salida, estación de llegada, estado del tren
y tamaño del retraso). Suelo: nunca antes de lo que permite «aún no ha llegado a la siguiente estación». Sin GPS útil
(antes de llegar a la primera estación, GPS de más de 5 min o viaje terminado) se usa lo que publica Renfe (#525).
Margen: cuantiles 10 y 90 del error por estado y minutos que faltan (franja que acierta 8 de cada 10).

Medición como la del evaluador (`evaluador-renfe-analisis.py` y `-metricas.py`, 22/12/2026): llegada real = primer
GPS `STOPPED_AT` a ≤ 600 m de la estación o paso a ≤ 150 m, crecientes a lo largo del viaje; previsiones 5, 10 y
20 min antes de cada llegada a una estación (salvo la de origen), solo trenes con GPS en ese instante. La referencia
es una réplica de #525 sin campos de retraso (hora publicada de cada estación; en las demás, programada + publicada
menos programada en la última estación con hora).

Uso (la cadena de conexión se lee de un fichero y no se imprime nunca):

    python renfe_gps.py entrenar --dsn FICH --gtfs DIR --desde 2026-11-27 --hasta 2026-12-16 --salida tablas.json
    python renfe_gps.py validar  --dsn FICH --gtfs DIR --desde 2026-11-27 --hasta 2026-12-16
    python renfe_gps.py medir    --dsn FICH --gtfs DIR --desde D1 --hasta D2 --tablas tablas.json

`--gtfs` es una carpeta con `stops.txt` y `stop_times61.txt` (los viajes de la C1) que cubra las fechas medidas.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

L = ZoneInfo('Europe/Madrid')
HIST = 20 * 3600            # #525: HISTORIA
TERM = 300                  # previsto.TERMINADO
VIVO = 600                  # previsto.FEED_VIVO
SIN_HORAS = 1800            # #525: SIN_HORAS
EDAD_GPS = 300              # GPS más viejo que esto: no se usa
CUANTIL = 0.45              # algo por debajo de la mediana: menos trenes que llegan antes de lo dicho
MINIMO = 20                 # muestras mínimas por celda
B_RETRASO = (-1e9, 30, 90, 180, 300, 600, 1e9)
B_FALTA = (-1e9, 180, 360, 600, 900, 1200, 1e9)
HORIZONTES = (5, 10, 20)


# ---------------------------------------------------------------- datos

def cargar(dsn_fich, desde, hasta):
    import psycopg
    dsn = open(dsn_fich).read().strip()
    d0 = f"'{desde} 00:00:00+01'"
    d1 = f"'{(date.fromisoformat(hasta) + timedelta(days=1)).isoformat()} 00:00:00+01'"
    margen = f"{d0}::timestamptz - interval '1 day'"      # previsiones publicadas la víspera (HISTORIA)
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
    return pos, prev, oks


def _csv(f):
    with open(f, newline='') as fh:
        r = csv.reader(fh); h = [x.strip() for x in next(r)]
        for row in r:
            yield dict(zip(h, [x.strip() for x in row]))


def gtfs(carpeta):
    stops = {r['stop_id']: (float(r['stop_lat']), float(r['stop_lon'])) for r in _csv(carpeta + '/stops.txt')}
    gt = defaultdict(list)
    for r in _csv(carpeta + '/stop_times61.txt'):
        h, m, s = map(int, r['arrival_time'].split(':')); h2, m2, s2 = map(int, r['departure_time'].split(':'))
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
    """Horario de cada viaje y llegadas reales, como el evaluador (22/12/2026)."""
    bynum = defaultdict(list)
    for k in gt:
        bynum[(k[4], k[5:])].append(k)
    implied = defaultdict(dict); tu = defaultdict(list)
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
        if v in gt:
            cand = [v]; kind = 'gtfs'
        else:
            cand = sorted(bynum.get((v[4], v[5:]), [])); kind = 'map'
        ok = None
        for c in cand:
            sc = {s: (m0 + a, m0 + d) for _, s, a, d in gt[c]}
            imp = implied.get(v, {})
            bad = [s for s in imp if s in sc and abs(sc[s][0] - imp[s]) > 60] + [s for s in imp if s not in sc]
            if not bad and len(imp) >= 1:
                ok = sc; break
            if kind == 'gtfs':
                ok = sc; break
        if ok:
            sched[v] = ok
        elif implied.get(v):
            sched[v] = {s: (t, t) for s, t in implied[v].items()}
    arr = {}
    for v, pts in P.items():
        if v not in sched:
            continue
        a = {}
        for tg, tr, la, lo, par, est in pts:
            if est == 'STOPPED_AT' and par in stops and par not in a and dist(la, lo, *stops[par]) < 600:
                a[par] = tg
        for s in sched[v]:
            if s in a or s not in stops:
                continue
            best = min(((dist(la, lo, *stops[s]), tg) for tg, tr, la, lo, _, _ in pts), default=None)
            if best and best[0] < 150:
                a[s] = best[1]
        sc = sched[v]; o = sorted(sc, key=lambda s: sc[s][0]); t0 = sc[o[0]][1] - 300
        a = {s: A for s, A in a.items() if s in sc and abs(A - sc[s][0]) <= 2 * 3600 and A >= t0}
        keep = {}; last = -1
        for s in o:
            if s in a and a[s] >= last:
                keep[s] = a[s]; last = a[s]
        arr[v] = keep
    return sched, arr, tu, P


# ---------------------------------------------------------------- estado en línea

def linea_gps(pts, o, stops):
    """[(recepción, (alcanzada, parado, t_llegada, t_último_en_ella, t_gps))] tras cada GPS, en orden de recepción."""
    idx = {s: k for k, s in enumerate(o)}
    alc = -1; t_alc = None; t_ult = None; out = []
    for tg, tr, la, lo, par, est in sorted(pts, key=lambda p: p[1]):
        cand = None
        if est == 'STOPPED_AT' and par in idx and par in stops and dist(la, lo, *stops[par]) < 600:
            cand = idx[par]
        else:
            for k in range(max(alc, 0), min(alc + 4, len(o))):
                if o[k] in stops and dist(la, lo, *stops[o[k]]) < 150:
                    cand = k
        if cand is not None and cand > alc:
            alc = cand; t_alc = tg
        if cand is not None and cand == alc:
            t_ult = tg
        out.append((tr, (alc, t_ult == tg and alc >= 0, t_alc, t_ult, tg)))
    return out


def linea_renfe(filas):
    out = []; par = {}; ref = None; fin = None
    for rec, p, rv, lr, lu in filas:
        if p != '*' and lu is not None:
            par = dict(par); par[p] = lu; ref = p; fin = max(fin or lu, lu)
        out.append((rec, (par, ref, rec, fin)))
    return out


def en(lin, T):
    i = bisect.bisect_right([x[0] for x in lin], T)
    return lin[i - 1][1] if i else None


def ref_pred(rs, T, o, sc, oks):
    """Réplica de #525 (sin campos de retraso): llegadas previstas por estación, o None."""
    i = bisect.bisect_right(oks, T)
    if rs is None or not (i and oks[i - 1] > T - VIVO):
        return None
    par, ref, recib, fin = rs
    if T - recib > HIST or (fin is not None and fin < T - TERM) or (fin is None and T - recib > SIN_HORAS):
        return None
    if ref not in par or ref not in sc:
        ref = next((s for s in reversed(o) if s in par), None)
    ret = (par[ref] - sc[ref][0]) if ref is not None else None
    lleg = []; sal = []
    for s in o:
        if s in par:
            lleg.append(par[s]); sal.append(par[s])
        else:
            lleg.append(sc[s][0] + (ret or 0)); sal.append(sc[s][1] + (ret or 0))
    for k in range(len(o)):
        if k:
            lleg[k] = max(lleg[k], sal[k - 1])
        sal[k] = max(sal[k], lleg[k])
    return lleg, ret


def muestra(v, o, sc, gs, r, T, k, A, X):
    s = o[k]
    m = dict(v=v, s=s, k=k, A=A, X=X, T=T, prog=sc[s][0],
             dia=datetime.fromtimestamp(sc[s][0], L).date().isoformat(),
             ref=(r[0][k] if r else sc[s][0]), ret=(r[1] if r else None), hay_ref=r is not None)
    if gs is None:
        m['estado'] = 'sin'
        return m
    alc, parado, t_alc, t_ult, tg = gs
    m.update(alc=alc, edad=T - tg)
    if alc + 1 >= len(o) or k <= alc:
        m['estado'] = 'fin'
        return m
    m['lb'] = T - sc[o[alc + 1]][0]
    if alc < 0:
        m['estado'] = 'antes'
        return m
    i = o[alc]
    m['i'] = i
    m['n_entre'] = k - alc
    if parado:
        m['estado'] = 'origen' if alc == 0 else 'parado'
        m['dsal'] = T - sc[i][1]
    else:
        m['estado'] = 'marcha'
        m['dsal'] = t_ult + 10 - sc[i][1]
    return m


def muestras(sched, arr, tu, P, stops, oks, rejilla=True):
    """(rejilla de 60 s para entrenar, ancladas a 5/10/20 min antes de cada llegada para medir)."""
    R, M = [], []
    for v, a in arr.items():
        if not P.get(v):
            continue
        sc = sched[v]; o = sorted(sc, key=lambda s: sc[s][0])
        lg = linea_gps(P[v], o, stops); lr = linea_renfe(tu.get(v, []))
        first = P[v][0][0]
        lleg = [(k, a[s]) for k, s in enumerate(o) if s in a and k > 0 and abs(a[s] - sc[s][0]) <= 3 * 3600]
        for k, A in lleg:
            for X in HORIZONTES:
                T = A - X * 60
                if T >= first:
                    M.append(muestra(v, o, sc, en(lg, T), ref_pred(en(lr, T), T, o, sc, oks), T, k, A, X))
        if not rejilla or not lleg:
            continue
        T = lg[0][0] + 30; fin = max(A for _, A in lleg)
        while T < fin:
            gs = en(lg, T); r = None; hecho = False
            for k, A in lleg:
                if T < A <= T + 1800 and (gs is None or k > gs[0]):
                    if not hecho:
                        r = ref_pred(en(lr, T), T, o, sc, oks); hecho = True
                    R.append(muestra(v, o, sc, gs, r, T, k, A, None))
            T += 60
    return R, M


# ---------------------------------------------------------------- modelo

def bk(d, B=B_RETRASO):
    for j in range(len(B) - 1):
        if d < B[j + 1]:
            return j


def retraso_gps(m):
    """Retraso que ve el GPS: el de la salida de la última estación; si sigue en ella, el de salir ahora."""
    if m['estado'] in ('parado', 'origen') and m['edad'] <= EDAD_GPS:
        return max(m['dsal'], 0)
    if m['estado'] == 'marcha' and m['edad'] <= EDAD_GPS:
        return m['dsal']
    return None


CLAVES = (
    lambda m, g: f"{m['i']}|{m['s']}|{m['estado']}|{bk(g)}",
    lambda m, g: f"{m['i']}|{m['s']}|{m['estado']}",
    lambda m, g: f"{m['estado']}|{bk(g)}|{min(m['n_entre'], 8)}",
)


def _cuantil(l, q):
    l = sorted(l); return l[min(len(l) - 1, int(len(l) * q))]


def entrenar(R, q=CUANTIL):
    tablas = [defaultdict(list) for _ in CLAVES]
    for m in R:
        g = retraso_gps(m)
        if g is None:
            continue
        for t, c in zip(tablas, CLAVES):
            t[c(m, g)].append(m['A'] - m['prog'] - g)
    mod = {'cuantil': q, 'tablas': [{c: round(_cuantil(l, q)) for c, l in t.items() if len(l) >= MINIMO} for t in tablas]}
    franja = defaultdict(list)
    for m in R:
        franja[clave_franja(m, predecir(mod, m))].append(m['A'] - predecir(mod, m))
    mod['franja'] = {c: (round(_cuantil(l, 0.1)), round(_cuantil(l, 0.9))) for c, l in franja.items() if len(l) >= MINIMO}
    return mod


def predecir(mod, m):
    g = retraso_gps(m)
    if g is None:
        return m['ref']
    c = 0
    for t, k in zip(mod['tablas'], CLAVES):
        x = t.get(k(m, g))
        if x is not None:
            c = x; break
    return m['prog'] + max(g + c, m['lb'])


def clave_franja(m, pred):
    est = m['estado'] if m['estado'] in ('origen', 'parado', 'marcha') and retraso_gps(m) is not None else 'otro'
    return f"{est}|{bk(pred - m['T'], B_FALTA)}"


# ---------------------------------------------------------------- medida

def resumen(e):
    a = sorted(abs(x) for x in e); n = len(a)
    if not n:
        return dict(n=0)
    return dict(n=n, sesgo=sum(e) / n, med=a[n // 2], p90=a[int(n * .9)], le1=100 * sum(x <= 60 for x in a) / n,
                le2=100 * sum(x <= 120 for x in a) / n, antes=100 * sum(x < -60 for x in e) / n)


def fmt(r):
    if not r['n']:
        return 'n=0'
    return (f"n={r['n']:5d} sesgo={r['sesgo']:+5.0f}s med={r['med']:5.1f}s p90={r['p90']:4.0f}s "
            f"<=1min={r['le1']:4.1f}% <=2min={r['le2']:4.1f}% ANTES={r['antes']:4.1f}%")


def informe(M, R=None):
    for X in HORIZONTES:
        for nom in ('ref', 'cand'):
            print(f'{X:2d} min {nom:5s}', fmt(resumen([m['A'] - m[nom] for m in M if m['X'] == X])))
    dias = sorted({m['dia'] for m in M})
    print('por día (10 min): med ref → cand | ANTES ref → cand (5/10/20 min)')
    gana = 0
    for d in dias:
        r = {X: (resumen([m['A'] - m['ref'] for m in M if m['dia'] == d and m['X'] == X]),
                 resumen([m['A'] - m['cand'] for m in M if m['dia'] == d and m['X'] == X])) for X in HORIZONTES}
        a, b = r[10]
        if not a['n']:
            continue
        gana += b['med'] < a['med']
        print(f"  {d} n={a['n']:5d} {a['med']:5.1f} → {b['med']:5.1f} | " +
              ' '.join(f"{r[X][0]['antes']:4.1f}→{r[X][1]['antes']:4.1f}" for X in HORIZONTES if r[X][0]['n']))
    print(f'días en que gana el candidato (mediana a 10 min): {gana} de {len(dias)}')
    for X in HORIZONTES:
        s = [m for m in M if m['X'] == X and 'banda' in m]
        if s:
            cov = 100 * sum(m['cand'] + m['banda'][0] <= m['A'] <= m['cand'] + m['banda'][1] for m in s) / len(s)
            w = sorted(m['banda'][1] - m['banda'][0] for m in s)
            print(f'franja a {X} min: acierta {cov:.1f}%  anchura mediana {w[len(w) // 2]:.0f}s')
    if R:
        for nom in ('ref', 'cand'):
            n = eh3 = 0
            for m in R:
                if m['estado'] not in ('parado', 'marcha') or m['k'] != m['alc'] + 1:
                    continue
                n += 1
                r = (m['ret'] or 0) if nom == 'ref' else m['cand'] - m['prog']
                eh3 += abs(r) < 60 and m['A'] - m['prog'] >= 180
            print(f'texto «En hora» con ≥ 3 min reales ({nom}): {100 * eh3 / max(n, 1):.2f}% del tiempo en marcha')


def aplicar(mod, muestras_):
    for m in muestras_:
        m['cand'] = predecir(mod, m)
        m['banda'] = mod['franja'].get(clave_franja(m, m['cand']), (-120, 120))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('orden', choices=('entrenar', 'validar', 'medir'))
    ap.add_argument('--dsn', required=True); ap.add_argument('--gtfs', required=True)
    ap.add_argument('--desde', required=True); ap.add_argument('--hasta', required=True)
    ap.add_argument('--tablas'); ap.add_argument('--salida')
    a = ap.parse_args()
    pos, prev, oks = cargar(a.dsn, a.desde, a.hasta)
    stops, gt = gtfs(a.gtfs)
    sched, arr, tu, P = preparar(pos, prev, stops, gt)
    R, M = muestras(sched, arr, tu, P, stops, oks)
    dentro = lambda m: a.desde <= m['dia'] <= a.hasta
    R = [m for m in R if dentro(m)]; M = [m for m in M if dentro(m)]
    if a.orden == 'entrenar':
        mod = entrenar(R)
        mod.update(datos=f'{a.desde}..{a.hasta}', muestras=len(R))
        json.dump(mod, open(a.salida, 'w'), ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        print('celdas:', [len(t) for t in mod['tablas']], 'franjas:', len(mod['franja']))
    elif a.orden == 'validar':                      # dejando un día fuera
        por_dia = defaultdict(list)
        for m in R:
            por_dia[m['dia']].append(m)
        for d in sorted(por_dia):
            mod = entrenar([m for dd, l in por_dia.items() if dd != d for m in l])
            aplicar(mod, [m for m in M if m['dia'] == d] + por_dia[d])
        informe(M, R)
    else:
        mod = json.load(open(a.tablas))
        aplicar(mod, M + R)
        informe(M, R)


if __name__ == '__main__':
    main()
