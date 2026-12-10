"""(Módulo auxiliar con nombre test_*: solo contiene el reloj; no define pruebas.)

Reloj simulado para pruebas: fija el instante sin depender de la fecha ni la zona de la máquina.

Imita producción (``TZ=Europe/Madrid``): ``date.today()`` es el día de Madrid del instante fijado y
``datetime.now(tz)`` ese mismo instante en ``tz``. Se aplica a los módulos del planificador."""

from contextlib import ExitStack
from datetime import date, datetime, timezone
from unittest import mock
from zoneinfo import ZoneInfo

MADRID = ZoneInfo('Europe/Madrid')


def reloj_en(instante_utc):
    """Devuelve (clases ``date`` y ``datetime`` simuladas, día de Madrid) para un instante UTC con zona."""
    if instante_utc.tzinfo is None:
        raise ValueError('el instante necesita zona')
    dia = instante_utc.astimezone(MADRID).date()

    class FalsoDate(date):
        @classmethod
        def today(cls):
            return dia

    class FalsoDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return instante_utc.astimezone(tz) if tz else instante_utc.astimezone(MADRID).replace(tzinfo=None)

    return FalsoDate, FalsoDatetime, dia


def fijar(test, instante_utc, modulos):
    """Fija el reloj en ``modulos`` hasta el final de ``test``; devuelve el día de Madrid."""
    FalsoDate, FalsoDatetime, dia = reloj_en(instante_utc)
    pila = ExitStack()
    test.addCleanup(pila.close)
    for m in modulos:
        pila.enter_context(mock.patch.object(m, 'date', FalsoDate))
        if hasattr(m, 'datetime'):
            pila.enter_context(mock.patch.object(m, 'datetime', FalsoDatetime))
    return dia


UTC_2330 = datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc)   # en Madrid ya es el día siguiente
UTC_0030 = datetime(2026, 12, 12, 0, 30, tzinfo=timezone.utc)
