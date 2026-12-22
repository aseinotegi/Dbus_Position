-- Versión 1. Se aplica dentro del esquema de cada servicio, bajo bloqueo de migración.
CREATE TABLE IF NOT EXISTS consultas (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operador TEXT NOT NULL, feed TEXT NOT NULL, recepcion_utc TIMESTAMPTZ NOT NULL,
    estado TEXT NOT NULL, http INTEGER, bytes BIGINT, sha256 TEXT, hora_feed_utc TIMESTAMPTZ,
    entidades INTEGER, nuevas INTEGER, duracion_ms INTEGER, error TEXT,
    origen TEXT, origen_id BIGINT, UNIQUE (origen, origen_id)
);
CREATE INDEX IF NOT EXISTS consultas_op ON consultas(operador, feed, recepcion_utc DESC);
CREATE TABLE IF NOT EXISTS posiciones (
    operador TEXT NOT NULL, vehiculo_id TEXT NOT NULL, gps_utc TIMESTAMPTZ NOT NULL,
    recepcion_utc TIMESTAMPTZ NOT NULL, ruta TEXT, viaje_id TEXT, sentido INTEGER, inicio TEXT,
    etiqueta TEXT, lat DOUBLE PRECISION, lon DOUBLE PRECISION, rumbo DOUBLE PRECISION,
    velocidad DOUBLE PRECISION, parada TEXT, secuencia INTEGER, estado_parada TEXT,
    ocupacion TEXT, ocupacion_pct INTEGER,
    PRIMARY KEY (operador, vehiculo_id, gps_utc)
);
CREATE INDEX IF NOT EXISTS posiciones_t ON posiciones(gps_utc DESC, operador, vehiculo_id);
CREATE INDEX IF NOT EXISTS posiciones_viaje ON posiciones(operador, viaje_id, gps_utc DESC);
CREATE TABLE IF NOT EXISTS previsiones (
    operador TEXT NOT NULL, viaje_id TEXT NOT NULL, parada TEXT NOT NULL, recepcion_utc TIMESTAMPTZ NOT NULL,
    ruta TEXT, inicio TEXT, secuencia INTEGER, vehiculo_id TEXT, hora_utc TIMESTAMPTZ, retraso_viaje INTEGER,
    llegada_retraso INTEGER, llegada_utc TIMESTAMPTZ, salida_retraso INTEGER, salida_utc TIMESTAMPTZ,
    relacion INTEGER, PRIMARY KEY (operador, viaje_id, parada, recepcion_utc)
);
CREATE INDEX IF NOT EXISTS previsiones_t ON previsiones(recepcion_utc DESC, operador, viaje_id, parada);
CREATE TABLE IF NOT EXISTS previsiones_actuales (
    operador TEXT NOT NULL, viaje_id TEXT NOT NULL, parada TEXT NOT NULL, huella TEXT NOT NULL,
    PRIMARY KEY (operador, viaje_id, parada)
);
CREATE TABLE IF NOT EXISTS alertas (
    operador TEXT NOT NULL, alerta_id TEXT NOT NULL, version TEXT NOT NULL,
    primera_vista_utc TIMESTAMPTZ NOT NULL, ultima_vista_utc TIMESTAMPTZ NOT NULL,
    causa TEXT, efecto TEXT, cabecera TEXT, descripcion TEXT, url TEXT,
    periodos JSONB, afectados JSONB, textos JSONB, PRIMARY KEY (operador, alerta_id, version)
);
CREATE INDEX IF NOT EXISTS alertas_t ON alertas(ultima_vista_utc DESC, operador, alerta_id, version);
CREATE TABLE IF NOT EXISTS gtfs_versiones (
    operador TEXT NOT NULL, sha256 TEXT NOT NULL, descargado_utc TIMESTAMPTZ NOT NULL,
    fichero TEXT, bytes BIGINT, almacen TEXT NOT NULL DEFAULT 'operador', PRIMARY KEY (operador, sha256)
);
CREATE TABLE IF NOT EXISTS estado_recolector (
    id INTEGER PRIMARY KEY CHECK (id = 1), estado JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS version_esquema (
    version INTEGER PRIMARY KEY, aplicada_utc TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO version_esquema(version) VALUES (1) ON CONFLICT DO NOTHING;
-- Versión 2 (#537). Solo añade: nada de la versión 1 cambia. Qué viajes salen en cada lectura del feed de
-- previsiones, aunque no cambie nada (previsiones solo guarda cambios): un tramo por viaje mientras siga saliendo
-- sin huecos de más de 2 min. Lo escribe el recolector en la misma transacción que las previsiones (hoy, Renfe).
CREATE TABLE IF NOT EXISTS viajes_vistos (
    operador TEXT NOT NULL, viaje_id TEXT NOT NULL,
    primera_vista_utc TIMESTAMPTZ NOT NULL, ultima_vista_utc TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (operador, viaje_id, primera_vista_utc)
);
CREATE INDEX IF NOT EXISTS viajes_vistos_t ON viajes_vistos(ultima_vista_utc DESC, viaje_id);
INSERT INTO version_esquema(version) VALUES (2) ON CONFLICT DO NOTHING;
