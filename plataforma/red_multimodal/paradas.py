"""Paradas con nombre claro, municipio y «lugares», más un buscador en euskera y castellano.

Cada operador nombra sus paradas a su manera:

- Lurraldebus y varios urbanos: «Municipio - Lugar 12, detalle», a veces con «Parean» (enfrente) o el sentido
  («(arrasaterantz)», «Hondarribirantz»).
- Urbanos de un solo municipio (Dbus, Eibar, Zarautz…): solo el lugar, el municipio va implícito.
- Euskotren: «Lugar-Municipio» («Amara-Donostia»).
- Renfe: el nombre de la estación («Gros», «Tolosa-Centro»).

Aquí cada parada recibe ``nombre`` (limpio), ``municipio`` y ``lugar``. Un **lugar** agrupa las paradas que una
persona considera el mismo sitio: las dos aceras de «Boulevard», los andenes de una estación, o la estación de Renfe
que comparten Cercanías y Media Distancia. Es lo que se busca y se muestra.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter, defaultdict

RADIO_LUGAR_M = 350
MUNICIPIO_DEL_OPERADOR = {'dbus': 'Donostia', 'arrasate': 'Arrasate', 'eibar': 'Eibar', 'errenteria': 'Errenteria',
                          'hernaniko-hiribusa': 'Hernani', 'oiartzun': 'Oiartzun', 'lurraldebus-tolosa': 'Tolosa',
                          'zarauzko-hiribusa': 'Zarautz', 'irunbus': 'Irun', 'onati': 'Oñati',
                          'muittu-manttangorri-lasarte': 'Lasarte-Oria'}
OPERADOR_NOMBRE = {'dbus': 'Dbus', 'renfe-cercanias': 'Renfe Cercanías', 'renfe-media': 'Renfe', 'euskotren': 'Euskotren',
                   'irunbus': 'Irunbus', 'errenteria': 'Errenteria', 'zarauzko-hiribusa': 'Zarautz',
                   'hernaniko-hiribusa': 'Hernani', 'arrasate': 'Arrasate', 'eibar': 'Eibar', 'oiartzun': 'Oiartzun',
                   'onati': 'Oñati', 'muittu-manttangorri-lasarte': 'Lasarte-Oria'}
# Castellano (y variantes) -> forma que aparece en los nombres de parada (casi siempre en euskera)
SINONIMOS = {
    'estacion': 'geltokia', 'parada': '', 'calle': 'kalea', 'avenida': 'hiribidea', 'av': 'hiribidea',
    'paseo': 'pasealekua', 'barrio': 'auzoa', 'hospital': 'ospitalea', 'universidad': 'unibertsitatea',
    'ambulatorio': 'anbulategia', 'polideportivo': 'kiroldegia', 'ayuntamiento': 'udaletxea', 'iglesia': 'eliza',
    'puerto': 'portua', 'playa': 'hondartza', 'puente': 'zubia', 'rotonda': 'biribilgunea', 'colegio': 'ikastetxea',
    'instituto': 'institutoa', 'poligono': 'industrialdea', 'cementerio': 'hilerria', 'mercado': 'merkatua',
    'san sebastian': 'donostia', 'donosti': 'donostia', 'renteria': 'errenteria', 'pasajes': 'pasaia',
    'fuenterrabia': 'hondarribia', 'mondragon': 'arrasate', 'onate': 'onati', 'vergara': 'bergara',
    'azcoitia': 'azkoitia', 'villabona': 'billabona', 'guetaria': 'getaria', 'zumaya': 'zumaia', 'motrico': 'mutriku',
    'lezo': 'lezo', 'rentería': 'errenteria', 'hernani': 'hernani', 'lasarte': 'lasarte', 'irún': 'irun',
    'topo': 'euskotren', 'cercanias': 'renfe', 'tren': 'tren',
}
VACIAS = {'de', 'del', 'la', 'el', 'los', 'las', 'y', 'a', 'en', 'parean'}
PALABRAS_ESTACION = {'geltokia', 'renfe', 'euskotren', 'tren'}


def normalizar(texto):
    t = unicodedata.normalize('NFD', (texto or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9ñ]+', ' ', t.replace('ñ', 'n')).strip()


def capitalizar(texto):
    """'lasarte-oria' -> 'Lasarte-Oria'; respeta lo que ya viene con mayúsculas."""
    return re.sub(r'(^|[\s\-/(])([a-záéíóúñ])', lambda m: m.group(1) + m.group(2).upper(), texto)


def limpiar(nombre):
    n = re.sub(r'\s+', ' ', (nombre or '').strip())
    n = re.sub(r'\s*-\s*$', '', n)
    return n


def prefijo_municipio(nombre):
    """('Hernani', 'Urbieta Kalea') para «Hernani - Urbieta Kalea»; None si no tiene ese formato."""
    n = limpiar(nombre)
    m = re.match(r'^([A-Za-zÁÉÍÓÚÑáéíóúñ][A-Za-zÁÉÍÓÚÑáéíóúñ\-\. ]{1,24}?)\s*-\s+(.+)$', n)
    return (capitalizar(m.group(1).strip().lower()), m.group(2).strip()) if m else None


def municipios_conocidos(paradas):
    """Municipios fiables: los prefijos de Lurraldebus y los de los urbanos (para no confundir «Ibaeta - …»)."""
    conocidos = set(MUNICIPIO_DEL_OPERADOR.values())
    for p in paradas.values():
        if p['operador'].startswith('lurraldebus') or p['operador'] in ('onati', 'muittu-manttangorri-lasarte', 'irunbus'):
            r = prefijo_municipio(p.get('nombre_original', p['nombre']))
            if r:
                conocidos.add(r[0])
    return {normalizar(m): m for m in conocidos}


def separar(nombre, operador, modos, conocidos):
    """(nombre_limpio, municipio o None) según el estilo de cada operador."""
    n = limpiar(nombre)
    fijo = MUNICIPIO_DEL_OPERADOR.get(operador)
    if operador == 'euskotren' or set(modos) & {'tren', 'metro'}:
        if normalizar(n) in conocidos:                       # «Errenteria», «Lasarte-Oria»: la estación del municipio
            return n, conocidos[normalizar(n)]
        m = re.match(r'^(.+)-([^-]+)$', n)                   # «Amara-Donostia»
        if operador == 'euskotren' and m and normalizar(m.group(2)) in conocidos:
            return m.group(1).strip(), conocidos[normalizar(m.group(2))]
        return n, None
    r = prefijo_municipio(n)
    if r and normalizar(r[0]) in conocidos and (not fijo or normalizar(r[0]) == normalizar(fijo)):
        return r[1], conocidos[normalizar(r[0])]
    return n, fijo


def base(nombre):
    """Lo que identifica el sitio, sin números, detalles tras coma, «Parean» ni sentido: para agrupar en lugares."""
    b = nombre.split(',')[0]
    b = re.sub(r'\([^)]*\)', ' ', b)
    b = re.sub(r'\b\w+rantz\b', ' ', b, flags=re.IGNORECASE)          # Hondarribirantz, arrasaterantz…
    b = re.sub(r'\b(parean|bis)\b', ' ', b, flags=re.IGNORECASE)
    b = re.sub(r'\b\d+[a-z]?\b', ' ', b)
    return normalizar(b)


def distancia_m(a, b):
    p = math.pi / 180
    h = (math.sin((b[0] - a[0]) * p / 2) ** 2
         + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2)
    return 12742000 * math.asin(math.sqrt(h))


def anotar(red):
    """Añade ``nombre`` limpio, ``nombre_original``, ``municipio`` y ``lugar`` a cada parada y crea ``red['lugares']``."""
    paradas = red['paradas']
    for p in paradas.values():
        p.setdefault('nombre_original', p['nombre'])
    conocidos = municipios_conocidos(paradas)
    for p in paradas.values():
        nombre, municipio = separar(p['nombre_original'], p['operador'], p['modos'], conocidos)
        p.update(nombre=nombre, municipio=municipio)
    red['municipios'] = sorted(conocidos.values())
    # Paradas sin servicio hoy (#520): mismo nombre y municipio que tendrían, pero sin lugar (no son del buscador)
    fuera = red.get('paradas_sin_servicio') or {}
    for p in fuera.values():
        p.setdefault('nombre_original', p['nombre'])
        nombre, municipio = separar(p['nombre_original'], p['operador'], p['modos'], conocidos)
        p.update(nombre=nombre, municipio=municipio)
    # Municipio de las estaciones y paradas sin él: el de la parada con municipio más cercana (≤ 1,5 km)
    conocidas = [(p['lat'], p['lon'], p['municipio']) for p in (*paradas.values(), *fuera.values()) if p['municipio']]
    for p in (*paradas.values(), *fuera.values()):
        if not p['municipio'] and conocidas:
            d, m = min((distancia_m((p['lat'], p['lon']), (la, lo)), m) for la, lo, m in conocidas)
            p['municipio'] = m if d <= 1500 else None
    # Lugares: mismo municipio y mismo nombre base, a menos de RADIO_LUGAR_M (enlace simple)
    grupos = defaultdict(list)
    for pid, p in paradas.items():
        clave = (normalizar(p['municipio'] or ''), base(p['nombre']) or normalizar(p['nombre']),
                 'tren' if set(p['modos']) & {'tren', 'metro'} else 'bus')
        grupos[clave].append(pid)
    lugares = {}
    for (mun, b, tipo), ids in grupos.items():
        grupos_cerca = agrupar_cerca(ids, paradas)
        for cluster in grupos_cerca:
            lid = id_lugar(mun, b, tipo, min(cluster) if len(grupos_cerca) > 1 else '')
            if lid in lugares:                                       # colisión de 40 bits: casi imposible
                lid = id_lugar(mun, b, tipo, min(cluster), largo=40)
            nombres = Counter(paradas[i]['nombre'] for i in cluster)
            # Nombre del lugar: el nombre base con mayúsculas tal y como aparece en las paradas
            nombre = nombre_de_lugar(nombres, tipo)
            ps = [paradas[i] for i in cluster]
            lugares[lid] = {
                'nombre': nombre, 'municipio': ps[0]['municipio'], 'tipo': 'estación' if tipo == 'tren' else 'parada',
                'lat': sum(p['lat'] for p in ps) / len(ps), 'lon': sum(p['lon'] for p in ps) / len(ps),
                'paradas': sorted(cluster), 'operadores': sorted({p['operador'] for p in ps}),
                'modos': sorted({m for p in ps for m in p['modos']})}
            for i in cluster:
                paradas[i]['lugar'] = lid
    # Importancia: número de patrones (líneas y sentidos) que pasan por el lugar
    patrones_por_parada = Counter(pid for pat in red['patrones'] for pid in set(pat['paradas']))
    for l in lugares.values():
        l['importancia'] = sum(patrones_por_parada[p] for p in l['paradas'])
        l['buscar'] = normalizar(' '.join([l['nombre'], l['municipio'] or '', ' '.join(l['modos']),
                                           ' '.join(OPERADOR_NOMBRE.get(o, o) for o in l['operadores']),
                                           'geltokia' if l['tipo'] == 'estación' else '',
                                           ' '.join({paradas[p]['nombre'] for p in l['paradas']})]))
    red['lugares'] = lugares
    return red


def id_lugar(municipio, base_nombre, tipo, ancla='', largo=10):
    """Id estable de un lugar: depende de lo que lo identifica (municipio, nombre base, bus o tren y, si hay varios
    grupos con ese nombre, su parada de id más bajo), no de su posición en la red del día. Así el buscador (red de
    hoy) y ``planificar`` (red del día pedido) hablan del mismo sitio (#210). «L» + ``largo`` cifras hexadecimales."""
    clave = '\x1f'.join((municipio, base_nombre, tipo, ancla))
    return 'L' + hashlib.sha1(clave.encode('utf-8'), usedforsecurity=False).hexdigest()[:largo]


def agrupar_cerca(ids, paradas):
    restantes = list(ids)
    grupos = []
    while restantes:
        grupo = [restantes.pop()]
        i = 0
        while i < len(grupo):
            a = paradas[grupo[i]]
            cerca = [b for b in restantes
                     if distancia_m((a['lat'], a['lon']), (paradas[b]['lat'], paradas[b]['lon'])) <= RADIO_LUGAR_M]
            for b in cerca:
                restantes.remove(b)
            grupo.extend(cerca)
            i += 1
        grupos.append(grupo)
    return grupos


def nombre_de_lugar(nombres, tipo):
    """El nombre más repetido; si varían solo en el número («Boulevard 9», «Boulevard 17»), sin el número."""
    mas = nombres.most_common(1)[0][0]
    if tipo == 'tren' or len(nombres) == 1:
        return mas
    corto = re.sub(r'\s+\d+[a-z]?\b.*$', '', mas.split(',')[0]).strip()
    return corto or mas


def etiqueta(red, pid):
    """«Askatasunaren Hiribidea 28 · Donostia» para mostrar una parada en un itinerario."""
    p = red['paradas'].get(pid)
    if not p:
        return pid
    n = p['nombre']
    if set(p['modos']) & {'tren', 'metro'}:
        n = f"{n} (estación {OPERADOR_NOMBRE.get(p['operador'], p['operador'])})"
    if p.get('municipio') and normalizar(p['municipio']) not in normalizar(n):
        n += f" · {p['municipio']}"
    return n


# ------------------------------------------------------------------------------------------ buscador
def terminos(texto):
    t = normalizar(texto)
    for es, eu in sorted(SINONIMOS.items(), key=lambda x: -len(x[0])):
        t = re.sub(rf'\b{normalizar(es)}\b', eu, t)
    return [w for w in t.split() if w and w not in VACIAS]


def buscar(red, texto, n=8):
    """Lugares que mejor encajan con ``texto``, ordenados. Todas las palabras deben aparecer (al menos como inicio
    de una palabra); puntúa más el nombre exacto, las estaciones si se piden y los lugares con más líneas."""
    q = terminos(texto)
    if not q:
        return []
    pide_estacion = bool(set(q) & PALABRAS_ESTACION)
    frase = ' '.join(w for w in q if w not in PALABRAS_ESTACION)
    municipios = {normalizar(m) for m in red.get('municipios', [])}
    es_municipio = frase in municipios                      # «Tolosa»: el municipio, no la parada de Donostia
    resultados = []
    for lid, l in red['lugares'].items():
        palabras = l['buscar'].split()
        nombre = normalizar(l['nombre'])
        nombre_palabras = nombre.split()
        puntos = 0.0
        for w in q:
            if w in nombre_palabras:
                puntos += 3
            elif any(x.startswith(w) for x in nombre_palabras):
                puntos += 2
            elif w in palabras:
                puntos += 1.5
            elif any(x.startswith(w) for x in palabras):
                puntos += 1
            else:
                puntos = None
                break
        if puntos is None:
            compacto = frase.replace(' ', '')
            if len(compacto) >= 5 and nombre.replace(' ', '').startswith(compacto):
                puntos = 2.5 * len(q)                         # «benta berri» = «Bentaberri»
            else:
                continue
        en_el_municipio = es_municipio and normalizar(l['municipio'] or '') == frase
        if frase and nombre == frase and (en_el_municipio or not es_municipio):
            puntos += 4                       # «Hondarribia»: el municipio, no la parada así llamada en Arrasate
        elif frase and nombre.startswith(frase) and not es_municipio:
            puntos += 1.5
        if pide_estacion and l['tipo'] == 'estación':
            puntos += 3
        if en_el_municipio:
            puntos += 6 + (2 if l['tipo'] == 'estación' else 0)
        puntos += 0.6 * math.log1p(l['importancia'])
        resultados.append((puntos, lid))
    resultados.sort(key=lambda x: -x[0])
    return [dict(red['lugares'][lid], id=lid, puntos=round(p, 2)) for p, lid in resultados[:n]]
