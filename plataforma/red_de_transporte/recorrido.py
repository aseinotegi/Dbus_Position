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
        self.ajustadas_por_orden = 0   # paradas que el deslizamiento habría dejado detrás de la anterior
        for sid, p in paradas:
            if not p:
                continue
            todas = self._proyecciones(p['lat'], p['lon'])
            cand = self._cercanas(todas)
            # Pasada: la primera (menos metros) a ≤ 40 m que queda por delante de la parada anterior, para los
            # recorridos que pasan dos veces cerca (cruces, ida y vuelta por la misma calle)
            validos = [c for c in cand if c[0] >= minimo - 30] or cand
            elegida = min(validos, key=lambda c: (c[2] > 40, c[0]))
            # La de menos metros de esa pasada suele ser el final de un tramo anterior, hasta 40 m antes de la parada
            # (26 % de las paradas de Dbus a más de 30 m, #326): se sigue el trazado mientras se acerca a la parada
            metros = self._mas_cerca_en_su_pasada(todas, elegida)[0]
            if self.paradas and elegida[0] >= minimo and metros < self.paradas[-1][1]:
                # El orden del horario y el trazado no cuadran (dos paradas en el mismo punto antes del ajuste): no
                # se desordena lo que estaba en orden
                metros = self.paradas[-1][1]
                self.ajustadas_por_orden += 1
            self.paradas.append((sid, metros))
            # La pasada de la siguiente se elige con la posición de antes (sin deslizar), para que ninguna parada
            # cambie de pasada por este ajuste
            minimo = elegida[0]

    def _proyecciones(self, lat, lon):
        """Proyección sobre cada tramo del trazado: [(metros_a_lo_largo, i, distancia, t)]."""
        px, py = self.proy.xy(lat, lon)
        res = []
        for i, ((ax, ay), (bx, by)) in enumerate(zip(self.xy, self.xy[1:])):
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
            d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
            res.append((self.acum[i] + t * math.sqrt(l2), i, d, t))
        return res

    @staticmethod
    def _cercanas(todas, max_dist=80):
        """Las proyecciones a ≤ ``max_dist`` (o la más cercana si no hay ninguna)."""
        res = [c for c in todas if c[2] <= max_dist]
        if not res and todas:
            res = [min(todas, key=lambda c: c[2])]
        return res

    def _mas_cerca_en_su_pasada(self, todas, c):
        """Desde la proyección ``c``, sigue el trazado mientras se acerca a la parada: el mínimo de distancia de esa
        pasada. Una proyección en mitad de un tramo ya es un mínimo; una en el final de un tramo (``t`` = 1) sigue al
        siguiente salvo que éste empiece por alejarse (el vértice es el mínimo). Solo avanza y la distancia no sube,
        así que no salta a otra pasada."""
        while c[3] >= 1:
            j = c[1] + 1
            while j < len(todas) and self.acum[j + 1] == self.acum[j]:
                j += 1                                  # puntos repetidos: tramos de largo cero
            if j >= len(todas) or todas[j][3] <= 0 or todas[j][2] > c[2]:
                break
            c = todas[j]
        return c

    def candidatos(self, lat, lon, max_dist=80):
        """Proyecciones sobre tramos cercanos: [(metros_a_lo_largo, rumbo, distancia_al_trazado)]."""
        return [(a, self.rumbo_en(i), d) for a, i, d, _t in self._cercanas(self._proyecciones(lat, lon), max_dist)]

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
