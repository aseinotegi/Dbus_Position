"""Healthcheck de Docker: consulta /salud por HTTP o, si el servicio va con --https, por HTTPS."""

import json
import os
import ssl
import sys
import urllib.request

PUERTO = os.environ.get('PUERTO', '8080')
contexto = ssl.create_default_context()
contexto.check_hostname = False
contexto.verify_mode = ssl.CERT_NONE          # certificado autofirmado local

for url in (f'http://127.0.0.1:{PUERTO}/salud', f'https://127.0.0.1:{PUERTO}/salud'):
    try:
        with urllib.request.urlopen(url, timeout=8, context=contexto if url.startswith('https') else None) as r:
            datos = json.load(r)
            sys.exit(0 if datos.get('ok') else 1)
    except urllib.error.HTTPError as e:
        print(f'{url}: HTTP {e.code}')
        sys.exit(1)
    except Exception:  # noqa: BLE001 - probar el otro esquema
        continue
sys.exit(1)
