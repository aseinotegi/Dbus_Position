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
- Andando al principio y al final: paradas a menos de ``RADIO_ACCESO_M`` del origen y del destino.
- Cambio de vehículo en la misma parada: al menos ``CAMBIO_MISMA_PARADA_S``.
- Se respetan paradas donde solo se baja o solo se sube (``sube``/``baja`` de la red).
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

from ..red_multimodal.red import RODEO, VELOCIDAD_PIE, distancia_m

RADIO_ACCESO_M = 800
CAMBIO_MISMA_PARADA_S = 60
MAX_RONDAS = 5                  # hasta 4 transbordos
TRANSBORDO_VALE_S = 180         # un transbordo más solo compensa si se llega al menos 3 min antes
INF = float('inf')


def a_pie(metros):
    return round(metros * RODEO / VELOCIDAD_PIE)


@dataclass
class Tramo:
    tipo: str                    # 'pie' o 'viaje'
    desde: str                   # id de parada, u 'origen'
    hasta: str                   # id de parada, o 'destino'
    salida: int                  # segundos desde la medianoche del día de la red
    llegada: int
    metros: int | None = None
    patron: int | None = None
    viaje: int | None = None
    i_sube: int | None = None
    i_baja: int | None = None


@dataclass
class Itinerario:
    salida: int
    llegada: int
    tramos: list = field(default_factory=list)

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
    def __init__(self, red):
        self.red = red
        self.ids = list(red['paradas'])
        self.indice = {pid: i for i, pid in enumerate(self.ids)}
        self.coords = [(red['paradas'][p]['lat'], red['paradas'][p]['lon']) for p in self.ids]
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
        for a, lista in red['transbordos'].items():
            ia = self.indice.get(a)
            if ia is None:
                continue
            for b, segundos, metros in lista:
                ib = self.indice.get(b)
                if ib is not None:
                    self.pie[ia].append((ib, segundos, metros))

    # -------------------------------------------------------------------------------------- acceso andando
    def cercanas(self, lat, lon, radio=RADIO_ACCESO_M):
        """[(parada, segundos_andando, metros)] a menos de ``radio`` (las 3 más cercanas si no hay ninguna)."""
        dist = []
        for i, (la, lo) in enumerate(self.coords):
            if abs(la - lat) < 0.012 and abs(lo - lon) < 0.016:
                d = distancia_m(lat, lon, la, lo)
                if d <= radio:
                    dist.append((i, a_pie(d), round(d)))
        if not dist:
            todas = sorted((distancia_m(lat, lon, la, lo), i) for i, (la, lo) in enumerate(self.coords))[:3]
            dist = [(i, a_pie(d), round(d)) for d, i in todas]
        return dist

    # -------------------------------------------------------------------------------------- RAPTOR
    def _buscar(self, origen, destino, salida, max_rondas=MAX_RONDAS):
        """origen/destino: [(parada, segundos, metros)]. Devuelve la lista de itinerarios de Pareto."""
        n = len(self.ids)
        llegada = [[INF] * n for _ in range(max_rondas + 1)]       # llegada[k][s] con k vehículos
        mejor = [INF] * n
        etiqueta = [[None] * n for _ in range(max_rondas + 1)]
        en_vehiculo = [[False] * n for _ in range(max_rondas + 1)]  # llegó bajando de un vehículo (no andando)
        egreso = {s: (seg, m) for s, seg, m in destino}
        marcadas = set()
        for s, seg, m in origen:
            t = salida + seg
            if t < llegada[0][s]:
                llegada[0][s] = mejor[s] = t
                etiqueta[0][s] = ('acceso', seg, m)
                marcadas.add(s)
        mejor_destino = INF
        directo = None
        resultados = []
        for k in range(1, max_rondas + 1):
            # 1) patrones a recorrer, desde la primera parada marcada de cada uno
            cola = {}
            for s in marcadas:
                for p, pos in self.por_parada[s]:
                    if pos < cola.get(p, INF):
                        cola[p] = pos
            marcadas = set()
            prev, actual = llegada[k - 1], llegada[k]
            for p, inicio in cola.items():
                pat = self.patrones[p]
                paradas, viajes = pat['paradas'], pat['viajes']
                viaje = None                                       # índice del viaje en el que vamos
                sube_en = None
                for pos in range(inicio, len(paradas)):
                    s = paradas[pos]
                    v = viajes[viaje] if viaje is not None else None
                    if v is not None and (v['baja'] is None or v['baja'][pos]):
                        t = v['llegadas'][pos]
                        if t < min(mejor[s], mejor_destino):
                            actual[s] = mejor[s] = t
                            etiqueta[k][s] = ('viaje', p, viaje, sube_en, pos)
                            en_vehiculo[k][s] = True
                            marcadas.add(s)
                    # ¿se puede coger aquí un viaje anterior?
                    listo = prev[s] + (CAMBIO_MISMA_PARADA_S if en_vehiculo[k - 1][s] else 0)
                    if listo < INF and (v is None or listo <= v['salidas'][pos]):
                        columna = pat['salidas'][pos]
                        j = bisect.bisect_left(columna, listo)
                        while j < len(columna) and viajes[j]['sube'] is not None and not viajes[j]['sube'][pos]:
                            j += 1
                        if j < len(columna) and (viaje is None or j < viaje):
                            viaje, sube_en = j, pos
            # 2) transbordos a pie desde lo mejorado por vehículos en esta ronda
            for s in list(marcadas):
                for b, seg, m in self.pie[s]:
                    t = actual[s] + seg
                    if t < min(mejor[b], mejor_destino):
                        actual[b] = mejor[b] = t
                        etiqueta[k][b] = ('pie', s, seg, m)
                        en_vehiculo[k][b] = False
                        marcadas.add(b)
            # 3) ¿mejora la llegada al destino con k vehículos?
            mejor_k, por = INF, None
            for s, (seg, m) in egreso.items():
                if actual[s] + seg < mejor_k:
                    mejor_k, por = actual[s] + seg, s
            if por is not None and mejor_k < mejor_destino:
                mejor_destino = mejor_k
                resultados.append(self._reconstruir(etiqueta, llegada, k, por, egreso[por], salida))
            if not marcadas:
                break
        return resultados

    def _reconstruir(self, etiqueta, llegada, k, s, egreso, salida):
        seg_eg, m_eg = egreso
        tramos = []
        llegada_final = None
        while True:
            e = etiqueta[k][s]
            if e[0] == 'acceso':
                _t, seg, m = e
                tramos.append(Tramo('pie', 'origen', self.ids[s], salida, salida + seg, metros=m))
                break
            if e[0] == 'pie':
                _t, desde, seg, m = e
                t_llega = llegada[k][s]
                tramos.append(Tramo('pie', self.ids[desde], self.ids[s], t_llega - seg, t_llega, metros=m))
                s = desde
                continue
            _t, p, j, i_sube, i_baja = e
            v = self.patrones[p]['viajes'][j]
            sube = self.patrones[p]['paradas'][i_sube]
            tramos.append(Tramo('viaje', self.ids[sube], self.ids[s], v['salidas'][i_sube], v['llegadas'][i_baja],
                                patron=p, viaje=j, i_sube=i_sube, i_baja=i_baja))
            s = sube
            k -= 1
        tramos.reverse()
        ultimo = tramos[-1]
        tramos.append(Tramo('pie', ultimo.hasta, 'destino', ultimo.llegada, ultimo.llegada + seg_eg, metros=m_eg))
        # El primer tramo andando se ajusta para salir lo más tarde posible sin perder el primer vehículo
        if len(tramos) > 2 and tramos[0].tipo == 'pie' and tramos[1].tipo == 'viaje':
            espera = tramos[1].salida - tramos[0].llegada
            tramos[0].salida += espera
            tramos[0].llegada += espera
        tramos = [t for t in tramos if not (t.tipo == 'pie' and t.metros == 0 and t.salida == t.llegada)]
        return Itinerario(tramos[0].salida, tramos[-1].llegada, tramos)

    # -------------------------------------------------------------------------------------- consulta
    def planificar(self, lat_o, lon_o, lat_d, lon_d, salida, max_rondas=MAX_RONDAS):
        """Itinerarios de Pareto (más rápido / menos transbordos) saliendo a partir de ``salida`` (segundos)."""
        origen = self.cercanas(lat_o, lon_o)
        destino = self.cercanas(lat_d, lon_d)
        resultados = self._buscar(origen, destino, salida, max_rondas)
        d = distancia_m(lat_o, lon_o, lat_d, lon_d)
        if d <= 2 * RADIO_ACCESO_M:
            andando = Itinerario(salida, salida + a_pie(d), [Tramo('pie', 'origen', 'destino', salida,
                                                                   salida + a_pie(d), metros=round(d))])
            if not resultados or andando.llegada <= resultados[0].llegada:
                resultados.insert(0, andando)
        return resultados

    def opciones(self, lat_o, lon_o, lat_d, lon_d, salida, n=3):
        """Hasta ``n`` itinerarios distintos: los de Pareto a esta hora y los de las salidas siguientes."""
        vistas, desde = {}, salida
        for _ in range(n + 3):
            res = self.planificar(lat_o, lon_o, lat_d, lon_d, desde)
            for r in res:
                vistas.setdefault(firma(r), r)
            con_vehiculo = [r for r in res if r.vehiculos]
            if not con_vehiculo or len(vistas) >= n + 2:
                break
            # siguiente búsqueda: justo después de que salga el primer vehículo de la opción que antes sale
            r0 = min(con_vehiculo, key=lambda r: primer_vehiculo(r).salida)
            acceso = r0.tramos[0].llegada - r0.tramos[0].salida if r0.tramos[0].tipo == 'pie' else 0
            desde = primer_vehiculo(r0).salida - acceso + 60
        ordenadas = sorted(vistas.values(), key=lambda r: (r.llegada, r.transbordos))
        # Se descartan las dominadas: llegar más tarde, con más transbordos y saliendo antes
        def domina(o, r):
            if o.transbordos < r.transbordos and o.llegada <= r.llegada + TRANSBORDO_VALE_S and o.salida >= r.salida - 300:
                return True                  # ahorrar un par de minutos no justifica otro transbordo
            return (o.llegada <= r.llegada and o.transbordos <= r.transbordos and o.salida >= r.salida and
                    (o.llegada < r.llegada or o.transbordos < r.transbordos or o.salida > r.salida))
        utiles = [r for r in ordenadas if not any(domina(o, r) for o in ordenadas)]
        return utiles[:n]


def primer_vehiculo(itinerario):
    return next(t for t in itinerario.tramos if t.tipo == 'viaje')


def firma(itinerario):
    return tuple((t.tipo, t.patron, t.viaje) for t in itinerario.tramos if t.tipo == 'viaje')
