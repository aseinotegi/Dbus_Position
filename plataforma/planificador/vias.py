"""Vías de tren de Gipuzkoa (OpenStreetMap), una por vía física, para dibujar la red de Euskotren y Renfe.

Hasta la v0.50.0 la red se dibujaba con los trazados GTFS de cada línea y destino: cada variante trae el suyo, algo
desplazado o simplificado, y en el mapa salían vías paralelas que se cortaban, o rectas por la ciudad donde el
operador solo da las estaciones. OpenStreetMap tiene la vía real (túneles incluidos). Se toman las vías principales
(sin playas de vías, apartaderos ni el tren turístico) y el operador se deduce del ancho: 1.000 mm Euskotren (ETS),
1.668 mm Renfe (Adif). El ancho estándar solo (1.435 mm, obras de la Y vasca y el lado francés) no se dibuja.

Hasta #220 se pedían solo las vías dentro del límite de Gipuzkoa, pero los trenes llegan más allá: el Topo a Hendaia y
la E1 por Ermua y Zaldibar hasta Traña. Ahora se pide el mismo rectángulo que la red (``ZONA_GIPUZKOA``). Cada vez que
cambia la consulta cambia ``ARCHIVO``: la capa guardada con la consulta anterior no se renovaría hasta pasar sus
``DIAS_BIDEGORRIS`` días, así que se sirve solo mientras se genera la nueva.

Desde #226 no se piden a Overpass: salen del extracto semanal de Geofabrik (``osm``) con el mismo filtro que tenía la
consulta (``railway`` = rail, narrow_gauge o light_rail; una vía entra si alguno de sus nodos cae en el rectángulo y
se dibuja entera, como ``way(caja)`` de Overpass). El extracto del País Vasco llega hasta 1,66° O: cubre Hendaia.
"""

from __future__ import annotations

from ..red_multimodal.red import ZONA_GIPUZKOA
from . import osm

FERROCARRIL = {'rail', 'narrow_gauge', 'light_rail'}
ARCHIVO = 'vias-2.geojson'                  # 2: rectángulo de la red (#220); antes vias.geojson, solo Gipuzkoa
ANTERIOR = 'vias.geojson'
MIN_VIAS = 300                              # la zona tiene ~1.200 vías principales: menos es una respuesta rota
FUERA_DE_SERVICIO = {'tourism', 'industrial', 'military', 'test'}


def grupo_de(tags):
    """'euskotren', 'renfe' o None (no se dibuja)."""
    if tags.get('service') or tags.get('usage') in FUERA_DE_SERVICIO:
        return None                         # playa de vías, apartadero, ramal, enlace; museo o industria
    anchos = set((tags.get('gauge') or '').split(';'))
    operador = tags.get('operator') or ''
    if '1000' in anchos or tags.get('railway') == 'narrow_gauge' or operador == 'Euskal Trenbide Sarea':
        return 'euskotren'
    if '1668' in anchos or operador == 'Adif':
        return 'renfe'
    return None


def geojson_vias(osm):
    """FeatureCollection de las vías principales con su ``grupo`` y si van en ``tunel``."""
    rasgos = []
    for e in osm.get('elements', []):
        geom = e.get('geometry') or []
        if e.get('type') != 'way' or len(geom) < 2:
            continue
        tags = e.get('tags') or {}
        g = grupo_de(tags)
        if not g:
            continue
        coords = []
        for p in geom:
            c = [round(p['lon'], 5), round(p['lat'], 5)]
            if not coords or coords[-1] != c:
                coords.append(c)
        if len(coords) < 2:
            continue
        rasgos.append({'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': coords},
                       'properties': {'grupo': g, 'tunel': tags.get('tunnel') in ('yes', 'covered')}})
    return {'type': 'FeatureCollection', 'features': rasgos}


def en_zona(elemento, zona=ZONA_GIPUZKOA):
    la0, la1, lo0, lo1 = zona
    return any(la0 <= p['lat'] <= la1 and lo0 <= p['lon'] <= lo1 for p in elemento.get('geometry') or [])


def vias_de_pbf(ruta_pbf, zona=ZONA_GIPUZKOA):
    """Capa de vías desde el extracto de OpenStreetMap."""
    osm_vias = osm.vias_osm(ruta_pbf, [('railway', v) for v in sorted(FERROCARRIL)],
                            lambda tags: tags.get('railway') in FERROCARRIL)
    return geojson_vias({'elements': [e for e in osm_vias['elements'] if en_zona(e, zona)]})
