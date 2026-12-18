"""¿Cómo dibujar el bus entre dos GPS? Comparación de estrategias con el histórico real.

Cada posición de Dbus llega ~1:46 después de tomarse y la siguiente llega ~2 min más tarde. Entre una y otra, el
mapa puede dejar el bus quieto o estimar su avance. Se reproduce el pasado: en cada instante (cada 10 s) se mira
dónde dibujaría el bus cada estrategia, usando solo lo recibido hasta entonces, y dónde estaba de verdad
(interpolado entre el GPS anterior y el posterior, que en el pasado sí conocemos).

Estrategias:
- **quieto**: la última posición recibida.
- **continuo_recepcion**: avance continuo desde que se recibe el GPS: 2 paradas como máximo, se detiene a los 4 min.
- **continuo_gps**: avance continuo contando también el retraso de publicación (desde la hora del GPS), con el
  tope de paradas del mapa (``MAX_PARADAS_ADELANTE``).
- **tope2_sin_retroceso**, **tope3_sin_retroceso**: como el mapa, con 2 (lo que hacía hasta el 9/12/2026) o 3 paradas.
- **paso_intermedio**: a los 60 s de recibirlo, un único salto a la posición estimada (máximo 1 parada).
- **por_paradas**: el bus solo salta a la parada siguiente cuando la estimación indica que ya la ha pasado
  (con 40 m de margen), como mucho una parada por delante.
- **…_sin_retroceso**: igual, pero si el GPS nuevo (que ya tiene ~1:46) queda por detrás de lo dibujado, el bus
  espera donde está hasta que la estimación lo alcanza: nunca vuelve atrás.

El salto se mide con lo que cada estrategia dibujaría al llegar el GPS siguiente (no con el GPS crudo).

Métricas: error en metros frente a la posición real; al llegar el GPS siguiente, tamaño del salto y porcentaje de
retrocesos (el bus «vuelve atrás» más de 25 m), que es lo que el usuario percibe como fallo.

«Parado en el mapa» (lo que ve el director en la calle) se desglosa, para la estrategia del mapa, por causa
(``causa_parado``), por línea y por hora local; y el tiempo total con el bus dibujado quieto se reparte entre bus
realmente parado, bus lento y bus en marcha.

**MAPA-DETRÁS** (orden #264, definida en ``docs/modelos/experimentos/README.md``): parte de los instantes en que el
bus se dibuja más de 150 m por detrás de donde está; para cada estrategia en total y, para la del mapa, por línea,
franja y parada (la siguiente por delante de la posición real), con contadores de tamaño fijo.

**Pausas en paradas y semáforos (#326)**: ``--pausas semaforos.json`` mide solo la estrategia del mapa, o un
candidato (``--candidato modulo.py:fabrica``), con PARADO-FUERA, LENTO-FUERA y las guardas de la ficha
E-2026-12-17-P1 (ver el bloque «Pausas del bus dibujado» abajo).

Uso:  python -m operadores.dbus evaluar-posicion --dias 7
      python -m operadores.dbus evaluar-posicion --dias 7 --pausas semaforos.json [--candidato c.py:fabrica | plan]
             [--retraso-consulta 20] [--navegador actual|plan]

Con ``--pausas``, el servidor ve cada GPS con el retraso de consulta simulado de la adenda 2 de P2 (por defecto
0–20 s; ``--retraso-consulta 0`` da las cifras de P1) y ``--candidato plan`` es el dibujo de #337 con su anclaje.
La guarda de llegada de las posiciones de parada está en ``evaluacion_llegada_paradas``.
"""

from __future__ import annotations

import argparse
import bisect
import math
from array import array
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.fuentes import cargar_gtfs
from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico import postgres as pg
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion.tiempos_de_tramo import MAX_PARADAS_ADELANTE, Predictor
from plataforma.comun.config import DATOS, INFORMES

ESTRATEGIAS = ('quieto', 'continuo_recepcion', 'continuo_gps', 'continuo_sin_retroceso', 'tope2_sin_retroceso',
               'tope3_sin_retroceso', 'paso_intermedio', 'por_paradas', 'paradas_sin_retroceso')
SIN_RETROCESO = {'continuo_sin_retroceso', 'tope2_sin_retroceso', 'tope3_sin_retroceso', 'paradas_sin_retroceso'}
# Paradas por delante del último GPS que puede adelantarse la estimación continua
TOPES = {'continuo_gps': MAX_PARADAS_ADELANTE, 'continuo_sin_retroceso': MAX_PARADAS_ADELANTE,
         'tope2_sin_retroceso': 2, 'tope3_sin_retroceso': 3}
ESTRATEGIA_MAPA = 'continuo_sin_retroceso'      # la que usa el mapa
NOMBRES = {'quieto': 'Quieto en el último GPS', 'continuo_recepcion': 'Continuo desde la recepción',
           'continuo_gps': 'Continuo desde la hora GPS',
           'continuo_sin_retroceso': 'Continuo desde la hora GPS, sin retroceder (mapa)',
           'tope2_sin_retroceso': 'Igual, con tope de 2 paradas (hasta el 9/12/2026)',
           'tope3_sin_retroceso': 'Igual, con tope de 3 paradas',
           'paso_intermedio': 'Un paso intermedio a los 60 s',
           'por_paradas': 'Por paradas (solo si ya la ha pasado)',
           'paradas_sin_retroceso': 'Por paradas, sin retroceder'}
PASO_S = 10
MAX_ESPERA_S = 300          # más allá de 5 min sin GPS nuevo no se evalúa
RETENER_S = 240
MARGEN_PARADA_M = 40
RETROCESO_M = 25
PARADO_M = 5                # en 10 s el bus dibujado se mueve menos que esto…
MOVIENDOSE_M = 30           # …mientras el real avanza más que esto: «parado en el mapa»
PARADAS_CURVA = MAX_PARADAS_ADELANTE + 2   # la curva prevista llega más allá del tope
# Por qué el mapa deja quieto un bus que de verdad avanza; se aplica la primera que se cumple
CAUSAS_PARADO = ('cabecera', 'sin_gps_reciente', 'sin_retroceso', 'tope_paradas', 'final_recorrido',
                 'estimacion_lenta')
NOMBRES_CAUSA = {'cabecera': 'Espera en cabecera a su hora de salida',
                 'sin_gps_reciente': f'Sin GPS nuevo desde hace más de {RETENER_S // 60} min (estimación detenida)',
                 'sin_retroceso': 'Esperando a que la estimación alcance lo ya dibujado (no retrocede)',
                 'tope_paradas': f'Tope de {MAX_PARADAS_ADELANTE} paradas por delante del GPS',
                 'final_recorrido': 'Fin del recorrido o de la curva prevista',
                 'estimacion_lenta': 'Los tiempos de tramo prevén el bus casi quieto (parada o tramo lento)'}
DETRAS_M = 150             # MAPA-DETRÁS: dibujado más de esto por detrás del real
MIN_DETRAS_PARADA = 100    # instantes mínimos para publicar una parada
MAX_DETRAS_PARADAS = 200   # paradas publicadas (las de más MAPA-DETRÁS)
MIN_PARADO_LINEA = 100      # pasos en movimiento mínimos para dar el desglose de una línea


def curva_avance(pred, shape, rec, metros, t_inicio):
    """[(instante_utc, metros)] previstos desde ``metros`` a lo largo de las próximas paradas (tiempos de tramo)."""
    puntos = [(t_inicio, metros)]
    n = len(rec.paradas)
    i = rec.tramo_de(metros)
    t = t_inicio
    for k in range(i, min(n - 1, i + PARADAS_CURVA)):
        a = rec.paradas[k][1] if k >= 0 else 0.0
        b = rec.paradas[k + 1][1]
        dur, _ = pred.tiempo_tramo(shape, rec, k, ev.local(t))
        desde = max(metros, a)
        t = t + timedelta(seconds=dur * ((b - desde) / (b - a) if b > a else 0.0))
        puntos.append((t, b))
    return puntos


def en(curva, instante):
    """Metros de la curva en ``instante`` (interpolación lineal; constante fuera de rango)."""
    if instante <= curva[0][0]:
        return curva[0][1]
    for (t1, m1), (t2, m2) in zip(curva, curva[1:]):
        if instante <= t2:
            f = (instante - t1).total_seconds() / max(1e-6, (t2 - t1).total_seconds())
            return m1 + (m2 - m1) * f
    return curva[-1][1]


def paradas_delante(rec, metros, n):
    """Metros de la n-ésima parada por delante de ``metros`` (o el final del recorrido)."""
    delante = [d for _, d in rec.paradas if d > metros + 5]
    return delante[n - 1] if len(delante) >= n else rec.largo


class Acumulador:
    def __init__(self):
        self.errores = defaultdict(list)          # estrategia -> [error_m]
        self.por_espera = defaultdict(list)       # (estrategia, tramo de espera) -> [error_m]
        self.saltos = defaultdict(list)           # estrategia -> [salto_m al llegar el GPS siguiente]
        self.por_linea = defaultdict(lambda: array('f'))   # línea -> [error_m] de la estrategia del mapa (panel)
        self.parado = defaultdict(lambda: [0, 0])  # estrategia -> [pasos parado en el mapa, pasos con el real moviéndose]
        # Estrategia del mapa: pasos con el real moviéndose y causas del parado, en total, por línea y por hora local
        self.movimiento = defaultdict(int)        # ('total' | ('linea', l) | ('hora', h)) -> pasos
        self.causas = defaultdict(int)            # (grupo, causa) -> pasos parado en el mapa
        self.quieto = defaultdict(int)            # 'realmente_parado' | 'lento' | 'en_marcha' -> pasos dibujado quieto
        self.detras = defaultdict(lambda: [0, 0])  # (estrategia, dimensión, valor) -> [instantes, por detrás > 150 m]

    def anotar_detras(self, estrategia, detras, **dimensiones):
        for dim, valor in (('total', ''),) + tuple(dimensiones.items()):
            c = self.detras[(estrategia, dim, valor)]
            c[0] += 1
            c[1] += detras


def causa_parado(*, tau, recibido, salida, t_gps, base, crudo, estimado, tope, final):
    """Por qué la estrategia del mapa no mueve el bus en el paso que acaba en ``tau`` (instantes en UTC).

    ``base``: lo dibujado antes de llegar el GPS (None si no hay); ``crudo``: lo que daría la estimación sin la regla
    de no retroceder; ``estimado``: metros de la curva prevista, sin tope; ``tope``: metros del tope de paradas;
    ``final``: metros donde acaba la curva prevista. Se devuelve la primera causa de ``CAUSAS_PARADO`` que se cumple."""
    espera = (tau - recibido).total_seconds()
    if salida > t_gps and recibido + timedelta(seconds=min(espera, RETENER_S)) <= salida:
        return 'cabecera'
    if espera > RETENER_S:
        return 'sin_gps_reciente'
    if base is not None and base > crudo:
        return 'sin_retroceso'
    if estimado >= min(tope, final):         # cerca del final, el tope y la curva acaban en el mismo sitio
        return 'final_recorrido' if final <= tope else 'tope_paradas'
    return 'estimacion_lenta'


def evaluar_viaje(acc, pred, shape, rec, horario, situados, linea=None):
    puntos = [(t, m, p[4] if len(p) > 4 and p[4] else t) for t, m, p in situados]
    tiempos = [t for t, _m, _r in puntos]
    dist_paradas = [d for _, d in rec.paradas]
    anterior = None                     # {estrategia: función de dibujo} del intervalo anterior (mismo viaje)
    for i, (t_gps, m0, recibido) in enumerate(puntos[:-1]):
        siguiente_recibido = puntos[i + 1][2]
        if siguiente_recibido <= recibido or (siguiente_recibido - recibido).total_seconds() > MAX_ESPERA_S:
            anterior = None
            continue
        salida = t_gps
        if horario and m0 <= rec.paradas[0][1] + ev.CABECERA_M:
            salida = max(t_gps, horario[0])              # en cabecera no sale antes de su hora
        curva = curva_avance(pred, shape, rec, m0, salida)
        if salida > t_gps:
            curva.insert(0, (t_gps, m0))
        curva_rec = [(t + (recibido - t_gps), m) for t, m in curva]   # misma curva, empezando al recibirlo
        tope2 = paradas_delante(rec, m0, 2)
        tope1 = paradas_delante(rec, m0, 1)
        topes = {e: (rec.largo if n is None else paradas_delante(rec, m0, n)) for e, n in TOPES.items()}
        intermedio = min(tope1, en(curva, recibido + timedelta(seconds=60)))
        # Lo que se estaba dibujando justo antes de llegar este GPS: base de las variantes sin retroceso
        base = {e: f(recibido - timedelta(seconds=1)) for e, f in anterior.items()} if anterior else {}

        def crudo(estrategia, tau, recibido=recibido, curva=curva, curva_rec=curva_rec, tope1=tope1, tope2=tope2,
                  intermedio=intermedio, m0=m0, topes=topes):
            espera = (tau - recibido).total_seconds()
            ref = recibido + timedelta(seconds=min(espera, RETENER_S))
            if estrategia == 'quieto':
                return m0
            if estrategia == 'continuo_recepcion':
                return max(m0, min(tope2, en(curva_rec, ref)))
            if estrategia in TOPES and estrategia != 'continuo_recepcion':
                return max(m0, min(topes[estrategia], en(curva, ref)))
            if estrategia == 'paso_intermedio':
                return max(m0, intermedio) if espera >= 60 else m0
            if estrategia in ('por_paradas', 'paradas_sin_retroceso'):
                estimado = en(curva, ref)
                return tope1 if tope1 < rec.largo and estimado >= tope1 + MARGEN_PARADA_M else m0
            raise ValueError(estrategia)

        def funcion(e, base=base):
            if e in SIN_RETROCESO and e in base:
                return lambda tau: max(base[e], crudo(e, tau))
            return lambda tau: crudo(e, tau)
        dibujo = {e: funcion(e) for e in ESTRATEGIAS}
        if anterior:                                   # salto al llegar este GPS, con lo que cada una dibuja
            for e in ESTRATEGIAS:
                acc.saltos[e].append(dibujo[e](recibido) - base[e])

        tau = recibido
        previo_real, previo_dibujo = None, {}
        while tau < siguiente_recibido:
            j = bisect.bisect_right(tiempos, tau) - 1           # GPS reales que rodean a tau
            if 0 <= j < len(puntos) - 1 and (puntos[j + 1][0] - puntos[j][0]).total_seconds() <= 330:
                (ta, ma, _), (tb, mb, _) = puntos[j], puntos[j + 1]
                real = ma + (mb - ma) * (tau - ta).total_seconds() / max(1.0, (tb - ta).total_seconds())
                espera = (tau - recibido).total_seconds()
                cubo = '0–60 s' if espera < 60 else '60–120 s' if espera < 120 else '120–300 s'
                if linea:
                    i_real = bisect.bisect_right(dist_paradas, real) - 1      # = rec.tramo_de(real), sin recorrerlo
                    sig = rec.paradas[min(len(rec.paradas) - 1, i_real + 1)][0]
                    dims_mapa = {'linea': linea, 'franja': ev.franja(ev.local(tau)), 'parada': f'{linea}|{sig}'}
                else:
                    dims_mapa = {}
                for e in ESTRATEGIAS:
                    dib = dibujo[e](tau)
                    acc.anotar_detras(e, dib < real - DETRAS_M, **(dims_mapa if e == ESTRATEGIA_MAPA else {}))
                    err = abs(dib - real)
                    acc.errores[e].append(err)
                    acc.por_espera[(e, cubo)].append(err)
                    if linea and e == ESTRATEGIA_MAPA:
                        acc.por_linea[linea].append(err)
                    if previo_real is not None and real - previo_real > MOVIENDOSE_M:
                        acc.parado[e][1] += 1
                        acc.parado[e][0] += abs(dib - previo_dibujo[e]) < PARADO_M
                    if previo_real is not None and e == ESTRATEGIA_MAPA:
                        anotar_mapa(acc, e, dib - previo_dibujo[e], real - previo_real, tau, linea, base, crudo,
                                    recibido, salida, t_gps, curva, topes[e])
                    previo_dibujo[e] = dib
                previo_real = real
            else:
                previo_real = None
            tau += timedelta(seconds=PASO_S)
        anterior = dibujo


def anotar_mapa(acc, e, avance_dibujo, avance_real, tau, linea, base, crudo, recibido, salida, t_gps, curva, tope):
    """Cuenta un paso de la estrategia del mapa: tiempo con el bus dibujado quieto y, si el real avanza, su causa."""
    quieto = abs(avance_dibujo) < PARADO_M
    if quieto:
        acc.quieto['realmente_parado' if avance_real < PARADO_M else
                   'lento' if avance_real <= MOVIENDOSE_M else 'en_marcha'] += 1
    if avance_real <= MOVIENDOSE_M:
        return
    grupos = ('total', ('hora', ev.local(tau).hour)) + ((('linea', linea),) if linea else ())
    for g in grupos:
        acc.movimiento[g] += 1
    if not quieto:
        return
    ref = recibido + timedelta(seconds=min((tau - recibido).total_seconds(), RETENER_S))
    causa = causa_parado(tau=tau, recibido=recibido, salida=salida, t_gps=t_gps, base=base.get(e),
                         crudo=crudo(e, tau), estimado=en(curva, ref), tope=tope, final=curva[-1][1])
    for g in grupos:
        acc.causas[(g, causa)] += 1


def desglose_parado(acc):
    """Parado en el mapa de la estrategia del mapa: fracción de los pasos con el bus real en marcha, por causa, por
    línea (con al menos ``MIN_PARADO_LINEA`` pasos) y por hora local; y reparto del tiempo dibujado quieto."""
    def bloque(g):
        n = acc.movimiento.get(g, 0)
        causas = {c: acc.causas.get((g, c), 0) for c in CAUSAS_PARADO}
        parados = sum(causas.values())
        return {'n': n, 'parado': round(parados / n, 4) if n else None,
                'causas': {c: round(k / n, 4) if n else None for c, k in causas.items()}}
    lineas = sorted({g[1] for g in acc.movimiento if isinstance(g, tuple) and g[0] == 'linea'}, key=str)
    horas = sorted({g[1] for g in acc.movimiento if isinstance(g, tuple) and g[0] == 'hora'})
    total_quieto = sum(acc.quieto.values())
    return {'paso_s': PASO_S, **bloque('total'),
            'por_linea': {l: bloque(('linea', l)) for l in lineas
                          if acc.movimiento[('linea', l)] >= MIN_PARADO_LINEA},
            'por_hora': {f'{h:02d}': bloque(('hora', h)) for h in horas},
            'dibujado_quieto': {'n': total_quieto,
                                **{k: round(acc.quieto.get(k, 0) / total_quieto, 4) if total_quieto else None
                                   for k in ('realmente_parado', 'lento', 'en_marcha')}}}


def resumen_detras(acc):
    """MAPA-DETRÁS: fracción de instantes con el bus dibujado más de ``DETRAS_M`` por detrás, por estrategia y, la
    del mapa, por línea, franja y parada (las ``MAX_DETRAS_PARADAS`` peores con al menos ``MIN_DETRAS_PARADA``)."""
    def bloque(e, dim, valor):
        n, k = acc.detras.get((e, dim, valor), (0, 0))
        return {'n': n, 'frac': round(k / n, 4) if n else None}
    salida = {'umbral_m': DETRAS_M, 'estrategias': {e: bloque(e, 'total', '') for e in ESTRATEGIAS},
              'mapa': bloque(ESTRATEGIA_MAPA, 'total', '')}
    for dim in ('linea', 'franja', 'parada'):
        valores = sorted({v for (e, d, v) in acc.detras if e == ESTRATEGIA_MAPA and d == dim}, key=str)
        salida[dim] = {v: bloque(ESTRATEGIA_MAPA, dim, v) for v in valores}
    paradas = [(v, b) for v, b in salida['parada'].items() if b['n'] >= MIN_DETRAS_PARADA]
    paradas.sort(key=lambda vb: -(vb[1]['frac'] or 0))
    salida['parada'] = dict(paradas[:MAX_DETRAS_PARADAS])
    return salida


def resumen_detras_total(acc, e):
    n, k = acc.detras.get((e, 'total', ''), (0, 0))
    return round(k / n, 4) if n else None


def informe_detras(d):
    def pc(x):
        return '—' if x is None else f'{100 * x:.1f} %'
    l = ['', f"## MAPA-DETRÁS: el bus dibujado más de {d['umbral_m']} m por detrás del real", '',
         '| Estrategia | Instantes | MAPA-DETRÁS |', '| --- | --- | --- |']
    l += [f"| {NOMBRES[e]} | {b['n']} | {pc(b['frac'])} |" for e, b in d['estrategias'].items()]
    for dim, titulo in (('franja', 'Por franja (mapa)'), ('linea', 'Por línea (mapa, mínimo 100)')):
        filas = [f"| {v} | {b['n']} | {pc(b['frac'])} |" for v, b in d[dim].items() if b['n'] >= 100]
        if filas:
            l += ['', f'### {titulo}', '', f'| {dim.capitalize()} | Instantes | MAPA-DETRÁS |', '| --- | --- | --- |']
            l += filas
    return l


def informe_parado(d):
    """Tablas en Markdown del desglose de ``desglose_parado``."""
    def pc(x):
        return '—' if x is None else f'{100 * x:.1f} %'
    q_ = d['dibujado_quieto']
    l = ['', '## Parado en el mapa: por qué (estrategia del mapa)', '',
         f"Pasos de {d['paso_s']} s con el bus real avanzando más de {MOVIENDOSE_M} m: {d['n']:,}".replace(',', '.') +
         f" · parado en el mapa: {pc(d['parado'])}. Tiempo con el bus dibujado quieto: {pc(q_['realmente_parado'])} "
         f"con el bus realmente parado, {pc(q_['lento'])} lento ({PARADO_M}–{MOVIENDOSE_M} m) y "
         f"{pc(q_['en_marcha'])} en marcha.", '',
         '| Causa | Del tiempo en marcha |', '| --- | --- |']
    l += [f'| {NOMBRES_CAUSA[c]} | {pc(d["causas"][c])} |' for c in CAUSAS_PARADO]
    cab = '| {} | Pasos | Parado | ' + ' | '.join(CAUSAS_PARADO) + ' |'
    sep = '| --- ' * (3 + len(CAUSAS_PARADO)) + '|'
    for titulo, clave, nombre in (('Por línea', 'por_linea', 'Línea'), ('Por hora local', 'por_hora', 'Hora')):
        l += ['', f'### {titulo}', '', cab.format(nombre), sep]
        for k, b in d[clave].items():
            l.append(f"| {k} | {b['n']} | {pc(b['parado'])} | " +
                     ' | '.join(pc(b['causas'][c]) for c in CAUSAS_PARADO) + ' |')
    return l


def q(valores, p):
    s = sorted(valores)
    return s[min(len(s) - 1, int(round(p * (len(s) - 1))))] if s else None


def informe(acc, contexto):
    l = ['# ¿Cómo dibujar el bus entre dos GPS? · Dbus', '',
         f"Datos: {contexto['desde']} → {contexto['hasta']} · {contexto['viajes']} viajes · "
         f"{len(acc.errores['quieto']):,} instantes evaluados (cada {PASO_S} s)".replace(',', '.'), '',
         'Error = distancia a lo largo del recorrido entre donde se dibuja el bus y donde estaba de verdad. '
         'Salto = cuánto se mueve el bus al llegar el GPS siguiente (negativo: vuelve atrás). Parado en el mapa = '
         f'de los intervalos de {PASO_S} s en que el bus real avanza más de {MOVIENDOSE_M} m, en cuántos el dibujado '
         f'se mueve menos de {PARADO_M} m.', '',
         '| Estrategia | Error mediano | Error p90 | ≤ 100 m | Salto mediano | Retrocesos > 25 m | Saltos > 300 m | Parado en el mapa |',
         '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for e in ESTRATEGIAS:
        err, sal = acc.errores[e], acc.saltos[e]
        l.append(f"| {NOMBRES[e]} | {q(err, .5):.0f} m | {q(err, .9):.0f} m | "
                 f"{100 * sum(x <= 100 for x in err) / len(err):.0f} % | {q([abs(x) for x in sal], .5):.0f} m | "
                 f"{100 * sum(x < -RETROCESO_M for x in sal) / len(sal):.0f} % | "
                 f"{100 * sum(abs(x) > 300 for x in sal) / len(sal):.0f} % | "
                 f"{100 * acc.parado[e][0] / max(1, acc.parado[e][1]):.0f} % |")
    l += ['', '## Error mediano según el tiempo desde que llegó el GPS', '',
          '| Estrategia | 0–60 s | 60–120 s | 120–300 s |', '| --- | --- | --- | --- |']
    for e in ESTRATEGIAS:
        celdas = [q(acc.por_espera[(e, c)], .5) for c in ('0–60 s', '60–120 s', '120–300 s')]
        l.append(f"| {NOMBRES[e]} | " + ' | '.join(f'{c:.0f} m' if c is not None else '—' for c in celdas) + ' |')
    l += informe_parado(desglose_parado(acc))
    l += informe_detras(resumen_detras(acc))
    return '\n'.join(l)


def ejecutar(dias=7, salida=INFORMES, dsn=None, mostrar=print):
    """Evalúa las estrategias, escribe el informe y devuelve sus métricas principales."""
    hasta = datetime.now(timezone.utc)
    desde = hasta - timedelta(days=dias)
    mostrar('Cargando GTFS y posiciones…')
    gtfs = cargar_gtfs(DATOS)
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
    pasos = hist.calcular_pasos(gtfs, viajes)
    mostrar(f'{len(pasos)} viajes. Modelos por día (validación cruzada)…')
    modelos = {f: Predictor(gtfs, m) for f, m in ev.modelos_validacion_cruzada(gtfs, viajes, pasos).items()}
    acc = Acumulador()
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    for clave in pasos:
        v = viajes[clave]
        info = gtfs.viaje(v['trip'])
        rec = gtfs.recorrido_de_viaje(v['trip'])
        _p, situados = hist.pasos_de_viaje(gtfs, v['trip'], v['puntos'])
        if len(situados) < 2:
            continue
        horario = ev.horario_del_viaje(gtfs, v['trip'], v['fecha'], rec)
        evaluar_viaje(acc, modelos[v['fecha']], info['shape'], rec, horario, situados,
                      linea=nombre_linea.get(info['ruta'], info['ruta']))
    texto = informe(acc, {'desde': ev.local(desde).strftime('%d/%m'), 'hasta': ev.local(hasta).strftime('%d/%m %H:%M'),
                          'viajes': len(pasos)})
    carpeta = salida / f"evaluacion-posicion-{ev.local(hasta):%Y%m%d-%H%M}"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / 'evaluacion_posicion.md').write_text(texto, encoding='utf-8')
    metricas = {}
    for e in ESTRATEGIAS:
        err, sal = acc.errores[e], acc.saltos[e]
        if err:
            metricas[e] = {'error_mediano_m': round(q(err, .5)), 'error_p90_m': round(q(err, .9)),
                           'retrocesos': round(sum(x < -RETROCESO_M for x in sal) / len(sal), 3) if sal else None,
                           'parado': round(acc.parado[e][0] / acc.parado[e][1], 3) if acc.parado[e][1] else None,
                           'detras': resumen_detras_total(acc, e)}
    por_linea = {l: {'n': len(err), 'error_mediano_m': round(q(err, .5)), 'error_p90_m': round(q(err, .9))}
                 for l, err in acc.por_linea.items() if len(err) >= 100}
    return {'carpeta': str(carpeta), 'texto': texto, 'estrategias': metricas, 'por_linea': por_linea,
            'parado': desglose_parado(acc), 'mapa_detras': resumen_detras(acc)}


# ---------------------------------------------------------------------------------------------------------------
# Pausas del bus dibujado en paradas y semáforos (#326, ficha docs/modelos/experimentos/E-2026-12-17-P1)
#
# Solo la estrategia del mapa, con el dibujo intercambiable: ``dibujo_mapa`` es la referencia (da las mismas cifras
# que ``evaluar_viaje``) y un candidato es una función ``fabrica(ctx) -> dibujo`` con ``dibujo(tau) -> metros``.
# ``ctx`` no lleva nada del futuro (ni el GPS siguiente ni su hora de recepción).
# PARADO-FUERA: paso de 10 s con el dibujado avanzando < PARADO_M fuera de una zona de parada o semáforo.
# LENTO-FUERA: paso con el dibujado avanzando entre PARADO_M y MOVIENDOSE_M fuera de zona (guarda contra el arrastre).
# Zona: a ≤ radio metros, a lo largo del recorrido, de una parada del viaje o de un semáforo de OSM proyectado (a ≤
# LATERAL_SEMAFORO_M del trazado). Los semáforos llegan como JSON [[lat, lon], …] (nodos highway=traffic_signals).
# ---------------------------------------------------------------------------------------------------------------

RADIOS_ZONA = (15, 30, 50)
RADIO_ZONA = 30                 # radio de la métrica y las guardas (los otros se publican sin umbral)
LATERAL_SEMAFORO_M = 20
MIN_PASOS_LINEA_PAUSAS = 3000    # PARADO-FUERA y LENTO-FUERA por línea
MIN_INSTANTES_LINEA_PAUSAS = 300  # error y MAPA-DETRÁS por línea (criterio del 9/12 y #264)
LINEAS_PRIORITARIAS = ('33', '13', '31', '24', '36', '46')   # orden #264
ZONAS = ('parada', 'semaforo', 'fuera')


def dibujo_mapa(ctx):
    """Lo que dibuja hoy el mapa (``continuo_sin_retroceso``) en el intervalo de ``ctx``."""
    def dibujo(tau):
        ref = ctx['recibido'] + timedelta(seconds=min((tau - ctx['recibido']).total_seconds(), ctx['retener_s']))
        m = max(ctx['m0'], min(ctx['tope'], en(ctx['curva'], ref)))
        return m if ctx['base'] is None else max(ctx['base'], m)
    return dibujo


def dibujo_plan(ctx):
    """Candidato de P2 (#334): el dibujo en marcha del servidor con ``--plan-dibujo`` (PR #337,
    ``Predictor.dibujo(..., marcha=True)``), con los mismos argumentos que ``Motor._dibujo``. El anclaje lo pone
    ``medir_viaje_pausas`` en ``ctx`` (``dibujo_plan.anclaje``). Necesita el ``Predictor`` de #337."""
    d = ctx['pred'].dibujo(ctx['shape'], ctx['rec'], ctx['m0'], ctx['salida'], ctx['recibido'], ctx['retener_s'],
                           ctx['tope'], ctx['base'], marcha=True)
    return d.posicion


dibujo_plan.anclaje = True


class DibujoPlanV2:
    """Candidato de P3 (#358): ``dibujo_plan`` con unos ``AjustesMarcha`` (``perfil_movimiento.VARIANTES_P3``) y la
    interfaz que fijó el investigador para el servidor (PR #365):

    - mismo viaje con dibujo anterior (``ctx['base']``): ``espera_desde`` = ``quieto_desde(visto)`` de ese dibujo;
    - primer dibujo de un viaje con ``punto_anterior`` (lo que se dibujaba del viaje anterior del vehículo; ficha P3,
      C): ``arranque`` = (``arranque_encadenado`` de ese punto en el trazado nuevo, ``visto``), si está a ≤ 150 m.

    Una instancia por medida: guarda el último dibujo para el ``espera_desde`` del siguiente. Solo se mide con la
    misma lista de semáforos en la medida y en el candidato (``exige_misma_lista``; adenda 2 de P3)."""
    anclaje = True
    exige_misma_lista = True

    def __init__(self, ajustes):
        self.ajustes = ajustes
        self.previo = None

    def __call__(self, ctx):
        from operadores.dbus.backend.prediccion.perfil_movimiento import arranque_encadenado
        espera = arranque = None
        if ctx['base'] is not None and self.previo is not None:
            espera = self.previo.quieto_desde(ctx['visto'])
        elif ctx['base'] is None and ctx.get('punto_anterior') is not None:
            m = arranque_encadenado(ctx['rec'], *ctx['punto_anterior'])
            if m is not None:
                arranque = (m, ctx['visto'])
        d = ctx['pred'].dibujo(ctx['shape'], ctx['rec'], ctx['m0'], ctx['salida'], ctx['recibido'], ctx['retener_s'],
                               ctx['tope'], ctx['base'], marcha=True, ajustes=self.ajustes, espera_desde=espera,
                               arranque=arranque)
        self.previo = d
        return d.posicion


def semaforos_en_recorrido(rec, puntos, lateral=LATERAL_SEMAFORO_M):
    """Metros a lo largo de ``rec`` de los semáforos ``[(lat, lon)]`` a ≤ ``lateral`` m del trazado (ordenados)."""
    xs, ys = [x for x, _ in rec.xy], [y for _, y in rec.xy]
    x0, x1, y0, y1 = min(xs) - 50, max(xs) + 50, min(ys) - 50, max(ys) + 50
    metros = []
    for lat, lon in puntos:
        x, y = rec.proy.xy(lat, lon)
        if x0 <= x <= x1 and y0 <= y <= y1:
            metros += [c[0] for c in rec.candidatos(lat, lon, max_dist=lateral) if c[2] <= lateral]
    return sorted(metros)


def distancia_a_lo_largo(lista, metros):
    """Distancia de ``metros`` al elemento más cercano de ``lista`` (ordenada); infinito si está vacía."""
    i = bisect.bisect_left(lista, metros)
    d = lista[i] - metros if i < len(lista) else float('inf')
    return min(d, metros - lista[i - 1]) if i > 0 else d


def zona(paradas_m, semaforos_m, metros, radio=RADIO_ZONA):
    if distancia_a_lo_largo(paradas_m, metros) <= radio:
        return 'parada'
    if distancia_a_lo_largo(semaforos_m, metros) <= radio:
        return 'semaforo'
    return 'fuera'


class MedidaPausas:
    def __init__(self):
        self.errores, self.saltos = [], []
        self.c = defaultdict(int)                       # (radio, grupo, zona) -> pasos
        self.dia = defaultdict(lambda: [0, 0, 0])       # fecha -> [pasos, quieto fuera, lento fuera] (RADIO_ZONA)
        self.linea = defaultdict(lambda: [0, 0, 0])     # línea -> lo mismo
        self.error_linea = defaultdict(list)
        self.detras = [0, 0]
        # MAPA-DETRÁS por día, línea y franja; saltos > 300 m por día: [instantes o saltos, casos]
        self.detras_por = defaultdict(lambda: [0, 0])     # ('dia' | 'linea' | 'franja', valor) -> …
        self.saltos_dia = defaultdict(lambda: [0, 0])
        self.cambios = []                               # cambios de viaje del mismo vehículo (ficha P3, C)


def vistos_del_viaje(situados, clave, retraso_max_s):
    """(puntos, vistos): ``puntos`` = [(gps, metros, recibido)] y ``vistos`` = cuándo ve el servidor cada GPS."""
    from operadores.dbus.backend.prediccion import evaluacion_navegador as nav
    puntos = [(t, m, p[4] if len(p) > 4 and p[4] else t) for t, m, p in situados]
    if retraso_max_s:
        vistos = [datetime.fromtimestamp(x, timezone.utc)
                  for x in nav.vistos(clave, [r.timestamp() for _t, _m, r in puntos], retraso_max_s)]
    else:
        vistos = [r for _t, _m, r in puntos]
    return puntos, vistos


def dibujados(puntos, vistos):
    """Índices de los GPS que el bucle de la medida dibuja, en orden, con ``True`` si el anterior dibujado sigue
    valiendo de base (sin hueco de más de MAX_ESPERA_S entre medias). No depende del dibujo."""
    salida, seguido = [], False
    for i in range(len(puntos) - 1):
        recibido, siguiente = puntos[i][2], puntos[i + 1][2]
        if siguiente <= recibido or (siguiente - recibido).total_seconds() > MAX_ESPERA_S:
            seguido = False
            continue
        if vistos[i + 1] <= vistos[i]:
            continue
        salida.append((i, seguido))
        seguido = True
    return salida


def medir_viaje_pausas(M, fabrica, pred, shape, rec, horario, situados, semaforos_m, linea, fecha, segmentos=None,
                       clave=None, retraso_max_s=0, punto_anterior=None):
    """Mismo bucle que ``evaluar_viaje`` para la estrategia del mapa, con el dibujo de ``fabrica``.

    Retraso de consulta (adenda 2 de P2, punto 1): con ``retraso_max_s`` > 0, el servidor ve cada GPS en
    ``visto`` (``evaluacion_navegador.vistos`` con ``clave``) y hasta entonces sigue dando el dibujo del anterior;
    cada intervalo va de su ``visto`` al del siguiente, y un GPS que se ve a la vez que el siguiente no se dibuja
    nunca. Con 0, ``visto`` = ``recibido`` y las cifras son las de antes.

    Anclaje (adenda 2, punto 2): si ``fabrica.anclaje`` es cierto (el candidato con plan, ``dibujo_plan``), cada GPS
    con dibujo anterior del viaje arranca en ``visto``: el contexto lleva ``recibido`` = ``visto``,
    ``retener_s`` = 240 − (``visto`` − ``recibido``) y ``base`` = el dibujo anterior en ``visto`` (lo ya servido, que
    nunca va atrás). La referencia conserva su regla: ``base`` = el dibujo anterior un segundo antes de ``visto``.

    Si se da ``segmentos`` (lista), se le añaden los intervalos seguidos entre GPS como listas de
    ``(visto_s, siguiente_visto_s, dibujo_s, recibido_s)`` en segundos UNIX, para ``evaluacion_navegador``.

    Cambio de viaje (ficha P3, C): ``punto_anterior`` = (lat, lon) de lo que el servidor dibujaba del viaje anterior
    del mismo vehículo; va en el ``ctx`` del primer GPS que se dibuja (``None`` en los demás). Devuelve
    ``{'primero': (visto, dibujo) | None, 'ultimo': {...} | None}``: el primer dibujo del viaje y el del último GPS
    (que el bucle no mide, pero que el servidor dibuja hasta MAX_ESTIMACION_S), para encadenar viajes."""
    puntos, vistos = vistos_del_viaje(situados, clave, retraso_max_s)
    tiempos = [t for t, _m, _r in puntos]
    paradas_m = [d for _, d in rec.paradas]
    anclaje = getattr(fabrica, 'anclaje', False)

    def dibujar(i, anterior, primero):
        t_gps, m0, recibido = puntos[i]
        visto = vistos[i]
        salida = t_gps
        if horario and m0 <= rec.paradas[0][1] + ev.CABECERA_M:
            salida = max(t_gps, horario[0])
        curva = curva_avance(pred, shape, rec, m0, salida)
        if salida > t_gps:
            curva.insert(0, (t_gps, m0))
        servido = anterior(visto - timedelta(seconds=1)) if anterior else None
        ctx = {'rec': rec, 'pred': pred, 'shape': shape, 'm0': m0, 't_gps': t_gps, 'recibido': recibido,
               'salida': salida, 'curva': curva, 'tope': paradas_delante(rec, m0, MAX_PARADAS_ADELANTE),
               'base': servido, 'semaforos': semaforos_m, 'retener_s': RETENER_S, 'visto': visto,
               'punto_anterior': punto_anterior if primero else None}
        if anclaje and anterior:
            ctx.update(recibido=visto, base=anterior(visto),
                       retener_s=max(0.0, RETENER_S - (visto - recibido).total_seconds()))
        return fabrica(ctx), servido

    anterior, primero = None, None
    orden = dibujados(puntos, vistos)
    for i, seguido in orden:
        if not seguido:
            anterior = None
        t_gps, m0, recibido = puntos[i]
        visto, siguiente_visto = vistos[i], vistos[i + 1]
        siguiente_recibido = puntos[i + 1][2]
        dibujo, servido = dibujar(i, anterior, primero is None)
        if primero is None:
            primero = (visto, dibujo)
        if segmentos is not None:
            if not anterior or not segmentos:
                segmentos.append([])
            segmentos[-1].append((visto.timestamp(), siguiente_visto.timestamp(),
                                  lambda t, d=dibujo: d(datetime.fromtimestamp(t, timezone.utc)),
                                  recibido.timestamp()))
        if anterior:
            salto = dibujo(visto) - servido
            M.saltos.append(salto)
            M.saltos_dia[fecha][0] += 1
            M.saltos_dia[fecha][1] += abs(salto) > 300
        tau = visto
        previo_real = previo_dib = None
        while tau < siguiente_visto:
            j = bisect.bisect_right(tiempos, tau) - 1
            if 0 <= j < len(puntos) - 1 and (puntos[j + 1][0] - puntos[j][0]).total_seconds() <= 330:
                (ta, ma, _), (tb, mb, _) = puntos[j], puntos[j + 1]
                real = ma + (mb - ma) * (tau - ta).total_seconds() / max(1.0, (tb - ta).total_seconds())
                dib = dibujo(tau)
                err = abs(dib - real)
                M.errores.append(err)
                M.error_linea[linea].append(err)
                detras = dib < real - DETRAS_M
                M.detras[0] += 1
                M.detras[1] += detras
                for dim in (('dia', fecha), ('linea', linea), ('franja', ev.franja(ev.local(tau)))):
                    M.detras_por[dim][0] += 1
                    M.detras_por[dim][1] += detras
                if previo_real is not None:
                    _anotar_paso(M, dib, dib - previo_dib, real - previo_real, paradas_m, semaforos_m, linea, fecha)
                previo_dib = dib
                previo_real = real
            else:
                previo_real = None
            tau += timedelta(seconds=PASO_S)
        anterior = dibujo
    ultimo = None
    n = len(puntos) - 1
    if n >= 1 and orden:
        # el último GPS: el servidor lo dibuja (con el anterior de base si sigue valiendo) hasta MAX_ESTIMACION_S
        i_prev, _s = orden[-1]
        sigue = all(0 < (puntos[j + 1][2] - puntos[j][2]).total_seconds() <= MAX_ESPERA_S
                    for j in range(i_prev, n))
        dib_ult, _serv = dibujar(n, anterior if sigue else None, False)
        ultimo = {'t_gps': puntos[n][0], 'recibido': puntos[n][2], 'visto': vistos[n], 'dibujo': dib_ult}
    return {'primero': primero, 'ultimo': ultimo}


def _anotar_paso(M, dib, avance, avance_real, paradas_m, semaforos_m, linea, fecha):
    quieto = abs(avance) < PARADO_M
    lento = not quieto and avance < MOVIENDOSE_M
    mov = avance_real > MOVIENDOSE_M
    for r in RADIOS_ZONA:
        z = zona(paradas_m, semaforos_m, dib, r)
        M.c[(r, 'pasos', 'total')] += 1
        M.c[(r, 'pasos', z)] += 1
        if quieto:
            M.c[(r, 'quieto', z)] += 1
        if lento:
            M.c[(r, 'lento', z)] += 1
        if mov:
            M.c[(r, 'mov', 'total')] += 1
            if quieto:
                M.c[(r, 'mov_quieto', z)] += 1
        if r == RADIO_ZONA:
            for g in (M.dia[fecha], M.linea[linea]):
                g[0] += 1
                g[1] += quieto and z == 'fuera'
                g[2] += lento and z == 'fuera'


def resumen_pausas(M, por_dia=False):
    """Cifras de la ficha. Sin número de viajes, instantes ni días; ``por_dia`` solo para el veredicto."""
    c, sal, err = M.c, M.saltos, M.errores
    if not err or not sal:
        return None
    r = {'error_mediano_m': round(q(err, .5), 1), 'error_p90_m': round(q(err, .9), 1),
         'saltos_300_pc': round(100 * sum(abs(x) > 300 for x in sal) / len(sal), 2),
         'retrocesos_10_pc': round(100 * sum(x < -10 for x in sal) / len(sal), 2),
         'salto_p50_m': round(q([abs(x) for x in sal], .5), 1), 'salto_p90_m': round(q([abs(x) for x in sal], .9), 1),
         'mapa_detras_pc': round(100 * M.detras[1] / M.detras[0], 2)}

    def pc(k, n):
        return round(100 * k / n, 2) if n else None
    for rad in RADIOS_ZONA:
        tot, mov = c[(rad, 'pasos', 'total')], c[(rad, 'mov', 'total')]
        r[f'r{rad}'] = {
            'PARADO_FUERA_pc': pc(c[(rad, 'quieto', 'fuera')], tot),
            'LENTO_FUERA_pc': pc(c[(rad, 'lento', 'fuera')], tot),
            'lento_pc': {z: pc(c[(rad, 'lento', z)], tot) for z in ZONAS},
            'cobertura_pc': {z: round(100 * c[(rad, 'pasos', z)] / tot, 1) if tot else None for z in ZONAS},
            'quieto_pc': {z: pc(c[(rad, 'quieto', z)], tot) for z in ZONAS},
            'parado_mapa_pc': pc(sum(c[(rad, 'mov_quieto', z)] for z in ZONAS), mov),
            'parado_mapa_por_zona_pc': {z: pc(c[(rad, 'mov_quieto', z)], mov) for z in ZONAS}}
    def detras(dim, valor):
        n, k = M.detras_por.get((dim, valor), (0, 0))
        return pc(k, n)
    r['por_linea'] = {}
    for l, errores in M.error_linea.items():
        if len(errores) < MIN_INSTANTES_LINEA_PAUSAS:
            continue
        n, f, g = M.linea.get(l, (0, 0, 0))
        fila = {'error_mediano_m': round(q(errores, .5), 1),
                'mapa_detras_pc': detras('linea', l), 'prioritaria': l in LINEAS_PRIORITARIAS}
        if n >= MIN_PASOS_LINEA_PAUSAS:
            fila.update(PARADO_FUERA_pc=pc(f, n), LENTO_FUERA_pc=pc(g, n))
        r['por_linea'][l] = fila
    r['por_franja'] = {v: detras('franja', v) for (dim, v) in sorted(M.detras_por) if dim == 'franja'}
    if por_dia:
        r['por_dia'] = {d: {'PARADO_FUERA_pc': pc(f, n), 'LENTO_FUERA_pc': pc(g, n),
                            'saltos_300_pc': pc(M.saltos_dia[d][1], M.saltos_dia[d][0]),
                            'mapa_detras_pc': detras('dia', d)}
                        for d, (n, f, g) in sorted(M.dia.items())}
    return r


def cargar_candidato(texto):
    """``ruta/al/modulo.py:funcion`` -> la función ``fabrica`` del candidato; ``plan``: ``dibujo_plan`` (P2);
    ``plan:<variante>`` (``abc``, ``V1``, ``V2``, ``V3``): el plan v2 de P3 con esos ajustes (``DibujoPlanV2``)."""
    if texto == 'plan':
        return dibujo_plan
    if texto.startswith('plan:'):
        from operadores.dbus.backend.prediccion.perfil_movimiento import VARIANTES_P3
        variante = texto.split(':', 1)[1]
        if variante not in VARIANTES_P3:
            raise ValueError(f'variante desconocida: {variante} (hay {", ".join(VARIANTES_P3)})')
        return DibujoPlanV2(VARIANTES_P3[variante])
    import importlib.util
    ruta, funcion = texto.rsplit(':', 1)
    spec = importlib.util.spec_from_file_location('candidato_pausas', ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, funcion)


def real_en(situados):
    """Metros reales en ``t`` (segundos UNIX): interpolación entre los GPS que lo rodean si distan ≤ 330 s."""
    tiempos = [t.timestamp() for t, _m, _p in situados]
    metros = [m for _t, m, _p in situados]

    def en_t(t):
        j = bisect.bisect_right(tiempos, t) - 1
        if 0 <= j < len(tiempos) - 1 and tiempos[j + 1] - tiempos[j] <= 330:
            return metros[j] + (metros[j + 1] - metros[j]) * (t - tiempos[j]) / max(1.0, tiempos[j + 1] - tiempos[j])
        return None
    return en_t


# ---------------------------------------------------------------------------------------------------------------
# Cambio de viaje (ficha E-2026-12-17-P3, C): viajes encadenados por vehículo
# ---------------------------------------------------------------------------------------------------------------

HUECO_CAMBIO_S = 15 * 60          # pares de viajes seguidos del mismo vehículo con un hueco de como mucho esto
MAX_ESTIMACION_S = 600            # el servidor deja de dibujar un bus a los 600 s de la hora de su último GPS
POBLACION_CAMBIO_M = 150          # P a ≤ esto del trazado nuevo (con el P de la referencia)
SALTO_CAMBIO_M = 300


def distancia_plano(rec, a, b):
    """Metros en el plano de ``rec`` entre dos puntos (lat, lon)."""
    (ax, ay), (bx, by) = rec.proy.xy(*a), rec.proy.xy(*b)
    return math.hypot(bx - ax, by - ay)


def distancia_al_trazado(rec, punto):
    return min(c[2] for c in rec.candidatos(*punto))


def cambio_de_viaje(previo, puntos, vistos, rec):
    """Par (viaje anterior, este) de la ficha P3 sin depender del dibujo: ``None`` si no hay par; si lo hay,
    ``{'hay_p': bool, 'visto': visto del primer GPS dibujado}``. ``previo``: lo que devolvió ``medir_viaje_pausas``
    del viaje anterior del mismo vehículo y día, con ``recibido_ultimo``."""
    if previo is None or not puntos:
        return None
    hueco = (puntos[0][2] - previo['recibido_ultimo']).total_seconds()
    if not 0 < hueco <= HUECO_CAMBIO_S:
        return None
    orden = dibujados(puntos, vistos)
    ult = previo.get('ultimo')
    if not orden or ult is None:
        return {'hay_p': False, 'visto': None}
    visto = vistos[orden[0][0]]
    return {'hay_p': (visto - ult['t_gps']).total_seconds() <= MAX_ESTIMACION_S, 'visto': visto}


def resumen_cambios(cambios, por_dia=False):
    """SALTO-CAMBIO con el P propio del lado medido (en la referencia, la cifra oficial) y SALTO-CAMBIO-TODOS. Sin
    recuentos."""
    def bloque(cs):
        con_p = [c for c in cs if c['hay_p']]
        pobl = [c for c in con_p if c['dist_m'] <= POBLACION_CAMBIO_M]

        def pc(lista):
            return round(100 * sum(c['salto_m'] > SALTO_CAMBIO_M for c in lista) / len(lista), 2) if lista else None
        return {'SALTO_CAMBIO_pc': pc(pobl), 'SALTO_CAMBIO_TODOS_pc': pc(con_p),
                'salto_p50_m': _redondo(q([c['salto_m'] for c in pobl], .5)) if pobl else None,
                'salto_p90_m': _redondo(q([c['salto_m'] for c in pobl], .9)) if pobl else None,
                'todos_salto_p50_m': _redondo(q([c['salto_m'] for c in con_p], .5)) if con_p else None,
                'todos_salto_p90_m': _redondo(q([c['salto_m'] for c in con_p], .9)) if con_p else None,
                'en_poblacion_pc': round(100 * len(pobl) / len(con_p), 1) if con_p else None,
                'sin_p_pc': round(100 * (len(cs) - len(con_p)) / len(cs), 1) if cs else None}
    r = bloque(cambios)
    if por_dia:
        r['por_dia'] = {f: bloque([c for c in cambios if c['fecha'] == f]) for f in sorted({c['fecha'] for c in cambios})}
    return r


def _redondo(x):
    return round(x, 1)


def comparar_cambios(referencia, candidato, por_dia=False):
    """SALTO-CAMBIO de los dos lados sobre la población de la referencia (su P a ≤ 150 m) y SALTO-CAMBIO-TODOS
    sobre todos los pares con P. ``referencia`` y ``candidato``: listas de ``M.cambios`` (o leídas de ``--cambios``)."""
    ref = {tuple(c['par']): c for c in referencia}
    cand = {tuple(c['par']): c for c in candidato}
    comunes = [k for k in ref if k in cand and ref[k]['hay_p'] and cand[k]['hay_p']]

    def bloque(claves):
        pobl = [k for k in claves if ref[k]['dist_m'] <= POBLACION_CAMBIO_M]

        def pc(lado, lista):
            return round(100 * sum(lado[k]['salto_m'] > SALTO_CAMBIO_M for k in lista) / len(lista), 2) if lista else None
        return {'referencia': {'SALTO_CAMBIO_pc': pc(ref, pobl), 'SALTO_CAMBIO_TODOS_pc': pc(ref, claves)},
                'candidato': {'SALTO_CAMBIO_pc': pc(cand, pobl), 'SALTO_CAMBIO_TODOS_pc': pc(cand, claves)}}
    r = bloque(comunes)
    r['pares_distintos'] = len(set(ref) ^ set(cand)) > 0
    if por_dia:
        r['por_dia'] = {f: bloque([k for k in comunes if ref[k]['fecha'] == f])
                        for f in sorted({ref[k]['fecha'] for k in comunes})}
    return r


def puntos_de_semaforos(datos):
    """[(lat, lon)] de una lista de semáforos en cualquiera de sus dos formatos: la de la medida (``[[lat, lon], …]``)
    o la del predictor (``{'semaforos': [[lat, lon], …], …}``, ``semaforos.guardar``)."""
    lista = datos['semaforos'] if isinstance(datos, dict) else datos
    return [(float(a), float(b)) for a, b in lista]


def huella_de_puntos(puntos):
    """sha256 de los puntos normalizados (lat y lon redondeados a 7 decimales, ordenados): la misma para la misma
    lista aunque el fichero tenga otro formato, otro orden u otra cabecera (adenda 2 de P3)."""
    import hashlib
    import json
    normal = sorted([round(a, 7), round(b, 7)] for a, b in puntos)
    return hashlib.sha256(json.dumps(normal, separators=(',', ':')).encode()).hexdigest()


def huellas_de_semaforos(ruta_medida, ruta_candidato):
    """Huellas de la lista de la medida (``--pausas``) y de la del candidato (``<DBUS_DATOS>/semaforos.json``): sha256
    de cada fichero y de sus puntos normalizados, e ``iguales`` si los puntos coinciden. Sin fichero del candidato,
    sus huellas son None y no son iguales."""
    import hashlib
    import json

    def huella(ruta):
        try:
            crudo = Path(ruta).read_bytes()
        except OSError:
            return {'sha256_fichero': None, 'sha256_puntos': None}
        return {'sha256_fichero': hashlib.sha256(crudo).hexdigest(),
                'sha256_puntos': huella_de_puntos(puntos_de_semaforos(json.loads(crudo)))}
    medida, candidato = huella(ruta_medida), huella(ruta_candidato)
    return {'medida': medida, 'candidato': candidato,
            'iguales': medida['sha256_puntos'] is not None and medida['sha256_puntos'] == candidato['sha256_puntos']}


def comprobar_misma_lista(fabrica, huellas):
    """Adenda 2 de P3: un candidato que lo exige (``exige_misma_lista``, las variantes de P3) solo se mide si la
    medida B y su tope usan la misma lista de semáforos; si no, un semáforo de B sin ancla no tendría tope."""
    if getattr(fabrica, 'exige_misma_lista', False) and not huellas['iguales']:
        raise RuntimeError('la medida y el candidato usan listas de semáforos distintas (huellas de los puntos): '
                           'no se mide')


def comprobar_semaforos_del_candidato(fabrica, cargar=None):
    """Un candidato con plan (``fabrica.anclaje``) espera en los semáforos de ``<DBUS_DATOS>/semaforos.json``; sin ese
    fichero solo esperaría en las paradas y no sería el que corre en producción. Mejor parar que medir otra cosa."""
    if not getattr(fabrica, 'anclaje', False):
        return
    if cargar is None:
        from operadores.dbus.backend.prediccion.semaforos import cargar
    if not cargar(avisar=lambda *a, **k: None):
        raise RuntimeError('el candidato con plan no tiene semáforos (<DBUS_DATOS>/semaforos.json): no se mide')


def ejecutar_pausas(semaforos, dias=7, dsn=None, fabrica=dibujo_mapa, hasta=None, por_dia=False, mostrar=print,
                    navegador=None, retraso_max_s=None, cambios=None):
    """Mide la ficha de #326 con los viajes de los ``dias`` anteriores a ``hasta`` (por defecto, hoy a las 00:00 de
    Madrid). ``semaforos``: [(lat, lon)]. ``navegador`` ('actual' | 'plan'): añade la medida del navegador de la
    ficha P2 (#334) sobre la muestra fija de viajes. ``retraso_max_s``: retraso de consulta simulado (adenda 2 de P2;
    por defecto ``RETRASO_CONSULTA_MAX_S``, 0 = el GPS se ve al recibirlo, como en P1). Los viajes se recorren por
    vehículo, día y primera recepción para encadenar los cambios de viaje (ficha P3); ``cambios`` (ruta): escribe
    los pares para ``comparar_cambios`` (llevan las claves de los viajes: no se publican)."""
    from operadores.dbus.backend.prediccion import evaluacion_navegador as nav
    if retraso_max_s is None:
        retraso_max_s = nav.RETRASO_CONSULTA_MAX_S
    comprobar_semaforos_del_candidato(fabrica)
    N = nav.MedidaNavegador(navegador) if navegador else None
    if hasta is None:
        hasta = datetime.now(ev.LOCAL).replace(hour=0, minute=0, second=0, microsecond=0)
    desde = hasta - timedelta(days=dias)
    mostrar('Cargando GTFS y posiciones…')
    gtfs = cargar_gtfs(DATOS)
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
    pasos = hist.calcular_pasos(gtfs, viajes)
    modelos = {f: Predictor(gtfs, m) for f, m in ev.modelos_validacion_cruzada(gtfs, viajes, pasos).items()}
    nombre_linea = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    semaforos_rec = {}                  # id(rec) -> (rec, metros); rec se guarda para que su id no se reutilice
    M = MedidaPausas()

    def orden_viaje(c):
        v = viajes[c]
        primera = min((p[4] or p[0]) if len(p) > 4 else p[0] for p in v['puntos']) if v['puntos'] else None
        return (str(v.get('vehiculo')), v['fecha'], primera.timestamp() if primera else 0.0, c)
    previo = None                       # viaje anterior del mismo vehículo y día (ficha P3, C)
    for clave in sorted(viajes, key=orden_viaje):
        v = viajes[clave]
        mismo = (previo is not None and v.get('vehiculo') is not None
                 and (previo['vehiculo'], previo['fecha']) == (v.get('vehiculo'), v['fecha']))
        if clave not in pasos:
            previo = None
            continue
        info = gtfs.viaje(v['trip'])
        rec = gtfs.recorrido_de_viaje(v['trip'])
        _p, situados = hist.pasos_de_viaje(gtfs, v['trip'], v['puntos'])
        if len(situados) < 2:
            previo = None
            continue
        if id(rec) not in semaforos_rec:
            semaforos_rec[id(rec)] = (rec, semaforos_en_recorrido(rec, semaforos))
        horario = ev.horario_del_viaje(gtfs, v['trip'], v['fecha'], rec)
        linea = nombre_linea.get(info['ruta'], info['ruta'])
        puntos, vistos = vistos_del_viaje(situados, clave, retraso_max_s)
        par = cambio_de_viaje(previo if mismo else None, puntos, vistos, rec)
        punto_p = None
        if par and par['hay_p']:
            p_m = previo['ultimo']['dibujo'](par['visto'] - timedelta(seconds=1))
            punto_p = previo['rec'].punto_en(p_m)
        segmentos = [] if N and nav.en_muestra(clave) else None
        res = medir_viaje_pausas(M, fabrica, modelos[v['fecha']], info['shape'], rec, horario, situados,
                                 semaforos_rec[id(rec)][1], linea, v['fecha'], segmentos=segmentos, clave=clave,
                                 retraso_max_s=retraso_max_s, punto_anterior=punto_p)
        if par:
            fila = {'par': [previo['clave'], clave], 'fecha': v['fecha'], 'linea': linea, 'hay_p': par['hay_p'],
                    'dist_m': None, 'salto_m': None}
            if par['hay_p'] and res['primero']:
                visto, dibujo = res['primero']
                fila['dist_m'] = round(distancia_al_trazado(rec, punto_p), 1)
                fila['salto_m'] = round(distancia_plano(rec, punto_p, rec.punto_en(dibujo(visto))), 1)
            else:
                fila['hay_p'] = False
            M.cambios.append(fila)
        previo = {'clave': clave, 'vehiculo': v.get('vehiculo'), 'fecha': v['fecha'], 'rec': rec,
                  'ultimo': res['ultimo'], 'recibido_ultimo': puntos[-1][2]}
        if segmentos:
            N.viaje(segmentos, real_en(situados), [d for _, d in rec.paradas], semaforos_rec[id(rec)][1],
                    v['fecha'], clave)
    r = resumen_pausas(M, por_dia=por_dia)
    if r is not None:
        r['retraso_consulta_max_s'] = retraso_max_s
    if N and r is not None:
        r['navegador'] = nav.resumen(N, por_dia=por_dia)
    if r is not None:
        r['cambio_viaje'] = resumen_cambios(M.cambios, por_dia=por_dia)
    if cambios:
        escribir_cambios(cambios, M.cambios)
    return r


def escribir_cambios(ruta, cambios):
    """Los pares de ``--cambios``, uno por línea. Llevan claves de viaje y fechas: el fichero queda solo para el
    usuario que mide (0600, también si ya existía) y va a su estado privado, nunca al scratchpad compartido."""
    import json
    import os
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with open(fd, 'w', encoding='utf-8') as f:
        for c in cambios:
            f.write(json.dumps(c, ensure_ascii=False) + '\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dias', type=int, default=7)
    ap.add_argument('--salida', type=Path, default=INFORMES)
    ap.add_argument('--dsn')
    ap.add_argument('--pausas', type=Path, metavar='SEMAFOROS_JSON',
                    help='medida de #326 (PARADO-FUERA, LENTO-FUERA y guardas) con estos semáforos [[lat, lon], …]')
    ap.add_argument('--candidato', help='con --pausas: dibujo candidato, ruta/modulo.py:fabrica, «plan» (P2, #337) o '
                                        '«plan:V1» (variantes de P3: abc, V1, V2, V3); sin él, el mapa actual')
    ap.add_argument('--hasta', help='con --pausas: día (AAAA-MM-DD, Madrid) en cuyas 00:00 acaba la ventana; por defecto hoy')
    ap.add_argument('--por-dia', action='store_true', help='con --pausas: cifras por día (solo el evaluador)')
    ap.add_argument('--cambios', type=Path, metavar='FICHERO',
                    help='con --pausas: escribe los cambios de viaje (ficha P3) para --comparar-cambios; no publicar')
    ap.add_argument('--comparar-cambios', nargs=2, type=Path, metavar=('REFERENCIA', 'CANDIDATO'),
                    help='SALTO-CAMBIO de los dos lados con la población de la referencia (ficha P3)')
    ap.add_argument('--retraso-consulta', type=float, metavar='S',
                    help='con --pausas: retraso de consulta máximo simulado (por defecto 20; 0 = como en P1)')
    ap.add_argument('--navegador', choices=('actual', 'plan'),
                    help='con --pausas: simula el navegador (movimiento.js actual o el que sigue el plan; ficha P2)')
    args = ap.parse_args()
    if args.comparar_cambios:
        import json

        def leer(ruta):
            return [json.loads(l) for l in ruta.read_text(encoding='utf-8').splitlines() if l.strip()]
        print(json.dumps(comparar_cambios(*map(leer, args.comparar_cambios), por_dia=args.por_dia),
                         ensure_ascii=False, indent=1))
        return 0
    if args.pausas:
        import json
        hasta = (datetime.strptime(args.hasta, '%Y-%m-%d').replace(tzinfo=ev.LOCAL) if args.hasta else None)
        fabrica = cargar_candidato(args.candidato) if args.candidato else dibujo_mapa
        from operadores.dbus.backend.prediccion import semaforos as sem
        huellas = huellas_de_semaforos(args.pausas, sem.RUTA)
        comprobar_misma_lista(fabrica, huellas)
        r = ejecutar_pausas(json.loads(args.pausas.read_text(encoding='utf-8')), args.dias, args.dsn, fabrica,
                            hasta=hasta, por_dia=args.por_dia, mostrar=lambda t: print(t, flush=True),
                            navegador=args.navegador, retraso_max_s=args.retraso_consulta, cambios=args.cambios)
        if r is not None:
            r['semaforos'] = huellas
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    r = ejecutar(args.dias, args.salida, args.dsn, mostrar=lambda t: print(t, flush=True))
    print(r['texto'])
    print(f"\nInforme en {r['carpeta']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
