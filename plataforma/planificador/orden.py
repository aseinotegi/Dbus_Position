"""Calcula viajes de origen a destino con todos los operadores (RAPTOR).

  python -m plataforma planificar --desde "Boulevard" --hasta "Tolosa" --hora 08:00
  python -m plataforma planificar --desde 43.3218,-1.9849 --hasta 43.1366,-2.0748 --fecha 2026-12-02 --hora 08:00
  python -m plataforma planificar --desde Gros --hasta Tolosa --tiempo-real          # horas previstas, ahora
  python -m plataforma planificar --desde Gros --hasta Tolosa --tiempo-real --instante "2026-11-30 08:00"

Con ``--tiempo-real`` las horas son las previstas (Dbus: nuestro modelo por GPS; Renfe y Euskotren: su tiempo
real); los viajes sin tiempo real se marcan como «programado». ``--instante`` reproduce un momento pasado.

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
from ..red_multimodal import gtfs, paradas as paradas_mod, red as red_mod
from .raptor import Planificador

MODO_TEXTO = {'bus': 'Bus', 'tren': 'Tren', 'metro': 'Metro', 'tranvía': 'Tranvía', 'funicular': 'Funicular'}
OPERADOR_TEXTO = {'dbus': 'Dbus', 'renfe-cercanias': 'Renfe Cercanías', 'renfe-media': 'Renfe', 'euskotren': 'Euskotren',
                  'irunbus': 'Irunbus', 'errenteria': 'Errenteria urbano', 'zarauzko-hiribusa': 'Zarautz urbano'}


def resolver(red, texto):
    """(lat, lon, descripción, paradas del lugar o None) a partir de «lat,lon» o del nombre de un lugar."""
    try:
        lat, lon = (float(x) for x in texto.split(','))
        return lat, lon, f'{lat:.5f},{lon:.5f}', None
    except ValueError:
        pass
    encontrados = paradas_mod.buscar(red, texto, 1)
    if not encontrados:
        raise SystemExit(f'No encuentro ningún lugar con «{texto}»')
    l = encontrados[0]
    tipo = f"estación ({', '.join(paradas_mod.OPERADOR_NOMBRE.get(o, o) for o in l['operadores'])})" \
        if l['tipo'] == 'estación' else 'parada'
    return l['lat'], l['lon'], f"{l['nombre']} · {l['municipio']} [{tipo}]", l['paradas']


def hora(s):
    return red_mod.hora(s)


def minutos(s):
    m = round(s / 60)
    return f'{m} min' if m < 60 else f'{m // 60} h {m % 60:02d} min'


def diferencia(prevista, programada):
    d = round((prevista - programada) / 60)
    return 'en hora' if d == 0 else (f'+{d} min' if d > 0 else f'{d} min')


def describir(red, plan, it, con_tiempo_real=False):
    nombre = lambda pid: paradas_mod.etiqueta(red, pid)
    lineas = [f"**{hora(it.salida)} → {hora(it.llegada)}** · {minutos(it.llegada - it.salida)} · "
              f"{it.transbordos} transbordo{'s' if it.transbordos != 1 else ''} · {it.caminando_m} m andando"]
    for t in it.tramos:
        if t.tipo == 'pie':
            hacia = 'tu destino' if t.hasta == 'destino' else nombre(t.hasta)
            lineas.append(f"  {hora(t.salida)}  Andando {t.metros} m ({minutos(t.llegada - t.salida)}) hasta {hacia}")
        else:
            pat = plan.patrones[t.patron]['datos']
            quien = 'Lurraldebus' if pat['operador'].startswith('lurraldebus') else \
                paradas_mod.OPERADOR_NOMBRE.get(pat['operador'], pat['operador'])
            n = t.i_baja - t.i_sube
            lineas.append(f"  {hora(t.salida)}  {MODO_TEXTO.get(pat['modo'], pat['modo'])} {pat['linea']} "
                          f"({quien}) → {pat['destino']} · sube en {nombre(t.desde)}, baja en {nombre(t.hasta)} "
                          f"a las {hora(t.llegada)} ({n} parada{'s' if n != 1 else ''})")
            if con_tiempo_real:
                v = pat['viajes'][t.viaje]
                if v.get('tiempo_real'):
                    lineas.append(f"           ↳ previsto: sale {hora(t.salida)} "
                                  f"(programado {hora(v['salidas_prog'][t.i_sube])}, "
                                  f"{diferencia(t.salida, v['salidas_prog'][t.i_sube])}), llega {hora(t.llegada)} "
                                  f"({diferencia(t.llegada, v['llegadas_prog'][t.i_baja])}) · {v['tiempo_real']}")
                else:
                    lineas.append('           ↳ programado (este viaje no tiene tiempo real ahora)')
    return '\n'.join(lineas)


def cargar_red(dia, carpeta, reconstruir=False):
    ruta = carpeta / f'red-{dia:%Y%m%d}.json.gz'
    if reconstruir or not ruta.exists():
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
    ap.add_argument('--tiempo-real', action='store_true', help='horas previstas con el tiempo real de PostgreSQL')
    ap.add_argument('--instante', help="con --tiempo-real: 'AAAA-MM-DD HH:MM' (hora local) para reproducir el pasado")
    ap.add_argument('--dsn', help='conexión PostgreSQL (por defecto, la del contenedor)')
    args = ap.parse_args()
    instante = None
    if args.instante:
        from ..tiempo_real.previsto import LOCAL
        instante = datetime.strptime(args.instante, '%Y-%m-%d %H:%M').replace(tzinfo=LOCAL)
        args.fecha = args.fecha or instante.strftime('%Y-%m-%d')
        if args.hora == datetime.now().strftime('%H:%M'):
            args.hora = instante.strftime('%H:%M')
    dia = datetime.strptime(args.fecha, '%Y-%m-%d').date() if args.fecha else date.today()
    red = cargar_red(dia, args.red)
    resumen_tr = ''
    if args.tiempo_real:
        import psycopg
        from ..persistencia.postgres import conexion_config
        from ..tiempo_real import previsto
        ahora = (instante or datetime.now(previsto.LOCAL)).astimezone(previsto.timezone.utc)
        with psycopg.connect(args.dsn or conexion_config(), autocommit=True,
                             options='-c default_transaction_read_only=on -c timezone=UTC') as con:
            previsiones = previsto.recoger(con, ahora, avisar=print)
        red = previsto.aplicar(red, previsiones, ahora)
        tr = red['tiempo_real']['viajes']
        resumen_tr = ('Horas previstas: ' + ', '.join(f'{paradas_mod.OPERADOR_NOMBRE.get(o, o)} {n} viajes'
                                                      for o, n in sorted(tr.items())) +
                      '. El resto de operadores, con horario programado.\n') if tr else \
            'Sin tiempo real disponible en este momento: horas programadas.\n'
    inicio = time.monotonic()
    plan = Planificador(red)
    preparado = time.monotonic() - inicio
    if red.get('version', 1) < red_mod.VERSION:          # red de una versión anterior: se reconstruye
        red = cargar_red(dia, args.red, reconstruir=True)
    lat_o, lon_o, txt_o, par_o = resolver(red, args.desde)
    lat_d, lon_d, txt_d, par_d = resolver(red, args.hasta)
    h, m = (int(x) for x in args.hora.split(':'))
    inicio = time.monotonic()
    res = plan.opciones(lat_o, lon_o, lat_d, lon_d, h * 3600 + m * 60, args.opciones, par_o, par_d)
    calculo = time.monotonic() - inicio
    print(f'De {txt_o} a {txt_d} · {dia:%d/%m/%Y} desde las {args.hora}')
    print(resumen_tr)
    if not res:
        print('Sin itinerarios.')
    for n, it in enumerate(res, 1):
        print(f'{n}. ' + describir(red, plan, it, args.tiempo_real) + '\n')
    print(f'(red preparada en {preparado:.1f} s · cálculo en {calculo:.2f} s)')
    return 0
