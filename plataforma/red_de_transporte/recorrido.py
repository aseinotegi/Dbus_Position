"""Recorrido de un trazado (shape) en metros: situar un GPS, rumbo, paradas a lo largo y puntos intermedios."""

from __future__ import annotations

import bisect
import math

from ..comun.geo import Proyector


class Recorrido:
    """Polilínea de un shape en metros, con la distancia de cada parada desde el origen."""

    def __init__(self, puntos, paradas):
        lat0, lon0 = puntos[0]
        self.proy = Proyector(lat0, lon0)
        self.xy = [self.proy.xy(a, b) for a, b in puntos]
        self.acum = [0.0]
        for (ax, ay), (bx, by) in zip(self.xy, self.xy[1:]):
            self.acum.append(self.acum[-1] + math.hypot(bx - ax, by - ay))
        self.paradas = []          # [(stop_id, metros_desde_origen)] en el orden del viaje
        minimo = 0.0
        for sid, p in paradas:
            if not p:
                continue
            cand = self.candidatos(p['lat'], p['lon'])
            # cada parada debe quedar por delante de la anterior (recorridos que se cruzan)
            validos = [c for c in cand if c[0] >= minimo - 30] or cand
            d = min(validos, key=lambda c: (c[2] > 40, c[0]))[0]
            self.paradas.append((sid, d))
            minimo = d

    def candidatos(self, lat, lon, max_dist=80):
        """Proyecciones sobre tramos cercanos: [(metros_a_lo_largo, rumbo, distancia_al_trazado)]."""
        px, py = self.proy.xy(lat, lon)
        res, mejor = [], None
        for i, ((ax, ay), (bx, by)) in enumerate(zip(self.xy, self.xy[1:])):
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
            d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
            item = (self.acum[i] + t * math.sqrt(l2), i, d)
            if mejor is None or d < mejor[2]:
                mejor = item
            if d <= max_dist:
                res.append(item)
        if not res and mejor:
            res = [mejor]
        return [(a, self.rumbo_en(i), d) for a, i, d in res]

    def rumbo_en(self, i):
        """Rumbo (0 = norte, sentido horario) del tramo i, suavizado con sus vecinos."""
        a = self.xy[max(0, i - 1)]
        b = self.xy[min(len(self.xy) - 1, i + 2)]
        return (math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) + 360) % 360

    def situar(self, lat, lon, parada_ref=None):
        """(metros_a_lo_largo, rumbo, distancia_al_trazado). La parada de referencia desambigua
        los tramos que pasan dos veces cerca del mismo punto."""
        cand = self.candidatos(lat, lon)
        pista = self.posicion_parada(parada_ref)
        if pista is not None and len(cand) > 1:
            return min(cand, key=lambda c: (c[2] > 60, abs(c[0] - pista)))
        return min(cand, key=lambda c: c[2])

    def posicion_parada(self, stop_id):
        return next((d for s, d in self.paradas if s == stop_id), None)

    @property
    def largo(self):
        return self.acum[-1]

    def punto_en(self, metros):
        """(lat, lon) del punto situado a ``metros`` del origen del recorrido."""
        metros = max(0.0, min(self.acum[-1], metros))
        i = max(0, min(len(self.acum) - 2, bisect.bisect_right(self.acum, metros) - 1))
        largo = self.acum[i + 1] - self.acum[i]
        t = 0.0 if largo == 0 else (metros - self.acum[i]) / largo
        (ax, ay), (bx, by) = self.xy[i], self.xy[i + 1]
        return self.proy.latlon(ax + t * (bx - ax), ay + t * (by - ay))

    def tramo_de(self, metros):
        """Índice i del tramo entre la parada i y la i+1 que contiene ``metros`` (−1 antes de la primera)."""
        i = -1
        for k, (_, d) in enumerate(self.paradas):
            if d <= metros:
                i = k
        return i

    def paradas_entre(self, desde_m, hasta_m):
        return sum(1 for _, d in self.paradas if desde_m < d <= hasta_m)
