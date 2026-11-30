"""Salud del vigilante: escribió su latido en los últimos 15 minutos."""

import os
import sys
import time

ruta = os.environ.get('VIGILANTE_LATIDO', '/tmp/vigilante.latido')
try:
    sys.exit(0 if time.time() - os.path.getmtime(ruta) < 900 else 1)
except OSError:
    sys.exit(1)
