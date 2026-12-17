"""Lo que se ve en el navegador: el bus dibujado segundo a segundo (#334, ficha E-2026-12-17-P2).

El servidor calcula dónde va el bus (``evaluacion_posicion``, pasos de 10 s), pero lo que ve el usuario lo mueve
el navegador, que pregunta cada ``REFRESCO_S`` s. Este módulo simula ese navegador sobre los mismos intervalos entre
GPS y mide, segundo a segundo:

- **QUIETO-FUERA-NAV**: segundos con el bus en pausa (avanza < ``EN_MARCHA_M``) fuera de una zona de parada o
  semáforo (``RADIO_ZONA``), sobre todos los segundos dibujados.
- **VEL-30-50** y **VEL-ALTA**: de los segundos en marcha en ciudad (tramo entre paradas de ≤ ``CIUDAD_M``), parte
  con la velocidad dibujada en [30, 50] km/h y por encima de 50 km/h.
- Saltos del navegador (se recoloca sin animar), error frente al real (histograma) y velocidades por tramos de 5 km/h.

Dos navegadores:

- ``actual``: el de ``operadores/dbus/frontend/movimiento.js`` (``pasoM``, ``objetivoNuevo``). En cada petición el
  objetivo es la posición del servidor en ese instante, fija hasta la siguiente; el bus lo persigue (cada segundo
  recorre un 28 % de lo que le falta, 1 − e^(−1/3), entre 3 y 22 m/s), nunca va atrás y se recoloca si el objetivo
  queda más de 150 m atrás o 3 km adelante. Se simula a pasos de ``PASO_ACTUAL_S``.
- ``plan``: la regla de la ficha P2. La petición trae el plan (el dibujo del servidor desde ese instante hasta
  ``HORIZONTE_PLAN_S`` después); en cada instante el bus va al punto del plan como mucho a ``VEL_MAX_PLAN_MS``,
  nunca atrás (si el plan queda detrás, espera), con la misma recolocación; al acabar el plan, se queda.

El servidor ve cada GPS con un retraso de consulta de 0 a 20 s, fijo por GPS y sin desordenarlos (``vistos``;
adendas 1 y 2 de P2, simulado y no el real). Lo aplica ``evaluacion_posicion.medir_viaje_pausas``: los intervalos
que llegan aquí ya empiezan cuando el servidor ve cada GPS, así que el navegador lo hereda sin aplicarlo dos veces.

Peticiones cada 15 s con un desfase fijo por viaje (crc32 de su clave). La medida usa una muestra fija de viajes
(``en_muestra``) por el coste en la Raspberry. No se publican número de viajes, segundos ni días.
"""

from __future__ import annotations

import bisect
import math
import zlib
from collections import defaultdict

# --- movimiento.js de main (la prueba comprueba que coinciden con el fichero) ---
PERSECUCION_S = 3
VEL_MIN_MS = 3
VEL_MAX_MS = 22
REINICIAR_ATRAS_M = 150
REINICIAR_ADELANTE_M = 3000
REFRESCO_S = 15                 # estado.js, REFRESCO_MS
PASO_ACTUAL_S = 0.25
RETRASO_CONSULTA_MAX_S = 20     # el servidor consulta Dbus cada 20 s (--intervalo): ve cada GPS 0–20 s tarde
# --- regla del navegador con plan (ficha P2) ---
HORIZONTE_PLAN_S = 30
VEL_MAX_PLAN_MS = 50 / 3.6
# --- medidas (ficha P2) ---
EN_MARCHA_M = 0.5               # en 1 s: menos es pausa
RADIO_ZONA = 30
CIUDAD_M = 800
VEL_BAJA_KMH, VEL_ALTA_KMH = 30, 50       # VEL-30-50 es [30, 50]: baja < 30, alta > 50 (km/h redondeados a 1e-6)
MUESTRA = 4                     # un viaje de cada 4 (crc32 de la clave)
MAX_ERROR_HIST_M = 5000
# --- ficha P3 (#358) ---
RACHA_HUECO_M = 80              # semáforos encadenados a menos de esto forman una racha
RACHA_MARGEN_M = 30             # el tramo de la racha va de 30 m antes del primero a 30 m después del último
JUNTAR_SEMAFOROS_M = 1
ESPERA_ZONA_M = 30
ESPERA_AVANCE_M = 5             # la espera acaba si el bus avanza en total más de esto (no se trocea)
ESPERA_TOPE_S = 46              # ESPERA-SEM-45: 45 s del tope más 1 s de muestreo
ESPERA_PUBLICAR_S = 45
RETENER_S = 240                 # retener_s del servidor: más allá, el bus está retenido por falta de datos
CABECERA_M = 40
SALTO_RECOLOCACION_M = 30       # en 1 s ningún navegador avanza tanto (22 m/s como mucho) sin recolocarse


def paso_m(falta, dt):
    """``pasoM`` de movimiento.js: metros que avanza el bus en ``dt`` s hacia un objetivo a ``falta`` m."""
    if falta < 0.3:
        return 0.0
    k = 1 - math.exp(-dt / PERSECUCION_S)
    return min(falta, max(falta * k, VEL_MIN_MS * dt), VEL_MAX_MS * dt)


def reiniciar(actual, objetivo):
    """``objetivoNuevo`` de movimiento.js: True si el bus se recoloca sin animar."""
    return actual is None or objetivo < actual - REINICIAR_ATRAS_M or objetivo - actual > REINICIAR_ADELANTE_M


def en_muestra(clave):
    return zlib.crc32(clave.encode()) % MUESTRA == 0


def fase(clave):
    return zlib.crc32(('fase|' + clave).encode()) % REFRESCO_S


def retraso_consulta(clave, recibido_s, maximo_s=RETRASO_CONSULTA_MAX_S):
    """Retraso con que el servidor ve un GPS (adenda 2 de P2, punto 1): uniforme entre 0 y ``maximo_s``, en milésimas
    de segundo y fijo por GPS. Clave del crc32: ``'retraso|<clave del viaje>|<recibido en segundos UNIX enteros>'``,
    con la misma clave del viaje que ``en_muestra`` y ``fase``."""
    milesimas = round(maximo_s * 1000)
    return (zlib.crc32(f'retraso|{clave}|{int(recibido_s)}'.encode()) % (milesimas + 1)) / 1000


def vistos(clave, recibidos_s, maximo_s=RETRASO_CONSULTA_MAX_S):
    """Instante (segundos UNIX) en que el servidor ve cada GPS: ``visto_n = máx(visto_{n−1}, recibido_n + r_n)``.

    Un GPS posterior nunca se ve antes que el anterior (lo recibido entre dos consultas aparece a la vez) y nunca se
    vuelve a uno anterior. Con ``maximo_s`` = 0, ``visto`` = ``recibido``."""
    salida, previo = [], -math.inf
    for recibido in recibidos_s:
        previo = max(previo, recibido + retraso_consulta(clave, recibido, maximo_s))
        salida.append(previo)
    return salida


def simular(segmento, modo, desfase):
    """Posición del bus en el navegador cada segundo entero (en segundos UNIX) dentro de ``segmento``.

    ``segmento``: [(visto_s, siguiente_visto_s, dibujo_s)] intervalos seguidos entre GPS, con ``dibujo_s(t)`` en
    metros para t en segundos UNIX. Devuelve ([(t, metros)], peticiones, recolocaciones)."""
    inicio, fin = segmento[0][0], segmento[-1][1]
    r = inicio + ((desfase - inicio) % REFRESCO_S)
    if r >= fin:
        return [], 0, 0
    inicios = [s[0] for s in segmento]

    def vigente(t):
        return segmento[bisect.bisect_right(inicios, t) - 1][2]

    muestras, peticiones, recolocaciones = [], 0, 0
    d, objetivo, plan, desde = None, None, None, None
    dt = PASO_ACTUAL_S if modo == 'actual' else 1.0
    t = r
    proxima = r
    siguiente_muestra = math.ceil(r)
    while t < fin:
        if t >= proxima:
            peticiones += 1
            dib = vigente(proxima)
            objetivo, plan, desde = dib(proxima), dib, proxima
            if reiniciar(d, objetivo):
                recolocaciones += d is not None
                d = objetivo
            proxima += REFRESCO_S
        while siguiente_muestra <= t + 1e-9:       # posición en el segundo entero (la del paso que lo alcanza)
            muestras.append((siguiente_muestra, d))
            siguiente_muestra += 1
        t += dt
        if modo == 'actual':
            d += paso_m(objetivo - d, dt)
        else:
            punto = plan(min(t, desde + HORIZONTE_PLAN_S))
            d = max(d, min(punto, d + VEL_MAX_PLAN_MS * dt))
    return muestras, peticiones, recolocaciones


class MedidaNavegador:
    def __init__(self, modo):
        assert modo in ('actual', 'plan')
        self.modo = modo
        self.c = defaultdict(int)
        self.dia = defaultdict(lambda: defaultdict(int))
        self.vel = defaultdict(int)                    # ('ciudad' | 'largo', km/h // 5) -> segundos en marcha
        self.error = [0] * (MAX_ERROR_HIST_M + 1)
        self.esperas_s = defaultdict(list)             # 'semaforo' | 'parada' | 'semaforo_junto_parada' -> segundos

    def viaje(self, segmentos, real_en, paradas_m, semaforos_m, fecha, clave):
        """``segmentos``: listas de intervalos seguidos (ver ``simular``); ``real_en(t)``: metros reales o None.
        Si cada intervalo trae también ``recibido_s`` tras el dibujo, se miden las esperas de P3."""
        desfase = fase(clave)
        rachas = rachas_de_semaforos(semaforos_m)
        anclas = anclas_de_espera(paradas_m, semaforos_m)
        for seg in segmentos:
            if not seg:
                continue
            muestras, pet, rec = simular(seg, self.modo, desfase)
            self.c['peticiones'] += pet
            self.c['recolocaciones'] += rec
            self.rachas(muestras, rachas, fecha)
            if len(seg[0]) >= 4:
                self.esperas(muestras, seg, anclas, fecha, real_en)
            for (t0, m0), (t1, m1) in zip(muestras, muestras[1:]):
                self.anotar(m1 - m0, m1, paradas_m, semaforos_m, fecha)
                real = real_en(t1)
                if real is not None:
                    self.error[min(MAX_ERROR_HIST_M, int(abs(m1 - real)))] += 1

    def rachas(self, muestras, rachas, fecha):
        """PARADAS-RACHA (ficha P3, A): en cada cruce entero de un tramo de racha, las paradas (rachas de segundos en
        pausa que empiezan dentro del tramo). Un salto que atraviesa el tramo es un cruce con 0 paradas."""
        if not rachas or len(muestras) < 2:
            return
        los = [lo for lo, _hi in rachas]
        dia = self.dia[fecha]
        abierto = None                                 # [índice de racha, paradas, hubo salto] del cruce en curso
        en_pausa = False
        for (_t0, m0), (_t1, m1) in zip(muestras, muestras[1:]):
            avance = m1 - m0
            pausa = avance < EN_MARCHA_M
            if abierto is not None:
                lo, hi = rachas[abierto[0]]
                abierto[2] = abierto[2] or avance > SALTO_RECOLOCACION_M
                if m1 < lo:
                    abierto = None                     # volvió atrás: el cruce no es entero
                elif m1 > hi:
                    self._cruce(hi - lo, abierto[1], abierto[2], dia)
                    abierto = None
                elif pausa and not en_pausa:
                    abierto[1] += 1
            if abierto is None and m1 > m0:
                # tramos de racha que empiezan después de m0: atravesados enteros o en los que acaba de entrar
                k = bisect.bisect_right(los, m0)
                while k < len(rachas) and rachas[k][0] <= m1:
                    lo, hi = rachas[k]
                    if m1 > hi:
                        self._cruce(hi - lo, 0, avance > SALTO_RECOLOCACION_M, dia)
                    else:
                        abierto = [k, 1 if pausa else 0, False]
                        break
                    k += 1
            en_pausa = pausa

    def _cruce(self, largo, paradas, salto, dia):
        for c in (self.c, dia):
            c['racha_cruces'] += 1
            c['racha_paradas'] += paradas
            c['racha_metros'] += largo
            c['racha_cruces_salto'] += salto

    def esperas(self, muestras, seg, anclas, fecha, real_en):
        """ESPERA-SEM-45 y esperas en parada (ficha P3, B). Una espera empieza en el primer segundo en pausa a
        ≤ ESPERA_ZONA_M de un ancla y acaba al salir de su zona o al avanzar en total más de ESPERA_AVANCE_M; dura los
        segundos en pausa de ese intervalo con el GPS vigente de ≤ RETENER_S desde su recepción. «GPS por detrás»
        (solo se publica): al empezar, el bus real va más de ESPERA_ZONA_M por detrás del dibujado.
        Para la espera total por km (adenda 1 de P3, solo se publica) suma también lo que avanza el bus dibujado en
        estos mismos segmentos, haya o no anclas: los metros hacia delante de cada segundo."""
        if len(muestras) < 2:
            return
        self.c['espera_metros'] += sum(max(0, m1 - m0) for (_t0, m0), (_t1, m1) in zip(muestras, muestras[1:]))
        if not anclas:
            return
        pos = [a for a, _tipo in anclas]
        inicios = [s[0] for s in seg]
        abierta = None                         # [ancla, tipo, m inicial, segundos, segundos retenido, real detrás]
        for (_t0, m0), (t1, m1) in zip(muestras, muestras[1:]):
            pausa = m1 - m0 < EN_MARCHA_M
            if abierta is not None:
                a, _tipo, inicio = abierta[0], abierta[1], abierta[2]
                if abs(m1 - a) > ESPERA_ZONA_M or m1 - inicio > ESPERA_AVANCE_M:
                    self._espera(abierta, fecha)
                    abierta = None
            j = max(0, bisect.bisect_right(inicios, t1) - 1)
            retenido = t1 - seg[j][3] > RETENER_S
            if abierta is None and pausa:
                k = bisect.bisect_left(pos, m1)
                cerca = [i for i in (k - 1, k) if 0 <= i < len(pos) and abs(pos[i] - m1) <= ESPERA_ZONA_M]
                if cerca:
                    i = min(cerca, key=lambda i: abs(pos[i] - m1))
                    real = real_en(t1)
                    abierta = [pos[i], anclas[i][1], m1, 0, 0, real is not None and real < m1 - ESPERA_ZONA_M]
            if abierta is not None and pausa:
                abierta[4 if retenido else 3] += 1
        if abierta is not None:
            self._espera(abierta, fecha)

    def _espera(self, e, fecha):
        _a, tipo, _m, seg, ret, detras = e
        self.esperas_s[tipo].append(seg)
        self.c['espera_total_s'] += seg
        self.dia[fecha]['esperas'] += 1                # el día sale en por_dia aunque solo tenga esperas en parada
        if tipo == 'semaforo':
            for c in (self.c, self.dia[fecha]):
                c['esperas_sem'] += 1
                c['espera_sem_tope'] += seg > ESPERA_TOPE_S
                c['espera_sem_45'] += seg > ESPERA_PUBLICAR_S
                c['espera_sem_45_retencion'] += seg <= ESPERA_PUBLICAR_S < seg + ret
                c['espera_sem_45_gps_detras'] += seg > ESPERA_PUBLICAR_S and detras
                c['espera_sem_gps_detras'] += detras

    def anotar(self, avance, m, paradas_m, semaforos_m, fecha):
        from operadores.dbus.backend.prediccion.evaluacion_posicion import zona
        dia = self.dia[fecha]
        self.c['segundos'] += 1
        dia['segundos'] += 1
        if avance < EN_MARCHA_M:
            z = zona(paradas_m, semaforos_m, m, RADIO_ZONA)
            clave = 'pausa_fuera' if z == 'fuera' else 'pausa_zona'
            self.c[clave] += 1
            dia[clave] += 1
            return
        # Redondeo a la micra de km/h: ``avance`` es una resta de metros de miles y un segundo justo en el tope de
        # 50 km/h (el del navegador con plan) salía a 50,00000000x y contaba como VEL-ALTA (PR #348, revisor). Vale
        # para las fronteras de 30 y 50 y para el tramo del histograma, que es [a, a + 5)
        kmh = round(avance * 3.6, 6)
        i = bisect.bisect_right(paradas_m, m) - 1
        ciudad = 0 <= i < len(paradas_m) - 1 and paradas_m[i + 1] - paradas_m[i] <= CIUDAD_M
        donde = 'ciudad' if ciudad else 'largo'
        self.vel[(donde, int(kmh // 5))] += 1
        if ciudad:
            banda = 'baja' if kmh < VEL_BAJA_KMH else 'alta' if kmh > VEL_ALTA_KMH else 'buena'
            self.c[f'marcha_ciudad_{banda}'] += 1
            dia[f'marcha_ciudad_{banda}'] += 1


def rachas_de_semaforos(semaforos_m):
    """Tramos ``(lo, hi)`` de las rachas de la ficha P3: semáforos juntados a menos de 1 m, sucesiones de dos o más
    a menos de RACHA_HUECO_M del anterior, de RACHA_MARGEN_M antes del primero a RACHA_MARGEN_M después del último."""
    sems = []
    for m in sorted(semaforos_m):
        if not sems or m - sems[-1] >= JUNTAR_SEMAFOROS_M:
            sems.append(m)
    rachas, grupo = [], sems[:1]
    for m in sems[1:]:
        if m - grupo[-1] < RACHA_HUECO_M:
            grupo.append(m)
        else:
            if len(grupo) >= 2:
                rachas.append((grupo[0] - RACHA_MARGEN_M, grupo[-1] + RACHA_MARGEN_M))
            grupo = [m]
    if len(grupo) >= 2:
        rachas.append((grupo[0] - RACHA_MARGEN_M, grupo[-1] + RACHA_MARGEN_M))
    return rachas


def anclas_de_espera(paradas_m, semaforos_m):
    """[(metros, tipo)] ordenadas para las esperas de la ficha P3, sin la cabecera (hasta CABECERA_M después de la
    primera parada) ni el final (desde ESPERA_ZONA_M antes de la última): las paradas intermedias ('parada'), los
    semáforos a más de ESPERA_ZONA_M de toda parada ('semaforo') y los demás ('semaforo_junto_parada')."""
    from operadores.dbus.backend.prediccion.evaluacion_posicion import distancia_a_lo_largo
    if len(paradas_m) < 2:
        return []
    desde, hasta = paradas_m[0] + CABECERA_M, paradas_m[-1] - ESPERA_ZONA_M
    paradas = sorted(paradas_m)
    anclas = [(p, 'parada') for p in paradas_m[1:-1] if desde < p < hasta]
    for m in semaforos_m:
        if desde < m < hasta:
            junto = distancia_a_lo_largo(paradas, m) <= ESPERA_ZONA_M
            anclas.append((m, 'semaforo_junto_parada' if junto else 'semaforo'))
    return sorted(anclas)


def _q(lista, p):
    if not lista:
        return None
    o = sorted(lista)
    return o[min(len(o) - 1, int(round(p * (len(o) - 1))))]


def _pc(k, n):
    return round(100 * k / n, 2) if n else None


def _vel(c):
    marcha = c['marcha_ciudad_baja'] + c['marcha_ciudad_buena'] + c['marcha_ciudad_alta']
    return {'VEL_30_50_pc': _pc(c['marcha_ciudad_buena'], marcha), 'VEL_ALTA_pc': _pc(c['marcha_ciudad_alta'], marcha),
            'VEL_BAJA_pc': _pc(c['marcha_ciudad_baja'], marcha)}


def resumen(N, por_dia=False):
    c = N.c
    n_err = sum(N.error)

    def q(p):
        objetivo, acum = p * (n_err - 1), 0
        for metros, k in enumerate(N.error):
            acum += k
            if acum > objetivo:
                return metros
        return None
    r = {'modo': N.modo, 'QUIETO_FUERA_NAV_pc': _pc(c['pausa_fuera'], c['segundos']),
         'pausa_en_zona_pc': _pc(c['pausa_zona'], c['segundos']), **_vel(c),
         'recolocaciones_pc': _pc(c['recolocaciones'], c['peticiones']),
         'error_mediano_m': q(.5) if n_err else None, 'error_p90_m': q(.9) if n_err else None}
    for donde in ('ciudad', 'largo'):
        total = sum(k for (d, _b), k in N.vel.items() if d == donde)
        r[f'velocidad_{donde}_pc'] = {f'{5 * b}–{5 * b + 5}': _pc(k, total)
                                      for (d, b), k in sorted(N.vel.items()) if d == donde}
    n_sem = len(N.esperas_s['semaforo'])
    r['P3'] = {'PARADAS_RACHA_km': _por_km(c), 'paradas_por_cruce': _por_cruce(c),
               'cruces_por_salto_pc': _pc(c['racha_cruces_salto'], c['racha_cruces']),
               # sin recuentos (dejarían deducir el volumen de datos): «ninguna» como sí/no y el resto en %
               'ESPERA_SEM_46_ninguna': _ninguna(c),
               'esperas_sem_mas_46_pc': _pc(c['espera_sem_tope'], n_sem),
               'esperas_sem_mas_45_pc': _pc(c['espera_sem_45'], n_sem),
               'esperas_sem_mas_45_con_gps_detras_pc': _pc(c['espera_sem_45_gps_detras'], c['espera_sem_45']),
               'esperas_sem_gps_detras_pc': _pc(c['espera_sem_gps_detras'], n_sem),
               'esperas_sem_mas_45_por_retencion_pc': _pc(c['espera_sem_45_retencion'], n_sem),
               'esperas_s': {t: {'p50': _q(N.esperas_s[t], .5), 'p90': _q(N.esperas_s[t], .9),
                                 'max': max(N.esperas_s[t]) if N.esperas_s[t] else None}
                             for t in ('semaforo', 'parada', 'semaforo_junto_parada')},
               # adenda 1 de P3: se publica sin umbral, para ver adónde va el tiempo
               'espera_total_s_por_km': (round(c['espera_total_s'] / (c['espera_metros'] / 1000), 1)
                                         if c['espera_metros'] else None)}
    if por_dia:
        r['por_dia'] = {f: {'QUIETO_FUERA_NAV_pc': _pc(d['pausa_fuera'], d['segundos']), **_vel(d),
                            'PARADAS_RACHA_km': _por_km(d), 'ESPERA_SEM_46_ninguna': _ninguna(d)}
                        for f, d in sorted(N.dia.items())}
    return r


def _ninguna(c):
    """ESPERA-SEM-45: «ninguna de más de ESPERA_TOPE_S» es sí o no; sin ninguna espera en semáforo medida no se sabe
    (None), no se cumple por no haber medido (PR #369, revisor)."""
    return c['espera_sem_tope'] == 0 if c['esperas_sem'] else None


def _por_km(c):
    return round(c['racha_paradas'] / (c['racha_metros'] / 1000), 2) if c['racha_metros'] else None


def _por_cruce(c):
    return round(c['racha_paradas'] / c['racha_cruces'], 2) if c['racha_cruces'] else None
