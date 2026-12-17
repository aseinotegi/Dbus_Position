"""Semáforos de OpenStreetMap para que el bus dibujado espere donde de verdad se para (#326, #334).

Los datos de OpenStreetMap (© colaboradores de OpenStreetMap, ODbL, https://opendatacommons.org/licenses/odbl/) **no se
versionan** en este repositorio: se leen en tiempo de ejecución de ``RUTA`` (``<DBUS_DATOS>/semaforos.json``, fuera
del árbol) y se generan con este módulo desde el extracto de Geofabrik, el mismo que baja el planificador
(``plataforma/planificador/osm.py``; descarga solo de ``download.geofabrik.de`` con su md5):

    python -m operadores.dbus.backend.prediccion.semaforos --pbf <pais-vasco.osm.pbf>     # extracto ya descargado
    python -m operadores.dbus.backend.prediccion.semaforos --descargar                    # lo baja a <DBUS_DATOS>/osm

Se guardan los nodos ``highway=traffic_signals`` de ``ZONA`` (Gipuzkoa), con el mismo filtro y la misma zona que la
lista de la medida del evaluador (E-2026-12-17-P1). Si no hay fichero, el dibujo solo espera en las paradas y se avisa
una vez en el registro.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from plataforma.comun.config import DATOS

RUTA = DATOS / 'semaforos.json'
ZONA = {'lat': (42.9, 43.45), 'lon': (-2.65, -1.7)}      # la de la lista del evaluador
ATRIBUCION = '© OpenStreetMap contributors'
LICENCIA = 'ODbL 1.0, https://opendatacommons.org/licenses/odbl/'
_avisado = set()


def en_zona(lat, lon):
    return ZONA['lat'][0] < lat < ZONA['lat'][1] and ZONA['lon'][0] < lon < ZONA['lon'][1]


def extraer(ruta_pbf):
    """[(lat, lon)] de los semáforos de la zona, sin repetidos y ordenados."""
    import osmium
    puntos = set()
    for n in osmium.FileProcessor(str(ruta_pbf), osmium.osm.NODE):
        if n.tags.get('highway') == 'traffic_signals':
            la, lo = n.location.lat, n.location.lon
            if en_zona(la, lo):
                puntos.add((round(la, 7), round(lo, 7)))
    return sorted(puntos)


def guardar(puntos, ruta=RUTA):
    """Escribe la lista (con su atribución y licencia) en un temporal y la renombra: nunca queda a medias."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps({
        'atribucion': ATRIBUCION, 'licencia': LICENCIA,
        'fuente': 'Geofabrik pais-vasco, highway=traffic_signals', 'zona': ZONA,
        'generado_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'semaforos': [[a, b] for a, b in puntos]}, separators=(',', ':')) + '\n', encoding='utf-8')
    tmp.replace(ruta)


def cargar(ruta=None, avisar=print):
    """[(lat, lon)] de ``ruta`` (por defecto ``RUTA``). Sin fichero o ilegible: lista vacía (el bus solo espera en las
    paradas) y un aviso en el registro, una vez por ruta."""
    ruta = Path(RUTA if ruta is None else ruta)
    try:
        datos = json.loads(ruta.read_text(encoding='utf-8'))
        return [(float(a), float(b)) for a, b in datos['semaforos']]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if str(ruta) not in _avisado:
            _avisado.add(str(ruta))
            avisar(f'Semáforos: no se pueden leer de {ruta} ({type(exc).__name__}); '
                   'el dibujo en marcha solo esperará en las paradas', flush=True)
        return []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    origen = ap.add_mutually_exclusive_group(required=True)
    origen.add_argument('--pbf', type=Path, help='extracto de Geofabrik ya descargado')
    origen.add_argument('--descargar', action='store_true', help='bajar el extracto a <DBUS_DATOS>/osm (Geofabrik)')
    ap.add_argument('--salida', type=Path, default=RUTA)
    args = ap.parse_args()
    pbf = args.pbf
    if args.descargar:
        from plataforma.planificador.osm import Extracto
        extracto = Extracto(DATOS / 'osm')
        pbf = extracto.asegurar()
    puntos = extraer(pbf)
    guardar(puntos, args.salida)
    print(f'{len(puntos)} semáforos en {args.salida}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
