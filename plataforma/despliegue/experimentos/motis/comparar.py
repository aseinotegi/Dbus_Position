"""Compara «Ir» con MOTIS en una lista de viajes (#492) y saca las discrepancias ordenadas por gravedad.

    python3 -m plataforma.despliegue.experimentos.motis.comparar viajes.csv --ir http://<host>:8004 \\
        --salida informe   # escribe informe.md (tabla) e informe.json (todo)

Lee los viajes de un CSV o JSON (los campos de ``muestra.CAMPOS``; bastan origen_lat, origen_lon, destino_lat,
destino_lon, fecha, hora y modo). A «Ir» le pide lo mismo que la app (``/api/v1/planificar``, tres opciones, «salir a
las»), despacio y respetando los 503 y 429; a MOTIS (``/api/v6/plan`` en 127.0.0.1) con los límites a pie de «Ir»
(``ALINEADO_CON_IR``).

Tipos de discrepancia (umbrales configurables):

1. ``sin_viaje``: uno da viaje y el otro no.
2. ``llegada_tarde``: nuestra mejor llegada es ``--llegada`` minutos o más posterior a la mejor de MOTIS.
3. ``anda_mas``: nuestra primera opción anda ``--pie`` minutos más que la opción de MOTIS que menos anda entre las
   que llegan como mucho ``--parecida`` minutos después que ella.
4. ``mas_transbordos``: nuestra primera opción tiene más transbordos que una de MOTIS que llega como mucho
   ``--parecida`` minutos después y no anda más de ``--pie-tolerancia`` minutos de más.

Andar se compara en **minutos**, no en metros: los metros de MOTIS no cuentan el trozo hasta la calle desde el punto
pedido (en el campo salían 40 m para 5 min andando). La gravedad va en minutos: de llegada, andando y
``--minutos-transbordo`` por transbordo; ``sin_viaje`` va siempre arriba. MOTIS no es el juez: una discrepancia es
un sitio donde mirar.
"""

from __future__ import annotations

import argparse
import csv
import http.client
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo('Europe/Madrid')
MOTIS = 'http://127.0.0.1:8093'
AGENTE = 'garaiz-comparacion-motis/1'
SIN_VIAJE = 10_000
IR_M_MIN = 75               # «Ir» anda a 1,25 m/s: para respuestas guardadas sin los minutos de cada tramo
# Límites a pie de MOTIS alineados con los de «Ir» (raptor.py y red.py): 1,25 m/s; acceso de hasta 900 m en recta
# × 1,3 de rodeo + 60 s de margen ≈ 17 min por cada extremo; «solo a pie» hasta 90 min. Con los de MOTIS por
# defecto (15 min), 15 de 404 viajes salían «solo Ir» y 11 de ellos eran solo por ese límite (#492).
ALINEADO_CON_IR = {'pedestrianSpeed': '1.25', 'maxPreTransitTime': '1020', 'maxPostTransitTime': '1020',
                   'maxDirectTime': '5400'}


@dataclass
class Opcion:
    salida: int                 # minutos desde la medianoche del día pedido (pueden pasar de 1440)
    llegada: int
    pie_m: int
    transbordos: int
    vehiculos: int
    lineas: list = field(default_factory=list)
    pie_min: int = 0            # minutos andando: lo que se compara (los metros de MOTIS no cuentan el trozo fuera
                                # de la calle hasta el punto pedido y salían cortos; los minutos sí lo incluyen)

    def texto(self):
        h = lambda m: f'{m // 60 % 24:02d}:{m % 60:02d}'
        lineas = ' → '.join(self.lineas) if self.lineas else 'a pie'
        return (f'{h(self.salida)}–{h(self.llegada)} · {lineas} · {self.pie_min} min ({self.pie_m} m) a pie · '
                f'{self.transbordos} tr')


@dataclass
class Umbrales:
    llegada: int = 15           # minutos
    pie: int = 5                # minutos andando
    parecida: int = 5           # minutos
    pie_tolerancia: int = 3     # minutos andando
    minutos_transbordo: int = 10


# --------------------------------------------------------------------------- lectura de respuestas

def _min(hhmm):
    h, m = hhmm.split(':')[:2]
    return int(h) * 60 + int(m)


def opciones_ir(respuesta):
    """Opciones de «Ir» en el orden en que las enseña la app (``ordenarOpciones`` de ``viaje.js``)."""
    ops = []
    for i, it in enumerate(respuesta.get('itinerarios') or []):
        tramos = it.get('tramos', [])
        lineas = [str(t.get('linea')) for t in tramos if t.get('tipo') == 'viaje']
        pie_m = int(it.get('caminando_m') or 0)
        pies = [t for t in tramos if t.get('tipo') in ('pie', 'acceso')]
        if it.get('a_pie_total_s') is not None:          # lo que ve la persona: incluye los accesos a estaciones
            pie_min = round(int(it['a_pie_total_s']) / 60)
        else:
            pie_min = sum(int(t.get('minutos') or 0) for t in pies) if pies else round(pie_m / IR_M_MIN)
        ops.append((i, Opcion(_min(it['salida']), _min(it['llegada']), pie_m, int(it.get('transbordos') or 0),
                              int(it.get('vehiculos') or len(lineas)), lineas, pie_min)))
    ops.sort(key=lambda x: (x[1].llegada, x[1].transbordos, x[1].vehiculos != 0, -x[1].salida, x[1].pie_m, x[0]))
    return [o for _i, o in ops]


def opciones_motis(respuesta, fecha):
    """Opciones de MOTIS (``itineraries`` y ``direct``), con las horas pasadas a minutos del día ``fecha``."""
    medianoche = datetime.combine(fecha, dtime(0), LOCAL)

    def minutos(iso):
        return round((datetime.fromisoformat(iso.replace('Z', '+00:00')) - medianoche).total_seconds() / 60)

    ops = []
    for it in (respuesta.get('itineraries') or []) + (respuesta.get('direct') or []):
        legs = it.get('legs') or []
        vehiculos = [l for l in legs if l.get('mode') not in ('WALK', 'BIKE', 'CAR', 'RENTAL')]
        andando = [l for l in legs if l.get('mode') == 'WALK' and (l.get('distance') or 0) > 0]
        pie = sum(l.get('distance') or 0 for l in andando)
        # minutos andando: la duración de cada tramo a pie (los de 0 m son cambios en la misma parada)
        pie_min = round(sum(l.get('duration') or 0 for l in andando) / 60)
        lineas = [str(l.get('routeShortName') or l.get('displayName') or l.get('mode')) for l in vehiculos]
        ops.append(Opcion(minutos(it['startTime']), minutos(it['endTime']), round(pie),
                          int(it.get('transfers') or max(len(vehiculos) - 1, 0)), len(vehiculos), lineas, pie_min))
    ops.sort(key=lambda o: (o.llegada, o.transbordos, o.pie_min))
    return ops


# --------------------------------------------------------------------------- clasificación

def discrepancias(ir, motis, u=Umbrales(), pedida=None):
    """Lista de (tipo, gravedad, explicación) para un viaje. ``ir`` en orden de la app; ``motis`` cualquiera.

    ``pedida``: hora pedida en minutos. En ``sin_viaje`` se dice cuánto después de esa hora sale la propuesta del
    único que da viaje, y cuanto más tarde sale, menos grave (MOTIS busca hasta el día siguiente; «Ir», no)."""
    if not ir and not motis:
        return []
    if not ir or not motis:
        quien, ops = ('MOTIS', motis) if motis else ('«Ir»', ir)
        if pedida is None:
            return [('sin_viaje', SIN_VIAJE, f'solo {quien} da viaje')]
        espera = max(min(o.salida for o in ops) - pedida, 0)
        pie = min(o.pie_min for o in ops)
        return [('sin_viaje', SIN_VIAJE - min(espera, SIN_VIAJE // 2),
                 f'solo {quien} da viaje: sale {espera // 60} h {espera % 60:02d} min después de la hora pedida'
                 f' y anda {pie} min')]
    salida = []
    primera = ir[0]
    mejor_ir = min(o.llegada for o in ir)
    mejor_motis = min(o.llegada for o in motis)
    if mejor_ir - mejor_motis >= u.llegada:
        salida.append(('llegada_tarde', mejor_ir - mejor_motis,
                       f'nuestra mejor llegada es {mejor_ir - mejor_motis} min más tarde'))
    parecidas = [o for o in motis if o.llegada <= primera.llegada + u.parecida]
    if parecidas:
        menos = min(parecidas, key=lambda o: o.pie_min)
        if primera.pie_min - menos.pie_min >= u.pie:
            dif = primera.pie_min - menos.pie_min
            salida.append(('anda_mas', dif, f'nuestra primera anda {dif} min más que una de MOTIS que llega como '
                                            f'mucho {u.parecida} min después'))
        sin_ganar = [o for o in parecidas if o.transbordos < primera.transbordos
                     and o.pie_min <= primera.pie_min + u.pie_tolerancia]
        if sin_ganar:
            menos_tr = min(o.transbordos for o in sin_ganar)
            salida.append(('mas_transbordos', (primera.transbordos - menos_tr) * u.minutos_transbordo,
                           f'nuestra primera hace {primera.transbordos - menos_tr} transbordo(s) más sin llegar antes'))
    return salida


# --------------------------------------------------------------------------- consultas

class EntradaMala(ValueError):
    """La lista de viajes no vale: se dice qué fila y por qué antes de preguntar a nadie."""


class Abortar(RuntimeError):
    """Algo que invalida toda la pasada (un 404 de la API, una URL mal escrita): se para y se guarda lo hecho."""


OBLIGATORIOS = ('origen_lat', 'origen_lon', 'destino_lat', 'destino_lon', 'fecha', 'hora')
HORA = re.compile(r'^([01]?\d|2[0-3]):([0-5]\d)$')


def leer_viajes(ruta):
    """Viajes de un CSV o de un JSON (lista, o ``{"viajes": [...]}``), ya validados (``validar``)."""
    ruta = Path(ruta)
    texto = ruta.read_text(encoding='utf-8')
    if ruta.suffix == '.json':
        try:
            d = json.loads(texto)
        except json.JSONDecodeError as e:
            raise EntradaMala(f'{ruta.name}: JSON no válido ({e})') from None
        viajes = d.get('viajes') if isinstance(d, dict) else d
        if not isinstance(viajes, list):
            raise EntradaMala(f'{ruta.name}: se esperaba una lista de viajes o {{"viajes": [...]}}')
    else:
        viajes = list(csv.DictReader(texto.splitlines()))
    return validar(viajes)


def validar(viajes):
    """Comprueba todas las filas antes de la primera consulta y normaliza la hora a HH:MM. Lanza ``EntradaMala``."""
    if not viajes:
        raise EntradaMala('la lista de viajes está vacía')
    salida = []
    for n, v in enumerate(viajes, 1):
        quien = f"fila {n}" + (f" ({v.get('id')})" if isinstance(v, dict) and v.get('id') else '')
        if not isinstance(v, dict):
            raise EntradaMala(f'{quien}: no es un objeto con campos')
        faltan = [c for c in OBLIGATORIOS if str(v.get(c) or '').strip() == '']
        if faltan:
            raise EntradaMala(f'{quien}: faltan {", ".join(faltan)}')
        v = {k: (x.strip() if isinstance(x, str) else x) for k, x in v.items()}
        try:
            datetime.strptime(str(v['fecha']), '%Y-%m-%d')
        except ValueError:
            raise EntradaMala(f"{quien}: fecha «{v['fecha']}» no es AAAA-MM-DD") from None
        m = HORA.match(str(v['hora']))
        if not m:
            raise EntradaMala(f"{quien}: hora «{v['hora']}» no es HH:MM")
        v['hora'] = f'{int(m.group(1)):02d}:{m.group(2)}'
        for c, lim in (('origen_lat', 90), ('origen_lon', 180), ('destino_lat', 90), ('destino_lon', 180)):
            try:
                x = float(v[c])
            except (TypeError, ValueError):
                raise EntradaMala(f'{quien}: {c} «{v[c]}» no es un número') from None
            if not math.isfinite(x) or abs(x) > lim:
                raise EntradaMala(f'{quien}: {c} fuera de rango')
        v['modo'] = v.get('modo') or 'salir'
        if v['modo'] not in ('salir', 'llegar'):
            raise EntradaMala(f"{quien}: modo «{v['modo']}» no es salir ni llegar")
        salida.append(v)
    return salida


def pedir_json(url, intentos=8, esperar=time.sleep, abrir=urllib.request.urlopen):
    """GET con reintento en 503 (Retry-After) y 429 (espera creciente). Devuelve (json | None, error | None)."""
    espera = 30
    for _ in range(intentos):
        try:
            with abrir(urllib.request.Request(url, headers={'User-Agent': AGENTE}), timeout=90) as r:
                return json.load(r), None
        except urllib.error.HTTPError as e:
            if e.code in (503, 429):
                ra = e.headers.get('Retry-After') if e.headers else None
                if ra and ra.isdigit():
                    esperar(int(ra))
                else:
                    esperar(espera)
                    espera = min(espera * 2, 300)
                continue
            if e.code == 404:
                # con coordenadas «Ir» nunca responde 404: es una URL o un puerto equivocados, no «sin viaje»
                raise Abortar(f'HTTP 404 en {url.split("?")[0]}: ¿--ir o --motis mal escritos?') from None
            return None, f'HTTP {e.code}'
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            # cortes de red (RemoteDisconnected, ConnectionReset, IncompleteRead, timeout): error de ese viaje
            return None, type(e).__name__
    return None, 'sin respuesta tras reintentos'


def url_ir(base, v):
    q = {'desde': f"{v['origen_lat']},{v['origen_lon']}", 'hasta': f"{v['destino_lat']},{v['destino_lon']}",
         'fecha': v['fecha'], 'hora': v['hora'], 'opciones': 3}
    return f"{base.rstrip('/')}/api/v1/planificar?{urllib.parse.urlencode(q)}"


def url_motis(base, v, extra=None):
    fecha = datetime.fromisoformat(v['fecha']).date()
    h, m = (int(x) for x in v['hora'].split(':'))
    instante = datetime.combine(fecha, dtime(h, m), LOCAL).isoformat()
    q = {'fromPlace': f"{v['origen_lat']},{v['origen_lon']}", 'toPlace': f"{v['destino_lat']},{v['destino_lon']}",
         'time': instante, 'arriveBy': 'true' if v.get('modo') == 'llegar' else 'false', **(extra or {})}
    return f"{base.rstrip('/')}/api/v6/plan?{urllib.parse.urlencode(q)}"


def comprobar_servicios(ir_base, motis_base, pedir=pedir_json):
    """Antes de empezar: las dos API responden lo que se espera (si no, ``Abortar``)."""
    d, e = pedir(f"{ir_base.rstrip('/')}/api/v1/estado")
    if e or not isinstance(d, dict) or 'redes_en_memoria' not in d:
        raise Abortar(f'«Ir» no responde como el planificador en {ir_base} ({e or "respuesta inesperada"})')
    d, e = pedir(f"{motis_base.rstrip('/')}/api/v1/health")
    if e:
        raise Abortar(f'MOTIS no responde en {motis_base} ({e}): sh motis.sh encender')


def comparar(viajes, ir_base, motis_base=MOTIS, u=Umbrales(), pausa=1.5, pedir=pedir_json, avisar=print,
             motis_extra=None, guardar=None, cada=10):
    """Pregunta a los dos por cada viaje (``viajes`` ya validados). ``guardar(resultados)`` se llama cada ``cada``
    viajes y al final, también si se aborta o se corta: nunca se pierde lo hecho."""
    resultados = []
    try:
        _comparar(viajes, ir_base, motis_base, u, pausa, pedir, avisar, motis_extra, guardar, cada, resultados)
    finally:
        if guardar:
            guardar(resultados)
    return resultados


def _comparar(viajes, ir_base, motis_base, u, pausa, pedir, avisar, motis_extra, guardar, cada, resultados):
    # agrupados por fecha (y por hora como hora, no como texto): «Ir» prepara cada red de otro día una sola vez
    for n, v in enumerate(sorted(viajes, key=lambda v: (v['fecha'], _min(v['hora']))), 1):
        fecha = datetime.fromisoformat(v['fecha']).date()
        r = {'viaje': v, 'ir': None, 'motis': None, 'error': None, 'discrepancias': []}
        if v.get('modo') == 'llegar':
            r['error'] = '«Ir» no tiene «llegar a» en la API'
        else:
            d_ir, e_ir = pedir(url_ir(ir_base, v))
            time.sleep(pausa)
            d_mo, e_mo = pedir(url_motis(motis_base, v, motis_extra))
            if e_ir or e_mo:
                r['error'] = f'«Ir»: {e_ir}' if e_ir else f'MOTIS: {e_mo}'
            else:
                ir, mo = opciones_ir(d_ir), opciones_motis(d_mo, fecha)
                r['ir'], r['motis'] = [o.__dict__ for o in ir], [o.__dict__ for o in mo]
                r['discrepancias'] = discrepancias(ir, mo, u, _min(v['hora']))
        resultados.append(r)
        avisar(f"{n}/{len(viajes)} {v.get('id', '')} {r['error'] or len(r['discrepancias'])}")
        if guardar and n % cada == 0:
            guardar(resultados)


# --------------------------------------------------------------------------- informe

def _texto_ops(ops, n=2):
    return '<br>'.join(Opcion(**o).texto() for o in (ops or [])[:n]) or '—'


def informe(resultados, u=Umbrales(), max_filas=200):
    filas, por_tipo, por_comarca = [], {}, {}
    for r in resultados:
        v = r['viaje']
        for tipo, grav, expl in r['discrepancias']:
            filas.append((grav, tipo, expl, r))
            por_tipo[tipo] = por_tipo.get(tipo, 0) + 1
            c = v.get('comarca_origen') or '—'
            por_comarca.setdefault(c, {}).setdefault(tipo, 0)
            por_comarca[c][tipo] += 1
    filas.sort(key=lambda f: (-f[0], f[3]['viaje'].get('id', '')))
    con = sum(1 for r in resultados if r['discrepancias'])
    errores = [r for r in resultados if r['error']]
    sin = sum(1 for r in resultados if any(t == 'sin_viaje' for t, _g, _e in r['discrepancias']))
    aviso = ['', f'**Aviso**: {len(errores) + sin} de {len(resultados)} viajes son error o «sin viaje»; revisa las URL, '
                 'las fechas y que MOTIS cargó esos días antes de leer la tabla.'] \
        if resultados and (len(errores) + sin) * 2 > len(resultados) else []
    tipos = ('sin_viaje', 'llegada_tarde', 'anda_mas', 'mas_transbordos')
    md = ['# Comparación «Ir» ↔ MOTIS', '',
          f'{len(resultados)} viajes; {con} con alguna discrepancia; {len(errores)} sin comparar (error).', *aviso, '',
          f'Umbrales: llegada {u.llegada} min · a pie {u.pie} min · llegada parecida {u.parecida} min · tolerancia a '
          f'pie {u.pie_tolerancia} min · transbordo = {u.minutos_transbordo} min.', '',
          '| Tipo | Viajes |', '| --- | ---: |'] + [f'| {t} | {por_tipo.get(t, 0)} |' for t in tipos]
    md += ['', '| Comarca de origen | ' + ' | '.join(tipos) + ' |', '| --- |' + ' ---: |' * len(tipos)]
    for c in sorted(por_comarca):
        md.append(f'| {c} | ' + ' | '.join(str(por_comarca[c].get(t, 0)) for t in tipos) + ' |')
    md += ['', '## Discrepancias por gravedad', '',
           '| # | Viaje | Día y hora | Tipo | Gravedad | Qué pasa | «Ir» (primeras) | MOTIS (mejores) |',
           '| ---: | --- | --- | --- | ---: | --- | --- | --- |']
    for i, (grav, tipo, expl, r) in enumerate(filas[:max_filas], 1):
        v = r['viaje']
        md.append(f"| {i} | {v.get('id', '')} {v.get('origen', '')} → {v.get('destino', '')} | {v['fecha']} "
                  f"{v['hora']} | {tipo} | {'—' if grav >= SIN_VIAJE else grav} | {expl} | {_texto_ops(r['ir'])} | "
                  f"{_texto_ops(r['motis'])} |")
    if errores:
        md += ['', '## Sin comparar', ''] + [f"- {r['viaje'].get('id', '')}: {r['error']}" for r in errores]
    return '\n'.join(md) + '\n'


def reclasificar(resultados, u=Umbrales(), motis_base=None, motis_extra=None, pedir=pedir_json):
    """Vuelve a clasificar las respuestas guardadas en un informe .json con otros umbrales, sin preguntar a «Ir».

    Con ``motis_base`` se vuelve a preguntar solo a MOTIS (local), por ejemplo tras cambiar sus parámetros."""
    for r in resultados:
        if r['error']:
            continue
        ir = [Opcion(**o) for o in r['ir'] or []]
        for o in ir:
            o.pie_min = o.pie_min or round(o.pie_m / IR_M_MIN)
        if motis_base:
            d, e = pedir(url_motis(motis_base, r['viaje'], motis_extra))
            if e:
                r['error'] = f'MOTIS: {e}'
                continue
            mo = opciones_motis(d, datetime.fromisoformat(r['viaje']['fecha']).date())
        else:
            mo = [Opcion(**o) for o in r['motis'] or []]
        r['ir'], r['motis'] = [o.__dict__ for o in ir], [o.__dict__ for o in mo]
        r['discrepancias'] = discrepancias(ir, mo, u, _min(r['viaje']['hora']))
    return resultados


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('viajes', type=Path, help='CSV o JSON con los viajes')
    ap.add_argument('--ir', default='', help='URL base del planificador «Ir» (solo lectura); no hace falta para '
                    'reclasificar un informe .json anterior')
    ap.add_argument('--motis', default=MOTIS)
    ap.add_argument('--salida', type=Path, required=True, help='prefijo: escribe <salida>.md y <salida>.json')
    ap.add_argument('--pausa', type=float, default=1.5, help='segundos entre consultas a «Ir»')
    ap.add_argument('--motis-param', action='append', default=[], metavar='CLAVE=VALOR',
                    help='parámetro de /api/v6/plan de MOTIS; pisa los de ALINEADO_CON_IR (p. ej. maxPreTransitTime=900)')
    ap.add_argument('--rehacer-motis', action='store_true', help='al reclasificar un .json, preguntar otra vez a MOTIS')
    for nombre, valor in Umbrales().__dict__.items():
        ap.add_argument('--' + nombre.replace('_', '-'), type=int, default=valor)
    a = ap.parse_args(argv)
    u = Umbrales(**{k: getattr(a, k) for k in Umbrales().__dict__})
    extra = {**ALINEADO_CON_IR, **dict(p.split('=', 1) for p in a.motis_param)}
    previo = json.loads(a.viajes.read_text(encoding='utf-8')) if a.viajes.suffix == '.json' else None

    def guardar(resultados):
        todo = {'umbrales': u.__dict__, 'motis_param': extra, 'resultados': resultados}
        a.salida.with_suffix('.json').write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding='utf-8')
        a.salida.with_suffix('.md').write_text(informe(resultados, u), encoding='utf-8')

    try:
        if isinstance(previo, dict) and 'resultados' in previo:
            # un informe anterior: se reclasifica sin preguntar a «Ir» (con --rehacer-motis, otra vez a MOTIS)
            guardar(reclasificar(previo['resultados'], u, a.motis if a.rehacer_motis else None, extra))
        else:
            if not a.ir:
                ap.error('--ir es obligatorio para comparar una lista de viajes')
            viajes = leer_viajes(a.viajes)
            comprobar_servicios(a.ir, a.motis)
            comparar(viajes, a.ir, a.motis, u, a.pausa, avisar=lambda s: print(s, flush=True), motis_extra=extra,
                     guardar=guardar)
    except (EntradaMala, Abortar) as e:
        print(f'Parado: {e}', file=sys.stderr)
        return 2
    print(f'Informe en {a.salida.with_suffix(".md")}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
