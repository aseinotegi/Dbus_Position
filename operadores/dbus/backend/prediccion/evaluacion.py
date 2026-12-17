"""Evaluación de previsiones de llegada con el histórico real (backtesting).

Reproduce el pasado: en cada posición GPS recibida de cada viaje se pregunta «¿a qué hora llegará este bus a
cada una de sus próximas paradas?» usando solo lo que se sabía en ese momento, y se compara con la hora a la que
pasó de verdad (interpolada entre posiciones GPS, error típico de decenas de segundos).

Métodos comparados (todos con la misma información disponible al recibir la posición):

- **horario**: la hora programada en el GTFS, sin más.
- **dbus**: horario + el último retraso publicado por Dbus (TripUpdates), lo que hoy enseña la app oficial.
- **retraso_actual**: horario + el retraso del bus medido con su GPS en ese momento (adelanto/retraso real).
- **tramos**: posición del bus + tiempos de tramo del histórico (``modelo_tramos``) por tipo de día y hora.
  Para no hacer trampa, el modelo de cada día se entrena con los **demás** días (validación cruzada por día).

Regla de cabecera (``retraso_actual`` y ``tramos``): un bus parado en la primera parada no sale antes de su hora
programada. Sin ella, un bus esperando en cabecera parece ir adelantado. Los resultados se separan también por
situación (en cabecera / en ruta), porque ahí Dbus publica retrasos de varios minutos que no se cumplen.

Uso:  python -m operadores.dbus evaluar                       # últimos 7 días, todas las líneas
      python -m operadores.dbus evaluar --dias 14 --lineas 8,9,29
      python -m operadores.dbus evaluar --guardar-modelo      # además guarda el modelo con todos los días
      python -m operadores.dbus evaluar --calibracion datos/calibracion_llegadas.json   # margen de confianza

**LL-ANTES** (orden #264 de la dirección, definida en ``docs/modelos/experimentos/README.md``): de las previsiones
con 120–600 s restantes según la previsión de producción (``retraso_actual``, C), qué parte llega más de 60 s antes
de lo previsto. Se calcula para cada método sobre esa misma población, en total, por línea, franja, tipo de día y
parada (la franja, por la hora de paso prevista por C), con contadores de tamaño fijo.

El margen de confianza («4–7 min») se calibra con los errores de la previsión por GPS (ver ``margen.py``) y se
comprueba en el último día sin haberlo usado para calibrar.

Escribe ``evaluacion.md``, ``resumen.csv`` y ``evaluacion.json`` en ``datos/informes/evaluacion-<fecha>/``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from array import array
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.fuentes import cargar_gtfs
from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico import postgres as pg
from operadores.dbus.backend.prediccion import margen
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor, tipo_dia
from plataforma.comun.config import DATOS, INFORMES, MODELO_TRAMOS

try:
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo('Europe/Madrid')
except Exception:  # pragma: no cover - Windows sin tzdata
    LOCAL = None

METODOS = ('horario', 'dbus', 'retraso_actual', 'tramos')
NOMBRES = {'horario': 'Solo horario', 'dbus': 'Dbus (horario + su retraso)',
           'retraso_actual': 'Horario + retraso medido por GPS', 'tramos': 'Modelo de tramos (histórico)'}
HORIZONTES = ((0, 3), (3, 6), (6, 10), (10, 20), (20, 40), (40, 60))
FRANJAS = ((5, 7, '05–07'), (7, 10, '07–10'), (10, 13, '10–13'), (13, 16, '13–16'), (16, 20, '16–20'),
           (20, 24, '20–24'), (0, 5, '00–05'))
MAX_HORIZONTE_S = 3600
METODO_PRODUCCION = 'retraso_actual'      # lo que ve el usuario (C); ``tramos`` (D) es solo el respaldo del mapa
METODO_RESPALDO = 'tramos'
ANTES_UMBRAL_S = 60                       # LL-ANTES: el bus pasa más de esto antes de la hora prevista…
ANTES_RESTANTE_S = (120, 600)             # …cuando la previsión de producción decía que faltaban 2–10 min
ANTES_DIMENSIONES = ('linea', 'franja', 'dia', 'parada')
MIN_ANTES_PARADA = 100                    # previsiones mínimas para publicar una parada
MAX_ANTES_PARADAS = 200                   # paradas publicadas (las de más LL-ANTES)
CABECERA_M = 40          # a menos de esto de la primera parada, el bus está esperando para salir


def local(t):
    return t.astimezone(LOCAL) if LOCAL else t.astimezone()


def cubo_horizonte(segundos):
    m = segundos / 60
    return next((f'{a}–{b} min' for a, b in HORIZONTES if a <= m < b), None)


def franja(t_local):
    return next(n for a, b, n in FRANJAS if a <= t_local.hour < b)


# ---------------------------------------------------------------------------------------------- horario
def horario_del_viaje(gtfs, trip, fecha, rec):
    """Horas programadas (UTC) de cada parada del recorrido, o None si el horario del viaje no coincide con
    las paradas del trazado (variantes con paradas distintas)."""
    tiempos = gtfs.resumen.get('tiempos', {}).get(trip)
    if not tiempos or len(tiempos) != len(rec.paradas) or not fecha:
        return None
    if any(sid != rp[0] for (sid, _), rp in zip(tiempos, rec.paradas)):
        return None
    dia = datetime.strptime(fecha, '%Y%m%d')
    medianoche = dia.replace(tzinfo=LOCAL) if LOCAL else dia.astimezone()
    return [(medianoche + timedelta(seconds=sec)).astimezone(timezone.utc) for _, sec in tiempos]


def hora_programada_en(horario, rec, metros):
    """Hora programada interpolada en un punto del recorrido (entre las dos paradas que lo rodean)."""
    d = [p[1] for p in rec.paradas]
    if metros <= d[0]:
        return horario[0]
    for k in range(1, len(d)):
        if metros <= d[k]:
            tramo = d[k] - d[k - 1]
            f = (metros - d[k - 1]) / tramo if tramo > 0 else 1.0
            return horario[k - 1] + (horario[k] - horario[k - 1]) * f
    return horario[-1]


# ---------------------------------------------------------------------------------------------- modelo de tramos
def llegadas_tramos(pred, shape, rec, metros, t_utc):
    """{indice_parada: hora_prevista_utc} para las paradas por delante de ``metros``, encadenando tramos."""
    n = len(rec.paradas)
    i = rec.tramo_de(metros)
    salida = {}
    t = t_utc
    if i >= n - 1:
        return salida
    a = rec.paradas[i][1] if i >= 0 else 0.0
    b = rec.paradas[i + 1][1]
    dur, _ = pred.tiempo_tramo(shape, rec, i, local(t))
    t = t + timedelta(seconds=dur * ((b - metros) / (b - a) if b > a else 0.0))
    salida[i + 1] = t
    for k in range(i + 1, n - 1):
        dur, _ = pred.tiempo_tramo(shape, rec, k, local(t))
        t = t + timedelta(seconds=dur)
        salida[k + 1] = t
    return salida


# ---------------------------------------------------------------------------------------------- evaluación
class Resultados:
    """Errores (previsto − real, en segundos) agrupados. ``array('f')`` para que quepan millones en poca memoria."""

    def __init__(self):
        self.grupos = defaultdict(lambda: array('f'))
        self.contadores = defaultdict(int)
        self.antes = defaultdict(lambda: [0, 0])     # (dimensión, valor, método) -> [previsiones, llegó antes]

    def anotar_antes(self, errores, **dimensiones):
        """LL-ANTES: ``errores`` {método: previsto − real (s)} de una previsión de la población (2–10 min según C)."""
        for dim, valor in (('total', ''),) + tuple(dimensiones.items()):
            for metodo, error in errores.items():
                c = self.antes[(dim, valor, metodo)]
                c[0] += 1
                c[1] += error > ANTES_UMBRAL_S

    def resumen_antes(self):
        """LL-ANTES en total por método y, del método de producción y del respaldo, por línea, franja, día y parada."""
        def frac(dim, valor, metodo):
            n, k = self.antes.get((dim, valor, metodo), (0, 0))
            return round(k / n, 4) if n else None
        def bloque(dim, valor):
            return {'n': self.antes.get((dim, valor, METODO_PRODUCCION), (0, 0))[0],
                    **{m: frac(dim, valor, m) for m in METODOS}}
        salida = {'umbral_s': ANTES_UMBRAL_S, 'restante_s': list(ANTES_RESTANTE_S), 'poblacion': METODO_PRODUCCION,
                  'total': bloque('total', '')}
        for dim in ANTES_DIMENSIONES:
            valores = sorted({v for (d, v, m) in self.antes if d == dim and m == METODO_PRODUCCION}, key=str)
            salida[dim] = {v: bloque(dim, v) for v in valores}
        paradas = [(v, b) for v, b in salida['parada'].items() if b['n'] >= MIN_ANTES_PARADA]
        paradas.sort(key=lambda vb: -(vb[1][METODO_PRODUCCION] or 0))
        salida['parada'] = dict(paradas[:MAX_ANTES_PARADAS])
        return salida

    def anotar(self, metodo, error, **dimensiones):
        for dim, valor in dimensiones.items():
            self.grupos[(dim, valor, metodo)].append(error)
        self.grupos[('total', '', metodo)].append(error)

    def metricas(self, dim, valor, metodo):
        errores = self.grupos.get((dim, valor, metodo))
        if not errores:
            return None
        abs_ = sorted(abs(e) for e in errores)
        ordenados = sorted(errores)
        n = len(errores)

        def q(lista, p):
            return lista[min(n - 1, int(round(p * (n - 1))))]
        return {'n': n, 'mae_s': round(sum(abs_) / n, 1), 'mediana_abs_s': round(q(abs_, .5), 1),
                'p90_abs_s': round(q(abs_, .9), 1), 'sesgo_mediano_s': round(q(ordenados, .5), 1),
                'dentro_1min': round(sum(1 for e in abs_ if e <= 60) / n, 4),
                'dentro_2min': round(sum(1 for e in abs_ if e <= 120) / n, 4)}

    def valores(self, dim):
        return sorted({v for (d, v, _m) in self.grupos if d == dim})


HORIZONTE_PARADA_S = 600


def evaluar(gtfs, viajes, pasos_por_viaje, retrasos, modelos_por_fecha, lineas=None, calibrador=None,
            tablas_cabeceras=None, registro=None):
    """Previsiones de llegada en cada GPS recibido. ``registro`` (función, opcional), para la guarda de llegada de la
    adenda 2 de P2 (``evaluacion_llegada_paradas``): se llama, en cada GPS con retraso de Dbus vigente, con la
    previsión de C de **cada parada por delante** que tiene previsión de tramos, tenga o no paso observado:
    ``registro(clave, emitida, idx, stop_id, linea, fecha, prevista_C, real o None)``. No cambia lo que se puntúa."""
    res = Resultados()
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    predictores = {f: Predictor(gtfs, m) for f, m in modelos_por_fecha.items()}
    for clave, pasos in pasos_por_viaje.items():
        v = viajes[clave]
        info = gtfs.viaje(v['trip'])
        linea = nombre_linea.get(info['ruta'], info['ruta'])
        if lineas and linea not in lineas:
            continue
        res.contadores['viajes'] += 1
        rec = gtfs.recorrido_de_viaje(v['trip'])
        horario = horario_del_viaje(gtfs, v['trip'], v['fecha'], rec)
        if horario is None:
            res.contadores['viajes_sin_horario_compatible'] += 1
            continue
        observado = {idx: t for idx, _sid, t in pasos}
        pred = predictores.get(v['fecha'])
        _, situados = hist.pasos_de_viaje(gtfs, v['trip'], v['puntos'])
        for t_gps, metros, punto in situados:
            emitida = punto[4] if len(punto) > 4 and punto[4] else t_gps   # cuando el dato llegó de verdad
            en_cabecera = metros <= rec.paradas[0][1] + CABECERA_M
            delta_gps = (t_gps - hora_programada_en(horario, rec, metros)).total_seconds()
            salida_tramos = t_gps
            if en_cabecera:            # no sale antes de su hora (ni de lo que la línea suele salir tarde)
                from operadores.dbus.backend.prediccion import cabeceras as cab
                delta_gps = cab.retraso_en_cabecera((tablas_cabeceras or {}).get(v['fecha']), linea,
                                                    rec.paradas[0][0], delta_gps)
                salida_tramos = max(t_gps, horario[0])
            dbus = retrasos.vigente(clave, emitida)
            tramos = llegadas_tramos(pred, info['shape'], rec, max(metros, rec.paradas[0][1]), salida_tramos)                 if pred else {}
            t_loc = local(emitida)
            if registro is not None and dbus is not None:
                # Guarda de llegada: cada parada por delante con previsión, tenga o no paso propio (la verdad y la
                # ventana de 0–60 min las pone el árbol de las posiciones corregidas)
                for idx, (sid, d) in enumerate(rec.paradas):
                    if d > metros and tramos.get(idx) is not None:
                        registro(clave, emitida, idx, sid, linea, v['fecha'],
                                 horario[idx] + timedelta(seconds=delta_gps), observado.get(idx))
            for idx, t_real in observado.items():
                if rec.paradas[idx][1] <= metros:
                    continue
                horizonte = (t_real - emitida).total_seconds()
                if horizonte <= 0 or horizonte > MAX_HORIZONTE_S:
                    continue
                res.contadores['previsiones'] += 1
                if dbus is None:
                    res.contadores['sin_retraso_dbus'] += 1
                    continue       # comparación en igualdad: solo donde Dbus había publicado algo
                prog = horario[idx]
                previstas = {'horario': prog, 'dbus': prog + timedelta(seconds=dbus),
                             'retraso_actual': prog + timedelta(seconds=delta_gps), 'tramos': tramos.get(idx)}
                if previstas['tramos'] is None:
                    continue
                res.contadores['comparadas'] += 1
                dims = {'horizonte': cubo_horizonte(horizonte), 'linea': linea, 'franja': franja(t_loc),
                        'dia': tipo_dia(t_loc), 'fecha': v['fecha'],
                        'situacion': 'en cabecera' if en_cabecera else 'en ruta'}
                # Por parada de cada línea (panel: dónde fallamos), solo con la previsión hecha a ≤ 10 min: así el
                # error es el del tramo que llega a esa parada y no lo acumulado desde lejos
                if horizonte <= HORIZONTE_PARADA_S:
                    dims['parada'] = f'{linea}|{rec.paradas[idx][0]}'
                errores = {m: (t_prev - t_real).total_seconds() for m, t_prev in previstas.items()}
                for metodo, error in errores.items():
                    res.anotar(metodo, error, **dims)
                restante = (previstas[METODO_PRODUCCION] - emitida).total_seconds()
                if ANTES_RESTANTE_S[0] <= restante <= ANTES_RESTANTE_S[1]:
                    res.anotar_antes(errores, linea=linea, franja=franja(local(previstas[METODO_PRODUCCION])),
                                     dia=dims['dia'],
                                     parada=f'{linea}|{rec.paradas[idx][0]}')
                if calibrador is not None:
                    calibrador.anotar(v['fecha'], dims['situacion'], linea,
                                      (previstas['retraso_actual'] - emitida).total_seconds() / 60,
                                      (previstas['retraso_actual'] - t_real).total_seconds())
    return res


def modelos_validacion_cruzada(gtfs, viajes, pasos_por_viaje):
    """Para cada fecha, un modelo entrenado solo con las demás (evita evaluar con datos ya vistos)."""
    fechas = sorted({viajes[c]['fecha'] for c in pasos_por_viaje})
    modelos = {}
    for f in fechas:
        otros = {c: p for c, p in pasos_por_viaje.items() if viajes[c]['fecha'] != f}
        modelos[f] = hist.modelo_desde_pasos(gtfs, viajes, otros) if otros else None
    return modelos


# ---------------------------------------------------------------------------------------------- informe
def mmss(s):
    if s is None:
        return '—'
    signo = '−' if s < 0 else ''
    s = abs(int(round(s)))
    return f'{signo}{s // 60}:{s % 60:02d}'


def pct(x):
    return f'{100 * x:.0f} %'


def tabla(cabeceras, filas):
    out = ['| ' + ' | '.join(cabeceras) + ' |', '|' + '|'.join(' --- ' for _ in cabeceras) + '|']
    out += ['| ' + ' | '.join(str(c) for c in f) + ' |' for f in filas]
    return '\n'.join(out)


def construir_informe(res, contexto):
    l = [f"# Evaluación de previsiones de llegada · Dbus",
         '',
         f"Datos: {contexto['desde']} → {contexto['hasta']} (hora local) · fechas de servicio: "
         f"{', '.join(contexto['fechas'])} · líneas: {contexto['lineas']}",
         '',
         tabla(['Dato', 'Valor'], [
             ['Viajes con pasos por parada reconstruidos', contexto['viajes_con_pasos']],
             ['Viajes evaluados (horario compatible con el trazado)',
              res.contadores['viajes'] - res.contadores['viajes_sin_horario_compatible']],
             ['Previsiones posibles (posición → parada futura, ≤ 60 min)', res.contadores['previsiones']],
             ['… sin retraso de Dbus vigente (excluidas)', res.contadores['sin_retraso_dbus']],
             ['Previsiones comparadas', res.contadores['comparadas']]]),
         '',
         'Error = hora prevista − hora real de paso. **Positivo**: el bus llegó antes de lo previsto; '
         '**negativo**: llegó más tarde. Todas las previsiones se hacen al recibir cada posición GPS (≈1:45 después '
         'de que el bus estuviera allí) y solo con la información disponible en ese momento.',
         '']
    if not res.contadores['comparadas']:
        l.append('Todavía no hay previsiones comparables.')
        return '\n'.join(l)

    l += ['## 1. Resultado global', '',
          tabla(['Método', 'n', 'Error medio', 'Mediana', 'p90', '≤ 1 min', '≤ 2 min', 'Sesgo mediano'],
                [[NOMBRES[m], f"{x['n']:,}".replace(',', '.'), mmss(x['mae_s']), mmss(x['mediana_abs_s']),
                  mmss(x['p90_abs_s']), pct(x['dentro_1min']), pct(x['dentro_2min']), mmss(x['sesgo_mediano_s'])]
                 for m in METODOS if (x := res.metricas('total', '', m))]), '']

    l += ['## 2. Según la antelación (cuánto falta para que llegue)', '',
          'Error medio absoluto (m:ss) y, entre paréntesis, el % de previsiones a menos de 1 minuto.', '']
    filas = []
    for a, b in HORIZONTES:
        cubo = f'{a}–{b} min'
        celdas = [res.metricas('horizonte', cubo, m) for m in METODOS]
        if celdas[0]:
            filas.append([cubo, celdas[0]['n']] + [f"{mmss(c['mae_s'])} ({pct(c['dentro_1min'])})" for c in celdas])
    l += [tabla(['Antelación', 'n'] + [NOMBRES[m] for m in METODOS], filas), '']

    def por(dim, titulo, minimo=200, orden=None):
        filas = []
        valores = res.valores(dim)
        if orden:
            valores = [v for v in orden if v in valores]
        for v in valores:
            celdas = [res.metricas(dim, v, m) for m in METODOS]
            if celdas[0] and celdas[0]['n'] >= minimo:
                mejor = min(METODOS, key=lambda m: res.metricas(dim, v, m)['mae_s'])
                filas.append([v, celdas[0]['n']] + [mmss(c['mae_s']) for c in celdas] + [NOMBRES[mejor]])
        return [f'## {titulo}', '', tabla([dim.capitalize(), 'n'] + [NOMBRES[m] for m in METODOS] + ['Mejor'], filas)
                if filas else 'Sin datos suficientes.', '']

    l += por('situacion', '3. Bus esperando en cabecera o ya en ruta (error medio absoluto)',
             orden=['en cabecera', 'en ruta'])
    l += por('franja', '3b. Por franja horaria (error medio absoluto)', orden=[f[2] for f in FRANJAS])
    l += por('dia', '4. Por tipo de día (L laborable, S sábado, D domingo)', orden=['L', 'S', 'D'])
    l += por('fecha', '5. Por fecha de servicio')
    filas_linea = por('linea', '6. Por línea (error medio absoluto, mínimo 200 previsiones)')
    l += filas_linea
    l += ['## Cómo leerlo', '',
          '- Si **retraso_actual** gana a **dbus**, medir el retraso con el GPS (en segundos) ya mejora lo que '
          'publica Dbus (minutos enteros y con retardo).',
          '- **tramos** aprende cuánto tarda cada tramo según la hora; con pocos días todavía se apoya mucho en el '
          'horario y mejorará al acumular semanas. Es el que mejor debería capturar atascos habituales.',
          '- La «hora real» es interpolada entre GPS cada ~2 min: errores por debajo de ~30 s no son significativos.']
    l += seccion_antes(res.resumen_antes())
    return '\n'.join(l)


def seccion_antes(antes):
    """Informe de LL-ANTES (orden #264): el fallo que más duele, el bus que se va antes de lo dicho."""
    t = antes['total']
    if not t['n']:
        return []
    def p(x):
        return '—' if x is None else f'{100 * x:.1f} %'
    l = ['', '## 8. LL-ANTES: el bus llega antes de lo dicho', '',
         f"Previsiones con {antes['restante_s'][0] // 60}–{antes['restante_s'][1] // 60} min restantes según "
         f"la previsión de producción, C (lo que ve el usuario): {t['n']:_}. ".replace('_', '.') +
         f"Porcentaje en que el bus pasó más de {antes['umbral_s']} s antes de la hora prevista.", '',
         tabla(['Método', 'LL-ANTES'], [[NOMBRES[m], p(t[m])] for m in METODOS]), '']
    for dim, titulo, orden in (('franja', 'Por franja', [f[2] for f in FRANJAS]), ('dia', 'Por tipo de día', None),
                               ('linea', 'Por línea (mínimo 200)', None)):
        filas = [[v, antes[dim][v]['n'], p(antes[dim][v][METODO_PRODUCCION]), p(antes[dim][v][METODO_RESPALDO])]
                 for v in (orden or antes[dim]) if v in antes[dim] and antes[dim][v]['n'] >= 200]
        if filas:
            cab = 'Franja (hora de paso prevista por C)' if dim == 'franja' else dim.capitalize()
            l += [f'### {titulo}', '', tabla([cab, 'n', 'Producción (C)', 'Tramos (D)'], filas), '']
    return l


def filas_resumen(res):
    salida = []
    for dim in ('total', 'horizonte', 'situacion', 'franja', 'dia', 'fecha', 'linea', 'parada'):
        for v in res.valores(dim):
            for m in METODOS:
                x = res.metricas(dim, v, m)
                if x:
                    salida.append({'dimension': dim, 'valor': v, 'metodo': m, **x})
    return salida


def seccion_siguiente(siguiente):
    """Viajes que aún no han salido: horario frente al retraso heredado del viaje anterior del mismo coche."""
    h, a, c = siguiente.get('horario'), siguiente.get('anterior'), siguiente.get('cabeceras')
    if not (h and a):
        return ''
    filas = (('Solo horario', h), ('Retraso del viaje anterior (regla fija)', a))
    if c:
        filas += (('Espera aprendida en cada cabecera', c),)
    return '\n'.join(['', '## 6b. Viajes que aún no han salido', '',
                      'Paradas del viaje siguiente de cada coche, previstas mientras el bus aún hace el anterior '
                      f"({siguiente['pares']:_} pares de viajes).".replace('_', '.'), '',
                      tabla(['Método', 'n', 'Error medio', '≤ 1 min', '≤ 2 min', 'Sesgo mediano'],
                            [[nombre, f"{x['n']:_}".replace('_', '.'), mmss(x['mae_s']), pct(x['dentro_1min']),
                              pct(x['dentro_2min']), mmss(x['sesgo_mediano_s'])]
                             for nombre, x in filas]), ''])


def seccion_margen(comprobacion, tabla):
    if not comprobacion or not comprobacion.get('llegadas'):
        return ''
    l = ['', '## 7. Margen de confianza de la previsión por GPS', '',
         f"Intervalo entre los percentiles 10 y 90 del error, calibrado con {len(tabla['fechas'])} días y comprobado en "
         f"el {comprobacion['fecha']} (no usado para calibrar): la llegada real cayó dentro del margen el "
         f"**{pct(comprobacion['cobertura'])}** de {comprobacion['llegadas']:_} veces (objetivo: 80 %). ".replace('_', '.')
         + f"Anchura mediana del margen: {mmss(comprobacion['anchura_mediana_s'])}.", '',
         '| Faltan (previsto) | Margen típico en ruta | Margen en cabecera | Cobertura en el día de prueba |',
         '| --- | --- | --- | --- |']
    for t, cob in comprobacion['por_tramo'].items():
        def m(sit):
            f = tabla['situacion'].get(sit, {}).get(t)
            return f'{mmss(-f[2])} / +{mmss(-f[0])}' if f else '—'
        l.append(f'| {t} min | {m("en ruta")} | {m("en cabecera")} | {pct(cob)} |')
    l += ['', 'Margen expresado respecto a la hora prevista: «−1:00 / +2:30» = puede llegar hasta 1 min antes o '
          '2:30 después.']
    return '\n'.join(l)


def preparar(desde, hasta, dsn, mostrar=print):
    """Lo que necesita ``evaluar`` para la ventana [desde, hasta): GTFS, viajes, retrasos de Dbus, pasos, modelos de
    tramos por validación cruzada por día, cadena de viajes, observaciones de cabecera y tablas de cabecera de los
    demás días."""
    mostrar('Cargando GTFS…')
    gtfs = cargar_gtfs(DATOS)
    if not gtfs.disponible:
        raise RuntimeError(gtfs.mensaje)
    mostrar('Leyendo PostgreSQL…')
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
        retrasos = pg.cargar_retrasos(con, desde, hasta)
    mostrar(f'{len(viajes)} viajes. Reconstruyendo pasos por parada…')
    pasos = hist.calcular_pasos(gtfs, viajes)
    mostrar(f'{len(pasos)} viajes con pasos. Entrenando modelos (validación cruzada por día)…')
    modelos = modelos_validacion_cruzada(gtfs, viajes, pasos)
    from operadores.dbus.backend.prediccion import cabeceras as cab           # importan este módulo: aquí
    from operadores.dbus.backend.prediccion import viaje_anterior as va
    cadena = va.Cadena(gtfs)
    obs = cab.observaciones(gtfs, viajes, pasos, cadena)
    fechas_obs = sorted({o['fecha'] for o in obs})
    # Cada día se evalúa con la espera ajustada en los DEMÁS días; la tabla publicada usa todos
    tablas = {f: cab.ajustar(obs, excluir_fecha=f) for f in fechas_obs} if len(fechas_obs) >= 2 else None
    return gtfs, viajes, retrasos, pasos, modelos, cadena, obs, tablas


def ejecutar(dias=7, hasta=None, lineas=None, salida=INFORMES, dsn=None, guardar_modelo=False, calibracion=None,
             mostrar=print, cabeceras=None):
    """Evalúa, escribe el informe y devuelve un resumen con las métricas principales."""
    hasta = hasta or datetime.now(timezone.utc)
    desde = hasta - timedelta(days=dias)
    gtfs, viajes, retrasos, pasos, modelos, cadena, obs, tablas = preparar(desde, hasta, dsn, mostrar)
    mostrar('Evaluando…')
    calibrador = margen.Calibrador()
    from operadores.dbus.backend.prediccion import cabeceras as cab           # importan este módulo: aquí
    from operadores.dbus.backend.prediccion import viaje_anterior as va
    res = evaluar(gtfs, viajes, pasos, retrasos, modelos, lineas, calibrador, tablas_cabeceras=tablas)
    mostrar('Evaluando los viajes que aún no han salido (retraso del viaje anterior y espera en cabecera)…')
    res_sig = va.evaluar(gtfs, viajes, pasos, retrasos, cadena, vueltas=(va.VUELTA_MIN_S,),
                         calibrador=calibrador, tablas_cabeceras=tablas)
    tabla_cab = cab.ajustar(obs)
    siguiente = {'horario': res_sig.metricas('total', '', 'horario'),
                 'anterior': res_sig.metricas('total', '', f'anterior_{va.VUELTA_MIN_S}'),
                 'cabeceras': res_sig.metricas('total', '', 'cabeceras'),
                 'pares': res_sig.contadores['pares'], 'pares_cabeceras': len(obs)}

    fechas = sorted({viajes[c]['fecha'] for c in pasos})
    contexto = {'desde': local(desde).strftime('%d/%m %H:%M'), 'hasta': local(hasta).strftime('%d/%m %H:%M'),
                'fechas': fechas, 'lineas': ', '.join(sorted(lineas)) if lineas else 'todas',
                'viajes_con_pasos': len(pasos)}
    # Margen: se comprueba en el último día completo con lo calibrado en los anteriores; se publica con todos
    fechas_cal = calibrador.fechas()
    prueba = fechas_cal[-2] if len(fechas_cal) >= 3 else (fechas_cal[-1] if len(fechas_cal) >= 2 else None)
    comprobacion = calibrador.comprobar(calibrador.calibrar(excluir=prueba), prueba) if prueba else None
    tabla = calibrador.calibrar()
    texto = construir_informe(res, contexto) + seccion_siguiente(siguiente) + seccion_margen(comprobacion, tabla)
    carpeta = salida / f"evaluacion-{local(datetime.now(timezone.utc)):%Y%m%d-%H%M}"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / 'evaluacion.md').write_text(texto, encoding='utf-8')
    resumen = filas_resumen(res)
    with (carpeta / 'resumen.csv').open('w', newline='', encoding='utf-8-sig') as f:
        if resumen:
            w = csv.DictWriter(f, list(resumen[0]))
            w.writeheader()
            w.writerows(resumen)
    margen.guardar(tabla, carpeta / 'calibracion_llegadas.json')
    if calibracion:
        margen.guardar(tabla, calibracion)
    if cabeceras and obs:
        cab.guardar(tabla_cab, cabeceras)
    cab.guardar(tabla_cab, carpeta / 'cabeceras.json')
    (carpeta / 'evaluacion.json').write_text(json.dumps(
        {'contexto': contexto, 'contadores': dict(res.contadores), 'resumen': resumen, 'margen': comprobacion,
         'siguiente': siguiente},
        ensure_ascii=False, indent=1), encoding='utf-8')
    if guardar_modelo and pasos:
        modelo = hist.modelo_desde_pasos(gtfs, viajes, pasos, dias=dias)
        hist.guardar_modelo(modelo, MODELO_TRAMOS)
        mostrar(f"Modelo de tramos guardado en {MODELO_TRAMOS}: {modelo['viajes']} viajes, {modelo['pasos']} pasos")
    metricas = {m: res.metricas('total', '', m) for m in METODOS}
    return {'carpeta': str(carpeta), 'texto': texto, 'fechas': fechas, 'comparadas': res.contadores['comparadas'],
            'metodos': metricas, 'margen': comprobacion, 'siguiente': siguiente, 'resumen': resumen,
            'll_antes': res.resumen_antes()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dias', type=int, default=7, help='días hacia atrás desde --hasta (por defecto 7)')
    ap.add_argument('--hasta', help='fin del periodo, AAAA-MM-DD (por defecto, ahora)')
    ap.add_argument('--lineas', default='', help='líneas separadas por comas (por defecto todas)')
    ap.add_argument('--salida', type=Path, default=INFORMES)
    ap.add_argument('--dsn', help='conexión PostgreSQL (por defecto, la del contenedor)')
    ap.add_argument('--guardar-modelo', action='store_true',
                    help=f'guarda el modelo de tramos con todos los días en {MODELO_TRAMOS}')
    ap.add_argument('--calibracion', type=Path, help='guarda aquí también el margen de confianza (lo lee el mapa)')
    args = ap.parse_args()
    hasta = (datetime.strptime(args.hasta, '%Y-%m-%d').replace(tzinfo=timezone.utc) + timedelta(days=1)
             if args.hasta else None)
    lineas = {x.strip() for x in args.lineas.split(',') if x.strip()} or None
    try:
        r = ejecutar(args.dias, hasta, lineas, args.salida, args.dsn, args.guardar_modelo, args.calibracion,
                     mostrar=lambda t: print(t, flush=True))
    except RuntimeError as exc:
        ap.error(str(exc))
    print(r['texto'])
    print(f"\nInforme en {r['carpeta']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
