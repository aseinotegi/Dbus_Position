"""Semáforos de Donostia desde OpenStreetMap, para dibujar las pausas del bus donde de verdad se para (#326).

Se guardan en ``semaforos.json`` (junto a este módulo) los nodos ``highway=traffic_signals`` de la zona de Dbus. Salen
del extracto de Geofabrik que ya baja el planificador (``plataforma/planificador/osm.py``), así que no se pide nada a
ningún servicio nuevo. Los cruces peatonales con semáforo (``crossing=traffic_signals``) no se incluyen: son más del
doble y harían que casi cualquier punto quede «junto a un semáforo». Datos © colaboradores de OpenStreetMap (ODbL).

Uso:  python -m operadores.dbus.backend.prediccion.semaforos --pbf pais-vasco.osm.pbf
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

RUTA = Path(__file__).with_name('semaforos.json')
# Zona de las líneas de Dbus (Donostia y alrededores)
ZONA = {'lat': (43.24, 43.34), 'lon': (-2.06, -1.88)}


def en_zona(lat, lon):
    return ZONA['lat'][0] < lat < ZONA['lat'][1] and ZONA['lon'][0] < lon < ZONA['lon'][1]


def extraer(ruta_pbf):
    """[(lat, lon)] de los semáforos de la zona, ordenados (la salida no depende del orden del extracto)."""
    import osmium
    puntos = set()
    for n in osmium.FileProcessor(str(ruta_pbf), osmium.osm.NODE):
        if n.tags.get('highway') == 'traffic_signals':
            la, lo = n.location.lat, n.location.lon
            if en_zona(la, lo):
                puntos.add((round(la, 6), round(lo, 6)))
    return sorted(puntos)


def cargar(ruta=RUTA):
    """[(lat, lon)] guardados; lista vacía si no hay fichero o no se puede leer (el bus solo para en las paradas)."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding='utf-8'))
        return [(float(a), float(b)) for a, b in datos['semaforos']]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pbf', type=Path, required=True)
    ap.add_argument('--salida', type=Path, default=RUTA)
    args = ap.parse_args()
    puntos = extraer(args.pbf)
    args.salida.write_text(json.dumps({
        'fuente': 'OpenStreetMap (Geofabrik, pais-vasco), highway=traffic_signals', 'licencia': 'ODbL',
        'generado_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'zona': ZONA,
        'semaforos': [[a, b] for a, b in puntos]}, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'{len(puntos)} semáforos en {args.salida}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
