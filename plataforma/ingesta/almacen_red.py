"""Almacén multimodal (``datos/red/red.sqlite``): posiciones, previsiones parada a parada, alertas y GTFS.

Diseño para semanas de recogida desatendida:
* posiciones: una fila por (operador, vehículo, hora GPS); se ignoran repeticiones.
* previsiones: solo se guarda una fila cuando cambia la previsión de (operador, viaje, parada).
* alertas: una fila por versión distinta de cada alerta, con primera y última vez vista.
* consultas: solo descargas con contenido nuevo o con error (las respuestas 304 se cuentan en memoria).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path

from .moveuskadi import iso

ESQUEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
CREATE TABLE IF NOT EXISTS consultas (
    id INTEGER PRIMARY KEY, operador TEXT NOT NULL, feed TEXT NOT NULL, recepcion_utc TEXT NOT NULL,
    estado TEXT NOT NULL, http INTEGER, bytes INTEGER, sha256 TEXT, hora_feed_utc TEXT,
    entidades INTEGER, nuevas INTEGER, duracion_ms INTEGER, error TEXT
);
CREATE INDEX IF NOT EXISTS consultas_op ON consultas(operador, feed, recepcion_utc);
CREATE TABLE IF NOT EXISTS posiciones (
    operador TEXT NOT NULL, vehiculo_id TEXT NOT NULL, gps_utc TEXT NOT NULL, recepcion_utc TEXT NOT NULL,
    ruta TEXT, viaje_id TEXT, sentido INTEGER, inicio TEXT, etiqueta TEXT, lat REAL, lon REAL, rumbo REAL,
    velocidad REAL, parada TEXT, secuencia INTEGER, estado_parada TEXT, ocupacion TEXT, ocupacion_pct INTEGER,
    PRIMARY KEY (operador, vehiculo_id, gps_utc)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS posiciones_viaje ON posiciones(operador, viaje_id, gps_utc);
CREATE TABLE IF NOT EXISTS previsiones (
    operador TEXT NOT NULL, viaje_id TEXT NOT NULL, parada TEXT NOT NULL, recepcion_utc TEXT NOT NULL,
    ruta TEXT, inicio TEXT, secuencia INTEGER, vehiculo_id TEXT, hora_utc TEXT, retraso_viaje INTEGER,
    llegada_retraso INTEGER, llegada_utc TEXT, salida_retraso INTEGER, salida_utc TEXT, relacion INTEGER,
    PRIMARY KEY (operador, viaje_id, parada, recepcion_utc)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS alertas (
    operador TEXT NOT NULL, alerta_id TEXT NOT NULL, version TEXT NOT NULL,
    primera_vista_utc TEXT NOT NULL, ultima_vista_utc TEXT NOT NULL,
    causa TEXT, efecto TEXT, cabecera TEXT, descripcion TEXT, url TEXT,
    periodos TEXT, afectados TEXT, textos TEXT,
    PRIMARY KEY (operador, alerta_id, version)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gtfs_versiones (
    operador TEXT NOT NULL, sha256 TEXT NOT NULL, descargado_utc TEXT NOT NULL, fichero TEXT, bytes INTEGER,
    PRIMARY KEY (operador, sha256)
) WITHOUT ROWID;
"""


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


class AlmacenRed:
    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(str(self.ruta), check_same_thread=False, timeout=60)
        self.con.executescript(ESQUEMA)
        self.ultima_prevision = {}        # (operador, viaje, parada) -> huella de la última previsión guardada
        self.alertas_vistas = {}          # (operador, alerta, versión) -> True

    def consulta(self, operador, feed, recepcion, estado, http=None, bytes_=None, sha256=None, hora_feed=None,
                 entidades=None, nuevas=None, duracion_ms=None, error=None):
        with self.lock:
            self.con.execute(
                'INSERT INTO consultas (operador, feed, recepcion_utc, estado, http, bytes, sha256, hora_feed_utc,'
                ' entidades, nuevas, duracion_ms, error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                (operador, feed, iso(recepcion), estado, http, bytes_, sha256, iso(hora_feed) or None, entidades,
                 nuevas, duracion_ms, error))
            self.con.commit()

    def posiciones(self, operador, recepcion, filas):
        datos = [(operador, f['vehiculo_id'], iso(f['gps'] or recepcion), iso(recepcion), f['ruta'], f['viaje_id'],
                  f['sentido'], f['inicio'], f['etiqueta'], f['lat'], f['lon'], f['rumbo'], f['velocidad'],
                  f['parada'], f['secuencia'], f['estado_parada'], f['ocupacion'], f['ocupacion_pct'])
                 for f in filas if f['vehiculo_id'] and f['lat'] is not None]
        with self.lock:
            antes = self.con.total_changes
            self.con.executemany('INSERT OR IGNORE INTO posiciones VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', datos)
            self.con.commit()
            return self.con.total_changes - antes

    def previsiones(self, operador, recepcion, filas):
        nuevas = []
        for f in filas:
            if not f['viaje_id']:
                continue
            parada = f['parada'] or '*'
            huella = (f['llegada_retraso'], iso(f['llegada']), f['salida_retraso'], iso(f['salida']),
                      f['retraso_viaje'], f['relacion_parada'], f.get('inicio'))  # mismo trip_id, otro día
            clave = (operador, f['viaje_id'], parada)
            if self.ultima_prevision.get(clave) == huella:
                continue
            self.ultima_prevision[clave] = huella
            nuevas.append((operador, f['viaje_id'], parada, iso(recepcion), f['ruta'], f['inicio'], f['secuencia'],
                           f['vehiculo_id'], iso(f['hora']) or None, f['retraso_viaje'], f['llegada_retraso'],
                           iso(f['llegada']) or None, f['salida_retraso'], iso(f['salida']) or None,
                           f['relacion_parada']))
        if len(self.ultima_prevision) > 400000:
            self.ultima_prevision.clear()
        with self.lock:
            self.con.executemany('INSERT OR IGNORE INTO previsiones VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', nuevas)
            self.con.commit()
        return len(nuevas)

    def alertas(self, operador, recepcion, lista):
        nuevas = 0
        with self.lock:
            for a in lista:
                contenido = {k: a[k] for k in ('causa', 'efecto', 'cabecera', 'descripcion', 'url', 'periodos', 'afectados')}
                version = _hash(contenido)
                clave = (operador, a['alerta_id'] or version, version)
                if clave in self.alertas_vistas:
                    self.con.execute('UPDATE alertas SET ultima_vista_utc = ? WHERE operador = ? AND alerta_id = ? AND version = ?',
                                     (iso(recepcion),) + clave)
                    continue
                cur = self.con.execute(
                    'INSERT OR IGNORE INTO alertas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    clave + (iso(recepcion), iso(recepcion), str(a['causa']) if a['causa'] is not None else None,
                             str(a['efecto']) if a['efecto'] is not None else None, a['cabecera'], a['descripcion'],
                             a['url'], json.dumps(a['periodos'], default=iso), json.dumps(a['afectados'], ensure_ascii=False),
                             json.dumps(a['textos'], ensure_ascii=False)))
                if cur.rowcount == 0:
                    self.con.execute('UPDATE alertas SET ultima_vista_utc = ? WHERE operador = ? AND alerta_id = ? AND version = ?',
                                     (iso(recepcion),) + clave)
                else:
                    nuevas += 1
                self.alertas_vistas[clave] = True
            self.con.commit()
        return nuevas

    def gtfs_version(self, operador, sha256, recepcion, fichero, bytes_):
        with self.lock:
            cur = self.con.execute('INSERT OR IGNORE INTO gtfs_versiones VALUES (?,?,?,?,?)',
                                   (operador, sha256, iso(recepcion), fichero, bytes_))
            self.con.commit()
            return cur.rowcount > 0

    def resumen(self):
        with self.lock:
            q = lambda sql: self.con.execute(sql).fetchall()  # noqa: E731
            res = {
                'posiciones': dict(q('SELECT operador, COUNT(*) FROM posiciones GROUP BY operador')),
                'previsiones': dict(q('SELECT operador, COUNT(*) FROM previsiones GROUP BY operador')),
                'alertas': dict(q('SELECT operador, COUNT(*) FROM alertas GROUP BY operador')),
                'gtfs_versiones': dict(q('SELECT operador, COUNT(*) FROM gtfs_versiones GROUP BY operador')),
            }
        try:
            res['tamano_mb'] = round(sum(p.stat().st_size for p in self.ruta.parent.glob(self.ruta.name + '*')) / 1e6, 1)
        except OSError:
            res['tamano_mb'] = None
        return res
