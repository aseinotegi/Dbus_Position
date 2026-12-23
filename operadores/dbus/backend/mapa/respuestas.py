"""Respuestas JSON del mapa listas para enviar: gzip hecho una vez, caché pública y huella (#529, prueba de carga #519).

Con 190 personas el directo y las capas del arranque salían sin comprimir y con ``no-store``: unos 40 Mbit/s por la
subida de casa y cada apertura, 4,2 MB pedidos a la Raspberry. Aquí se decide, en un solo sitio:

- **Qué puede guardarse y cuánto** (``politica``). Lo que no cambia en el día (vías, bidegorris, líneas, paradas,
  estaciones, recorridos) sale ``public`` con huella; el navegador lo guarda como mucho ``FIJO_NAVEGADOR_S`` y
  Cloudflare (``s-maxage``) lo que le queda de verdad (#548) (``ETag`` débil del contenido: un navegador o Cloudflare
  preguntan con ``If-None-Match`` y reciben 304 sin cuerpo). El directo sale ``public`` con ``s-maxage`` de unos
  segundos para que Cloudflare lo sirva a todos (es igual para todos). **Nada que lleve la ubicación de la persona**
  (Cerca, búsquedas, viajes, paradas, avisos) es público: ``no-store``, como antes.
- **Cuántas veces se comprime**: ``Codificada`` guarda el JSON y su gzip, que se hace como mucho una vez por
  contenido; el servidor reutiliza la misma ``Codificada`` mientras el contenido no cambia.
"""

from __future__ import annotations

import gzip
import hashlib
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo('Europe/Madrid')
MIN_GZIP = 1400               # por debajo de un paquete no compensa comprimir
NIVEL_GZIP = 6                # el de siempre: el directo baja de 155 a ~31 KB y cuesta milisegundos
DIRECTO_CDN_S = 5             # el directo lo puede guardar Cloudflare estos segundos (regla del director, #519 prop. 4)
FIJO_S = 3600                 # lo que no cambia en el día: una hora (el GTFS y las capas de OSM cambian como mucho a diario)
FIJO_NAVEGADOR_S = 60         # el navegador vuelve a preguntar (a Cloudflare) cada minuto: una purga le llega pronto
MAX_FIJAS = 64                # respuestas del planificador guardadas en el mapa como mucho (memoria acotada)

# Rutas del planificador que no cambian dentro del día. Las de fecha (paradas, líneas y estaciones «de hoy») se
# guardan como mucho hasta la medianoche de Gipuzkoa; vías y bidegorris salen del extracto semanal de OSM.
PLAN_FIJAS_DEL_DIA = ('paradas', 'lineas', 'estaciones')
PLAN_FIJAS = ('vias', 'bidegorris') + PLAN_FIJAS_DEL_DIA
PLAN_PARAMETROS = {'lineas': ('grupo', 'dias'), 'estaciones': ('grupo',)}   # los únicos que forman la clave
MAPA_FIJAS = ('/api/lineas', '/api/rutas', '/api/recorrido')


def segundos_hasta_medianoche(ahora=None):
    """Segundos hasta la próxima medianoche de Europe/Madrid (``ahora`` con zona; por defecto, el reloj)."""
    ahora = (ahora or datetime.now(LOCAL)).astimezone(LOCAL)
    manana = datetime.combine(ahora.date() + timedelta(days=1), datetime.min.time(), tzinfo=LOCAL)
    return max(0, int((manana - ahora).total_seconds()))


def max_age_fijo(del_dia, ahora=None):
    """Segundos de caché de algo fijo: una hora o, si depende del día, hasta medianoche, nunca más allá (#548)."""
    if not del_dia:
        return FIJO_S
    return min(FIJO_S, segundos_hasta_medianoche(ahora))


def cache_fijo(segundos=FIJO_S):
    """``Cache-Control`` de algo fijo al que le quedan ``segundos``: Cloudflare lo guarda eso (``s-maxage``) y el
    navegador como mucho un minuto, sin pasar de lo que queda (#548)."""
    segundos = max(0, int(segundos))
    return f'public, max-age={min(FIJO_NAVEGADOR_S, segundos)}, s-maxage={segundos}'


CACHE_DIRECTO = f'public, max-age=0, s-maxage={DIRECTO_CDN_S}'
CACHE_PRIVADO = 'no-store'


def acepta_gzip(cabecera):
    """True si ``Accept-Encoding`` admite gzip (``gzip`` o ``*`` sin ``q=0``)."""
    for trozo in (cabecera or '').lower().split(','):
        nombre, _, params = trozo.strip().partition(';')
        if nombre.strip() not in ('gzip', 'x-gzip', '*'):
            continue
        q = 1.0
        for p in params.split(';'):
            k, _, v = p.strip().partition('=')
            if k == 'q':
                try:
                    q = float(v)
                except ValueError:
                    q = 0.0
        if q > 0:
            return True
    return False


def coincide_etag(cabecera, etag):
    """``If-None-Match`` coincide con ``etag`` (comparación débil, como manda RFC 9110 para GET)."""
    if not cabecera or not etag:
        return False
    propio = etag.removeprefix('W/')
    return any(v.strip() == '*' or v.strip().removeprefix('W/') == propio for v in cabecera.split(','))


def clave_fija(ruta, consulta):
    """Clave de caché de una ruta fija del planificador, o None si no se guarda: otra ruta, parámetros que no son
    suyos o repetidos (así nadie llena la caché con variantes inventadas de la misma pregunta)."""
    from urllib.parse import parse_qsl
    if ruta not in PLAN_FIJAS:
        return None
    try:
        pares = parse_qsl(consulta or '', keep_blank_values=True, strict_parsing=bool(consulta), max_num_fields=4)
    except ValueError:
        return None
    nombres = [k for k, _ in pares]
    if len(set(nombres)) != len(nombres) or not set(nombres) <= set(PLAN_PARAMETROS.get(ruta, ())):
        return None
    return (ruta, tuple(sorted(pares)))


class Codificada:
    """Un cuerpo JSON y su gzip, que se calcula la primera vez que alguien lo acepta y ya no más. Inmutable para
    quien la usa: se sirve a la vez desde varios hilos (si dos piden el gzip a la vez, se calcula dos veces el mismo
    resultado y gana cualquiera; no hay estado a medias)."""

    __slots__ = ('json', '_gzip', '_etag')

    def __init__(self, cuerpo):
        self.json = cuerpo
        self._gzip = None
        self._etag = None

    @property
    def gzip(self):
        if self._gzip is None:
            self._gzip = gzip.compress(self.json, compresslevel=NIVEL_GZIP, mtime=0)
        return self._gzip

    @property
    def etag(self):
        if self._etag is None:
            self._etag = f'W/"{hashlib.sha256(self.json).hexdigest()[:16]}"'
        return self._etag

    def cuerpo(self, con_gzip):
        """(bytes, codificación o None) para un cliente que acepta gzip o no."""
        if con_gzip and len(self.json) >= MIN_GZIP:
            return self.gzip, 'gzip'
        return self.json, None


class PorObjeto:
    """Una ``Codificada`` por clave mientras el objeto de origen sea el mismo (``is``): el GeoJSON de las líneas, el
    catálogo o la respuesta del directo se reutilizan tal cual hasta que el servidor los cambia por otros. Guarda una
    referencia al objeto, así que su ``id`` no se puede reutilizar mientras está aquí. Acotado a ``maximo`` claves."""

    def __init__(self, a_bytes, maximo=64):
        self.a_bytes = a_bytes
        self.maximo = maximo
        self.guardadas = OrderedDict()          # clave -> (objeto de origen, marca, Codificada)
        self.lock = threading.Lock()

    def obtener(self, clave, objeto, valor, marca=None):
        """La ``Codificada`` de ``valor``; ``objeto`` (y ``marca``) dicen si lo guardado sigue valiendo."""
        with self.lock:
            previo = self.guardadas.get(clave)
            if previo and previo[0] is objeto and previo[1] == marca:
                self.guardadas.move_to_end(clave)
                return previo[2]
        nueva = Codificada(self.a_bytes(valor))
        with self.lock:
            self.guardadas[clave] = (objeto, marca, nueva)
            self.guardadas.move_to_end(clave)
            while len(self.guardadas) > self.maximo:
                self.guardadas.popitem(last=False)
        return nueva


class CacheFijas:
    """Respuestas 200 del planificador que no cambian en el día, guardadas en el mapa hasta que caducan: la primera
    petición tras caducar va al planificador y las que llegan mientras tanto la esperan (una sola a la vez por clave,
    para que una llegada en masa no le mande cien copias de la misma pregunta). Acotada a ``maximo`` claves.

    Cada copia sale con el tiempo que **le queda** (#548), no con el que tenía al pedirla: así mapa, Cloudflare y
    navegador caducan a la vez, el total no pasa de ``FIJO_S`` y lo «de hoy» nunca pasa de la medianoche de Madrid.
    ``reloj`` (monótono) mide lo que queda; ``ahora`` (con zona) dice dónde cae la medianoche."""

    def __init__(self, maximo=MAX_FIJAS, reloj=time.monotonic, ahora=None):
        self.maximo = maximo
        self.reloj = reloj
        self.ahora = ahora or (lambda: datetime.now(LOCAL))
        self.guardadas = OrderedDict()          # clave -> (caduca, Codificada, del_dia)
        self.cerrojos = {}
        self.lock = threading.Lock()

    def __len__(self):
        return len(self.guardadas)

    def _restante(self, caduca, del_dia):
        """Segundos enteros que le quedan a una copia: hasta que caduca y, si es del día, hasta medianoche."""
        restante = caduca - self.reloj()
        if del_dia:
            restante = min(restante, segundos_hasta_medianoche(self.ahora()))
        return int(restante)

    def _vigente(self, clave):
        """(Codificada, Cache-Control con lo que le queda) de la copia guardada, o None si no hay o ya caducó."""
        with self.lock:
            previo = self.guardadas.get(clave)
            if previo:
                restante = self._restante(previo[0], previo[2])
                if restante > 0:
                    self.guardadas.move_to_end(clave)
                    return previo[1], cache_fijo(restante)
            return None

    def obtener(self, clave, pedir, del_dia):
        """(código, Codificada, Cache-Control, cabeceras extra). ``pedir()`` devuelve (código, bytes, cabeceras);
        solo se guarda un 200, y lo demás se devuelve sin guardar con ``no-store``."""
        previo = self._vigente(clave)
        if previo:
            return 200, previo[0], previo[1], {}
        with self.lock:
            cerrojo = self.cerrojos.setdefault(clave, threading.Lock())
        with cerrojo:
            previo = self._vigente(clave)
            if previo:
                return 200, previo[0], previo[1], {}
            codigo, cuerpo, extra = pedir()
            if codigo != 200:
                with self.lock:
                    if clave not in self.guardadas:
                        self.cerrojos.pop(clave, None)
                return codigo, Codificada(cuerpo), CACHE_PRIVADO, extra
            segundos = max_age_fijo(del_dia, self.ahora())
            guardada = (self.reloj() + segundos, Codificada(cuerpo), del_dia)
            if segundos > 0:                    # en el último segundo del día no se guarda: se sirve sin más
                with self.lock:
                    self.guardadas[clave] = guardada
                    self.guardadas.move_to_end(clave)
                    while len(self.guardadas) > self.maximo:
                        viejo, _ = self.guardadas.popitem(last=False)
                        self.cerrojos.pop(viejo, None)
            return 200, guardada[1], cache_fijo(segundos), {}
