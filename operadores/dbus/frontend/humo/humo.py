"""Prueba de humo del frontend: carga la app en Chromium sin cabeza y recorre cada pestaña.

Sin red real: la API se sustituye por datos de prueba (`page.route`) y los teselas se cortan. Las librerías de
terceros (Leaflet, MapLibre...) vienen del CDN de index.html; se descargan una vez a una carpeta de caché.

Uso (venv aparte, no es dependencia del proyecto):
    python -m venv .venv-humo && .venv-humo/bin/pip install playwright
    .venv-humo/bin/playwright install chromium          # en CI además: --with-deps
    .venv-humo/bin/python operadores/dbus/frontend/humo/humo.py [--lengua es|eu|en] [--con-ubicacion]

Sale con 1 si hay errores de consola, excepciones de la página o peticiones a la API sin dato de prueba.
"""
import argparse
from datetime import datetime, timezone
import functools
import http.server
import json
import mimetypes
import re
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
CDN = re.compile(r'^https://unpkg\.com/')
ORIGEN = (43.3183, -1.9812)   # Donostia
GPS = datetime.now(timezone.utc).isoformat()

SALIDAS = {
    '/api/datos': {
        'modo': 'directo', 'fuentes': {'Posiciones': {'estado': 'ok'}}, 'gtfs': {'disponible': True},
        'ronda': 1, 'fusion': {}, 'discrepancias': [], 'etiqueta': 'Prueba', 'vehiculos': [{'id': 'bus-1', 'linea': 'E5', 'lat': ORIGEN[0], 'lon': ORIGEN[1],
                                   'rumbo': 90, 'destino': 'Prueba', 'gps_utc': GPS}]},
    '/api/rutas': [],
    '/api/lineas': {'type': 'FeatureCollection', 'features': []},
    '/api/plan/lineas': [],
    '/api/plan/vehiculos': [],
    '/api/plan/vias': {'type': 'FeatureCollection', 'features': []},
    '/api/plan/paradas': [],
    '/api/plan/favoritas': {},
    '/api/plan/avisos': [],
    '/api/plan/bidegorris': {'type': 'FeatureCollection', 'features': []},
    '/api/plan/bici': [],
}


def servidor_estatico():
    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    manejador = functools.partial(Silencioso, directory=str(FRONTEND))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), manejador)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def desde_cache(cache: Path, url: str) -> bytes:
    f = cache / re.sub(r'\W', '_', url)
    if not f.exists():
        with urllib.request.urlopen(url, timeout=30) as r:
            f.write_bytes(r.read())
    return f.read_bytes()


def main(argv=None) -> int:
    from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
    ap = argparse.ArgumentParser()
    ap.add_argument('--lengua', default='es', choices=['es', 'eu', 'en'])
    ap.add_argument('--con-ubicacion', action='store_true')
    ap.add_argument('--cache', default=str(Path(tempfile.gettempdir()) / 'humo-cdn'))
    ap.add_argument('--capturas', help='carpeta donde guardar una captura por pestaña')
    a = ap.parse_args(argv)
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    srv = servidor_estatico()
    base = f'http://127.0.0.1:{srv.server_port}'
    fallos, sin_dato = [], set()

    def api(route):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta in SALIDAS:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(SALIDAS[ruta]))
        else:
            sin_dato.add(ruta)
            route.fulfill(status=404, content_type='application/json', body='{}')

    with sync_playwright() as p:
        nav = p.chromium.launch()
        ctx = nav.new_context(
            viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True, locale=a.lengua,
            geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if a.con_ubicacion else None,
            permissions=['geolocation'] if a.con_ubicacion else [])
        pag = ctx.new_page()
        def consola(m):
            # Lo abortado a propósito fuera del servidor local (teselas, fuentes) no cuenta
            if m.type == 'error' and (m.location.get('url', '').startswith(base) or not m.location.get('url')
                                      or 'Failed to load resource' not in m.text):
                fallos.append(f'consola: {m.text} {m.location.get("url", "")}')
        pag.on('console', consola)
        pag.on('pageerror', lambda e: fallos.append(f'excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(
            body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        # Fuera del servidor local y del CDN no sale nada (teselas, fuentes...)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{a.lengua}')")
        pag.goto(f'{base}/index.html', wait_until='load')
        pag.wait_for_load_state('networkidle')
        # Hojas de estilo del CDN: una con 0 reglas (tipo MIME mal servido) deja el mapa roto sin otro síntoma
        hojas = pag.evaluate('''() => [...document.styleSheets].filter((h) => (h.href || '').includes('unpkg.com'))
            .map((h) => [h.href, h.cssRules.length])''')
        if not hojas:
            fallos.append('no se cargó ninguna hoja de estilo del CDN')
        fallos += [f'hoja sin reglas: {u}' for u, n in hojas if n == 0]
        # La bienvenida (primera vez) se cierra con «Ver todo»; si no sale o no se cierra, es un fallo
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
            pag.wait_for_selector('#bienvenida', state='hidden')
        except PlaywrightTimeout:
            fallos.append('la bienvenida no se muestra o no se cierra')
        for vista in ('mapa', 'lineas', 'cerca', 'info'):
            pag.click(f'.pestana-app[data-vista="{vista}"]')
            try:
                pag.wait_for_function('v => document.body.dataset.vista === v', arg=vista, timeout=3000)
            except PlaywrightTimeout:
                fallos.append(f'la pestaña {vista} no se abre')
            pag.wait_for_load_state('networkidle')
            if a.capturas:
                Path(a.capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{a.capturas}/{a.lengua}-{vista}.png')
        nav.close()
    srv.shutdown()
    # 404 de /api/plan/... sin dato: un fallo de la prueba (falta fixture), no de la app
    fallos += [f'sin dato de prueba para {r}' for r in sorted(sin_dato)]
    print('\n'.join(fallos) if fallos else f'humo OK ({a.lengua}, {"con" if a.con_ubicacion else "sin"} ubicación)')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
