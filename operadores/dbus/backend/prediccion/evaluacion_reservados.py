"""Fechas que el panel no desglosa, para no enseñar días que puedan estar reservados para el veredicto.

Se decide **solo por la fecha de la pasada**, nunca con la lista de días reservados: si se ocultaran justo los días
de una lista, la diferencia entre las fechas de la ventana y las del desglose revelaría cuáles son. Regla prudente:
desde el lunes de la semana anterior hasta el día de la pasada, ambos incluidos (la última semana completa, la que
se reserva cuando hay histórico suficiente, y la semana en curso, que será la siguiente). Días naturales de Madrid.

Un día deja de ocultarse el segundo lunes posterior a él; la ventana de 14 días del panel aún puede contenerlo.
Por eso cada veredicto se da antes de ese lunes (ver ``docs/modelos/experimentos/README.md``).
"""

from __future__ import annotations

from datetime import timedelta

ORIGEN = 'regla: desde el lunes de la semana anterior'


def ocultas(hoy):
    """Fechas AAAAMMDD que no se desglosan en la pasada del día ``hoy`` (date, Madrid)."""
    inicio = hoy - timedelta(days=hoy.weekday() + 7)
    return {(inicio + timedelta(days=k)).strftime('%Y%m%d') for k in range((hoy - inicio).days + 1)}
