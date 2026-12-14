"""Días de servicio reservados para el veredicto del evaluador (``experimentos/reservado/dias.json``).

El panel no enseña su desglose por fecha: nadie, tampoco el investigador, debe ver sus resultados antes del
veredicto. Si el fichero no se puede leer (por ejemplo, porque la imagen no lo incluye), se aplica la regla general
de forma conservadora: se ocultan la última semana completa (lunes a domingo, la reservada) y la semana en curso
(que será la siguiente reservada).
"""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
RUTA = Path(os.environ.get('DBUS_RESERVADOS', RAIZ / 'experimentos' / 'reservado' / 'dias.json'))


def por_regla(hoy):
    """Fechas AAAAMMDD desde el lunes de la semana anterior a ``hoy`` (date) hasta ``hoy``."""
    inicio = hoy - timedelta(days=hoy.weekday() + 7)
    return {(inicio + timedelta(days=k)).strftime('%Y%m%d') for k in range((hoy - inicio).days + 1)}


def cargar(hoy, ruta=None):
    """(fechas AAAAMMDD reservadas, origen): 'fichero' con la lista del evaluador o 'regla' si no se puede leer."""
    try:
        datos = json.loads(Path(ruta or RUTA).read_text(encoding='utf-8'))
        fechas = {date.fromisoformat(r['fecha']).strftime('%Y%m%d') for r in datos['reservados']}
        return fechas, 'fichero'
    except (OSError, ValueError, KeyError, TypeError):
        return por_regla(hoy), 'regla'
