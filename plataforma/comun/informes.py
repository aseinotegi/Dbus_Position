"""Formato de informes en Markdown y estadísticos sencillos (percentiles, duraciones, distancias)."""

from __future__ import annotations

import math


def pct(valores, q):
    if not valores:
        return None
    s = sorted(valores)
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def resumen(valores):
    valores = [v for v in valores if v is not None]
    if not valores:
        return {'n': 0, 'min': None, 'mediana': None, 'p95': None, 'max': None}
    return {'n': len(valores), 'min': min(valores), 'mediana': pct(valores, .5),
            'p95': pct(valores, .95), 'max': max(valores)}


def dur(s):
    if s is None:
        return '—'
    signo = '-' if s < 0 else ''
    s = abs(s)
    if s < 60:
        return f'{signo}{s:.0f} s' if s >= 10 or s == int(s) else f'{signo}{s:.1f} s'
    m, seg = divmod(int(round(s)), 60)
    if m < 60:
        return f'{signo}{m} min {seg:02d} s'
    h, m = divmod(m, 60)
    return f'{signo}{h} h {m:02d} min'


def met(m):
    return '—' if m is None else (f'{m:.0f} m' if m < 10000 else f'{m / 1000:.1f} km')


def porc(a, b):
    return '—' if not b else f'{100 * a / b:.1f} %'


def local(t):
    return t.astimezone().strftime('%d/%m %H:%M:%S') if t else '—'


class Informe:
    def __init__(self):
        self.lineas = []

    def h1(self, t):
        self.lineas += [f'# {t}', '']

    def h2(self, t):
        self.lineas += ['', f'## {t}', '']

    def p(self, t=''):
        self.lineas += [t, '']

    def item(self, t):
        self.lineas.append(f'- {t}')

    def fin_lista(self):
        self.lineas.append('')

    def tabla(self, cab, filas):
        filas = [[str(c) for c in f] for f in filas]
        anchos = [max(len(str(cab[i])), *(len(f[i]) for f in filas)) if filas else len(str(cab[i]))
                  for i in range(len(cab))]
        self.lineas.append('| ' + ' | '.join(str(c).ljust(a) for c, a in zip(cab, anchos)) + ' |')
        self.lineas.append('| ' + ' | '.join('-' * a for a in anchos) + ' |')
        for f in filas:
            self.lineas.append('| ' + ' | '.join(c.ljust(a) for c, a in zip(f, anchos)) + ' |')
        self.lineas.append('')

    def texto(self):
        return '\n'.join(self.lineas).rstrip() + '\n'


def fila_resumen(nombre, r, fmt=dur):
    return [nombre, r['n'], fmt(r['mediana']), fmt(r['p95']), fmt(r['max'])]
