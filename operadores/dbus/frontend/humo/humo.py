"""Prueba de humo del frontend: carga la app en Chromium sin cabeza y recorre cada pestaña.

Sin red real: la API se sustituye por datos de prueba (`page.route`) y los teselas se cortan. Las librerías de
terceros (Leaflet, MapLibre...) vienen del CDN de index.html; se descargan una vez a una carpeta de caché.

Uso (venv aparte, no es dependencia del proyecto):
    python -m venv .venv-humo && .venv-humo/bin/pip install playwright
    .venv-humo/bin/playwright install chromium          # en CI además: --with-deps
    .venv-humo/bin/python operadores/dbus/frontend/humo/humo.py [--lengua es|eu|en] [--con-ubicacion] [--modo todos|directo|simulacion]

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
        'ronda': 1, 'fusion': {}, 'discrepancias': [], 'etiqueta': 'Prueba', 'lineas': ['E5'], 'vehiculos': [{'id': 'bus-1', 'linea': 'E5', 'lat': ORIGEN[0], 'lon': ORIGEN[1],
                                   'rumbo': 90, 'destino': 'Prueba', 'gps_utc': GPS, 'rastro': []}]},
    '/api/recorrido': {'puntos': [[ORIGEN[0], ORIGEN[1]], [ORIGEN[0] + 0.0067, ORIGEN[1]], [ORIGEN[0] + 0.0067, ORIGEN[1] + 0.0118]],
                       'acum': [0, 745, 1650]},   # primero al norte (rumbo 0°), luego al este
    '/api/rutas': [],
    '/api/lineas': {'type': 'FeatureCollection', 'features': []},
    '/api/plan/lineas': [],
    '/api/plan/vehiculos': {'vehiculos': [{'grupo': 'euskotren', 'linea': 'E1', 'destino': 'Hendaia', 'operador': 'Euskotren', 'lat': ORIGEN[0] + 0.001,
                                           'lon': ORIGEN[1], 'viaje': 'v1', 'proxima': 'Amara', 'tiempo_real': True, 'retraso_s': 0, 'fuente': 'estimada',
                                           'hacia_siguiente': [[ORIGEN[0] + 0.001, ORIGEN[1]], [ORIGEN[0] + 0.002, ORIGEN[1]], [ORIGEN[0] + 0.003, ORIGEN[1]]]}]},
    '/api/plan/vias': {'type': 'FeatureCollection', 'features': []},
    # Dos andenes de la misma estación (una sola marca), una parada de Dbus y una de Renfe: Cerca lista tres
    '/api/plan/paradas': {'paradas': [['euskotren:1', 'Amara', 'Donostia', ORIGEN[0] + 0.001, ORIGEN[1], 'euskotren', 'tren'],
                                      ['euskotren:2', 'Amara', 'Donostia', ORIGEN[0] + 0.0012, ORIGEN[1], 'euskotren', 'tren'],
                                      ['dbus:135', 'Boulevard', 'Donostia', ORIGEN[0] - 0.002, ORIGEN[1], 'dbus', 'bus'],
                                      ['renfe:1', 'Donostia-Atotxa', 'Donostia', ORIGEN[0] + 0.004, ORIGEN[1], 'renfe', 'tren']]},
    '/api/plan/parada': {'nombre': 'Amara', 'municipio': 'Donostia', 'operador': 'Euskotren', 'lineas': [
        {'grupo': 'euskotren', 'linea': 'E1', 'destino': 'Hendaia', 'color': '#1747a6', 'pasos': [{'minutos': 4, 'tiempo_real': True}]}]},
    '/api/parada': {'id': '135', 'nombre': 'Boulevard', 'grupos': [{'linea': 'E5', 'destino': 'Prueba', 'pasos': [{'minutos': 3, 'origen': 'gps'}]}]},
    '/api/plan/favoritas': {},
    '/api/plan/avisos': [],
    '/api/plan/bidegorris': {'type': 'FeatureCollection', 'features': []},
    '/api/plan/bici': [],
}

# Modo repetición (simulación): el bus va por un recorrido (se mueve a lo largo de él) y hay marcador de aciertos
_ERR = {'n': 12, 'error_medio_s': 40, 'dentro_2min': 0.8}
SIMULACION = {
    'modo': 'simulacion', 'etiqueta': 'Simulación con prueba', 'ritmo': 10, 'reloj_utc': GPS, 'rondas_total': 5,
    'simulacion': {'vuelta': 2, 'marcador': {
        'pendientes': 3, 'total': {'gps': _ERR, 'dbus': {**_ERR, 'error_medio_s': 70}, 'horario': {**_ERR, 'error_medio_s': 200}},
        'antelacion': {'5': {'gps': _ERR, 'dbus': {**_ERR, 'error_medio_s': 60}}},
        'ultimos': [{'linea': 'E5', 'parada': 'Prueba', 'real': GPS, 'antelacion_min': 5, 'errores': {'gps': 10, 'dbus': -70, 'horario': 200}}]}},
    'vehiculos': [{**SALIDAS['/api/datos']['vehiculos'][0], 'via': {'shape': 'S1', 'm': 500, 'm_gps': 300},
                   'estimado': {'rumbo': 90, 'tramo': [[ORIGEN[0], ORIGEN[1]], [ORIGEN[0], ORIGEN[1] + 0.003]], 'avance_m': 200,
                                'fuente': 'prueba', 'factor': 1.0}}],
}


# Cadenas castellanas que ya salieron en euskera/inglés (P1, 10/12/2026): no deben volver a verse con la app en otra lengua
CASTELLANO = re.compile(r'Acerca de los datos|Ver mapa|Ver lista|Ningún vehículo|solo horario, sin posición|'
                        r'Datos: operadores|Bici: dBizi|Mover el bus|Diagnóstico de datos|No es una app oficial de los')
# Texto visible y atributos accesibles; devuelve los que siguen en castellano: o están en la lista de arriba, o son
# una clave del diccionario (texto fuente) que no se tradujo
JS_VISIBLE = '''(patron) => {
  const re = new RegExp(patron), mal = new Set();
  const revisa = (txt, el) => { const x = txt.trim();
    if (x && el.checkVisibility() && !el.closest('.texto-grande-aa') && (re.test(x) || (DICCIONARIO[x] && DICCIONARIO[x] !== x))) mal.add(x.slice(0, 80)); };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const n = w.currentNode; if (!n.parentElement.closest('script,style')) revisa(n.nodeValue, n.parentElement); }
  document.querySelectorAll('[placeholder],[aria-label],[title]').forEach((e) => ['placeholder', 'aria-label', 'title']
    .forEach((a) => { if (e.getAttribute(a)) revisa(e.getAttribute(a), e); }));
  return [...mal];
}'''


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
    ap.add_argument('--modo', default='todos', choices=['todos', 'directo', 'simulacion'])   # todos: una pasada por modo
    ap.add_argument('--cache', default=str(Path(tempfile.gettempdir()) / 'humo-cdn'))
    ap.add_argument('--capturas', help='carpeta donde guardar una captura por pestaña')
    a = ap.parse_args(argv)
    if a.modo == 'todos':
        resto = [x for x in (sys.argv[1:] if argv is None else argv)]
        return max(main(resto + ['--modo', m]) for m in ('directo', 'simulacion'))
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    srv = servidor_estatico()
    base = f'http://127.0.0.1:{srv.server_port}'
    fallos, sin_dato = [], set()
    salidas = {**SALIDAS, '/api/datos': {**SALIDAS['/api/datos'], **(SIMULACION if a.modo == 'simulacion' else {})}}

    def api(route):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta in salidas:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(salidas[ruta]))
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
        # El autobús se pinta; en repetición, además, el aviso de simulación, el marcador y el bus colocado sobre su
        # recorrido (rumbo 0° del primer tramo, no el 90° del GPS: pasa por el módulo de movimiento)
        try:
            pag.wait_for_selector('.bus-animado .cuerpo', timeout=5000)
            if a.modo == 'simulacion':
                pag.wait_for_function("document.querySelector('.bus-animado .cuerpo')?.style.transform === 'rotate(0deg)'", timeout=5000)
                if 'SIMULACIÓN' not in pag.inner_text('#modo'):
                    fallos.append('modo simulación: falta el aviso «SIMULACIÓN»')
                if pag.is_hidden('#marcador'):
                    fallos.append('modo simulación: el marcador no se muestra')
        except PlaywrightTimeout:
            fallos.append('el autobús no se pinta (o, en simulación, no se coloca sobre su recorrido)')
        for vista in ('mapa', 'lineas', 'cerca', 'info'):
            pag.click(f'.pestana-app[data-vista="{vista}"]')
            try:
                pag.wait_for_function('v => document.body.dataset.vista === v', arg=vista, timeout=3000)
            except PlaywrightTimeout:
                fallos.append(f'la pestaña {vista} no se abre')
            pag.wait_for_load_state('networkidle')
            if vista == 'cerca' and a.con_ubicacion:
                # Cerca: 3 tarjetas (los dos andenes de Amara, una sola), numeradas 1..3 como sus marcas y por distancia
                try:
                    pag.wait_for_selector('#cerca-salidas-2 .num', timeout=5000)
                    numeros = pag.evaluate("[...document.querySelectorAll('.cerca-num')].map((e) => e.textContent).join()")
                    marcas = pag.evaluate("[...document.querySelectorAll('.cerca-marca')].map((e) => e.textContent).join()")
                    if numeros != '1,2,3' or marcas != numeros:
                        fallos.append(f'Cerca: numeración de la lista ({numeros}) y del mapa ({marcas})')
                    if 'Amara' not in pag.inner_text('.cerca-tarjeta[data-i="0"]'):
                        fallos.append('Cerca: la estación más cercana no va la primera')
                except PlaywrightTimeout:
                    fallos.append('Cerca: no salen las tres paradas con sus salidas')
            if a.lengua != 'es':
                # Con «Acerca de los datos» desplegado, nada en castellano en ninguna pestaña
                pag.evaluate("document.querySelector('details.acerca').open = true")
                fallos += [f'sin traducir al {a.lengua} ({vista}): «{x}»' for x in pag.evaluate(JS_VISIBLE, CASTELLANO.pattern)]
            if a.capturas:
                Path(a.capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{a.capturas}/{a.lengua}-{vista}.png')
        nav.close()
    srv.shutdown()
    # 404 de /api/plan/... sin dato: un fallo de la prueba (falta fixture), no de la app
    fallos += [f'sin dato de prueba para {r}' for r in sorted(sin_dato)]
    print('\n'.join(fallos) if fallos else f'humo OK ({a.lengua}, {"con" if a.con_ubicacion else "sin"} ubicación, {a.modo})')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
