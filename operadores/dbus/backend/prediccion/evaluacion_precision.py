"""Cifras públicas de precisión de la llegada («cómo de bien acertamos», #316).

Resume las previsiones de llegada de producción (C, ``retraso_actual``) exportadas por
``evaluacion_llegada_paradas exportar`` en un árbol con las posiciones de parada de producción. Usa la verdad y la
ventana del propio fichero: los pares (GPS, parada por delante) con paso observado entre 0 y 60 min después de
recibir el GPS, que es la población que puntúa ``evaluacion.evaluar`` para C.

Error = hora prevista − hora real de paso (negativo: el bus llega más tarde de lo dicho). Los cuantiles se calculan
como ``evaluacion.Resultados.metricas`` (índice redondeado).

Para no revelar el calendario de los días reservados, la salida **no lleva fechas ni recuentos exactos**: los
recuentos salen redondeados a una cifra significativa (2 000 000, 300 000), sin resolución para contar días, y no hay
desglose por fecha.

Uso::

    python -m operadores.dbus.backend.prediccion.evaluacion_precision fichero.csv.gz
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from operadores.dbus.backend.prediccion.evaluacion_llegada_paradas import (ANTES_RESTANTE_S, ANTES_UMBRAL_S,
                                                                          en_ventana, filas)

HORIZONTES_MIN = ((0, 3), (3, 6), (6, 10), (10, 20), (20, 40), (40, 60))   # como ``evaluacion.HORIZONTES``


def _q(ordenados, p):
    return ordenados[min(len(ordenados) - 1, int(round(p * (len(ordenados) - 1))))]


def redondear_recuento(n):
    """Recuento redondeado a una cifra significativa (1 849 000 -> 2 000 000; 251 000 -> 300 000)."""
    if n <= 0:
        return 0
    paso = 10 ** (len(str(int(n))) - 1)
    return int(round(n / paso)) * paso


def _resumen(errores):
    abs_ = sorted(abs(e) for e in errores)
    n = len(abs_)
    return {'mediana_abs_s': round(_q(abs_, .5), 1), 'p90_abs_s': round(_q(abs_, .9), 1),
            'sesgo_mediano_s': round(_q(sorted(errores), .5), 1),
            'dentro_1min_pc': round(100 * sum(1 for e in abs_ if e <= 60) / n, 1),
            'dentro_2min_pc': round(100 * sum(1 for e in abs_ if e <= 120) / n, 1)}


def cifras(pares):
    """``pares``: iterable de (clave, valor) como ``evaluacion_llegada_paradas.filas``. Devuelve las cifras de C
    sobre los pares con paso en la ventana de 0–60 min, sin fechas y con los recuentos redondeados."""
    errores, llegadas = [], set()
    por_horizonte = {h: [] for h in HORIZONTES_MIN}
    antes = [0, 0]                                  # población de LL-ANTES, de ellas el bus llega > 60 s antes
    for clave, valor in pares:
        if not en_ventana(clave, valor):
            continue
        emitida, prevista, real = clave[1], valor[2], valor[3]
        error = (prevista - real) / 1000
        errores.append(error)
        llegadas.add((clave[0], clave[2]))          # (viaje, parada del viaje): una llegada real
        horizonte_min = (real - emitida) / 60000
        h = next((h for h in HORIZONTES_MIN if h[0] <= horizonte_min < h[1]), None)
        if h:
            por_horizonte[h].append(error)
        if ANTES_RESTANTE_S[0] <= (prevista - emitida) / 1000 <= ANTES_RESTANTE_S[1]:
            antes[0] += 1
            antes[1] += error > ANTES_UMBRAL_S
    if not errores:
        raise ValueError('sin previsiones con paso en la ventana')
    r = _resumen(errores)
    r['llega_antes_pc'] = round(100 * antes[1] / antes[0], 1) if antes[0] else None
    r['previsiones_aprox'] = redondear_recuento(len(errores))
    r['llegadas_aprox'] = redondear_recuento(len(llegadas))
    r['por_antelacion'] = {f'{a}–{b} min': _resumen(e) for (a, b), e in por_horizonte.items() if e}
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('fichero', type=Path, help='CSV gzip de evaluacion_llegada_paradas exportar')
    args = ap.parse_args()
    print(json.dumps(cifras(filas(args.fichero)), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
