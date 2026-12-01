"""Callejero de Gipuzkoa a partir de OpenStreetMap: calles, barrios, municipios y lugares de interés.

El buscador de paradas solo conoce los nombres de las paradas. Para poder ir «a Benta Berri», «a la calle Easo 20»
o «al Hospital Donostia» hace falta un callejero. Se construye con el extracto de Euskadi de
Geofabrik (OpenStreetMap, licencia ODbL: © colaboradores de OpenStreetMap), se rehace cada semana y vive en la
Raspberry: las
búsquedas de los usuarios no salen a ningún servicio externo.

  python -m plataforma callejero                 # descarga el extracto (si hay uno nuevo) y construye el callejero
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

from .paradas import VACIAS, normalizar, terminos
from .red import ZONA_GIPUZKOA, distancia_m

URL_EXTRACTO = 'https://download.geofabrik.de/europe/spain/pais-vasco-latest.osm.pbf'
VERSION = 1
AGRUPAR_CALLE_M = 700
MAX_EDAD_DIAS = 7                   # OSM cambia a diario; se rehace cada semana (70 MB, ~4 min en la Raspberry)

LUGARES = {  # place=… -> tipo
    'city': 'municipio', 'town': 'municipio', 'village': 'municipio',
    'suburb': 'barrio', 'neighbourhood': 'barrio', 'quarter': 'barrio',
    'hamlet': 'lugar', 'locality': 'lugar', 'isolated_dwelling': 'lugar',
}
INTERES = {  # (clave, valor) -> qué es, en castellano
    ('amenity', 'hospital'): 'hospital', ('amenity', 'clinic'): 'centro de salud', ('amenity', 'university'): 'universidad',
    ('amenity', 'college'): 'centro de estudios', ('amenity', 'school'): 'colegio', ('amenity', 'townhall'): 'ayuntamiento',
    ('amenity', 'library'): 'biblioteca', ('amenity', 'marketplace'): 'mercado', ('amenity', 'bus_station'): 'estación de autobuses',
    ('amenity', 'theatre'): 'teatro', ('amenity', 'cinema'): 'cine', ('amenity', 'police'): 'policía',
    ('amenity', 'post_office'): 'correos', ('amenity', 'community_centre'): 'centro cultural',
    ('amenity', 'arts_centre'): 'centro cultural', ('amenity', 'courthouse'): 'juzgado',
    ('leisure', 'stadium'): 'estadio', ('leisure', 'park'): 'parque', ('leisure', 'sports_centre'): 'polideportivo',
    ('leisure', 'swimming_pool'): 'piscina', ('leisure', 'marina'): 'puerto deportivo',
    ('tourism', 'museum'): 'museo', ('tourism', 'attraction'): 'lugar turístico', ('tourism', 'viewpoint'): 'mirador',
    ('tourism', 'hotel'): 'hotel', ('shop', 'mall'): 'centro comercial', ('shop', 'department_store'): 'centro comercial',
    ('natural', 'beach'): 'playa',
}
VIAS_SIN_NOMBRE_UTIL = {'proposed', 'construction', 'abandoned', 'raceway', 'bus_stop', 'platform', 'elevator'}
BONO_TIPO = {'municipio': 3.0, 'barrio': 2.5, 'interés': 2.0, 'lugar': 1.0, 'calle': 0.8}


def nombres(tags):
    """(nombre principal, [alias]) de unas etiquetas OSM."""
    nombre = tags.get('name') or tags.get('name:eu') or tags.get('name:es')
    alias = []
    for clave in ('name:eu', 'name:es', 'alt_name', 'short_name', 'official_name', 'loc_name'):
        for v in (tags.get(clave) or '').split(';'):
            if v.strip() and v.strip() != nombre:
                alias.append(v.strip())
    return nombre, alias


def limites_municipales(ruta_pbf, zona):
    """[(nombre, bbox, [anillos exteriores])] de los municipios (admin_level 8) que tocan la zona."""
    import osmium
    la0, la1, lo0, lo1 = zona
    salida = []
    procesador = osmium.FileProcessor(str(ruta_pbf)).with_areas(osmium.filter.TagFilter(('boundary', 'administrative')))
    for o in procesador:
        if not o.is_area():
            continue
        tags = {t.k: t.v for t in o.tags}
        if tags.get('admin_level') != '8' or not tags.get('name'):
            continue
        anillos = [[(n.lat, n.lon) for n in anillo] for anillo in o.outer_rings()]
        puntos = [x for a in anillos for x in a]
        if not puntos:
            continue
        caja = (min(x[0] for x in puntos), max(x[0] for x in puntos), min(x[1] for x in puntos), max(x[1] for x in puntos))
        if caja[1] < la0 or caja[0] > la1 or caja[3] < lo0 or caja[2] > lo1:
            continue
        salida.append((tags['name'].split(' / ')[0], caja, anillos))
    return salida


def dentro_de(lat, lon, anillo):
    """Punto en polígono (rayo horizontal)."""
    dentro = False
    j = len(anillo) - 1
    for i in range(len(anillo)):
        (ai, bi), (aj, bj) = anillo[i], anillo[j]
        if (bi > lon) != (bj > lon) and lat < (aj - ai) * (lon - bi) / (bj - bi) + ai:
            dentro = not dentro
        j = i
    return dentro


def municipio_de(lat, lon, limites):
    for nombre, (a0, a1, b0, b1), anillos in limites:
        if a0 <= lat <= a1 and b0 <= lon <= b1 and any(dentro_de(lat, lon, a) for a in anillos):
            return nombre
    return None


def construir(ruta_pbf, zona=ZONA_GIPUZKOA, avisar=print):
    """Lista de entradas {n, a, t, s, lat, lon, m} (nombre, alias, tipo, subtipo, coordenadas, municipio)."""
    import osmium
    la0, la1, lo0, lo1 = zona

    def dentro(lat, lon):
        return la0 <= lat <= la1 and lo0 <= lon <= lo1

    calles = defaultdict(list)                  # nombre -> [(lat, lon, alias)]
    entradas, pueblos = [], []
    filtro = osmium.filter.KeyFilter('highway', 'place', 'amenity', 'leisure', 'tourism', 'shop', 'natural')
    for o in osmium.FileProcessor(str(ruta_pbf), osmium.osm.NODE | osmium.osm.WAY).with_locations().with_filter(filtro):
        tags = {t.k: t.v for t in o.tags}
        nombre, alias = nombres(tags)
        if not nombre:
            continue
        if o.is_node():
            if not o.location.valid():
                continue
            lat, lon = o.location.lat, o.location.lon
        else:
            puntos = [(n.lat, n.lon) for n in o.nodes if n.location.valid()]
            if not puntos:
                continue
            lat, lon = puntos[len(puntos) // 2] if 'highway' in tags else (
                sum(p[0] for p in puntos) / len(puntos), sum(p[1] for p in puntos) / len(puntos))
        if not dentro(lat, lon):
            continue
        if o.is_node() and tags.get('place') in LUGARES:
            tipo = LUGARES[tags['place']]
            entradas.append({'n': nombre, 'a': alias, 't': tipo, 's': tags['place'], 'lat': lat, 'lon': lon})
            if tipo == 'municipio':
                pueblos.append((lat, lon, nombre.split(' / ')[0]))
            continue
        sub = next((INTERES[(k, tags[k])] for k in ('amenity', 'leisure', 'tourism', 'shop', 'natural')
                    if (k, tags.get(k)) in INTERES), None)
        if sub:
            entradas.append({'n': nombre, 'a': alias, 't': 'interés', 's': sub, 'lat': lat, 'lon': lon})
        elif o.is_way() and 'highway' in tags and tags['highway'] not in VIAS_SIN_NOMBRE_UTIL:
            calles[nombre].append((lat, lon, alias))
    # Calles: los tramos con el mismo nombre y cercanos forman una sola entrada
    for nombre, tramos in calles.items():
        restantes = list(tramos)
        while restantes:
            grupo = [restantes.pop()]
            i = 0
            while i < len(grupo):
                cerca = [t for t in restantes if distancia_m(*grupo[i][:2], *t[:2]) <= AGRUPAR_CALLE_M]
                for t in cerca:
                    restantes.remove(t)
                grupo.extend(cerca)
                i += 1
            lat = sum(t[0] for t in grupo) / len(grupo)
            lon = sum(t[1] for t in grupo) / len(grupo)
            # el tramo más cercano al centro (una calle curva no tiene su centro fuera de ella)
            lat, lon, alias = min(grupo, key=lambda t: (t[0] - lat) ** 2 + (t[1] - lon) ** 2)
            entradas.append({'n': nombre, 'a': alias, 't': 'calle', 's': 'calle', 'lat': lat, 'lon': lon})
    # Municipio de cada entrada: el término municipal que la contiene (límites de OSM); si no, el núcleo más cercano
    limites = limites_municipales(ruta_pbf, zona)
    for e in entradas:
        if e['t'] == 'municipio':
            e['m'] = e['n'].split(' / ')[0]
        else:
            e['m'] = municipio_de(e['lat'], e['lon'], limites)
            if not e['m'] and pueblos:
                cercano = min(pueblos, key=lambda p: (p[0] - e['lat']) ** 2 + ((p[1] - e['lon']) * 0.73) ** 2)
                e['m'] = cercano[2]
        e['lat'], e['lon'] = round(e['lat'], 6), round(e['lon'], 6)
    avisar(f'Límites municipales: {len(limites)}')
    avisar(f"Callejero: {sum(e['t'] == 'calle' for e in entradas)} calles, "
           f"{sum(e['t'] in ('municipio', 'barrio', 'lugar') for e in entradas)} municipios, barrios y lugares, "
           f"{sum(e['t'] == 'interés' for e in entradas)} lugares de interés")
    return {'version': VERSION, 'zona': list(zona), 'fuente': '© colaboradores de OpenStreetMap (ODbL)',
            'entradas': entradas}


def guardar(callejero, ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    with gzip.open(tmp, 'wt', encoding='utf-8') as f:
        json.dump(callejero, f, ensure_ascii=False, separators=(',', ':'))
    tmp.replace(ruta)


def cargar(ruta):
    with gzip.open(ruta, 'rt', encoding='utf-8') as f:
        c = json.load(f)
    for e in c['entradas']:                       # índice de búsqueda en memoria
        e['_n'] = normalizar(e['n'])
        e['_l'] = ' '.join(w for w in e['_n'].split() if w not in VACIAS)     # «La Concha» = «concha»
        e['_k'] = normalizar(' '.join([e['n'], *e['a'], e.get('m') or '', e['s']]))
        e['_c'] = e['_n'].replace(' ', '')
    return c


def descargar_extracto(carpeta, url=URL_EXTRACTO, avisar=print):
    """Descarga el extracto si no existe o tiene más de MAX_EDAD_DIAS. Devuelve su ruta."""
    ruta = Path(carpeta) / 'pais-vasco.osm.pbf'
    if ruta.exists() and time.time() - ruta.stat().st_mtime < MAX_EDAD_DIAS * 86400:
        return ruta
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    avisar(f'Descargando {url}…')
    req = urllib.request.Request(url, headers={'User-Agent': 'transporte-gipuzkoa/1.0 (planificador)'})
    with urllib.request.urlopen(req, timeout=600) as r, tmp.open('wb') as f:
        while True:
            bloque = r.read(1 << 20)
            if not bloque:
                break
            f.write(bloque)
    tmp.replace(ruta)
    return ruta


# ------------------------------------------------------------------------------------------ búsqueda
def buscar(callejero, texto, n=8):
    """Entradas que encajan con ``texto`` con su puntuación (escala comparable a ``paradas.buscar``)."""
    if not callejero:
        return []
    todos = terminos(texto)
    con_portal = any(w.isdigit() for w in todos)
    q = [w for w in todos if not w.isdigit()]                # «Easo 20»: el número de portal no está en OSM
    if not q:
        return []
    frase = ' '.join(q)
    compacto = frase.replace(' ', '')
    res = []
    for e in callejero['entradas']:
        palabras_n = e['_n'].split()
        palabras = e['_k'].split()
        puntos = 0.0
        for w in q:
            if w in palabras_n:
                puntos += 3
            elif any(x.startswith(w) for x in palabras_n):
                puntos += 2
            elif w in palabras:
                puntos += 1.5
            elif any(x.startswith(w) for x in palabras):
                puntos += 1
            else:
                puntos = None
                break
        if puntos is None:
            # «benta berri» = «Bentaberri»: sin espacios
            if len(compacto) >= 5 and e['_c'].startswith(compacto):
                puntos = 2.5 * len(q)
            else:
                continue
        if e['_n'] == frase or e['_l'] == frase or e['_c'] == compacto:
            puntos += 4
        elif e['_n'].startswith(frase) or e['_l'].startswith(frase):
            puntos += 1.5
        puntos += BONO_TIPO.get(e['t'], 0) + (2.5 if con_portal and e['t'] == 'calle' else 0)
        res.append((puntos, e))
    res.sort(key=lambda x: -x[0])
    vistos, salida = set(), []
    for puntos, e in res:
        clave = (e['_n'], e['t'], e.get('m'))
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append({'nombre': e['n'], 'municipio': e.get('m'), 'tipo': e['t'] if e['t'] != 'interés' else e['s'],
                       'lat': e['lat'], 'lon': e['lon'], 'puntos': round(puntos, 2),
                       'valor': f"{e['lat']:.6f},{e['lon']:.6f}"})
        if len(salida) == n:
            break
    return salida


def main():
    from ..comun.config import DATOS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--carpeta', type=Path, default=DATOS / 'callejero')
    ap.add_argument('--pbf', type=Path, help='extracto ya descargado')
    args = ap.parse_args()
    pbf = args.pbf or descargar_extracto(args.carpeta)
    inicio = time.monotonic()
    c = construir(pbf)
    guardar(c, args.carpeta / 'callejero.json.gz')
    print(f"{len(c['entradas'])} entradas en {time.monotonic() - inicio:.0f} s")
    return 0
