"""Captura local de posiciones Dbus publicadas por Moveuskadi (GTFS-RT y SIRI). Python 3.8+.

Ejemplos: python -m operadores.dbus capturar --minutos 120
          python -m operadores.dbus capturar --minutos 1
          python -m operadores.dbus capturar --minutos 30 --lineas 8,9,29,5
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from operadores.dbus.backend.fuentes import LINEAS
from plataforma.comun.config import CAPTURAS
from plataforma.comun.geo import coordenada_valida
from operadores.dbus.backend.fuentes import FUENTES
from plataforma.ingesta.moveuskadi import ErrorFuente, consultar, iso

VERSION_FORMATO = 2
POSITION_COLUMNS = ('ciclo fuente linea vehiculo_id viaje_id sentido parada_ref entidad_ref '
                    'gps_utc recepcion_utc latitud longitud coordenada_valida antiguedad_s '
                    'velocidad_publicada ocupacion_publicada ocupacion_porcentaje '
                    'rumbo_publicado estado_parada secuencia_parada inicio_viaje registro_utc').split()


def query_columns(lineas):
    return (['ciclo', 'fuente', 'estado', 'http', 'solicitud_utc', 'recepcion_utc', 'hora_feed_utc',
             'fecha_http', 'last_modified', 'etag', 'bytes', 'sha256', 'vehiculos_flota']
            + [f'linea_{l}' for l in lineas] + ['error'])


def _txt(value):
    return '' if value is None else value


def capture(source, url, cycle, lineas, brutos):
    """Una consulta a una fuente: devuelve (fila de consultas.csv, filas de posiciones.csv)."""
    stat = {'ciclo': cycle, 'fuente': source}
    try:
        info, cabecera, todos = consultar(source, url)
    except ErrorFuente as exc:
        info = exc.args[1] if len(exc.args) > 1 else {}
        stat.update(estado='error', error=exc.args[0], http=_txt(info.get('http')),
                    solicitud_utc=iso(info.get('solicitud')), recepcion_utc=iso(info.get('recepcion')),
                    fecha_http=_txt(info.get('fecha_http')), last_modified=_txt(info.get('last_modified')),
                    etag=_txt(info.get('etag')), bytes=_txt(info.get('bytes')),
                    sha256=_txt(info.get('sha256')))
        return stat, []
    received = info['recepcion']
    records = [r for r in todos if r['linea'] in lineas]
    counts = Counter(r['linea'] for r in records)
    stat.update(estado='ok', http=info['http'], solicitud_utc=iso(info['solicitud']),
                recepcion_utc=iso(received), hora_feed_utc=iso(cabecera['hora_feed']),
                fecha_http=_txt(info['fecha_http']), last_modified=_txt(info['last_modified']),
                etag=_txt(info['etag']), bytes=info['bytes'], sha256=info['sha256'],
                vehiculos_flota=len(todos), error='')
    stat.update({f'linea_{l}': counts[l] for l in lineas})
    if brutos is not None:
        ext = '.pb' if source == 'GTFS-RT' else '.xml'
        destino = brutos / f'{source}-{info["sha256"][:16]}{ext}'
        if not destino.exists():
            destino.write_bytes(info['cuerpo'])
    positions = []
    for r in records:
        gps = r['gps']
        positions.append(dict(
            ciclo=cycle, fuente=source, linea=r['linea'], vehiculo_id=_txt(r['vehiculo_id']),
            viaje_id=_txt(r['viaje_id']), sentido=_txt(r['sentido']), parada_ref=_txt(r['parada_ref']),
            entidad_ref=_txt(r['entidad_ref']), gps_utc=iso(gps), recepcion_utc=iso(received),
            latitud=_txt(r['latitud']), longitud=_txt(r['longitud']),
            coordenada_valida=int(coordenada_valida(r['latitud'], r['longitud'])),
            antiguedad_s=round((received - gps).total_seconds(), 3) if gps else '',
            velocidad_publicada=_txt(r['velocidad']), ocupacion_publicada=_txt(r['ocupacion']),
            ocupacion_porcentaje=_txt(r['ocupacion_porcentaje']), rumbo_publicado=_txt(r['rumbo']),
            estado_parada=_txt(r['estado_parada']), secuencia_parada=_txt(r['secuencia_parada']),
            inicio_viaje=_txt(r['inicio_viaje']), registro_utc=iso(r['registro'])))
    return stat, positions


def monitor(minutes, interval, destination, lineas, guardar_brutos=True):
    stamp = datetime.now()
    folder = destination / ('DBus-' + stamp.strftime('%Y%m%d-%H%M%S-%f'))
    folder.mkdir(parents=True)
    brutos = None
    if guardar_brutos:
        brutos = folder / 'brutos'
        brutos.mkdir()
    (folder / 'sesion.json').write_text(json.dumps({
        'inicio_local': stamp.astimezone().isoformat(), 'fuentes': FUENTES,
        'lineas': list(lineas), 'duracion_min': minutes, 'intervalo_s': interval,
        'reloj_logs': 'UTC', 'version_formato': VERSION_FORMATO,
        'brutos': 'brutos/ guarda cada fichero distinto (por SHA-256) una sola vez' if brutos else None,
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'Capturando líneas {", ".join(lineas)} cada {interval} s durante {minutes} min.', flush=True)
    print(f'Logs: {folder.resolve()}\nCtrl+C termina la captura y conserva los datos.', flush=True)
    start = time.monotonic()
    deadline = start + minutes * 60
    successful_queries = Counter()
    try:
        with (folder / 'consultas.csv').open('w', newline='', encoding='utf-8-sig') as query_file, \
             (folder / 'posiciones.csv').open('w', newline='', encoding='utf-8-sig') as position_file, \
             ThreadPoolExecutor(max_workers=2) as workers:
            queries = csv.DictWriter(query_file, query_columns(lineas))
            positions = csv.DictWriter(position_file, POSITION_COLUMNS)
            queries.writeheader()
            positions.writeheader()
            query_file.flush()
            position_file.flush()
            cycle = 0
            target = start
            while target < deadline:
                delay = target - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                if time.monotonic() >= deadline:
                    break
                cycle += 1
                tasks = [workers.submit(capture, source, url, cycle, lineas, brutos)
                         for source, url in FUENTES.items()]
                for done in as_completed(tasks):
                    stat, records = done.result()
                    queries.writerow(stat)
                    positions.writerows(records)
                    query_file.flush()
                    position_file.flush()
                    clock = datetime.now().strftime('%H:%M:%S')
                    if stat['estado'] == 'ok':
                        successful_queries[stat['fuente']] += 1
                        counts = '  '.join(f'L{l}: {stat[f"linea_{l}"]}' for l in lineas)
                        print(f'{clock}  {stat["fuente"]:<7} {counts}  (flota {stat["vehiculos_flota"]})',
                              flush=True)
                    else:
                        print(f'{clock}  {stat["fuente"]:<7} Error: {stat["error"]}', flush=True)
                target += interval
                while target < time.monotonic():
                    target += interval
    except KeyboardInterrupt:
        print('\nCaptura detenida.', flush=True)
    print(f'Consultas correctas: ' + ' / '.join(f'{s} {successful_queries[s]}' for s in FUENTES), flush=True)
    print(f'Carpeta de resultados: {folder.resolve()}', flush=True)
    print(f'Para analizarla: python -m operadores.dbus analizar "{folder.resolve()}"', flush=True)
    return 0 if all(successful_queries[source] for source in FUENTES) else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--minutos', type=int, default=120)
    parser.add_argument('--intervalo', type=int, default=20, help='segundos entre rondas (mínimo 10)')
    parser.add_argument('--lineas', default=','.join(LINEAS), help='líneas separadas por comas')
    parser.add_argument('--salida', type=Path, default=CAPTURAS)
    parser.add_argument('--sin-brutos', action='store_true', help='no guardar los ficheros originales')
    args = parser.parse_args()
    if args.minutos < 1 or args.intervalo < 10:
        parser.error('Indica al menos 1 minuto y un intervalo de 10 segundos o más.')
    lineas = tuple(l.strip() for l in args.lineas.split(',') if l.strip())
    return monitor(args.minutos, args.intervalo, args.salida, lineas, not args.sin_brutos)


if __name__ == '__main__':
    raise SystemExit(main())
