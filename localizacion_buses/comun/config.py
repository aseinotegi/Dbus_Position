"""Rutas del proyecto. ``DBUS_DATOS`` permite mover los datos de ejecución (p. ej. a un disco USB)."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PAQUETE = RAIZ / 'localizacion_buses'
DATOS = Path(os.environ.get('DBUS_DATOS', RAIZ / 'datos'))
CAPTURAS = DATOS / 'capturas'
INFORMES = DATOS / 'informes'
HISTORICO_DB = DATOS / 'historico.sqlite'
MODELO_TRAMOS = DATOS / 'modelo_tramos.json'
MUESTRAS = RAIZ / 'muestras'
ESTATICOS = PAQUETE / 'mapa_web' / 'estaticos'
