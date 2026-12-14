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

Uso:  python -m operadores.dbus evaluar-posicion --dias 7
"""

from __future__ import annotations

import argparse
import bisect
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dias', type=int, default=7)
    ap.add_argument('--salida', type=Path, default=INFORMES)
    ap.add_argument('--dsn')
    args = ap.parse_args()
    r = ejecutar(args.dias, args.salida, args.dsn, mostrar=lambda t: print(t, flush=True))
    print(r['texto'])
    print(f"\nInforme en {r['carpeta']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
