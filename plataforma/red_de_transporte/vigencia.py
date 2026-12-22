"""Hasta qué día ha publicado horarios cada operador, y avisos cuando se acaban (orden #520, F6 #498).

Siete urbanos publicaban servicio solo hasta el 31/12/2026, y el GTFS de Euskotren del 22/12 no traía trenes de lunes
a viernes en enero, aunque sí sábados y domingos hasta el 31/01. Sin aviso, la app decía «Sin servicio» o dejaba de
enseñar la línea, como si no circulara. Aquí se calcula, por GTFS y por línea, el último día con viajes de cada tipo de
día (de lunes a viernes, sábado y domingo), con la misma regla de calendario que el resto de la app
(``festivos.servicios_del_dia``), y se dice qué huecos merecen un aviso (``huecos``; los avisos de ``/api/v1/avisos`` los arma
``planificador.avisos.avisos_vigencia``).

- **Todo el GTFS se acaba** (su último día con viajes es ``fin``): aviso con todas sus líneas desde ``UMBRAL_DIAS``
  antes del día siguiente a ``fin``.
- **Un tipo de día de una línea se acaba antes que el GTFS** (el caso de Euskotren): aviso para las líneas afectadas,
  con el tipo de día. Solo si la línea circulaba ese tipo de día con regularidad (``REGULAR_DIAS`` días distintos en
  las ``REGULAR_VENTANA`` semanas anteriores), para no avisar de un servicio especial de un día.
- Solo cuentan las líneas con alguna parada en la zona (Euskotren y Renfe publican toda su red).
- Los festivos oficiales no cuentan para el tipo de día: su servicio es especial (y el 1/1 no es «el primer laborable
  sin horario»).

Nunca se inventan horarios: el aviso solo dice que no hay horario publicado y que puede que la línea circule.

Uso manual para repetir la comprobación (orden #520, 28/12 y 2/01)::

    python -m plataforma.red_de_transporte.vigencia --descargar <carpeta vacía> [--fechas 2027-01-02,2027-01-07]
    python -m plataforma.red_de_transporte.vigencia <zip o carpeta con zips> [--hoy AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

from ..red_multimodal import gtfs
from ..red_multimodal.red import ZONA_GIPUZKOA
from . import festivos

UMBRAL_DIAS = 7            # se avisa cuando el primer día sin horario está a esta distancia o menos (o ya pasó)
REGULAR_DIAS = 2           # días distintos de ese tipo con viajes ...
REGULAR_VENTANA = 2        # ... en estas semanas antes del último: si no, era un servicio especial y no se avisa
MAX_DIAS = 400             # tope del calendario que se recorre hacia delante (coste acotado)
ATRAS_DIAS = 30            # y hacia atrás desde hoy

TIPOS = ('laborable', 'sabado', 'domingo')


def tipo_de_dia(dia):
    """'laborable', 'sabado', 'domingo', o None si es festivo oficial (servicio especial, no cuenta)."""
    if dia in festivos.FESTIVOS:
        return None
    return {5: 'sabado', 6: 'domingo'}.get(dia.weekday(), 'laborable')


def _fecha(texto):
    try:
        return date(int(texto[:4]), int(texto[4:6]), int(texto[6:8]))
    except (TypeError, ValueError):
        return None


def leer(ruta_zip, zona=ZONA_GIPUZKOA):
    """Lo que hace falta del GTFS: (calendario, excepciones, {línea: service_id}) de las líneas con parada en ``zona``.

    La línea se nombra como en la red (``route_short_name``, si no ``route_long_name``, si no ``route_id``). Si todas
    las paradas del GTFS están en la zona, no se lee stop_times.txt (los urbanos y Lurraldebus); si no (Euskotren,
    Renfe), se lee una vez para saber qué rutas paran en la zona."""
    la0, la1, lo0, lo1 = zona
    with zipfile.ZipFile(ruta_zip) as zf:
        cal, exc = gtfs.calendario(zf)
        dentro, fuera = set(), 0
        for p in gtfs.filas(zf, 'stops.txt'):
            try:
                lat, lon = float(p['stop_lat']), float(p['stop_lon'])
            except (KeyError, ValueError):
                continue
            if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                dentro.add(p['stop_id'])
            else:
                fuera += 1
        nombres = {r['route_id']: r.get('route_short_name') or r.get('route_long_name') or r['route_id']
                   for r in gtfs.filas(zf, 'routes.txt') if r.get('route_id')}
        viaje_ruta, servicios = {}, {}
        for t in gtfs.filas(zf, 'trips.txt'):
            if t.get('route_id') and t.get('service_id'):
                viaje_ruta[t['trip_id']] = t['route_id']
                servicios.setdefault(t['route_id'], set()).add(t['service_id'])
        if fuera:
            rutas = set()
            for st in gtfs.filas(zf, 'stop_times.txt'):
                if st.get('stop_id') in dentro and (r := viaje_ruta.get(st.get('trip_id'))):
                    rutas.add(r)
        else:
            rutas = set(servicios) if dentro else set()
    por_linea = {}
    for r in rutas:
        por_linea.setdefault(nombres.get(r, r), set()).update(servicios.get(r, ()))
    return cal, exc, por_linea


def resumen(datos, hoy):
    """{'fin': último día con viajes del GTFS, 'lineas': {línea: {tipo: [días con viajes]}}} de ``hoy - ATRAS_DIAS``
    al final del calendario (como mucho ``MAX_DIAS``)."""
    cal, exc, por_linea = datos
    fechas = [f for f in (_fecha(x) for _d, a, b in cal.values() for x in (a, b)) if f]
    fechas += [f for f in (_fecha(x) for x in exc) if f]
    lineas = {l: {t: [] for t in TIPOS} for l in por_linea}
    fin = None
    if not fechas:
        return {'fin': None, 'lineas': lineas}
    dia, ultimo = max(min(fechas), hoy - timedelta(days=ATRAS_DIAS)), min(max(fechas), hoy + timedelta(days=MAX_DIAS))
    while dia <= ultimo:
        activos = festivos.servicios_del_dia(cal, exc, dia)[0]
        if activos:
            tipo = tipo_de_dia(dia)
            for linea, sids in por_linea.items():
                if sids & activos:
                    fin = dia
                    if tipo:
                        lineas[linea][tipo].append(dia)
        dia += timedelta(days=1)
    return {'fin': fin, 'lineas': lineas}


def _siguiente(dia, tipo):
    """Primer día de ``tipo`` después de ``dia`` (sin festivos)."""
    d = dia + timedelta(days=1)
    while tipo_de_dia(d) != tipo:
        d += timedelta(days=1)
    return d


def huecos(res, hoy, umbral=UMBRAL_DIAS, solo_lineas=False):
    """[(desde, tipo o None, [líneas])]: primer día sin horario publicado, a ``umbral`` días o menos de ``hoy`` (o ya
    pasado). ``tipo`` None: se acaba todo el GTFS; si no, ese tipo de día de esas líneas, con el GTFS siguiendo.
    ``solo_lineas``: no mira el final del GTFS (para listar los huecos en la comprobación manual)."""
    fin, lineas = res['fin'], res['lineas']
    if fin is None or not lineas:
        return []
    limite = hoy + timedelta(days=umbral)
    if not solo_lineas and fin + timedelta(days=1) <= limite:
        return [(fin + timedelta(days=1), None, sorted(lineas))]
    grupos = {}
    for linea, por_tipo in lineas.items():
        for tipo, dias in por_tipo.items():
            if not dias:
                continue
            ultimo = dias[-1]
            desde = _siguiente(ultimo, tipo)
            regular = [d for d in dias if d > ultimo - timedelta(weeks=REGULAR_VENTANA)]
            if desde <= limite and desde < fin and len(regular) >= REGULAR_DIAS:
                grupos.setdefault((desde, tipo), []).append(linea)
    return [(d, t, sorted(ls)) for (d, t), ls in sorted(grupos.items())]


# ------------------------------------------------------------------ textos (sin dos puntos, #444)
MESES_ES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
            'noviembre', 'diciembre')
MESES_EU = ('urtarrilaren', 'otsailaren', 'martxoaren', 'apirilaren', 'maiatzaren', 'ekainaren', 'uztailaren',
            'abuztuaren', 'irailaren', 'urriaren', 'azaroaren', 'abenduaren')
MESES_EN = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
            'November', 'December')
TIPO_ES = {'laborable': 'de lunes a viernes', 'sabado': 'de los sábados', 'domingo': 'de los domingos'}
TIPO_EU = {'laborable': 'astelehenetik ostiralera bitarteko', 'sabado': 'larunbatetako', 'domingo': 'igandeetako'}
TIPO_EN = {'laborable': 'Monday to Friday', 'sabado': 'Saturday', 'domingo': 'Sunday'}
ETIK = {1, 5, 10, 15, 21, 25, 30}      # bat, bost, hamar… acaban en consonante: «1etik»; los demás, «2tik»


def titulo(desde, tipo):
    """{'es', 'eu', 'en'}: no hay horario publicado desde ``desde`` (de ese tipo de día) y puede que circule."""
    eu_dia = f"{MESES_EU[desde.month - 1].capitalize()} {desde.day}{'etik' if desde.day in ETIK else 'tik'}"
    if tipo is None:
        return {'es': f'Aún no hay horarios publicados a partir del {desde.day} de {MESES_ES[desde.month - 1]}. '
                      'Puede que la línea circule igualmente',
                'eu': f'{eu_dia} aurrerako ordutegiak ez dira oraindik argitaratu. '
                      'Baliteke linea hala ere ibiltzea',
                'en': f'No timetables published yet from {desde.day} {MESES_EN[desde.month - 1]}. '
                      'The line may still run'}
    return {'es': f'Aún no hay horarios {TIPO_ES[tipo]} publicados a partir del {desde.day} de '
                  f'{MESES_ES[desde.month - 1]}. Puede que la línea circule igualmente',
            'eu': f'{eu_dia} aurrerako {TIPO_EU[tipo]} ordutegiak ez dira oraindik argitaratu. '
                  'Baliteke linea hala ere ibiltzea',
            'en': f'No {TIPO_EN[tipo]} timetables published yet from {desde.day} {MESES_EN[desde.month - 1]}. '
                  'The line may still run'}


class Vigencias:
    """Resúmenes por GTFS, que solo se vuelven a leer si cambia el fichero (unos 15 s para los 21 GTFS, la mitad
    Renfe Cercanías por su stop_times.txt; 21 MB de pico)."""

    def __init__(self, zona=ZONA_GIPUZKOA):
        self.zona = zona
        self._cache = {}                 # operador -> ((ruta, mtime), resumen)

    def actualizar(self, feeds, hoy):
        """``feeds``: {operador: (servicio, ruta_zip)} (``gtfs.ultimo_por_carpeta``). Devuelve {operador: resumen}."""
        vistos = {}
        for operador, (_servicio, ruta) in feeds.items():
            ruta = Path(ruta)
            clave = (str(ruta), ruta.stat().st_mtime)
            guardado = self._cache.get(operador)
            if guardado is None or guardado[0] != clave:
                guardado = (clave, resumen(leer(ruta, self.zona), hoy))
            vistos[operador] = guardado
        self._cache = vistos
        return {op: g[1] for op, g in vistos.items()}


# ------------------------------------------------------------------ comprobación manual
def _descargar(carpeta):
    from urllib.request import Request
    from ..comun.identidad import USER_AGENT
    from ..ingesta import catalogo
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    feeds = [f for f in catalogo.construir(catalogo.descargar_indice(), nucleos_renfe=()) if f['tipo'] == 'gtfs']
    for f in feeds:
        with catalogo.abrir(Request(f['url'], headers={'User-Agent': USER_AGENT}), 120) as r:
            (carpeta / f"{f['operador']}.zip").write_bytes(r.read())
    return carpeta


def main(argv=None):
    ap = argparse.ArgumentParser(description='Último día con horario publicado de cada GTFS (orden #520)')
    ap.add_argument('rutas', nargs='*', help='zips o carpetas con zips (el nombre del zip es el operador)')
    ap.add_argument('--descargar', help='baja antes los GTFS de Moveuskadi a esta carpeta (usa la red)')
    ap.add_argument('--hoy', type=date.fromisoformat, default=date.today())
    ap.add_argument('--fechas', default='', help='días a contar, AAAA-MM-DD separados por comas')
    a = ap.parse_args(argv)
    rutas = [Path(a.descargar)] if a.descargar and _descargar(a.descargar) else []
    zips = []
    for r in rutas + [Path(x) for x in a.rutas]:
        zips += sorted(r.glob('*.zip')) if r.is_dir() else [r]
    fechas = [date.fromisoformat(x) for x in a.fechas.split(',') if x]
    print('\t'.join(['operador', 'último día', 'año siguiente', 'huecos'] + [f.isoformat() for f in fechas]))
    for z in zips:
        datos = leer(z)
        res = resumen(datos, a.hoy)
        fin = res['fin']
        lista = huecos(res, a.hoy, umbral=MAX_DIAS, solo_lineas=True)
        texto = '; '.join(f"{t or 'todo'} desde {d:%d/%m/%Y} ({', '.join(ls[:6])}{'…' if len(ls) > 6 else ''})"
                          for d, t, ls in lista) or '—'
        cal, exc, por_linea = datos
        cuentas = []
        for f in fechas:
            activos = festivos.servicios_del_dia(cal, exc, f)[0]
            cuentas.append(str(sum(1 for sids in por_linea.values() if sids & activos)) + ' líneas')
        print('\t'.join([z.stem, fin.isoformat() if fin else '—',
                         'sí' if fin and fin.year > a.hoy.year else 'no', texto] + cuentas))
    return 0


if __name__ == '__main__':
    sys.exit(main())
