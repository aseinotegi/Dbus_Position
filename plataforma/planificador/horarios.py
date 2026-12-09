"""Horarios de otro día (oportunidad C5): por línea, sentido y parada, de hoy a ``DIAS`` días vista.

La red completa de un día ocupa decenas de MB en memoria y tarda ~20 s en construirse en la Raspberry, así que no se
cargan redes de otros días para responder. Un hilo del servicio prepara, día a día, un **horario compacto** (solo las
horas programadas de cada parada, en minutos desde la medianoche del día de servicio) y un **resumen** con las salidas
de cada línea, que sirve para avisar de servicio reducido. Ambos se rehacen si llega un GTFS más nuevo.
"""

from __future__ import annotations

import gzip
import json
import os
from collections import defaultdict
from pathlib import Path

VERSION = 1
DIAS = 7                     # hoy y los seis siguientes
REDUCIDO = 0.75              # menos de este porcentaje de las salidas de su día más completo: «servicio reducido»


def extraer(red):
    """Horario compacto de una red: {'version', 'fecha', 'lineas': {'operador:linea': {'nombre', 'sentidos'}}}.

    Cada sentido (por destino, como la ficha de la línea) trae las paradas de su recorrido principal con las horas de
    salida de todos sus viajes, en minutos; la última parada no lleva horas (allí no se sale).

    Solo cuentan los viajes de ese día de servicio, como en los horarios de los operadores: los nocturnos de la víspera
    que la red incluye (``@ayer``, horas negativas) pertenecen al horario del día anterior, donde salen al final."""
    por_linea = defaultdict(list)
    for p in red['patrones']:
        viajes = [v for v in p['viajes'] if not str(v.get('id', '')).endswith('@ayer')]
        if viajes:
            por_linea[(p['operador'], p['linea'])].append(dict(p, viajes=viajes))
    lineas = {}
    for (operador, linea), patrones in por_linea.items():
        por_destino = defaultdict(list)
        for p in patrones:
            por_destino[p['destino']].append(p)
        sentidos = []
        for destino, grupo in por_destino.items():
            principal = max(grupo, key=lambda p: (len(p['viajes']), len(p['paradas'])))
            final = principal['paradas'][-1]
            horas = defaultdict(set)
            for p in grupo:
                for v in p['viajes']:
                    for pos, pid in enumerate(p['paradas'][:-1]):
                        if v.get('sube') and not v['sube'][pos]:
                            continue                                  # solo para bajar
                        horas[pid].add(int(v['salidas'][pos]) // 60)
            sentidos.append({
                'destino': destino, 'viajes': sum(len(p['viajes']) for p in grupo),
                'paradas': [[pid, red['paradas'][pid]['nombre'], [] if pid == final else sorted(horas.get(pid, ()))]
                            for pid in principal['paradas']]})
        sentidos.sort(key=lambda s: -s['viajes'])
        lineas[f'{operador}:{linea}'] = {'nombre': patrones[0].get('nombre') or '', 'sentidos': sentidos}
    return {'version': VERSION, 'fecha': red['fecha'], 'lineas': lineas}


def resumen(horario):
    """Salidas de cada línea ese día: {'operador:linea': viajes}."""
    return {k: sum(s['viajes'] for s in l['sentidos']) for k, l in horario['lineas'].items()}


def guardar(datos, ruta):
    """Escritura atómica (gzip si la ruta acaba en .gz): un lector nunca ve un archivo a medias."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + '.tmp')
    cuerpo = json.dumps(datos, ensure_ascii=False, separators=(',', ':')).encode()
    tmp.write_bytes(gzip.compress(cuerpo) if ruta.suffix == '.gz' else cuerpo)
    os.replace(tmp, ruta)


def cargar(ruta):
    ruta = Path(ruta)
    cuerpo = ruta.read_bytes()
    return json.loads(gzip.decompress(cuerpo) if ruta.suffix == '.gz' else cuerpo)


def hhmm(minutos):
    return f'{minutos // 60 % 24:02d}:{minutos % 60:02d}'


def estado_dias(salidas_por_dia, clave):
    """[{fecha, salidas, estado}] de una línea: 'normal', 'reducido' (menos del ``REDUCIDO`` de su mejor día) o
    'sin_servicio'. ``salidas_por_dia``: [(fecha ISO, {clave: salidas})] de los días preparados."""
    cuentas = [(fecha, r.get(clave, 0)) for fecha, r in salidas_por_dia]
    mejor = max((n for _f, n in cuentas), default=0)
    return [{'fecha': f, 'salidas': n,
             'estado': 'sin_servicio' if n == 0 else 'reducido' if n < REDUCIDO * mejor else 'normal'}
            for f, n in cuentas]


def respuesta(horario_dia, salidas_por_dia, operador, linea):
    """Horario de una línea un día, listo para la API; None si la línea no circula ningún día preparado."""
    clave = f'{operador}:{linea}'
    dias = estado_dias(salidas_por_dia, clave)
    if not any(d['salidas'] for d in dias):
        return None
    l = horario_dia['lineas'].get(clave)
    sentidos = [] if l is None else [
        {'destino': s['destino'], 'salidas': s['viajes'],
         'paradas': [{'id': pid, 'nombre': nombre, 'horas': [hhmm(m) for m in horas]} for pid, nombre, horas in s['paradas']]}
        for s in l['sentidos']]
    return {'operador': operador, 'linea': linea, 'fecha': horario_dia['fecha'],
            'nombre': (l or {}).get('nombre') or '', 'sentidos': sentidos,
            'estado': next(d['estado'] for d in dias if d['fecha'] == horario_dia['fecha']), 'dias': dias}
