"""Paradas de todos los operadores para el mapa y lo que falta para cada línea en una parada.

Trabaja sobre la red multimodal del día (``red_multimodal``): sin horas previstas da el horario; con la red que
devuelve ``Servicio.con_previsiones`` (tiempo real aplicado) da la hora prevista y marca de dónde sale.
No conoce a ningún operador en concreto: los agrupa por el nombre de su carpeta para darles un estilo en el mapa.
"""

from __future__ import annotations

from collections import defaultdict

from .pasos import estado as estado_paso

VENTANA_S = 2 * 3600          # salidas de las próximas dos horas
POR_LINEA = 2                 # próximas salidas por línea y destino
MAXIMO_LINEAS = 12


def grupo(operador):
    """Familia de estilo en el mapa: dbus, euskotren, renfe, lurraldebus o urbano (el resto de autobuses)."""
    if operador == 'dbus':
        return 'dbus'
    if operador == 'euskotren':
        return 'euskotren'
    if operador.startswith('renfe'):
        return 'renfe'
    if operador.startswith('lurraldebus'):
        return 'lurraldebus'
    return 'urbano'


def con_madrugada(red, manana, ahora_s, horizonte_s=VENTANA_S):
    """``red`` con los viajes de ``manana`` que salen de madrugada, para cuando la ventana cruza la medianoche.

    Los búhos de Dbus del viernes noche son del servicio del sábado (00:05): la red de hoy no los tiene. Sus horas se
    desplazan +86400 s para seguir en el mismo eje que ``ahora_s``. Se omiten los ``@ayer`` de la red de mañana (son
    los nocturnos de hoy, que ya están en ``red``). Sin red de mañana o sin cruce, devuelve ``red`` tal cual."""
    if not manana or ahora_s + horizonte_s <= 86400:
        return red
    limite = ahora_s + horizonte_s - 86400
    paradas = dict(red['paradas'])
    patrones = list(red['patrones'])
    for pat in manana['patrones']:
        viajes = []
        for v in pat['viajes']:
            if str(v.get('id', '')).endswith('@ayer') or not v['salidas'] or v['salidas'][0] > limite:
                continue
            nuevo = dict(v, id=f"{v.get('id')}@manana", llegadas=[x + 86400 for x in v['llegadas']],
                         salidas=[x + 86400 for x in v['salidas']])
            if v.get('salidas_prog'):
                nuevo['salidas_prog'] = [x + 86400 for x in v['salidas_prog']]
            viajes.append(nuevo)
        if viajes:
            for pid in pat['paradas']:
                if pid in manana['paradas']:
                    paradas.setdefault(pid, manana['paradas'][pid])
            patrones.append(dict(pat, id=f"{pat.get('id')}@manana", viajes=viajes))
    return dict(red, paradas=paradas, patrones=patrones)


def parada(red, pid):
    """La parada ``pid`` de ``red``, también si hoy no tiene ningún viaje (``paradas_sin_servicio``, #520); o None."""
    return red['paradas'].get(pid) or (red.get('paradas_sin_servicio') or {}).get(pid)


def lineas_parada(red, pid, orden=None):
    """[{operador_id, grupo, linea}] de todas las líneas que pasan por ``pid`` según el GTFS vigente, circulen o no
    hoy (#520), en el orden de ``orden`` (por defecto, alfabético). La parada es de un solo operador: el de su
    carpeta."""
    p = parada(red, pid)
    if p is None:
        return []
    nombres = (red.get('lineas_parada') or {}).get(pid, ())
    return [{'operador_id': p['operador'], 'grupo': grupo(p['operador']), 'linea': n}
            for n in sorted(nombres, key=orden)]


def lista(red):
    """[[id, nombre, municipio, lat, lon, grupo, tipo]] compacto para dibujar todas las paradas (tipo: tren o bus),
    también las que hoy no tienen ningún viaje (#520): siguen en el mapa con su ficha y sus avisos."""
    salida = []
    for pid, p in (*red['paradas'].items(), *(red.get('paradas_sin_servicio') or {}).items()):
        tipo = 'tren' if set(p.get('modos') or ()) & {'tren', 'metro', 'funicular'} else 'bus'
        salida.append([pid, p['nombre'], p.get('municipio'), round(p['lat'], 6), round(p['lon'], 6),
                       grupo(p['operador']), tipo])
    return salida


def indice(red):
    """{parada: [(índice del patrón, posición)]} de las paradas donde se puede subir (no la última)."""
    idx = defaultdict(list)
    for k, pat in enumerate(red['patrones']):
        for pos, pid in enumerate(pat['paradas'][:-1]):
            idx[pid].append((k, pos))
    return idx


def salidas(red, pid, ahora_s, idx=None, ventana_s=VENTANA_S, por_linea=POR_LINEA, maximo=MAXIMO_LINEAS):
    """Próximas salidas por línea y destino desde ``pid``, la más cercana primero.

    ``ahora_s``: segundos desde la medianoche del día de servicio de ``red``. Cada línea lleva sus próximas salidas
    (hora prevista si hay tiempo real, ``tiempo_real`` con el origen del dato, y la programada).
    """
    idx = indice(red) if idx is None else idx
    grupos = defaultdict(list)
    for k, pos in idx.get(pid, ()):
        pat = red['patrones'][k]
        for v in pat['viajes']:
            t = v['salidas'][pos]
            e = estado_paso(v, pos, t, ahora_s)          # «Pasando» hasta que un GPS lo confirme (pasos.py)
            if not e or t > ahora_s + ventana_s:
                continue
            if v.get('sube') and not v['sube'][pos]:
                continue
            prog = (v.get('salidas_prog') or v['salidas'])[pos]
            grupos[(pat['operador'], pat['linea'], pat['destino'])].append(
                {'salida_s': t, 'programada_s': prog, 'tiempo_real': v.get('tiempo_real'), 'color': pat.get('color'),
                 'modo': pat.get('modo'), 'pasando': e == 'pasando', 'viaje': v['id'],
                 'dato_ts': v.get('dato_ts') if v.get('tiempo_real') else None})
    res = []
    for (operador, linea, destino), lista_ in grupos.items():
        lista_.sort(key=lambda x: x['salida_s'])
        res.append({'operador': operador, 'grupo': grupo(operador), 'linea': linea, 'destino': destino,
                    'color': lista_[0]['color'], 'modo': lista_[0]['modo'], 'pasos': lista_[:por_linea]})
    res.sort(key=lambda g: g['pasos'][0]['salida_s'])
    return res[:maximo]
