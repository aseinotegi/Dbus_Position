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
# Plan v2 (#358, experimento P3; apagado salvo que se pida con ``AjustesMarcha``). Fijadas antes de medir:
AGRUPAR_ANCLAS_M = 70.0       # semáforos encadenados a menos de esto (~8 s de marcha): una sola espera posible
GRUPO_MAX_M = 150.0           # largo máximo de un grupo (~un cruce doble, ~17 s a 9 m/s); más largo, se parte
TOPE_SEMAFORO_S = 45.0        # espera más larga en un semáforo; lo que sobra pasa a la parada siguiente
V_ALCANCE_MS = 12.5           # 45 km/h: al empezar viaje, el bus sale de donde estaba y alcanza la estimación
ARRANQUE_MAX_M = 150.0        # el punto dibujado del viaje anterior está a ≤ esto del trazado nuevo: se encadena
# Variantes de la adenda 1 de P3 (V1 = 1 + 2, V2 = V1 + 3, V3 = V2 + 4), fijadas antes de medirlas:
ABSORBER_PARADA_M = 30.0      # cambio 3: la parada solo absorbe los semáforos a ≤ esto (la zona de la medida)
V_MARCHA_MIN_MS = 8.5         # cambio 4: 30,6 km/h, lo más despacio que va el bus para gastar lo que pasa del tope
# Variante W de la adenda 2 de P3 (a+b+c + cambios 1, 3′, 5 y 6), fijada antes de medirla:
ESPERA_ZONA_M = 30.0          # cambio 5: zona de la espera en semáforo, la de la medida (B)
ESPERA_AVANCE_M = 5.0         # cambio 5: la espera sigue mientras el bus no avance en total más de esto
EN_MARCHA_M = 0.5             # cambio 5: en un segundo, avanzar menos de esto es estar parado
ARRANQUE_SALTO_MAX_M = 200.0  # cambio 6: el arranque encadenado salta como mucho esto sobre el trazado


@dataclass(frozen=True)
class AjustesMarcha:
    """Ajustes del plan v2 (#358). Sin ellos (``None``), el dibujo en marcha es el de #334, idéntico."""
    agrupar_m: float = AGRUPAR_ANCLAS_M
    grupo_max_m: float = GRUPO_MAX_M
    tope_semaforo_s: float = TOPE_SEMAFORO_S
    v_alcance: float = V_ALCANCE_MS
    arranque_solo_delante: bool = False      # cambio 1: solo se encadena si la estimación va por delante
    retencion_en_parada: bool = False        # cambio 2: la retención se queda en la última parada
    absorber_parada_m: float | None = None   # cambio 3: None = el grupo con parada no deja semáforo (a+b+c)
    marcha_sobrante: bool = False            # cambio 4: lo que pasa del tope, primero a la marcha
    absorcion_en_cadena: bool = False        # cambio 3′: la parada absorbe la cadena; el suelto, solo a ≤ 30 m
    continuidad_espera: bool = False         # cambio 5: el reloj del tope sigue la regla de la espera de B
    arranque_salto_max_m: float | None = None  # cambio 6: dibujo = mín(e, p + esto) y persecución del resto


PLAN_V2 = AjustesMarcha()                                            # a+b+c (ficha P3)
PLAN_V2_V1 = AjustesMarcha(arranque_solo_delante=True, retencion_en_parada=True)
PLAN_V2_V2 = AjustesMarcha(arranque_solo_delante=True, retencion_en_parada=True, absorber_parada_m=ABSORBER_PARADA_M)
PLAN_V2_V3 = AjustesMarcha(arranque_solo_delante=True, retencion_en_parada=True, absorber_parada_m=ABSORBER_PARADA_M,
                           marcha_sobrante=True)
PLAN_V2_W = AjustesMarcha(arranque_solo_delante=True, absorcion_en_cadena=True, continuidad_espera=True,
                          arranque_salto_max_m=ARRANQUE_SALTO_MAX_M)
VARIANTES_P3 = {'abc': PLAN_V2, 'V1': PLAN_V2_V1, 'V2': PLAN_V2_V2, 'V3': PLAN_V2_V3, 'W': PLAN_V2_W}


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


def agrupar_semaforos(paradas_m, semaforos_m, umbral=AGRUPAR_ANCLAS_M, largo_max=GRUPO_MAX_M, absorber_m=None,
                      en_cadena=False):
    """Semáforos que quedan como espera posible (#358): las anclas (paradas y semáforos) encadenadas a menos de
    ``umbral`` forman un grupo y el bus para una sola vez en él: en la parada si el grupo tiene una (no queda ningún
    semáforo) y si no en su primer semáforo. Un grupo no pasa de ``largo_max`` desde su primera ancla: la que
    quedaría más lejos empieza el grupo siguiente.

    Con ``absorber_m`` (cambio 3 de la adenda 1 de P3): cada semáforo a ≤ ``absorber_m`` de una parada deja de ser
    ancla, uno por uno, y los demás se agrupan solo entre ellos (la parada ya no entra en los grupos y un semáforo
    absorbido no une a sus vecinos).

    Con ``en_cadena`` (cambio 3′ de la adenda 2 de P3): un semáforo con otro a menos de ``umbral`` está encadenado y
    se agrupa con las paradas como sin el ajuste; uno suelto no entra en los grupos (no une a ninguna pareja de
    anclas) y sigue siendo ancla salvo que esté a ≤ ``ABSORBER_PARADA_M`` de una parada."""
    if en_cadena:
        sems = sorted(semaforos_m)
        cadena = [x for i, x in enumerate(sems)
                  if (i > 0 and x - sems[i - 1] < umbral) or (i + 1 < len(sems) and sems[i + 1] - x < umbral)]
        sueltos = [x for x in sems if x not in cadena and all(abs(x - p) > ABSORBER_PARADA_M for p in paradas_m)]
        return sorted(agrupar_semaforos(paradas_m, cadena, umbral, largo_max) + sueltos)
    if absorber_m is not None:
        semaforos_m = [x for x in semaforos_m if all(abs(x - p) > absorber_m for p in paradas_m)]
        paradas_m = ()
    marcas = sorted([(m, True) for m in paradas_m] + [(m, False) for m in semaforos_m])
    salida, grupo = [], []
    for m, es_parada in marcas + [(float('inf'), True)]:
        if grupo and (m - grupo[-1][0] >= umbral or m - grupo[0][0] > largo_max):
            if not any(p for _m, p in grupo):
                salida.append(grupo[0][0])
            grupo = []
        grupo.append((m, es_parada))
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


def perfil_tramo_marcha(a, b, duracion, anclas_internas, v=V_MARCHA_MS, tope_s=None, marcha_sobrante=False):
    """[(segundo, metros)] del tramo de ``a`` a ``b`` en ``duracion`` s yendo a ``v`` entre anclas (paradas y
    semáforos) y esperando en ellas (#334). De cada ancla sale cuando la recta del modelo (ritmo uniforme) le deja a la
    par a mitad del segmento siguiente; si un segmento no cabe a ``v``, sale en cuanto llega y va lo bastante rápido
    para llegar a la hora de la recta (o, si ya va tarde, a ``v``, y lo absorben las esperas siguientes). Si el tramo
    entero no cabe a ``v`` (tramo rápido), va a ritmo uniforme, sin esperas. Acaba en (duracion, b).

    Con ``tope_s`` (#358), en un ancla interna (un semáforo) no espera más de eso: sale antes, llega antes a la
    siguiente y la espera que sobra se suma allí, hasta la parada de llegada, que no tiene tope. Con
    ``marcha_sobrante`` (cambio 4), ese sobrante S se gasta primero yendo más despacio hasta la siguiente ancla
    (a ``velocidad_con_sobrante``) y solo el resto se suma a la espera siguiente."""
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
        if tope_s is not None and x1 != a and salida > t + tope_s:
            if marcha_sobrante:
                tau = (x2 - x1) / velocidad_con_sobrante(x2 - x1, salida - (t + tope_s), v)
            salida = t + tope_s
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


def velocidad_con_sobrante(d, sobrante, v=V_MARCHA_MS, v_min=V_MARCHA_MIN_MS):
    """Cambio 4 de la adenda 1 de P3: velocidad para ir ``d`` metros gastando hasta ``sobrante`` segundos de más,
    máx(v_min, d / (d/v + S)). Lo que no cabe, máx(0, S − (d/v_min − d/v)), queda para la espera siguiente."""
    if d <= 0 or sobrante <= 0:
        return v
    return max(v_min, d / (d / v + sobrante))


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
                    marcha=False, tope_semaforo_s=None, marcha_sobrante=False):
    """Curva desde el inicio del tramo que contiene ``metros`` hasta ``tope`` o hasta ``horizonte_s`` segundos más
    allá de ``metros``.

    ``tiempo_tramo(i, t_local) -> (segundos, fuente)``: duración del tramo i (de la parada i a la i+1).
    ``espera_parada(i, t_local) -> segundos``: espera típica en la parada i. ``t_local``: hora del bus en ``metros``.
    Se pasa a la franja siguiente con la hora de llegada a cada tramo, como ``Predictor.avanzar``. Con ``marcha``
    (#334), el perfil es el de ``perfil_tramo_marcha`` (``espera_parada`` no se usa), con ``tope_semaforo_s`` (#358)."""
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
            perfil = (perfil_tramo_marcha(a, b, dur, sems, tope_s=tope_semaforo_s, marcha_sobrante=marcha_sobrante)
                      if 0 <= k < n - 1
                      else [(0.0, a), (dur, b)])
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


def arranque_encadenado(rec_nuevo, lat, lon, max_m=ARRANQUE_MAX_M):
    """Metros del trazado del viaje nuevo donde sigue el bus que se dibujaba en (``lat``, ``lon``) con su viaje
    anterior (#358): la proyección más temprana a ≤ ``max_m`` del trazado (la cabecera, no una pasada posterior por
    el mismo sitio). None si está más lejos: entonces no se encadena y el bus se recoloca como antes."""
    cerca = [m for m, _r, d in rec_nuevo.candidatos(lat, lon, max_m) if d <= max_m]
    return min(cerca) if cerca else None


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
    ``base``: lo que se estaba dibujando al llegar este GPS (None si nada, o si era otro viaje).

    Plan v2 (#358), solo con ``tope_semaforo_s`` (``AjustesMarcha``): ``paradas_m`` distingue las paradas de los
    semáforos en ``lista_anclas``; en un semáforo el bus no espera más de ``tope_semaforo_s`` (contando desde
    ``espera_desde`` si ya estaba quieto allí con el GPS anterior, ``quieto_desde``) y sigue a ``V_MARCHA_MS`` hasta la
    siguiente ancla, como mucho hasta una parada, donde espera sin tope. ``arranque`` = (metros, instante): primer
    GPS de un viaje encadenado con el anterior del mismo vehículo; el bus sale de esos metros en ese instante y
    alcanza la estimación a ``v_alcance``, sin salto."""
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
    paradas_m: tuple = ()
    tope_semaforo_s: float | None = None
    espera_desde: object = None
    arranque: tuple | None = None
    v_alcance: float = V_ALCANCE_MS
    arranque_solo_delante: bool = False
    retencion_en_parada: bool = False
    marcha_sobrante: bool = False
    continuidad_espera: bool = False
    arranque_salto_max_m: float | None = None
    cap: float = field(init=False)
    espera_hacia: float | None = field(init=False)
    guia: list | None = field(init=False)

    def __post_init__(self):
        fin = self._estimado(self.recibido + timedelta(seconds=self.retener_s))
        parada = ancla_anterior(self.lista_anclas, fin)
        # Al retenerse, el bus se queda en la última parada o semáforo antes del punto, nunca detrás del GPS
        self.cap = parada if parada is not None and parada >= self.m0 else fin
        if self.retencion_en_parada and self.tope_semaforo_s is not None:     # cambio 2: en la última parada
            solo = ancla_anterior(sorted(self.paradas_m), fin)
            if solo is not None and solo >= self.m0:
                self.cap = solo
        if (self.arranque is not None and self.arranque_solo_delante
                and not self.crudo(self.arranque[1]) > self.arranque[0]):
            self.arranque = None                     # cambio 1: va por detrás o igual: empieza en la estimación
        if self.arranque is not None and self.arranque_salto_max_m is not None:     # cambio 6: salto acotado
            p, desde = self.arranque
            self.arranque = (min(self.crudo(desde), p + self.arranque_salto_max_m), desde)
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
        self.guia = self._guia() if self.tope_semaforo_s is not None and self.base is not None else None

    def _es_parada(self, x):
        return any(abs(p - x) < 1.0 for p in self.paradas_m)

    def _guia(self):
        """[(segundos desde ``recibido``, metros)] del avance mínimo con tope en los semáforos (#358), o None si el bus
        no está esperando ni va a esperar en un semáforo."""
        v, lista = V_MARCHA_MS, self.lista_anclas
        if self.espera_hacia is not None and self.espera_hacia > self.base:
            x = pos = self.espera_hacia                      # sigue hasta el ancla y espera allí
            puntos = [(0.0, self.base), ((x - self.base) / v, x)]
            llegada = puntos[-1][0]
        elif self.continuidad_espera:                        # cambio 5: el ancla más cercana a ≤ 30 m
            x = self._ancla_cercana(self.base)
            if x is None:
                return None
            pos = self.base
            puntos = [(0.0, pos)]
            llegada = 0.0 if self.espera_desde is None else (self.espera_desde - self.recibido).total_seconds()
        else:
            x = ancla_anterior(lista, self.base)             # ya quieto en un ancla
            if x is None or self.base - x > RADIO_ANCLA_M:
                return None
            pos = self.base
            puntos = [(0.0, pos)]
            llegada = 0.0 if self.espera_desde is None else (self.espera_desde - self.recibido).total_seconds()
        while not self._es_parada(x):
            if self.continuidad_espera:              # cambio 5: el inicio, redondeado hacia abajo al segundo
                llegada = self._segundo_entero(llegada)
            salida = llegada + self.tope_semaforo_s
            if salida > puntos[-1][0]:
                puntos.append((salida, pos))
            siguiente = ancla_siguiente(lista, pos)
            if siguiente is None or siguiente > self.tope:
                break
            vel = v
            if self.marcha_sobrante:                 # cambio 4: lo que aún esperaría, primero a la marcha
                vel = velocidad_con_sobrante(siguiente - pos, self._llega_estimacion(pos) - puntos[-1][0], v)
            puntos.append((puntos[-1][0] + (siguiente - pos) / vel, siguiente))
            llegada, x, pos = puntos[-1][0], siguiente, siguiente
        return puntos

    def _ancla_cercana(self, m):
        """El ancla más cercana a ``m`` a ≤ ``ESPERA_ZONA_M`` sobre el trazado, o None (cambio 5)."""
        k = bisect.bisect_left(self.lista_anclas, m)
        cerca = [self.lista_anclas[i] for i in (k - 1, k) if 0 <= i < len(self.lista_anclas)
                 and abs(self.lista_anclas[i] - m) <= ESPERA_ZONA_M]
        return min(cerca, key=lambda a: abs(a - m)) if cerca else None

    def _segundo_entero(self, s):
        """Segundos desde ``recibido`` del segundo entero (UTC) en o antes de ``recibido + s``."""
        instante = self.recibido + timedelta(seconds=s)
        return (instante.replace(microsecond=0) - self.recibido).total_seconds()

    def _llega_estimacion(self, m, max_s=900):
        """Segundos desde ``recibido`` en que la estimación (``crudo``) llega a ``m``; infinito si no llega."""
        for s in range(int(max_s) + 1):
            if self.crudo(self.recibido + timedelta(seconds=s)) >= m - 0.5:
                return float(s)
        return float('inf')

    def _en_guia(self, s):
        p = self.guia
        if s <= p[0][0]:
            return p[0][1]
        for (t1, m1), (t2, m2) in zip(p, p[1:]):
            if s <= t2:
                return m1 if t2 <= t1 else m1 + (m2 - m1) * (s - t1) / (t2 - t1)
        return p[-1][1]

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
            if self.arranque is not None:                    # viaje encadenado: sale de donde estaba (#358)
                desde_m, desde = self.arranque
                s = max(0.0, (instante - desde).total_seconds())
                return max(desde_m, min(m, desde_m + self.v_alcance * s))
            return m
        if self.guia is not None:
            return max(m, self.base, self._en_guia((instante - self.recibido).total_seconds()))
        if self.espera_hacia is None or self.espera_hacia <= self.base:
            return max(m, self.base)
        s = max(0.0, (instante - self.recibido).total_seconds())
        v = V_MARCHA_MS if self.marcha else V_CRUCERO_MS
        return max(m, min(self.espera_hacia, self.base + v * s))

    def quieto_desde(self, instante, max_s=900):
        """Instante (a segundos enteros) desde el que el bus está quieto donde se dibuja en ``instante``; para el
        ``espera_desde`` del dibujo del GPS siguiente (#358).

        Con ``continuidad_espera`` (cambio 5 de la adenda 2 de P3), junto a un semáforo ancla: el primer segundo
        parado (avance < ``EN_MARCHA_M``) de la espera en curso, con la regla de la medida B: la espera sigue mientras
        el bus no sale de los ``ESPERA_ZONA_M`` del semáforo ni avanza en total más de ``ESPERA_AVANCE_M``, también a
        través de los GPS (hereda ``espera_desde``). Redondeado hacia abajo al segundo entero."""
        if self.continuidad_espera:
            inicio = self._inicio_espera(instante, max_s)
            if inicio is not None:
                return inicio
        m, t, uno = self.posicion(instante), instante, timedelta(seconds=1)
        while (t - uno >= self.recibido and (instante - t).total_seconds() < max_s
               and abs(self.posicion(t - uno) - m) < 0.05):
            t -= uno
        if (t - uno < self.recibido and self.espera_desde is not None and self.base is not None
                and abs(self.base - m) < 0.05):
            return min(t, self.espera_desde)
        return t

    def _inicio_espera(self, instante, max_s):
        m_fin = self.posicion(instante)
        x = self._ancla_cercana(m_fin)
        if x is None or self._es_parada(x):
            return None
        uno, t, inicio = timedelta(seconds=1), instante, None
        while (instante - t).total_seconds() < max_s:
            p = self.posicion(t)
            if abs(p - x) > ESPERA_ZONA_M or m_fin - p > ESPERA_AVANCE_M:
                break
            if t - uno < self.recibido:              # empieza este dibujo: la espera puede venir del anterior
                if p - self.posicion(t - uno) < EN_MARCHA_M:
                    inicio = t
                if (self.espera_desde is not None and self.base is not None
                        and m_fin - self.base <= ESPERA_AVANCE_M and abs(self.base - x) <= ESPERA_ZONA_M):
                    inicio = self.espera_desde if inicio is None else min(inicio, self.espera_desde)
                break
            if p - self.posicion(t - uno) < EN_MARCHA_M:
                inicio = t
            t -= uno
        return None if inicio is None else inicio.replace(microsecond=0)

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
