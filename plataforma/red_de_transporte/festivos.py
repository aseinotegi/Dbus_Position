"""Festivos oficiales y servicio de cada día según calendar.txt y calendar_dates.txt (#494).

Una sola regla para todo lo que pregunta «qué service_id circulan este día» («Ir», el horario de línea, la ficha de
parada y de línea, las llegadas programadas de Dbus):

- Si el operador marca ese día, se respeta lo suyo: con ``calendar_dates`` (Dbus, Euskotren, Renfe Media Distancia)
  o con un servicio de calendar.txt que solo vale ese día (Renfe Cercanías publica así cada fecha, 20261225-20261225).
  Un servicio que solo *empieza* ese día no cuenta: un GTFS nuevo que arranca el 1/1 no es un festivo marcado.
  Una fila de ``calendar_dates`` de cualquier tipo marca el día, también si solo quita servicios (tipo 2): el operador
  ha revisado esa fecha y se respeta su calendar.txt menos lo quitado, sin pasar a domingo.
- Si no trae nada para ese día y es festivo oficial (``FESTIVOS``), se aplica su servicio de **domingo** y se dice que
  es estimado (``'festivo'``): Lurraldebus y casi todos los urbanos no publican ``calendar_dates`` y el 25/12 salía el
  horario de un viernes laborable. En ningún caso es un laborable; el operador puede ajustarlo (servicio de mañana).
- Cualquier otro día, calendar.txt y calendar_dates.txt tal cual.

Los festivos locales de cada municipio (San Sebastián en Donostia, 20/1) no están: cambiarían el servicio de toda la
red de un operador por la fiesta de un solo pueblo.
"""

from __future__ import annotations

from datetime import date

VERSION = 1

# Fuente: Calendario laboral de Euskadi, datos abiertos del Gobierno Vasco (recoge el decreto del calendario laboral
# publicado en el BOPV, con las fiestas nacionales que se celebran en Euskadi, y la fiesta territorial de Gipuzkoa
# fijada por la Diputación, BOG):
#   https://opendata.euskadi.eus/contenidos/ds_eventos/calendario_laboral_2026/opendata/calendario_laboral_2026.json
#   https://opendata.euskadi.eus/contenidos/ds_eventos/calendario_laboral_2027/opendata/calendario_laboral_2027.json
# Descargados el 20/12/2026. Entran las filas de ámbito «CAE» (todo Euskadi) y la de «Gipuzkoa» (territorial); no las
# locales de cada municipio. Las fiestas que caen en domingo y no se trasladan (1/11/2026, 6/12/2026) no figuran.
# El JSON de 2027 omite el 1/11/2027 (Todos los Santos, lunes): trae 11 filas «CAE» y la ley pide 12. Se añade a mano
# porque es fiesta nacional fija que ninguna comunidad puede sustituir (RD 2001/1983, art. 45: solo el 6/1, el 19/3,
# el Jueves Santo y el 25/7). Cada año debe tener 12 fiestas de Euskadi más San Ignacio (Gipuzkoa): 13.
FESTIVOS = {
    date(2026, 1, 1): 'Año Nuevo',
    date(2026, 1, 6): 'Epifanía del Señor',
    date(2026, 3, 19): 'San José',
    date(2026, 4, 2): 'Jueves Santo',
    date(2026, 4, 3): 'Viernes Santo',
    date(2026, 4, 6): 'Lunes de Pascua de Resurrección',
    date(2026, 5, 1): 'Fiesta del Trabajo',
    date(2026, 7, 25): 'Santiago Apóstol',
    date(2026, 7, 31): 'San Ignacio de Loyola (Gipuzkoa)',
    date(2026, 8, 15): 'Asunción de la Virgen',
    date(2026, 10, 12): 'Fiesta Nacional de España',
    date(2026, 12, 8): 'Inmaculada Concepción',
    date(2026, 12, 25): 'Natividad del Señor',
    date(2027, 1, 1): 'Año Nuevo',
    date(2027, 1, 6): 'Epifanía del Señor',
    date(2027, 3, 25): 'Jueves Santo',
    date(2027, 3, 26): 'Viernes Santo',
    date(2027, 3, 29): 'Lunes de Pascua de Resurrección',
    date(2027, 5, 1): 'Fiesta del Trabajo',
    date(2027, 7, 31): 'San Ignacio de Loyola (Gipuzkoa)',
    date(2027, 10, 7): 'Aniversario del Primer Gobierno de Euskadi',
    date(2027, 10, 12): 'Fiesta Nacional de España',
    date(2027, 11, 1): 'Todos los Santos',
    date(2027, 12, 6): 'Día de la Constitución Española',
    date(2027, 12, 8): 'Inmaculada Concepción',
    date(2027, 12, 25): 'Natividad del Señor',
}

DOMINGO = 6


def servicios_del_dia(calendario, excepciones, dia, festivos=None):
    """(service_id que circulan ``dia``, estimado) con la regla del módulo.

    ``calendario``: {service_id: (días «1»/«0» de lunes a domingo, inicio AAAAMMDD, fin AAAAMMDD)}, de calendar.txt.
    ``excepciones``: {AAAAMMDD: (añadidos, quitados)}, de calendar_dates.txt.
    ``estimado`` es ``'festivo'`` si se aplicó el servicio de domingo a un festivo que el operador no marca; si no,
    None (también en un festivo que ya cae en domingo: no cambia nada).
    """
    festivos = FESTIVOS if festivos is None else festivos
    clave = dia.strftime('%Y%m%d')
    marcado = clave in excepciones or any(inicio == fin == clave for _d, inicio, fin in calendario.values())
    semana, estimado = dia.weekday(), None
    if not marcado and dia in festivos and semana != DOMINGO:
        semana, estimado = DOMINGO, 'festivo'
    activos = {sid for sid, (dias, inicio, fin) in calendario.items()
               if inicio <= clave <= fin and len(dias) == 7 and dias[semana] == '1'}
    if clave in excepciones:
        mas, menos = excepciones[clave]
        activos = (activos | set(mas)) - set(menos)
    return activos, estimado
