"""Descarga y lectura de las posiciones Dbus publicadas en GTFS-RT y SIRI (Moveuskadi).

Los lectores devuelven todos los vehículos de la flota; el filtro por línea es opcional.
Cada registro es un dict con las claves de ``CAMPOS_REGISTRO``. Un campo que no vino
en la fuente vale ``None``: así se distingue «ausente» de ``0`` o ``empty``.
"""

from __future__ import annotations

import hashlib
import struct
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = ('https://s3.itbatera.euskadi.eus/'
        '02-pro-e3525cfb1b3d99109c5220a2b24bcb30-inet/transport/moveuskadi/dbus/')
FUENTES = {
    'GTFS-RT': BASE + 'gtfsrt_dbus_vehicle_positions.pb',
    'SIRI': BASE + 'siri_dbus_vehicle_monitoring.xml',
}
URL_GTFS_ESTATICO = BASE + 'gtfs_dbus.zip'
MAX_BYTES = 2_000_000
USER_AGENT = 'DBus-Piloto-Mapa/2.0 (captura local)'

CAMPOS_REGISTRO = ('linea', 'vehiculo_id', 'viaje_id', 'sentido', 'parada_ref', 'entidad_ref',
                   'gps', 'latitud', 'longitud', 'velocidad', 'ocupacion', 'ocupacion_porcentaje',
                   'rumbo', 'estado_parada', 'secuencia_parada', 'inicio_viaje', 'registro')

OCUPACION_GTFS = {0: 'EMPTY', 1: 'MANY_SEATS_AVAILABLE', 2: 'FEW_SEATS_AVAILABLE',
                  3: 'STANDING_ROOM_ONLY', 4: 'CRUSHED_STANDING_ROOM_ONLY', 5: 'FULL',
                  6: 'NOT_ACCEPTING_PASSENGERS', 7: 'NO_DATA_AVAILABLE', 8: 'NOT_BOARDABLE'}
ESTADO_PARADA_GTFS = {0: 'INCOMING_AT', 1: 'STOPPED_AT', 2: 'IN_TRANSIT_TO'}


class ErrorFuente(Exception):
    """Fallo de descarga o de formato de una fuente."""


def iso(instante):
    if instante is None:
        return ''
    return instante.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def ahora_utc():
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- protobuf mínimo

def read_varint(data, offset):
    value = 0
    for shift in range(0, 70, 7):
        if offset >= len(data):
            raise ValueError('Varint GTFS-RT incompleto')
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError('Varint GTFS-RT demasiado largo')


def protobuf(data):
    """Decodifica un mensaje protobuf en {número_campo: [valores]} sin esquema."""
    fields = {}
    offset = 0
    while offset < len(data):
        tag, offset = read_varint(data, offset)
        number, wire = tag >> 3, tag & 7
        if not number:
            raise ValueError('Campo GTFS-RT inválido')
        if wire == 0:
            value, offset = read_varint(data, offset)
        else:
            if wire == 2:
                size, offset = read_varint(data, offset)
            else:
                size = {1: 8, 5: 4}.get(wire)
                if size is None:
                    raise ValueError('Tipo de campo GTFS-RT no admitido')
            end = offset + size
            if end > len(data):
                raise ValueError('Campo GTFS-RT incompleto')
            value, offset = data[offset:end], end
        fields.setdefault(number, []).append(value)
    return fields


def _v(fields, number, default=None):
    return fields[number][0] if number in fields else default


def _msg(fields, number):
    return protobuf(_v(fields, number, b''))


def _str(fields, number):
    raw = _v(fields, number)
    return raw.decode('utf-8') if raw is not None else None


def _float(fields, number):
    raw = _v(fields, number)
    if raw is None:
        return None
    return struct.unpack('<f' if len(raw) == 4 else '<d', raw)[0]


def _epoch(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc) if seconds else None


def read_gtfs(body, lineas=None):
    """Lee un FeedMessage GTFS-RT de VehiclePosition. Devuelve (cabecera, registros)."""
    feed = protobuf(body)
    header = _msg(feed, 1)
    if not _str(header, 1):
        raise ValueError('Falta la cabecera GTFS-RT')
    if _v(header, 2, 0) != 0:
        raise ValueError('Se esperaba un fichero GTFS-RT completo (FULL_DATASET)')
    rows = []
    for raw in feed.get(2, []):
        entity = protobuf(raw)
        if 4 not in entity:
            continue
        vehicle = _msg(entity, 4)
        trip = _msg(vehicle, 1)
        line = _str(trip, 5)
        if lineas and line not in lineas:
            continue
        position = _msg(vehicle, 2)
        descriptor = _msg(vehicle, 8)
        start = ' '.join(x for x in (_str(trip, 3), _str(trip, 2)) if x) or None
        direction = _v(trip, 6)
        status = _v(vehicle, 4)
        occupancy = _v(vehicle, 9)
        speed = _float(position, 5)
        rows.append(dict(
            linea=line, vehiculo_id=_str(descriptor, 1), viaje_id=_str(trip, 1),
            sentido=str(direction) if direction is not None else None,
            parada_ref=_str(vehicle, 7), entidad_ref=_str(entity, 1),
            gps=_epoch(_v(vehicle, 5)), latitud=_float(position, 1), longitud=_float(position, 2),
            velocidad=round(speed, 3) if speed is not None else None,
            ocupacion=OCUPACION_GTFS.get(occupancy, str(occupancy)) if occupancy is not None else None,
            ocupacion_porcentaje=_v(vehicle, 10), rumbo=_float(position, 3),
            estado_parada=ESTADO_PARADA_GTFS.get(status, str(status)) if status is not None else None,
            secuencia_parada=_v(vehicle, 3), inicio_viaje=start, registro=None))
    cabecera = {'hora_feed': _epoch(_v(header, 3)), 'version': _str(header, 1)}
    return cabecera, rows


# --------------------------------------------------------------------------- SIRI

def _xml_el(element, path):
    if element is None:
        return None
    return element.find('/'.join('{*}' + name for name in path.split('/')))


def _xml_text(element, path):
    el = _xml_el(element, path)
    if el is None or el.text is None:
        return None
    text = el.text.strip()
    return text if text else None


def _xml_time(text):
    if not text:
        return None
    dt = datetime.fromisoformat(text.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Fecha SIRI sin zona horaria')
    return dt.astimezone(timezone.utc)


def _num(text):
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def read_siri(body, lineas=None):
    """Lee un XML SIRI VehicleMonitoring. Devuelve (cabecera, registros)."""
    root = ET.fromstring(body)
    delivery = root.find('.//{*}VehicleMonitoringDelivery')
    if root.tag.rsplit('}', 1)[-1] != 'Siri' or delivery is None:
        raise ValueError('Falta VehicleMonitoringDelivery en el XML SIRI')
    status = _xml_text(delivery, 'Status')
    if (status or '').lower() == 'false' or delivery.find('{*}ErrorCondition') is not None:
        raise ValueError('SIRI informó de un error de servicio')
    rows = []
    for activity in root.findall('.//{*}VehicleActivity'):
        trip = activity.find('{*}MonitoredVehicleJourney')
        line = _xml_text(trip, 'RouteRef') or _xml_text(trip, 'LineRef')
        if lineas and line not in lineas:
            continue
        pct = _num(_xml_text(trip, 'OccupancyPercentage'))
        rows.append(dict(
            linea=line, vehiculo_id=_xml_text(trip, 'VehicleRef'),
            viaje_id=(_xml_text(trip, 'FramedVehicleJourneyRef/DatedVehicleJourneyRef')
                      or _xml_text(trip, 'VehicleJourneyRef')),
            sentido=_xml_text(trip, 'DirectionRef'),
            parada_ref=_xml_text(trip, 'MonitoredCall/StopPointRef'),
            entidad_ref=_xml_text(activity, 'VehicleMonitoringRef'),
            gps=_xml_time(_xml_text(trip, 'LocationRecordedAtTime')),
            latitud=_num(_xml_text(trip, 'VehicleLocation/Latitude')),
            longitud=_num(_xml_text(trip, 'VehicleLocation/Longitude')),
            velocidad=_num(_xml_text(trip, 'Velocity')),
            ocupacion=_xml_text(trip, 'Occupancy'),
            ocupacion_porcentaje=int(pct) if pct is not None else None,
            rumbo=_num(_xml_text(trip, 'Bearing')),
            estado_parada=_xml_text(trip, 'MonitoredCall/VehicleAtStop'),
            secuencia_parada=_xml_text(trip, 'MonitoredCall/Order'),
            inicio_viaje=_xml_text(trip, 'OriginAimedDepartureTime'),
            registro=_xml_time(_xml_text(activity, 'RecordedAtTime'))))
    cabecera = {'hora_feed': _xml_time(_xml_text(root, 'ServiceDelivery/ResponseTimestamp')
                                       or _xml_text(delivery, 'ResponseTimestamp')),
                'version': root.get('version')}
    return cabecera, rows


LECTORES = {'GTFS-RT': read_gtfs, 'SIRI': read_siri}
URL_TRIP_UPDATES = BASE + 'gtfsrt_dbus_trip_updates.pb'


def _sint64(v):
    return v - (1 << 64) if v is not None and v >= 1 << 63 else v


def read_trip_updates(body):
    """Lee GTFS-RT TripUpdates. Devuelve {trip_id: {'retraso_s', 'parada', 'vehiculo', 'hora'}}.

    Dbus publica un StopTimeUpdate por viaje (la próxima parada) con ``delay`` en segundos; según la
    especificación, ese retraso se propaga a las paradas siguientes mientras no haya otro dato.
    """
    feed = protobuf(body)
    salida = {}
    for raw in feed.get(2, []):
        entity = protobuf(raw)
        if 3 not in entity:
            continue
        tu = _msg(entity, 3)
        trip_id = _str(_msg(tu, 1), 1)
        if not trip_id:
            continue
        retraso, parada = _sint64(_v(tu, 5)), None
        for raw_stu in tu.get(2, []):
            stu = protobuf(raw_stu)
            parada = _str(stu, 4) or parada
            for campo in (2, 3):             # arrival, departure
                if campo in stu:
                    d = _sint64(_v(_msg(stu, campo), 1))
                    if d is not None:
                        retraso = d
            break
        salida[trip_id] = {'retraso_s': retraso, 'parada': parada,
                           'vehiculo': _str(_msg(tu, 3), 1) if 3 in tu else None,
                           'hora': _epoch(_v(tu, 4))}
    return salida


# --------------------------------------------------------------------------- descarga

def descargar(url, timeout=10, max_bytes=MAX_BYTES):
    """Descarga una URL. Devuelve dict con cuerpo, cabeceras HTTP y horas; lanza ErrorFuente."""
    solicitud = ahora_utc()
    info = {'solicitud': solicitud, 'http': None, 'fecha_http': None, 'last_modified': None,
            'etag': None}
    try:
        request = Request(url, headers={'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity'})
        with urlopen(request, timeout=timeout) as response:
            info.update(http=response.status, fecha_http=response.headers.get('Date'),
                        last_modified=response.headers.get('Last-Modified'),
                        etag=response.headers.get('ETag'))
            body = response.read(max_bytes + 1)
    except HTTPError as exc:
        info['http'] = exc.code
        exc.close()
        info['recepcion'] = ahora_utc()
        raise ErrorFuente(f'HTTPError: {exc.code} {exc.reason}', info) from exc
    except (OSError, HTTPException, URLError) as exc:
        info['recepcion'] = ahora_utc()
        texto = f'{type(exc).__name__}: {exc}'
        if 'CERTIFICATE' in texto.upper():
            texto += (' · El certificado no se pudo validar: revisa proxy/antivirus o define '
                      'SSL_CERT_FILE con el certificado raíz de tu red.')
        raise ErrorFuente(texto, info) from exc
    info['recepcion'] = ahora_utc()
    if len(body) > max_bytes:
        raise ErrorFuente('ValueError: fichero mayor que el límite de lectura', info)
    info.update(cuerpo=body, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    return info


def consultar(fuente, url=None, lineas=None, timeout=10):
    """Descarga y lee una fuente. Devuelve (info, cabecera, registros). Lanza ErrorFuente."""
    info = descargar(url or FUENTES[fuente], timeout=timeout)
    try:
        cabecera, registros = LECTORES[fuente](info['cuerpo'], lineas)
    except (ValueError, ET.ParseError, struct.error, OverflowError, TypeError, UnicodeDecodeError) as exc:
        raise ErrorFuente(f'{type(exc).__name__}: {exc}', info) from exc
    return info, cabecera, registros
