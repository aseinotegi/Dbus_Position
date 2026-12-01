"""Lector genérico de GTFS-Realtime (cualquier operador): posiciones, actualizaciones de viaje y alertas.

Sin dependencias: usa el decodificador protobuf mínimo de ``moveuskadi``. Un campo ausente vale ``None``.
Referencia: https://gtfs.org/documentation/realtime/reference/
"""

from __future__ import annotations

from .moveuskadi import (ESTADO_PARADA_GTFS, OCUPACION_GTFS, _epoch, _float, _msg, _sint64, _str, _v,
                         protobuf)

CAUSAS = {1: 'UNKNOWN_CAUSE', 2: 'OTHER_CAUSE', 3: 'TECHNICAL_PROBLEM', 4: 'STRIKE', 5: 'DEMONSTRATION',
          6: 'ACCIDENT', 7: 'HOLIDAY', 8: 'WEATHER', 9: 'MAINTENANCE', 10: 'CONSTRUCTION',
          11: 'POLICE_ACTIVITY', 12: 'MEDICAL_EMERGENCY'}
EFECTOS = {1: 'NO_SERVICE', 2: 'REDUCED_SERVICE', 3: 'SIGNIFICANT_DELAYS', 4: 'DETOUR', 5: 'ADDITIONAL_SERVICE',
           6: 'MODIFIED_SERVICE', 7: 'OTHER_EFFECT', 8: 'UNKNOWN_EFFECT', 9: 'STOP_MOVED', 10: 'NO_EFFECT',
           11: 'ACCESSIBILITY_ISSUE'}
IDIOMAS_PREFERIDOS = ('es', 'es-ES', 'spa', 'eu', '')


def leer_feed(body):
    """(cabecera, [entidades decodificadas])."""
    feed = protobuf(body)
    cab = _msg(feed, 1)
    if not _str(cab, 1):
        raise ValueError('Falta la cabecera o la versión GTFS-RT')
    if _v(cab, 2, 0) != 0:
        raise ValueError('Solo se admite GTFS-RT FULL_DATASET; DIFFERENTIAL requiere reconciliación')
    cabecera = {'version': _str(cab, 1), 'incremental': _v(cab, 2, 0) == 1, 'hora': _epoch(_v(cab, 3))}
    return cabecera, [protobuf(e) for e in feed.get(2, [])]


def _texto(campos, numero):
    """TranslatedString → (texto preferido, {idioma: texto})."""
    raw = _v(campos, numero)
    if raw is None:
        return None, {}
    textos = {}
    for tr in protobuf(raw).get(1, []):
        t = protobuf(tr)
        textos[_str(t, 2) or ''] = _str(t, 1)
    for idioma in IDIOMAS_PREFERIDOS:
        if textos.get(idioma):
            return textos[idioma], textos
    return (next(iter(textos.values())) if textos else None), textos


def _viaje(t):
    return {'viaje_id': _str(t, 1), 'ruta': _str(t, 5), 'sentido': _v(t, 6),
            'inicio': ' '.join(x for x in (_str(t, 3), _str(t, 2)) if x) or None, 'relacion_viaje': _v(t, 4)}


def posiciones(entidades):
    for e in entidades:
        if 4 not in e:
            continue
        v = _msg(e, 4)
        p = _msg(v, 2)
        d = _msg(v, 8)
        estado = _v(v, 4)
        ocup = _v(v, 9)
        fila = _viaje(_msg(v, 1))
        fila.update(entidad=_str(e, 1), vehiculo_id=_str(d, 1) or _str(d, 2) or _str(e, 1), etiqueta=_str(d, 2),
                    matricula=_str(d, 3), lat=_float(p, 1), lon=_float(p, 2), rumbo=_float(p, 3),
                    velocidad=_float(p, 5), parada=_str(v, 7), secuencia=_v(v, 3),
                    estado_parada=ESTADO_PARADA_GTFS.get(estado, estado) if estado is not None else None,
                    gps=_epoch(_v(v, 5)), ocupacion=OCUPACION_GTFS.get(ocup, ocup) if ocup is not None else None,
                    ocupacion_pct=_v(v, 10), congestion=_v(v, 6))
        yield fila


def actualizaciones(entidades):
    """Una fila por (viaje, parada) de cada TripUpdate. Si el viaje no trae paradas, una fila con parada None."""
    for e in entidades:
        if 3 not in e:
            continue
        tu = _msg(e, 3)
        base = _viaje(_msg(tu, 1))
        base.update(entidad=_str(e, 1), vehiculo_id=_str(_msg(tu, 3), 1) if 3 in tu else None,
                    hora=_epoch(_v(tu, 4)), retraso_viaje=_sint64(_v(tu, 5)))
        paradas = tu.get(2, [])
        if not paradas:
            yield dict(base, parada=None, secuencia=None, llegada_retraso=None, llegada=None,
                       salida_retraso=None, salida=None, relacion_parada=None)
            continue
        for raw in paradas:
            s = protobuf(raw)
            lleg = _msg(s, 2) if 2 in s else {}
            sal = _msg(s, 3) if 3 in s else {}
            yield dict(base, parada=_str(s, 4), secuencia=_v(s, 1),
                       llegada_retraso=_sint64(_v(lleg, 1)), llegada=_epoch(_v(lleg, 2)),
                       salida_retraso=_sint64(_v(sal, 1)), salida=_epoch(_v(sal, 2)), relacion_parada=_v(s, 5))


def alertas(entidades):
    for e in entidades:
        if 5 not in e:
            continue
        a = _msg(e, 5)
        periodos = []
        for raw in a.get(1, []):
            p = protobuf(raw)
            periodos.append([_epoch(_v(p, 1)), _epoch(_v(p, 2))])
        afectados = []
        for raw in a.get(5, []):
            s = protobuf(raw)
            afectados.append({k: v for k, v in {
                'agencia': _str(s, 1), 'ruta': _str(s, 2), 'tipo_ruta': _v(s, 3),
                'viaje': _str(_msg(s, 4), 1) if 4 in s else None, 'parada': _str(s, 5)}.items() if v is not None})
        cabecera, cabeceras = _texto(a, 10)
        descripcion, descripciones = _texto(a, 11)
        url, _ = _texto(a, 8)
        causa, efecto = _v(a, 6), _v(a, 7)
        yield {'alerta_id': _str(e, 1), 'borrada': bool(_v(e, 2, 0)), 'periodos': periodos, 'afectados': afectados,
               'causa': CAUSAS.get(causa, causa), 'efecto': EFECTOS.get(efecto, efecto), 'url': url,
               'cabecera': cabecera, 'descripcion': descripcion,
               'textos': {'cabecera': cabeceras, 'descripcion': descripciones}}
