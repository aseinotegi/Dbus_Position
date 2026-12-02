"""Peticiones HTTP por trozos (``Range: bytes=…``) para servir ficheros grandes que se leen a saltos (PMTiles)."""

from __future__ import annotations

import re

_RANGO = re.compile(r'^bytes=(\d*)-(\d*)$')
MAX_TROZO = 16 * 1024 * 1024        # un trozo nunca pasa de 16 MB (PMTiles pide de KB en KB)


def parsear(cabecera, tamano):
    """(inicio, fin) inclusivos del trozo pedido; None si no hay cabecera; 'invalido' si no se puede servir.

    Solo un rango por petición (``bytes=a-b``, ``bytes=a-`` o ``bytes=-n``), como piden los lectores de PMTiles.
    """
    if not cabecera:
        return None
    m = _RANGO.match(cabecera.strip())
    if not m or tamano <= 0 or (not m.group(1) and not m.group(2)):
        return 'invalido'
    if not m.group(1):                                  # los últimos n bytes
        n = int(m.group(2))
        if n == 0:
            return 'invalido'
        inicio, fin = max(0, tamano - n), tamano - 1
    else:
        inicio = int(m.group(1))
        fin = int(m.group(2)) if m.group(2) else tamano - 1
        fin = min(fin, tamano - 1)
    if inicio > fin or inicio >= tamano or fin - inicio + 1 > MAX_TROZO:
        return 'invalido'
    return inicio, fin
