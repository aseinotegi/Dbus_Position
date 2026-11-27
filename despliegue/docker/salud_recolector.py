"""Healthcheck del recolector: estado.json reciente y al menos un feed correcto en los últimos 10 minutos."""

import json
import os
import sys
from datetime import datetime, timezone

ruta = os.path.join(os.environ.get('DBUS_DATOS', '/app/datos'), 'red', 'estado.json')
try:
    with open(ruta, encoding='utf-8') as f:
        estado = json.load(f)
    actualizado = datetime.fromisoformat(estado['actualizado_utc'].replace('Z', '+00:00'))
    edad = (datetime.now(timezone.utc) - actualizado).total_seconds()
    ok = edad < 180 and estado.get('feeds_ok_10min', 0) > 0
    if not ok:
        print(f'estado.json de hace {edad:.0f} s, feeds correctos: {estado.get("feeds_ok_10min")}')
    sys.exit(0 if ok else 1)
except (OSError, ValueError, KeyError) as exc:
    print(f'Sin estado válido: {exc}')
    sys.exit(1)
