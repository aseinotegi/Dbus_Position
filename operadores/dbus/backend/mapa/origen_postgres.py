"""El mapa leyendo de PostgreSQL lo que ya guarda el recolector ``dbus`` (no vuelve a consultar Moveuskadi).

- **Vivo**: cada pocos segundos, las posiciones recibidas desde la última lectura y el último retraso de Dbus.
- **Simulación**: carga una franja pasada (posiciones y retrasos) y la reproduce en orden de recepción. Como el
  futuro de esa franja es conocido, también calcula a qué hora pasó de verdad cada bus por cada parada: el mapa
  puntúa en directo sus previsiones frente a las de Dbus y el horario.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from operadores.dbus.backend.historico import pasos_por_parada as hist
from operadores.dbus.backend.historico import postgres as pg

VIGENCIA_RETRASO = timedelta(minutes=15)


class OrigenPostgres:
    def __init__(self, gtfs, dsn=None):
        self.dsn = dsn
        self.cambiar_gtfs(gtfs)

    def cambiar_gtfs(self, gtfs):
        self.corto = {rid: r['corto'] for rid, r in gtfs.resumen.get('rutas', {}).items()}

    def _registro(self, vehiculo, ruta, viaje, inicio, parada, gps, lat, lon):
        return {'linea': self.corto.get(ruta, ruta), 'vehiculo_id': vehiculo, 'viaje_id': viaje, 'sentido': None,
                'parada_ref': parada, 'gps': gps, 'latitud': lat, 'longitud': lon,
                'fecha': pg.fecha_servicio(inicio, gps), 'inicio': inicio}

    def lotes(self, desde, hasta):
        """[(recepcion_utc, [registros])] recibidos en (desde, hasta], en orden. El filtro por hora GPS usa el índice."""
        lotes = defaultdict(list)
        with pg.conectar(self.dsn) as con:
            filas = con.execute(f'''SELECT recepcion_utc, vehiculo_id, ruta, viaje_id, inicio, parada, gps_utc, lat, lon
                FROM {pg.ESQUEMA}.posiciones
                WHERE gps_utc > %s AND gps_utc <= %s AND recepcion_utc > %s AND recepcion_utc <= %s
                  AND lat IS NOT NULL''', (desde - timedelta(minutes=30), hasta, desde, hasta))
            for rec, *resto in filas:
                lotes[rec].append(self._registro(*resto))
        return sorted(lotes.items())

    def ultima_recepcion(self):
        """Recepción del último fichero de posiciones guardado por el recolector (consulta mínima, por índice)."""
        with pg.conectar(self.dsn) as con:
            return con.execute(f'''SELECT max(recepcion_utc) FROM {pg.ESQUEMA}.consultas
                WHERE operador = 'dbus' AND feed = 'posiciones' AND estado = 'ok'
                  AND recepcion_utc > now() - interval '10 minutes' ''').fetchone()[0]

    def retrasos(self, instante):
        """{trip_id: {'retraso_s'}} vigentes en ``instante`` (último publicado en los 15 min anteriores)."""
        with pg.conectar(self.dsn) as con:
            filas = con.execute(f'''SELECT DISTINCT ON (viaje_id) viaje_id,
                       coalesce(salida_retraso, llegada_retraso, retraso_viaje)
                FROM {pg.ESQUEMA}.previsiones
                WHERE recepcion_utc > %s AND recepcion_utc <= %s
                  AND coalesce(salida_retraso, llegada_retraso, retraso_viaje) IS NOT NULL
                ORDER BY viaje_id, recepcion_utc DESC''', (instante - VIGENCIA_RETRASO, instante)).fetchall()
        return {trip: {'retraso_s': r} for trip, r in filas}

    def franja_reciente(self, ahora, hora_inicio=(7, 30), horas=3, zona=None):
        """Inicio (UTC) de la franja más reciente ya terminada, de ``hora_inicio`` a +``horas``, con datos."""
        with pg.conectar(self.dsn) as con:
            for dias in range(0, 8):
                dia = (ahora.astimezone(zona) - timedelta(days=dias)).date()
                inicio = datetime(dia.year, dia.month, dia.day, *hora_inicio, tzinfo=zona).astimezone(timezone.utc)
                fin = inicio + timedelta(hours=horas)
                if fin > ahora:
                    continue
                n = con.execute(f'SELECT count(*) FROM {pg.ESQUEMA}.posiciones WHERE gps_utc >= %s AND gps_utc < %s',
                                (inicio, fin)).fetchone()[0]
                if n > 1000:
                    return inicio
        return None


class Simulacion:
    """Franja pasada cargada en memoria, con la «verdad» (paso real por cada parada) para puntuar previsiones."""

    def __init__(self, origen, gtfs, inicio, minutos):
        self.inicio = inicio
        self.fin = inicio + timedelta(minutes=minutos)
        self.lotes = origen.lotes(inicio - timedelta(minutes=10), self.fin)
        with pg.conectar(origen.dsn) as con:
            self.retrasos = pg.cargar_retrasos(con, inicio - timedelta(minutes=10), self.fin)
            # La verdad: viajes de la franja y de la hora siguiente (lo que se prevé ocurre después)
            viajes = pg.cargar_viajes(con, inicio - timedelta(hours=1), self.fin + timedelta(hours=1))
        pasos = hist.calcular_pasos(gtfs, viajes)
        self.verdad = {}
        for clave, lista in pasos.items():
            for idx, _sid, t in lista:
                self.verdad[(clave, idx)] = t
        self.fechas = sorted({v['fecha'] for v in viajes.values()})
        self.viajes = len(pasos)

    def retrasos_en(self, instante):
        """Mismo formato que ``OrigenPostgres.retrasos`` para el instante simulado."""
        salida = {}
        for clave in self.retrasos.por_viaje:
            r = self.retrasos.vigente(clave, instante, VIGENCIA_RETRASO)
            if r is not None:
                salida[clave.split('|')[0]] = {'retraso_s': r}
        return salida
