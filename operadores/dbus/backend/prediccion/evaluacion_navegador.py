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

    def viaje(self, segmentos, real_en, paradas_m, semaforos_m, fecha, clave):
        """``segmentos``: listas de intervalos seguidos (ver ``simular``); ``real_en(t)``: metros reales o None."""
        desfase = fase(clave)
        for seg in segmentos:
            if not seg:
                continue
            muestras, pet, rec = simular(seg, self.modo, desfase)
            self.c['peticiones'] += pet
            self.c['recolocaciones'] += rec
            for (t0, m0), (t1, m1) in zip(muestras, muestras[1:]):
                self.anotar(m1 - m0, m1, paradas_m, semaforos_m, fecha)
                real = real_en(t1)
                if real is not None:
                    self.error[min(MAX_ERROR_HIST_M, int(abs(m1 - real)))] += 1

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
    if por_dia:
        r['por_dia'] = {f: {'QUIETO_FUERA_NAV_pc': _pc(d['pausa_fuera'], d['segundos']), **_vel(d)}
                        for f, d in sorted(N.dia.items())}
    return r
