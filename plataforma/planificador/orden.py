"""Calcula viajes de origen a destino con todos los operadores (RAPTOR).

  python -m plataforma planificar --desde "Boulevard" --hasta "Tolosa" --hora 08:00
  python -m plataforma planificar --desde 43.3218,-1.9849 --hasta 43.1366,-2.0748 --fecha 2026-12-02 --hora 08:00

Origen y destino: coordenadas «lat,lon» o un texto que se busca en los nombres de parada (se usa el centro de las
paradas que coinciden). Usa la red de ese día (``python -m plataforma red-multimodal``); si no existe, la construye.
"""

from __future__ import annotations

import argparse
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path

from ..comun.config import DATOS
from ..red_multimodal import gtfs, red as red_mod
from .raptor import Planificador

MODO_TEXTO = {'bus': 'Bus', 'tren': 'Tren', 'metro': 'Metro', 'tranvía': 'Tranvía', 'funicular': 'Funicular'}
OPERADOR_TEXTO = {'dbus': 'Dbus', 'renfe-cercanias': 'Renfe Cercanías', 'renfe-media': 'Renfe', 'euskotren': 'Euskotren',
                  'irunbus': 'Irunbus', 'errenteria': 'Errenteria urbano', 'zarauzko-hiribusa': 'Zarautz urbano'}


def normalizar(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto.lower()) if unicodedata.category(c) != 'Mn')


def resolver(red, texto):
    """(lat, lon, descripción) a partir de «lat,lon» o de un nombre de parada."""
    try:
        lat, lon = (float(x) for x in texto.split(','))
        return lat, lon, f'{lat:.5f},{lon:.5f}'
    except ValueError:
        pass
    buscado = normalizar(texto)
    coinciden = [p for p in red['paradas'].values() if buscado in normalizar(p['nombre'])]
    if not coinciden:
        raise SystemExit(f'No encuentro ninguna parada con «{texto}»')
    exactas = [p for p in coinciden if normalizar(p['nombre']).startswith(buscado)] or coinciden
    lat = sum(p['lat'] for p in exactas) / len(exactas)
    lon = sum(p['lon'] for p in exactas) / len(exactas)
    return lat, lon, f"{exactas[0]['nombre']} ({len(exactas)} paradas)"


def hora(s):
    return red_mod.hora(s)


def minutos(s):
    m = round(s / 60)
    return f'{m} min' if m < 60 else f'{m // 60} h {m % 60:02d} min'


def describir(red, plan, it):
    nombre = lambda pid: red['paradas'][pid]['nombre'] if pid in red['paradas'] else pid
    lineas = [f"**{hora(it.salida)} → {hora(it.llegada)}** · {minutos(it.llegada - it.salida)} · "
              f"{it.transbordos} transbordo{'s' if it.transbordos != 1 else ''} · {it.caminando_m} m andando"]
    for t in it.tramos:
        if t.tipo == 'pie':
            hacia = 'tu destino' if t.hasta == 'destino' else nombre(t.hasta)
            lineas.append(f"  {hora(t.salida)}  Andando {t.metros} m ({minutos(t.llegada - t.salida)}) hasta {hacia}")
        else:
            pat = plan.patrones[t.patron]['datos']
            quien = OPERADOR_TEXTO.get(pat['operador'], 'Lurraldebus' if pat['operador'].startswith('lurraldebus')
                                       else pat['operador'].replace('-', ' ').title())
            n = t.i_baja - t.i_sube
            lineas.append(f"  {hora(t.salida)}  {MODO_TEXTO.get(pat['modo'], pat['modo'])} {pat['linea']} "
                          f"({quien}) → {pat['destino']} · sube en {nombre(t.desde)}, baja en {nombre(t.hasta)} "
                          f"a las {hora(t.llegada)} ({n} parada{'s' if n != 1 else ''})")
    return '\n'.join(lineas)


def cargar_red(dia, carpeta):
    ruta = carpeta / f'red-{dia:%Y%m%d}.json.gz'
    if not ruta.exists():
        feeds = gtfs.ultimo_por_carpeta(DATOS / 'operadores')
        if not feeds:
            raise SystemExit(f'No existe {ruta} ni hay GTFS para construirla')
        red_mod.guardar(red_mod.construir(feeds, dia, avisar=lambda t: None), ruta)
    return red_mod.cargar(ruta)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--desde', required=True)
    ap.add_argument('--hasta', required=True)
    ap.add_argument('--hora', default=datetime.now().strftime('%H:%M'))
    ap.add_argument('--fecha', help='AAAA-MM-DD (por defecto, hoy)')
    ap.add_argument('--red', type=Path, default=DATOS / 'red_multimodal', help='carpeta con red-AAAAMMDD.json.gz')
    ap.add_argument('--opciones', type=int, default=3)
    args = ap.parse_args()
    dia = datetime.strptime(args.fecha, '%Y-%m-%d').date() if args.fecha else date.today()
    red = cargar_red(dia, args.red)
    inicio = time.monotonic()
    plan = Planificador(red)
    preparado = time.monotonic() - inicio
    lat_o, lon_o, txt_o = resolver(red, args.desde)
    lat_d, lon_d, txt_d = resolver(red, args.hasta)
    h, m = (int(x) for x in args.hora.split(':'))
    inicio = time.monotonic()
    res = plan.opciones(lat_o, lon_o, lat_d, lon_d, h * 3600 + m * 60, args.opciones)
    calculo = time.monotonic() - inicio
    print(f'De {txt_o} a {txt_d} · {dia:%d/%m/%Y} desde las {args.hora}\n')
    if not res:
        print('Sin itinerarios.')
    for n, it in enumerate(res, 1):
        print(f'{n}. ' + describir(red, plan, it) + '\n')
    print(f'(red preparada en {preparado:.1f} s · cálculo en {calculo:.2f} s)')
    return 0
