"""Líneas de cada operador para la pestaña «Líneas»: lista, recorrido por sentido, próximas salidas y horario del día.

Trabaja sobre la red multimodal del día; con la red de ``Servicio.con_previsiones`` las próximas salidas son las
previstas (tiempo real) donde lo hay. Un **sentido** agrupa los patrones de la línea con el mismo destino; su
recorrido y sus paradas son los del patrón con más viajes.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict

from ..comun.geo import haversine_m
from .paradas_mapa import grupo
from .pasos import estado as estado_paso

PROXIMAS = 2                 # próximas salidas por parada
MAX_PUNTOS = 400             # el trazado se aligera para el móvil (la E1 de Euskotren pasaba de 180 KB)
MAX_FAVORITAS = 12          # líneas por consulta de favoritas
SENTIDOS_FAVORITA = 2       # ida y vuelta: la E1 tiene 8 destinos, pero solo dos sentidos
MISMA_ESTACION_M = 150     # andenes de una misma estación (mismo nombre) a menos de esto
CERCA_FAVORITA_M = 2000     # con ubicación, solo los sentidos que pasan a menos de esto (la E1 proponía Eibar a 42 km)
MARGEN_CABECERA_M = 150     # un destino cae si su última parada te queda a más de esto por delante de la de subida


def orden_natural(linea):
    """'2' < '10' < 'A1' < 'B2': números como números."""
    return [(0, int(t), '') if t.isdigit() else (1, 0, t.lower()) for t in re.findall(r'\d+|\D+', str(linea))]


def lista(red, grupo_pedido=None):
    """[{operador, grupo, linea, nombre, color, modo, destinos, viajes}] de las líneas con servicio hoy."""
    lineas = {}
    for pat in red['patrones']:
        g = grupo(pat['operador'])
        if grupo_pedido and g != grupo_pedido:
            continue
        clave = (pat['operador'], pat['linea'])
        l = lineas.setdefault(clave, {'operador': pat['operador'], 'grupo': g, 'linea': pat['linea'],
                                      'nombre': pat.get('nombre') or '', 'color': pat.get('color'),
                                      'modo': pat.get('modo'), 'destinos': defaultdict(int), 'viajes': 0})
        l['destinos'][pat['destino']] += len(pat['viajes'])
        l['viajes'] += len(pat['viajes'])
    salida = []
    for l in lineas.values():
        l['destinos'] = [d for d, _n in sorted(l['destinos'].items(), key=lambda x: -x[1])]
        salida.append(l)
    salida.sort(key=lambda l: (l['grupo'], orden_natural(l['linea']), l['operador']))
    return salida


def aligerar(puntos, maximo=MAX_PUNTOS):
    """Como mucho ``maximo`` puntos, conservando el primero y el último (a escala de calle no se nota)."""
    if len(puntos) <= maximo:
        return puntos
    paso = (len(puntos) - 1) / (maximo - 1)
    return [puntos[round(i * paso)] for i in range(maximo)]


def hhmm(s):
    s = int(s) % 86400
    return f'{s // 3600:02d}:{s % 3600 // 60:02d}'


def detalle(red, operador, linea, ahora_s, proximas=PROXIMAS):
    """Sentidos de la línea con recorrido, paradas (y sus próximas salidas) y horario del día; None si no existe."""
    patrones = [p for p in red['patrones'] if p['operador'] == operador and p['linea'] == linea]
    if not patrones:
        return None
    por_destino = defaultdict(list)
    for p in patrones:
        por_destino[p['destino']].append(p)
    sentidos = []
    for destino, grupo_pats in por_destino.items():
        principal = max(grupo_pats, key=lambda p: (len(p['viajes']), len(p['paradas'])))
        pasos = defaultdict(list)   # parada -> [(hora, tiempo_real, viaje, pasando, retraso)] de todos los patrones
        horario = []
        for p in grupo_pats:
            for v in p['viajes']:
                if not str(v.get('id', '')).endswith('@manana'):   # los de mañana solo cuentan en «próximas»
                    horario.append(v['salidas'][0] if not v.get('salidas_prog') else v['salidas_prog'][0])
                for pos, pid in enumerate(p['paradas'][:-1]):
                    if v.get('sube') and not v['sube'][pos]:
                        continue
                    e = estado_paso(v, pos, v['salidas'][pos], ahora_s)
                    if e:
                        retraso = (v['salidas'][pos] - v['salidas_prog'][pos]
                                   if v.get('tiempo_real') and v.get('salidas_prog') else None)
                        pasos[pid].append((v['salidas'][pos], bool(v.get('tiempo_real')), v['id'], e == 'pasando',
                                           retraso))
        paradas = []
        for pid in principal['paradas']:
            q = red['paradas'][pid]
            proximos = sorted(pasos.get(pid, ()))[:proximas]
            paradas.append({'id': pid, 'nombre': q['nombre'], 'lat': round(q['lat'], 6), 'lon': round(q['lon'], 6),
                            'proximas': [{'hora': hhmm(t), 'minutos': max(0, round((t - ahora_s) / 60)),
                                          'tiempo_real': tr, 'viaje': viaje, 'pasando': pasando,
                                          'retraso_s': retraso}
                                         for t, tr, viaje, pasando, retraso in proximos]})
        trazado = aligerar(red.get('trazados', {}).get(principal.get('trazado') or '')
                           or [[x['lat'], x['lon']] for x in paradas])
        sentidos.append({'destino': destino, 'viajes': sum(1 for p in grupo_pats for v in p['viajes']
                                       if not str(v.get('id', '')).endswith('@manana')),
                         'paradas': paradas, 'trazado': trazado, 'horario': [hhmm(t) for t in sorted(horario)]})
    sentidos.sort(key=lambda s: -s['viajes'])
    p0 = patrones[0]
    return {'operador': operador, 'grupo': grupo(operador), 'linea': linea, 'nombre': p0.get('nombre') or '',
            'color': p0.get('color'), 'modo': p0.get('modo'), 'sentidos': sentidos}


def rumbo(a, b):
    """Rumbo (grados) de la parada ``a`` a la ``b``."""
    dl = math.radians(b['lon'] - a['lon'])
    p1, p2 = math.radians(a['lat']), math.radians(b['lat'])
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.atan2(x, y)) % 360


def _nombre(p):
    return (p.get('nombre') or '').strip().lower()


def _mismo_sentido(x, y):
    """Mismo sentido físico si pasan por sus estaciones comunes en el mismo orden; sin dos comunes (ramales que no
    se tocan), por el rumbo de salida desde la parada elegida. Se compara por **nombre**: Euskotren publica cada andén
    como una parada distinta (``…_Plataforma_Q1``/``Q2``), así que por id los dos sentidos casi no comparten paradas."""
    pos_y = {}
    for i, pid in enumerate(y['orden']):
        pos_y.setdefault(pid, i)
    comunes = [pos_y[pid] for pid in dict.fromkeys(x['orden']) if pid in pos_y]
    if len(comunes) >= 2:
        return comunes[-1] > comunes[0]
    return abs((x['rumbo'] - y['rumbo'] + 180) % 360 - 180) < 90


def _tramo_de(x, y):
    """``x`` es un tramo de ``y``: sus paradas, de la de subida a la última, están todas en el recorrido de ``y`` y
    en el mismo orden (por nombre, como ``_mismo_sentido``). Es la variante corta de ese mismo sentido."""
    resto = iter(y['orden'])
    return all(nombre in resto for nombre in x['orden'][x['subida']:])


def favoritas(red, pedidas, lat, lon, ahora_s):
    """Para cada línea favorita, **sus dos sentidos**: en cada uno, la parada más cercana a (lat, lon) y las próximas
    salidas de todos sus destinos.

    La red no trae el sentido (``direction_id``): se deduce de hacia dónde sale el vehículo desde tu parada. Los
    destinos que salen hacia el mismo lado son un sentido (la E1 en Anoeta: Bilbao, Zumaia y Eibar hacia el oeste;
    Pasaia hacia el este). Nunca la última parada (ahí no se sube). Sin ubicación, la cabecera. Con ubicación, solo
    los destinos con una parada a menos de ``CERCA_FAVORITA_M`` (si ninguno, el más cercano). Las líneas sin
    servicio hoy vuelven marcadas, para que la favorita no desaparezca sin explicación.

    Regla de cabecera (#199): con ubicación, cae el destino cuya última parada está más cerca de ti que la parada
    donde subirías (``dist(final) + MARGEN_CABECERA_M < dist(subida)``): junto a la cabecera, la ida te mandaba a
    subir a la penúltima, a un kilómetro, para volver a donde estás. El margen conserva las circulares (cabecera y
    final a pocos metros). La regla se aplica al sentido entero: con el destino que cae, caen sus variantes cortas
    (las que, desde su subida, recorren un tramo del suyo). Si no, la 27 en Amerika Plaza perdía los dos largos hacia
    Antiguo y la variante de un viaje al día quedaba sola como «→ Antiguo, sin más hoy» a 1,2 km. Si con eso no
    queda ninguno, se devuelven todos, como antes.
    """
    salida = []
    for operador, linea in pedidas[:MAX_FAVORITAS]:
        d = detalle(red, operador, linea, ahora_s)
        if d is None:
            salida.append({'operador': operador, 'linea': linea, 'sin_servicio': True})
            continue
        destinos = []                       # por destino: su parada más cercana, hacia dónde sale y sus salidas
        for s in d['sentidos']:
            candidatas = s['paradas'][:-1] or s['paradas']
            if lat is None:
                i, dist = 0, None
            else:
                i = min(range(len(candidatas)),
                        key=lambda k: haversine_m(lat, lon, candidatas[k]['lat'], candidatas[k]['lon']))
                dist = round(haversine_m(lat, lon, candidatas[i]['lat'], candidatas[i]['lon']))
            final = None if lat is None else haversine_m(lat, lon, s['paradas'][-1]['lat'], s['paradas'][-1]['lon'])
            p = candidatas[i]
            siguiente = s['paradas'][i + 1] if i + 1 < len(s['paradas']) else p
            destinos.append({'destino': s['destino'], 'viajes': s['viajes'], 'parada': p, 'distancia_m': dist,
                             'distancia_final_m': final, 'rumbo': rumbo(p, siguiente), 'subida': i,
                             'orden': [q['nombre'].strip().lower() for q in s['paradas']]})
        if lat is not None:
            cerca = [x for x in destinos if x['distancia_m'] <= CERCA_FAVORITA_M]
            destinos = cerca or [min(destinos, key=lambda x: x['distancia_m'])]
            # Regla de cabecera: no te manda a subir lejos para acabar donde ya estás (si no queda ninguno, todos)
            caen = [x for x in destinos if x['distancia_final_m'] + MARGEN_CABECERA_M < x['distancia_m']]
            # (cada destino es tramo de sí mismo: cae él y caen sus variantes cortas)
            destinos = [x for x in destinos if not any(_tramo_de(x, c) for c in caen)] or destinos
        grupos = []                         # sentidos físicos, el de más viajes primero
        for x in destinos:                  # (detalle ya los da ordenados por viajes)
            g = next((g for g in grupos if _mismo_sentido(g[0], x)), None)
            (g.append(x) if g is not None else grupos.append([x]))
        sentidos = []
        for g in grupos[:SENTIDOS_FAVORITA]:
            # La misma estación puede tener un andén por destino (la T1 en Intxaurrondo: 2 viajes a Añorga en el Q1,
            # 69 a Lasarte en el Q2, a pocos metros). Manda el destino con más viajes entre las paradas de esa
            # estación, y las próximas salen de todos sus andenes; antes, el andén más cercano por metros decidía
            # y la T1 decía «→ Añorga 22:34» por la mañana
            dist = lambda x: x['distancia_m'] if x['distancia_m'] is not None else 0
            mas_cerca = min(g, key=lambda x: (dist(x), -x['viajes']))
            misma = [x for x in g if x['parada']['id'] == mas_cerca['parada']['id']
                     or (_nombre(x['parada']) == _nombre(mas_cerca['parada'])
                         and haversine_m(x['parada']['lat'], x['parada']['lon'], mas_cerca['parada']['lat'],
                                         mas_cerca['parada']['lon']) <= MISMA_ESTACION_M)]
            rep = max(misma, key=lambda x: (x['viajes'], -dist(x)))
            p = rep['parada']
            proximas = sorted((dict(px, destino=x['destino']) for x in misma
                               for px in x['parada']['proximas']), key=lambda px: px['minutos'])[:PROXIMAS]
            principal = rep['destino'] if any(px['destino'] == rep['destino'] for px in proximas) else None
            sentidos.append({'destino': principal or (proximas[0]['destino'] if proximas else rep['destino']),
                             'destinos': [x['destino'] for x in g], 'proximas': proximas,
                             'parada': {'id': p['id'], 'nombre': p['nombre'], 'lat': p['lat'], 'lon': p['lon'],
                                        'distancia_m': rep['distancia_m']}})
        salida.append({k: d[k] for k in ('operador', 'grupo', 'linea', 'nombre', 'color', 'modo')} | {'sentidos': sentidos})
    return salida
