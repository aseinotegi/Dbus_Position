"""API del planificador multimodal (servicio ``planificador``).

  GET /salud
  GET /api/v1/lugares?q=gros                          buscador de lugares (euskera y castellano); cerca=lat,lon
      (opcional, posición del usuario o del origen): los nombres repetidos en varios municipios, por cercanía
  GET /api/v1/planificar?desde=Gros&hasta=Tolosa      viajes con horas previstas (hoy) o programadas
      desde / hasta: id de lugar del buscador («L» + 10 hex), «lat,lon» o texto · hora=HH:MM · fecha=AAAA-MM-DD
      · opciones=3. El id de lugar vale para cualquier fecha admitida: si ese día el lugar no tiene paradas, se va
      desde sus coordenadas. Un id que no es de ningún lugar conocido: 404 «Lugar desconocido» (buscarlo otra vez).
      Horas de 24:00 en adelante: madrugada del día siguiente (búhos). Otro día: solo horario programado.
      503 con Retry-After si la red de ese día aún se prepara (se prepara aparte, nunca en la petición).
  GET /api/v1/estado                                  redes cargadas y último refresco del tiempo real
  GET /api/v1/paradas                                 todas las paradas de hoy para el mapa (también sin viajes hoy)
  GET /api/v1/parada?id=dbus:135                      próximas salidas por línea (``lineas``, 2 h) y todas las líneas
      de la parada aunque no circulen (``lineas_parada``: [{operador_id, grupo, linea}], #520)
  GET /api/v1/avisos                                  avisos de los operadores (Dbus por RSS, Renfe por GTFS-RT) y de
      Garaiz (horarios sin publicar); cada aviso trae ``operador`` (id) y ``grupo``
  GET /api/v1/bici                                    estaciones de dBizi con bicis y huecos libres (tiempo real)
  GET /api/v1/bidegorris                              bidegorris de Gipuzkoa (GeoJSON de OpenStreetMap)
  GET /api/v1/vias                                    vías de tren de Gipuzkoa por operador (GeoJSON de OpenStreetMap)
"""

from __future__ import annotations

import math
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from fastapi.middleware.gzip import GZipMiddleware

from ..comun import identidad
from ..comun.config import DATOS
from ..red_multimodal import paradas as paradas_mod
from ..red_multimodal.red import RODEO, hora as hhmm
from ..tiempo_real.previsto import LOCAL
from . import bici as bici_mod
from . import criterio as criterio_mod
from . import horarios as horarios_mod
from . import lineas as lineas_mod
from . import osm as osm_mod
from . import vias as vias_mod
from .raptor import etiquetas, segundos_a_pie
from .servicio import FichaEnPreparacion, RedEnPreparacion, Servicio

MODOS = {'bus': 'Bus', 'tren': 'Tren', 'metro': 'Metro', 'tranvía': 'Tranvía', 'funicular': 'Funicular'}


def operador_texto(op):
    return 'Lurraldebus' if op.startswith('lurraldebus') else paradas_mod.OPERADOR_NOMBRE.get(op, op)


def color_linea(c):
    """Color publicado de la línea, o None si no sirve para pintar (Dbus declara todas sus líneas en blanco)."""
    c = (c or '').strip().lstrip('#')
    if len(c) != 6:
        return None
    try:
        r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None
    return None if 0.299 * r + 0.587 * g + 0.114 * b > 215 else '#' + c.upper()


def edad_dato(paso, ahora_ts):
    """Segundos desde el último dato del operador sobre el viaje de un paso (#537 D): Renfe y Euskotren, desde la
    última lectura del feed en que salió; Dbus, desde su último GPS. None en los pasos de horario."""
    if not paso.get('tiempo_real') or paso.get('dato_ts') is None:
        return None
    return max(0, round(ahora_ts - paso['dato_ts']))


def punto(red, pid, lat=None, lon=None, texto=None):
    if pid in ('origen', 'destino'):
        return {'id': pid, 'nombre': texto or pid, 'lat': lat, 'lon': lon}
    p = red['paradas'][pid]
    return {'id': pid, 'nombre': p['nombre'], 'municipio': p.get('municipio'), 'etiqueta': paradas_mod.etiqueta(red, pid),
            'lat': p['lat'], 'lon': p['lon']}


# Id de lugar: «L» + 10 hexadecimales (paradas.id_lugar; 40 si colisiona) o el antiguo «L» + número de orden
ID_LUGAR = re.compile(r'^L(?:[0-9a-f]{10}|[0-9a-f]{40}|\d+)$')


def resolver(servicio, red, valor):
    """(lat, lon, descripción, paradas del lugar) desde un id de lugar, «lat,lon» o un texto.

    El id viene del buscador (red de hoy) y ``red`` es la del día pedido: si ahí no está, se usa el lugar del
    buscador con las paradas suyas que existan ese día (ninguna: se sale andando desde sus coordenadas)."""
    valor = (valor or '').strip()
    if valor in red.get('lugares', {}):
        l = red['lugares'][valor]
        return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']}", l['paradas']
    if ID_LUGAR.match(valor):
        l = servicio.lugar(valor) if servicio else None
        if l is None:
            raise HTTPException(404, 'Lugar desconocido: búscalo otra vez.')
        de_ese_dia = [p for p in l['paradas'] if p in red['paradas']]
        return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']}", de_ese_dia or None
    try:
        lat, lon = (float(x) for x in valor.split(','))
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise HTTPException(422, 'Coordenadas fuera de rango')
        return lat, lon, 'Ubicación elegida', None
    except ValueError:
        pass
    encontrados = servicio.lugares(valor, 1, red) if servicio else paradas_mod.buscar(red, valor, 1)
    if not encontrados:
        raise HTTPException(404, f'No encuentro «{valor}». Prueba con una calle, un barrio, una parada o un municipio.')
    l = encontrados[0]
    if l.get('id') in red.get('lugares', {}):
        return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']}", red['lugares'][l['id']]['paradas']
    return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']}" if l.get('municipio') else l['nombre'], None


_RECORRIDOS = {}


def trazo_por_calle(red, pat, i_sube, i_baja):
    """Puntos del trazado de la línea entre la parada de subida y la de bajada; rectas entre paradas si no hay."""
    ids = pat['paradas'][i_sube:i_baja + 1]
    rectas = [[red['paradas'][p]['lat'], red['paradas'][p]['lon']] for p in ids]
    puntos = red.get('trazados', {}).get(pat.get('trazado') or '')
    if not puntos or len(puntos) < 2:
        return rectas
    from ..red_de_transporte.recorrido import Recorrido
    clave = (red['fecha'], pat['trazado'])
    rec = _RECORRIDOS.get(clave)
    if rec is None:
        if len(_RECORRIDOS) > 2000:
            _RECORRIDOS.clear()
        rec = _RECORRIDOS[clave] = Recorrido(puntos, [])
    try:
        m1, _r, d1 = rec.situar(*rectas[0])
        delante = [c for c in rec.candidatos(*rectas[-1], max_dist=150) if c[0] > m1 and c[2] <= 150]
    except ValueError:
        return rectas
    if d1 > 150 or not delante:
        return rectas
    m2 = min(delante, key=lambda c: c[0])[0]            # la primera vez que el trazado pasa por la parada de bajada
    medio = [[round(a, 6), round(b, 6)] for a, b in (rec.punto_en(m) for m in rec.acum if m1 < m < m2)]
    return [rectas[0], *medio, rectas[-1]]


def metros_a_pie(metros):
    """Metros que se andan de verdad: el planificador guarda la recta equivalente (``a_pie`` la pasa a tiempo)."""
    return round((metros or 0) * RODEO)


def itinerario_json(red, plan, it, origen, destino, con_tiempo_real=True):
    """Un itinerario para la API. Sin ``con_tiempo_real`` (otro día), ningún tramo lleva horas previstas."""
    tramos = []
    for t in it.tramos:
        desde = punto(red, t.desde, *origen) if t.desde == 'origen' else punto(red, t.desde)
        hasta = punto(red, t.hasta, *destino) if t.hasta == 'destino' else punto(red, t.hasta)
        base = {'tipo': t.tipo, 'desde': desde, 'hasta': hasta, 'salida': hhmm(t.salida), 'llegada': hhmm(t.llegada),
                'minutos': round((t.llegada - t.salida) / 60)}
        if t.tipo == 'acceso':
            # entrar o salir de una estación (#486): tramo propio, de la calle al andén o al revés
            base.update(modo='acceso', accion=t.accion, estacion=desde['nombre'], estacion_id=t.desde,
                        duracion_s=t.llegada - t.salida)
        elif t.tipo == 'pie':
            # metros que cuadran con los minutos (#255): los de la calle, o la recta × ``RODEO`` si no hay grafo
            base.update(metros=metros_a_pie(t.metros), trazo=[[desde['lat'], desde['lon']], [hasta['lat'], hasta['lon']]])
            if t.trazado:
                base['trazado'] = t.trazado
        else:
            pat = plan.patrones[t.patron]['datos']
            v = pat['viajes'][t.viaje]
            tr = v.get('tiempo_real') if con_tiempo_real else None
            ids = pat['paradas'][t.i_sube:t.i_baja + 1]
            base.update(intermedias=[{'nombre': red['paradas'][pid]['nombre'], 'hora': hhmm(v['llegadas'][i])}
                                     for i, pid in enumerate(pat['paradas']) if t.i_sube < i < t.i_baja],
                        modo=pat['modo'], modo_texto=MODOS.get(pat['modo'], pat['modo']), linea=pat['linea'],
                        color=color_linea(pat.get('color')),
                        operador=operador_texto(pat['operador']), destino_linea=pat['destino'],
                        paradas=t.i_baja - t.i_sube,
                        trazo=trazo_por_calle(red, pat, t.i_sube, t.i_baja),
                        tiempo_real=tr)
            horarios_mod.con_estimado(base, red, pat['operador'])      # festivo estimado como domingo (#494)
            if tr:
                sp, lp = v['salidas_prog'][t.i_sube], v['llegadas_prog'][t.i_baja]
                base.update(salida_programada=hhmm(sp), llegada_programada=hhmm(lp),
                            retraso_salida_min=round((t.salida - sp) / 60), retraso_llegada_min=round((t.llegada - lp) / 60))
        tramos.append(base)
    vehiculos = [x for x in tramos if x['tipo'] == 'viaje']
    return {'salida': hhmm(it.salida), 'llegada': hhmm(it.llegada), 'duracion_min': round((it.llegada - it.salida) / 60),
            'transbordos': it.transbordos, 'caminando_m': metros_a_pie(it.caminando_m),
            'con_tiempo_real': sum(1 for x in vehiculos if x.get('tiempo_real')), 'vehiculos': len(vehiculos),
            **a_pie_json(it), 'rol': it.rol, 'alcance': alcance_json(red, it),
            # #491: el mismo recorrido más tarde (subiendo y bajando en las mismas paradas), sin repetirlo como opción
            'siguientes': [{'salida': hhmm(s), 'llegada': hhmm(ll), 'lineas': list(lin)}
                           for s, ll, lin in (it.siguientes or ())],
            'tramos': tramos}


def a_pie_json(it):
    """Metros (por la calle) y segundos a pie al principio (hasta el primer vehículo), al final (desde el último) y en
    total (#486). Los segundos incluyen entrar y salir de las estaciones; los metros, no. Sin vehículo, los tres son el
    paseo entero."""
    def suma(tramos):
        m = sum(metros_a_pie(t.metros) for t in tramos if t.tipo == 'pie')
        return m, sum(segundos_a_pie(t) if t.tipo == 'pie' else t.llegada - t.salida for t in tramos)
    andar = [t for t in it.tramos if t.tipo in ('pie', 'acceso')]
    viajes = [k for k, t in enumerate(it.tramos) if t.tipo == 'viaje']
    if not viajes:
        mi, si = mf, sf = suma(andar)
    else:
        mi, si = suma(it.tramos[:viajes[0]])
        mf, sf = suma(it.tramos[viajes[-1] + 1:])
    return {'a_pie_inicio_m': mi, 'a_pie_inicio_s': si, 'a_pie_final_m': mf, 'a_pie_final_s': sf,
            'a_pie_total_m': metros_a_pie(it.caminando_m), 'a_pie_total_s': suma(andar)[1]}


def alcance_json(red, it):
    """El bus ya había pasado por una parada cercana y se alcanza en otra (#486), o None."""
    a = it.alcance
    if not a:
        return None
    return {'parada_cercana_id': a['parada'], 'parada_cercana': red['paradas'][a['parada']]['nombre'],
            'paso_cercana': hhmm(a['paso']), 'parada_alcance_id': a['alcanza'],
            'parada_alcance': red['paradas'][a['alcanza']]['nombre']}


def crear_app(servicio=None, estaciones_bici=None, bidegorris=None, vias=None):
    servicio = servicio or Servicio(tiempo_real=os.environ.get('PLANIFICADOR_TIEMPO_REAL', '1') != '0')
    estaciones_bici = estaciones_bici or bici_mod.Estaciones()
    # El del callejero: una descarga por semana para todo (#241)
    extracto = servicio.extracto if isinstance(servicio, Servicio) else osm_mod.Extracto(DATOS / 'osm')
    bidegorris = bidegorris or bici_mod.Bidegorris(DATOS / 'bici' / 'bidegorris.geojson', extracto)
    vias = vias or bici_mod.CapaOSM(DATOS / 'vias' / vias_mod.ARCHIVO, extracto, extraer=vias_mod.vias_de_pbf,
                                    min_rasgos=vias_mod.MIN_VIAS, anterior=DATOS / 'vias' / vias_mod.ANTERIOR)

    @asynccontextmanager
    async def lifespan(app):
        servicio.arrancar()
        yield
        servicio.parar.set()

    app = FastAPI(title=f'{identidad.NOMBRE} · Planificador', version='1.0.0', lifespan=lifespan,
                  contact=identidad.CONTACTO,
                  description=f'Planificador multimodal de {identidad.NOMBRE} ({identidad.WEB}). Viajes con todos los operadores; horas previstas donde hay tiempo real.')
    app.state.servicio = servicio
    app.add_middleware(GZipMiddleware, minimum_size=1000)   # la lista de paradas pesa ~1 MB sin comprimir

    @app.get('/salud')
    def salud():
        e = servicio.estado()
        if not e['ok']:
            raise HTTPException(503, 'Red todavía no cargada')
        return e

    @app.get('/api/v1/estado')
    def estado():
        e = servicio.estado()
        capas = {nombre: c.estado() for nombre, c in (('vias', vias), ('bidegorris', bidegorris))
                 if isinstance(c, bici_mod.CapaOSM)}
        if isinstance(e, dict) and capas:
            e = {**e, 'osm': {**capas, **e.get('osm', {})}}
        return e

    @app.get('/api/v1/lugares')
    def lugares(q: str = Query(..., min_length=2, max_length=80), n: int = Query(8, ge=1, le=20),
                cerca: str | None = Query(None, max_length=40, pattern=r'^-?\d{1,3}(\.\d+)?,-?\d{1,3}(\.\d+)?$')):
        """``cerca=lat,lon`` (opcional): posición del usuario o del origen; los nombres repetidos van por cercanía."""
        punto = None
        if cerca:
            punto = tuple(float(x) for x in cerca.split(','))
            if not (-90 <= punto[0] <= 90 and -180 <= punto[1] <= 180):
                raise HTTPException(422, 'cerca fuera de rango')
        return {'lugares': servicio.lugares(q, n, cerca=punto) if punto else servicio.lugares(q, n)}

    @app.get('/api/v1/paradas')
    def paradas():
        """Todas las paradas de hoy para el mapa: [id, nombre, municipio, lat, lon, grupo, tipo]."""
        fecha, lista = servicio.paradas_mapa()
        return {'fecha': fecha, 'campos': ['id', 'nombre', 'municipio', 'lat', 'lon', 'grupo', 'tipo'],
                'paradas': lista}

    @app.get('/api/v1/parada')
    def parada(id: str = Query(..., min_length=3, max_length=120, pattern=r'^[\w.\-]+:[\w.:\- ]+$')):
        """Lo que falta para cada línea en una parada de cualquier operador (hora prevista si hay tiempo real).

        ``lineas``: solo las que salen en las próximas 2 h. ``lineas_parada`` (añadido en #520, v1 sin romper nada):
        [{operador_id, grupo, linea}] de todas las líneas que pasan por la parada según el GTFS vigente, también sin
        salidas próximas o sin servicio hoy, en orden natural; para emparejar avisos por ``operador_id`` y línea.
        Una parada sin ningún viaje hoy sigue existiendo (200, ``lineas`` vacía); 404 solo si no es de ningún GTFS."""
        r = servicio.salidas_parada(id)
        if r is None:
            raise HTTPException(404, 'Parada desconocida')
        p, grupos, ahora_s = r
        ahora_ts = time.time()
        return {'id': id, 'nombre': p['nombre'], 'municipio': p.get('municipio'),
                'operador': operador_texto(p['operador']), 'hora_local': hhmm(ahora_s)[:5],
                # todas las líneas de la parada, aunque no tengan salidas próximas ni servicio hoy (#520)
                'lineas_parada': p.get('lineas_parada', []),
                'lineas': [{'linea': g['linea'], 'destino': g['destino'], 'operador': operador_texto(g['operador']),
                            'operador_id': g['operador'],
                            'grupo': g['grupo'], 'modo': MODOS.get(g['modo'], g['modo']),
                            'color': color_linea(g['color']),
                            'pasos': [{'minutos': max(0, round((x['salida_s'] - ahora_s) / 60)),
                                       # hora del reloj (#479): la madrugada siguiente es «00:21», no «24:21»
                                       'hora': lineas_mod.hhmm(x['salida_s']), 'programada': lineas_mod.hhmm(x['programada_s']),
                                       'retraso_s': x['salida_s'] - x['programada_s'],
                                       'tiempo_real': bool(x['tiempo_real']),
                                       # s desde el último dato del operador sobre ese viaje; None sin tiempo real
                                       # (#537 D), calculados al responder: las previsiones se refrescan cada 30 s
                                       'edad_s': edad_dato(x, ahora_ts),
                                       'pasando': bool(x.get('pasando')), 'viaje': x.get('viaje'),
                                       'posicion': bool(x['tiempo_real'])} for x in g['pasos']],
                            # festivo que el operador no marca: horario de domingo, estimado (#494)
                            **({'servicio_estimado': g['servicio_estimado']} if g.get('servicio_estimado') else {})}
                           for g in grupos]}

    @app.get('/api/v1/lineas')
    def lineas(grupo: str | None = Query(None, pattern=r'^(dbus|lurraldebus|euskotren|renfe|urbano)$'),
               dias: int = Query(1, ge=1, le=7)):
        """Líneas con servicio hoy, de todos los operadores o de un grupo. Con ``dias`` > 1, también las que solo
        circulan algún otro día de esa ventana (búhos), con ``dias`` (fechas con servicio) y ``servicio_hoy``."""
        fecha, lista = servicio.lineas(grupo, dias)
        return {'fecha': fecha, 'lineas': [dict(l, operador_nombre=operador_texto(l['operador']),
                                                color=color_linea(l['color'])) for l in lista]}

    @app.get('/api/v1/linea')
    def linea(operador: str = Query(..., max_length=60, pattern=r'^[\w.\-]+$'),
              linea: str = Query(..., max_length=40, pattern=r'^[\w.\- ]+$')):
        """Una línea: recorrido y paradas por sentido, próximas salidas y horario del día."""
        try:
            d = servicio.linea(operador, linea)
        except FichaEnPreparacion:
            raise HTTPException(503, 'La ficha de ese día aún se está preparando', headers={'Retry-After': '60'})
        if d is None:
            raise HTTPException(404, 'Línea desconocida')
        return dict(d, operador_nombre=operador_texto(operador), color=color_linea(d['color']))

    @app.get('/api/v1/horario')
    def horario(operador: str = Query(..., max_length=60, pattern=r'^[\w.\-]+$'),
                linea: str = Query(..., max_length=40, pattern=r'^[\w.\- ]+$'),
                fecha: date | None = Query(None)):
        """Horario programado de una línea un día (de hoy a 6 días vista): horas en cada parada de cada sentido, y
        salidas de cada día con su estado (normal, reducido o sin servicio).

        «Hoy» es el día del reloj en Madrid, como en ``planificar`` (#480): ``hoy`` lo dice en la respuesta y la fila
        de días empieza en él. Cada salida va en el día del reloj en que ocurre (``horarios.extraer``)."""
        hoy = datetime.now(LOCAL).date()
        fecha = fecha or hoy
        if not hoy <= fecha < hoy + timedelta(days=horarios_mod.DIAS):
            raise HTTPException(422, f'La fecha va de hoy a {horarios_mod.DIAS - 1} días vista')
        try:
            d = servicio.horario(operador, linea, fecha, hoy=hoy)
        except LookupError:
            raise HTTPException(503, 'El horario de ese día aún se está preparando', headers={'Retry-After': '60'})
        if d is None:
            raise HTTPException(404, 'Línea desconocida')
        return dict(d, operador_nombre=operador_texto(operador), hoy=hoy.isoformat())

    @app.get('/api/v1/favoritas')
    def favoritas(l: list[str] = Query(...),
                  lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180)):
        """Líneas favoritas (``l=operador:linea``, hasta 12): parada más cercana en cada sentido y próximas salidas."""
        if len(l) > lineas_mod.MAX_FAVORITAS:
            raise HTTPException(422, f'Como mucho {lineas_mod.MAX_FAVORITAS} favoritas')
        if (lat is None) != (lon is None):
            raise HTTPException(422, 'lat y lon van juntas')
        pedidas = []
        for x in l:
            if len(x) > 100 or not re.fullmatch(r'[\w.\-]+:[\w.\- ]+', x):
                raise HTTPException(422, 'Cada favorita es operador:linea')
            pedidas.append(tuple(x.split(':', 1)))
        return {'favoritas': [dict(f, operador_nombre=operador_texto(f['operador']), color=color_linea(f.get('color')))
                              for f in servicio.favoritas(pedidas, lat, lon)]}

    @app.get('/api/v1/tramo')
    def tramo(viaje: str = Query(..., min_length=1, max_length=120, pattern=r'^[\w.:\- ]+$'),
              parada: str = Query(..., min_length=3, max_length=120, pattern=r'^[\w.\-]+:[\w.:\- ]+$'),
              lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
              desde: str | None = Query(None, min_length=1, max_length=120, pattern=r'^[\w.:\- ]+$')):
        """Recorrido del vehículo de un viaje hasta una parada, por el trazado de ese viaje (al estilo Uber). Con
        ``desde``: el vehículo aún hace ese viaje (el anterior de su coche) y el recorrido lo encadena. Sin
        ``lat``/``lon`` (viaje sin posición): el recorrido según horario, con ``programado: true``."""
        if (lat is None) != (lon is None) or (desde and lat is None):
            raise HTTPException(422, 'lat y lon van juntos, y desde exige la posición del vehículo')
        t = servicio.tramo(viaje, parada, lat, lon, desde=desde)
        if t is None:
            raise HTTPException(404, 'Sin recorrido: el vehículo ya pasó, el viaje terminó o no se conoce')
        return t

    GRUPO = r'^(dbus|lurraldebus|euskotren|renfe|urbano)$'
    ESTACION = r'^[^<>{}]{1,120}$'          # nombres de estación: cualquier letra, sin marcas de código

    @app.get('/api/v1/estaciones')
    def estaciones(grupo: str = Query(..., pattern=GRUPO)):
        """Estaciones (por nombre, sin andenes repetidos) del grupo, para el «¿De dónde a dónde?»."""
        return {'estaciones': servicio.estaciones(grupo)}

    @app.get('/api/v1/directos')
    def directos(grupo: str = Query(..., pattern=GRUPO), desde: str = Query(..., max_length=120, pattern=ESTACION),
                 hasta: str = Query(..., max_length=120, pattern=ESTACION),
                 lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180)):
        """Próximos viajes directos de ``desde`` a ``hasta`` (estación o pueblo) con su línea, salida y llegada. Con
        ``lat``/``lon``: desde un pueblo sale de la parada más cercana a ti y dice a cuánto está."""
        if (lat is None) != (lon is None):
            raise HTTPException(422, 'lat y lon van juntas')
        r = servicio.directos(grupo, desde, hasta, cerca=(lat, lon) if lat is not None else None)
        return dict(r, viajes=[dict(v, operador_nombre=operador_texto(v['operador']), color=color_linea(v.get('color')))
                               for v in r['viajes']])

    @app.get('/api/v1/vehiculos')
    def vehiculos():
        """Trenes en marcha: GPS (Renfe) o posición estimada con su horario y retraso real (Euskotren)."""
        instante, lista = servicio.vehiculos
        return {'instante_utc': instante.isoformat(timespec='seconds') if instante else None,
                'vehiculos': [dict(v, operador=operador_texto(v['operador'])) for v in lista]}

    @app.get('/api/v1/avisos')
    def avisos():
        """Avisos vigentes de los operadores (obras, desvíos, paradas trasladadas, ascensores), por línea y parada."""
        r = servicio.avisos.obtener()
        return dict(r, avisos=[dict(a, operador_nombre=operador_texto(a['operador'])) for a in r['avisos']])

    @app.get('/api/v1/bici')
    def bici():
        """Estaciones de dBizi: bicis libres (eléctricas y mecánicas) y anclajes libres, de su GBFS."""
        try:
            return estaciones_bici.obtener()
        except bici_mod.NoDisponible:
            raise HTTPException(503, 'dBizi no responde ahora', headers={'Retry-After': '60'}) from None

    @app.get('/api/v1/bidegorris')
    def bidegorris_geojson():
        """Bidegorris de Gipuzkoa (OpenStreetMap). 503 mientras se genera la primera vez."""
        try:
            cuerpo = bidegorris.obtener()
        except bici_mod.NoDisponible as e:
            raise HTTPException(503, str(e), headers={'Retry-After': '120'}) from None
        return Response(cuerpo, media_type='application/json',
                        headers={'Cache-Control': 'public, max-age=3600'})

    @app.get('/api/v1/vias')
    def vias_geojson():
        """Vías de tren (OpenStreetMap): una línea por vía física, con su operador. 503 mientras se genera."""
        try:
            cuerpo = vias.obtener()
        except bici_mod.NoDisponible as e:
            raise HTTPException(503, str(e), headers={'Retry-After': '120'}) from None
        return Response(cuerpo, media_type='application/json', headers={'Cache-Control': 'public, max-age=3600'})

    @app.get('/api/v1/planificar')
    def planificar(desde: str = Query(..., max_length=120), hasta: str = Query(..., max_length=120),
                   hora: str | None = Query(None, pattern=r'^(?:[01]?\d|2[0-3]):[0-5]\d$'),
                   fecha: date | None = None,
                   opciones: int = Query(3, ge=1, le=5),
                   criterio: str = Query(criterio_mod.CRITERIO_POR_DEFECTO,
                                         pattern='^(' + '|'.join(criterio_mod.CRITERIOS) + ')$'),
                   llegada: str | None = Query(None, pattern=r'^(?:[01]?\d|2[0-3]):[0-5]\d$')):
        # opciones de ruta y «llegar a» (#503): ``criterio`` elige los pesos; ``llegada``, en vez de ``hora``
        if hora is not None and llegada is not None:
            raise HTTPException(422, 'Se pide la hora de salida o la de llegada, no las dos')
        ahora = datetime.now(LOCAL)
        dia = fecha or ahora.date()
        if not ahora.date() <= dia <= ahora.date() + timedelta(days=7):
            raise HTTPException(422, 'La fecha debe estar entre hoy y los próximos 7 días')
        h, m = (int(x) for x in (hora or llegada or ahora.strftime('%H:%M')).split(':'))
        if llegada is not None and h * 3600 + m * 60 < criterio_mod.LLEGADA_MIN_S:
            raise HTTPException(422, f'Para llegar antes de las {criterio_mod.LLEGADA_MIN_S // 3600:02d}:00, pide la hora '
                                     'de salida')
        try:
            red, plan, info_tr = servicio.para_planificar(dia, h * 3600 + m * 60)
        except RedEnPreparacion:
            raise HTTPException(503, 'La red de ese día aún se está preparando', headers={'Retry-After': '30'}) from None
        if dia != ahora.date():
            info_tr = None                       # otro día: nunca horas previstas de hoy
        lat_o, lon_o, txt_o, par_o = resolver(servicio, red, desde)
        lat_d, lon_d, txt_d, par_d = resolver(servicio, red, hasta)
        pesos = criterio_mod.CRITERIOS[criterio] if criterio != criterio_mod.CRITERIO_POR_DEFECTO else None
        res = plan.opciones(lat_o, lon_o, lat_d, lon_d, h * 3600 + m * 60, opciones, par_o, par_d, pesos=pesos,
                            llegada_max=h * 3600 + m * 60 if llegada is not None else None,
                            no_antes=ahora.hour * 3600 + ahora.minute * 60 if dia == ahora.date() else None)
        itinerarios = [dict(itinerario_json(red, plan, it, (lat_o, lon_o, txt_o), (lat_d, lon_d, txt_d),
                                            con_tiempo_real=dia == ahora.date()),
                            etiqueta=e) for it, e in zip(res, etiquetas(res))]
        # algún tramo con horario de festivo estimado (#494): el campo va también arriba, para avisar una vez
        estimado = next((t['servicio_estimado'] for i in itinerarios for t in i['tramos'] if t.get('servicio_estimado')),
                        None)
        return {'fecha': dia.isoformat(), 'hora': f'{h:02d}:{m:02d}',
                'criterio': criterio, 'modo': 'llegada' if llegada is not None else 'salida',
                **({'llegada_max': f'{h:02d}:{m:02d}'} if llegada is not None else {}),
                **({'servicio_estimado': estimado} if estimado else {}),
                'desde': {'nombre': txt_o, 'lat': lat_o, 'lon': lon_o},
                'hasta': {'nombre': txt_d, 'lat': lat_d, 'lon': lon_d},
                'tiempo_real': info_tr and {'instante_utc': info_tr['instante_utc'],
                                            'viajes': {operador_texto(o): n for o, n in info_tr['viajes'].items()}},
                'itinerarios': itinerarios}

    return app


app = crear_app() if os.environ.get('PLANIFICADOR_APP', '1') == '1' else None
