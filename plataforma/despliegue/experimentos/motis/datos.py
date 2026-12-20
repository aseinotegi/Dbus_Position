"""Datos de MOTIS (#492): los mismos GTFS y OSM que usa «Ir», recortados a la zona de Gipuzkoa, y su config.

Solo para pruebas y fuera del repositorio (por defecto en ``~/.local/share/garaiz-motis/``). Nunca toca producción.

- GTFS: los del índice de Moveuskadi que recoge la plataforma (``plataforma.ingesta.catalogo``, selección
  «gipuzkoa»), con el mismo recorte que hace «Ir» al construir la red (``red_multimodal.red.ZONA_GIPUZKOA`` y
  ``gtfs.leer``): solo las paradas dentro de la caja y los viajes con al menos dos de ellas, y sin las paradas sin
  hora. Sin el recorte, el GTFS de Renfe trae toda España (unos 274 MB de ``stop_times``).
- OSM: el extracto del País Vasco de Geofabrik, el mismo que usa el planificador (``planificador.osm``).
- ``config.yml``: escucha solo en 127.0.0.1, sin teselas ni geocodificación, con los días pedidos.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

RAIZ = Path.home() / '.local' / 'share' / 'garaiz-motis'
PUERTO = 8093
# Igual que plataforma.red_multimodal.red.ZONA_GIPUZKOA (una prueba lo compara)
ZONA = (42.88, 43.42, -2.62, -1.72)
COPIAR = ('agency.txt', 'calendar.txt', 'calendar_dates.txt', 'feed_info.txt')


def dentro(lat, lon, zona=ZONA):
    la0, la1, lo0, lo1 = zona
    return la0 <= lat <= la1 and lo0 <= lon <= lo1


def _filas(zf, nombre):
    if nombre not in zf.namelist():
        return None, []
    raw = zf.open(nombre)
    lector = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig', newline=''))
    campos = [c.strip() for c in next(lector, [])]
    # Renfe rellena los campos con espacios («10T0001C1  »): se quitan, como haría un lector tolerante
    return campos, ({c: v.strip() for c, v in zip(campos, fila)} for fila in lector if fila)


def _escribir(zout, nombre, campos, filas):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=campos, extrasaction='ignore', lineterminator='\n')
    w.writeheader()
    n = 0
    for f in filas:
        w.writerow(f)
        n += 1
    zout.writestr(nombre, buf.getvalue())
    return n


def recortar(origen, destino, zona=ZONA):
    """Escribe en ``destino`` el GTFS de ``origen`` recortado a ``zona``. Devuelve un resumen o None si queda vacío.

    Mismo criterio que «Ir» (``gtfs.leer``): paradas de embarque dentro de la caja, horas presentes y viajes con al
    menos dos paradas dentro. Se conservan las estaciones padre de las paradas que quedan."""
    with zipfile.ZipFile(origen) as zf:
        campos_p, filas_p = _filas(zf, 'stops.txt')
        paradas = {p['stop_id']: p for p in filas_p}
        dentro_ids = {sid for sid, p in paradas.items()
                      if p.get('location_type', '') in ('', '0') and p.get('stop_lat') and p.get('stop_lon')
                      and dentro(float(p['stop_lat']), float(p['stop_lon']), zona)}
        campos_st, filas_st = _filas(zf, 'stop_times.txt')
        por_viaje = {}
        for st in filas_st:
            if st['stop_id'] in dentro_ids and (st.get('arrival_time') or st.get('departure_time')):
                if not st.get('arrival_time'):
                    st['arrival_time'] = st['departure_time']
                if not st.get('departure_time'):
                    st['departure_time'] = st['arrival_time']
                por_viaje.setdefault(st['trip_id'], []).append(st)
        viajes_ok = {t for t, lista in por_viaje.items() if len(lista) >= 2}
        if not viajes_ok:
            return None
        campos_t, filas_t = _filas(zf, 'trips.txt')
        viajes = [t for t in filas_t if t['trip_id'] in viajes_ok]
        rutas_ok = {t['route_id'] for t in viajes}
        campos_r, filas_r = _filas(zf, 'routes.txt')
        rutas = [r for r in filas_r if r['route_id'] in rutas_ok]
        usadas = {st['stop_id'] for t in viajes_ok for st in por_viaje[t]}
        padres = {paradas[s].get('parent_station') for s in usadas} - {None, ''}
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix('.tmp')
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
            for nombre in COPIAR:
                if nombre in zf.namelist():
                    zout.writestr(nombre, zf.read(nombre))
            n_p = _escribir(zout, 'stops.txt', campos_p,
                            (dict(p, parent_station=p.get('parent_station') if p.get('parent_station') in padres else '')
                             for sid, p in paradas.items() if sid in usadas or sid in padres))
            _escribir(zout, 'routes.txt', campos_r, rutas)
            campos_t = [c for c in campos_t if c != 'shape_id']
            _escribir(zout, 'trips.txt', campos_t, viajes)
            n_st = _escribir(zout, 'stop_times.txt', campos_st,
                             (st for t in viajes for st in por_viaje[t['trip_id']]))
            campos_f, filas_f = _filas(zf, 'frequencies.txt')
            if campos_f:
                _escribir(zout, 'frequencies.txt', campos_f, (f for f in filas_f if f['trip_id'] in viajes_ok))
            campos_x, filas_x = _filas(zf, 'transfers.txt')
            if campos_x:
                validas = usadas | padres
                _escribir(zout, 'transfers.txt', campos_x,
                          (x for x in filas_x if x.get('from_stop_id') in validas and x.get('to_stop_id') in validas))
    tmp.replace(destino)
    return {'paradas': n_p, 'viajes': len(viajes), 'horas': n_st, 'rutas': len(rutas)}


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1 << 20), b''):
            h.update(bloque)
    return h.hexdigest()


def nombre_dataset(nombre):
    """MOTIS no acepta «_» en el identificador del conjunto de datos («dataset identifier may not contain '_'»)."""
    return ''.join(c if c.isalnum() else '-' for c in nombre.lower())


def config_yml(osm, gtfs, primer_dia, dias, puerto=PUERTO):
    """config.yml de MOTIS: solo 127.0.0.1, sin teselas, geocodificación ni interfaz; a pie por la calle."""
    lineas = [f'osm: {osm}',
              'server:',
              '  host: 127.0.0.1',
              f'  port: {int(puerto)}',
              '  n_threads: 2',
              'timetable:',
              f'  first_day: {primer_dia.isoformat()}',
              f'  num_days: {int(dias)}',
              '  railviz: false',
              '  with_shapes: false',
              '  adjust_footpaths: true',
              '  max_footpath_length: 15',
              '  datasets:']
    for nombre, ruta in sorted(gtfs.items()):
        lineas += [f'    {nombre_dataset(nombre)}:', f'      path: {ruta}']
    lineas += ['street_routing: true', 'osr_footpath: true', 'elevators: false',
               'geocoding: false', 'reverse_geocoding: false']
    return '\n'.join(lineas) + '\n'


def _bajar(url, destino, timeout=300):
    from plataforma.comun.identidad import USER_AGENT
    from plataforma.ingesta import catalogo
    destino.parent.mkdir(parents=True, exist_ok=True)
    with catalogo.abrir(urllib.request.Request(url, headers={'User-Agent': USER_AGENT}), timeout) as r:
        destino.write_bytes(r.read())


def preparar(raiz, dia, dias, avisar=print):
    """Baja los GTFS y el OSM de hoy, los recorta y escribe ``config.yml``. Devuelve el manifiesto."""
    from plataforma.ingesta import catalogo
    from plataforma.planificador.osm import URL_EXTRACTO
    carpeta = raiz / 'entrada' / dia.isoformat()
    feeds = [f for f in catalogo.construir(catalogo.descargar_indice()) if f['tipo'] == 'gtfs']
    manifiesto = {'dia': dia.isoformat(), 'zona': list(ZONA), 'gtfs': {}, 'osm': None}
    gtfs = {}
    for f in feeds:
        nombre = f['url'].split('/transport/moveuskadi/', 1)[-1].rsplit('/', 1)[0].replace('/', '_').replace('-', '_')
        bruto = carpeta / 'original' / f'{nombre}.zip'
        _bajar(f['url'], bruto)
        recorte = recortar(bruto, carpeta / 'recortado' / f'{nombre}.zip')
        manifiesto['gtfs'][nombre] = {'url': f['url'], 'sha256': sha256(bruto), 'bytes': bruto.stat().st_size,
                                      'recorte': recorte}
        avisar(f'{nombre:40} {bruto.stat().st_size:>10} B  {recorte}')
        if recorte:
            gtfs[nombre] = carpeta / 'recortado' / f'{nombre}.zip'
    osm = carpeta / 'pais-vasco.osm.pbf'
    _bajar(URL_EXTRACTO, osm, timeout=900)
    manifiesto['osm'] = {'url': URL_EXTRACTO, 'sha256': sha256(osm), 'bytes': osm.stat().st_size}
    (raiz / 'config.yml').write_text(config_yml(osm, gtfs, dia, dias), encoding='utf-8')
    (raiz / 'manifiesto.json').write_text(json.dumps(manifiesto, indent=1, ensure_ascii=False), encoding='utf-8')
    return manifiesto


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--raiz', type=Path, default=RAIZ)
    ap.add_argument('--dia', type=date.fromisoformat, default=date.today(), help='primer día del horario')
    ap.add_argument('--dias', type=int, default=9, help='días de horario que carga MOTIS')
    a = ap.parse_args(argv)
    preparar(a.raiz, a.dia, a.dias)


if __name__ == '__main__':
    main()
