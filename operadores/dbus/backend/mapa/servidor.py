"""Servidor local del mapa Dbus (líneas 8, 9 y 29). Python 3.8+, solo biblioteca estándar.

Uso:  python -m operadores.dbus mapa                                    # datos actuales de Moveuskadi
      python -m operadores.dbus mapa --reproducir datos/capturas/DBus-…   # reproduce una captura guardada
      python -m operadores.dbus mapa --reproducir operadores/dbus/muestras/muestra-sintetica --ritmo 10
      python -m operadores.dbus mapa --host 0.0.0.0 --https             # accesible desde el móvil

Abre http://localhost:8080 en el navegador.
"""

from __future__ import annotations

import argparse
import csv
import json
import threading
import time
import webbrowser
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from operadores.dbus.backend.fuentes import LINEAS
from operadores.dbus.backend.fuentes import FUENTES, URL_TRIP_UPDATES, cargar_gtfs
from plataforma.comun.config import DATOS, HISTORICO_DB, MODELO_TRAMOS
from plataforma.comun.geo import haversine_m
from plataforma.ingesta.moveuskadi import (ErrorFuente, ahora_utc,
                                                            consultar, descargar, iso, read_trip_updates)
from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico.almacen import Almacen
from operadores.dbus.backend.prediccion.tiempos_de_tramo import Predictor
from operadores.dbus.backend.seguimiento_flota.fusion import Fusion

FRONTEND = Path(__file__).resolve().parents[2] / 'frontend'
OLVIDAR_S = 30 * 60
MAX_DIST_TRAZADO_M = 120      # más lejos del recorrido no se confía en el rumbo del trazado
RADIO_CERCANAS_M = 500
VELOCIDAD_PIE_M_MIN = 75
MAX_ESTIMACION_S = 600        # más allá no se dibuja posición estimada
RETENER_TRAS_S = 240          # sin GPS nuevo en este tiempo, la estimación se detiene (no sigue avanzando)
MAX_PARADAS_ADELANTE = 2      # la estimación no pasa de la 2.ª parada por delante del último GPS
FACTOR_MIN, FACTOR_MAX = 0.6, 2.5
PARADAS_PREDICCION = 5        # próximas paradas para las que se guarda la predicción de llegada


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
        self.bases = {}                       # vehículo -> última posición situada (para evaluar)
        self.ritmos = {}                      # vehículo -> {'viaje', 'factor'}: tráfico actual de ese bus
        self.evaluaciones = deque(maxlen=2000)
        self.ultima_ronda_ok = None
        self.geojson = gtfs.geojson_lineas(self.lineas) if gtfs.disponible else {'type': 'FeatureCollection', 'features': []}
        self.catalogo = catalogo_lineas(gtfs, self.lineas)
        if args.reproducir:
            self._cargar_reproduccion(Path(args.reproducir))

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
        for vid in [k for k in self.bases if k not in self.fusion.vehiculos]:
            del self.bases[vid]
            self.ritmos.pop(vid, None)
        return evaluaciones, predicciones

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

    def bucle_mantenimiento(self):
        """Reentrena el modelo de tramos y refresca el GTFS estático periódicamente (en segundo plano)."""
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
        est.correctas += 1
        est.errores_consecutivos = 0
        est.ultima_ok = recepcion
        est.last_modified = last_modified
        est.por_linea = {l: sum(1 for r in regs if r['linea'] == l) for l in self.lineas}
        est.ultimo_resultado = self.fusion.aplicar(est.nombre, regs, recepcion)

    def bucle(self):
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
        rec = self.gtfs.recorrido(viaje['shape']) if viaje and viaje['shape'] else None
        if rec:
            metros, rumbo, dist = rec.situar(v['lat'], v['lon'], v['parada_ref'])
            if dist <= MAX_DIST_TRAZADO_M:
                return rec, metros, round(rumbo), 'recorrido'
        pts = list(v['rastro'])
        if len(pts) >= 2 and haversine_m(pts[-2][1], pts[-2][2], pts[-1][1], pts[-1][2]) > 15:
            return rec, None, round(rumbo_entre(pts[-2][1], pts[-2][2], pts[-1][1], pts[-1][2])), 'movimiento'
        return rec, None, None, None

    def estimacion(self, v, viaje, rec, metros, reloj):
        """Posición estimada («fantasma»). Con cada GPS nuevo vuelve a la posición real y avanza solo el tiempo
        transcurrido desde que lo recibimos (o desde la hora GPS con --estimacion-desde gps). No pasa de
        MAX_PARADAS_ADELANTE paradas, se detiene si no llega otro GPS en RETENER_TRAS_S y espera en cabecera."""
        if not (rec and metros is not None and viaje):
            return None
        desde = v['gps'] if self.args.estimacion_desde == 'gps' else (v.get('recepcion') or v['gps'])
        transcurrido = (reloj - desde).total_seconds()
        if transcurrido <= 0 or (reloj - v['gps']).total_seconds() > MAX_ESTIMACION_S:
            return None
        inicio = desde.astimezone()
        espera_cabecera = False
        if rec.paradas and metros <= rec.paradas[0][1] + 80:
            salida = self.salida_programada(viaje, v['viaje_id'], rec, inicio)
            if salida and salida > inicio:
                espera_cabecera = True
                transcurrido -= (salida - inicio).total_seconds()
                inicio = salida
                if transcurrido <= 0:
                    return None
        retenida = transcurrido > RETENER_TRAS_S
        delante = [d for _, d in rec.paradas if d > metros + 5]
        limite = delante[MAX_PARADAS_ADELANTE - 1] if len(delante) >= MAX_PARADAS_ADELANTE else rec.largo
        factor = self.factor(v['vehiculo_id'], v['viaje_id'])
        est, fuente = self.predictor.avanzar(viaje['shape'], rec, metros, inicio, min(transcurrido, RETENER_TRAS_S),
                                             factor, limite)
        if est - metros <= 15:
            return None
        la, lo = rec.punto_en(est)
        return {'lat': la, 'lon': lo, 'avance_m': round(est - metros), 'segundos': round(transcurrido),
                'fuente': fuente, 'factor': round(factor, 2), 'retenida': retenida, 'tope_paradas': est >= limite - 1,
                'espera_cabecera': espera_cabecera, 'desde': self.args.estimacion_desde,
                'tramo': [[round(a, 6), round(b, 6)] for a, b in
                          (rec.punto_en(metros + k * (est - metros) / 6) for k in range(7))]}

    def datos(self, linea=None):
        with self.lock:
            reloj = self.reloj_actual()
            vehiculos = []
            for v in self.fusion.vehiculos.values():
                if linea and v['linea'] != linea:
                    continue
                viaje = self.gtfs.viaje(v['viaje_id']) if self.gtfs.disponible else None
                parada = self.gtfs.parada(v['parada_ref']) if self.gtfs.disponible and v['parada_ref'] else None
                rec, metros, rumbo, rumbo_origen = self.situar(v)
                retraso = self.retrasos.get(v['viaje_id'] or '', {}).get('retraso_s')
                estimado = self.estimacion(v, viaje, rec, metros, reloj)
                vehiculos.append({
                    'id': v['vehiculo_id'], 'linea': v['linea'], 'viaje_id': v['viaje_id'],
                    'gps_utc': iso(v['gps']), 'lat': v['lat'], 'lon': v['lon'],
                    'edad_s': round((reloj - v['gps']).total_seconds(), 1),
                    'fuentes': sorted(v['fuentes']), 'fuente_primera': v['fuente_primera'],
                    'destino': viaje['destino'] if viaje else None,
                    'sentido': viaje['sentido'] if viaje else v['sentido_rt'],
                    'sentido_origen': 'GTFS estático' if viaje else ('tiempo real' if v['sentido_rt'] else None),
                    'rumbo': rumbo, 'rumbo_origen': rumbo_origen, 'retraso_s': retraso, 'estimado': estimado,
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
            return {'reloj_utc': iso(reloj), 'ritmo': self.ritmo, 'modo': self.modo, 'etiqueta': self.etiqueta,
                    'ronda': self.ronda, 'rondas_total': self.rondas_total, 'umbral_antiguo_s': self.args.umbral,
                    'intervalo_s': self.args.intervalo, 'lineas': list(self.lineas),
                    'fuentes': fuentes,
                    'fusion': dict(self.fusion.contadores),
                    'discrepancias': [dict(d, gps=iso(d['gps'])) for d in list(self.fusion.discrepancias)[-10:]],
                    'gtfs': {'disponible': self.gtfs.disponible, 'mensaje': self.gtfs.mensaje,
                             'version': self.gtfs.resumen.get('feed_info', {}).get('feed_version')},
                    'prediccion': self.estado_prediccion(),
                    'vehiculos': vehiculos}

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
        por_viaje = {v['viaje_id']: v for v in self.fusion.vehiculos.values() if v['viaje_id']}
        grupos = {}
        for t_prog, trip in self.gtfs.salidas(stop_id, ahora, rutas, antes_min=20, despues_min=120):
            viaje = self.gtfs.viaje(trip)
            linea = self.gtfs.resumen['rutas'].get(viaje['ruta'], {}).get('corto', viaje['ruta'])
            r = self.retrasos.get(trip)
            retraso = r['retraso_s'] if r and r.get('retraso_s') is not None else None
            t_prev = t_prog + timedelta(seconds=retraso) if retraso is not None else None
            bus = None
            v = por_viaje.get(trip)
            if v:
                rec, metros, _rumbo, _o = self.situar(v)
                destino_m = rec.posicion_parada(stop_id) if rec else None
                edad = round((reloj - v['gps']).total_seconds())
                if metros is not None and destino_m is not None:
                    restante = destino_m - metros
                    if restante < -40:
                        continue                         # el bus ya ha pasado por esta parada
                    eta_s, metodo = self.eta_bus(v, viaje, rec, metros, destino_m,
                                                 self.factor(v['vehiculo_id'], v['viaje_id']))
                    bus = {'id': v['vehiculo_id'], 'metros': max(0, round(restante)),
                           'paradas': rec.paradas_entre(metros, destino_m) if restante > 0 else 0,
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
            clave = (linea, viaje['destino'])
            g = grupos.setdefault(clave, {'linea': linea, 'destino': viaje['destino'],
                                          'sentido': viaje['sentido'], 'pasos': []})
            if len(g['pasos']) < maximo:
                g['pasos'].append({
                    'viaje_id': trip, 'programada': t_prog.strftime('%H:%M'),
                    'prevista': t_prev.strftime('%H:%M') if t_prev else None,
                    'retraso_s': retraso, 'minutos': round(max(0.0, minutos), 1),
                    'origen': 'previsión Dbus' if t_prev else 'horario', 'bus': bus})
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

    def parada(self, stop_id, lineas):
        with self.lock:
            return self.detalle_parada(stop_id, lineas)


def catalogo_lineas(gtfs, lineas_gps):
    """Todas las líneas del GTFS (para el selector) indicando cuáles tienen GPS en el piloto."""
    def orden(x):
        c = x['linea']
        return (0, int(c), c) if c.isdigit() else (1, 0, c)
    rutas = gtfs.resumen.get('rutas', {}) if gtfs.disponible else {}
    lista = [{'linea': r['corto'], 'nombre': r['largo'], 'gps': r['corto'] in lineas_gps} for r in rutas.values()]
    for l in lineas_gps:
        if not any(x['linea'] == l for x in lista):
            lista.append({'linea': l, 'nombre': '', 'gps': True})
    return sorted(lista, key=orden)


def crear_manejador(motor):
    web = FRONTEND

    class Manejador(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(web), **k)

        def log_message(self, *a):
            pass

        def _json(self, cuerpo, codigo=200):
            if not isinstance(cuerpo, bytes):
                cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode('utf-8')
            self.send_response(codigo)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == '/api/datos':
                linea = (parse_qs(url.query).get('linea') or [None])[0]
                return self._json(motor.datos(linea if linea in motor.lineas else None))
            if url.path == '/api/lineas':
                return self._json(motor.geojson)
            if url.path == '/api/rutas':
                return self._json(motor.catalogo)
            if url.path == '/salud':
                ok = motor.modo != 'vivo' or (motor.ultima_ronda_ok and
                                              (ahora_utc() - motor.ultima_ronda_ok).total_seconds() < 300)
                return self._json({'ok': bool(ok), 'ultima_ronda_ok_utc': iso(motor.ultima_ronda_ok),
                                   'ronda': motor.ronda}, 200 if ok else 503)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--puerto', type=int, default=8080)
    parser.add_argument('--intervalo', type=int, default=20, help='segundos entre consultas (mínimo 10)')
    parser.add_argument('--umbral', type=int, default=300, help='segundos a partir de los cuales una posición es antigua (por defecto 5 min: se ha saltado una actualización)')
    parser.add_argument('--lineas', default=','.join(LINEAS))
    parser.add_argument('--reproducir', type=Path, help='carpeta de captura o muestra a reproducir')
    parser.add_argument('--ritmo', type=float, default=1.0, help='aceleración de la reproducción (p. ej. 10)')
    parser.add_argument('--sin-descarga-gtfs', action='store_true', help='usar solo el GTFS en caché')
    parser.add_argument('--no-abrir', action='store_true', help='no abrir el navegador')
    parser.add_argument('--historico', default=str(HISTORICO_DB),
                        help="base SQLite donde guardar el histórico (cadena vacía para no guardar)")
    parser.add_argument('--reentrenar-horas', type=float, default=6, help='cada cuánto se recalcula el modelo de tramos')
    parser.add_argument('--dias-modelo', type=int, default=28, help='días de histórico que usa el modelo')
    parser.add_argument('--estimacion-desde', choices=('recepcion', 'gps'), default='recepcion',
                        help='la posición estimada parte del GPS real al recibirlo (por defecto) o desde su hora GPS')
    parser.add_argument('--https', action='store_true',
                        help='servir por HTTPS con certificado autofirmado (necesario para la ubicación en el móvil)')
    args = parser.parse_args()
    args.lineas = tuple(l.strip() for l in args.lineas.split(',') if l.strip())
    if args.intervalo < 10 and not args.reproducir:
        parser.error('El intervalo mínimo con datos actuales es 10 s (no sobrecargar Moveuskadi).')
    if args.reproducir and not (args.reproducir / 'posiciones.csv').exists():
        parser.error(f'No encuentro posiciones.csv en {args.reproducir}')

    print('Cargando GTFS estático…', flush=True)
    gtfs = cargar_gtfs(DATOS, descargar_si_falta=not args.sin_descarga_gtfs, lineas=args.lineas)
    print(f'  {gtfs.mensaje}', flush=True)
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
