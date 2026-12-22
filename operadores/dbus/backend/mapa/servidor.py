"""Servidor del mapa Dbus. Python 3.8+ (PostgreSQL con psycopg para los modos de la Raspberry).

Uso:  python -m operadores.dbus mapa --origen postgres --lineas todas   # vivo, con lo que guarda el recolector
      python -m operadores.dbus mapa --origen postgres --simular auto --ritmo 10   # simulación de una mañana real
      python -m operadores.dbus mapa --simular "2026-11-30 07:30" --duracion 180 --origen postgres
      python -m operadores.dbus mapa                                    # datos actuales de Moveuskadi (3 líneas)
      python -m operadores.dbus mapa --reproducir datos/capturas/DBus-…   # reproduce una captura guardada
      python -m operadores.dbus mapa --reproducir operadores/dbus/muestras/muestra-sintetica --ritmo 10
      python -m operadores.dbus mapa --host 0.0.0.0 --https             # accesible desde el móvil

Abre http://localhost:8080 en el navegador.
"""

from __future__ import annotations

import argparse
import csv
import heapq
import itertools
import json
import math
import os
import re
import threading
import time
import traceback
import webbrowser
from collections import Counter, OrderedDict, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from operadores.dbus.backend.fuentes import LINEAS
from operadores.dbus.backend.fuentes import FUENTES, URL_TRIP_UPDATES, cargar_gtfs
from plataforma.comun.config import DATOS, HISTORICO_DB, MODELO_TRAMOS
from plataforma.comun.geo import haversine_m
from plataforma.comun.limites import Limites
from operadores.dbus.backend.mapa import respuestas as rs
from plataforma.ingesta.moveuskadi import (ErrorFuente, ahora_utc,
                                                            consultar, descargar, iso, read_trip_updates)
from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico.almacen import Almacen
from operadores.dbus.backend.prediccion import evaluacion as ev
from operadores.dbus.backend.prediccion import margen
from operadores.dbus.backend.prediccion import perfil_movimiento as pm
from operadores.dbus.backend.prediccion import viaje_anterior as va
from operadores.dbus.backend.prediccion.tiempos_de_tramo import MAX_PARADAS_ADELANTE, Predictor
from operadores.dbus.backend.seguimiento_flota.fusion import Fusion

FRONTEND = Path(__file__).resolve().parents[2] / 'frontend'
OLVIDAR_S = 30 * 60
MAX_DIST_TRAZADO_M = 120      # más lejos del recorrido no se confía en el rumbo del trazado
RADIO_CERCANAS_M = 500
VELOCIDAD_PIE_M_MIN = 75
MAX_ESTIMACION_S = 600        # más allá no se dibuja posición estimada
MAX_INTENTOS_LOTE = 3          # un lote que falla al aplicarse se salta (en memoria) tras tantos intentos
MAX_FALLOS_SALUD = 3           # con tantos fallos de ronda seguidos, /salud responde 503
RESUMEN_FALLOS = 60            # durante una racha de fallos iguales, una línea de resumen cada tantos
MIRAR_LOTE_S = 2              # con --origen postgres, cada cuánto se mira si el recolector ha guardado un lote nuevo
RETENER_TRAS_S = 240         # sin GPS nuevo en este tiempo, la estimación se detiene (no sigue avanzando)
FACTOR_MIN, FACTOR_MAX = 0.6, 2.5
CONFIRMA_M = 10               # el GPS está al menos esto más allá de la parada: el bus ya pasó (confirmado)
AJUSTAR_POSICION_POR_RITMO = False   # medido el 7/12/2026: el ritmo empeora la posición (ver docs/modelos/05)
PARADAS_PREDICCION = 5        # próximas paradas para las que se guarda la predicción de llegada
ANTELACIONES = ((0, 5, '0–5 min'), (5, 15, '5–15 min'), (15, 60, '15–60 min'))
METODOS_MARCADOR = ('gps', 'dbus', 'horario')
DUPLICADO = 'otro bus más reciente en el mismo viaje'
HORIZONTE_SIGUIENTE_S = 3600  # viajes sin salir: solo los que empiezan en la próxima hora (lo evaluado)
# Un bus que va más de 2 h por detrás (o por delante) del horario del viaje que anuncia no lo está haciendo: es un
# coche aparcado que se quedó con su último viaje (el 491 con la B1 del domingo, 116.700 s el lunes; #515). Un bus
# urbano real no llega a eso (cabeceras.py ya tira los de más de 30 min al aprender); con otro día de servicio la
# diferencia es de 20 h o más. No se sirve al mapa, ni al feed, ni a las fichas de parada (el histórico no cambia).
RETRASO_IMPOSIBLE_S = 2 * 3600
# Plan del navegador (#326, contrato de la ficha del candidato M): con --plan-dibujo, cada vehículo lleva en
# ``via.plan`` dónde estará los próximos PLAN_HORIZONTE_S segundos, uno por PLAN_PASO_S
PLAN_VERSION = 1
PLAN_HORIZONTE_S = 30
PLAN_PASO_S = 1
MAX_DIBUJOS = 2000            # dibujos guardados como mucho (uno por vehículo); se van los menos usados
GUARDAR_RESPUESTA_S = 1.0     # con --plan-dibujo, /api/datos se reutiliza durante este tiempo (coste por petición)
# ``plan.edad_s`` de la respuesta guardada va en pasos de este tamaño (#529): así hay como mucho 1/PASO cuerpos
# distintos por segundo y cada uno se serializa y comprime una vez, haya 10 o 1000 personas (antes, en cada petición)
PASO_EDAD_S = 0.2
TROZO_ENVIO = 256 * 1024      # el fondo se lee y se envía en trozos de este tamaño (sin Range, 22 MB enteros)
# Interruptor del plan en producción (orden #350): --plan-dibujo toma su valor por defecto de esta variable. Solo
# estos valores lo encienden; sin ella, vacía, «0» o cualquier otro valor queda apagado (se apaga sin tocar el código)
PLAN_DIBUJO_ENTORNO = 'MAPA_PLAN_DIBUJO'
PLAN_DIBUJO_ENCENDIDO = ('1', 'si', 'sí', 'true')
# Retoques del plan (#358, orden #371): variante de ``perfil_movimiento.VARIANTES_P3`` que se aplica al dibujo, solo con
# el plan encendido. Vacía, «0» o un valor desconocido: apagada (el plan de #337, idéntico byte a byte)
PLAN_V2_ENTORNO = 'MAPA_PLAN_V2'
HUECO_ENCADENAR_S = 900       # otro viaje del mismo vehículo dibujado hace como mucho esto: arranca donde iba (#358)


class Marcador:
    """Puntuación en directo de la simulación: cada previsión hecha al recibir un GPS se compara con el paso real
    cuando el reloj simulado llega a él. Solo cuenta donde Dbus había publicado retraso (comparación en igualdad)."""

    def __init__(self):
        self.pendientes = []
        self.orden = itertools.count()
        self.reiniciar()

    def reiniciar(self):
        self.pendientes.clear()
        self.total = {m: [0, 0.0, 0] for m in METODOS_MARCADOR}          # n, suma |error|, aciertos ≤ 2 min
        self.antelacion = {e: {m: [0, 0.0, 0] for m in METODOS_MARCADOR} for _a, _b, e in ANTELACIONES}
        self.ultimos = []

    def prever(self, t_real, emitida, previstas, detalle):
        heapq.heappush(self.pendientes, (t_real, next(self.orden), emitida, previstas, detalle))

    def puntuar(self, reloj):
        while self.pendientes and self.pendientes[0][0] <= reloj:
            t_real, _n, emitida, previstas, detalle = heapq.heappop(self.pendientes)
            minutos = (t_real - emitida).total_seconds() / 60
            cubo = next((e for a, b, e in ANTELACIONES if a <= minutos < b), None)
            errores = {}
            for m, t in previstas.items():
                err = (t - t_real).total_seconds()
                errores[m] = round(err)
                for tabla in (self.total, self.antelacion.get(cubo, {})):
                    if m in tabla:
                        tabla[m][0] += 1
                        tabla[m][1] += abs(err)
                        tabla[m][2] += abs(err) <= 120
            if 3 <= minutos <= 20:
                self.ultimos.append(dict(detalle, real=iso(t_real), antelacion_min=round(minutos), errores=errores))
                del self.ultimos[:-8]

    def json(self):
        def resumen(t):
            return {m: {'n': n, 'error_medio_s': round(sx / n) if n else None,
                        'dentro_2min': round(ok / n, 3) if n else None} for m, (n, sx, ok) in t.items()}
        return {'total': resumen(self.total), 'antelacion': {e: resumen(t) for e, t in self.antelacion.items()},
                'pendientes': len(self.pendientes), 'ultimos': list(reversed(self.ultimos))}


def rumbo_entre(lat1, lon1, lat2, lon2):
    import math
    dl = math.radians(lon2 - lon1)
    p1, p2 = math.radians(lat1), math.radians(lat2)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _t(texto):
    if not texto:
        return None
    try:
        return datetime.fromisoformat(texto.replace('Z', '+00:00')).astimezone(timezone.utc)
    except ValueError:
        return None


def _f(texto):
    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


class EstadoFuente:
    def __init__(self, nombre):
        self.nombre = nombre
        self.consultas = self.correctas = self.errores_consecutivos = 0
        self.ultima_ok = self.ultimo_intento = None
        self.ultimo_error = self.last_modified = None
        self.por_linea = {}
        self.ultimo_resultado = {}

    def json(self):
        return {'consultas': self.consultas, 'correctas': self.correctas,
                'errores_consecutivos': self.errores_consecutivos, 'ultima_ok_utc': iso(self.ultima_ok),
                'ultimo_intento_utc': iso(self.ultimo_intento), 'ultimo_error': self.ultimo_error,
                'last_modified': self.last_modified, 'vehiculos_por_linea': self.por_linea,
                'ultimo_resultado': dict(self.ultimo_resultado),
                'estado': 'sin datos' if not self.consultas else 'ok' if not self.errores_consecutivos else 'error'}


class Motor:
    """Rutina única de consulta (o reproducción) compartida por todos los navegadores."""

    def __init__(self, args, gtfs):
        self.args = args
        self.gtfs = gtfs
        self.lineas = args.lineas
        self.lock = threading.Lock()
        self.fusion = Fusion()
        self.fuentes = {f: EstadoFuente(f) for f in FUENTES}
        self.reloj = ahora_utc()
        self.ritmo = 1.0
        self.reloj_marca = time.monotonic()
        self.modo = 'vivo'
        self.etiqueta = 'Datos actuales de Moveuskadi'
        self.ronda = 0
        self.rondas_total = None
        self.parar = threading.Event()
        self.retrasos = {}
        self.previsiones = EstadoFuente('Previsiones')
        self.rutas_por_linea = {}
        for l in self.lineas:
            rid, _ = gtfs.ruta_de_linea(l) if gtfs.disponible else (None, None)
            self.rutas_por_linea[l] = rid or l
        self.almacen = None
        if args.historico and not args.reproducir:
            self.almacen = Almacen(args.historico)
        self.ruta_modelo = MODELO_TRAMOS
        self.predictor = Predictor.cargar(gtfs, self.ruta_modelo)
        self.cadena = va.Cadena(gtfs) if gtfs.disponible else None   # viaje siguiente de cada coche
        self.bases = {}                       # vehículo -> última posición situada (para evaluar)
        self.ritmos = {}                      # vehículo -> {'viaje', 'factor'}: tráfico actual de ese bus
        self.evaluaciones = deque(maxlen=2000)
        self.ultima_ronda_ok = None
        self.intentos_lote = {}               # recepción del lote -> intentos fallidos al aplicarlo
        self.lotes_descartados = 0
        self.fallos_vehiculo = 0
        self.ultimo_fallo_vehiculo_tipo = None
        self.fallos_bucle = self.fallos_bucle_seguidos = 0   # rondas que lanzaron una excepción inesperada
        self.ultimo_fallo_bucle = self.ultimo_fallo_bucle_tipo = None
        self.geojson = gtfs.geojson_lineas(self.lineas) if gtfs.disponible else {'type': 'FeatureCollection', 'features': []}
        self.catalogo = catalogo_lineas(gtfs, self.lineas)
        self.origen = self.sim = None
        self.fecha_viaje = {}                 # trip_id -> fecha de servicio (los trip_id se repiten cada día)
        self.horarios = {}
        self.aparcados = {}                   # vehículo -> ((gps, viaje), aparcado) del último cálculo
        self.marcador = Marcador()
        self.puntuados = {}                   # vehículo -> hora GPS ya usada para prever
        self.mostrado = {}                    # vehículo -> {'viaje', 'metros'} dibujados (el bus no retrocede)
        self.dibujos = OrderedDict()          # vehículo -> dibujo de su último GPS y plan servido (--plan-dibujo)
        self.respuestas = {}                  # línea (o None) -> (monotónico, reloj, ronda, respuesta) de datos()
        self.inicio_viaje = {}                # trip_id -> 'AAAAMMDD HH:MM:SS' (fecha y hora de salida del viaje)
        self.feed_cache = (0.0, None)         # (instante, (timestamp, entidades)) del feed GTFS-RT
        self.feed_cobertura = None            # buses en ruta, cuántos publica el feed y por qué faltan los demás
        self.feed_validado = (None, None)     # (timestamp del feed, validación de sus bytes)
        self.margen = None                    # calibración del margen de confianza (la renueva el análisis diario)
        self.margen_firma = None
        self.margen_revisado = 0.0
        self.cabeceras = None                 # espera aprendida en cada cabecera (la renueva el análisis diario)
        self.cabeceras_firma = None
        self.cabeceras_revisado = 0.0
        self.analitica_cache = (None, None)   # (firma de los ficheros, JSON del panel de métricas)
        self.vuelta = 1
        if args.reproducir:
            self._cargar_reproduccion(Path(args.reproducir))
        elif args.origen == 'postgres':
            self._preparar_postgres()

    # ------------------------------------------------------------------ PostgreSQL: vivo y simulación
    def _preparar_postgres(self):
        from .origen_postgres import OrigenPostgres, Simulacion
        self.origen = OrigenPostgres(self.gtfs)
        self.fuentes = {'PostgreSQL': EstadoFuente('PostgreSQL')}
        if not self.args.simular:
            self.etiqueta = 'Datos actuales de Dbus (recogidos por la Raspberry)'
            self.ultimo_lote = ahora_utc() - timedelta(minutes=10)
            return
        if self.args.simular == 'auto':
            inicio = self.origen.franja_reciente(ahora_utc(), zona=ev.LOCAL)
            if inicio is None:
                raise SystemExit('No hay ninguna mañana completa con datos para simular.')
        else:
            inicio = datetime.strptime(self.args.simular, '%Y-%m-%d %H:%M').replace(tzinfo=ev.LOCAL).astimezone(timezone.utc)
        print(f'Cargando la simulación desde {inicio.astimezone(ev.LOCAL):%d/%m %H:%M}…', flush=True)
        self.sim = Simulacion(self.origen, self.gtfs, inicio, int(self.args.duracion))
        print(f'  {len(self.sim.lotes)} lotes de posiciones, {self.sim.viajes} viajes con paso real conocido', flush=True)
        self.modo = 'simulacion'
        local = inicio.astimezone(ev.LOCAL)
        dias = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
        self.etiqueta = (f'Simulación con datos reales del {dias[local.weekday()]} {local:%d/%m}, '
                         f'{local:%H:%M}–{self.sim.fin.astimezone(ev.LOCAL):%H:%M}')
        self.ritmo = float(self.args.ritmo)
        self._reiniciar_simulacion()

    def _reiniciar_simulacion(self):
        self.fusion = Fusion()
        self.bases.clear()
        self.ritmos.clear()
        self.puntuados.clear()
        self.mostrado.clear()
        self.dibujos.clear()
        self.respuestas.clear()
        self.marcador.reiniciar()
        self.indice_sim = 0
        self.reloj = self.sim.inicio
        self.reloj_marca = time.monotonic()

    def _recordar_fechas(self, regs):
        for r in regs:
            if r.get('viaje_id') and r.get('fecha'):
                self.fecha_viaje[r['viaje_id']] = r['fecha']
            if r.get('viaje_id') and r.get('inicio'):
                self.inicio_viaje[r['viaje_id']] = r['inicio']

    def _hay_lote_nuevo(self):
        """¿Ha guardado el recolector posiciones después del último lote leído? Así el GPS nuevo se pinta en ~2 s
        en vez de esperar hasta --intervalo. Si falla la consulta, se espera a la ronda normal. Se compara con la
        última consulta vista (no con el último lote): un fichero sin posiciones nuevas no provoca lecturas seguidas."""
        try:
            ultima = self.origen.ultima_recepcion()
        except Exception:   # noqa: BLE001 - la ronda normal informa del error
            return False
        if ultima and ultima != getattr(self, 'consulta_vista', None):
            self.consulta_vista = ultima
            return True
        return False

    def _paso_postgres(self):
        ahora = ahora_utc()
        est = self.fuentes['PostgreSQL']
        try:
            lotes = self.origen.lotes(self.ultimo_lote, ahora)
            retrasos = self.origen.retrasos(ahora)
        except Exception as exc:   # noqa: BLE001 - la base puede reiniciarse; se reintenta en la siguiente ronda
            with self.lock:
                est.consultas += 1
                est.errores_consecutivos += 1
                est.ultimo_error = f'{type(exc).__name__}: {exc}'
            print(f'{datetime.now():%H:%M:%S}  PostgreSQL: {est.ultimo_error}', flush=True)
            return
        with self.lock:
            est.consultas += 1
            est.ultimo_intento = ahora
            self.retrasos = retrasos
            for recepcion, regs in lotes:
                regs = [r for r in regs if r['linea'] in self.lineas]
                self._recordar_fechas(regs)
                try:
                    self._aplicar(est, regs, recepcion, None)
                except Exception as exc:   # noqa: BLE001 - se cuenta, se registra y se reintenta o se salta
                    if not self._fallo_de_lote(est, recepcion, exc):
                        raise
                else:
                    self.intentos_lote.pop(recepcion, None)
                self.ultimo_lote = recepcion      # avanza lote a lote: lo ya aplicado no se rehace
            est.errores_consecutivos = 0
            self.fusion.olvidar(ahora, OLVIDAR_S)
            self.reloj = ahora
            self.reloj_marca = time.monotonic()
            self.ronda += 1
            self._evaluar_y_predecir()
            self.ultima_ronda_ok = ahora          # solo tras completar la ronda entera

    def _fallo_de_lote(self, est, recepcion, exc):
        """Un lote que no se deja aplicar se reintenta MAX_INTENTOS_LOTE veces; después se salta solo en memoria
        (la base no se toca: el lote sigue guardado). Devuelve True si se salta."""
        est.errores_consecutivos += 1
        est.ultimo_error = type(exc).__name__
        n = self.intentos_lote[recepcion] = self.intentos_lote.get(recepcion, 0) + 1
        if n < MAX_INTENTOS_LOTE:
            return False
        del self.intentos_lote[recepcion]
        self.lotes_descartados += 1
        print(f'{datetime.now():%H:%M:%S}  Lote {iso(recepcion)} descartado en memoria tras {n} intentos '
              f'({type(exc).__name__}); sigue guardado en la base', flush=True)
        traceback.print_exception(exc)
        return True

    def _paso_simulacion(self):
        reloj = self.reloj_actual()
        if self.indice_sim >= len(self.sim.lotes) or reloj > self.sim.fin:
            self.vuelta += 1
            self._reiniciar_simulacion()
            reloj = self.reloj
        est = self.fuentes['PostgreSQL']
        aplicados = False
        while self.indice_sim < len(self.sim.lotes) and self.sim.lotes[self.indice_sim][0] <= reloj:
            recepcion, regs = self.sim.lotes[self.indice_sim]
            regs = [r for r in regs if r['linea'] in self.lineas]
            self._recordar_fechas(regs)
            self._aplicar(est, regs, recepcion, None)
            est.consultas += 1
            est.ultimo_intento = recepcion
            self.indice_sim += 1
            aplicados = True
        self.reloj = reloj
        self.reloj_marca = time.monotonic()
        if aplicados:
            self.ronda = self.indice_sim
            self.rondas_total = len(self.sim.lotes)
            self.retrasos = self.sim.retrasos_en(reloj)
            self.fusion.olvidar(reloj, OLVIDAR_S)
            self._evaluar_y_predecir()
            self._prever_para_marcador(reloj)
        self.marcador.puntuar(reloj)

    def _prever_para_marcador(self, reloj):
        """Con cada GPS nuevo, previsión de llegada a las paradas por delante (GPS, Dbus y horario)."""
        for vid, v in self.fusion.vehiculos.items():
            if self.puntuados.get(vid) == v['gps'] or not v['viaje_id']:
                continue
            self.puntuados[vid] = v['gps']
            info = self.gtfs.viaje(v['viaje_id'])
            rec, metros, _r, _o = self.situar(v)
            if not (info and rec and metros is not None):
                continue
            hor = self.horario(v['viaje_id'], rec)
            dbus = (self.retrasos.get(v['viaje_id']) or {}).get('retraso_s')
            if not hor or dbus is None:
                continue
            retraso = self.retraso_gps(v, rec, metros, hor)
            clave = f"{v['viaje_id']}|{self.fecha_viaje.get(v['viaje_id'], '')}"
            for idx, (sid, d) in enumerate(rec.paradas):
                if d <= metros:
                    continue
                t_real = self.sim.verdad.get((clave, idx))
                if not t_real or t_real <= reloj or (t_real - reloj).total_seconds() > 3600:
                    continue
                parada = self.gtfs.parada(sid)
                self.marcador.prever(t_real, reloj, {
                    'gps': hor[idx] + timedelta(seconds=retraso), 'dbus': hor[idx] + timedelta(seconds=dbus),
                    'horario': hor[idx]}, {'linea': v['linea'], 'bus': vid, 'parada': parada['nombre'] if parada else sid,
                                           'emitida': iso(reloj)})

    # ------------------------------------------------------------------ margen de confianza
    # ------------------------------------------------------------------ feed GTFS-RT con nuestras previsiones
    def feed_previsiones(self, max_edad_s=600):
        """(timestamp, entidades) del feed TripUpdates con nuestra previsión: para cada bus con GPS reciente, la hora
        prevista en cada parada que le queda = programada + retraso medido por GPS (regla de cabecera), con la
        incertidumbre de nuestro margen calibrado (mitad del intervalo p10–p90, en segundos). Caché de 15 s."""
        if time.monotonic() - self.feed_cache[0] < 15 and self.feed_cache[1]:
            return self.feed_cache[1]
        with self.lock:
            reloj = self.reloj_actual()
            tabla = self.tabla_margen()
            entidades = []
            fuera = Counter()            # por qué un bus en ruta no está en el feed (cobertura)
            por_viaje, duplicados = self.buses_por_viaje(reloj, max_edad_s)
            en_ruta = len(por_viaje) + duplicados
            if duplicados:
                fuera[DUPLICADO] = duplicados
            for trip, v in por_viaje.items():
                info = self.gtfs.viaje(trip) if self.gtfs.disponible else None
                rec, metros, _r, _o = self.situar(v) if info else (None, None, None, None)
                hor = self.horario(trip, rec) if info and rec and metros is not None else None
                if not hor:
                    fuera['viaje que no está en el GTFS' if not info else 'fuera de su recorrido'
                          if not (rec and metros is not None) else 'horario que no encaja con su trazado'] += 1
                    continue
                retraso = round(self.retraso_gps(v, rec, metros, hor))
                situacion = 'en cabecera' if metros <= rec.paradas[0][1] + ev.CABECERA_M else 'en ruta'
                actualizaciones = []
                for idx, (sid, d) in enumerate(rec.paradas):
                    if d <= metros:
                        continue
                    prevista = hor[idx] + timedelta(seconds=retraso)
                    evento = {'time': int(prevista.timestamp()), 'delay': retraso}
                    t = margen.tramo(max(0.0, (prevista - reloj).total_seconds() / 60))   # ya debería estar: el tramo más corto
                    fila = margen.fila_para(tabla, v['linea'], situacion, t) if (tabla and t) else None
                    if fila:
                        evento['uncertainty'] = round((fila[2] - fila[0]) / 2)
                    actualizaciones.append({'stop_id': sid, 'arrival': evento, 'departure': dict(evento)})
                if not actualizaciones:
                    fuera['terminando: sin paradas por delante'] += 1
                    continue
                inicio = self.inicio_viaje.get(trip) or ''
                entidades.append({'id': f"{trip}-{self.fecha_viaje.get(trip, '')}", 'trip_update': {
                    'trip': {'trip_id': trip, 'route_id': info['ruta'], 'start_date': self.fecha_viaje.get(trip),
                             'start_time': inicio[9:] if len(inicio) >= 17 else None},
                    'vehicle': {'id': v['vehiculo_id'], 'label': v['vehiculo_id']},
                    'timestamp': int(v['gps'].timestamp()), 'delay': retraso,
                    'stop_time_update': actualizaciones}})
            con_bus = len(entidades)
            for s in self.previsiones_siguientes(reloj, max_edad_s).values():
                actualizaciones = []
                for idx, (sid, _d) in enumerate(s['recorrido'].paradas):
                    prevista = s['horario'][idx] + timedelta(seconds=s['retraso_s'])
                    evento = {'time': int(prevista.timestamp()), 'delay': s['retraso_s']}
                    t = margen.tramo(max(0.0, (prevista - reloj).total_seconds() / 60))
                    fila = margen.fila_para(tabla, s['linea'], va.SITUACION, t) if (tabla and t) else None
                    if fila:
                        evento['uncertainty'] = round((fila[2] - fila[0]) / 2)
                    actualizaciones.append({'stop_id': sid, 'arrival': evento, 'departure': dict(evento)})
                entidades.append({'id': f"{s['trip']}-{s['fecha']}", 'trip_update': {
                    'trip': {'trip_id': s['trip'], 'route_id': s['ruta'], 'start_date': s['fecha'],
                             'start_time': self._hora_gtfs(s['trip'])},
                    'timestamp': s['gps'], 'delay': s['retraso_s'], 'stop_time_update': actualizaciones}})
            resultado = (int(reloj.timestamp()), entidades)
            terminando = fuera['terminando: sin paradas por delante'] + fuera[DUPLICADO]
            self.feed_cobertura = {
                'reloj_utc': iso(reloj), 'buses_en_ruta': en_ruta, 'viajes_con_bus': con_bus,
                'viajes_sin_salir': len(entidades) - con_bus,
                'cobertura': round(con_bus / (en_ruta - terminando), 3) if en_ruta > terminando else None,
                'fuera_del_feed': dict(fuera),
                'gps_mas_reciente_s': min((round((reloj - v['gps']).total_seconds())
                                          for v in self.fusion.vehiculos.values()), default=None)}
        self.feed_cache = (time.monotonic(), resultado)
        return resultado

    def estado_feed(self):
        """Calidad del feed tal como se publica: cobertura de los buses en ruta y validación de los bytes."""
        from plataforma.tiempo_real import calidad_feed
        from plataforma.tiempo_real.gtfs_rt_salida import feed_trip_updates
        marca, entidades = self.feed_previsiones()
        if self.feed_validado[0] != marca:
            tiempos = self.gtfs.resumen.get('tiempos', {})

            def horario(trip):
                info = self.gtfs.viaje(trip)
                return (info['ruta'], [sid for sid, _ in tiempos.get(trip, [])]) if info else None
            self.feed_validado = (marca, calidad_feed.validar(feed_trip_updates(marca, entidades),
                                                              self.reloj_actual().timestamp(), horario))
        return {'version': 1, 'operador': 'dbus', 'modo': self.modo, 'generado_utc': iso(ahora_utc()),
                'feed_timestamp': marca, **(self.feed_cobertura or {}), 'validacion': self.feed_validado[1]}

    def previsiones_siguientes(self, reloj, max_edad_s=600):
        """{trip: previsión} de los viajes que aún no han salido y empiezan en la próxima hora, con el retraso que
        hereden del viaje en curso del mismo coche (``viaje_anterior``). Se omiten los que ya tienen bus propio.
        Llamar con ``self.lock``."""
        if not self.cadena:
            return {}
        por_viaje, _ = self.buses_por_viaje(reloj, max_edad_s)
        salida = {}
        for v in por_viaje.values():
            rec, metros, _r, _o = self.situar(v)
            hor = self.horario(v['viaje_id'], rec) if rec and metros is not None else None
            if not hor:
                continue
            fecha = self.fecha_viaje.get(v['viaje_id']) or reloj.astimezone(ev.LOCAL).strftime('%Y%m%d')
            prevision = va.prever_siguiente(self.gtfs, self.cadena, v['viaje_id'], fecha,
                                            self.retraso_gps(v, rec, metros, hor), cabeceras=self.tabla_cabeceras())
            if not prevision or prevision[0] in por_viaje:
                continue
            trip, retraso, horario, rec_b = prevision
            if (horario[0] - reloj).total_seconds() > HORIZONTE_SIGUIENTE_S:
                continue
            info = self.gtfs.viaje(trip)
            salida[trip] = {'trip': trip, 'fecha': fecha, 'retraso_s': round(retraso), 'horario': horario,
                            'recorrido': rec_b, 'ruta': info['ruta'],
                            'linea': self.gtfs.resumen.get('rutas', {}).get(info['ruta'], {}).get('corto', info['ruta']),
                            'anterior': v['viaje_id'], 'vehiculo_id': v['vehiculo_id'], 'gps': int(v['gps'].timestamp())}
        return salida

    def buses_por_viaje(self, reloj, max_edad_s=600):
        """({trip: vehículo}, descartados). Un bus por viaje, el de GPS más reciente: cuando Dbus cambia de bus,
        el sustituido puede seguir anunciando el viaje un rato (visto el 1/12/2026) y GTFS-RT no admite repetidos."""
        por_viaje = {}
        descartados = 0
        for v in self.fusion.vehiculos.values():
            trip = v.get('viaje_id')
            if not trip or (reloj - v['gps']).total_seconds() > max_edad_s or self.aparcado(v):
                continue
            otro = por_viaje.get(trip)
            if otro is not None:
                descartados += 1
                if otro['gps'] >= v['gps']:
                    continue
            por_viaje[trip] = v
        return por_viaje, descartados

    def _hora_gtfs(self, trip):
        """Hora de salida del viaje como en el GTFS (HH:MM:SS, puede pasar de 24:00)."""
        tiempos = self.gtfs.resumen.get('tiempos', {}).get(trip)
        if not tiempos:
            return None
        s = tiempos[0][1]
        return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'

    def tabla_cabeceras(self):
        """Espera aprendida en cada cabecera (``cabeceras.json`` junto a la calibración); se relee si cambia."""
        if time.monotonic() - self.cabeceras_revisado < 60:
            return self.cabeceras
        self.cabeceras_revisado = time.monotonic()
        from operadores.dbus.backend.prediccion import cabeceras as cab
        ruta = Path(self.args.calibracion).with_name('cabeceras.json') if self.args.calibracion else None
        try:
            firma = ruta.stat().st_mtime if ruta else None
        except OSError:
            firma = None
        if firma != self.cabeceras_firma:
            self.cabeceras = cab.cargar(ruta) if firma else None
            self.cabeceras_firma = firma
            if self.cabeceras:
                print(f"{datetime.now():%H:%M:%S}  Espera en cabeceras: {len(self.cabeceras['cabeceras'])} cabeceras, "
                      f"{len(self.cabeceras['lineas'])} líneas ({self.cabeceras['generado_utc']})", flush=True)
        return self.cabeceras

    def analitica(self):
        """Panel de métricas (``/analitica``): la instantánea y las series que escribe el análisis diario junto a la
        calibración. JSON ya codificado; se rehace solo si alguno de los ficheros cambia. None si aún no hay panel."""
        if not self.args.calibracion:
            return None
        carpeta = Path(self.args.calibracion).parent
        ficheros = (carpeta / 'panel' / 'panel.json', carpeta / 'metricas_diarias.jsonl',
                    carpeta / 'panel' / 'lineas.jsonl')
        firma = []
        for f in ficheros:
            try:
                firma.append((f.stat().st_mtime, f.stat().st_size))
            except OSError:
                firma.append(None)
        firma = tuple(firma)
        if firma == self.analitica_cache[0]:
            return self.analitica_cache[1]
        cuerpo = None
        if firma[0]:
            def jsonl(ruta, ultimas):
                if not ruta.is_file():
                    return []
                filas = []
                for linea in ruta.read_text(encoding='utf-8').splitlines()[-ultimas:]:
                    try:
                        filas.append(json.loads(linea))
                    except ValueError:
                        continue                  # una línea rota no tumba el panel
                return filas
            historia = [{k: v for k, v in f.items() if k not in ('informes', 'fechas_servicio')}
                        for f in jsonl(ficheros[1], ANALITICA_DIAS)]
            cuerpo = json.dumps({'panel': json.loads(ficheros[0].read_text(encoding='utf-8')),
                                 'historia': historia, 'lineas': jsonl(ficheros[2], ANALITICA_DIAS)},
                                ensure_ascii=False).encode('utf-8')
        self.analitica_cache = (firma, cuerpo)
        return cuerpo

    def tabla_margen(self):
        """Calibración vigente; se relee si el análisis diario la ha cambiado (comprobado cada minuto)."""
        if time.monotonic() - self.margen_revisado < 60:
            return self.margen
        self.margen_revisado = time.monotonic()
        ruta = Path(self.args.calibracion) if self.args.calibracion else None
        try:
            firma = ruta.stat().st_mtime if ruta else None
        except OSError:
            firma = None
        if firma != self.margen_firma:
            self.margen = margen.cargar(ruta) if firma else None
            self.margen_firma = firma
            if self.margen:
                print(f"{datetime.now():%H:%M:%S}  Margen de confianza: calibración de {len(self.margen['fechas'])} días "
                      f"({self.margen['generado_utc']})", flush=True)
        return self.margen

    # ------------------------------------------------------------------ llegada: horario + retraso medido por GPS
    def horario(self, trip, rec):
        """Horas programadas (UTC) de cada parada del recorrido para el viaje de hoy, o None si no encajan."""
        fecha = self.fecha_viaje.get(trip) or self.reloj.astimezone(ev.LOCAL).strftime('%Y%m%d')
        clave = (trip, fecha)
        if clave not in self.horarios:
            if len(self.horarios) > 20000:
                self.horarios.clear()
            self.horarios[clave] = ev.horario_del_viaje(self.gtfs, trip, fecha, rec)
        return self.horarios[clave]

    def retraso_gps(self, v, rec, metros, hor):
        """Retraso del bus medido con su GPS (s). En cabecera no sale antes de su hora, ni antes de lo que esa
        línea suele salir tarde en esa cabecera (``cabeceras.py``)."""
        from operadores.dbus.backend.prediccion import cabeceras as cab
        retraso = (v['gps'] - ev.hora_programada_en(hor, rec, metros)).total_seconds()
        if metros <= rec.paradas[0][1] + ev.CABECERA_M:
            retraso = cab.retraso_en_cabecera(self.tabla_cabeceras(), v.get('linea'), rec.paradas[0][0], retraso)
        return retraso

    def aparcado(self, v):
        """¿El viaje que anuncia el vehículo no es el que hace? Sí si su GPS está a más de RETRASO_IMPOSIBLE_S de la
        hora programada en ese punto, con el horario de su fecha de servicio; si no encaja con el recorrido (fuera
        del trazado, en las cocheras), con el retraso que publica Dbus. Sin ninguno de los dos, no. Se recuerda por
        GPS y viaje: se pregunta en cada petición del mapa y de las fichas."""
        trip = v.get('viaje_id')
        if not trip:
            return False
        clave = (v['gps'], trip)
        if getattr(self, 'aparcados', None) is None:      # como ``retrasos``: un Motor de prueba hecho con __new__
            self.aparcados = {}
        previo = self.aparcados.get(v['vehiculo_id'])
        if previo and previo[0] == clave:
            return previo[1]
        retraso = None
        if self.gtfs.disponible and self.gtfs.viaje(trip):
            rec, metros, _r, _o = self.situar(v)
            hor = self.horario(trip, rec) if rec and metros is not None else None
            if hor:
                retraso = (v['gps'] - ev.hora_programada_en(hor, rec, metros)).total_seconds()
        if retraso is None:
            dbus = ((getattr(self, 'retrasos', None) or {}).get(trip) or {}).get('retraso_s')
            return dbus is not None and abs(dbus) > RETRASO_IMPOSIBLE_S      # el de Dbus cambia: no se recuerda
        if len(self.aparcados) > 5000:
            self.aparcados.clear()
        self.aparcados[v['vehiculo_id']] = (clave, abs(retraso) > RETRASO_IMPOSIBLE_S)
        return self.aparcados[v['vehiculo_id']][1]

    def llegada_gps(self, v, rec, metros, stop_id):
        """(hora_llegada_utc, retraso_s) a ``stop_id`` según el retraso medido por GPS, o (None, None)."""
        hor = self.horario(v['viaje_id'], rec)
        if not hor:
            return None, None
        idx = next((k for k, (s, d) in enumerate(rec.paradas) if s == stop_id and d > metros - 40), None)
        if idx is None:
            return None, None
        retraso = self.retraso_gps(v, rec, metros, hor)
        return hor[idx] + timedelta(seconds=retraso), retraso

    # ------------------------------------------------------------------ reproducción
    def _cargar_reproduccion(self, carpeta):
        sesion = {}
        if (carpeta / 'sesion.json').exists():
            sesion = json.loads((carpeta / 'sesion.json').read_text(encoding='utf-8'))
        self.ciclos = defaultdict(lambda: {'consultas': {}, 'posiciones': defaultdict(list)})
        with (carpeta / 'consultas.csv').open(encoding='utf-8-sig', newline='') as f:
            for q in csv.DictReader(f):
                self.ciclos[int(q['ciclo'])]['consultas'][q['fuente']] = q
        with (carpeta / 'posiciones.csv').open(encoding='utf-8-sig', newline='') as f:
            for p in csv.DictReader(f):
                self.ciclos[int(p['ciclo'])]['posiciones'][p['fuente']].append({
                    'linea': p['linea'], 'vehiculo_id': p['vehiculo_id'], 'viaje_id': p['viaje_id'],
                    'sentido': p.get('sentido') or None, 'parada_ref': p.get('parada_ref') or None,
                    'gps': _t(p.get('gps_utc')), 'latitud': _f(p.get('latitud')), 'longitud': _f(p.get('longitud'))})
        self.orden_ciclos = sorted(self.ciclos)
        self.rondas_total = len(self.orden_ciclos)
        sintetica = bool(sesion.get('muestra_sintetica')) or 'muestra' in carpeta.name.lower()
        self.modo = 'muestra' if sintetica else 'reproduccion'
        self.etiqueta = (f'MUESTRA SINTÉTICA de prueba ({carpeta.name}) — no son datos reales' if sintetica
                         else f'Reproducción de la captura {carpeta.name} (no son datos actuales)')
        self.ritmo = float(self.args.ritmo)

    def _paso_reproduccion(self, indice):
        ciclo = self.ciclos[self.orden_ciclos[indice]]
        if indice == 0:
            self.fusion = Fusion()
            self.dibujos.clear()              # el reloj vuelve atrás: los dibujos de la vuelta anterior no valen
            self.respuestas.clear()
            self.fuentes = {f: EstadoFuente(f) for f in FUENTES}
        for fuente, q in ciclo['consultas'].items():
            est = self.fuentes.setdefault(fuente, EstadoFuente(fuente))
            recepcion = _t(q.get('recepcion_utc')) or self.reloj
            est.consultas += 1
            est.ultimo_intento = recepcion
            if q.get('estado') == 'ok':
                regs = ciclo['posiciones'].get(fuente, [])
                self._aplicar(est, regs, recepcion, q.get('last_modified'))
            else:
                est.errores_consecutivos += 1
                est.ultimo_error = q.get('error') or 'error'
            self.reloj = max(self.reloj if indice else recepcion, recepcion)
        self.reloj_marca = time.monotonic()
        self.ronda = indice + 1

    # ------------------------------------------------------------------ vivo
    def _consultar_fuente(self, fuente):
        try:
            info, cab, regs = consultar(fuente, FUENTES[fuente], timeout=10)      # toda la flota: se guarda en el histórico
            info['hora_feed'] = cab.get('hora_feed')
            return fuente, info, regs, None
        except ErrorFuente as exc:
            return fuente, (exc.args[1] if len(exc.args) > 1 else {}), [], exc.args[0]

    def _consultar_retrasos(self):
        try:
            info = descargar(URL_TRIP_UPDATES, timeout=10)
            return info, read_trip_updates(info['cuerpo']), None
        except ErrorFuente as exc:
            return {}, None, exc.args[0]
        except (ValueError, TypeError) as exc:
            return {}, None, f'{type(exc).__name__}: {exc}'

    def _registrar(self, resultados, info_r, retrasos, error_r):
        """Guarda en el histórico todo lo recibido (toda la flota). Nunca interrumpe el mapa."""
        if not self.almacen:
            return
        try:
            for fuente, info, regs, error in resultados:
                rec = iso(info.get('recepcion') or ahora_utc())
                nuevas = None
                if not error:
                    filas = [(r['vehiculo_id'], iso(r['gps']), rec, r['linea'], r['viaje_id'], r['parada_ref'],
                              r['latitud'], r['longitud'], r['velocidad'], r['ocupacion'], info.get('last_modified'))
                             for r in regs if r['vehiculo_id'] and r['gps']]
                    nuevas = self.almacen.guardar_posiciones(fuente, filas)
                dur = None
                if info.get('recepcion') and info.get('solicitud'):
                    dur = int((info['recepcion'] - info['solicitud']).total_seconds() * 1000)
                self.almacen.guardar_consulta(rec, fuente, 'error' if error else 'ok', info.get('http'), dur,
                                              info.get('bytes'), info.get('sha256'), info.get('last_modified'),
                                              iso(info.get('hora_feed')) or None, len(regs), nuevas, error)
            rec = iso(info_r.get('recepcion') or ahora_utc())
            if retrasos is not None:
                self.almacen.guardar_retrasos(rec, retrasos)
            self.almacen.guardar_consulta(rec, 'TripUpdates', 'error' if retrasos is None else 'ok',
                                          info_r.get('http'), None, info_r.get('bytes'), info_r.get('sha256'),
                                          info_r.get('last_modified'), None,
                                          len(retrasos) if retrasos is not None else None, None, error_r)
        except Exception as exc:   # noqa: BLE001 - el histórico no debe tumbar el servicio
            print(f'{datetime.now():%H:%M:%S}  Histórico: error al guardar: {type(exc).__name__}: {exc}', flush=True)

    def _paso_vivo(self, pool):
        futuro_retrasos = pool.submit(self._consultar_retrasos)
        resultados = list(pool.map(self._consultar_fuente, FUENTES))
        info_r, retrasos, error_r = futuro_retrasos.result()
        self._registrar(resultados, info_r, retrasos, error_r)
        evaluaciones, predicciones = [], []
        with self.lock:
            self.previsiones.consultas += 1
            if retrasos is None:
                self.previsiones.errores_consecutivos += 1
                self.previsiones.ultimo_error = error_r
            else:
                self.retrasos = retrasos
                self.previsiones.correctas += 1
                self.previsiones.errores_consecutivos = 0
                self.previsiones.ultima_ok = info_r.get('recepcion')
                self.previsiones.last_modified = info_r.get('last_modified')
            for fuente, info, regs, error in resultados:
                est = self.fuentes[fuente]
                est.consultas += 1
                est.ultimo_intento = info.get('recepcion') or ahora_utc()
                if error:
                    est.errores_consecutivos += 1
                    est.ultimo_error = error
                    print(f'{datetime.now():%H:%M:%S}  {fuente:<7} Error: {error}', flush=True)
                else:
                    regs = [r for r in regs if r['linea'] in self.lineas]
                    self._aplicar(est, regs, info['recepcion'], info.get('last_modified'))
                    self.ultima_ronda_ok = ahora_utc()
            self.fusion.olvidar(ahora_utc(), OLVIDAR_S)
            self.reloj = ahora_utc()
            self.reloj_marca = time.monotonic()
            self.ronda += 1
            evaluaciones, predicciones = self._evaluar_y_predecir()
        if self.almacen:
            try:
                self.almacen.guardar_evaluaciones(evaluaciones)
                self.almacen.guardar_predicciones(predicciones)
            except Exception as exc:   # noqa: BLE001
                print(f'Histórico: error al guardar predicciones: {exc}', flush=True)

    # ------------------------------------------------------------------ predicción
    def hora_programada(self, trip_id, stop_id, ref_local):
        """Instante programado (con zona) del viaje en la parada, en el día de servicio más cercano a ref."""
        sec = self.gtfs.tiempo_en_parada(trip_id, stop_id)
        if sec is None:
            return None
        base = ref_local.replace(hour=0, minute=0, second=0, microsecond=0)
        candidatos = [base + timedelta(days=d, seconds=sec) for d in (-1, 0)]
        return min(candidatos, key=lambda t: abs((t - ref_local).total_seconds()))

    def _evaluar_y_predecir(self):
        """Con cada posición GPS nueva: (1) mide cuánto se equivocó la estimación anterior y (2) guarda
        la predicción de llegada a las próximas paradas (modelo propio, Dbus y horario)."""
        evaluaciones, predicciones = [], []
        ahora = iso(self.reloj)
        for vid, v in self.fusion.vehiculos.items():
            try:
                base = self.bases.get(vid)
                if base and base['gps'] == v['gps']:
                    continue
                info = self.gtfs.viaje(v['viaje_id']) if self.gtfs.disponible else None
                rec, metros, _r, _o = self.situar(v)
                if not (info and rec and metros is not None):
                    self.bases[vid] = {'gps': v['gps'], 'viaje': v['viaje_id'], 'metros': None}
                    continue
                shape = info['shape']
                factor = self.factor(vid, v['viaje_id'])
                if base and base['viaje'] == v['viaje_id'] and base['metros'] is not None:
                    dt = (v['gps'] - base['gps']).total_seconds()
                    if 0 < dt <= 900:
                        t_base = base['gps'].astimezone()
                        est, fuente = self.predictor.avanzar(shape, rec, base['metros'], t_base, dt, factor)
                        real = metros - base['metros']
                        metodo_ev = fuente if abs(factor - 1) < 0.01 else f'{fuente} ×{factor:.2f}'
                        evaluaciones.append((vid, iso(v['gps']), v['viaje_id'], v['linea'], dt, round(metros - est, 1),
                                             round(real, 1), round(est - base['metros'], 1), metodo_ev))
                        self.evaluaciones.append((abs(metros - est), abs(real), dt, fuente))
                        factor = self._actualizar_ritmo(vid, v['viaje_id'], shape, rec, base['metros'], metros, t_base, dt)
                self.bases[vid] = {'gps': v['gps'], 'viaje': v['viaje_id'], 'metros': metros}
                gps_local = v['gps'].astimezone()
                retraso = (self.retrasos.get(v['viaje_id']) or {}).get('retraso_s')
                for sid, d in [x for x in rec.paradas if x[1] > metros + 5][:PARADAS_PREDICCION]:
                    eta_s, metodo = self.eta_bus(v, info, rec, metros, d, factor)
                    prog = self.hora_programada(v['viaje_id'], sid, gps_local)
                    dbus = prog + timedelta(seconds=retraso) if prog is not None and retraso is not None else None
                    predicciones.append((ahora, vid, v['viaje_id'], v['linea'], sid, iso(v['gps']), round(d - metros, 1),
                                         iso(v['gps'] + timedelta(seconds=eta_s)), iso(dbus) or None,
                                         iso(prog) or None, metodo))
            except Exception as exc:   # noqa: BLE001 - un vehículo roto no deja sin evaluar a los demás
                self._fallo_de_vehiculo(vid, exc)
        for vid in [k for k in self.bases if k not in self.fusion.vehiculos]:
            del self.bases[vid]
            self.ritmos.pop(vid, None)
        return evaluaciones, predicciones

    def _fallo_de_vehiculo(self, vid, exc):
        tipo = type(exc).__name__
        self.fallos_vehiculo += 1
        if tipo != self.ultimo_fallo_vehiculo_tipo:      # traza completa solo al cambiar de error
            self.ultimo_fallo_vehiculo_tipo = tipo
            print(f'{datetime.now():%H:%M:%S}  Evaluación del vehículo {vid} fallida ({tipo})', flush=True)
            traceback.print_exception(exc)
        elif self.fallos_vehiculo % RESUMEN_FALLOS == 0:
            print(f'{datetime.now():%H:%M:%S}  Evaluación de vehículos: {self.fallos_vehiculo} fallos ({tipo})',
                  flush=True)

    # ------------------------------------------------------------------ tráfico actual y cabecera
    def factor(self, vid, viaje):
        r = self.ritmos.get(vid)
        return r['factor'] if r and r['viaje'] == viaje else 1.0

    def _actualizar_ritmo(self, vid, viaje, shape, rec, m0, m1, t0, dt):
        """El bus como sensor de tráfico: compara el tiempo real que tardó en avanzar con lo que esperaba el
        modelo y suaviza el resultado (media móvil exponencial)."""
        anterior = self.factor(vid, viaje)
        avance = m1 - m0
        en_cabecera = rec.paradas and m0 <= rec.paradas[0][1] + 80
        if avance > 30:
            esperado, _ = self.predictor.eta(shape, rec, m0, t0, m1)
            if esperado < 20:
                return anterior
            nuevo = max(FACTOR_MIN, min(FACTOR_MAX, dt / esperado))
        elif not en_cabecera and dt >= 90:
            nuevo = FACTOR_MAX                     # parado en ruta: atasco, incidencia o parada muy larga
        else:
            return anterior
        factor = round(0.5 * anterior + 0.5 * nuevo, 3)
        self.ritmos[vid] = {'viaje': viaje, 'factor': factor}
        return factor

    def salida_programada(self, info_viaje, trip_id, rec, ref_local):
        """Hora de salida programada si el bus está aún en la cabecera; si no, None."""
        if not rec.paradas:
            return None
        return self.hora_programada(trip_id, rec.paradas[0][0], ref_local)

    def eta_bus(self, v, info, rec, metros, destino_m, factor):
        """Segundos desde la hora GPS hasta llegar a ``destino_m``, contando la espera en cabecera."""
        gps_local = v['gps'].astimezone()
        espera = 0.0
        if rec.paradas and metros <= rec.paradas[0][1] + 80:
            salida = self.salida_programada(info, v['viaje_id'], rec, gps_local)
            if salida and salida > gps_local:
                espera = (salida - gps_local).total_seconds()
        eta_s, metodo = self.predictor.eta(info['shape'], rec, metros, gps_local + timedelta(seconds=espera),
                                           destino_m, factor)
        return espera + eta_s, metodo

    def estado_prediccion(self):
        ev = list(self.evaluaciones)
        res = {'modelo': self.predictor.info(), 'evaluadas': len(ev)}
        if ev:
            em = sorted(e[0] for e in ev)
            eq = sorted(e[1] for e in ev)
            res.update(error_mediano_estimacion_m=round(em[len(em) // 2]),
                       error_mediano_sin_estimar_m=round(eq[len(eq) // 2]),
                       horizonte_mediano_s=round(sorted(e[2] for e in ev)[len(ev) // 2]))
        return res

    def _entrenar_postgres(self):
        """Modelo de tramos con el histórico de PostgreSQL. En simulación excluye el día simulado (sin trampas)."""
        from operadores.dbus.backend.historico import postgres as pg
        inicio = time.monotonic()
        ahora = ahora_utc()
        with pg.conectar() as con:
            viajes = pg.cargar_viajes(con, ahora - timedelta(days=int(self.args.dias_modelo)), ahora)
        if self.sim:
            excluir = self.sim.inicio.astimezone(ev.LOCAL).strftime('%Y%m%d')
            viajes = {c: v for c, v in viajes.items() if v['fecha'] != excluir}
        pasos = hist.calcular_pasos(self.gtfs, viajes)
        modelo = hist.modelo_desde_pasos(self.gtfs, viajes, pasos, dias=int(self.args.dias_modelo))
        with self.lock:
            self.predictor = Predictor(self.gtfs, modelo)
        print(f'{datetime.now():%H:%M:%S}  Modelo de tramos (PostgreSQL): {modelo["viajes"]} viajes, '
              f'{modelo["pasos"]} pasos ({time.monotonic() - inicio:.0f} s)', flush=True)

    def bucle_mantenimiento(self):
        """Reentrena el modelo de tramos y refresca el GTFS estático periódicamente (en segundo plano)."""
        if self.origen:
            espera = 5
            while not self.parar.wait(espera):
                try:
                    self._entrenar_postgres()
                except Exception as exc:   # noqa: BLE001
                    print(f'Mantenimiento: {type(exc).__name__}: {exc}', flush=True)
                espera = max(1.0, float(self.args.reentrenar_horas)) * 3600
                if self.sim:
                    return                      # la simulación no cambia: basta con un modelo
            return
        if not self.almacen:
            return
        while not self.parar.wait(60):
            try:
                # mientras el modelo tenga pocos datos, se recalcula cada hora; después, según --reentrenar-horas
                pocos = (self.predictor.modelo or {}).get('pasos', 0) < 2000
                horas = 1.0 if pocos else max(1.0, float(self.args.reentrenar_horas))
                ultimo = self.almacen.meta('modelo_generado_epoch')
                if ultimo and time.time() - float(ultimo) < horas * 3600:
                    continue
                self.almacen.meta('modelo_generado_epoch', time.time())
                nuevo = cargar_gtfs(DATOS, lineas=self.lineas)
                if nuevo.disponible and nuevo.resumen.get('feed_info') != self.gtfs.resumen.get('feed_info'):
                    print(f'GTFS estático actualizado: {nuevo.resumen.get("feed_info", {}).get("feed_version")}', flush=True)
                    with self.lock:
                        self.gtfs = nuevo
                        self.cadena = va.Cadena(nuevo)
                        self.geojson = nuevo.geojson_lineas(self.lineas)
                        self.catalogo = catalogo_lineas(nuevo, self.lineas)
                inicio = time.monotonic()
                con = self.almacen.lector()
                try:
                    modelo, _pasos = hist.construir(con, self.gtfs, dias=int(self.args.dias_modelo))
                finally:
                    con.close()
                if modelo['pasos']:
                    hist.guardar_modelo(modelo, self.ruta_modelo)
                    with self.lock:
                        self.predictor = Predictor(self.gtfs, modelo)
                print(f'{datetime.now():%H:%M:%S}  Modelo de tramos: {modelo["viajes"]} viajes, {modelo["pasos"]} pasos '
                      f'({time.monotonic() - inicio:.0f} s)', flush=True)
            except Exception as exc:   # noqa: BLE001
                print(f'Mantenimiento: {type(exc).__name__}: {exc}', flush=True)

    def _aplicar(self, est, regs, recepcion, last_modified):
        resultado = self.fusion.aplicar(est.nombre, regs, recepcion)   # si falla, no se da la fuente por buena
        est.correctas += 1
        est.errores_consecutivos = 0
        est.ultima_ok = recepcion
        est.last_modified = last_modified
        est.por_linea = {l: sum(1 for r in regs if r['linea'] == l) for l in self.lineas}
        est.ultimo_resultado = resultado

    def _ronda_protegida(self, paso):
        """Ejecuta una ronda sin que un fallo inesperado mate el hilo: se registra con traza, se cuenta
        (visible en /salud, sin detalles internos) y el siguiente ciclo corre igual."""
        try:
            paso()
        except Exception as exc:   # noqa: BLE001 - el hilo no debe morir; el fallo queda registrado y contado
            tipo = type(exc).__name__
            with self.lock:
                nuevo = self.fallos_bucle_seguidos == 0 or tipo != self.ultimo_fallo_bucle_tipo
                self.fallos_bucle += 1
                self.fallos_bucle_seguidos += 1
                seguidos = self.fallos_bucle_seguidos
                self.ultimo_fallo_bucle = ahora_utc()
                self.ultimo_fallo_bucle_tipo = tipo
            hora = f'{datetime.now():%H:%M:%S}'
            if nuevo:     # traza completa al empezar la racha o al cambiar de error; después, una línea
                print(f'{hora}  Ronda fallida ({tipo}); se reintenta en el siguiente ciclo', flush=True)
                traceback.print_exc()
            elif seguidos % RESUMEN_FALLOS == 0:
                print(f'{hora}  Ronda fallida: {seguidos} fallos seguidos ({tipo})', flush=True)
        else:
            with self.lock:
                self.fallos_bucle_seguidos = 0

    def bucle(self):
        if self.sim:
            while not self.parar.is_set():
                with self.lock:
                    self._paso_simulacion()
                self.parar.wait(0.5)
            return
        if self.origen:
            ultimo_paso = None
            while not self.parar.is_set():
                if (ultimo_paso is None or time.monotonic() - ultimo_paso >= self.args.intervalo
                        or self._hay_lote_nuevo()):
                    ultimo_paso = time.monotonic()
                    self._ronda_protegida(self._paso_postgres)
                self.parar.wait(MIRAR_LOTE_S)
            return
        if self.modo == 'vivo':
            with ThreadPoolExecutor(max_workers=len(FUENTES) + 1) as pool:
                while not self.parar.is_set():
                    inicio = time.monotonic()
                    self._paso_vivo(pool)
                    self.parar.wait(max(1.0, self.args.intervalo - (time.monotonic() - inicio)))
        else:
            indice = 0
            while not self.parar.is_set():
                with self.lock:
                    self._paso_reproduccion(indice)
                indice = (indice + 1) % len(self.orden_ciclos)
                self.parar.wait(max(0.2, self.args.intervalo / self.ritmo))

    # ------------------------------------------------------------------ API
    def reloj_actual(self):
        return self.reloj + timedelta(seconds=(time.monotonic() - self.reloj_marca) * self.ritmo)

    def situar(self, v):
        """Posición del vehículo sobre el recorrido de su viaje: (recorrido, metros, rumbo, origen)."""
        viaje = self.gtfs.viaje(v['viaje_id']) if self.gtfs.disponible else None
        rec = self.gtfs.recorrido_de_viaje(v['viaje_id']) if viaje and viaje['shape'] else None
        if rec:
            metros, rumbo, dist = rec.situar(v['lat'], v['lon'], v['parada_ref'])
            if dist <= MAX_DIST_TRAZADO_M:
                return rec, metros, round(rumbo), 'recorrido'
        pts = list(v['rastro'])
        if len(pts) >= 2 and haversine_m(pts[-2][1], pts[-2][2], pts[-1][1], pts[-1][2]) > 15:
            return rec, None, round(rumbo_entre(pts[-2][1], pts[-2][2], pts[-1][1], pts[-1][2])), 'movimiento'
        return rec, None, None, None

    def estimacion(self, v, viaje, rec, metros, reloj):
        """Dónde dibujar el bus ahora. Medido con ``evaluar-posicion`` (27–30/11): partiendo de la hora GPS (que llega
        ~1:46 tarde) y sin retroceder nunca, el error mediano es de 144 m, frente a 630 m dejándolo quieto y 410 m
        avanzando solo desde la recepción.

        - Avanza con los tiempos de tramo desde la hora del GPS (recupera el retraso de publicación).
        - No pasa de MAX_PARADAS_ADELANTE paradas por delante del GPS ni sigue avanzando pasados RETENER_TRAS_S
          desde que se recibió; en cabecera espera a su hora de salida.
        - Nunca retrocede: si el GPS nuevo queda por detrás de lo ya dibujado, el bus espera ahí hasta que la
          estimación lo alcanza.
        - Con ``--plan-dibujo`` (#326), la posición sale del dibujo en marcha de cada GPS (``_dibujo``) y se guarda
          el plan de los próximos segundos que sirve ``via.plan``.
        """
        if not (rec and metros is not None and viaje):
            return None
        vid = v['vehiculo_id']
        recibido = v.get('recepcion') or v['gps']
        desde = v['gps'] if self.args.estimacion_desde == 'gps' else recibido
        if (reloj - v['gps']).total_seconds() > MAX_ESTIMACION_S:
            self.mostrado.pop(vid, None)
            if getattr(self.args, 'plan_dibujo', False):
                self.dibujos.pop(vid, None)
            return None
        retenida = (reloj - recibido).total_seconds() > RETENER_TRAS_S
        hasta = min(reloj, recibido + timedelta(seconds=RETENER_TRAS_S))
        transcurrido = (hasta - desde).total_seconds()
        inicio = desde.astimezone()
        espera_cabecera = False
        if rec.paradas and metros <= rec.paradas[0][1] + 80:
            salida = self.salida_programada(viaje, v['viaje_id'], rec, inicio)
            if salida and salida > inicio:
                espera_cabecera = True
                transcurrido -= (salida - inicio).total_seconds()
                inicio = salida
        delante = [d for _, d in rec.paradas if d > metros + 5]
        limite = delante[MAX_PARADAS_ADELANTE - 1] if len(delante) >= MAX_PARADAS_ADELANTE else rec.largo
        # Sin el ritmo del bus: en el experimento del 7/12/2026 (22.134 viajes) empeoraba la posición (153 m de
        # error mediano frente a 135 m). El ritmo sigue en las llegadas (eta_bus)
        factor = 1.0 if not AJUSTAR_POSICION_POR_RITMO else self.factor(vid, v['viaje_id'])
        est, fuente = metros, None
        con_plan = getattr(self.args, 'plan_dibujo', False)
        if con_plan:
            # Dibujo en marcha (#326): una curva por GPS que el navegador sigue por tiempo con ``via.plan``
            dibujo = self._dibujo(vid, v['viaje_id'], viaje['shape'], rec, metros, inicio, recibido,
                                  limite, v['gps'], reloj)
            est = dibujo.posicion(reloj)
            fuente = dibujo.curva.fuentes[0] if dibujo.curva.fuentes else None
        elif transcurrido > 0:
            est, fuente = self.predictor.avanzar(viaje['shape'], rec, metros, inicio, transcurrido, factor, limite)
        previo = self.mostrado.get(vid)
        esperando = False
        if previo and previo['viaje'] == v['viaje_id'] and previo['metros'] > est:
            est, esperando = previo['metros'], True          # nunca hacia atrás
        self.mostrado[vid] = {'viaje': v['viaje_id'], 'metros': est}
        if con_plan:
            self.dibujos[vid]['plan'] = (v['viaje_id'], self._plan(dibujo, reloj, est))
        if est - metros <= 15:
            return None
        la, lo = rec.punto_en(est)
        _m, rumbo, _d = rec.situar(la, lo)
        return {'lat': la, 'lon': lo, 'avance_m': round(est - metros), 'segundos': round((reloj - recibido).total_seconds()),
                'fuente': fuente, 'factor': round(factor, 2), 'retenida': retenida, 'esperando': esperando,
                'tope_paradas': est >= limite - 1, 'espera_cabecera': espera_cabecera, 'rumbo': round(rumbo),
                'desde': self.args.estimacion_desde,
                'tramo': [[round(a, 6), round(b, 6)] for a, b in
                          (rec.punto_en(metros + k * (est - metros) / 6) for k in range(7))]}

    def _dibujo(self, vid, viaje_id, shape, rec, metros, salida, recibido, limite, gps, reloj):
        """Dibujo del bus desde su último GPS (``Predictor.dibujo`` en marcha). Se hace una vez por GPS y se guarda:
        las peticiones siguientes con el mismo GPS lo reutilizan, así el plan de cada una continúa el de la anterior.

        Un GPS nuevo del mismo viaje arranca **cuando el servidor lo ve** (``visto``: la primera petición que lo
        encuentra, hasta ``--intervalo`` s después de recibirlo), no cuando se recibió: entre medias el navegador ha
        seguido el plan anterior. ``base`` = lo que se dibujaba en ``visto`` (el dibujo anterior en ese instante, y
        nunca menos que lo ya servido), y el dibujo nuevo se hace como si el GPS se hubiera recibido en ``visto``,
        con la retención contada aún desde la recepción real (``RETENER_TRAS_S − (visto − recibido)``). Así el plan
        nuevo empieza en ``max(estimación, base)`` y no queda por detrás de lo que el navegador ya ha avanzado."""
        clave = (viaje_id, gps, round(metros, 1), salida, recibido, limite)
        previo = self.dibujos.get(vid)
        if previo and previo['clave'] == clave:
            self.dibujos.move_to_end(vid)
            previo['ultimo'] = reloj
            return previo['dibujo']
        ajustes = self._ajustes_v2()
        if ajustes is not None:
            dibujo = self._dibujo_v2(ajustes, vid, previo, viaje_id, shape, rec, metros, salida, recibido, limite, reloj)
            return self._guardar_dibujo(vid, clave, dibujo, rec, reloj)
        bases = []
        if previo and previo['clave'][0] == viaje_id and previo['clave'][4] < recibido:
            bases.append(previo['dibujo'].posicion(max(recibido, reloj)))
        servido = self.mostrado.get(vid)
        if servido and servido['viaje'] == viaje_id and bases:
            bases.append(servido['metros'])
        if bases:
            visto = max(recibido, reloj)
            retener = max(0.0, RETENER_TRAS_S - (visto - recibido).total_seconds())
            dibujo = self.predictor.dibujo(shape, rec, metros, salida, visto, retener, limite, max(bases), marcha=True)
        else:
            dibujo = self.predictor.dibujo(shape, rec, metros, salida, recibido, RETENER_TRAS_S, limite, None,
                                           marcha=True)
        return self._guardar_dibujo(vid, clave, dibujo, rec, reloj)

    def _guardar_dibujo(self, vid, clave, dibujo, rec, reloj):
        """Guarda el dibujo del vehículo con su recorrido (para encadenar el viaje siguiente, #358) y la última vez
        que se usó; como mucho MAX_DIBUJOS (se van los menos usados)."""
        self.dibujos[vid] = {'clave': clave, 'dibujo': dibujo, 'plan': None, 'rec': rec, 'ultimo': reloj}
        self.dibujos.move_to_end(vid)
        while len(self.dibujos) > MAX_DIBUJOS:
            self.dibujos.popitem(last=False)
        return dibujo

    def _ajustes_v2(self):
        """``AjustesMarcha`` de la variante de ``MAPA_PLAN_V2`` (#358), o None (apagada o sin plan)."""
        nombre = getattr(self.args, 'plan_v2', None)
        if not nombre or not getattr(self.args, 'plan_dibujo', False):
            return None
        return pm.VARIANTES_P3[nombre]

    def _dibujo_v2(self, ajustes, vid, previo, viaje_id, shape, rec, metros, salida, recibido, limite, reloj):
        """Dibujo con los retoques de #358 (interfaz de la nota de relevo de #365):

        - GPS nuevo del mismo viaje: como siempre (anclado a ``visto``), y además ``espera_desde`` = desde cuándo el
          dibujo anterior tenía al bus quieto en ``visto``, para que el tope de espera en semáforo cuente desde ahí.
        - Primer GPS de otro viaje del mismo vehículo dibujado hace ≤ HUECO_ENCADENAR_S: si el punto donde se
          dibujaba está a ≤ 150 m del trazado nuevo (``arranque_encadenado``), el bus sale de allí en ``visto``.
        - Si no, el dibujo de cada GPS con los ajustes y nada más."""
        visto = max(recibido, reloj)
        mismo = previo is not None and previo['clave'][0] == viaje_id
        if mismo and previo['clave'][4] < recibido:
            bases = [previo['dibujo'].posicion(visto)]
            servido = self.mostrado.get(vid)
            if servido and servido['viaje'] == viaje_id:
                bases.append(servido['metros'])
            retener = max(0.0, RETENER_TRAS_S - (visto - recibido).total_seconds())
            espera = previo['dibujo'].quieto_desde(visto)
            return self.predictor.dibujo(shape, rec, metros, salida, visto, retener, limite, max(bases), marcha=True,
                                         ajustes=ajustes, espera_desde=espera)
        arranque = None
        if (previo is not None and not mismo and previo.get('rec') is not None
                and 0 <= (visto - previo['ultimo']).total_seconds() <= HUECO_ENCADENAR_S):
            la, lo = previo['rec'].punto_en(previo['dibujo'].posicion(visto))
            m = pm.arranque_encadenado(rec, la, lo)
            if m is not None:
                arranque = (m, visto)
        return self.predictor.dibujo(shape, rec, metros, salida, recibido, RETENER_TRAS_S, limite, None, marcha=True,
                                     ajustes=ajustes, arranque=arranque)

    @staticmethod
    def _plan(dibujo, reloj, m):
        """``via.plan``: metros cada PLAN_PASO_S segundos desde ``reloj`` hasta PLAN_HORIZONTE_S, empezando en ``m``
        (lo que se sirve como ``via.m``) y sin bajar nunca de él."""
        plan = dibujo.plan(reloj, PLAN_HORIZONTE_S, PLAN_PASO_S)
        primero = round(m, 1)
        return {'paso_s': plan['paso_s'], 'metros': [primero] + [max(primero, x) for x in plan['metros'][1:]]}

    def _olvidar_dibujos(self):
        """Quita los dibujos de los vehículos que ya no están (la fusión los olvida a los OLVIDAR_S)."""
        for vid in [k for k in self.dibujos if k not in self.fusion.vehiculos]:
            del self.dibujos[vid]

    def datos(self, linea=None):
        with self.lock:
            reloj = self.reloj_actual()
            con_plan = getattr(self.args, 'plan_dibujo', False)
            if con_plan:
                guardada = self._respuesta_guardada(linea, reloj)
                if guardada is not None:
                    return guardada
                self._olvidar_dibujos()
            vehiculos = []
            for v in self.fusion.vehiculos.values():
                if (linea and v['linea'] != linea) or self.aparcado(v):
                    continue
                viaje = self.gtfs.viaje(v['viaje_id']) if self.gtfs.disponible else None
                parada = self.gtfs.parada(v['parada_ref']) if self.gtfs.disponible and v['parada_ref'] else None
                rec, metros, rumbo, rumbo_origen = self.situar(v)
                retraso = self.retrasos.get(v['viaje_id'] or '', {}).get('retraso_s')
                estimado = self.estimacion(v, viaje, rec, metros, reloj)
                retraso_gps = None
                if viaje and rec and metros is not None:
                    hor = self.horario(v['viaje_id'], rec)
                    if hor:
                        retraso_gps = round(self.retraso_gps(v, rec, metros, hor))
                vehiculos.append({
                    'id': v['vehiculo_id'], 'linea': v['linea'], 'viaje_id': v['viaje_id'],
                    'gps_utc': iso(v['gps']), 'lat': v['lat'], 'lon': v['lon'],
                    'edad_s': round((reloj - v['gps']).total_seconds(), 1),
                    'fuentes': sorted(v['fuentes']), 'fuente_primera': v['fuente_primera'],
                    'destino': viaje['destino'] if viaje else None,
                    'sentido': viaje['sentido'] if viaje else v['sentido_rt'],
                    'sentido_origen': 'GTFS estático' if viaje else ('tiempo real' if v['sentido_rt'] else None),
                    'rumbo': rumbo, 'rumbo_origen': rumbo_origen, 'retraso_s': retraso, 'estimado': estimado,
                    'retraso_gps_s': retraso_gps,
                    # Posición sobre el recorrido: el navegador mueve el bus a lo largo de su trazado (sin cortar curvas)
                    'via': self._via(v, viaje, metros, con_plan) if viaje and rec and metros is not None else None,
                    'ritmo': round(self.factor(v['vehiculo_id'], v['viaje_id']), 2),
                    'parada': {'id': v['parada_ref'], 'nombre': parada['nombre'] if parada else None}
                    if v['parada_ref'] else None,
                    'rastro': [[la, lo] for _, la, lo in v['rastro']],
                    'avance_m': v.get('ultimo_avance_m'),
                    'vista_utc': {f: iso(t) for f, t in v['vista'].items()},
                })
            vehiculos.sort(key=lambda x: (x['linea'] or '', x['id']))
            fuentes = {f: e.json() for f, e in self.fuentes.items()}
            if self.modo == 'vivo':
                fuentes['Previsiones'] = self.previsiones.json()
            respuesta = {'reloj_utc': iso(reloj), 'ritmo': self.ritmo, 'modo': self.modo, 'etiqueta': self.etiqueta,
                    'ronda': self.ronda, 'rondas_total': self.rondas_total, 'umbral_antiguo_s': self.args.umbral,
                    'intervalo_s': self.args.intervalo, 'lineas': list(self.lineas),
                    'fuentes': fuentes,
                    'fusion': dict(self.fusion.contadores),
                    'discrepancias': [dict(d, gps=iso(d['gps'])) for d in list(self.fusion.discrepancias)[-10:]],
                    'gtfs': {'disponible': self.gtfs.disponible, 'mensaje': self.gtfs.mensaje,
                             'version': self.gtfs.resumen.get('feed_info', {}).get('feed_version')},
                    'prediccion': self.estado_prediccion(),
                    'simulacion': {'inicio_utc': iso(self.sim.inicio), 'fin_utc': iso(self.sim.fin),
                                   'vuelta': self.vuelta, 'marcador': self.marcador.json()} if self.sim else None,
                    'vehiculos': vehiculos}
            if con_plan:
                respuesta['plan'] = {'version': PLAN_VERSION, 'paso_s': PLAN_PASO_S, 'horizonte_s': PLAN_HORIZONTE_S,
                                     'edad_s': 0.0}
                self.respuestas[linea] = (time.monotonic(), reloj, self.ronda, respuesta)
            return respuesta

    def _respuesta_guardada(self, linea, reloj):
        """La respuesta de ``datos()`` calculada hace menos de GUARDAR_RESPUESTA_S (reloj de la máquina), de la misma
        ronda y sin que el reloj haya vuelto atrás, con ``plan.edad_s`` = segundos de reloj desde que se calculó: el
        navegador pone el segundo ``edad_s`` del plan en el instante en que la recibe. Cuesta una copia de la raíz;
        sin esto cada petición recalcula 31 posiciones por bus dentro del candado. La respuesta guardada no se
        modifica nunca (se sirve a la vez a varios hilos)."""
        guardada = self.respuestas.get(linea)
        if not guardada:
            return None
        instante, reloj_calculo, ronda, respuesta = guardada
        edad = (reloj - reloj_calculo).total_seconds()
        if time.monotonic() - instante >= GUARDAR_RESPUESTA_S or ronda != self.ronda or edad < 0:
            return None
        return dict(respuesta, plan=dict(respuesta['plan'], edad_s=round(round(edad / PASO_EDAD_S) * PASO_EDAD_S, 2)))

    def _via(self, v, viaje, metros, con_plan):
        """Posición sobre el recorrido: el navegador mueve el bus a lo largo de su trazado (sin cortar curvas)."""
        vid = v['vehiculo_id']
        mostrado = self.mostrado.get(vid, {})
        via = {'shape': viaje['shape'], 'm_gps': round(metros, 1),
               'm': round(mostrado['metros'] if mostrado.get('viaje') == v['viaje_id'] else metros, 1)}
        if con_plan:
            viaje_plan, plan = (self.dibujos.get(vid) or {}).get('plan') or (None, None)
            if plan and viaje_plan == v['viaje_id'] and mostrado.get('viaje') == v['viaje_id']:
                via['plan'] = plan
        return via

    # ------------------------------------------------------------------ paradas
    def _lineas_validas(self, lineas):
        validas = [l for l in (lineas or []) if l in self.lineas]
        return validas or list(self.lineas)

    def paradas_de(self, lineas):
        """{stop_id: set(lineas)} de los recorridos (todas las variantes) de esas líneas."""
        res = defaultdict(set)
        for l in lineas:
            rid = self.rutas_por_linea.get(l)
            for lista in self.gtfs.resumen.get('variantes', {}).get(rid, {}).values():
                for shape, _n in lista:
                    tr = self.gtfs.trazado(shape)
                    for sid in (tr or {}).get('paradas', []):
                        res[sid].add(l)
        return res

    def detalle_parada(self, stop_id, lineas, maximo=3):
        """Próximos pasos por una parada para esas líneas, con previsión y bus de referencia."""
        p = self.gtfs.parada(stop_id) if self.gtfs.disponible else None
        if not p:
            return None
        lineas = self._lineas_validas(lineas)
        rutas = {self.rutas_por_linea[l] for l in lineas}
        reloj = self.reloj_actual()
        ahora = reloj.astimezone()
        por_viaje = {v['viaje_id']: v for v in self.fusion.vehiculos.values() if v['viaje_id'] and not self.aparcado(v)}
        siguientes = self.previsiones_siguientes(reloj) if self.origen else {}
        grupos = {}
        for t_prog, trip in self.gtfs.salidas(stop_id, ahora, rutas, antes_min=20, despues_min=120):
            viaje = self.gtfs.viaje(trip)
            linea = self.gtfs.resumen['rutas'].get(viaje['ruta'], {}).get('corto', viaje['ruta'])
            r = self.retrasos.get(trip)
            situacion = None
            retraso = r['retraso_s'] if r and r.get('retraso_s') is not None else None
            t_dbus = t_prog + timedelta(seconds=retraso) if retraso is not None else None
            t_prev = t_dbus if not self.origen else None     # con PostgreSQL manda el retraso medido por GPS
            bus = None
            pasado_dibujo = False
            v = por_viaje.get(trip)
            heredado = siguientes.get(trip) if not v else None
            if heredado:
                situacion = va.SITUACION
                t_prev = t_prog + timedelta(seconds=heredado['retraso_s'])
            if v:
                rec, metros, _rumbo, _o = self.situar(v)
                destino_m = rec.posicion_parada(stop_id) if rec else None
                edad = round((reloj - v['gps']).total_seconds())
                if metros is not None and destino_m is not None:
                    dibujado = self.mostrado.get(v['vehiculo_id'])
                    visible_m = dibujado['metros'] if dibujado and dibujado['viaje'] == trip else metros
                    restante = destino_m - visible_m      # lo mismo que se ve en el mapa
                    # Ha pasado solo si un GPS ya lo dejó atrás (7/12/2026): quitarlo cuando el dibujo cruzaba la
                    # parada lo daba por pasado antes de tiempo el 13,6 % de las veces; con el GPS, nunca
                    if metros - destino_m > CONFIRMA_M:
                        continue
                    pasado_dibujo = restante < 0
                    eta_s, metodo = self.eta_bus(v, viaje, rec, metros, destino_m,
                                                 self.factor(v['vehiculo_id'], v['viaje_id']))
                    if self.origen:
                        situacion = 'en cabecera' if metros <= rec.paradas[0][1] + ev.CABECERA_M else 'en ruta'
                        llegada, _ret = self.llegada_gps(v, rec, metros, stop_id)
                        if llegada:
                            t_prev = llegada.astimezone(ahora.tzinfo)
                            eta_s, metodo = (llegada - v['gps']).total_seconds(), 'horario + retraso medido por GPS'
                        else:                   # horario que no encaja con el recorrido: tiempos de tramo
                            t_prev = (v['gps'] + timedelta(seconds=eta_s)).astimezone(ahora.tzinfo)
                    bus = {'id': v['vehiculo_id'], 'metros': max(0, round(restante)),
                           'paradas': rec.paradas_entre(visible_m, destino_m) if restante > 0 else 0,
                           'edad_s': edad, 'lat': v['lat'], 'lon': v['lon'],
                           'estimacion_min': round(max(0.0, eta_s - edad) / 60, 1), 'estimacion_fuente': metodo,
                           'ritmo': round(self.factor(v['vehiculo_id'], v['viaje_id']), 2)}
                else:
                    bus = {'id': v['vehiculo_id'], 'metros': None, 'paradas': None,
                           'edad_s': edad, 'lat': v['lat'], 'lon': v['lon']}
            referencia = t_prev or t_prog
            minutos = (referencia - ahora).total_seconds() / 60
            if not bus and minutos < -1:
                continue                                 # sin bus y ya debería haber pasado
            # Con bus y sin confirmar: «Pasando» si el dibujo ya cruzó la parada o su hora pasó hace más de 30 s
            pasando = bool(bus and bus.get('metros') is not None and (pasado_dibujo or minutos < -0.5))
            clave = (linea, viaje['destino'])
            g = grupos.setdefault(clave, {'linea': linea, 'destino': viaje['destino'],
                                          'sentido': viaje['sentido'], 'pasos': []})
            if len(g['pasos']) < maximo:
                por_gps = bool(self.origen and t_prev and (v or heredado))
                rango = margen.intervalo(self.tabla_margen(), linea, situacion, minutos) if por_gps and situacion else None
                g['pasos'].append({
                    'viaje_id': trip, 'programada': t_prog.strftime('%H:%M'),
                    'prevista': t_prev.strftime('%H:%M') if t_prev else None,
                    'retraso_s': round((t_prev - t_prog).total_seconds()) if por_gps else retraso,
                    'minutos': round(max(0.0, minutos), 1),
                    'origen': ('viaje anterior' if heredado else 'gps') if por_gps
                              else 'previsión Dbus' if t_prev else 'horario',
                    'dbus_min': round(max(0.0, (t_dbus - ahora).total_seconds() / 60), 1) if t_dbus else None,
                    'rango': [round(rango[0], 1), round(rango[1], 1)] if rango else None,
                    'bus': bus, 'pasando': pasando,
                    'viene_de': {'bus': heredado['vehiculo_id'], 'viaje_id': heredado['anterior']} if heredado else None})
        orden = sorted(grupos.values(), key=lambda g: (g['pasos'][0]['minutos'] if g['pasos'] else 999))
        return {'id': stop_id, 'nombre': p['nombre'], 'lat': p['lat'], 'lon': p['lon'],
                'lineas': sorted(self.paradas_de(lineas).get(stop_id, set()), key=lambda x: (len(x), x)),
                'hora_local': ahora.strftime('%H:%M'), 'grupos': orden}

    def cercanas(self, lat, lon, lineas, radio=RADIO_CERCANAS_M, maximo=5):
        with self.lock:
            lineas = self._lineas_validas(lineas)
            dist = []
            for sid in self.paradas_de(lineas):
                p = self.gtfs.parada(sid)
                if p:
                    dist.append((haversine_m(lat, lon, p['lat'], p['lon']), sid))
            dist.sort()
            elegidas = [x for x in dist if x[0] <= radio][:maximo] or dist[:3]
            res = []
            for d, sid in elegidas:
                det = self.detalle_parada(sid, lineas)
                if det:
                    det.update(distancia_m=round(d), a_pie_min=max(1, round(d / VELOCIDAD_PIE_M_MIN)))
                    res.append(det)
            return {'lat': lat, 'lon': lon, 'radio_m': radio, 'lineas': lineas,
                    'lejos': bool(dist) and dist[0][0] > 3000, 'paradas': res}

    def recorrido(self, shape):
        """Puntos del trazado con su distancia acumulada en metros (la misma escala que ``via.m``)."""
        with self.lock:
            rec = self.gtfs.recorrido(shape) if self.gtfs.disponible else None
            tr = self.gtfs.trazado(shape) if rec else None
        if not rec:
            return None
        return {'shape': shape, 'puntos': tr['puntos'], 'acum': [round(a, 1) for a in rec.acum]}

    def parada(self, stop_id, lineas):
        with self.lock:
            return self.detalle_parada(stop_id, lineas)


def catalogo_lineas(gtfs, lineas_gps):
    """Todas las líneas del GTFS (para el selector) indicando cuáles tienen GPS en el piloto."""
    def orden(x):
        c = x['linea']
        return (0, int(c), c) if c.isdigit() else (1, 0, c)
    rutas = gtfs.resumen.get('rutas', {}) if gtfs.disponible else {}
    con_viajes = {v[0] for v in gtfs.resumen.get('viajes', {}).values()} if gtfs.disponible else set()
    lista = [{'linea': r['corto'], 'nombre': r['largo'], 'gps': r['corto'] in lineas_gps,
              'sin_viajes': rid not in con_viajes} for rid, r in rutas.items()]
    for l in lineas_gps:
        if not any(x['linea'] == l for x in lista):
            lista.append({'linea': l, 'nombre': '', 'gps': True})
    return sorted(lista, key=orden)


ANALITICA_DIAS = 400                          # días de evolución que sirve el panel de métricas
RUTAS_CARAS = ('/api/plan/planificar',)      # las que pueden costar segundos: límite propio
VERSIONADOS = ('estilo.css', 'i18n.js', 'util.js', 'app.js', 'planifica.js', 'manifest.webmanifest')


CHANGELOG = Path(__file__).resolve().parents[4] / 'CHANGELOG.md'


def version_publicada(changelog=CHANGELOG):
    """Versión de la primera entrada del registro de versiones («## [0.66.0] · …»), la que se despliega."""
    import re
    try:
        m = re.search(r'^## \[(\d+\.\d+\.\d+)\]', changelog.read_text(encoding='utf-8'), re.M)
    except OSError:
        m = None
    return m.group(1) if m else 'desarrollo'


_IMPORT_JS = re.compile(r"""\b(from|import)(\s*)(['"])\./([A-Za-z0-9_-]+\.js)\3""")
_CACHE_MODULOS = {}


def _huella(datos):
    import hashlib
    return hashlib.sha256(datos).hexdigest()[:12]


def _modulos_web(web):
    """Nombres de los .js del directorio del frontend: la lista blanca de lo que se reescribe y se sirve."""
    return sorted(f.name for f in web.glob('*.js') if f.is_file() and _IMPORT_JS.fullmatch(f"from './{f.name}'"))


def _reescribir(web, nombre, permitidos, en_curso, memo):
    """(contenido reescrito, huella). Cada import './X.js' pasa a './X.js?v=<huella de X ya reescrito>', recursivo.
    Un ciclo se corta dejando sin versión el import que cierra el ciclo."""
    if nombre in memo:
        return memo[nombre]
    en_curso.add(nombre)

    def cambia(m):
        otro = m.group(4)
        if otro not in permitidos or otro in en_curso:
            return m.group(0)
        v = _reescribir(web, otro, permitidos, en_curso, memo)[1]
        return f"{m.group(1)}{m.group(2)}{m.group(3)}./{otro}?v={v}{m.group(3)}"

    texto = (web / nombre).read_bytes().decode('utf-8')
    datos = _IMPORT_JS.sub(cambia, texto).encode('utf-8')
    en_curso.discard(nombre)
    memo[nombre] = (datos, _huella(datos))
    return memo[nombre]


def modulo_con_versiones(web, nombre):
    """Contenido de un módulo JS con sus import/export estáticos relativos ('./X.js') apuntando a './X.js?v=<huella>'
    (recursiva): sin esto, un módulo viejo en la caché de Cloudflare se mezclaría con otro nuevo. Los .js que no son
    módulos con nombre de la lista blanca se sirven tal cual. Caché en memoria, invalidada si cambia algún .js."""
    permitidos = _modulos_web(web)
    if nombre not in permitidos:
        return (web / nombre).read_bytes()
    firma = tuple((n, (web / n).stat().st_mtime_ns, (web / n).stat().st_size) for n in permitidos)
    clave = str(web)
    previo = _CACHE_MODULOS.get(clave)
    if not previo or previo[0] != firma:
        previo = _CACHE_MODULOS[clave] = (firma, {})
    if nombre not in previo[1]:
        previo[1][nombre] = _reescribir(web, nombre, set(permitidos), set(), {})[0]
    return previo[1][nombre]


def pagina_con_versiones(web, version=None):
    """index.html con ``estilo.css?v=<huella>`` (y app.js, manifiesto). Cloudflare guarda CSS y JS 4 h en el
    navegador aunque digamos ``no-cache``: tras un despliegue se mezclaba la página nueva con el estilo viejo (el logo
    salía enorme). Con la huella del contenido servido (incluida la de util.js en los módulos), cada versión tiene su
    dirección y la caché no puede servir la antigua."""
    html = (web / 'index.html').read_text(encoding='utf-8')
    for nombre in dict.fromkeys(VERSIONADOS + tuple(_modulos_web(web))):
        if not (web / nombre).is_file():
            continue
        huella = _huella(modulo_con_versiones(web, nombre))
        html = html.replace(f'"{nombre}"', f'"{nombre}?v={huella}"')
    # Usuario (9/12/2026): ver en Información qué versión hay desplegada
    html = html.replace('{{VERSION}}', version or version_publicada())
    return html.encode('utf-8')


def crear_manejador(motor, limites=None):
    web = FRONTEND
    limites = limites or Limites.desde_entorno()
    pagina = None
    fijas = rs.CacheFijas()                                   # capas fijas del planificador, guardadas en el mapa
    a_json = lambda v: json.dumps(v, ensure_ascii=False).encode('utf-8')
    codificadas = rs.PorObjeto(a_json, maximo=1024)          # directo por línea, líneas, catálogo y recorridos

    class Manejador(SimpleHTTPRequestHandler):
        # La imagen de producción (python slim) no trae /etc/mime.types: sin esto, .webp sale como octet-stream
        extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.webp': 'image/webp'}

        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(web), **k)

        def log_message(self, *a):
            pass

        def send_response(self, codigo, mensaje=None):
            self._codigo, self._con_cache = codigo, False
            super().send_response(codigo, mensaje)

        def send_header(self, nombre, valor):
            if nombre.lower() == 'cache-control':
                self._con_cache = True                       # una sola Cache-Control por respuesta (#529)
            super().send_header(nombre, valor)

        def end_headers(self):
            # Lo público, solo en respuestas buenas: un error guardado en Cloudflare lo verían todos (#529)
            bueno = getattr(self, '_codigo', 200) in (200, 206, 304)
            if getattr(self, '_con_cache', False):
                pass
            elif not bueno:
                self.send_header('Cache-Control', rs.CACHE_PRIVADO)
            elif '?v=' in self.path and not self.path.startswith('/api/'):
                self.send_header('Cache-Control', 'public, max-age=31536000, immutable')   # la huella cambia con él
            elif self.path.startswith('/fondo/'):
                self.send_header('Cache-Control', 'public, max-age=86400')   # el fondo cambia una vez por semana
            elif not self.path.startswith(('/api/', '/salud')):
                self.send_header('Cache-Control', 'no-cache')    # nuevas versiones del mapa sin recargar a la fuerza
            super().end_headers()

        def _json(self, cuerpo, codigo=200, reintentar=None, cache=rs.CACHE_PRIVADO, huella=False, codificacion=None):
            """Respuesta JSON. ``cuerpo``: dict, bytes o ``rs.Codificada`` (ya serializada y, si hace falta,
            comprimida una vez). ``cache``: Cache-Control (por defecto ``no-store``); ``huella``: ETag del contenido
            y 304 si el cliente ya lo tiene. ``codificacion``: los bytes ya vienen comprimidos (del planificador)."""
            if not isinstance(cuerpo, rs.Codificada):
                cuerpo = rs.Codificada(cuerpo if isinstance(cuerpo, bytes) else a_json(cuerpo))
            if codigo != 200:
                cache = rs.CACHE_PRIVADO                 # un 429, 503 o 404 nunca es público (#529)
            etag = cuerpo.etag if huella and codigo == 200 else None
            if etag and rs.coincide_etag(self.headers.get('If-None-Match'), etag):
                self.send_response(304)
                self.send_header('ETag', etag)
                self.send_header('Cache-Control', cache)
                self.send_header('Vary', 'Accept-Encoding')
                self.end_headers()
                return None
            if codificacion:
                datos = cuerpo.json
            else:
                datos, codificacion = cuerpo.cuerpo(rs.acepta_gzip(self.headers.get('Accept-Encoding')))
            self.send_response(codigo)
            if reintentar:
                self.send_header('Retry-After', str(reintentar))
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', cache)
            self.send_header('Vary', 'Accept-Encoding')
            if codificacion:
                self.send_header('Content-Encoding', codificacion)
            if etag:
                self.send_header('ETag', etag)
            self.send_header('Content-Length', str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return None

        def _fijo(self, clave, objeto, valor=None, marca=None):
            """Algo que no cambia mientras ``objeto`` sea el mismo: serializado y comprimido una vez, público y con huella."""
            cod = codificadas.obtener(clave, objeto, objeto if valor is None else valor, marca)
            return self._json(cod, cache=rs.cache_fijo(), huella=True)

        def _analitica_pagina(self):
            cuerpo = (web / 'analitica.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('X-Robots-Tag', 'noindex, nofollow')
            self.send_header('Content-Length', str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _pedir_planificador(self, ruta, consulta, con_gzip=False):
            """(código, bytes, cabeceras) del planificador. Como mucho ``limites.planificador`` a la vez: el resto,
            503 al momento en vez de ocupar un hueco del mapa esperando (#529)."""
            import urllib.error
            import urllib.request
            if not limites.planificador.acquire(blocking=False):
                return 503, a_json({'detail': 'El planificador está ocupado, inténtalo en unos segundos',
                                    'ocupado': True}), {'reintentar': 5}
            try:
                base = os.environ.get('PLANIFICADOR_URL', 'http://planificador:8000').rstrip('/')
                pedida = urllib.request.Request(f'{base}/api/v1/{ruta}?{consulta}',
                                                headers={'Accept-Encoding': 'gzip' if con_gzip else 'identity'})
                with urllib.request.urlopen(pedida, timeout=25) as r:
                    codificacion = (r.headers.get('Content-Encoding') or '').strip().lower() or None
                    return r.status, r.read(), {'codificacion': codificacion if codificacion == 'gzip' else None}
            except urllib.error.HTTPError as e:
                espera = (e.headers.get('Retry-After') or '').strip() if e.headers else ''
                codificacion = (e.headers.get('Content-Encoding') or '').strip().lower() if e.headers else ''
                return e.code, e.read() or b'{}', {'reintentar': espera if espera.isdigit() else None,
                                                   'codificacion': 'gzip' if codificacion == 'gzip' else None}
            except OSError:
                return 503, a_json({'detail': 'El planificador no responde'}), {}
            finally:
                limites.planificador.release()

        def _planificador(self, ruta, consulta):
            """Reenvía al servicio planificador (misma dirección para el navegador, sin CORS). Las capas fijas del día
            se guardan en el mapa (públicas y con huella); lo demás lleva la consulta de cada persona y no se guarda.
            Las búsquedas de viaje tienen su propio tope (``limites.busquedas``): «Ir» no se come los huecos del mapa."""
            clave = rs.clave_fija(ruta, consulta)
            if clave:
                codigo, cod, cache, extra = fijas.obtener(clave, lambda: self._pedir_planificador(ruta, consulta),
                                                          del_dia=ruta in rs.PLAN_FIJAS_DEL_DIA)
                return self._json(cod, codigo, reintentar=extra.get('reintentar'), cache=cache, huella=codigo == 200)
            busqueda = '/api/plan/' + ruta in RUTAS_CARAS
            if busqueda and not limites.busquedas.acquire(blocking=False):
                return self._json({'detail': 'Hay muchas búsquedas a la vez, inténtalo en unos segundos',
                                   'ocupado': True}, 503, reintentar=5)
            try:
                codigo, cuerpo, extra = self._pedir_planificador(
                    ruta, consulta, rs.acepta_gzip(self.headers.get('Accept-Encoding')))
            finally:
                if busqueda:
                    limites.busquedas.release()
            return self._json(cuerpo, codigo, reintentar=extra.get('reintentar'), codificacion=extra.get('codificacion'))

        def _fondo(self, solo_cabeceras=False):
            """Fondo de mapa propio (PMTiles) por trozos. Solo ese fichero: nunca otra ruta del disco."""
            import os
            from plataforma.comun import rangos
            ruta = Path(os.environ.get('FONDO_PMTILES', '/app/fondo/gipuzkoa.pmtiles'))
            if not ruta.is_file():
                return self._json({'detail': 'Sin fondo propio todavía'}, 404)
            tamano = ruta.stat().st_size
            trozo = rangos.parsear(self.headers.get('Range'), tamano)
            if trozo == 'invalido':
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{tamano}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return None
            inicio, fin = trozo or (0, tamano - 1)
            # Sin Range, entero (#529): Cloudflare, para guardarlo, lo pide así. Se envía a trozos de TROZO_ENVIO
            # leídos del disco, nunca entero en memoria (antes, 416 y el mapa sin fondo tras la regla de caché)
            self.send_response(206 if trozo else 200)
            self.send_header('Content-Type', 'application/vnd.pmtiles')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(fin - inicio + 1))
            if trozo:
                self.send_header('Content-Range', f'bytes {inicio}-{fin}/{tamano}')
            self.send_header('ETag', f'"{int(ruta.stat().st_mtime)}-{tamano}"')
            self.end_headers()
            if not solo_cabeceras:
                with ruta.open('rb') as f:
                    f.seek(inicio)
                    quedan = fin - inicio + 1
                    while quedan > 0:
                        datos = f.read(min(TROZO_ENVIO, quedan))
                        if not datos:
                            break
                        self.wfile.write(datos)
                        quedan -= len(datos)
            return None

        def _con_limites(self, atender):
            """Por cliente: ráfaga y ritmo (429); en total, peticiones a la vez (503). Publicado en internet."""
            if not limites.simultaneas.acquire(blocking=False):
                return self._json({'error': 'Servidor ocupado, inténtalo en unos segundos'}, 503, reintentar=5)
            try:
                cliente = limites.cliente(self.headers, self.client_address[0])
                ruta = urlparse(self.path).path
                for lim in (limites.caras, limites.general) if ruta in RUTAS_CARAS else (limites.general,):
                    permitido, espera = lim.permitir(cliente)
                    if not permitido:
                        return self._json({'error': 'Demasiadas peticiones, espera un poco'}, 429,
                                          reintentar=max(1, math.ceil(espera)))
                return atender()
            finally:
                limites.simultaneas.release()

        def do_HEAD(self):
            return self._con_limites(self._atender_head)

        def do_GET(self):
            return self._con_limites(self._atender_get)

        def _atender_head(self):
            if urlparse(self.path).path == '/fondo/gipuzkoa.pmtiles':
                return self._fondo(solo_cabeceras=True)
            if self._es_modulo(urlparse(self.path).path):
                return self._modulo(urlparse(self.path).path[1:])
            return super().do_HEAD()

        def _pagina(self):
            nonlocal pagina
            if pagina is None:
                pagina = pagina_con_versiones(web)          # los ficheros no cambian dentro de la imagen
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(pagina)))
            self.end_headers()
            self.wfile.write(pagina)

        def _es_modulo(self, ruta):
            return ruta.startswith('/') and ruta[1:] in _modulos_web(web)

        def _modulo(self, nombre):
            try:
                cuerpo = modulo_con_versiones(web, nombre)
            except OSError:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type', 'text/javascript; charset=utf-8')
            self.send_header('Content-Length', str(len(cuerpo)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(cuerpo)

        def _atender_get(self):
            url = urlparse(self.path)
            if url.path in ('/', '/index.html'):
                return self._pagina()
            if self._es_modulo(url.path):
                return self._modulo(url.path[1:])
            if url.path == '/fondo/gipuzkoa.pmtiles':
                return self._fondo()
            if url.path == '/analitica':          # panel de métricas: sin enlazar desde la aplicación ni indexar
                return self._analitica_pagina()
            if url.path == '/api/analitica':
                try:
                    cuerpo = motor.analitica()
                except (OSError, ValueError) as exc:
                    print(f'{datetime.now():%H:%M:%S}  Panel de métricas ilegible: {exc}', flush=True)
                    return self._json({'error': 'El panel de métricas no se puede leer'}, 503)
                return self._json(cuerpo if cuerpo else {'error': 'Aún no hay análisis diario'}, 200 if cuerpo else 404)
            if url.path in ('/api/plan/lugares', '/api/plan/planificar', '/api/plan/paradas', '/api/plan/parada',
                            '/api/plan/vehiculos', '/api/plan/lineas', '/api/plan/linea', '/api/plan/favoritas', '/api/plan/tramo',
                            '/api/plan/estaciones', '/api/plan/directos', '/api/plan/bici', '/api/plan/bidegorris', '/api/plan/vias',
                            '/api/plan/avisos', '/api/plan/horario'):
                return self._planificador(url.path.rsplit('/', 1)[1], url.query)
            if url.path == '/api/datos':
                linea = (parse_qs(url.query).get('linea') or [None])[0]
                linea = linea if linea in motor.lineas else None
                respuesta = motor.datos(linea)
                # Con el plan, la respuesta guardada 1 s comparte la lista de vehículos y cambia solo plan.edad_s (en
                # pasos de PASO_EDAD_S): un cuerpo serializado y comprimido por paso, no por petición (#529)
                plan = respuesta.get('plan')
                cod = codificadas.obtener(('datos', linea), respuesta.get('vehiculos'), respuesta,
                                          (respuesta.get('ronda'), respuesta.get('reloj_utc'),
                                           plan.get('edad_s') if plan else None)) if plan else respuesta
                return self._json(cod, cache=rs.CACHE_DIRECTO)
            if url.path == '/api/lineas':
                return self._fijo('lineas', motor.geojson)
            if url.path == '/gtfs-rt/estado.json':
                return self._json(motor.estado_feed())
            if url.path in ('/gtfs-rt/trip-updates.pb', '/gtfs-rt/trip-updates.json'):
                from plataforma.tiempo_real.gtfs_rt_salida import feed_trip_updates
                marca, entidades = motor.feed_previsiones()
                if url.path.endswith('.json'):
                    return self._json({'header': {'gtfs_realtime_version': '2.0', 'incrementality': 'FULL_DATASET',
                                                  'timestamp': marca}, 'entity': entidades})
                cuerpo = feed_trip_updates(marca, entidades)
                self.send_response(200)
                self.send_header('Content-Type', 'application/x-protobuf')
                self.send_header('Content-Length', str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)
                return None
            if url.path == '/api/rutas':
                return self._fijo('rutas', motor.catalogo)
            if url.path == '/api/recorrido':
                shape = (parse_qs(url.query).get('shape') or [''])[0]
                r = motor.recorrido(shape)
                if not r:
                    return self._json({'error': 'recorrido desconocido'}, 404)
                # el mismo trazado mientras no cambie el GTFS (solo los que existen: no se guardan inventados)
                return self._fijo(('recorrido', shape), getattr(motor, 'gtfs', None), r)
            if url.path == '/salud':
                seguidos = getattr(motor, 'fallos_bucle_seguidos', 0)
                ok = (motor.modo != 'vivo' or (motor.ultima_ronda_ok and
                                               (ahora_utc() - motor.ultima_ronda_ok).total_seconds() < 300)) \
                    and seguidos < MAX_FALLOS_SALUD
                return self._json({'ok': bool(ok), 'ultima_ronda_ok_utc': iso(motor.ultima_ronda_ok),
                                   'ronda': motor.ronda, 'fallos_bucle': getattr(motor, 'fallos_bucle', 0),
                                   'fallos_bucle_seguidos': seguidos,
                                   'ultimo_fallo_bucle_utc': iso(getattr(motor, 'ultimo_fallo_bucle', None)),
                                   'ultimo_fallo_bucle_tipo': getattr(motor, 'ultimo_fallo_bucle_tipo', None),
                                   'lotes_descartados': getattr(motor, 'lotes_descartados', 0),
                                   'fallos_vehiculo': getattr(motor, 'fallos_vehiculo', 0)},
                                  200 if ok else 503)
            if url.path == '/api/historico':
                with motor.lock:
                    pred = motor.estado_prediccion()
                return self._json({'almacen': motor.almacen.resumen() if motor.almacen else None,
                                   'prediccion': pred})
            q = parse_qs(url.query)
            lineas = [l for l in (q.get('lineas') or [''])[0].split(',') if l]
            if url.path == '/api/cercanas':
                try:
                    lat, lon = float(q['lat'][0]), float(q['lon'][0])
                except (KeyError, ValueError, IndexError):
                    return self._json({'error': 'faltan lat y lon'}, 400)
                return self._json(motor.cercanas(lat, lon, lineas))
            if url.path == '/api/parada':
                det = motor.parada((q.get('id') or [''])[0], lineas)
                return self._json(det if det else {'error': 'parada desconocida'}, 200 if det else 404)
            return super().do_GET()

    return Manejador


def ip_local():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))       # no envía nada: solo elige la interfaz de la red local
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


def certificado_local(carpeta, ip):
    """Certificado autofirmado para servir por HTTPS (el móvil exige HTTPS para dar la ubicación)."""
    import shutil
    import subprocess
    cert, clave = carpeta / 'cert-local.pem', carpeta / 'clave-local.pem'
    marca = carpeta / 'cert-local.ip'
    if cert.exists() and clave.exists() and marca.exists() and marca.read_text() == ip:
        return cert, clave
    openssl = shutil.which('openssl')
    if not openssl:
        raise SystemExit('Para --https hace falta openssl (viene con Git para Windows) o un certificado '
                         f'propio en {cert} y {clave}.')
    carpeta.mkdir(parents=True, exist_ok=True)
    subprocess.run([openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '365',
                    '-keyout', str(clave), '-out', str(cert), '-subj', '/CN=mapa-buses-local',
                    '-addext', f'subjectAltName=DNS:localhost,IP:127.0.0.1,IP:{ip}'],
                   check=True, capture_output=True)
    marca.write_text(ip)
    return cert, clave


def plan_dibujo_por_defecto(entorno=None):
    """(encendido, valor leído) de ``MAPA_PLAN_DIBUJO``: solo «1», «si», «sí» o «true» (sin mayúsculas) lo encienden."""
    valor = (os.environ if entorno is None else entorno).get(PLAN_DIBUJO_ENTORNO, '')
    return valor.strip().lower() in PLAN_DIBUJO_ENCENDIDO, valor


def plan_v2_por_defecto(entorno=None):
    """(variante, valor leído) de ``MAPA_PLAN_V2``: «abc», «V1», «V2» o «V3» (sin mayúsculas) eligen la de
    ``perfil_movimiento.VARIANTES_P3``; vacía, «0» o cualquier otro valor, None (apagada)."""
    valor = (os.environ if entorno is None else entorno).get(PLAN_V2_ENTORNO, '')
    nombres = {k.lower(): k for k in pm.VARIANTES_P3}
    return nombres.get(valor.strip().lower()), valor


def crear_parser(entorno=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--puerto', type=int, default=8080)
    parser.add_argument('--intervalo', type=int, default=20, help='segundos entre consultas (mínimo 10)')
    parser.add_argument('--umbral', type=int, default=300, help='segundos a partir de los cuales una posición es antigua (por defecto 5 min: se ha saltado una actualización)')
    parser.add_argument('--lineas', default=','.join(LINEAS))
    parser.add_argument('--reproducir', type=Path, help='carpeta de captura o muestra a reproducir')
    parser.add_argument('--origen', choices=('moveuskadi', 'postgres'), default='moveuskadi',
                        help='postgres: lee lo que guarda el recolector (Raspberry) en lugar de consultar Moveuskadi')
    parser.add_argument('--simular', help="con --origen postgres: 'AAAA-MM-DD HH:MM' (hora local) o 'auto' "
                                          '(la última mañana completa, 07:30–10:30)')
    parser.add_argument('--duracion', type=int, default=180, help='minutos de la simulación')
    parser.add_argument('--calibracion', default=str(DATOS / 'calibracion_llegadas.json'),
                        help='margen de confianza de las llegadas (lo genera «evaluar --calibracion» o el análisis diario)')
    parser.add_argument('--ritmo', type=float, default=1.0, help='aceleración de la reproducción (p. ej. 10)')
    parser.add_argument('--sin-descarga-gtfs', action='store_true', help='usar solo el GTFS en caché')
    parser.add_argument('--no-abrir', action='store_true', help='no abrir el navegador')
    parser.add_argument('--historico', default=str(HISTORICO_DB),
                        help="base SQLite donde guardar el histórico (cadena vacía para no guardar)")
    parser.add_argument('--reentrenar-horas', type=float, default=6, help='cada cuánto se recalcula el modelo de tramos')
    parser.add_argument('--dias-modelo', type=int, default=28, help='días de histórico que usa el modelo')
    parser.add_argument('--estimacion-desde', choices=('recepcion', 'gps'), default='gps',
                        help='la posición estimada avanza desde la hora del GPS (por defecto: recupera los ~1:46 de '
                             'retraso de publicación) o solo desde que se recibe')
    parser.add_argument('--plan-dibujo', action='store_true', default=plan_dibujo_por_defecto(entorno)[0],
                        help='dibujo en marcha (#326): via.m sale del dibujo de cada GPS y via.plan lleva dónde estará '
                             'el bus los próximos 30 s para que el navegador lo siga por tiempo (por defecto, '
                             f'apagado salvo con {PLAN_DIBUJO_ENTORNO}=1, si o true)')
    parser.add_argument('--plan-v2', choices=tuple(pm.VARIANTES_P3), default=plan_v2_por_defecto(entorno)[0],
                        help='retoques del plan (#358): variante de perfil_movimiento.VARIANTES_P3; solo con el plan '
                             f'encendido (por defecto, apagada salvo con {PLAN_V2_ENTORNO})')
    parser.add_argument('--https', action='store_true',
                        help='servir por HTTPS con certificado autofirmado (necesario para la ubicación en el móvil)')
    return parser


def main():
    parser = crear_parser()
    args = parser.parse_args()
    encendido, valor = plan_dibujo_por_defecto()
    if valor.strip() and not encendido and valor.strip().lower() not in ('0', 'no', 'false'):
        print(f'Aviso: {PLAN_DIBUJO_ENTORNO}={valor!r} no es 1, si ni true: el plan queda apagado', flush=True)
    print(f'Plan de movimiento (--plan-dibujo): {"encendido" if args.plan_dibujo else "apagado"}', flush=True)
    variante, valor = plan_v2_por_defecto()
    if valor.strip() not in ('', '0') and variante is None:
        print(f'Aviso: {PLAN_V2_ENTORNO}={valor!r} no es abc, V1, V2 ni V3: plan v2 apagado', flush=True)
    if args.plan_v2 and not args.plan_dibujo:
        print(f'Aviso: plan v2 {args.plan_v2} pedido con el plan apagado: no se aplica', flush=True)
    print(f'Plan v2: {args.plan_v2 if args.plan_v2 and args.plan_dibujo else "apagado"}', flush=True)
    todas = args.lineas.strip() == 'todas'
    args.lineas = () if todas else tuple(l.strip() for l in args.lineas.split(',') if l.strip())
    if args.simular and args.origen != 'postgres':
        parser.error('--simular necesita --origen postgres')
    if args.origen == 'postgres':
        args.historico = ''               # el histórico ya lo guarda el recolector en PostgreSQL
    if args.intervalo < 10 and not args.reproducir:
        parser.error('El intervalo mínimo con datos actuales es 10 s (no sobrecargar Moveuskadi).')
    if args.reproducir and not (args.reproducir / 'posiciones.csv').exists():
        parser.error(f'No encuentro posiciones.csv en {args.reproducir}')

    print('Cargando GTFS estático…', flush=True)
    gtfs = cargar_gtfs(DATOS, descargar_si_falta=not args.sin_descarga_gtfs, lineas=args.lineas)
    print(f'  {gtfs.mensaje}', flush=True)
    if todas:
        args.lineas = tuple(sorted({r['corto'] for r in gtfs.resumen.get('rutas', {}).values()}))
    motor = Motor(args, gtfs)
    print(f'Modo: {motor.etiqueta}', flush=True)
    if motor.almacen:
        r = motor.almacen.resumen()
        print(f'Histórico: {motor.almacen.ruta} ({r["posiciones"]} posiciones, {r["tamano_mb"]} MB) · '
              f'modelo: {motor.predictor.info()["estado"]}', flush=True)
    threading.Thread(target=motor.bucle, daemon=True).start()
    threading.Thread(target=motor.bucle_mantenimiento, daemon=True).start()
    servidor = ThreadingHTTPServer((args.host, args.puerto), crear_manejador(motor))
    esquema = 'http'
    if args.https:
        import ssl
        cert, clave = certificado_local(DATOS, ip_local())
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(cert, clave)
        servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
        esquema = 'https'
    url = f'{esquema}://localhost:{args.puerto}/'
    print(f'Mapa en {url}  · vista móvil {url}movil.html  (Ctrl+C para salir)', flush=True)
    if args.host == '0.0.0.0':
        ip = 'IP-del-equipo' if Path('/.dockerenv').exists() else ip_local()
        print(f'  Desde el móvil (misma wifi): {esquema}://{ip}:{args.puerto}/', flush=True)
        if not args.https:
            print('  Aviso: sin --https el móvil no permitirá usar la ubicación.', flush=True)
    if args.https:
        print('  Certificado autofirmado: el navegador avisará la primera vez; acepta para continuar.', flush=True)
    if not args.no_abrir:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print('\nServidor detenido.')
    finally:
        motor.parar.set()
        servidor.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
