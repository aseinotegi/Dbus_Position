"""Listas de viajes para comparar «Ir» con MOTIS (#492), en el CSV que lee ``comparar.py``.

- ``aleatoria``: viajes al azar por las nueve comarcas de Gipuzkoa. Cada comarca pone ``--por-comarca`` orígenes
  (la mitad con destino en la misma comarca y la otra mitad en otra), en laborable, sábado y domingo o festivo, y
  repartidos por franjas horarias. Los días se calculan desde ``--desde`` (hoy por defecto), así que la muestra no
  caduca; con ``--gtfs`` se reconocen los festivos con el calendario de la red. Los puntos salen de las paradas de
  «Ir» (``/api/v1/paradas``) desplazados al azar unos cientos de metros, como una dirección cualquiera del barrio.
  Con ``--semilla`` y ``--desde`` sale siempre la misma.
- ``referencia``: los viajes de ``plataforma/planificador/referencia_viajes.json`` (los 14 de Maps de #227).
- ``tuberias``: una lista ``n|hora|origen|lat,lon|destino|lat,lon`` (la de los 30 viajes de #491).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import random
import sys
import zipfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

CAMPOS = ('id', 'grupo', 'origen', 'origen_lat', 'origen_lon', 'destino', 'destino_lat', 'destino_lon',
          'fecha', 'hora', 'modo', 'comarca_origen', 'comarca_destino')

# Comarcas de Gipuzkoa con los nombres de municipio que dan las paradas de «Ir». Urola Garaia va con Goierri
# (como en la orden del director). Los municipios de Bizkaia y Araba que tocan las líneas no entran.
COMARCAS = {
    'Bidasoa': ('Irun', 'Hondarribia', 'Hondarrbia'),
    'Oarsoaldea': ('Errenteria', 'Lezo', 'Oiartzun', 'Pasaia', 'Pasai Donibane', 'Pasai San Pedro'),
    'Donostialdea': ('Donostia',),
    'Buruntzaldea': ('Andoain', 'Astigarraga', 'Hernani', 'Lasarte-Oria', 'Urnieta', 'Usurbil'),
    'Tolosaldea': ('Tolosa', 'Abaltzisketa', 'Aduna', 'Albiztur', 'Alegia', 'Alkiza', 'Altzo', 'Amezketa', 'Anoeta',
                   'Asteasu', 'Baliarrain', 'Belauntza', 'Berastegi', 'Berrobi', 'Bidania-Goiatz', 'Elduain',
                   'Gaztelu', 'Hernialde', 'Ibarra', 'Ikaztegieta', 'Irura', 'Larraul', 'Leaburu', 'Lizartza',
                   'Orendain', 'Orexa', 'Villabona', 'Zizurkil'),
    'Urola Kosta': ('Zarautz', 'Aia', 'Getaria', 'Orio', 'Zumaia', 'Zestoa', 'Aizarnazabal', 'Azpeitia', 'Azkoitia',
                    'Errezil', 'Beizama'),
    'Goierri': ('Beasain', 'Ordizia', 'Lazkao', 'Ataun', 'Idiazabal', 'Segura', 'Zegama', 'Zeagama', 'Zerain',
                'Mutiloa', 'Ormaiztegi', 'Olaberria', 'Itsasondo', 'Legorreta', 'Zaldibia', 'Gaintza', 'Altzaga',
                'Arama', 'Ezkio-Itsaso', 'Gabiria', 'Begiristain Doktorea', 'Legazpi', 'Zumarraga', 'Urretxu'),
    'Debabarrena': ('Eibar', 'Elgoibar', 'Deba', 'Mutriku', 'Mendaro', 'Soraluze'),
    'Debagoiena': ('Arrasate', 'Bergara', 'Oñati', 'Aretxabaleta', 'Eskoriatza', 'Elgeta', 'Antzuola',
                   'Leintz-Gatzaga'),
}
COMARCA_DE = {m: c for c, ms in COMARCAS.items() for m in ms}


def tipo_semana(dia):
    """Igual que ``red_de_transporte.calendario.tipo_semana`` (una prueba lo compara)."""
    return 'S' if dia.weekday() == 5 else 'D' if dia.weekday() == 6 else 'L'

FRANJAS = (('madrugada', 5 * 60, 7 * 60), ('punta', 7 * 60, 9 * 60 + 30), ('manana', 9 * 60 + 30, 13 * 60),
           ('mediodia', 13 * 60, 16 * 60), ('tarde', 16 * 60, 20 * 60), ('noche', 20 * 60, 23 * 60 + 30))


def viajes_por_dia(ruta_zip, desde, hasta):
    """{fecha: viajes programados} de un GTFS (``calendar`` y ``calendar_dates``), para deducir los festivos con el
    mismo ``Calendario`` que usa la red (``red_de_transporte.calendario``)."""
    with zipfile.ZipFile(ruta_zip) as zf:
        leer = lambda n: list(csv.DictReader(io.TextIOWrapper(zf.open(n), encoding='utf-8-sig'))) \
            if n in zf.namelist() else []
        por_servicio = Counter(t['service_id'].strip() for t in leer('trips.txt'))
        calendario = {c['service_id'].strip(): c for c in leer('calendar.txt')}
        excepciones = {}
        for c in leer('calendar_dates.txt'):
            excepciones.setdefault(c['service_id'].strip(), {})[c['date'].strip()] = c['exception_type'].strip()
    semana = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
    salida, d = {}, desde
    while d <= hasta:
        clave = d.strftime('%Y%m%d')
        n = 0
        for sid, viajes in por_servicio.items():
            e = excepciones.get(sid, {}).get(clave)
            c = calendario.get(sid)
            activo = e == '1' if e else bool(c) and c['start_date'] <= clave <= c['end_date'] and \
                c[semana[d.weekday()]].strip() == '1'
            n += viajes if activo else 0
        salida[d] = n
        d += timedelta(days=1)
    return salida


def dias_de_muestra(desde, calendario=None):
    """[(tipo, 'AAAA-MM-DD', peso)] dentro de la semana que acepta «Ir» (de ``desde`` + 1 a + 7): los dos próximos
    laborables, el próximo sábado y el próximo domingo, y un festivo si lo hay (lo dice ``calendario``, el
    ``Calendario`` de la red; sin él, solo el día de la semana). Reparto 2 laborables : 1 sábado : 1 domingo/festivo."""
    tipo = calendario.tipo if calendario else tipo_semana
    candidatos = [desde + timedelta(days=i) for i in range(1, 8)]
    laborables = [d for d in candidatos if tipo(d) == 'L'][:2]
    sabado = next((d for d in candidatos if d.weekday() == 5 and tipo(d) == 'S'), None)
    domingo = next(d for d in candidatos if d.weekday() == 6)
    festivo = next((d for d in candidatos if d.weekday() < 6 and tipo(d) == 'D'), None)
    dias = [('laborable', d.isoformat(), 1) for d in laborables]
    if sabado:
        dias.append(('sabado', sabado.isoformat(), 1))
    if festivo:
        dias += [('festivo', festivo.isoformat(), 0.5), ('domingo', domingo.isoformat(), 0.5)]
    else:
        dias.append(('domingo', domingo.isoformat(), 1))
    return dias


def desplazar(lat, lon, rng, max_m=350):
    """Un punto al azar a menos de ``max_m`` metros (uniforme en el círculo)."""
    r, ang = max_m * math.sqrt(rng.random()), rng.random() * 2 * math.pi
    return (round(lat + r * math.cos(ang) / 111_320, 5),
            round(lon + r * math.sin(ang) / (111_320 * math.cos(math.radians(lat))), 5))


def paradas_por_comarca(paradas):
    """{comarca: [(nombre, municipio, lat, lon)]} desde la respuesta de ``/api/v1/paradas``."""
    campos = paradas['campos']
    i = {c: campos.index(c) for c in ('nombre', 'municipio', 'lat', 'lon')}
    salida = {c: [] for c in COMARCAS}
    for p in paradas['paradas']:
        c = COMARCA_DE.get(p[i['municipio']])
        if c:
            salida[c].append((p[i['nombre']], p[i['municipio']], p[i['lat']], p[i['lon']]))
    return salida


def aleatoria(paradas, por_comarca=40, semilla=492, dias=None):
    """``dias``: los de ``dias_de_muestra`` (por defecto, a partir de hoy)."""
    dias = dias or dias_de_muestra(date.today())
    rng = random.Random(semilla)
    grupos = paradas_por_comarca(paradas)
    vacias = [c for c, l in grupos.items() if not l]
    if vacias:
        raise ValueError(f'Comarcas sin paradas: {", ".join(vacias)}')
    viajes = []
    for c in COMARCAS:
        for k in range(por_comarca):
            dentro = k % 2 == 0
            cd = c if dentro else rng.choice([x for x in COMARCAS if x != c])
            for _ in range(50):
                o, d = rng.choice(grupos[c]), rng.choice(grupos[cd])
                lo, ld = desplazar(o[2], o[3], rng), desplazar(d[2], d[3], rng)
                if math.dist(lo, ld) * 111_000 > 800:           # nada de viajes de dos calles
                    break
            _tipo, fecha, _peso = rng.choices(dias, weights=[x[2] for x in dias])[0]
            franja, h0, h1 = FRANJAS[k % len(FRANJAS)]
            m = rng.randrange(h0, h1)
            viajes.append({'id': f'A{len(viajes) + 1:03d}', 'grupo': f'aleatoria-{franja}',
                           'origen': f'{o[0]} ({o[1]})', 'origen_lat': lo[0], 'origen_lon': lo[1],
                           'destino': f'{d[0]} ({d[1]})', 'destino_lat': ld[0], 'destino_lon': ld[1],
                           'fecha': fecha, 'hora': f'{m // 60:02d}:{m % 60:02d}', 'modo': 'salir',
                           'comarca_origen': c, 'comarca_destino': cd})
    return viajes


def comarca_de_punto(lat, lon, paradas):
    """Comarca de la parada de «Ir» más cercana (para clasificar los viajes de referencia)."""
    grupos = paradas_por_comarca(paradas)
    mejor = min(((math.dist((lat, lon), (p[2], p[3])), c) for c, l in grupos.items() for p in l), default=(0, ''))
    return mejor[1]


def referencia(ruta, fecha, paradas=None):
    d = json.loads(Path(ruta).read_text(encoding='utf-8'))
    salida = []
    for v in d['viajes']:
        o, de = v['origen'], v['destino']
        salida.append({'id': f'R{v["id"]}', 'grupo': 'referencia-227', 'origen': o['nombre'], 'origen_lat': o['lat'],
                       'origen_lon': o['lon'], 'destino': de['nombre'], 'destino_lat': de['lat'],
                       'destino_lon': de['lon'], 'fecha': fecha, 'hora': v['hora'], 'modo': 'salir',
                       'comarca_origen': comarca_de_punto(o['lat'], o['lon'], paradas) if paradas else '',
                       'comarca_destino': comarca_de_punto(de['lat'], de['lon'], paradas) if paradas else ''})
    return salida


def tuberias(ruta, fecha, paradas=None, prefijo='M', grupo='maps-491'):
    salida = []
    for linea in Path(ruta).read_text(encoding='utf-8').splitlines():
        if not linea.strip():
            continue
        n, hora, no, o, nd, de = linea.split('|')
        (la_o, lo_o), (la_d, lo_d) = (map(float, o.split(','))), (map(float, de.split(',')))
        salida.append({'id': f'{prefijo}{n}', 'grupo': grupo, 'origen': no, 'origen_lat': la_o, 'origen_lon': lo_o,
                       'destino': nd, 'destino_lat': la_d, 'destino_lon': lo_d, 'fecha': fecha, 'hora': hora,
                       'modo': 'salir',
                       'comarca_origen': comarca_de_punto(la_o, lo_o, paradas) if paradas else '',
                       'comarca_destino': comarca_de_punto(la_d, lo_d, paradas) if paradas else ''})
    return salida


def escribir(viajes, salida):
    w = csv.DictWriter(salida, fieldnames=CAMPOS, lineterminator='\n')
    w.writeheader()
    w.writerows(viajes)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='orden', required=True)
    a = sub.add_parser('aleatoria')
    a.add_argument('--paradas', type=Path, required=True, help='JSON de /api/v1/paradas de «Ir»')
    a.add_argument('--por-comarca', type=int, default=40)
    a.add_argument('--semilla', type=int, default=492)
    a.add_argument('--desde', type=date.fromisoformat, default=date.today(),
                   help='día de partida: se eligen días entre el siguiente y siete después (por defecto, hoy)')
    a.add_argument('--gtfs', type=Path, help='GTFS de Dbus para reconocer festivos con el calendario de la red')
    r = sub.add_parser('referencia')
    r.add_argument('fichero', type=Path)
    r.add_argument('--fecha', required=True)
    r.add_argument('--paradas', type=Path)
    t = sub.add_parser('tuberias')
    t.add_argument('fichero', type=Path)
    t.add_argument('--fecha', required=True)
    t.add_argument('--paradas', type=Path)
    t.add_argument('--prefijo', default='M')
    t.add_argument('--grupo', default='maps-491')
    args = ap.parse_args(argv)
    paradas = json.loads(args.paradas.read_text(encoding='utf-8')) if getattr(args, 'paradas', None) else None
    if args.orden == 'aleatoria':
        cal = None
        if args.gtfs:
            from plataforma.red_de_transporte.calendario import Calendario
            cal = Calendario(viajes_por_dia(args.gtfs, args.desde - timedelta(days=28), args.desde + timedelta(days=8)))
        viajes = aleatoria(paradas, args.por_comarca, args.semilla, dias_de_muestra(args.desde, cal))
    elif args.orden == 'referencia':
        viajes = referencia(args.fichero, args.fecha, paradas)
    else:
        viajes = tuberias(args.fichero, args.fecha, paradas, args.prefijo, args.grupo)
    escribir(viajes, sys.stdout)


if __name__ == '__main__':
    main()
