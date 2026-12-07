"""«¿De dónde a dónde?»: próximos viajes **directos** entre dos estaciones de un operador (sin transbordos).

Pensado para Euskotren, Renfe y Lurraldebus, donde la gente no piensa en líneas sino en «de Intxaurrondo a
Bentaberri»: el nombre de la línea (E1 «Matiko-Bilbao») no dice que sirve para ese trayecto. Las estaciones se
identifican por **nombre** (Euskotren publica un andén por sentido con ids distintos). Con la red de
``Servicio.con_previsiones`` las horas son las previstas donde hay tiempo real.
"""

from __future__ import annotations

import unicodedata

from ..comun.geo import haversine_m
from .lineas import hhmm
from .paradas_mapa import grupo

MAX_VIAJES = 6
A_PIE_M_MIN = 80           # paso tranquilo: 80 m por minuto
MAX_A_PIE_M = 5000         # más lejos no se descuenta el paseo (quien consulta está planeando, no yendo ya)
POR_PUEBLO = {'lurraldebus'}       # se puede buscar por pueblo (sus paradas tienen nombre de calle)
YA_SALIDO_S = 60            # un tren que salió hace menos de un minuto aún se muestra («ahora»)


def normalizar(nombre):
    """Sin mayúsculas, tildes ni espacios sobrantes: «Intxaurrondo» = «INTXAURRONDO» = « intxaurrondo »."""
    t = unicodedata.normalize('NFD', (nombre or '').strip().lower())
    return ' '.join(''.join(c for c in t if unicodedata.category(c) != 'Mn').split())


def estaciones(red, grupo_pedido):
    """[{nombre, lat, lon, municipio}] de las estaciones (por nombre) con servicio del grupo, y **los pueblos**
    ({nombre, pueblo: True}): en Lurraldebus las paradas tienen nombre de calle y la gente busca «Tolosa»."""
    vistas, pueblos = {}, {}
    for pat in red['patrones']:
        if grupo(pat['operador']) != grupo_pedido or not pat['viajes']:
            continue
        for pid in pat['paradas']:
            q = red['paradas'][pid]
            e = vistas.setdefault(normalizar(q['nombre']), {'nombre': q['nombre'].strip(), 'lats': [], 'lons': [], 'ids': set(),
                                                           'municipios': {}})
            if pid not in e['ids']:
                e['ids'].add(pid)
                e['lats'].append(q['lat'])
                e['lons'].append(q['lon'])
                m = (q.get('municipio') or '').strip()
                if m:
                    e['municipios'][m] = e['municipios'].get(m, 0) + 1
                    pueblos.setdefault(normalizar(m), m)
    salida = [{'nombre': e['nombre'], 'lat': round(sum(e['lats']) / len(e['lats']), 6),
               'lon': round(sum(e['lons']) / len(e['lons']), 6),
               'municipio': max(e['municipios'], key=e['municipios'].get) if e['municipios'] else None} for e in vistas.values()]
    nombres = {normalizar(e['nombre']) for e in salida}
    if grupo_pedido in POR_PUEBLO:              # en trenes las estaciones ya tienen nombre reconocible
        salida += [{'nombre': m, 'pueblo': True} for k, m in pueblos.items() if k not in nombres]   # un pueblo con estación
    return sorted(salida, key=lambda e: (normalizar(e['nombre']), not e.get('pueblo')))        # de su nombre ya está


def _resolver(red, grupo_pedido, texto, est):
    """{nombre, pueblo, nombres (normalizados), sugerencias}: estación exacta; si no, pueblo exacto; si no, la única
    estación que contiene el texto («Donostia» → «San Sebastián-Donostia»); si hay varias, sugerencias."""
    t = normalizar(texto)
    vacio = {'nombre': None, 'pueblo': False, 'nombres': set(), 'sugerencias': []}
    if not t:
        return vacio
    exacta = next((e for e in est if normalizar(e['nombre']) == t and not e.get('pueblo')), None)
    if exacta:
        return {'nombre': exacta['nombre'], 'pueblo': False, 'nombres': {t}, 'sugerencias': []}
    pueblo = next((e for e in est if e.get('pueblo') and normalizar(e['nombre']) == t), None)
    if pueblo:
        nombres = {normalizar(e['nombre']) for e in est if not e.get('pueblo') and normalizar(e.get('municipio') or '') == t}
        return {'nombre': pueblo['nombre'], 'pueblo': True, 'nombres': nombres, 'sugerencias': []}
    contienen = [e for e in est if not e.get('pueblo') and t in normalizar(e['nombre'])]
    if len(contienen) == 1:
        e = contienen[0]
        return {'nombre': e['nombre'], 'pueblo': False, 'nombres': {normalizar(e['nombre'])}, 'sugerencias': []}
    return dict(vacio, sugerencias=[e['nombre'] for e in contienen[:6]])


def buscar(red, grupo_pedido, desde, hasta, ahora_s, n=MAX_VIAJES, est=None, otros=None, cerca=None):
    """{desde, hasta, viajes}: resuelve los dos textos (estación, pueblo o nombre aproximado) y busca los directos.

    ``otros``: {grupo: estaciones} de los demás operadores, para decir «Amara es de Euskotren» si no está en este.
    ``cerca``: (lat, lon) de quien pregunta (ver ``directos``)."""
    est = est if est is not None else estaciones(red, grupo_pedido)
    a, b = _resolver(red, grupo_pedido, desde, est), _resolver(red, grupo_pedido, hasta, est)
    viajes = (directos(red, grupo_pedido, a['nombres'], b['nombres'], ahora_s, n, cerca=cerca)
              if a['nombres'] and b['nombres'] else [])
    def publico(r, texto):
        salida = {k: r[k] for k in ('nombre', 'pueblo', 'sugerencias')}
        salida['en_otro'] = None
        if not r['nombre'] and otros:
            t = normalizar(texto)
            salida['en_otro'] = next((g for g, lista in otros.items() if g != grupo_pedido
                                      and any(normalizar(e['nombre']) == t for e in lista)), None)
        return salida
    return {'desde': publico(a, desde), 'hasta': publico(b, hasta), 'viajes': viajes}


def directos(red, grupo_pedido, desde, hasta, ahora_s, n=MAX_VIAJES, cerca=None):
    """Próximos viajes que pasan por ``desde`` y después por ``hasta`` (en ese orden), el que antes sale primero.

    ``desde``/``hasta``: un nombre de estación o un conjunto de nombres normalizados (todas las paradas de un pueblo).
    El mismo tren no se repite: a la misma hora de salida y llegada es el mismo para quien viaja (Renfe publica algunos
    trenes como C1 y como Regional a la vez).

    ``cerca`` = (lat, lon) de quien pregunta: desde un pueblo, cada viaje sale de **su parada más cercana a ti** (no de
    la primera del autobús), se dice a cuánto está (``a_pie_m``) y no se proponen los que salen antes de que llegues
    andando (a 80 m/min). Antes, en la estación de Renfe de Donostia proponía el BI02 desde Gipuzkoa Plaza con el
    mismo autobús pasando a 30 m.
    """
    a = {normalizar(desde)} if isinstance(desde, str) else set(desde)
    b = {normalizar(hasta)} if isinstance(hasta, str) else set(hasta)
    a.discard('')
    b.discard('')
    if not a or not b or a == b:
        return []
    viajes = []
    for pat in red['patrones']:
        if grupo(pat['operador']) != grupo_pedido:
            continue
        nombres = [normalizar(red['paradas'][p]['nombre']) for p in pat['paradas']]
        en_a = [k for k, x in enumerate(nombres) if x in a]
        ultima_b = max((k for k, x in enumerate(nombres) if x in b and x not in a), default=None)
        en_a = [k for k in en_a if ultima_b is not None and k < ultima_b]
        if not en_a:
            continue
        a_pie = {}
        if cerca:
            for k in en_a:
                q = red['paradas'][pat['paradas'][k]]
                a_pie[k] = haversine_m(cerca[0], cerca[1], q['lat'], q['lon'])
        # Origen: la parada más cercana a ti (si se sabe dónde estás); si no, la primera del recorrido en el origen
        i = min(en_a, key=lambda k: a_pie[k]) if a_pie else en_a[0]
        en_b = [k for k, x in enumerate(nombres) if x in b and k > i and x not in a]
        # Destino pueblo: su última parada en él (el centro o la cabecera), no la primera al entrar en el término
        j = (en_b[-1] if len(b) > 1 else en_b[0]) if en_b else None
        if j is None:
            continue
        andar_s = a_pie[i] / A_PIE_M_MIN * 60 if a_pie and a_pie[i] < MAX_A_PIE_M else 0
        for v in pat['viajes']:
            if (v.get('sube') and not v['sube'][i]) or (v.get('baja') and not v['baja'][j]):
                continue
            sale, llega = v['salidas'][i], v['llegadas'][j]
            if sale < ahora_s - YA_SALIDO_S or sale < ahora_s + andar_s - YA_SALIDO_S:
                continue                                  # ya ha salido, o sale antes de que llegues andando
            viajes.append({'operador': pat['operador'], 'grupo': grupo(pat['operador']), 'linea': pat['linea'], 'destino': pat['destino'],
                           'color': pat.get('color'), 'modo': pat.get('modo'), 'viaje': v['id'],
                           'desde_parada': red['paradas'][pat['paradas'][i]]['nombre'].strip(),
                           'hasta_parada': red['paradas'][pat['paradas'][j]]['nombre'].strip(),
                           'sale': hhmm(sale), 'llega': hhmm(llega), 'minutos': max(0, round((sale - ahora_s) / 60)),
                           'duracion_min': max(1, round((llega - sale) / 60)), 'paradas': j - i,
                           'tiempo_real': bool(v.get('tiempo_real')), '_t': sale,
                           'a_pie_m': round(a_pie[i]) if a_pie else None})
    viajes.sort(key=lambda x: (x['_t'], x['duracion_min'], not x['tiempo_real']))
    unicos, vistos = [], set()
    for x in viajes:
        clave = (x['sale'], x['llega'])
        if clave not in vistos:
            vistos.add(clave)
            unicos.append({k: val for k, val in x.items() if k != '_t'})
    return unicos[:n]
