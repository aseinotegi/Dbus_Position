"""Tipo de día (laborable, sábado, domingo/festivo) deducido del propio horario del operador.

Un festivo no se reconoce por la fecha, sino por el servicio: si un martes circulan tantos viajes como un domingo,
ese martes es festivo (así entran también los festivos locales sin mantener listas a mano). Para cada fecha del
GTFS se cuentan los viajes programados y se compara con lo habitual de un laborable, un sábado y un domingo:

- 8/12/2026 (martes): 1.881 viajes de Dbus, como un domingo (1.955) → festivo, se trata como domingo.
- 24 y 31/12: 2.785, más cerca de un sábado (2.676) que de un laborable (3.118) → servicio reducido.
- 25/12 y 1/1: por debajo de un domingo → festivo.

Los modelos usan ``tipo_dia``: con un calendario registrado (``establecer``) devuelve el tipo deducido; sin él, o
fuera de su rango de fechas, el del día de la semana.
"""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import date, datetime, timedelta

NOMBRES = {'L': 'laborable', 'S': 'sábado', 'D': 'domingo o festivo'}


def tipo_semana(dia):
    return 'S' if dia.weekday() == 5 else 'D' if dia.weekday() == 6 else 'L'


class Calendario:
    def __init__(self, viajes_por_dia):
        """``viajes_por_dia``: {date: viajes programados}."""
        self.viajes = dict(viajes_por_dia)
        habituales = {t: [n for d, n in self.viajes.items() if tipo_semana(d) == t and n > 0] for t in 'LSD'}
        self.mediana = {t: statistics.median(v) for t, v in habituales.items() if v}
        self.tipos, self.notas = {}, {}
        for d, n in self.viajes.items():
            propio = tipo_semana(d)
            if n == 0:
                self.tipos[d], self.notas[d] = 'D', 'sin servicio en el horario publicado'
                continue
            if len(self.mediana) < 3:
                self.tipos[d] = propio
                continue
            tipo = min(self.mediana, key=lambda t: abs(n - self.mediana[t]))
            # Solo se cambia hacia un día «menor» (laborable → sábado/festivo, sábado → festivo), nunca al revés
            orden = 'LSD'
            if orden.index(tipo) < orden.index(propio):
                tipo = propio
            self.tipos[d] = tipo
            if tipo != propio:
                self.notas[d] = ('festivo' if tipo == 'D' else 'servicio reducido') + f' ({n} viajes)'

    @classmethod
    def desde_gtfs(cls, gtfs, desde=None, hasta=None):
        """A partir de un ``GtfsEstatico`` (usa su calendario y sus viajes)."""
        resumen = gtfs.resumen
        fechas = [c[i] for c in resumen.get('calendario', {}).values() for i in (1, 2)]
        if not fechas:
            return cls({})
        inicio = desde or datetime.strptime(min(fechas), '%Y%m%d').date()
        fin = hasta or datetime.strptime(max(fechas), '%Y%m%d').date()
        por_servicio = Counter(v[4] for v in resumen.get('viajes', {}).values())
        viajes, d = {}, inicio
        while d <= fin:
            viajes[d] = sum(por_servicio[s] for s in gtfs.servicios_activos(d))
            d += timedelta(days=1)
        return cls(viajes)

    def tipo(self, dia):
        return self.tipos.get(dia, tipo_semana(dia))

    def especiales(self):
        """[(fecha, tipo, nota)] de los días que no se comportan como su día de la semana."""
        return sorted((d, self.tipos[d], nota) for d, nota in self.notas.items())


_vigente = None


def establecer(calendario):
    """Registra el calendario que usarán los modelos (lo hace quien carga el GTFS del operador)."""
    global _vigente
    _vigente = calendario


def vigente():
    return _vigente


def tipo_dia(momento):
    """'L', 'S' o 'D' para una fecha o un datetime local."""
    dia = momento.date() if isinstance(momento, datetime) else momento
    if not isinstance(dia, date):
        raise TypeError(dia)
    return _vigente.tipo(dia) if _vigente else tipo_semana(dia)
