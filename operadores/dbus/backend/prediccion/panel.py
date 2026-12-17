"""Instantánea del panel de métricas (``/analitica`` en el mapa), que escribe cada noche el análisis diario.

- ``panel/panel.json``: la foto de la ventana analizada (últimos ANALISIS_DIAS días): global por método, desgloses
  (horizonte, franja, día, situación, día de servicio), cada línea, cada parada de cada línea, posición en el
  mapa, margen de confianza, letrero y volumen de datos.
- ``panel/lineas.jsonl``: una línea por día con las cifras de cada línea, para ver su tendencia. La primera vez se
  rellena con los informes que ya existen (``informes/evaluacion-AAAAMMDD-HHMM/resumen.csv``).

La evolución global ya está en ``metricas_diarias.jsonl``. Todo son agregados: ningún dato de viajeros.

El panel dice qué método es el de producción (``metodo_produccion``: lo que ve el usuario) y cuál solo el respaldo,
publica LL-ANTES y MAPA-DETRÁS (orden #264) y **no** da el desglose por fecha de los días recientes que pueden estar
reservados para el veredicto (``ocultar_fechas`` con la regla de ``evaluacion_reservados``, que no usa ninguna lista).
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

METODOS = ('retraso_actual', 'tramos', 'dbus', 'horario')
DESGLOSES = ('horizonte', 'franja', 'dia', 'situacion', 'fecha')
CAMPOS = ('n', 'mae_s', 'mediana_abs_s', 'p90_abs_s', 'sesgo_mediano_s', 'dentro_1min', 'dentro_2min')
MIN_PARADA = 50          # llegadas mínimas para opinar de una parada
VERSION = 1


def _num(x):
    """Las filas vienen como números (análisis) o como texto (resumen.csv de informes antiguos)."""
    if isinstance(x, str):
        try:
            return float(x) if any(c in x for c in '.eE') else int(x)
        except ValueError:
            return None
    return x


def agrupar(filas, dimension):
    """{valor: {método: {n, mae_s, …}}} de una dimensión del resumen de ``evaluacion``."""
    salida = {}
    for f in filas:
        if f['dimension'] != dimension or f['metodo'] not in METODOS:
            continue
        salida.setdefault(str(f['valor']), {})[f['metodo']] = {c: _num(f.get(c)) for c in CAMPOS}
    return salida


def resumen_lineas(filas, por_linea_posicion=None):
    """Por línea: nuestro error (GPS), el de Dbus y el del horario, y el error de posición en el mapa."""
    pos = por_linea_posicion or {}
    salida = {}
    for linea, m in agrupar(filas, 'linea').items():
        g = m.get('retraso_actual')
        if not g:
            continue
        salida[linea] = {'n': g['n'], 'gps_mae_s': g['mae_s'], 'gps_2min': g['dentro_2min'],
                         'gps_sesgo_s': g['sesgo_mediano_s'],
                         'tramos_mae_s': (m.get('tramos') or {}).get('mae_s'),
                         'dbus_mae_s': (m.get('dbus') or {}).get('mae_s'),
                         'dbus_2min': (m.get('dbus') or {}).get('dentro_2min'),
                         'horario_mae_s': (m.get('horario') or {}).get('mae_s'),
                         'pos_mediana_m': (pos.get(linea) or {}).get('error_mediano_m'),
                         'pos_p90_m': (pos.get(linea) or {}).get('error_p90_m')}
    for linea, p in pos.items():         # líneas con posición pero sin llegadas comparables
        salida.setdefault(linea, {'n': 0, 'pos_mediana_m': p.get('error_mediano_m'),
                                  'pos_p90_m': p.get('error_p90_m')})
    return salida


def resumen_paradas(filas, nombre_parada=lambda _sid: None):
    """Cada parada de cada línea (previsión hecha a ≤ 10 min), peor primero."""
    salida = []
    for valor, m in agrupar(filas, 'parada').items():
        g = m.get('retraso_actual')
        if not g or (g['n'] or 0) < MIN_PARADA or '|' not in valor:
            continue
        linea, sid = valor.split('|', 1)
        salida.append({'linea': linea, 'parada': sid, 'nombre': nombre_parada(sid) or sid, 'n': g['n'],
                       'gps_mae_s': g['mae_s'], 'gps_2min': g['dentro_2min'], 'gps_sesgo_s': g['sesgo_mediano_s'],
                       'dbus_mae_s': (m.get('dbus') or {}).get('mae_s')})
    salida.sort(key=lambda p: -p['gps_mae_s'])
    return salida


PRODUCCION = {'metodo': 'retraso_actual', 'nombre': 'Horario + retraso medido por GPS (lo que ve el usuario)',
              'respaldo': 'tramos', 'nombre_respaldo': 'Modelo de tramos (solo si no hay horario compatible)'}


def construir(llegadas, posicion, pasos, *, dias, generado_utc, nombre_parada=lambda _sid: None):
    filas = llegadas.get('resumen') or []
    margen = llegadas.get('margen') or {}
    pos_mapa = (posicion or {}).get('estrategias', {}).get('continuo_sin_retroceso')
    siguiente = llegadas.get('siguiente') or {}
    return {
        'version': VERSION, 'generado_utc': generado_utc, 'ventana_dias': dias, 'fechas': llegadas.get('fechas'),
        'global': {m: llegadas['metodos'].get(m) for m in METODOS},
        'metodo_produccion': PRODUCCION,
        'desgloses': {d: agrupar(filas, d) for d in DESGLOSES},
        'lineas': resumen_lineas(filas, (posicion or {}).get('por_linea')),
        'paradas': resumen_paradas(filas, nombre_parada),
        'posicion': {'mapa': pos_mapa, 'estrategias': (posicion or {}).get('estrategias'),
                     'parado': (posicion or {}).get('parado'), 'detras': (posicion or {}).get('mapa_detras')},
        'll_antes': llegadas.get('ll_antes'),
        'margen': {k: margen.get(k) for k in ('fecha', 'llegadas', 'cobertura', 'anchura_mediana_s', 'por_tramo')},
        'siguiente': {k: (siguiente.get(k) or {}).get('mae_s') for k in ('horario', 'anterior', 'cabeceras')},
        'pasos': pasos,
        'volumen': {'llegadas_comparadas': llegadas.get('comparadas'), 'dias_servicio': len(llegadas.get('fechas') or []),
                    'pasos_medidos': ((pasos or {}).get('letrero') or {}).get('n'),
                    'posiciones_evaluadas': sum(p.get('n', 0) for p in ((posicion or {}).get('por_linea') or {}).values())},
    }


def ocultar_fechas(contenido, fechas, regla):
    """Quita del desglose por fecha las ``fechas`` (AAAAMMDD) y dice cuántas y con qué regla. ``fechas`` debe salir
    solo de la fecha de la pasada: con una lista de días reservados, lo ocultado revelaría cuáles son."""
    por_fecha = contenido['desgloses'].get('fecha') or {}
    quitadas = [f for f in por_fecha if f in fechas]
    for f in quitadas:
        del por_fecha[f]
    contenido['fechas_ocultas'] = {'n': len(quitadas), 'regla': regla}
    return contenido


def fila_serie(fecha, filas, por_linea_posicion=None):
    """Lo que se guarda cada día de cada línea para su tendencia."""
    lineas = {}
    for linea, x in resumen_lineas(filas, por_linea_posicion).items():
        lineas[linea] = {k: x.get(k) for k in ('n', 'gps_mae_s', 'gps_2min', 'dbus_mae_s', 'horario_mae_s',
                                               'pos_mediana_m') if x.get(k) is not None}
    return {'fecha': fecha, 'lineas': lineas}


INFORME = re.compile(r'^evaluacion-(\d{4})(\d{2})(\d{2})-(\d{4})$')


def informes_por_dia(carpeta):
    """{AAAA-MM-DD: carpeta del último informe de llegadas de ese día}."""
    dias = {}
    for c in sorted(Path(carpeta).glob('evaluacion-*')):
        m = INFORME.match(c.name)
        if m and c.is_dir() and (c / 'resumen.csv').exists():
            dias[f'{m[1]}-{m[2]}-{m[3]}'] = c          # orden por nombre: el último del día gana
    return dias


def leer_serie(ruta):
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    return [json.loads(l) for l in ruta.read_text(encoding='utf-8').splitlines() if l.strip()]


def guardar_serie(ruta, fila, informes=None):
    """Añade (o sustituye) el día ``fila['fecha']``. Si la serie no existe, la rellena antes con los informes."""
    ruta = Path(ruta)
    serie = {f['fecha']: f for f in leer_serie(ruta)}
    if not serie and informes is not None:
        for fecha, carpeta in informes_por_dia(informes).items():
            with (carpeta / 'resumen.csv').open(encoding='utf-8-sig', newline='') as f:
                serie[fecha] = fila_serie(fecha, list(csv.DictReader(f)))
    serie[fila['fecha']] = fila
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix('.tmp')
    temporal.write_text(''.join(json.dumps(serie[k], ensure_ascii=False) + '\n' for k in sorted(serie)),
                        encoding='utf-8')
    temporal.replace(ruta)


def guardar_panel(ruta, panel):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix('.tmp')
    temporal.write_text(json.dumps(panel, ensure_ascii=False), encoding='utf-8')
    temporal.replace(ruta)           # el mapa nunca lee un fichero a medio escribir
