"""Escritura de feeds GTFS-Realtime (TripUpdates) sin dependencias: protobuf codificado a mano.

Es el formato estándar que publican los operadores y que consumen Google Maps, Moveuskadi o cualquier app
(https://gtfs.org/documentation/realtime/reference/). Aquí se usa para publicar **nuestras** previsiones.

Estructura (números de campo del proto oficial ``gtfs-realtime.proto``):

    FeedMessage   header=1 entity=2
    FeedHeader    gtfs_realtime_version=1 incrementality=2 timestamp=3
    FeedEntity    id=1 trip_update=3
    TripUpdate    trip=1 stop_time_update=2 vehicle=3 timestamp=4 delay=5
    TripDescriptor trip_id=1 start_time=2 start_date=3 schedule_relationship=4 route_id=5
    VehicleDescriptor id=1 label=2
    StopTimeUpdate stop_sequence=1 arrival=2 departure=3 stop_id=4 schedule_relationship=5
    StopTimeEvent delay=1 time=2 uncertainty=3

Las previsiones se pasan como diccionarios (ver ``feed_trip_updates``); el mismo diccionario sirve para la versión
JSON del feed.
"""

from __future__ import annotations

VERSION_GTFS_RT = '2.0'
FULL_DATASET = 0
SCHEDULED = 0


def _varint(n):
    if n < 0:
        n += 1 << 64                                   # int32/int64 negativos: complemento a dos en 10 bytes
    salida = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            salida.append(b | 0x80)
        else:
            salida.append(b)
            return bytes(salida)


def _clave(campo, tipo):
    return _varint((campo << 3) | tipo)


def entero(campo, valor):
    return b'' if valor is None else _clave(campo, 0) + _varint(int(valor))


def texto(campo, valor):
    if valor is None:
        return b''
    datos = str(valor).encode('utf-8')
    return _clave(campo, 2) + _varint(len(datos)) + datos


def mensaje(campo, contenido):
    return _clave(campo, 2) + _varint(len(contenido)) + contenido


def _evento(e):
    return entero(1, e.get('delay')) + entero(2, e.get('time')) + entero(3, e.get('uncertainty'))


def _stop_time_update(u):
    cuerpo = entero(1, u.get('stop_sequence'))
    if u.get('arrival'):
        cuerpo += mensaje(2, _evento(u['arrival']))
    if u.get('departure'):
        cuerpo += mensaje(3, _evento(u['departure']))
    return cuerpo + texto(4, u.get('stop_id')) + entero(5, u.get('schedule_relationship'))


def _trip_update(tu):
    t = tu['trip']
    trip = (texto(1, t.get('trip_id')) + texto(2, t.get('start_time')) + texto(3, t.get('start_date'))
            + entero(4, t.get('schedule_relationship', SCHEDULED)) + texto(5, t.get('route_id')))
    cuerpo = mensaje(1, trip)
    for u in tu.get('stop_time_update', []):
        cuerpo += mensaje(2, _stop_time_update(u))
    if tu.get('vehicle'):
        cuerpo += mensaje(3, texto(1, tu['vehicle'].get('id')) + texto(2, tu['vehicle'].get('label')))
    return cuerpo + entero(4, tu.get('timestamp')) + entero(5, tu.get('delay'))


def feed_trip_updates(timestamp, entidades):
    """FeedMessage en bytes. ``entidades``: [{'id', 'trip_update': {'trip': {...}, 'stop_time_update': [...],
    'vehicle': {...}, 'timestamp', 'delay'}}] con los nombres de campo del estándar."""
    cabecera = texto(1, VERSION_GTFS_RT) + entero(2, FULL_DATASET) + entero(3, timestamp)
    cuerpo = mensaje(1, cabecera)
    for e in entidades:
        cuerpo += mensaje(2, texto(1, e['id']) + mensaje(3, _trip_update(e['trip_update'])))
    return cuerpo
