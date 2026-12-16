"""Catálogo de feeds a recopilar: índice oficial de Moveuskadi + tiempo real de Renfe Cercanías.

El índice (``data-index.json``) lista todos los ficheros de los 35 operadores de Euskadi. Aquí se eligen los
operadores (por defecto, los de Gipuzkoa), se clasifica cada fichero por tipo y se le asigna una cadencia.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..comun.identidad import USER_AGENT

URL_INDICE = ('https://s3.itbatera.euskadi.eus/02-pro-e3525cfb1b3d99109c5220a2b24bcb30-inet/'
              'transport/moveuskadi/data-index.json')
PREFIJO_PUBLICO = 'https://opendata.euskadi.eus/transport/moveuskadi/'
PREFIJO_DIRECTO = 'https://s3.itbatera.euskadi.eus/02-pro-e3525cfb1b3d99109c5220a2b24bcb30-inet/transport/moveuskadi/'

# Carpetas del índice que corresponden a operadores con servicio en Gipuzkoa
GIPUZKOA = ('dbus', 'lurraldebus/', 'euskotren', 'hernaniko_hiribusa', 'irunbus', 'muittu_manttangorri_lasarte',
            'oiartzun', 'eibar', 'zarauzko_hiribusa', 'arrasate', 'errenteria', 'onati', 'renfe_cercanias',
            'renfe_media')

# Cadencia por tipo de fichero (segundos). None = no se recopila salvo que se pida.
CADENCIAS = {'posiciones': 20, 'previsiones': 30, 'alertas': 120, 'siri_et': 60, 'siri_sx': 300,
             'siri_vm': None, 'gtfs': 12 * 3600, 'netex': None}

RENFE = {
    'operador': 'renfe-cercanias-rt', 'nombre': 'Renfe Cercanías (tiempo real estatal)',
    'feeds': {'posiciones': 'https://gtfsrt.renfe.com/vehicle_positions.pb',
              'previsiones': 'https://gtfsrt.renfe.com/trip_updates.pb',
              'alertas': 'https://gtfsrt.renfe.com/alerts.pb'},
    # El GTFS estático de Cercanías ya llega por Moveuskadi (renfe_cercanias/gtfs_renfe_cercanias.zip, el mismo
    # fichero estatal que https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip).
}


def tipo_de(nombre, formato):
    n = nombre.lower()
    if formato == 'GTFS' or (n.startswith('gtfs_') and n.endswith('.zip')):
        return 'gtfs'
    if formato.upper() == 'NETEX' or n.startswith('netex_'):
        return 'netex'
    if 'vehicle_position' in n or n == 'position.bin':
        return 'posiciones'
    if 'trip_update' in n or n == 'tripupdate.bin':
        return 'previsiones'
    if n.endswith('.pb') and 'alert' in n or n == 'alert.bin':
        return 'alertas'
    if 'estimated_timetable' in n or n == 'sm.xml':
        return 'siri_et'
    if 'situation_exchange' in n or n == 'sx.xml':
        return 'siri_sx'
    if 'vehicle_monitoring' in n or n == 'vm.xml':
        return 'siri_vm'
    return None


def url_directa(url):
    """Evita la redirección 301 y codifica espacios (hay ficheros con espacios en el nombre)."""
    if url.startswith(PREFIJO_PUBLICO):
        url = PREFIJO_DIRECTO + url[len(PREFIJO_PUBLICO):]
    partes = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(partes._replace(path=urllib.parse.quote(urllib.parse.unquote(partes.path))))


def url_publica(url):
    """La misma ruta por la URL pública (``None`` si no es de la ruta directa del almacén)."""
    if url.startswith(PREFIJO_DIRECTO):
        return PREFIJO_PUBLICO + url[len(PREFIJO_DIRECTO):]
    return None


# El almacén S3 contesta 403 (no 404) por un fichero que no existe (comprobado el 15/12/2026): ambos se reintentan
REINTENTABLES = (403, 404)


def abrir(peticion, timeout, abrir_url=None):
    """Abre la petición por la ruta directa y, si falla con 403/404 o error de red, una sola vez por la pública.

    La ruta directa lleva el identificador interno del almacén S3, que puede cambiar; la pública
    (``opendata.euskadi.eus``) redirige a la buena. El reintento se registra. Otros códigos HTTP (304, 5xx…)
    no se reintentan: los trata quien llama. ``abrir_url`` es el ``urlopen`` del módulo que llama."""
    abrir_url = abrir_url or urlopen
    publica = url_publica(peticion.full_url)
    try:
        return abrir_url(peticion, timeout=timeout)
    except HTTPError as exc:
        if exc.code not in REINTENTABLES or publica is None:
            raise
        exc.close()
        motivo = f'HTTP {exc.code}'
    except (URLError, TimeoutError, ConnectionError) as exc:
        if publica is None:
            raise
        motivo = f'{type(exc).__name__}: {exc}'[:200]
    print(f'Moveuskadi: la ruta directa falló ({motivo}) en {peticion.full_url}; '
          f'se reintenta una vez por la pública {publica}', flush=True)
    respuesta = abrir_url(Request(publica, headers=dict(peticion.header_items())), timeout=timeout)
    final = respuesta.geturl() if hasattr(respuesta, 'geturl') else publica
    print(f'Moveuskadi: la pública respondió desde {final}', flush=True)
    return respuesta


def slug(url):
    ruta = url.split('/transport/moveuskadi/', 1)[-1]
    carpeta = ruta.rsplit('/', 1)[0]
    return re.sub(r'[^a-z0-9]+', '-', carpeta.lower()).strip('-')


def descargar_indice(timeout=30):
    with abrir(Request(URL_INDICE, headers={'User-Agent': USER_AGENT}), timeout, urlopen) as r:
        return json.loads(r.read().decode('utf-8'))


def construir(indice, seleccion='gipuzkoa', nucleos_renfe=('61',), con_siri_vm=False, con_netex=False):
    """Lista de feeds: dicts con operador, nombre, tipo, url, cadencia y filtro (prefijos de viaje para Renfe)."""
    cadencias = dict(CADENCIAS)
    if con_siri_vm:
        cadencias['siri_vm'] = 60
    if con_netex:
        cadencias['netex'] = 24 * 3600
    elegidos = None if seleccion == 'todos' else (
        GIPUZKOA if seleccion == 'gipuzkoa' else tuple(s.strip() for s in seleccion.split(',') if s.strip()))
    feeds = []
    for nombre, ficheros in sorted(indice.get('data', {}).items()):
        for f in ficheros:
            url = f.get('url') or ''
            carpeta = url.split('/transport/moveuskadi/', 1)[-1]
            op = slug(url)
            if elegidos is not None and not any(carpeta.startswith(e.rstrip('/') + '/') or op == e for e in elegidos):
                continue
            tipo = tipo_de(f.get('name') or url.rsplit('/', 1)[-1], f.get('format') or '')
            if not tipo or not cadencias.get(tipo):
                continue
            feeds.append({'operador': op, 'nombre': nombre, 'tipo': tipo, 'url': url_directa(url),
                          'cadencia': cadencias[tipo], 'filtro_viaje': None})
    if nucleos_renfe:
        for tipo, url in RENFE['feeds'].items():
            feeds.append({'operador': RENFE['operador'], 'nombre': RENFE['nombre'], 'tipo': tipo, 'url': url,
                          'cadencia': cadencias[tipo],
                          'filtro_viaje': tuple(nucleos_renfe) if tipo in ('posiciones', 'previsiones') else None})
    vistos, unicos = set(), []
    for f in feeds:
        if f['url'] not in vistos:
            vistos.add(f['url'])
            unicos.append(f)
    return unicos
