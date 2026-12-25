"""Servicio del planificador: red del día siempre al día y horas previstas refrescadas cada pocos segundos.

- **Red diaria automática**: al arrancar y cada ``REVISAR_S`` comprueba que existen las redes de hoy y de mañana y
  que no son más antiguas que el GTFS más reciente de cualquier operador ni de una versión anterior de la red (se
  lee solo la cabecera del fichero); si no, las construye (≈15 s cada una).
  Las de más de ``CONSERVAR_DIAS`` se borran.
- **Horarios de otro día**: un hilo aparte prepara el horario compacto de hoy y los ``horarios.DIAS - 1`` siguientes
  (uno tras otro, sin retrasar el tiempo real) y lo rehace si llega un GTFS más nuevo; de +2 en adelante rehace
  también la red guardada si es de una versión anterior (la ficha de línea de ese día solo sirve la actual).
- **Horas previstas**: cada ``REFRESCO_S`` lee el tiempo real de PostgreSQL, lo aplica a la red de hoy y prepara el
  planificador. Las consultas usan siempre la última versión preparada (no esperan a PostgreSQL).
- Si PostgreSQL no responde, se planifica con horario programado y la respuesta lo dice.
- **Memoria acotada**: en ``redes`` quedan hoy, mañana y como mucho ``REDES_EXTRA`` días más (≈19 s y decenas de MiB
  cada red). ``planificar`` nunca construye una red dentro de la petición: si la del día no está lista responde
  ``RedEnPreparacion`` (503) y la prepara en segundo plano; las construcciones van de una en una. Las cachés que
  guardan redes (madrugada, índices) se vacían en cuanto su red sale de ``redes`` o deja de ser la prevista, y la de
  planificar de madrugada también si lleva ``CACHE_MADRUGADA_S`` sin usarse.
- **Fichero de red roto**: se aparta a ``cuarentena/`` (no se borra) y se reconstruye aparte; mientras, 503. Si la
  preparación falla, no se reintenta hasta pasada una espera creciente (``ESPERA_FALLO_S`` a ``ESPERA_FALLO_MAX_S``).
"""

from __future__ import annotations

import threading
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import os

from ..comun.config import DATOS
from ..red_de_transporte import vigencia as vigencia_mod
from ..red_multimodal import callejero as callejero_mod, gtfs, paradas as paradas_mod, red as red_mod
from ..tiempo_real import previsto
from . import osm as osm_mod, pie as pie_mod
from . import avisos as avisos_mod, directos as directos_mod, horarios as horarios_mod, lineas as lineas_mod, paradas_mapa, tramos as tramos_mod, vehiculos as vehiculos_mod
from .raptor import Planificador

REFRESCO_S = 30
REVISAR_S = 15 * 60
CONSERVAR_DIAS = 7
REDES_EXTRA = 1               # redes en memoria además de las de hoy y mañana
VENTANA_PLAN_S = 4 * 3600     # planificar desde las 20:00 mira también la madrugada del día siguiente
MADRUGADA_PLAN_S = 4 * 3600   # viajes del día siguiente que salen antes de las 04:00 (búhos de Dbus: 00:05–04:00)
CACHE_MADRUGADA_S = 10 * 60   # la red ampliada de planificar de madrugada y su Planificador, si nadie la usa, fuera
ESPERA_FALLO_S = 30           # tras fallar la preparación de una red, no se reintenta hasta pasada esta espera...
ESPERA_FALLO_MAX_S = 15 * 60  # ...que se dobla con cada fallo seguido hasta este tope


def log(texto):
    print(f'{datetime.now():%Y-%m-%d %H:%M:%S}  {texto}', flush=True)


INCOHERENTES_SEGUIDOS = 3     # tantos refrescos seguidos con viajes incoherentes y /salud deja de decir «sano»
CANDIDATOS_CERCA = 30       # con ``cerca``, candidatos de cada fuente: un homónimo cercano puede ir muy abajo
HOMONIMO_CERCA_M = 5000     # un homónimo solo sube si está a esto o menos de ``cerca``...
HOMONIMO_PROPORCION = 3     # ...y al menos tantas veces más cerca que el que iba primero (decisión del equipo, #235)


def homonimos_por_cercania(res, texto, cerca):
    """``res`` (ordenados por puntos) con los que se llaman igual que ``texto`` en el municipio más cercano a ``cerca``
    subidos al sitio del primero que se llama así; dentro de ese municipio, por puntos. Solo si la cercanía es real:
    el más cercano a ``HOMONIMO_CERCA_M`` o menos y ``HOMONIMO_PROPORCION`` veces más cerca que el primero. Desde
    Zumaia, la parada «Hondarribia» de Arrasate (30 km) no adelanta al municipio de Hondarribia (45 km). Los demás no
    se mueven: los homónimos lejanos no echan de la lista a otros lugares («San Juan de Dios»)."""
    frase = paradas_mod.terminos(texto)
    iguales = [i for i, r in enumerate(res) if paradas_mod.terminos(r['nombre']) == frase]
    if len({res[i].get('municipio') for i in iguales}) < 2:
        return res                                    # no hay nombres repetidos en otro municipio
    lat, lon = cerca
    distancia = {i: red_mod.distancia_m(lat, lon, res[i]['lat'], res[i]['lon']) for i in iguales}
    cercano = min(iguales, key=distancia.get)
    if distancia[cercano] > HOMONIMO_CERCA_M or distancia[cercano] * HOMONIMO_PROPORCION > distancia[iguales[0]]:
        return res
    suben = [i for i in iguales if res[i].get('municipio') == res[cercano].get('municipio')]
    resto = [r for i, r in enumerate(res) if i not in suben]
    return resto[:iguales[0]] + [res[i] for i in suben] + resto[iguales[0]:]


class FichaEnPreparacion(Exception):
    """La ficha de otro día aún no se puede servir (horarios o red en preparación): 503 con ``Retry-After``."""


class RedEnPreparacion(Exception):
    """La red del día pedido aún no está lista para planificar: 503 con ``Retry-After``; se prepara aparte."""


class Servicio:
    def __init__(self, carpeta_gtfs=None, carpeta_red=None, dsn=None, tiempo_real=True):
        self.carpeta_gtfs = Path(carpeta_gtfs or os.environ.get('PLANIFICADOR_GTFS') or DATOS / 'operadores')
        self.carpeta_red = Path(carpeta_red or DATOS / 'red_multimodal')
        self.dsn = dsn
        self.con_tiempo_real = tiempo_real
        self.lock = threading.Lock()
        self.redes = {}                  # fecha -> red programada
        self.planes = {}                 # fecha -> Planificador sobre la red programada
        self.previsto = None             # (fecha, red prevista, Planificador, instante_utc, resumen)
        self.ultima_revision = None
        self.errores = []
        self.incoherentes = (0, 0)             # (viajes saltados en el último refresco, refrescos seguidos con alguno)
        self.callejero = None
        self._cache_mapa = (None, None)       # (id de la red, lista de paradas para el mapa)
        self.vehiculos = (None, [])            # (instante UTC, trenes con GPS o posición estimada)
        self._geometrias = (None, {})          # (fecha, trazados de los patrones en metros)
        # Las cachés guardan las redes mismas y se comparan con ``is``: un ``id()`` se reutiliza al liberarse la red.
        self._cache_madrugada = None          # (red, red de mañana, tramo de 5 min, red ampliada, su índice)
        self._cache_indice = None             # (red, índice parada -> patrones)
        self.carpeta_callejero = self.carpeta_red.parent / 'callejero'
        self.extracto = osm_mod.Extracto(self.carpeta_red.parent / 'osm')   # el de las capas de vías y bidegorris
        self.error_callejero = None
        self.carpeta_calles = self.carpeta_red.parent / 'calles'
        self.calles = pie_mod.Calles()         # red peatonal (#255); sin ella, los paseos van en línea recta
        self.parar = threading.Event()
        self.avisos = avisos_mod.Avisos(originales=self.carpeta_red.parent / 'avisos')   # obras, desvíos, ascensores
        self.vigencias = vigencia_mod.Vigencias()   # hasta qué día ha publicado horarios cada GTFS (#520)
        self.carpeta_horarios = self.carpeta_red.parent / 'horarios'
        self._horarios = {}              # fecha -> (mtime, horario compacto): como mucho dos en memoria
        self._fichas = {}                # (operador, línea, día, mtime de la red) -> ficha de otro día
        self._lock_fichas = threading.Lock()
        self._resumenes = {}             # fecha -> (mtime, {operador:linea: salidas})
        self._lock_construir = threading.Lock()   # una construcción de red a la vez (memoria acotada)
        self._lock_carga = threading.Lock()       # una carga de red desde disco a la vez
        self._preparando = set()                  # días con su red preparándose en segundo plano
        self._cache_plan_madrugada = None         # (red, red del día siguiente, red ampliada, su Planificador)
        self._uso_plan_madrugada = 0.0            # instante (reloj monótono) del último uso de esa caché
        self._lock_madrugada = threading.Lock()   # una red ampliada a la vez: sin picos de memoria por ráfagas
        self._lock_plan = threading.Lock()        # un Planificador a la vez por red: sin dobles en ráfagas
        self._fallos = {}                         # día -> (fallos seguidos, no reintentar antes de este instante)

    # ------------------------------------------------------------------ red del día
    def ruta(self, dia):
        return self.carpeta_red / f'red-{dia:%Y%m%d}.json.gz'

    def gtfs_mas_reciente(self):
        feeds = gtfs.ultimo_por_carpeta(self.carpeta_gtfs)
        return feeds, max((z.stat().st_mtime for _s, z in feeds.values()), default=0)

    def asegurar_red(self, dia, forzar=False):
        """Construye la red de ``dia`` si falta, es de una versión anterior o hay un GTFS más nuevo que ella."""
        ruta = self.ruta(dia)
        with self._lock_construir:
            feeds, reciente = self.gtfs_mas_reciente()
            if not feeds:
                raise RuntimeError(f'No hay GTFS en {self.carpeta_gtfs}')
            vieja = not ruta.exists() or ruta.stat().st_mtime < reciente or self._version_antigua(ruta)
            if not (forzar or vieja):
                return False
            inicio = time.monotonic()
            red = red_mod.construir(feeds, dia, avisar=lambda t: None)
            red_mod.guardar(red, ruta)
        with self.lock:
            self.redes.pop(dia, None)
            self.planes.pop(dia, None)
            self._purgar_caches()
        log(f"Red del {dia}: {len(red['paradas'])} paradas, "
            f"{sum(len(p['viajes']) for p in red['patrones'])} viajes ({time.monotonic() - inicio:.0f} s)")
        return True

    @staticmethod
    def _version_antigua(ruta):
        """True si la red guardada en ``ruta`` es de una versión anterior a ``red.VERSION`` (se lee solo su cabecera).
        Una red ilegible desde el principio (gzip roto) no cuenta como antigua: la aparta a cuarentena quien la carga
        (``_apartar_si_roto``). Si solo está cortada la cola y la cabecera dice una versión anterior, se rehace encima
        sin pasar por cuarentena: es un derivado del GTFS y se acepta.
        Una red de versión posterior (tras revertir el código) tampoco: la versión anterior del código la acepta."""
        v = red_mod.version_guardada(ruta)
        return v is not None and v < red_mod.VERSION

    def red(self, dia):
        with self.lock:
            if dia in self.redes:
                return self.redes[dia]
        ruta = self.ruta(dia)
        if not ruta.exists():
            self.asegurar_red(dia)
        try:
            red = red_mod.cargar(ruta)
        except Exception:   # noqa: BLE001 - fichero roto (gzip, JSON): se aparta y se rehace
            self._apartar_si_roto(dia)
            self.asegurar_red(dia)
            red = red_mod.cargar(ruta)
        if red.get('version', 1) < red_mod.VERSION:
            self.asegurar_red(dia, forzar=True)
            red = red_mod.cargar(ruta)
        with self.lock:
            return self._en_memoria(dia, red)

    def _en_memoria(self, dia, red):
        """Guarda la red de ``dia`` (con ``self.lock`` tomado) y deja en memoria solo hoy, mañana y los
        ``REDES_EXTRA`` días más recientes; los días pasados salen. Devuelve la red guardada."""
        hoy = date.today()
        if dia in self.redes:
            red = self.redes.pop(dia)                     # la ya cargada gana; pasa a ser la más reciente
        self.redes[dia] = red
        otros = [d for d in self.redes if d not in (hoy, hoy + timedelta(days=1))]
        futuros = [d for d in otros if d >= hoy]
        fuera = [d for d in otros if d < hoy] + futuros[:max(0, len(futuros) - REDES_EXTRA)]
        for d in fuera:
            self.redes.pop(d, None)
            self.planes.pop(d, None)
        self._purgar_caches()
        return red

    def _purgar_caches(self):
        """Con ``self.lock`` tomado: vacía las cachés que retienen una red que ya no está en ``redes`` ni es la
        prevista, para que la memoria quede de verdad en las redes de ``redes`` (más la prevista de hoy)."""
        vigentes = list(self.redes.values())
        if self.previsto is not None:
            vigentes.append(self.previsto[1])

        def vigente(r):
            return any(r is v for v in vigentes)

        c = self._cache_plan_madrugada
        if c is not None and not (vigente(c[0]) and vigente(c[1])):
            self._cache_plan_madrugada = None
        c = self._cache_madrugada
        if c is not None and not (vigente(c[0]) and vigente(c[1])):
            self._cache_madrugada = None
        c = self._cache_indice
        if c is not None and not vigente(c[0]):
            self._cache_indice = None

    def limpiar_caches(self):
        """Vacía las cachés de redes que ya no están en memoria y la de planificar de madrugada si lleva
        ``CACHE_MADRUGADA_S`` sin usarse. La llama el bucle en cada refresco."""
        with self.lock:
            self._purgar_caches()
            if self._cache_plan_madrugada is not None and \
                    time.monotonic() - self._uso_plan_madrugada > CACHE_MADRUGADA_S:
                self._cache_plan_madrugada = None

    def planificador(self, dia):
        red = self.red(dia)
        with self.lock:
            if dia not in self.planes:
                self.planes[dia] = Planificador(red, self.calles)
            return red, self.planes[dia]

    def revisar_redes(self):
        hoy = date.today()
        for dia in (hoy, hoy + timedelta(days=1)):
            self.asegurar_red(dia)
        for ruta in self.carpeta_red.glob('red-*.json.gz'):
            try:
                dia = datetime.strptime(ruta.name[4:12], '%Y%m%d').date()
            except ValueError:
                continue
            if dia < hoy - timedelta(days=CONSERVAR_DIAS) or dia > hoy + timedelta(days=7):
                ruta.unlink(missing_ok=True)
        self.ultima_revision = datetime.now(timezone.utc)

    # ------------------------------------------------------------------ horarios de otro día
    def ruta_horario(self, dia):
        return self.carpeta_horarios / f'horario-{dia:%Y%m%d}.json.gz'

    def ruta_resumen(self, dia):
        return self.carpeta_horarios / f'resumen-{dia:%Y%m%d}.json'

    def asegurar_horario(self, dia):
        """Prepara el horario compacto de ``dia`` si falta, es de otra versión (suya o de la red) o hay un GTFS más
        nuevo."""
        ruta = self.ruta_horario(dia)
        feeds, reciente = self.gtfs_mas_reciente()
        if not feeds:
            raise RuntimeError(f'No hay GTFS en {self.carpeta_gtfs}')
        propia = dia <= date.today() + timedelta(days=1)       # hoy y mañana: su red es de asegurar_red
        red_ok = propia or self._red_al_dia(dia, reciente)
        if red_ok and ruta.exists() and self.ruta_resumen(dia).exists() and ruta.stat().st_mtime >= reciente:
            try:
                resumen = horarios_mod.cargar(self.ruta_resumen(dia))
                if (resumen.get('version'), resumen.get('red')) == (horarios_mod.VERSION, red_mod.VERSION):
                    return False                        # una red de otra versión (#481) también lo rehace
            except (OSError, ValueError):
                pass                                    # resumen roto: se rehace
        inicio = time.monotonic()
        red_dia = self.ruta(dia)
        with self._lock_construir:                      # una construcción a la vez (también las de planificar)
            if self._red_al_dia(dia, reciente):
                red = red_mod.cargar(red_dia)           # hoy y mañana ya tienen su red
            else:
                red = red_mod.construir(feeds, dia, avisar=lambda t: None)
                if dia > date.today() + timedelta(days=1):  # hoy y mañana son de asegurar_red: un solo escritor
                    red_mod.guardar(red, red_dia)       # la ficha de línea de ese día la carga de aquí, sin construir
        horario = horarios_mod.extraer(red)
        version_red = red.get('version', 1)             # la de la red de la que sale, no la del código
        del red
        horarios_mod.guardar(horario, ruta)
        horarios_mod.guardar({'version': horarios_mod.VERSION, 'red': version_red, 'fecha': horario['fecha'],
                              'salidas': horarios_mod.resumen(horario)}, self.ruta_resumen(dia))
        log(f'Horario del {dia}: {len(horario["lineas"])} líneas ({time.monotonic() - inicio:.0f} s)')
        return True

    def _red_al_dia(self, dia, reciente):
        """La red guardada de ``dia`` existe, no es más antigua que el GTFS y es de la versión actual (por su cabecera).
        Si no, ``asegurar_horario`` la rehace (días +2…+7) para que la ficha de línea de ese día se pueda servir."""
        ruta = self.ruta(dia)
        try:
            al_dia = ruta.stat().st_mtime >= reciente
        except OSError:
            return False
        return al_dia and not self._version_antigua(ruta)

    def revisar_horarios(self, hoy=None):
        hoy = hoy or date.today()
        for n in range(horarios_mod.DIAS):
            if self.parar.is_set():
                return
            self.asegurar_horario(hoy + timedelta(days=n))
        for ruta in list(self.carpeta_horarios.glob('horario-*.json.gz')) + list(self.carpeta_horarios.glob('resumen-*.json')):
            try:
                dia = datetime.strptime(ruta.name.split('-', 1)[1][:8], '%Y%m%d').date()
            except ValueError:
                continue
            if not hoy <= dia < hoy + timedelta(days=horarios_mod.DIAS):
                ruta.unlink(missing_ok=True)

    def revisar_vigencia(self, hoy=None):
        """Hasta qué día ha publicado horarios cada GTFS, para los avisos de horarios sin publicar (#520). Solo relee
        los GTFS que han cambiado; deja en el registro una línea por cambio del último día de cada uno."""
        hoy = hoy or date.today()
        antes = {op: r['fin'] for op, r in self.avisos.vigencia.items()}
        resumenes = self.vigencias.actualizar(self.gtfs_mas_reciente()[0], hoy)
        self.avisos.poner_vigencia(resumenes)
        for op, r in sorted(resumenes.items()):
            if antes.get(op, 0) != r['fin']:
                log(f"Vigencia {op}: último día con horario {r['fin'] or '—'}")
        return resumenes

    def bucle_horarios(self):
        while not self.parar.is_set():
            try:
                self.revisar_horarios()
            except Exception as exc:   # noqa: BLE001 - sin horarios de otro día, el resto sigue
                self.errores = (self.errores + [f'{datetime.now():%H:%M:%S} horarios: {type(exc).__name__}: {exc}'])[-10:]
                log('Horarios: ' + traceback.format_exc(limit=3))
            try:
                self.revisar_vigencia()
            except Exception as exc:   # noqa: BLE001 - sin avisos de vigencia, el resto sigue
                self.errores = (self.errores + [f'{datetime.now():%H:%M:%S} vigencia: {type(exc).__name__}: {exc}'])[-10:]
                log('Vigencia: ' + traceback.format_exc(limit=3))
            self.parar.wait(REVISAR_S)

    def _leer_cacheado(self, cache, ruta, maximo):
        mtime = ruta.stat().st_mtime
        with self.lock:
            guardado = cache.get(ruta.name)
            if guardado and guardado[0] == mtime:
                return guardado[1]
        datos = horarios_mod.cargar(ruta)
        with self.lock:
            cache[ruta.name] = (mtime, datos)
            while len(cache) > maximo:
                cache.pop(next(iter(cache)))
        return datos

    def horario(self, operador, linea, dia, hoy=None):
        """Horario de una línea un día (de hoy a ``DIAS - 1`` días vista). None si la línea no existe esos días;
        LookupError si ese día aún no está preparado."""
        hoy = hoy or date.today()
        salidas = []
        for n in range(horarios_mod.DIAS):
            d = hoy + timedelta(days=n)
            ruta = self.ruta_resumen(d)
            if ruta.exists():
                salidas.append((d.isoformat(), self._leer_cacheado(self._resumenes, ruta, horarios_mod.DIAS)['salidas']))
        ruta = self.ruta_horario(dia)
        if not ruta.exists() or dia.isoformat() not in {f for f, _r in salidas}:
            raise LookupError(f'Horario del {dia} aún en preparación')
        return horarios_mod.respuesta(self._leer_cacheado(self._horarios, ruta, 2), salidas, operador, linea)

    # ------------------------------------------------------------------ horas previstas
    def refrescar_previsto(self):
        if not self.con_tiempo_real:
            return
        import psycopg
        from ..persistencia.postgres import conexion_config
        hoy = date.today()
        red = self.red(hoy)
        ahora = datetime.now(timezone.utc)
        with psycopg.connect(self.dsn or conexion_config(), autocommit=True, connect_timeout=10,
                             options='-c default_transaction_read_only=on -c timezone=UTC -c statement_timeout=20000') as con:
            prev = previsto.recoger(con, ahora, avisar=log)
            filas_gps = vehiculos_mod.leer_gps(con, ahora)
            try:                    # avisos de Renfe en Gipuzkoa (si falla, se quedan los últimos)
                self.avisos.poner_renfe(avisos_mod.avisos_renfe(avisos_mod.leer_renfe(con, ahora), red['paradas'], ahora))
            except Exception as e:  # noqa: BLE001
                log(f'Avisos de Renfe: {type(e).__name__}: {e}')
        red_prevista = previsto.aplicar(red, prev, ahora)
        plan = Planificador(red_prevista, self.calles)
        if self._geometrias[0] != hoy:
            self._geometrias = (hoy, {})
        local = ahora.astimezone(previsto.LOCAL)
        ahora_s = local.hour * 3600 + local.minute * 60 + local.second
        incoherentes = []
        trenes = (vehiculos_mod.con_gps(red_prevista, filas_gps, ahora, ahora_s)
                  + vehiculos_mod.estimados(red_prevista, ahora_s, self._geometrias[1], incoherentes=incoherentes,
                                            ahora=ahora))
        if incoherentes:
            log(f'Viajes incoherentes saltados: {len(incoherentes)}; p. ej. {incoherentes[0][0]}:{str(incoherentes[0][1])[:60]}')
        self.incoherentes = (len(incoherentes), self.incoherentes[1] + 1 if incoherentes else 0)
        try:                        # por dónde va cada tren hasta su próxima estación (si falla, el mapa sigue igual)
            vehiculos_mod.con_siguiente(red_prevista, tramos_mod.Indice(red_prevista), trenes, ahora_s)
        except Exception as e:      # noqa: BLE001
            log(f'Sin tramo hasta la siguiente estación: {e}')
        with self.lock:
            self.previsto = (hoy, red_prevista, plan, ahora, red_prevista['tiempo_real'])
            self.vehiculos = (ahora, trenes)
            self._purgar_caches()                   # la prevista anterior ya no debe quedar retenida

    def bucle(self):
        siguiente_revision = 0.0
        while not self.parar.is_set():
            try:
                if time.monotonic() >= siguiente_revision:
                    self.revisar_redes()
                    siguiente_revision = time.monotonic() + REVISAR_S
                self.refrescar_previsto()
                self.limpiar_caches()
            except Exception as exc:   # noqa: BLE001 - el servicio sigue con lo último que tenga
                self.errores = (self.errores + [f'{datetime.now():%H:%M:%S} {type(exc).__name__}: {exc}'])[-10:]
                log('Error: ' + traceback.format_exc(limit=3))
            self.parar.wait(REFRESCO_S)

    def actualizar_callejero(self):
        """Carga el callejero si existe y lo rehace si tiene más de una semana, con el extracto compartido (#241)."""
        ruta = self.carpeta_callejero / 'callejero.json.gz'
        try:
            if ruta.exists() and self.callejero is None:
                self.callejero = callejero_mod.cargar(ruta)
                log(f"Callejero cargado: {len(self.callejero['entradas'])} entradas")
            viejo = (not ruta.exists() or time.time() - ruta.stat().st_mtime > callejero_mod.MAX_EDAD_DIAS * 86400
                     or (self.callejero or {}).get('version', 1) < callejero_mod.VERSION)   # de una versión anterior
            if viejo:
                with osm_mod.UNA_A_LA_VEZ:            # una lectura del extracto a la vez, también con las capas
                    pbf = self.extracto.asegurar()
                    nuevo = callejero_mod.construir(pbf, avisar=log)
                callejero_mod.guardar(nuevo, ruta)
                (self.carpeta_callejero / 'pais-vasco.osm.pbf').unlink(missing_ok=True)   # la copia propia de antes
                self.callejero = callejero_mod.cargar(ruta)
                log(f"Callejero construido: {len(self.callejero['entradas'])} entradas")
            self.error_callejero = None
        except Exception as exc:   # noqa: BLE001 - sin callejero se buscan solo paradas
            self.error_callejero = f'{type(exc).__name__}: {exc}'
            self.errores = (self.errores + [f'{datetime.now():%H:%M:%S} callejero: {self.error_callejero}'])[-10:]
            log('Callejero: ' + traceback.format_exc(limit=3))

    def actualizar_calles(self):
        """Carga la red peatonal si existe y la rehace si tiene más de una semana (#255). Si falla, los paseos siguen
        en línea recta con el grafo que hubiera, y queda el error en ``/api/v1/estado``."""
        ruta = self.carpeta_calles / pie_mod.ARCHIVO
        try:
            if ruta.exists() and self.calles.grafo is None:
                try:
                    self.calles.grafo = pie_mod.Grafo.cargar(ruta)
                    log(f'Calles cargadas: {self.calles.grafo.vertices} vértices')
                except (OSError, pie_mod.GrafoInvalido) as exc:
                    # truncado o con basura (corte de luz): se aparta, sin borrarlo, y se rehace en esta misma pasada
                    self._apartar_calles(ruta, exc)
            if not ruta.exists() or time.time() - ruta.stat().st_mtime > pie_mod.MAX_EDAD_DIAS * 86400:
                with osm_mod.UNA_A_LA_VEZ:            # una lectura del extracto a la vez, también con las capas
                    pbf = self.extracto.asegurar()
                    pie_mod.construir_y_guardar(pbf, ruta, avisar=log)
                try:
                    nuevas = pie_mod.Calles(pie_mod.Grafo.cargar(ruta))   # el construido se suelta: ocupa menos
                except pie_mod.GrafoInvalido as exc:
                    self._apartar_calles(ruta, exc)
                    raise
                self.calles.transbordos, self.calles.grafo = {}, nuevas.grafo
            self._precalentar_calles()
            self.calles.error = None
        except Exception as exc:   # noqa: BLE001 - sin grafo, los paseos van en línea recta
            self.calles.error = f'{type(exc).__name__}: {exc}'
            self.errores = (self.errores + [f'{datetime.now():%H:%M:%S} calles: {self.calles.error}'])[-10:]
            log('Calles (paseos en línea recta): ' + traceback.format_exc(limit=3))

    @staticmethod
    def _apartar_calles(ruta, exc):
        aparte = ruta.with_name(ruta.name + '.corrupto')
        ruta.replace(aparte)
        log(f'Calles: {ruta.name} no se puede usar ({type(exc).__name__}: {exc}); apartado en {aparte.name}')

    def _precalentar_calles(self):
        """Pega a la calle las paradas de las redes en memoria (la primera consulta no paga ~1 ms por parada) y mide
        por la calle sus transbordos (~3 s de CPU la primera vez; luego solo los nuevos). Los planificadores ya hechos
        se rehacen para que los usen."""
        grafo = self.calles.grafo
        if grafo is None:
            return
        with self.lock:
            redes = list(self.redes.values())
        nuevos = 0
        for red in redes:
            for p in red['paradas'].values():
                grafo.pegar(p['lat'], p['lon'])
            nuevos += self.calles.medir_transbordos(red, self.parar)
        if nuevos:
            with self.lock:
                self.planes.clear()
            log(f'Calles: {nuevos} transbordos medidos por la calle')

    def estado_calles(self):
        g = self.calles.grafo
        info = g.info if g is not None else {}
        return {'generado_utc': info.get('generado_utc'), 'datos_osm_utc': info.get('datos_osm_utc'),
                'vertices': g.vertices if g is not None else None, 'ultimo_error': self.calles.error}

    def bucle_callejero(self):
        """Callejero y red peatonal de OpenStreetMap: se cargan si existen y se rehacen cada semana."""
        while not self.parar.is_set():
            self.actualizar_callejero()
            self.actualizar_calles()
            self.parar.wait(6 * 3600)

    def estado_callejero(self):
        """Fechas y último error del callejero, para vigilar que se renueva (``/api/v1/estado``)."""
        ruta = self.carpeta_callejero / 'callejero.json.gz'
        c = self.callejero or {}
        generado = c.get('generado_utc')
        if not generado and ruta.exists():          # los de antes de #241 no lo guardaban
            generado = datetime.fromtimestamp(ruta.stat().st_mtime, timezone.utc).isoformat(timespec='seconds')
        return {'generado_utc': generado, 'datos_osm_utc': c.get('datos_osm_utc'), 'ultimo_error': self.error_callejero}

    def arrancar(self):
        threading.Thread(target=self.bucle, daemon=True).start()
        threading.Thread(target=self.bucle_callejero, daemon=True).start()
        threading.Thread(target=self.bucle_horarios, daemon=True).start()

    # ------------------------------------------------------------------ consultas
    def con_previsiones(self, dia):
        """(red, planificador, info_tiempo_real) para ``dia``: con horas previstas si es hoy y están al día."""
        with self.lock:
            p = self.previsto
        if p and p[0] == dia and (datetime.now(timezone.utc) - p[3]).total_seconds() < 5 * REFRESCO_S:
            return p[1], p[2], {'instante_utc': p[3].isoformat(timespec='seconds'), **p[4]}
        red, plan = self.planificador(dia)
        return red, plan, None

    def _red_lista(self, dia):
        """Red de ``dia`` desde memoria o desde su fichero si es de la versión actual y no más antigua que el GTFS;
        None si hay que prepararla. Nunca construye."""
        with self.lock:
            if dia in self.redes:
                return self.redes[dia]
        ruta = self.ruta(dia)
        try:
            mtime = ruta.stat().st_mtime
        except OSError:
            return None
        if mtime < self.gtfs_mas_reciente()[1]:
            return None
        with self._lock_carga:
            with self.lock:
                if dia in self.redes:
                    return self.redes[dia]
            try:
                red = red_mod.cargar(ruta)
                version = red.get('version', 1)
            except Exception:   # noqa: BLE001 - roto (gzip, deflate, JSON o no es una red): se aparta y rehace aparte
                return None
            if version < red_mod.VERSION:
                return None
            with self.lock:
                return self._en_memoria(dia, red)

    def ruta_cuarentena(self, dia):
        return self.carpeta_red / 'cuarentena' / f'red-{dia:%Y%m%d}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.json.gz'

    def _apartar_si_roto(self, dia):
        """Si el fichero de la red de ``dia`` no se puede leer, lo mueve a ``cuarentena/`` (no se borra: queda para
        examinarlo) para que se reconstruya. Bajo ``_lock_construir``: no aparta una red que se está escribiendo.
        Devuelve True si lo ha apartado."""
        ruta = self.ruta(dia)
        with self._lock_construir:
            if not ruta.exists():
                return False
            try:
                red_mod.cargar(ruta).get('version')
                return False
            except Exception as exc:   # noqa: BLE001 - cualquier fallo de lectura es «roto»
                destino = self.ruta_cuarentena(dia)
                destino.parent.mkdir(parents=True, exist_ok=True)
                os.replace(ruta, destino)
                log(f'Red del {dia} rota ({type(exc).__name__}: {exc}): apartada en {destino}')
                return True

    def _preparar_aparte(self, dia):
        """Prepara la red de ``dia`` en un hilo (uno por día a la vez) y la deja cargada para el siguiente intento.

        Si falla, no se vuelve a lanzar hasta pasada una espera que empieza en ``ESPERA_FALLO_S`` y se dobla con cada
        fallo seguido hasta ``ESPERA_FALLO_MAX_S`` (cada intento ocupa ``_lock_construir`` ≈19 s)."""
        ahora = time.monotonic()
        with self.lock:
            if dia in self._preparando or ahora < self._fallos.get(dia, (0, 0.0))[1]:
                return
            self._preparando.add(dia)

        def tarea():
            try:
                if self._red_lista(dia) is None:
                    self._apartar_si_roto(dia)
                    ruta = self.ruta(dia)
                    # al día con el GTFS pero no se pudo cargar (versión antigua): se rehace igualmente
                    forzar = ruta.exists() and ruta.stat().st_mtime >= self.gtfs_mas_reciente()[1]
                    self.asegurar_red(dia, forzar=forzar)
                    self._red_lista(dia)
                with self.lock:
                    self._fallos.pop(dia, None)
            except Exception as exc:   # noqa: BLE001 - se reintenta en una petición posterior, tras la espera
                with self.lock:
                    n = self._fallos.get(dia, (0, 0.0))[0] + 1
                    espera = min(ESPERA_FALLO_S * 2 ** (n - 1), ESPERA_FALLO_MAX_S)
                    self._fallos = {d: f for d, f in self._fallos.items() if d >= date.today()}
                    self._fallos[dia] = (n, time.monotonic() + espera)
                self.errores = (self.errores + [f'{datetime.now():%H:%M:%S} red del {dia}: {type(exc).__name__}: {exc}'])[-10:]
                log(f'Red del {dia} para planificar (fallo {n}, siguiente intento en {espera} s): '
                    + traceback.format_exc(limit=3))
            finally:
                with self.lock:
                    self._preparando.discard(dia)

        threading.Thread(target=tarea, daemon=True, name=f'red-{dia}').start()

    def _plan_de(self, dia, red):
        """Planificador de ``red`` (la de ``dia``), construido una sola vez aunque lleguen peticiones a la vez."""
        with self.lock:
            plan = self.planes.get(dia)
        if plan is not None and plan.red is red:
            return plan
        with self._lock_plan:                       # no ``self.lock``: el resto de consultas sigue mientras
            with self.lock:
                plan = self.planes.get(dia)
            if plan is None or plan.red is not red:
                plan = Planificador(red, self.calles)
                with self.lock:
                    if self.redes.get(dia) is red:
                        self.planes[dia] = plan
        return plan

    def para_planificar(self, dia, salida_s):
        """(red, planificador, info_tiempo_real) para planificar ``dia`` desde ``salida_s`` (segundos desde la
        medianoche de ``dia``).

        - Horas previstas solo si ``dia`` es hoy y están al día; otro día, solo horario programado (``info`` None).
        - Nunca construye una red: si la de ``dia`` no está lista, ``RedEnPreparacion`` y se prepara aparte.
        - Desde las 20:00 suma los viajes del día siguiente que salen antes de las 04:00 (los búhos de Dbus son del
          día de servicio siguiente, 00:05–04:00), con horas a partir de 24:00, igual que las salidas de la parada.
          La red del día siguiente solo se usa si está en memoria o se puede cargar sin pasar del límite de días."""
        hoy = date.today()
        with self.lock:
            p = self.previsto
        if dia == hoy and p and p[0] == dia and (datetime.now(timezone.utc) - p[3]).total_seconds() < 5 * REFRESCO_S:
            red, plan, info = p[1], p[2], {'instante_utc': p[3].isoformat(timespec='seconds'), **p[4]}
        else:
            red = self._red_lista(dia)
            if red is None:
                self._preparar_aparte(dia)
                raise RedEnPreparacion(f'Red del {dia} en preparación')
            plan, info = self._plan_de(dia, red), None
        if salida_s + VENTANA_PLAN_S <= 86400:
            return red, plan, info
        try:
            siguiente = dia + timedelta(days=1)
            with self.lock:
                manana = self.redes.get(siguiente)
            if manana is None and dia in (hoy, hoy + timedelta(days=1)):   # cabe sin echar la red de ``dia``
                manana = self._red_lista(siguiente)
            if manana is None:
                return red, plan, info
            with self._lock_madrugada:
                c = self._cache_plan_madrugada
                if c is None or c[0] is not red or c[1] is not manana:
                    ampliada = paradas_mapa.con_madrugada(red, manana, 86400, MADRUGADA_PLAN_S)
                    c = (red, manana, ampliada, Planificador(ampliada, self.calles))
                with self.lock:
                    self._uso_plan_madrugada = time.monotonic()
                    self._cache_plan_madrugada = c
                    self._purgar_caches()           # si entretanto ``red`` o ``manana`` salieron, no se guarda
            return c[2], c[3], info
        except Exception as exc:   # noqa: BLE001 - sin la madrugada siguiente, el día sigue planificándose
            log(f'Madrugada del día siguiente para planificar: {type(exc).__name__}: {exc}')
        return red, plan, info

    def lugar(self, lid):
        """El lugar ``lid`` del buscador (red de hoy, la de ``lugares``) o de otra red en memoria; None si no está.
        No construye ni carga redes: un id que da el buscador está en la red de hoy, que ya está en memoria. También
        mira la prevista: justo tras un GTFS nuevo, ``asegurar_red`` saca hoy de ``redes`` hasta la siguiente carga."""
        hoy = date.today()
        with self.lock:
            redes = [self.redes[hoy]] if hoy in self.redes else []
            if self.previsto is not None and self.previsto[0] == hoy:
                redes.append(self.previsto[1])
            redes += [r for d, r in sorted(self.redes.items(), reverse=True) if d != hoy]
        for red in redes:
            l = red.get('lugares', {}).get(lid)
            if l:
                return dict(l, id=lid)
        return None

    def lugares(self, texto, n=8, red=None, cerca=None):
        """Paradas y estaciones (con sus líneas) y, del callejero, calles, barrios, municipios y lugares de interés.

        Con ``cerca`` (lat, lon del usuario o del origen), si lo buscado se llama exactamente igual en varios
        municipios («Anoeta», el pueblo y el barrio de Donostia), los del municipio más cercano suben al primer puesto
        de ese nombre cuando están cerca de verdad (``homonimos_por_cercania``, #235). Los demás no cambian de orden."""
        red = red or self.red(date.today())
        pedidos = n if cerca is None else max(n, CANDIDATOS_CERCA)
        res = [{'valor': l['id'], 'id': l['id'], 'nombre': l['nombre'], 'municipio': l['municipio'], 'tipo': l['tipo'],
                'lat': round(l['lat'], 6), 'lon': round(l['lon'], 6), 'modos': l['modos'], 'puntos': l['puntos'],
                'operadores': [paradas_mod.OPERADOR_NOMBRE.get(o, 'Lurraldebus' if o.startswith('lurraldebus') else o)
                               for o in l['operadores']]}
               for l in paradas_mod.buscar(red, texto, pedidos)]
        res += [dict(c, operadores=[]) for c in callejero_mod.buscar(self.callejero, texto, pedidos)]
        res.sort(key=lambda x: -x['puntos'])
        if cerca is not None:
            res = homonimos_por_cercania(res, texto, cerca)
        return res[:n]

    def paradas_mapa(self):
        """(fecha, [[id, nombre, municipio, lat, lon, grupo, tipo]]) de todas las paradas de hoy."""
        red = self.red(date.today())
        if self._cache_mapa[0] != id(red):
            self._cache_mapa = (id(red), paradas_mapa.lista(red))
        return red['fecha'], self._cache_mapa[1]

    def lineas(self, grupo=None, dias=1):
        """Líneas con servicio hoy (de un grupo de operadores si se pide).

        Con ``dias`` > 1 (hasta ``horarios.DIAS``) suma las que solo circulan otros días de esa ventana (los búhos,
        de fin de semana) y cada línea lleva ``dias`` (fechas con servicio) y ``servicio_hoy``."""
        red = self.red(date.today())
        clave = (id(red), grupo)
        if getattr(self, '_cache_lineas', (None, None))[0] != clave:
            self._cache_lineas = (clave, lineas_mod.lista(red, grupo))
        base = self._cache_lineas[1]
        if dias <= 1:
            return red['fecha'], base
        hoy = date.today()
        por_dia = {}
        for n in range(min(dias, horarios_mod.DIAS)):
            d = hoy + timedelta(days=n)
            ruta = self.ruta_resumen(d)
            if ruta.exists():
                por_dia[d] = self._leer_cacheado(self._resumenes, ruta, horarios_mod.DIAS)['salidas']
        salida = {(l['operador'], l['linea']): dict(l, servicio_hoy=True, dias=[]) for l in base}
        for d, salidas in por_dia.items():
            for clave_l, viajes in salidas.items():
                operador, _, linea = clave_l.partition(':')
                if not viajes or (grupo and paradas_mapa.grupo(operador) != grupo):
                    continue
                l = salida.get((operador, linea))
                if l is None:
                    l = salida[(operador, linea)] = {
                        'operador': operador, 'grupo': paradas_mapa.grupo(operador), 'linea': linea, 'nombre': '',
                        'color': None, 'modo': 'bus', 'destinos': [], 'viajes': 0, 'servicio_hoy': False, 'dias': []}
                l['dias'].append(d.isoformat())
        for l in salida.values():
            if l['servicio_hoy'] and hoy.isoformat() not in l['dias']:
                l['dias'].insert(0, hoy.isoformat())
        return red['fecha'], sorted(salida.values(),
                                    key=lambda l: (l['grupo'], lineas_mod.orden_natural(l['linea']), l['operador']))

    def _red_manana_lista(self):
        """La red de mañana solo si ya está en memoria o su fichero es de la versión actual; nunca la construye ni la
        reconstruye (una petición no debe pagar ese coste ni competir con ``asegurar_red``)."""
        manana = date.today() + timedelta(days=1)
        with self.lock:
            if manana in self.redes:
                return self.redes[manana]
        ruta = self.ruta(manana)
        if not ruta.exists():
            return None
        red = red_mod.cargar(ruta)
        if red.get('version', 1) < red_mod.VERSION:
            return None
        with self.lock:
            return self.redes[manana] if manana in self.redes else self._en_memoria(manana, red)

    def _con_madrugada(self, red, ahora_s):
        """(red efectiva, índice o None): ``red`` más los viajes de madrugada de mañana si la ventana de salidas cruza
        la medianoche (búhos).

        No construye la red de mañana: si no está lista (ausente o de versión antigua), se queda como hasta ahora.
        La red ampliada y su índice se guardan por tramos de 5 minutos para no recalcularlos en cada petición."""
        if ahora_s + paradas_mapa.VENTANA_S <= 86400:
            return red, None
        try:
            manana = self._red_manana_lista()
            if manana is None:
                return red, None
            tramo = ahora_s // 300
            c = self._cache_madrugada                     # una sola lectura: hay hilos
            if c is None or c[0] is not red or c[1] is not manana or c[2] != tramo:
                ampliada = paradas_mapa.con_madrugada(red, manana, (tramo + 1) * 300)
                c = self._cache_madrugada = (red, manana, tramo, ampliada, paradas_mapa.indice(ampliada))
            return c[3], c[4]
        except Exception as exc:   # noqa: BLE001 - sin la red de mañana, las salidas de hoy siguen
            log(f'Red de mañana para la madrugada: {type(exc).__name__}: {exc}')
        return red, None

    def linea(self, operador, linea, ahora=None):
        """Detalle de una línea con próximas salidas previstas donde hay tiempo real; None si no existe.

        Lleva ``fecha`` (día del horario mostrado) y ``servicio_hoy``. Si hoy no tiene viajes (búhos de fin de semana),
        es la ficha del próximo día con servicio de la ventana de horarios, solo con horario programado."""
        red, _plan, _info = self.con_previsiones(date.today())
        ahora = ahora or datetime.now(previsto.LOCAL)
        ahora_s = ahora.hour * 3600 + ahora.minute * 60 + ahora.second
        d = lineas_mod.detalle(self._con_madrugada(red, ahora_s)[0], operador, linea, ahora_s)
        if d is not None:
            return horarios_mod.con_estimado(dict(d, fecha=ahora.date().isoformat(), servicio_hoy=True), red, operador)
        return self._linea_otro_dia(operador, linea, ahora.date())

    def _linea_otro_dia(self, operador, linea, hoy):
        """Ficha programada del primer día posterior con servicio de la línea, o None.

        Coste acotado: el día se elige con los resúmenes de horarios (ya preparados y cacheados). La petición nunca
        construye una red: solo carga la guardada por ``asegurar_horario`` si existe, es de la versión actual y no es
        más antigua que el GTFS; si no, ``FichaEnPreparacion`` (503 con ``Retry-After``). En memoria queda la ficha (no la
        red), por línea, día y mtime del fichero; sin ``proximas``: en otro día no hay «próximas»."""
        clave = f'{operador}:{linea}'
        faltan = False
        for n in range(1, horarios_mod.DIAS):
            dia = hoy + timedelta(days=n)
            ruta = self.ruta_resumen(dia)
            try:
                if not ruta.exists():
                    faltan = True
                    continue
                viajes = self._leer_cacheado(self._resumenes, ruta, horarios_mod.DIAS)['salidas'].get(clave)
            except (OSError, ValueError):
                faltan = True
                continue
            if not viajes:
                continue
            return self._ficha_de_dia(operador, linea, dia)
        if faltan:       # aún se preparan los horarios (tras arrancar): no afirmar «sin servicio»
            raise FichaEnPreparacion('Resúmenes de horarios aún en preparación')
        return None

    def _ficha_de_dia(self, operador, linea, dia):
        ruta = self.ruta(dia)
        try:
            mtime = ruta.stat().st_mtime
        except OSError:
            raise FichaEnPreparacion(f'Red del {dia} aún en preparación') from None
        if mtime < self.gtfs_mas_reciente()[1]:
            raise FichaEnPreparacion(f'Red del {dia} más antigua que el GTFS')
        k = (operador, linea, dia, mtime)
        with self.lock:
            if k in self._fichas:
                return self._fichas[k]
        with self._lock_fichas:                       # una carga de red a la vez: memoria acotada en el contenedor
            with self.lock:
                if k in self._fichas:
                    return self._fichas[k]
            red = red_mod.cargar(ruta)
            if red.get('version', 1) < red_mod.VERSION:
                raise FichaEnPreparacion(f'Red del {dia} de versión antigua')
            d = lineas_mod.detalle(red, operador, linea, 0, proximas=0)
            ficha = None if d is None else horarios_mod.con_estimado(dict(d, fecha=dia.isoformat(), servicio_hoy=False),
                                                                     red, operador)
            del red
            with self.lock:
                self._fichas[k] = ficha
                while len(self._fichas) > 32:
                    self._fichas.pop(next(iter(self._fichas)))
            return ficha

    def estaciones(self, grupo):
        """Estaciones (por nombre) con servicio hoy del grupo; se calcula una vez por red."""
        red = self.red(date.today())
        cache = getattr(self, '_cache_estaciones', {})
        if cache.get('red') != id(red):
            cache = {'red': id(red)}
            self._cache_estaciones = cache
        if grupo not in cache:
            cache[grupo] = directos_mod.estaciones(red, grupo)
        return cache[grupo]

    def directos(self, grupo, desde, hasta, ahora=None, cerca=None):
        """Próximos viajes directos entre dos estaciones, con hora prevista donde hay tiempo real."""
        red, _plan, _info = self.con_previsiones(date.today())
        ahora = ahora or datetime.now(previsto.LOCAL)
        return directos_mod.buscar(red, grupo, desde, hasta, ahora.hour * 3600 + ahora.minute * 60 + ahora.second,
                                   est=self.estaciones(grupo),
                                   otros={g: self.estaciones(g) for g in ('euskotren', 'renfe', 'lurraldebus') if g != grupo},
                                   cerca=cerca)

    def tramo(self, viaje, parada, lat=None, lon=None, ahora=None, desde=None):
        """Recorrido del vehículo del ``viaje`` hasta ``parada`` por su trazado (hora prevista donde hay tiempo real)."""
        red, _plan, _info = self.con_previsiones(date.today())
        ahora = ahora or datetime.now(previsto.LOCAL)
        red = self._con_madrugada(red, ahora.hour * 3600 + ahora.minute * 60 + ahora.second)[0]   # búhos «@manana»
        c = getattr(self, '_cache_tramos', None)         # una sola lectura: hay hilos
        if c is None or c[0] is not red:
            c = self._cache_tramos = (red, tramos_mod.Indice(red))
        ahora_s = ahora.hour * 3600 + ahora.minute * 60 + ahora.second
        if lat is None or lon is None:                 # sin posición del vehículo: el trazado según horario
            return tramos_mod.programado(red, c[1], viaje, parada, ahora_s)
        return tramos_mod.tramo(red, c[1], viaje, parada, lat, lon,
                                ahora.hour * 3600 + ahora.minute * 60 + ahora.second, desde=desde)

    def favoritas(self, pedidas, lat=None, lon=None, ahora=None):
        """Parada más cercana y próximas salidas (previstas donde hay tiempo real) de cada línea favorita."""
        red, _plan, _info = self.con_previsiones(date.today())
        ahora = ahora or datetime.now(previsto.LOCAL)
        return lineas_mod.favoritas(red, pedidas, lat, lon, ahora.hour * 3600 + ahora.minute * 60 + ahora.second)

    def salidas_parada(self, pid, ahora=None):
        """(parada, [salidas por línea]) con horas previstas donde hay tiempo real, o None si no existe. La parada
        es una copia con ``lineas_parada`` (``paradas_mapa.lineas_parada``)."""
        red, _plan, _info = self.con_previsiones(date.today())
        p = paradas_mapa.parada(red, pid)                 # también sin ningún viaje hoy (#520)
        if p is None:
            return None
        # copia con todas sus líneas, circulen o no hoy: la ficha empareja con ellas los avisos (#520)
        p = dict(p, lineas_parada=paradas_mapa.lineas_parada(red, pid, lineas_mod.orden_natural))
        ahora = ahora or datetime.now(previsto.LOCAL)
        ahora_s = ahora.hour * 3600 + ahora.minute * 60 + ahora.second
        red, idx = self._con_madrugada(red, ahora_s)
        if idx is None:
            c = self._cache_indice                        # una sola lectura: hay hilos
            if c is None or c[0] is not red:
                c = self._cache_indice = (red, paradas_mapa.indice(red))
            idx = c[1]
        grupos = [horarios_mod.con_estimado(dict(g), red, g['operador'])     # festivo estimado (#494)
                  for g in paradas_mapa.salidas(red, pid, ahora_s, idx)]
        return p, grupos, ahora_s

    def estado(self):
        with self.lock:
            p = self.previsto
            redes = sorted(str(d) for d in self.redes)
        return {'ok': bool(redes or p), 'redes_en_memoria': redes,
                'callejero': len(self.callejero['entradas']) if self.callejero else None,
                'osm': {'callejero': self.estado_callejero(), 'calles': self.estado_calles()},
                'ultima_revision_utc': self.ultima_revision.isoformat(timespec='seconds') if self.ultima_revision else None,
                'tiempo_real': ({'instante_utc': p[3].isoformat(timespec='seconds'), **p[4]} if p else None),
                'viajes_incoherentes': {'ultimo_refresco': self.incoherentes[0], 'refrescos_seguidos': self.incoherentes[1]},
                'sano': self.incoherentes[1] < INCOHERENTES_SEGUIDOS,
                'errores': self.errores}
