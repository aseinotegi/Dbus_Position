"""Recopilación continua de la red de transporte (Gipuzkoa + Renfe Cercanías) para el histórico multimodal.

Uso:  python -m plataforma recopilar                       # Gipuzkoa + Renfe Cercanías San Sebastián
      python -m plataforma recopilar --operadores todos     # los 35 operadores de Euskadi
      python -m plataforma recopilar --renfe-nucleos 61,60  # Cercanías San Sebastián y Bilbao
      python -m plataforma recopilar --una-ronda            # una consulta de cada feed (prueba)
      python -m plataforma recopilar --estado               # resumen de lo recogido y sale

Con --almacen=postgres guarda lo interpretado en el esquema de --servicio. En datos/red/ conserva
brutos/, gtfs/ y estado.json. El modo SQLite sigue disponible para auditorías locales antiguas.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..comun.config import DATOS
from ..comun.identidad import USER_AGENT
from . import gtfs_rt
from .moveuskadi import iso
from . import catalogo, servicios
from .almacen_red import AlmacenRed
from .buzon import Buzon, escribir_atomico, origen_del_fallo

RED = DATOS / 'red'
MAX_BYTES = {'gtfs': 200_000_000, 'netex': 200_000_000}
EXTENSION = {'posiciones': '.pb', 'previsiones': '.pb', 'alertas': '.pb', 'siri_et': '.xml', 'siri_sx': '.xml',
             'siri_vm': '.xml'}


def ahora():
    return datetime.now(timezone.utc)


# Feeds que se publican a ritmo fijo (Dbus escribe posiciones y previsiones cada ~120 s). Leídos cada `cadencia`, el
# dato espera de media media cadencia a que lo recojamos; aprendiendo su ritmo por la hora de escritura del fichero
# (Last-Modified), se espera hasta poco antes de la siguiente y entonces se consulta cada RAPIDO_S hasta que sale.
RITMICOS = ('posiciones', 'previsiones')
RITMO_ESCRITURAS = 4          # escrituras necesarias para fiarse del ritmo (3 intervalos)
RITMO_TOLERANCIA_S = 20       # los intervalos medidos no difieren más que esto (Dbus: 115–128 s)
RITMO_MIN_S = 40              # con publicaciones más seguidas, la cadencia normal ya basta
RAPIDO_S = 3
ADELANTO_S = 10               # se empieza a mirar este tiempo antes de la escritura prevista…
MARGEN_S = 30                 # …y si a los 30 s de lo previsto no ha salido, se vuelve a la cadencia normal


def proxima_consulta(escrituras, ahora_s, cadencia):
    """Segundos hasta la próxima consulta de un feed rítmico. ``escrituras``: epoch de sus últimas Last-Modified."""
    if len(escrituras) >= RITMO_ESCRITURAS:
        intervalos = [b - a for a, b in zip(escrituras, escrituras[1:])][-(RITMO_ESCRITURAS - 1):]
        periodo = sorted(intervalos)[len(intervalos) // 2]
        if periodo >= RITMO_MIN_S and max(intervalos) - min(intervalos) <= RITMO_TOLERANCIA_S:
            siguiente = escrituras[-1] + periodo
            if ahora_s < siguiente - ADELANTO_S:
                return siguiente - ADELANTO_S - ahora_s
            if ahora_s <= siguiente + MARGEN_S:
                return RAPIDO_S
    return cadencia


def anotar_escritura(escrituras, last_modified):
    """Añade la hora de escritura del fichero si es nueva (lista acotada a RITMO_ESCRITURAS)."""
    try:
        t = parsedate_to_datetime(last_modified).timestamp() if last_modified else None
    except (TypeError, ValueError):
        t = None
    if t is None or (escrituras and t <= escrituras[-1]):
        return
    escrituras.append(t)
    del escrituras[:-RITMO_ESCRITURAS]


def descargar_condicional(url, etag=None, last_modified=None, timeout=30, max_bytes=20_000_000):
    """Devuelve (http, cuerpo|None, etag, last_modified). 304 → cuerpo None."""
    cab = {'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity'}
    if etag:
        cab['If-None-Match'] = etag
    if last_modified:
        cab['If-Modified-Since'] = last_modified
    try:
        with catalogo.abrir(Request(url, headers=cab), timeout, urlopen) as r:
            cuerpo = r.read(max_bytes + 1)
            if len(cuerpo) > max_bytes:
                raise ValueError(f'fichero mayor de {max_bytes} bytes')
            return r.status, cuerpo, r.headers.get('ETag'), r.headers.get('Last-Modified')
    except HTTPError as e:
        e.close()
        if e.code == 304:
            return 304, None, etag, last_modified
        raise


class Recolector:
    def __init__(self, args):
        self.args = args
        self.servicio = args.servicio or 'respaldo'
        if args.almacen == 'postgres':
            from ..persistencia.postgres import AlmacenPostgres
            self.almacen = AlmacenPostgres(self.servicio)
        else:
            self.almacen = AlmacenRed(RED / 'red.sqlite')
        self.brutos = None if args.sin_brutos else RED / 'brutos'
        self.buzon = Buzon(RED / 'pendientes')
        self.procesando = threading.RLock()
        self.parar = threading.Event()
        self.lock = threading.Lock()
        self.feeds = []
        self.estado = {}                  # url -> dict de estado
        self.en_curso = set()
        self.indice_actualizado = 0.0
        self.indice_disponible = False
        self.resumen_bd = {}
        self.resumen_t = 0.0
        self.inicio = ahora()
        self.cobertura = {'ok': True}

    # ------------------------------------------------------------------ catálogo
    def actualizar_catalogo(self):
        try:
            indice = catalogo.descargar_indice()
            self.indice_disponible = True
            (RED / 'data-index.json').parent.mkdir(parents=True, exist_ok=True)
            (RED / 'data-index.json').write_text(json.dumps(indice, ensure_ascii=False), encoding='utf-8')
        except (OSError, HTTPException, ValueError) as exc:
            self.indice_disponible = False
            copia = RED / 'data-index.json'
            if not copia.exists():
                print(f'No se pudo descargar el índice de Moveuskadi ({exc}) y no hay copia local.', flush=True)
                indice = {'data': {}}
            else:
                print(f'Índice de Moveuskadi no disponible ({exc}); se usa la copia local.', flush=True)
                indice = json.loads(copia.read_text(encoding='utf-8'))
        nucleos = tuple(n.strip() for n in self.args.renfe_nucleos.split(',') if n.strip())
        opciones = dict(con_siri_vm=self.args.con_siri_vm, con_netex=self.args.con_netex)
        if self.servicio in servicios.SERVICIOS:
            self.cobertura = servicios.cobertura(indice, nucleos, **opciones)
            feeds = servicios.construir(indice, self.servicio, nucleos, **opciones)
        else:
            feeds = catalogo.construir(indice, self.args.operadores, nucleos, **opciones)
        with self.lock:
            previos = {f['url'] for f in self.feeds}
            for f in feeds:
                if f['url'] not in self.estado:
                    # reparto inicial aleatorio para no lanzar todas las descargas a la vez
                    self.estado[f['url']] = {'proxima': time.monotonic() + random.uniform(0, min(f['cadencia'], 20)),
                                             'consultas': 0, 'cambios': 0, 'sin_cambios': 0, 'errores': 0,
                                             'errores_seguidos': 0, 'ultimo_error': None, 'ultimo_ok_utc': None,
                                             'ultimo_cambio_utc': None, 'entidades': None, 'etag': None,
                                             'last_modified': None, 'sha256': None, 'bytes': None,
                                             'escrituras': []}
            self.feeds = feeds
        self.indice_actualizado = time.monotonic()
        nuevos = {f['url'] for f in feeds} - previos
        if nuevos:
            por_tipo = {}
            for f in feeds:
                por_tipo[f['tipo']] = por_tipo.get(f['tipo'], 0) + 1
            print(f'Catálogo: {len(feeds)} feeds de {len({f["operador"] for f in feeds})} operadores · '
                  + ', '.join(f'{t} {n}' for t, n in sorted(por_tipo.items())), flush=True)

    # ------------------------------------------------------------------ una consulta
    def consultar(self, feed):
        est = self.estado[feed['url']]
        t0 = time.monotonic()
        recepcion = ahora()
        est['consultas'] += 1
        try:
            http, cuerpo, etag, lm = descargar_condicional(feed['url'], est['etag'], est['last_modified'],
                                                           timeout=120 if feed['tipo'] in MAX_BYTES else 30,
                                                           max_bytes=MAX_BYTES.get(feed['tipo'], 20_000_000))
            if cuerpo is not None and feed['tipo'] in RITMICOS:
                anotar_escritura(est.setdefault('escrituras', []), lm)
            sha = hashlib.sha256(cuerpo).hexdigest() if cuerpo is not None else est['sha256']
            if cuerpo is None or sha == est['sha256']:
                est['sin_cambios'] += 1
            else:
                self.buzon.encolar(feed, cuerpo, recepcion, http)
            self.reprocesar(feed['url'])
            # Confirmar las cabeceras SOLO después de persistir. Un fallo debe poder reintentarse.
            est.update(errores_seguidos=0, ultimo_error=None, ultimo_ok_utc=iso(recepcion), etag=etag, last_modified=lm)
        except Exception as exc:  # también fallos de persistencia: no dar el feed por guardado
            texto = f'{type(exc).__name__}: {exc}'[:300]
            est.update(errores=est['errores'] + 1,
                       errores_seguidos=est['errores_seguidos'] + 1, ultimo_error=texto)
            try:
                self.almacen.consulta(feed['operador'], feed['tipo'], recepcion, 'error',
                                      getattr(exc, 'code', None), None, None, None, None, None,
                                      int((time.monotonic() - t0) * 1000), texto)
            except Exception:
                pass  # El error original queda en estado.json aunque PostgreSQL esté caído.
            if est['errores_seguidos'] in (1, 10, 100):
                print(f'{datetime.now():%H:%M:%S}  {feed["operador"]} {feed["tipo"]}: {texto}', flush=True)

    def archivar(self, feed, cuerpo, sha, recepcion):
        if self.brutos is None or feed['tipo'] in ('gtfs', 'netex'):
            return
        local = recepcion.astimezone()
        carpeta = self.brutos / feed['operador'] / local.strftime('%Y-%m-%d')
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = f'{feed["tipo"]}-{local:%H%M%S%f}-{sha[:10]}{EXTENSION.get(feed["tipo"], ".bin")}.gz'
        escribir_atomico(carpeta / nombre, (gzip.compress(cuerpo, compresslevel=6, mtime=0),))

    def reprocesar(self, url=None):
        """FIFO de capturas; el fallo de BD deja la captura pendiente, nunca la confirma.

        El candado evita que la recuperación periódica y una descarga procesen el mismo
        archivo a la vez. Un formato inválido se conserva en cuarentena para su revisión.
        """
        with self.procesando:
            for ruta in self.buzon.pendientes(url)[:100]:
                meta = cuerpo = None
                try:
                    meta, cuerpo, recepcion = self.buzon.leer(ruta)
                    feed = meta['feed']
                    entidades, nuevas, hora_feed = self.procesar(feed, cuerpo, meta['sha256'], recepcion)
                except (ValueError, KeyError, TypeError) as exc:
                    self.buzon.rechazar(ruta, f'{type(exc).__name__}: {exc}'[:300], origen_del_fallo(meta, cuerpo))
                    raise ValueError('Captura inválida conservada en cuarentena') from exc
                self.almacen.consulta(feed['operador'], feed['tipo'], recepcion, 'ok', meta['http'],
                                      len(cuerpo), meta['sha256'], hora_feed, entidades, nuevas)
                self.buzon.confirmar(ruta)
                est = self.estado.get(feed['url'])
                if est is not None:
                    est.update(sha256=meta['sha256'], bytes=len(cuerpo), cambios=est['cambios'] + 1,
                               ultimo_cambio_utc=iso(recepcion), entidades=entidades,
                               ultimo_ok_utc=iso(recepcion), errores_seguidos=0, ultimo_error=None)

    def procesar(self, feed, cuerpo, sha, recepcion):
        """Archiva el original y guarda lo interpretado. Devuelve (entidades, nuevas, hora_feed)."""
        tipo = feed['tipo']
        if tipo in ('gtfs', 'netex'):
            carpeta = RED / tipo / feed['operador']
            carpeta.mkdir(parents=True, exist_ok=True)
            fichero = carpeta / f'{recepcion.astimezone():%Y%m%d}-{sha[:10]}.zip'
            if not fichero.exists():
                escribir_atomico(fichero, (cuerpo,))
            if self.almacen.gtfs_version(feed['operador'] + ('' if tipo == 'gtfs' else ':netex'), sha, recepcion,
                                         str(fichero.relative_to(RED)), len(cuerpo)):
                print(f'{datetime.now():%H:%M:%S}  {feed["operador"]}: nueva versión de {tipo.upper()} '
                      f'({len(cuerpo) / 1e6:.1f} MB)', flush=True)
            return None, 1, None
        self.archivar(feed, cuerpo, sha, recepcion)
        if tipo.startswith('siri'):
            return None, None, None             # SIRI: solo el original (se interpretará cuando haga falta)
        cabecera, entidades = gtfs_rt.leer_feed(cuerpo)
        prefijos = feed.get('filtro_viaje')
        if tipo == 'posiciones':
            filas = [f for f in gtfs_rt.posiciones(entidades)
                     if not prefijos or (f['viaje_id'] or '').startswith(prefijos)]
            return len(filas), self.almacen.posiciones(feed['operador'], recepcion, filas), cabecera['hora']
        if tipo == 'previsiones':
            filas = [f for f in gtfs_rt.actualizaciones(entidades)
                     if not prefijos or (f['viaje_id'] or '').startswith(prefijos)]
            return len(filas), self.almacen.previsiones(feed['operador'], recepcion, filas), cabecera['hora']
        if tipo == 'alertas':
            lista = list(gtfs_rt.alertas(entidades))
            return len(lista), self.almacen.alertas(feed['operador'], recepcion, lista), cabecera['hora']
        return None, None, cabecera['hora']

    # ------------------------------------------------------------------ estado
    def escribir_estado(self):
        if hasattr(self.almacen, 'comprobar_exclusiva'):
            self.almacen.comprobar_exclusiva()
        if time.monotonic() - self.resumen_t > 120 or not self.resumen_bd:
            try:
                self.resumen_bd = self.almacen.resumen()
            except Exception as exc:  # noqa: BLE001
                self.resumen_bd = {'error': str(exc)}
            self.resumen_t = time.monotonic()
        with self.lock:
            feeds = [{'operador': f['operador'], 'tipo': f['tipo'], 'cadencia_s': f['cadencia'],
                      **{k: v for k, v in self.estado[f['url']].items() if k not in ('proxima', 'etag', 'escrituras')}}
                     for f in self.feeds]
        ok_reciente = sum(1 for f in feeds if f['ultimo_ok_utc'] and
                          (ahora() - datetime.fromisoformat(f['ultimo_ok_utc'].replace('Z', '+00:00'))).total_seconds() < 600)
        estado = {'actualizado_utc': iso(ahora()), 'inicio_utc': iso(self.inicio), 'feeds_total': len(feeds),
                  'servicio': self.servicio, 'almacen': self.args.almacen, 'almacen_ok': True,
                  'cobertura': self.cobertura, 'feeds_ok_10min': ok_reciente,
                  'cola': self.buzon.estado(),
                  'base_de_datos': self.resumen_bd, 'feeds': feeds}
        if hasattr(self.almacen, 'guardar_estado'):
            try:
                self.almacen.guardar_estado(estado)
            except Exception as exc:
                estado.update(almacen_ok=False, error_almacen=type(exc).__name__)
        tmp = RED / 'estado.json.tmp'
        tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding='utf-8')
        tmp.replace(RED / 'estado.json')

    # ------------------------------------------------------------------ bucle
    def ejecutar(self):
        RED.mkdir(parents=True, exist_ok=True)
        if hasattr(self.almacen, 'adquirir'):
            self.almacen.adquirir()
        self.actualizar_catalogo()
        try:
            self.reprocesar()  # también capturas de fuentes que han desaparecido del catálogo
        except Exception as exc:
            print(f'Recuperación pendiente: {type(exc).__name__}', flush=True)
        print(f'Recopilando en {RED} · brutos {"no" if self.brutos is None else "sí"} · Ctrl+C para parar', flush=True)
        ultimo_estado = 0.0
        ultimo_reintento = time.monotonic()
        with ThreadPoolExecutor(max_workers=self.args.hilos) as pool:
            if self.args.una_ronda:
                list(pool.map(self.consultar, self.feeds))
                self.escribir_estado()
                return 0
            while not self.parar.is_set():
                ahora_m = time.monotonic()
                if ahora_m - ultimo_reintento > 60:
                    try:
                        self.reprocesar()
                    except Exception as exc:
                        print(f'Recuperación pendiente: {type(exc).__name__}', flush=True)
                    ultimo_reintento = time.monotonic()
                if ahora_m - self.indice_actualizado > (24 * 3600 if self.indice_disponible else 120):
                    self.actualizar_catalogo()
                with self.lock:
                    pendientes = [f for f in self.feeds if f['url'] not in self.en_curso
                                  and self.estado[f['url']]['proxima'] <= ahora_m]
                    for f in pendientes:
                        est = self.estado[f['url']]
                        # tras errores seguidos, se espacian los reintentos (hasta 10 min)
                        if est['errores_seguidos']:
                            espera = min(f['cadencia'] * (2 ** min(est['errores_seguidos'], 5)), max(f['cadencia'], 600))
                        elif f['tipo'] in RITMICOS:
                            espera = proxima_consulta(est.get('escrituras') or [], time.time(), f['cadencia'])
                        else:
                            espera = f['cadencia']
                        est['proxima'] = ahora_m + espera
                        self.en_curso.add(f['url'])
                for f in pendientes:
                    pool.submit(self._tarea, f)
                if ahora_m - ultimo_estado > 30:
                    self.escribir_estado()
                    ultimo_estado = ahora_m
                self.parar.wait(0.5)
        self.escribir_estado()
        print('Recopilación detenida.', flush=True)
        return 0

    def _tarea(self, feed):
        try:
            self.consultar(feed)
        except Exception as exc:  # noqa: BLE001 - un fallo inesperado no debe parar la recogida
            print(f'Error inesperado en {feed["operador"]} {feed["tipo"]}: {type(exc).__name__}: {exc}', flush=True)
        finally:
            with self.lock:
                self.en_curso.discard(feed['url'])


def mostrar_estado():
    ruta = RED / 'estado.json'
    if not ruta.exists():
        print('Todavía no hay estado: arranca antes la recopilación.')
        return 1
    e = json.loads(ruta.read_text(encoding='utf-8'))
    print(f'Actualizado {e["actualizado_utc"]} · desde {e["inicio_utc"]} · feeds OK (10 min) {e["feeds_ok_10min"]}/{e["feeds_total"]}')
    bd = e.get('base_de_datos', {})
    print(f'Base de datos: {bd.get("tamano_mb")} MB')
    for clave in ('posiciones', 'previsiones', 'alertas', 'gtfs_versiones'):
        print(f'  {clave}: ' + ', '.join(f'{k} {v}' for k, v in sorted((bd.get(clave) or {}).items())))
    print(f'\n{"Operador":<34} {"Tipo":<12} {"Cambios":>8} {"Sin cambio":>10} {"Errores":>8}  Entidades  Último cambio')
    for f in sorted(e['feeds'], key=lambda f: (f['operador'], f['tipo'])):
        print(f'{f["operador"]:<34} {f["tipo"]:<12} {f["cambios"]:>8} {f["sin_cambios"]:>10} {f["errores"]:>8}  '
              f'{str(f["entidades"] if f["entidades"] is not None else ""):>9}  {f["ultimo_cambio_utc"] or "—"}'
              + (f'  ⚠ {f["ultimo_error"]}' if f['errores_seguidos'] else ''))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--servicio', choices=(*servicios.SERVICIOS, 'respaldo'), default=os.environ.get('SERVICIO'))
    ap.add_argument('--almacen', choices=('sqlite', 'postgres'), default=os.environ.get('ALMACEN', 'sqlite'))
    ap.add_argument('--operadores', default='gipuzkoa', help="'gipuzkoa', 'todos' o carpetas separadas por comas")
    ap.add_argument('--renfe-nucleos', default='61', help="prefijos de núcleo de Cercanías (61 = San Sebastián); '' sin Renfe")
    ap.add_argument('--sin-brutos', action='store_true', help='no archivar los ficheros originales')
    ap.add_argument('--con-siri-vm', action='store_true', help='archivar también SIRI VehicleMonitoring (redundante con GTFS-RT)')
    ap.add_argument('--con-netex', action='store_true', help='descargar también los NeTEx')
    ap.add_argument('--hilos', type=int, default=8)
    ap.add_argument('--una-ronda', action='store_true', help='consulta cada feed una vez y sale')
    ap.add_argument('--estado', action='store_true', help='muestra el estado de la recopilación y sale')
    args = ap.parse_args()
    if args.hilos < 1:
        ap.error('--hilos debe ser positivo')
    if args.estado:
        return mostrar_estado()
    rec = Recolector(args)
    for senal in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(senal, lambda *_: rec.parar.set())
        except (ValueError, OSError):
            pass
    try:
        return rec.ejecutar()
    finally:
        if hasattr(rec.almacen, 'cerrar'):
            rec.almacen.cerrar()
        else:
            rec.almacen.con.close()


if __name__ == '__main__':
    raise SystemExit(main())
