"""Líneas de cada operador para la pestaña «Líneas»: lista, recorrido por sentido, próximas salidas y horario del día.

Trabaja sobre la red multimodal del día; con la red de ``Servicio.con_previsiones`` las próximas salidas son las
previstas (tiempo real) donde lo hay. Un **sentido** agrupa los patrones de la línea con el mismo destino; su
recorrido y sus paradas son los del patrón con más viajes.
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..comun.geo import haversine_m
from .paradas_mapa import grupo

PROXIMAS = 2                 # próximas salidas por parada
MAX_PUNTOS = 400             # el trazado se aligera para el móvil (la E1 de Euskotren pasaba de 180 KB)
PASADAS_S = 60
MAX_FAVORITAS = 12          # líneas por consulta de favoritas
SENTIDOS_FAVORITA = 3       # los de más viajes (la E1 de Euskotren tiene 8 destinos)
CERCA_FAVORITA_M = 2000     # con ubicación, solo los sentidos que pasan a menos de esto (la E1 proponía Eibar a 42 km)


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
        pasos = defaultdict(list)           # parada -> [(hora, tiempo_real, viaje)] de todos los patrones del sentido
        horario = []
        for p in grupo_pats:
            for v in p['viajes']:
                horario.append(v['salidas'][0] if not v.get('salidas_prog') else v['salidas_prog'][0])
                for pos, pid in enumerate(p['paradas'][:-1]):
                    if v.get('sube') and not v['sube'][pos]:
                        continue
                    pasos[pid].append((v['salidas'][pos], bool(v.get('tiempo_real')), v['id']))
        paradas = []
        for pid in principal['paradas']:
            q = red['paradas'][pid]
            proximos = sorted(x for x in pasos.get(pid, ()) if x[0] >= ahora_s - PASADAS_S)[:proximas]
            paradas.append({'id': pid, 'nombre': q['nombre'], 'lat': round(q['lat'], 6), 'lon': round(q['lon'], 6),
                            'proximas': [{'hora': hhmm(t), 'minutos': max(0, round((t - ahora_s) / 60)),
                                          'tiempo_real': tr, 'viaje': viaje} for t, tr, viaje in proximos]})
        trazado = aligerar(red.get('trazados', {}).get(principal.get('trazado') or '')
                           or [[x['lat'], x['lon']] for x in paradas])
        sentidos.append({'destino': destino, 'viajes': sum(len(p['viajes']) for p in grupo_pats),
                         'paradas': paradas, 'trazado': trazado, 'horario': [hhmm(t) for t in sorted(horario)]})
    sentidos.sort(key=lambda s: -s['viajes'])
    p0 = patrones[0]
    return {'operador': operador, 'grupo': grupo(operador), 'linea': linea, 'nombre': p0.get('nombre') or '',
            'color': p0.get('color'), 'modo': p0.get('modo'), 'sentidos': sentidos}


def favoritas(red, pedidas, lat, lon, ahora_s):
    """Para cada línea favorita, en cada sentido, la parada más cercana a (lat, lon) y sus próximas salidas.

    Nunca la última parada (ahí no se sube). Sin ubicación, la cabecera. Con ubicación, solo los sentidos con una
    parada a menos de ``CERCA_FAVORITA_M`` (si ninguno, el más cercano). Las líneas sin servicio hoy vuelven
    marcadas, para que la favorita no desaparezca sin explicación.
    """
    salida = []
    for operador, linea in pedidas[:MAX_FAVORITAS]:
        d = detalle(red, operador, linea, ahora_s)
        if d is None:
            salida.append({'operador': operador, 'linea': linea, 'sin_servicio': True})
            continue
        sentidos = []
        for s in d['sentidos']:
            candidatas = s['paradas'][:-1] or s['paradas']
            if lat is None:
                p, dist = candidatas[0], None
            else:
                p = min(candidatas, key=lambda q: haversine_m(lat, lon, q['lat'], q['lon']))
                dist = round(haversine_m(lat, lon, p['lat'], p['lon']))
            sentidos.append({'destino': s['destino'], 'proximas': p['proximas'],
                             'parada': {'id': p['id'], 'nombre': p['nombre'], 'lat': p['lat'], 'lon': p['lon'],
                                        'distancia_m': dist}})
        if lat is not None:
            cerca = [s for s in sentidos if s['parada']['distancia_m'] <= CERCA_FAVORITA_M]
            sentidos = cerca or [min(sentidos, key=lambda s: s['parada']['distancia_m'])]
        sentidos = sentidos[:SENTIDOS_FAVORITA]
        salida.append({k: d[k] for k in ('operador', 'grupo', 'linea', 'nombre', 'color', 'modo')} | {'sentidos': sentidos})
    return salida
