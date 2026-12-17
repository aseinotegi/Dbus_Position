"""#358 (P3): mide el dibujo en marcha M (producción) o el plan v2 con los viajes encadenados por vehículo. Solo
lectura y solo ``exp_investigacion``.

Reutiliza el bucle del evaluador (``evaluacion_posicion.medir_viaje_pausas``, con el retraso de consulta y el
anclaje de la adenda 2 de P2) y su simulación del navegador; añade lo que P3 necesita y la medida por viaje no ve:

- **Encadenado**: los viajes se recorren por vehículo y en orden. En el primer GPS de un viaje, si el vehículo venía
  de otro viaje hace ≤ ``HUECO_MAX_S``, el candidato recibe ``arranque`` (``arranque_encadenado`` del punto que se
  dibujaba con el viaje anterior en ese instante). Dentro de un viaje, ``espera_desde`` (``quieto_desde`` del dibujo
  anterior), como hará el servidor.
- **Esperas**: rachas de segundos con el bus del servidor quieto (< 0,5 m), por zona (30 m; la parada gana al
  semáforo), con su duración.
- **Rachas de semáforos**: semáforos de la lista del dibujo (``semaforos_en_recorrido`` de ``perfil_movimiento``)
  encadenados a < 80 m, ±30 m; esperas por km en las que el bus cruza enteras.
- **Saltos al cambiar de viaje**: distancia en el mapa entre lo dibujado con el viaje anterior y lo dibujado con el
  nuevo en el instante en que el servidor ve el primer GPS del nuevo.

Mide M y el plan v2 a la vez, con las definiciones de la ficha E-2026-12-17-P3 aproximadas sobre la serie del
servidor segundo a segundo (la medida oficial es la del evaluador, en el navegador simulado).

Uso (desde cualquier carpeta; ``<repo>`` = copia con el código del candidato):
  DBUS_DATOS=<carpeta con gtfs_dbus.zip> python -I medir_p3.py <repo> <fichero_dsn> <dias> <semaforos.json> \\
      <salida.json> [variantes separadas por comas, de VARIANTES_P3; por defecto abc]
"""
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, sys.argv[1])
from operadores.dbus.backend.fuentes import cargar_gtfs  # noqa: E402
from operadores.dbus.backend.historico import pasos_por_parada as hist  # noqa: E402
from operadores.dbus.backend.historico import postgres as pg  # noqa: E402
from operadores.dbus.backend.prediccion import evaluacion as ev  # noqa: E402
from operadores.dbus.backend.prediccion import evaluacion_navegador as nav  # noqa: E402
from operadores.dbus.backend.prediccion import evaluacion_posicion as ep  # noqa: E402
from operadores.dbus.backend.prediccion import perfil_movimiento as pm  # noqa: E402
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor  # noqa: E402
from plataforma.comun.config import DATOS  # noqa: E402
from plataforma.comun.geo import haversine_m  # noqa: E402

HUECO_MAX_S = 900
RACHA_M = 80
TOPE_S = 45


class Fabrica:
    """``fabrica(ctx)`` del bucle del evaluador con estado: el vehículo y el dibujo anterior."""
    anclaje = True

    def __init__(self, ajustes):
        self.ajustes = ajustes
        self.ultimo = {}          # vehículo -> (dibujo, rec, fin del último intervalo en s UNIX)
        self.empezar(None, None)

    def empezar(self, vehiculo, inicio_s):
        self.vehiculo, self.inicio_s, self.previo, self.dibujos = vehiculo, inicio_s, None, []

    def __call__(self, ctx):
        espera = arranque = None
        if self.ajustes is not None:
            if ctx['base'] is not None and self.previo is not None:
                espera = self.previo.quieto_desde(ctx['recibido'])
            elif ctx['base'] is None and not self.dibujos:
                anterior = self.ultimo.get(self.vehiculo)
                visto = ctx['visto']
                if anterior and 0 <= visto.timestamp() - anterior[2] <= HUECO_MAX_S:
                    la, lo = anterior[1].punto_en(anterior[0].posicion(visto))
                    m = pm.arranque_encadenado(ctx['rec'], la, lo)
                    if m is not None:
                        arranque = (m, visto)
        d = ctx['pred'].dibujo(ctx['shape'], ctx['rec'], ctx['m0'], ctx['salida'], ctx['recibido'],
                               ctx['retener_s'], ctx['tope'], ctx['base'], marcha=True, ajustes=self.ajustes,
                               espera_desde=espera, arranque=arranque)
        self.previo = d
        self.dibujos.append((d, ctx))
        return d.posicion


def rachas_ficha(sems):
    """Tramos de las rachas de la ficha P3 (A): semáforos de la lista de la medida juntando los que distan < 1 m,
    sucesiones de dos o más a < 80 m, de 30 m antes del primero a 30 m después del último."""
    lista = []
    for m in sorted(sems):
        if not lista or m - lista[-1] >= 1:
            lista.append(m)
    salida, grupo = [], lista[:1]
    for a, b in zip(lista, lista[1:]):
        if b - a < RACHA_M:
            grupo.append(b)
        else:
            if len(grupo) >= 2:
                salida.append((grupo[0] - 30, grupo[-1] + 30))
            grupo = [b]
    if len(grupo) >= 2:
        salida.append((grupo[0] - 30, grupo[-1] + 30))
    return salida


def q(lista, p):
    lista = sorted(lista)
    return lista[min(len(lista) - 1, int(p * len(lista)))] if lista else None


def esperas_ficha(serie, puntos, paradas_m, excluir=()):
    """Esperas de la ficha P3 (B) en ``serie`` [(t, metros, retenido)], un segmento seguido: empieza en el primer
    segundo en pausa a ≤ 30 m de un punto de ``puntos``; acaba al salir de su zona o al avanzar > 5 m; suma los
    segundos en pausa sin retención. ``excluir``: puntos a ≤ 30 m de estos no cuentan."""
    validos = [x for x in puntos if paradas_m[0] + 40 < x < paradas_m[-1] - 30
               and all(abs(x - e) > 30 for e in excluir)]
    salida, i = [], 1
    while i < len(serie):
        t, m, ret = serie[i]
        if abs(m - serie[i - 1][1]) < 0.5:
            cerca = [x for x in validos if abs(x - m) <= 30]
            if cerca:
                x, m0, dur, j = cerca[0], m, 0, i
                while j < len(serie) and abs(serie[j][1] - x) <= 30 and serie[j][1] - m0 <= 5:
                    if abs(serie[j][1] - serie[j - 1][1]) < 0.5 and not serie[j][2]:
                        dur += 1
                    j += 1
                salida.append(dur)
                i = j
                continue
        i += 1
    return salida


def paradas_racha(serie, tramos):
    """[(paradas, largo)] de los cruces enteros de cada tramo (ficha P3, A) en un segmento seguido."""
    salida = []
    for a, b in tramos:
        antes = [k for k, (_t, m, _r) in enumerate(serie) if m < a]
        despues = [k for k, (_t, m, _r) in enumerate(serie) if m > b]
        if not antes or not despues or despues[-1] < antes[0]:
            continue
        k0 = max(k for k in antes if k < despues[-1])
        k1 = min(k for k in despues if k > k0)
        n, quieto = 0, False
        for k in range(k0 + 1, k1 + 1):
            p = abs(serie[k][1] - serie[k - 1][1]) < 0.5 and a <= serie[k][1] <= b
            n += p and not quieto
            quieto = p
        salida.append((n, b - a))
    return salida


class Lado:
    def __init__(self, nombre, ajustes):
        self.nombre, self.fab = nombre, Fabrica(ajustes)
        self.M, self.N = ep.MedidaPausas(), nav.MedidaNavegador('plan')
        self.esp_sem, self.esp_par, self.cruces = [], [], []
        self.primero = {}          # clave -> (visto_s, metros dibujados, rec)
        self.dibujos = {}          # clave -> [(visto_s, siguiente_s, dibujo)]


def main():
    repo, fdsn, dias, fsem, fsal = sys.argv[1:6]
    with open(fdsn) as f:
        dsn = f.read().strip()
    with open(fsem) as f:
        d = json.load(f)
    sem = [tuple(p) for p in (d['semaforos'] if isinstance(d, dict) else d)]
    hasta = datetime.now(ev.LOCAL).replace(hour=0, minute=0, second=0, microsecond=0)
    desde = hasta - timedelta(days=int(dias))
    t0 = time.time()
    gtfs = cargar_gtfs(DATOS)
    with pg.conectar(dsn) as con:
        viajes = pg.cargar_viajes(con, desde, hasta)
    pasos = hist.calcular_pasos(gtfs, viajes)
    modelos = {f: Predictor(gtfs, m, semaforos=sem) for f, m in
               ev.modelos_validacion_cruzada(gtfs, viajes, pasos).items()}
    nombre = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}
    nombres = (sys.argv[6] if len(sys.argv) > 6 else 'abc').split(',')
    lados = [Lado('M', None)] + [Lado(n, pm.VARIANTES_P3[n]) for n in nombres]
    semrec, info_viaje = {}, {}
    orden = sorted((c for c in pasos if viajes[c]['puntos']),
                   key=lambda c: (str(viajes[c]['vehiculo']), viajes[c]['fecha'],
                                  min(p[4] or p[0] for p in viajes[c]['puntos'])))
    for clave in orden:
        v = viajes[clave]
        info, rec = gtfs.viaje(v['trip']), gtfs.recorrido_de_viaje(v['trip'])
        _p, situados = hist.pasos_de_viaje(gtfs, v['trip'], v['puntos'])
        if len(situados) < 2:
            continue
        if id(rec) not in semrec:
            semrec[id(rec)] = (rec, ep.semaforos_en_recorrido(rec, sem))
        sem_m = semrec[id(rec)][1]
        paradas_m = [x for _, x in rec.paradas]
        tramos = rachas_ficha(sem_m)
        horario = ev.horario_del_viaje(gtfs, v['trip'], v['fecha'], rec)
        linea = nombre.get(info['ruta'], info['ruta'])
        recep = [p[4] or p[0] for p in v['puntos']]
        info_viaje[clave] = {'veh': v['vehiculo'], 'fecha': v['fecha'], 'rec': rec, 'primera_rec': min(recep),
                             'ultima_rec': max(recep), 'ultimo_gps': max(p[0] for p in v['puntos'])}
        for L in lados:
            segs = []
            L.fab.empezar(v['vehiculo'], None)
            ep.medir_viaje_pausas(L.M, L.fab, modelos[v['fecha']], info['shape'], rec, horario, situados, sem_m,
                                  linea, v['fecha'], segmentos=segs, clave=clave,
                                  retraso_max_s=nav.RETRASO_CONSULTA_MAX_S)
            if not L.fab.dibujos:
                continue
            if nav.en_muestra(clave):
                L.N.viaje(segs, ep.real_en(situados), paradas_m, sem_m, v['fecha'], clave)
            dib = iter(L.fab.dibujos)
            lista = []
            for grupo in segs:
                serie = []
                for (a, b, f) in grupo:
                    dd, _ctx = next(dib)
                    lista.append((a, b, dd))
                    t = a
                    while t < b:
                        ti = datetime.fromtimestamp(t, timezone.utc)
                        serie.append((t, f(t), (ti - dd.recibido).total_seconds() > dd.retener_s))
                        t += 1
                if nav.en_muestra(clave):
                    L.esp_sem += esperas_ficha(serie, sem_m, paradas_m, excluir=paradas_m)
                    L.esp_par += esperas_ficha(serie, paradas_m[1:-1], paradas_m)
                    L.cruces += paradas_racha(serie, tramos)
            L.dibujos[clave] = lista
            a0, _b0, d0 = lista[0]
            L.primero[clave] = (a0, d0.posicion(datetime.fromtimestamp(a0, timezone.utc)))
            if L.nombre != 'M':
                L.fab.ultimo[v['vehiculo']] = (lista[-1][2], rec, lista[-1][1])
    # SALTO-CAMBIO (ficha P3, C)
    porveh = defaultdict(list)
    for c, x in info_viaje.items():
        porveh[(x['veh'], x['fecha'])].append(c)
    saltos = {L.nombre: {'pob': [], 'todos': []} for L in lados}
    pares = sin_p = pob = 0
    for lst in porveh.values():
        lst.sort(key=lambda c: info_viaje[c]['primera_rec'])
        for k, k1 in zip(lst, lst[1:]):
            A, B = info_viaje[k], info_viaje[k1]
            hueco = (B['primera_rec'] - A['ultima_rec']).total_seconds()
            if not (0 < hueco <= HUECO_MAX_S) or any(k not in L.dibujos or k1 not in L.primero for L in lados):
                continue
            pares += 1
            visto = lados[0].primero[k1][0]
            if visto - A['ultimo_gps'].timestamp() > 600:
                sin_p += 1
                continue
            puntos = {}
            for L in lados:
                antes = datetime.fromtimestamp(L.primero[k1][0] - 1, timezone.utc)
                dA = L.dibujos[k][-1][2]
                la, lo = A['rec'].punto_en(dA.posicion(antes))
                lb, ob = B['rec'].punto_en(L.primero[k1][1])
                puntos[L.nombre] = (la, lo, haversine_m(la, lo, lb, ob))
            la, lo, _s = puntos['M']
            en_pob = any(dd <= 150 for _m, _r, dd in B['rec'].candidatos(la, lo, 150))
            pob += en_pob
            for nombre_l, (_a, _b, s) in puntos.items():
                saltos[nombre_l]['todos'].append(s)
                if en_pob:
                    saltos[nombre_l]['pob'].append(s)
    salida = {'dias': int(dias), 'segundos': None, 'pares': pares, 'pares_sin_P': sin_p, 'poblacion': pob}
    for L in lados:
        r = ep.resumen_pausas(L.M) or {}
        r.pop('por_franja', None)
        r['navegador'] = nav.resumen(L.N)
        km = sum(x for _n, x in L.cruces) / 1e3
        r['p3'] = {
            'PARADAS_RACHA_km': round(sum(n for n, _x in L.cruces) / max(1e-9, km), 2),
            'paradas_por_cruce': round(sum(n for n, _x in L.cruces) / max(1, len(L.cruces)), 2),
            'cruces': len(L.cruces),
            'ESPERA_SEM_46': sum(x > 46 for x in L.esp_sem),
            'espera_semaforo': {'n': len(L.esp_sem), 'p50': q(L.esp_sem, .5), 'p90': q(L.esp_sem, .9),
                                'max': max(L.esp_sem or [0])},
            'espera_parada': {'n': len(L.esp_par), 'p50': q(L.esp_par, .5), 'p90': q(L.esp_par, .9),
                              'max': max(L.esp_par or [0])},
            'SALTO_CAMBIO_pc': round(100 * sum(x > 300 for x in saltos[L.nombre]['pob'])
                                     / max(1, len(saltos[L.nombre]['pob'])), 2),
            'SALTO_CAMBIO_TODOS_pc': round(100 * sum(x > 300 for x in saltos[L.nombre]['todos'])
                                           / max(1, len(saltos[L.nombre]['todos'])), 2),
            'salto_pob_p50_p90': [q(saltos[L.nombre]['pob'], .5), q(saltos[L.nombre]['pob'], .9)]}
        salida[L.nombre] = r
    salida['segundos'] = round(time.time() - t0)
    with open(fsal, 'w') as f:
        json.dump(salida, f, indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: (v['p3'] if isinstance(v, dict) and 'p3' in v else v) for k, v in salida.items()},
                     indent=1, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
