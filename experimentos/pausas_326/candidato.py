"""Candidato de #326 para la medida del evaluador (``medir_pausas.py --candidato <este fichero>:fabrica``).

Dibuja el bus con ``perfil_movimiento`` (pausas en paradas y semáforos, esperas en parada o semáforo) usando los
tiempos de tramo del Predictor del pliegue (``ctx['pred']``, entrenado sin el día evaluado) y los semáforos que da la
medida (``ctx['semaforos']``), limpiados igual que en producción. La espera en parada es la constante
``ESPERA_PARADA_S`` (la medida del histórico por parada queda para una ficha posterior). No mira el futuro
(``siguiente_recibido`` no se usa).

El módulo se carga por ruta desde esta misma copia del repositorio, para no depender de qué ``operadores`` haya
importado ya la medida (la suya es la del árbol principal).
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import timedelta
from pathlib import Path

_RUTA = Path(__file__).resolve().parents[2] / 'operadores/dbus/backend/prediccion/perfil_movimiento.py'
_spec = importlib.util.spec_from_file_location('perfil_movimiento_326', _RUTA)
pm = importlib.util.module_from_spec(_spec)
sys.modules['perfil_movimiento_326'] = pm         # dataclasses necesita el módulo registrado
_spec.loader.exec_module(pm)

_CACHE = {}


def _semaforos(ctx):
    clave = id(ctx['rec'])
    if clave not in _CACHE:
        paradas = [d for _, d in ctx['rec'].paradas]
        _CACHE[clave] = (ctx['rec'], pm.limpiar_semaforos(ctx['semaforos'], paradas))
    return _CACHE[clave][1]


def _fabrica(ctx, con_pausas, hasta_ancla=None):
    rec, pred, shape, m0 = ctx['rec'], ctx['pred'], ctx['shape'], ctx['m0']
    sems = _semaforos(ctx)
    salida, recibido, retener = ctx['salida'], ctx['recibido'], ctx['retener_s']
    horizonte = max(60.0, (recibido - salida).total_seconds() + retener + 60)
    espera = pm.ESPERA_PARADA_S if con_pausas else 0.0
    curva = pm.construir_curva(rec, m0, lambda i, t: pred.tiempo_tramo(shape, rec, i, t),
                               lambda i, t: espera, sems if con_pausas else (), salida.astimezone(), horizonte,
                               ctx['tope'])
    origen = salida - timedelta(seconds=curva.tiempo_de(m0))
    lista = pm.anclas([d for _, d in rec.paradas], sems)
    dibujo = pm.Dibujo(curva, origen, m0, salida, recibido, retener, ctx['tope'], lista, ctx['base'],
                       pm.HASTA_ANCLA_M if hasta_ancla is None else hasta_ancla)
    return dibujo.posicion


def fabrica(ctx):
    """Candidato A: perfil con pausas (15 s en cada parada intermedia, semáforos si sobra tiempo) y reglas de espera."""
    return _fabrica(ctx, True)


def fabrica_b(ctx):
    """Candidato B: solo las reglas de espera (dónde espera el bus); dentro del tramo, ritmo uniforme como hoy."""
    return _fabrica(ctx, False)


def fabrica_c(ctx):
    """Candidato C (adenda 1): A, pero si el GPS nuevo lo deja detrás sigue hasta la parada o semáforo siguiente si
    está a ≤ 250 m (en vez de 100 m) y espera allí."""
    return _fabrica(ctx, True, 250.0)


def fabrica_m(ctx):
    """Candidato M (#334, ficha-p2.md): marcha a V_MARCHA entre paradas y semáforos, esperas solo en ellos, y con el
    GPS nuevo por detrás sigue hasta el ancla siguiente esté donde esté."""
    rec, pred, shape, m0 = ctx['rec'], ctx['pred'], ctx['shape'], ctx['m0']
    sems = _semaforos(ctx)
    salida, recibido, retener = ctx['salida'], ctx['recibido'], ctx['retener_s']
    horizonte = max(60.0, (recibido - salida).total_seconds() + retener + 60)
    curva = pm.construir_curva(rec, m0, lambda i, t: pred.tiempo_tramo(shape, rec, i, t), lambda i, t: 0.0, sems,
                               salida.astimezone(), horizonte, ctx['tope'], marcha=True)
    origen = salida - timedelta(seconds=curva.tiempo_de(m0))
    lista = pm.anclas([d for _, d in rec.paradas], sems)
    return pm.Dibujo(curva, origen, m0, salida, recibido, retener, ctx['tope'], lista, ctx['base'],
                     marcha=True).posicion
