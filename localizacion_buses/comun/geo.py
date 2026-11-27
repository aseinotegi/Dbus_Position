"""Cálculos geométricos sencillos (distancias en metros)."""

from __future__ import annotations

import math

RADIO_TIERRA_M = 6371008.8


def haversine_m(lat1, lon1, lat2, lon2):
    """Distancia en línea recta sobre la esfera, en metros."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RADIO_TIERRA_M * math.asin(min(1.0, math.sqrt(a)))


def coordenada_valida(lat, lon):
    return (lat is not None and lon is not None and math.isfinite(lat) and math.isfinite(lon)
            and abs(lat) <= 90 and abs(lon) <= 180 and not (lat == 0 and lon == 0))


class Proyector:
    """Proyección equirectangular local: suficiente para distancias urbanas (<20 km)."""

    def __init__(self, lat0, lon0):
        self.lat0 = lat0
        self.lon0 = lon0
        self.kx = math.cos(math.radians(lat0)) * math.pi / 180 * RADIO_TIERRA_M
        self.ky = math.pi / 180 * RADIO_TIERRA_M

    def xy(self, lat, lon):
        return ((lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky)

    def latlon(self, x, y):
        return (self.lat0 + y / self.ky, self.lon0 + x / self.kx)


def distancia_a_polilinea_m(proyector, puntos_xy, lat, lon):
    """Distancia mínima (m) de un punto a una polilínea ya proyectada [(x, y), ...]."""
    px, py = proyector.xy(lat, lon)
    mejor = float('inf')
    for (ax, ay), (bx, by) in zip(puntos_xy, puntos_xy[1:]):
        dx, dy = bx - ax, by - ay
        largo2 = dx * dx + dy * dy
        t = 0.0 if largo2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / largo2))
        cx, cy = ax + t * dx, ay + t * dy
        d = math.hypot(px - cx, py - cy)
        if d < mejor:
            mejor = d
    return mejor
