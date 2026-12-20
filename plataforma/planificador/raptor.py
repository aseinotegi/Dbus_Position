"""Planificador de viajes con RAPTOR sobre la red multimodal (``plataforma/red_multimodal``).

RAPTOR (Round-bAsed Public Transit Optimized Router, Delling et al., Microsoft Research, 2012) trabaja por rondas:
la ronda k encuentra la mejor hora de llegada a cada parada usando exactamente k vehículos. Así, en una sola
pasada salen las opciones más rápidas para 0, 1, 2… transbordos y nos quedamos con las que no son peores en las
dos cosas a la vez (frente de Pareto): «la más rápida» y «la de menos transbordos».

Cada ronda:
1. Recorre los patrones (líneas con la misma secuencia de paradas) que pasan por paradas mejoradas en la ronda
   anterior; en cada parada se sube al primer viaje que se pueda coger y se anotan las llegadas que mejoran.
2. Relaja los transbordos a pie desde las paradas mejoradas.

Detalles:
- Andando al principio y al final: paradas a menos de ``RADIO_ACCESO_M`` del origen y del destino (también
  alrededor de un lugar buscado por nombre, además de sus propias paradas).
- Cambio de vehículo en la misma parada: al menos ``CAMBIO_MISMA_PARADA_S``.
- Se respetan paradas donde solo se baja o solo se sube (``sube``/``baja`` de la red).
"""

from __future__ import annotations

import bisect
import math
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from . import criterio
from . import pie as pie_mod

from ..red_multimodal.red import MARGEN_TRANSBORDO_S, RODEO, VELOCIDAD_PIE, distancia_m

# Hasta dónde se anda al principio y al final: 900 m en línea recta son unos 1,2 km por la calle (``RODEO``), unos
# 15 min, el paseo máximo que proponen Google Maps o Moovit. Con 500 m alrededor de un lugar, de Kontxa-Zentroa a
# Boulevard (580 m) no se podía ir andando y salía un bus de una parada que llegaba más tarde (#216). Andar mucho no
# se impone: ``ANDAR_PESO`` lo encarece y las alternativas siguen ofreciendo el bus si anda bastante menos.
RADIO_ACCESO_M = 900
# «Solo a pie» se calcula siempre (#251): se ofrece si dura 30 min o menos, o si llega antes que la mejor opción en
# transporte, hasta 90 min. De noche, Boulevard → Intxaurrondo (43 min) no salía y solo quedaba esperar al topo.
ANDAR_SIEMPRE_S = 30 * 60
ANDAR_MAX_S = 90 * 60
# Una espera de transbordo de más de una hora no se propone (#251: búho a las 00:27 y 4 h 24 min esperando al topo)
ESPERA_TRANSBORDO_MAX_S = 60 * 60
# Una opción que sale antes (o igual), llega después (o igual) y tiene más transbordos (o los mismos) que otra solo se
# propone si ahorra 5 min a pie por cada transbordo de más (#252: «9 › 40 › T1» frente al T1 directo)
PEOR_ANDA_MENOS_S = 5 * 60
CAMBIO_MISMA_PARADA_S = 60
MAX_RONDAS = 5                  # hasta 4 transbordos
# Coste «humano» para ordenar opciones (comparado con Google Maps el 1/12: la gente prefiere 4 min más a dos
# transbordos): llegada + penalización por transbordo y por tramos de una sola parada.
TRANSBORDO_VALE_S = 300         # un transbordo más solo compensa si se llega al menos 5 min antes
TRAMO_CORTO_S = 180             # subirse a algo para una sola parada pesa como 3 min más
# Andar más de 400 m cuesta un cuarto de minuto más por minuto andado: el radio de 900 m no debe premiar paseos
# largos (con medio minuto se imponía un transbordo para llegar 3 min antes: E3 de la batería, #228)
ANDAR_LIBRE_M = 400
ANDAR_PESO = 0.25
# Qué alternativas merece la pena enseñar además de la más rápida
ALTERNATIVA_MAX_RETRASO_S = 30 * 60     # no llegar más de 30 min después que la más rápida…
ALTERNATIVA_MAX_FACTOR = 1.3            # …ni tardar más de 1,3 veces lo que ella (+5 min)
ALTERNATIVA_MAX_ANDAR_EXTRA_M = 800     # ni andar 800 m más sin llegar al menos 5 min antes
ALTERNATIVA_ANDA_MENOS_M = 400          # con más transbordos, se enseña igual si anda 400 m menos (unos 7 min)
# Rodeos (T1 hasta Altza, hacia Pasaia, y la 13 de vuelta al centro; #216): un tramo en vehículo que acaba más de
# 500 m más lejos del destino que donde empezó, o ir a bordo más de 1,5 veces lo que la mejor opción + 10 min.
# Solo se propone si llega al menos 5 min antes que cualquier opción sin rodeo (el bus hasta la estación del topo que
# sí gana tiempo; con 10 min se perdía «27 + T1», 9 min más rápida), o si anda 600 m menos que todas ellas: en una
# red radial como la de Dbus, ir al centro y volver en otra línea a veces es lo que evita 1 km a pie.
RODEO_ALEJA_M = 500
RODEO_BORDO_FACTOR = 1.5
RODEO_BORDO_MARGEN_S = 600
RODEO_COMPENSA_S = 300
RODEO_ANDA_MENOS_M = 600
INF = float('inf')
# Paseos por la calle (#255, red peatonal de ``pie``). La línea recta × ``RODEO`` acierta fuera de la bahía de Pasaia
# (mediana 1,00, p90 1,21), así que un paseo corto se queda con ella salvo que por la calle sea más de ``DESVIO`` veces
# más largo (cruzar agua: Trintxerpe → Donibane, 1,3 km en recta y 5,4 km por la calle). Los de más de
# ``PIE_LARGO_S`` (15 min) se miden siempre por la calle, pero nunca por debajo de la recta × ``RODEO``: la calle no
# cuenta semáforos ni cuestas, y acortarlos cambiaba opciones buenas (Errenteria → Hospital salía 13 min antes para
# llegar igual por Fanderia). Una parada de acceso a la que por la calle no se llega en ``RADIO_ACCESO_M`` × ``RODEO``
# × ``DESVIO`` metros no se usa.
DESVIO = 1.25
DESVIO_MIN_M = 150           # y al menos 150 m más: a 0 m de la estación, 10 m por la calle hacían perder el tren
PIE_LARGO_S = 15 * 60
# Un paseo de más de 30 min no va primero si un vehículo llega como mucho 10 min después (#255)
ANDAR_NO_PRIMERO_S = 10 * 60
# Bajarse del último vehículo en una parada que deja más lejos del destino solo vale si se llega claramente antes
# (#474): bajando en la que menos se anda se llega como mucho 5 min después y no más tarde de lo que se ahorra a pie
BAJAR_ANTES_S = 5 * 60


def a_pie(metros):
    return round(metros * RODEO / VELOCIDAD_PIE)


@dataclass
class Tramo:
    tipo: str                    # 'pie' o 'viaje'
    desde: str                   # id de parada, u 'origen'
    hasta: str                   # id de parada, o 'destino'
    salida: int                  # segundos desde la medianoche del día de la red
    llegada: int
    metros: int | None = None    # a pie: metros en línea recta equivalentes (``a_pie(metros)`` es su tiempo)
    patron: int | None = None
    viaje: int | None = None
    i_sube: int | None = None
    i_baja: int | None = None
    trazado: list | None = None  # a pie: [[lat, lon], …] por la calle, simplificado (``pie.simplificar``)
    # a pie: (salir de la estación de ``desde``, entrar en la de ``hasta``) en segundos, incluidos en la duración
    # (``criterio.ACCESO_EUSKOTREN_S``); 'acceso': 'entrar' o 'salir' (tramo propio, ``con_accesos``)
    acceso: tuple = (0, 0)
    accion: str | None = None


@dataclass
class Itinerario:
    salida: int
    llegada: int
    tramos: list = field(default_factory=list)
    rol: str | None = None       # 'menos_a_pie', 'cercana', 'mas_rapida', 'sale_ya', 'intermedia' o 'a_pie' (#486)
    alcance: dict | None = None  # {'parada', 'paso', 'alcanza'}: el bus ya había pasado por una parada cercana (#486)
    siguientes: list | None = None   # [(salida, llegada, líneas)] del mismo recorrido más tarde (#491)

    @property
    def vehiculos(self):
        return sum(1 for t in self.tramos if t.tipo == 'viaje')

    @property
    def transbordos(self):
        return max(0, self.vehiculos - 1)

    @property
    def caminando_m(self):
        return sum(t.metros or 0 for t in self.tramos if t.tipo == 'pie')


class Planificador:
    def __init__(self, red, calles=None):
        self.red = red
        self.calles = calles                                      # ``pie.Calles`` (su grafo puede llegar después)
        self._accesos = OrderedDict()                             # (lat, lon, radio) -> paradas por la calle
        self._cerrojo = threading.Lock()
        self.ids = list(red['paradas'])
        self.indice = {pid: i for i, pid in enumerate(self.ids)}
        self.coords = [(red['paradas'][p]['lat'], red['paradas'][p]['lon']) for p in self.ids]
        # segundos de entrar o salir de cada estación (#486): Euskotren, salvo las afinadas a mano
        self.acceso_est = [criterio.ACCESO_ESTACION_S.get(p, criterio.ACCESO_EUSKOTREN_S if es_euskotren(red['paradas'][p])
                                                          else 0) for p in self.ids]
        # andenes y paradas de un mismo lugar a pocos metros: comparten acceso a pie (``pie.hermanas``)
        self.hermanas = {self.indice[a]: [(self.indice[b], m) for b, m in lista if b in self.indice]
                         for a, lista in pie_mod.hermanas(red['paradas']).items() if a in self.indice}
        self.patrones = []
        self.por_parada = [[] for _ in self.ids]                  # parada -> [(patrón, posición)]
        for n, pat in enumerate(red['patrones']):
            paradas = [self.indice[p] for p in pat['paradas']]
            viajes = pat['viajes']
            salidas = [[v['salidas'][i] for v in viajes] for i in range(len(paradas))]   # columnas para bisect
            self.patrones.append({'paradas': paradas, 'viajes': viajes, 'salidas': salidas, 'datos': pat})
            for pos, s in enumerate(paradas):
                self.por_parada[s].append((n, pos))
        self.pie = [[] for _ in self.ids]
        # transbordos medidos por la calle (``pie.Calles.medir_transbordos``): fuera los que cruzan agua sin puente
        medidos = calles.transbordos if calles is not None and calles.grafo is not None else {}
        for a, lista in red['transbordos'].items():
            ia = self.indice.get(a)
            if ia is None:
                continue
            for b, segundos, metros in lista:
                ib = self.indice.get(b)
                if ib is None:
                    continue
                calle = medidos.get((a, b)) if medidos else None
                if calle is not None:
                    if calle == INF:
                        continue
                    if desvio(calle, metros):
                        calle = max(calle, metros * RODEO)
                        segundos = MARGEN_TRANSBORDO_S + round(calle / VELOCIDAD_PIE)
                        metros = round(calle / RODEO)
                self.pie[ia].append((ib, segundos + sum(self.acceso_entre(ia, ib)), metros))

    # -------------------------------------------------------------------------------------- estaciones
    def misma_estacion(self, ia, ib):
        """True si ``ia`` e ``ib`` son la misma estación con acceso (andenes): mismo nombre o a ``MISMA_ESTACION_M``."""
        if ia == ib:
            return True
        if not (self.acceso_est[ia] and self.acceso_est[ib]):
            return False
        pa, pb = self.red['paradas'][self.ids[ia]], self.red['paradas'][self.ids[ib]]
        return pa['nombre'] == pb['nombre'] or distancia_m(*self.coords[ia], *self.coords[ib]) <= criterio.MISMA_ESTACION_M

    def acceso_entre(self, ia, ib):
        """(salir de ``ia``, entrar en ``ib``) en segundos para un transbordo a pie: nada en la misma estación."""
        if self.misma_estacion(ia, ib):
            return (0, 0)
        return (self.acceso_est[ia], self.acceso_est[ib])

    def con_accesos(self, it):
        """``it`` con la entrada y la salida de las estaciones como tramos propios (``tipo`` 'acceso', #486): se
        separan de los tramos a pie que las incluyen."""
        if not any(t.tipo == 'pie' and any(t.acceso) for t in it.tramos):
            return it
        tramos = []
        for t in it.tramos:
            if t.tipo != 'pie' or not any(t.acceso):
                tramos.append(t)
                continue
            salir, entrar = t.acceso
            ini, fin = t.salida + salir, t.llegada - entrar
            if salir:
                tramos.append(Tramo('acceso', t.desde, t.desde, t.salida, ini, accion='salir'))
            if t.metros or fin > ini:
                tramos.append(Tramo('pie', t.desde, t.hasta, ini, fin, metros=t.metros, trazado=t.trazado))
            if entrar:
                tramos.append(Tramo('acceso', t.hasta, t.hasta, fin, t.llegada, accion='entrar'))
        nuevo = Itinerario(it.salida, it.llegada, tramos, rol=it.rol, alcance=it.alcance, siguientes=it.siguientes)
        return nuevo

    # -------------------------------------------------------------------------------------- acceso andando
    def cercanas(self, lat, lon, radio=None):
        """[(parada, segundos_andando, metros)] a menos de ``radio`` (las 3 más cercanas si no hay ninguna)."""
        radio = RADIO_ACCESO_M if radio is None else radio
        # Caja previa barata: 1° de latitud son 111 km; el de longitud, por el coseno de la latitud (siempre algo holgada)
        dlat = radio / 111_000 * 1.05
        dlon = dlat / max(0.1, math.cos(math.radians(lat)))
        dist = []
        for i, (la, lo) in enumerate(self.coords):
            if abs(la - lat) < dlat and abs(lo - lon) < dlon:
                d = distancia_m(lat, lon, la, lo)
                if d <= radio:
                    dist.append((i, a_pie(d), round(d)))
        if not dist:
            todas = sorted((distancia_m(lat, lon, la, lo), i) for i, (la, lo) in enumerate(self.coords))[:3]
            dist = [(i, a_pie(d), round(d)) for d, i in todas]
        return self._por_calle(lat, lon, dist, radio)

    def grafo(self):
        return self.calles.grafo if self.calles is not None else None

    def _por_calle(self, lat, lon, dist, radio):
        """``dist`` con los paseos medidos por la calle donde la recta no vale (``DESVIO``, ``PIE_LARGO_S``) y sin las
        paradas a las que por la calle no se llega en ``radio`` × ``RODEO`` × ``DESVIO`` (o en el doble de lo que se
        andaría en recta, si son las más cercanas fuera del radio). Sin grafo, o sin calle cerca del punto, igual."""
        g = self.grafo()
        if g is None or not dist:
            return dist
        clave = (round(lat, 6), round(lon, 6), radio)
        with self._cerrojo:
            if clave in self._accesos:
                return self._accesos[clave]
        lejos = max(m for _i, _s, m in dist) > radio
        tope = (max(m for _i, _s, m in dist) * RODEO * 2 if lejos else radio * RODEO * DESVIO)
        tope = min(tope, ANDAR_MAX_S * VELOCIDAD_PIE)
        try:
            pedidas = {x for i, _s, _m in dist for x in [i] + [h for h, _m in self.hermanas.get(i, ())]}
            res = g.a_paradas(lat, lon, {i: self.coords[i] for i in pedidas}, tope)
            if res is not None:
                res = self._con_hermanas(res, [i for i, _s, _m in dist], tope)
            salida = None if res is None else self._por_calle_con(g, lat, lon, dist, res, lejos)
        except Exception as exc:                        # noqa: BLE001 - un grafo roto no deja sin plan: recta
            self._fallo_calles(exc)
            return dist
        if salida is None:
            salida = dist
        with self._cerrojo:
            self._accesos[clave] = salida
            if len(self._accesos) > 256:
                self._accesos.popitem(last=False)
        return salida

    def _con_hermanas(self, res, ids, tope):
        """Cada parada vale lo que la mejor de sus hermanas (``pie.hermanas``) más lo que las separa."""
        reales, sin_calle = res
        nuevos, sin = {}, set()
        for i in ids:
            opciones = [(i, 0.0)] + self.hermanas.get(i, [])
            vale = [reales[x] + sep for x, sep in opciones if x in reales]
            if vale and min(vale) <= tope:
                nuevos[i] = min(vale)
            elif all(x in sin_calle for x, _sep in opciones):
                sin.add(i)
        return nuevos, sin

    def _fallo_calles(self, exc):
        if self.calles is not None:
            self.calles.error = f'consulta: {type(exc).__name__}: {exc}'

    def _por_calle_con(self, g, lat, lon, dist, res, lejos):
        if res is None:
            salida = dist
        else:
            reales, sin_calle = res
            salida = []
            for i, seg, m in dist:
                if i in sin_calle:
                    salida.append((i, seg, m))          # la parada no tiene calle cerca: no se puede juzgar
                elif i in reales:
                    calle = reales[i]
                    if lejos or seg > PIE_LARGO_S or desvio(calle, m):
                        calle = max(calle, m * RODEO)
                        salida.append((i, round(calle / VELOCIDAD_PIE), round(calle / RODEO)))
                    else:
                        salida.append((i, seg, m))
            if not salida:                              # todas al otro lado del agua: las 3 más cercanas por la calle
                salida = self._por_calle_lejos(g, lat, lon)
            if not salida:
                salida = dist
        return salida

    def _por_calle_lejos(self, g, lat, lon, radio=3000, n=3):
        cerca = {i: (la, lo) for i, (la, lo) in enumerate(self.coords) if distancia_m(lat, lon, la, lo) <= radio}
        res = g.a_paradas(lat, lon, cerca, min(radio * 2, ANDAR_MAX_S * VELOCIDAD_PIE)) if cerca else None
        if not res:
            return []
        mejores = sorted((m, i) for i, m in res[0].items())[:n]
        return [(i, round(m / VELOCIDAD_PIE), round(m / RODEO)) for m, i in mejores]

    # -------------------------------------------------------------------------------------- RAPTOR
    def _buscar(self, origen, destino, salida, max_rondas=MAX_RONDAS):
        """origen/destino: [(parada, segundos, metros)]. Devuelve la lista de itinerarios de Pareto.

        Por ronda se guardan dos cosas: la llegada **en vehículo** (bajándose en esa parada) y la llegada **final**
        (en vehículo o andando desde otra parada donde uno se bajó). Solo se camina desde donde uno se baja, así
        que nunca salen dos tramos andando seguidos.
        """
        n = len(self.ids)
        rondas = max_rondas + 1
        llegada = [[INF] * n for _ in range(rondas)]          # final: en vehículo o andando
        etiqueta = [[None] * n for _ in range(rondas)]
        en_vehiculo = [[INF] * n for _ in range(rondas)]      # bajándose de un vehículo en esa parada
        etiqueta_vehiculo = [[None] * n for _ in range(rondas)]
        mejor = [INF] * n
        egreso = {s: (seg, m) for s, seg, m in destino}
        marcadas = set()
        for s, seg, m in origen:
            t = salida + seg
            if t < llegada[0][s]:
                llegada[0][s] = mejor[s] = t
                etiqueta[0][s] = ('acceso', seg, m)
                marcadas.add(s)
        mejor_destino = INF
        resultados = []
        for k in range(1, rondas):
            # 1) patrones a recorrer, desde la primera parada marcada de cada uno
            cola = {}
            for s in marcadas:
                for pt, pos in self.por_parada[s]:
                    if pos < cola.get(pt, INF):
                        cola[pt] = pos
            bajadas = set()
            prev, actual = llegada[k - 1], llegada[k]
            for pt, inicio in cola.items():
                pat = self.patrones[pt]
                paradas, viajes = pat['paradas'], pat['viajes']
                viaje, sube_en = None, None
                for pos in range(inicio, len(paradas)):
                    s = paradas[pos]
                    v = viajes[viaje] if viaje is not None else None
                    if v is not None and (v['baja'] is None or v['baja'][pos]):
                        t = v['llegadas'][pos]
                        if t < min(mejor[s], mejor_destino) and t < en_vehiculo[k][s]:
                            en_vehiculo[k][s] = t
                            etiqueta_vehiculo[k][s] = ('viaje', pt, viaje, sube_en, pos)
                            actual[s] = mejor[s] = t
                            etiqueta[k][s] = etiqueta_vehiculo[k][s]
                            bajadas.add(s)
                    # ¿se puede coger aquí un viaje anterior?
                    vino_en_vehiculo = etiqueta[k - 1][s] is not None and etiqueta[k - 1][s][0] == 'viaje'
                    listo = prev[s] + (CAMBIO_MISMA_PARADA_S if vino_en_vehiculo else 0)
                    if listo < INF and (v is None or listo <= v['salidas'][pos]):
                        columna = pat['salidas'][pos]
                        j = bisect.bisect_left(columna, listo)
                        while j < len(columna) and viajes[j]['sube'] is not None and not viajes[j]['sube'][pos]:
                            j += 1
                        if j < len(columna) and (viaje is None or j < viaje):
                            viaje, sube_en = j, pos
            # 2) andando, solo desde donde uno se ha bajado en esta ronda
            marcadas = set(bajadas)
            for s in bajadas:
                for b, seg, m in self.pie[s]:
                    t = en_vehiculo[k][s] + seg
                    if t < min(mejor[b], mejor_destino):
                        actual[b] = mejor[b] = t
                        etiqueta[k][b] = ('pie', s, seg, m)
                        marcadas.add(b)
            # 3) ¿mejora la llegada al destino con k vehículos? (andando desde donde uno se baja)
            mejor_k, por = INF, None
            for s, (seg, m) in egreso.items():
                if en_vehiculo[k][s] + seg < mejor_k:
                    mejor_k, por = en_vehiculo[k][s] + seg, s
            if por is not None and mejor_k < mejor_destino:
                mejor_destino = mejor_k
                resultados.append(self._reconstruir(etiqueta, etiqueta_vehiculo, llegada, k, por, egreso[por], salida))
            if not marcadas:
                break
        return resultados

    def _reconstruir(self, etiqueta, etiqueta_vehiculo, llegada, k, s, egreso, salida):
        seg_eg, m_eg = egreso
        tramos = []
        e = etiqueta_vehiculo[k][s]                              # el último vehículo, bajando en s
        while True:
            _t, pt, j, i_sube, i_baja = e
            v = self.patrones[pt]['viajes'][j]
            sube = self.patrones[pt]['paradas'][i_sube]
            tramos.append(Tramo('viaje', self.ids[sube], self.ids[s], v['salidas'][i_sube], v['llegadas'][i_baja],
                                patron=pt, viaje=j, i_sube=i_sube, i_baja=i_baja))
            k -= 1
            s = sube
            previa = etiqueta[k][s]                              # cómo se llegó a la parada donde se subió
            if previa[0] == 'acceso':
                _t, seg, m = previa
                tramos.append(Tramo('pie', 'origen', self.ids[s], salida, salida + seg, metros=m,
                                    acceso=(0, self.acceso_est[s])))
                break
            if previa[0] == 'pie':
                _t, desde, seg, m = previa
                t_llega = llegada[k][s]
                tramos.append(Tramo('pie', self.ids[desde], self.ids[s], t_llega - seg, t_llega, metros=m,
                                    acceso=self.acceso_entre(desde, s)))
                s = desde
                e = etiqueta_vehiculo[k][desde]
            else:
                e = previa
        tramos.reverse()
        ultimo = tramos[-1]
        tramos.append(Tramo('pie', ultimo.hasta, 'destino', ultimo.llegada, ultimo.llegada + seg_eg, metros=m_eg,
                            acceso=(self.acceso_est[self.indice[ultimo.hasta]], 0)))
        # El primer tramo andando se ajusta para salir lo más tarde posible sin perder el primer vehículo
        if len(tramos) > 2 and tramos[0].tipo == 'pie' and tramos[1].tipo == 'viaje':
            espera = tramos[1].salida - tramos[0].llegada
            tramos[0].salida += espera
            tramos[0].llegada += espera
        tramos = [t for t in tramos if not (t.tipo == 'pie' and t.metros == 0 and t.salida == t.llegada)]
        if tramos and tramos[0].tipo == 'pie' and tramos[0].metros == 0 and not any(tramos[0].acceso):
            tramos = tramos[1:]                                  # empezar en la propia parada: sin tramo andando
        return Itinerario(tramos[0].salida, tramos[-1].llegada, tramos)

    def bajar_cerca(self, r, destino):
        """``r`` bajando del último vehículo en la parada de su recorrido más cercana al destino (#474), salvo que la
        que eligió RAPTOR llegue claramente antes (``BAJAR_ANTES_S``). RAPTOR se queda con la llegada más temprana,
        aunque sea por segundos: bajarse antes y andar 140 m más para llegar 40 s antes."""
        if len(r.tramos) < 2 or r.tramos[-1].tipo != 'pie' or r.tramos[-2].tipo != 'viaje' or not r.tramos[-1].metros:
            return r
        viaje = r.tramos[-2]
        pat = self.patrones[viaje.patron]
        v = pat['viajes'][viaje.viaje]
        egreso = {}
        for s, seg, m in destino:
            if s not in egreso or m < egreso[s][1]:
                egreso[s] = (seg, m)
        anda_s = r.tramos[-1].llegada - r.tramos[-1].salida
        mejor = None
        for pos in range(viaje.i_sube + 1, len(pat['paradas'])):
            s = pat['paradas'][pos]
            if s not in egreso or (v['baja'] is not None and not v['baja'][pos]):
                continue
            seg, m = egreso[s]
            retraso = v['llegadas'][pos] + seg - r.llegada
            if m < r.tramos[-1].metros and retraso < min(BAJAR_ANTES_S, anda_s - seg) \
                    and (mejor is None or (m, retraso) < mejor[0]):
                mejor = ((m, retraso), pos, seg, m)
        if mejor is None:
            return r
        _clave, pos, seg, m = mejor
        baja = v['llegadas'][pos]
        nuevo = Tramo('viaje', viaje.desde, self.ids[pat['paradas'][pos]], viaje.salida, baja, patron=viaje.patron,
                      viaje=viaje.viaje, i_sube=viaje.i_sube, i_baja=pos)
        acc = self.acceso_est[pat['paradas'][pos]]
        tramos = r.tramos[:-2] + [nuevo] + ([Tramo('pie', nuevo.hasta, 'destino', baja, baja + seg, metros=m,
                                                   acceso=(acc, 0))] if m or acc else [])
        return Itinerario(r.salida, tramos[-1].llegada, tramos)

    # -------------------------------------------------------------------------------------- consulta
    def acceso(self, lat, lon, paradas=None):
        """Paradas de partida o llegada: las de un lugar (sin andar) y las de alrededor, o las cercanas a un punto. Los
        segundos incluyen entrar o salir de la estación (``acceso_est``, #486)."""
        if not paradas:
            lista = self.cercanas(lat, lon)
        else:
            propias = {self.indice[p] for p in paradas if p in self.indice}
            lista = [(i, 0, 0) for i in propias]
            lista += [x for x in self.cercanas(lat, lon) if x[0] not in propias]
        return [(i, seg + self.acceso_est[i], m) for i, seg, m in lista]

    def planificar(self, lat_o, lon_o, lat_d, lon_d, salida, max_rondas=MAX_RONDAS, paradas_o=None, paradas_d=None):
        """Itinerarios de Pareto (más rápido / menos transbordos) saliendo a partir de ``salida`` (segundos).

        ``paradas_o``/``paradas_d``: paradas de un lugar buscado por nombre (se empieza o termina en ellas)."""
        resultados = self._planificar(lat_o, lon_o, lat_d, lon_d, salida, max_rondas, paradas_o, paradas_d)[1]
        andando = self.andando(lat_o, lon_o, lat_d, lon_d, salida)
        if andando and (not resultados or andando.llegada <= resultados[0].llegada) \
                and not andar_detras(andando, resultados):
            resultados.insert(0, andando)
        elif andando and (not resultados or andando.llegada <= resultados[0].llegada):
            resultados.insert(1, andando)
        return [self.con_accesos(r) for r in resultados]

    def andando(self, lat_o, lon_o, lat_d, lon_d, salida):
        """«Solo a pie» desde ``salida``, o None si pasa de ``ANDAR_MAX_S`` (por la calle si hay grafo: de Pasai San
        Pedro a Donibane no son 9 min sino 82, y con ``ANDAR_MAX_S`` ni se proponen)."""
        d = distancia_m(lat_o, lon_o, lat_d, lon_d)
        seg, metros, trazado = a_pie(d), round(d), None
        g = self.grafo()
        if g is not None and a_pie(d) <= ANDAR_MAX_S:
            try:
                res = g.camino(lat_o, lon_o, lat_d, lon_d, max_m=ANDAR_MAX_S * VELOCIDAD_PIE)
            except Exception as exc:                    # noqa: BLE001 - un grafo roto no da un 500: recta
                self._fallo_calles(exc)
                res = None
            if res is not None:
                calle, puntos = res
                if puntos is None:
                    return None                         # por la calle no se llega en ``ANDAR_MAX_S``
                if seg > PIE_LARGO_S or desvio(calle, d):
                    calle = max(calle, d * RODEO)
                    seg, metros = round(calle / VELOCIDAD_PIE), round(calle / RODEO)
                trazado = pie_mod.redondear(pie_mod.simplificar(puntos))
        if seg > ANDAR_MAX_S:
            return None
        return Itinerario(salida, salida + seg, [Tramo('pie', 'origen', 'destino', salida, salida + seg,
                                                       metros=metros, trazado=trazado)])

    def trazar(self, itinerario, lat_o, lon_o, lat_d, lon_d):
        """Pone a cada tramo a pie su ``trazado`` por la calle (si hay grafo y calle cerca de sus dos extremos)."""
        g = self.grafo()
        if g is None:
            return itinerario
        for t in itinerario.tramos:
            if t.tipo != 'pie' or t.trazado is not None:
                continue
            a = (lat_o, lon_o) if t.desde == 'origen' else self.coords[self.indice[t.desde]]
            b = (lat_d, lon_d) if t.hasta == 'destino' else self.coords[self.indice[t.hasta]]
            # desde la parada o desde una hermana (el otro andén), lo más corto, y acabando en la propia parada
            de_a = [(a, 0.0)] if t.desde == 'origen' else self._con_suyas(t.desde)
            a_b = [(b, 0.0)] if t.hasta == 'destino' else self._con_suyas(t.hasta)
            mejor = None
            for (pa, sa) in de_a:
                for (pb, sb) in a_b:
                    try:
                        res = g.camino(*pa, *pb, max_m=max(2000, (t.metros or 0) * RODEO * 3))
                    except Exception:                   # noqa: BLE001 - sin trazado el tramo se dibuja recto
                        res = None
                    if res is not None and res[1] is not None and (mejor is None or res[0] + sa + sb < mejor[0]):
                        mejor = (res[0] + sa + sb, res[1])
            if mejor is not None:
                puntos = list(mejor[1])
                if puntos[0] != a:
                    puntos.insert(0, a)
                if puntos[-1] != b:
                    puntos.append(b)
                t.trazado = pie_mod.redondear(pie_mod.simplificar(puntos))
        return itinerario

    def _con_suyas(self, pid):
        i = self.indice[pid]
        return [(self.coords[i], 0.0)] + [(self.coords[h], sep) for h, sep in self.hermanas.get(i, ())]

    def _planificar(self, lat_o, lon_o, lat_d, lon_d, salida, max_rondas=MAX_RONDAS, paradas_o=None, paradas_d=None,
                    andar_poco=True, salida_min=None, solo_cerca=False):
        """(los de la búsqueda principal, todos): los de andar poco no cuentan para buscar salidas siguientes. Los
        principales, tal como salen de RAPTOR: subidos más cerca podrían salir antes que ``salida`` y la búsqueda de
        la salida siguiente no avanzaría.

        ``salida_min``: la hora pedida, desde la que se puede salir para subir al mismo vehículo en una parada más
        cercana (``subir_cerca``); por defecto, ``salida``. ``solo_cerca``: solo paradas de partida a
        ``criterio.CERCA_M`` o menos por la calle (#486)."""
        origen = self.acceso(lat_o, lon_o, paradas_o)
        if solo_cerca:
            origen = [x for x in origen if x[2] * RODEO <= criterio.CERCA_M]
            if not origen:
                return [], []
        destino = self.acceso(lat_d, lon_d, paradas_d)
        desde = salida if salida_min is None else min(salida, salida_min)
        principales = self._buscar(origen, destino, salida, max_rondas)
        resultados = [self.bajar_cerca(self.subir_cerca(r, origen, desde), destino) for r in principales]
        # RAPTOR solo optimiza llegada y transbordos: si lo mejor anda más de 400 m al principio o al final, se busca
        # también andando poco, para poder ofrecer el bus que llega algo después pero ahorra el paseo (#216).
        extremos = [t for r in resultados for t in (r.tramos[0], r.tramos[-1])]
        if andar_poco and any(t.tipo == 'pie' and (t.metros or 0) > ANDAR_LIBRE_M for t in extremos):
            corto_o = [x for x in origen if x[2] <= ANDAR_LIBRE_M] or origen
            corto_d = [x for x in destino if x[2] <= ANDAR_LIBRE_M] or destino
            if len(corto_o) < len(origen) or len(corto_d) < len(destino):
                vistas = {firma(r) for r in resultados}
                resultados = resultados + [self.bajar_cerca(self.subir_cerca(r, origen, desde), destino)
                                           for r in self._buscar(corto_o, corto_d, salida, max_rondas)
                                           if firma(r) not in vistas]
        return principales, resultados

    def subir_cerca(self, r, origen, salida_min):
        """``r`` subiendo al primer vehículo en la parada de su recorrido más cercana al origen (#474).

        RAPTOR recorre cada patrón desde la primera parada a la que se llega y solo cambia de parada de subida si en
        otra se coge un viaje **anterior**: con el mismo viaje se queda la primera. En un recorrido en bucle eso
        mandaba andar 500 m a Otxoki para coger el 33 que dos minutos después para en Txara II, al lado de casa; y,
        en una salida siguiente, 1,1 km a Zubiaurre 70 porque a Basotxiki se llegaba 5 s tarde desde esa salida,
        aunque saliendo medio minuto antes (y después de la hora pedida) se cogía el mismo 8. Aquí se mira cada
        parada del mismo viaje antes de bajarse a la que se llega andando saliendo desde ``salida_min`` y se sube en
        la que menos se anda (la llegada no cambia)."""
        if len(r.tramos) < 2 or r.tramos[0].tipo != 'pie' or r.tramos[1].tipo != 'viaje' or not r.tramos[0].metros:
            return r
        viaje = r.tramos[1]
        pat = self.patrones[viaje.patron]
        v = pat['viajes'][viaje.viaje]
        acceso = {}
        for s, seg, m in origen:
            if s not in acceso or m < acceso[s][1]:
                acceso[s] = (seg, m)
        mejor = None
        for pos in range(viaje.i_baja):
            s = pat['paradas'][pos]
            if s not in acceso or (v['sube'] is not None and not v['sube'][pos]):
                continue
            seg, m = acceso[s]
            if salida_min + seg > v['salidas'][pos]:
                continue
            clave = (m, -v['salidas'][pos])
            if m < r.tramos[0].metros and (mejor is None or clave < mejor[0]):
                mejor = (clave, pos, seg, m)
        if mejor is None:
            return r
        _clave, pos, seg, m = mejor
        sube = v['salidas'][pos]
        nuevo = Tramo('viaje', self.ids[pat['paradas'][pos]], viaje.hasta, sube, viaje.llegada, patron=viaje.patron,
                      viaje=viaje.viaje, i_sube=pos, i_baja=viaje.i_baja)
        acc = self.acceso_est[pat['paradas'][pos]]
        tramos = ([Tramo('pie', 'origen', nuevo.desde, sube - seg, sube, metros=m, acceso=(0, acc))] if m or acc
                  else []) + [nuevo] + r.tramos[2:]
        return Itinerario(tramos[0].salida, r.llegada, tramos)

    def opciones(self, lat_o, lon_o, lat_d, lon_d, salida, n=3, paradas_o=None, paradas_d=None, traza=None,
                 pesos=None, llegada_max=None, no_antes=None):
        """Hasta ``n`` (como mucho ``criterio.MAX_OPCIONES``) itinerarios con el criterio de ``criterio`` (#486, #491),
        cada uno con su papel (``rol``) y las salidas siguientes del mismo recorrido (``siguientes``): primero la de
        menor coste (``coste_opcion``) y después, por coste, las que entran por sus reglas (``elegir_opciones``). Si un
        bus se alcanza lejos porque ya pasó por una parada cercana, se dice (``alcance``) y el siguiente de esa línea
        desde la parada cercana también es candidato. ``traza`` (un dict, para medir): recibe en 'validas' las
        candidatas antes de quitar dominadas, rodeos y madrugones, para que la batería no mida el filtro con su salida.

        Opciones de ruta (#503): ``pesos`` (``criterio.CRITERIOS``) cambia solo la elección de la lista; los filtros son
        los mismos. ``llegada_max`` («llegar a»): ``salida`` no cuenta; se busca desde antes de esa hora
        (``_desde_para_llegar``), solo valen los viajes que llegan a tiempo y, de ellos, mejor los que salen más tarde.
        La hora vale por minutos, como se enseña: llegar a las 09:14:40 es llegar a las 09:14 (probador en #504).
        ``no_antes`` (hoy, la hora actual): «llegar a» no busca desde antes ni da nada que salga antes."""
        consulta = (lat_o, lon_o, lat_d, lon_d, paradas_o, paradas_d)
        filtro = pesos is not None or llegada_max is not None
        sondeo = []
        if llegada_max is not None:
            llegada_max = hasta_el_minuto(llegada_max)
            salida, sondeo = self._desde_para_llegar(consulta, llegada_max, no_antes)
        else:
            no_antes = None
        vistas, principales = self._recoger(consulta, salida, n, hasta=llegada_max)
        for r in sondeo:              # lo que llega a tiempo desde el sondeo (de noche, el último tren sale antes)
            vistas.setdefault(firma(r), r)
        if llegada_max is not None:
            # pasada final desde la salida más tardía que llega a tiempo, con sus salidas siguientes hasta esa hora:
            # las vueltas desde antes podían acabarse sin llegar a ella (el 33 de las 17:30 de Añorga, revisor en #504)
            hecho = set()
            for _ in range(criterio.LLEGADA_PASADAS):
                ultimo = max((r.salida for r in vistas.values() if r.vehiculos and r.llegada <= llegada_max),
                             default=None)
                if ultimo is None or ultimo in hecho:
                    break
                hecho.add(ultimo)
                otras, principales_otras = self._recoger(consulta, ultimo, n, hasta=llegada_max)
                for f, r in otras.items():
                    vistas.setdefault(f, r)
                principales |= principales_otras
        origen = self.acceso(lat_o, lon_o, paradas_o)
        if any(m * RODEO > criterio.CERCA_M for _s, _seg, m in origen):
            # lo cercano se busca aparte, con sus propias salidas siguientes: la búsqueda completa no lo encuentra
            # cuando desde más lejos se llega antes (el 33 desde Txara II frente al bus desde Ulia, #486)
            cerca, principales_cerca = self._recoger(consulta, salida, n, solo_cerca=True, hasta=llegada_max)
            for f, r in cerca.items():
                vistas.setdefault(f, r)
            principales |= principales_cerca
        # los directos desde cerca, aparte: RAPTOR se queda con la llegada más temprana y perdía el que sale de la
        # esquina y llega 2 min después (#491 F3)
        # (ya salen lo más tarde posible: no se retrasan, que cada retraso son varias búsquedas)
        for r in self._directos(origen, self.acceso(lat_d, lon_d, paradas_d), salida, llegada_max):
            if firma(r) not in vistas:
                vistas[firma(r)] = r
                principales.add(firma(r))
        retrasadas = set()

        def retrasar(r):
            if firma(r) in principales or id(r) in retrasadas:
                return r
            nueva = self._retrasar(r, consulta, n, solo_cerca=es_cercana(r))
            retrasadas.add(id(nueva))
            return nueva
        validas = [r for r in vistas.values() if r.vehiculos and espera_max(r) <= ESPERA_TRANSBORDO_MAX_S]
        validas += self._comodas(validas, consulta, salida, origen)
        if llegada_max is not None:
            validas = [r for r in validas if r.llegada <= llegada_max]
        if no_antes is not None:
            validas = [r for r in validas if r.salida >= no_antes]
        if traza is not None:
            traza['validas'] = list(validas)
        # cada grupo se depura por separado (una opción de lejos nunca quita una de cerca), para retrasar lo que se
        # encontró saliendo antes de lo necesario; las válidas sin retrasar también son candidatas (#491)
        cercanas = self._depurar([r for r in validas if es_cercana(r)], principales, retrasar, lat_d, lon_d)
        lejanas = self._depurar([r for r in validas if not es_cercana(r)], principales, retrasar, lat_d, lon_d)
        candidatas = {}
        for r in validas + sin_gemelas([retrasar(r) for r in cercanas + lejanas]):
            candidatas.setdefault((firma(r), r.salida, r.llegada), r)
        # salir antes para llegar igual andando poco menos no es otra opción (#224): el coste solo mira la llegada
        candidatas = sin_madrugar(list(candidatas.values()))
        # ni rodeos (#216, #224), como en cada grupo depurado: las válidas sin depurar los traían de vuelta
        candidatas = self.sin_rodeos_por_grupos(candidatas, lat_d, lon_d, llegada_max)
        andando = self.andando(lat_o, lon_o, lat_d, lon_d, salida)
        if andando is not None and llegada_max is not None:
            # «llegar a»: andando se sale justo para llegar a esa hora
            inicio = llegada_max - (andando.llegada - andando.salida)
            andando = (self.andando(lat_o, lon_o, lat_d, lon_d, inicio)
                       if inicio >= max(0, no_antes or 0) else None)
        # ir andando compite por coste si dura hasta ``ANDAR_SIEMPRE_S``; más, solo sin transporte o si llega mucho antes
        corto = andando is not None and andando.llegada - andando.salida <= ANDAR_SIEMPRE_S
        maximo = min(n, criterio.MAX_OPCIONES)
        elegidas = elegir_opciones(candidatas + ([andando] if corto else []), maximo, salida, self.claves, pesos,
                                   llegada_max)
        # y ninguna de las otras es un rodeo de la primera (#227): la primera es la de menor coste, así que esto nunca
        # quita una opción que cuesta menos ni cambia cuál va primera (E4 de #228: el BU06 de 67 min frente al C1 + 17)
        if elegidas and elegidas[0].vehiculos:
            primera = elegidas[0]
            sobran = {id(r) for r in candidatas
                      if r is not primera and self.rodeo_de(r, primera, lat_d, lon_d, llegada_max)}
            if sobran:
                candidatas = [r for r in candidatas if id(r) not in sobran]
                elegidas = elegir_opciones(candidatas + ([andando] if corto else []), maximo, salida, self.claves,
                                           pesos, llegada_max)
        if andando is not None and not corto and (
                not elegidas or andando.llegada <= elegidas[0].llegada - criterio.COMODA_MARGEN_S):
            andando.rol = 'a_pie'
            elegidas = (elegidas + [andando])[:maximo]
        if filtro:
            roles_ciertos(elegidas)
        for r in elegidas:
            r.siguientes = self.siguientes(r, candidatas)
        return [self.con_accesos(self.trazar(r, lat_o, lon_o, lat_d, lon_d)) for r in elegidas]

    def claves(self, it):
        """(recorrido, parada de subida, primera línea) de ``it`` para la variedad de la lista (#491). El recorrido son
        las paradas de subida y bajada de cada vehículo, por nombre y sin horas ni líneas: el T1 ocho minutos después
        del E1 entre las mismas estaciones es la salida siguiente, no otra opción. Ir andando: ((), None, None)."""
        viajes = [t for t in it.tramos if t.tipo == 'viaje']
        if not viajes:
            return (), None, None
        nombre = self.red['paradas']
        ruta = tuple((nombre[t.desde]['nombre'], nombre[t.hasta]['nombre']) for t in viajes)
        return ruta, ruta[0][0], self.patrones[viajes[0].patron]['datos']['linea']

    def lineas(self, it):
        return [self.patrones[t.patron]['datos']['linea'] for t in it.tramos if t.tipo == 'viaje']

    def siguientes(self, it, candidatas):
        """[(salida, llegada, líneas)] del mismo recorrido (``claves``) que salen después que ``it`` y en la hora
        siguiente (``criterio.SIGUIENTE_MAX_S``), como mucho ``criterio.SIGUIENTES_MAX``, una por minuto de salida y sin
        las que andan más de 1 min más (otro camino a pie hasta las mismas paradas no es el mismo recorrido)."""
        if not it.vehiculos:
            return []
        ruta, anda = self.claves(it)[0], a_pie_s(it)
        vistas, res = {minuto(it.salida)}, []
        for r in sorted((r for r in candidatas if it.salida < r.salida <= it.salida + criterio.SIGUIENTE_MAX_S
                         and self.claves(r)[0] == ruta
                         and a_pie_s(r) <= anda + criterio.IGUAL_PIE_S), key=lambda r: (r.salida, r.llegada)):
            if minuto(r.salida) not in vistas and len(res) < criterio.SIGUIENTES_MAX:
                vistas.add(minuto(r.salida))
                res.append((r.salida, r.llegada, self.lineas(r)))
        return res

    def _directos(self, origen, destino, salida, llegada_max=None):
        """Sin transbordo desde cada parada a ``criterio.DIRECTOS_M`` o menos por la calle: en cada patrón, el primer
        viaje que se coge, si sale como mucho ``criterio.SIGUIENTE_MAX_S`` después, y la parada de bajada con la que
        antes se llega (``bajar_cerca`` después). Uno por viaje: el que menos anda (#491 F3). Con ``llegada_max``
        («llegar a», #503), en cada patrón el último viaje que llega a tiempo, en lugar del primero."""
        egreso = {}
        for b, seg, m in destino:
            if b not in egreso or m < egreso[b][1]:
                egreso[b] = (seg, m)
        mejores = {}
        for s, seg, m in origen:
            if m * RODEO > criterio.DIRECTOS_M:
                continue
            for pt, pos in self.por_parada[s]:
                pat = self.patrones[pt]
                viajes, columna = pat['viajes'], pat['salidas'][pos]
                j = bisect.bisect_left(columna, salida + seg)
                tope = salida + criterio.SIGUIENTE_MAX_S if llegada_max is None else llegada_max
                posibles = []
                while j < len(columna) and columna[j] <= tope:   # ni el de las 20:22 para las 08:15
                    if viajes[j]['sube'] is None or viajes[j]['sube'][pos]:
                        posibles.append(j)
                        if llegada_max is None:
                            break
                    j += 1
                bajada = None
                for j in reversed(posibles):
                    v = viajes[j]
                    for q in range(pos + 1, len(pat['paradas'])):
                        b = pat['paradas'][q]
                        if b in egreso and (v['baja'] is None or v['baja'][q]):
                            clave = (v['llegadas'][q] + egreso[b][0], egreso[b][1])
                            if (bajada is None or clave < bajada[0]) and (llegada_max is None or clave[0] <= llegada_max):
                                bajada = (clave, q)
                    if bajada is not None:
                        break
                if bajada is None:
                    continue
                clave = (bajada[0][0], m + bajada[0][1])
                if (pt, j) not in mejores or clave < mejores[(pt, j)][0]:
                    mejores[(pt, j)] = (clave, s, seg, m, pos, bajada[1])
        res = []
        for (pt, j), (_clave, s, seg, m, pos, q) in mejores.items():
            v = self.patrones[pt]['viajes'][j]
            b = self.patrones[pt]['paradas'][q]
            sb, mb = egreso[b]
            sale, llega = v['salidas'][pos], v['llegadas'][q]
            tramos = [Tramo('viaje', self.ids[s], self.ids[b], sale, llega, patron=pt, viaje=j, i_sube=pos, i_baja=q)]
            if m or seg:
                tramos.insert(0, Tramo('pie', 'origen', self.ids[s], sale - seg, sale, metros=m,
                                       acceso=(0, self.acceso_est[s])))
            if mb or sb:
                tramos.append(Tramo('pie', self.ids[b], 'destino', llega, llega + sb, metros=mb,
                                    acceso=(self.acceso_est[b], 0)))
            res.append(self.bajar_cerca(Itinerario(tramos[0].salida, tramos[-1].llegada, tramos), destino))
        return res

    def _recoger(self, consulta, salida, n, solo_cerca=False, hasta=None):
        """({firma: itinerario}, firmas principales) de la hora pedida y de las salidas siguientes. Con ``hasta``
        («llegar a», #503), las salidas siguientes siguen mientras algo llegue a tiempo, como mucho
        ``criterio.LLEGADA_VUELTAS``."""
        lat_o, lon_o, lat_d, lon_d, paradas_o, paradas_d = consulta
        vistas, desde, principales = {}, salida, set()
        for vuelta in range(n + 3 if hasta is None else criterio.LLEGADA_VUELTAS):
            # la búsqueda de andar poco, solo en la primera vuelta: repetirla en cada salida siguiente subía el coste
            # de la consulta un 50 %; lo que encuentra se retrasa al final (``_retrasar``)
            res, todos = self._planificar(lat_o, lon_o, lat_d, lon_d, desde, paradas_o=paradas_o, paradas_d=paradas_d,
                                          andar_poco=vuelta == 0, salida_min=salida, solo_cerca=solo_cerca)
            for r in todos:
                vistas.setdefault(firma(r), r)
            # una espera de transbordo de más de una hora no cuenta para el corte, pero sí para buscar la salida
            # siguiente: con un vehículo posterior la espera suele ser menor (#251)
            principales.update(firma(r) for r in res if espera_max(r) <= ESPERA_TRANSBORDO_MAX_S)
            con_vehiculo = [r for r in res if r.vehiculos]
            # el corte solo cuenta la búsqueda principal: las de andar poco no deben dejar sin la salida más tardía
            if not con_vehiculo or (len(principales) >= n + 2 if hasta is None
                                    else all(r.llegada > hasta for r in con_vehiculo)):
                break
            # siguiente búsqueda: justo después de que salga el primer vehículo de la opción que antes sale
            # (una espera de más de una hora cuenta como si saliera tan tarde como para esperar solo una hora)
            r0 = min(con_vehiculo, key=lambda r: primer_vehiculo(r).salida + salto(r))
            desde = siguiente_salida(r0)
        return vistas, principales

    def _desde_para_llegar(self, consulta, llegada_max, no_antes=None):
        """Desde qué hora buscar para llegar a ``llegada_max`` (#503): una búsqueda de sondeo que sale
        ``criterio.LLEGADA_SONDEO_S`` antes da lo que dura el viaje más corto, y se empieza ``criterio.LLEGADA_MARGEN_S``
        antes de esa duración. Si desde el sondeo nada llega a tiempo, desde ``criterio.LLEGADA_VENTANA_MAX_S`` antes.
        Devuelve (hora, itinerarios del sondeo que llegan a tiempo): con un tren cada hora, el que llega a tiempo puede
        salir antes de esa hora. Con ``no_antes`` (hoy, la hora actual) no se busca desde antes de ella."""
        lat_o, lon_o, lat_d, lon_d, paradas_o, paradas_d = consulta
        cero = max(0, no_antes or 0)
        inicio = max(cero, llegada_max - criterio.LLEGADA_VENTANA_MAX_S)
        sondeo = max(cero, llegada_max - criterio.LLEGADA_SONDEO_S)
        res, todos = self._planificar(lat_o, lon_o, lat_d, lon_d, sondeo, paradas_o=paradas_o, paradas_d=paradas_d,
                                      salida_min=sondeo)
        # ``res`` y ``todos`` no son los mismos objetos (``res`` sale ajustado): se mira cada lista por separado; con
        # ``r in a_tiempo`` nunca se reconocían y se empezaba siempre 3 h antes (revisor en #504)
        principales = [r for r in res if r.vehiculos and r.llegada <= llegada_max]
        a_tiempo = [r for r in principales + [r for r in todos if r.vehiculos and r.llegada <= llegada_max]
                    if r.salida >= cero]
        if not principales:
            return inicio, a_tiempo
        dura = min(r.llegada - r.salida for r in principales)
        return max(inicio, llegada_max - dura - criterio.LLEGADA_MARGEN_S), a_tiempo

    def _depurar(self, itinerarios, principales, retrasar, lat_d, lon_d):
        """Sin dominadas, gemelas, rodeos ni peores en todo (#224, #252), dentro de un grupo."""
        ordenadas = sorted(itinerarios, key=lambda r: (r.llegada, r.transbordos))

        # Se descartan las dominadas: llegar más tarde, con más transbordos y saliendo antes (salvo andar mucho menos)
        def domina(o, r):
            if r.caminando_m <= o.caminando_m - ALTERNATIVA_ANDA_MENOS_M:
                return False
            extra = r.transbordos - o.transbordos
            if extra > 0 and o.llegada <= r.llegada + TRANSBORDO_VALE_S * extra and o.salida >= r.salida - 300:
                return True                  # ahorrar unos minutos no justifica otro transbordo
            return (o.llegada <= r.llegada and o.transbordos <= r.transbordos and o.salida >= r.salida and
                    (o.llegada < r.llegada or o.transbordos < r.transbordos or o.salida > r.salida))
        # Solo descarta una opción otra que se queda (en orden de coste): sin cadenas en las que una opción ya
        # descartada se lleva por delante a otra mejor. En un empate gana la que sale más tarde: si no, se quedaban
        # las dos («sal antes para llegar a la misma hora»)
        utiles = []
        for r in sorted(ordenadas, key=lambda r: (coste(r), r.llegada, -r.salida)):
            if not any(domina(o, r) for o in utiles):
                utiles.append(r)
        utiles = sin_gemelas(utiles)
        # Sin las peores en todo antes de recortar a ``n``: el hueco lo ocupa otra (#252). Una opción de andar poco
        # se juzga ya retrasada (sale lo antes posible, y retrasada puede ser la mejor: Donostizarra → Kursaal);
        # solo se retrasan las que se iban a quitar, porque cada una cuesta varias búsquedas
        candidatas = self.sin_rodeos(utiles, lat_d, lon_d)
        quedan = sin_peores(candidatas)
        if any(firma(r) not in principales and all(r is not q for q in quedan) for r in candidatas):
            candidatas = sin_gemelas([r if any(r is q for q in quedan) else retrasar(r) for r in candidatas])
        return sin_peores(candidatas)

    def _comodas(self, itinerarios, consulta, salida, origen):
        """Marca los que alcanzan lejos un bus que ya pasó por una parada más cercana de su recorrido (a
        ``criterio.MEDIO_M`` o menos; ``alcance``) y devuelve, para cada uno, el siguiente de esa línea desde la parada
        cercana: la opción cómoda, candidata a «menos a pie» (#486)."""
        acceso = {}
        for s, seg, m in origen:
            if m * RODEO <= criterio.MEDIO_M and (s not in acceso or m < acceso[s][1]):
                acceso[s] = (seg, m)
        nuevas, vistas = [], {firma(r) for r in itinerarios}
        for r in itinerarios:
            i = next(k for k, t in enumerate(r.tramos) if t.tipo == 'viaje')
            anda = r.tramos[0].metros if i == 1 else 0
            t = r.tramos[i]
            pat = self.patrones[t.patron]
            v = pat['viajes'][t.viaje]
            pasadas = [(acceso[s][1], pos, s) for pos, s in enumerate(pat['paradas'][:t.i_sube])
                       if s in acceso and acceso[s][1] < anda and salida + acceso[s][0] > v['salidas'][pos]
                       and (v['sube'] is None or v['sube'][pos])]
            if not pasadas:
                continue
            _m, pos, s = min(pasadas)
            r.alcance = {'parada': self.ids[s], 'paso': v['salidas'][pos], 'alcanza': t.desde}
            comoda = self._siguiente_desde(r, t, s, acceso[s], consulta, salida)
            if comoda is not None and firma(comoda) not in vistas and espera_max(comoda) <= ESPERA_TRANSBORDO_MAX_S:
                vistas.add(firma(comoda))
                nuevas.append(comoda)
        return nuevas

    def _siguiente_desde(self, r, t, s, acceso_s, consulta, salida):
        """El siguiente viaje de la línea de ``t`` desde la parada cercana ``s``, hasta el destino, si sale como mucho
        ``criterio.SIGUIENTE_MAX_S`` después de ``salida`` (o None)."""
        lat_o, lon_o, lat_d, lon_d, paradas_o, paradas_d = consulta
        seg, m = acceso_s
        linea = self.patrones[t.patron]['datos']['linea']
        destino = self.acceso(lat_d, lon_d, paradas_d)
        tope = salida + criterio.SIGUIENTE_MAX_S                # ni un 33 de las 22:41 para las 08:15 (#491 F4)
        for res in self._buscar([(s, seg, m)], destino, salida):
            if res.vehiculos and self.patrones[primer_vehiculo(res).patron]['datos']['linea'] == linea:
                return self.bajar_cerca(res, destino) if primer_vehiculo(res).salida <= tope else None
        # RAPTOR da la más rápida desde ``s``: si es otra línea, se busca desde que sale el siguiente de esta
        pat = self.patrones[t.patron]
        pos = pat['paradas'].index(s)
        columna = pat['salidas'][pos]
        j = bisect.bisect_left(columna, salida + seg)
        if j >= len(columna) or columna[j] > tope:
            return None
        for res in self._buscar([(s, seg, m)], destino, columna[j] - seg):
            if res.vehiculos and self.patrones[primer_vehiculo(res).patron]['datos']['linea'] == linea:
                return self.bajar_cerca(res, destino)
        return None

    def _retrasar(self, r, consulta, n, solo_cerca=False):
        """La salida más tardía con la que se llega igual, con los mismos transbordos y sin andar más (una opción de la
        búsqueda de andar poco se encuentra solo en la primera vuelta, saliendo lo antes posible)."""
        lat_o, lon_o, lat_d, lon_d, paradas_o, paradas_d = consulta
        for _ in range(n + 3):
            acceso = r.tramos[0].llegada - r.tramos[0].salida if r.tramos[0].tipo == 'pie' else 0
            desde = primer_vehiculo(r).salida - acceso + 60
            _res, todos = self._planificar(lat_o, lon_o, lat_d, lon_d, desde, paradas_o=paradas_o,
                                           paradas_d=paradas_d, solo_cerca=solo_cerca)
            mejores = [x for x in todos if x.vehiculos and x.salida > r.salida and x.llegada <= r.llegada
                       and x.transbordos <= r.transbordos and x.caminando_m <= r.caminando_m + 100]
            if not mejores:
                return r
            r = max(mejores, key=lambda x: (x.salida, -x.llegada))
        return r

    def sin_rodeos_por_grupos(self, itinerarios, lat_d, lon_d, llegada_max=None):
        """``sin_rodeos`` por separado en las que empiezan cerca y en las que empiezan lejos (``es_cercana``), como
        ``_depurar``: con todas juntas, el tren al que se llega andando 1 km era la referencia y el bus desde la puerta
        salía como «rodeo» (Loiola y Aiete → Boulevard, revisor en #499). Una opción lejana nunca quita una cercana."""
        quedan = {id(r) for grupo in (True, False)
                  for r in self.sin_rodeos([r for r in itinerarios if es_cercana(r) == grupo], lat_d, lon_d,
                                           llegada_max)}
        return [r for r in itinerarios if id(r) in quedan]

    def rodeo_de(self, r, p, lat_d, lon_d, llegada_max=None):
        """True si ``r`` es un rodeo frente a ``p`` (``RODEO_*``: a bordo más de 1,5 × ``p`` + 10 min, o un tramo que
        acaba 500 m más lejos del destino) y no lo compensa llegando 5 min antes o andando 600 m menos."""
        if not r.vehiculos or r.llegada <= p.llegada - RODEO_COMPENSA_S or r.caminando_m <= p.caminando_m - RODEO_ANDA_MENOS_M:
            return False
        if llegada_max is not None and r.salida >= p.salida + RODEO_COMPENSA_S:
            return False                  # «llegar a» (#503): salir 5 min más tarde también lo compensa
        if a_bordo(r) > RODEO_BORDO_FACTOR * a_bordo(p) + RODEO_BORDO_MARGEN_S:
            return True

        def lejos(pid):
            la, lo = self.coords[self.indice[pid]]
            return distancia_m(la, lo, lat_d, lon_d)
        return any(lejos(t.hasta) - lejos(t.desde) > RODEO_ALEJA_M for t in r.tramos if t.tipo == 'viaje')

    def sin_rodeos(self, itinerarios, lat_d, lon_d, llegada_max=None):
        """Quita los rodeos (``RODEO_*``) salvo que lleguen al menos 5 min antes, o anden 600 m menos, que cualquier
        opción sin rodeo. Con ``llegada_max`` («llegar a», #503), también se salvan los que salen al menos 5 min más
        tarde que todas las opciones sin rodeo: el conjunto abarca más de una hora y el bus de las 22:52 hacía rodeo del
        13 de las 23:35, el único que salía tarde (viaje 22, revisor en #504)."""
        con_vehiculo = [r for r in itinerarios if r.vehiculos]
        if not con_vehiculo:
            return itinerarios
        # referencia: la mejor con vehículo (ir andando tiene 0 min a bordo y haría rodeo de cualquier bus)
        bordo_mejor = a_bordo(min(con_vehiculo, key=lambda r: (coste(r), r.caminando_m)))

        def lejos(pid):
            la, lo = self.coords[self.indice[pid]]
            return distancia_m(la, lo, lat_d, lon_d)

        def rodeo(r):
            if a_bordo(r) > RODEO_BORDO_FACTOR * bordo_mejor + RODEO_BORDO_MARGEN_S:
                return True
            return any(lejos(t.hasta) - lejos(t.desde) > RODEO_ALEJA_M for t in r.tramos if t.tipo == 'viaje')
        rodeos = [rodeo(r) for r in itinerarios]
        if all(rodeos):
            return itinerarios
        directas = [r for r, x in zip(itinerarios, rodeos) if not x]
        llega = min(r.llegada for r in directas)
        anda = min(r.caminando_m for r in directas)
        sale = max(r.salida for r in directas)
        return [r for r, x in zip(itinerarios, rodeos)
                if not x or r.llegada <= llega - RODEO_COMPENSA_S or r.caminando_m <= anda - RODEO_ANDA_MENOS_M
                or (llegada_max is not None and r.salida >= sale + RODEO_COMPENSA_S)]


def desvio(calle, recta):
    """True si por la calle hay que andar bastante más que la recta × ``RODEO`` (``DESVIO``, ``DESVIO_MIN_M``)."""
    return calle > recta * RODEO * DESVIO and calle > recta * RODEO + DESVIO_MIN_M


def andar_detras(andando, itinerarios):
    """True si «solo a pie» dura más de 30 min y un vehículo llega como mucho 10 min después: no va primero (#255)."""
    return (andando.llegada - andando.salida > ANDAR_SIEMPRE_S
            and any(r.vehiculos and r.llegada <= andando.llegada + ANDAR_NO_PRIMERO_S for r in itinerarios))


def gemela(o, r):
    """True si ``r`` sobra al lado de ``o``: sale antes (o a la vez), no llega antes, no tiene menos transbordos y no
    ahorra al menos 400 m a pie (a la vez: no anda menos). «Sal antes para llegar a la misma hora» (#224)."""
    if (o.salida, o.llegada, o.transbordos, o.caminando_m) == (r.salida, r.llegada, r.transbordos, r.caminando_m):
        return False
    if not (o.salida >= r.salida and o.llegada <= r.llegada and o.transbordos <= r.transbordos):
        return False
    if o.salida > r.salida:
        return r.caminando_m > o.caminando_m - ALTERNATIVA_ANDA_MENOS_M
    return r.caminando_m >= o.caminando_m


def sin_gemelas(itinerarios):
    """Quita las gemelas. De la que sale más tarde a la que sale antes, y solo las que se quedan quitan a otras: el
    margen de 400 m hace que la relación no sea transitiva, y así no hay cadenas."""
    quedan = []
    for r in sorted(itinerarios, key=lambda r: (-r.salida, r.llegada, r.transbordos, r.caminando_m)):
        if not any(gemela(o, r) for o in quedan):
            quedan.append(r)
    return [r for r in itinerarios if any(r is q for q in quedan)]


def madruga(o, r):
    """True si ``r`` sobra al lado de ``o`` (#224 con el coste de #491): ``o`` sale después, no llega más tarde, no tiene
    más transbordos y ``r`` cuesta más (``coste_opcion``), contando, si sale al menos ``criterio.MADRUGAR_DESDE_S``
    antes, cada minuto de salir antes como ``criterio.COSTE_SALIR_ANTES``. Salir 15 min antes para andar 2,4 min menos,
    no (E1 de #228); salir 2 min antes con un transbordo más para andar 2,4 min menos, tampoco (Irun → Hondarribia);
    salir 1,6 min antes desde la esquina y llegar 1,5 min después que el Topo costando lo mismo, sí (Benta Berri →
    Intxaurrondo, #491 F3), y salir 5 min antes con un transbordo para no andar 1,1 km, también (Egia → Antiguo)."""
    if not (o.salida > r.salida and o.llegada <= r.llegada and o.transbordos <= r.transbordos):
        return False
    antes = o.salida - r.salida
    salir = criterio.COSTE_SALIR_ANTES * antes / 60 if antes >= criterio.MADRUGAR_DESDE_S else 0
    return coste_opcion(r, 0) + salir > coste_opcion(o, 0)


def sin_madrugar(itinerarios):
    """Quita los que madrugan sin compensar (``madruga``); solo los que se quedan quitan a otros, de la que sale más
    tarde a la que sale antes (sin cadenas)."""
    quedan = []
    for r in sorted(itinerarios, key=lambda r: (-r.salida, r.llegada, r.transbordos, a_pie_s(r))):
        if not any(madruga(o, r) for o in quedan):
            quedan.append(r)
    return [r for r in itinerarios if any(r is q for q in quedan)]


def peor_en_todo(o, r):
    """True si ``r`` sobra al lado de ``o``: ``o`` sale igual o más tarde, llega igual o antes, no tiene más
    transbordos y ``r`` no ahorra al menos ``PEOR_ANDA_MENOS_S`` a pie por cada transbordo de más (5 min si no tiene
    más). Las horas, en minutos, como se ven: «9 › 40 › T1» sale 12 s después y llega como el T1 directo, con dos
    transbordos más para andar 7 min menos (#252)."""
    if not (minuto(o.salida) >= minuto(r.salida) and minuto(o.llegada) <= minuto(r.llegada)
            and o.transbordos <= r.transbordos):
        return False
    ahorro = a_pie(o.caminando_m) - a_pie(r.caminando_m)
    return ahorro < PEOR_ANDA_MENOS_S * max(1, r.transbordos - o.transbordos)


def sin_peores(itinerarios):
    """Quita las opciones en transporte peores en todo que otra (``peor_en_todo``). Solo las que se quedan quitan a
    otras, de la preferible a la menos (sale más tarde, llega antes, menos transbordos, anda menos): sin cadenas y,
    entre dos iguales en todo, se queda una. «Solo a pie» no entra: se ofrece con sus propias reglas (#251)."""
    quedan = []
    for r in sorted((r for r in itinerarios if r.vehiculos),
                    key=lambda r: (-minuto(r.salida), minuto(r.llegada), r.transbordos, r.caminando_m, coste(r))):
        if not any(peor_en_todo(o, r) for o in quedan):
            quedan.append(r)
    return [r for r in itinerarios if not r.vehiculos or any(r is q for q in quedan)]


def minuto(s):
    return s // 60


def hasta_el_minuto(s):
    """Último segundo del minuto de ``s``: «llegar a las 09:14» admite llegar a las 09:14:59, que se enseña 09:14."""
    return s // 60 * 60 + 59


def domina(p, o):
    """True si ``p`` es mejor o igual que ``o`` en todo y mejor en algo, en minutos como se ven (#488, #491): anda lo
    mismo o menos de verdad (``a_pie_s``: calle y estación), no tiene más transbordos, llega en el mismo minuto o antes
    y sale en el mismo minuto o después («sal antes para llegar a la vez» no es otra opción)."""
    ap, ao = minuto(a_pie_s(p)), minuto(a_pie_s(o))
    lp, lo = minuto(p.llegada), minuto(o.llegada)
    sp, so = minuto(p.salida), minuto(o.salida)
    return (ap <= ao and p.transbordos <= o.transbordos and lp <= lo and sp >= so
            and (ap < ao or p.transbordos < o.transbordos or lp < lo or sp > so))


def sin_dominadas(itinerarios, todas):
    """Los de ``itinerarios`` que ninguna opción de ``todas`` domina (``domina``)."""
    return [o for o in itinerarios if not any(p is not o and domina(p, o) for p in todas)]


def espera_max(itinerario):
    """La espera de transbordo más larga: de llegar a una parada (en vehículo o andando) a salir el vehículo siguiente."""
    esperas = [t.salida - antes.llegada for i, (antes, t) in enumerate(zip(itinerario.tramos, itinerario.tramos[1:]))
               if t.tipo == 'viaje' and any(x.tipo == 'viaje' for x in itinerario.tramos[:i + 1])]
    return max(esperas, default=0)


def salto(r):
    """Cuánto más tarde habría que salir para no esperar más de una hora en un transbordo (0 si ya no espera tanto)."""
    return max(0, espera_max(r) - ESPERA_TRANSBORDO_MAX_S - 60)


def siguiente_salida(r):
    """Desde cuándo buscar la salida siguiente a ``r``: justo después de su primer vehículo o, si espera más de una
    hora en un transbordo, lo bastante tarde para esperar solo una hora (de noche, saltarse los búhos que no enlazan)."""
    acceso = r.tramos[0].llegada - r.tramos[0].salida if r.tramos[0].tipo == 'pie' else 0
    return primer_vehiculo(r).salida - acceso + 60 + salto(r)


def primer_vehiculo(itinerario):
    return next(t for t in itinerario.tramos if t.tipo == 'viaje')


def a_bordo(it):
    return sum(t.llegada - t.salida for t in it.tramos if t.tipo == 'viaje')


def es_euskotren(parada):
    """True si es una estación de tren de Euskotren (no sus autobuses de Lurraldebus, ni el bus del propio feed)."""
    return parada.get('operador') == 'euskotren' and any(m != 'bus' for m in parada.get('modos') or ())


def es_cercana(it):
    """True si la primera parada (o estación) está a ``criterio.CERCA_M`` o menos por la calle (#486)."""
    return acceso_m(it) * RODEO <= criterio.CERCA_M


def acceso_m(it):
    """Metros del planificador andados hasta el primer vehículo (0 si se empieza en la parada)."""
    return (it.tramos[0].metros or 0) if len(it.tramos) > 1 and it.tramos[0].tipo == 'pie' else 0


def a_pie_s(it):
    """Segundos andando en todo el viaje: principio, final y transbordos a pie (``segundos_a_pie``)."""
    return sum(segundos_a_pie(t) for t in it.tramos if t.tipo == 'pie')


def segundos_a_pie(t):
    """Lo que se anda en un tramo a pie: al principio y al final, su duración (por la calle si la hay); en un
    transbordo, sin el margen para cambiar de vehículo (``MARGEN_TRANSBORDO_S``), que es espera. Entrar y salir de
    las estaciones cuenta como andar (#486)."""
    if t.desde == 'origen' or t.hasta == 'destino':
        return t.llegada - t.salida
    return a_pie(t.metros or 0) + sum(t.acceso)


def calle_inicial_s(it):
    """Segundos por la calle hasta la primera parada o estación, sin entrar en ella (0 sin vehículo)."""
    t = it.tramos[0]
    if not it.vehiculos or t.tipo != 'pie':
        return 0
    return max(0, t.llegada - t.salida - sum(t.acceso))


def estacion_s(it):
    """Segundos de entrar y salir de estaciones en todo el viaje."""
    return sum(sum(t.acceso) for t in it.tramos if t.tipo == 'pie')


def coste_opcion(it, salida, pesos=None, llegada_max=None):
    """Coste generalizado en minutos (``criterio``, #491): llegada desde ``salida``, lo andado por la calle y en las
    estaciones, los transbordos y el recargo de la primera parada lejana. ``pesos``: los de una opción de ruta
    (``criterio.CRITERIOS``, #503) en lugar de los de ``criterio``. Con ``llegada_max`` («llegar a»), el tiempo cuenta
    desde que se sale de casa hasta esa hora: cuanto más tarde se sale, mejor."""
    p = pesos or {}
    est = estacion_s(it)
    tiempo = llegada_max - it.salida if llegada_max is not None else it.llegada - salida
    return (tiempo + p.get('COSTE_PIE', criterio.COSTE_PIE) * (a_pie_s(it) - est)
            + p.get('COSTE_ESTACION', criterio.COSTE_ESTACION) * est
            + p.get('COSTE_TRANSBORDO_S', criterio.COSTE_TRANSBORDO_S) * it.transbordos
            + p.get('RECARGO_PRIMERA', criterio.RECARGO_PRIMERA)
            * max(0, calle_inicial_s(it) - criterio.RECARGO_DESDE_S)) / 60


def roles_ciertos(elegidas):
    """Con una opción de ruta distinta de «mejor» o con «llegar a» (#503), los papeles que no son verdad frente a las
    otras enseñadas se quitan (``rol`` None): «menos a pie» si otra anda menos, «más rápida» si otra llega a la vez o
    antes, «sale antes» si otra sale a la vez o antes (al minuto, como se ven), y «equilibrada» siempre (con un filtro
    puesto no dice nada). «Desde cerca» e «ir andando» describen la opción y se quedan."""
    for r in elegidas:
        otras = [o for o in elegidas if o is not r]
        if r.rol == 'menos_a_pie' and any(a_pie_s(o) < a_pie_s(r) for o in otras):
            r.rol = None
        elif r.rol == 'mas_rapida' and any(minuto(o.llegada) <= minuto(r.llegada) for o in otras):
            r.rol = None
        elif r.rol == 'sale_ya' and any(minuto(o.salida) <= minuto(r.salida) for o in otras):
            r.rol = None
        elif r.rol == 'intermedia':
            r.rol = None
    return elegidas


def elegir_opciones(candidatas, n, salida, claves, pesos=None, llegada_max=None):
    """Hasta ``n`` opciones con su ``rol`` (``criterio``, #491). ``claves(it)`` da (recorrido, parada, línea).

    1. Fuera las dominadas (``domina``). La primera, la de menor coste (``coste_opcion``): «menos_a_pie», o «a_pie».
    2. «cercana», si la primera empieza a más de ``CERCA_M``: la de menor coste que empieza a ``CERCA_M`` o menos, con
       como mucho ``CERCANA_TRANSBORDOS``, que anda menos en total que la primera y llega como mucho
       ``CERCANA_MARGEN_S`` después.
    3. Las demás por coste, si andan como mucho ``IGUAL_PIE_S`` más que la primera y cuestan como mucho
       ``MARGEN_COSTE_S`` más; o si andan más pero lo pagan (``AHORRO_POR_MIN_ANDADO``) siendo más rápidas
       (``MAS_RAPIDA_AHORRO_S``) o saliendo antes (``SALE_YA_ANTES_S`` y ``SALE_YA_AHORRO_S``); o si empatan
       (``EMPATE_COSTE_S``) desde ``MEDIO_M`` o menos.

    Ninguna repite el recorrido de otra elegida (ese va en sus salidas siguientes), ni es casi igual a otra (menos de
    ``CASI_IGUAL_S`` de diferencia en la llegada y en lo andado), ni es la tercera desde la misma parada o con la misma
    primera línea. ``pesos`` y ``llegada_max``: los de ``coste_opcion`` (opciones de ruta y «llegar a», #503)."""
    if not candidatas or n < 1:
        return []
    coste = {id(r): coste_opcion(r, salida, pesos, llegada_max) for r in candidatas}
    clave = {id(r): claves(r) for r in candidatas}
    orden = sorted(sin_dominadas(candidatas, candidatas), key=lambda r: (coste[id(r)], r.llegada, a_pie_s(r)))
    primera = orden[0]
    primera.rol = 'menos_a_pie' if primera.vehiculos else 'a_pie'
    elegidas = [primera]

    def libre(r):
        ruta, parada, linea = clave[id(r)]
        if any(r is e or ruta == clave[id(e)][0] for e in elegidas):
            return False
        if any(abs(r.llegada - e.llegada) < criterio.CASI_IGUAL_S
               and abs(a_pie_s(r) - a_pie_s(e)) < criterio.CASI_IGUAL_S for e in elegidas):
            return False
        return not r.vehiculos or (sum(clave[id(e)][1] == parada for e in elegidas) < criterio.MISMA_PARADA_MAX
                                   and sum(clave[id(e)][2] == linea for e in elegidas) < criterio.MISMA_LINEA_MAX)
    if n > 1 and primera.vehiculos and not es_cercana(primera):
        cercana = next((r for r in orden if r.vehiculos and es_cercana(r)
                        and r.transbordos <= criterio.CERCANA_TRANSBORDOS
                        and r.llegada <= primera.llegada + criterio.CERCANA_MARGEN_S
                        and a_pie_s(r) < a_pie_s(primera) and libre(r)), None)
        if cercana is not None:
            cercana.rol = 'cercana'
            elegidas.append(cercana)
    for r in orden:
        if len(elegidas) >= n:
            break
        if not libre(r):
            continue
        mas, gana = a_pie_s(r) - a_pie_s(primera), primera.llegada - r.llegada
        sale_antes = r.salida <= min(e.salida for e in elegidas) - criterio.SALE_YA_ANTES_S
        if llegada_max is not None:
            # «llegar a» (#503): llegar antes de esa hora no es ganar nada; lo que se gana es salir más tarde
            gana, sale_antes = r.salida - primera.salida, False
        if mas <= criterio.IGUAL_PIE_S:
            entra = coste[id(r)] <= coste[id(primera)] + criterio.MARGEN_COSTE_S / 60
        else:
            paga = gana >= criterio.AHORRO_POR_MIN_ANDADO * mas
            entra = ((paga and (gana >= criterio.MAS_RAPIDA_AHORRO_S
                                or (sale_antes and gana >= criterio.SALE_YA_AHORRO_S)))
                     or (coste[id(r)] <= coste[id(primera)] + criterio.EMPATE_COSTE_S / 60
                         and acceso_m(r) * RODEO <= criterio.MEDIO_M))
        if not entra:
            continue
        # el papel dice por qué está: llega antes que todas, sale antes que todas o queda entre medias
        if not r.vehiculos:
            r.rol = 'a_pie'
        elif sale_antes and criterio.SALE_YA_AHORRO_S <= gana < criterio.MAS_RAPIDA_AHORRO_S:
            r.rol = 'sale_ya'
        elif r.llegada < min(e.llegada for e in elegidas):
            r.rol = 'mas_rapida'
        elif sale_antes:
            r.rol = 'sale_ya'
        else:
            r.rol = 'intermedia'
        elegidas.append(r)
    return elegidas


def coste(it):
    """Llegada + 5 min por transbordo + 3 min por tramo de una sola parada + un cuarto de minuto por minuto
    andado más allá de 400 m: el orden en que se proponen."""
    cortos = sum(1 for t in it.tramos if t.tipo == 'viaje' and t.i_baja - t.i_sube <= 1)
    return (it.llegada + TRANSBORDO_VALE_S * it.transbordos + TRAMO_CORTO_S * cortos
            + ANDAR_PESO * a_pie(max(0, it.caminando_m - ANDAR_LIBRE_M)))


def etiquetas(itinerarios):
    """«la más directa» y «la más rápida» cuando no son la misma opción."""
    if len(itinerarios) < 2:
        return [None] * len(itinerarios)
    rapida = min(range(len(itinerarios)), key=lambda i: (itinerarios[i].llegada, itinerarios[i].transbordos))
    directa = min(range(len(itinerarios)), key=lambda i: (itinerarios[i].transbordos, itinerarios[i].llegada))
    salida = [None] * len(itinerarios)
    if rapida != directa:
        salida[rapida], salida[directa] = 'la más rápida', 'la más directa'
    return salida


def firma(itinerario):
    return tuple((t.tipo, t.patron, t.viaje) for t in itinerario.tramos if t.tipo == 'viaje')
