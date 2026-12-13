"""Callejero de Gipuzkoa a partir de OpenStreetMap: calles, barrios, municipios y lugares de interés.

El buscador de paradas solo conoce los nombres de las paradas. Para poder ir «a Benta Berri», «a la calle Easo 20»
o «al Hospital Donostia» hace falta un callejero. Se construye con el extracto de Euskadi de
Geofabrik (OpenStreetMap, licencia ODbL: © colaboradores de OpenStreetMap), se rehace cada semana y vive en la
Raspberry: las
búsquedas de los usuarios no salen a ningún servicio externo.

Desde #241 usa el mismo extracto que las capas de vías y bidegorris (``planificador.osm.Extracto``: una descarga a
la semana, con md5 y el cerrojo común ``osm.UNA_A_LA_VEZ``) y lo lee igual que ellas, sin la caché de ubicaciones de
pyosmium: los nodos con nombre, las vías con nombre y los límites municipales por separado y luego, en una sola
pasada, solo los nodos que hacen falta (``leer``). Medido en la Raspberry con el extracto del 12/12/2026: pico
de 382 MB → 231 MB y el mismo resultado salvo dos entradas de un enclave de Zarautz en Aia, que ahora salen en
Zarautz (antes no se miraban los anillos interiores de los límites).

  python -m plataforma callejero                 # descarga el extracto (si hay uno nuevo) y construye el callejero
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ..planificador import osm
from .paradas import VACIAS, normalizar, terminos
from .red import ZONA_GIPUZKOA, distancia_m

VERSION = 2                         # 2: templos (catedral del Buen Pastor, #235); uno anterior se rehace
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
    ('natural', 'beach'): 'playa', ('amenity', 'place_of_worship'): 'iglesia',
}
TEMPLOS = {'cathedral': 'catedral', 'basilica': 'basílica'}   # building=… de un place_of_worship
# Templos importantes aunque OSM los marque building=church (Arantzazu, Loiola, Dorleta), por el nombre; con
# wikidata o heritage, «templo» sin la rebaja de las iglesias (#235).
PALABRAS_TEMPLO = (('katedral', 'catedral'), ('catedral', 'catedral'), ('basilika', 'basílica'),
                   ('basilica', 'basílica'), ('santutegi', 'santuario'), ('santuario', 'santuario'))
VIAS_SIN_NOMBRE_UTIL = {'proposed', 'construction', 'abandoned', 'raceway', 'bus_stop', 'platform', 'elevator'}
BONO_TIPO = {'municipio': 3.0, 'barrio': 2.5, 'interés': 2.0, 'lugar': 1.0, 'calle': 0.8}
# Templos, en lugar del +2 de los lugares de interés (#235; medido con 23 búsquedas sobre el callejero real):
# - iglesias y ermitas corrientes (~500, muchas con nombre de santo): −2, por debajo de una calle (+0,8); con el +2,
#   «San Juan» echaba de la lista al hospital San Juan de Dios;
# - con wikidata o heritage (~190, casi todas parroquias): 0; con el +2, «Andre Mari» daba 5 iglesias de 8;
# - catedrales, basílicas y santuarios (Buen Pastor, Loiola, Arantzazu, Dorleta): +2,5, como un barrio.
BONO_SUBTIPO = {'iglesia': -2.0, 'templo': 0.0, 'catedral': 2.5, 'basílica': 2.5, 'santuario': 2.5}


def nombres(tags):
    """(nombre principal, [alias]) de unas etiquetas OSM."""
    nombre = tags.get('name') or tags.get('name:eu') or tags.get('name:es')
    alias = []
    for clave in ('name:eu', 'name:es', 'alt_name', 'short_name', 'official_name', 'loc_name'):
        for v in (tags.get(clave) or '').split(';'):
            if v.strip() and v.strip() != nombre:
                alias.append(v.strip())
    return nombre, alias


def tipo_de_templo(tags):
    """Subtipo de un place_of_worship: catedral, basílica o santuario, «templo» si es notable (wikidata o heritage)
    y si no, «iglesia» (las ~500 iglesias y ermitas restantes, que llevan una rebaja)."""
    if tags.get('building') in TEMPLOS:
        return TEMPLOS[tags['building']]
    texto = normalizar(' '.join(tags.get(k) or '' for k in NOMBRES))
    for palabra, tipo in PALABRAS_TEMPLO:
        if palabra in texto:
            return tipo
    return 'templo' if tags.get('wikidata') or tags.get('heritage') else 'iglesia'


def es_municipio(tags):
    return tags.get('boundary') == 'administrative' and tags.get('admin_level') == '8' and bool(tags.get('name'))


def limites_municipales(relaciones, nodos_via, sitio, zona):
    """[(nombre, bbox, [anillos])] de los municipios (admin_level 8) que tocan la zona.

    Anillos exteriores e interiores juntos (``municipio_de`` cuenta par/impar): en OSM los papeles no siempre cuadran
    con la geometría y el ensamblado de pyosmium los recalculaba. ``relaciones``: [(etiquetas, [vías])]; ``nodos_via``: {vía: [nodos]}; ``sitio``: {nodo: (lat, lon)}."""
    la0, la1, lo0, lo1 = zona
    salida = []
    for tags, vias in relaciones:
        anillos = osm.anillos([[sitio[n] for n in nodos_via.get(w, []) if n in sitio] for w in vias])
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
        # par/impar sobre todos los anillos: un enclave de otro término (Ataun dentro de Zaldibia) queda fuera
        if a0 <= lat <= a1 and b0 <= lon <= b1 and sum(dentro_de(lat, lon, a) for a in anillos) % 2:
            return nombre
    return None


CLAVES = ('highway', 'place', 'amenity', 'leisure', 'tourism', 'shop', 'natural')
NOMBRES = ('name', 'name:eu', 'name:es', 'alt_name', 'short_name', 'official_name', 'loc_name')
UTILES = set(CLAVES + NOMBRES + ('building', 'wikidata', 'heritage'))   # solo se guardan estas etiquetas: hay ~135.000 objetos con nombre


def _utiles(tags):
    return {k: v for k, v in tags if k in UTILES}


def leer(ruta_pbf):
    """(nodos, vías, límites) del extracto con lo que necesita el callejero, sin caché de ubicaciones.

    - nodos con nombre y alguna de ``CLAVES``: [(etiquetas, lat, lon)];
    - vías con nombre y alguna de ``CLAVES``: [(etiquetas, (lat, lon))], en su nodo central si es una calle (lo que
      se busca es un punto de la calle) o en la media de sus nodos si no;
    - límites municipales: los argumentos de ``limites_municipales`` salvo la zona.
    Todo en el orden del fichero, como lo daba antes ``FileProcessor``: el orden decide los empates de la búsqueda."""
    import osmium
    nodos = [(tags, n.location.lat, n.location.lon)
             for n in osmium.FileProcessor(str(ruta_pbf), osmium.osm.NODE).with_filter(osmium.filter.KeyFilter(*CLAVES))
             if nombres(tags := _utiles(n.tags))[0] and n.location.valid()]
    vias = []                                   # (etiquetas, ids de los nodos que hacen falta)
    for w in osmium.FileProcessor(str(ruta_pbf), osmium.osm.WAY).with_filter(osmium.filter.KeyFilter(*CLAVES)):
        tags = _utiles(w.tags)
        if not nombres(tags)[0]:
            continue
        refs = [n.ref for n in w.nodes]
        vias.append((tags, refs[len(refs) // 2:len(refs) // 2 + 1] if 'highway' in tags else refs))
    rels = osm.relaciones(ruta_pbf, es_municipio)
    # Templos dibujados como relación (la basílica de Loiola): en la media de los nodos de sus vías exteriores (#235)
    templos = [(tags, [m.ref for m in r.members if m.type == 'w' and m.role in ('outer', '')])
               for r in osmium.FileProcessor(str(ruta_pbf), osmium.osm.RELATION)
               .with_filter(osmium.filter.KeyFilter('amenity'))
               if (tags := _utiles(r.tags)).get('amenity') == 'place_of_worship' and nombres(tags)[0]]
    nodos_via = osm.nodos_de_vias(ruta_pbf, {w for _t, ws in rels + templos for w in ws})
    sitio = osm.ubicaciones(ruta_pbf, {r for _t, refs in vias for r in refs} | {n for ns in nodos_via.values() for n in ns})
    vias += [(tags, [n for w in ws for n in nodos_via.get(w, [])]) for tags, ws in templos]
    puntos = []
    for tags, refs in vias:
        ps = [sitio[r] for r in refs if r in sitio]
        if ps:
            puntos.append((tags, (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))))
    return nodos, puntos, (rels, nodos_via, sitio)


def construir(ruta_pbf, zona=ZONA_GIPUZKOA, avisar=print):
    """Lista de entradas {n, a, t, s, lat, lon, m} (nombre, alias, tipo, subtipo, coordenadas, municipio)."""
    la0, la1, lo0, lo1 = zona

    def dentro(lat, lon):
        return la0 <= lat <= la1 and lo0 <= lon <= lo1

    calles = defaultdict(list)                  # nombre -> [(lat, lon, alias)]
    entradas, pueblos = [], []
    nodos, vias, limites = leer(ruta_pbf)
    for es_nodo, tags, lat, lon in [(True, t, a, b) for t, a, b in nodos] + [(False, t, a, b) for t, (a, b) in vias]:
        nombre, alias = nombres(tags)
        if not dentro(lat, lon):
            continue
        if es_nodo and tags.get('place') in LUGARES:
            tipo = LUGARES[tags['place']]
            entradas.append({'n': nombre, 'a': alias, 't': tipo, 's': tags['place'], 'lat': lat, 'lon': lon})
            if tipo == 'municipio':
                pueblos.append((lat, lon, nombre.split(' / ')[0]))
            continue
        sub = next((INTERES[(k, tags[k])] for k in ('amenity', 'leisure', 'tourism', 'shop', 'natural')
                    if (k, tags.get(k)) in INTERES), None)
        if sub == 'iglesia':
            sub = tipo_de_templo(tags)
        if sub:
            entradas.append({'n': nombre, 'a': alias, 't': 'interés', 's': sub, 'lat': lat, 'lon': lon})
        elif not es_nodo and 'highway' in tags and tags['highway'] not in VIAS_SIN_NOMBRE_UTIL:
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
    limites = limites_municipales(*limites, zona)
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
            'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'datos_osm_utc': osm.fecha_datos(ruta_pbf), 'entradas': entradas}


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
        puntos += BONO_SUBTIPO.get(e['s'], BONO_TIPO.get(e['t'], 0)) + (2.5 if con_portal and e['t'] == 'calle' else 0)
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
    if args.pbf:
        pbf = args.pbf
    else:
        with osm.UNA_A_LA_VEZ:
            pbf = osm.Extracto(DATOS / 'osm').asegurar()
    inicio = time.monotonic()
    c = construir(pbf)
    guardar(c, args.carpeta / 'callejero.json.gz')
    print(f"{len(c['entradas'])} entradas en {time.monotonic() - inicio:.0f} s")
    return 0
