"""Red multimodal de un día: todas las paradas, viajes y transbordos a pie de los operadores de la zona.

Es la base del planificador de viajes (paso 2, RAPTOR). La estructura sigue la de RAPTOR:

- **Paradas**: identificador único ``<carpeta>:<stop_id>`` (p. ej. ``dbus:34``, ``renfe-cercanias:11511``).
- **Patrones**: viajes que recorren exactamente la misma secuencia de paradas de una línea, ordenados por hora y
  sin adelantamientos entre ellos (si un viaje adelanta a otro, va a otro patrón). Horas en segundos desde la
  medianoche del día pedido; los nocturnos del día anterior aparecen con horas negativas o pequeñas.
- **Transbordos a pie** entre paradas a menos de ``RADIO_M``: tiempo = distancia × ``RODEO`` / ``VELOCIDAD_PIE``
  + ``MARGEN_TRANSBORDO_S``.
"""

from __future__ import annotations

import gzip
import io
import json
import math
import os
import re
import tempfile
from collections import Counter, defaultdict
from datetime import date

from . import gtfs, paradas as paradas_mod, saneado

ZONA_GIPUZKOA = (42.88, 43.42, -2.62, -1.72)    # lat mín, lat máx, lon mín, lon máx (con margen en los límites)
RADIO_M = 400
RODEO = 1.3                                      # la calle no es una línea recta
VELOCIDAD_PIE = 1.25                             # m/s (4,5 km/h)
MARGEN_TRANSBORDO_S = 60                         # orientarse, cruzar, llegar al andén
VERSION = 9                                      # 9: líneas de cada parada y paradas sin servicio (#520); 8: festivos con servicio de domingo (#494); 7: Dbus 00:00 (#479)

# Feeds que escriben «00:00» en vez de «24:00» los viajes que arrancan a medianoche al final del día (#479)
MEDIANOCHE_AL_FINAL = {'dbus'}


def distancia_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742000 * math.asin(math.sqrt(a))


def tiempo_a_pie(metros):
    return round(MARGEN_TRANSBORDO_S + metros * RODEO / VELOCIDAD_PIE)


def construir(feeds, dia: date, zona=ZONA_GIPUZKOA, avisar=print):
    """``feeds``: {carpeta: (servicio, ruta_zip)}. Devuelve la red como diccionario serializable."""
    la0, la1, lo0, lo1 = zona

    def dentro(lat, lon):
        return la0 <= lat <= la1 and lo0 <= lon <= lo1

    paradas, patrones, operadores, trazados, estimados = {}, [], {}, {}, {}
    lineas_parada, sin_servicio = {}, {}
    for carpeta, (servicio, ruta) in sorted(feeds.items()):
        lineas_feed = {}
        p, rutas, viajes = gtfs.leer(ruta, dia, dentro, medianoche_al_final=carpeta in MEDIANOCHE_AL_FINAL,
                                     lineas=lineas_feed)
        estimado = gtfs.servicio_estimado(ruta, dia)
        if estimado:
            estimados[carpeta] = estimado          # festivo que el operador no marca: su servicio de domingo (#494)
        avisar(f'  {carpeta:30} {len(viajes):6} viajes en la zona')
        usadas = {s for v in viajes for s in v['paradas']}
        # Líneas de cada parada aunque no circulen hoy, y paradas sin ningún viaje hoy (#520): la ficha de la parada
        # sigue existiendo para decir qué líneas tiene y enseñar sus avisos (horarios sin publicar, festivos).
        for sid, rids in lineas_feed.items():
            infos = [rutas.get(r, {'linea': r, 'modo': 'bus'}) for r in rids]
            lineas_parada[f'{carpeta}:{sid}'] = sorted({i['linea'] for i in infos})
            if sid not in usadas:
                sin_servicio[f'{carpeta}:{sid}'] = {'nombre': p[sid]['nombre'], 'lat': p[sid]['lat'],
                                                    'lon': p[sid]['lon'], 'operador': carpeta,
                                                    'modos': sorted({i['modo'] for i in infos})}
        if not viajes:
            continue
        for sid in usadas:
            paradas[f'{carpeta}:{sid}'] = {'nombre': p[sid]['nombre'], 'lat': p[sid]['lat'], 'lon': p[sid]['lon'],
                                           'operador': carpeta, 'modos': set()}
        grupos = defaultdict(list)
        for v in viajes:
            grupos[(v['route_id'], tuple(v['paradas']))].append(v)
        for (route_id, secuencia), lista in grupos.items():
            ruta_info = rutas.get(route_id, {'linea': route_id, 'nombre': '', 'modo': 'bus', 'color': None})
            for sub in sin_adelantamientos(lista):
                pid = f'{carpeta}:{len(patrones)}'
                shape = Counter(v.get('shape') for v in sub if v.get('shape')).most_common(1)
                for sid in secuencia:
                    paradas[f'{carpeta}:{sid}']['modos'].add(ruta_info['modo'])
                patrones.append({
                    'id': pid, 'operador': carpeta, 'servicio': servicio, 'linea': ruta_info['linea'],
                    'nombre': ruta_info['nombre'], 'modo': ruta_info['modo'], 'color': ruta_info['color'],
                    'destino': sub[0]['destino'] or p[secuencia[-1]]['nombre'],
                    'paradas': [f'{carpeta}:{s}' for s in secuencia],
                    'trazado': f'{carpeta}:{shape[0][0]}' if shape else None,
                    'viajes': [{'id': v['trip_id'], 'llegadas': v['llegadas'], 'salidas': v['salidas'],
                                'sube': v['sube'] if not all(v['sube']) else None,
                                'baja': v['baja'] if not all(v['baja']) else None} for v in sub]})
        operadores[carpeta] = servicio
        usados = {p['trazado'].split(':', 1)[1] for p in patrones if p['operador'] == carpeta and p.get('trazado')}
        trazados.update({f'{carpeta}:{k}': v for k, v in gtfs.leer_trazados(ruta, usados).items()})
    sanear_trazados(trazados, patrones, paradas)
    for p in paradas.values():
        p['modos'] = sorted(p['modos'])
    transbordos = calcular_transbordos(paradas)
    red = {'version': VERSION, 'fecha': dia.isoformat(), 'zona': list(zona), 'operadores': operadores,
           'servicio_estimado': estimados,
           'parametros': {'radio_m': RADIO_M, 'rodeo': RODEO, 'velocidad_pie_ms': VELOCIDAD_PIE,
                          'margen_transbordo_s': MARGEN_TRANSBORDO_S},
           'paradas': paradas, 'patrones': patrones, 'transbordos': transbordos, 'trazados': trazados,
           # Fuera de ``paradas`` a propósito: sin viajes hoy, no son nodos del planificador ni lugares del buscador
           'paradas_sin_servicio': sin_servicio, 'lineas_parada': lineas_parada}
    return paradas_mod.anotar(red)


FERROCARRIL = {'tren', 'metro'}                   # sus trazados no dan la vuelta (``saneado``, #240)


def sanear_trazados(trazados, patrones, paradas):
    """Quita de cada trazado los desvíos que acaban en un salto atrás (``saneado``), protegiendo las estaciones de
    todos los patrones que lo usan. Si todos esos patrones son de tren o metro, también los vértices donde el trazado
    da la vuelta."""
    estaciones, modos = defaultdict(dict), defaultdict(set)
    for pat in patrones:
        if pat.get('trazado') in trazados:
            estaciones[pat['trazado']].update((s, (paradas[s]['lat'], paradas[s]['lon'])) for s in pat['paradas'])
            modos[pat['trazado']].add(pat.get('modo'))
    for clave, puntos in trazados.items():
        trazados[clave] = saneado.sanear(puntos, list(estaciones[clave].values()),
                                         ferrocarril=bool(modos[clave]) and modos[clave] <= FERROCARRIL)


def sin_adelantamientos(viajes):
    """Reparte los viajes en grupos donde ninguno adelanta a otro (requisito de RAPTOR)."""
    viajes = sorted(viajes, key=lambda v: (v['salidas'][0], v['llegadas'][-1]))
    grupos = []
    for v in viajes:
        for g in grupos:
            ultimo = g[-1]
            if all(a >= b for a, b in zip(v['llegadas'], ultimo['llegadas'])) and \
               all(a >= b for a, b in zip(v['salidas'], ultimo['salidas'])):
                g.append(v)
                break
        else:
            grupos.append([v])
    return grupos


def calcular_transbordos(paradas):
    """{parada: [[otra, segundos, metros]]} entre paradas a menos de RADIO_M (rejilla para no comparar todas)."""
    celda = 0.006                                                   # ~500–650 m
    rejilla = defaultdict(list)
    for pid, p in paradas.items():
        rejilla[(int(p['lat'] / celda), int(p['lon'] / celda))].append(pid)
    salida = defaultdict(list)
    for (ci, cj), ids in rejilla.items():
        vecinos = [q for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in rejilla.get((ci + di, cj + dj), ())]
        for a in ids:
            pa = paradas[a]
            for b in vecinos:
                if a == b:
                    continue
                pb = paradas[b]
                d = distancia_m(pa['lat'], pa['lon'], pb['lat'], pb['lon'])
                if d <= RADIO_M:
                    salida[a].append([b, tiempo_a_pie(d), round(d)])
    for lista in salida.values():
        lista.sort(key=lambda x: x[1])
    return dict(salida)


# ------------------------------------------------------------------------------------------ guardar y cargar
def guardar(red, ruta):
    """Escritura atómica con temporal único: dos escritores a la vez dejan un fichero válido (gana el último)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=ruta.name + '.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as crudo, gzip.GzipFile(fileobj=crudo, mode='wb') as gz, \
                io.TextIOWrapper(gz, encoding='utf-8') as f:
            json.dump(red, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, ruta)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def cargar(ruta):
    with gzip.open(ruta, 'rt', encoding='utf-8') as f:
        return json.load(f)


_CABECERA_VERSION = re.compile(rb'^\{"version":(\d+)[,}]')


def version_guardada(ruta):
    """Versión de la red guardada en ``ruta`` sin cargarla: ``construir`` pone ``version`` como primera clave y
    ``guardar`` la escribe sin espacios, así que basta descomprimir el principio del fichero (coste fijo, sin
    ficheros aparte que puedan desincronizarse si se revierte a otra versión del código). Si no está al principio
    (redes escritas a mano o antiguas) se lee entera. Sin clave ``version``: 1. None si no se puede leer (roto)."""
    try:
        with gzip.open(ruta, 'rb') as f:
            m = _CABECERA_VERSION.match(f.read(64))
        if m:
            return int(m.group(1))
        with gzip.open(ruta, 'rt', encoding='utf-8') as f:
            red = json.load(f)
        return red.get('version', 1) if isinstance(red, dict) else None
    except Exception:   # noqa: BLE001 - gzip, deflate o JSON roto: lo decide quien la carga (cuarentena)
        return None


# ------------------------------------------------------------------------------------------ validación
def componentes(red):
    """Tamaños de los grupos de paradas conectadas (en bus/tren o andando), de mayor a menor."""
    padre = {p: p for p in red['paradas']}

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    def unir(a, b):
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            padre[ra] = rb
    for pat in red['patrones']:
        for a, b in zip(pat['paradas'], pat['paradas'][1:]):
            unir(a, b)
    for a, lista in red['transbordos'].items():
        for b, _s, _m in lista:
            unir(a, b)
    tamanos = defaultdict(int)
    for p in red['paradas']:
        tamanos[raiz(p)] += 1
    return sorted(tamanos.values(), reverse=True)


def hora(s):
    """08:05; las horas de la noche anterior se marcan («23:45 (víspera)») y las de después de medianoche,
    al estilo GTFS («24:30»)."""
    s = int(s)
    if s < 0:
        return hora(s + 86400) + ' (víspera)'
    return f'{s // 3600:02d}:{s % 3600 // 60:02d}'


def salidas_desde(red, texto, desde_s, maximo=8, modos=None):
    """Próximas salidas desde las paradas cuyo nombre contiene ``texto`` (para comprobar horarios a mano)."""
    ids = {pid for pid, p in red['paradas'].items() if texto.lower() in p['nombre'].lower()}
    res = []
    for pat in red['patrones']:
        if modos and pat['modo'] not in modos:
            continue
        for i, pid in enumerate(pat['paradas'][:-1]):
            if pid in ids:
                for v in pat['viajes']:
                    if v['salidas'][i] >= desde_s and (not v['sube'] or v['sube'][i]):
                        res.append((v['salidas'][i], pat['operador'], pat['linea'], pat['destino'],
                                    red['paradas'][pid]['nombre']))
    return sorted(res)[:maximo]


def informe(red):
    l = [f"# Red multimodal del {red['fecha']}", '']
    por_op = defaultdict(lambda: {'paradas': 0, 'patrones': 0, 'viajes': 0, 'eventos': 0, 'lineas': set(),
                                  'primera': None, 'ultima': None, 'modos': set()})
    for p in red['paradas'].values():
        por_op[p['operador']]['paradas'] += 1
    for pat in red['patrones']:
        o = por_op[pat['operador']]
        o['patrones'] += 1
        o['lineas'].add(pat['linea'])
        o['modos'].add(pat['modo'])
        for v in pat['viajes']:
            o['viajes'] += 1
            o['eventos'] += len(v['salidas'])
            o['primera'] = min(o['primera'] if o['primera'] is not None else 10 ** 9, v['salidas'][0])
            o['ultima'] = max(o['ultima'] if o['ultima'] is not None else -10 ** 9, v['llegadas'][-1])
    l += ['| Operador | Modo | Líneas | Paradas | Patrones | Viajes | Paradas de viajes | Primer / último |',
          '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for op, o in sorted(por_op.items(), key=lambda x: -x[1]['viajes']):
        l.append(f"| {op} | {', '.join(sorted(o['modos']))} | {len(o['lineas'])} | {o['paradas']} | {o['patrones']} | "
                 f"{o['viajes']} | {o['eventos']} | {hora(o['primera'])}–{hora(o['ultima'])} |")
    tot_t = sum(len(x) for x in red['transbordos'].values())
    entre = sum(1 for a, lista in red['transbordos'].items() for b, _s, _m in lista
                if red['paradas'][a]['operador'] != red['paradas'][b]['operador'])
    comp = componentes(red)
    n = len(red['paradas'])
    l += ['', f"- **{n} paradas**, {len(red['patrones'])} patrones, "
              f"{sum(len(p['viajes']) for p in red['patrones'])} viajes.",
          f"- **Transbordos a pie** (≤ {RADIO_M} m): {tot_t} conexiones, {entre} entre operadores distintos.",
          f"- **Conectividad**: el {100 * comp[0] / n:.1f} % de las paradas forma una única red conectada; "
          f"{len(comp) - 1} grupos aislados ({sum(comp[1:])} paradas).", '']
    # Nudos intermodales: estaciones de tren con paradas de bus a pie
    l += ['## Nudos tren ↔ bus (≤ 400 m)', '', '| Estación | Operador | Paradas de bus cerca | Operadores de bus |',
          '| --- | --- | --- | --- |']
    vistas = set()
    for pid, p in sorted(red['paradas'].items(), key=lambda x: x[1]['nombre']):
        if not (set(p['modos']) & {'tren', 'metro'}) or (p['nombre'], p['operador']) in vistas:
            continue
        vistas.add((p['nombre'], p['operador']))
        cerca = [b for b, _s, _m in red['transbordos'].get(pid, []) if 'bus' in red['paradas'][b]['modos']]
        ops = sorted({red['paradas'][b]['operador'] for b in cerca})
        l.append(f"| {p['nombre']} | {p['operador']} | {len(cerca)} | {', '.join(ops) or '—'} |")
    l += ['', '## Comprobación a mano: próximas salidas desde las 08:00', '']
    for texto, modos in (('San Sebasti', {'tren'}), ('Amara', {'tren', 'metro'}), ('Boulevard', {'bus'})):
        l.append(f'**{texto}**')
        for s, op, linea, destino, parada in salidas_desde(red, texto, 8 * 3600, 6, modos):
            l.append(f'- {hora(s)} · {op} · {linea} → {destino} ({parada})')
        l.append('')
    return '\n'.join(l)
