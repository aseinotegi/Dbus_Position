"""Margen de confianza de la llegada prevista («llega en 4–7 min»).

Se calibra con el histórico: para la previsión por GPS se guarda el error (previsto − real) de cada llegada,
agrupado por lo que faltaba según la previsión (que es lo que el mapa sabe en el momento), por situación (en
cabecera / en ruta) y por línea. El margen es el intervalo entre los percentiles 10 y 90 del error: si está bien
calibrado, la llegada real cae dentro el 80 % de las veces.

La calibración se comprueba sin trampas: se calcula con todos los días menos el último y se mide en el último.
"""

from __future__ import annotations

import bisect
import json
from array import array
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

LIMITES_MIN = (0, 2, 4, 6, 8, 10, 15, 20, 30, 45, 60)
PERCENTILES = (0.1, 0.5, 0.9)
MIN_SITUACION = 200
MIN_LINEA = 150
VERSION = 1


def tramo(minutos):
    """'4–6' para 5 minutos previstos; None fuera de 0–60."""
    if minutos < 0 or minutos >= LIMITES_MIN[-1]:
        return None
    i = bisect.bisect_right(LIMITES_MIN, minutos) - 1
    return f'{LIMITES_MIN[i]}–{LIMITES_MIN[i + 1]}'


def _q(valores, p):
    s = sorted(valores)
    return s[min(len(s) - 1, int(round(p * (len(s) - 1))))]


class Calibrador:
    def __init__(self):
        self.errores = defaultdict(lambda: array('f'))      # (fecha, situación, línea, tramo) -> errores (s)

    def anotar(self, fecha, situacion, linea, minutos_previstos, error_s):
        t = tramo(minutos_previstos)
        if t:
            self.errores[(fecha, situacion, linea, t)].append(error_s)

    def fechas(self):
        return sorted({k[0] for k in self.errores})

    def calibrar(self, excluir=None):
        por_sit = defaultdict(list)
        por_linea = defaultdict(list)
        for (fecha, sit, linea, t), errs in self.errores.items():
            if fecha == excluir:
                continue
            por_sit[(sit, t)].extend(errs)
            por_linea[(linea, sit, t)].extend(errs)
        tabla = {'version': VERSION, 'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                 'fechas': [f for f in self.fechas() if f != excluir], 'limites_min': list(LIMITES_MIN),
                 'percentiles': list(PERCENTILES), 'situacion': defaultdict(dict), 'linea': defaultdict(dict)}
        for (sit, t), errs in por_sit.items():
            if len(errs) >= MIN_SITUACION:
                tabla['situacion'][sit][t] = [round(_q(errs, p)) for p in PERCENTILES] + [len(errs)]
        for (linea, sit, t), errs in por_linea.items():
            if len(errs) >= MIN_LINEA:
                tabla['linea'][f'{linea}|{sit}'][t] = [round(_q(errs, p)) for p in PERCENTILES] + [len(errs)]
        tabla['situacion'] = dict(tabla['situacion'])
        tabla['linea'] = dict(tabla['linea'])
        return tabla

    def comprobar(self, tabla, fecha):
        """Cobertura real del margen en ``fecha`` (que no se usó para calibrar) y anchura mediana."""
        dentro = total = 0
        anchos = []
        por_tramo = defaultdict(lambda: [0, 0])
        por_situacion = defaultdict(lambda: [0, 0])
        for (f, sit, linea, t), errs in self.errores.items():
            if f != fecha:
                continue
            fila = fila_para(tabla, linea, sit, t)
            if not fila:
                continue
            lo, _med, hi = fila[:3]
            for e in errs:
                ok = lo <= e <= hi
                dentro += ok
                total += 1
                por_tramo[t][0] += ok
                por_tramo[t][1] += 1
                por_situacion[sit][0] += ok
                por_situacion[sit][1] += 1
            anchos.extend([hi - lo] * len(errs))
        return {'fecha': fecha, 'llegadas': total, 'cobertura': round(dentro / total, 3) if total else None,
                'anchura_mediana_s': _q(anchos, .5) if anchos else None,
                'por_situacion': {s: round(a / b, 3) for s, (a, b) in sorted(por_situacion.items()) if b},
                'por_tramo': {t: round(a / b, 3) for t, (a, b) in sorted(por_tramo.items(),
                                                                         key=lambda x: int(x[0].split('–')[0])) if b}}


def fila_para(tabla, linea, situacion, t):
    """Percentiles de la línea si hay datos suficientes; si no, los de la situación."""
    return (tabla.get('linea', {}).get(f'{linea}|{situacion}', {}).get(t)
            or tabla.get('situacion', {}).get(situacion, {}).get(t))


def intervalo(tabla, linea, situacion, minutos_previstos):
    """(mínimo, máximo) en minutos para la llegada, o None si no hay calibración para ese caso.

    El error es previsto − real, así que real = previsto − error: el p90 del error da el extremo temprano.
    """
    if not tabla:
        return None
    t = tramo(minutos_previstos)
    fila = fila_para(tabla, linea, situacion, t) if t else None
    if not fila:
        return None
    lo, _med, hi = fila[:3]
    return max(0.0, minutos_previstos - hi / 60), max(0.0, minutos_previstos - lo / 60)


def guardar(tabla, ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(tabla, ensure_ascii=False), encoding='utf-8')
    tmp.replace(ruta)


def cargar(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
