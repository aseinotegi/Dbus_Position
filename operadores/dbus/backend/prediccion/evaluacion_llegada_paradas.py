"""Guarda de llegada de las posiciones de parada corregidas (adenda 2 de la ficha E-2026-12-17-P2, punto 4).

Las posiciones de parada cambian la llegada de producción (C): la proyección, los tiempos de tramo y la detección del
paso. Esta guarda compara la llegada calculada con las posiciones **antiguas** frente a la calculada con las
**corregidas**, en dos pasos, porque cada versión vive en su propio árbol (con y sin el PR de backend):

1. ``exportar``, una vez en cada árbol: las previsiones de C de ``evaluacion.evaluar`` (con los modelos de tramos
   y las esperas de cabecera de cada día entrenados con los demás) a un CSV comprimido, una fila por par (GPS,
   parada por delante con previsión y retraso de Dbus vigente), **tenga o no paso observado** en ese árbol (vacío si
   no). Así un par cuyo paso solo detectan las corregidas no sale de la población por las antiguas.
2. ``comparar`` (antiguas, corregidas):

   - **la misma verdad y la misma ventana**: el paso observado y la ventana de 0–60 min (``MAX_HORIZONTE_S``) salen
     solo del fichero de las corregidas; el paso de las antiguas no se usa;
   - **la misma población**: los pares (viaje, instante de recepción, parada del viaje) con paso de las corregidas en
     esa ventana y previsión de las dos versiones;
   - **sin el retraso de consulta** de 0–20 s: la llegada se calcula al recibir cada GPS;
   - por línea, las «≥ 300 llegadas» se cuentan en esa población común;
   - LL-ANTES con la definición del README: población pareada por el tiempo restante de la referencia (las
     antiguas) en [120, 600] s y franja de su hora prevista; cada versión con su propia previsión.

Umbrales (corregidas − antiguas): error absoluto mediano ≤ +2 s y p90 ≤ +5 s; cada línea con ≥ 300 llegadas,
mediana ≤ +10 s y p90 ≤ +30 s; LL-ANTES conjunto ≤ +0,2 pp, cada día ≤ +0,5 pp, cada línea con ≥ 300 ≤ +2 pp, franja
16–20 h ≤ +1 pp y cada línea prioritaria de #264 con ≥ 300 ≤ +1 pp.

Uso::

    python -m operadores.dbus.backend.prediccion.evaluacion_llegada_paradas exportar --dias 3 --hasta AAAA-MM-DD \\
        --dsn … --salida antiguas.csv.gz        (en el árbol sin el PR de backend; otra vez en el otro)
    python -m operadores.dbus.backend.prediccion.evaluacion_llegada_paradas comparar antiguas.csv.gz corregidas.csv.gz
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAMPOS = ('clave', 'emitida_ms', 'idx', 'parada', 'linea', 'fecha', 'prevista_ms', 'real_ms')
MIN_LLEGADAS_LINEA = 300
LINEAS_PRIORITARIAS = ('33', '13', '31', '24', '36', '46')     # orden #264
UMBRAL_MEDIANA_S, UMBRAL_P90_S = 2, 5
UMBRAL_LINEA_MEDIANA_S, UMBRAL_LINEA_P90_S = 10, 30
UMBRALES_ANTES_PP = {'total': 0.2, 'fecha': 0.5, 'linea': 2.0, 'franja': 1.0, 'prioritaria': 1.0}
ANTES_UMBRAL_S = 60
ANTES_RESTANTE_S = (120, 600)
FRANJA_TARDE = '16–20'
MAX_HORIZONTE_S = 3600          # como ``evaluacion.MAX_HORIZONTE_S``


def exportar(dias, hasta, dsn, salida, mostrar=print):
    """Escribe en ``salida`` (CSV gzip) las previsiones de C de los ``dias`` anteriores a ``hasta`` (datetime con
    zona) con su paso observado, según las posiciones de parada del árbol en que se ejecuta."""
    from operadores.dbus.backend.prediccion import evaluacion as ev
    gtfs, viajes, retrasos, pasos, modelos, _cadena, _obs, tablas = ev.preparar(
        hasta - timedelta(days=dias), hasta, dsn, mostrar)
    mostrar('Evaluando y exportando…')
    n = 0
    with gzip.open(salida, 'wt', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(CAMPOS)

        def registro(clave, emitida, idx, parada, linea, fecha, prevista, real):
            nonlocal n
            n += 1
            w.writerow((clave, round(emitida.timestamp() * 1000), idx, parada, linea, fecha,
                        round(prevista.timestamp() * 1000), '' if real is None else round(real.timestamp() * 1000)))

        ev.evaluar(gtfs, viajes, pasos, retrasos, modelos, tablas_cabeceras=tablas, registro=registro)
    return n


def filas(ruta):
    """Filas del fichero de ``exportar``: ((clave, emitida_ms, idx, parada), (linea, fecha, prevista_ms, real_ms o
    None))."""
    with gzip.open(ruta, 'rt', newline='', encoding='utf-8') as f:
        r = csv.reader(f)
        if tuple(next(r)) != CAMPOS:
            raise ValueError(f'{ruta}: cabecera inesperada')
        for c, e, i, p, lin, fe, pr, re in r:
            yield (c, int(e), int(i), p), (lin, fe, int(pr), int(re) if re else None)


def en_ventana(clave, valor):
    """Paso observado entre 0 y ``MAX_HORIZONTE_S`` después de recibir el GPS (la población de ``evaluar``)."""
    real = valor[3]
    return real is not None and 0 < real - clave[1] <= MAX_HORIZONTE_S * 1000


def leer(ruta, solo=None):
    """{clave: valor} del fichero; con ``solo`` (conjunto de claves), solo esas (para no cargar el de las antiguas
    entero, que trae todas las paradas por delante)."""
    return {k: v for k, v in filas(ruta) if solo is None or k in solo}


def comparar_ficheros(ruta_antiguas, ruta_corregidas):
    corregidas = {k: v for k, v in filas(ruta_corregidas) if en_ventana(k, v)}
    return comparar(leer(ruta_antiguas, solo=corregidas.keys()), corregidas)


def _q(ordenados, p):
    """Cuantil como ``evaluacion.Resultados.metricas`` (índice redondeado)."""
    return ordenados[min(len(ordenados) - 1, int(round(p * (len(ordenados) - 1))))]


def _errores(pares):
    """[(err_antiguas, err_corregidas)] en s -> mediana y p90 del error absoluto de cada versión y la diferencia."""
    a = sorted(abs(x) for x, _ in pares)
    c = sorted(abs(y) for _, y in pares)
    r = {'n': len(pares), 'antiguas': {'mediana_abs_s': _q(a, .5), 'p90_abs_s': _q(a, .9)},
         'corregidas': {'mediana_abs_s': _q(c, .5), 'p90_abs_s': _q(c, .9)}}
    r['dif_mediana_s'] = round(r['corregidas']['mediana_abs_s'] - r['antiguas']['mediana_abs_s'], 1)
    r['dif_p90_s'] = round(r['corregidas']['p90_abs_s'] - r['antiguas']['p90_abs_s'], 1)
    return r


def comparar(antiguas, corregidas):
    """Guarda de llegada con los dos diccionarios de ``leer``. Devuelve las cifras, los fallos y ``pasa``."""
    from operadores.dbus.backend.prediccion.evaluacion import franja, local
    corregidas = {k: v for k, v in corregidas.items() if en_ventana(k, v)}   # verdad y ventana: las corregidas
    comunes = antiguas.keys() & corregidas.keys()
    if not comunes:
        raise ValueError('sin pares comunes')
    total, por_linea = [], defaultdict(list)
    antes = defaultdict(lambda: [0, 0, 0])            # (dimensión, valor) -> [población, antiguas antes, corregidas]
    for k in comunes:
        linea, fecha, prev_c, real = corregidas[k]   # la verdad: el paso con las posiciones corregidas
        prev_a = antiguas[k][2]
        par = ((prev_a - real) / 1000, (prev_c - real) / 1000)
        total.append(par)
        por_linea[linea].append(par)
        restante = (prev_a - k[1]) / 1000            # población de LL-ANTES: el restante de la referencia
        if ANTES_RESTANTE_S[0] <= restante <= ANTES_RESTANTE_S[1]:
            fr = franja(local(datetime.fromtimestamp(prev_a / 1000, timezone.utc)))
            dims = [('total', ''), ('fecha', fecha), ('linea', linea), ('franja', fr)]
            if linea in LINEAS_PRIORITARIAS:
                dims.append(('prioritaria', linea))
            for d in dims:
                c = antes[d]
                c[0] += 1
                c[1] += par[0] > ANTES_UMBRAL_S
                c[2] += par[1] > ANTES_UMBRAL_S
    r = {'pares_comunes': len(comunes), 'solo_corregidas': len(corregidas) - len(comunes), 'error': _errores(total), 'lineas': {}, 'll_antes': {}}
    fallos = []
    if r['error']['dif_mediana_s'] > UMBRAL_MEDIANA_S:
        fallos.append(f"error mediano {r['error']['dif_mediana_s']:+} s (umbral +{UMBRAL_MEDIANA_S} s)")
    if r['error']['dif_p90_s'] > UMBRAL_P90_S:
        fallos.append(f"error p90 {r['error']['dif_p90_s']:+} s (umbral +{UMBRAL_P90_S} s)")
    for linea, pares in sorted(por_linea.items()):
        e = _errores(pares)
        e['con_umbral'] = len(pares) >= MIN_LLEGADAS_LINEA
        r['lineas'][linea] = e
        if e['con_umbral'] and (e['dif_mediana_s'] > UMBRAL_LINEA_MEDIANA_S or e['dif_p90_s'] > UMBRAL_LINEA_P90_S):
            fallos.append(f"línea {linea}: mediana {e['dif_mediana_s']:+} s, p90 {e['dif_p90_s']:+} s")
    for (dim, valor), (n, ka, kc) in sorted(antes.items()):
        dif_pp = round(100 * (kc - ka) / n, 2)
        con_umbral = (dim in ('total', 'fecha') or (dim == 'franja' and valor == FRANJA_TARDE)
                      or (dim in ('linea', 'prioritaria') and n >= MIN_LLEGADAS_LINEA))
        r['ll_antes'].setdefault(dim, {})[valor] = {'n': n, 'antiguas': round(ka / n, 4),
                                                    'corregidas': round(kc / n, 4), 'dif_pp': dif_pp,
                                                    'con_umbral': con_umbral}
        if con_umbral and dif_pp > UMBRALES_ANTES_PP[dim]:
            fallos.append(f"LL-ANTES {dim} {valor}: {dif_pp:+} pp (umbral +{UMBRALES_ANTES_PP[dim]} pp)")
    r['fallos'] = fallos
    r['pasa'] = not fallos
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='orden', required=True)
    ex = sub.add_parser('exportar')
    ex.add_argument('--dias', type=int, required=True)
    ex.add_argument('--hasta', required=True, help='día (AAAA-MM-DD, Madrid) en cuyas 00:00 acaba la ventana')
    ex.add_argument('--dsn')
    ex.add_argument('--salida', type=Path, required=True)
    co = sub.add_parser('comparar')
    co.add_argument('antiguas', type=Path)
    co.add_argument('corregidas', type=Path)
    args = ap.parse_args()
    if args.orden == 'exportar':
        from operadores.dbus.backend.prediccion.evaluacion import LOCAL
        hasta = datetime.strptime(args.hasta, '%Y-%m-%d').replace(tzinfo=LOCAL)
        n = exportar(args.dias, hasta, args.dsn, args.salida, mostrar=lambda t: print(t, flush=True))
        print(f'{n} previsiones en {args.salida}')
        return 0
    r = comparar_ficheros(args.antiguas, args.corregidas)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r['pasa'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
