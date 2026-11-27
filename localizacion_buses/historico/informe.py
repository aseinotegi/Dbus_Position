"""Informe del histórico (SQLite): tramos entre paradas, puntualidad y calidad de las previsiones.

Uso:  python -m localizacion_buses historico                    # líneas 8, 9 y 29, últimos 28 días
      python -m localizacion_buses historico --lineas todas --dias 7
      python -m localizacion_buses historico --guardar-modelo   # además regenera datos/modelo_tramos.json
      python -m localizacion_buses historico --db otra.sqlite --salida informes/

Escribe ``informe_historico.md``, ``tramos.csv`` y ``pasos.csv`` en la carpeta de salida.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from localizacion_buses import LINEAS
from localizacion_buses.comun.config import DATOS, HISTORICO_DB, INFORMES, MODELO_TRAMOS
from localizacion_buses.comun.informes import Informe, dur, pct, porc
from localizacion_buses.historico import pasos_por_parada as hist
from localizacion_buses.historico.almacen import Almacen
from localizacion_buses.red_de_transporte.gtfs_estatico import GtfsEstatico

FRANJAS = [(5, 7, '05–07'), (7, 10, '07–10 punta'), (10, 13, '10–13'), (13, 16, '13–16 mediodía'),
           (16, 20, '16–20 tarde'), (20, 24, '20–24'), (0, 5, '00–05')]
HORIZONTES = [(0, 3), (3, 6), (6, 10), (10, 20), (20, 60)]


def franja(t_local):
    return next(n for a, b, n in FRANJAS if a <= t_local.hour < b)


def hora_programada(gtfs, trip, stop, ref_local):
    sec = gtfs.tiempo_en_parada(trip, stop)
    if sec is None:
        return None
    base = ref_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return min((base + timedelta(days=d, seconds=sec) for d in (-1, 0)), key=lambda t: abs((t - ref_local).total_seconds()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--db', type=Path, default=HISTORICO_DB)
    ap.add_argument('--lineas', default=','.join(LINEAS), help="líneas separadas por comas o 'todas'")
    ap.add_argument('--dias', type=int, default=28)
    ap.add_argument('--salida', type=Path, default=INFORMES)
    ap.add_argument('--guardar-modelo', action='store_true')
    args = ap.parse_args()
    if not args.db.exists():
        ap.error(f'No existe {args.db}. Arranca antes el servidor (guarda el histórico) o indica --db.')
    lineas = None if args.lineas == 'todas' else [l.strip() for l in args.lineas.split(',') if l.strip()]

    gtfs = GtfsEstatico.cargar(DATOS, lineas=tuple(lineas) if lineas else ())
    if not gtfs.disponible:
        ap.error(gtfs.mensaje)
    almacen = Almacen(args.db)
    con = almacen.lector()
    ahora = datetime.now(timezone.utc)
    print('Calculando pasos por parada…', flush=True)
    modelo, pasos = hist.construir(con, gtfs, dias=args.dias, lineas=None, ahora=ahora)
    if args.guardar_modelo and modelo['pasos']:
        hist.guardar_modelo(modelo, MODELO_TRAMOS)
        print(f'Modelo guardado: {modelo["viajes"]} viajes, {modelo["pasos"]} pasos')

    inf = Informe()
    inf.h1('Histórico Dbus: tramos, puntualidad y previsiones')
    r = almacen.resumen()
    inf.tabla(['Dato', 'Valor'], [
        ['Base de datos', f'{args.db.name} ({r["tamano_mb"]} MB)'],
        ['Periodo con posiciones', f'{r["desde"]} → {r["hasta"]}'],
        ['Posiciones distintas guardadas', r['posiciones']], ['Vehículos / viajes', f'{r["vehiculos"]} / {r["viajes"]}'],
        ['Consultas (con error)', f'{r["consultas"]} ({r["consultas_error"]})'],
        ['Cambios de retraso publicados', r['retrasos']], ['Predicciones guardadas', r['predicciones']],
        ['Viajes reconstruidos / pasos por parada', f'{modelo["viajes"]} / {modelo["pasos"]}'],
        ['Líneas del informe', ', '.join(lineas) if lineas else 'todas'],
    ])
    inf.p('Los pasos por parada se interpolan entre posiciones GPS separadas ~2 min: el error típico del '
          'instante de paso es de decenas de segundos. Mejora con más días (las medianas lo absorben).')

    # ------------------------------------------------------------------ cobertura diaria
    inf.h2('1. Cobertura por día')
    filas = []
    for dia, pos, veh, via in con.execute(
            "SELECT substr(gps_utc, 1, 10), COUNT(*), COUNT(DISTINCT vehiculo_id), COUNT(DISTINCT viaje_id)"
            " FROM posiciones GROUP BY 1 ORDER BY 1"):
        ok, tot = con.execute("SELECT SUM(estado = 'ok'), COUNT(*) FROM consultas WHERE substr(recepcion_utc,1,10) = ?"
                              " AND fuente != 'TripUpdates'", (dia,)).fetchone()
        filas.append([dia, pos, veh, via, porc(ok or 0, tot or 0)])
    inf.tabla(['Día (UTC)', 'Posiciones', 'Vehículos', 'Viajes', 'Consultas correctas'], filas)

    # ------------------------------------------------------------------ pasos y tramos
    filtro = (lambda l: True) if not lineas else (lambda l: l in lineas)
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen['rutas'].items()}
    filas_pasos, tramos = [], defaultdict(list)
    puntualidad = defaultdict(list)
    observado = {}                                    # (viaje, parada) -> instante de paso
    for viaje, lista in pasos.items():
        info = gtfs.viaje(viaje)
        linea = nombre_linea.get(info['ruta'], info['ruta'])
        for idx, sid, t in lista:
            observado[(viaje, sid)] = t
        if not filtro(linea):
            continue
        for idx, sid, t in lista:
            prog = hora_programada(gtfs, viaje, sid, t.astimezone())
            retraso = (t - prog).total_seconds() if prog else None
            filas_pasos.append([linea, viaje, idx, sid, t.isoformat(), round(retraso) if retraso is not None else ''])
            if retraso is not None and abs(retraso) < 3600:
                puntualidad[(linea, franja(t.astimezone()))].append(retraso)
        for (i1, s1, t1), (i2, s2, t2) in zip(lista, lista[1:]):
            d = (t2 - t1).total_seconds()
            if i2 == i1 + 1 and 0 < d < hist.MAX_TRAMO_S:
                tramos[(linea, info['shape'], info['destino'], i1, s1, s2)].append((d, franja(t1.astimezone())))

    inf.h2('2. Tramos entre paradas: dónde se pierde el tiempo')
    filas_t = []
    for (linea, shape, destino, i, s1, s2), muestras in tramos.items():
        if len(muestras) < 3:
            continue
        ds = [d for d, _ in muestras]
        rec = gtfs.recorrido(shape)
        dist = rec.paradas[i + 1][1] - rec.paradas[i][1] if rec else None
        tr = gtfs.trazado(shape)
        prog = (tr['tiempos'][i + 1] - tr['tiempos'][i]) if tr and tr.get('tiempos') and len(tr['tiempos']) > i + 1 else None
        med = pct(ds, .5)
        filas_t.append({'linea': linea, 'destino': destino, 'desde': gtfs.parada(s1)['nombre'], 'hasta': gtfs.parada(s2)['nombre'],
                        'metros': round(dist) if dist else '', 'n': len(ds), 'mediana_s': round(med),
                        'p25_s': round(pct(ds, .25)), 'p75_s': round(pct(ds, .75)), 'p90_s': round(pct(ds, .9)),
                        'programado_s': prog if prog is not None else '',
                        'exceso_s': round(med - prog) if prog else '',
                        'kmh': round(dist / med * 3.6, 1) if dist and med else ''})
    if filas_t:
        inf.p('**Tramos más lentos respecto al horario** (mediana observada − tiempo programado):')
        top = sorted((f for f in filas_t if f['exceso_s'] != ''), key=lambda f: -f['exceso_s'])[:15]
        inf.tabla(['Línea', '→ Destino', 'Tramo', 'm', 'n', 'Mediana', 'Programado', 'Exceso', 'km/h'],
                  [[f['linea'], f['destino'], f'{f["desde"]} → {f["hasta"]}', f['metros'], f['n'], dur(f['mediana_s']),
                    dur(f['programado_s']), dur(f['exceso_s']), f['kmh']] for f in top])
        inf.p('**Tramos más variables** (p75 − p25: lo impredecible, candidatos a explicar con la hora del día):')
        top = sorted(filas_t, key=lambda f: -(f['p75_s'] - f['p25_s']))[:10]
        inf.tabla(['Línea', 'Tramo', 'n', 'p25', 'Mediana', 'p75', 'p90'],
                  [[f['linea'], f'{f["desde"]} → {f["hasta"]}', f['n'], dur(f['p25_s']), dur(f['mediana_s']),
                    dur(f['p75_s']), dur(f['p90_s'])] for f in top])
    else:
        inf.p('Aún no hay suficientes tramos con 3 o más muestras. Deja el servicio recogiendo datos más tiempo.')

    inf.h2('3. Puntualidad frente al horario (paso observado − programado)')
    filas = []
    for (linea, fr), vals in sorted(puntualidad.items(), key=lambda x: (len(x[0][0]), x[0][0], x[0][1])):
        if len(vals) < 5:
            continue
        filas.append([linea, fr, len(vals), dur(pct(vals, .5)), dur(pct(vals, .9)),
                      porc(sum(1 for v in vals if v > 180), len(vals)), porc(sum(1 for v in vals if v < -60), len(vals))])
    inf.tabla(['Línea', 'Franja', 'Pasos', 'Retraso mediano', 'p90', '> 3 min tarde', '> 1 min antes'], filas) if filas \
        else inf.p('Sin datos suficientes todavía.')

    # ------------------------------------------------------------------ calidad de previsiones
    inf.h2('4. ¿Qué previsión acierta más? Modelo propio vs Dbus vs horario')
    errores = defaultdict(lambda: defaultdict(list))   # horizonte -> método -> [error_s]
    n_eval = 0
    sql = 'SELECT hecha_utc, viaje_id, linea, parada, eta_modelo_utc, eta_dbus_utc, eta_horario_utc FROM predicciones'
    for hecha, viaje, linea, parada, em, ed, eh in con.execute(sql):
        if not filtro(linea):
            continue
        t = observado.get((viaje, parada))
        if not t:
            continue
        h = (t - hist.parse_t(hecha)).total_seconds() / 60
        cubo = next((f'{a}–{b} min' for a, b in HORIZONTES if a <= h < b), None)
        if not cubo:
            continue
        n_eval += 1
        for metodo, valor in (('Modelo propio', em), ('Dbus (horario + retraso)', ed), ('Solo horario', eh)):
            if valor:
                errores[cubo][metodo].append((hist.parse_t(valor) - t).total_seconds())
    if n_eval:
        filas = []
        for a, b in HORIZONTES:
            cubo = f'{a}–{b} min'
            for metodo, vals in errores.get(cubo, {}).items():
                absv = [abs(v) for v in vals]
                filas.append([cubo, metodo, len(vals), dur(pct(absv, .5)), dur(pct(absv, .9)),
                              porc(sum(1 for v in absv if v <= 60), len(absv)), dur(pct(vals, .5))])
        inf.tabla(['Antelación', 'Método', 'n', 'Error mediano', 'Error p90', '≤ 1 min', 'Sesgo (+ tarde)'], filas)
        inf.p('Error = llegada prevista − paso observado (interpolado). Cada predicción se guardó al recibir una '
              'posición GPS nueva, antes de conocer el resultado.')
    else:
        inf.p('Aún no hay predicciones con paso observado. Se acumulan solas mientras el servidor funciona.')

    inf.h2('5. Posición estimada entre actualizaciones GPS')
    filas = []
    for a, b in ((0, 90), (90, 150), (150, 300), (300, 900)):
        vals = con.execute('SELECT ABS(error_m), ABS(avance_real_m) FROM evaluacion_posicion WHERE horizonte_s >= ? AND horizonte_s < ?'
                           + ('' if not lineas else f' AND linea IN ({",".join("?" * len(lineas))})'),
                           [a, b] + (lineas or [])).fetchall()
        if vals:
            em, eq = [v[0] for v in vals], [v[1] for v in vals]
            mejora = 1 - pct(em, .5) / pct(eq, .5) if pct(eq, .5) else None
            filas.append([f'{a}–{b} s', len(vals), f'{pct(em, .5):.0f} m', f'{pct(eq, .5):.0f} m',
                          f'{100 * mejora:.0f} %' if mejora is not None else '—'])
    if filas:
        inf.tabla(['Tiempo desde el último GPS', 'n', 'Error con estimación', 'Error dejando el bus quieto', 'Mejora'], filas)
        inf.p('«Dejando el bus quieto» es lo que hace hoy el mapa con la última posición publicada.')
    else:
        inf.p('Sin evaluaciones todavía.')

    # ------------------------------------------------------------------ salida
    salida = args.salida / ahora.astimezone().strftime('%Y%m%d-%H%M')
    salida.mkdir(parents=True, exist_ok=True)
    (salida / 'informe_historico.md').write_text(inf.texto(), encoding='utf-8')
    with (salida / 'tramos.csv').open('w', newline='', encoding='utf-8-sig') as f:
        if filas_t:
            w = csv.DictWriter(f, list(filas_t[0]))
            w.writeheader()
            w.writerows(filas_t)
    with (salida / 'pasos.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['linea', 'viaje_id', 'indice_parada', 'parada', 'paso_utc', 'retraso_s'])
        w.writerows(filas_pasos)
    print(inf.texto())
    print(f'Informe en {salida}')
    con.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
