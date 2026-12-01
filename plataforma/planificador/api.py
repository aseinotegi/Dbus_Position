"""API del planificador multimodal (servicio ``planificador``).

  GET /salud
  GET /api/v1/lugares?q=gros                          buscador de lugares (euskera y castellano)
  GET /api/v1/planificar?desde=Gros&hasta=Tolosa      viajes con horas previstas (hoy) o programadas
      desde / hasta: id de lugar («L123»), «lat,lon» o texto · hora=HH:MM · fecha=AAAA-MM-DD · opciones=3
  GET /api/v1/estado                                  redes cargadas y último refresco del tiempo real
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date, datetime

from fastapi import FastAPI, HTTPException, Query

from ..red_multimodal import paradas as paradas_mod
from ..red_multimodal.red import hora as hhmm
from ..tiempo_real.previsto import LOCAL
from .servicio import Servicio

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


def punto(red, pid, lat=None, lon=None, texto=None):
    if pid in ('origen', 'destino'):
        return {'id': pid, 'nombre': texto or pid, 'lat': lat, 'lon': lon}
    p = red['paradas'][pid]
    return {'id': pid, 'nombre': p['nombre'], 'municipio': p.get('municipio'), 'etiqueta': paradas_mod.etiqueta(red, pid),
            'lat': p['lat'], 'lon': p['lon']}


def resolver(servicio, red, valor):
    """(lat, lon, descripción, paradas del lugar) desde un id de lugar, «lat,lon» o un texto."""
    valor = (valor or '').strip()
    if valor in red.get('lugares', {}):
        l = red['lugares'][valor]
        return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']}", l['paradas']
    try:
        lat, lon = (float(x) for x in valor.split(','))
        return lat, lon, 'Ubicación elegida', None
    except ValueError:
        pass
    encontrados = paradas_mod.buscar(red, valor, 1)
    if not encontrados:
        raise HTTPException(404, f'No encuentro ningún lugar con «{valor}»')
    l = encontrados[0]
    return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']}", l['paradas']


def itinerario_json(red, plan, it, origen, destino):
    tramos = []
    for t in it.tramos:
        desde = punto(red, t.desde, *origen) if t.desde == 'origen' else punto(red, t.desde)
        hasta = punto(red, t.hasta, *destino) if t.hasta == 'destino' else punto(red, t.hasta)
        base = {'tipo': t.tipo, 'desde': desde, 'hasta': hasta, 'salida': hhmm(t.salida), 'llegada': hhmm(t.llegada),
                'minutos': round((t.llegada - t.salida) / 60)}
        if t.tipo == 'pie':
            base.update(metros=t.metros, trazo=[[desde['lat'], desde['lon']], [hasta['lat'], hasta['lon']]])
        else:
            pat = plan.patrones[t.patron]['datos']
            v = pat['viajes'][t.viaje]
            ids = pat['paradas'][t.i_sube:t.i_baja + 1]
            base.update(modo=pat['modo'], modo_texto=MODOS.get(pat['modo'], pat['modo']), linea=pat['linea'],
                        color=color_linea(pat.get('color')),
                        operador=operador_texto(pat['operador']), destino_linea=pat['destino'],
                        paradas=t.i_baja - t.i_sube,
                        trazo=[[red['paradas'][p]['lat'], red['paradas'][p]['lon']] for p in ids],
                        tiempo_real=v.get('tiempo_real'))
            if v.get('tiempo_real'):
                sp, lp = v['salidas_prog'][t.i_sube], v['llegadas_prog'][t.i_baja]
                base.update(salida_programada=hhmm(sp), llegada_programada=hhmm(lp),
                            retraso_salida_min=round((t.salida - sp) / 60), retraso_llegada_min=round((t.llegada - lp) / 60))
        tramos.append(base)
    vehiculos = [x for x in tramos if x['tipo'] == 'viaje']
    return {'salida': hhmm(it.salida), 'llegada': hhmm(it.llegada), 'duracion_min': round((it.llegada - it.salida) / 60),
            'transbordos': it.transbordos, 'caminando_m': it.caminando_m,
            'con_tiempo_real': sum(1 for x in vehiculos if x.get('tiempo_real')), 'vehiculos': len(vehiculos),
            'tramos': tramos}


def crear_app(servicio=None):
    servicio = servicio or Servicio(tiempo_real=os.environ.get('PLANIFICADOR_TIEMPO_REAL', '1') != '0')

    @asynccontextmanager
    async def lifespan(app):
        servicio.arrancar()
        yield
        servicio.parar.set()

    app = FastAPI(title='Planificador multimodal de Gipuzkoa', version='1.0.0', lifespan=lifespan,
                  description='Viajes con todos los operadores; horas previstas donde hay tiempo real.')
    app.state.servicio = servicio

    @app.get('/salud')
    def salud():
        e = servicio.estado()
        if not e['ok']:
            raise HTTPException(503, 'Red todavía no cargada')
        return e

    @app.get('/api/v1/estado')
    def estado():
        return servicio.estado()

    @app.get('/api/v1/lugares')
    def lugares(q: str = Query(..., min_length=2, max_length=80), n: int = Query(8, ge=1, le=20)):
        return {'lugares': servicio.lugares(q, n)}

    @app.get('/api/v1/planificar')
    def planificar(desde: str = Query(..., max_length=120), hasta: str = Query(..., max_length=120),
                   hora: str | None = Query(None, pattern=r'^\d{1,2}:\d{2}$'),
                   fecha: str | None = Query(None, pattern=r'^\d{4}-\d{2}-\d{2}$'),
                   opciones: int = Query(3, ge=1, le=5)):
        ahora = datetime.now(LOCAL)
        dia = datetime.strptime(fecha, '%Y-%m-%d').date() if fecha else ahora.date()
        h, m = (int(x) for x in (hora or ahora.strftime('%H:%M')).split(':'))
        red, plan, info_tr = servicio.con_previsiones(dia)
        lat_o, lon_o, txt_o, par_o = resolver(servicio, red, desde)
        lat_d, lon_d, txt_d, par_d = resolver(servicio, red, hasta)
        res = plan.opciones(lat_o, lon_o, lat_d, lon_d, h * 3600 + m * 60, opciones, par_o, par_d)
        return {'fecha': dia.isoformat(), 'hora': f'{h:02d}:{m:02d}',
                'desde': {'nombre': txt_o, 'lat': lat_o, 'lon': lon_o},
                'hasta': {'nombre': txt_d, 'lat': lat_d, 'lon': lon_d},
                'tiempo_real': info_tr and {'instante_utc': info_tr['instante_utc'],
                                            'viajes': {operador_texto(o): n for o, n in info_tr['viajes'].items()}},
                'itinerarios': [itinerario_json(red, plan, it, (lat_o, lon_o, txt_o), (lat_d, lon_d, txt_d))
                                for it in res]}

    return app


app = crear_app() if os.environ.get('PLANIFICADOR_APP', '1') == '1' else None
