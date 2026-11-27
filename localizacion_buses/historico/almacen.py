"""Histórico en SQLite: posiciones sin duplicados, retrasos publicados, consultas y evaluación de predicciones.

Pensado para días o semanas de funcionamiento desatendido (p. ej. en una Raspberry Pi):
* Las posiciones se guardan una sola vez por (fuente, vehículo, hora GPS): ``INSERT OR IGNORE``.
* Los retrasos se guardan solo cuando cambian para un viaje.
* Modo WAL: el servidor web puede leer mientras el recolector escribe.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

ESQUEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
CREATE TABLE IF NOT EXISTS consultas (
    id INTEGER PRIMARY KEY,
    recepcion_utc TEXT NOT NULL, fuente TEXT NOT NULL, estado TEXT NOT NULL, http INTEGER,
    duracion_ms INTEGER, bytes INTEGER, sha256 TEXT, last_modified TEXT, hora_feed_utc TEXT,
    vehiculos INTEGER, nuevas INTEGER, error TEXT
);
CREATE INDEX IF NOT EXISTS consultas_t ON consultas(recepcion_utc);
CREATE TABLE IF NOT EXISTS posiciones (
    fuente TEXT NOT NULL, vehiculo_id TEXT NOT NULL, gps_utc TEXT NOT NULL,
    recepcion_utc TEXT NOT NULL, linea TEXT, viaje_id TEXT, parada_ref TEXT,
    lat REAL, lon REAL, velocidad REAL, ocupacion TEXT, last_modified TEXT,
    PRIMARY KEY (fuente, vehiculo_id, gps_utc)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS posiciones_viaje ON posiciones(viaje_id, gps_utc);
CREATE INDEX IF NOT EXISTS posiciones_t ON posiciones(gps_utc);
CREATE TABLE IF NOT EXISTS retrasos (
    viaje_id TEXT NOT NULL, recepcion_utc TEXT NOT NULL, retraso_s INTEGER, parada TEXT,
    vehiculo_id TEXT, hora_tu_utc TEXT,
    PRIMARY KEY (viaje_id, recepcion_utc)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS predicciones (
    id INTEGER PRIMARY KEY,
    hecha_utc TEXT NOT NULL, vehiculo_id TEXT, viaje_id TEXT NOT NULL, linea TEXT,
    parada TEXT NOT NULL, gps_base_utc TEXT, metros_restantes REAL,
    eta_modelo_utc TEXT, eta_dbus_utc TEXT, eta_horario_utc TEXT, metodo TEXT
);
CREATE INDEX IF NOT EXISTS predicciones_viaje ON predicciones(viaje_id, parada);
CREATE TABLE IF NOT EXISTS evaluacion_posicion (
    vehiculo_id TEXT NOT NULL, gps_utc TEXT NOT NULL, viaje_id TEXT, linea TEXT,
    horizonte_s REAL, error_m REAL, avance_real_m REAL, avance_estimado_m REAL, metodo TEXT,
    PRIMARY KEY (vehiculo_id, gps_utc)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT);
"""


class Almacen:
    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(str(self.ruta), check_same_thread=False, timeout=30)
        self.con.executescript(ESQUEMA)
        self.ultimo_retraso = {}          # viaje -> (retraso, parada) ya guardado

    def lector(self):
        """Conexión de solo lectura para análisis (no bloquea al recolector)."""
        con = sqlite3.connect(f'file:{self.ruta}?mode=ro', uri=True, timeout=30)
        con.row_factory = sqlite3.Row
        return con

    # ------------------------------------------------------------------ escritura
    def guardar_consulta(self, recepcion, fuente, estado, http=None, duracion_ms=None, bytes_=None, sha256=None,
                         last_modified=None, hora_feed=None, vehiculos=None, nuevas=None, error=None):
        with self.lock:
            self.con.execute(
                'INSERT INTO consultas (recepcion_utc, fuente, estado, http, duracion_ms, bytes, sha256, last_modified,'
                ' hora_feed_utc, vehiculos, nuevas, error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                (recepcion, fuente, estado, http, duracion_ms, bytes_, sha256, last_modified, hora_feed,
                 vehiculos, nuevas, error))
            self.con.commit()

    def guardar_posiciones(self, fuente, filas):
        """filas: [(vehiculo, gps_utc, recepcion_utc, linea, viaje, parada, lat, lon, velocidad, ocupacion, lm)].
        Devuelve cuántas eran nuevas."""
        with self.lock:
            antes = self.con.total_changes
            self.con.executemany(
                'INSERT OR IGNORE INTO posiciones (fuente, vehiculo_id, gps_utc, recepcion_utc, linea, viaje_id,'
                ' parada_ref, lat, lon, velocidad, ocupacion, last_modified) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                [(fuente,) + tuple(f) for f in filas])
            self.con.commit()
            return self.con.total_changes - antes

    def guardar_retrasos(self, recepcion, retrasos):
        """Guarda solo los viajes cuyo retraso o parada cambió desde la última vez."""
        filas = []
        for viaje, r in retrasos.items():
            clave = (r.get('retraso_s'), r.get('parada'))
            if self.ultimo_retraso.get(viaje) != clave:
                self.ultimo_retraso[viaje] = clave
                hora = r.get('hora')
                filas.append((viaje, recepcion, r.get('retraso_s'), r.get('parada'), r.get('vehiculo'),
                              hora.isoformat() if hora else None))
        if len(self.ultimo_retraso) > 20000:
            self.ultimo_retraso.clear()
        with self.lock:
            self.con.executemany('INSERT OR IGNORE INTO retrasos VALUES (?,?,?,?,?,?)', filas)
            self.con.commit()
        return len(filas)

    def guardar_predicciones(self, filas):
        if not filas:
            return
        with self.lock:
            self.con.executemany(
                'INSERT INTO predicciones (hecha_utc, vehiculo_id, viaje_id, linea, parada, gps_base_utc,'
                ' metros_restantes, eta_modelo_utc, eta_dbus_utc, eta_horario_utc, metodo)'
                ' VALUES (?,?,?,?,?,?,?,?,?,?,?)', filas)
            self.con.commit()

    def guardar_evaluaciones(self, filas):
        if not filas:
            return
        with self.lock:
            self.con.executemany('INSERT OR IGNORE INTO evaluacion_posicion VALUES (?,?,?,?,?,?,?,?,?)', filas)
            self.con.commit()

    def meta(self, clave, valor=None):
        with self.lock:
            if valor is None:
                fila = self.con.execute('SELECT valor FROM meta WHERE clave = ?', (clave,)).fetchone()
                return fila[0] if fila else None
            self.con.execute('INSERT OR REPLACE INTO meta VALUES (?, ?)', (clave, str(valor)))
            self.con.commit()
            return valor

    # ------------------------------------------------------------------ estado
    def resumen(self):
        with self.lock:
            c = self.con
            res = {
                'posiciones': c.execute('SELECT COUNT(*) FROM posiciones').fetchone()[0],
                'vehiculos': c.execute('SELECT COUNT(DISTINCT vehiculo_id) FROM posiciones').fetchone()[0],
                'viajes': c.execute('SELECT COUNT(DISTINCT viaje_id) FROM posiciones').fetchone()[0],
                'retrasos': c.execute('SELECT COUNT(*) FROM retrasos').fetchone()[0],
                'predicciones': c.execute('SELECT COUNT(*) FROM predicciones').fetchone()[0],
                'consultas': c.execute('SELECT COUNT(*) FROM consultas').fetchone()[0],
                'consultas_error': c.execute("SELECT COUNT(*) FROM consultas WHERE estado != 'ok'").fetchone()[0],
                'desde': c.execute('SELECT MIN(gps_utc) FROM posiciones').fetchone()[0],
                'hasta': c.execute('SELECT MAX(gps_utc) FROM posiciones').fetchone()[0],
            }
        try:
            res['tamano_mb'] = round(self.ruta.stat().st_size / 1e6, 1)
        except OSError:
            res['tamano_mb'] = None
        return res
