"""Avisos de los operadores (obras, desvíos, paradas trasladadas, ascensores) para Gipuzkoa.

Qué publica cada operador (medido el 8/12/2026):

- **Dbus**: su web (WordPress) publica los avisos en RSS, en castellano (categoría «Avisos») y euskera («Oharrak», publicado aparte, con segundos o minutos de diferencia),
  con las líneas afectadas como categorías («Linea 13», «B6»). Sin fecha de fin: se muestran los de los últimos
  ``DIAS_DBUS`` días. Se enseña el título, la fecha y el enlace a dbus.eus (el texto completo es suyo).
- **Renfe**: GTFS-RT ``alerts`` de toda España (ya lo guarda el recolector en ``renfe.alertas``); aquí solo los que
  tocan Gipuzkoa (rutas del núcleo 61 y estaciones de nuestra red). El texto viene «euskera // castellano».
- **Garaiz** (``fuente: 'garaiz'``, orden #520): cuando un operador no ha publicado horarios a ``UMBRAL_DIAS`` días
  vista, sea todo su GTFS o un tipo de día de algunas líneas (``red_de_transporte.vigencia``). Llevan además
  ``sin_horario_desde`` (fecha ISO), sin ``fecha_utc`` ni enlace.
- **Euskotren, Lurraldebus y urbanos**: sus feeds de avisos GTFS-RT llegan siempre vacíos y el SIRI-SX de Euskotren
  devuelve una página de error. El RSS de Euskotren mezcla noticias y cambios de servicio, solo en euskera y sin
  líneas: pendiente.

Cada vez que cambia un RSS se guarda el original (``ORIGINALES``) con su instante de recepción.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen

from ..comun.identidad import USER_AGENT
from ..red_de_transporte import vigencia as vigencia_mod
from ..tiempo_real.previsto import LOCAL
from . import paradas_mapa

DBUS_RSS = {'es': 'https://dbus.eus/es/category/avisos/feed/', 'eu': 'https://dbus.eus/category/oharrak/feed/'}
TTL_S = 600                  # se consulta a Dbus como mucho cada 10 min
MAX_VIEJO_S = 6 * 3600       # si Dbus falla, la última copia buena sirve hasta 6 h
DIAS_DBUS = 120              # sin fecha de fin: los avisos de más de esto se dan por pasados
PAREJA = timedelta(minutes=30)   # mismo aviso en castellano y euskera
MAX_BYTES = 1_000_000
TIMEOUT_S = 10
REINTENTO_S = 120          # tras un fallo de Dbus, no se vuelve a probar antes
NUCLEO_RENFE = '61'          # Cercanías San Sebastián
VIGENTE_RENFE = timedelta(minutes=15)    # visto en el feed hace menos de esto


# ------------------------------------------------------------------ Dbus (RSS)
def linea_dbus(categoria):
    """«Linea 05» → '5', «Linea 13 eu» → '13', «B6 eu» → 'B6'; None si la categoría no es una línea."""
    c = re.sub(r'\s+eu$', '', (categoria or '').strip(), flags=re.I)
    m = re.fullmatch(r'(?:L[ií]nea\s+)?0*(\d+|B\d+)', c, flags=re.I)
    return m.group(1).upper() if m else None


def leer_rss(cuerpo):
    """[{'fecha': datetime UTC, 'titulo', 'url', 'lineas'}] de un RSS 2.0."""
    raiz = ET.fromstring(cuerpo)
    salida = []
    for it in raiz.iter('item'):
        try:
            fecha = parsedate_to_datetime(it.findtext('pubDate') or '').astimezone(timezone.utc)
        except (TypeError, ValueError):
            continue
        titulo = ' '.join((it.findtext('title') or '').split())
        if not titulo:
            continue
        lineas = sorted({l for c in it.findall('category') if (l := linea_dbus(c.text))})
        salida.append({'fecha': fecha, 'titulo': titulo, 'url': (it.findtext('link') or '').strip() or None,
                       'lineas': lineas})
    return salida


def combinar_dbus(por_idioma, ahora, dias=DIAS_DBUS):
    """Un aviso por publicación, de los últimos ``dias``. Dbus publica cada aviso en los dos idiomas por separado
    (segundos o minutos de diferencia): se emparejan si comparten línea (o ninguno tiene) y distan menos de ``PAREJA``."""
    avisos = []
    for idioma in ('es', 'eu'):
        for x in sorted(por_idioma.get(idioma) or [], key=lambda x: x['fecha']):
            if ahora - x['fecha'] > timedelta(days=dias):
                continue
            pareja = [a for a in avisos if idioma not in a['titulo'] and abs(a['_fecha'] - x['fecha']) <= PAREJA
                      and (set(a['lineas']) & set(x['lineas']) or not (a['lineas'] or x['lineas']))]
            a = min(pareja, key=lambda a: abs(a['_fecha'] - x['fecha']), default=None)
            if a is None:
                a = {'id': f"dbus-{int(x['fecha'].timestamp())}", 'operador': 'dbus', 'grupo': 'dbus',
                     'lineas': x['lineas'], 'paradas': [], 'titulo': {}, 'url': {},
                     'fecha_utc': x['fecha'].isoformat(timespec='seconds'), 'fuente': 'dbus.eus', '_fecha': x['fecha']}
                avisos.append(a)
            a['titulo'][idioma] = x['titulo']
            a['lineas'] = sorted(set(a['lineas']) | set(x['lineas']))
            if x['url']:
                a['url'][idioma] = x['url']
    for a in avisos:
        del a['_fecha']
    return sorted(avisos, key=lambda a: a['fecha_utc'], reverse=True)


# ------------------------------------------------------------------ Renfe (GTFS-RT en la base)
def textos_renfe(texto):
    """Renfe escribe «euskera // castellano» en los avisos de Gipuzkoa; si no, solo castellano."""
    texto = ' '.join((texto or '').split())
    if '//' in texto:
        eu, es = (t.strip() for t in texto.split('//', 1))
        return {'es': es or eu, 'eu': eu or es}
    return {'es': texto}


def linea_renfe(ruta):
    """'61T0001C1' → 'C1' si es del núcleo de San Sebastián; None si no."""
    m = re.fullmatch(rf'{NUCLEO_RENFE}T\d+(C\w+)', ruta or '')
    return m.group(1) if m else None


def _fecha(x):
    if not x:
        return None
    if isinstance(x, datetime):
        return x
    return datetime.fromisoformat(str(x).replace('Z', '+00:00'))


def vigente(periodos, ahora):
    if not periodos:
        return True
    for p in periodos:                       # [inicio, fin] en ISO, como los guarda el recolector
        ini, fin = (p.get('inicio'), p.get('fin')) if isinstance(p, dict) else p
        a = _fecha(ini)
        b = _fecha(fin)
        if (a is None or a <= ahora) and (b is None or ahora < b):
            return True
    return False


def avisos_renfe(filas, paradas_red, ahora):
    """Avisos de Renfe que tocan Gipuzkoa. ``filas``: (alerta_id, descripcion, textos, afectados, periodos, primera)."""
    salida = {}
    for alerta_id, descripcion, textos, afectados, periodos, primera in filas:
        if not vigente(periodos, ahora):
            continue
        lineas, paradas = set(), set()
        for a in afectados or []:
            if (l := linea_renfe(a.get('ruta'))):
                lineas.add(l)
            pid = f"renfe-cercanias:{a['parada']}" if a.get('parada') else None
            if pid and pid in paradas_red:
                paradas.add(pid)
        if not (lineas or paradas):
            continue                               # de otro núcleo
        textos = textos or {}
        texto = next((x for x in (descripcion, (textos.get('descripcion') or {}).get('es'),
                                  (textos.get('cabecera') or {}).get('es')) if x and x.strip()), None)
        if not texto:
            continue                               # Renfe publica a veces avisos vacíos («\r\n»)
        salida[alerta_id] = {'id': f'renfe-{alerta_id}', 'operador': 'renfe-cercanias', 'grupo': 'renfe',
                             'lineas': sorted(lineas), 'paradas': sorted(paradas), 'titulo': textos_renfe(texto),
                             'url': {}, 'fecha_utc': primera.isoformat(timespec='seconds') if primera else None,
                             'fuente': 'Renfe'}
    return sorted(salida.values(), key=lambda a: a['fecha_utc'] or '', reverse=True)


CONSULTA_RENFE = '''SELECT DISTINCT ON (alerta_id) alerta_id, descripcion, textos, afectados, periodos, primera_vista_utc
    FROM renfe.alertas WHERE ultima_vista_utc > %s ORDER BY alerta_id, ultima_vista_utc DESC'''


def leer_renfe(con, ahora):
    return list(con.execute(CONSULTA_RENFE, (ahora - VIGENTE_RENFE,)))


# ------------------------------------------------------------------ Garaiz (horarios sin publicar, #520)
def avisos_vigencia(resumenes, hoy, umbral=vigencia_mod.UMBRAL_DIAS):
    """Avisos de ``{operador: resumen de vigencia}`` (``vigencia.Vigencias.actualizar``) para ``hoy``."""
    salida = []
    for operador, res in sorted(resumenes.items()):
        for desde, tipo, lineas in vigencia_mod.huecos(res, hoy, umbral):
            salida.append({'id': f"vigencia-{operador}-{tipo or 'todo'}-{desde:%Y%m%d}", 'operador': operador,
                           'grupo': paradas_mapa.grupo(operador), 'lineas': lineas, 'paradas': [],
                           'titulo': vigencia_mod.titulo(desde, tipo), 'url': {}, 'fecha_utc': None,
                           'fuente': 'garaiz', 'sin_horario_desde': desde.isoformat()})
    return salida


# ------------------------------------------------------------------ servicio
def descargar(url):
    with urlopen(Request(url, headers={'User-Agent': USER_AGENT}), timeout=TIMEOUT_S) as r:
        cuerpo = r.read(MAX_BYTES + 1)
    if len(cuerpo) > MAX_BYTES:
        raise ValueError(f'Respuesta demasiado grande de {url}')
    return cuerpo


class Avisos:
    """Avisos de todos los operadores, con caché: Dbus se consulta cada ``TTL_S``; Renfe lo aporta el planificador
    al refrescar el tiempo real (``poner_renfe``)."""

    def __init__(self, originales=None, leer=descargar, reloj=time.time):
        self.originales = Path(originales) if originales else None
        self.leer, self.reloj = leer, reloj
        self.cerrojo = threading.Lock()
        self.dbus = None                     # (instante, [avisos])
        self.huellas = {}
        self.renfe = []
        self.vigencia = {}                   # {operador: resumen de vigencia}: los avisos se arman con el día de hoy
        self.reintento = 0.0                 # tras un fallo, no se vuelve a pedir a Dbus hasta este instante

    def poner_renfe(self, avisos):
        self.renfe = avisos

    def poner_vigencia(self, resumenes):
        self.vigencia = resumenes

    def _guardar_original(self, idioma, cuerpo):
        if not self.originales:
            return
        huella = hashlib.sha256(cuerpo).hexdigest()
        if self.huellas.get(idioma) == huella:
            return
        self.huellas[idioma] = huella
        try:
            carpeta = self.originales / 'dbus'
            carpeta.mkdir(parents=True, exist_ok=True)
            nombre = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{idioma}-{huella[:12]}.xml"
            if not any(carpeta.glob(f'*-{idioma}-{huella[:12]}.xml')):
                (carpeta / nombre).write_bytes(cuerpo)
        except OSError:
            pass                             # sin disco no se pierden los avisos, solo su copia

    def _dbus(self):
        ahora = self.reloj()
        if self.dbus and ahora - self.dbus[0] < TTL_S:
            return self.dbus[1]
        if ahora < self.reintento:
            return self.dbus[1] if self.dbus and ahora - self.dbus[0] < MAX_VIEJO_S else []
        try:
            por_idioma = {}
            for idioma, url in DBUS_RSS.items():
                cuerpo = self.leer(url)
                por_idioma[idioma] = leer_rss(cuerpo)
                self._guardar_original(idioma, cuerpo)
            self.dbus = (ahora, combinar_dbus(por_idioma, datetime.fromtimestamp(ahora, timezone.utc)))
        except Exception:                    # noqa: BLE001 - Dbus caído o RSS roto: la última copia, si es reciente
            self.reintento = ahora + REINTENTO_S
            if self.dbus and ahora - self.dbus[0] < MAX_VIEJO_S:
                return self.dbus[1]
            return []
        return self.dbus[1]

    def obtener(self):
        with self.cerrojo:
            dbus = self._dbus()
        ahora = datetime.fromtimestamp(self.reloj(), timezone.utc)
        try:                                 # un fallo aquí no se lleva los avisos de los operadores
            propios = avisos_vigencia(self.vigencia, ahora.astimezone(LOCAL).date())
        except Exception:                    # noqa: BLE001
            propios = []
        return {'instante_utc': ahora.isoformat(timespec='seconds'), 'avisos': dbus + list(self.renfe) + propios}
