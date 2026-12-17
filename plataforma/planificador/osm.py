"""Extracto semanal de OpenStreetMap (Geofabrik) para las capas del mapa: vías de tren y bidegorris.

Hasta #226 las capas se pedían a Overpass, pero overpass-api.de vetó la IP pública y las otras instancias fallaban: la
capa de vías se quedó en la del 7/12, sin el túnel Lugaritz–Bentaberri–Kontxa. Ahora, una vez por semana, se descarga
el extracto público del País Vasco de Geofabrik (~70 MB, sin cuenta ni coste; decisión del director del 13/12/2026) y
se sacan en local, con pyosmium (ya lo usa el callejero), las mismas etiquetas que pedían las consultas de Overpass.

- **Descarga** (``Extracto``): solo de ``download.geofabrik.de`` por https (una redirección a otro sitio se rechaza),
  con el md5 que publica Geofabrik, un tamaño máximo y ``INTENTOS`` intentos con espera creciente. Se escribe en un
  temporal de su carpeta y se renombra solo si el md5 cuadra: nunca queda un extracto a medias. Si el md5 publicado es
  el del extracto que ya hay, no se vuelve a bajar.
- **Lectura** (``vias_osm``): las vías que pide un filtro, con la geometría de sus nodos, en el mismo formato que
  devolvía Overpass con ``out tags geom`` (así los conversores de cada capa no cambian). Se leen primero las vías y
  luego solo los nodos que usan, sin la caché de ubicaciones de todo el extracto: corre dentro del planificador
  (límite de 1 GiB, ~340 MB en uso) y esa caché sumaba 290–390 MB de pico. Coste medido en la Raspberry con el
  extracto del 12/12/2026: ~33 s de una CPU por capa y 100–150 MB de pico (con la capa ya hecha). Una capa a
  la vez (``UNA_A_LA_VEZ``).

**Operación.** El extracto vive en ``datos/osm/`` del planificador (``pais-vasco.osm.pbf``, ~70 MB, y su ``.md5``) y
se guarda entre semanas para no volver a bajarlo. Lo comparten las capas y el callejero (``Servicio.extracto``, #241).
Lo pide la primera capa que tenga más de ``DIAS`` días al servir una petición (en segundo plano: mientras, se sirve
la capa que haya) o el callejero en su revisión de cada 6 h. Cada capa lleva ``generado_utc`` y
``datos_osm_utc`` (fecha de los datos del extracto), y ``/api/v1/estado`` las da en ``osm`` con su ``ultimo_error``
(vías, bidegorris y callejero): si alguna pasa de 9 días, no se está renovando.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..comun.identidad import USER_AGENT

URL_EXTRACTO = 'https://download.geofabrik.de/europe/spain/pais-vasco/pais-vasco-latest.osm.pbf'
SERVIDOR = 'download.geofabrik.de'
ARCHIVO = 'pais-vasco.osm.pbf'
DIAS = 7                                  # Geofabrik lo rehace a diario; las capas, cada semana
MAX_BYTES = 300_000_000                   # hoy ~70 MB: más es una respuesta que no es el extracto
INTENTOS = 3
ESPERAS_S = (60, 300)                     # entre intentos de una misma descarga
TIMEOUT_S = 120                           # por lectura de bloque, no la descarga entera
UNA_A_LA_VEZ = threading.Lock()           # descarga + lectura de una capa: sin dos lecturas de pyosmium a la vez


class ExtractoNoDisponible(Exception):
    """No se pudo bajar un extracto válido (y no hay uno reciente)."""


def _de_geofabrik(url):
    p = urlsplit(url)
    return p.scheme == 'https' and p.hostname == SERVIDOR


class _SoloGeofabrik(HTTPRedirectHandler):
    """Sigue las redirecciones de Geofabrik («latest» → fichero del día) y rechaza las que salen de su servidor."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _de_geofabrik(newurl):
            raise ExtractoNoDisponible(f'Redirección fuera de {SERVIDOR}: {newurl}')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = build_opener(_SoloGeofabrik)


def abrir(url, timeout=TIMEOUT_S):
    if not _de_geofabrik(url):
        raise ExtractoNoDisponible(f'Solo se descarga de {SERVIDOR}: {url}')
    # Solo https a Geofabrik (comprobado arriba y en cada redirección)
    return _opener.open(Request(url, headers={'User-Agent': USER_AGENT}), timeout=timeout)  # nosec B310


def md5_de(ruta):
    h = hashlib.md5(usedforsecurity=False)
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1 << 20), b''):
            h.update(bloque)
    return h.hexdigest()


class Extracto:
    """El extracto del País Vasco en ``carpeta`` (su caché: no escribe en ningún otro sitio)."""

    def __init__(self, carpeta, url=URL_EXTRACTO, abrir=abrir, reloj=time.time, dormir=time.sleep,
                 max_bytes=MAX_BYTES):
        self.carpeta = Path(carpeta)
        self.ruta = self.carpeta / ARCHIVO
        self.url, self.abrir, self.reloj, self.dormir, self.max_bytes = url, abrir, reloj, dormir, max_bytes
        self.cerrojo = threading.Lock()

    def reciente(self):
        return self.ruta.exists() and self.reloj() - self.ruta.stat().st_mtime < DIAS * 86400

    def asegurar(self):
        """Ruta de un extracto de menos de ``DIAS`` días, descargándolo si hace falta. Si no: ExtractoNoDisponible."""
        with self.cerrojo:
            if self.reciente():
                return self.ruta
            ultimo = None
            for intento in range(INTENTOS):
                if intento:
                    self.dormir(ESPERAS_S[min(intento, len(ESPERAS_S)) - 1])
                try:
                    self._descargar()
                    return self.ruta
                except Exception as e:      # noqa: BLE001 - red, md5, tamaño: se reintenta y al final se avisa
                    ultimo = e
            raise ExtractoNoDisponible(f'{INTENTOS} intentos sin extracto válido: {ultimo}') from ultimo

    def _md5_publicado(self):
        with self.abrir(self.url + '.md5') as r:
            texto = r.read(4096).decode('ascii', 'replace')
        m = re.match(r'\s*([0-9a-f]{32})\b', texto)
        if not m:
            raise ValueError('md5 publicado ilegible')
        return m.group(1)

    def _descargar(self):
        esperado = self._md5_publicado()
        sello = self.ruta.with_name(ARCHIVO + '.md5')
        if self.ruta.exists() and sello.exists() and sello.read_text().strip() == esperado:
            os.utime(self.ruta)               # Geofabrik no lo ha cambiado: el que hay vale otra semana
            return
        self.carpeta.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_name(ARCHIVO + '.tmp')
        try:
            with self.abrir(self.url) as r:
                if not _de_geofabrik(r.geturl()):
                    raise ExtractoNoDisponible(f'Respuesta fuera de {SERVIDOR}: {r.geturl()}')
                anunciado = int(r.headers.get('Content-Length') or 0)
                if anunciado > self.max_bytes:
                    raise ValueError(f'Extracto demasiado grande: {anunciado} bytes')
                h, total = hashlib.md5(usedforsecurity=False), 0
                with open(tmp, 'wb') as f:
                    for bloque in iter(lambda: r.read(1 << 20), b''):
                        total += len(bloque)
                        if total > self.max_bytes:
                            raise ValueError(f'Extracto demasiado grande: más de {self.max_bytes} bytes')
                        h.update(bloque)
                        f.write(bloque)
            if h.hexdigest() != esperado:
                raise ValueError(f'md5 {h.hexdigest()} distinto del publicado {esperado}')
            os.replace(tmp, self.ruta)
            sello.write_text(esperado + '\n')
        finally:
            tmp.unlink(missing_ok=True)


def fecha_datos(ruta_pbf):
    """Instante de los datos de OSM del extracto (cabecera del PBF), o None si no lo trae (no impide la capa)."""
    import osmium
    try:
        lector = osmium.io.Reader(str(ruta_pbf), osmium.osm.NOTHING)
    except Exception:                       # noqa: BLE001 - sin fecha la capa sigue valiendo
        return None
    try:
        return lector.header().get('osmosis_replication_timestamp') or None
    except Exception:                       # noqa: BLE001
        return None
    finally:
        lector.close()


def ubicaciones(ruta_pbf, ids):
    """{id de nodo: (lat, lon)} solo de los nodos pedidos.

    Memoria: solo esos nodos. Ni la caché de ubicaciones de pyosmium (+150 MB de índice y ~120 MB de lectura para los
    9 millones de nodos del extracto: 290–390 MB de pico) ni ``osmium.filter.IdFilter`` (con ids de hasta 14.000
    millones reserva un conjunto denso: 1,3 GB medidos) caben en el planificador (1 GiB, ~340 MB en uso). A cambio,
    recorrer los nodos en Python tarda ~30 s en la Raspberry, una vez por capa y semana, en segundo plano."""
    import osmium
    sitio = {}
    if not ids:
        return sitio
    for n in osmium.FileProcessor(str(ruta_pbf), osmium.osm.NODE):
        if n.id in ids and n.location.valid():
            sitio[n.id] = (n.location.lat, n.location.lon)
            if len(sitio) == len(ids):
                break
    return sitio


def relaciones(ruta_pbf, quiere, papeles=('outer', 'inner', '')):
    """[(etiquetas, [ids de vía])] de las relaciones con ``admin_level`` cuyas etiquetas acepta ``quiere``; solo las
    vías miembro con uno de esos ``papeles``."""
    import osmium
    return [(tags, [m.ref for m in r.members if m.type == 'w' and m.role in papeles])
            for r in (osmium.FileProcessor(str(ruta_pbf), osmium.osm.RELATION)
                      .with_filter(osmium.filter.KeyFilter('admin_level')))
            if quiere(tags := dict(r.tags))]


def nodos_de_vias(ruta_pbf, ids):
    """{id de vía: [ids de nodo]} de las vías pedidas."""
    import osmium
    if not ids:
        return {}
    # Sin IdFilter: con los 1.828 tramos de los límites municipales su conjunto denso subía el pico a 411 MB (#241).
    # Recorrer el millón de vías en Python mirando solo el id: ~3 s.
    ids = set(ids)
    return {w.id: [n.ref for n in w.nodes] for w in osmium.FileProcessor(str(ruta_pbf), osmium.osm.WAY) if w.id in ids}


def _limite(ruta_pbf, quiere):
    """{id de vía: [ids de nodo]} de las vías de las relaciones (límites) cuyas etiquetas acepta ``quiere``."""
    return nodos_de_vias(ruta_pbf, {w for _tags, vias in relaciones(ruta_pbf, quiere) for w in vias})


def vias_osm(ruta_pbf, etiquetas, quiere, limite=None):
    """{'elements': [...]} con las vías cuyas etiquetas acepta ``quiere(tags)``, como ``out tags geom`` de Overpass.

    ``etiquetas``: pares (clave, valor) de los que la vía debe tener alguno; es un filtro previo en C++ para no pasar
    a Python el millón de vías del extracto. Se leen las vías y luego solo sus nodos (``ubicaciones``); los que
    faltan en el extracto (vías que cruzan su borde) se saltan. Con ``limite`` (etiquetas de una relación, p. ej. el
    límite de Gipuzkoa) se añade ``'limite'``: sus anillos [(lat, lon), …], exteriores e interiores, con los nodos
    leídos en la misma pasada (sin el ensamblado de áreas de pyosmium, que guarda la ubicación de todos los nodos)."""
    import osmium
    vias = []
    procesador = (osmium.FileProcessor(str(ruta_pbf), osmium.osm.WAY)
                  .with_filter(osmium.filter.TagFilter(*etiquetas)))
    for w in procesador:
        tags = dict(w.tags)
        if quiere(tags):
            vias.append((w.id, tags, [n.ref for n in w.nodes]))
    bordes = _limite(ruta_pbf, limite) if limite else {}
    ids = {r for _i, _t, refs in vias for r in refs} | {n for refs in bordes.values() for n in refs}
    sitio = ubicaciones(ruta_pbf, ids)
    salida = {'elements': [{'type': 'way', 'id': i, 'tags': tags,
                            'geometry': [{'lat': sitio[r][0], 'lon': sitio[r][1]} for r in refs if r in sitio]}
                           for i, tags, refs in vias]}
    if limite:
        salida['limite'] = anillos([[sitio[n] for n in refs if n in sitio] for refs in bordes.values()])
    return salida


def anillos(tramos):
    """Une tramos [(lat, lon), …] que comparten extremos en anillos cerrados; descarta lo que no cierra.

    Los tramos van en el orden de los miembros de la relación, que en OSM suele ser el del contorno: se sigue con el
    primero que encaja, pero antes con uno que cierre el anillo. Así dos términos que se tocan en un punto (Ataun y
    Zaldibia, donde se juntan cuatro tramos) no se mezclan en un anillo que se cruza (#241)."""
    pendientes = [list(t) for t in tramos if len(t) >= 2]
    salida = []
    while pendientes:
        anillo = pendientes.pop(0)
        while anillo[0] != anillo[-1]:
            fin, ini = anillo[-1], anillo[0]
            unen = [(k, t) for k, t in enumerate(pendientes) if fin in (t[0], t[-1])]
            if not unen:
                break                         # no cierra: límite recortado por el extracto
            k, t = next(((k, t) for k, t in unen if ini in (t[0], t[-1])), unen[0])
            anillo += t[1:] if t[0] == fin else t[-2::-1]
            del pendientes[k]
        if anillo[0] == anillo[-1] and len(anillo) >= 4:
            salida.append(anillo)
    return salida


class Dentro:
    """Punto en un polígono (con agujeros), rápido para miles de puntos: aristas agrupadas por franjas de latitud."""

    FRANJAS = 512

    def __init__(self, anillos):
        aristas = []                        # exteriores e interiores juntos: la regla par/impar hace los agujeros
        for anillo in anillos:
            aristas += [(anillo[i - 1], anillo[i]) for i in range(len(anillo))]
        lats = [p[0] for a in aristas for p in a]
        self.vacio = not aristas
        if self.vacio:
            return
        self.la0, self.la1 = min(lats), max(lats)
        self.lo0, self.lo1 = min(p[1] for a in aristas for p in a), max(p[1] for a in aristas for p in a)
        self.paso = (self.la1 - self.la0) / self.FRANJAS or 1.0
        self.franjas = [[] for _ in range(self.FRANJAS + 1)]
        for a, b in aristas:
            i0, i1 = sorted((self._franja(a[0]), self._franja(b[0])))
            for i in range(i0, i1 + 1):
                self.franjas[i].append((a, b))

    def _franja(self, lat):
        return min(self.FRANJAS, max(0, int((lat - self.la0) / self.paso)))

    def __call__(self, lat, lon):
        if self.vacio or not (self.la0 <= lat <= self.la1 and self.lo0 <= lon <= self.lo1):
            return False
        dentro = False                      # rayo hacia el este; par/impar cuenta también los agujeros
        for (a_lat, a_lon), (b_lat, b_lon) in self.franjas[self._franja(lat)]:
            if (a_lat > lat) != (b_lat > lat) and lon < (b_lon - a_lon) * (lat - a_lat) / (b_lat - a_lat) + a_lon:
                dentro = not dentro
        return dentro
