"""Paseos por la calle: red peatonal de Gipuzkoa (OpenStreetMap) y caminos a pie sobre ella (#255).

Hasta #255 todo paseo era la línea recta × ``RODEO`` (1,3). Fuera de la bahía de Pasaia eso acierta (mediana 1,00 del
tiempo real), pero cruzando agua no: de Pasai San Pedro a Pasai Donibane salían 9 min «a pie», cuando sin motora son
unos 7 km. Ahora los paseos se miden por la red peatonal del extracto semanal de Geofabrik (``osm.Extracto``), con
cálculo propio y sin servicios de terceros.

- **Qué es calle** (``transitable``): vías ``highway`` por las que se anda, sin autopistas ni autovías (salvo
  ``foot=yes``), sin ``foot=no`` ni ``access=private``/``no`` (salvo ``foot`` permitido). Puentes y pasos, como vías
  que son. Las motoras (``route=ferry``) no cuentan: no pasan de noche ni a cualquier hora.
- **Grafo compacto**: solo los nodos de las vías peatonales dentro de ``ZONA_GIPUZKOA``, en arrays (sin objetos por
  nodo). Los vértices son los cruces y los extremos; cada arista guarda su largo y apunta a sus nodos (para dibujar
  el camino). Solo la componente conexa mayor: un trozo aislado (un paseo privado mal etiquetado) daría paseos
  «imposibles» que sí lo son.
- **Consultas**: el punto se pega al nodo de calle más cercano (``PEGAR_MAX_M``; más lejos, no hay grafo para él y
  se usa la línea recta) y se busca con A* (de punto a punto) o Dijkstra acotado (de un punto a varias paradas).
- **Coste**: se construye una vez por semana, en el hilo del callejero, con el cerrojo común de las lecturas del
  extracto, y se guarda en disco (``guardar``/``cargar``); el planificador solo lo carga. Medido en la Raspberry con
  el extracto del 12/12/2026: 148.501 vértices y 195.119 aristas; construirlo, ~80 s de una CPU y 175–200 MB de pico;
  el fichero, 49 MB; cargarlo, 0,05 s y +85 MB de memoria; una consulta, 4–30 ms (82 min de San Pedro a Donibane:
  30 ms); pegar las 2.555 paradas y medir sus 28.524 transbordos, ~4 s una vez por grafo.

  python -m plataforma.planificador.pie CARPETA_O_PBF SALIDA     # construye y guarda el grafo
"""

from __future__ import annotations

import bisect
import heapq
import json
import math
import sys
import threading
import time
from array import array
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from ..red_multimodal.red import ZONA_GIPUZKOA

VERSION = 1                  # cambia con el formato o con la rejilla: el guardado de otra versión se rehace
ARCHIVO = f'calles-v{VERSION}.bin'
MAX_EDAD_DIAS = 7
CALLE = {'footway', 'path', 'pedestrian', 'steps', 'residential', 'living_street', 'service', 'unclassified',
         'tertiary', 'tertiary_link', 'secondary', 'secondary_link', 'primary', 'primary_link', 'track', 'cycleway',
         'corridor', 'road', 'bridleway', 'platform', 'elevator', 'crossing'}
SOLO_CON_PERMISO = {'motorway', 'motorway_link', 'trunk', 'trunk_link'}   # autopistas y autovías: solo con foot=yes
PERMITIDO = {'yes', 'designated', 'permissive', 'official'}
PROHIBIDO = {'no', 'private'}
PEGAR_MAX_M = 400            # más lejos de una calle (mar, monte sin caminos): no hay grafo para ese punto
CRUZAR_M = 40                # se entra también a las calles que pasan hasta 40 m más lejos que la más cercana
MAX_PEGADOS = 6
CELDA_LAT = 0.00125          # rejilla para pegar puntos: ~140 m × ~140 m
CELDA_LON = 0.00175
CELDA_M = 135                # lado mínimo de una celda en metros
ESCALA = 10_000_000          # grados en enteros de 32 bits (1 cm)
M_LAT = 111_195.0            # metros por grado (radio medio 6.371 km, como ``distancia_m``)
COS = math.cos(math.radians(43.15))
MAX_CABECERA = 50_000_000   # la cabecera (con las celdas) ocupa ~3 MB
MAX_PUNTOS = 40              # trazado simplificado: como mucho unas decenas de puntos
SIN_NODO = -1


def transitable(tags):
    """True si por esta vía se puede andar."""
    hw = tags.get('highway')
    foot = tags.get('foot')
    if foot in PROHIBIDO or tags.get('area') == 'yes' and hw not in ('pedestrian', 'footway'):
        return False
    if hw in SOLO_CON_PERMISO:
        return foot in PERMITIDO
    if hw not in CALLE:
        return False
    return not (tags.get('access') in PROHIBIDO and foot not in PERMITIDO)


def _metros(la1, lo1, la2, lo2):
    """Distancia en metros (equirrectangular con el coseno de Gipuzkoa: a esta escala, como ``distancia_m``)."""
    return math.hypot((la2 - la1) * M_LAT, (lo2 - lo1) * M_LAT * COS)


def _celda(lat, lon):
    return int(lat // CELDA_LAT) * 100_000 + int(lon // CELDA_LON)


# ------------------------------------------------------------------------------------------- construcción
def _ordenados_unicos(valores, trozo=500_000):
    """Los valores sin repetir y ordenados, en un array, sin una lista de millones de enteros de Python."""
    import heapq as hq
    trozos = [array('q', sorted(valores[i:i + trozo])) for i in range(0, len(valores), trozo)]
    salida, ultimo = array('q'), None
    for v in hq.merge(*trozos):
        if v != ultimo:
            salida.append(v)
            ultimo = v
    return salida


def construir_de_vias(vias, nodos, zona=ZONA_GIPUZKOA):
    """Grafo a partir de ``vias`` (iterable de listas de ids de nodo) y ``nodos(ids_ordenados)`` →
    iterable de (id, lat, lon). Separado de la lectura del extracto para probarlo con redes sintéticas."""
    refs, inicio = array('q'), array('l', [0])
    for lista in vias:
        if len(lista) >= 2:
            refs.extend(lista)
            inicio.append(len(refs))
    ids = _ordenados_unicos(refs)
    n = len(ids)
    lat, lon = array('i', [0]) * n, array('i', [0]) * n
    hay = bytearray(n)
    la0, la1, lo0, lo1 = zona
    for nid, la, lo in nodos(ids):
        if la0 <= la <= la1 and lo0 <= lo <= lo1:
            i = bisect.bisect_left(ids, nid)
            if i < n and ids[i] == nid:
                lat[i], lon[i], hay[i] = round(la * ESCALA), round(lo * ESCALA), 1
    pos = array('i', (bisect.bisect_left(ids, r) for r in refs))
    del refs, ids
    # vértices: nodos en dos vías (o dos veces en una), extremos y los de al lado de un hueco (nodo fuera de la zona)
    usos = bytearray(n)
    for k in range(len(inicio) - 1):
        a, b = inicio[k], inicio[k + 1]
        for p in range(a, b):
            i = pos[p]
            if not hay[i]:
                continue
            borde = p == a or p == b - 1 or not hay[pos[p - 1]] or not hay[pos[p + 1]]
            usos[i] = 2 if borde else min(2, usos[i] + 1)
    vertice = array('i', [SIN_NODO]) * n
    vnodo = array('i')
    for i in range(n):
        if usos[i] >= 2:
            vertice[i] = len(vnodo)
            vnodo.append(i)
    # aristas: tramos de vía entre dos vértices seguidos
    e_u, e_v, e_a, e_b, e_m = array('i'), array('i'), array('i'), array('i'), array('f')
    for k in range(len(inicio) - 1):
        a, b = inicio[k], inicio[k + 1]
        desde, largo = None, 0.0
        for p in range(a, b):
            i = pos[p]
            if not hay[i]:
                desde = None
                continue
            if desde is not None:
                j = pos[p - 1]
                largo += _metros(lat[j] / ESCALA, lon[j] / ESCALA, lat[i] / ESCALA, lon[i] / ESCALA)
            if vertice[i] != SIN_NODO:
                if desde is not None and p > desde:
                    e_u.append(vertice[pos[desde]])
                    e_v.append(vertice[i])
                    e_a.append(desde)
                    e_b.append(p)
                    e_m.append(largo)
                desde, largo = p, 0.0
    del usos, inicio
    return _compactar(lat, lon, pos, vnodo, e_u, e_v, e_a, e_b, e_m)


def _compactar(lat, lon, pos, vnodo, e_u, e_v, e_a, e_b, e_m):
    """Se queda con la componente conexa mayor y monta la lista de adyacencia y la rejilla."""
    nv = len(vnodo)
    # componentes con unión-búsqueda (sin listas por vértice)
    padre = array('i', range(nv))

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x
    for k in range(len(e_u)):
        ru, rv = raiz(e_u[k]), raiz(e_v[k])
        if ru != rv:
            padre[ru] = rv
    tam = {}
    for x in range(nv):
        r = raiz(x)
        tam[r] = tam.get(r, 0) + 1
    mayor = max(tam, key=tam.get) if tam else -1
    del tam
    dentro = bytearray(raiz(x) == mayor for x in range(nv))
    nuevo = array('i', [SIN_NODO]) * nv
    vn = array('i')
    for x in range(nv):
        if dentro[x]:
            nuevo[x] = len(vn)
            vn.append(vnodo[x])
    aristas = [k for k in range(len(e_u)) if dentro[e_u[k]]]
    a_u = array('i', (nuevo[e_u[k]] for k in aristas))
    a_v = array('i', (nuevo[e_v[k]] for k in aristas))
    a_a = array('i', (e_a[k] for k in aristas))
    a_b = array('i', (e_b[k] for k in aristas))
    a_m = array('f', (e_m[k] for k in aristas))
    del aristas
    # adyacencia (CSR): cab[v]..cab[v+1] en ady (índice de arista; el sentido se sabe por a_u/a_v)
    grado = array('i', [0]) * (len(vn) + 1)
    for k in range(len(a_u)):
        grado[a_u[k] + 1] += 1
        grado[a_v[k] + 1] += 1
    for v in range(len(vn)):
        grado[v + 1] += grado[v]
    cab = array('i', grado)
    lleno = array('i', grado)
    ady = array('i', [0]) * (2 * len(a_u))
    for k in range(len(a_u)):
        for v in (a_u[k], a_v[k]):
            ady[lleno[v]] = k
            lleno[v] += 1
    del grado, lleno
    return Grafo(lat, lon, pos, vn, a_u, a_v, a_a, a_b, a_m, cab, ady)


def leer_pbf(ruta_pbf, zona=ZONA_GIPUZKOA):
    """Grafo peatonal del extracto: primero las vías, luego solo sus nodos (sin la caché de ubicaciones)."""
    import osmium

    def vias():
        for w in (osmium.FileProcessor(str(ruta_pbf), osmium.osm.WAY)
                  .with_filter(osmium.filter.KeyFilter('highway'))):
            if transitable(dict(w.tags)):
                yield [nd.ref for nd in w.nodes]

    def nodos(_ids):
        la0, la1, lo0, lo1 = zona
        for nd in osmium.FileProcessor(str(ruta_pbf), osmium.osm.NODE):
            loc = nd.location
            if loc.valid():
                la, lo = loc.lat, loc.lon
                if la0 <= la <= la1 and lo0 <= lo <= lo1:
                    yield nd.id, la, lo
    return construir_de_vias(vias(), nodos, zona)


# ------------------------------------------------------------------------------------------- el grafo
CAMPOS = (('lat', 'i'), ('lon', 'i'), ('pos', 'i'), ('vnodo', 'i'), ('a_u', 'i'), ('a_v', 'i'), ('a_a', 'i'),
          ('a_b', 'i'), ('a_m', 'f'), ('cab', 'i'), ('ady', 'i'), ('celda_pos', 'i'))


class Grafo:
    """Red peatonal compacta. ``pos``: nodos de cada vía seguidos (índices en ``lat``/``lon``); la arista k va de
    ``pos[a_a[k]]`` a ``pos[a_b[k]]`` (vértices ``a_u[k]`` y ``a_v[k]``) y mide ``a_m[k]`` metros."""

    def __init__(self, lat, lon, pos, vnodo, a_u, a_v, a_a, a_b, a_m, cab, ady, celda_pos=None, celdas=None,
                 info=None):
        self.lat, self.lon, self.pos, self.vnodo = lat, lon, pos, vnodo
        self.a_u, self.a_v, self.a_a, self.a_b, self.a_m = a_u, a_v, a_a, a_b, a_m
        self.cab, self.ady = cab, ady
        self.info = info or {}
        if celda_pos is None:
            celda_pos, celdas = self._rejilla()
        self.celda_pos, self.celdas = celda_pos, celdas
        self.cerrojo = threading.Lock()
        self._pegados = OrderedDict()       # (lat, lon) -> punto pegado (las paradas se repiten en cada consulta)

    def _rejilla(self):
        """Posiciones de las aristas agrupadas por celda (orden por cuenta: sin listas de millones de enteros)."""
        cuenta = {}
        for k in range(len(self.a_a)):
            for p in range(self.a_a[k], self.a_b[k] + 1):
                c = self._celda_de(p)
                cuenta[c] = cuenta.get(c, 0) + 1
        celdas, total = {}, 0
        for c in sorted(cuenta):
            celdas[c] = [total, total]
            total += cuenta[c]
        celda_pos = array('i', [0]) * total
        for k in range(len(self.a_a)):
            for p in range(self.a_a[k], self.a_b[k] + 1):
                c = celdas[self._celda_de(p)]
                celda_pos[c[1]] = p
                c[1] += 1
        return celda_pos, {c: (a, b) for c, (a, b) in celdas.items()}

    def _celda_de(self, p):
        i = self.pos[p]
        return _celda(self.lat[i] / ESCALA, self.lon[i] / ESCALA)

    def _coord(self, p):
        i = self.pos[p]
        return self.lat[i] / ESCALA, self.lon[i] / ESCALA

    def _vcoord(self, v):
        i = self.vnodo[v]
        return self.lat[i] / ESCALA, self.lon[i] / ESCALA

    @property
    def vertices(self):
        return len(self.vnodo)

    @property
    def aristas(self):
        return len(self.a_u)

    def bytes(self):
        return sum(getattr(self, c).itemsize * len(getattr(self, c)) for c, _t in CAMPOS)

    # ---------------------------------------------------------------------------------------- pegar puntos
    def pegar(self, lat, lon):
        """Dónde se entra a la calle desde un punto: [(arista, metros desde su vértice u, metros hasta su vértice v,
        metros del punto a la calle, posición)], la más cercana primero; vacía si no hay calle a ``PEGAR_MAX_M``.

        Además de la calle más cercana, las que pasan a menos de ``CRUZAR_M`` más: en una avenida con dos calzadas o
        aceras dibujadas aparte se cruza donde uno está, no en el cruce siguiente (Madrid 3 → Amara Berri salía de
        36 m a 426 m). El agua de la bahía o del Urumea es más ancha que eso."""
        clave = (round(lat, 6), round(lon, 6))
        with self.cerrojo:
            if clave in self._pegados:
                self._pegados.move_to_end(clave)
                return self._pegados[clave]
        res = self._pegar(lat, lon)
        with self.cerrojo:
            self._pegados[clave] = res
            if len(self._pegados) > 20_000:
                self._pegados.popitem(last=False)
        return res

    def _pegar(self, lat, lon):
        ci, cj = int(lat // CELDA_LAT), int(lon // CELDA_LON)
        L, Lo = lat * ESCALA, lon * ESCALA
        ky, kx = M_LAT / ESCALA, M_LAT * COS / ESCALA      # metros por unidad entera de latitud y de longitud
        lat_a, lon_a, pos, celda_pos = self.lat, self.lon, self.pos, self.celda_pos
        cerca, candidatos, hechas = math.inf, [], set()
        for anillo in range(1, 4):                       # 3×3 celdas (al menos 140 m alrededor), 5×5, 7×7
            for di in range(-anillo, anillo + 1):
                for dj in range(-anillo, anillo + 1):
                    c = (ci + di) * 100_000 + cj + dj
                    if c in hechas:
                        continue
                    hechas.add(c)
                    rango = self.celdas.get(c)
                    if rango is None:
                        continue
                    for q in range(rango[0], rango[1]):
                        p = celda_pos[q]
                        i = pos[p]
                        d = math.hypot((lat_a[i] - L) * ky, (lon_a[i] - Lo) * kx)
                        if d <= cerca + CRUZAR_M and d <= PEGAR_MAX_M:
                            candidatos.append((d, p))
                            if d < cerca:
                                cerca = d
            if cerca + CRUZAR_M <= anillo * CELDA_M:     # nada más cerca fuera de lo ya mirado
                break
        if not candidatos:
            return []
        por_arista = {}                                  # arista -> (metros, posición) del nodo más cercano
        for d, p in candidatos:
            if d <= cerca + CRUZAR_M:
                for k in self._aristas_de(p):
                    if d < por_arista.get(k, (math.inf,))[0]:
                        por_arista[k] = (d, p)
        elegidas = sorted((d, k, p) for k, (d, p) in por_arista.items())[:MAX_PEGADOS]
        salida = []
        for d, k, p in elegidas:
            hasta = 0.0
            for q in range(self.a_a[k], p):
                hasta += _metros(*self._coord(q), *self._coord(q + 1))
            hasta = min(hasta, self.a_m[k])
            salida.append((k, hasta, self.a_m[k] - hasta, d, p))
        return salida

    def _aristas_de(self, p):
        """Aristas que contienen la posición ``p`` (dos si es el vértice entre dos aristas seguidas de una vía)."""
        k = bisect.bisect_right(self.a_a, p) - 1
        salida = []
        if k >= 0 and self.a_a[k] <= p <= self.a_b[k]:
            salida.append(k)
        if k >= 1 and self.a_b[k - 1] == p:
            salida.append(k - 1)
        return salida

    # ---------------------------------------------------------------------------------------- búsquedas
    def _salidas(self, pegados):
        """[(vértice, metros, índice del pegado)] para entrar (o salir) de la calle por cada pegado."""
        return [(v, off + m, n) for n, (k, du, dv, off, _p) in enumerate(pegados)
                for v, m in ((self.a_u[k], du), (self.a_v[k], dv))]

    def _expandir(self, v, g, dist, previo, heap, h):
        for q in range(self.cab[v], self.cab[v + 1]):
            k = self.ady[q]
            w = self.a_v[k] if self.a_u[k] == v else self.a_u[k]
            nd = g + self.a_m[k]
            if nd < dist.get(w, math.inf):
                dist[w] = nd
                previo[w] = (v, k)
                heapq.heappush(heap, (nd + h(w), nd, w))

    @staticmethod
    def _misma_arista(po, pd):
        """(metros, i, j) del mejor paseo a lo largo de una misma arista entre los pegados ``po[i]`` y ``pd[j]``."""
        mejor = (math.inf, None, None)
        for i, a in enumerate(po):
            for j, b in enumerate(pd):
                if a[0] == b[0]:
                    m = a[3] + abs(a[1] - b[1]) + b[3]
                    if m < mejor[0]:
                        mejor = (m, i, j)
        return mejor

    def _inicio(self, po, h):
        dist, previo, heap = {}, {}, []
        for v, g, n in self._salidas(po):
            if g < dist.get(v, math.inf):
                dist[v], previo[v] = g, ('inicio', n)
                heapq.heappush(heap, (g + h(v), g, v))
        return dist, previo, heap

    def camino(self, lat_o, lon_o, lat_d, lon_d, max_m=math.inf):
        """(metros, [(lat, lon), …]) del paseo más corto por la calle, None si no hay calle cerca de alguno de los dos
        puntos, y (math.inf, None) si no se llega en ``max_m`` metros."""
        po, pd = self.pegar(lat_o, lon_o), self.pegar(lat_d, lon_d)
        if not po or not pd:
            return None
        mejor, i_o, j_d = self._misma_arista(po, pd)
        por = 'misma' if i_o is not None else None
        destinos = {}
        for v, extra, n in self._salidas(pd):
            if extra < destinos.get(v, (math.inf,))[0]:
                destinos[v] = (extra, n)

        def h(v):
            la, lo = self._vcoord(v)
            return 0.999 * _metros(la, lo, lat_d, lon_d)
        dist, previo, heap = self._inicio(po, h)
        hechos = set()
        while heap:
            f, g, v = heapq.heappop(heap)
            if f >= mejor or f > max_m:
                break
            if v in hechos or g > dist[v]:
                continue
            hechos.add(v)
            if v in destinos and g + destinos[v][0] < mejor:
                mejor, por = g + destinos[v][0], v
            self._expandir(v, g, dist, previo, heap, h)
        if mejor > max_m or por is None:
            return math.inf, None
        if por == 'misma':
            a, b = po[i_o][4], pd[j_d][4]
            medio = [self._coord(p) for p in range(min(a, b), max(a, b) + 1)]
            if a > b:
                medio.reverse()
            return mejor, self._unir([(lat_o, lon_o), *medio, (lat_d, lon_d)])
        return mejor, self._trazar(po, pd[destinos[por][1]], por, previo, (lat_o, lon_o), (lat_d, lon_d))

    def a_paradas(self, lat, lon, paradas, max_m):
        """({índice: metros por la calle}, {índices sin calle cerca}) de ``lat, lon`` a las ``paradas`` ({índice:
        (lat, lon)}): solo salen las que se alcanzan en ``max_m``. None si no hay calle cerca del punto."""
        po = self.pegar(lat, lon)
        if not po:
            return None
        objetivo = {}                                   # vértice -> [(parada, metros del vértice a la parada)]
        salida, sin_calle = {}, set()
        for idx, (la, lo) in paradas.items():
            pp = self.pegar(la, lo)
            if not pp:
                sin_calle.add(idx)
                continue
            m = self._misma_arista(po, pp)[0]
            if m < math.inf:
                salida[idx] = m
            for v, extra, _n in self._salidas(pp):
                objetivo.setdefault(v, []).append((idx, extra))
        pendientes = set(objetivo)
        dist, previo, heap = self._inicio(po, lambda _w: 0.0)
        hechos = set()
        while heap and pendientes:
            _f, g, v = heapq.heappop(heap)
            if g > max_m:
                break
            if v in hechos or g > dist[v]:
                continue
            hechos.add(v)
            pendientes.discard(v)
            for idx, extra in objetivo.get(v, ()):
                if g + extra < salida.get(idx, math.inf):
                    salida[idx] = g + extra
            self._expandir(v, g, dist, previo, heap, lambda _w: 0.0)
        return {i: m for i, m in salida.items() if m <= max_m}, sin_calle

    def _trazar(self, po, pd, por, previo, origen, destino):
        """Puntos del paseo: el origen, la calle (por los nodos de cada arista) y el destino."""
        tramos = [self._parte(pd[0], por, pd[4])]       # del vértice de llegada al punto pegado del destino
        v = por
        while previo[v][0] != 'inicio':
            u, k = previo[v]
            tramos.append(self._arista(k, u))
            v = u
        k, _du, _dv, _off, p_o = po[previo[v][1]]
        primero = self._parte(k, v, p_o)
        primero.reverse()                               # del punto pegado del origen al primer vértice
        tramos.append(primero)
        puntos = [origen]
        for t in reversed(tramos):
            puntos += t
        return self._unir(puntos + [destino])

    @staticmethod
    def _unir(puntos):
        salida = []
        for c in puntos:
            if not salida or c != salida[-1]:
                salida.append(c)
        return salida

    def _arista(self, k, desde):
        """Nodos de la arista ``k`` empezando por su vértice ``desde``."""
        puntos = [self._coord(p) for p in range(self.a_a[k], self.a_b[k] + 1)]
        return puntos if self.a_u[k] == desde else puntos[::-1]

    def _parte(self, k, v, p):
        """Nodos de la arista ``k`` desde su vértice ``v`` hasta la posición ``p``."""
        if self.a_u[k] == v:
            return [self._coord(q) for q in range(self.a_a[k], p + 1)]
        return [self._coord(q) for q in range(self.a_b[k], p - 1, -1)]

    # ---------------------------------------------------------------------------------------- disco
    def guardar(self, ruta):
        """Cabecera JSON en una línea y los arrays seguidos; se escribe en un temporal y se renombra."""
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_name(ruta.name + '.tmp')
        celdas = [[c, a, b] for c, (a, b) in self.celdas.items()]
        cab = {'version': VERSION, 'info': self.info, 'celdas': celdas,
               'campos': [[c, t, len(getattr(self, c))] for c, t in CAMPOS]}
        try:
            with open(tmp, 'wb') as f:
                f.write(json.dumps(cab).encode() + b'\n')
                for c, _t in CAMPOS:
                    getattr(self, c).tofile(f)
            tmp.replace(ruta)
        finally:
            tmp.unlink(missing_ok=True)            # disco lleno o corte: no quedan 49 MB a medias

    @classmethod
    def cargar(cls, ruta):
        """El grafo guardado, comprobado (``validar``): un fichero truncado, con basura o incoherente da
        ``GrafoInvalido`` y no llega a usarse (un índice fuera de rango daría un error en cada consulta)."""
        try:
            with open(ruta, 'rb') as f:
                cab = json.loads(f.readline(MAX_CABECERA))
                if not isinstance(cab, dict) or cab.get('version') != VERSION:
                    raise GrafoInvalido(f"versión {cab.get('version') if isinstance(cab, dict) else '?'}, "
                                        f"se espera {VERSION}")
                campos = [tuple(x[:2]) for x in cab['campos']]
                if campos != list(CAMPOS):
                    raise GrafoInvalido(f'campos {campos}')
                arrays = {}
                for c, t, n in cab['campos']:
                    a = array(t)
                    a.fromfile(f, n)               # EOFError si el fichero está truncado
                    arrays[c] = a
                if f.read(1):
                    raise GrafoInvalido('sobran datos al final')
            celdas = {int(c): (int(a), int(b)) for c, a, b in cab['celdas']}
            validar(arrays, celdas)
        except GrafoInvalido:
            raise
        except (ValueError, TypeError, KeyError, IndexError, EOFError, OverflowError) as exc:
            raise GrafoInvalido(f'{type(exc).__name__}: {exc}') from exc
        celda_pos = arrays.pop('celda_pos')
        return cls(**arrays, celda_pos=celda_pos, celdas=celdas, info=cab.get('info'))


class GrafoInvalido(ValueError):
    """El fichero de calles no se puede usar (truncado, basura o índices incoherentes)."""


def validar(a, celdas):
    """Comprueba longitudes y rangos de índices de los arrays del grafo (``GrafoInvalido`` si algo no cuadra)."""
    def mal(texto):
        raise GrafoInvalido(texto)

    def dentro(nombre, limite):
        x = a[nombre]
        if x and (min(x) < 0 or max(x) >= limite):
            mal(f'{nombre} fuera de rango (0..{limite - 1})')
    n_nodos, nv, ne = len(a['lat']), len(a['vnodo']), len(a['a_u'])
    if len(a['lon']) != n_nodos:
        mal('lat y lon de distinto largo')
    if any(len(a[c]) != ne for c in ('a_v', 'a_a', 'a_b', 'a_m')):
        mal('aristas de distinto largo')
    if len(a['cab']) != nv + 1 or len(a['ady']) != 2 * ne:
        mal('adyacencia de largo incoherente')
    cab = a['cab']
    if cab[0] != 0 or cab[-1] != len(a['ady']) or any(cab[i] > cab[i + 1] for i in range(nv)):
        mal('cabeceras de adyacencia incoherentes')
    dentro('a_u', nv)
    dentro('a_v', nv)
    dentro('ady', ne)
    dentro('vnodo', n_nodos)
    dentro('pos', n_nodos)
    dentro('a_a', len(a['pos']))
    dentro('a_b', len(a['pos']))
    dentro('celda_pos', len(a['pos']))
    if any(x > y for x, y in zip(a['a_a'], a['a_b'])) or any(not m >= 0 for m in a['a_m']):
        mal('aristas incoherentes')
    if any(not 0 <= i <= j <= len(a['celda_pos']) for i, j in celdas.values()):
        mal('celdas fuera de rango')


def simplificar(puntos, maximo=MAX_PUNTOS):
    """Douglas-Peucker con tolerancia creciente hasta quedarse en ``maximo`` puntos o menos (siempre los extremos)."""
    if len(puntos) <= 2:
        return list(puntos)
    tol = 3.0
    while True:
        res = _dp(puntos, tol)
        if len(res) <= maximo:
            return res
        tol *= 1.6


def _dp(puntos, tol):
    guardar = bytearray(len(puntos))
    guardar[0] = guardar[-1] = 1
    pila = [(0, len(puntos) - 1)]
    while pila:
        a, b = pila.pop()
        (la_a, lo_a), (la_b, lo_b) = puntos[a], puntos[b]
        ax, ay, bx, by = lo_a * M_LAT * COS, la_a * M_LAT, lo_b * M_LAT * COS, la_b * M_LAT
        dx, dy = bx - ax, by - ay
        largo2 = dx * dx + dy * dy
        peor, k = -1.0, -1
        for i in range(a + 1, b):
            px, py = puntos[i][1] * M_LAT * COS, puntos[i][0] * M_LAT
            if largo2 == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / largo2))
                d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > peor:
                peor, k = d, i
        if peor > tol:
            guardar[k] = 1
            pila += [(a, k), (k, b)]
    return [p for p, g in zip(puntos, guardar) if g]


def redondear(puntos):
    """[[lat, lon], …] a 5 decimales (~1 m), sin puntos repetidos seguidos."""
    salida = []
    for la, lo in puntos:
        c = [round(la, 5), round(lo, 5)]
        if not salida or salida[-1] != c:
            salida.append(c)
    return salida


HERMANAS_M = 60            # andenes o paradas de un mismo lugar a menos de esto comparten acceso a pie


def hermanas(paradas, sep_max=HERMANAS_M):
    """{id: [(otra, metros)]} entre paradas del mismo ``lugar`` a menos de ``sep_max`` m (andenes Q1/Q2 de una estación,
    las dos aceras de una parada). Cada andén puede quedar pegado a una vía distinta de OSM (un ``highway=platform`` al
    que solo se entra por un extremo): Morlans → Amara sentido Irun salía por 1,4 km y el otro andén, a 290 m, por
    555 m. Al medir, cada parada vale lo que la mejor de sus hermanas más lo que las separa (como hasta ahora en recta)."""
    por_lugar = {}
    for pid, p in paradas.items():
        if p.get('lugar'):
            por_lugar.setdefault(p['lugar'], []).append(pid)
    salida = {}
    for ids in por_lugar.values():
        if len(ids) < 2 or len(ids) > 200:
            continue
        for a in ids:
            pa = paradas[a]
            for b in ids:
                if a != b:
                    sep = _metros(pa['lat'], pa['lon'], paradas[b]['lat'], paradas[b]['lon'])
                    if sep <= sep_max:
                        salida.setdefault(a, []).append((b, sep))
    return salida


TRANSBORDO_MIN_M = 50       # transbordos más cortos no cruzan agua (el Urumea tiene ~70 m)
TRANSBORDO_TOPE_M = 800     # 400 m (``red.RADIO_M``) × 1,3 × 1,25 + 150: más es un rodeo que ya no se propone


class Calles:
    """El grafo de calles que usan los planificadores (o None mientras no hay): lo cambia el hilo que lo construye
    sin rehacer los ``Planificador`` ya creados. ``transbordos``: {(parada, otra): metros por la calle, o ``inf`` si
    no se llega en ``TRANSBORDO_TOPE_M``}, medidos en segundo plano (``medir_transbordos``) y que cada
    ``Planificador`` aplica al construirse."""

    def __init__(self, grafo=None):
        self.grafo = grafo
        self.error = None
        self.transbordos = {}

    def medir_transbordos(self, red, parar=None):
        """Mide por la calle los transbordos de ``red`` que falten (una búsqueda acotada por parada). Devuelve cuántos
        ha medido."""
        g = self.grafo
        if g is None:
            return 0
        paradas, nuevos = red['paradas'], 0
        medidos = dict(self.transbordos)
        hnas = hermanas(paradas)
        for a, lista in red.get('transbordos', {}).items():
            if parar is not None and parar.is_set():
                break
            faltan = [b for b, _s, m in lista if m >= TRANSBORDO_MIN_M and b in paradas and (a, b) not in medidos]
            if a not in paradas or not faltan:
                continue
            # de la parada o de sus hermanas, a cada parada o a sus hermanas: lo mejor más lo que las separa
            destinos = {x for b in faltan for x in [b] + [h for h, _m in hnas.get(b, ())]}
            mejor, juzgadas = {}, set()
            for origen, sep_o in [(a, 0.0)] + hnas.get(a, []):
                po = paradas[origen]
                res = g.a_paradas(po['lat'], po['lon'], {x: (paradas[x]['lat'], paradas[x]['lon']) for x in destinos},
                                  TRANSBORDO_TOPE_M)
                if res is None:
                    continue
                reales, sin_calle = res
                for b in faltan:
                    for x, sep_d in [(b, 0.0)] + hnas.get(b, []):
                        if x not in sin_calle:
                            juzgadas.add(b)
                            mejor[b] = min(mejor.get(b, math.inf), sep_o + reales.get(x, math.inf) + sep_d)
            for b in juzgadas:
                medidos[(a, b)] = mejor[b] if mejor[b] <= TRANSBORDO_TOPE_M else math.inf
                nuevos += 1
        if g is self.grafo:
            self.transbordos = medidos          # de una vez: un Planificador no ve la mitad
        return nuevos


def construir_y_guardar(ruta_pbf, ruta, avisar=print):
    from . import osm
    t0, c0 = time.monotonic(), time.process_time()
    grafo = leer_pbf(ruta_pbf)
    grafo.info = {'generado_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'datos_osm_utc': osm.fecha_datos(ruta_pbf), 'vertices': grafo.vertices, 'aristas': grafo.aristas}
    grafo.guardar(ruta)
    avisar(f'Calles: {grafo.vertices} vértices, {grafo.aristas} aristas, {grafo.bytes() / 1e6:.0f} MB, '
           f'{time.monotonic() - t0:.0f} s ({time.process_time() - c0:.0f} s de CPU)')
    return grafo


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    construir_y_guardar(Path(argv[0]), Path(argv[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
