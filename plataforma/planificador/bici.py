"""Bici: estaciones de dBizi en tiempo real y bidegorris de Gipuzkoa.

- **dBizi** (bicis públicas de Donostia, sistema PBSC) publica GBFS 2: ``station_information`` (nombre, sitio,
  capacidad) y ``station_status`` (bicis libres por tipo y anclajes libres, refrescado cada ~20 s). Se combinan en
  una lista compacta; el estado se guarda en memoria ``TTL_ESTADO_S`` para no consultar a PBSC con cada visita. Si
  PBSC falla, se sirve el último estado bueno mientras tenga menos de ``MAX_VIEJO_S`` (marcado con su hora).
- **Bidegorris**: OpenStreetMap (vías ciclistas segregadas y sendas con bici señalizada) dentro del límite de
  Gipuzkoa, sacados del extracto semanal de Geofabrik (``osm``; hasta #226, de Overpass). El fondo del mapa los trae
  solo desde el zoom 13; esta capa se ve a cualquier zoom. Se regenera cada ``DIAS_BIDEGORRIS`` días en segundo plano
  y, si falla, se conserva la anterior y no se reintenta hasta pasadas ``ESPERA_FALLO_S``. La red de la
  Diputación (Gipuzkoa Irekia) no sirve: 7 rutas interurbanas en GPX de 2021 y sin descarga pública.

Alquilar no se puede desde aquí: la tarjeta de la estación enlaza a la app de dBizi (PBSC).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from ..comun.identidad import USER_AGENT
from . import osm

GBFS = 'https://sansebastian.publicbikesystem.net/customer/gbfs/v2/es/'
TTL_ESTADO_S = 30
TTL_INFO_S = 3600
MAX_VIEJO_S = 600
MAX_BYTES = 2_000_000
TIMEOUT_S = 10
ELECTRICAS = {'EFIT', 'BOOST'}            # si vehicle_types no responde (hoy hay más: se leen del propio GBFS)

SENDAS = {'path', 'footway', 'track', 'pedestrian'}   # con bicycle=designated cuentan como bidegorri
DIAS_BIDEGORRIS = 7
ESPERA_FALLO_S = 6 * 3600                 # tras una generación fallida (sin red, md5 malo…), no antes de esto
MIN_TRAMOS = 200                          # menos que esto es una respuesta rota (Gipuzkoa tiene ~2.000): no se guarda


class NoDisponible(Exception):
    """Sin datos que servir (la fuente falla y no hay copia reciente)."""


def leer_json(url, datos=None, timeout=TIMEOUT_S, max_bytes=MAX_BYTES):
    pet = Request(url, data=datos, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with urlopen(pet, timeout=timeout) as r:
        cuerpo = r.read(max_bytes + 1)
    if len(cuerpo) > max_bytes:
        raise ValueError(f'Respuesta demasiado grande de {url}')
    return json.loads(cuerpo)


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec='seconds') if ts else None


def electricas_de(tipos):
    """Tipos con motor según ``vehicle_types`` (``propulsion_type`` distinto de ``human``)."""
    return {t['vehicle_type_id'] for t in tipos.get('data', {}).get('vehicle_types', [])
            if t.get('vehicle_type_id') and t.get('propulsion_type', 'human') != 'human'} or set(ELECTRICAS)


def combinar(info, estado, electricas=frozenset(ELECTRICAS)):
    """Estaciones de ``station_information`` con su ``station_status``: solo las instaladas y con sitio."""
    por_id = {str(s['station_id']): s for s in estado.get('data', {}).get('stations', [])}
    salida = []
    for s in info.get('data', {}).get('stations', []):
        sid = str(s.get('station_id', ''))
        st = por_id.get(sid)
        lat, lon = s.get('lat'), s.get('lon')
        if not sid or st is None or lat is None or lon is None or st.get('is_installed') is False:
            continue
        tipos = {t.get('vehicle_type_id'): int(t.get('count') or 0) for t in st.get('vehicle_types_available') or []}
        n_elec = sum(n for t, n in tipos.items() if t in electricas)
        bicis = int(st.get('num_bikes_available') or 0)
        # «02 - BRETXA», «49- Altza Kiroldegia», «50 – Harrobieta»: sin el número de delante
        nombre = re.sub(r'^\s*\d+\s*[-–]\s*', '', str(s.get('name') or sid)).strip()
        nombre = nombre.title() if nombre.isupper() else nombre
        salida.append({'id': sid, 'nombre': nombre, 'direccion': (s.get('address') or '').strip() or None,
                       'lat': round(float(lat), 6), 'lon': round(float(lon), 6),
                       'capacidad': s.get('capacity'), 'bicis': bicis,
                       'electricas': n_elec if tipos else None, 'mecanicas': bicis - n_elec if tipos else None,
                       'huecos': int(st.get('num_docks_available') or 0),
                       'alquila': bool(st.get('is_renting', True)), 'devuelve': bool(st.get('is_returning', True)),
                       'actualizado_utc': _iso(st.get('last_reported'))})
    return salida


class Estaciones:
    """Estado de dBizi con caché en memoria (lo piden todos los móviles cada 30 s)."""

    def __init__(self, leer=leer_json, reloj=time.time):
        self.leer, self.reloj = leer, reloj
        self.cerrojo = threading.Lock()
        self.info = None
        self.electricas = set(ELECTRICAS)
        self.t_info = 0.0
        self.ultimo = None                  # (instante, respuesta)

    def obtener(self):
        ahora = self.reloj()
        with self.cerrojo:
            if self.ultimo and ahora - self.ultimo[0] < TTL_ESTADO_S:
                return self.ultimo[1]
            try:
                if self.info is None or ahora - self.t_info > TTL_INFO_S:
                    self.info, self.t_info = self.leer(GBFS + 'station_information'), ahora
                    try:
                        self.electricas = electricas_de(self.leer(GBFS + 'vehicle_types'))
                    except Exception:
                        pass                # se quedan los tipos conocidos
                estado = self.leer(GBFS + 'station_status')
                lista = combinar(self.info, estado, self.electricas)
                if not lista:
                    raise ValueError('dBizi sin estaciones')
                self.ultimo = (ahora, {'sistema': 'dBizi', 'instante_utc': _iso(estado.get('last_updated') or ahora),
                                       'estaciones': lista})
            except Exception as e:          # PBSC caído o respuesta rara: el último estado bueno, si es reciente
                if self.ultimo and ahora - self.ultimo[0] < MAX_VIEJO_S:
                    return self.ultimo[1]
                raise NoDisponible(str(e)) from e
            return self.ultimo[1]


def es_bidegorri(tags):
    return tags.get('highway') == 'cycleway' or (tags.get('highway') in SENDAS and tags.get('bicycle') == 'designated')


def es_gipuzkoa(tags):
    return (tags.get('boundary') == 'administrative' and tags.get('admin_level') == '6'
            and 'Gipuzkoa' in (tags.get('name') or ''))


def bidegorris_de_pbf(ruta_pbf):
    """Capa de bidegorris desde el extracto: una vía entra si alguno de sus nodos cae dentro de Gipuzkoa (como
    ``(area.g)`` en la consulta de Overpass)."""
    datos = osm.vias_osm(ruta_pbf, [('highway', 'cycleway'), ('bicycle', 'designated')], es_bidegorri, limite=es_gipuzkoa)
    if not datos['limite']:
        raise ValueError('El extracto no trae el límite de Gipuzkoa')
    dentro = osm.Dentro(datos['limite'])
    return geojson_bidegorris({'elements': [e for e in datos['elements']
                                            if any(dentro(p['lat'], p['lon']) for p in e['geometry'])]})


def geojson_bidegorris(datos):
    """FeatureCollection de las vías (formato ``out tags geom`` de Overpass; coordenadas a 5 decimales, ~1 m)."""
    rasgos = []
    for e in datos.get('elements', []):
        geom = e.get('geometry') or []
        if e.get('type') != 'way' or len(geom) < 2:
            continue
        coords = []
        for p in geom:
            c = [round(p['lon'], 5), round(p['lat'], 5)]
            if not coords or coords[-1] != c:
                coords.append(c)
        if len(coords) < 2:
            continue
        tags = e.get('tags') or {}
        rasgos.append({'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': coords},
                       'properties': {'nombre': tags.get('name'),
                                      'segregado': tags.get('highway') == 'cycleway'}})
    return {'type': 'FeatureCollection', 'features': rasgos}


class CapaOSM:
    """GeoJSON de OpenStreetMap en disco, regenerado en segundo plano cuando tiene más de ``DIAS_BIDEGORRIS`` días.

    ``extracto`` (``osm.Extracto``, compartido por las capas) da el fichero de OpenStreetMap; ``extraer`` (ruta del
    extracto → FeatureCollection) y ``min_rasgos`` (menos es una lectura rota: no se guarda) dicen qué capa es:
    bidegorris por omisión, vías de tren en ``vias``. ``anterior``: la capa de una consulta anterior, que se sirve
    mientras aún no existe la nueva (mejor la vieja que un 503). Si generar falla, se sigue sirviendo la que haya y no
    se vuelve a intentar hasta pasadas ``ESPERA_FALLO_S``."""

    def __init__(self, archivo, extracto, extraer=None, reloj=time.time, min_rasgos=MIN_TRAMOS, anterior=None):
        self.archivo = Path(archivo)
        self.anterior = Path(anterior) if anterior else None
        self.extracto, self.reloj = extracto, reloj
        self.extraer, self.min_rasgos = extraer or bidegorris_de_pbf, min_rasgos
        self.cerrojo = threading.Lock()
        self.generando = False
        self.no_antes_de = 0.0              # tras un fallo, cuándo se puede volver a intentar
        self.ultimo_error = None
        self.cache = None                   # ((fichero, mtime), bytes)
        self._meta = (None, {})             # ((fichero, mtime), fechas) para estado()

    def _viejo(self):
        return not self.archivo.exists() or self.reloj() - self.archivo.stat().st_mtime > DIAS_BIDEGORRIS * 86400

    def generar(self):
        """Extracto (descargado si hace falta) → capa, guardada con escritura atómica. True si hay capa nueva."""
        tmp = self.archivo.with_suffix('.tmp')
        try:
            with osm.UNA_A_LA_VEZ:
                pbf = self.extracto.asegurar()
                capa = self.extraer(pbf)
                if len(capa['features']) < self.min_rasgos:
                    raise ValueError(f"solo {len(capa['features'])} tramos")
                capa['fuente'] = '© OpenStreetMap (ODbL)'
                capa['generado_utc'] = _iso(self.reloj())
                capa['datos_osm_utc'] = osm.fecha_datos(pbf)
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(capa, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            os.replace(tmp, self.archivo)
            self.ultimo_error = None
            return True
        except Exception as e:              # noqa: BLE001 - se conserva la capa anterior y se espera para reintentar
            tmp.unlink(missing_ok=True)
            self.ultimo_error = f'{type(e).__name__}: {e}'
            self.no_antes_de = self.reloj() + ESPERA_FALLO_S
            return False

    def estado(self):
        """Fechas y último error de la capa que se sirve, para vigilar que se renueva (``/api/v1/estado``)."""
        archivo = self.archivo if self.archivo.exists() else self.anterior
        meta = {}
        if archivo and archivo.exists():
            clave = (archivo, archivo.stat().st_mtime)
            if self._meta[0] != clave:              # se lee el fichero solo cuando cambia
                try:
                    datos = json.loads(archivo.read_bytes())
                    self._meta = (clave, {k: datos.get(k) for k in ('generado_utc', 'datos_osm_utc')})
                except (OSError, ValueError):
                    self._meta = (clave, {})
            meta = self._meta[1]
        return {'generado_utc': meta.get('generado_utc'), 'datos_osm_utc': meta.get('datos_osm_utc'),
                'ultimo_error': self.ultimo_error,
                'archivo': archivo.name if archivo and archivo.exists() else None}

    def _en_segundo_plano(self):
        with self.cerrojo:
            if self.generando:
                return
            self.generando = True

        def tarea():
            try:
                self.generar()
            finally:
                self.generando = False
        threading.Thread(target=tarea, name='bidegorris', daemon=True).start()

    def obtener(self):
        """Bytes del GeoJSON (el que haya, aunque esté viejo: se renueva aparte). Sin capa aún: NoDisponible."""
        if self._viejo() and self.reloj() >= self.no_antes_de:
            self._en_segundo_plano()
        archivo = self.archivo
        if not archivo.exists():
            if not (self.anterior and self.anterior.exists()):
                raise NoDisponible('Generando la capa; vuelve a intentarlo en un par de minutos')
            archivo = self.anterior
        mtime = (archivo, archivo.stat().st_mtime)
        if not self.cache or self.cache[0] != mtime:
            self.cache = (mtime, archivo.read_bytes())
        return self.cache[1]


Bidegorris = CapaOSM                       # la primera capa de OpenStreetMap (v0.45.0)
