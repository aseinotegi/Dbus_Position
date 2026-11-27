"""Inventario de campos de las posiciones Dbus: qué publica cada formato y con qué contenido.

Descarga una vez GTFS-RT y SIRI (toda la flota) y lista cada campo encontrado con su
frecuencia, número de valores distintos y ejemplos. También compara ambas fuentes en la
misma instantánea y comprueba el cruce con el GTFS estático.

Uso:  python -m localizacion_buses inventario
      python -m localizacion_buses inventario --pb fichero.pb --xml fichero.xml   # p. ej. datos/capturas/.../brutos
"""

from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from localizacion_buses.comun.config import DATOS
from localizacion_buses.comun.geo import haversine_m
from localizacion_buses.fuentes_abiertas.moveuskadi import (FUENTES, ErrorFuente, descargar, iso, protobuf,
                                                            read_gtfs, read_siri)

# Nombres de los campos de gtfs-realtime.proto que pueden aparecer en VehiclePosition
NOMBRES_PB = {
    'header.1': 'header.gtfs_realtime_version', 'header.2': 'header.incrementality', 'header.3': 'header.timestamp',
    'entity.1': 'entity.id', 'entity.2': 'entity.is_deleted', 'entity.3': 'entity.trip_update',
    'entity.4': 'entity.vehicle', 'entity.5': 'entity.alert',
    'vehicle.1': 'vehicle.trip', 'vehicle.2': 'vehicle.position', 'vehicle.3': 'vehicle.current_stop_sequence',
    'vehicle.4': 'vehicle.current_status', 'vehicle.5': 'vehicle.timestamp', 'vehicle.6': 'vehicle.congestion_level',
    'vehicle.7': 'vehicle.stop_id', 'vehicle.8': 'vehicle.vehicle', 'vehicle.9': 'vehicle.occupancy_status',
    'vehicle.10': 'vehicle.occupancy_percentage', 'vehicle.11': 'vehicle.multi_carriage_details',
    'trip.1': 'trip.trip_id', 'trip.2': 'trip.start_time', 'trip.3': 'trip.start_date',
    'trip.4': 'trip.schedule_relationship', 'trip.5': 'trip.route_id', 'trip.6': 'trip.direction_id',
    'position.1': 'position.latitude', 'position.2': 'position.longitude', 'position.3': 'position.bearing',
    'position.4': 'position.odometer', 'position.5': 'position.speed',
    'descriptor.1': 'vehicle.id', 'descriptor.2': 'vehicle.label', 'descriptor.3': 'vehicle.license_plate',
    'descriptor.4': 'vehicle.wheelchair_accessible',
}
ESPERADOS_PB = ['trip.trip_id', 'trip.route_id', 'trip.direction_id', 'trip.start_time', 'trip.start_date',
                'vehicle.id', 'vehicle.label', 'position.latitude', 'position.longitude', 'position.bearing',
                'position.speed', 'vehicle.timestamp', 'vehicle.stop_id', 'vehicle.current_stop_sequence',
                'vehicle.current_status', 'vehicle.occupancy_status', 'vehicle.occupancy_percentage',
                'vehicle.congestion_level']
ESPERADOS_SIRI = ['RecordedAtTime', 'MonitoredVehicleJourney/LineRef', 'MonitoredVehicleJourney/RouteRef',
                  'MonitoredVehicleJourney/DirectionRef', 'MonitoredVehicleJourney/PublishedLineName',
                  'MonitoredVehicleJourney/DestinationName', 'MonitoredVehicleJourney/DestinationRef',
                  'MonitoredVehicleJourney/OriginRef', 'MonitoredVehicleJourney/Bearing',
                  'MonitoredVehicleJourney/Velocity', 'MonitoredVehicleJourney/Occupancy',
                  'MonitoredVehicleJourney/Delay', 'MonitoredVehicleJourney/Monitored',
                  'MonitoredVehicleJourney/MonitoredCall/StopPointRef',
                  'MonitoredVehicleJourney/MonitoredCall/ExpectedArrivalTime',
                  'MonitoredVehicleJourney/MonitoredCall/VehicleAtStop']
HIJOS_PB = {('entity', 4): 'vehicle', ('vehicle', 1): 'trip', ('vehicle', 2): 'position',
            ('vehicle', 8): 'descriptor'}


def _ejemplo(v):
    if isinstance(v, bytes):
        try:
            return v.decode('utf-8')[:40]
        except UnicodeDecodeError:
            return f'<{len(v)} bytes>'
    return str(v)


def inventario_pb(body):
    feed = protobuf(body)
    cuenta, valores = Counter(), defaultdict(Counter)

    def recorrer(raw, nivel):
        campos = protobuf(raw)
        for num, lista in campos.items():
            clave = NOMBRES_PB.get(f'{nivel}.{num}', f'{nivel}.{num} (no estándar)')
            cuenta[clave] += 1
            hijo = HIJOS_PB.get((nivel, num))
            if hijo:
                recorrer(lista[0], hijo)
            elif clave.startswith('position.') and isinstance(lista[0], bytes) and len(lista[0]) in (4, 8):
                import struct
                valores[clave][round(struct.unpack('<f' if len(lista[0]) == 4 else '<d', lista[0])[0], 3)] += 1
            else:
                valores[clave][_ejemplo(lista[0])] += 1

    header = feed.get(1, [b''])[0]
    for num, lista in protobuf(header).items():
        clave = NOMBRES_PB.get(f'header.{num}', f'header.{num}')
        cuenta[clave] += 1
        valores[clave][_ejemplo(lista[0])] += 1
    entidades = feed.get(2, [])
    for e in entidades:
        recorrer(e, 'entity')
    return len(entidades), cuenta, valores


def inventario_siri(body):
    root = ET.fromstring(body)
    cuenta, valores = Counter(), defaultdict(Counter)
    actividades = root.findall('.//{*}VehicleActivity')

    def nombre(el):
        return el.tag.rsplit('}', 1)[-1]

    def recorrer(el, ruta):
        hijos = list(el)
        if not hijos:
            cuenta[ruta] += 1
            valores[ruta][(el.text or '').strip()[:40]] += 1
        for h in hijos:
            recorrer(h, f'{ruta}/{nombre(h)}' if ruta else nombre(h))

    for a in actividades:
        recorrer(a, '')
    delivery = root.find('.//{*}VehicleMonitoringDelivery')
    cabecera = {}
    for el in root.iter():
        n = nombre(el)
        if n in ('ResponseTimestamp', 'ProducerRef', 'Status', 'ValidUntil', 'ShortestPossibleCycle'):
            cabecera[n] = (el.text or '').strip()
    return len(actividades), cuenta, valores, cabecera, delivery is not None


def imprimir_tabla(titulo, n, cuenta, valores, esperados):
    print(f'\n## {titulo} · {n} vehículos\n')
    print(f'| {"Campo":<52} | {"Presente":>9} | {"Distintos":>9} | Ejemplos')
    print(f'| {"-" * 52} | {"-" * 9} | {"-" * 9} | --------')
    for campo in sorted(set(cuenta) | set(esperados), key=lambda c: (c not in cuenta, c)):
        c = cuenta.get(campo, 0)
        if c == 0:
            print(f'| {campo:<52} | {"—":>9} | {"":>9} | ❌ no viene')
            continue
        vals = valores[campo]
        ej = ', '.join(f'{v}' for v, _ in vals.most_common(3))
        marca = '⚠️ constante: ' if len(vals) == 1 and n > 3 else ''
        print(f'| {campo:<52} | {c:>9} | {len(vals):>9} | {marca}{ej}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--pb', type=Path, help='fichero GTFS-RT guardado')
    parser.add_argument('--xml', type=Path, help='fichero SIRI guardado')
    parser.add_argument('--sin-gtfs', action='store_true')
    args = parser.parse_args()

    cuerpos, origen = {}, {}
    for fuente, ruta in (('GTFS-RT', args.pb), ('SIRI', args.xml)):
        if ruta:
            cuerpos[fuente] = ruta.read_bytes()
            origen[fuente] = f'fichero {ruta}'
            continue
        try:
            info = descargar(FUENTES[fuente], timeout=20)
            cuerpos[fuente] = info['cuerpo']
            origen[fuente] = (f'descargado {iso(info["recepcion"])} · HTTP {info["http"]} · {info["bytes"]} bytes · '
                              f'Last-Modified {info["last_modified"]}')
        except ErrorFuente as exc:
            print(f'❌ {fuente}: {exc.args[0]}')
    print('# Inventario de campos Dbus\n')
    for f, o in origen.items():
        print(f'- {f}: {o}')

    registros = {}
    if 'GTFS-RT' in cuerpos:
        n, cuenta, valores = inventario_pb(cuerpos['GTFS-RT'])
        imprimir_tabla('GTFS-RT VehiclePositions', n, cuenta, valores, ESPERADOS_PB)
        registros['GTFS-RT'] = read_gtfs(cuerpos['GTFS-RT'])
    if 'SIRI' in cuerpos:
        n, cuenta, valores, cab, ok = inventario_siri(cuerpos['SIRI'])
        imprimir_tabla('SIRI VehicleMonitoring (dentro de VehicleActivity)', n, cuenta, valores, ESPERADOS_SIRI)
        print('\nCabecera SIRI: ' + (', '.join(f'{k}={v}' for k, v in cab.items()) or
                                     '❌ sin ResponseTimestamp, ProducerRef ni Status (no hay hora del fichero)'))
        registros['SIRI'] = read_siri(cuerpos['SIRI'])

    for f, (cab, regs) in registros.items():
        edades = sorted(((max(o['gps'] for o in regs if o['gps']) - r['gps']).total_seconds())
                        for r in regs if r['gps']) if regs else []
        lineas = Counter(r['linea'] for r in regs)
        print(f'\n{f}: hora del fichero {iso(cab["hora_feed"]) or "no publicada"} · {len(regs)} vehículos en '
              f'{len(lineas)} líneas · hora GPS más reciente {iso(max((r["gps"] for r in regs if r["gps"]), default=None))}')
        if edades:
            print(f'   Dispersión de horas GPS respecto al más reciente: mediana {edades[len(edades) // 2]:.0f} s, '
                  f'máx. {edades[-1]:.0f} s')

    if len(registros) == 2:
        a = {(r['vehiculo_id']): r for r in registros['GTFS-RT'][1]}
        b = {(r['vehiculo_id']): r for r in registros['SIRI'][1]}
        comunes = set(a) & set(b)
        iguales = sum(1 for v in comunes if a[v]['gps'] == b[v]['gps'] and a[v]['viaje_id'] == b[v]['viaje_id']
                      and haversine_m(a[v]['latitud'], a[v]['longitud'], b[v]['latitud'], b[v]['longitud']) <= 1)
        print(f'\n## Comparación en esta instantánea\n\nVehículos en GTFS-RT {len(a)}, en SIRI {len(b)}, en ambas '
              f'{len(comunes)}; idénticos (viaje, hora GPS y coordenadas): {iguales}.')
        if len(comunes) != iguales:
            print('   Puede deberse a que una fuente se publicó entre ambas descargas; repite para confirmar.')

    if not args.sin_gtfs and registros:
        from localizacion_buses.red_de_transporte.gtfs_estatico import GtfsEstatico
        g = GtfsEstatico.cargar(DATOS)
        print(f'\n## Cruce con GTFS estático\n\n{g.mensaje}')
        if g.disponible:
            regs = next(iter(registros.values()))[1]
            viajes = {r['viaje_id'] for r in regs if r['viaje_id']}
            paradas = {r['parada_ref'] for r in regs if r['parada_ref']}
            print(f'- Viajes en trips.txt: {sum(1 for v in viajes if g.viaje(v))} / {len(viajes)}')
            print(f'- Paradas en stops.txt: {sum(1 for p in paradas if g.parada(p))} / {len(paradas)}')
            print(f'- Ficheros del ZIP: {", ".join(g.resumen.get("ficheros", []))}')
            print('- Sentido y destino: se toman de trips.txt (direction_id, trip_headsign) mediante trip_id.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
