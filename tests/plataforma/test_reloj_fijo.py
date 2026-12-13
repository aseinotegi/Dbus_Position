"""(Módulo auxiliar con nombre test_*: solo contiene el reloj; no define pruebas.)

Reloj simulado para pruebas: fija el instante sin depender de la fecha ni la zona de la máquina.

Imita producción (``TZ=Europe/Madrid``): ``date.today()`` es el día de Madrid del instante fijado y
``datetime.now(tz)`` ese mismo instante en ``tz``. Se aplica a los módulos del planificador. Con ``zona=UTC`` imita
en cambio una máquina en UTC, como la de la CI (#214)."""

from contextlib import ExitStack
from datetime import date, datetime, timezone
from unittest import mock
from zoneinfo import ZoneInfo

MADRID = ZoneInfo('Europe/Madrid')


def reloj_en(instante_utc, zona=MADRID):
    """Devuelve (clases ``date`` y ``datetime`` simuladas, día en ``zona``) para un instante con zona; ``zona`` es la
    de la máquina simulada (la de ``date.today()`` y ``datetime.now()`` sin zona)."""
    if instante_utc.tzinfo is None:
        raise ValueError('el instante necesita zona')
    dia = instante_utc.astimezone(zona).date()

    class FalsoDate(date):
        @classmethod
        def today(cls):
            return dia

    class FalsoDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return instante_utc.astimezone(tz) if tz else instante_utc.astimezone(zona).replace(tzinfo=None)

    return FalsoDate, FalsoDatetime, dia


def fijar(test, instante_utc, modulos, solo_datetime=(), zona=MADRID):
    """Fija el reloj en ``modulos`` hasta el final de ``test``; devuelve el día en ``zona`` (Madrid, por defecto).

    En ``solo_datetime`` se cambia solo ``datetime``: en la API, ``date`` anota parámetros de FastAPI y no se toca."""
    FalsoDate, FalsoDatetime, dia = reloj_en(instante_utc, zona)
    pila = ExitStack()
    test.addCleanup(pila.close)
    for m in modulos:
        pila.enter_context(mock.patch.object(m, 'date', FalsoDate))
        if hasattr(m, 'datetime'):
            pila.enter_context(mock.patch.object(m, 'datetime', FalsoDatetime))
    for m in solo_datetime:
        pila.enter_context(mock.patch.object(m, 'datetime', FalsoDatetime))
    return dia


UTC_2330 = datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc)   # en Madrid ya es el día siguiente
UTC_0030 = datetime(2026, 12, 12, 0, 30, tzinfo=timezone.utc)
UTC_2337 = datetime(2026, 12, 14, 23, 37, tzinfo=timezone.utc)   # el fallo de la CI de #209 (#214): 00:37 en Madrid
MEDIODIA = datetime(2026, 12, 14, 11, 0, tzinfo=timezone.utc)    # lunes, lejos de la medianoche
# Cambios de hora de 2027: el 28/3 a las 01:00 UTC se pasa de 02:00 a 03:00; el 31/10 a las 01:00 UTC, de 03:00 a 02:00
VERANO_ANTES = datetime(2027, 3, 28, 0, 30, tzinfo=timezone.utc)   # 01:30 CET
VERANO_DESPUES = datetime(2027, 3, 28, 1, 30, tzinfo=timezone.utc)  # 03:30 CEST
INVIERNO_ANTES = datetime(2027, 10, 31, 0, 30, tzinfo=timezone.utc)  # 02:30 CEST
INVIERNO_DESPUES = datetime(2027, 10, 31, 1, 30, tzinfo=timezone.utc)  # 02:30 CET (otra vez)
