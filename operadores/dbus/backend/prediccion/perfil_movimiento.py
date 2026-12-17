"""Cómo se mueve el bus dibujado dentro de cada tramo: pausas en paradas y semáforos, nunca en mitad de la calle (#326).

Hasta ahora, entre dos GPS el bus avanzaba a ritmo uniforme dentro de cada tramo y, cuando tenía que esperar (el GPS
nuevo lo dejaba por detrás de lo dibujado, o pasaban 4 min sin GPS), se quedaba quieto donde estuviera: a veces en
medio de una rotonda. Un bus real va casi siempre en marcha y se para en las paradas y en los semáforos. Este módulo
no cambia cuánto tarda cada tramo (eso sigue siendo el modelo de tramos, [04]); solo reparte ese tiempo:

1. **Perfil del tramo** (``perfil_tramo``): al salir de cada parada, la espera típica de esa parada (subir y bajar);
   después, en marcha hasta la siguiente. Si sobra tiempo frente a ``V_CRUCERO_MS``, pausas cortas en los semáforos
   del trazado (como mucho ``PAUSA_SEMAFORO_MAX_S`` cada una); el resto del tiempo, en marcha a la velocidad que deja.
   Al final del tramo el bus llega a la parada siguiente a la misma hora que con el ritmo uniforme.
2. **Curva** (``construir_curva``): los perfiles de los tramos encadenados desde el que contiene el GPS, como puntos
   (segundo, metros) con las pausas como tramos horizontales.
3. **Dónde espera** (``Dibujo``): si el bus va a quedarse sin GPS nuevo (retención a los 4 min), se detiene en la
   última parada o semáforo antes de donde lo dejaría la estimación; si el GPS nuevo lo deja por detrás de lo ya
   dibujado (nunca va hacia atrás), sigue hasta la parada o el semáforo siguiente si está a menos de
   ``HASTA_ANCLA_M`` y espera allí. Si no hay ninguno a mano, espera donde está, como antes.

Las constantes se fijan antes de medir (ficha de #326), no se ajustan mirando los resultados.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import timedelta

ESPERA_PARADA_S = 15.0        # espera típica en una parada si el histórico no dice otra cosa
PAUSA_SEMAFORO_MAX_S = 20.0   # pausa más larga que se dibuja en un semáforo
V_CRUCERO_MS = 7.0            # ~25 km/h: marcha normal de un bus urbano entre paradas
V_MAX_MS = 14.0               # ~50 km/h: más rápido no se dibuja para hacer sitio a una espera
RADIO_ANCLA_M = 25.0          # a menos de esto de una parada o semáforo, el bus está «en» ella
DIST_SEMAFORO_M = 20.0        # semáforo a menos de esto del trazado: está en el camino del bus
JUNTAR_SEMAFOROS_M = 30.0     # varios nodos de un mismo cruce cuentan como un semáforo
HASTA_ANCLA_M = 100.0         # si el bus tiene que esperar, avanza como mucho esto hasta una parada o semáforo
# Marcha visible (#334, candidato M): en marcha siempre a esta velocidad; el tiempo que sobra, esperando en las anclas
V_MARCHA_MS = 9.0             # 32,4 km/h, dentro de los 30–50 km/h que pide el director


def semaforos_en_recorrido(rec, semaforos, paradas_m=(), max_dist=DIST_SEMAFORO_M):
    """Metros a lo largo del recorrido de los semáforos que están en su camino (ordenados, sin duplicados de cruce y
    sin los que coinciden con una parada, donde ya se para)."""
    if not semaforos or not rec.xy:
        return []
    xs = [x for x, _ in rec.xy]
    ys = [y for _, y in rec.xy]
    x0, x1, y0, y1 = min(xs) - max_dist, max(xs) + max_dist, min(ys) - max_dist, max(ys) + max_dist
    metros = []
    for la, lo in semaforos:
        x, y = rec.proy.xy(la, lo)
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        metros += [m for m, _r, d in rec.candidatos(la, lo, max_dist) if d <= max_dist]
    return limpiar_semaforos(metros, paradas_m)


def limpiar_semaforos(metros, paradas_m):
    """Semáforos (metros a lo largo) ordenados, uno por cruce y sin los que coinciden con una parada."""
    metros = sorted(metros)
    paradas = sorted(paradas_m)
    salida = []
    for m in metros:
        if salida and m - salida[-1] < JUNTAR_SEMAFOROS_M:
            continue                       # mismo cruce (un nodo por calle) o el mismo tramo de vía dos veces
        k = bisect.bisect_left(paradas, m)
        if any(abs(paradas[j] - m) < RADIO_ANCLA_M for j in (k - 1, k) if 0 <= j < len(paradas)):
            continue
        salida.append(m)
    return salida


def perfil_tramo(a, b, duracion, espera, semaforos):
    """[(segundo, metros)] del tramo de ``a`` a ``b`` en ``duracion`` s: espera en ``a``, pausas en los semáforos si
    sobra tiempo y en marcha el resto. Empieza en (0, a) y acaba en (duracion, b)."""
    largo = b - a
    dur = max(1e-3, float(duracion))
    if largo <= 0:
        return [(0.0, a), (dur, b)]
    espera = max(0.0, min(float(espera), dur - largo / V_MAX_MS))
    marcha = dur - espera
    sems = [s for s in semaforos if a + RADIO_ANCLA_M < s < b - RADIO_ANCLA_M]
    holgura = marcha - largo / V_CRUCERO_MS
    pausa = min(PAUSA_SEMAFORO_MAX_S, holgura / (len(sems) + 1)) if sems and holgura > 0 else 0.0
    v = largo / (marcha - pausa * len(sems))
    puntos = [(0.0, a)]
    t = espera
    if espera > 0:
        puntos.append((t, a))
    pos = a
    for s in sems:
        t += (s - pos) / v
        puntos.append((t, s))
        if pausa > 0:
            t += pausa
            puntos.append((t, s))
        pos = s
    puntos.append((dur, b))
    return puntos


def perfil_tramo_marcha(a, b, duracion, anclas_internas, v=V_MARCHA_MS):
    """[(segundo, metros)] del tramo de ``a`` a ``b`` en ``duracion`` s yendo a ``v`` entre anclas (paradas y
    semáforos) y esperando en ellas (#334). De cada ancla sale cuando la recta del modelo (ritmo uniforme) le deja a la
    par a mitad del segmento siguiente; si un segmento no cabe a ``v``, sale en cuanto llega y va lo bastante rápido
    para llegar a la hora de la recta (o, si ya va tarde, a ``v``, y lo absorben las esperas siguientes). Si el tramo
    entero no cabe a ``v`` (tramo rápido), va a ritmo uniforme, sin esperas. Acaba en (duracion, b)."""
    largo = b - a
    dur = max(1e-3, float(duracion))
    if largo <= 0 or largo / dur >= v:
        return [(0.0, a), (dur, b)]
    xs = [a] + [x for x in sorted(anclas_internas) if a + 1.0 < x < b - 1.0] + [b]

    def recta(x):
        return dur * (x - a) / largo
    puntos = [(0.0, a)]
    t = 0.0
    for x1, x2 in zip(xs, xs[1:]):
        tau = (x2 - x1) / v
        salida = max(t, (recta(x1) + recta(x2)) / 2 - tau / 2)
        if salida > t:
            puntos.append((salida, x1))
        llegada = salida + tau
        objetivo = dur if x2 == b else recta(x2)
        if llegada > objetivo > salida:
            llegada = objetivo                  # el segmento no cabe a v: más rápido, para llegar a su hora
        puntos.append((llegada, x2))
        t = llegada
    if t < dur:
        puntos.append((dur, b))                 # espera en la parada de llegada hasta la hora del modelo
    return puntos


@dataclass
class Curva:
    """Posición prevista (metros) frente al tiempo (segundos desde el origen de la curva), por tramos lineales."""
    ts: list = field(default_factory=list)
    ms: list = field(default_factory=list)
    pausas: list = field(default_factory=list)     # [(t_inicio, t_fin, metros)]
    fuentes: list = field(default_factory=list)

    def anadir(self, t, m):
        if self.ts and t <= self.ts[-1] + 1e-9 and abs(m - self.ms[-1]) < 1e-9:
            return
        self.ts.append(t)
        self.ms.append(m)

    def posicion(self, t):
        if not self.ts:
            return None
        if t <= self.ts[0]:
            return self.ms[0]
        if t >= self.ts[-1]:
            return self.ms[-1]
        j = bisect.bisect_right(self.ts, t)
        t1, t2, m1, m2 = self.ts[j - 1], self.ts[j], self.ms[j - 1], self.ms[j]
        return m1 if t2 <= t1 else m1 + (m2 - m1) * (t - t1) / (t2 - t1)

    def tiempo_de(self, m):
        """Segundo de la curva en que el bus está en ``m``. Junto a una pausa (``RADIO_ANCLA_M``), la mitad de esa
        pausa: un GPS en una parada no dice si acaba de llegar o está a punto de salir."""
        cerca = [p for p in self.pausas if abs(p[2] - m) <= RADIO_ANCLA_M]
        if cerca:
            t1, t2, _m = min(cerca, key=lambda p: abs(p[2] - m))
            return (t1 + t2) / 2
        if not self.ts or m <= self.ms[0]:
            return self.ts[0] if self.ts else 0.0
        j = bisect.bisect_left(self.ms, m)
        if j >= len(self.ms):
            return self.ts[-1]
        m1, m2, t1, t2 = self.ms[j - 1], self.ms[j], self.ts[j - 1], self.ts[j]
        return t2 if m2 <= m1 else t1 + (t2 - t1) * (m - m1) / (m2 - m1)


def construir_curva(rec, metros, tiempo_tramo, espera_parada, semaforos_m, t_local, horizonte_s, tope=None,
                    marcha=False):
    """Curva desde el inicio del tramo que contiene ``metros`` hasta ``tope`` o hasta ``horizonte_s`` segundos más
    allá de ``metros``.

    ``tiempo_tramo(i, t_local) -> (segundos, fuente)``: duración del tramo i (de la parada i a la i+1).
    ``espera_parada(i, t_local) -> segundos``: espera típica en la parada i. ``t_local``: hora del bus en ``metros``.
    Se pasa a la franja siguiente con la hora de llegada a cada tramo, como ``Predictor.avanzar``. Con ``marcha``
    (#334), el perfil es el de ``perfil_tramo_marcha`` (``espera_parada`` no se usa)."""
    tope = rec.largo if tope is None else min(rec.largo, tope)
    n = len(rec.paradas)
    curva = Curva()
    k = rec.tramo_de(metros)
    t = 0.0
    t_en_metros = None
    sems = list(semaforos_m)
    while True:
        a = 0.0 if k < 0 else rec.paradas[k][1]
        b = rec.paradas[k + 1][1] if k + 1 < n else rec.largo
        hora = t_local if t_en_metros is None else t_local + timedelta(seconds=t - t_en_metros)
        dur, fuente = tiempo_tramo(k, hora)
        curva.fuentes.append(fuente)
        if marcha:
            perfil = perfil_tramo_marcha(a, b, dur, sems) if 0 <= k < n - 1 else [(0.0, a), (dur, b)]
        else:
            con_pausas = 1 <= k < n - 1
            espera = espera_parada(k, hora) if con_pausas else 0.0
            perfil = perfil_tramo(a, b, dur, espera, sems if con_pausas else ())
        for (t1, m1), (t2, m2) in zip(perfil, perfil[1:]):
            if m2 == m1 and t2 > t1 and m1 < tope:
                curva.pausas.append((t + t1, t + t2, m1))
        corte = False
        for tp, mp in perfil:
            if mp > tope and not curva.ts:      # el GPS ya está en el tope
                curva.anadir(t, tope)
                corte = True
                break
            if mp > tope:                       # el tope cae dentro del tramo: la curva acaba ahí
                tp_prev, mp_prev = curva.ts[-1] - t, curva.ms[-1]
                tc = tp_prev + (tp - tp_prev) * (tope - mp_prev) / (mp - mp_prev) if mp > mp_prev else tp
                curva.anadir(t + tc, tope)
                corte = True
                break
            curva.anadir(t + tp, mp)
        if t_en_metros is None:
            t_en_metros = curva.tiempo_de(metros)
        t += perfil[-1][0]
        if corte or b >= tope - 0.5 or k + 1 >= n or t - t_en_metros > horizonte_s:
            break
        k += 1
    return curva


def anclas(paradas_m, semaforos_m):
    """Puntos donde un bus se para: paradas y semáforos, en metros y ordenados."""
    return sorted(set(paradas_m) | set(semaforos_m))


def ancla_anterior(lista, m):
    """La última parada o semáforo en ``m`` o antes (None si no hay)."""
    k = bisect.bisect_right(lista, m + 1e-6)
    return lista[k - 1] if k else None


def ancla_siguiente(lista, m):
    """La primera parada o semáforo por delante de ``m`` (None si no hay)."""
    k = bisect.bisect_right(lista, m + 1e-6)
    return lista[k] if k < len(lista) else None


@dataclass
class Dibujo:
    """Dónde se dibuja el bus entre un GPS y el siguiente, con las esperas en paradas y semáforos.

    ``origen``: instante (UTC) que corresponde al segundo 0 de ``curva``; ``m0``: metros del GPS; ``salida``: instante
    desde el que puede avanzar (la hora del GPS, o la de salida en cabecera); ``recibido``: cuándo llegó el GPS;
    ``retener_s``: sin GPS nuevo en ese tiempo desde ``recibido``, deja de avanzar; ``tope``: metros que no pasa;
    ``base``: lo que se estaba dibujando al llegar este GPS (None si nada, o si era otro viaje)."""
    curva: Curva
    origen: object
    m0: float
    salida: object
    recibido: object
    retener_s: float
    tope: float
    lista_anclas: list
    base: float | None = None
    hasta_ancla: float = HASTA_ANCLA_M
    marcha: bool = False
    cap: float = field(init=False)
    espera_hacia: float | None = field(init=False)

    def __post_init__(self):
        fin = self._estimado(self.recibido + timedelta(seconds=self.retener_s))
        parada = ancla_anterior(self.lista_anclas, fin)
        # Al retenerse, el bus se queda en la última parada o semáforo antes del punto, nunca detrás del GPS
        self.cap = parada if parada is not None and parada >= self.m0 else fin
        self.espera_hacia = None
        if self.base is not None and self.base > self.crudo(self.recibido) + 0.5:   # el GPS nuevo lo deja detrás
            anterior = ancla_anterior(self.lista_anclas, self.base)
            siguiente = ancla_siguiente(self.lista_anclas, self.base)
            if anterior is not None and self.base - anterior <= RADIO_ANCLA_M:
                self.espera_hacia = self.base               # ya está en una parada o semáforo: espera ahí
            elif (siguiente is not None and siguiente <= self.tope
                  and (self.marcha or siguiente - self.base <= self.hasta_ancla)):
                # sigue hasta la parada o semáforo y espera allí (con ``marcha``, esté a la distancia que esté)
                self.espera_hacia = siguiente
            else:
                self.espera_hacia = self.base

    def _estimado(self, instante):
        if instante <= self.salida:
            return self.m0
        m = self.curva.posicion((instante - self.origen).total_seconds())
        return max(self.m0, min(self.tope, m if m is not None else self.m0))

    def crudo(self, instante):
        """Lo que da la estimación con la retención llevada a una parada o semáforo, sin la regla de no retroceder."""
        tope_ret = self.recibido + timedelta(seconds=self.retener_s)
        return max(self.m0, min(self.cap, self._estimado(min(instante, tope_ret))))

    def posicion(self, instante):
        """Metros donde se dibuja el bus en ``instante`` (UTC). Nunca va hacia atrás respecto a ``base``."""
        m = self.crudo(instante)
        if self.base is None:
            return m
        if self.espera_hacia is None or self.espera_hacia <= self.base:
            return max(m, self.base)
        s = max(0.0, (instante - self.recibido).total_seconds())
        v = V_MARCHA_MS if self.marcha else V_CRUCERO_MS
        return max(m, min(self.espera_hacia, self.base + v * s))

    def en_pausa(self, instante):
        """True si en ``instante`` el bus está detenido en una parada o semáforo."""
        m = self.posicion(instante)
        return m == self.posicion(instante + timedelta(seconds=1)) and any(
            abs(a - m) <= RADIO_ANCLA_M for a in self.lista_anclas)

    def plan(self, instante, horizonte_s=30, paso_s=1):
        """Plan para el navegador (contrato de la ficha del candidato M, #334): ``{'paso_s', 'metros'}``, con
        ``metros[i]`` = dónde debe estar el bus ``i · paso_s`` s después de ``instante``, hasta ``horizonte_s``.
        Monótono; valores iguales seguidos = espera; entre dos valores, interpolación lineal."""
        metros, anterior = [], None
        for i in range(int(horizonte_s // paso_s) + 1):
            m = round(self.posicion(instante + timedelta(seconds=i * paso_s)), 1)
            anterior = m if anterior is None else max(anterior, m)
            metros.append(anterior)
        return {'paso_s': paso_s, 'metros': metros}
