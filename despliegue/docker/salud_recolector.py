"""Comprueba exclusivamente el estado persistido por este contenedor."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from localizacion_buses.recopilacion_red.salud import evaluar

ruta = os.path.join(os.environ.get('DBUS_DATOS', '/app/datos'), 'red', 'estado.json')
try:
    with open(ruta, encoding='utf-8') as f:
        estado = json.load(f)
    resultado = evaluar(estado)
    if not resultado['ok']:
        print('; '.join(resultado['motivos']))
    sys.exit(0 if resultado['ok'] else 1)
except (OSError, ValueError, KeyError) as exc:
    print(f'Sin estado válido: {exc}')
    sys.exit(1)
