"""Espera real en cada cabecera, aprendida del histórico por línea y cabecera.

En las cabeceras el autobús tiene un colchón programado para recuperar el retraso del viaje anterior. Cada línea
lo usa a su manera: unas apuran y salen en cuanto llegan, otras esperan siempre un poco, otras salen tarde aunque
lleguen a tiempo. La regla fija de ``viaje_anterior`` (vuelta mínima de 60 s para todas) no lo recoge.

Para cada par de viajes consecutivos del mismo coche se mide, con los pasos reales por parada:

- ``retraso_llegada``: retraso del viaje anterior en sus últimas paradas (llegada a la cabecera);
- ``colchon``: lo que el horario deja entre la llegada programada del anterior y la salida del siguiente;
- ``retraso_salida``: retraso del siguiente en su primera parada observada tras salir (la 2.ª o 3.ª; en la
  primera el bus está parado y el paso es ambiguo).

Y se ajustan dos parámetros por línea y cabecera::

    retraso_salida = max(base, retraso_llegada − (colchón − vuelta))

``vuelta``: lo mínimo que el bus está en la cabecera aunque llegue tarde. ``base``: lo que sale tarde aunque
llegue con tiempo (0 = sale en hora). Con pocos datos se usa el ajuste de la línea y, si tampoco, el global.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion.viaje_anterior import MAX_COLCHON_S, VUELTA_MIN_S

VERSION = 1
BASES = tuple(range(0, 181, 15))            # s
VUELTAS = tuple(range(-60, 361, 30))        # s; negativa: sale antes de llegar más el colchón (recupera en ruta)
MIN_CABECERA = 40
MIN_LINEA = 60
MAX_RETRASO_S = 1800                       # pares con retrasos absurdos (GPS o viaje mal asignado): fuera


def _retraso_en(observado, horario, indices):
    for i in indices:
        if i in observado:
            return (observado[i] - horario[i]).total_seconds()
    return None


def observaciones(gtfs, viajes, pasos_por_viaje, cadena):
    """[{'linea', 'cabecera', 'fecha', 'colchon', 'retraso_llegada', 'retraso_salida'}] de los pares observados."""
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    salida = []
    for clave_a, v_a in viajes.items():
        trip_b = cadena.siguiente.get(v_a['trip'])
        clave_b = f"{trip_b}|{v_a['fecha']}"
        if not trip_b or clave_a not in pasos_por_viaje or clave_b not in pasos_por_viaje:
            continue
        rec_a, rec_b = gtfs.recorrido_de_viaje(v_a['trip']), gtfs.recorrido_de_viaje(trip_b)
        hor_a = ev.horario_del_viaje(gtfs, v_a['trip'], v_a['fecha'], rec_a) if rec_a else None
        hor_b = ev.horario_del_viaje(gtfs, trip_b, v_a['fecha'], rec_b) if rec_b else None
        if not (hor_a and hor_b) or len(hor_b) < 3:
            continue
        obs_a = {i: t for i, _s, t in pasos_por_viaje[clave_a]}
        obs_b = {i: t for i, _s, t in pasos_por_viaje[clave_b]}
        n = len(hor_a)
        llegada = _retraso_en(obs_a, hor_a, (n - 1, n - 2, n - 3))
        sale = _retraso_en(obs_b, hor_b, (1, 2))
        if llegada is None or sale is None or abs(llegada) > MAX_RETRASO_S or abs(sale) > MAX_RETRASO_S:
            continue
        info_b = gtfs.viaje(trip_b)
        salida.append({'linea': nombre_linea.get(info_b['ruta'], info_b['ruta']), 'cabecera': rec_b.paradas[0][0],
                       'fecha': v_a['fecha'], 'colchon': (hor_b[0] - hor_a[-1]).total_seconds(),
                       'retraso_llegada': llegada, 'retraso_salida': sale})
    return salida


def prever(base, vuelta, retraso_llegada, colchon):
    return max(base, retraso_llegada - max(0.0, colchon - vuelta))


def _ajustar_grupo(obs):
    """(base, vuelta, error medio) que minimizan el error absoluto medio del grupo."""
    mejor = None
    for base in BASES:
        for vuelta in VUELTAS:
            err = sum(abs(prever(base, vuelta, o['retraso_llegada'], o['colchon']) - o['retraso_salida'])
                      for o in obs) / len(obs)
            if mejor is None or err < mejor[2]:
                mejor = (base, vuelta, err)
    return mejor


def ajustar(obs, excluir_fecha=None):
    """Tabla {'cabeceras': {'linea|parada': [base, vuelta, n]}, 'lineas': {...}, 'global': [...]}."""
    obs = [o for o in obs if o['fecha'] != excluir_fecha]
    tabla = {'version': VERSION, 'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
             'fechas': sorted({o['fecha'] for o in obs}), 'pares': len(obs),
             'cabeceras': {}, 'lineas': {}, 'global': [0, VUELTA_MIN_S, 0]}
    if obs:
        b, v, _e = _ajustar_grupo(obs)
        tabla['global'] = [b, v, len(obs)]
    por_linea, por_cabecera = defaultdict(list), defaultdict(list)
    for o in obs:
        por_linea[o['linea']].append(o)
        por_cabecera[f"{o['linea']}|{o['cabecera']}"].append(o)
    for clave, grupo in por_linea.items():
        if len(grupo) >= MIN_LINEA:
            b, v, _e = _ajustar_grupo(grupo)
            tabla['lineas'][clave] = [b, v, len(grupo)]
    for clave, grupo in por_cabecera.items():
        if len(grupo) >= MIN_CABECERA:
            b, v, _e = _ajustar_grupo(grupo)
            tabla['cabeceras'][clave] = [b, v, len(grupo)]
    return tabla


def parametros(tabla, linea, cabecera):
    """(base, vuelta) de la cabecera, de la línea o globales; sin tabla, la regla fija."""
    if not tabla:
        return 0, VUELTA_MIN_S
    fila = (tabla['cabeceras'].get(f'{linea}|{cabecera}') or tabla['lineas'].get(linea) or tabla['global'])
    return fila[0], fila[1]


def retraso_en_cabecera(tabla, linea, cabecera, retraso_medido_s):
    """Retraso de un bus ya parado en su cabecera: no sale antes de su hora y, si la línea suele salir tarde
    aunque esté a tiempo, al menos con su ``base`` aprendida. Sin tabla, la regla de siempre (``max(0, …)``)."""
    base = parametros(tabla, linea, cabecera)[0] if tabla else 0
    return max(float(base), retraso_medido_s)


def retraso_salida(tabla, linea, cabecera, retraso_anterior_s, colchon_s):
    base, vuelta = parametros(tabla, linea, cabecera)
    return prever(base, vuelta, retraso_anterior_s, colchon_s)


def comparar(obs):
    """Error medio de la regla fija y de la aprendida, dejando fuera cada día al ajustar (sin trampas)."""
    errores = defaultdict(list)
    for fecha in sorted({o['fecha'] for o in obs}):
        tabla = ajustar(obs, excluir_fecha=fecha)
        for o in (o for o in obs if o['fecha'] == fecha):
            errores['fija'].append(abs(prever(0, VUELTA_MIN_S, o['retraso_llegada'], o['colchon']) - o['retraso_salida']))
            errores['aprendida'].append(abs(retraso_salida(tabla, o['linea'], o['cabecera'], o['retraso_llegada'],
                                                           o['colchon']) - o['retraso_salida']))
            errores['horario'].append(abs(o['retraso_salida']))
    return {m: {'n': len(e), 'mae_s': round(sum(e) / len(e), 1),
                'dentro_1min': round(sum(1 for x in e if x <= 60) / len(e), 3)} for m, e in errores.items() if e}


def guardar(tabla, ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(tabla, ensure_ascii=False), encoding='utf-8')
    tmp.replace(ruta)


def cargar(ruta):
    try:
        tabla = json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return tabla if tabla.get('version') == VERSION else None


def main():
    from operadores.dbus.backend.fuentes import cargar_gtfs
    from operadores.dbus.backend.historico import pasos_por_parada as hist
    from operadores.dbus.backend.historico import postgres as pg
    from operadores.dbus.backend.prediccion.viaje_anterior import Cadena
    from plataforma.comun.config import DATOS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dias', type=int, default=7)
    ap.add_argument('--guardar', type=Path, help='guarda aquí la tabla ajustada con todos los días')
    args = ap.parse_args()
    gtfs = cargar_gtfs(DATOS)
    hasta = datetime.now(timezone.utc)
    with pg.conectar() as con:
        viajes = pg.cargar_viajes(con, hasta - timedelta(days=args.dias), hasta)
    obs = observaciones(gtfs, viajes, hist.calcular_pasos(gtfs, viajes), Cadena(gtfs, MAX_COLCHON_S))
    print(json.dumps({'pares': len(obs), 'comparacion': comparar(obs)}, ensure_ascii=False))
    tabla = ajustar(obs)
    print('global', tabla['global'])
    for linea, fila in sorted(tabla['lineas'].items(), key=lambda x: -x[1][2])[:25]:
        print('linea', linea, fila)
    if args.guardar:
        guardar(tabla, args.guardar)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
