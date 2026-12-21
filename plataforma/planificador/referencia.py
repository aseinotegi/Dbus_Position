"""Batería de viajes de referencia del planificador frente a Google Maps (#227).

  python -m plataforma referencia                                   # GTFS del archivo de los recolectores
  python -m plataforma referencia --gtfs /ruta/a/datos/operadores   # otro archivo con la misma estructura
  python -m plataforma referencia --descargar ~/.cache/referencia   # bajarlos de Moveuskadi (si siguen igual)
  python -m plataforma referencia --raptor pr=/tmp/raptor-pr.py     # comparar otro raptor.py con el actual

Los viajes (``referencia_viajes.json``) son consultas de Google Maps para un **día fijo** (lunes 14/12/2026) con
la primera opción que propone Maps. La batería planifica cada viaje con nuestra red de ese mismo día y mide:

- **Llegada** de nuestra primera opción frente a la de Maps (minutos de diferencia; negativo = llegamos antes).
- **Rodeos** en todas las opciones mostradas, con la regla de #216: un tramo en vehículo que acaba más de 500 m
  más lejos del destino que donde empezó, o ir a bordo más de 1,5 veces lo que la primera opción + 10 min.
- **Gemelas**: opciones que salen antes que otra mostrada y no llegan antes que ella, sin menos transbordos y sin
  ahorrar al menos 400 m a pie (lo que #224 exige para enseñar una alternativa por andar menos).

Objetivo (#227): ninguna opción con rodeo ni gemela; en ≥ 9 de los 10 viajes principales nuestra primera opción
llega como mucho 5 min después que Maps, y en ninguno más de 10.

Con ``--bateria referencia_maps_491.json``, los 30 viajes de #491 (lunes 21/12/2026), que además llevan el criterio
del director para cada uno (``acepta``): qué primeras opciones valen. La batería cuenta cuántas lo cumplen y las
**lejanas**: primeras opciones que empiezan a más de 800 m por la calle cuando otra opción válida (antes de los filtros
del planificador) empieza a 400 m o menos, con como mucho un transbordo y llegando como mucho 10 min después (#486;
objetivo 0).

**Red fija sin ficheros de prueba en el repositorio ni dependencia de la fecha local.** El JSON solo guarda el
día y, por operador, la huella SHA-256 de su GTFS público. La red se reconstruye con ``red.construir`` para ese
día (nunca ``date.today()``) a partir de los ZIP que casan con esas huellas:

1. El archivo de los recolectores (``datos/operadores/<servicio>/red/gtfs/<carpeta>/<AAAAMMDD>-<sha10>.zip``):
   conserva cada versión de GTFS que ha llegado y no se borra, así que la batería se puede repetir siempre donde
   esté ese archivo (producción, la base de experimentos de #91 o una copia).
2. ``--descargar CARPETA``: baja de Moveuskadi los GTFS que no estén ya en las raíces de ``--gtfs`` y solo guarda los
   que casan con la huella, como ``CARPETA/<carpeta>/<sha256>.zip``. Esa estructura no es la de los recolectores, así
   que ``gtfs.ultimo_por_carpeta`` (la red de la API) nunca la recoge; además se rechaza una CARPETA dentro de
   ``DATOS``, de una raíz de ``--gtfs`` o de cualquier ``…/red/gtfs/…``: una descarga mezclada con el archivo
   congelaría el planificador en esta red. Sirve mientras el operador no publique otra versión; después, el archivo.

Si falta algún GTFS la batería falla diciendo cuál (nunca usa otra versión en silencio, porque cambiaría la red
y la comparación con Maps dejaría de ser válida).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

from ..comun.config import DATOS
from ..red_multimodal import red as red_mod
from ..red_multimodal.red import RODEO, distancia_m
from .raptor import RODEO_ANDA_MENOS_M, RODEO_COMPENSA_S, hasta_el_minuto

FICHERO = Path(__file__).with_name('referencia_viajes.json')

# Regla de rodeos de #216, copiada aquí a propósito: la batería mide igual cualquier versión del planificador,
# también las que no tienen esa regla (main antes de #224).
RODEO_ALEJA_M = 500
RODEO_BORDO_FACTOR = 1.5
RODEO_BORDO_MARGEN_S = 600
# Las excepciones que #224 permite (RODEO_COMPENSA_S, RODEO_ANDA_MENOS_M; informativo: el objetivo de #227 es
# ningún rodeo) se importan del planificador para que no se desincronicen (600 s aquí frente a 300 s allí).

LLEGAR_BARRIDO_S = 5 * 60          # «llegar a» se mide con un barrido en modo salida cada 5 min (#503)
GEMELA_ANDA_MENOS_M = 400         # salir antes para llegar igual solo vale si se anda esto menos

# «Lejana» (#486): la primera empieza a más de 800 m y otra enseñada a 400 m o menos, con un transbordo como mucho y
# llegando como mucho 10 min después. Copiado aquí para medir igual cualquier versión del planificador.
LEJANA_M = 800
CERCANA_M = 400
LEJANA_MARGEN_S = 600

MAX_GTFS_BYTES = 200_000_000        # tope de descarga por fichero (el mayor, Renfe Cercanías, pesa unos 16 MB)


class RedNoDisponible(Exception):
    """Falta algún GTFS con la huella de la batería: la red del día de referencia no se puede reconstruir."""


# ------------------------------------------------------------------------------------------ batería
def hm_a_s(texto):
    h, m = texto.split(':')
    h, m = int(h), int(m)
    if not (0 <= h < 30 and 0 <= m < 60):
        raise ValueError(f'hora fuera de rango: {texto}')
    return h * 3600 + m * 60


def s_a_hm(s):
    s = int(s)
    return f'{s // 3600:02d}:{s % 3600 // 60:02d}'


def cargar_bateria(ruta=FICHERO):
    """La batería validada: fecha, huellas de los GTFS y viajes con coordenadas y horas legibles."""
    datos = json.loads(Path(ruta).read_text(encoding='utf-8'))
    date.fromisoformat(datos['fecha'])
    vistos = set()
    for g in datos['gtfs']:
        if len(g['sha256']) != 64 or set(g['sha256']) - set('0123456789abcdef'):
            raise ValueError(f"huella SHA-256 no válida para {g['carpeta']}")
        if g['carpeta'] in vistos:
            raise ValueError(f"GTFS repetido: {g['carpeta']}")
        vistos.add(g['carpeta'])
    ids = set()
    for v in datos['viajes']:
        if v['id'] in ids:
            raise ValueError(f"viaje repetido: {v['id']}")
        ids.add(v['id'])
        for extremo in (v['origen'], v['destino']):
            if not (-90 <= extremo['lat'] <= 90 and -180 <= extremo['lon'] <= 180):
                raise ValueError(f"coordenadas no válidas en el viaje {v['id']}")
        hm_a_s(v['hora'])
        if hm_a_s(v['maps']['llegada']) < hm_a_s(v['maps']['salida']):
            raise ValueError(f"Maps llega antes de salir en el viaje {v['id']}")
        acepta = v.get('acepta')
        if acepta is not None and (not isinstance(acepta, list) or not all(isinstance(x, str) and x for x in acepta)):
            raise ValueError(f"«acepta» no válido en el viaje {v['id']}")
    return datos


# ------------------------------------------------------------------------------------------ GTFS por huella
def sha256_de(ruta):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for bloque in iter(lambda: f.read(1 << 20), b''):
            h.update(bloque)
    return h.hexdigest()


def buscar_gtfs(g, raices):
    """El ZIP del GTFS ``g`` cuya huella completa coincide, o None. En cada raíz, con la estructura de los
    recolectores (``*/red/gtfs/<carpeta>/*-<sha10>.zip``) o con la de ``descargar`` (``<carpeta>/<sha256>.zip``)."""
    for raiz in raices:
        candidatos = [Path(raiz) / g['carpeta'] / f"{g['sha256']}.zip",
                      *sorted(Path(raiz).glob(f"*/red/gtfs/{g['carpeta']}/*-{g['sha256'][:10]}.zip"))]
        for z in candidatos:
            if z.is_file() and sha256_de(z) == g['sha256']:
                return z
    return None


def pendientes(manifiesto, raices):
    """Los GTFS del manifiesto que no están (con su huella) en ninguna de las raíces."""
    return [g for g in manifiesto if buscar_gtfs(g, raices) is None]


def localizar_gtfs(manifiesto, raices):
    """{carpeta: (servicio, ruta_zip)} con el ZIP de cada GTFS cuya huella completa coincide (``buscar_gtfs``).

    Si falta alguno, ``RedNoDisponible`` con la lista: nunca se sustituye por otra versión."""
    encontrados, faltan = {}, []
    for g in manifiesto:
        ruta = buscar_gtfs(g, raices)
        if ruta is None:
            faltan.append(f"{g['carpeta']} ({g['sha256'][:10]})")
        else:
            encontrados[g['carpeta']] = (g['servicio'], ruta)
    if faltan:
        raise RedNoDisponible('Faltan GTFS de la red de referencia: ' + ', '.join(faltan) +
                              '. Usa el archivo de los recolectores (--gtfs) o --descargar si Moveuskadi aún los '
                              'publica igual.')
    return encontrados


def comprobar_destino(destino, prohibidas):
    """``ValueError`` si ``destino`` cae dentro de alguna carpeta de ``prohibidas`` o de un ``…/red/gtfs/…``."""
    real = Path(destino).resolve()
    partes = real.parts
    if any(partes[i:i + 2] == ('red', 'gtfs') for i in range(len(partes) - 1)):
        raise ValueError(f'{destino} está dentro de un archivo de GTFS (…/red/gtfs/…): elige otra carpeta')
    for p in prohibidas:
        p = Path(p).resolve()
        if real == p or p in real.parents:
            raise ValueError(f'{destino} está dentro de {p} (datos o archivo de GTFS): elige una carpeta aparte')


def descargar(manifiesto, destino, abrir=urlopen, avisar=print, prohibidas=(DATOS,)):
    """Baja a ``destino/<carpeta>/<sha256>.zip`` los GTFS del manifiesto y guarda solo los que casan con su huella.
    Devuelve los que no casan. Rechaza (``ValueError``) un destino dentro de ``prohibidas`` o de un archivo de GTFS.
    """
    from ..comun.identidad import USER_AGENT
    comprobar_destino(destino, prohibidas)
    distintos = []
    for g in manifiesto:
        carpeta = Path(destino) / g['carpeta']
        fichero = carpeta / f"{g['sha256']}.zip"
        if fichero.exists() and sha256_de(fichero) == g['sha256']:
            continue
        with abrir(Request(g['url'], headers={'User-Agent': USER_AGENT}), timeout=120) as r:
            cuerpo = r.read(MAX_GTFS_BYTES + 1)
        sha = hashlib.sha256(cuerpo).hexdigest()
        if len(cuerpo) > MAX_GTFS_BYTES or sha != g['sha256']:
            avisar(f"  {g['carpeta']}: Moveuskadi publica ahora otra versión ({sha[:10]}); no se guarda")
            distintos.append(g['carpeta'])
            continue
        carpeta.mkdir(parents=True, exist_ok=True)
        temporal = fichero.with_suffix('.tmp')
        temporal.write_bytes(cuerpo)
        temporal.replace(fichero)
    return distintos


def construir_red(bateria, raices):
    """La red del día de la batería (``bateria['fecha']``), con los GTFS de sus huellas."""
    feeds = localizar_gtfs(bateria['gtfs'], raices)
    return red_mod.construir(feeds, date.fromisoformat(bateria['fecha']), avisar=lambda *_: None)


# ------------------------------------------------------------------------------------------ métricas
def a_bordo(it):
    return sum(t.llegada - t.salida for t in it.tramos if t.tipo == 'viaje')


def rodeos(red, itinerarios, lat_d, lon_d):
    """Por opción: True si tiene un rodeo según la regla de #216 (respecto a la primera opción en vehículo; si la
    primera es ir andando, ir a bordo no se compara con 0 s)."""
    if not itinerarios:
        return []
    bordo_primera = next((a_bordo(it) for it in itinerarios if a_bordo(it)), 0)
    paradas = red['paradas']

    def lejos(pid):
        p = paradas[pid]
        return distancia_m(p['lat'], p['lon'], lat_d, lon_d)

    def rodeo(it):
        if a_bordo(it) > RODEO_BORDO_FACTOR * bordo_primera + RODEO_BORDO_MARGEN_S:
            return True
        return any(lejos(t.hasta) - lejos(t.desde) > RODEO_ALEJA_M for t in it.tramos if t.tipo == 'viaje')
    return [rodeo(it) for it in itinerarios]


def rodeos_justificados(itinerarios, marcas):
    """Por opción: True si es un rodeo que llega 10 min antes, o anda 600 m menos, que todas las sin rodeo."""
    directas = [it for it, m in zip(itinerarios, marcas) if not m]
    if not directas:
        return list(marcas)
    llega = min(it.llegada for it in directas)
    anda = min(it.caminando_m for it in directas)
    return [m and (it.llegada <= llega - RODEO_COMPENSA_S or it.caminando_m <= anda - RODEO_ANDA_MENOS_M)
            for it, m in zip(itinerarios, marcas)]


def andado_m(it):
    """Metros andados, con lo que se tarda en entrar y salir de las estaciones pasado a metros de calle: bajar al
    Topo también es andar (#486), y sin contarlo la batería tomaba por gemela el bus que evita la estación (#491)."""
    estacion_s = sum(t.llegada - t.salida if t.tipo == 'acceso' else sum(getattr(t, 'acceso', None) or (0, 0))
                     for t in it.tramos if t.tipo in ('pie', 'acceso'))
    return it.caminando_m + estacion_s * red_mod.VELOCIDAD_PIE / RODEO


def gemelas(itinerarios):
    """Por opción: True si otra mostrada sale después y llega igual o antes, sin más transbordos, y esta no anda
    (``andado_m``) al menos ``GEMELA_ANDA_MENOS_M`` menos que ella."""
    return [any(o is not it and o.salida > it.salida and o.llegada <= it.llegada and o.transbordos <= it.transbordos
                and andado_m(it) > andado_m(o) - GEMELA_ANDA_MENOS_M for o in itinerarios)
            for it in itinerarios]


def inicio_m(it):
    """Metros por la calle hasta el primer vehículo (0 si se empieza en la parada o no hay vehículo)."""
    t = it.tramos[0]
    if not any(x.tipo == 'viaje' for x in it.tramos) or t.tipo != 'pie':
        return 0
    return (t.metros or 0) * RODEO


def lejana(itinerarios, candidatas=None):
    """True si la primera opción empieza a más de ``LEJANA_M`` y otra a ``CERCANA_M`` o menos, con como mucho un
    transbordo, llega como mucho ``LEJANA_MARGEN_S`` después (#486). La otra se busca entre ``candidatas`` (las válidas
    del planificador antes de sus filtros) si las hay, y si no entre las enseñadas: comparar solo con lo que el filtro
    deja sale 0 por construcción cuando el filtro es el que quita la cercana (revisor en #499)."""
    if not itinerarios or inicio_m(itinerarios[0]) <= LEJANA_M:
        return False
    p = itinerarios[0]
    otras = itinerarios[1:] if candidatas is None else candidatas
    return any(o is not p and any(t.tipo == 'viaje' for t in o.tramos) and inicio_m(o) <= CERCANA_M
               and sum(t.tipo == 'viaje' for t in o.tramos) <= 2 and o.llegada <= p.llegada + LEJANA_MARGEN_S
               for o in otras)


def casa_patron(red, it, patron):
    """True si ``it`` es la opción que describe ``patron``: líneas en orden separadas por «+» («*», cualquiera), cada
    una con «@parada» opcional (la de subida, por el principio del nombre); con «=» delante, sin más vehículos."""
    exacto = patron.startswith('=')
    partes = patron.lstrip('=').split('+')
    viajes = [t for t in it.tramos if t.tipo == 'viaje']
    if len(viajes) < len(partes) or (exacto and len(viajes) != len(partes)):
        return False
    for parte, t in zip(partes, viajes):
        linea, _, parada = parte.partition('@')
        if linea != '*' and red['patrones'][t.patron]['linea'] != linea:
            return False
        if parada and not red['paradas'][t.desde]['nombre'].startswith(parada):
            return False
    return True


def describir(red, it):
    partes = []
    for t in it.tramos:
        if t.tipo == 'viaje':
            partes.append(red['patrones'][t.patron]['linea'])
        elif (t.metros or 0) >= 100:
            partes.append(f'{t.metros} m')
    return ' + '.join(partes) or 'a pie'


def medir_viaje(red, plan, viaje, n=3):
    o, d = viaje['origen'], viaje['destino']
    salida = hm_a_s(viaje['hora'])
    t0 = time.perf_counter()
    # las candidatas antes de los filtros, si el planificador las da (``traza``, #499; las versiones antiguas no)
    traza = {} if 'traza' in inspect.signature(plan.opciones).parameters else None
    its = plan.opciones(o['lat'], o['lon'], d['lat'], d['lon'], salida, n, **({} if traza is None else {'traza': traza}))
    ms = (time.perf_counter() - t0) * 1000
    marcas = rodeos(red, its, d['lat'], d['lon'])
    justificados = rodeos_justificados(its, marcas)
    dobles = gemelas(its)
    llegada_maps = hm_a_s(viaje['maps']['llegada'])
    # Maps da horas en minutos enteros: nuestra llegada se compara igual, truncada al minuto como se muestra
    # (sin esto, hasta 59 s de diferencia decidían si un viaje entraba en el límite de 5 min)
    acepta = viaje.get('acepta')
    return {
        'id': viaje['id'], 'ms': round(ms),
        'acierta': (any(casa_patron(red, its[0], p) for p in acepta) if its else False) if acepta else None,
        'lejana': lejana(its, (traza or {}).get('validas')),
        'retraso_s': its[0].llegada // 60 * 60 - llegada_maps if its else None,
        'rodeos': sum(marcas), 'rodeos_sin_justificar': sum(m and not j for m, j in zip(marcas, justificados)),
        'gemelas': sum(dobles),
        'opciones': [{'salida': s_a_hm(it.salida), 'llegada': s_a_hm(it.llegada), 'lineas': describir(red, it),
                      'transbordos': it.transbordos, 'andar_m': it.caminando_m, 'rodeo': m, 'gemela': g}
                     for it, m, g in zip(its, marcas, dobles)],
    }


def salida_mas_tarde(plan, viaje, primera, llegada_max, paso=LLEGAR_BARRIDO_S):
    """«Llegar a» (#503): la opción más tardía que encuentra un barrido en modo salida cada ``paso`` segundos, desde la
    salida de ``primera`` hasta ``llegada_max``, que llega a tiempo, sale más de 2 min después que ``primera``, no anda
    más de 5 min más ni tiene más transbordos; o None. Mide «llegar a» contra otra búsqueda, no contra sí misma."""
    from .raptor import a_pie_s
    o, d = viaje['origen'], viaje['destino']
    mejor, t = None, primera.salida + 180
    while t < llegada_max:
        for r in plan.opciones(o['lat'], o['lon'], d['lat'], d['lon'], t, 3):
            if (any(x.tipo == 'viaje' for x in r.tramos) and r.llegada <= llegada_max and r.salida > primera.salida + 120
                    and a_pie_s(r) <= a_pie_s(primera) + 300 and r.transbordos <= primera.transbordos
                    and (mejor is None or r.salida > mejor.salida)):
                mejor = r
        t += paso
    return mejor


def medir_llegar(plan, viaje, minutos):
    """Para «llegar a» a la hora del viaje + ``minutos`` (#503): {'id', 'llegada_max', 'tarde' (opciones que llegan
    después), 'mas_tarde' (la salida más tardía del barrido, si hay una que mejora la primera)}."""
    o, d = viaje['origen'], viaje['destino']
    lim = hm_a_s(viaje['hora']) + minutos * 60
    its = plan.opciones(o['lat'], o['lon'], d['lat'], d['lon'], 0, 3, llegada_max=lim)
    lim = hasta_el_minuto(lim)                  # como en ``opciones``: vale todo el minuto que se enseña
    con = [it for it in its if any(t.tipo == 'viaje' for t in it.tramos)]
    otra = salida_mas_tarde(plan, viaje, con[0], lim) if con else None
    return {'id': viaje['id'], 'llegada_max': s_a_hm(lim), 'tarde': sum(it.llegada > lim for it in its),
            'primera': f'{s_a_hm(con[0].salida)}–{s_a_hm(con[0].llegada)}' if con else None,
            'mas_tarde': f'{s_a_hm(otra.salida)}–{s_a_hm(otra.llegada)}' if otra else None}


def lineas_en_red(red, lineas):
    """Las líneas de la primera opción de Maps que no están en nuestra red ese día."""
    hay = {p['linea'] for p in red['patrones']}
    return [linea for linea in lineas if linea not in hay]


def veredicto(bateria, resultados):
    """Resumen frente al objetivo de #227 para los resultados de un planificador."""
    obj = bateria['objetivo']
    principales = {v['id'] for v in bateria['viajes'] if v['principal']}
    retrasos = [r['retraso_s'] for r in resultados if r['id'] in principales]
    sin_opcion = sum(1 for x in retrasos if x is None)
    dentro = sum(1 for x in retrasos if x is not None and x <= obj['principales_max_retraso_s'])
    muy_tarde = sum(1 for x in retrasos if x is None or x > obj['nunca_mas_de_s'])
    rodeo = sum(r['rodeos'] for r in resultados)
    gemela = sum(r['gemelas'] for r in resultados)
    juzgados = [r['acierta'] for r in resultados if r.get('acierta') is not None]
    criterio = sum(juzgados) >= obj.get('criterio_minimo', 0)
    lejanas = sum(1 for r in resultados if r.get('lejana'))
    return {'criterio': f'{sum(juzgados)} de {len(juzgados)}' if juzgados else '—', 'lejanas': lejanas,
            'principales': len(retrasos), 'dentro': dentro, 'mas_de_10': muy_tarde, 'sin_opcion': sin_opcion,
            'rodeos': rodeo, 'rodeos_sin_justificar': sum(r['rodeos_sin_justificar'] for r in resultados),
            'gemelas': gemela,
            'cumple': (dentro >= obj['principales_minimo_dentro'] and muy_tarde == 0 and rodeo == 0 and gemela == 0
                       and criterio and lejanas == 0)}


def minutos(s):
    if s is None:
        return '—'
    m = round(s / 60)
    return f'{m:+d}' if m else '0'


def informe(bateria, red, por_planificador):
    """Tabla Markdown: Maps frente a cada planificador, y el veredicto de cada uno."""
    nombres = list(por_planificador)
    l = [f"# Batería de referencia frente a Google Maps · red del {bateria['fecha']}", '',
         '| Viaje | Hora | Maps | ' + ' | '.join(nombres) + ' |',
         '| --- | --- | --- | ' + ' | '.join('---' for _ in nombres) + ' |']
    for i, v in enumerate(bateria['viajes']):
        m = v['maps']
        celdas = []
        for n in nombres:
            r = por_planificador[n][i]
            if not r['opciones']:
                celdas.append('sin opción')
                continue
            p = r['opciones'][0]
            marcas = ''.join(['' if not r['rodeos'] else f" · {r['rodeos']} rodeo(s)",
                              '' if not r['gemelas'] else f" · {r['gemelas']} gemela(s)"])
            marcas += {True: ' · ✔ criterio', False: ' · ✘ criterio', None: ''}[r.get('acierta')]
            marcas += ' · lejana' if r.get('lejana') else ''
            celdas.append(f"{p['salida']}–{p['llegada']} {p['lineas']} (**{minutos(r['retraso_s'])}**){marcas}")
        faltan = lineas_en_red(red, m['lineas'])
        aviso = f" (no en la red: {', '.join(faltan)})" if faltan else ''
        l.append(f"| {v['id']}{'' if v['principal'] else ' (extra)'} {v['nombre']} | {v['hora']} | "
                 f"{m['salida']}–{m['llegada']} {' + '.join(m['lineas'])}{aviso} | " + ' | '.join(celdas) + ' |')
    l += ['', 'Entre paréntesis, minutos de llegada de nuestra primera opción frente a la de Maps (negativo: antes), '
              'comparadas en minutos enteros como las da Maps (nuestra hora truncada al minuto, igual que se muestra).',
          '', '| Planificador | Principales ≤ 5 min | > 10 min o sin opción | Rodeos (sin justificar) | Gemelas | '
          'Criterio | Lejanas | Opciones por viaje | Consulta media | Cumple |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for n in nombres:
        ve = veredicto(bateria, por_planificador[n])
        total = max(1, len(por_planificador[n]))
        media = sum(r['ms'] for r in por_planificador[n]) / total
        opciones = sum(len(r['opciones']) for r in por_planificador[n]) / total
        l.append(f"| {n} | {ve['dentro']} de {ve['principales']} | {ve['mas_de_10']} | {ve['rodeos']} "
                 f"({ve['rodeos_sin_justificar']}) | {ve['gemelas']} | {ve['criterio']} | {ve['lejanas']} | "
                 f"{opciones:.1f} | {media:.0f} ms | "
                 f"{'sí' if ve['cumple'] else 'no'} |")
    return '\n'.join(l)


# ------------------------------------------------------------------------------------------ orden
def cargar_raptor(ruta, nombre):
    """Carga otro ``raptor.py`` (p. ej. el de una rama, sacado con ``git show``) como módulo del paquete, para
    que sus imports relativos (``..red_multimodal``) resuelvan contra este árbol."""
    nombre_modulo = f'plataforma.planificador._raptor_{nombre}'
    spec = importlib.util.spec_from_file_location(nombre_modulo, ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre_modulo] = modulo          # dataclasses lo busca ahí mientras se ejecuta
    try:
        spec.loader.exec_module(modulo)
    except BaseException:
        del sys.modules[nombre_modulo]
        raise
    return modulo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--gtfs', type=Path, action='append',
                    help='archivo de GTFS con la estructura de los recolectores (repetible; por defecto '
                         'datos/operadores)')
    ap.add_argument('--descargar', type=Path, metavar='CARPETA',
                    help='baja a CARPETA los GTFS que falten si casan con la huella (nunca dentro de los datos ni del '
                         'archivo de GTFS)')
    ap.add_argument('--red', type=Path, help='red ya construida (red-AAAAMMDD.json.gz) del día de la batería')
    ap.add_argument('--raptor', action='append', default=[], metavar='NOMBRE=RUTA',
                    help='otro raptor.py a comparar con el actual (repetible)')
    ap.add_argument('--json', type=Path, help='escribe aquí los resultados completos')
    ap.add_argument('--llegar', type=int, metavar='MIN',
                    help='mide también «llegar a» la hora de cada viaje + MIN minutos, contra un barrido (#503)')
    ap.add_argument('--bateria', type=Path, default=FICHERO)
    ap.add_argument('--calles', type=Path, metavar='RUTA',
                    help='grafo de calles (calles-vN.bin de ``python -m plataforma.planificador.pie``) para los '
                         'planificadores que lo admiten (#255); sin él, los paseos van en línea recta')
    args = ap.parse_args(argv)
    bateria = cargar_bateria(args.bateria)
    raices = list(args.gtfs or [])
    if args.descargar:
        try:
            distintos = descargar(pendientes(bateria['gtfs'], raices), args.descargar,
                                  prohibidas=(DATOS, *raices))
        except ValueError as exc:
            print(f'--descargar: {exc}', file=sys.stderr)
            return 2
        raices.append(args.descargar)
        if distintos:
            print(f"Moveuskadi ya publica otra versión de: {', '.join(distintos)}", file=sys.stderr)
    if not raices:
        raices = [DATOS / 'operadores']
    if args.red:
        red = red_mod.cargar(args.red)
        if red.get('fecha') != bateria['fecha']:
            ap.error(f"la red es del {red.get('fecha')} y la batería del {bateria['fecha']}")
    else:
        try:
            red = construir_red(bateria, raices)
        except RedNoDisponible as exc:
            print(exc, file=sys.stderr)
            return 2
    from . import raptor
    modulos = {'actual': raptor}
    for texto in args.raptor:
        nombre, _, ruta = texto.partition('=')
        if not nombre or not ruta:
            ap.error(f'--raptor espera NOMBRE=RUTA: {texto}')
        modulos[nombre] = cargar_raptor(Path(ruta), nombre)
    calles = None
    if args.calles:
        from . import pie
        calles = pie.Calles(pie.Grafo.cargar(args.calles))
        calles.medir_transbordos(red)
    resultados = {}
    for nombre, modulo in modulos.items():
        admite = 'calles' in inspect.signature(modulo.Planificador).parameters
        plan = modulo.Planificador(red, calles=calles) if calles and admite else modulo.Planificador(red)
        resultados[nombre] = [medir_viaje(red, plan, v) for v in bateria['viajes']]
        if args.llegar is not None and 'llegada_max' in inspect.signature(plan.opciones).parameters:
            llegar = [medir_llegar(plan, v, args.llegar) for v in bateria['viajes']]
            peores = [x for x in llegar if x['mas_tarde'] or x['tarde']]
            print(f"«Llegar a» +{args.llegar} min ({nombre}): {len(peores)} de {len(llegar)} con una salida más tarde "
                  f"que llega a tiempo o con opciones tarde: "
                  + '; '.join(f"{x['id']} ({x['llegada_max']}: {x['primera']} frente a {x['mas_tarde']}, "
                              f"{x['tarde']} tarde)" for x in peores))
            for r, x in zip(resultados[nombre], llegar):
                r['llegar'] = x
    print(informe(bateria, red, resultados))
    if args.json:
        args.json.write_text(json.dumps({'fecha': bateria['fecha'], 'resultados': resultados},
                                        ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if all(veredicto(bateria, r)['cumple'] for r in resultados.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
