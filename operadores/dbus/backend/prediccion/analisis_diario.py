"""Análisis diario de las previsiones de Dbus (servicio ``dbus-analisis``).

Cada día a ANALISIS_HORA (04:30, después de la copia de las 03:30), con los últimos ANALISIS_DIAS días:

1. Evalúa las llegadas (horario, Dbus, retraso por GPS y tramos) y **recalcula el margen de confianza**
   (``calibracion_llegadas.json``). El mapa lo relee solo, sin reiniciarse.
2. Evalúa cómo dibujar el bus entre dos GPS (``evaluar-posicion``) y cuántas veces cada criterio diría «ha
   pasado» antes de tiempo (``evaluar-pasos``; el letrero tiene que estar a 0).
3. Añade una línea a ``metricas_diarias.jsonl`` (la evolución día a día; escritura atómica y lectura que salta
   líneas rotas sin borrarlas). ``fecha`` es el día local de la pasada y ``generado_utc`` su **inicio** (las 04:30
   locales en punto si la lanza el bucle: 03:30:00 UTC en invierno); ``terminado_utc`` y ``duracion_s``, cuándo
   acabó la evaluación. Deja un resumen en
   ``resumen/dbus.json`` y escribe la instantánea del panel de métricas (``panel/``, ver ``panel.py``).
4. Borra los informes de más de ANALISIS_CONSERVAR días.

  python -m operadores.dbus analisis-diario            # bucle (servicio)
  python -m operadores.dbus analisis-diario --ahora    # una vez y sale
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:                          # Windows (desarrollo): sin cerrojo
    fcntl = None

from operadores.dbus.backend.prediccion import (evaluacion, evaluacion_pasos, evaluacion_posicion,
                                                evaluacion_reservados, panel)
from operadores.dbus.backend.prediccion.evaluacion import LOCAL, local, mmss, pct
from plataforma.comun.config import DATOS, INFORMES

CALIBRACION = DATOS / 'calibracion_llegadas.json'
CABECERAS = DATOS / 'cabeceras.json'          # espera aprendida en cada cabecera (la lee el mapa)
METRICAS = DATOS / 'metricas_diarias.jsonl'
RESUMEN = DATOS / 'resumen' / 'dbus.json'
PANEL = DATOS / 'panel' / 'panel.json'
SERIE_LINEAS = DATOS / 'panel' / 'lineas.jsonl'
LATIDO = Path(os.environ.get('ANALISIS_LATIDO', '/tmp/analisis.latido'))


def mostrar(texto):
    print(f'{datetime.now():%Y-%m-%d %H:%M:%S}  {texto}', flush=True)


def frente_a(anterior, hoy):
    """«a ayer» solo si ``anterior`` es exactamente del día anterior a ``hoy`` (AAAA-MM-DD); si no, su fecha."""
    fecha = str(anterior.get('fecha') or '')
    try:
        if hoy and datetime.strptime(hoy, '%Y-%m-%d') - datetime.strptime(fecha, '%Y-%m-%d') == timedelta(days=1):
            return 'a ayer'
    except ValueError:
        pass
    return f'al {fecha}' if fecha else 'a la ejecución anterior'


def fila_anterior(filas, hoy):
    """Última fila válida de un día anterior a ``hoy``: una repetición del mismo día no se compara consigo misma."""
    previas = [f for f in filas if isinstance(f.get('fecha'), str) and f['fecha'] < hoy]
    return previas[-1] if previas else None


def texto_resumen(llegadas, posicion, anterior=None, pasos=None, hoy=None):
    g, d = llegadas['metodos']['retraso_actual'], llegadas['metodos']['dbus']
    partes = [f"Dbus · llegadas: error medio {mmss(g['mae_s'])} (Dbus {mmss(d['mae_s'])}), "
              f"{pct(g['dentro_2min'])} a ≤ 2 min"]
    if anterior and anterior.get('llegadas_gps_mae_s'):
        dif = g['mae_s'] - anterior['llegadas_gps_mae_s']
        if abs(dif) >= 3:
            partes[-1] += f" ({'+' if dif > 0 else '−'}{mmss(abs(dif))} frente {frente_a(anterior, hoy)})"
    m = llegadas.get('margen')
    if m and m.get('cobertura') is not None:
        partes.append(f"margen de confianza: acierta el {pct(m['cobertura'])} (objetivo 80 %), "
                      f"ancho típico {mmss(m['anchura_mediana_s'])}")
    s = llegadas.get('siguiente') or {}
    if s.get('anterior') and s.get('horario'):
        mejor = s.get('cabeceras') or s['anterior']
        partes.append(f"viajes sin salir: {mmss(mejor['mae_s'])} con el viaje anterior "
                      f"(horario {mmss(s['horario']['mae_s'])})")
    elif 'siguiente' in llegadas:
        # La cadena sale del formato del trip_id de Dbus: si deja de encajar, que se vea
        partes.append('AVISO: sin viajes encadenados por coche (¿ha cambiado el formato del trip_id de Dbus?)')
    p = posicion['estrategias'].get('continuo_sin_retroceso')
    if p:
        partes.append(f"posición en el mapa: {p['error_mediano_m']} m de error mediano")
    letrero = (pasos or {}).get('letrero')
    if letrero and letrero['antes_30s']:      # el letrero no debe dar nunca un bus por pasado antes de tiempo
        partes.append(f"AVISO: el letrero da por pasado un bus antes de tiempo el {100 * letrero['antes_30s']:.1f} %")
    return ' · '.join(partes)


def leer_metricas(ruta):
    """Filas válidas de ``metricas_diarias.jsonl``. Una línea rota (p. ej. cortada por un apagón a mitad de
    escritura) se avisa y se salta: no puede parar el análisis de cada día. El fichero no se toca."""
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    filas = []
    for n, linea in enumerate(ruta.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
        if not linea.strip():
            continue
        try:
            fila = json.loads(linea)
        except ValueError as exc:
            mostrar(f'{ruta.name}: línea {n} inválida, se conserva y se ignora ({exc})')
            continue
        if isinstance(fila, dict):
            filas.append(fila)
        else:
            mostrar(f'{ruta.name}: línea {n} no es un objeto, se conserva y se ignora')
    return filas


TEMPORAL_HUERFANO_S = 3600                   # un .tmp más viejo que esto es de una pasada que murió


def anadir_metrica(ruta, fila):
    """Añade ``fila`` a ``metricas_diarias.jsonl`` sin dejar nunca una línea a medias: copia el contenido
    actual byte a byte (también una línea rota: no se borra historia) a un temporal único (``mkstemp``), añade la
    fila, fsync y rename atómico. El temporal recibe el modo y, si el proceso puede, el propietario del original:
    una pasada manual como root no deja el fichero fuera del alcance del servicio (uid 1000). Si el fichero no
    acababa en salto de línea, la fila nueva empieza en su propia línea.

    Todo va bajo un cerrojo ``flock`` sobre la propia carpeta (solo lectura, sin fichero extra que pueda quedar
    con otro propietario), para que el servicio y un ``--ahora`` manual a la vez no pierdan una fila."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if not fcntl:                            # Windows (desarrollo): sin cerrojo
        _anadir_metrica(ruta, fila)
        return
    cerrojo = os.open(ruta.parent, os.O_RDONLY)
    try:
        fcntl.flock(cerrojo, fcntl.LOCK_EX)
        _anadir_metrica(ruta, fila)
    finally:
        os.close(cerrojo)                    # suelta el flock


def _limpiar_temporales(ruta):
    limite = time.time() - TEMPORAL_HUERFANO_S
    for viejo in ruta.parent.glob(ruta.name + '.*.tmp'):
        try:
            if viejo.stat().st_mtime < limite:
                viejo.unlink()
        except OSError:
            pass


def _anadir_metrica(ruta, fila):
    _limpiar_temporales(ruta)
    estado = ruta.stat() if ruta.exists() else None
    original = ruta.read_bytes() if estado else b''
    if original and not original.endswith(b'\n'):
        original += b'\n'
    descriptor, temporal = tempfile.mkstemp(dir=ruta.parent, prefix=ruta.name + '.', suffix='.tmp')
    try:
        with os.fdopen(descriptor, 'wb') as f:
            f.write(original + (json.dumps(fila, ensure_ascii=False) + '\n').encode('utf-8'))
            f.flush()
            os.fchmod(f.fileno(), estado.st_mode & 0o777 if estado else 0o644)   # mkstemp crea 0600
            if estado and hasattr(os, 'fchown'):
                try:
                    os.fchown(f.fileno(), estado.st_uid, estado.st_gid)
                except PermissionError:      # sin root no se puede regalar: queda del proceso, que sí lo lee
                    pass
            os.fsync(f.fileno())
        os.replace(temporal, ruta)
    except BaseException:
        Path(temporal).unlink(missing_ok=True)
        raise
    try:                                     # que el rename sobreviva a un apagón
        descriptor = os.open(ruta.parent, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def ejecutar(dias, conservar, ahora=None, reloj=lambda: datetime.now(timezone.utc)):
    inicio = time.monotonic()
    ahora = ahora or reloj()
    hoy = local(ahora).strftime('%Y-%m-%d')
    mostrar(f'Análisis diario: últimos {dias} días')
    llegadas = evaluacion.ejecutar(dias=dias, salida=INFORMES, calibracion=CALIBRACION, mostrar=mostrar,
                                   cabeceras=CABECERAS)
    posicion = evaluacion_posicion.ejecutar(dias=dias, salida=INFORMES, mostrar=mostrar)
    try:                                     # que un fallo aquí no se lleve el resto del análisis
        pasos = evaluacion_pasos.ejecutar(dias=min(dias, 8), mostrar=mostrar)
    except Exception as exc:                 # noqa: BLE001
        mostrar(f'evaluar-pasos: {type(exc).__name__}: {exc}')
        pasos = None
    anterior = fila_anterior(leer_metricas(METRICAS), hoy)
    g = llegadas['metodos']
    terminado = reloj()
    fila = {'fecha': hoy,
            'generado_utc': ahora.isoformat(timespec='seconds'),
            'terminado_utc': terminado.isoformat(timespec='seconds'),
            'duracion_s': round((terminado - ahora).total_seconds()),
            'dias': dias, 'fechas_servicio': llegadas['fechas'], 'llegadas_comparadas': llegadas['comparadas'],
            'llegadas_gps_mae_s': g['retraso_actual']['mae_s'], 'llegadas_gps_2min': g['retraso_actual']['dentro_2min'],
            'llegadas_tramos_mae_s': g['tramos']['mae_s'], 'llegadas_dbus_mae_s': g['dbus']['mae_s'],
            'llegadas_horario_mae_s': g['horario']['mae_s'],
            'siguiente_horario_mae_s': ((llegadas.get('siguiente') or {}).get('horario') or {}).get('mae_s'),
            'siguiente_anterior_mae_s': ((llegadas.get('siguiente') or {}).get('anterior') or {}).get('mae_s'),
            'siguiente_cabeceras_mae_s': ((llegadas.get('siguiente') or {}).get('cabeceras') or {}).get('mae_s'),
            'margen_cobertura': (llegadas['margen'] or {}).get('cobertura'),
            'margen_anchura_s': (llegadas['margen'] or {}).get('anchura_mediana_s'),
            'posicion': posicion['estrategias'],
            'parado_mapa': {k: (posicion.get('parado') or {}).get(k) for k in ('n', 'parado', 'causas')}
            if posicion.get('parado') else None,
            'll_antes': {k: (llegadas.get('ll_antes') or {}).get('total', {}).get(k)
                         for k in ('n',) + panel.METODOS} if llegadas.get('ll_antes') else None,
            'mapa_detras': (posicion.get('mapa_detras') or {}).get('estrategias'),
            'pasos': pasos,
            'informes': [llegadas['carpeta'], posicion['carpeta']]}
    anadir_metrica(METRICAS, fila)
    RESUMEN.parent.mkdir(parents=True, exist_ok=True)
    RESUMEN.write_text(json.dumps({'titulo': 'Previsiones Dbus', 'generado_utc': fila['generado_utc'],
                                   'texto': texto_resumen(llegadas, posicion, anterior, pasos, hoy)}, ensure_ascii=False),
                       encoding='utf-8')
    try:                                     # el panel es un extra: no puede tumbar el análisis
        escribir_panel(llegadas, posicion, pasos, dias, fila)
    except Exception as exc:                 # noqa: BLE001
        mostrar(f'panel: {type(exc).__name__}: {exc}')
    limite = time.time() - conservar * 86400
    for carpeta in INFORMES.glob('evaluacion*'):
        if carpeta.is_dir() and carpeta.stat().st_mtime < limite:
            shutil.rmtree(carpeta, ignore_errors=True)
    mostrar(f'Hecho en {time.monotonic() - inicio:.0f} s · {texto_resumen(llegadas, posicion, anterior, pasos, hoy)}')


def escribir_panel(llegadas, posicion, pasos, dias, fila):
    from operadores.dbus.backend.fuentes import cargar_gtfs
    gtfs = cargar_gtfs(DATOS)

    def nombre(sid):
        p = gtfs.parada(sid)
        return p['nombre'] if p else None
    reservados, origen = evaluacion_reservados.cargar(datetime.strptime(fila['fecha'], '%Y-%m-%d').date())
    panel.guardar_panel(PANEL, panel.construir(llegadas, posicion, pasos, dias=dias,
                                               generado_utc=fila['generado_utc'], nombre_parada=nombre,
                                               reservados=reservados, origen_reservados=origen))
    panel.guardar_serie(SERIE_LINEAS, panel.fila_serie(fila['fecha'], llegadas.get('resumen') or [],
                                                       posicion.get('por_linea')), informes=INFORMES)


def segundos_hasta(hora):
    h, m = (int(x) for x in hora.split(':'))
    ahora = datetime.now(LOCAL)
    objetivo = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    if objetivo <= ahora:
        objetivo += timedelta(days=1)
    return (objetivo - ahora).total_seconds()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ahora', action='store_true', help='ejecuta una vez y sale')
    ap.add_argument('--hora', default=os.environ.get('ANALISIS_HORA', '04:30'))
    ap.add_argument('--dias', type=int, default=int(os.environ.get('ANALISIS_DIAS', '14')))
    ap.add_argument('--conservar', type=int, default=int(os.environ.get('ANALISIS_CONSERVAR', '30')))
    args = ap.parse_args()
    if args.ahora:
        ejecutar(args.dias, args.conservar)
        return 0
    # Al arrancar, si no hay calibración reciente, se hace una pasada en seguida
    reciente = CALIBRACION.exists() and time.time() - CALIBRACION.stat().st_mtime < 26 * 3600
    espera = 30 if not reciente else segundos_hasta(args.hora)
    while True:
        mostrar(f'Próximo análisis en {espera / 3600:.1f} h')
        fin = time.monotonic() + espera
        while time.monotonic() < fin:
            LATIDO.write_text(str(time.time()), encoding='utf-8')
            time.sleep(min(60, max(1, fin - time.monotonic())))
        try:
            ejecutar(args.dias, args.conservar)
        except Exception:   # noqa: BLE001 - un fallo un día no debe parar el servicio
            mostrar('Error en el análisis diario:\n' + traceback.format_exc())
        LATIDO.write_text(str(time.time()), encoding='utf-8')
        espera = segundos_hasta(args.hora)


if __name__ == '__main__':
    sys.exit(main())
