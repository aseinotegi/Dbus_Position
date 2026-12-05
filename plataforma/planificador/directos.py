"""«¿De dónde a dónde?»: próximos viajes **directos** entre dos estaciones de un operador (sin transbordos).

Pensado para Euskotren, Renfe y Lurraldebus, donde la gente no piensa en líneas sino en «de Intxaurrondo a
Bentaberri»: el nombre de la línea (E1 «Matiko-Bilbao») no dice que sirve para ese trayecto. Las estaciones se
identifican por **nombre** (Euskotren publica un andén por sentido con ids distintos). Con la red de
``Servicio.con_previsiones`` las horas son las previstas donde hay tiempo real.
"""

from __future__ import annotations

import unicodedata

from .lineas import hhmm
from .paradas_mapa import grupo

MAX_VIAJES = 6
YA_SALIDO_S = 60            # un tren que salió hace menos de un minuto aún se muestra («ahora»)


def normalizar(nombre):
    """Sin mayúsculas, tildes ni espacios sobrantes: «Intxaurrondo» = «INTXAURRONDO» = « intxaurrondo »."""
    t = unicodedata.normalize('NFD', (nombre or '').strip().lower())
    return ' '.join(''.join(c for c in t if unicodedata.category(c) != 'Mn').split())


def estaciones(red, grupo_pedido):
    """[{nombre, lat, lon}] de las estaciones (por nombre) con servicio del grupo, por orden alfabético."""
    vistas = {}
    for pat in red['patrones']:
        if grupo(pat['operador']) != grupo_pedido or not pat['viajes']:
            continue
        for pid in pat['paradas']:
            q = red['paradas'][pid]
            e = vistas.setdefault(normalizar(q['nombre']), {'nombre': q['nombre'].strip(), 'lats': [], 'lons': [], 'ids': set()})
            if pid not in e['ids']:
                e['ids'].add(pid)
                e['lats'].append(q['lat'])
                e['lons'].append(q['lon'])
    salida = [{'nombre': e['nombre'], 'lat': round(sum(e['lats']) / len(e['lats']), 6),
               'lon': round(sum(e['lons']) / len(e['lons']), 6)} for e in vistas.values()]
    return sorted(salida, key=lambda e: normalizar(e['nombre']))


def directos(red, grupo_pedido, desde, hasta, ahora_s, n=MAX_VIAJES):
    """Próximos viajes que pasan por ``desde`` y después por ``hasta`` (en ese orden), el que antes sale primero."""
    a, b = normalizar(desde), normalizar(hasta)
    if not a or not b or a == b:
        return []
    viajes = []
    for pat in red['patrones']:
        if grupo(pat['operador']) != grupo_pedido:
            continue
        nombres = [normalizar(red['paradas'][p]['nombre']) for p in pat['paradas']]
        i = next((k for k, x in enumerate(nombres) if x == a), None)
        j = next((k for k, x in enumerate(nombres) if x == b and i is not None and k > i), None)
        if i is None or j is None:
            continue
        for v in pat['viajes']:
            if (v.get('sube') and not v['sube'][i]) or (v.get('baja') and not v['baja'][j]):
                continue
            sale, llega = v['salidas'][i], v['llegadas'][j]
            if sale < ahora_s - YA_SALIDO_S:
                continue
            viajes.append({'operador': pat['operador'], 'linea': pat['linea'], 'destino': pat['destino'],
                           'color': pat.get('color'), 'modo': pat.get('modo'), 'viaje': v['id'],
                           'sale': hhmm(sale), 'llega': hhmm(llega), 'minutos': max(0, round((sale - ahora_s) / 60)),
                           'duracion_min': max(1, round((llega - sale) / 60)), 'paradas': j - i,
                           'tiempo_real': bool(v.get('tiempo_real')), '_t': sale})
    viajes.sort(key=lambda x: (x['_t'], x['duracion_min']))
    unicos, vistos = [], set()
    for x in viajes:                        # el mismo tren no se repite (variantes con la misma hora)
        clave = (x['linea'], x['sale'], x['llega'])
        if clave not in vistos:
            vistos.add(clave)
            unicos.append({k: val for k, val in x.items() if k != '_t'})
    return unicos[:n]
