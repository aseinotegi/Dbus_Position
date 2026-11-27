"""Análisis de una sesión de captura Dbus (carpeta con sesion.json, consultas.csv y posiciones.csv).

Uso:   python -m localizacion_buses analizar                 # la sesión más reciente de datos/capturas/
       python -m localizacion_buses analizar CARPETA         # una carpeta concreta
       python -m localizacion_buses analizar CARPETA --sin-gtfs

Escribe el informe en pantalla y, dentro de la carpeta de la sesión, ``informe.md`` y
``analisis.json``. Acepta el formato v1 (sin velocidad ni ocupación) y el v2.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from localizacion_buses.comun.config import CAPTURAS, DATOS
from localizacion_buses.comun.geo import Proyector, distancia_a_polilinea_m, haversine_m
from localizacion_buses.comun.informes import Informe, dur, fila_resumen, local, met, pct, porc, resumen  # noqa: F401

UMBRAL_ANTIGUO_S = 300
TOLERANCIA_M = 1.0
VELOCIDAD_IMPOSIBLE_KMH = 80
CAMPOS_OPCIONALES = [
    ('sentido', 'Sentido (direction_id / DirectionRef)'),
    ('parada_ref', 'Parada de referencia'),
    ('entidad_ref', 'Referencia de entidad'),
    ('velocidad_publicada', 'Velocidad publicada'),
    ('ocupacion_publicada', 'Ocupación publicada'),
    ('ocupacion_porcentaje', 'Ocupación en %'),
    ('rumbo_publicado', 'Rumbo (bearing)'),
    ('estado_parada', 'Estado respecto a la parada'),
    ('secuencia_parada', 'Secuencia de parada'),
    ('inicio_viaje', 'Inicio del viaje'),
    ('registro_utc', 'Hora de registro SIRI (RecordedAtTime)'),
]


# =========================================================================== utilidades

def parse_t(texto):
    if not texto:
        return None
    try:
        return datetime.fromisoformat(texto.strip().replace('Z', '+00:00')).astimezone(timezone.utc)
    except ValueError:
        return None


def parse_http(texto):
    if not texto:
        return None
    try:
        return parsedate_to_datetime(texto).astimezone(timezone.utc)
    except (TypeError, ValueError, IndexError):
        return None


def parse_f(texto):
    try:
        v = float(texto)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


# =========================================================================== carga

def cargar_sesion(carpeta):
    carpeta = Path(carpeta)
    sesion = {}
    if (carpeta / 'sesion.json').exists():
        sesion = json.loads((carpeta / 'sesion.json').read_text(encoding='utf-8'))
    with (carpeta / 'consultas.csv').open(encoding='utf-8-sig', newline='') as f:
        lector = csv.DictReader(f)
        cols_q = lector.fieldnames or []
        consultas = []
        for r in lector:
            r['ciclo'] = int(r['ciclo'])
            r['t_solicitud'] = parse_t(r.get('solicitud_utc'))
            r['t_recepcion'] = parse_t(r.get('recepcion_utc'))
            r['t_feed'] = parse_t(r.get('hora_feed_utc'))
            consultas.append(r)
    with (carpeta / 'posiciones.csv').open(encoding='utf-8-sig', newline='') as f:
        lector = csv.DictReader(f)
        cols_p = lector.fieldnames or []
        posiciones = []
        for r in lector:
            r['ciclo'] = int(r['ciclo'])
            r['gps'] = parse_t(r.get('gps_utc'))
            r['recepcion'] = parse_t(r.get('recepcion_utc'))
            r['lat'] = parse_f(r.get('latitud'))
            r['lon'] = parse_f(r.get('longitud'))
            r['valida'] = r.get('coordenada_valida') == '1' and r['lat'] is not None and r['lon'] is not None
            r['edad'] = (r['recepcion'] - r['gps']).total_seconds() if r['gps'] and r['recepcion'] else None
            posiciones.append(r)
    lineas = sesion.get('lineas') or sorted({c[6:] for c in cols_q if c.startswith('linea_')}, key=lambda x: (len(x), x))
    fuentes = list((sesion.get('fuentes') or {}).keys()) or sorted({q['fuente'] for q in consultas})
    return {'carpeta': carpeta, 'sesion': sesion, 'consultas': consultas, 'posiciones': posiciones,
            'cols_q': cols_q, 'cols_p': cols_p, 'lineas': [str(l) for l in lineas], 'fuentes': fuentes}


def ultima_sesion(logs):
    candidatas = sorted(p for p in Path(logs).glob('DBus-*') if (p / 'posiciones.csv').exists())
    return candidatas[-1] if candidatas else None


# =========================================================================== análisis

def analizar(d, gtfs=None):
    inf = Informe()
    res = {}
    Q, P, fuentes, lineas = d['consultas'], d['posiciones'], d['fuentes'], d['lineas']
    ses = d['sesion']
    version = ses.get('version_formato', 1)
    intervalo = ses.get('intervalo_s', 20)
    muestra = 'muestra' in str(d['carpeta']).lower() or ses.get('muestra_sintetica')

    inf.h1('Análisis de captura Dbus')
    if muestra:
        inf.p('> ⚠️ **MUESTRA CONTROLADA / SINTÉTICA.** Estos datos no son una captura real; sirven para '
              'verificar el análisis, no para sacar conclusiones sobre Dbus.')
    t_ini = min((q['t_solicitud'] for q in Q if q['t_solicitud']), default=None)
    t_fin = max((q['t_recepcion'] for q in Q if q['t_recepcion']), default=None)
    ciclos = max((q['ciclo'] for q in Q), default=0)
    duracion = (t_fin - t_ini).total_seconds() if t_ini and t_fin else None
    inf.tabla(['Dato', 'Valor'], [
        ['Carpeta', d['carpeta'].name],
        ['Formato', f'v{version}' + (' (sin velocidad ni ocupación)' if version < 2 else '')],
        ['Inicio / fin (hora local)', f'{local(t_ini)} → {local(t_fin)}'],
        ['Duración real', dur(duracion)],
        ['Rondas', f'{ciclos} (intervalo previsto {intervalo} s)'],
        ['Líneas', ', '.join(lineas)],
        ['Fuentes', ', '.join(fuentes)],
        ['Filas de posiciones', len(P)],
    ])
    res['sesion'] = {'carpeta': str(d['carpeta']), 'version_formato': version, 'inicio_utc': str(t_ini),
                     'fin_utc': str(t_fin), 'duracion_s': duracion, 'rondas': ciclos, 'intervalo_s': intervalo,
                     'lineas': lineas, 'muestra': bool(muestra)}
    inf.p(f'La resolución temporal está limitada por el intervalo de consulta ({intervalo} s): '
          'no se puede precisar el instante de publicación por debajo de ese margen.')

    # ------------------------------------------------------------------ 1. descargas
    inf.h2('1. Descargas: ¿llegan los ficheros?')
    filas, res['descargas'] = [], {}
    errores_por_fuente = {}
    for f in fuentes:
        qs = sorted((q for q in Q if q['fuente'] == f), key=lambda q: q['ciclo'])
        ok = [q for q in qs if q['estado'] == 'ok']
        err = [q for q in qs if q['estado'] != 'ok']
        tiempos = [(q['t_recepcion'] - q['t_solicitud']).total_seconds() for q in ok
                   if q['t_recepcion'] and q['t_solicitud']]
        shas = [q['sha256'] for q in ok if q.get('sha256')]
        cambios, previo = [], None
        for q in ok:
            if q.get('sha256') and q['sha256'] != previo:
                cambios.append(q['t_recepcion'])
                previo = q['sha256']
        int_cambios = [(b - a).total_seconds() for a, b in zip(cambios, cambios[1:]) if a and b]
        repetidas = len(ok) - len(cambios)
        retraso_feed = [(q['t_recepcion'] - q['t_feed']).total_seconds() for q in ok if q['t_feed'] and q['t_recepcion']]
        lm = {q.get('last_modified') for q in ok if q.get('last_modified')}
        errores_por_fuente[f] = Counter((q.get('error') or 'desconocido')[:140] for q in err)
        filas.append([f, len(qs), f'{len(ok)} ({porc(len(ok), len(qs))})', len(err),
                      dur(pct(tiempos, .5)), len(set(shas)), f'{repetidas} ({porc(repetidas, len(ok))})',
                      dur(pct(int_cambios, .5)), dur(pct(retraso_feed, .5)) if retraso_feed else 'no publica'])
        res['descargas'][f] = {'consultas': len(qs), 'ok': len(ok), 'error': len(err),
                               'descarga_s': resumen(tiempos), 'ficheros_distintos': len(set(shas)),
                               'consultas_fichero_repetido': repetidas, 'intervalo_cambio_fichero_s': resumen(int_cambios),
                               'recepcion_menos_hora_feed_s': resumen(retraso_feed), 'last_modified_distintos': len(lm),
                               'errores': dict(errores_por_fuente[f]),
                               'http': dict(Counter(q.get('http') or '—' for q in qs))}
    inf.tabla(['Fuente', 'Consultas', 'Correctas', 'Errores', 'Descarga (mediana)', 'Ficheros distintos',
               'Repiten fichero anterior', 'Cambio de fichero cada (mediana)', 'Recepción − hora del fichero'], filas)
    for f, c in errores_por_fuente.items():
        for msg, n in c.most_common(5):
            inf.item(f'**{f}** · {n} × `{msg}`')
    if any(errores_por_fuente.values()):
        inf.fin_lista()
    por_ciclo = defaultdict(dict)
    for q in Q:
        por_ciclo[q['ciclo']][q['fuente']] = q['estado'] == 'ok'
    ambas_mal = sum(1 for c in por_ciclo.values() if not any(c.values()))
    solo_una = Counter(next(f for f, ok in c.items() if ok) for c in por_ciclo.values()
                       if sum(c.values()) == 1 and len(c) > 1)
    inf.p(f'Rondas sin ninguna fuente disponible: **{ambas_mal}** de {len(por_ciclo)}. '
          + ('Rondas salvadas por una sola fuente: ' + ', '.join(f'{f} {n}' for f, n in solo_una.items())
             if solo_una else 'No hubo rondas en que solo una fuente respondiera.'))
    res['descargas']['rondas_sin_fuentes'] = ambas_mal
    res['descargas']['rondas_salvadas_por'] = dict(solo_una)

    # ------------------------------------------------------------------ 2. cobertura
    inf.h2('2. Cobertura: ¿qué vehículos y posiciones vienen?')
    filas, res['cobertura'] = [], {}
    for f in fuentes:
        ok = [q for q in Q if q['fuente'] == f and q['estado'] == 'ok']
        for l in lineas:
            pf = [p for p in P if p['fuente'] == f and p['linea'] == l]
            vacias = sum(1 for q in ok if str(q.get(f'linea_{l}', '')).strip() in ('0', ''))
            con_hora = sum(1 for p in pf if p['gps'])
            validas = sum(1 for p in pf if p['valida'])
            vehs = {p['vehiculo_id'] for p in pf if p['vehiculo_id']}
            viajes = {p['viaje_id'] for p in pf if p['viaje_id']}
            media = len(pf) / len(ok) if ok else 0
            filas.append([f, l, len(vehs), len(viajes), len(pf), f'{media:.1f}', porc(con_hora, len(pf)),
                          porc(validas, len(pf)), f'{vacias} / {len(ok)}'])
            res['cobertura'][f'{f}|{l}'] = {'vehiculos': len(vehs), 'viajes': len(viajes), 'posiciones': len(pf),
                                            'con_hora_gps': con_hora, 'coord_validas': validas,
                                            'consultas_ok_sin_vehiculos': vacias, 'consultas_ok': len(ok)}
    inf.tabla(['Fuente', 'Línea', 'Vehículos', 'Viajes', 'Posiciones', 'Por consulta', 'Con hora GPS',
               'Coord. válidas', 'Consultas OK sin buses'], filas)
    # evolución temporal (combinando fuentes)
    if t_ini and duracion and duracion > 600:
        tramo = 600 if duracion <= 4 * 3600 else 1800
        cubos = defaultdict(lambda: defaultdict(set))
        for p in P:
            if p['recepcion']:
                k = int((p['recepcion'] - t_ini).total_seconds() // tramo)
                cubos[k][p['linea']].add(p['vehiculo_id'])
        filas = []
        for k in range(int(duracion // tramo) + 1):
            t = t_ini + timedelta(seconds=k * tramo)
            filas.append([t.astimezone().strftime('%H:%M')] + [len(cubos[k][l]) for l in lineas])
        inf.p(f'Vehículos distintos vistos por tramo de {tramo // 60} min (ambas fuentes):')
        inf.tabla(['Desde'] + [f'L{l}' for l in lineas], filas)

    # ------------------------------------------------------------------ 3. actualización
    inf.h2('3. Actualización: ¿cada cuánto cambia la posición de un bus?')
    filas, res['actualizacion'] = [], {}
    nuevas_por_fuente = {}
    congelados_txt = []
    for f in fuentes:
        series = defaultdict(list)
        for p in sorted((p for p in P if p['fuente'] == f and p['gps'] and p['valida']),
                        key=lambda p: (p['ciclo'])):
            series[(p['vehiculo_id'], p['viaje_id'])].append(p)
        intervalos, repetidas, total, nuevas = [], 0, 0, []
        retrocesos = 0
        congelados = []      # (segundos publicada sin cambiar, vehículo, gps)
        primer_ciclo = min((q['ciclo'] for q in Q if q['fuente'] == f and q['estado'] == 'ok'), default=0)
        for serie in series.values():
            ultimo, desde = None, None
            for p in serie:
                total += 1
                clave = (p['gps'], round(p['lat'], 6), round(p['lon'], 6))
                if ultimo is not None and clave == ultimo:
                    repetidas += 1
                    continue
                if ultimo is not None and p['gps'] < ultimo[0]:
                    retrocesos += 1
                    continue
                if ultimo is not None and p['gps'] > ultimo[0]:
                    intervalos.append((p['gps'] - ultimo[0]).total_seconds())
                if desde is not None:
                    congelados.append(((p['recepcion'] - desde[0]).total_seconds(), p['vehiculo_id'], desde[1]))
                # el primer punto visto al arrancar la captura no es «nuevo»: ya estaba publicado
                if ultimo is not None or p['ciclo'] > primer_ciclo:
                    nuevas.append(p)
                ultimo, desde = clave, (p['recepcion'], p['gps'])
            if desde is not None and serie[-1]['recepcion']:
                congelados.append(((serie[-1]['recepcion'] - desde[0]).total_seconds(), serie[-1]['vehiculo_id'], desde[1]))
        nuevas_por_fuente[f] = nuevas
        r = resumen(intervalos)
        largos = [c for c in congelados if c[0] > 300]
        filas.append([f, total, len(nuevas), f'{repetidas} ({porc(repetidas, total)})', retrocesos,
                      dur(r['mediana']), dur(r['p95']), dur(r['max']), len(largos)])
        res['actualizacion'][f] = {'lecturas': total, 'posiciones_nuevas': len(nuevas), 'repetidas': repetidas,
                                   'retrocesos': retrocesos, 'intervalo_gps_s': r,
                                   'publicada_sin_cambiar_mas_5min': len(largos),
                                   'max_publicada_sin_cambiar_s': max((c[0] for c in congelados), default=None)}
        for c in sorted(largos, reverse=True)[:3]:
            congelados_txt.append(f'{f}: vehículo {c[1]} siguió publicado {dur(c[0])} con la posición GPS de {local(c[2])}')
    inf.tabla(['Fuente', 'Lecturas', 'Posiciones nuevas', 'Repetidas (misma hora y punto)', 'Retrocesos',
               'Intervalo GPS (mediana)', 'p95', 'Máx.', 'Congelados > 5 min'], filas)
    inf.p('«Intervalo GPS» es el tiempo entre dos horas GPS distintas del mismo vehículo y viaje. '
          'Un máximo alto suele indicar paradas en cabecera o huecos de publicación. «Congelados» cuenta '
          'las veces que un bus siguió en el fichero más de 5 min con la misma posición: el mapa debe marcarlo como antiguo.')
    for t in congelados_txt:
        inf.item(t)
    if congelados_txt:
        inf.fin_lista()

    # ------------------------------------------------------------------ 4. frescura
    inf.h2('4. Frescura: ¿qué antigüedad tiene el punto al recibirlo?')
    filas, res['frescura'] = [], {}
    for f in fuentes:
        edades = [p['edad'] for p in P if p['fuente'] == f and p['edad'] is not None]
        edades_nuevas = [p['edad'] for p in nuevas_por_fuente.get(f, []) if p['edad'] is not None]
        viejas = sum(1 for e in edades if e > UMBRAL_ANTIGUO_S)
        futuras = sum(1 for e in edades if e < -5)
        ra, rn = resumen(edades), resumen(edades_nuevas)
        filas.append([f, 'todas las lecturas', ra['n'], dur(ra['mediana']), dur(ra['p95']), dur(ra['max']),
                      porc(viejas, len(edades)), futuras])
        filas.append([f, 'al aparecer un punto nuevo', rn['n'], dur(rn['mediana']), dur(rn['p95']), dur(rn['max']),
                      porc(sum(1 for e in edades_nuevas if e > UMBRAL_ANTIGUO_S), len(edades_nuevas)), ''])
        res['frescura'][f] = {'todas_s': ra, 'al_aparecer_s': rn, 'mas_de_umbral': viejas,
                              'umbral_s': UMBRAL_ANTIGUO_S, 'hora_gps_en_futuro': futuras}
    inf.tabla(['Fuente', 'Momento', 'n', 'Edad mediana', 'p95', 'Máx.', f'> {UMBRAL_ANTIGUO_S} s',
               'GPS en el futuro (>5 s)'], filas)
    inf.p('La edad «al aparecer» es la latencia mínima de la cadena: con qué antigüedad llega un punto '
          'la primera vez que lo vemos. Es lo mejor que podría mostrar el mapa.')
    # cadena de latencia: GPS -> hora del fichero -> Last-Modified -> recepción
    qidx = {(q['ciclo'], q['fuente']): q for q in Q}
    filas, res['cadena'] = [], {}
    for f in fuentes:
        tramos = defaultdict(list)
        for p in nuevas_por_fuente.get(f, []):
            q = qidx.get((p['ciclo'], f))
            if not q:
                continue
            lm = parse_http(q.get('last_modified'))
            if q['t_feed']:
                tramos['gps→fichero'].append((q['t_feed'] - p['gps']).total_seconds())
            if lm and q['t_feed']:
                tramos['fichero→publicado'].append((lm - q['t_feed']).total_seconds())
            if lm:
                tramos['gps→publicado'].append((lm - p['gps']).total_seconds())
                tramos['publicado→recibido'].append((p['recepcion'] - lm).total_seconds())
        for t in ('gps→fichero', 'fichero→publicado', 'gps→publicado', 'publicado→recibido'):
            r = resumen(tramos[t])
            if r['n']:
                filas.append([f, t, r['n'], dur(r['mediana']), dur(r['p95']), dur(r['max'])])
            res['cadena'][f'{f}|{t}'] = r
    if filas:
        inf.p('**¿Dónde se acumula el retraso?** Para cada punto nuevo, tramo a tramo '
              '(hora GPS → hora declarada en el fichero → `Last-Modified` del servidor → nuestra descarga):')
        inf.tabla(['Fuente', 'Tramo', 'n', 'Mediana', 'p95', 'Máx.'], filas)
        inf.p('«publicado→recibido» depende de nuestro intervalo de consulta (hasta un intervalo de espera). '
              '`Last-Modified` tiene resolución de 1 s.')

    # ------------------------------------------------------------------ 5. concordancia
    inf.h2('5. Concordancia entre fuentes')
    puntos = defaultdict(dict)   # (veh, viaje, gps) -> fuente -> (lat, lon, ciclo) de la primera lectura
    variantes = defaultdict(lambda: defaultdict(set))   # misma clave -> fuente -> coordenadas distintas
    for p in P:
        if p['gps'] and p['valida']:
            k = (p['vehiculo_id'], p['viaje_id'], p['gps'])
            prev = puntos[k].get(p['fuente'])
            if prev is None or p['ciclo'] < prev[2]:
                puntos[k][p['fuente']] = (p['lat'], p['lon'], p['ciclo'])
            variantes[k][p['fuente']].add((round(p['lat'], 7), round(p['lon'], 7)))
    inestables = {f: sum(1 for v in variantes.values() if len(v.get(f, ())) > 1) for f in fuentes}
    res['concordancia'] = {}
    if len(fuentes) >= 2:
        a, b = fuentes[0], fuentes[1]
        comunes = [(k, v) for k, v in puntos.items() if a in v and b in v]
        dist = []
        for k, v in comunes:
            # peor par entre todas las coordenadas que cada fuente dio para el mismo punto
            peor = max(((haversine_m(x[0], x[1], y[0], y[1]), x, y)
                        for x in variantes[k][a] for y in variantes[k][b]), key=lambda t: t[0])
            dist.append((peor[0], k, {a: peor[1], b: peor[2]}))
        desac = [x for x in dist if x[0] > TOLERANCIA_M]
        solo_a = sum(1 for v in puntos.values() if a in v and b not in v)
        solo_b = sum(1 for v in puntos.values() if b in v and a not in v)
        primero = Counter()
        ventaja_ciclos = []
        for k, v in comunes:
            dc = v[a][2] - v[b][2]
            primero['misma ronda' if dc == 0 else (f'{b} antes' if dc > 0 else f'{a} antes')] += 1
            if dc:
                ventaja_ciclos.append(abs(dc))
        rd = resumen([x[0] for x in dist])
        inf.tabla(['Dato', 'Valor'], [
            ['Puntos (vehículo, viaje, hora GPS) en ambas fuentes', len(comunes)],
            [f'Solo en {a}', solo_a], [f'Solo en {b}', solo_b],
            ['Distancia entre fuentes (mediana / máx.)', f'{met(rd["mediana"])} / {met(rd["max"])}'],
            [f'Desacuerdos > {TOLERANCIA_M:.0f} m', len(desac)],
            ['Mismo punto con coordenadas que cambian dentro de una fuente',
             ', '.join(f'{f}: {n}' for f, n in inestables.items())],
            ['Quién publica antes el mismo punto', ', '.join(f'{k}: {n}' for k, n in primero.most_common()) or '—'],
            ['Adelanto cuando lo hay (rondas)', f'mediana {pct(ventaja_ciclos, .5) or 0:.0f}, máx. {max(ventaja_ciclos, default=0)}'],
        ])
        for dm, k, v in sorted(desac, reverse=True)[:10]:
            inf.item(f'Vehículo {k[0]} viaje {k[1]} {local(k[2])}: {met(dm)} · {a} {v[a][0]:.6f},{v[a][1]:.6f} · '
                     f'{b} {v[b][0]:.6f},{v[b][1]:.6f}')
        if desac:
            inf.fin_lista()
        mismo_gps_otro_viaje = Counter()
        por_vg = defaultdict(set)
        for (veh, viaje, gps), v in puntos.items():
            por_vg[(veh, gps)].add(viaje)
        mismo_gps_otro_viaje = sum(1 for s in por_vg.values() if len(s) > 1)
        if mismo_gps_otro_viaje:
            inf.p(f'⚠️ {mismo_gps_otro_viaje} casos con el mismo vehículo y hora GPS pero distinto viaje.')
        res['concordancia'] = {'comunes': len(comunes), f'solo_{a}': solo_a, f'solo_{b}': solo_b,
                               'distancia_m': rd, 'desacuerdos': len(desac), 'primero': dict(primero),
                               'mismo_gps_otro_viaje': mismo_gps_otro_viaje, 'inestables': inestables,
                               'ejemplos_desacuerdo': [{'vehiculo': k[0], 'viaje': k[1], 'gps': str(k[2]), 'm': dm,
                                                        a: v[a][:2], b: v[b][:2]} for dm, k, v in desac[:20]]}

    # ------------------------------------------------------------------ 6. ventaja al combinar
    inf.h2('6. Ventaja al combinar las dos fuentes')
    estado = {f: {} for f in fuentes}      # fuente -> veh -> mejor gps hasta la ronda
    ganancia = {f: [] for f in fuentes}
    recuperadas = Counter()
    total_vc = 0
    filas_ciclo = defaultdict(lambda: defaultdict(list))
    for p in P:
        if p['gps'] and p['valida']:
            filas_ciclo[p['ciclo']][p['fuente']].append(p)
    for c in range(1, ciclos + 1):
        for f in fuentes:
            for p in filas_ciclo[c].get(f, []):
                prev = estado[f].get(p['vehiculo_id'])
                if prev is None or p['gps'] > prev:
                    estado[f][p['vehiculo_id']] = p['gps']
        vehs = set().union(*(set(e) for e in estado.values()))
        for v in vehs:
            valores = {f: estado[f].get(v) for f in fuentes}
            mejor = max(x for x in valores.values() if x)
            total_vc += 1
            for f in fuentes:
                if valores[f] is None:
                    recuperadas[f] += 1
                else:
                    ganancia[f].append((mejor - valores[f]).total_seconds())
    filas, res['combinar'] = [], {}
    for f in fuentes:
        g = ganancia[f]
        mejoradas = [x for x in g if x > 0]
        filas.append([f'Solo {f}', total_vc, len(mejoradas), porc(len(mejoradas), len(g)),
                      dur(sum(mejoradas) / len(mejoradas)) if mejoradas else '0 s', dur(max(g, default=0)), recuperadas[f]])
        res['combinar'][f] = {'vehiculo_ronda': total_vc, 'mejoradas': len(mejoradas),
                              'segundos_ganados': resumen(mejoradas), 'recuperadas': recuperadas[f]}
    inf.tabla(['Comparado con', 'Vehículo×ronda', 'Rondas con punto más nuevo al combinar', '%',
               'Ganancia media cuando la hay', 'Ganancia máx.', 'Vehículos que esa fuente no tenía'], filas)
    inf.p('Se simula lo que mostraría el mapa en cada ronda: la mejor hora GPS conocida por vehículo '
          'usando una sola fuente frente a usar ambas.')

    # ------------------------------------------------------------------ 7. saltos
    inf.h2('7. Saltos entre puntos sucesivos del mismo viaje')
    unicos = {}
    for k, v in puntos.items():
        lat, lon, _ = next(iter(v.values()))
        unicos[k] = (lat, lon)
    series = defaultdict(list)
    for (veh, viaje, gps), (lat, lon) in unicos.items():
        series[(veh, viaje)].append((gps, lat, lon))
    saltos = []
    for (veh, viaje), s in series.items():
        s.sort()
        for (g1, la1, lo1), (g2, la2, lo2) in zip(s, s[1:]):
            dt = (g2 - g1).total_seconds()
            dm = haversine_m(la1, lo1, la2, lo2)
            saltos.append({'veh': veh, 'viaje': viaje, 'gps': g2, 'dt': dt, 'm': dm,
                           'kmh': dm / dt * 3.6 if dt > 0 else None})
    rd, rt = resumen([s['m'] for s in saltos]), resumen([s['dt'] for s in saltos])
    rv = resumen([s['kmh'] for s in saltos if s['kmh'] is not None])
    imposibles = [s for s in saltos if s['kmh'] and s['kmh'] > VELOCIDAD_IMPOSIBLE_KMH]
    quietos = sum(1 for s in saltos if s['m'] < 10)
    kmh = lambda x: '—' if x is None else f'{x:.1f} km/h'  # noqa: E731
    inf.tabla(['Medida', 'n', 'Mediana', 'p95', 'Máx.'], [
        ['Distancia', rd['n'], met(rd['mediana']), met(rd['p95']), met(rd['max'])],
        ['Tiempo entre horas GPS', rt['n'], dur(rt['mediana']), dur(rt['p95']), dur(rt['max'])],
        ['Velocidad media implícita', rv['n'], kmh(rv['mediana']), kmh(rv['p95']), kmh(rv['max'])],
    ])
    inf.p(f'Saltos sin desplazamiento (< 10 m): {quietos} ({porc(quietos, len(saltos))}). '
          f'Saltos con velocidad media > {VELOCIDAD_IMPOSIBLE_KMH} km/h (sospechosos): {len(imposibles)}. '
          'La media entre muestras no equivale a velocidad instantánea.')
    for s in sorted(imposibles, key=lambda s: -s['kmh'])[:5]:
        inf.item(f'Vehículo {s["veh"]} {local(s["gps"])}: {met(s["m"])} en {dur(s["dt"])} ({s["kmh"]:.0f} km/h)')
    if imposibles:
        inf.fin_lista()
    res['saltos'] = {'distancia_m': rd, 'tiempo_s': rt, 'kmh': rv, 'sin_desplazamiento': quietos,
                     'sospechosos': len(imposibles)}

    # ------------------------------------------------------------------ 8. campos
    inf.h2('8. Campos opcionales: ¿cuáles vienen y cuáles no?')
    filas, res['campos'] = [], {}
    for f in fuentes:
        pf = [p for p in P if p['fuente'] == f]
        for col, nombre in CAMPOS_OPCIONALES:
            if col not in d['cols_p']:
                filas.append([f, nombre, 'no capturado (formato v1)', '', ''])
                continue
            vals = [p.get(col, '') for p in pf]
            llenos = [v for v in vals if v not in ('', None)]
            cnt = Counter(llenos)
            if not llenos:
                estado_c = '❌ nunca viene'
            elif len(cnt) == 1:
                estado_c = f'⚠️ constante «{next(iter(cnt))}»'
            elif col in ('sentido', 'parada_ref', 'entidad_ref', 'inicio_viaje', 'registro_utc', 'secuencia_parada'):
                estado_c = '✅ viene y varía'
            else:
                estado_c = '✅ varía'
            top = ', '.join(f'{v} ({n})' for v, n in cnt.most_common(3)) if len(cnt) <= 12 else f'{len(cnt)} valores distintos'
            filas.append([f, nombre, estado_c, porc(len(llenos), len(vals)), top])
            res['campos'][f'{f}|{col}'] = {'rellenos': len(llenos), 'total': len(vals), 'distintos': len(cnt),
                                           'top': cnt.most_common(5) if len(cnt) <= 50 else None}
    inf.tabla(['Fuente', 'Campo', 'Estado', 'Relleno', 'Valores más frecuentes'], filas)
    if 'velocidad_publicada' in d['cols_p']:
        vel = {(p['fuente'], p['vehiculo_id'], p['viaje_id'], p['gps']): parse_f(p.get('velocidad_publicada'))
               for p in P if p['gps']}
        for f in fuentes:
            moviendo = [s for s in saltos if s['m'] > 100 and s['dt'] > 0]
            ceros = sum(1 for s in moviendo if vel.get((f, s['veh'], s['viaje'], s['gps'])) == 0)
            con_dato = sum(1 for s in moviendo if vel.get((f, s['veh'], s['viaje'], s['gps'])) is not None)
            if con_dato:
                inf.item(f'{f}: en {ceros} de {con_dato} saltos de más de 100 m la velocidad publicada era 0.')
        inf.fin_lista()

    # ------------------------------------------------------------------ 9. GTFS estático
    res['gtfs'] = None
    if gtfs is not None and gtfs.disponible:
        inf.h2('9. Cruce con el GTFS estático (destino, sentido, trazado)')
        fi = gtfs.resumen.get('feed_info', {})
        inf.p(f'GTFS: {gtfs.mensaje}. Versión {fi.get("feed_version", "—")}, vigencia '
              f'{fi.get("feed_start_date", "?")}–{fi.get("feed_end_date", "?")}.')
        viajes = {p['viaje_id']: p['linea'] for p in P if p['viaje_id']}
        en_gtfs = {v: gtfs.viaje(v) for v in viajes}
        encontrados = [v for v, g in en_gtfs.items() if g]
        ruta_ok = sum(1 for v in encontrados if gtfs.resumen['rutas'].get(en_gtfs[v]['ruta'], {}).get('corto') == viajes[v]
                      or en_gtfs[v]['ruta'] == viajes[v])
        paradas = {p['parada_ref'] for p in P if p.get('parada_ref')}
        paradas_ok = sum(1 for s in paradas if gtfs.parada(s))
        en_patron, con_patron = 0, 0
        for p in P:
            g = en_gtfs.get(p['viaje_id'])
            tr = gtfs.trazado(g['shape']) if g else None
            if tr and tr['paradas'] and p.get('parada_ref'):
                con_patron += 1
                en_patron += p['parada_ref'] in tr['paradas']
        dist = []
        proy = Proyector(43.31, -1.98)
        cache_xy = {}
        for (veh, viaje, gps), (lat, lon) in unicos.items():
            g = en_gtfs.get(viaje)
            tr = gtfs.trazado(g['shape']) if g else None
            if not tr or len(tr['puntos']) < 2:
                continue
            xy = cache_xy.get(g['shape'])
            if xy is None:
                xy = cache_xy[g['shape']] = [proy.xy(a, b) for a, b in tr['puntos']]
            dist.append(distancia_a_polilinea_m(proy, xy, lat, lon))
        rdist = resumen(dist)
        sentido_rt = {f: sum(1 for p in P if p['fuente'] == f and p.get('sentido')) for f in fuentes}
        inf.tabla(['Comprobación', 'Resultado'], [
            ['Viajes en tiempo real que existen en trips.txt', f'{len(encontrados)} / {len(viajes)} ({porc(len(encontrados), len(viajes))})'],
            ['… y cuya ruta coincide con la línea publicada', f'{ruta_ok} / {len(encontrados)}'],
            ['Paradas de referencia que existen en stops.txt', f'{paradas_ok} / {len(paradas)} ({porc(paradas_ok, len(paradas))})'],
            ['Parada de referencia dentro del patrón del viaje', f'{en_patron} / {con_patron} ({porc(en_patron, con_patron)})'],
            ['Distancia del punto GPS al trazado del viaje (mediana / p95 / máx.)',
             f'{met(rdist["mediana"])} / {met(rdist["p95"])} / {met(rdist["max"])}'],
            ['Puntos a más de 50 m / 150 m del trazado',
             f'{sum(1 for x in dist if x > 50)} / {sum(1 for x in dist if x > 150)} de {len(dist)}'],
            ['Sentido informado en tiempo real (filas)', ', '.join(f'{f}: {n}' for f, n in sentido_rt.items())],
        ])
        inf.p('Si los viajes cruzan con trips.txt, el destino (trip_headsign), el sentido (direction_id) y '
              'el trazado (shape_id) se obtienen del GTFS estático aunque el tiempo real no los publique.')
        res['gtfs'] = {'viajes': len(viajes), 'viajes_encontrados': len(encontrados), 'ruta_coincide': ruta_ok,
                       'paradas': len(paradas), 'paradas_encontradas': paradas_ok, 'parada_en_patron': en_patron,
                       'con_patron': con_patron, 'distancia_trazado_m': rdist,
                       'mas_50m': sum(1 for x in dist if x > 50), 'mas_150m': sum(1 for x in dist if x > 150)}
    elif gtfs is not None:
        inf.h2('9. Cruce con el GTFS estático')
        inf.p(f'⚠️ No disponible: {gtfs.mensaje}')

    # ------------------------------------------------------------------ 10. veredicto
    inf.h2('10. Veredicto: ¿hay base para un proyecto de localización?')
    criterios = veredicto(res, fuentes)
    inf.tabla(['', 'Criterio', 'Observado', 'Lectura'], criterios)
    rojos = sum(1 for c in criterios if c[0] == '❌')
    amarillos = sum(1 for c in criterios if c[0] == '⚠️')
    if muestra:
        conclusion = 'Muestra sintética: el veredicto solo valida que el análisis funciona.'
    elif duracion is not None and duracion < 1800:
        conclusion = ('Captura corta (< 30 min): orientativo. Repite con la captura de 2 h para confirmar '
                      'en horas de distinta demanda.')
    else:
        conclusion = ''
    if rojos:
        inf.p(f'**Resultado: base insuficiente ({rojos} criterios en rojo).** {conclusion}')
    elif amarillos:
        inf.p(f'**Resultado: hay base, con {amarillos} reservas a vigilar.** {conclusion}')
    else:
        inf.p(f'**Resultado: hay base sólida para el mapa de posiciones.** {conclusion}')
    res['veredicto'] = [{'estado': c[0], 'criterio': c[1], 'observado': c[2], 'lectura': c[3]} for c in criterios]
    return inf, res


def veredicto(res, fuentes):
    c = []
    for f in fuentes:
        d = res['descargas'][f]
        r = d['ok'] / d['consultas'] if d['consultas'] else 0
        c.append(['✅' if r >= .97 else '⚠️' if r >= .85 else '❌', f'Disponibilidad {f}', f'{100 * r:.1f} % correctas',
                  'estable' if r >= .97 else 'conviene una fuente de respaldo' if r >= .85 else 'poco fiable'])
    tot = sum(v['posiciones'] for v in res['cobertura'].values())
    val = sum(min(v['con_hora_gps'], v['coord_validas']) for v in res['cobertura'].values())
    r = val / tot if tot else 0
    c.append(['✅' if r >= .98 else '⚠️' if r >= .9 else '❌', 'Posiciones utilizables (hora GPS y coordenada)',
              f'{100 * r:.1f} % de {tot}', 'casi todas usables' if r >= .98 else 'hay que filtrar' if r >= .9 else 'datos incompletos'])
    vacias = [(k, v) for k, v in res['cobertura'].items() if v['consultas_ok'] and v['vehiculos'] == 0]
    c.append(['✅' if not vacias else '⚠️', 'Todas las líneas con vehículos',
              'sí' if not vacias else 'sin buses: ' + ', '.join(k for k, _ in vacias),
              'cobertura completa' if not vacias else 'revisar horario o identificador de línea'])
    edades = [res['frescura'][f]['al_aparecer_s']['mediana'] for f in fuentes if res['frescura'][f]['al_aparecer_s']['n']]
    e = min(edades) if edades else None
    c.append(['❌' if e is None else '✅' if e <= 90 else '⚠️' if e <= UMBRAL_ANTIGUO_S else '❌',
              'Frescura del punto nuevo (mediana)', dur(e),
              'casi tiempo real' if e is not None and e <= 90 else
              'útil si se muestra la edad' if e is not None and e <= UMBRAL_ANTIGUO_S else 'demasiado viejo'])
    ints = [res['actualizacion'][f]['intervalo_gps_s']['mediana'] for f in fuentes
            if res['actualizacion'][f]['intervalo_gps_s']['n']]
    i = min(ints) if ints else None
    c.append(['❌' if i is None else '✅' if i <= 60 else '⚠️' if i <= 150 else '❌',
              'Cadencia de posiciones nuevas (mediana)', dur(i),
              'fluida' if i is not None and i <= 60 else 'a saltos: no animar el icono' if i is not None and i <= 150
              else 'muy espaciada'])
    co = res.get('concordancia') or {}
    if co:
        ganancias = [res['combinar'][f]['mejoradas'] for f in fuentes]
        redundante = co.get('desacuerdos', 0) == 0 and max(ganancias) == 0
        c.append(['ℹ️', 'Redundancia entre fuentes',
                  f'{co.get("comunes", 0)} puntos comunes, {co.get("desacuerdos", 0)} desacuerdos, '
                  f'mejoras al combinar {"/".join(str(g) for g in ganancias)}',
                  'mismo dato: una principal y la otra de respaldo' if redundante
                  else 'combinar aporta algo: mantener ambas'])
    g = res.get('gtfs')
    if g:
        r = g['viajes_encontrados'] / g['viajes'] if g['viajes'] else 0
        c.append(['✅' if r >= .95 else '⚠️' if r >= .7 else '❌', 'Cruce de viajes con GTFS estático',
                  f'{100 * r:.0f} %', 'destino, sentido y trazado disponibles' if r >= .95 else 'cruce parcial'])
        p95 = g['distancia_trazado_m']['p95']
        if p95 is not None:
            c.append(['✅' if p95 <= 50 else '⚠️' if p95 <= 150 else '❌', 'Ajuste GPS al trazado (p95)', met(p95),
                      'GPS coherente con el recorrido' if p95 <= 50 else 'desvíos o ruido a revisar'])
    for f in fuentes:
        for campo, nombre in (('velocidad_publicada', 'Velocidad'), ('ocupacion_publicada', 'Ocupación')):
            info = res['campos'].get(f'{f}|{campo}')
            if info is None:
                continue
            if not info['rellenos']:
                obs, lec = 'no viene', 'no utilizable'
            elif info['distintos'] == 1:
                obs, lec = f'constante {info["top"][0][0]!r}', 'no informativa'
            else:
                obs, lec = f'{info["distintos"]} valores', 'revisar calidad antes de mostrar'
            c.append(['ℹ️', f'{nombre} en {f}', obs, lec])
    return c


# =========================================================================== CLI

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('carpeta', nargs='?', type=Path, help='carpeta de la sesión (por defecto, la última de datos/capturas/)')
    parser.add_argument('--sin-gtfs', action='store_true', help='no cruzar con el GTFS estático')
    parser.add_argument('--sin-descarga', action='store_true', help='usar solo el GTFS en caché')
    parser.add_argument('--salida', type=Path, help='carpeta donde escribir informe.md y analisis.json')
    args = parser.parse_args()
    carpeta = args.carpeta or ultima_sesion(CAPTURAS)
    if carpeta is None or not (Path(carpeta) / 'posiciones.csv').exists():
        parser.error('No encuentro una sesión con posiciones.csv. Indica la carpeta o ejecuta antes la captura.')
    d = cargar_sesion(carpeta)
    gtfs = None
    if not args.sin_gtfs:
        from localizacion_buses.red_de_transporte.gtfs_estatico import GtfsEstatico
        gtfs = GtfsEstatico.cargar(DATOS, descargar_si_falta=not args.sin_descarga)
    inf, res = analizar(d, gtfs)
    texto = inf.texto()
    print(texto)
    salida = args.salida or Path(carpeta)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / 'informe.md').write_text(texto, encoding='utf-8')
    (salida / 'analisis.json').write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    print(f'Informe guardado en {salida / "informe.md"} y {salida / "analisis.json"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
