import json
import urllib.request

with urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=10) as respuesta:
    raise SystemExit(0 if json.load(respuesta).get('ok') else 1)
