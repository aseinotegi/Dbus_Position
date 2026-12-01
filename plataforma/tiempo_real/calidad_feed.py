"""Calidad del feed GTFS-RT TripUpdates que publicamos.

Se valida lo que sale por la red (los bytes) con el decodificador protobuf de la ingesta, un código distinto del
codificador (``gtfs_rt_salida``): si uno de los dos se equivoca, no se tapan entre sí.

Las reglas siguen las del validador de MobilityData (https://github.com/MobilityData/gtfs-realtime-validator);
entre paréntesis, su código cuando la regla es equivalente. Esto no sustituye a pasar ese validador, pero vigila
lo esencial cada vez que el feed cambia. Las marcadas «propia» son nuestras.

``horario(trip_id)`` (opcional) devuelve ``(route_id, [stop_id, ...])`` del GTFS estático, o None si el viaje no
existe: con él se comprueba que viajes, rutas y paradas existen y que las paradas van en orden.
"""

from __future__ import annotations

import re
from collections import Counter

from plataforma.ingesta.moveuskadi import _msg, _str, _v, protobuf

REGLAS = {
    # clave: (código MobilityData o 'propia', gravedad, descripción)
    'ilegible': ('propia', 'error', 'El feed no se puede decodificar como GTFS-RT'),
    'sin_cabecera': ('propia', 'error', 'Falta la cabecera o su versión'),
    'marca_no_posix': ('E001', 'error', 'Marca de tiempo fuera de rango (no son segundos POSIX)'),
    'paradas_desordenadas': ('E002', 'error', 'Las paradas no siguen el orden del viaje'),
    'viaje_desconocido': ('E003', 'error', 'trip_id que no está en el GTFS'),
    'ruta_no_coincide': ('E004', 'error', 'route_id distinto del que tiene el viaje en el GTFS'),
    'parada_desconocida': ('E011', 'error', 'stop_id que no pertenece al viaje en el GTFS'),
    'viaje_mas_nuevo_que_cabecera': ('E012', 'error', 'Un viaje tiene marca de tiempo posterior a la cabecera'),
    'hora_inicio_mal_formada': ('E020', 'error', 'start_time no tiene el formato HH:MM:SS'),
    'fecha_mal_formada': ('E021', 'error', 'start_date no tiene el formato AAAAMMDD'),
    'horas_no_crecientes': ('E022', 'error', 'La hora prevista baja de una parada a la siguiente'),
    'salida_antes_de_llegada': ('E025', 'error', 'En una parada, la salida es anterior a la llegada'),
    'entidad_repetida': ('propia', 'error', 'Dos entidades con el mismo id'),
    'viaje_repetido': ('propia', 'error', 'El mismo viaje (trip_id y fecha) aparece dos veces'),
    'sin_paradas': ('propia', 'error', 'Un viaje sin ninguna parada prevista'),
    'incertidumbre_negativa': ('propia', 'error', 'Incertidumbre negativa'),
    'cabecera_antigua': ('W008', 'aviso', 'La cabecera tiene más de 65 s'),
    'viaje_sin_marca': ('W001', 'aviso', 'Un viaje sin marca de tiempo'),
    'viaje_muy_antiguo': ('propia', 'aviso', 'Un viaje con datos de más de 10 min'),
}
MIN_POSIX, MAX_POSIX = 1_500_000_000, 4_000_000_000
CABECERA_MAX_S = 65
VIAJE_MAX_S = 600
HORA = re.compile(r'^\d{2}:[0-5]\d:[0-5]\d$')
FECHA = re.compile(r'^\d{4}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$')


def _entero(v):
    """int32/int64 codificado como varint (negativos en complemento a dos de 64 bits)."""
    return v - (1 << 64) if v is not None and v >= 1 << 63 else v


def validar(cuerpo, ahora_epoch, horario=None, max_ejemplos=3):
    """Resultado de validar ``cuerpo`` (bytes) en el instante ``ahora_epoch`` (segundos POSIX).

    ``{'ok', 'errores': {regla: n}, 'avisos': {regla: n}, 'ejemplos': {regla: [texto]}, 'viajes', 'paradas',
    'con_incertidumbre', 'cabecera_s'}``. ``ok`` es False si hay algún error.
    """
    conteo = Counter()
    ejemplos = {}

    def anotar(regla, detalle):
        conteo[regla] += 1
        lista = ejemplos.setdefault(regla, [])
        if len(lista) < max_ejemplos:
            lista.append(detalle)

    resultado = {'viajes': 0, 'paradas': 0, 'con_incertidumbre': 0, 'cabecera_s': None}
    try:
        feed = protobuf(cuerpo)
        cab = _msg(feed, 1)
        entidades = [protobuf(e) for e in feed.get(2, [])]
    except (ValueError, IndexError, UnicodeDecodeError) as exc:
        anotar('ilegible', f'{type(exc).__name__}: {exc}'[:200])
        return _cerrar(resultado, conteo, ejemplos)
    if not _str(cab, 1):
        anotar('sin_cabecera', 'gtfs_realtime_version vacío')
    t_cab = _v(cab, 3)
    if t_cab is not None:
        resultado['cabecera_s'] = round(ahora_epoch - t_cab)
        if not MIN_POSIX <= t_cab <= MAX_POSIX:
            anotar('marca_no_posix', f'cabecera {t_cab}')
        elif ahora_epoch - t_cab > CABECERA_MAX_S:
            anotar('cabecera_antigua', f'{round(ahora_epoch - t_cab)} s')
    ids = Counter()
    viajes = Counter()
    for e in entidades:
        ids[_str(e, 1)] += 1
        if 3 not in e:
            continue
        tu = _msg(e, 3)
        trip = _msg(tu, 1)
        trip_id, ruta, fecha, inicio = _str(trip, 1), _str(trip, 5), _str(trip, 3), _str(trip, 2)
        resultado['viajes'] += 1
        viajes[(trip_id, fecha)] += 1
        if fecha is not None and not FECHA.match(fecha):
            anotar('fecha_mal_formada', f'{trip_id}: {fecha!r}')
        if inicio is not None and not HORA.match(inicio):
            anotar('hora_inicio_mal_formada', f'{trip_id}: {inicio!r}')
        t_viaje = _v(tu, 4)
        if t_viaje is None:
            anotar('viaje_sin_marca', trip_id)
        elif not MIN_POSIX <= t_viaje <= MAX_POSIX:
            anotar('marca_no_posix', f'{trip_id}: {t_viaje}')
        else:
            if t_cab is not None and t_viaje > t_cab:
                anotar('viaje_mas_nuevo_que_cabecera', f'{trip_id}: {t_viaje - t_cab} s')
            if ahora_epoch - t_viaje > VIAJE_MAX_S:
                anotar('viaje_muy_antiguo', f'{trip_id}: {round(ahora_epoch - t_viaje)} s')
        gtfs = horario(trip_id) if horario else None
        if horario and gtfs is None:
            anotar('viaje_desconocido', trip_id)
        elif gtfs and ruta and ruta != gtfs[0]:
            anotar('ruta_no_coincide', f'{trip_id}: {ruta} en el feed, {gtfs[0]} en el GTFS')
        orden = {sid: k for k, sid in enumerate(gtfs[1])} if gtfs else None
        paradas = tu.get(2, [])
        if not paradas:
            anotar('sin_paradas', trip_id)
        anterior_pos = anterior_t = None
        for raw in paradas:
            s = protobuf(raw)
            resultado['paradas'] += 1
            sid = _str(s, 4)
            if orden is not None:
                pos = orden.get(sid)
                if pos is None:
                    anotar('parada_desconocida', f'{trip_id}: {sid}')
                elif anterior_pos is not None and pos <= anterior_pos:
                    anotar('paradas_desordenadas', f'{trip_id}: {sid}')
                anterior_pos = pos if pos is not None else anterior_pos
            llegada = _msg(s, 2) if 2 in s else {}
            salida = _msg(s, 3) if 3 in s else {}
            t_lleg, t_sal = _v(llegada, 2), _v(salida, 2)
            for evento in (llegada, salida):
                inc = _entero(_v(evento, 3))
                if inc is not None and inc < 0:
                    anotar('incertidumbre_negativa', f'{trip_id}/{sid}: {inc}')
            if _v(llegada, 3) is not None:
                resultado['con_incertidumbre'] += 1
            if t_lleg is not None and t_sal is not None and t_sal < t_lleg:
                anotar('salida_antes_de_llegada', f'{trip_id}/{sid}')
            t = t_lleg if t_lleg is not None else t_sal
            if t is not None:
                if anterior_t is not None and t < anterior_t:
                    anotar('horas_no_crecientes', f'{trip_id}/{sid}: {anterior_t - t} s antes')
                anterior_t = t if t_sal is None else t_sal
    for i, n in ids.items():
        if n > 1:
            anotar('entidad_repetida', f'{i} ×{n}')
    for (trip_id, fecha), n in viajes.items():
        if n > 1:
            anotar('viaje_repetido', f'{trip_id} {fecha or ""} ×{n}')
    return _cerrar(resultado, conteo, ejemplos)


def _cerrar(resultado, conteo, ejemplos):
    errores = {r: n for r, n in conteo.items() if REGLAS[r][1] == 'error'}
    avisos = {r: n for r, n in conteo.items() if REGLAS[r][1] == 'aviso'}
    return dict(resultado, ok=not errores, errores=errores, avisos=avisos, ejemplos=ejemplos)


def describir(resultado):
    """Texto corto para avisos: «2 errores: horas_no_crecientes (E022) ×2»."""
    if resultado['ok']:
        return 'sin errores'
    partes = [f'{r} ({REGLAS[r][0]}) ×{n}' for r, n in sorted(resultado['errores'].items())]
    return f"{sum(resultado['errores'].values())} errores: " + ', '.join(partes)
