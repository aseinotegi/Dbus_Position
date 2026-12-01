"""Genera muestras/muestra-sintetica: una sesión CONTROLADA (no real) con casos conocidos.

Casos incluidos a propósito (los tests comprueban que el análisis los detecta):
  * Rondas 10-12: SIRI falla (HTTP 503).
  * Ronda 15: SIRI publica el vehículo 9001 a 35 m de GTFS-RT con la misma hora GPS (discrepancia).
  * Ronda 20: GTFS-RT devuelve para 8001 una lectura más antigua que la ya publicada (retroceso).
  * Ronda 19: el vehículo 2901 cambia de viaje (empieza el sentido contrario).
  * Rondas 25-30: la línea 29 no tiene vehículos aunque las consultas son correctas.
  * Ronda 7: SIRI trae una posición nueva de 9002 una ronda antes que GTFS-RT.
Uso: python tests/operadores/dbus/generar_muestra.py   (desde la raíz del proyecto)
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))

from operadores.dbus.backend.calidad_de_datos.captura import POSITION_COLUMNS, query_columns  # noqa: E402
from plataforma.comun.config import DATOS  # noqa: E402

DESTINO = RAIZ / 'operadores' / 'dbus' / 'muestras' / 'muestra-sintetica'
INICIO = datetime(2026, 11, 27, 8, 0, 0, tzinfo=timezone.utc)
INTERVALO = 20
RONDAS = 30
LINEAS = ('8', '9', '29')
FUENTES = ('GTFS-RT', 'SIRI')


def iso(t):
    return t.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def cargar_trazados(usar_cache=True):
    """Viajes y trazados reales si hay GTFS en caché; si no, recorridos rectos inventados."""
    cache = DATOS / 'gtfs_resumen-29-8-9.json'
    if usar_cache and cache.exists():
        g = json.loads(cache.read_text(encoding='utf-8'))
        salida = {}
        for linea in LINEAS:
            for sentido in ('0', '1'):
                shape = g['variantes'][linea][sentido][0][0]
                viaje = next(t for t, v in g['viajes'].items() if v[0] == linea and v[2] == sentido and v[3] == shape)
                tr = g['trazados'][shape]
                salida[(linea, sentido)] = (viaje, tr['puntos'], tr['paradas'])
        return salida
    base = {'8': (43.322, -1.983), '9': (43.318, -1.975), '29': (43.314, -1.968)}
    salida = {}
    for linea, (la, lo) in base.items():
        pts = [[la + i * 0.0004, lo + i * 0.0006] for i in range(60)]
        salida[(linea, '0')] = (f'MUESTRA-{linea}-0', pts, ['1', '2'])
        salida[(linea, '1')] = (f'MUESTRA-{linea}-1', pts[::-1], ['2', '1'])
    return salida


def main(destino=None, usar_cache=True):
    global DESTINO
    DESTINO = Path(destino) if destino else DESTINO
    trazados = cargar_trazados(usar_cache)
    # (vehículo, línea, sentido inicial, desfase en el trazado)
    flota = [('8001', '8', '0', 0), ('8002', '8', '1', 20), ('9001', '9', '0', 5), ('9002', '9', '1', 30),
             ('2901', '29', '0', 60), ('2902', '29', '1', 10)]
    DESTINO.mkdir(parents=True, exist_ok=True)
    (DESTINO / 'sesion.json').write_text(json.dumps({
        'inicio_local': iso(INICIO), 'fuentes': {f: 'muestra sintética' for f in FUENTES}, 'lineas': list(LINEAS),
        'duracion_min': RONDAS * INTERVALO / 60, 'intervalo_s': INTERVALO, 'reloj_logs': 'UTC',
        'version_formato': 2, 'muestra_sintetica': True,
        'aviso': 'Datos inventados para validar el análisis y el mapa. No usar para conclusiones.'}, indent=2,
        ensure_ascii=False), encoding='utf-8')

    def lectura(veh, linea, sentido, desfase, ronda, lote):
        """Posición del lote de publicación ``lote`` (cada 6 rondas = 2 min)."""
        if veh == '2901' and ronda >= 19:
            sentido = '1'
        viaje, pts, paradas = trazados[(linea, sentido)]
        i = min(len(pts) - 1, (desfase + lote * 4) % len(pts))
        gps = INICIO + timedelta(seconds=lote * 120 - 95 + int(veh[-1]) * 3)
        parada = paradas[min(len(paradas) - 1, i * len(paradas) // len(pts))] if paradas else ''
        return viaje, sentido, pts[i][0], pts[i][1], gps, parada

    consultas, posiciones = [], []
    for ronda in range(1, RONDAS + 1):
        t_sol = INICIO + timedelta(seconds=(ronda - 1) * INTERVALO)
        for fuente in FUENTES:
            t_rec = t_sol + timedelta(milliseconds=180 if fuente == 'GTFS-RT' else 650)
            q = {'ciclo': ronda, 'fuente': fuente, 'solicitud_utc': iso(t_sol), 'recepcion_utc': iso(t_rec)}
            if fuente == 'SIRI' and 10 <= ronda <= 12:
                q.update(estado='error', http=503, error='HTTPError: 503 Service Unavailable (simulado)')
                consultas.append(q)
                continue
            filas = []
            lote = (ronda - 1) // 6
            for veh, linea, sentido, desfase in flota:
                if linea == '29' and ronda >= 25:
                    continue
                l = lote
                if veh == '9002' and ronda == 7 and fuente == 'GTFS-RT':
                    l = lote - 1     # GTFS-RT aún no tiene el lote nuevo de 9002
                viaje, sent, lat, lon, gps, parada = lectura(veh, linea, sentido, desfase, ronda, l)
                if veh == '8001' and ronda == 20 and fuente == 'GTFS-RT':
                    viaje, sent, lat, lon, gps, parada = lectura(veh, linea, sentido, desfase, ronda, lote - 1)
                if veh == '9001' and ronda == 15 and fuente == 'SIRI':
                    lat += 0.000315   # ~35 m al norte
                filas.append(dict(
                    ciclo=ronda, fuente=fuente, linea=linea, vehiculo_id=veh, viaje_id=viaje,
                    sentido='', parada_ref=parada, entidad_ref=veh, gps_utc=iso(gps), recepcion_utc=iso(t_rec),
                    latitud=f'{lat:.7f}', longitud=f'{lon:.7f}', coordenada_valida=1,
                    antiguedad_s=round((t_rec - gps).total_seconds(), 3),
                    velocidad_publicada='0' if fuente == 'SIRI' else '',
                    ocupacion_publicada='empty' if fuente == 'SIRI' else '', ocupacion_porcentaje='',
                    rumbo_publicado='', estado_parada='', secuencia_parada='',
                    inicio_viaje='', registro_utc=iso(gps) if fuente == 'SIRI' else ''))
            huella = hashlib.sha256(json.dumps([(f['vehiculo_id'], f['gps_utc'], f['latitud']) for f in filas])
                                    .encode()).hexdigest()
            lm = INICIO + timedelta(seconds=lote * 120 - 5)
            q.update(estado='ok', http=200, hora_feed_utc=iso(lm - timedelta(seconds=38)) if fuente == 'GTFS-RT' else '',
                     fecha_http=t_rec.strftime('%a, %d %b %Y %H:%M:%S GMT'),
                     last_modified=lm.strftime('%a, %d %b %Y %H:%M:%S GMT'), etag='', bytes=1000,
                     sha256=huella, vehiculos_flota=len(filas), error='')
            for l in LINEAS:
                q[f'linea_{l}'] = sum(1 for f in filas if f['linea'] == l)
            consultas.append(q)
            posiciones.extend(filas)

    with (DESTINO / 'consultas.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, query_columns(LINEAS))
        w.writeheader()
        w.writerows(consultas)
    with (DESTINO / 'posiciones.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, POSITION_COLUMNS)
        w.writeheader()
        w.writerows(posiciones)
    (DESTINO / 'LEEME.txt').write_text(
        'MUESTRA SINTÉTICA generada por tests/generar_muestra.py.\n'
        'No son datos reales de Dbus: sirve para probar el análisis y el mapa sin conexión.\n', encoding='utf-8')
    print(f'Muestra escrita en {DESTINO} ({len(consultas)} consultas, {len(posiciones)} posiciones)')


if __name__ == '__main__':
    main()
