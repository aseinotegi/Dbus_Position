"""Prueba de humo del frontend: carga la app en Chromium sin cabeza y recorre cada pestaña.

Sin red real: la API se sustituye por datos de prueba (`page.route`) y los teselas se cortan. Las librerías de
terceros (Leaflet, MapLibre...) vienen del CDN de index.html; se descargan una vez a una carpeta de caché.
axe-core (#139, accesibilidad) se baja igual a esa caché y se inyecta solo en la prueba: la app no lo carga.

Uso (venv aparte, no es dependencia del proyecto):
    python -m venv .venv-humo && .venv-humo/bin/pip install playwright
    .venv-humo/bin/playwright install chromium          # en CI además: --with-deps
    .venv-humo/bin/python operadores/dbus/frontend/humo/humo.py [--lengua es|eu|en] [--con-ubicacion] [--modo todos|directo|simulacion]

Sale con 1 si hay errores de consola, excepciones de la página o peticiones a la API sin dato de prueba.
"""
import argparse
from datetime import datetime, timedelta, timezone
import functools
import http.server
import json
import mimetypes
import re
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

FRONTEND = Path(__file__).resolve().parents[1]
CDN = re.compile(r'^https://unpkg\.com/')
ORIGEN = (43.3183, -1.9812)   # Donostia
GPS = datetime.now(timezone.utc).isoformat()
FECHAS = [(datetime.now(ZoneInfo('Europe/Madrid')).date() + timedelta(days=i)).isoformat() for i in range(7)]   # hoy de Gipuzkoa, como el cliente (#480)

# PA2 (#166), a más de 1 km de todo lo demás (no entran en Cerca): dos paradas de operadores distintos en el mismo punto (una
# pila) y dos de Dbus a 20 m (a zoom 18, dos marcas sueltas; la segunda no carga: «Sin datos ahora»)
PILA = (ORIGEN[0] + 0.012, ORIGEN[1] + 0.012)
PAR = (ORIGEN[0] + 0.012, ORIGEN[1] + 0.016)
PARADAS_PILAS = [['dbus:901', 'Plaza Pila', 'Donostia', PILA[0], PILA[1], 'dbus', 'bus'],
                 ['lurraldebus:901', 'Plaza Pila', 'Donostia', PILA[0], PILA[1], 'lurraldebus', 'bus'],
                 ['dbus:902', 'Par Uno', 'Donostia', PAR[0], PAR[1], 'dbus', 'bus'],
                 ['dbus:903', 'Par Dos', 'Donostia', PAR[0] + 0.00018, PAR[1], 'dbus', 'bus']]

SALIDAS = {
    '/api/datos': {
        'modo': 'directo', 'fuentes': {'Posiciones': {'estado': 'ok'}}, 'gtfs': {'disponible': True},
        'ronda': 1, 'fusion': {}, 'discrepancias': [], 'etiqueta': 'Prueba', 'lineas': ['E5'], 'vehiculos': [{'id': 'bus-1', 'viaje_id': 'v9', 'linea': 'E5', 'lat': ORIGEN[0], 'lon': ORIGEN[1],
                                   'rumbo': 90, 'destino': 'Prueba', 'gps_utc': GPS, 'rastro': []}]},
    '/api/recorrido': {'puntos': [[ORIGEN[0], ORIGEN[1]], [ORIGEN[0] + 0.0067, ORIGEN[1]], [ORIGEN[0] + 0.0067, ORIGEN[1] + 0.0118]],
                       'acum': [0, 745, 1650]},   # primero al norte (rumbo 0°), luego al este
    '/api/rutas': [{'linea': 'E5', 'nombre': 'Prueba', 'gps': True}, {'linea': 'E7', 'nombre': 'Sin posición', 'gps': False}],
    '/api/lineas': {'type': 'FeatureCollection', 'features': []},
    # Líneas: una de Dbus y una de Euskotren; la ficha, el horario de hoy a 6 días y lo que falta en tu parada más cercana
    '/api/plan/lineas': {'lineas': [
        {'operador': 'dbus', 'linea': 'E5', 'nombre': 'Prueba', 'grupo': 'dbus', 'color': None, 'destinos': ['Amara', 'Boulevard']},
        {'operador': 'dbus', 'linea': 'B1', 'nombre': '', 'grupo': 'dbus', 'color': None, 'destinos': [], 'servicio_hoy': False,
         'dias': ['2099-01-03', '2099-01-04']},      # búho: solo fines de semana (como el servidor real: sin destinos ni nombre)
        {'operador': 'dbus', 'linea': 'B2', 'nombre': '', 'grupo': 'dbus', 'color': None, 'destinos': [], 'servicio_hoy': False,
         'dias': ['2099-01-03']},      # búho cuya ficha da 404 (ver `api`)
        {'operador': 'dbus', 'linea': 'B5', 'nombre': '', 'grupo': 'dbus', 'color': None, 'destinos': ['Sin viajes'], 'servicio_hoy': False, 'dias': []},
        {'operador': 'euskotren', 'linea': 'E1', 'nombre': 'Hendaia', 'grupo': 'euskotren', 'color': '#1747a6', 'destinos': ['Hendaia', 'Bilbo']}]},
    '/api/plan/linea': {'operador': 'dbus', 'operador_nombre': 'Dbus', 'linea': 'E5', 'nombre': 'Prueba', 'grupo': 'dbus', 'color': None, 'modo': 'bus',
                        'sentidos': [{'destino': 'Amara', 'trazado': [[ORIGEN[0], ORIGEN[1]], [ORIGEN[0] + 0.004, ORIGEN[1]]],
                                      'paradas': [{'id': 'dbus:1', 'nombre': 'Boulevard', 'lat': ORIGEN[0], 'lon': ORIGEN[1], 'proximas': [{'minutos': 3, 'tiempo_real': True}]},
                                                  {'id': 'dbus:2', 'nombre': 'Amara', 'lat': ORIGEN[0] + 0.004, 'lon': ORIGEN[1], 'proximas': []}]},
                                     {'destino': 'Boulevard', 'trazado': [[ORIGEN[0] + 0.004, ORIGEN[1]], [ORIGEN[0], ORIGEN[1]]],
                                      'paradas': [{'id': 'dbus:3', 'nombre': 'Amara', 'lat': ORIGEN[0] + 0.004, 'lon': ORIGEN[1], 'proximas': []},
                                                  {'id': 'dbus:4', 'nombre': 'Boulevard', 'lat': ORIGEN[0], 'lon': ORIGEN[1], 'proximas': []}]}]},
    '/api/plan/horario': {'estado': 'normal', 'fecha': FECHAS[0], 'salidas': 2, 'dias': [
        {'fecha': f, 'estado': 'normal' if i != 2 else 'reducido', 'salidas': 2 if i != 2 else 1} for i, f in enumerate(FECHAS)],
        'sentidos': [{'destino': 'Amara', 'paradas': [{'id': 'dbus:1', 'nombre': 'Boulevard', 'horas': ['00:05', '23:55']}]},
                     {'destino': 'Boulevard', 'paradas': [{'id': 'dbus:3', 'nombre': 'Amara', 'horas': ['06:00']}]}]},
    '/api/plan/vehiculos': {'vehiculos': [{'grupo': 'euskotren', 'linea': 'E1', 'destino': 'Hendaia', 'operador': 'Euskotren', 'lat': ORIGEN[0] + 0.001,
                                           'lon': ORIGEN[1], 'viaje': 'v1', 'proxima': 'Amara', 'tiempo_real': True, 'retraso_s': 0, 'fuente': 'estimada',
                                           'hacia_siguiente': [[ORIGEN[0] + 0.001, ORIGEN[1]], [ORIGEN[0] + 0.002, ORIGEN[1]], [ORIGEN[0] + 0.003, ORIGEN[1]]]}]},
    '/api/plan/vias': {'type': 'FeatureCollection', 'features': []},
    # Dos andenes de la misma estación (una sola marca), una parada de Dbus y una de Renfe: Cerca lista tres
    '/api/plan/paradas': {'paradas': [['euskotren:1', 'Amara', 'Donostia', ORIGEN[0] + 0.001, ORIGEN[1], 'euskotren', 'tren'],
                                      ['euskotren:2', 'Amara', 'Donostia', ORIGEN[0] + 0.0012, ORIGEN[1], 'euskotren', 'tren'],
                                      ['dbus:135', 'Boulevard', 'Donostia', ORIGEN[0] - 0.002, ORIGEN[1], 'dbus', 'bus'],
                                      ['renfe:1', 'Donostia-Atotxa', 'Donostia', ORIGEN[0] + 0.004, ORIGEN[1], 'renfe', 'tren']] + PARADAS_PILAS},
    '/api/plan/parada': {'nombre': 'Amara', 'municipio': 'Donostia', 'operador': 'Euskotren', 'lineas': [
        {'grupo': 'euskotren', 'linea': 'E1', 'destino': 'Hendaia', 'color': '#1747a6',
         'operador_id': 'euskotren', 'pasos': [{'minutos': 4, 'hora': '10:04', 'tiempo_real': True, 'viaje': 'v1', 'posicion': True}]},
        # Una salida sin posición en directo (Lurraldebus): se sigue por horario, nunca con un bus inventado
        {'grupo': 'dbus', 'linea': 'E7', 'destino': 'Altza', 'color': None, 'operador_id': 'dbus',
         'pasos': [{'minutos': 12, 'hora': '14:32', 'tiempo_real': False, 'viaje': 'v7', 'posicion': False}]}]},
    '/api/parada': {'id': '135', 'nombre': 'Boulevard', 'grupos': [{'linea': 'E5', 'destino': 'Prueba', 'pasos': [{'minutos': 3, 'origen': 'gps'}]}]},
    '/api/plan/favoritas': {'favoritas': [{'operador': 'dbus', 'linea': 'E5', 'grupo': 'dbus', 'color': None, 'modo': 'bus', 'sin_servicio': False, 'sentidos': [
        {'destino': 'Amara', 'parada': {'id': 'dbus:1', 'nombre': 'Boulevard', 'lat': ORIGEN[0], 'lon': ORIGEN[1], 'distancia_m': 20},
         'proximas': [{'minutos': 3, 'tiempo_real': True, 'viaje': 'v9'}]}]}]},
    # El recorrido del bus de la favorita (viaje v9) hasta su parada: Tus paradas lo dibuja con flechas, halo y destino
    '/api/plan/tramo': {'puntos': [[ORIGEN[0] - 0.003, ORIGEN[1] - 0.004], [ORIGEN[0] - 0.003, ORIGEN[1]], [ORIGEN[0], ORIGEN[1]]], 'aproximado': False},
    '/api/plan/avisos': [],
    '/api/plan/bidegorris': {'type': 'FeatureCollection', 'features': []},
    '/api/plan/bici': {'estaciones': [
        {'id': 'b1', 'nombre': 'Boulevard', 'direccion': 'Calle Prueba 1', 'lat': ORIGEN[0], 'lon': ORIGEN[1], 'bicis': 5, 'electricas': 2, 'mecanicas': 3,
         'huecos': 7, 'alquila': True, 'devuelve': True},
        {'id': 'b2', 'nombre': 'Amara', 'lat': ORIGEN[0] + 0.002, 'lon': ORIGEN[1] + 0.002, 'bicis': 0, 'huecos': 0, 'alquila': False, 'devuelve': False}]},
}

# Modo repetición (simulación): el bus va por un recorrido (se mueve a lo largo de él) y hay marcador de aciertos
_ERR = {'n': 12, 'error_medio_s': 40, 'dentro_2min': 0.8}
GRABACION = {'es': 'Buses del mapa grabados el', 'eu': 'Mapako autobusak,', 'en': 'Map buses recorded on'}   # la franja empieza por lo grabado
SIMULACION = {
    'modo': 'simulacion', 'etiqueta': 'Simulación con prueba', 'ritmo': 10, 'reloj_utc': GPS, 'rondas_total': 5,
    'simulacion': {'inicio_utc': '2026-12-14T06:30:00Z', 'fin_utc': '2026-12-14T09:30:00Z', 'vuelta': 2, 'marcador': {
        'pendientes': 3, 'total': {'gps': _ERR, 'dbus': {**_ERR, 'error_medio_s': 70}, 'horario': {**_ERR, 'error_medio_s': 200}},
        'antelacion': {'5': {'gps': _ERR, 'dbus': {**_ERR, 'error_medio_s': 60}}},
        'ultimos': [{'linea': 'E5', 'parada': 'Prueba', 'real': GPS, 'antelacion_min': 5, 'errores': {'gps': 10, 'dbus': -70, 'horario': 200}}]}},
    'vehiculos': [{**SALIDAS['/api/datos']['vehiculos'][0], 'via': {'shape': 'S1', 'm': 500, 'm_gps': 300},
                   'estimado': {'rumbo': 90, 'tramo': [[ORIGEN[0], ORIGEN[1]], [ORIGEN[0], ORIGEN[1] + 0.003]], 'avance_m': 200,
                                'fuente': 'prueba', 'factor': 1.0}}],
}


# Cadenas castellanas que ya salieron en euskera/inglés (P1, 10/12/2026): no deben volver a verse con la app en otra lengua
CASTELLANO = re.compile(r'Acerca de los datos|Mostrar la lista|Ampliar la lista|Recoger la lista|Ningún vehículo|solo horario, sin posición|'
                        r'Datos de Open Data|Bici dBizi|Mover el bus|Diagnóstico de datos|No es una app oficial de los')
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


def comprobar_mapa(pag):
    """Mapa: el menú de transportes (quitar y poner uno), el selector de líneas con su buscador y la estrella, y la bici
    (estaciones de dBizi con su tarjeta)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    try:
        pag.click('#btn-operadores')
        pag.wait_for_selector('#menu-operadores:not([hidden])', timeout=3000)
        if pag.locator('#chips .chip').count() != 6:
            fallos.append('Mapa: el menú no lista los seis transportes')
        pag.click('#chips .chip[data-grupo="bici"]')
        pag.wait_for_selector('#chips .chip[data-grupo="bici"][aria-pressed="false"]', timeout=3000)
        pag.click('#chips .chip[data-grupo="bici"]')
        pag.wait_for_selector('#chips .chip[data-grupo="bici"][aria-pressed="true"]', timeout=3000)
        pag.keyboard.press('Escape')
        pag.wait_for_selector('#menu-operadores', state='hidden', timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Mapa: el menú de transportes no quita, pone o cierra un transporte')
    try:
        # El botón del selector de líneas está oculto en la maqueta: se prueba por código
        pag.evaluate("document.querySelector('#abrir-favoritas').click()")
        pag.wait_for_selector('#rejilla li[data-linea="E5"]', timeout=3000)
        pag.fill('#buscador', 'zzz')
        pag.wait_for_selector('#rejilla li:not([data-linea])', timeout=3000)
        pag.fill('#buscador', 'E')
        pag.evaluate("document.querySelector('#rejilla li[data-linea=\"E5\"] .estrella').click()")
        pag.wait_for_selector('#rejilla li[data-linea="E5"] .estrella[aria-pressed="true"]', timeout=3000)
        pag.evaluate("document.querySelector('#rejilla li[data-linea=\"E5\"] .estrella').click()")
        pag.evaluate("document.querySelector('#cerrar-selector').click()")
        pag.wait_for_selector('#selector', state='hidden', timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Mapa: el selector de líneas no busca, marca la estrella o se cierra')
    try:
        pag.evaluate(f"window.mapa.setView([{ORIGEN[0]}, {ORIGEN[1]}], 16)")
        pag.wait_for_selector('.bici-estacion', timeout=5000)
        pag.evaluate("document.querySelector('.bici-estacion').dispatchEvent(new MouseEvent('click', { bubbles: true }))")
        pag.wait_for_selector('.bici-card .bici-app', timeout=3000)
        pag.wait_for_timeout(400)
        fallos += credito_libre(pag, 'Mapa, ficha abierta')
    except PlaywrightTimeout:
        fallos.append('Mapa: no salen las estaciones de dBizi o su tarjeta')
    return fallos


def comprobar_recoger_hoja(pag):
    """C2 (#119) y C4 (#147): con la hoja de Cerca desplegada y el mapa quieto, arrastrar el mapa no la recoge, un doble toque
    (zoom) tampoco y un toque simple sí (la lista sigue). El punto tocado se elige sin marca ni control encima."""
    abierta = "document.querySelector('#hoja-buses').dataset.abierta"
    fallos = []
    if pag.evaluate(abierta) != 'true':
        pag.click('#hoja-asa')
    try:
        pag.wait_for_function(abierta + " === 'true'", timeout=3000)
        pag.wait_for_function("(() => { const h = document.querySelector('#hoja-buses').getBoundingClientRect(); "
                              "return h.top > 0 && !document.querySelector('#mapa').classList.contains('zoom'); })()", timeout=3000)
    except Exception:
        return ['Cerca: la hoja no llega a quedar desplegada para probar el toque en el mapa']
    caja = pag.locator('#mapa').bounding_box()
    # Un punto del mapa visible (sobre la hoja no), que sea el propio mapa y no una marca, un control ni el aviso
    punto = pag.evaluate("""(c) => {
        const hoja = document.querySelector('#hoja-buses').getBoundingClientRect();
        for (let y = c.y + 150; y < Math.min(hoja.top - 20, c.y + 400); y += 20) {
          for (const f of [0.7, 0.55, 0.4]) {
            const x = c.x + c.width * f, e = document.elementFromPoint(x, y);
            if (e && e.id === 'mapa' || (e && e.classList.contains('leaflet-tile')) || (e && e.closest('.leaflet-map-pane') && !e.closest('.leaflet-marker-pane, .leaflet-popup-pane, .leaflet-tooltip-pane, .leaflet-control')
                && !e.closest('.leaflet-marker-icon, .leaflet-interactive'))) return [x, y];
          }
        }
        return null; }""", caja)
    if not punto:
        return ['Cerca: no hay un punto libre del mapa donde probar el toque']
    x, y = punto
    pag.mouse.move(x, y)
    pag.mouse.down()
    pag.mouse.move(x + 60, y + 10, steps=6)
    pag.mouse.up()
    pag.wait_for_timeout(400)
    if pag.evaluate(abierta) != 'true':
        fallos.append('Cerca: arrastrar el mapa recogió la hoja')
    pag.mouse.dblclick(x, y)
    pag.wait_for_timeout(600)          # más que el plazo del doble toque (250 ms)
    if pag.evaluate(abierta) != 'true':
        fallos.append('Cerca: un doble toque (zoom) en el mapa recogió la hoja')
    pag.wait_for_function("!document.querySelector('#mapa').classList.contains('zoom')", timeout=3000)
    pag.wait_for_timeout(300)
    pag.mouse.click(x, y)
    try:
        pag.wait_for_function(abierta + " === 'false'", timeout=3000)
    except Exception:
        fallos.append('Cerca: un toque en el mapa no recoge la hoja')
    if not pag.evaluate("document.querySelectorAll('.cerca-tarjeta').length"):
        fallos.append('Cerca: al recoger la hoja se perdió la lista')
    pag.evaluate("document.querySelector('#hoja-asa').click()")
    return fallos


JS_CREDITO_LIBRE = """() => {
  const c = document.querySelector('.leaflet-control-attribution.compacta');
  if (!c || getComputedStyle(c).display === 'none' || getComputedStyle(c).visibility === 'hidden') return 'no se ve';
  const r = c.getBoundingClientRect();
  if (r.width < 44 || r.height < 44) return `area de toque de ${Math.round(r.width)}x${Math.round(r.height)} px`;
  if (r.left < 0 || r.right > innerWidth || r.top < 0 || r.bottom > innerHeight) return 'fuera de la pantalla';
  const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  if (!e || !c.contains(e)) return 'otro elemento encima: ' + (e && (e.id || e.className));
  const cruza = (q) => { const o = q.getBoundingClientRect();
    return o.width > 0 && o.height > 0 && o.left < r.right && o.right > r.left && o.top < r.bottom && o.bottom > r.top; };
  for (const q of document.querySelectorAll('#hoja-buses, #hoja-parada, #btn-ubicacion, .controles, #pildora-bus, .chip-lineas, #menu-operadores')) {
    if (q.offsetParent !== null && !q.hidden && cruza(q)) return 'solapa con ' + (q.id || q.className);
  }
  return null; }"""


def credito_libre(pag, donde):
    """C4 (#147): siempre que se ve el mapa hay una «i» de créditos visible, de 44 px y sin solaparse con nada."""
    problema = pag.evaluate(JS_CREDITO_LIBRE)
    return [f'Créditos ({donde}): {problema}'] if problema else []


def comprobar_fila_idioma(pag, donde, lengua, capturas=None):
    """L1 (#162): la fila «Euskara · Castellano · English» de la bienvenida o de Información: visible, en orden, con toques de
    44 px, el idioma vigente marcado y cada botón con su `lang`."""
    fallos = []
    filas = pag.evaluate("""(d) => [...document.querySelectorAll(d + ' .idioma-fila button')].map((b) => { const r = b.getBoundingClientRect();
        return { t: b.textContent.trim(), lang: b.lang, ancho: Math.round(r.width), alto: Math.round(r.height), actual: b.getAttribute('aria-current') === 'true',
                 visible: r.width > 0 && getComputedStyle(b).visibility !== 'hidden', dentro: r.left >= 0 && r.right <= innerWidth }; })""", donde)
    if [f['t'] for f in filas] != ['Euskara', 'Castellano', 'English'] or [f['lang'] for f in filas] != ['eu', 'es', 'en']:
        return [f'Idioma ({donde}): la fila no es «Euskara · Castellano · English» con su lang: {filas}']
    fallos += [f'Idioma ({donde}): «{f["t"]}» mide {f["ancho"]}x{f["alto"]} (mínimo 44 de alto), no se ve o se sale de la pantalla'
               for f in filas if f['alto'] < 44 or not f['visible'] or not f['dentro']]
    if [f['lang'] for f in filas if f['actual']] != [lengua]:
        fallos.append(f'Idioma ({donde}): el idioma vigente no está marcado: {filas}')
    if capturas:
        Path(capturas).mkdir(parents=True, exist_ok=True)
        pag.screenshot(path=f'{capturas}/{lengua}-idioma-{donde.strip("#")}.png')
    return fallos


def comprobar_idioma_cabecera(pag, lengua, ancho, capturas=None):
    """L1 (#162): «ES ▾» en la cabecera. Botón y «Todos ▾» de 44 px, sin desbordar ni encoger el logo; el menú abre con un toque,
    lista Euskara, Castellano y English con el actual marcado, cierra con Escape (foco al botón) y tocando fuera, y nunca
    está abierto a la vez que el de transportes."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    caja = """(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), Math.round(r.left), Math.round(r.right)]; }"""
    b, o, logo = ev(caja, '#btn-idioma'), ev(caja, '#btn-operadores'), ev(caja, '.marca-logo')
    if b[1] != 44 or o[1] != 44 or b[0] < 44:
        fallos.append(f'Idioma: botón {b[:2]} y transportes {o[:2]} deben medir 44 px de alto')
    if ev("(() => { const h = document.querySelector('.cabecera'); return h.scrollWidth > h.clientWidth + 1; })()") or b[3] > o[2] or o[3] > ancho:
        fallos.append(f'Idioma: la cabecera desborda (idioma {b}, transportes {o}, ancho {ancho})')
    if logo[0] < 90 or logo[3] > b[2]:
        fallos.append(f'Idioma: el logo se encoge o choca con el botón (logo {logo}, idioma {b})')
    # #268: «gipuzkoa» en texto bajo «garaiz», legible (11 px o más) y sin llegar al botón; el logo se anuncia una vez
    territorio = ev("""(() => { const t = document.querySelector('.marca-territorio'), r = t.getBoundingClientRect();
      return [t.textContent, parseFloat(getComputedStyle(t).fontSize), Math.round(r.right), document.querySelector('.marca').getAttribute('aria-label')]; })()""")
    if territorio[0] != 'Gipuzkoa' or territorio[1] < 11 or territorio[2] > b[2] or territorio[3] != 'Garaiz – Gipuzkoa':
        fallos.append(f'Marca: el territorio bajo el logo no se lee o choca (texto, letra, borde derecho, nombre: {territorio})')
    if ev("document.querySelector('#btn-idioma').textContent.replace(/\\s+/g, '')") != f'{lengua.upper()}▾':
        fallos.append('Idioma: el botón no muestra «CÓDIGO ▾»')
    etiqueta = ev("document.querySelector('#btn-idioma').getAttribute('aria-label')")
    nombre = {'es': 'Castellano', 'eu': 'Euskara', 'en': 'English'}[lengua]
    if etiqueta != f'Hizkuntza / Idioma / Language: {nombre}' or ev("document.querySelector('#btn-idioma').getAttribute('aria-haspopup')") != 'true':
        fallos.append(f'Idioma: etiqueta o aria-haspopup incorrectos («{etiqueta}»)')
    if capturas:
        Path(capturas).mkdir(parents=True, exist_ok=True)
        pag.screenshot(path=f'{capturas}/{lengua}-idioma-cabecera-cerrada.png', clip={'x': 0, 'y': 0, 'width': ancho, 'height': 120})
    tocar(pag, '#btn-idioma')
    pag.wait_for_timeout(200)
    if ev("document.querySelector('#menu-idioma').hidden") or ev("document.querySelector('#btn-idioma').getAttribute('aria-expanded')") != 'true':
        return fallos + ['Idioma: el toque en «ES ▾» no abre el menú']
    opciones = ev("""[...document.querySelectorAll('#menu-idioma button')].map((x) => { const r = x.getBoundingClientRect();
        return [x.textContent.trim(), x.lang, Math.round(r.height), x.getAttribute('aria-current') === 'true', r.left >= 0 && r.right <= innerWidth]; })""")
    if [x[:2] for x in opciones] != [['Euskara', 'eu'], ['Castellano', 'es'], ['English', 'en']] or [x[1] for x in opciones if x[3]] != [lengua]:
        fallos.append(f'Idioma: opciones u orden o marca del actual incorrectos: {opciones}')
    if any(x[2] < 44 or not x[4] for x in opciones):
        fallos.append(f'Idioma: opciones de menos de 44 px o fuera de la pantalla: {opciones}')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-idioma-cabecera-menu.png', clip={'x': 0, 'y': 0, 'width': ancho, 'height': 300})
    # Nunca a la vez: con el de idioma abierto, el toque en Transportes solo cierra el de idioma
    tocar(pag, '#btn-operadores')
    pag.wait_for_timeout(200)
    if not ev("document.querySelector('#menu-idioma').hidden") or not ev("document.querySelector('#menu-operadores').hidden"):
        fallos.append('Idioma: con el menú de idioma abierto, Transportes abre el suyo a la vez')
    tocar(pag, '#btn-operadores')
    pag.wait_for_timeout(200)
    tocar(pag, '#btn-idioma')
    pag.wait_for_timeout(200)
    if not ev("document.querySelector('#menu-operadores').hidden") or not ev("document.querySelector('#menu-idioma').hidden"):
        fallos.append('Idioma: con el menú de transportes abierto, el de idioma se abre a la vez')
    tocar(pag, '#btn-idioma')
    pag.wait_for_timeout(200)
    pag.keyboard.press('Escape')
    if not ev("document.querySelector('#menu-idioma').hidden") or ev("document.activeElement.id") != 'btn-idioma':
        fallos.append('Idioma: Escape no cierra el menú o el foco no vuelve al botón')
    tocar(pag, '#btn-idioma')
    pag.wait_for_timeout(200)
    pag.touchscreen.tap(ancho / 2, 600)
    pag.wait_for_timeout(200)
    if not ev("document.querySelector('#menu-idioma').hidden"):
        fallos.append('Idioma: tocar fuera no cierra el menú')
    return fallos


def comprobar_idioma_recarga(pag, lengua):
    """L1 (#162) y #400: elegir otro idioma en el menú lo guarda y cambia la página **sin recargar** (la recarga perdía la ubicación en
    uso, lo abierto y el origen y destino; en Safari de iOS volvía a pedir el permiso). Después vuelve al idioma de la prueba."""
    fallos = []
    ev = pag.evaluate
    pag.click('.pestana-app[data-vista="mapa"]')
    otro = 'eu' if lengua != 'eu' else 'en'
    tocar(pag, '#btn-idioma')
    pag.wait_for_timeout(200)
    ev("window.__antes = 1")
    tocar(pag, f'#menu-idioma [data-idioma="{otro}"]')
    pag.wait_for_timeout(600)
    if ev("window.__antes") != 1:
        return fallos + [f'Idioma: elegir «{otro}» recarga la página (#400: pierde la ubicación y lo abierto)']
    if ev("localStorage.getItem('plataforma.idioma')") != otro:
        fallos.append(f'Idioma: elegir «{otro}» no guarda el idioma')
    if ev("[document.documentElement.lang, document.querySelector('#idioma-codigo').textContent]") != [otro, otro.upper()]:
        fallos.append(f'Idioma: elegir «{otro}» no cambia el idioma de la página ni el del botón')
    if not ev("document.querySelector('#menu-idioma').hidden"):
        fallos.append('Idioma: elegir un idioma no cierra el menú')
    fallos += castellano_tras_cambio(pag, otro)
    tocar(pag, '#btn-idioma')
    pag.wait_for_timeout(200)
    tocar(pag, f'#menu-idioma [data-idioma="{lengua}"]')
    pag.wait_for_timeout(600)
    if ev("[window.__antes, document.documentElement.lang]") != [1, lengua]:
        fallos.append(f'Idioma: volver a «{lengua}» recarga o no cambia la página')
    elif lengua != 'es':
        fallos += castellano_tras_cambio(pag, lengua)
    return fallos


# Revisor de #403: el castellano se vigila también después de cambiar de idioma, no solo al cargar. Los créditos del mapa los rehace
# Leaflet (no pasan por los textos fijos de i18n.js) y en el móvil van plegados, así que se miran aunque no se vean
JS_CREDITOS = """(patron) => { const c = document.querySelector('.leaflet-control-attribution'), re = new RegExp(patron);
  if (!c) return [];
  return [c.textContent, c.getAttribute('aria-label') || ''].flatMap((x) => x.split(/[|,]/)).map((x) => x.trim())
    .filter((x) => x && (re.test(x) || (DICCIONARIO[x] && DICCIONARIO[x] !== x))); }"""


ACLARACION_REPETICION = {'es': 'Horas y viajes de ahora', 'eu': 'Oraingo orduak eta bidaiak', 'en': 'Current times and trips'}


def comprobar_repeticion_sin_directo(pag, lengua):
    """#317: en la repetición, los buses del mapa son una grabación, pero las horas de Cerca vienen del planificador, que es
    de ahora: siguen diciendo «en directo», nunca «grabación», y la franja lo aclara en su idioma. El marcador de aciertos
    sale en la lengua elegida."""
    fallos = []
    grabado = pag.evaluate("""[...document.querySelectorAll('#cerca-lista .etq-grabado')].filter((e) => e.getClientRects().length)
      .map((e) => e.textContent).slice(0, 3)""")
    if grabado:
        fallos.append(f'repetición ({lengua}): horas de Cerca, que son de ahora, rotuladas «grabación» ({grabado})')
    if ACLARACION_REPETICION[lengua] not in (pag.text_content('#modo') or ''):
        fallos.append(f'repetición ({lengua}): la franja no aclara qué es grabación y qué es de ahora ({pag.text_content("#modo")!r})')
    if lengua != 'es':
        marcador = pag.text_content('#marcador') or ''
        resto = [x for x in ('Acierto de las previsiones', 'Nuestra previsión', 'Método', 'llegadas comparadas', 'Últimas llegadas') if x in marcador]
        if resto:
            fallos.append(f'repetición ({lengua}): el marcador sigue en castellano ({resto})')
    return fallos


# #461: con texto grande, tras abrir «Acerca de los datos» en Cerca, `.app` quedaba desplazado (la cabecera fuera de la pantalla y un
# hueco bajo la barra) y no volvía. Lo que lo desplazaba (un foco o un scrollIntoView, según el momento) no se repetía siempre: se
# comprueba lo que no debe pasar nunca, que `.app` se desplace aunque algo lo intente, y que la cabecera y la barra sigan en su sitio
JS_APP_QUIETA = """() => { const app = document.querySelector('.app'), antes = app.scrollTop;
  const alto = Object.assign(document.createElement('div'), { style: 'height: 3000px; flex: none' });     // algo que sobresale, siempre
  app.append(alto); app.scrollTop = 400; const tras = app.scrollTop; app.scrollTop = antes; alto.remove();
  const cab = document.querySelector('.cabecera, header').getBoundingClientRect(), barra = document.querySelector('.barra-pestanas')?.getBoundingClientRect();
  return { antes, tras, cabecera: Math.round(cab.top), barra: barra && barra.height ? Math.round(innerHeight - barra.bottom) : 0 }; }"""


def comprobar_app_quieta(pag, donde):
    if pag.viewport_size['width'] >= 900:      # la barra de pestañas y la cabecera de esta comprobación son las del móvil
        return []
    m = pag.evaluate(JS_APP_QUIETA)
    if m['antes'] or m['tras'] or m['cabecera'] < 0 or m['barra'] > 1:
        return [f'La página se desplaza ({donde}): la cabecera sale de la pantalla o queda un hueco bajo la barra ({m})']
    return []


def castellano_tras_cambio(pag, lengua):
    mal = pag.evaluate(JS_VISIBLE, CASTELLANO.pattern) + pag.evaluate(JS_CREDITOS, CASTELLANO.pattern)
    return [f'Idioma: tras cambiar a «{lengua}» sin recargar, sigue en castellano: «{x}»' for x in dict.fromkeys(mal)]


FUENTES_TITULO = {'es': 'Datos y fuentes', 'eu': 'Datuak eta iturriak', 'en': 'Data and sources'}
PIE_DATOS = {'es': 'Datos de Open Data Euskadi · Moveuskadi', 'eu': 'Open Data Euskadiren datuak · Moveuskadi',
             'en': 'Data from Open Data Euskadi · Moveuskadi'}


def comprobar_pie_datos(pag, lengua, capturas=None):
    """#312: el pie del mapa dice «Datos de Open Data Euskadi · Moveuskadi» en cada lengua y lleva a «Datos y fuentes» de
    Información, a la vista y con el foco (en el móvil, abriendo antes la «i» de los créditos)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    ev = pag.evaluate
    enlace = '.leaflet-control-attribution a[data-info]'
    texto = ev(f"document.querySelector('{enlace}')?.textContent")
    if texto != PIE_DATOS[lengua]:
        return [f'Pie del mapa: dice {texto!r}, no «{PIE_DATOS[lengua]}»']
    ancho = ev('innerWidth')
    if ev("!!document.querySelector('.leaflet-control-attribution.compacta')"):
        pag.click('.leaflet-control-attribution.compacta')
        pag.wait_for_selector('.leaflet-control-attribution.abierta', timeout=3000)
    if capturas:
        Path(capturas).mkdir(parents=True, exist_ok=True)
        pag.screenshot(path=f'{capturas}/pie-datos-{lengua}-{ancho}-mapa.png')
    pag.click(enlace)
    try:
        pag.wait_for_function("document.body.dataset.vista === 'info'", timeout=3000)
    except PlaywrightTimeout:
        return ['Pie del mapa: tocar «Datos» no abre Información']
    r = ev("""(() => { const h = document.querySelector('#info-datos'), v = document.querySelector('#vista-info').getBoundingClientRect();
      const b = h.getBoundingClientRect();
      return { foco: document.activeElement === h, visto: b.top >= v.top - 1 && b.bottom <= v.bottom + 1, texto: h.innerText.trim() }; })()""")
    fallos = []
    if not (r['foco'] and r['visto']):
        fallos.append(f'Pie del mapa: «Datos y fuentes» no queda a la vista con el foco ({r})')
    if r['texto'] != FUENTES_TITULO[lengua]:
        fallos.append(f'Datos y fuentes: el título dice {r["texto"]!r}')
    # #382 (probador): la misma separación entre todas las fuentes (una altura mínima dejaba una línea en blanco bajo las de una
    # sola línea), y el toque de cada enlace de 44 px sin montarse sobre el de la fuente siguiente
    # Se mide el texto (no la caja del <li>, que con una altura mínima esconde el hueco dentro)
    m = ev("""(() => { const li = [...document.querySelectorAll('.info-fuentes li')].map((e) => {
        const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), rs = [];
        while (w.nextNode()) { if (!w.currentNode.parentElement.checkVisibility() || !w.currentNode.nodeValue.trim()) continue;
          const r = document.createRange(); r.selectNodeContents(w.currentNode); rs.push(...r.getClientRects()); }
        return { top: Math.min(...rs.map((r) => r.top)), bottom: Math.max(...rs.map((r) => r.bottom)) }; });
      const huecos = li.slice(1).map((r, i) => Math.round((r.top - li[i].bottom) * 10) / 10);
      const a = [...document.querySelectorAll('.info-fuentes li > a:first-child')].map((e) => e.getBoundingClientRect());
      return { huecos, bajos: a.filter((r) => r.height < 43.5).length, montados: a.slice(1).filter((r, i) => r.top < a[i].bottom - 1).length }; })()""")
    if m['huecos'] and max(m['huecos']) - min(m['huecos']) > 1:
        fallos.append(f'Datos y fuentes ({ancho} px): separación desigual entre fuentes {m["huecos"]}')
    if m['bajos'] or m['montados']:
        fallos.append(f'Datos y fuentes ({ancho} px): enlaces de menos de 44 px o con el toque montado ({m})')
    if capturas:
        pag.screenshot(path=f'{capturas}/pie-datos-{lengua}-{ancho}-info.png')
    pag.click('.pestana-app[data-vista="mapa"]')
    pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
    return fallos


def comprobar_creditos(pag, lengua):
    """C4 (#147): en Cerca con la hoja recogida y desplegada hay una «i» de créditos visible y libre; la «i» de «Acerca de los datos»
    está a la derecha de su fila (44 px) y el pie dice «Map ©» / «Mapa ©» en cada lengua."""
    ev = pag.evaluate
    abierta = "document.querySelector('#hoja-buses').dataset.abierta"
    fallos = []
    for quiero in ('true', 'false'):
        for _ in range(3):              # #349: el asa da tres pasos (barra, reposo y entera)
            if ev(abierta) == quiero:
                break
            pag.click('#hoja-asa')
            pag.wait_for_timeout(250)
        pag.wait_for_function(abierta + f" === '{quiero}'", timeout=3000)
        pag.wait_for_timeout(400)           # termina la transición de la hoja
        fallos += credito_libre(pag, 'Cerca, hoja ' + ('abierta' if quiero == 'true' else 'recogida'))
    if ev(abierta) != 'true':
        pag.click('#hoja-asa')
    # #386: en Cerca, «Acerca de los datos» es una línea pequeña al final (lleva a Información) y la caja plegable con su «i» no se ve
    ok = ev("""(() => { const l = document.querySelector('#cerca-acerca'), c = document.querySelector('.acerca-caja');
      return !!l && l.checkVisibility() && l.getBoundingClientRect().height >= 44 && !c.checkVisibility(); })()""")
    if not ok:
        fallos.append('Créditos: en Cerca falta la línea «Acerca de los datos» de 44 px (y sobra la caja plegable)')
    pie = ev("document.querySelector('.atribucion span').textContent")
    esperado = {'es': 'Mapa ©', 'eu': 'Mapa ©', 'en': 'Map ©'}[lengua]
    if esperado not in ev("document.querySelector('.atribucion').textContent"):
        fallos.append(f'Créditos: el pie no dice «{esperado}» ({pie!r})')
    return fallos


def comprobar_seguir(pag, estado_humo, lengua, directo, capturas=None):
    """#150 S3 (en Cerca, con ubicación; desde Favoritos, comprobar_seguir_favoritos): cada fila de salida es un botón de 48 px con «›». Al tocarla, la hoja se recoge (con su lista y su scroll), el mapa
    deja solo ese viaje y una píldora con ✕ queda justo sobre la hoja. Sin posición: recorrido discontinuo y «según horario», sin
    vehículo. Se cierra con ✕, Atrás y al subir la hoja, y todo vuelve como estaba; «ya ha pasado» ofrece el siguiente."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    abierta = "document.querySelector('#hoja-buses').dataset.abierta"
    if ev(abierta) != 'true':
        pag.click('#hoja-asa')
    pag.wait_for_selector('#cerca-lista li.salida .salida-fila', timeout=5000)
    ev("document.querySelector('#hoja-cuerpo').scrollTop = 30")
    fila = lambda linea: f'#cerca-lista li.salida[data-linea="{linea}"] .salida-fila >> nth=0'     # una estación de dos andenes repite la fila
    if ev("[...document.querySelectorAll('li.salida .salida-fila')].filter((b) => b.offsetParent).some((b) => b.offsetHeight < 48 || !b.querySelector('.chev'))"):
        fallos.append('Seguir: una fila de salida mide menos de 48 px o no lleva «›»')
    pildora = lambda: ev("(() => { const p = document.querySelector('#pildora-bus'); return !p.hidden && [p.dataset.estado, p.innerText.replace(/\\s+/g, ' ')]; })()")
    # 1) con posición: un solo vehículo con recorrido, la píldora sobre la hoja recogida
    previos = ev("document.querySelectorAll('.destino-bus').length")      # los de Tus líneas (si hay): vuelven al cerrar
    # Foco sin desplazar (#386): el scroll de 30 px es el que debe volver al cerrar; `pag.focus` ponía la fila entera a la vista y lo cambiaba
    ev("document.querySelector('#cerca-lista li.salida[data-linea=\"E1\"] .salida-fila').focus({ preventScroll: true })")
    pag.keyboard.press('Enter')                 # con teclado: el foco debe ir a la píldora, no quedarse en body
    try:
        pag.wait_for_function(abierta + " === 'false' && !document.querySelector('#pildora-bus').hidden", timeout=3000)
        pag.wait_for_selector('.destino-bus', state='attached', timeout=5000)
        pag.wait_for_selector('.flecha-tramo', state='attached', timeout=5000)
    except PlaywrightTimeout:
        return fallos + ['Seguir: tocar una fila no recoge la hoja o no dibuja el vehículo con su recorrido']
    estado, texto = pildora()
    if estado != 'directo' or 'E1' not in texto or 'Hendaia' not in texto:
        fallos.append(f'Seguir: la píldora no dice línea, destino y directo ({estado}, {texto})')
    if ev("document.querySelectorAll('.destino-bus').length") != 1 or ev("document.querySelectorAll('.bus-animado').length"):
        fallos.append('Seguir: debe verse un solo vehículo con su destino (sobran los demás buses)')
    if not ev("document.querySelector('#pb-cuando').getAttribute('aria-live') === 'polite' && document.querySelector('#pb-cerrar').offsetWidth >= 44"):
        fallos.append('Seguir: los minutos de la píldora no son aria-live o la ✕ mide menos de 44 px')
    if ev("(() => { const p = document.querySelector('#pildora-bus').getBoundingClientRect(), h = document.querySelector('#hoja-buses').getBoundingClientRect(); return p.bottom > h.top || h.top - p.bottom > 24; })()"):
        fallos.append('Seguir: la píldora no está justo encima del borde de la hoja recogida')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-seguir-directo.png')
    if directo:
        pag.wait_for_timeout(600)
        if not ev("document.querySelector('#pb-cuando').textContent.includes('Amara')"):    # nombre de la parada (Amara) junto a los minutos
            fallos.append('Seguir: los minutos no llevan el nombre de la parada')
    if ev("document.activeElement.id") != 'pb-cerrar':
        fallos.append(f"Seguir: al abrir con teclado el foco no está en la ✕ ({ev('document.activeElement.tagName')})")
    # ✕: vuelve todo (hoja abierta, lista y scroll, vehículos)
    pag.click('#pb-cerrar')
    try:
        pag.wait_for_function("document.querySelector('#pildora-bus').hidden && " + abierta + " === 'true'", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Seguir: ✕ no cierra la píldora y devuelve la hoja')
    if ev("document.activeElement.closest('li.salida')?.dataset.linea") != 'E1':
        detalle = ev("[...document.querySelectorAll('li.salida')].map((l) => l.dataset.parada + l.dataset.viaje + (l.offsetParent ? 'v' : 'h')).join()")
        fallos.append(f"Seguir: al cerrar el foco no vuelve a la fila de la que venías (en {ev('document.activeElement.tagName')}; filas {detalle})")
    maximo = ev("document.querySelector('#hoja-cuerpo').scrollHeight - document.querySelector('#hoja-cuerpo').clientHeight")
    scroll, restos = ev("document.querySelector('#hoja-cuerpo').scrollTop"), ev("document.querySelectorAll('.destino-bus').length")
    if abs(scroll - min(30, maximo)) > 1 or restos != previos:      # con el texto grande (zoom 1,2) el scroll es fraccionario: 29,999998 es 30
        fallos.append(f'Seguir: al cerrar no se conserva el scroll de la lista o queda el vehículo en el mapa (scroll {scroll} de {maximo}, vehículos {restos})')
    # 2) sin posición: recorrido discontinuo, «según horario», nunca un bus
    pag.click(fila('E7'))
    try:
        pag.wait_for_function("document.querySelector('#pildora-bus').dataset.estado === 'horario'", timeout=3000)
        pag.wait_for_selector('.leaflet-tramos-pane path[stroke-dasharray]', state='attached', timeout=5000)
    except PlaywrightTimeout:
        return fallos + ['Seguir: sin posición no sale el recorrido discontinuo con la píldora «horario»']
    if ('14:32' in pildora()[1]) != directo or ev("document.querySelectorAll('.destino-bus, .bus-animado').length"):
        fallos.append(f'Seguir: sin posición debe decir la hora del horario y no pintar ningún bus ({pildora()})')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-seguir-horario.png')
    # Atrás cierra
    pag.go_back()
    try:
        pag.wait_for_function("document.querySelector('#pildora-bus').hidden && " + abierta + " === 'true'", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Seguir: Atrás no cierra el seguimiento')
    # Al subir la hoja se cierra (aquí, recogiéndola y volviéndola a subir con el asa)
    pag.click(fila('E1'))
    pag.wait_for_function("!document.querySelector('#pildora-bus').hidden", timeout=3000)
    pag.click('#hoja-asa')
    try:
        pag.wait_for_function("document.querySelector('#pildora-bus').hidden", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Seguir: al subir la hoja no se cierra el seguimiento')
    # La píldora abre la ficha de la línea con una sola petición a /linea
    pag.click(fila('E1'))
    pag.wait_for_function("!document.querySelector('#pildora-bus').hidden", timeout=3000)
    antes = estado_humo['linea']
    pag.click('#pb-abrir')
    try:
        pag.wait_for_function("document.body.dataset.vista === 'lineas'", timeout=3000)
        pag.wait_for_timeout(500)
    except PlaywrightTimeout:
        fallos.append('Seguir: tocar la píldora no abre la ficha de la línea')
    if estado_humo['linea'] - antes != 1:
        fallos.append(f"Seguir: la píldora pidió {estado_humo['linea'] - antes} veces /linea (debe ser 1)")
    pag.click('.pestana-app[data-vista="cerca"]')
    pag.wait_for_function("document.body.dataset.vista === 'cerca'", timeout=3000)
    # Cerca refresca sola: tras dos refrescos, ninguna parada gana filas ni repite un viaje
    if directo and lengua == 'es':
        fallos += comprobar_cerca_sin_repetidas(pag, estado_humo)
    # 3) «ya ha pasado»: lo que llega de la parada ya no trae su viaje
    if directo and lengua == 'es':
        pag.click(fila('E1'))
        pag.wait_for_function("!document.querySelector('#pildora-bus').hidden", timeout=3000)
        estado_humo['pasado'] = True
        try:
            pag.wait_for_function("document.querySelector('#pildora-bus').dataset.estado === 'pasado'", timeout=30000)
            if '9 min' not in pag.inner_text('#pb-siguiente'):
                fallos.append('Seguir: «ya ha pasado» no ofrece el siguiente con sus minutos')
            else:
                if capturas:
                    pag.screenshot(path=f'{capturas}/{lengua}-seguir-pasado.png')
                pag.click('#pb-siguiente')
                pag.wait_for_function("document.querySelector('#pildora-bus').dataset.estado !== 'pasado' && document.querySelector('#pb-cuando').textContent.includes('9 min')", timeout=3000)
        except PlaywrightTimeout:
            fallos.append('Seguir: tras pasar el viaje no sale «ya ha pasado · seguir el siguiente»')
        finally:
            estado_humo['pasado'] = False
        pag.click('#pb-cerrar')
    return fallos


def comprobar_cerca_sin_repetidas(pag, estado_humo):
    """Cerca abierta con ubicación: dos refrescos de 20 s no hacen crecer las filas de ninguna parada y no hay dos filas con el mismo viaje."""
    ev = pag.evaluate
    filas = """(() => [...document.querySelectorAll('#cerca-lista .cerca-tarjeta')].map((t) => [...t.querySelectorAll('li.salida')].map((l) => l.dataset.parada + '/' + l.dataset.linea + '/' + l.dataset.viaje)))()"""
    antes, peticiones = ev(filas), estado_humo['parada']
    pag.wait_for_timeout(42000)
    despues = ev(filas)
    fallos = []
    if estado_humo['parada'] == peticiones:
        fallos.append('Cerca: en 42 s no se refrescaron las salidas (la prueba no comprueba nada)')
    if [len(x) for x in despues] != [len(x) for x in antes]:
        fallos.append(f'Cerca: tras refrescar, las filas por parada cambian ({[len(x) for x in antes]} -> {[len(x) for x in despues]})')
    repetidas = [f for tarjeta in despues for f in tarjeta if tarjeta.count(f) > 1]
    if repetidas:
        fallos.append(f'Cerca: filas repetidas del mismo viaje ({sorted(set(repetidas))})')
    return fallos


def comprobar_toques(pag, lengua, capturas=None):
    """#164: con «seguir este bus» activo, tocar una parada abre su ficha entera y quita la píldora (antes la píldora, con el
    mismo z-index y más abajo en el DOM, la tapaba). Dos toques seguidos la dejan abierta; pasados 600 ms, tocar el mapa la cierra."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    pag.click('.pestana-app[data-vista="favoritos"]')           # Favoritos tiene las filas con o sin ubicación
    pag.wait_for_selector('#fav-paradas li.salida .salida-fila', timeout=5000)
    pag.locator('#fav-paradas li.salida[data-linea="E1"] .salida-fila').first.click()
    try:
        pag.wait_for_function("!document.querySelector('#pildora-bus').hidden", timeout=3000)
    except PlaywrightTimeout:
        return ['Toques: no se pudo empezar a seguir un bus']
    pag.wait_for_timeout(800)
    punto = ev("""(() => { const m = document.querySelector('#mapa').getBoundingClientRect();
      for (const i of document.querySelectorAll('.icono-parada.leaflet-marker-icon')) { const r = i.getBoundingClientRect();
        const x = r.x + r.width / 2, y = r.y + r.height / 2;
        if (x > 10 && x < innerWidth - 10 && y > m.y + 70 && y < innerHeight - 260 && i.contains(document.elementFromPoint(x, y))) return [x, y]; }
      return null; })()""")
    if not punto:
        if capturas:
            pag.screenshot(path=f'{capturas}/{lengua}-toques-sin-parada.png')
        return ['Toques: con el seguimiento activo no hay ninguna parada tocable en el mapa (falta fixture)']
    pag.touchscreen.tap(*punto)
    try:
        pag.wait_for_function("!document.querySelector('#hoja-parada').hidden", timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Toques: tocar una parada con el seguimiento activo no abre su ficha']
    pag.wait_for_timeout(300)
    if not ev("document.querySelector('#pildora-bus').hidden"):
        fallos.append('Toques: abrir una parada no cierra el seguimiento (la píldora sigue)')
    # la cabecera de la ficha (nombre, ★, ×) es lo que recibe el toque en su centro, no la píldora ni otra cosa
    tapado = ev("""['#hoja-parada h3', '#hoja-parada-cerrar'].filter((s) => { const e = document.querySelector(s); if (!e) return true;
      const r = e.getBoundingClientRect(), t = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
      return r.height === 0 || !t || !t.closest('#hoja-parada'); })""")
    if tapado:
        fallos.append(f'Toques: la ficha de la parada queda tapada o sin cabecera ({tapado})')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-toques-ficha-con-seguimiento.png')
    # segundo toque (el del que repite): la parada ya no está ahí y cae en el mapa; no debe cerrar la ficha
    pag.touchscreen.tap(*punto)
    pag.wait_for_timeout(300)
    if ev("document.querySelector('#hoja-parada').hidden"):
        fallos.append('Toques: un segundo toque seguido cierra la ficha recién abierta')
    pag.wait_for_timeout(700)
    pag.touchscreen.tap(*punto)
    pag.wait_for_timeout(300)
    if not ev("document.querySelector('#hoja-parada').hidden"):
        fallos.append('Toques: tocar el mapa pasados 600 ms no cierra la ficha')
    return fallos


def comprobar_toque_bus(pag):
    """#164: la caja transparente de 46×46 del icono de un bus deja pasar el toque; la imagen, el número y un círculo central lo reciben."""
    # #317: el bus de la repetición se mueve y podía quedar justo bajo la cabecera (en main, a 2 px) o la banda del modo; esto mide su
    # zona tocable, no si se ve: primero se lleva al centro de la pantalla
    pag.evaluate("""(() => { const b = document.querySelector('.bus-animado'); if (!b || !window.__mapa) return;
      const c = b.getBoundingClientRect(); window.__panBus = [c.x + c.width / 2 - innerWidth / 2, c.y + c.height / 2 - innerHeight / 2]; __mapa.panBy(window.__panBus, { animate: false }); })()""")
    pag.wait_for_timeout(300)
    r = pag.evaluate("""(() => { const b = document.querySelector('.bus-animado'); if (!b) return null; const c = b.getBoundingClientRect();
      const dentro = (x, y) => !!document.elementFromPoint(x, y)?.closest('.bus-animado');
      const cuerpo = b.querySelector('.num').getBoundingClientRect();
      return { esquina: dentro(c.left + 2, c.top + 2), cuerpo: dentro(cuerpo.x + cuerpo.width / 2, cuerpo.y + cuerpo.height / 2) }; })()""")
    pag.evaluate("window.__panBus && __mapa.panBy(window.__panBus.map((v) => -v), { animate: false }); window.__panBus = null")   # y vuelve
    if r is None:
        return ['Toques: no hay ningún bus en el mapa para comprobar su área tocable']
    return ([] if not r['esquina'] else ['Toques: la esquina transparente del icono de un bus se traga el toque']) \
        + ([] if r['cuerpo'] else ['Toques: el cuerpo del bus no recibe el toque'])


def comprobar_toque_tren(pag):
    """#165: la caja transparente de 60×60 del icono de un tren con imagen deja pasar el toque (tapaba Amara y Atotxa). Que el centro y la placa abren el tren lo prueba comprobar_vehiculos_junto_a_paradas."""
    r = pag.evaluate("""(() => { const b = document.querySelector('.tren-mapa.con-imagen'); if (!b) return null; const c = b.getBoundingClientRect();
      const dentro = (x, y) => !!document.elementFromPoint(x, y)?.closest('.tren-mapa');
      return { esquina: dentro(c.left + 2, c.top + 2) }; })()""")
    if r is None:
        return ['Toques: no hay ningún tren con imagen en el mapa para comprobar su área tocable']
    return [] if not r['esquina'] else ['Toques: la esquina transparente del icono de un tren se traga el toque']


# #193: el mapa quieto. Sin animación de zoom ni de desplazamiento, sin la de las burbujas (markercluster pone `.leaflet-cluster-anim` y las
# marcas se deslizan 0,3 s con una transición CSS) y ninguna marca de parada con una transición en curso. Mientras tanto, getBoundingClientRect
# da la marca a medio camino y la app (con razón) decide el toque con la posición final (`latLngToContainerPoint`): medir antes da puntos falsos.
JS_MAPA_QUIETO = """() => { const m = window.__mapa;
  if (!m || m._animatingZoom || (m._panAnim && m._panAnim._inProgress) || document.querySelector('.leaflet-cluster-anim')) return false;
  return [...document.querySelectorAll('.icono-parada.leaflet-marker-icon')].every((e) => !e.getAnimations().some((a) => a.playState === 'running')); }"""


def esperar_mapa_quieto(pag):
    pag.wait_for_function(JS_MAPA_QUIETO, timeout=5000)


def comprobar_toque_parada(pag, lengua, capturas=None):
    """#165: cada marca tiene una caja tocable de 44×44 (el disco, 28). Una parada aislada: a 18 px del centro, fuera del disco, el toque la abre;
    a ~26 px en diagonal (dentro de la caja, fuera de los 22 px) cuenta como toque al mapa: no abre nada y cierra la ficha."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    ev = pag.evaluate
    # #317: la banda del modo tapa el borde de arriba del mapa como la cabecera; sin contarla, la parada elegida caía junto a ⌖
    buscar = """(() => { const r = document.querySelector('#mapa').getBoundingClientRect(), banda = document.querySelector('#modo:not([hidden])');
      const m = { y: r.y + (banda ? banda.getBoundingClientRect().height : 0) };
      const todas = [...document.querySelectorAll('.icono-parada.leaflet-marker-icon')].map((i) => { const r = i.getBoundingClientRect();
        return { i, x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height }; });
      for (const p of todas) {
        if (p.x < 60 || p.x > innerWidth - 60 || p.y < m.y + 120 || p.y > innerHeight - 300) continue;
        if (todas.some((q) => q !== p && Math.hypot(q.x - p.x, q.y - p.y) < 90)) continue;
        const sobre = document.elementFromPoint(p.x + 19, p.y + 18);       // el punto a 26 px debe ser mapa, no un panel (el marcador de la simulación)
        if (!sobre || !(p.i.contains(sobre) || sobre.closest('.leaflet-map-pane'))) continue;
        return { x: p.x, y: p.y, w: p.w, h: p.h, nombre: p.i.title }; }
      return null; })()"""
    esperar_mapa_quieto(pag)          # #193: tras el zoom animado de comprobar_mapa las marcas aún se deslizaban y se medían a medio camino
    p = ev(buscar)
    if not p:
        return ['Toques: no hay ninguna parada aislada y visible en el mapa (falta fixture)']
    fallos = []
    if abs(p['w'] - 44) > .5 or abs(p['h'] - 44) > .5:
        fallos.append(f'Toques: la caja tocable de la parada mide {p["w"]:.0f}×{p["h"]:.0f} y debe medir 44×44')
    cerrada = "document.querySelector('#hoja-parada').hidden"
    if not ev(cerrada):                                 # una ficha de una comprobación anterior
        pag.click('#hoja-parada-cerrar')
        esperar_mapa_quieto(pag)
        p = ev(buscar) or p
    ev("window.__clicksMapa = 0; window.__mapa.on('click', () => { window.__clicksMapa++; })")   # un toque lejano es un click del mapa de verdad (cierra menú y hoja)
    pag.touchscreen.tap(p['x'] + 19, p['y'] + 18)       # 26 px del centro, dentro de la caja: es el mapa
    pag.wait_for_timeout(400)
    if ev('window.__clicksMapa') != 1:
        fallos.append('Toques: un toque a 26 px de una parada no llega al mapa como un click del mapa')
    if not ev(cerrada):
        fallos.append('Toques: un toque a 26 px del centro de una parada la abre (debe ser un toque al mapa)')
    pag.touchscreen.tap(p['x'] + 18, p['y'])            # 18 px: fuera del disco de 28, dentro de la caja de 44
    try:
        pag.wait_for_function("!document.querySelector('#hoja-parada').hidden", timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Toques: un toque a 18 px del centro de una parada aislada no abre su ficha']
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-toque-parada-a-18px.png')
    pag.wait_for_timeout(800)                           # pasados los 600 ms de #164
    # la ficha se abre tapando parte del mapa: otra parada aislada (o la misma) que quede a la vista, con el punto de 26 px libre de la ficha
    libre = buscar.replace('p.y > innerHeight - 300', 'p.y > innerHeight').replace('p.y < m.y + 120', 'p.y < m.y + 40').replace(
        'return { x: p.x', "if (document.elementFromPoint(p.x + 19, p.y + 18)?.closest('#hoja-parada, #hoja-buses')) continue;\n        return { x: p.x")
    esperar_mapa_quieto(pag)          # abrir la ficha recentra el mapa
    p = ev(libre)
    if not p:
        return fallos + ['Toques: con la ficha abierta no queda ninguna parada aislada a la vista para tocar a 26 px (falta fixture)']
    pag.touchscreen.tap(p['x'] + 19, p['y'] + 18)
    pag.wait_for_timeout(300)
    if not ev(cerrada):
        fallos.append('Toques: un toque a 26 px del centro de una parada no cierra la ficha abierta')
    return fallos


def comprobar_pila_ancha(pag, lengua, capturas=None):
    """Revisión de #173, a 900 px o más (la lista de la pila es una ventana de Leaflet): con toque real del ratón, al llegar las salidas la ventana
    crece y se vuelve a encajar: su borde de arriba queda por debajo de la cabecera y el de abajo dentro de la pantalla, con el título a la vista."""
    ev = pag.evaluate
    ev(f"__mapa.setView([{PILA[0]}, {PILA[1]}], 16, {{animate: false}}); 0")
    pag.wait_for_timeout(1500)
    punto = ev("""() => { const i = [...document.querySelectorAll('.icono-parada.pila')].find((e) => e.querySelector('[role=img]')?.getAttribute('aria-label')?.includes('Plaza Pila'));
      if (!i) return null; const r = i.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""")
    if not punto:
        return ['Pila ancha: no sale la pila de Plaza Pila']
    pag.mouse.click(*punto)
    try:
        pag.wait_for_selector('.leaflet-popup .pila-titulo', timeout=3000)
        pag.wait_for_selector('.leaflet-popup .cerca-tarjeta[data-i="1"] .salida', timeout=5000)
    except Exception:
        return ['Pila ancha: tocar la pila no abre la ventana con las salidas de sus dos paradas']
    pag.wait_for_timeout(800)
    caja = ev("""() => { const p = document.querySelector('.leaflet-popup').getBoundingClientRect(), t = document.querySelector('.leaflet-popup .pila-titulo').getBoundingClientRect(),
      c = document.querySelector('.cabecera').getBoundingClientRect(); return { top: p.top, bottom: p.bottom, titulo: t.top, cabecera: c.bottom, alto: innerHeight }; }""")
    fallos = []
    if caja['top'] < caja['cabecera'] - 1 or caja['titulo'] < caja['cabecera'] - 1:
        fallos.append(f'Pila ancha: la ventana queda bajo la cabecera ({caja})')
    if caja['bottom'] > caja['alto']:
        fallos.append(f'Pila ancha: la ventana se sale por abajo ({caja})')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-pila-ancha.png')
    return fallos


TITULO_PILA = {'es': r'^2 paradas aquí', 'eu': r'^2 geltoki hemen', 'en': r'^2 stops here'}


def comprobar_pila(pag, lengua, capturas=None):
    """PA2 (#166), con toques reales: dos paradas de operadores distintos en el mismo punto salen como UNA pila; su lista enseña las dos
    (delante la de Dbus) con sus salidas, la estrella de una tarjeta guarda solo esa parada, la cabecera de la segunda abre su ficha,
    Escape cierra; a zoom 18 dos paradas a 20 m son dos marcas sueltas (una sin datos: «Sin datos ahora» y la otra normal); y con un
    operador oculto sus paradas no cuentan en la pila."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    ev = pag.evaluate
    fallos = []
    pedidos = []
    pag.on('request', lambda r: pedidos.append(r.url) if '/api/plan/parada' in r.url else None)
    pag.click('.pestana-app[data-vista="mapa"]')           # en Cerca, su hoja tapa media pantalla
    pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
    vista = ev("[__mapa.getCenter().lat, __mapa.getCenter().lng, __mapa.getZoom()]")
    ir = lambda p, z: (ev(f"__mapa.setView([{p[0]}, {p[1]}], {z}, {{animate: false}}); 0"), pag.wait_for_timeout(1500))
    cerrar = lambda: (ev("document.querySelector('#hoja-parada').hidden = true; __mapa.closePopup(); 0"), pag.wait_for_timeout(700))
    centro_pila = """() => { const i = [...document.querySelectorAll('.icono-parada.pila')].find((e) => e.querySelector('[role=img]')?.getAttribute('aria-label')?.includes('Plaza Pila'));
      if (!i) return null; const r = i.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height,
        etiqueta: i.querySelector('[role=img]').getAttribute('aria-label') }; }"""
    ir(PILA, 17)
    a_ancho = lambda: ev('innerWidth') - 30           # al borde derecho del mapa, sin controles a esa altura
    pila = ev(centro_pila)
    if not pila:
        return ['Pila: dos paradas de operadores distintos en el mismo punto no salen como una pila']
    if abs(pila['w'] - 44) > .5 or abs(pila['h'] - 44) > .5:
        fallos.append(f'Pila: la caja tocable mide {pila["w"]:.0f}×{pila["h"]:.0f} y debe medir 44×44')
    if not re.search(r'(2 paradas aquí|2 geltoki hemen|2 stops here), Plaza Pila, Plaza Pila', pila['etiqueta']):
        fallos.append(f'Pila: etiqueta accesible inesperada ({pila["etiqueta"]!r})')
    if ev("document.querySelectorAll('.icono-parada:not(.pila)[title=\"Plaza Pila\"]').length"):
        fallos.append('Pila: además de la pila salen marcas sueltas de sus paradas')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-pila-mapa.png')
    pag.touchscreen.tap(pila['x'], pila['y'])
    try:
        pag.wait_for_selector('#hoja-parada:not([hidden]) .pila-titulo', timeout=3000)
        pag.wait_for_selector('#hoja-parada .cerca-tarjeta[data-i="1"] .salida', timeout=5000)
    except PlaywrightTimeout:
        return fallos + ['Pila: tocar la pila no abre la lista con las salidas de sus dos paradas']
    titulo = ev("document.querySelector('.pila-titulo').textContent")
    if not re.search(TITULO_PILA[lengua], titulo):
        fallos.append(f'Pila: título inesperado ({titulo!r})')
    if ev("document.activeElement?.classList.contains('pila-titulo')") is not True:
        fallos.append('Pila: el foco no está en el título de la lista')
    if ev("[...document.querySelectorAll('#hoja-parada .cerca-tarjeta')].map((c) => c.dataset.id).join()") != 'dbus:901,lurraldebus:901':
        fallos.append('Pila: las tarjetas no son las dos paradas, la de Dbus delante')
    if ev("[...document.querySelectorAll('#hoja-parada .cerca-tarjeta')].map((c) => c.querySelectorAll('.salida').length).join()") != '2,2':
        fallos.append('Pila: cada tarjeta debe enseñar sus 2 próximas salidas')
    if ev("document.querySelectorAll('#hoja-parada .estrella-parada').length") != 2:
        fallos.append('Pila: cada tarjeta lleva su estrella')
    if ev("!!document.querySelector('#hoja-parada .pila-sub')"):
        fallos.append('Pila: sobra el subtítulo «Toca una parada…» (#391)')
    pag.wait_for_timeout(400)
    if ev("(() => { const i = [...document.querySelectorAll('.icono-parada.pila')].find((e) => e.querySelector('[role=img]')?.getAttribute('aria-label')?.includes('Plaza Pila'));"
          " return !i || i.getBoundingClientRect().bottom > document.querySelector('#hoja-parada').getBoundingClientRect().top; })()"):
        fallos.append('Pila: con la lista abierta la marca de la pila queda tapada por la hoja')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-pila-lista.png')
    # la estrella de la segunda guarda solo esa parada
    pag.click('#hoja-parada .cerca-tarjeta[data-i="1"] .estrella-parada')
    guardadas = ev("JSON.parse(localStorage.getItem('plataforma.paradas')).map((p) => p.id).filter((i) => i.endsWith(':901'))")
    if guardadas != ['lurraldebus:901']:
        fallos.append(f'Pila: la estrella de una tarjeta debe guardar solo esa parada ({guardadas})')
    pag.click('#hoja-parada .cerca-tarjeta[data-i="1"] .estrella-parada')
    # la cabecera de la segunda abre su ficha individual (otra lista de salidas, sin título de pila)
    pedidos.clear()
    pag.click('#hoja-parada .cerca-tarjeta[data-i="1"] .cerca-cab')
    try:
        pag.wait_for_function("!document.querySelector('#hoja-parada .pila-titulo') && document.querySelector('#hoja-parada .parada-card h3')", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Pila: la cabecera de una tarjeta no abre la ficha de esa parada')
    if not any('lurraldebus%3A901' in u or 'lurraldebus:901' in u for u in pedidos):
        fallos.append('Pila: la ficha abierta desde la lista no es la de la segunda parada')
    # Escape cierra
    cerrar()
    ir(PILA, 17)                      # abrir la ficha movió el mapa
    pila = ev(centro_pila)
    pag.touchscreen.tap(pila['x'], pila['y'])
    pag.wait_for_selector('#hoja-parada:not([hidden]) .pila-titulo', timeout=3000)
    pag.keyboard.press('Escape')
    pag.wait_for_timeout(300)
    if not ev("document.querySelector('#hoja-parada').hidden"):
        fallos.append('Pila: Escape no cierra la lista')
    # tocar el mapa (pasados los 600 ms) también la cierra
    cerrar()
    ir(PILA, 17)
    pila = ev(centro_pila)
    pag.touchscreen.tap(pila['x'], pila['y'])
    pag.wait_for_selector('#hoja-parada:not([hidden]) .pila-titulo', timeout=3000)
    pag.wait_for_timeout(800)
    pag.touchscreen.tap(a_ancho(), 250)
    pag.wait_for_timeout(300)
    if not ev("document.querySelector('#hoja-parada').hidden"):
        fallos.append('Pila: tocar el mapa no cierra la lista')
    # un operador oculto no cuenta: sin Lurraldebus, la parada de Dbus sale sola
    cerrar()
    ev("document.querySelector('#btn-operadores').click()")
    pag.click('#chips .chip[data-grupo="lurraldebus"]')
    pag.keyboard.press('Escape')
    pag.wait_for_timeout(800)
    if ev(centro_pila) or not ev("document.querySelector('.icono-parada:not(.pila)[title=\"Plaza Pila\"]')"):
        fallos.append('Pila: con Lurraldebus oculto, la pila debe dejar una sola marca de Dbus')
    ev("document.querySelector('#btn-operadores').click()")
    pag.click('#chips .chip[data-grupo="lurraldebus"]')
    pag.keyboard.press('Escape')
    pag.wait_for_timeout(800)
    if not ev(centro_pila):
        fallos.append('Pila: al volver a mostrar Lurraldebus la pila no vuelve')
    # dos paradas a 20 m: pila de lejos (z15), dos marcas sueltas a zoom 18; la pila con una parada que falla dice «Sin datos ahora»
    ir(PAR, 15)
    centro_par = """() => { const i = [...document.querySelectorAll('.icono-parada.pila')].find((e) => e.querySelector('[role=img]')?.getAttribute('aria-label')?.includes('Par Uno'));
      if (!i) return null; const r = i.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; }"""
    p15 = ev(centro_par)
    if not p15:
        fallos.append('Pila: dos paradas a 20 m no se juntan a zoom 15')
    else:
        pag.touchscreen.tap(p15['x'], p15['y'])
        pag.wait_for_timeout(1500)
        # «Par Dos» (la que falla) va antes que «Par Uno»: por nombre
        tarjetas = ev("[...document.querySelectorAll('#hoja-parada .cerca-tarjeta')].map((c) => [c.dataset.id, c.querySelectorAll('.salida').length, c.querySelector('.sin-pasos')?.textContent ?? ''])")
        esperado = {'es': 'Sin datos ahora', 'eu': 'Daturik ez orain', 'en': 'No data right now'}[lengua]
        if tarjetas != [['dbus:903', 0, esperado], ['dbus:902', 2, '']]:
            fallos.append(f'Pila: la parada que no carga debe decir «{esperado}» y la otra enseñar sus salidas ({tarjetas})')
        if capturas:
            pag.screenshot(path=f'{capturas}/{lengua}-pila-sin-datos.png')
    cerrar()
    ir(PAR, 18)
    sueltas = ev("[...document.querySelectorAll('.icono-parada:not(.pila)')].map((e) => e.title).filter((n) => n.startsWith('Par ')).sort().join()")
    if sueltas != 'Par Dos,Par Uno' or ev("document.querySelectorAll('.icono-parada.pila').length") and ev(centro_par):
        fallos.append(f'Pila: a zoom 18 dos paradas a 20 m deben verse como dos marcas sueltas ({sueltas!r})')
    # revisión de #173: una estación suelta (Amara) sigue pintada al alejar el zoom de 16 a 14 y al volver a 17
    estacion = (ORIGEN[0] + 0.001, ORIGEN[1])
    for z in (16, 14, 17, 14):
        ir(estacion, z)
        if not ev("!!document.querySelector('.leaflet-marker-pane .icono-parada[title=\"Amara\"]')"):
            fallos.append(f'Pila: la estación Amara no se ve a zoom {z} tras cambiar de zoom')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-pila-zoom18-dos-marcas.png')
    ir(vista[:2], vista[2])
    cerrar()
    return fallos


PARADA_JUNTO_AL_BUS = ['dbus:900', 'Sur del bus', 'Donostia', ORIGEN[0] - 0.00014, ORIGEN[1], 'dbus', 'bus']     # ~16 m al sur del bus: a z17, 18 px


def comprobar_vehiculos_junto_a_paradas(pag):
    """#165: la caja de 44 px de una parada no roba el toque a un vehículo. Toques reales (no elementFromPoint): un bus con una parada 18 px al sur
    abre el bus, y un tren parado sobre su estación (E1 en Amara) se abre por el centro y por la placa de su línea. Se ejecuta con --junto-al-bus."""
    ev = pag.evaluate
    fallos = []

    def tocar(x, y):
        if not ev("document.querySelector('#hoja-parada').hidden"):
            pag.click('#hoja-parada-cerrar')
        ev("document.querySelectorAll('.leaflet-popup-close-button').forEach((b) => b.click())")
        pag.wait_for_timeout(700)
        pag.touchscreen.tap(x, y)
        pag.wait_for_timeout(900)
        return ev("""(() => { const h = document.querySelector('#hoja-parada'), p = document.querySelector('.leaflet-popup');
          return { hoja: h.hidden ? '' : h.innerText, popup: p ? p.innerText : '' }; })()""")

    def centro(sel):
        return ev("""(s) => { const e = document.querySelector(s); if (!e) return null; const c = e.getBoundingClientRect();
          return [c.x + c.width / 2, c.y + c.height / 2]; }""", sel)

    ev(f"window.__mapa.setView([{ORIGEN[0]}, {ORIGEN[1]}], 17, {{animate: false}}); 0")
    pag.wait_for_timeout(1500)
    bus = centro('.bus-animado')
    if not bus:
        return ['Toques: no hay bus para probar el toque junto a una parada']
    texto = tocar(*bus)
    if 'E5' not in texto['popup'] or texto['hoja']:      # el bus abre su popup; una parada, la hoja
        fallos.append(f'Toques: tocar el centro de un bus con una parada 18 px al sur no abre el bus ({texto})')
    ev(f"window.__mapa.setView([{ORIGEN[0] + 0.001}, {ORIGEN[1]}], 17, {{animate: false}}); 0")
    pag.wait_for_timeout(1500)
    for nombre, sel in (('el centro', '.tren-mapa'), ('la placa de la línea', '.tren-mapa span')):
        punto = centro(sel)
        if not punto:
            fallos.append('Toques: no hay tren para probar el toque sobre una estación')
            continue
        texto = tocar(*punto)
        if '→ Hendaia' not in texto['hoja'] + texto['popup']:        # la ficha de un tren dice «E1 → Hendaia»; la de la estación, no
            fallos.append(f'Toques: tocar {nombre} de un tren parado sobre su estación no abre el tren ({texto})')
    return fallos


def tocar(pag, selector):
    """Un toque real (pantalla táctil) en el centro del elemento, cuando está quieto y lo recibe él (no algo que lo tape).
    #193: antes se tomaban el nodo, su caja y el toque en tres pasos, y Cerca repinta sus filas cada 20 s (`ponerSalidas` cambia los
    `li`): si el repintado caía en medio, el nodo ya no estaba en el documento («Element is not attached to the DOM»). `tap` vuelve a
    buscar el selector si el nodo se sustituye y espera a que esté visible, quieto y sin nada encima; si no llega a estarlo, falla."""
    pag.locator(selector).first.tap(timeout=5000)


JS_ETIQUETAS = """() => {
  const barra = document.querySelector('.barra-pestanas');
  const r = [...barra.querySelectorAll('.pestana-app')].map((b) => {
    const s = b.querySelector('span'), t = s.getBoundingClientRect(), c = b.getBoundingClientRect();
    return { texto: s.textContent, boton: [Math.round(c.width), Math.round(c.height)], ancho: Math.round(t.width),
      corta: s.scrollWidth > s.clientWidth + 1 || t.left < c.left - 0.5 || t.right > c.right + 0.5 || s.getClientRects().length !== 1
        || s.textContent.includes('…') || getComputedStyle(s).textOverflow === 'ellipsis' };
  });
  return { r, desborda: barra.scrollWidth > barra.clientWidth + 1 };
}"""


JS_ICONOS = """() => [...document.querySelectorAll('.barra-pestanas .pestana-app')].map((b) => {
  const v = b.querySelector('svg'), s = b.querySelector('span'), r = v.getBoundingClientRect(), c = b.getBoundingClientRect(), t = s.getBoundingClientRect(), e = getComputedStyle(v);
  return { vista: b.dataset.vista, ancho: r.width, alto: r.height, visible: e.display !== 'none' && e.visibility !== 'hidden' && Number(e.opacity) > 0 && r.width > 0,
    dentro: r.left >= c.left - 0.5 && r.right <= c.right + 0.5,
    cortada: !(b.getAttribute('aria-current') !== 'page' && b.closest('.barra-pestanas.compacta') && innerWidth >= 900 && getComputedStyle(s).clipPath !== 'none') && (s.scrollWidth > s.clientWidth + 1 || t.left < c.left - 0.5 || t.right > c.right + 0.5 || s.getClientRects().length !== 1 || s.textContent.includes('…')) };
})"""


def comprobar_iconos_pestanas(pag, lengua, capturas=None):
    """Cada pestaña de la barra, en móvil y en pantalla ancha: el icono mide 18×18 px o más, se ve, cabe en su botón y la etiqueta
    no está cortada (a 900 px la barra pasa a fila y el texto largo encogía el icono hasta 0)."""
    fallos = []
    original = pag.viewport_size
    for ancho in (360, 390, 900, 1280):
        pag.set_viewport_size({'width': ancho, 'height': original['height']})
        pag.wait_for_timeout(150)
        iconos = pag.evaluate(JS_ICONOS)
        if capturas and ancho in (390, 900, 1280):
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.locator('.barra-pestanas').screenshot(path=f'{capturas}/frontend-icono-{lengua}-{ancho}.png')
        if len(iconos) != 5:
            fallos.append(f'Iconos de pestañas ({ancho} px): hay {len(iconos)} y deben ser 5')
        for i in iconos:
            if i['ancho'] < 18 or i['alto'] < 18:
                fallos.append(f'Iconos de pestañas ({lengua}, {ancho} px): el de «{i["vista"]}» mide {i["ancho"]:.0f}×{i["alto"]:.0f} (mínimo 18×18)')
            if not i['visible'] or not i['dentro']:
                fallos.append(f'Iconos de pestañas ({lengua}, {ancho} px): el de «{i["vista"]}» no se ve o se sale de su botón')
            if i['cortada']:
                fallos.append(f'Iconos de pestañas ({lengua}, {ancho} px): la etiqueta de «{i["vista"]}» está cortada')
    pag.set_viewport_size(original)
    pag.wait_for_timeout(150)
    return fallos


JS_CABECERA_ANCHA = """() => {
  const caja = (e) => { const r = e.getBoundingClientRect(); return { izq: r.left, der: r.right, arr: r.top, aba: r.bottom, w: r.width, h: r.height }; };
  const barra = document.querySelector('.barra-pestanas'), rb = caja(barra);
  const controles = ['.marca', '#btn-idioma', '#btn-operadores'].map((s) => document.querySelector(s)).filter((e) => e && e.getClientRects().length);
  const cab = controles.map((e) => {
    const r = caja(e), x = (r.izq + r.der) / 2, y = (r.arr + r.aba) / 2, arriba = document.elementFromPoint(x, y);
    return { nombre: e.id || e.className, solapa: r.izq < rb.der && r.der > rb.izq && r.arr < rb.aba && r.aba > rb.arr, tapado: !(arriba && (e === arriba || e.contains(arriba))), ancho: r.w };
  });
  const compacta = barra.classList.contains('compacta');
  const pestanas = [...barra.querySelectorAll('.pestana-app')].map((b) => {
    const r = b.getBoundingClientRect(), partes = [...b.children].map((c) => c.getBoundingClientRect()).filter((c) => c.width > 2);
    const activa = b.getAttribute('aria-current') === 'page', etiqueta = b.querySelector('span').getBoundingClientRect().width > 2;
    return { vista: b.dataset.vista, izq: Math.min(...partes.map((c) => c.left)) - r.left, der: r.right - Math.max(...partes.map((c) => c.right)), ancho: r.width, alto: r.height,
      fuera: r.left < rb.izq - 0.5 || r.right > rb.der + 0.5, activa, etiqueta, titulo: b.getAttribute('title') || '' };
  });
  // ¿habría cabido la barra con todas las etiquetas? (se quita `compacta` un instante y se mide)
  barra.classList.remove('compacta');
  const completa = barra.scrollWidth, libre = Math.min(...controles.slice(1).map((e) => e.getBoundingClientRect().left)) - document.querySelector('.marca').getBoundingClientRect().right;
  if (compacta) barra.classList.add('compacta');
  return { cab, pestanas, barra: rb, ancho: innerWidth, desborda: document.documentElement.scrollWidth > innerWidth + 1, compacta, completa, libre };
}"""


def comprobar_cabecera_ancha(pag, lengua, capturas=None):
    """Q30 (#184): desde 900 px, con la letra normal y al 130 % y 150 %, la barra de pestañas no tapa ningún control de la cabecera
    (sin solape y `elementFromPoint` en el centro devuelve el propio control), no se sale de sí misma, cada pestaña deja 8 px o más
    entre su contenido y el borde de su píldora, solo pasa a «solo iconos» si las etiquetas no caben (y entonces las demás llevan
    `title`), y con la letra normal a 1024 px o más las etiquetas se ven."""
    fallos = []
    original = pag.viewport_size
    for letra in (100, 130, 150):
        pag.evaluate(f"document.documentElement.style.fontSize = '{letra}%'" if letra != 100 else "document.documentElement.style.fontSize = ''")
        for ancho in (900, 960, 1024, 1100, 1280):
            pag.set_viewport_size({'width': ancho, 'height': original['height']})
            pag.wait_for_timeout(150)
            for vista in ('mapa', 'favoritos'):
                pag.evaluate(f"document.querySelector('.pestana-app[data-vista=\"{vista}\"]').click()")
                pag.wait_for_timeout(150)
                m = pag.evaluate(JS_CABECERA_ANCHA)
                donde = f'{lengua}, {ancho} px, letra {letra} %, {vista}'
                if len(m['cab']) < 3:
                    fallos.append(f'Cabecera ({donde}): faltan controles ({len(m["cab"])} de 3 visibles)')
                for c in m['cab']:
                    if c['solapa'] or c['tapado']:
                        fallos.append(f'Cabecera ({donde}): la barra de pestañas tapa «{c["nombre"]}» (solapa {c["solapa"]}, tapado {c["tapado"]})')
                for t in m['pestanas']:
                    if min(t['izq'], t['der']) < 8:
                        fallos.append(f'Pestañas ({donde}): «{t["vista"]}» deja {min(t["izq"], t["der"]):.1f} px de aire (mínimo 8)')
                    if t['fuera']:
                        fallos.append(f'Pestañas ({donde}): «{t["vista"]}» se sale de la barra')
                    if m['compacta'] and not t['activa'] and (t['etiqueta'] or not t['titulo']):
                        fallos.append(f'Pestañas ({donde}): en «solo iconos» «{t["vista"]}» debe llevar title y la etiqueta oculta')
                    if not m['compacta'] and (not t['etiqueta'] or t['titulo']):
                        fallos.append(f'Pestañas ({donde}): con la barra completa «{t["vista"]}» debe mostrar su etiqueta y no llevar title')
                if m['compacta'] and m['completa'] <= m['libre'] - 32:
                    fallos.append(f'Cabecera ({donde}): la barra está en «solo iconos» aunque con etiquetas cabía ({m["completa"]} px en {m["libre"]:.0f})')
                if letra == 100 and ancho >= 1024 and m['compacta']:
                    fallos.append(f'Cabecera ({donde}): a 1024 px o más con letra normal deben verse las etiquetas')
                if m['barra']['izq'] < 0 or m['barra']['der'] > ancho or m['desborda']:
                    fallos.append(f'Cabecera ({donde}): la barra o la página se desbordan')
                if capturas and (letra == 100 or (letra == 130 and ancho in (900, 1100))):
                    Path(capturas).mkdir(parents=True, exist_ok=True)
                    pag.screenshot(path=f'{capturas}/frontend-q30-{lengua}-{ancho}{"" if letra == 100 else f"-letra{letra}"}-{vista}.png', clip={'x': 0, 'y': 0, 'width': ancho, 'height': 76})
    pag.evaluate("document.documentElement.style.fontSize = ''; document.querySelector('.pestana-app[data-vista=\"mapa\"]').click()")
    pag.set_viewport_size(original)
    pag.wait_for_timeout(150)
    return fallos


def comprobar_etiquetas_pestanas(pag, ancho):
    """F2 (#159): las 5 etiquetas de la barra caben enteras (sin «…»), también con el texto grande de la app y con la letra del
    sistema al 130 %, y cada pestaña se puede tocar con el dedo (44 px) y abre su vista."""
    fallos = []
    previa = pag.evaluate("document.documentElement.classList.contains('grande')")      # se restaura: con --texto-grande, el resto sigue en grande
    for modo, preparar, deshacer in (('normal', "document.documentElement.classList.remove('grande')", ''), ('texto grande', "document.documentElement.classList.add('grande')", ''),
                                     ('letra del sistema al 130 %', "document.documentElement.classList.remove('grande'); document.documentElement.style.fontSize = '130%'", "document.documentElement.style.fontSize = ''")):
        if preparar:
            pag.evaluate(preparar)
        x = pag.evaluate(JS_ETIQUETAS)
        if len(x['r']) != 5:
            fallos.append(f'Pestañas: hay {len(x["r"])} y deben ser 5')
        for e in x['r']:
            if e['corta']:
                fallos.append(f'Pestañas ({modo}, {ancho} px): la etiqueta «{e["texto"]}» se corta ({e["ancho"]} px en un botón de {e["boton"][0]})')
            if e['boton'][0] < 44 or e['boton'][1] < 44:
                fallos.append(f'Pestañas: «{e["texto"]}» mide {e["boton"]} (menos de 44 px)')
        if x['desborda']:
            fallos.append(f'Pestañas ({modo}): la barra se desborda')
        if deshacer:
            pag.evaluate(deshacer)
    pag.evaluate(f"document.documentElement.classList.toggle('grande', {'true' if previa else 'false'})")
    # un toque real en cada una: abre su vista
    for vista in ('favoritos', 'info', 'cerca', 'lineas', 'mapa'):
        tocar(pag, f'.pestana-app[data-vista="{vista}"]')
        try:
            pag.wait_for_function('v => document.body.dataset.vista === v', arg=vista, timeout=3000)
        except Exception:
            fallos.append(f'Pestañas: un toque en «{vista}» no la abre')
    return fallos


def comprobar_ubicacion_centrada(pag, lengua, capturas=None):
    """#205: con la hoja de Cerca abierta, ⌖ deja tu punto en el centro de lo que se ve (entre la cabecera y la hoja, ±20 px),
    con zoom 17, grande (22 px) y con el pulso. Después el mapa vuelve donde estaba para no cambiar el resto del humo."""
    ev = pag.evaluate
    antes = ev("[__mapa.getCenter().lat, __mapa.getCenter().lng, __mapa.getZoom()]")
    ev("__mapa.setView([43.30, -1.95], 18, {animate: false}); 0")          # lejos y con más zoom: ⌖ tiene que traerte y bajar a 17
    pag.wait_for_timeout(300)
    tocar(pag, '#btn-ubicacion')
    pag.wait_for_timeout(1200)                                            # la animación corta del mapa
    medida = ev("""(() => {
      const r = (s) => document.querySelector(s).getBoundingClientRect();
      const yo = r('.yo'), hoja = r('#hoja-buses');
      const abajo = hoja.height ? hoja.top : r('.barra-pestanas').top;
      // Arriba, lo que tapa el mapa: la cabecera y, si se ve, la franja del modo (en la repetición ocupa hasta tres líneas a 360 px)
      // y, en la repetición, el marcador plegado (#464: en el móvil ocupa tres cuartos del ancho; desplegado no cuenta)
      const modo = document.querySelector('#modo'), marcador = document.querySelector('#marcador:not([open])')?.getBoundingClientRect();
      const arriba = Math.max(r('.cabecera').bottom, modo && !modo.hidden ? r('#modo').bottom : 0, marcador && marcador.width >= innerWidth * 0.6 ? marcador.bottom : 0);
      return { x: yo.left + yo.width / 2, y: yo.top + yo.height / 2, lado: yo.width, cx: innerWidth / 2, cy: (arriba + abajo) / 2,
               zoom: __mapa.getZoom(), pulso: document.querySelector('.yo').classList.contains('yo-pulso') };
    })()""")
    fallos = []
    if abs(medida['x'] - medida['cx']) > 20 or abs(medida['y'] - medida['cy']) > 20:
        fallos.append(f'⌖: tu punto no queda en el centro de lo visible ({medida})')
    if medida['zoom'] != 17:
        fallos.append(f'⌖: el zoom tras centrar es {medida["zoom"]}, no 17')
    if medida['lado'] < 22:
        fallos.append(f'⌖: tu punto mide {medida["lado"]} px (mínimo 22)')
    if not medida['pulso']:
        fallos.append('⌖: tu punto no late al centrar')
    if capturas:
        Path(capturas).mkdir(parents=True, exist_ok=True)
        pag.screenshot(path=f'{capturas}/frontend-205-{lengua}-ubicacion-centrada.png')
    ev(f"__mapa.setView([{antes[0]}, {antes[1]}], {antes[2]}, {{animate: false}}); 0")
    pag.wait_for_timeout(300)
    return fallos


# Dónde está tu punto y el centro de lo que se ve del mapa en el ordenador: desde el borde izquierdo de #mapa (en Cerca, el panel
# lateral lo empuja) hasta la derecha, y desde la cabecera hasta abajo
JS_PUNTO_ESCRITORIO = """(() => {
  const r = (s) => document.querySelector(s).getBoundingClientRect();
  const yo = r('.yo'), mapa = r('#mapa'), izq = Math.max(0, mapa.left), arriba = r('.cabecera').bottom;
  return { x: Math.round(yo.left + yo.width / 2), y: Math.round(yo.top + yo.height / 2), cx: Math.round((izq + innerWidth) / 2),
           cy: Math.round((arriba + innerHeight) / 2), zoom: __mapa.getZoom(), vista: document.body.dataset.vista };
})()"""


LEYENDA_TRENES = {'es': ('Posición GPS', 'Posición estimada'), 'eu': ('GPS kokapena', 'Kalkulatutako kokapena'), 'en': ('GPS position', 'Estimated position')}
FICHA_TREN_ESTIMADO = {'es': 'Posición estimada con su horario y su retraso real', 'eu': 'Ordutegitik eta benetako atzerapenetik kalkulatutako kokapena',
                       'en': 'Position estimated from its timetable and actual delay'}


def comprobar_tren_gps_o_estimado(nav, base, cache, lengua, capturas=None):
    """#331 (pieza 6): en el Mapa, a 360 y 1280 px, un tren con GPS (Renfe) y uno estimado (Euskotren): el estimado lleva «≈» y la placa
    discontinua, el de GPS no. Orden #444: nada flotante sobre el mapa dice «Posición GPS» ni «Posición estimada» (la pastilla se leía como
    un aviso de tu ubicación); al tocar el tren estimado, su ficha lo explica en su idioma."""
    gps, estimada = LEYENDA_TRENES[lengua]
    explicacion = FICHA_TREN_ESTIMADO[lengua]
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    tren = SALIDAS['/api/plan/vehiculos']['vehiculos'][0]
    renfe = {**tren, 'grupo': 'renfe', 'linea': 'C1', 'destino': 'Irun', 'operador': 'Renfe', 'lat': ORIGEN[0] - 0.001, 'viaje': 'r1', 'fuente': 'gps',
             'hacia_siguiente': None}
    fallos = []
    for ancho, alto, trenes in ((360, 640, [tren, renfe]), (1280, 800, [tren, renfe]), (360, 640, [tren])):
        salidas = {**SALIDAS, '/api/plan/vehiculos': {'vehiculos': trenes}}
        ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, locale=lengua, is_mobile=ancho < 900, has_touch=ancho < 900)
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), (lambda datos: lambda r, *_: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(datos.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))(salidas))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.bienvenida', '1')")
        pag.goto(f'{base}/index.html', wait_until='load')
        donde = f'Tren GPS o estimado ({lengua}, {ancho} px, {len(trenes)} trenes)'
        try:
            pag.wait_for_function('window.__mapa', timeout=15000)
            if pag.locator('#bienvenida-todo').is_visible():
                pag.click('#bienvenida-todo')
            pag.evaluate(f"() => __mapa.setView([{ORIGEN[0]}, {ORIGEN[1]}], 16, {{ animate: false }})")
            pag.wait_for_selector('.tren-mapa.estimada', timeout=10000)
            pag.wait_for_timeout(800)
            m = pag.evaluate("""() => { const p = (s) => [...document.querySelectorAll(s)].map((e) => e.textContent);
              return { leyenda: !!document.querySelector('#leyenda-trenes, .leyenda-trenes'), texto: document.body.innerText,
                       estimadas: p('.tren-mapa.estimada span'), gps: p('.tren-mapa.gps span') }; }""")
            con_gps = len(trenes) > 1
            if m.pop('leyenda') or any(x in m['texto'] for x in (gps, estimada)):
                fallos.append(f'{donde}: hay una leyenda flotante «{estimada}»/«{gps}» sobre el mapa (#444)')
            m.pop('texto')
            if not m['estimadas'] or not all(x.startswith('≈') for x in m['estimadas']) or any('≈' in x for x in m['gps']) or con_gps != bool(m['gps']):
                fallos.append(f'{donde}: el tren estimado no lleva «≈» o el de GPS sí ({m})')
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/{lengua}-{ancho}-trenes-{len(trenes)}.png')
            pag.locator('.tren-mapa.estimada').first.click()
            try:
                pag.wait_for_function('(t) => document.body.innerText.includes(t)', arg=explicacion, timeout=5000)
            except PlaywrightTimeout:
                fallos.append(f'{donde}: al tocar el tren estimado, su ficha no dice «{explicacion}»')
            if capturas:
                pag.screenshot(path=f'{capturas}/{lengua}-{ancho}-trenes-{len(trenes)}-ficha.png')
        except Exception as e:      # una espera vencida es un fallo de esta comprobación, no del humo entero
            fallos.append(f'{donde}: {type(e).__name__}: {str(e).splitlines()[0]}')
        ctx.close()
    return fallos


def comprobar_ubicacion_escritorio(nav, base, cache, lengua, capturas=None):
    """#205 en el ordenador (900 y 1280 px), por el recorrido normal: al cerrar la bienvenida, tu punto queda en el centro de lo
    visible del Mapa; después Mapa → Cerca (el panel lateral estrecha el mapa) → ⌖ y el punto queda en el centro de lo visible
    a la derecha del panel (±20 px), no media anchura de panel desplazado."""
    fallos = []
    for ancho in (900, 1280):
        ctx = nav.new_context(viewport={'width': ancho, 'height': 770}, locale=lengua,
                              geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(SALIDAS.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}')")
        pag.goto(f'{base}/index.html', wait_until='load')
        pag.wait_for_function('window.__mapa && document.querySelector(".yo")', timeout=15000)
        pag.click('#bienvenida-todo')
        pag.wait_for_timeout(1000)
        for paso in ('bienvenida', 'cerca'):
            if paso == 'cerca':
                pag.click('.pestana-app[data-vista="cerca"]')
                pag.wait_for_timeout(800)
                pag.click('#btn-ubicacion')
                pag.wait_for_timeout(1500)                                    # la animación corta del mapa
            m = pag.evaluate(JS_PUNTO_ESCRITORIO)
            if abs(m['x'] - m['cx']) > 20 or abs(m['y'] - m['cy']) > 20:
                fallos.append(f'Ubicación ({lengua}, {ancho} px, {paso}): tu punto no queda en el centro de lo visible ({m})')
            if paso == 'cerca' and m['zoom'] != 17:
                fallos.append(f'Ubicación ({lengua}, {ancho} px): el zoom tras ⌖ es {m["zoom"]}, no 17')
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/frontend-205-{lengua}-{ancho}-{paso}.png')
        ctx.close()
    return fallos


def comprobar_ficha_con_panel(nav, base, cache, lengua, capturas=None):
    """Q42 a 900 px: con la ventana de una parada abierta en el Mapa, la pestaña Líneas abre un panel a la izquierda y estrecha el mapa. La
    ventana se vuelve a encajar: entera a la derecha del panel y dentro de la pantalla (antes se cortaba por la derecha)."""
    ctx = nav.new_context(viewport={'width': 900, 'height': 770}, locale=lengua)
    pag = ctx.new_page()
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
              body=json.dumps(SALIDAS.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.bienvenida', '1')")
    pag.goto(f'{base}/index.html?parada=135', wait_until='load')
    fallos = []
    try:
        if pag.locator('#bienvenida-todo').is_visible():
            pag.click('#bienvenida-todo')
        pag.wait_for_selector('.leaflet-popup.popup-parada .salida', timeout=10000)
        pag.wait_for_timeout(600)
        pag.click('.pestana-app[data-vista="lineas"]')
        pag.wait_for_timeout(1200)
        m = pag.evaluate("""() => { const r = (s) => { const b = document.querySelector(s)?.getBoundingClientRect(); return b && b.width ? b : null; };
          const p = r('.leaflet-popup.popup-parada'), h = r('#hoja-buses');
          return p && { izq: Math.round(p.left), der: Math.round(p.right), panel: h ? Math.round(h.right) : 0, ancho: innerWidth }; }""")
        if not m:
            fallos.append(f'Ficha con panel ({lengua}, 900 px): al abrir Líneas desaparece la ventana de la parada')
        elif m['der'] > m['ancho'] + 1 or m['izq'] < m['panel'] - 1:
            fallos.append(f'Ficha con panel ({lengua}, 900 px): la ventana de la parada queda cortada al abrir Líneas ({m})')
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/{lengua}-900-ficha-con-lineas.png')
    except Exception as e:      # una espera vencida es un fallo de esta comprobación, no del humo entero
        fallos.append(f'Ficha con panel ({lengua}, 900 px): {type(e).__name__}: {str(e).splitlines()[0]}')
    ctx.close()
    return fallos


def comprobar_enlace_parada_visible(nav, base, cache, lengua, capturas=None):
    """Probador de #409: con el enlace de una parada (?parada=135, el QR de la marquesina), en el móvil pequeño la parada y su halo quedan
    por encima de su ficha ya cargada, como al tocarla en el mapa. A 360×640 el halo quedaba en y 320 con la ficha desde y 306."""
    parada = {**SALIDAS['/api/parada'], 'grupos': [{'linea': f'L{i}', 'destino': f'Destino {i}', 'pasos': [{'minutos': 4 + 5 * i, 'origen': 'gps'}]} for i in range(4)]}
    salidas = {**SALIDAS, '/api/parada': parada}      # cuatro líneas, como Boulevard: la ficha crece al cargar
    fallos = []
    for ancho, alto in ((360, 640), (390, 844)):
        ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, locale=lengua, is_mobile=True, has_touch=True)
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.bienvenida', '1')")
        pag.goto(f'{base}/index.html?parada=135', wait_until='load')
        donde = f'Enlace de parada ({lengua}, {ancho}×{alto})'
        try:
            pag.wait_for_selector('#hoja-parada .salida', timeout=10000)
            pag.wait_for_timeout(1500)                      # el zoom del enlace y lo que se desplace el mapa al crecer la ficha
            m = pag.evaluate("""() => { const h = document.querySelector('.parada-elegida')?.getBoundingClientRect(), f = document.querySelector('#hoja-parada').getBoundingClientRect();
              return { halo: h && h.width ? Math.round(h.top + h.height / 2) : null, ficha: Math.round(f.top) }; }""")
            if m['halo'] is None:
                fallos.append(f'{donde}: la parada del enlace no lleva halo ({m})')
            elif m['halo'] + 14 > m['ficha']:            # la marca, de 28 px, entera por encima de la ficha
                fallos.append(f'{donde}: la parada queda debajo de su ficha ({m})')
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/{lengua}-{ancho}-enlace-parada.png')
        except Exception as e:      # una espera vencida es un fallo de esta comprobación, no del humo entero
            fallos.append(f'{donde}: {type(e).__name__}: {str(e).splitlines()[0]}')
        ctx.close()
    return fallos


def comprobar_ficha_suelta_cabe(nav, base, cache, lengua, capturas=None):
    """#405: la ventana de una parada suelta con 12 líneas, abierta con su enlace (?parada=135), cabe entera con su nombre a la vista bajo la
    cabecera, en el ordenador (1280×720, 1280×800, 900×700) y en el móvil (360×640, la hoja). Antes medía 665 px y empezaba en y −139."""
    parada = {**SALIDAS['/api/parada'], 'grupos': [{'linea': f'L{i}', 'destino': f'Destino {i}', 'pasos': [{'minutos': 3 + i, 'origen': 'horario'}]} for i in range(12)]}
    salidas = {**SALIDAS, '/api/parada': parada}
    fallos = []
    for ancho, alto in ((1280, 720), (1280, 800), (900, 700), (360, 640)):
        movil = ancho < 900
        ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, locale=lengua, is_mobile=movil, has_touch=movil)
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.bienvenida', '1')")
        pag.goto(f'{base}/index.html?parada=135', wait_until='load')
        donde = f'Parada suelta ({lengua}, {ancho}×{alto})'
        try:
            pag.wait_for_selector('.leaflet-popup.popup-parada .salida, #hoja-parada .salida', timeout=10000)
            pag.wait_for_timeout(1200)                      # el autoPan de la ventana
            m = pag.evaluate("""() => { const e = document.querySelector('.leaflet-popup.popup-parada') || document.querySelector('#hoja-parada');
              const r = e.getBoundingClientRect(), n = e.querySelector('h2, h3').getBoundingClientRect(), c = document.querySelector('.cabecera').getBoundingClientRect();
              return { arriba: Math.round(r.top), abajo: Math.round(r.bottom), nombre: Math.round(n.top), cabecera: Math.round(c.bottom), alto: innerHeight }; }""")
            if m['arriba'] < m['cabecera'] - 1 or m['nombre'] < m['cabecera'] or m['abajo'] > m['alto'] + 1:
                fallos.append(f'{donde}: la ficha de 12 líneas no cabe entera con su nombre a la vista ({m})')
            if not movil:
                # Probador de #412: al bajar, el nombre salía por arriba y la ✕ quedaba sobre las filas, tapando la flecha de la última.
                # La cabecera (nombre y ★) se queda fija arriba y la ✕ solo cae sobre ella
                f = pag.evaluate("""() => { const v = document.querySelector('.leaflet-popup.popup-parada'), c = v.querySelector('.leaflet-popup-content');
                  c.scrollTop = c.scrollHeight; const cr = c.getBoundingClientRect(), h = v.querySelector('.parada-card h3').getBoundingClientRect();
                  const x = v.querySelector('.leaflet-popup-close-button').getBoundingClientRect();
                  const tapadas = [...v.querySelectorAll('.salida')].filter((li) => { const r = li.getBoundingClientRect();
                    const top = Math.max(r.top, cr.top, h.bottom), bottom = Math.min(r.bottom, cr.bottom);
                    return bottom > top && x.left < r.right && r.left < x.right && x.top < bottom && top < x.bottom; }).length;
                  return { baja: c.scrollTop > 0, nombre: Math.round(h.top - cr.top), cabeza: Math.round(h.bottom), cierre: Math.round(x.bottom), tapadas }; }""")
                pag.wait_for_timeout(200)
                if not f['baja'] or abs(f['nombre']) > 1 or f['cierre'] > f['cabeza'] + 1 or f['tapadas']:
                    fallos.append(f'{donde}: al bajar por la ficha, el nombre no se queda arriba o la ✕ tapa filas ({f})')
                # Probador del conjunto #426+#428: con la cabecera fija, su fondo tapaba la mitad izquierda de la ✕ (se veía «‹»). Entera y tocable
                x = pag.evaluate("""() => { const b = document.querySelector('.leaflet-popup.popup-parada .leaflet-popup-close-button'), r = b.getBoundingClientRect();
                  const cy = r.top + r.height / 2; return [r.left + 6, r.left + r.width / 2, r.right - 6].filter((px) => !b.contains(document.elementFromPoint(px, cy))).map(Math.round); }""")
                if x:
                    fallos.append(f'{donde}: con la cabecera fija, la ✕ no se ve entera o no recibe el toque (tapada en x {x})')
                if capturas:
                    Path(capturas).mkdir(parents=True, exist_ok=True)
                    pag.screenshot(path=f'{capturas}/{lengua}-{ancho}x{alto}-parada-suelta-abajo.png')
                # Revisor de #426 (WCAG 2.4.11): con la cabecera fija, al subir con Shift+Tab la fila con el foco quedaba entera bajo ella.
                # Se baja con Tab hasta la última fila y se sube con Shift+Tab hasta la primera: la fila enfocada, siempre entera a la vista
                foco = """() => { const v = document.querySelector('.leaflet-popup.popup-parada'), c = v.querySelector('.leaflet-popup-content');
                  const a = document.activeElement; if (!a || !v.contains(a) || !a.closest('.salida')) return null;
                  const r = a.getBoundingClientRect(), h = v.querySelector('.parada-card h3').getBoundingClientRect(), cr = c.getBoundingClientRect();
                  return { fila: a.closest('.salida').querySelector('.num')?.textContent, arriba: Math.round(r.top), cabeza: Math.round(h.bottom),
                           abajo: Math.round(r.bottom), fin: Math.round(cr.bottom) }; }"""
                pag.evaluate("() => { const c = document.querySelector('.leaflet-popup.popup-parada .leaflet-popup-content'); c.scrollTop = 0; c.querySelector('.salida-fila').focus(); }")
                tapadas = []
                for tecla in ['Tab'] * 11 + ['Shift+Tab'] * 11:
                    pag.keyboard.press(tecla)
                    pag.wait_for_timeout(60)
                    f = pag.evaluate(foco)
                    if f and (f['arriba'] < f['cabeza'] - 1 or f['abajo'] > f['fin'] + 1):
                        tapadas.append({'tecla': tecla, **f})
                if tapadas:
                    fallos.append(f'{donde}: con el teclado, la fila con el foco queda tapada por la cabecera o fuera de la ventana ({tapadas[:3]})')
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/{lengua}-{ancho}x{alto}-parada-suelta.png')
        except Exception as e:      # una espera vencida es un fallo de esta comprobación, no del humo entero
            fallos.append(f'{donde}: {type(e).__name__}: {str(e).splitlines()[0]}')
        ctx.close()
    return fallos


def comprobar_ficha_corta_arriba(nav, base, cache, lengua, capturas=None):
    """Probador de #426: con la cabecera fija, en una parada de 4 líneas (la ventana no desplaza) el nombre bajaba al final de la ventana,
    dejaba un hueco arriba y tapaba la última fila. El nombre arriba del todo y las cuatro filas a la vista, sin nada encima."""
    parada = {**SALIDAS['/api/parada'], 'grupos': [{'linea': f'L{i}', 'destino': f'Destino {i}', 'pasos': [{'minutos': 3 + i, 'origen': 'horario'}]} for i in range(4)]}
    salidas = {**SALIDAS, '/api/parada': parada}
    fallos = []
    for ancho, alto in ((1280, 720), (1280, 900), (900, 700)):
        ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, locale=lengua)
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.bienvenida', '1')")
        pag.goto(f'{base}/index.html?parada=135', wait_until='load')
        donde = f'Parada de 4 líneas ({lengua}, {ancho}×{alto})'
        try:
            pag.wait_for_selector('.leaflet-popup.popup-parada .salida', timeout=10000)
            pag.wait_for_timeout(1200)
            m = pag.evaluate("""() => { const v = document.querySelector('.leaflet-popup.popup-parada'), c = v.querySelector('.leaflet-popup-content');
              const h = v.querySelector('.parada-card h3').getBoundingClientRect(), cr = c.getBoundingClientRect();
              const filas = [...v.querySelectorAll('.salida')].map((li) => li.getBoundingClientRect());
              return { nombre: Math.round(h.top - cr.top), cabeza: Math.round(h.bottom), primera: Math.round(filas[0].top), n: filas.length,
                       tapadas: filas.filter((r) => r.top < h.bottom - 1 && h.top < r.bottom - 1).length }; }""")
            if m['n'] != 4 or abs(m['nombre']) > 1 or m['cabeza'] > m['primera'] + 1 or m['tapadas']:
                fallos.append(f'{donde}: el nombre no está arriba o tapa filas ({m})')
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/{lengua}-{ancho}x{alto}-parada-corta.png')
        except Exception as e:
            fallos.append(f'{donde}: {type(e).__name__}: {str(e).splitlines()[0]}')
        ctx.close()
    return fallos


def comprobar_cerca_sin_tus(pag, con_ubicacion, lengua, capturas=None):
    """F2 (#159): Cerca ya no trae «Tus paradas» arriba; una guardada que está cerca sale en su posición con la ★ llena (y se quita
    desde ahí sin recargar); sin ubicación, no hay lista y «Ver tus favoritos» lleva a Favoritos."""
    fallos = []
    ev = pag.evaluate
    if pag.locator('#cerca-tus').count() or ev("!!document.querySelector('#hoja-buses .tus-parada')"):
        fallos.append('Cerca: sigue habiendo «Tus paradas» (se movieron a Favoritos, no se duplican)')
    boton = pag.locator('#cerca-ver-fav')
    if con_ubicacion:
        if boton.is_visible():
            fallos.append('Cerca: «Ver tus favoritos» no debe verse con ubicación (hay lista)')
        try:
            pag.wait_for_selector('#cerca-lista .cerca-tarjeta[data-i="0"] .estrella-parada', timeout=5000)
        except Exception:
            return fallos + ['Cerca: las tarjetas de Cerca no llevan la ★']
        primera = ev("(() => { const t = document.querySelector('#cerca-lista .cerca-tarjeta[data-i=\"0\"]'); return [t.dataset.id, t.hidden, t.querySelector('.estrella-parada').getAttribute('aria-pressed'), t.querySelector('.cerca-num').textContent]; })()")
        if primera != ['euskotren:1', False, 'true', '1']:
            fallos.append(f'Cerca: la guardada que está cerca no sale en su posición (1) con la ★ llena ({primera})')
        if ev("document.querySelector('#cerca-lista .cerca-tarjeta[data-i=\"1\"] .estrella-parada').getAttribute('aria-pressed')") != 'false':
            fallos.append('Cerca: una parada sin guardar sale con la ★ llena')
        tocar(pag, '#cerca-lista .cerca-tarjeta[data-i="1"] .estrella-parada')          # Boulevard: se guarda, la última
        pag.wait_for_function("document.querySelector('#cerca-lista .cerca-tarjeta[data-i=\"1\"] .estrella-parada').getAttribute('aria-pressed') === 'true'", timeout=3000)
        if ev("document.querySelector('#cerca-lista .cerca-tarjeta[data-i=\"1\"]').hidden"):
            fallos.append('Cerca: al guardar una parada, su tarjeta desaparece de la lista')
    else:
        if not boton.is_visible() or boton.bounding_box()['height'] < 44:
            fallos.append('Cerca: sin ubicación y con favoritos, falta «Ver tus favoritos» (44 px)')
        elif ev("document.querySelector('#cerca-ver-fav').textContent.trim()") == 'Ver tus favoritos' and lengua != 'es':
            fallos.append('Cerca: «Ver tus favoritos» sin traducir')
        fallos += comprobar_panel_sin_ubicacion(pag, lengua, capturas)
        if capturas:
            pag.screenshot(path=f'{capturas}/{lengua}-cerca-sin-ubicacion.png')
        tocar(pag, '#cerca-ver-fav')
        try:
            pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
        except Exception:
            fallos.append('Cerca: «Ver tus favoritos» no abre Favoritos')
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_function("document.body.dataset.vista === 'cerca'", timeout=3000)
    return fallos


# A9-1 (#176): el panel de Cerca sin ubicación y Cerca desde un lugar elegido
CENTRO = {'es': 'Centro del mapa', 'eu': 'Maparen erdigunea', 'en': 'Centre of the map'}
PERMISO = {'es': 'No tenemos permiso para usar tu ubicación', 'eu': 'Ez dugu zure kokapena erabiltzeko baimenik', 'en': "We don't have permission to use your location"}
FALLO = {'es': 'No hemos podido obtener tu ubicación', 'eu': 'Ezin izan dugu zure kokapena lortu', 'en': 'We could not get your location'}
FUERA = {'es': 'Estás fuera de Gipuzkoa', 'eu': 'Gipuzkoatik kanpo zaude', 'en': 'You are outside Gipuzkoa'}
DE_TI = ('de ti', 'zure inguruan', 'near you')
TITULO_FUERA = {'es': 'Fuera de Gipuzkoa', 'eu': 'Gipuzkoatik kanpo', 'en': 'Outside Gipuzkoa'}
A_PIE = re.compile(r'min\s+(a pie|oinez|walk)')   # #349: «a pie» va aparte, para el lector (innerText lo separa)
METROS = re.compile(r'\d\s?(m|km)\b')            # #368: «100 m», «1,2 km» (también con espacio duro)
CLAVE_LUGAR = 'plataforma.cerca.punto'
JS_BOTONES = """() => [...document.querySelectorAll('#panel-cerca .cerca-boton, #panel-cerca .cerca-ver-fav')].filter((b) => b.offsetParent).map((b) => {
  const c = b.getBoundingClientRect();
  return { id: b.id, alto: Math.round(c.height), ancho: Math.round(c.width), recortado: b.scrollWidth > b.clientWidth + 1 || b.scrollHeight > b.clientHeight + 1 || c.right > innerWidth || c.left < 0 };
})"""


def comprobar_panel_sin_ubicacion(pag, lengua, capturas=None):
    """A9-1 (#176), criterio 1: sin ubicación no hay tarjetas ni reintento; los botones no se recortan. Desde #322 el centro del mapa ya
    no se ofrece como lugar. #349: sin el permiso concedido, al arrancar nadie pregunta: la nota calla y se ve «Dinos dónde estás para ver
    paradas» (48 px), que es el control para elegir (el permiso denegado de verdad, en comprobar_de_donde_a_donde)."""
    fallos = []
    ev = pag.evaluate
    if ev("document.querySelectorAll('#cerca-lista .cerca-tarjeta').length"):
        fallos.append('Cerca sin ubicación: no debería haber tarjetas')
    try:
        pag.wait_for_function("(() => { const b = document.querySelector('#od-mapa'); return b.checkVisibility() && b.getBoundingClientRect().height >= 44; })()", timeout=4000)
    except Exception:
        fallos.append('Cerca sin ubicación: falta la píldora «Elegir en el mapa» de 44 px (#391: sin «Dinos dónde estás»)')
    if ev("!!document.querySelector('#cerca-dinos')"):
        fallos.append('Cerca sin ubicación: sobra «Dinos dónde estás para ver paradas» (#391)')
    if ev("window.estado.ubicacion === 'sin-pedir' && document.querySelector('#cerca-nota').textContent.trim()"):     # tras ⌖ denegado, sí lo dice
        fallos.append(f'Cerca sin ubicación y sin preguntar: la nota no dice nada («{pag.inner_text("#cerca-nota")}»)')
    botones = {b['id']: b for b in ev(JS_BOTONES)}
    if ev("!!document.querySelector('#cerca-centro')"):
        fallos.append('Cerca sin ubicación: el centro del mapa no se ofrece como lugar (#322)')
    # #386: sin ubicación, dos salidas: el botón de ubicación y «Desde dónde» (más «Elegir en el mapa» arriba); ningún botón más
    if any(x in botones for x in ('cerca-reintentar', 'cerca-usar-yo', 'cerca-donde', 'adv-usar-yo')):
        fallos.append(f'Cerca sin ubicación: sobran botones retirados en #386 ({sorted(botones)})')
    if not ev("document.querySelector('#od-mapa').checkVisibility()"):
        fallos.append('Cerca sin ubicación: falta «Elegir en el mapa» sobre el mapa')
    fallos += [f'Cerca sin ubicación: el botón {b["id"]} se recorta o se sale ({b})' for b in botones.values() if b['recortado']]
    if not ev("document.querySelector('#cerca-nota').getAttribute('role') === 'status' && document.querySelector('#cerca-nota').tabIndex === -1"):
        fallos.append('Cerca sin ubicación: #cerca-nota debe ser role=status y aceptar el foco (tabindex -1)')
    if ev("!!window.estado.yo"):
        fallos.append('Cerca sin ubicación: estado.yo no debería existir')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-a9-{lengua}-panel-sin-ubicacion.png')
    return fallos


def comprobar_lugar_elegido(pag, estado_humo, lengua, directo, capturas=None):
    """A9-1 (#176), criterios 2 y 6: un lugar guardado (desde #322 ya no se elige el centro del mapa; aquí, uno guardado de antes, con origen
    «centro») da la lista del lugar en menos de 5 s tras recargar, con su etiqueta, sus marcas
    numeradas, la marca `.punto-elegido` y nunca `.yo`; `estado.yo` sigue vacío; ninguna tarjeta habla de «min a pie» y el título nunca dice «de ti».
    Seguir un bus desde esa lista y cerrar devuelve la misma lista y la misma etiqueta."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    lugar = {'lat': ORIGEN[0], 'lon': ORIGEN[1], 'nombre': 'Centro del mapa', 'origen': 'centro'}
    ev(f"localStorage.setItem('plataforma.cerca.punto', {json.dumps(json.dumps(lugar))}); localStorage.setItem('plataforma.origen.modo', 'lugar'); 0")
    pag.reload(wait_until='load')
    entrar_en_cerca(pag)
    if pag.evaluate("document.querySelector('#hoja-buses').dataset.abierta") != 'true':
        pag.click('#hoja-asa')
    try:
        pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=5000)
        pag.wait_for_selector('#cerca-lista li.salida .salida-fila', timeout=5000)
    except PlaywrightTimeout:
        return fallos + ['Lugar: con un lugar guardado no sale la lista en 5 s']
    d = ev("""() => ({ tarjetas: document.querySelectorAll('#cerca-lista .cerca-tarjeta').length,
      numeradas: [...document.querySelectorAll('.cerca-marca')].map((e) => e.textContent).join(),
      numeros: [...document.querySelectorAll('#cerca-lista .cerca-num')].map((e) => e.textContent).join(),
      nota: document.querySelector('#cerca-nota').textContent, elegidas: document.querySelectorAll('.punto-elegido').length, yos: document.querySelectorAll('.leaflet-marker-pane .yo').length,
      yo: window.estado.yo, resumen: document.querySelector('#resumen').textContent, textoTarjetas: document.querySelector('#cerca-lista').innerText,
      foco: document.activeElement && document.activeElement.id, clave: localStorage.getItem('plataforma.cerca.punto'),
      panel: document.querySelector('#cerca-panel').hidden, donde: document.querySelector('#adv-desde').value, pildora: document.querySelector('#od-mapa').checkVisibility(),
      titulo: document.querySelector('.punto-elegido').title })""")
    if d['tarjetas'] < 1 or d['numeradas'] != d['numeros'] or not d['numeros']:
        fallos.append(f'Lugar: las tarjetas ({d["numeros"]}) y las marcas numeradas ({d["numeradas"]}) no coinciden')
    if CENTRO[lengua] not in d['nota'] or CENTRO[lengua] not in d['donde']:
        fallos.append(f'Lugar: la nota y «Desde dónde» deben nombrar «{CENTRO[lengua]}» ({d["nota"]} · {d["donde"]})')
    if d['elegidas'] != 1 or d['yos']:
        fallos.append(f'Lugar: debe haber una marca .punto-elegido y ninguna .yo ({d["elegidas"]}, {d["yos"]})')
    if d['yo']:
        fallos.append(f'Lugar: window.estado.yo debe seguir vacío ({d["yo"]})')
    if A_PIE.search(d['textoTarjetas']):
        fallos.append('Lugar: una tarjeta dice «min a pie» (no hay a pie desde un lugar)')
    if any(x in d['resumen'] for x in DE_TI):
        fallos.append(f'Lugar: el título habla de ti ({d["resumen"]})')
    if not d['clave'] or not d['panel'] or d['pildora'] or not d['titulo']:
        fallos.append(f'Lugar: clave guardada, panel oculto, sin «Elegir en el mapa» arriba y marca con título ({d["clave"]}, {d["panel"]}, {d["pildora"]}, {d["titulo"]})')
    botones = ev(JS_BOTONES)
    fallos += [f'Lugar: el botón {b["id"]} mide menos de 44 px o se recorta ({b})' for b in botones if b['alto'] < 44 or b['recortado']]
    # B1 (la marca sobre la hoja) es de la acción de elegir (`subirSobreLaHoja`); desde #322 aquí el lugar llega guardado, sin esa acción.
    # Lo prueba `TestCercaDesdeUnLugar` (sobreLaHoja) y, con el selector, el humo de #296
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-a9-{lengua}-lista-del-centro-del-mapa.png')
        ev("document.querySelector('#hoja-cuerpo').scrollTop = 99999")
        pag.wait_for_timeout(300)
        pag.screenshot(path=f'{capturas}/frontend-a9-{lengua}-pie-de-la-lista.png')
        ev("document.querySelector('#hoja-cuerpo').scrollTop = 0")
    # Seguir un bus desde la lista del lugar y cerrar: vuelven la misma lista y la misma etiqueta
    antes = ev("({ lista: [...document.querySelectorAll('#cerca-lista .cerca-tarjeta')].map((t) => t.dataset.id).join(), nota: document.querySelector('#cerca-nota').textContent, marcas: document.querySelectorAll('.cerca-marca').length })")
    tocar(pag, '#cerca-lista li.salida[data-linea="E1"] .salida-fila >> nth=0')
    try:
        pag.wait_for_function("!document.querySelector('#pildora-bus').hidden", timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Lugar: tocar una fila de la lista del lugar no sigue el bus']
    tocar(pag, '#pb-cerrar')
    try:
        pag.wait_for_function("document.querySelector('#pildora-bus').hidden && document.querySelector('#hoja-buses').dataset.abierta === 'true'", timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Lugar: al cerrar el seguimiento no vuelve la hoja de Cerca']
    pag.wait_for_timeout(600)
    despues = ev("({ lista: [...document.querySelectorAll('#cerca-lista .cerca-tarjeta')].map((t) => t.dataset.id).join(), nota: document.querySelector('#cerca-nota').textContent, marcas: document.querySelectorAll('.cerca-marca').length, elegidas: document.querySelectorAll('.punto-elegido').length })")
    if (despues['lista'], despues['nota'], despues['marcas'], despues['elegidas']) != (antes['lista'], antes['nota'], antes['marcas'], 1):
        fallos.append(f'Lugar: tras seguir un bus y cerrar no vuelve lo mismo ({antes} -> {despues})')
    return fallos


def entrar_en_cerca(pag):
    """Tras recargar: cierra la bienvenida si sale y abre Cerca con un toque real."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    pag.wait_for_load_state('networkidle')
    try:
        pag.wait_for_selector('#bienvenida:not([hidden])', timeout=1500)
        pag.click('#bienvenida-todo')
        pag.wait_for_selector('#bienvenida', state='hidden')
    except PlaywrightTimeout:
        pass
    pag.wait_for_selector('.bus-animado .cuerpo', timeout=15000)
    tocar(pag, '.pestana-app[data-vista="cerca"]')
    pag.wait_for_function("document.body.dataset.vista === 'cerca'", timeout=3000)


def comprobar_lugar_persistente(pag, lengua, capturas=None):
    """A9-1 (#176), criterios 4, 5 y 8 y el estado de fallo (va al final: recarga la página). Al recargar se ve la lista del lugar; «Cambiar de lugar»
    pide «¿Dónde estás?» sin perder el lugar; ⌖ vuelve al GPS y, sin permiso, al panel, con el
    lugar guardado como «último lugar»; un fallo temporal (código 3) ofrece el reintento; y con la ubicación real en Madrid el panel dice «fuera de
    Gipuzkoa» y no hay paradas."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    estado = "({ tarjetas: document.querySelectorAll('#cerca-lista .cerca-tarjeta').length, marcas: document.querySelectorAll('.cerca-marca').length, elegidas: document.querySelectorAll('.punto-elegido').length, nota: document.querySelector('#cerca-nota').textContent, clave: localStorage.getItem('plataforma.cerca.punto'), foco: document.activeElement && document.activeElement.id })"
    # 4) Al recargar, la lista del lugar
    pag.reload(wait_until='load')
    entrar_en_cerca(pag)
    try:
        pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=5000)
    except PlaywrightTimeout:
        return fallos + ['Lugar: al recargar no se ve la lista del lugar']
    d = ev(estado)
    if CENTRO[lengua] not in d['nota'] or d['elegidas'] != 1 or ev('!!window.estado.yo'):
        fallos.append(f'Lugar: al recargar no vuelve el lugar ({d})')
    # 5) Cambiar de lugar (la línea «Desde dónde», #386): abre el panel con el foco en Origen, sin perder el lugar; Escape lo cierra
    tocar(pag, '#adv-desde')
    if ev("document.activeElement && document.activeElement.id") != 'adv-desde' or not ev("document.querySelector('#panel-cerca').classList.contains('od-abierto')"):
        fallos.append('Lugar: tocar «Desde dónde» debe abrir el panel con el foco en Origen')
    pag.keyboard.press('Escape')
    d = ev(estado)
    if not d['tarjetas'] or not d['clave'] or d['elegidas'] != 1:
        fallos.append(f'Lugar: «Cambiar de lugar» no debe perder el lugar ({d})')
    # ⌖ sin permiso (#322): el lugar sigue mandando, con su lista; desde #349 lo dice la nota con los pasos de los ajustes (antes, el aviso
    # pasajero «Ubicación desactivada…»); también al recargar
    tocar(pag, '#btn-ubicacion')
    try:
        pag.wait_for_selector('#nota-ubicacion:not([hidden])', timeout=4000)
        pag.click('#nota-ubicacion-cerrar')
    except PlaywrightTimeout:
        fallos.append(f'Lugar: tras ⌖ sin permiso falta la nota con los pasos de los ajustes («{pag.inner_text("#aviso-breve")}»)')
    pag.wait_for_timeout(500)
    d = ev(estado)
    if not d['tarjetas'] or d['elegidas'] != 1 or CENTRO[lengua] not in d['nota'] or ev("localStorage.getItem('plataforma.origen.modo')") != 'lugar':
        fallos.append(f'Lugar: tras ⌖ sin permiso Cerca debe seguir con el lugar elegido, no vacía (#322) ({d})')
    pag.reload(wait_until='load')
    entrar_en_cerca(pag)
    try:
        pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=5000)
    except PlaywrightTimeout:
        fallos.append('Lugar: tras ⌖ sin permiso y recargar, Cerca se queda sin el lugar (#322)')
    # Un fallo temporal de la ubicación (código 3), ya sin lugar: el texto de fallo; se reintenta con el botón de ubicación (#386: sin botón propio)
    ev("localStorage.removeItem('plataforma.cerca.punto'); localStorage.removeItem('plataforma.origen.modo'); sessionStorage.setItem('humo.fallo', '1')")
    pag.reload(wait_until='load')
    entrar_en_cerca(pag)
    try:
        pag.wait_for_function("(f) => document.querySelector('#cerca-nota').textContent.startsWith(f)", arg=FALLO[lengua], timeout=4000)
    except PlaywrightTimeout:
        fallos.append(f'Fallo: falta el texto de fallo temporal («{pag.inner_text("#cerca-nota")}»)')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-a9-{lengua}-fallo-temporal.png')
    ev("sessionStorage.removeItem('humo.fallo')")
    # 8) Ubicación real en Madrid: «fuera de Gipuzkoa» y ninguna parada
    ctx = pag.context
    ctx.grant_permissions(['geolocation'])
    ctx.set_geolocation({'latitude': 40.4168, 'longitude': -3.7038})
    pag.reload(wait_until='load')
    entrar_en_cerca(pag)
    try:
        pag.wait_for_function("(f) => document.querySelector('#cerca-nota').textContent.startsWith(f)", arg=FUERA[lengua], timeout=5000)
    except PlaywrightTimeout:
        fallos.append(f'Madrid: falta «{FUERA[lengua]}…» («{pag.inner_text("#cerca-nota")}»)')
    if not ev("(f) => document.querySelector('#resumen').textContent.startsWith(f)", TITULO_FUERA[lengua]):
        fallos.append(f'Madrid: el título debe ser «{TITULO_FUERA[lengua]}…», no «Sin tu ubicación» ({pag.inner_text("#resumen")})')
    d = ev(estado)
    if d['tarjetas'] or d['marcas'] or d['elegidas']:
        fallos.append(f'Madrid: debe haber 0 tarjetas ({d})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-a9-{lengua}-fuera-de-gipuzkoa.png')
    ctx.clear_permissions()
    return fallos


def comprobar_ubicacion_con_lugar_sembrado(pag, lengua):
    """A9-1 (#176), criterio 7, con #295: con ubicación no hay panel; el «último lugar» sembrado (modo gps) no manda ni se borra y se ve «Cerca de ti»."""
    fallos = []
    if pag.evaluate("localStorage.getItem('plataforma.cerca.punto')") is None:
        fallos.append('Lugar: el «último lugar» guardado no se borra al llegar la ubicación (#295)')
    if not pag.evaluate("document.querySelector('#cerca-panel').hidden"):
        fallos.append('Lugar: con ubicación no debe haber panel')
    cerca_de_ti = {'es': 'Cerca de ti', 'eu': 'Zure inguruan', 'en': 'Near you'}[lengua]
    if not pag.evaluate('(f) => document.querySelector("#cerca-nota").textContent.startsWith(f)', cerca_de_ti):
        fallos.append(f'Lugar: con ubicación se debe ver «{cerca_de_ti}» ({pag.inner_text("#cerca-nota")})')
    if pag.evaluate("document.querySelectorAll('.punto-elegido').length"):
        fallos.append('Lugar: con ubicación no debe quedar la marca del lugar elegido')
    return fallos



# #295: textos de la zona aproximada, de «tú» y del aviso al volver al GPS
APROX = {'es': 'Tu ubicación es aproximada (±5', 'eu': 'Zure kokapena gutxi gorabeherakoa da (±5', 'en': 'Your location is approximate (±5'}   # el aviso de ⌖ en Mapa
# #368: la nota de Cerca con la zona aproximada (plan del estratega; sin «±5 km» ni metros, «Afinar» debajo)
APROX_CERCA = {'es': 'Ubicación aproximada, paradas de tu zona', 'eu': 'Gutxi gorabeherako kokapena, zure inguruko geltokiak', 'en': 'Approximate location, stops in your area'}
CERCA_DE_TI = {'es': 'Cerca de ti', 'eu': 'Zure inguruan', 'en': 'Near you'}
AHORA_GPS = {'es': 'Ahora usamos tu ubicación', 'eu': 'Orain zure kokapena erabiltzen dugu', 'en': 'Now using your location'}
AFINAR_AYUDA = {'es': 'Para afinar, activa la ubicación precisa del móvil.', 'eu': 'Zehazteko, aktibatu mugikorraren kokapen zehatza.',
                'en': 'To refine, turn on precise location on your phone.'}
HABLA_DE_TI = re.compile(r'\bde ti\b|zure inguruan|near you\b', re.I)


def comprobar_origen_unico(nav, base, cache, lengua, ancho=390, capturas=None):
    """#295: un solo origen. (1) Con ±5 km Cerca enseña la zona aproximada con su aviso y «Afinar» (44 px), sin «tú», sin «min a pie» y sin la
    marca .yo; «Afinar» lleva a elegir; al llegar una de ±100 m pasa a «Cerca de ti» sin tocar nada. (2) Con un lugar elegido manda el lugar
    aunque llegue un GPS preciso, hasta tocar ⌖ («Ahora usamos tu ubicación»; el lugar queda guardado). (3) Tras denegar y conceder, ⌖ centra sin
    recargar."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta in SALIDAS:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(SALIDAS[ruta]))
        else:
            route.fulfill(status=404, content_type='application/json', body='{}')

    def abrir(geo, permiso, semilla=''):
        movil = ancho < 900
        ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                              geolocation=geo, permissions=['geolocation'] if permiso else [])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e: fallos.append(f'origen único ({lengua}): excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"if (!sessionStorage.getItem('humo.origen')) {{ sessionStorage.setItem('humo.origen', '1'); localStorage.setItem('plataforma.idioma', '{lengua}'); "
                            f"localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]'); {semilla} }}")
        pag.goto(f'{base}/index.html', wait_until='load')
        entrar_en_cerca(pag)
        return ctx, pag

    def nota_empieza(pag, texto, donde, ms=8000):      # #349: con un lugar la nota es «Cerca de Gros» («Gros inguruan»): basta con que lo nombre
        try:
            pag.wait_for_function("(f) => { const n = document.querySelector('#cerca-nota').textContent; return f === 'Gros' ? n.includes(f) : n.startsWith(f); }", arg=texto, timeout=ms)
            return True
        except PlaywrightTimeout:
            fallos.append(f'origen único ({lengua}, {donde}): la nota debe empezar por «{texto}» («{pag.inner_text("#cerca-nota")}»)')
            return False
    leer = """() => ({ yo: !!window.estado.yo, yos: document.querySelectorAll('.leaflet-marker-pane .yo').length, zonas: document.querySelectorAll('path.zona-aprox').length,
      resumen: document.querySelector('#resumen').textContent, lista: document.querySelector('#cerca-lista').innerText, nota: document.querySelector('#cerca-nota').textContent,
      tarjetas: document.querySelectorAll('#cerca-lista .cerca-tarjeta').length, aviso: document.querySelector('#aviso-breve').hidden ? '' : document.querySelector('#aviso-breve').textContent,
      punto: localStorage.getItem('plataforma.cerca.punto'), modo: localStorage.getItem('plataforma.origen.modo'), foco: document.activeElement && document.activeElement.id,
      centro: [__mapa.getCenter().lat, __mapa.getCenter().lng] })"""

    # (1) Imprecisa (±5 km) y después precisa (±100 m)
    ctx, pag = abrir({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 5000}, True)
    if nota_empieza(pag, APROX_CERCA[lengua], 'imprecisa'):
        pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=5000)
        d = pag.evaluate(leer)
        if d['yo'] or d['yos']:
            fallos.append(f'origen único ({lengua}): con ±5 km no puede haber «tú» (estado.yo ni marca .yo): {d}')
        if HABLA_DE_TI.search(d['resumen'] + ' ' + d['nota']) or A_PIE.search(d['lista']):
            fallos.append(f'origen único ({lengua}): la zona aproximada habla de ti o de «min a pie» ({d["resumen"]} · {d["nota"]})')
        if METROS.search(d['lista']):                    # #368: con ±5 km, «a 100 m» es falso; las paradas y su orden se quedan
            fallos.append(f'origen único ({lengua}): con la zona aproximada la lista no da metros ({METROS.search(d["lista"]).group(0)!r})')
        if d['zonas'] != 1:
            fallos.append(f'origen único ({lengua}): falta el círculo de la zona aproximada ({d["zonas"]})')
        b = {x['id']: x for x in pag.evaluate(JS_BOTONES)}.get('cerca-afinar')
        if not b or b['alto'] < 44 or b['recortado']:
            fallos.append(f'origen único ({lengua}): falta «Afinar» de 44 px sin recortar ({b})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-295-imprecisa-{lengua}-{ancho}.png')
        # B2 del probador y tres vueltas de revisión: «Afinar» nunca convierte la posición aproximada en un lugar. #349: abre Origen con el foco
        # (Origen dice «Ubicación aproximada», #368); arrastrar, acercar, cambiar de pestaña o un movimiento de la app, en cualquier orden, no ofrecen el centro
        tocar(pag, '#cerca-afinar')
        if pag.evaluate("document.activeElement && document.activeElement.id") != 'adv-desde' or pag.locator('#cerca-afinar-ayuda').is_visible() \
                or pag.input_value('#adv-desde') != pag.evaluate("t('Ubicación aproximada')"):
            fallos.append(f'origen único ({lengua}): «Afinar» debe abrir Origen con el foco y la zona aproximada ({pag.input_value("#adv-desde")})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-295-afinar-{lengua}-{ancho}.png')
        pag.keyboard.press('Escape')
        gestos = [
            "__mapa.fire('dragstart'); __mapa.panBy([0, -120], {animate: false}); 0",
            "(() => { const c = __mapa.getCenter(); __mapa.setView([c.lat - 0.01, c.lng], __mapa.getZoom(), { animate: false }); return 0; })()",
            "__mapa.fire('dragstart'); __mapa.panBy([60, 0], {animate: false}); __mapa.zoomIn(1, { animate: false }); 0",
        ]
        for i, g in enumerate(gestos):
            pag.evaluate(g)
            if i == 1:
                tocar(pag, '.pestana-app[data-vista="mapa"]')
                tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_timeout(300)
            c = pag.evaluate("""() => ({ botones: [...document.querySelectorAll('#panel-cerca button')].filter((b) => b.checkVisibility()).map((b) => b.id),
              punto: localStorage.getItem('plataforma.cerca.punto'), centro: !!document.querySelector('#cerca-centro') })""")
            if c['centro'] or c['punto']:
                fallos.append(f'origen único ({lengua}): tras mover el mapa ({i}), ningún control acepta el centro ni hay un lugar elegido ({c})')
        # B1 del probador: en Mapa, ⌖ con ±5 km va a la zona y dibuja su círculo; el aviso no pide nada que no se pueda hacer ahí
        tocar(pag, '.pestana-app[data-vista="mapa"]')
        pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
        tocar(pag, '#btn-ubicacion')
        try:
            pag.wait_for_function("(f) => !document.querySelector('#aviso-breve').hidden && document.querySelector('#aviso-breve').textContent.startsWith(f)", arg=APROX[lengua], timeout=6000)
        except PlaywrightTimeout:
            fallos.append(f'origen único ({lengua}): en Mapa, ⌖ con ±5 km debe avisar de que la ubicación es aproximada')
        pag.wait_for_timeout(800)
        m = pag.evaluate("""() => { const z = [...document.querySelectorAll('path.zona-aprox')].filter((e) => e.checkVisibility()), r = z[0]?.getBoundingClientRect();
          return { zonas: z.length, aviso: document.querySelector('#aviso-breve').textContent, cabe: !!r && r.width <= innerWidth + 2 && r.height <= innerHeight + 2 }; }""")
        if m['zonas'] != 1 or not m['cabe'] or re.search(r'Dinos|Esan non|Tell us', m['aviso']):
            fallos.append(f'origen único ({lengua}): en Mapa, ⌖ con ±5 km dibuja el círculo entero de la zona y el aviso no pide «dinos dónde estás» ({m})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-295-boton-mapa-{lengua}-{ancho}.png')
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        ctx.set_geolocation({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 100})
        if nota_empieza(pag, CERCA_DE_TI[lengua], 'llega una precisa sin tocar nada'):
            d = pag.evaluate(leer)
            if not d['yo'] or not d['yos'] or d['zonas'] or not A_PIE.search(d['lista']) or not METROS.search(d['lista']):
                fallos.append(f'origen único ({lengua}): con ±100 m debe ser «tú», con metros y «min a pie» y sin la zona ({d})')
            if capturas:
                pag.screenshot(path=f'{capturas}/frontend-cerca-295-precisa-{lengua}-{ancho}.png')
    ctx.close()

    # (2) Lugar elegido con GPS preciso: manda el lugar hasta tocar ⌖
    gros = {'lat': ORIGEN[0] + 0.002, 'lon': ORIGEN[1], 'nombre': 'Gros', 'origen': 'busqueda'}
    ctx, pag = abrir({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 20}, True,
                     f"localStorage.setItem('plataforma.cerca.punto', {json.dumps(json.dumps(gros))}); localStorage.setItem('plataforma.origen.modo', 'lugar');")
    if nota_empieza(pag, 'Gros', 'lugar elegido'):
        try:
            pag.wait_for_function('!!window.estado.yo', timeout=5000)
        except PlaywrightTimeout:
            fallos.append(f'origen único ({lengua}): con un lugar elegido, el GPS preciso también se guarda')
        ctx.set_geolocation({'latitude': ORIGEN[0] + 0.001, 'longitude': ORIGEN[1] + 0.001, 'accuracy': 15})
        pag.wait_for_timeout(1500)
        d = pag.evaluate(leer)
        if 'Gros' not in d['nota'] or HABLA_DE_TI.search(d['resumen']) or A_PIE.search(d['lista']):
            fallos.append(f'origen único ({lengua}): con un lugar elegido y un GPS preciso nuevo debe seguir mandando el lugar ({d})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-295-lugar-{lengua}-{ancho}.png')
        tocar(pag, '#btn-ubicacion')
        if nota_empieza(pag, CERCA_DE_TI[lengua], 'tras tocar ⌖ con un lugar'):
            d = pag.evaluate(leer)
            if AHORA_GPS[lengua] not in d['aviso'] or not d['punto'] or d['modo'] != 'gps':
                fallos.append(f'origen único ({lengua}): tras ⌖, «{AHORA_GPS[lengua]}» y el lugar guardado como último ({d})')
    ctx.close()

    # (2b) Lugar elegido y ⌖ con una posición de ±5 km (#322): sigue mandando el lugar, sin la zona aproximada; el aviso no tapa la lista
    ctx, pag = abrir({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 5000}, True,
                     f"localStorage.setItem('plataforma.cerca.punto', {json.dumps(json.dumps(gros))}); localStorage.setItem('plataforma.origen.modo', 'lugar');")
    if nota_empieza(pag, 'Gros', 'lugar elegido e imprecisa'):
        # Medir con el mapa quieto: el encuadre de Cerca puede seguir animándose al salir la nota (en la CI se midió a zoom 19 → 16)
        vista = "[__mapa.getCenter().lat, __mapa.getCenter().lng, __mapa.getZoom()]"
        antes = pag.evaluate(vista)
        for _ in range(20):
            pag.wait_for_timeout(300)
            ahora = pag.evaluate(vista)
            if ahora == antes and not pag.evaluate("!!__mapa._animatingZoom"):
                break
            antes = ahora
        tocar(pag, '#btn-ubicacion')
        try:
            pag.wait_for_function("(f) => !document.querySelector('#aviso-breve').hidden && document.querySelector('#aviso-breve').textContent.startsWith(f)", arg=APROX[lengua], timeout=6000)
        except PlaywrightTimeout:
            fallos.append(f'origen único ({lengua}): tras ⌖ con ±5 km falta el aviso de ubicación aproximada ({pag.evaluate(leer)})')
        d = pag.evaluate(leer)
        despues = pag.evaluate("[__mapa.getCenter().lat, __mapa.getCenter().lng, __mapa.getZoom()]")
        if abs(despues[0] - antes[0]) > 0.002 or abs(despues[1] - antes[1]) > 0.002 or despues[2] != antes[2]:
            fallos.append(f'origen único ({lengua}): con un lugar, ⌖ con ±5 km no debe mover el mapa a la zona ({antes} → {despues})')
        if 'Gros' not in d['nota'] or d['zonas'] or d['modo'] != 'lugar' or not d['tarjetas']:
            fallos.append(f'origen único ({lengua}): con un lugar y ⌖ con ±5 km debe seguir mandando el lugar, sin la zona aproximada (#322) ({d})')
        tapa = pag.evaluate("""() => { const a = document.querySelector('#aviso-breve').getBoundingClientRect();
          return [...document.querySelectorAll('#cerca-nota, #cerca-panel button')].filter((e) => e.checkVisibility()).some((e) => {
            const r = e.getBoundingClientRect(); return r.left < a.right && a.left < r.right && r.top < a.bottom && a.top < r.bottom; }); }""")
        if tapa:
            fallos.append(f'origen único ({lengua}): el aviso pasajero tapa la nota o los botones de Cerca')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-295-lugar-imprecisa-{lengua}-{ancho}.png')
    ctx.close()

    # (3) Denegar y conceder: ⌖ centra sin recargar
    ctx, pag = abrir(None, False)
    try:                                   # #349: sin permiso concedido nadie pregunta al arrancar: la píldora «Elegir en el mapa» (#391)
        pag.wait_for_selector('#od-mapa', state='visible', timeout=6000)
    except PlaywrightTimeout:
        fallos.append(f'origen único ({lengua}): sin permiso falta la píldora «Elegir en el mapa»')
    ctx.grant_permissions(['geolocation'])
    ctx.set_geolocation({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 25})
    pag.evaluate("__mapa.setView([43.25, -2.05], 12, {animate: false}); 0")
    tocar(pag, '#btn-ubicacion')
    try:
        pag.wait_for_function(f"window.estado.yo && Math.abs(__mapa.getCenter().lng - ({ORIGEN[1]})) < 0.01 && __mapa.getZoom() === 17", timeout=6000)
    except PlaywrightTimeout:
        fallos.append(f'origen único ({lengua}): tras denegar y conceder, ⌖ no centra sin recargar ({pag.evaluate(leer)})')
    nota_empieza(pag, CERCA_DE_TI[lengua], 'tras conceder')
    ctx.close()
    print(f'origen único ({lengua}, {ancho} px): {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_favoritos(pag, con_ubicacion, lengua, capturas=None):
    """F2 (#159): Favoritos con paradas y líneas guardadas (también sin ubicación): paradas en el orden guardado, con 2 salidas como
    mucho y «Sin salidas próximas»; la línea guardada con sus sentidos (con ubicación); la última tarjeta queda ≥ 12 px sobre la barra,
    con el texto normal y el grande; la ★ de una parada la quita con «Deshacer» y esta la devuelve a su sitio."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    ids = lambda: ev("[...document.querySelectorAll('#fav-paradas .tus-parada')].map((e) => e.dataset.id)")
    try:
        pag.wait_for_selector('#fav-paradas .tus-parada #tus-salidas-0 .num', timeout=5000)
        pag.wait_for_selector('#fav-paradas #tus-salidas-1 .sin-pasos', timeout=5000)
        pag.wait_for_selector('#fav-lineas .tl', timeout=5000)
    except PlaywrightTimeout:
        return ['Favoritos: no salen las paradas guardadas con sus salidas y la línea guardada']
    guardadas = ['euskotren:1', 'renfe:1'] + (['dbus:135'] if con_ubicacion else [])      # con ubicación, Cerca guardó Boulevard la última
    if ids() != guardadas:
        fallos.append(f'Favoritos: las paradas no salen en el orden en que se guardaron ({ids()} y debían ser {guardadas})')
    if ev("document.querySelector('#fav-vacio').offsetParent !== null"):
        fallos.append('Favoritos: sale el estado vacío con cosas guardadas')
    if ev("document.querySelectorAll('#fav-paradas .cerca-num, #fav-paradas .cerca-marca').length"):
        fallos.append('Favoritos: una parada lleva el número de una marca de Cerca')
    if 'Amara' not in pag.inner_text('#fav-paradas .tus-parada[data-id="euskotren:1"]'):
        fallos.append('Favoritos: falta la parada guardada')
    if ev("document.querySelectorAll('#fav-paradas .tus-parada li.salida').length") > 2 * len(guardadas):
        fallos.append('Favoritos: más de 2 salidas por parada')
    if ev("document.querySelector('#fav-paradas li.sin-pasos')?.textContent") in (None, '', 'Cargando…'):
        fallos.append('Favoritos: una guardada sin salidas no lo dice')
    if ev("[...document.querySelectorAll('#fav-paradas .estrella-parada')].some((b) => b.offsetWidth < 44 || b.offsetHeight < 44 || b.closest('li') || b.getAttribute('aria-pressed') !== 'true')"):
        fallos.append('Favoritos: la ★ es menor de 44 px, está dentro de una fila o no dice que está guardada')
    if ev("[...document.querySelectorAll('#fav-paradas li.salida')].some((l) => l.dataset.origen !== 'favoritos')"):
        fallos.append('Favoritos: una fila de salida no lleva data-origen="favoritos"')
    if ev("document.querySelector('#fav-paradas').nextElementSibling.id") != 'fav-lineas':
        fallos.append('Favoritos: «Tus líneas» no va después de «Tus paradas»')
    if ev("!!document.querySelector('#vista-lineas .tus-lineas .tl, #vl-tus')"):
        fallos.append('Favoritos: la línea guardada sigue duplicada en Líneas')
    if con_ubicacion:
        try:
            pag.wait_for_selector('#fav-lineas .tl-sentido', timeout=5000)
        except PlaywrightTimeout:
            fallos.append('Favoritos: la línea guardada no dice sus sentidos')
        distancia = ev("document.querySelector('#fav-paradas .tus-parada[data-id=\"euskotren:1\"] small.nombre').textContent")
        if not re.search(r'\d+ (m|km)', distancia):
            fallos.append(f'Favoritos: con ubicación, la parada no dice a cuánto está ({distancia!r})')
    elif ev("/\\d+ (m|km)/.test(document.querySelector('#fav-paradas .tus-parada small.nombre').textContent)"):
        fallos.append('Favoritos: sin ubicación se inventa una distancia')
    # La última tarjeta, ≥ 12 px sobre la barra de pestañas: con el texto normal y con el grande
    previa = ev("document.documentElement.classList.contains('grande')")      # se restaura al terminar (con --texto-grande, el resto sigue en grande)
    for modo in ('normal', 'grande'):
        ev(f"document.documentElement.classList.toggle('grande', {'true' if modo == 'grande' else 'false'})")
        ev("document.querySelector('#fav-cuerpo').scrollTop = 1e6")
        pag.wait_for_timeout(100)
        holgura = ev("""(() => { const barra = document.querySelector('.barra-pestanas').getBoundingClientRect().top;
          const ultimo = [...document.querySelectorAll('#fav-lineas .tl, #fav-lineas .vl-nota, #fav-paradas .tus-parada')].filter((e) => e.offsetParent).map((e) => e.getBoundingClientRect().bottom);
          return Math.round(barra - Math.max(...ultimo)); })()""")
        if holgura < 12:
            fallos.append(f'Favoritos ({modo}): la última tarjeta queda a {holgura} px de la barra (mínimo 12)')
    ev(f"document.documentElement.classList.toggle('grande', {'true' if previa else 'false'})")
    ev("document.querySelector('#fav-cuerpo').scrollTop = 0")
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-lleno.png')
    # ★ → quita y avisa con «Deshacer» (abajo, sobre la barra); Deshacer la devuelve a su posición
    antes = ids()
    tocar(pag, f'#fav-paradas .tus-parada[data-id="{antes[1]}"] .estrella-parada')
    try:
        pag.wait_for_function(f"document.querySelectorAll('#fav-paradas .tus-parada').length === {len(antes) - 1}", timeout=3000)
        pag.wait_for_selector('#toast.toast-accion:not([hidden]) .toast-boton', timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Favoritos: la ★ no quita la parada o no avisa con «Deshacer»']
    if ids() != [antes[0]] + antes[2:] or json.loads(ev("localStorage.getItem('plataforma.paradas')")).__len__() != len(antes) - 1:
        fallos.append(f'Favoritos: tras quitar, la lista o lo guardado no cuadran ({ids()})')
    barra = ev("document.querySelector('.barra-pestanas').getBoundingClientRect().top")
    toast = ev("(() => { const r = document.querySelector('#toast').getBoundingClientRect(); return [r.bottom, document.querySelector('#toast .toast-boton').offsetHeight, document.querySelector('#toast .toast-boton').offsetWidth]; })()")
    if toast[0] > barra or toast[1] < 44 or toast[2] < 44:
        fallos.append(f'Favoritos: el aviso con «Deshacer» tapa la barra o su botón mide menos de 44 px ({toast})')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-quitada.png')
    tocar(pag, '#toast .toast-boton')
    try:
        pag.wait_for_function(f"document.querySelectorAll('#fav-paradas .tus-parada').length === {len(antes)}", timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Favoritos: «Deshacer» no devuelve la parada']
    if ids() != antes:
        fallos.append(f'Favoritos: «Deshacer» no la devuelve a su posición ({ids()} y era {antes})')
    return fallos


def comprobar_seguir_favoritos(pag, estado_humo, lengua, directo, con_ubicacion, capturas=None):
    """F2 (#159): seguir un bus desde Favoritos lleva al mapa (Favoritos lo cubría) con su píldora; ✕ y Atrás vuelven a Favoritos con
    el foco en la fila; cambiar de pestaña no vuelve; tocar la fila no repite peticiones; y «ya ha pasado» se detecta aunque Favoritos
    esté cerrado (solo se refresca la parada que sigues)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    vista = lambda: ev('document.body.dataset.vista')
    fila = lambda linea: f'#fav-paradas li.salida[data-linea="{linea}"] .salida-fila'
    pildora_oculta = "document.querySelector('#pildora-bus').hidden"
    pag.wait_for_selector('#fav-paradas li.salida .salida-fila', timeout=5000)
    if ev("[...document.querySelectorAll('#fav-paradas li.salida .salida-fila')].some((b) => b.offsetHeight < 48 || !b.querySelector('.chev'))"):
        fallos.append('Seguir (Favoritos): una fila de salida mide menos de 48 px o no lleva «›»')
    paradas, tramos = estado_humo['parada'], estado_humo['tramo']
    pag.locator(fila('E1')).first.focus()
    pag.keyboard.press('Enter')
    try:
        pag.wait_for_function(f"!{pildora_oculta} && document.body.dataset.vista === 'mapa'", timeout=3000)
        pag.wait_for_selector('.destino-bus', state='attached', timeout=5000)
    except PlaywrightTimeout:
        return fallos + ['Seguir (Favoritos): tocar una fila no lleva al mapa con la píldora y el vehículo']
    pag.wait_for_timeout(700)
    # Con ubicación, Cerca refresca la suya cada 20 s por detrás y se mezclaría con lo que se cuenta: solo sin ella
    if not con_ubicacion and estado_humo['parada'] != paradas:
        fallos.append(f"Seguir (Favoritos): al tocar la fila se repitieron {estado_humo['parada'] - paradas} peticiones de salidas de paradas")
    if not con_ubicacion and estado_humo['tramo'] - tramos > 1:
        fallos.append(f"Seguir (Favoritos): un toque pidió {estado_humo['tramo'] - tramos} recorridos (debe ser 1)")
    if ev("document.querySelector('#vista-favoritos').offsetParent !== null"):
        fallos.append('Seguir (Favoritos): Favoritos sigue tapando el mapa')
    if ev("document.activeElement.id") != 'pb-cerrar':
        fallos.append(f"Seguir (Favoritos): el foco no pasa a la ✕ ({ev('document.activeElement.tagName')})")
    texto = ev("document.querySelector('#pildora-bus').innerText.replace(/\\s+/g, ' ')")
    if 'E1' not in texto or 'Hendaia' not in texto:
        fallos.append(f'Seguir (Favoritos): la píldora no dice línea y destino ({texto})')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-seguir.png')
    tocar(pag, '#pb-cerrar')
    try:
        pag.wait_for_function(f"{pildora_oculta} && document.body.dataset.vista === 'favoritos'", timeout=3000)
    except PlaywrightTimeout:
        return fallos + ['Seguir (Favoritos): ✕ no cierra la píldora y vuelve a Favoritos']
    if ev("document.activeElement.closest('li.salida')?.dataset.linea") != 'E1' or ev("document.activeElement.closest('#vista-favoritos') === null"):
        fallos.append(f"Seguir (Favoritos): al cerrar, el foco no vuelve a la fila de la que venías ({ev('document.activeElement.tagName + document.activeElement.id')})")
    tramos = estado_humo['tramo']
    pag.wait_for_timeout(1500)
    if not con_ubicacion and estado_humo['tramo'] != tramos:
        fallos.append('Seguir (Favoritos): al cerrar quedan peticiones o temporizadores colgados')
    # Atrás cierra y vuelve
    pag.locator(fila('E1')).first.click()
    pag.wait_for_function(f"!{pildora_oculta}", timeout=3000)
    pag.go_back()
    try:
        pag.wait_for_function(f"{pildora_oculta} && document.body.dataset.vista === 'favoritos'", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Seguir (Favoritos): Atrás no cierra el seguimiento y vuelve a Favoritos')
    # Cambiar de pestaña lo cierra y no vuelve a Favoritos
    pag.locator(fila('E1')).first.click()
    pag.wait_for_function(f"!{pildora_oculta}", timeout=3000)
    tocar(pag, '.pestana-app[data-vista="lineas"]')
    try:
        pag.wait_for_function(f"{pildora_oculta} && document.body.dataset.vista === 'lineas'", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Seguir (Favoritos): cambiar de pestaña no cierra el seguimiento o vuelve a Favoritos')
    tocar(pag, '.pestana-app[data-vista="favoritos"]')
    pag.wait_for_selector('#fav-paradas li.salida .salida-fila', timeout=3000)
    # Sin posición en directo (E7): recorrido discontinuo y «según horario»
    pag.locator(fila('E7')).first.click()
    try:
        pag.wait_for_function("document.querySelector('#pildora-bus').dataset.estado === 'horario'", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Seguir (Favoritos): sin posición no sale la píldora «horario»')
    tocar(pag, '#pb-cerrar')
    pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
    # «Ya ha pasado»: con Favoritos cerrado (se está en el mapa), solo se refresca la parada que sigues
    if directo and lengua == 'es':
        pag.locator(fila('E1')).first.click()
        pag.wait_for_function(f"!{pildora_oculta}", timeout=3000)
        estado_humo['pasado'] = True
        try:
            pag.wait_for_function("document.querySelector('#pildora-bus').dataset.estado === 'pasado'", timeout=30000)
            if '9 min' not in pag.inner_text('#pb-siguiente'):
                fallos.append('Seguir (Favoritos): «ya ha pasado» no ofrece el siguiente con sus minutos')
            else:
                if capturas:
                    pag.screenshot(path=f'{capturas}/{lengua}-favoritos-seguir-pasado.png')
                tocar(pag, '#pb-siguiente')
                pag.wait_for_function("document.querySelector('#pildora-bus').dataset.estado !== 'pasado' && document.querySelector('#pb-cuando').textContent.includes('9 min')", timeout=3000)
        except PlaywrightTimeout:
            fallos.append('Seguir (Favoritos): con Favoritos cerrado no se detecta que el viaje ya pasó (no se refresca la parada que sigues)')
        finally:
            estado_humo['pasado'] = False
        tocar(pag, '#pb-cerrar')
        pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
    return fallos


def comprobar_sin_peticiones_de_favoritas(pag, estado_humo, con_ubicacion):
    """F2 (#159): con otra pestaña abierta no se piden las salidas de las paradas guardadas (solo Favoritos las refresca). Sin
    ubicación: con ella, Cerca refresca por detrás su propia lista con las mismas peticiones (lo cubren las pruebas unitarias). Lo mismo con
    un lugar elegido: si Cerca tiene lista, en Cerca no se cuenta (su refresco de 20 s caía en la ventana una vez de cada 7, #391)."""
    fallos = []
    if con_ubicacion:
        return fallos
    for vista in ('mapa', 'lineas', 'cerca', 'info'):
        tocar(pag, f'.pestana-app[data-vista="{vista}"]')
        pag.wait_for_function('v => document.body.dataset.vista === v', arg=vista, timeout=3000)
        pag.wait_for_timeout(300)
        if vista == 'cerca' and pag.evaluate('!!window.estado.cerca'):
            continue                   # con el lugar guardado de `comprobar_lugar_elegido`, Cerca refresca su lista cada 20 s (como con ubicación)
        antes = estado_humo['parada']
        pag.wait_for_timeout(2500)
        if estado_humo['parada'] != antes:
            fallos.append(f'Favoritos: en {vista} se piden las salidas de las paradas guardadas')
    return fallos


def comprobar_vacios_y_aviso(pag, lengua, capturas=None):
    """F2 (#159): vacío de toda la pestaña, vacíos parciales (solo paradas / solo líneas) y el aviso de una sola vez («ahora están en
    Favoritos»): sale a quien ya tenía guardados, se anota, no vuelve y «Ver» abre Favoritos."""
    fallos = []
    ev = pag.evaluate
    paradas = ev("localStorage.getItem('plataforma.paradas')")
    lineas = ev("localStorage.getItem('plataforma.favoritas')")

    def recargar(p, l, visto=True):
        # visto=False: sin la marca de «ya visto» (y la prueba impide que el guion de arranque la ponga)
        marca = ('sessionStorage.removeItem("humo.sinvisto")' if visto
                 else 'sessionStorage.setItem("humo.sinvisto", "1"); localStorage.removeItem("plataforma.favoritos.visto")')
        ev("(() => { localStorage.setItem('plataforma.paradas', " + json.dumps(p) + "); localStorage.setItem('plataforma.favoritas', " + json.dumps(l) + "); " + marca + "; })()")
        pag.reload(wait_until='load')
        pag.wait_for_load_state('networkidle')
        pag.wait_for_function("window.mapa && document.body.dataset.vista === 'mapa'", timeout=5000)

    # Vacío total
    recargar('[]', '[]')
    tocar(pag, '.pestana-app[data-vista="favoritos"]')
    pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
    if not ev("document.querySelector('#fav-vacio').offsetParent !== null && document.querySelector('#fav-vacio h2').textContent.length > 3"):
        fallos.append('Favoritos vacío: no sale el estado vacío con su título')
    if ev("document.querySelector('#fav-paradas').offsetParent !== null || document.querySelector('#fav-lineas').offsetParent !== null"):
        fallos.append('Favoritos vacío: salen las listas vacías además del estado vacío')
    if ev("document.querySelectorAll('#fav-vacio p').length") != 1:
        fallos.append('Favoritos vacío: debe llevar una sola frase')
    botones = ev("[...document.querySelectorAll('#fav-vacio [data-ir]')].map((b) => [b.dataset.ir, b.offsetHeight, b.offsetWidth, b.textContent.trim()])")
    if [b[0] for b in botones] != ['cerca', 'lineas'] or any(b[1] < 44 or b[2] < 44 or len(b[3]) < 4 for b in botones):
        fallos.append(f'Favoritos vacío: faltan los dos botones (Ver paradas cerca, Ver líneas) de 44 px o más ({botones})')
    elif ev("document.querySelector('#fav-vacio [data-ir=cerca]').classList.contains('boton-verde')") is not True:
        fallos.append('Favoritos vacío: «Ver paradas cerca» no es el botón principal')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-vacio-botones.png')
    for destino in ('cerca', 'lineas'):
        tocar(pag, f'#fav-vacio [data-ir="{destino}"]')
        try:
            pag.wait_for_function(f"document.body.dataset.vista === '{destino}'", timeout=3000)
        except Exception:
            fallos.append(f'Favoritos vacío: el botón de {destino} no deja la vista en «{destino}» ({ev("document.body.dataset.vista")})')
        tocar(pag, '.pestana-app[data-vista="favoritos"]')
        pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-vacio.png')
    # Solo líneas: «Tus paradas» dice qué tocar
    recargar('[]', lineas)
    tocar(pag, '.pestana-app[data-vista="favoritos"]')
    pag.wait_for_selector('#fav-lineas .tl', timeout=5000)
    if not ev("document.querySelector('#fav-paradas .vl-nota')?.textContent.includes('★') && document.querySelector('#fav-vacio').offsetParent === null"):
        fallos.append('Favoritos sin paradas: no dice cómo guardar una')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-parcial-sin-paradas.png')
    # Solo paradas: «Tus líneas» dice qué tocar
    recargar(paradas, '[]')
    tocar(pag, '.pestana-app[data-vista="favoritos"]')
    pag.wait_for_selector('#fav-paradas .tus-parada', timeout=5000)
    if not ev("document.querySelector('#fav-lineas .vl-nota')?.textContent.includes('★') && document.querySelector('#fav-lineas .tl') === null"):
        fallos.append('Favoritos sin líneas: no dice cómo guardar una')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-parcial-sin-lineas.png')
    # El aviso de una vez: sale a quien ya tenía guardados, solo una vez; «Ver» abre Favoritos
    recargar(paradas, lineas, visto=False)
    try:
        pag.wait_for_selector('#toast.toast-accion:not([hidden]) .toast-boton', timeout=5000)
    except Exception:
        return fallos + ['Aviso de una vez: no sale a quien ya tenía paradas y líneas guardadas']
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-aviso-unico.png')
    if ev("document.querySelector('#toast .toast-boton').offsetHeight") < 44 or ev("document.querySelector('#toast').getBoundingClientRect().bottom") > ev("document.querySelector('.barra-pestanas').getBoundingClientRect().top"):
        fallos.append('Aviso de una vez: el botón mide menos de 44 px o tapa la barra')
    if ev("localStorage.getItem('plataforma.favoritos.visto')") != 'si':
        fallos.append('Aviso de una vez: no se anota que ya se vio')
    tocar(pag, '#toast .toast-boton')
    try:
        pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
    except Exception:
        fallos.append('Aviso de una vez: «Ver» no abre Favoritos')
    pag.reload(wait_until='load')
    pag.wait_for_load_state('networkidle')
    pag.wait_for_timeout(800)
    if not pag.is_hidden('#toast'):
        fallos.append('Aviso de una vez: vuelve a salir al recargar')
    # Sin nada guardado no sale nunca (ni después, al guardar algo)
    recargar('[]', '[]', visto=False)
    pag.wait_for_timeout(800)
    if not pag.is_hidden('#toast') or ev("localStorage.getItem('plataforma.favoritos.visto')") != 'si':
        fallos.append('Aviso de una vez: a quien empieza sin nada no se le debe avisar y se anota igual')
    recargar(paradas, lineas)
    fallos += comprobar_foco_al_quitar(pag, paradas, lineas, recargar)
    fallos += comprobar_chip_tus_lineas(pag, paradas, lineas, recargar, lengua, capturas)
    return fallos


def comprobar_foco_al_quitar(pag, paradas, lineas, recargar):
    """Quitar con la ★ el último elemento de una lista no deja el foco en el body (una sección no lo acepta): pasa al título que
    ocupa su sitio. Con una parada y una línea: se quita la parada, después la línea (queda el vacío total)."""
    fallos = []
    ev = pag.evaluate
    una_parada, una_linea = json.dumps(json.loads(paradas)[:1]), json.dumps(json.loads(lineas)[:1])
    recargar(una_parada, una_linea)
    tocar(pag, '.pestana-app[data-vista="favoritos"]')
    pag.wait_for_selector('#fav-paradas .estrella-parada', timeout=5000)
    pag.wait_for_selector('#fav-lineas .tl-quitar', timeout=5000)
    activo = "document.activeElement.tagName + '|' + (document.activeElement.textContent || '').trim().slice(0, 30)"
    pag.locator('#fav-paradas .estrella-parada').focus()
    pag.keyboard.press('Enter')
    pag.wait_for_function("document.querySelectorAll('#fav-paradas .tus-parada').length === 0", timeout=3000)
    if ev("document.activeElement === document.body || !document.activeElement.closest('#fav-paradas')"):
        fallos.append(f'Foco al quitar la única parada: se pierde ({ev(activo)}); debe ir al título que ocupa su sitio')
    pag.locator('#fav-lineas .tl-quitar').focus()
    pag.keyboard.press('Enter')
    pag.wait_for_function("document.querySelector('#fav-vacio').offsetParent !== null", timeout=3000)
    if ev("document.activeElement === document.body || !document.activeElement.closest('#fav-vacio')"):
        fallos.append(f'Foco al vaciar Favoritos: se pierde ({ev(activo)}); debe ir al título del vacío')
    # Solo la línea (con una parada guardada): su lista deja una nota y el foco va a su título
    recargar(una_parada, una_linea)
    tocar(pag, '.pestana-app[data-vista="favoritos"]')
    pag.wait_for_selector('#fav-lineas .tl-quitar', timeout=5000)
    pag.locator('#fav-lineas .tl-quitar').focus()
    pag.keyboard.press('Enter')
    pag.wait_for_function("document.querySelector('#fav-lineas .tl') === null", timeout=3000)
    if ev("!document.activeElement.closest('#fav-lineas')"):
        fallos.append(f'Foco al quitar la única línea: se pierde ({ev(activo)}); debe ir al título de su nota')
    return fallos


def comprobar_chip_tus_lineas(pag, paradas, lineas, recargar, lengua, capturas=None):
    """«Tus líneas ›» del mapa abre Favoritos con 3 paradas y 1 línea: el título de las líneas queda a la vista y recibe el foco."""
    fallos = []
    ev = pag.evaluate
    tres = json.loads(paradas)
    while len(tres) < 3:
        tres.append({'id': f'dbus:13{len(tres)}', 'nombre': f'Parada {len(tres)}', 'grupo': 'dbus', 'tipo': 'bus', 'lat': ORIGEN[0] - 0.002, 'lon': ORIGEN[1]})
    una = json.loads(lineas)[:1]
    recargar(json.dumps(tres[:3]), json.dumps(una))
    # F5 (#180): guardar una línea no la pone en el mapa; el chip sale cuando se elige en Favoritos (aquí, sembrado como si se hubiera elegido)
    ev("localStorage.setItem('plataforma.enMapa', JSON.stringify({ t: Date.now(), claves: " + json.dumps([una[0]['clave']]) + " }))")
    pag.reload(wait_until='load')
    pag.wait_for_load_state('networkidle')
    try:
        pag.wait_for_selector('#chip-lineas .chip-quitar', timeout=5000)
    except Exception:
        return ['Chip: no sale en el mapa con una línea elegida para el mapa']
    if ev("document.querySelector('#chip-lineas .chip-ir')"):
        fallos.append('Chip: sobra «Tus líneas ›» (se retiró en F5)')
    tocar(pag, '#chip-lineas .chip-cuerpo')
    pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
    pag.wait_for_timeout(300)
    posicion = ev("""(() => { const h = document.querySelector('#fav-lineas h2'); const r = h.getBoundingClientRect();
      return [document.activeElement === h, Math.round(r.top), Math.round(r.bottom), Math.round(document.querySelector('.barra-pestanas').getBoundingClientRect().top)]; })()""")
    if not posicion[0]:
        fallos.append('Chip «Tus líneas ›»: el foco no está en el título «Tus líneas»')
    if posicion[1] < 40 or posicion[2] > posicion[3]:
        fallos.append(f'Chip «Tus líneas ›»: el título no queda a la vista ({posicion})')
    if capturas:
        pag.screenshot(path=f'{capturas}/{lengua}-favoritos-desde-chip.png')
    ev("localStorage.removeItem('plataforma.enMapa')")
    recargar(paradas, lineas)
    return fallos


# F5 (#180): el mapa lo enseña todo; las líneas guardadas solo están en él si se eligen en Favoritos
TOAST_TODO = {'es': 'El mapa vuelve a enseñarlo todo', 'eu': 'Mapak dena erakusten du berriro', 'en': 'The map shows everything again'}
OCULTAS_VIEJO = json.dumps({'t': 1, 'claves': ['dbus|29']})


# Cada línea de F5 con su recorrido, su parada y su vehículo: si no, los tres «En el mapa» dibujarían lo mismo uno encima de otro
F5_LINEAS = {'29': (0.0, -0.004, 0.0, 0.0), '9': (-0.004, 0.0, 0.0, 0.0), '33': (0.0, 0.004, 0.0, 0.0)}   # (dlat de salida, dlon de salida, ...)
F5_OTRA = {'linea': '5', 'viaje_id': 'L5', 'lat': ORIGEN[0] + 0.003, 'lon': ORIGEN[1] + 0.003}              # una línea que no se elige nunca


def f5_rutas(pag):
    """Registra respuestas propias para favoritas, tramo y datos; devuelve el manejador para quitarlo."""
    def paradas(n):
        i = list(F5_LINEAS).index(n)
        return (ORIGEN[0] + 0.0012 * i - 0.0012, ORIGEN[1] + 0.0012 * (i - 1))

    def favoritas(route):
        pedidas = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query).get('l', [])
        out = []
        for x in pedidas:
            op, n = x.split(':')
            if n not in F5_LINEAS:
                out.append({**SALIDAS['/api/plan/favoritas']['favoritas'][0], 'operador': op, 'linea': n})
                continue
            lat, lon = paradas(n)
            out.append({'operador': op, 'linea': n, 'grupo': 'dbus', 'color': None, 'modo': 'bus', 'sin_servicio': False, 'sentidos': [
                {'destino': 'Amara', 'parada': {'id': f'dbus:f5{n}', 'nombre': 'Boulevard', 'lat': lat, 'lon': lon, 'distancia_m': 20},
                 'proximas': [{'minutos': 3, 'tiempo_real': True, 'viaje': f'L{n}'}]}]})
        route.fulfill(status=200, content_type='application/json', body=json.dumps({'favoritas': out}))

    def tramo(route):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query)
        v, par = q.get('viaje', [''])[0], q.get('parada', [''])[0]
        if not v.startswith('L') or v[1:] not in F5_LINEAS:
            route.fallback()
            return
        n = v[1:]
        lat, lon = paradas(n)
        dlat, dlon = F5_LINEAS[n][:2]
        route.fulfill(status=200, content_type='application/json', body=json.dumps(
            {'puntos': [[lat + dlat, lon + dlon], [lat + dlat / 2, lon + dlon / 2], [lat, lon]], 'aproximado': False}))

    def datos(route):
        base = SALIDAS['/api/datos']
        coche = base['vehiculos'][0]
        buses = [{**coche, 'id': f'f5-{n}', 'viaje_id': f'L{n}', 'linea': n, 'lat': paradas(n)[0] + F5_LINEAS[n][0] / 2, 'lon': paradas(n)[1] + F5_LINEAS[n][1] / 2,
                  'rumbo': 90, 'destino': 'Amara'} for n in F5_LINEAS]
        buses.append({**coche, 'id': 'f5-5', 'destino': 'Otra', **F5_OTRA})
        route.fulfill(status=200, content_type='application/json', body=json.dumps({**base, 'lineas': list(F5_LINEAS) + ['5'], 'vehiculos': buses}))

    pag.route(re.compile(r'/api/plan/favoritas'), favoritas)
    pag.route(re.compile(r'/api/plan/tramo'), tramo)
    pag.route(re.compile(r'/api/datos(\?|$)'), datos)
    return [(re.compile(r'/api/plan/favoritas'), favoritas), (re.compile(r'/api/plan/tramo'), tramo), (re.compile(r'/api/datos(\?|$)'), datos)]


def comprobar_en_el_mapa(pag, con_ubicacion, lengua, ancho, capturas=None):
    """F5 (#180), criterios 1 a 8 del humo: con 29, 9 y 33 guardadas y sin elección, el chip está oculto, no hay cajitas y se ven los vehículos de líneas
    no favoritas; en Favoritos los tres «En el mapa» están sin pulsar; pulsar uno lo pone en el mapa (chip con una placa y ✕, y con ubicación, solo sus
    cajitas); la ✕ quita todo, lleva el foco al mapa y avisa, sin tocar las favoritas; un sentido deja solo esa línea; la elección sobrevive a recargar
    y caduca a las 3 h; `plataforma.ocultas` queda idéntico; y «Ver en el mapa» de una línea no guardada vacía las elegidas."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    ev = pag.evaluate
    lineas = json.dumps([{'clave': f'dbus|{n}', 'operador': 'dbus', 'linea': str(n), 'grupo': 'dbus', 'color': None, 'destinos': ['Amara']} for n in (29, 9, 33)])
    prefijo = 'F5'
    grande = ev("document.documentElement.classList.contains('grande')")
    medida = f'{ancho}-letra-grande' if grande else str(ancho)
    originales = ev("[localStorage.getItem('plataforma.paradas'), localStorage.getItem('plataforma.favoritas'), localStorage.getItem('plataforma.ocultas'), localStorage.getItem('plataforma.vistas')]")
    rutas = f5_rutas(pag)
    buses = lambda: ev("document.querySelectorAll('.bus-animado').length")

    def tp(selector):
        # Los refrescos repintan Favoritos: si el botón se desmonta mientras se espera, se vuelve a intentar
        for intento in range(4):
            try:
                return tocar(pag, selector)
            except Exception:
                if intento == 3:
                    raise
                pag.wait_for_timeout(300)

    def recargar(en_mapa=None, t=None, favs=None):
        ev("(() => { localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.favoritas', " + json.dumps(favs or lineas) + "); "
           "localStorage.setItem('plataforma.ocultas', " + json.dumps(OCULTAS_VIEJO) + "); localStorage.removeItem('plataforma.vistas'); "
           + ("localStorage.removeItem('plataforma.enMapa');" if en_mapa is None else
              "localStorage.setItem('plataforma.enMapa', JSON.stringify({ t: " + (t or 'Date.now()') + ", claves: " + json.dumps(en_mapa) + " }));") + " })()")
        pag.reload(wait_until='load')
        pag.wait_for_load_state('networkidle')
        pag.wait_for_function("window.mapa && document.body.dataset.vista === 'mapa'", timeout=5000)
        if not en_mapa or t:         # con líneas elegidas, los vehículos de las demás no se ven
            pag.wait_for_selector('.bus-animado .cuerpo', timeout=10000)

    chip = lambda: ev("""(() => { const c = document.querySelector('#chip-lineas'), q = c.querySelector('.chip-quitar'); const r = q && q.getBoundingClientRect();
      const a = q && getComputedStyle(q, '::after');
      return { oculto: c.hidden || c.offsetParent === null, placas: [...c.querySelectorAll('.placa-linea')].map((e) => e.textContent), ir: !!c.querySelector('.chip-ir'),
        quitar: q ? { dibujo: [Math.round(r.width), Math.round(r.height)], tocable: [parseFloat(a.width), parseFloat(a.height)] } : null }; })()""")
    cajitas = lambda: ev("[...document.querySelectorAll('.parada-mia-icono')].map((e) => e.title)")
    pulsadas = lambda: ev("[...document.querySelectorAll('#fav-lineas .tl-mapa')].map((b) => [b.dataset.clave, b.getAttribute('aria-pressed')])")

    # 1) Sin elección
    recargar()
    c = chip()
    if not c['oculto'] or cajitas() or ev("document.body.classList.contains('paradas-ocultas')") or not ev("document.querySelectorAll('.bus-animado').length"):
        fallos.append(f'{prefijo}: sin elegir nada el mapa debe enseñarlo todo (chip oculto, sin cajitas, con vehículos de líneas no favoritas) ({c}, {cajitas()})')
    # 2) En Favoritos, los tres sin pulsar y ninguna tarjeta atenuada
    tp('.pestana-app[data-vista="favoritos"]')
    pag.wait_for_selector('#fav-lineas .tl-mapa', timeout=5000)
    if pulsadas() != [['dbus|29', 'false'], ['dbus|9', 'false'], ['dbus|33', 'false']] or ev("document.querySelectorAll('#fav-lineas .tl.fuera').length"):
        fallos.append(f'{prefijo}: en Favoritos los tres «En el mapa» deben estar sin pulsar y sin tarjetas atenuadas ({pulsadas()})')
    etiquetas = ev("[...document.querySelectorAll('#fav-lineas .tl-mapa')].map((b) => b.getAttribute('aria-label'))")
    if any(not e or '29' not in etiquetas[0] for e in etiquetas):
        fallos.append(f'{prefijo}: los «En el mapa» llevan aria-label con la línea ({etiquetas})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-f5-{lengua}-{medida}-{"ub" if con_ubicacion else "sin-ub"}-favoritos-sin-elegir.png')
    # 3) Pulsar la 29
    tp('.tl-mapa[data-clave="dbus|29"]')
    if pulsadas()[0] != ['dbus|29', 'true']:
        fallos.append(f'{prefijo}: pulsar «En el mapa» de la 29 no la marca ({pulsadas()})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-f5-{lengua}-{medida}-{"ub" if con_ubicacion else "sin-ub"}-favoritos-una-elegida.png')
    tp('.pestana-app[data-vista="mapa"]')
    pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
    pag.wait_for_timeout(500)
    c = chip()
    if c['oculto'] or c['placas'] != ['29'] or c['ir'] or not c['quitar']:
        fallos.append(f'{prefijo}: con la 29 elegida el chip debe enseñar su placa y la ✕, sin «Tus líneas ›» ({c})')
    elif c['quitar']['tocable'][0] < 44 or c['quitar']['tocable'][1] < 44 or c['quitar']['dibujo'] != [32, 32]:
        fallos.append(f'{prefijo}: la ✕ del chip debe medir 32 px y tener un área tocable de 44×44 ({c["quitar"]})')
    if con_ubicacion:
        try:
            pag.wait_for_selector('.parada-mia-icono', state='attached', timeout=5000)
        except PlaywrightTimeout:
            fallos.append(f'{prefijo}: con ubicación y la 29 elegida debe salir una cajita suya')
        titulos = cajitas()
        if not titulos or any(not x.startswith('29 →') for x in titulos):
            fallos.append(f'{prefijo}: las cajitas deben ser solo de la 29 ({titulos})')
    elif cajitas():
        fallos.append(f'{prefijo}: sin ubicación no hay cajitas ({cajitas()})')
    if buses() != 1:
        fallos.append(f'{prefijo}: con la 29 elegida solo debe verse su vehículo, no el de la 9, la 33 ni la 5 ({buses()})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-f5-{lengua}-{medida}-{"ub" if con_ubicacion else "sin-ub"}-mapa-1-linea.png')
    # 4) Con la 29 y la 9, la ✕ lo quita todo
    tp('.pestana-app[data-vista="favoritos"]')
    tp('.tl-mapa[data-clave="dbus|9"]')
    tp('.pestana-app[data-vista="mapa"]')
    pag.wait_for_timeout(400)
    if chip()['placas'] != ['29', '9']:
        fallos.append(f'{prefijo}: con la 29 y la 9 elegidas el chip debe enseñar las dos placas ({chip()})')
    if buses() != 2:
        fallos.append(f'{prefijo}: con la 29 y la 9 elegidas deben verse dos vehículos ({buses()})')
    if con_ubicacion:
        try:
            pag.wait_for_function("document.querySelectorAll('.destino-bus').length === 2", timeout=6000)
        except PlaywrightTimeout:
            llegadas = ev('document.querySelectorAll(".destino-bus").length')
            fallos.append(f'{prefijo}: con la 29 y la 9 elegidas deben verse los dos recorridos, una llegada por línea ({llegadas})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-f5-{lengua}-{medida}-{"ub" if con_ubicacion else "sin-ub"}-mapa-2-lineas.png')
    tp('#chip-lineas .chip-quitar')
    pag.wait_for_timeout(500)
    d = ev("({ foco: document.activeElement && document.activeElement.classList.contains('leaflet-container'), toast: document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent, favoritas: JSON.parse(localStorage.getItem('plataforma.favoritas')).length })")
    if buses() != 4:
        fallos.append(f'{prefijo}: tras la ✕ deben verse los cuatro vehículos, de líneas elegidas y no elegidas ({buses()})')
    if not chip()['oculto'] or cajitas() or not d['foco'] or TOAST_TODO[lengua] not in d['toast'] or d['favoritas'] != 3:
        fallos.append(f'{prefijo}: la ✕ debe ocultar el chip, quitar las cajitas, llevar el foco al mapa y avisar, con las 3 favoritas guardadas ({chip()}, {d})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-f5-{lengua}-{medida}-{"ub" if con_ubicacion else "sin-ub"}-mapa-tras-la-x.png')
    # 5) Un sentido de la 33, con la 29 puesta: solo la 33 y la ficha de la parada (en escritorio la ficha es otra pieza: se deja para el móvil)
    tp('.pestana-app[data-vista="favoritos"]')
    tp('.tl-mapa[data-clave="dbus|29"]')
    try:
        pag.wait_for_selector('.tl-sentido[data-clave="dbus|33"]', timeout=5000)
        if ancho >= 900:
            ev("document.querySelector('.tl-sentido[data-clave=\"dbus|33\"]').click()")       # en escritorio, sin la ficha (es otra pieza)
        else:
            tp('.tl-sentido[data-clave="dbus|33"] >> nth=0')
        pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=4000)
        if ancho < 900:
            pag.wait_for_function("!document.querySelector('#hoja-parada').hidden", timeout=4000)
    except PlaywrightTimeout as e:
        fallos.append(f'{prefijo}: tocar un sentido de la 33 no abre el mapa con la ficha de la parada ({str(e).splitlines()[0][:120]})')
    if chip()['placas'] != ['33']:
        fallos.append(f'{prefijo}: tras tocar un sentido de la 33 el chip debe tener solo la 33 ({chip()})')
    if not ev("document.querySelector('#hoja-parada').hidden"):
        pag.click('#hoja-parada-cerrar')
    # 6) Recargar mantiene la elección; con 4 h, el mapa lo enseña todo y las favoritas no cambian
    pag.reload(wait_until='load')
    pag.wait_for_load_state('networkidle')
    pag.wait_for_selector('#chip-lineas .chip-quitar', timeout=5000)
    if chip()['placas'] != ['33']:
        fallos.append(f'{prefijo}: al recargar la elección debe mantenerse ({chip()})')
    antes = ev("localStorage.getItem('plataforma.favoritas')")
    recargar(['dbus|33'], t='Date.now() - 4 * 3600 * 1000')
    if not chip()['oculto'] or ev("localStorage.getItem('plataforma.favoritas')") != lineas:
        fallos.append(f'{prefijo}: con la elección de hace 4 h el mapa debe enseñarlo todo sin tocar las favoritas ({chip()})')
    # 7) Lo viejo, intacto
    if ev("localStorage.getItem('plataforma.ocultas')") != OCULTAS_VIEJO:
        fallos.append(f'{prefijo}: plataforma.ocultas debe quedar idéntico')
    # 8) «Ver en el mapa» de una línea no guardada, con la 29 puesta
    recargar(['dbus|29'])
    tp('.pestana-app[data-vista="lineas"]')
    try:
        pag.wait_for_selector('.vl-linea[data-linea="B1"]', timeout=5000)
        tp('.vl-linea[data-linea="B1"]')
        pag.wait_for_selector('#vl-ver-mapa', timeout=5000)
        tp('#vl-ver-mapa')
        pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
        pag.wait_for_timeout(400)
        if chip()['placas'] != ['B1']:
            fallos.append(f'{prefijo}: «Ver en el mapa» de la B1 con la 29 puesta debe dejar el chip solo con la B1 ({chip()})')
        tp('#chip-lineas .chip-quitar')
        pag.wait_for_timeout(400)
        if not chip()['oculto'] or ev("JSON.parse(localStorage.getItem('plataforma.enMapa')).claves.length"):
            fallos.append(f'{prefijo}: la ✕ de la línea vista debe devolverlo todo ({chip()})')
    except PlaywrightTimeout:
        fallos.append(f'{prefijo}: no se pudo abrir «Ver en el mapa» de una línea no guardada')
    # 9) Muchas líneas, a este tamaño: el chip no se sale de la pantalla ni tapa la barra, y la ✕ tiene nombre propio
    seis = json.dumps([{'clave': f'dbus|{n}', 'operador': 'dbus', 'linea': str(n), 'grupo': 'dbus', 'color': None, 'destinos': ['Amara']} for n in (29, 9, 33, 11, 12, 13)])
    recargar(['dbus|29', 'dbus|9', 'dbus|33', 'dbus|11', 'dbus|12', 'dbus|13'], favs=seis)
    pag.wait_for_selector('#chip-lineas .chip-quitar', timeout=5000)
    pag.wait_for_timeout(500)
    g = ev("""(() => { const c = document.querySelector('#chip-lineas').getBoundingClientRect(), q = document.querySelector('#chip-lineas .chip-quitar'), r = q.getBoundingClientRect();
      const barra = document.querySelector('.pestana-app').getBoundingClientRect();
      return { izq: c.left, der: c.right, abajo: c.bottom, ancho: window.innerWidth, barra: barra.top, ancha: barra.width > 0, qder: r.right, qtam: [r.width, r.height], aria: q.getAttribute('aria-label'),
        mas: !!document.querySelector('#chip-lineas .chip-mas'), placas: document.querySelectorAll('#chip-lineas .placa-linea').length }; })()""")
    nombre = {'es': 'Quitar del mapa', 'eu': 'Kendu mapatik', 'en': 'Remove from the map'}[lengua]
    if not g['aria'].startswith(nombre):
        fallos.append(f'{prefijo}: la ✕ debe tener su nombre accesible propio en {lengua} ({g["aria"]})')
    if g['der'] > g['ancho'] or g['qder'] > g['ancho'] or g['izq'] < 0 or (g['ancha'] and g['barra'] > 0 and g['abajo'] > g['barra'] and ancho < 900):
        fallos.append(f'{prefijo}: con 6 líneas el chip no puede salirse de la pantalla ni tapar la barra ({g})')
    if g['placas'] != 4 or not g['mas']:
        fallos.append(f'{prefijo}: con 6 líneas el chip enseña 4 placas y «+2» ({g})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-f5-{lengua}-{medida}-{"ub" if con_ubicacion else "sin-ub"}-mapa-6-lineas.png')
    for r in rutas:
        pag.unroute(r[0], r[1])
    # Se deja todo como estaba para las pruebas que siguen
    ev("(([p, l, o, v]) => { const poner = (k, x) => (x === null ? localStorage.removeItem(k) : localStorage.setItem(k, x)); poner('plataforma.paradas', p); poner('plataforma.favoritas', l);"
       " poner('plataforma.ocultas', o); poner('plataforma.vistas', v); localStorage.removeItem('plataforma.enMapa'); })", originales)
    pag.reload(wait_until='load')
    pag.wait_for_load_state('networkidle')
    pag.wait_for_function("window.mapa && document.body.dataset.vista === 'mapa'", timeout=5000)
    return fallos



def comprobar_seguimiento(pag, captura=None):
    """#150 S2: el bus que llega a tu parada favorita se ve con su halo, su destino y el recorrido con flechas hasta ella."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    try:
        pag.wait_for_selector('.destino-bus', state='attached', timeout=5000)
        pag.wait_for_selector('.flecha-tramo', state='attached', timeout=5000)
    except PlaywrightTimeout:
        if captura:
            pag.screenshot(path=captura)
        return ['Seguimiento: el bus que llega a tu parada no sale con su destino y el recorrido con flechas']
    fallos = []
    if pag.locator('.destino-bus').count() != 1:
        fallos.append('Seguimiento: debe haber un solo destino bajo el bus que sigues')
    if captura:
        pag.screenshot(path=captura)
    return fallos


def comprobar_lineas(pag, con_ubicacion, lengua='es', capturas=None):
    """Líneas: la lista por transportes, la ficha de una línea (tus paradas, paradas y horarios con sus días), la
    estrella que la guarda como favorita (aparece en Favoritos, no aquí) y la vuelta a la lista; y «Viendo en el mapa» para la línea
    que miras con «Ver en el mapa» sin guardarla."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    try:
        pag.wait_for_selector('.vl-linea[data-linea="E5"]', timeout=5000)
        if pag.locator('.vl-linea[data-linea]').count() < 2:
            fallos.append('Líneas: faltan líneas en la lista (una de Dbus y una de Euskotren)')
        # Búhos: sección propia con la B1 y su próximo día; la B5 (sin viajes) no se ofrece
        if pag.locator('.vl-linea[data-linea="B1"]').count() < 1 or pag.locator('.vl-linea[data-linea="B5"]').count() != 0:
            fallos.append('Líneas: el búho B1 debe ofrecerse y el B5 (sin viajes) no')
        elif not re.search(r'(sáb|lr\.|Sat) 3', pag.inner_text('.vl-linea[data-linea="B1"]')):
            fallos.append('Líneas: la fila del búho no dice cuándo circula de nuevo')
        # La ficha de un búho que hoy no circula abre con la nota del día; la que no tiene servicio en días, con un mensaje claro
        pag.click('.vl-linea[data-linea="B1"]')
        pag.wait_for_selector('#vl-fav', timeout=5000)
        if not re.search(r'(sáb|lr\.|Sat) 3', pag.inner_text('.vl-aviso-dia')):
            fallos.append('Líneas: la ficha del búho no dice de qué día es el horario')
        pag.click('#vl-volver')
        pag.click('.vl-linea[data-linea="B2"]')
        pag.wait_for_selector('#vl-volver', timeout=5000)
        if 'No se pudo' in pag.inner_text('#vl-cuerpo') or pag.locator('#vl-volver').count() != 1:
            fallos.append('Líneas: el búho sin servicio en días debe explicarlo y dejar volver')
        pag.click('#vl-volver')
        pag.click('.vl-linea[data-linea="E5"]')
        pag.wait_for_selector('#vl-fav', timeout=5000)
        if con_ubicacion:
            pag.wait_for_selector('.vl-cerca li', timeout=5000)
            if 'Amara' not in pag.inner_text('.vl-cerca'):
                fallos.append('Líneas: la ficha no dice hacia dónde va tu parada más cercana')
        pag.click('#vl-horarios summary')
        pag.wait_for_selector('.vl-dia', timeout=5000)
        dias = pag.locator('.vl-dia').count()
        if dias != 7 or pag.locator('.vl-dia.reducido').count() != 1:
            fallos.append(f'Líneas: horarios con {dias} días (deben ser 7, uno de servicio reducido)')
        if pag.locator('.vl-horas span').count() != 2 or pag.locator('#vl-hor-parada option').count() != 1:
            fallos.append('Líneas: el horario no lista las dos salidas de la parada')
        pag.click('.vl-dia >> nth=2')
        pag.wait_for_selector('.vl-dia[aria-selected="true"] >> text=/reducido|murriztua|reduced/i', timeout=5000)
        pag.click('#vl-fav')
        pag.click('#vl-volver')
        pag.wait_for_selector('#vl-viendo', state='attached', timeout=5000)
        # F2: la favorita ya no sale aquí (está en Favoritos); «Viendo en el mapa» solo con la línea vista que no es favorita
        if pag.locator('#vl-tus').count() or pag.locator('#vl-cuerpo .tl').count() or pag.inner_text('#vl-viendo').strip():
            fallos.append('Líneas: la favorita sigue pintada aquí (debe estar solo en Favoritos)')
        pag.click('.vl-linea[data-linea="B1"]')
        pag.wait_for_selector('#vl-ver-mapa', timeout=5000)
        pag.click('#vl-ver-mapa')
        pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
        pag.click('.pestana-app[data-vista="lineas"]')
        pag.click('#vl-volver')            # la pestaña conserva la ficha que dejaste: «Viendo en el mapa» está en la lista
        pag.wait_for_selector('#vl-viendo .tl', timeout=5000)
        if 'B1' not in pag.inner_text('#vl-viendo .tl') or pag.locator('#vl-viendo .vl-titulo').count() != 1 or pag.locator('#vl-viendo .tl-quitar').inner_text() != '×':
            fallos.append('Líneas: «Viendo en el mapa» no enseña la línea vista con su ×')
        if lengua != 'es' and 'Viendo en el mapa' in pag.inner_text('#vl-viendo'):
            fallos.append('Líneas: «Viendo en el mapa» sin traducir')
        if capturas:
            pag.screenshot(path=f'{capturas}/{lengua}-lineas-viendo.png')
        pag.click('#vl-viendo .tl-quitar')
        pag.wait_for_function("document.querySelector('#vl-viendo').innerText.trim() === ''", timeout=3000)
    except PlaywrightTimeout:
        fallos.append('Líneas: lista, ficha, horarios o favoritas no responden')
    return fallos


# Marcas de parada con paradas reales (#190): en todo zoom y ancho, el icono de cada marca está centrado en su círculo (±1 px), entero
# dentro y a la vista (nada de la misma marca lo tapa), y ningún círculo se queda sin icono. Una pila es una marca con su disco de
# detrás; los clústeres numerados de autobuses (zoom 13 y 14) llevan su número. Las paradas son una copia fija de producción.
PARADAS_REALES = Path(__file__).resolve().parent / 'paradas-intxaurrondo.json'
ZONAS_MARCAS = {'Intxaurrondo': (43.3109, -1.9535), 'Atotxa': (43.3195, -1.9740), 'Loiola': (43.3118, -1.9677)}
ANCHOS_MARCAS, ZOOMS_MARCAS = (390, 1280), (13, 14, 15, 16, 17)
JS_MARCAS_PARADA = """() => {
  const mapa = document.querySelector('#mapa').getBoundingClientRect();
  const cromo = '.cabecera,.barra-pestanas,.hoja-buses,#hoja-parada,.controles-abajo,.chip-lineas,.leaflet-control,.pildora-bus';
  const centro = (e) => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2, r.width]; };
  return [...document.querySelectorAll('.leaflet-marker-icon.icono-parada, .leaflet-marker-icon.cluster')].map((ic) => {
    const [cx, cy] = centro(ic);
    if (cx < mapa.x + 20 || cx > mapa.right - 20 || cy < mapa.y + 20 || cy > mapa.bottom - 20 || document.elementFromPoint(cx, cy)?.closest(cromo)) return null;
    const titulo = ic.getAttribute('title') || ic.querySelector('[role=img]')?.getAttribute('aria-label') || ic.textContent.trim();
    if (ic.classList.contains('cluster')) return { tipo: 'cluster', titulo, texto: ic.textContent.trim() };
    const delante = ic.classList.contains('pila') ? ic.querySelector('.cara.c1 .ip') : ic.querySelector('.ip');
    const sv = delante?.querySelector('svg');
    if (!delante || !sv) return { tipo: 'sin-icono', titulo };
    const [dx, dy, D] = centro(delante), [sx, sy, S] = centro(sv);
    // ¿algo de esta misma marca tapa su círculo? (el centro y ocho puntos a 0,8 R: el disco de detrás de una pila no debe pintarse encima)
    let tapado = 0;
    for (let k = -1; k < 8; k++) {
      const r = k < 0 ? 0 : .8 * D / 2, hit = document.elementFromPoint(dx + r * Math.cos(k * Math.PI / 4), dy + r * Math.sin(k * Math.PI / 4));
      if (hit && ic.contains(hit) && !delante.contains(hit)) tapado++;
    }
    return { tipo: ic.classList.contains('pila') ? 'pila' : 'parada', titulo, desv: Math.hypot(sx - dx, sy - dy), D, S, tapado,
             dentro: S <= D - 4 };
  }).filter(Boolean);
}"""


# #317 (revisor, #419): la franja de la grabación, entera y sin tapar en las cinco pestañas, en el móvil y en el ordenador. Flotando
# sobre el mapa la tapaban «Seleccionar en el mapa» (Cerca), «Activar ubicación» (900 px) y los paneles. Se mira qué hay de verdad
# encima de cada punto de la franja (elementFromPoint), no una lista de botones que se queda corta con cada pestaña nueva
JS_TAPA_FRANJA = """() => { const m = document.querySelector('#modo'), r = m.getBoundingClientRect(), tapan = new Set();
  if (m.hidden || r.width < 50 || r.height < 10) return ['(la franja no se ve)'];
  if (r.left < 0 || r.right > innerWidth + 1) return ['(la franja se sale por un lado)'];
  for (let y = r.top + 2; y < r.bottom - 1; y += 5) for (let x = r.left + 2; x < r.right - 1; x += 6) {
    const e = document.elementFromPoint(x, y);
    if (e && e !== m && !m.contains(e)) tapan.add(e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className?.baseVal ?? e.className).split(' ')[0]); }
  if (m.scrollWidth > m.clientWidth + 1) tapan.add('(el texto no cabe)');
  return [...tapan]; }"""


# Líneas de la franja contadas en el texto pintado (las cajas de cada texto visible, agrupadas por su altura), sin depender de `line-height`
# (con «normal», dividir entre él daba NaN y `NaN > 2` es falso; revisor de #465), en total y en cada aviso (`.modo-parte`)
JS_LINEAS_FRANJA = """() => { const modo = document.querySelector('#modo');
  const lineas = (el) => { const alturas = new Set(), w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const padre = w.currentNode.parentElement; if (!padre.getClientRects().length || padre.closest('.sr')) continue;
      const r = document.createRange(); r.selectNodeContents(w.currentNode);
      for (const c of r.getClientRects()) if (c.width > 0) alturas.add(Math.round(c.top + c.height / 2)); }
    return alturas.size; };
  return { total: lineas(modo), partes: [...modo.querySelectorAll('.modo-parte')].map(lineas) }; }"""


def lineas_franja_mal(m, ancho):
    """Probador de #465: en el móvil, el corte cae siempre entre los dos avisos (cada uno en su línea; a 320 px, la primera mitad puede
    ocupar dos y la segunda, una); en pantalla ancha, dos líneas como mucho. Lo que no es un número cuenta como fallo."""
    if not isinstance(m, dict) or not isinstance(m.get('total'), int) or not all(isinstance(n, int) for n in m.get('partes', [None])):
        return True
    if ancho >= 900:
        return not 1 <= m['total'] <= 2
    partes = m['partes']
    return len(partes) != 2 or partes[1] != 1 or partes[0] not in ((1, 2) if ancho < 360 else (1,))


def comprobar_franja_grabacion(nav, base, cache, lengua, con_ubicacion, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    salidas = {**SALIDAS, '/api/datos': {**SALIDAS['/api/datos'], **SIMULACION}}
    fallos = []
    for ancho in (320, 360, 390, 900, 1280):
        movil = ancho < 900
        ctx = nav.new_context(viewport={'width': ancho, 'height': 760}, is_mobile=movil, has_touch=movil, locale=lengua,
                              geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if con_ubicacion else None,
                              permissions=['geolocation'] if con_ubicacion else [])
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.bienvenida', '1')")
        try:
            pag.goto(f'{base}/index.html', wait_until='load')
            pag.wait_for_selector('#modo:not([hidden])', timeout=15000)
            if pag.locator('#bienvenida-todo').is_visible():
                pag.click('#bienvenida-todo')
            for vista in ('mapa', 'cerca', 'lineas', 'favoritos', 'info') if ancho in (360, 900, 1280) else ('mapa',):
                pag.click(f'.pestana-app[data-vista="{vista}"]')
                pag.wait_for_timeout(700)
                tapan = pag.evaluate(JS_TAPA_FRANJA)
                if tapan:
                    fallos.append(f'franja de la grabación ({vista}, {ancho} px, {lengua}): tapada o cortada por {tapan}')
                lineas = pag.evaluate(JS_LINEAS_FRANJA)
                if lineas_franja_mal(lineas, ancho):
                    fallos.append(f'franja de la grabación ({vista}, {ancho} px, {lengua}): las líneas no se parten entre los avisos ({lineas!r})')
                if vista == 'mapa' and ancho in (360, 1280):       # revisor de #465: lo que oye el lector, con una pausa entre los avisos
                    oido = pag.locator('#modo').aria_snapshot()
                    if '(×10).' not in re.sub(r'\s|-\s*text:', '', oido):      # «(×10)Horas…», sin pausa, falla
                        fallos.append(f'franja de la grabación ({ancho} px, {lengua}): el lector no hace pausa entre los avisos ({oido!r})')
                if capturas:
                    pag.screenshot(path=str(Path(capturas) / f'franja-{lengua}-{ancho}-{vista}.png'))
        except PlaywrightTimeout:
            fallos.append(f'franja de la grabación ({ancho} px, {lengua}): no sale')
        ctx.close()
    return fallos


def comprobar_marcas_parada(nav, base, cache, lengua, capturas=None):
    paradas = json.loads(PARADAS_REALES.read_text(encoding='utf-8'))['paradas']
    salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': paradas}, '/api/datos': {**SALIDAS['/api/datos'], 'vehiculos': []},
               '/api/plan/vehiculos': {'vehiculos': []}}
    fallos, vistos = [], 0
    for ancho in ANCHOS_MARCAS:
        ctx = nav.new_context(viewport={'width': ancho, 'height': 800 if ancho < 600 else 770}, is_mobile=ancho < 600, has_touch=ancho < 600, locale=lengua)
        pag = ctx.new_page()
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
                  body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}')")
        pag.goto(f'{base}/index.html', wait_until='load')
        pag.wait_for_function('window.__mapa', timeout=15000)
        pag.click('#bienvenida-todo')
        pag.wait_for_timeout(1500)
        for zona, (lat, lon) in ZONAS_MARCAS.items():
            for z in ZOOMS_MARCAS:
                pag.evaluate(f"__mapa.setView([{lat}, {lon}], {z}, {{animate: false}}); 0")
                pag.wait_for_timeout(1200)
                marcas = pag.evaluate(JS_MARCAS_PARADA)
                donde = f'Marcas de parada ({zona}, zoom {z}, {ancho} px)'
                vistos += len(marcas)
                if not marcas:
                    fallos.append(f'{donde}: no sale ninguna marca (la prueba no mide nada)')
                if z >= 15 and not any(m['tipo'] in ('parada', 'pila') for m in marcas):
                    fallos.append(f'{donde}: no sale ninguna parada')
                for m in marcas:
                    if m['tipo'] == 'sin-icono':
                        fallos.append(f'{donde}: círculo sin icono ({m["titulo"]})')
                    elif m['tipo'] == 'cluster':
                        if not re.search(r'\d', m['texto']):
                            fallos.append(f'{donde}: clúster sin número ({m["texto"]!r})')
                    elif m['desv'] > 1:
                        fallos.append(f'{donde}: icono descentrado {m["desv"]:.1f} px ({m["titulo"]})')
                    elif m['tapado']:
                        fallos.append(f'{donde}: el disco de detrás tapa el círculo y el icono (se ve descentrado) ({m["titulo"]})')
                    elif not m['dentro']:
                        fallos.append(f'{donde}: el icono no cabe entero en el círculo ({m["titulo"]})')
                if capturas:
                    Path(capturas).mkdir(parents=True, exist_ok=True)
                    pag.screenshot(path=f'{capturas}/frontend-190-{zona}-{ancho}-z{z}.png')
        ctx.close()
    print(f'marcas de parada: {vistos} marcas medidas, {len(fallos)} fallos', flush=True)
    return fallos


# Caras de la pila (#195): cada cara es idéntica a la parada suelta de su operador (Lurraldebus blanca con aro verde, también detrás).
# Paradas de Urbieta 38 (Dbus + Lurraldebus, reales) y una pila sintética de 3 (tren + Dbus + Lurraldebus) y otra de tren + bus
PARADAS_PILA_REALES = ('dbus:600', 'lurraldebus-tbh:37', 'dbus:2', 'lurraldebus-tbh:144')
PARADAS_PILA_SINTETICAS = [
    ['euskotren:t1', 'Tren T', 'Donostia', 43.3300, -1.9800, 'euskotren', 'tren'], ['dbus:t1', 'Dbus T', 'Donostia', 43.3300, -1.9800, 'dbus', 'bus'],
    ['lurraldebus:t1', 'Lurra T', 'Donostia', 43.3300, -1.9800, 'lurraldebus', 'bus'],
    ['euskotren:u1', 'Tren U', 'Donostia', 43.3350, -1.9800, 'euskotren', 'tren'], ['dbus:u1', 'Dbus U', 'Donostia', 43.3350, -1.9800, 'dbus', 'bus'],
    ['euskotren:s1', 'Tren solo', 'Donostia', 43.3400, -1.9800, 'euskotren', 'tren']]
JS_ESTILO_CARA = """(el) => { const ip = el.querySelector('.ip'), c = getComputedStyle(ip);
  const r = (e) => { const b = e.getBoundingClientRect(); return [b.x, b.y, b.right, b.bottom]; };
  return { estilo: [c.backgroundColor, c.backgroundImage, c.borderTopColor, c.borderTopWidth, c.borderRadius].join('|'),
    fill: getComputedStyle(ip.querySelector('svg path')).fill, ip: r(ip), svg: r(ip.querySelector('svg')), grupo: el.className }; }"""


def comprobar_caras_de_pila(nav, base, cache, lengua, capturas=None):
    filas = json.loads((Path(__file__).resolve().parent / 'paradas-donostia.json').read_text(encoding='utf-8'))['paradas']
    paradas = [f for f in filas if f[0] in PARADAS_PILA_REALES] + PARADAS_PILA_SINTETICAS
    salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': paradas}, '/api/datos': {**SALIDAS['/api/datos'], 'vehiculos': []},
               '/api/plan/vehiculos': {'vehiculos': []}}
    fallos = []
    ctx = nav.new_context(viewport={'width': 360, 'height': 780}, is_mobile=True, has_touch=True, locale=lengua)
    pag = ctx.new_page()
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
              body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}')")
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('window.__mapa', timeout=15000)
    pag.click('#bienvenida-todo')
    pag.wait_for_timeout(1000)
    ver = lambda lat, lon, z=17: (pag.evaluate(f"__mapa.setView([{lat}, {lon}], {z}, {{animate: false}}); 0"), pag.wait_for_timeout(1200))
    por_titulo = lambda t: pag.evaluate_handle(f"[...document.querySelectorAll('.leaflet-marker-icon.icono-parada:not(.pila)')].find((e) => e.getAttribute('title') === {json.dumps(t)})")
    suelta = {}
    for grupo, nombre, lat, lon in (('dbus', 'Urbieta 12', 43.31793, -1.983491), ('lurraldebus', 'Urbieta 28', 43.316969, -1.982801),
                                    ('euskotren', 'Tren solo', 43.3400, -1.9800)):
        ver(lat, lon)
        h = por_titulo(nombre).as_element()
        if h is None:
            fallos.append(f'Caras de pila: no sale la parada suelta de referencia ({nombre})')
            continue
        suelta[grupo] = pag.evaluate(JS_ESTILO_CARA, h)
    ver(43.316160, -1.982237)
    # capas: la pila va en la capa de las paradas sueltas (por encima de las vías) y los buses, por encima de las dos
    z = pag.evaluate("""() => { const zi = (e) => e ? Number(getComputedStyle(e.closest('.leaflet-pane')).zIndex) : null;
      return { pila: zi(document.querySelector('.leaflet-marker-icon.icono-parada.pila')), suelta: zi(document.querySelector('.leaflet-marker-icon.icono-parada:not(.pila)')),
               tramos: Number(getComputedStyle(document.querySelector('.leaflet-tramos-pane')).zIndex), lineaSel: Number(getComputedStyle(document.querySelector('.leaflet-lineaSel-pane')).zIndex) }; }""")
    if z['pila'] is None or z['pila'] != z['suelta'] or z['pila'] <= z['tramos']:
        fallos.append(f'Caras de pila: la pila debe pintarse en la capa de las paradas sueltas y por encima de las vías (capas {z})')
    caja = pag.query_selector('.leaflet-marker-icon.icono-parada.pila')
    if caja is None or not suelta:
        return fallos + ['Caras de pila: Urbieta 38 no sale como pila']
    caras = pag.evaluate("(c) => [...c.querySelectorAll('.cara')].map((e) => e.className)", caja)
    if len(caras) != 2:
        return fallos + [f'Caras de pila: Urbieta 38 debe tener 2 caras y tiene {len(caras)}']
    est = [pag.evaluate(JS_ESTILO_CARA, caja.query_selector(f'.cara.c{i}')) for i in (1, 2)]
    for cara in est:
        g = re.search(r'g-(\w+)', cara['grupo']).group(1)
        if g in suelta and (cara['estilo'], cara['fill']) != (suelta[g]['estilo'], suelta[g]['fill']):
            fallos.append(f'Caras de pila: la cara de {g} no es igual a su parada suelta: {cara["estilo"]} / {cara["fill"]} frente a {suelta[g]["estilo"]} / {suelta[g]["fill"]}')
        if g == 'lurraldebus' and (cara['estilo'].split('|')[0], cara['estilo'].split('|')[2:4], cara['fill']) != (
                'rgb(255, 255, 255)', ['rgb(63, 154, 42)', '3px'], 'rgb(63, 154, 42)'):
            fallos.append(f'Caras de pila: Lurraldebus debe ser blanca con aro verde de 3 px y glifo verde ({cara["estilo"]}, {cara["fill"]})')
    cx = lambda r: (r[0] + r[2]) / 2
    cy = lambda r: (r[1] + r[3]) / 2
    if abs(abs(cx(est[0]['ip']) - cx(est[1]['ip'])) - 20) > 1 or abs(cy(est[0]['ip']) - cy(est[1]['ip'])) > 1:
        fallos.append('Caras de pila: los centros de las dos caras deben distar 20 px en horizontal y 0 en vertical')
    c = pag.evaluate("(c) => { const b = c.querySelector('.pila-caja').getBoundingClientRect(); return [b.x, b.y, b.right, b.bottom]; }", caja)
    if any(e['ip'][0] < c[0] - 1 or e['ip'][1] < c[1] - 1 or e['ip'][2] > c[2] + 1 or e['ip'][3] > c[3] + 1 for e in est):
        fallos.append('Caras de pila: una cara se sale de la caja de 44×44')
    sv, ip = est[1]['svg'], est[0]['ip']
    if min(min(sv[2], ip[2]) - max(sv[0], ip[0]), min(sv[3], ip[3]) - max(sv[1], ip[1])) > 1:
        fallos.append('Caras de pila: el glifo de la cara de detrás se solapa con la de delante')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-195-urbieta38-360.png')
    b = caja.bounding_box()
    pag.touchscreen.tap(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
    try:
        pag.wait_for_selector('#hoja-parada:not([hidden]) .pila-titulo', timeout=4000)
        if not re.search(TITULO_PILA[lengua], pag.inner_text('.pila-titulo')):
            fallos.append('Caras de pila: tocar el centro abre un título inesperado')
    except Exception:
        fallos.append('Caras de pila: tocar el centro de la pila no abre «2 paradas aquí»')
    pag.evaluate("document.querySelector('#hoja-parada').hidden = true; 0")
    # pila de 3 (tren, Dbus, Lurraldebus) y pila de tren + bus
    ver(43.3300, -1.9800)
    t3 = pag.query_selector('.leaflet-marker-icon.icono-parada.pila')
    if t3 is None or len(t3.query_selector_all('.cara')) != 3:
        fallos.append('Caras de pila: la pila de 3 no pinta tres caras')
    else:
        sv = [pag.evaluate(JS_ESTILO_CARA, t3.query_selector(f'.cara.c{i}'))['svg'] for i in (1, 2, 3)]
        for i in range(3):
            for j in range(i + 1, 3):
                if min(min(sv[i][2], sv[j][2]) - max(sv[i][0], sv[j][0]), min(sv[i][3], sv[j][3]) - max(sv[i][1], sv[j][1])) > 1:
                    fallos.append(f'Caras de pila: en la pila de 3 se solapan los glifos {i + 1} y {j + 1}')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-195-pila3-360.png')
    ver(43.3350, -1.9800)
    tb = pag.query_selector('.leaflet-marker-icon.icono-parada.pila')
    if tb is None:
        fallos.append('Caras de pila: tren + bus no sale como pila')
    else:
        e1 = pag.evaluate(JS_ESTILO_CARA, tb.query_selector('.cara.c1'))
        if e1['estilo'].split('|')[4] != '6px':
            fallos.append('Caras de pila: la cara del tren es un cuadrado de esquinas redondeadas (6 px)')
        if pag.evaluate("(c) => getComputedStyle(c.querySelector('.cara.c2 .ip')).borderTopLeftRadius", tb) in ('6px', '0px'):
            fallos.append('Caras de pila: la cara del bus debe seguir siendo un círculo')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-195-tren-bus-360.png')
    ctx.close()
    print(f'caras de pila: {len(fallos)} fallos', flush=True)
    return fallos


# #198: sobre las paradas reales de Donostia, todas las pilas de z15 a z19 (el árbol de markercluster, no solo las de la pantalla).
# Una pila con 3 operadores o menos pinta una cara de cada uno; con 4 o más, 3 caras de operadores distintos. Las caras salen de la
# misma iconCreateFunction que usa el mapa y los operadores de cada parada, de su marca (clase g-…)
JS_PILAS_REALES = r"""() => { const g = estado.grupoParadas, max = mapa.getMaxZoom(), pilas = [];
  const grupo = (m) => /\bg-(\w+)/.exec(m.options.icon.options.className)?.[1];
  const visitar = (c) => {
    if (c._zoom >= 15 && c._zoom <= max) {
      const ops = [...new Set(c.getAllChildMarkers().map(grupo))].sort();
      const caras = [...g.options.iconCreateFunction(c).options.html.matchAll(/class="cara c\d g-(\w+)/g)].map((x) => x[1]);
      pilas.push({ z: c._zoom, n: c.getChildCount(), ops, caras, nombre: c.getAllChildMarkers().map((m) => m.options.title).join(' / ') });
    }
    (c._childClusters || []).forEach(visitar);
  };
  visitar(g._topClusterLevel);
  return { marcas: g.getLayers().length, pilas }; }"""
LOIOLA_RENFE = (43.304685, -1.963479)


def comprobar_pilas_reales(nav, base, cache, lengua, capturas=None):
    paradas = json.loads((Path(__file__).resolve().parent / 'paradas-donostia.json').read_text(encoding='utf-8'))['paradas']
    salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': paradas}, '/api/datos': {**SALIDAS['/api/datos'], 'vehiculos': []},
               '/api/plan/vehiculos': {'vehiculos': []}}
    fallos = []
    ctx = nav.new_context(viewport={'width': 360, 'height': 780}, is_mobile=True, has_touch=True, locale=lengua)
    pag = ctx.new_page()
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
              body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}')")
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('window.__mapa', timeout=15000)
    pag.click('#bienvenida-todo')
    # z17 en Renfe Loiola: con las estaciones dentro del grupo (desde z15) y todas las marcas metidas (chunkedLoading)
    pag.evaluate(f"__mapa.setView([{LOIOLA_RENFE[0]}, {LOIOLA_RENFE[1]}], 17, {{animate: false}}); 0")
    pag.wait_for_function("""() => { const n = estado.grupoParadas.getLayers().length, w = window;
      if (n !== w.__marcasAntes) { w.__marcasAntes = n; w.__marcasDesde = performance.now(); }
      return n > 300 && performance.now() - w.__marcasDesde > 800; }""", timeout=15000, polling=100)   # el número de marcas ya no cambia
    esperar_mapa_quieto(pag)
    r = pag.evaluate(JS_PILAS_REALES)
    pilas, malas = r['pilas'], []
    for p in pilas:
        esperadas = min(3, p['n'])
        if len(p['caras']) != esperadas or (len(p['ops']) <= 3 and sorted(set(p['caras'])) != p['ops']) or (len(p['ops']) > 3 and len(set(p['caras'])) != 3):
            malas.append(p)
    if len(pilas) < 300:
        fallos.append(f'Pilas reales: solo {len(pilas)} pilas de z15 a z19 con {r["marcas"]} marcas (¿no se cargaron las paradas?)')
    for p in malas[:5]:
        fallos.append(f'Pilas reales: z{p["z"]} {p["nombre"]} tiene {p["ops"]} y pinta {p["caras"]}')
    if len(malas) > 5:
        fallos.append(f'Pilas reales: y {len(malas) - 5} pilas más esconden un operador')
    # en pantalla: la pila de Renfe Loiola enseña la cara de Lurraldebus
    caras = pag.evaluate("""() => { const i = [...document.querySelectorAll('.leaflet-marker-icon.icono-parada.pila')].find((e) => /Loiola/.test(e.querySelector('[role=img]')?.getAttribute('aria-label') || '')
      && /Aintzieta/.test(e.querySelector('[role=img]').getAttribute('aria-label')));
      return i ? [...i.querySelectorAll('.cara')].map((c) => /\\bg-(\\w+)/.exec(c.className)[1]) : null; }""")
    if caras is None:
        fallos.append('Pilas reales: no sale la pila de Renfe Loiola a z17')
    elif 'lurraldebus' not in caras:
        fallos.append(f'Pilas reales: la pila de Renfe Loiola esconde la cara de Lurraldebus ({caras})')
    if capturas:
        pag.screenshot(path=f'{capturas}/frontend-198-loiola-360-z17.png')
    ctx.close()
    print(f'pilas reales: {len(pilas)} pilas, {sum(len(p["ops"]) > 1 for p in pilas)} con varios operadores, {len(malas)} esconden uno; {len(fallos)} fallos', flush=True)
    return fallos


# #199: el mapa dice lo mismo que la hoja. Invariante para todo el humo (se instala en cada página): con la ficha de una parada
# cargada (hoja en el móvil o ventana en pantallas anchas; la lista de una pila, un tren o una bici no cuentan) no hay ninguna
# burbuja de «tus paradas»; y cada fila de burbuja da los minutos y el destino de la primera salida de su sentido, tal como
# llegó de /api/plan/favoritas (se copia la respuesta al vuelo, por operador y línea). Entre que llega una respuesta y la app
# la pinta, la burbuja aún enseña la anterior (un minuto más, al cambiar de minuto): por eso una fila vale si es exactamente
# la respuesta vigente o la inmediatamente anterior, nunca otra cosa. Cada incumplimiento se apunta una sola vez.
JS_INVARIANTE = r"""(() => {
  const fav = new Map(), previa = new Map(), vistos = new Set();
  const clave = (op, linea) => `${op}|${linea}`;
  const avisar = (m) => { if (!vistos.has(m)) { vistos.add(m); window.__humoInvariante?.(m); } };
  const orig = window.fetch.bind(window);
  window.fetch = async (...a) => {
    const r = await orig(...a);
    try {
      const u = String(a[0]?.url || a[0]);
      if (u.includes('/api/plan/favoritas') && r.ok) {
        const d = await r.clone().json();
        (d.favoritas || []).forEach((f) => { const k = clave(f.operador, f.linea); if (fav.has(k)) previa.set(k, fav.get(k)); fav.set(k, f); });
      }
    } catch { /* no es JSON: la app lo verá */ }
    return r;
  };
  const corto = (d) => (d || '').split(/\s*-\s*/)[0];
  // La lista de una pila también es `.parada-card` (con `.cerca-tarjeta`): abrirla con burbujas a la vista es correcto
  const FICHA = '.parada-card:not(.bici-card):not(.cerca-tarjeta):not(:has(.tren-datos))';
  // Lo que no cuadra entre una fila de burbuja y una respuesta de favoritas `f`, o null
  function fallo(fila, f) {
    const s = f?.sentidos?.[Number(fila.dataset.k)];
    if (!s) return `burbuja de la ${fila.dataset.operador} ${fila.dataset.linea} (sentido ${fila.dataset.k}) sin sentido en la respuesta de favoritas`;
    const x = s.proximas?.[0], min = fila.querySelector('b')?.textContent || '', hacia = fila.querySelector('small')?.textContent || '';
    const destino = corto(x?.destino || s.destino);
    if (hacia.trim() !== '→ ' + destino || (x && x.minutos >= 1 && x.minutos < 60 && !new RegExp(`(^|\\D)${x.minutos}(\\D|$)`).test(min)))
      return `la burbuja «${fila.textContent.trim()}» no es la primera salida de su sentido (${x ? x.minutos + ' min' : 'sin salidas'} → ${destino})`;
    return null;
  }
  function revisar() {
    const hoja = document.querySelector('#hoja-parada');
    // (una ventana que se está cerrando se queda 200 ms en el DOM con opacidad 0 mientras se desvanece: ya no cuenta)
    const ficha = (hoja && !hoja.hidden && hoja.querySelector(FICHA)) || [...document.querySelectorAll('.leaflet-popup ' + FICHA)].find((e) => e.closest('.leaflet-popup').style.opacity !== '0');
    const mias = document.querySelectorAll('.parada-mia');
    if (ficha && mias.length) avisar(`hay ${mias.length} burbuja(s) de tus paradas con la ficha de «${ficha.querySelector('h3')?.textContent.trim().slice(0, 60)}» abierta`);
    for (const fila of document.querySelectorAll('.pm-fila')) {
      const k = clave(fila.dataset.operador, fila.dataset.linea), m = fallo(fila, fav.get(k));
      if (m && (!previa.has(k) || fallo(fila, previa.get(k)))) avisar(m);      // ni la vigente ni la anterior (aún sin pintar)
    }
  }
  new MutationObserver(revisar).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden', 'class'], characterData: true });
})();"""


def vigilar_invariante(pag, fallos, donde):
    pag.expose_function('__humoInvariante', lambda m: fallos.append(f'invariante #199 ({donde}): {m}'))
    pag.add_init_script(JS_INVARIANTE)


# Lasarte con la T1 en el mapa (la captura del director, 11/12/2026): estación de cabecera con dos andenes, el próximo tren va
# a Irun (7 min) y el siguiente a Hendaia (22 min), que es el destino principal del sentido. A mitad de línea (Añorga), dos
# sentidos. Y una favorita de Dbus en su parada (el id «dbus:500» de la favorita es el de la parada que se abre)
LAS = (43.2685, -2.0190)
ANO = (43.2960, -2.0050)
DB = (43.3100, -1.9900)
LASARTE_LINEA = {'clave': 'euskotren|T1', 'operador': 'euskotren', 'linea': 'T1', 'grupo': 'euskotren', 'color': '#bfcf3a', 'destinos': ['Lasarte-Oria', 'Hendaia', 'Irun']}
LASARTE_DBUS = {'clave': 'dbus|28', 'operador': 'dbus', 'linea': '28', 'grupo': 'dbus', 'color': None, 'destinos': ['Amara', 'Benta Berri']}
T1 = {'operador': 'euskotren', 'grupo': 'euskotren', 'linea': 'T1', 'nombre': 'Lasarte/Oria-Hendaia', 'color': '#bfcf3a', 'modo': 'tren'}
pas = lambda m, v, d, **k: {'minutos': m, 'hora': '10:%02d' % m, 'tiempo_real': True, 'viaje': v, 'destino': d, **k}
LASARTE_VARIANTES = {
    'cabecera': {'yo': (LAS[0] + 0.0008, LAS[1] - 0.0010), 'linea': LASARTE_LINEA, 'favoritas': [{**T1, 'sentidos': [
        {'destino': 'Hendaia', 'destinos': ['Hendaia', 'Irun'], 'parada': {'id': 'euskotren:LAS1', 'nombre': 'Lasarte-Oria', 'lat': LAS[0], 'lon': LAS[1], 'distancia_m': 130},
         'proximas': [pas(7, 'vIrun', 'Irun'), pas(22, 'vHend', 'Hendaia')]}]}]},
    'mitad': {'yo': (ANO[0] + 0.0005, ANO[1]), 'linea': LASARTE_LINEA, 'favoritas': [{**T1, 'sentidos': [
        {'destino': 'Hendaia', 'destinos': ['Hendaia', 'Irun'], 'parada': {'id': 'euskotren:ANO1', 'nombre': 'Añorga', 'lat': ANO[0], 'lon': ANO[1], 'distancia_m': 60},
         'proximas': [pas(4, 'vH', 'Hendaia'), pas(12, 'vI', 'Irun')]},
        {'destino': 'Lasarte-Oria', 'destinos': ['Lasarte-Oria'], 'parada': {'id': 'euskotren:ANO2', 'nombre': 'Añorga', 'lat': ANO[0] + 0.0015, 'lon': ANO[1] + 0.0010, 'distancia_m': 140},
         'proximas': [pas(6, 'vL', 'Lasarte-Oria')]}]}]},
    'dbus': {'yo': (DB[0] + 0.0005, DB[1]), 'linea': LASARTE_DBUS, 'favoritas': [{'operador': 'dbus', 'grupo': 'dbus', 'linea': '28', 'nombre': 'Amara-Benta Berri', 'color': None, 'modo': 'bus', 'sentidos': [
        {'destino': 'Amara', 'destinos': ['Amara'], 'parada': {'id': 'dbus:500', 'nombre': 'Easo', 'lat': DB[0], 'lon': DB[1], 'distancia_m': 55},
         'proximas': [pas(3, '00010028000100001000', 'Amara')]},
        {'destino': 'Benta Berri', 'destinos': ['Benta Berri'], 'parada': {'id': 'dbus:501', 'nombre': 'Easo 2', 'lat': DB[0] + 0.0018, 'lon': DB[1] + 0.0012, 'distancia_m': 200},
         'proximas': [pas(5, '00010028000200001000', 'Benta Berri')]}]}]},
}
LASARTE_PARADAS = [['euskotren:LAS1', 'Lasarte-Oria', 'Lasarte-Oria', LAS[0], LAS[1], 'euskotren', 'tren'],
                   ['euskotren:LAS2', 'Lasarte-Oria', 'Lasarte-Oria', LAS[0] + 0.0003, LAS[1], 'euskotren', 'tren'],
                   ['euskotren:ANO1', 'Añorga', 'Donostia', ANO[0], ANO[1], 'euskotren', 'tren'],
                   ['euskotren:ANO2', 'Añorga', 'Donostia', ANO[0] + 0.0015, ANO[1] + 0.0010, 'euskotren', 'tren'],
                   ['dbus:500', 'Easo', 'Donostia', DB[0], DB[1], 'dbus', 'bus'], ['dbus:501', 'Easo 2', 'Donostia', DB[0] + 0.0018, DB[1] + 0.0012, 'dbus', 'bus']]
# Lo que da la hoja de cada andén o parada: lo mismo que las favoritas (son la misma previsión). Como el servidor, `operador` es el nombre
T1H = {**T1, 'operador': 'Euskotren', 'operador_id': 'euskotren'}
LASARTE_HOJAS = {
    'euskotren:LAS1': [{**T1H, 'destino': 'Irun', 'pasos': [pas(7, 'vIrun', 'Irun', posicion=True)]},
                       {**T1H, 'destino': 'Hendaia', 'pasos': [pas(22, 'vHend', 'Hendaia', posicion=True)]}],
    'euskotren:LAS2': [],
    'euskotren:ANO1': [{**T1H, 'destino': 'Hendaia', 'pasos': [pas(4, 'vH', 'Hendaia', posicion=True)]},
                       {**T1H, 'destino': 'Irun', 'pasos': [pas(12, 'vI', 'Irun', posicion=True)]}],
    'euskotren:ANO2': [{**T1H, 'destino': 'Lasarte-Oria', 'pasos': [pas(6, 'vL', 'Lasarte-Oria', posicion=True)]}],
}
LASARTE_TRENES = [{'grupo': 'euskotren', 'linea': 'T1', 'destino': d, 'operador': 'Euskotren', 'lat': lat, 'lon': lon, 'viaje': v, 'proxima': p,
                   'tiempo_real': True, 'retraso_s': 0, 'fuente': 'estimada', 'hacia_siguiente': [[lat, lon], [lat + 0.0005, lon]]}
                  for v, d, p, lat, lon in (('vIrun', 'Irun', 'Lasarte-Oria', LAS[0] + 0.006, LAS[1] + 0.008), ('vHend', 'Hendaia', 'Añorga', ANO[0] + 0.01, ANO[1] + 0.01),
                                            ('vH', 'Hendaia', 'Añorga', ANO[0] - 0.008, ANO[1] - 0.006), ('vL', 'Lasarte-Oria', 'Añorga', ANO[0] + 0.009, ANO[1] + 0.007))]
LASARTE_LISTAS = {'euskotren': [{'operador': 'euskotren', 'linea': 'E1', 'nombre': 'Matiko (Bilbao)-Pasaia', 'grupo': 'euskotren', 'color': '#1747a6', 'destinos': ['Pasaia', 'Ermua']},
                                {'operador': 'euskotren', 'linea': 'T0', 'nombre': 'Añorga-Pasaia', 'grupo': 'euskotren', 'color': '#e30613', 'destinos': ['Pasaia', 'Añorga-Donostia']},
                                {**T1, 'destinos': ['Lasarte-Oria', 'Hendaia', 'Irun']}],
                  'dbus': [{'operador': 'dbus', 'linea': '28', 'nombre': 'Amara-Benta Berri', 'grupo': 'dbus', 'color': None, 'destinos': ['Amara', 'Benta Berri']}]}
APODO = {'es': 'Topo', 'eu': 'Topoa', 'en': 'Topo'}


def comprobar_lasarte(nav, base, cache, lengua, ancho=390, capturas=None, variantes=('cabecera', 'mitad', 'dbus'), prefijo='frontend-199-humo'):
    """#199, escenario «lasarte»: 1) con la hoja cerrada, una sola burbuja con los minutos y el destino del próximo tren («7 min → Irun»,
    sin «Hendaia»); 2) con la estación abierta, ninguna burbuja y los destinos de los halos están en la hoja; al cerrar, la burbuja vuelve;
    3) a mitad de línea (dos sentidos), abrir una parada quita la burbuja y el halo del otro; 4) la invariante en todo el escenario;
    5) Favoritos dice «→ Irun 7 min», como la burbuja; 6) en Líneas, «el topo» da la T1. También con una favorita de Dbus en su parada."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    for variante in variantes:
        v = LASARTE_VARIANTES[variante]
        donde = f'lasarte/{variante}'
        dbus = variante == 'dbus'
        vehiculos_dbus = [{'id': f'bus-{i}', 'viaje_id': fp['proximas'][0]['viaje'], 'linea': '28', 'lat': fp['parada']['lat'] - 0.004 * (i + 1), 'lon': fp['parada']['lon'] - 0.003,
                           'rumbo': 45, 'destino': fp['destino'], 'gps_utc': GPS, 'rastro': []} for i, fp in enumerate(v['favoritas'][0]['sentidos'])] if dbus else []
        salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': LASARTE_PARADAS}, '/api/plan/vehiculos': {'vehiculos': [] if dbus else LASARTE_TRENES},
                   '/api/datos': {**SALIDAS['/api/datos'], 'lineas': ['28'] if dbus else ['E5'], 'vehiculos': vehiculos_dbus or SALIDAS['/api/datos']['vehiculos']},
                   '/api/rutas': [{'linea': '28', 'nombre': 'Amara-Benta Berri', 'gps': True}] if dbus else SALIDAS['/api/rutas']}

        def api(route, *_, salidas=salidas, v=v):
            url = route.request.url
            ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            cuerpo = None
            if ruta == '/api/plan/favoritas':
                cuerpo = {'favoritas': v['favoritas']}
            elif ruta == '/api/plan/parada':
                pid = q.get('id', [''])[0]
                nombre = next((p[1] for p in LASARTE_PARADAS if p[0] == pid), 'Parada')
                cuerpo = {'nombre': nombre, 'municipio': next((p[2] for p in LASARTE_PARADAS if p[0] == pid), ''), 'operador': 'Euskotren', 'lineas': LASARTE_HOJAS.get(pid, [])}
            elif ruta == '/api/parada':
                pid = q.get('id', [''])[0]
                sent = next((s for s in v['favoritas'][0]['sentidos'] if s['parada']['id'] == f'dbus:{pid}'), None)
                cuerpo = {'id': pid, 'nombre': sent['parada']['nombre'] if sent else 'Parada', 'grupos': [] if not sent else
                          [{'linea': '28', 'destino': x['destino'], 'pasos': [{'minutos': x['minutos'], 'origen': 'gps'}]} for x in sent['proximas']]}
            elif ruta == '/api/plan/tramo':
                pid = q.get('parada', [''])[0]
                par = next((p for p in LASARTE_PARADAS if p[0] == pid), None)
                desde = [float(q['lat'][0]), float(q['lon'][0])] if 'lat' in q else [par[3] - 0.004, par[4] - 0.004] if par else [0, 0]
                cuerpo = {'puntos': [desde, [(desde[0] + par[3]) / 2, desde[1]], [par[3], par[4]]], 'aproximado': False} if par else None
            elif ruta == '/api/plan/lineas':
                cuerpo = {'lineas': LASARTE_LISTAS.get(q.get('grupo', [''])[0], [])}
            elif ruta in salidas:
                cuerpo = salidas[ruta]
            if cuerpo is None:
                fallos.append(f'{donde}: sin dato de prueba para {ruta}')
                route.fulfill(status=404, content_type='application/json', body='{}')
            else:
                route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

        ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=ancho < 900, has_touch=ancho < 900, locale=lengua,
                              geolocation={'latitude': v['yo'][0], 'longitude': v['yo'][1]}, permissions=['geolocation'])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, donde=donde: fallos.append(f'{donde}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        vigilar_invariante(pag, fallos, donde)
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"""if (!sessionStorage.getItem('humo.lasarte')) {{ sessionStorage.setItem('humo.lasarte', '1');
          localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');
          localStorage.setItem('plataforma.favoritas', {json.dumps(json.dumps([v['linea']]))});
          localStorage.setItem('plataforma.enMapa', JSON.stringify({{ t: Date.now(), claves: ['{v['linea']['clave']}'] }})); }}""")
        pag.goto(f'{base}/index.html', wait_until='load')
        pag.wait_for_function('window.__mapa', timeout=15000)
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        mias = lambda: pag.evaluate("[...document.querySelectorAll('.parada-mia .pm-fila')].map((e) => `${e.querySelector('b').textContent} ${e.querySelector('small').textContent}`)")
        etiquetas = lambda: pag.evaluate("[...document.querySelectorAll('.destino-bus')].filter((e) => e.checkVisibility()).map((e) => e.textContent.replace('→', '').trim())")
        hoja_abierta = "(() => { const h = document.querySelector('#hoja-parada'); return (h && !h.hidden && h.querySelector('.parada-card')) || document.querySelector('.leaflet-popup .parada-card'); })()"
        filas_hoja = lambda: pag.evaluate("[...document.querySelectorAll('#hoja-parada:not([hidden]) .llegadas li .dest, .leaflet-popup .llegadas li .dest')].map((e) => e.textContent.trim().split(/\\s*-\\s*/)[0])")
        try:
            pag.wait_for_selector('.parada-mia', timeout=8000)
            pag.wait_for_selector('.destino-bus', state='attached', timeout=8000)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: con la ubicación y la línea en el mapa no sale la burbuja de tu parada o el halo del vehículo que llega ({mias()})')
            ctx.close()
            continue
        pag.wait_for_timeout(600)
        b = mias()
        esperadas = {'cabecera': [('7', 'Irun', 'Hendaia')], 'mitad': [('4', 'Hendaia', None), ('6', 'Lasarte', None)], 'dbus': [('3', 'Amara', None), ('5', 'Benta', None)]}[variante]
        # 1) Hoja cerrada: una burbuja por sentido, con los minutos y el destino del próximo
        # (las burbujas salen en el DOM en el orden de los sentidos)
        if len(b) != len(esperadas) or any(not re.search(rf'(^|\D){m} min', t) or f'→ {d}' not in t or (no and no in t) for t, (m, d, no) in zip(b, esperadas)):
            fallos.append(f'{donde}: hoja cerrada: se esperaban {len(esperadas)} burbuja(s) {esperadas} y hay {b}')
        if capturas:
            pag.screenshot(path=f'{capturas}/{prefijo}-{variante}-{lengua}-{ancho}-cerrada.png')
        etq_antes = etiquetas()
        # 2) Abrir la parada desde su burbuja (el primer sentido)
        tocar(pag, '.pm-fila[data-k="0"]') if ancho < 900 else pag.click('.pm-fila[data-k="0"]')
        try:
            pag.wait_for_function(hoja_abierta, timeout=5000)
            pag.wait_for_timeout(400)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: tocar la burbuja no abre la ficha de su parada')
            ctx.close()
            continue
        filas = filas_hoja()
        etq = etiquetas()
        if mias():
            fallos.append(f'{donde}: con la ficha abierta sigue habiendo burbujas ({mias()})')
        if any(e not in filas for e in etq):
            fallos.append(f'{donde}: con la ficha abierta, un halo dice un destino que no está en la hoja (halos {etq}, hoja {filas})')
        if variante != 'cabecera' and len(etq) >= len(etq_antes):
            fallos.append(f'{donde}: al abrir la parada de un sentido debe irse el halo del otro (antes {etq_antes}, ahora {etq})')
        if variante == 'cabecera':
            sub = pag.evaluate("(document.querySelector('#hoja-parada:not([hidden]) .parada-card h3 .nombre') || document.querySelector('.leaflet-popup .parada-card h3 .nombre'))?.textContent || ''")
            if sub != f'Lasarte-Oria · Euskotren · {APODO[lengua]}':
                fallos.append(f'{donde}: la hoja de la estación debe decir «Lasarte-Oria · Euskotren · {APODO[lengua]}» y dice «{sub}»')
            if filas != ['Irun', 'Hendaia']:
                fallos.append(f'{donde}: la hoja debe dar Irun y Hendaia, por ese orden ({filas})')
        if capturas:
            pag.screenshot(path=f'{capturas}/{prefijo}-{variante}-{lengua}-{ancho}-abierta.png')
        # Al cerrar, la burbuja vuelve
        if ancho < 900:
            tocar(pag, '#hoja-parada-cerrar')
        else:
            pag.keyboard.press('Escape')
        try:
            pag.wait_for_function(f"document.querySelectorAll('.parada-mia').length === {len(esperadas)}", timeout=4000)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: al cerrar la ficha no vuelven las burbujas ({mias()})')
        # 5) Favoritos dice lo mismo que la burbuja: «→ Irun» con los 7 min, nunca «→ Hendaia 7 min» (el probador, 12/12/2026)
        if variante == 'cabecera' and ancho < 900:
            tocar(pag, '.pestana-app[data-vista="favoritos"]')
            try:
                pag.wait_for_selector('.tl-sentido b', timeout=5000)
                pag.wait_for_function("!document.querySelector('.tl-sentido b')?.textContent.includes('…')", timeout=3000)
            except PlaywrightTimeout:
                pass
            tarjeta = pag.evaluate("[...document.querySelectorAll('.tl-sentido')].map((e) => e.textContent.replace(/\\s+/g, ' ').trim())")
            if len(tarjeta) != 1 or '→ Irun' not in tarjeta[0] or not re.search(r'(^|\D)7 min', tarjeta[0]) or 'Hendaia' in tarjeta[0]:
                fallos.append(f'{donde}: Favoritos debe decir «→ Irun 7 min», como la burbuja ({tarjeta})')
            if capturas:
                pag.screenshot(path=f'{capturas}/{prefijo}-favoritos-{lengua}-{ancho}.png')
        # 6) Líneas: «el topo» da la T1
        if variante == 'cabecera' and ancho < 900:
            tocar(pag, '.pestana-app[data-vista="lineas"]')
            pag.wait_for_selector('#vl-buscador', timeout=5000)
            pag.fill('#vl-buscador', 'el topo')
            pag.wait_for_timeout(300)
            res = pag.evaluate("[...document.querySelectorAll('#vl-cuerpo .vl-linea')].map((b) => [b.dataset.linea, b.querySelector('small')?.textContent || ''])")
            if not res or {r[0] for r in res} != {'T1'} or res[-1][1] != f'Euskotren · {APODO[lengua]}':     # en «Tus líneas» y en los resultados
                fallos.append(f'{donde}: en Líneas, «el topo» debe dar solo la T1 con «Euskotren · {APODO[lengua]}» ({res})')
            if capturas:
                pag.screenshot(path=f'{capturas}/{prefijo}-lineas-el-topo-{lengua}-{ancho}.png')
        ctx.close()
    print(f'lasarte ({lengua}, {ancho} px): {len(fallos)} fallos', flush=True)
    return fallos



# «Cerca de ti» en la ficha de una línea con nombres largos de la red (el revisor, 12/12/2026): a 360 px, con «Rotonda En Jaizubia (irun)»
# (Irunbus L2), «Donostia/San Sebastián» o «Illunbe Centenario» de destino y una parada larga, el «→ destino» de una salida dejaba el título
# en 0–41 px y los tiempos se salían de la tarjeta. Ahora el título conserva al menos el 40 % de la fila y nada se solapa ni se sale
LARGOS_PARADA = {'id': 'euskotren:LAS1', 'nombre': 'Mikeletegi-Miramon Ikerketa Parkea', 'lat': LAS[0], 'lon': LAS[1], 'distancia_m': 153}
LARGOS_FAVORITAS = [{**T1, 'sentidos': [
    {'destino': 'Donostia/San Sebastián', 'destinos': ['Donostia/San Sebastián', 'Rotonda En Jaizubia (irun)'], 'parada': LARGOS_PARADA,
     'proximas': [pas(8, 'v1', 'Donostia/San Sebastián'), pas(22, 'v2', 'Rotonda En Jaizubia (irun)')]},
    {'destino': 'Illunbe Centenario', 'destinos': ['Illunbe Centenario', 'Donostia/San Sebastián'], 'parada': {**LARGOS_PARADA, 'id': 'euskotren:LAS2', 'distancia_m': 1530},
     'proximas': [pas(3, 'v3', 'Illunbe Centenario', retraso_s=300), pas(15, 'v4', 'Donostia/San Sebastián'), pas(41, 'v5', 'Illunbe Centenario')]},
    {'destino': 'Lasarte-Oria', 'destinos': ['Lasarte-Oria'], 'parada': {**LARGOS_PARADA, 'id': 'euskotren:ANO1', 'nombre': 'Añorga', 'distancia_m': 640},
     'proximas': [pas(5, 'v6', 'Lasarte-Oria'), pas(35, 'v7', 'Lasarte-Oria')]}]}]
LARGOS_FICHA = {**T1, 'operador_nombre': 'Euskotren', 'sentidos': [{'destino': 'Hendaia', 'trazado': [list(LAS), list(ANO)],
                'paradas': [{'id': 'euskotren:LAS1', 'nombre': 'Lasarte-Oria', 'lat': LAS[0], 'lon': LAS[1], 'proximas': []},
                            {'id': 'euskotren:ANO1', 'nombre': 'Añorga', 'lat': ANO[0], 'lon': ANO[1], 'proximas': []}]}]}
JS_CERCA_LARGOS = """() => [...document.querySelectorAll('.vl-cerca li')].map((li) => {
  const L = li.getBoundingClientRect(), t = li.querySelector('.vl-texto').getBoundingClientRect(), p = li.querySelector('.vl-proximas').getBoundingClientRect();
  const fuera = [...li.querySelectorAll('*')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.left < L.left - 1 || r.right > L.right + 1); })
    .map((e) => e.textContent.trim().slice(0, 30));
  const solapa = t.right > p.left + 1 && t.left < p.right - 1 && t.bottom > p.top + 1 && t.top < p.bottom - 1;
  return { texto: li.textContent.replace(/\\s+/g, ' ').trim(), titulo: t.width, fila: L.width, solapa, fuera,
           tarjeta: li.closest('ul').scrollWidth > li.closest('ul').clientWidth + 1 };
})"""


# ==== #349 Cerca en reposo (frontend-cerca)
# A 360×640, con la letra normal y la grande: el reposo deja ver enteros el nombre de la primera parada y su primera salida (dentro de la hoja,
# sobre la barra de pestañas) sin pasar de media pantalla; no quedan los textos retirados ni una etiqueta sobre el campo; nada se corta ni
# sale por el lado (la ★ asoma a propósito: su toque es de 44 px); el operador va para el lector y el icono lleva su letra; el asa da los tres pasos y lo dice; con «menos movimiento», sin animar
RETIRADOS_349 = re.compile(r'Ocultar lista|Ver lista|Toca para ver lo que falta|Zerrenda (itxi|ikusi)|Ukitu bakoitzean|Hide list|Show list|'
                           r'Tap to see what|a menos de 1\s?km|1\s?km baino gutxiago|within 1\s?km', re.I)
JS_REPOSO_349 = """() => {
  const r = (e) => e && e.getBoundingClientRect(), h = r(document.querySelector('#hoja-buses')), cuerpo = r(document.querySelector('#hoja-cuerpo'));
  const barra = r(document.querySelector('.barra-pestanas')), vh = visualViewport.height;
  const nombre = r(document.querySelector('#cerca-lista .cerca-tarjeta .cerca-nombre')), fila = r(document.querySelector('#cerca-salidas-0 > li'));
  const arriba = Math.max(h.top, cuerpo.top), abajo = Math.min(h.bottom, cuerpo.bottom, barra && barra.height ? barra.top : vh, vh);
  const dentro = (x) => !!x && x.height > 0 && x.top >= arriba - 0.5 && x.bottom <= abajo + 0.5;
  const panel = document.querySelector('#panel-cerca'), etq = document.querySelector('label[for="adv-hasta"]');
  const cortes = [...panel.querySelectorAll('.cerca-nombre > span, .cerca-dist, .salida-fila, .salida-fila > span')].filter((e) => e.checkVisibility() && !e.classList.contains('sr') && e.scrollWidth > e.clientWidth + 1).map((e) => e.className + ': ' + e.textContent.trim().slice(0, 40));
  const tarjeta = document.querySelector('#cerca-lista .cerca-tarjeta');
  return { pos: document.querySelector('#hoja-buses').dataset.pos, alto: h.height, vh, nombre: dentro(nombre), fila: dentro(fila),
    medidas: [nombre && [nombre.top, nombre.bottom], fila && [fila.top, fila.bottom], arriba, abajo].map((x) => JSON.stringify(x)).join(' '),
    texto: panel.innerText + ' ' + document.querySelector('.hoja-asa').innerText, cortes, ancho: document.documentElement.scrollWidth > innerWidth + 1,
    etiqueta: etq ? r(etq).width > 2 : null, placeholder: document.querySelector('#adv-hasta').placeholder, quiere: t('A dónde'),
    operador: tarjeta ? [...tarjeta.querySelectorAll('.sr')].map((e) => e.textContent).join('|') : '', letra: tarjeta?.querySelector('.icono-parada')?.dataset.letra || '',
    lista: document.querySelector('#cerca-lista').getAttribute('aria-label') || '', nota: document.querySelector('#cerca-nota').checkVisibility() && document.querySelector('#cerca-nota').getBoundingClientRect().width > 2,
    transicion: getComputedStyle(document.querySelector('#hoja-buses')).transitionDuration };
}"""


def comprobar_cerca_reposo(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta in SALIDAS:
            return route.fulfill(status=200, content_type='application/json', body=json.dumps(SALIDAS[ruta]))
        route.fulfill(status=404, content_type='application/json', body='{}')

    for grande in (False, True):
        donde = f'Cerca en reposo ({lengua}, 360×640{", letra grande" if grande else ""})'
        ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce' if grande else 'no-preference',
                              geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
          localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.textoGrande', '{"si" if grande else "no"}');""")
        pag.goto(f'{base}/index.html', wait_until='load')
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_selector('#cerca-salidas-0 li.salida', timeout=8000)
            pag.wait_for_timeout(500)
            m = pag.evaluate(JS_REPOSO_349)
            if capturas:
                pag.screenshot(path=f'{capturas}/frontend-349-reposo-{lengua}{"-grande" if grande else ""}.png')
            if m['pos'] != 'reposo':
                fallos.append(f'{donde}: al abrir Cerca la hoja debe quedar en reposo y está en «{m["pos"]}»')
            if not (m['nombre'] and m['fila']):
                fallos.append(f'{donde}: el nombre de la primera parada ({m["nombre"]}) y su primera salida ({m["fila"]}) deben verse enteros ({m["medidas"]})')
            if m['alto'] > max(256, m['vh'] * 0.5) + 1:
                fallos.append(f'{donde}: el reposo mide {m["alto"]:.0f} px: pasa de media pantalla ({m["vh"]:.0f} px)')
            if RETIRADOS_349.search(m['texto']):
                fallos.append(f'{donde}: queda un texto retirado: «{RETIRADOS_349.search(m["texto"]).group(0)}»')
            if m['etiqueta'] or m['placeholder'] != m['quiere']:
                fallos.append(f'{donde}: el campo sin etiqueta encima y con «{m["quiere"]}» dentro (etiqueta visible {m["etiqueta"]}, dentro «{m["placeholder"]}»)')
            if m['cortes'] or m['ancho']:
                fallos.append(f'{donde}: algo se corta o se sale por el lado: {m["cortes"]} (página más ancha: {m["ancho"]})')
            if not m['letra'] or not re.search(r'Dbus|Lurraldebus|Euskotren|Renfe|Urban|Hiri', m['operador']):
                fallos.append(f'{donde}: la primera parada debe llevar la letra del operador en el icono («{m["letra"]}») y su nombre para el lector («{m["operador"]}»)')
            if not m['lista'] or m['nota']:
                fallos.append(f'{donde}: la lista se llama por el título («{m["lista"]}») y la nota de tu ubicación no se ve ({m["nota"]})')
            if grande and m['transicion'] not in ('0s', ''):
                fallos.append(f'{donde}: con «menos movimiento» la hoja no se anima (transición {m["transicion"]})')
            pasos = []
            for _ in range(3):
                tocar(pag, '#hoja-asa')
                pag.wait_for_timeout(300)
                if not pasos:            # entera: ⌖ y la «i» de los créditos siguen a la vista y libres
                    fallos += [f'{donde}: {x}' for x in credito_libre(pag, 'hoja entera')]
                pasos.append(pag.evaluate("[document.querySelector('#hoja-buses').dataset.pos, document.querySelector('#hoja-asa').getAttribute('aria-expanded'), "
                                          "document.querySelector('#hoja-accion').textContent.trim()]"))
            quiere = [[pos, exp, pag.evaluate(f"t('{acc}')")] for pos, exp, acc in (('entera', 'true', 'Recoger la lista'), ('barra', 'false', 'Mostrar la lista'), ('reposo', 'true', 'Ampliar la lista'))]
            if pasos != quiere:
                fallos.append(f'{donde}: el asa debe dar los pasos {quiere} y da {pasos}')
            alto = pag.evaluate("document.querySelector('#hoja-asa').getBoundingClientRect().height")
            if alto < 44:
                fallos.append(f'{donde}: el asa mide {alto:.0f} px de alto (al menos 44)')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: Cerca no llega a pintar su lista: {e}')
        ctx.close()
        print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos
# ==== fin #349


# ==== #349 C «de dónde a dónde» (frontend-cerca)
# De principio a fin, a 360×640, en tres casos: el permiso sin dar (al tocar ⌖ se deniega), la posición imprecisa (±5 km) y el
# permiso denegado para siempre (nadie pregunta: ni al arrancar ni sin tocar nada). En los tres: la fila o «Afinar» abre Origen con el foco; al
# escribir «Gros» y elegirlo, Cerca es «Cerca de Gros» y sigue así al recargar. El campo abre el panel (lista oculta e inert), Escape devuelve el
# foco; los destinos recientes (48 px, «Borrar recientes») no viajan en ninguna petición; sin conexión, Origen ofrece lo del móvil; sin animación
DDAD_GROS = [{'valor': 'B1', 'id': 'B1', 'nombre': 'Gros', 'municipio': 'Donostia', 'tipo': 'barrio', 'lat': 43.32456, 'lon': -1.97349}]
DDAD_SEIS = [{**DDAD_GROS[0], 'valor': f'A{i}', 'id': f'A{i}', 'nombre': f'Amara {i}'} for i in range(6)]
DDAD_RECIENTE = {'valor': 'Q9', 'nombre': 'Zuloagatarren plaza', 'lat': 43.3101, 'lon': -1.9802}
JS_DDAD = """() => { const $ = (s) => document.querySelector(s);
  return { abierto: $('#panel-cerca').classList.contains('od-abierto'), foco: document.activeElement?.id || '', origen: $('#adv-desde').value,
    listaOculta: !$('#cerca-lista').checkVisibility() && $('#cerca-lista').inert, marcas: document.querySelectorAll('.cerca-marca').length,
    recientes: [...document.querySelectorAll('#adv-recientes .adv-reciente')].map((b) => [b.textContent, Math.round(b.getBoundingClientRect().height)]),
    borrar: $('#adv-borrar-recientes').checkVisibility(), dinos: !!$('#cerca-dinos'), donde: $('#adv-desde').value,
    tarjetas: document.querySelectorAll('#cerca-lista .cerca-tarjeta').length, nota: $('#cerca-nota').textContent, sug: $('#adv-sug-desde').innerText,
    animan: [...document.querySelectorAll('#panel-cerca *, #hoja-buses')].filter((e) => { const c = getComputedStyle(e); return parseFloat(c.transitionDuration) > 0 || c.animationName !== 'none'; }).map((e) => e.id || e.className).slice(0, 5) }; }"""


def comprobar_de_donde_a_donde(nav, base, cache, lengua, caso, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, urls, geo = [], [], {'llamadas': 0}
    donde = f'de dónde a dónde ({lengua}, {caso})'

    def api(route, *_):
        urls.append(route.request.url)
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query).get('q', [''])[0]
        cuerpo = ({'lugares': DDAD_GROS if q.lower().startswith('gr') else DDAD_SEIS} if ruta == '/api/plan/lugares' else SALIDAS.get(ruta))
        if cuerpo is None:
            return route.fulfill(status=404, content_type='application/json', body='{}')
        route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    imprecisa = caso == 'imprecisa'
    ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 5000} if imprecisa else None,
                          permissions=['geolocation'] if imprecisa else [])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    espia = "const g = navigator.geolocation; ['watchPosition', 'getCurrentPosition'].forEach((f) => { const o = g[f].bind(g); g[f] = (...a) => { window.__geo = (window.__geo || 0) + 1; return o(...a); }; });"
    siempre = ("navigator.permissions.query = async () => ({ state: 'denied', addEventListener() {} });" if caso == 'siempre'
               else "Object.defineProperty(Navigator.prototype, 'permissions', { get: () => undefined, configurable: true });" if caso == 'sinapi' else '')
    pag.add_init_script(f"""{espia} {siempre} if (!sessionStorage.getItem('humo.ddad')) {{ sessionStorage.setItem('humo.ddad', '1');
      localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');
      localStorage.setItem('plataforma.destinos', {json.dumps(json.dumps([DDAD_RECIENTE]))}); }}""")
    ev = pag.evaluate
    foto = lambda nombre: capturas and pag.screenshot(path=f'{capturas}/frontend-349c-{lengua}-{caso}-{nombre}.png')
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        # 1) Lo que da el control para elegir: el campo «Desde dónde» (#391: sin «Dinos dónde estás») o, con ±5 km, «Afinar»
        boton = '#cerca-afinar' if imprecisa else '#adv-desde'
        pag.wait_for_selector(boton, state='visible', timeout=8000)
        foto('1-reposo')
        if caso != 'imprecisa' and ev('window.__geo || 0'):
            fallos.append(f'{donde}: al arrancar sin el permiso concedido no se pide la ubicación ({ev("window.__geo")} peticiones)')
        if caso == 'siempre' and PERMISO[lengua] not in ev("document.querySelector('#cerca-nota').textContent"):
            fallos.append(f'{donde}: con el permiso denegado, la nota lo dice («{ev("document.querySelector(`#cerca-nota`).textContent")}»)')
        tocar(pag, boton)
        m = ev(JS_DDAD)
        if not m['abierto'] or m['foco'] != 'adv-desde' or not m['listaOculta'] or m['marcas']:
            fallos.append(f'{donde}: {boton} abre Origen con el foco, la lista oculta e inert y sin marcas ({m})')
        if imprecisa and m['origen'] != ev("t('Ubicación aproximada')"):
            fallos.append(f'{donde}: con ±5 km Origen dice la zona aproximada («{m["origen"]}»)')
        if m['animan']:
            fallos.append(f'{donde}: con «menos movimiento» algo se anima: {m["animan"]}')
        if caso in ('denegada', 'sinapi'):   # ⌖ pregunta (#386: ya sin «Usar mi ubicación» entre los campos); el navegador dice que no: la nota y Origen vacío
            tocar(pag, '#btn-ubicacion')
            pag.wait_for_function("window.estado.ubicacion === 'denegada'", timeout=5000)
            if ev("document.querySelector('#adv-desde').value"):
                fallos.append(f'{donde}: tras denegar, Origen sigue vacío')
            # #368 (2 y 6): la nota de ⌖, sin el aviso breve viejo; al cerrarla, el foco vuelve a ⌖; otro toque, otra vez los pasos sin volver a
            # preguntar (también sin API de permisos: el «no» cuenta como denegado)
            try:
                pag.wait_for_selector('#nota-ubicacion', state='visible', timeout=3000)
            except PlaywrightTimeout:
                fallos.append(f'{donde}: ⌖ denegado no abre la nota con los pasos («{ev("document.querySelector(`#aviso-breve`).textContent")}»)')
            else:
                if ev("!document.querySelector('#aviso-breve').hidden && document.querySelector('#aviso-breve').textContent.includes('centrar')"):
                    fallos.append(f'{donde}: sigue el aviso breve viejo junto a la nota')
                pag.click('#nota-ubicacion-cerrar')
                if ev("document.activeElement?.id") != 'btn-ubicacion':
                    fallos.append(f'{donde}: al cerrar la nota, el foco vuelve a ⌖ ({ev("document.activeElement?.id")})')
                pedidas = ev('window.__geo || 0')
                tocar(pag, '#btn-ubicacion')
                pag.wait_for_timeout(400)
                if not ev("!document.querySelector('#nota-ubicacion').hidden") or ev('window.__geo || 0') != pedidas:
                    fallos.append(f'{donde}: otro toque denegado: los pasos, sin volver a preguntar ({pedidas} → {ev("window.__geo || 0")})')
                foto('1b-nota-pasos')
                pag.click('#nota-ubicacion-cerrar')
            tocar(pag, '#adv-desde')
        # 2) Sin conexión, Origen ofrece lo que hay en el móvil y dice que no puede buscar
        ctx.set_offline(True)
        pag.fill('#adv-desde', 'gr')
        pag.wait_for_timeout(500)
        m = ev(JS_DDAD)
        if DDAD_RECIENTE['nombre'] not in m['sug'] or not ev("document.querySelector('#adv-sug-desde .lugar-vacio')?.textContent === t('Sin conexión no se puede buscar. Elige uno de estos.')"):
            fallos.append(f'{donde}: sin conexión, Origen ofrece los recientes y dice que no puede buscar («{m["sug"]}»)')
        tocar(pag, '#adv-hasta')                     # también sin conexión, una sola lista
        pag.wait_for_timeout(300)
        if ev("document.querySelector('#adv-sug-desde').checkVisibility()"):
            fallos.append(f'{donde}: sin conexión, al pasar a Destino siguen abiertas las sugerencias de Origen')
        ctx.set_offline(False)
        # 3) Escribir «Gros» sin elegir y pasar a Destino: solo una lista (la del campo activo) y «Gros» se queda en Origen (probador de #361).
        # Al volver a Origen vuelven sus sugerencias; se elige y el foco pasa a Destino, con los recientes (44 px) y «Borrar recientes»
        pag.fill('#adv-desde', '')
        pag.fill('#adv-desde', 'Gros')
        pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
        tocar(pag, '#adv-hasta')
        pag.wait_for_timeout(300)
        if ev("document.querySelector('#adv-sug-desde').checkVisibility() || document.querySelector('#adv-desde').value !== 'Gros'"):
            fallos.append(f'{donde}: al pasar a Destino se cierran las sugerencias de Origen y «Gros» sigue escrito')
        tocar(pag, '#adv-desde')
        pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-desde .lugar-sug')
        pag.wait_for_function("document.activeElement && document.activeElement.id === 'adv-hasta'", timeout=3000)
        m = ev(JS_DDAD)
        foto('2-panel')
        if m['origen'] != 'Gros · Donostia' or m['recientes'] != [[DDAD_RECIENTE['nombre'], 44]] or not m['borrar']:
            fallos.append(f'{donde}: tras elegir Gros, Origen lo dice y bajo Destino salen los recientes de 44 px con «Borrar recientes» ({m})')
        # 4) Escape: se cierra, el foco al campo, y la lista es la de Gros; «Desde dónde» lo dice
        pag.keyboard.press('Escape')
        pag.wait_for_timeout(300)
        m = ev(JS_DDAD)
        if m['abierto'] or m['foco'] != 'adv-hasta' or not m['tarjetas'] or 'Gros' not in m['donde'] or m['dinos']:
            fallos.append(f'{donde}: Escape cierra, el foco vuelve al campo y «Desde dónde» dice Gros ({m})')
        foto('3-gros')
        # 5) Al recargar sigue Gros
        pag.reload(wait_until='load')
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=8000)
        m = ev(JS_DDAD)
        if 'Gros' not in m['donde']:
            fallos.append(f'{donde}: al recargar se pierde Gros ({m})')
        # 5b) Vuelta 4 y 5 de #361: con Gros de origen, escribir «Amara» en Origen sin elegir (y tocar ⌖) y elegir el destino: el viaje NO sale de Gros (ninguna
        # petición con su `desde`); «Elige desde dónde sales.», «Amara» sigue escrito y el foco vuelve a Origen con sus sugerencias
        tocar(pag, '#adv-hasta')
        tocar(pag, '#adv-desde')
        pag.fill('#adv-desde', 'Amara')
        pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
        # Vuelta 5 (revisor): ⌖ entre medias. Sin una ubicación nueva no suelta lo escrito (con ±5 km tampoco: Gros sigue mandando)
        tocar(pag, '#btn-ubicacion')
        pag.wait_for_timeout(800)
        if ev("!!document.querySelector('#nota-ubicacion') && !document.querySelector('#nota-ubicacion').hidden"):
            pag.click('#nota-ubicacion-cerrar')
            pag.wait_for_timeout(300)
        tocar(pag, '#adv-hasta')
        pag.fill('#adv-hasta', 'Gros')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        n_antes = len(urls)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_timeout(800)
        viejo = f"desde={DDAD_GROS[0]['lat']:.4f}%2C{DDAD_GROS[0]['lon']:.4f}"
        planes = [u for u in urls[n_antes:] if '/api/plan/planificar' in u]
        estado_od = ev("({ nota: document.querySelector('#adv-nota').textContent, origen: document.querySelector('#adv-desde').value, foco: document.activeElement?.id })")
        if any(viejo in u for u in planes) or planes:
            fallos.append(f'{donde}: con «Amara» escrito sin elegir, el viaje sale del origen anterior ({planes})')
        if estado_od != {'nota': ev("t('Elige desde dónde sales.')"), 'origen': 'Amara', 'foco': 'adv-desde'}:
            fallos.append(f'{donde}: con «Amara» escrito sin elegir, pide elegir el origen y no borra lo escrito ({estado_od})')
        foto('5b-origen-sin-elegir')
        tocar(pag, '#adv-borrar')
        # 6) «Borrar recientes» y el historial no viaja en ninguna petición
        tocar(pag, '#adv-hasta')
        pag.wait_for_selector('#adv-borrar-recientes', state='visible', timeout=3000)
        tocar(pag, '#adv-borrar-recientes')
        if ev(JS_DDAD)['recientes'] or ev("localStorage.getItem('plataforma.destinos')"):
            fallos.append(f'{donde}: «Borrar recientes» no los borra')
        pag.fill('#adv-hasta', 'Amara')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug >> nth=5', timeout=5000)
        pag.wait_for_timeout(300)
        abajo = ev("[document.querySelector('#adv-sug-hasta li:last-child').getBoundingClientRect().bottom, document.querySelector('.barra-pestanas').getBoundingClientRect().top, document.querySelector('#adv-hasta').getBoundingClientRect().top, document.querySelector('#hoja-cuerpo').getBoundingClientRect().top]")
        if abajo[0] > abajo[1] + 1 or abajo[2] < abajo[3]:
            fallos.append(f'{donde}: las sugerencias de Destino, enteras sobre la barra de pestañas y con el campo a la vista ({abajo})')
        foto('5-sugerencias')
        pag.fill('#adv-hasta', '')
        clave = DDAD_RECIENTE['nombre'].split()[0]
        if any(clave in urllib.parse.unquote(u) or 'Q9' in u for u in urls):
            fallos.append(f'{donde}: un destino reciente ha viajado en una petición')
        # 7) «Elegir en el mapa» (fila de Origen, la chincheta de #355): tocar el mapa y «Confirmar» es el origen; el foco vuelve a Destino
        if caso == 'siempre':
            pag.focus('#adv-desde')
            tocar(pag, '#adv-mapa')
            pag.wait_for_selector('#chincheta-barra', state='visible', timeout=3000)
            pag.wait_for_timeout(300)
            antes = ev("({ texto: document.querySelector('#chincheta-texto').textContent, pin: !!document.querySelector('.chincheta-centro'), apagado: document.querySelector('#chincheta-confirmar').getAttribute('aria-disabled') })")
            if not antes['pin'] or not antes['texto'] or antes['apagado'] != 'false':
                fallos.append(f'{donde}: «Elegir en el mapa» abre con la chincheta ya en el centro, su nombre y el botón activo (#386) ({antes})')
            foto('4-instruccion')
            caja = ev("(() => { const r = document.querySelector('#mapa').getBoundingClientRect(), b = document.querySelector('#chincheta-barra').getBoundingClientRect(); return { x: r.left + r.width / 2, y: Math.max(r.top + 120, Math.min(r.top + r.height / 2, b.top - 120)) }; })()")
            pag.touchscreen.tap(caja['x'], caja['y'])
            pag.wait_for_timeout(400)
            tras = ev("({ texto: document.querySelector('#chincheta-texto').textContent, apagado: document.querySelector('#chincheta-confirmar').getAttribute('aria-disabled') })")
            if not tras['texto'] or tras['apagado'] == 'true':
                fallos.append(f'{donde}: tras el toque, la barra nombra el sitio y «Confirmar» vale ({tras})')
            pag.click('#chincheta-confirmar')
            pag.wait_for_timeout(400)
            m = ev(JS_DDAD)
            if not m['abierto'] or m['foco'] != 'adv-hasta' or not (m['origen'] == ev("t('Punto del mapa')") or m['origen'].startswith(ev("t('Junto a {parada}', { parada: '' })").strip() or '§')):
                fallos.append(f'{donde}: tras «Confirmar», Origen es el punto del mapa y el foco vuelve a Destino ({m})')
            foto('6-chincheta')
            pag.keyboard.press('Escape')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se llega al final: {e}')
        foto('error')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos
# ==== fin #349 C


def comprobar_cerca_largos(nav, base, cache, lengua, ancho=360, capturas=None, prefijo='frontend-199-largos'):
    """«Cerca de ti» de la ficha de una línea con nombres largos: sin solapes entre título y tiempos, el título con al menos el 40 % de la
    fila (de largo, sin partirse letra a letra) y nada fuera de la tarjeta."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'cerca de ti con nombres largos ({lengua}, {ancho} px)'
    salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': LASARTE_PARADAS}, '/api/plan/vehiculos': {'vehiculos': []}}

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        cuerpo = ({'favoritas': LARGOS_FAVORITAS} if ruta == '/api/plan/favoritas' else LARGOS_FICHA if ruta == '/api/plan/linea'
                  else {'lineas': LASARTE_LISTAS.get(q.get('grupo', [''])[0], [])} if ruta == '/api/plan/lineas' else salidas.get(ruta))
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    movil = ancho < 900
    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                          geolocation={'latitude': LAS[0] + 0.0008, 'longitude': LAS[1] - 0.001}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""if (!sessionStorage.getItem('humo.largos')) {{ sessionStorage.setItem('humo.largos', '1');
      localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]'); }}""")
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        tocar(pag, '.pestana-app[data-vista="lineas"]') if movil else pag.click('.pestana-app[data-vista="lineas"]')
        pag.wait_for_selector('.vl-linea[data-linea="T1"]', timeout=5000)
        pag.click('.vl-linea[data-linea="T1"]')
        pag.wait_for_selector('.vl-cerca li', timeout=5000)
        pag.wait_for_timeout(200)
        filas = pag.evaluate(JS_CERCA_LARGOS)
        if len(filas) != 3:
            fallos.append(f'{donde}: se esperaban 3 filas en «Cerca de ti» y hay {len(filas)}')
        for f in filas:
            if f['solapa']:
                fallos.append(f'{donde}: el título y los tiempos se pisan en «{f["texto"]}»')
            if f['titulo'] < 0.4 * f['fila']:
                fallos.append(f'{donde}: el título se queda en {f["titulo"]:.0f} de {f["fila"]:.0f} px en «{f["texto"]}»')
            if f['fuera'] or f['tarjeta']:
                fallos.append(f'{donde}: se sale de la tarjeta {f["fuera"]} en «{f["texto"]}»')
        if filas and ('Rotonda En Jaizubia (irun)' not in filas[0]['texto'] or filas[2]['texto'].count('→') != 1):
            fallos.append(f'{donde}: cada salida con su destino, entero, y sin repetirlo si es el del título ({[f["texto"] for f in filas]})')
        if capturas:
            pag.locator('.vl-cerca').scroll_into_view_if_needed()
            pag.screenshot(path=f'{capturas}/{prefijo}-{lengua}-{ancho}.png')
    except PlaywrightTimeout:
        fallos.append(f'{donde}: la ficha de la T1 no abre su «Cerca de ti»')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #208: «Cerca de ti» de la ficha de una línea sigue viva. Con la T1 en el mapa y su burbuja a la vista, la ficha abierta, el foco en la
# estrella y «Todas las paradas» desplegado, el servidor pasa de «6 min · 13 min» a «2 min · 9 min»; tras el refresco de 30 s, la burbuja
# y la lista dicen lo mismo, sin repintar la ficha entera (sin parpadeo, foco y desplegable en su sitio). Sin la línea en el mapa (sin
# burbuja), la ficha se refresca sola igual. Antes, «Cerca de ti» se quedaba en lo que dio al abrirla
def vivo_favoritas(m1, m2):
    return [{**T1, 'sentidos': [{'destino': 'Hendaia', 'destinos': ['Hendaia'], 'parada': {'id': 'euskotren:LAS1', 'nombre': 'Lasarte-Oria', 'lat': LAS[0], 'lon': LAS[1], 'distancia_m': 130},
                                 'proximas': [pas(m1, f'v{m1}', 'Hendaia'), pas(m2, f'v{m2}', 'Hendaia')]}]}]


# #140: lo que dice la nota de fallo en cada lengua (la primera frase); y #282: el tope para que salga la bienvenida con la API colgada
TEXTOS_FALLO = {'es': ('Sin conexión', 'Servidor ocupado, prueba en 30\u00a0s', 'El servidor no responde', 'Datos de hace'),
                'eu': ('Konexiorik gabe', 'Zerbitzaria lanpetuta, saiatu 30\u00a0s barru', 'Zerbitzariak ez du erantzuten', 'datuak'),
                'en': ('No connection', 'Server busy, try again in 30\u00a0s', 'The server is not responding', 'Data from')}
BIENVENIDA_MAX_MS = 2500


def _contexto_carga(nav, base, cache, lengua, ancho, api, geo=True):
    movil = ancho < 900
    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if geo else None, permissions=['geolocation'] if geo else [])
    pag = ctx.new_page()
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    return ctx, pag


def comprobar_bienvenida_pronto(nav, base, cache, lengua, ancho=390, con_ubicacion=False, capturas=None):
    """#282: la bienvenida sale al arrancar, sin esperar a ninguna respuesta de /api/* (antes, tras cuatro peticiones en fila: 7–8 s).
    Se retienen todas las peticiones a la API y se mide cuándo aparece desde el inicio de la navegación."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, retenidas = [], []
    donde = f'bienvenida pronto ({lengua}, {ancho} px, {"con" if con_ubicacion else "sin"} ubicación)'
    ctx, pag = _contexto_carga(nav, base, cache, lengua, ancho, lambda r, *_: retenidas.append(r), geo=con_ubicacion)
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.goto(f'{base}/index.html', wait_until='commit')
    try:
        pag.wait_for_selector('#bienvenida:not([hidden])', timeout=BIENVENIDA_MAX_MS * 4)
        ms = pag.evaluate("Math.round(performance.now())")
        print(f'{donde}: la bienvenida sale a los {ms} ms, con {len(retenidas)} peticiones a la API retenidas y ninguna contestada')
        if ms > BIENVENIDA_MAX_MS:
            fallos.append(f'{donde}: la bienvenida tarda {ms} ms (tope {BIENVENIDA_MAX_MS})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-bienvenida-{lengua}-{ancho}.png')
    except PlaywrightTimeout:
        fallos.append(f'{donde}: con la API sin contestar, la bienvenida no sale (espera a los datos)')
    for r in retenidas:
        try:
            r.abort()
        except Exception:     # la página ya se cerró: nada que soltar
            pass
    ctx.close()
    return fallos


def comprobar_estados_carga(nav, base, cache, lengua, ancho=390, capturas=None):
    """#140: Cerca y Líneas mientras cargan y cuando falla la API. Cerca: sin conexión la lista de antes se queda con su edad y la nota
    con «Reintentar» (sin robar el foco, 44 px); un 429 con Retry-After desactiva «Reintentar» y frena el refresco solo; al volver, la nota se va.
    Líneas: esqueleto con aria-busy mientras carga y, si el servidor falla, la nota."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    from zoneinfo import ZoneInfo
    fallos, estado = [], {'parada': 'ok', 'pedidas': 0, 'lineas': 'retener', 'retenidas': []}
    sin_red, ocupado, servidor, edad = TEXTOS_FALLO[lengua]
    donde = f'estados de carga ({lengua}, {ancho} px)'
    salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': SALIDAS['/api/plan/paradas']['paradas'][:4]}}

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta == '/api/plan/parada':
            estado['pedidas'] += 1
            if estado['parada'] == 'red':
                return route.abort('internetdisconnected')
            if estado['parada'] == '429':
                return route.fulfill(status=429, content_type='application/json', headers={'Retry-After': '30'}, body='{}')
        if ruta == '/api/plan/lineas' and estado['lineas'] == 'retener':
            return estado['retenidas'].append(route)
        if ruta == '/api/plan/lineas' and estado['lineas'] == '503':
            return route.fulfill(status=503, content_type='application/json', body='{}')
        if ruta in salidas:
            return route.fulfill(status=200, content_type='application/json', body=json.dumps(salidas[ruta]))
        route.fulfill(status=404, content_type='application/json', body='{}')

    ctx, pag = _contexto_carga(nav, base, cache, lengua, ancho, api)
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    pag.clock.install(time=datetime(hoy.year, hoy.month, hoy.day, 10, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    nota = lambda: pag.evaluate("""() => { const b = document.querySelector('#cerca-fallo-boton'), r = b.getBoundingClientRect();
      return { texto: document.querySelector('#cerca-fallo-texto').textContent, boton: !b.hidden, desactivado: b.getAttribute('aria-disabled'),
        caja: [Math.round(r.width), Math.round(r.height)], foco: document.activeElement === b, filas: document.querySelectorAll('#cerca-salidas-0 li.salida').length,
        viejo: !!document.querySelector('.cerca-tarjeta.viejo'), ocupada: document.querySelector('#cerca-lista').getAttribute('aria-busy') }; }""")
    foto = lambda nombre: capturas and pag.screenshot(path=f'{capturas}/frontend-cerca-{nombre}-{lengua}-{ancho}.png')
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
        pag.click('#bienvenida-todo')
        movil = ancho < 900
        ir = (lambda v: tocar(pag, f'.pestana-app[data-vista="{v}"]')) if movil else (lambda v: pag.click(f'.pestana-app[data-vista="{v}"]'))
        # Líneas: mientras /api/plan/lineas no contesta, esqueleto y aria-busy; después, un 503: la nota
        ir('lineas')
        pag.wait_for_selector('#vl-cuerpo[aria-busy="true"] .esqueleto', timeout=4000)
        foto('lineas-carga')
        estado['lineas'] = '503'
        for r in estado['retenidas']:
            r.fulfill(status=503, content_type='application/json', body='{}')
        pag.wait_for_selector('#vl-fallo-boton:not([hidden])', timeout=4000)
        t = pag.inner_text('#vl-fallo-texto')
        if not t.startswith(servidor) or pag.get_attribute('#vl-cuerpo', 'aria-busy') != 'false':
            fallos.append(f'{donde}: Líneas con el servidor caído dice «{t}» (aria-busy={pag.get_attribute("#vl-cuerpo", "aria-busy")})')
        foto('lineas-servidor')
        estado['lineas'] = 'ok'
        # Cerca con tu ubicación: primero bien; luego sin conexión
        ir('cerca')
        if pag.evaluate("document.querySelector('#hoja-buses').dataset.abierta") != 'true':
            pag.click('#hoja-asa')
        pag.wait_for_selector('#cerca-salidas-0 li.salida', timeout=6000)
        estado['parada'] = 'red'
        pag.clock.fast_forward(181_000)          # tres minutos: varios refrescos de 20 s, todos sin conexión
        pag.wait_for_selector('#cerca-fallo-boton:not([hidden])', timeout=4000)
        n = nota()
        if pag.evaluate("!!document.querySelector('.cerca-tarjeta.viejo :is(.etq-directo, .etq-retraso, .etq-adelanto)')"):
            fallos.append(f'{donde}: una fila vieja sigue diciendo «en directo» (C1)')
        relativos = pag.evaluate("[...document.querySelectorAll('.cerca-tarjeta.viejo .min')].map((e) => e.textContent).filter((x) => !/^\\d{1,2}:\\d{2}/.test(x.trim()))")
        if relativos:
            fallos.append(f'{donde}: una fila vieja dice minutos relativos en vez de la hora de reloj: {relativos}')
        if not n['texto'].startswith(sin_red) or edad not in n['texto'] or n['filas'] < 1 or not n['viejo']:
            fallos.append(f'{donde}: sin conexión la lista se vacía o la nota no lo dice: {n}')
        if n['foco'] or min(n['caja']) < 44 or n['ocupada'] != 'false':
            fallos.append(f'{donde}: la nota roba el foco, «Reintentar» mide menos de 44 px o la lista sigue ocupada: {n}')
        foto('sin-conexion')
        # Un 429 con Retry-After: 30 al pulsar «Reintentar»: se dice, se desactiva y el refresco solo no pide durante la espera
        estado['parada'] = '429'
        pag.click('#cerca-fallo-boton')
        pag.wait_for_function("document.querySelector('#cerca-fallo-boton').getAttribute('aria-disabled') === 'true'", timeout=4000)
        n = nota()
        if not n['texto'].startswith(ocupado):
            fallos.append(f'{donde}: con un 429 la nota dice «{n["texto"]}»')
        foto('servidor-ocupado')
        antes = estado['pedidas']
        pag.clock.fast_forward(21_000)
        pag.wait_for_timeout(300)
        if estado['pedidas'] != antes:
            fallos.append(f'{donde}: durante la espera del 429 el refresco solo pidió {estado["pedidas"] - antes} veces')
        # Pasada la espera, vuelve el servidor: «Reintentar» se activa, pide y la nota se va
        estado['parada'] = 'ok'
        pag.clock.fast_forward(10_000)
        pag.wait_for_function("document.querySelector('#cerca-fallo-boton').getAttribute('aria-disabled') === 'false'", timeout=4000)
        pag.click('#cerca-fallo-boton')
        pag.wait_for_selector('#cerca-fallo-boton', state='hidden', timeout=4000)
        n = nota()
        if n['texto'] or n['viejo'] or n['filas'] < 1:
            fallos.append(f'{donde}: tras reintentar con éxito queda la nota o la lista vieja: {n}')
        if pag.evaluate("document.activeElement === document.body"):
            fallos.append(f'{donde}: al irse la nota, el foco se pierde en el body')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: {e}')
        foto('error')
    ctx.close()
    return fallos


def comprobar_cerca_vivo(nav, base, cache, lengua, ancho=390, capturas=None, prefijo='frontend-208-vivo'):
    """«Cerca de ti» en la ficha de una línea se refresca al ritmo de las burbujas del mapa y dice lo mismo que ellas."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    from zoneinfo import ZoneInfo
    fallos = []
    for en_mapa in (True, False):
        donde = f'cerca de ti viva ({lengua}, {ancho} px, {"con la línea en el mapa" if en_mapa else "sin la línea en el mapa"})'
        respuesta = {'favoritas': vivo_favoritas(6, 13)}
        salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': LASARTE_PARADAS}, '/api/plan/vehiculos': {'vehiculos': []}}

        def api(route, *_, respuesta=respuesta, salidas=salidas):
            url = route.request.url
            ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            cuerpo = (respuesta if ruta == '/api/plan/favoritas' else LARGOS_FICHA if ruta == '/api/plan/linea'
                      else {'lineas': LASARTE_LISTAS.get(q.get('grupo', [''])[0], [])} if ruta == '/api/plan/lineas' else salidas.get(ruta))
            if cuerpo is None:
                route.fulfill(status=404, content_type='application/json', body='{}')
            else:
                route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

        movil = ancho < 900
        ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                              geolocation={'latitude': LAS[0] + 0.0008, 'longitude': LAS[1] - 0.001}, permissions=['geolocation'])
        pag = ctx.new_page()
        hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
        pag.clock.install(time=datetime(hoy.year, hoy.month, hoy.day, 10, 0, tzinfo=ZoneInfo('Europe/Madrid')))   # corre solo; fast_forward salta
        pag.on('pageerror', lambda e, donde=donde: fallos.append(f'{donde}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""if (!sessionStorage.getItem('humo.vivo')) {{ sessionStorage.setItem('humo.vivo', '1');
          localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');
          if ({'true' if en_mapa else 'false'}) {{ localStorage.setItem('plataforma.favoritas', {json.dumps(json.dumps([LASARTE_LINEA]))});
            localStorage.setItem('plataforma.enMapa', JSON.stringify({{ t: Date.now(), claves: ['euskotren|T1'] }})); }} }}""")
        burbuja = lambda: pag.evaluate("document.querySelector('.pm-fila b')?.textContent || ''")
        lista = lambda: pag.evaluate("[...document.querySelectorAll('.vl-cerca .vl-proximas > span')].map((e) => e.textContent.replace(/\\s+/g, ' ').trim()).join(' ')")
        pag.goto(f'{base}/index.html', wait_until='load')
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            if en_mapa:
                pag.wait_for_selector('.pm-fila', state='attached', timeout=8000)
            tocar(pag, '.pestana-app[data-vista="lineas"]') if movil else pag.click('.pestana-app[data-vista="lineas"]')
            if en_mapa:          # la T1 ya es favorita: se busca para abrir su ficha
                pag.fill('#vl-buscador', 'T1')
            pag.wait_for_selector('.vl-linea[data-linea="T1"]', timeout=5000)
            pag.click('.vl-linea[data-linea="T1"] >> nth=0')
            pag.wait_for_selector('.vl-cerca li', timeout=5000)
            if not re.search(r'(^|\D)6 min', lista()):
                fallos.append(f'{donde}: al abrir la ficha, «Cerca de ti» debe dar 6 min ({lista()})')
            pag.click('#vl-paradas summary')
            pag.evaluate("document.querySelector('.vl-ficha').dataset.humo = 'misma'")
            pag.focus('#vl-fav')
            respuesta['favoritas'] = vivo_favoritas(2, 9)
            pag.clock.fast_forward(31_000)          # más que el refresco de las burbujas (30 s)
            try:
                pag.wait_for_function("/(^|\\D)2 min/.test(document.querySelector('.vl-cerca .vl-proximas')?.textContent || '')", timeout=4000)
            except PlaywrightTimeout:
                fallos.append(f'{donde}: tras el refresco, «Cerca de ti» sigue en «{lista()}» (el servidor ya da 2 min · 9 min)')
            pag.wait_for_timeout(300)
            b, li = burbuja(), lista()
            if en_mapa and (not re.search(r'(^|\D)2 min', b) or not li.startswith(b)):
                fallos.append(f'{donde}: la burbuja dice «{b}» y «Cerca de ti» «{li}»: deben decir lo mismo')
            if not re.search(r'(^|\D)9 min', li):
                fallos.append(f'{donde}: la segunda salida no se actualiza ({li})')
            if pag.evaluate("document.querySelector('.vl-ficha')?.dataset.humo") != 'misma':
                fallos.append(f'{donde}: el refresco repinta la ficha entera (parpadea y pierde el sitio)')
            if pag.evaluate("document.activeElement?.id") != 'vl-fav':
                fallos.append(f'{donde}: el refresco quita el foco de la estrella ({pag.evaluate("document.activeElement?.id || document.activeElement?.tagName")})')
            if not pag.evaluate("document.querySelector('#vl-paradas')?.open"):
                fallos.append(f'{donde}: el refresco pliega «Todas las paradas»')
            if capturas:
                pag.screenshot(path=f'{capturas}/{prefijo}-{"mapa" if en_mapa else "sola"}-{lengua}-{ancho}.png')
        except PlaywrightTimeout:
            fallos.append(f'{donde}: la ficha de la T1 no abre su «Cerca de ti»')
        ctx.close()
    print(f'cerca de ti viva ({lengua}, {ancho} px): {len(fallos)} fallos', flush=True)
    return fallos


# «¿A dónde vas?» (#203): lugares y viajes con nombres largos reales. El reloj de la página se fija a las 18:00 de hoy en Gipuzkoa
ADV_DESTINOS = [{'valor': 'L1', 'id': 'L1', 'nombre': 'Donostia-San Sebastián Amara Geltokia / Estación de Amara', 'municipio': 'Donostia',
                 'tipo': 'estación', 'lat': ORIGEN[0] - 0.006, 'lon': ORIGEN[1] - 0.004, 'operadores': ['Euskotren']},
                {'valor': f'{ORIGEN[0] - 0.01},{ORIGEN[1] + 0.02}', 'nombre': 'Errondo Illunbe Etorbidea', 'municipio': 'Donostia', 'tipo': 'calle',
                 'lat': ORIGEN[0] - 0.01, 'lon': ORIGEN[1] + 0.02, 'operadores': []}]
ADV_ORIGENES = [{'valor': 'L2', 'id': 'L2', 'nombre': 'Okendo Kalea / Calle Okendo', 'municipio': 'Donostia', 'tipo': 'parada',
                 'lat': ORIGEN[0] + 0.002, 'lon': ORIGEN[1] + 0.001, 'operadores': ['Dbus']}]
ADV_SUBE, ADV_BAJA = 'Rotonda En Jaizubia (Irun) Lurraldebus Geltokia', 'Martutene Pasealekua, Renfe Geltokia'


def adv_itinerario(pie, sube, llega, linea, color=None, tiempo_real=None):
    """Un viaje a pie + bus + a pie con horas «HH:MM» (pueden pasar de 24:00, como da el planificador de madrugada)."""
    a, b = ORIGEN, (ORIGEN[0] - 0.006, ORIGEN[1] - 0.004)
    def hm(h, mas=0):
        m = int(h[:2]) * 60 + int(h[3:]) + mas
        return f'{m // 60:02d}:{m % 60:02d}'
    lugar = lambda n, p: {'id': n, 'nombre': n, 'lat': p[0], 'lon': p[1]}
    return {'salida': pie, 'llegada': hm(llega, 6), 'duracion_min': 30, 'transbordos': 0, 'caminando_m': 700, 'con_tiempo_real': 1 if tiempo_real else 0,
            'vehiculos': 1, 'etiqueta': None, 'tramos': [
                {'tipo': 'pie', 'desde': lugar('origen', a), 'hasta': lugar(ADV_SUBE, a), 'salida': pie, 'llegada': sube, 'minutos': 6, 'metros': 450, 'trazo': [list(a), [a[0] - 0.001, a[1]]]},
                {'tipo': 'viaje', 'desde': lugar(ADV_SUBE, a), 'hasta': lugar(ADV_BAJA, b), 'salida': sube, 'llegada': llega, 'minutos': 20, 'modo': 'bus', 'modo_texto': 'Bus',
                 'linea': linea, 'color': color, 'operador': 'Lurraldebus', 'destino_linea': 'Hospitales / Ospitaleak - Miramon Zientzia Parkea', 'paradas': 11,
                 'trazo': [[a[0] - 0.001, a[1]], list(b)], 'intermedias': [], 'tiempo_real': tiempo_real},
                {'tipo': 'pie', 'desde': lugar(ADV_BAJA, b), 'hasta': lugar('destino', b), 'salida': llega, 'llegada': hm(llega, 6), 'minutos': 6, 'metros': 300, 'trazo': [list(b), list(b)]}]}


def adv_andando(salida, llegada, metros=2100):
    """Una opción solo andando (#234): sin vehículos; la API puede mandarle etiqueta y no debe pintarse."""
    a, b = ORIGEN, (ORIGEN[0] - 0.006, ORIGEN[1] - 0.004)
    lugar = lambda n, p: {'id': n, 'nombre': n, 'lat': p[0], 'lon': p[1]}
    return {'salida': salida, 'llegada': llegada, 'duracion_min': 30, 'transbordos': 0, 'caminando_m': metros, 'con_tiempo_real': 0, 'vehiculos': 0,
            'etiqueta': 'la más directa', 'tramos': [{'tipo': 'pie', 'desde': lugar('origen', a), 'hasta': lugar('destino', b), 'salida': salida,
                                                      'llegada': llegada, 'minutos': 30, 'metros': metros, 'trazo': [list(a), list(b)]}]}


JS_ADV_FILAS = """() => {
  const caja = (el) => el && el.getBoundingClientRect();
  const pisa = (a, b) => a && b && a.width && b.width && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  const cuerpo = document.querySelector('#hoja-cuerpo');
  // «N opciones» (con su aviso) se ve entera o no se ve: nunca un trozo suelto bajo el borde de arriba de la hoja (#234)
  const nota = document.querySelector('#adv-nota'), n = caja(nota), cb = caja(cuerpo);
  const notaPartida = !!(nota && nota.textContent.trim() && n.height && n.top < cb.top - 1 && n.bottom > cb.top + 1);
  return { desborda: cuerpo.scrollWidth > cuerpo.clientWidth + 1, notaPartida, filas: [...document.querySelectorAll('#adv-lista .adv-fila')].map((f) => {
    // La fila «A pie» (#234) no tiene tercera línea (.adv-llega): se mide lo que hay
    const r = caja(f), h = caja(f.querySelector('.adv-hora')), q = caja(f.querySelector('.adv-que')), l = caja(f.querySelector('.adv-llega')), c = caja(f.querySelector('.chev'));
    const fuera = [h, q, l, c].filter((x) => x && x.width).some((x) => x.left < r.left - 1 || x.right > r.right + 1);
    return { texto: f.innerText.replace(/\\s+/g, ' ').trim(), alto: r.height, solapa: pisa(h, q) || pisa(h, l) || pisa(q, c) || pisa(l, c) || pisa(q, l), fuera };
  }), botones: [...document.querySelectorAll('#adv .adv-cuando button, #adv .adv-dias button, .lugar-sug, #adv-borrar:not([hidden])')]
    .filter((b) => b.checkVisibility()).map((b) => { const r = caja(b); return { t: b.innerText.trim() || b.getAttribute('aria-label'), alto: r.height, ancho: r.width,
      fuera: r.right > cuerpo.getBoundingClientRect().right + 1 && !b.closest('.adv-dias') }; }) };
}"""


# El viaje dibujado (salida, destino y trazado) cae entero en la parte del mapa que se ve: bajo la cabecera, encima de la hoja
JS_VIAJE_A_LA_VISTA = """() => {
  const r = (s) => document.querySelector(s)?.getBoundingClientRect();
  const cab = r('.cabecera'), hoja = r('#hoja-buses');
  const arriba = cab && cab.height ? cab.bottom : 0, abajo = hoja && hoja.height ? hoja.top : innerHeight;
  const cosas = [...document.querySelectorAll('.leaflet-planPuntos-pane path, .leaflet-plan-pane path')].map((p) => p.getBoundingClientRect())
    .filter((b) => b.width || b.height);
  return { arriba: Math.round(arriba), abajo: Math.round(abajo), n: cosas.length,
    fuera: cosas.filter((b) => b.top < arriba - 1 || b.bottom > abajo + 1 || b.left < -1 || b.right > innerWidth + 1)
      .map((b) => [b.top, b.bottom, b.left, b.right].map(Math.round)) };
}"""


def comprobar_a_donde_vas(nav, base, cache, lengua, ancho=390, con_ubicacion=False, capturas=None, grande=False, alto=800):
    """#203: «¿A dónde vas?» en Cerca. Sugerencias de 48 px con recuento; sin ubicación pide «Desde»; la petición lleva fecha y hora;
    la lista y las marcas de Cerca se apartan; «+1 h» da opciones con «horario» y la nota honesta; una opción se despliega y se
    dibuja; una hora pasada salta a Mañana (y lo dice); «Preparando ese día…» con el 503; la madrugada sale como hora de reloj (sin «(+1 día)» a menos de 6 h); sin viajes,
    «Ver el primero del día siguiente»; ✕ devuelve Cerca. Filas y botones sin solapes con nombres largos. Con `alto` 640 (#431), la
    opción abierta hace crecer la hoja y el viaje sigue entero encima, con un encuadre por cambio de la hoja y no uno por fotograma."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'¿a dónde vas? ({lengua}, {ancho}{"" if alto == 800 else f"×{alto}"} px, {"con" if con_ubicacion else "sin"} ubicación{", letra grande" if grande else ""})'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    manana = (hoy + timedelta(days=1)).isoformat()
    pedidas, preparadas = [], set()

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS if q.get('q', '').lower().startswith('ama') else ADV_ORIGENES}
        elif ruta == '/api/plan/planificar':
            pedidas.append(q)
            fecha, hora = q.get('fecha'), q.get('hora')
            if fecha == manana and manana not in preparadas:          # la red de mañana aún se prepara la primera vez
                preparadas.add(manana)
                return route.fulfill(status=503, headers={'Retry-After': '3'}, content_type='application/json',
                                     body=json.dumps({'detail': 'La red de ese día aún se está preparando'}))
            m = int(hora[:2]) * 60 + int(hora[3:])
            mas = lambda n: f'{(m + n) // 60:02d}:{(m + n) % 60:02d}'
            its = ([] if hora == '23:30' else [adv_itinerario('23:40', '23:50', '24:15', 'B4', '#1f2a5c')] if hora == '22:00'
                   # «+1 h» (#234): como las da la API, desordenadas por llegada y con una solo andando; se pintan por llegada
                   else [adv_andando(hora, mas(40)), adv_itinerario(hora, hora, mas(5), '28', '#2b8a3e'), adv_itinerario(hora, hora, hora, 'BU08')]
                   if hora == '19:00'
                   else [adv_itinerario(hora, hora, hora, 'BU08', None, 'Lurraldebus' if hora == '18:00' else None),
                         adv_itinerario(hora, hora, hora, '28', '#2b8a3e')])
            cuerpo = {'fecha': fecha, 'hora': hora, 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None, 'itinerarios': its}
        else:
            cuerpo = SALIDAS.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    movil = ancho < 900
    ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=movil, has_touch=movil, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if con_ubicacion else None,
                          permissions=['geolocation'] if con_ubicacion else [])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""if (!sessionStorage.getItem('humo.adv')) {{ sessionStorage.setItem('humo.adv', '1');
      localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');
      localStorage.setItem('plataforma.textoGrande', '{"si" if grande else "no"}'); }}""")
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    ev = pag.evaluate
    pulsar = (lambda sel: tocar(pag, sel)) if movil else pag.click
    nota = lambda: ev("document.querySelector('#adv-nota').textContent")
    def foto(nombre):
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-203-{lengua}-{ancho}{"" if alto == 800 else f"x{alto}"}-{"ubic" if con_ubicacion else "sin"}{"-grande" if grande else ""}-{nombre}.png')
    def medir(paso):
        m = ev(JS_ADV_FILAS)
        if m['desborda']:
            fallos.append(f'{donde}: la hoja se desborda a lo ancho ({paso})')
        if m['notaPartida']:
            fallos.append(f'{donde}: «{nota()}» queda partida bajo el borde de arriba de la hoja ({paso})')
        for f in m['filas']:
            if f['solapa'] or f['fuera'] or f['alto'] < 48:
                fallos.append(f'{donde}: fila con solapes, fuera o de menos de 48 px ({paso}): {f}')
        for b in m['botones']:
            if b['alto'] < 44 or b['fuera']:
                fallos.append(f'{donde}: botón de menos de 44 px o fuera de la hoja ({paso}): {b}')
        if lengua != 'es':
            fallos.extend(f'{donde}: sin traducir ({paso}): «{x}»' for x in ev(JS_VISIBLE, CASTELLANO.pattern))
        return m
    def a_la_vista(paso, minimo):
        """En el móvil, sin tocar nada más: la hoja baja a media altura y el viaje queda entero en el mapa que se ve."""
        if not movil:
            return
        pag.wait_for_timeout(450)              # la hoja baja con una transición de 0,2 s y se vuelve a encuadrar a los 260 ms
        m = ev(JS_VIAJE_A_LA_VISTA)
        if m['n'] < minimo or m['fuera'] or m['abajo'] - m['arriba'] < 160:
            fallos.append(f'{donde}: el viaje no queda entero a la vista entre la cabecera y la hoja ({paso}): {m}')
    def esperar_filas(paso):
        try:
            pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length > 0", timeout=8000)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: no salen opciones ({paso}; nota «{nota()}»)')
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pulsar('.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        if con_ubicacion:
            pag.wait_for_selector('.cerca-marca', timeout=5000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        oido = ev("document.querySelector('#adv-n-hasta').textContent")
        if oido != ev("t('{n} resultados', { n: 2 })"):
            fallos.append(f'{donde}: el lector no oye «2 resultados» ({oido})')
        medir('sugerencias')
        foto('1-sugerencias')
        pulsar('#adv-sug-hasta .lugar-sug')
        if not con_ubicacion:
            pag.wait_for_selector('#adv-desde', state='visible', timeout=3000)
            if pedidas:
                fallos.append(f'{donde}: sin ubicación ni lugar se ha pedido un viaje sin origen')
            pag.fill('#adv-desde', 'oke')
            pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
            pulsar('#adv-sug-desde .lugar-sug')
        elif ev("document.querySelector('#adv-desde').value !== t('Ubicación actual')"):
            fallos.append(f'{donde}: con ubicación, Origen dice «Ubicación actual» ({pag.input_value("#adv-desde")}) (#349)')
        esperar_filas('ahora')
        if not pedidas or (pedidas[-1].get('fecha'), pedidas[-1].get('hora')) != (hoy.isoformat(), '18:00'):
            fallos.append(f'{donde}: «Ahora» debe pedir fecha {hoy} y hora 18:00 ({pedidas[-1:] })')
        visibles = ev("[...document.querySelectorAll('#cerca-lista .cerca-tarjeta, #cerca-panel button, .cerca-marca')].filter((e) => e.checkVisibility()).length")
        if visibles:
            fallos.append(f'{donde}: con un viaje abierto siguen a la vista {visibles} tarjetas, botones o marcas de Cerca')
        a_la_vista('ahora: salida y destino', 2)
        medir('ahora')
        foto('2-ahora')
        # La hora es un desplegable (#387): «+1 h» lo cierra, lo dice en el botón y devuelve allí el foco
        pulsar('#adv-hora-menu summary')
        pulsar('#adv [data-cuando="60"]')
        pag.wait_for_function("(h) => document.querySelector('#adv-lista .adv-fila .adv-hora')?.textContent.includes(h)", arg='19:00', timeout=8000)
        chip = ev("({ abierto: document.querySelector('#adv-hora-menu').open, texto: document.querySelector('#adv-hora-texto').textContent, foco: document.activeElement === document.querySelector('#adv-hora-menu summary') })")
        if chip != {'abierto': False, 'texto': '+1 h', 'foco': True}:
            fallos.append(f'{donde}: «+1 h» cierra el desplegable, lo dice en el botón y le devuelve el foco ({chip})')
        if pedidas[-1].get('hora') != '19:00':
            fallos.append(f'{donde}: «+1 h» debe pedir las 19:00 ({pedidas[-1]})')
        etiquetas = ev("[...document.querySelectorAll('#adv-lista .adv-fila .etq')].map((e) => [e.className, e.textContent])")
        if not etiquetas or any('etq-horario' not in c or x != ev("t('horario')") for c, x in etiquetas):
            fallos.append(f'{donde}: con «+1 h» cada opción lleva «horario» ({etiquetas})')
        if ev("document.querySelector('#adv-honesta').textContent") != ev("t('Horas según horario. El tiempo real aparece cuando el bus está en marcha.')"):
            fallos.append(f'{donde}: falta la nota honesta con opciones solo de horario')
        orden = ev("[...document.querySelectorAll('#adv-lista .adv-fila')].map((f) => (f.querySelector('.adv-placas') || f.querySelector('.adv-hora')).innerText.replace(/\\s+/g, ' ').trim())")
        if orden != ['BU08', '28', ev("t('A pie')") + ' ' + ev("t('{n} min', { n: 30 })")]:
            fallos.append(f'{donde}: con «+1 h» las opciones van por llegada (BU08, 28 y la de solo andar) y la de andar dice «A pie»: {orden}')
        andando = ev("document.querySelector('#adv-fila-2')?.innerText.replace(/\\s+/g, ' ') || ''")
        if '–' in andando or ev("t('Sin transbordo')") in andando or ev("t('horario')") in andando:
            fallos.append(f'{donde}: la opción solo andando no lleva rango, etiqueta ni «horario» («{andando}»)')
        medir('+1 h')
        foto('3-mas-1h')
        # Cuántas veces se encuadra al abrir la opción: la hoja crece en 0,2 s y antes se reencuadraba en cada fotograma (tirones, #431)
        ev("(() => { const m = window.__mapa, f = m.fitBounds; window.__encuadres = 0; m.fitBounds = function (...a) { window.__encuadres++; return f.apply(this, a); }; })()")
        pulsar('#adv-fila-0')
        pag.wait_for_selector('#adv-det-0 .adv-pasos', timeout=3000)
        if ev("document.querySelector('#adv-fila-0').getAttribute('aria-expanded')") != 'true' or ev("document.querySelectorAll('.leaflet-plan-pane path').length") < 2:
            fallos.append(f'{donde}: al tocar una opción no se despliega o no se dibuja en el mapa')
        # Tras ordenar, la fila que se toca abre su opción. La API manda [andando, 28, BU08] y se pinta [BU08, 28, andando]: con
        # los índices de la respuesta, la primera fila abriría la de andar (la del medio no lo detectaría, #236)
        if 'BU08' not in ev("[...document.querySelectorAll('#adv-det-0 .placa-linea')].map((p) => p.textContent).join(' ')"):
            fallos.append(f'{donde}: al tocar la primera fila (BU08) se abre otra opción')
        a_la_vista('opción abierta: su trazado', 5)
        if movil and ev('window.__encuadres') > 3:
            fallos.append(f'{donde}: al abrir una opción el mapa se reencuadra {ev("window.__encuadres")} veces (uno al tocar y otro cuando la hoja se para; no uno por fotograma)')
        medir('desplegada')
        foto('4-desplegada')
        # Plegarla (otro toque) deja la hoja más baja: la salida y el destino siguen a la vista, también con un encuadre por cambio (#431)
        ev('window.__encuadres = 0')
        pulsar('#adv-fila-0')
        pag.wait_for_function("document.querySelector('#adv-fila-0').getAttribute('aria-expanded') === 'false'", timeout=3000)
        a_la_vista('opción plegada', 2)
        if movil and ev('window.__encuadres') > 3:
            fallos.append(f'{donde}: al plegar la opción el mapa se reencuadra {ev("window.__encuadres")} veces (no uno por fotograma)')
        # La última fila es la de andar (en la respuesta era la primera): abre su itinerario a pie, sin vehículos
        pulsar('#adv-fila-2')
        pag.wait_for_selector('#adv-det-2 .adv-pasos', timeout=3000)
        det = ev("(() => { const d = document.querySelector('#adv-det-2'); return { placas: d.querySelectorAll('.placa-linea').length, pie: d.querySelectorAll('.adv-pie').length }; })()")
        if det != {'placas': 0, 'pie': 1}:
            fallos.append(f'{donde}: al tocar la fila «A pie» se abre otra opción ({det})')
        # Una hora que ya pasó hoy (08:00 con el reloj a las 18:00) salta a Mañana, lo dice y espera a que el día esté preparado
        pulsar('#adv-hora-menu summary')
        pulsar('#adv [data-cuando="elegir"]')
        pag.wait_for_selector('#adv-elegir:not([hidden]) .adv-dias button', timeout=3000)
        pag.fill('#adv-hora', '08:00')
        try:
            pag.wait_for_function("(t) => document.querySelector('#adv-nota').textContent.includes(t)", arg=ev("t('Preparando ese día…')"), timeout=5000)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: con el 503 no dice «Preparando ese día…» («{nota()}»)')
        esperar_filas('hora pasada')
        if ev("t('Esa hora ya ha pasado hoy. Te enseñamos mañana.')") not in nota():
            fallos.append(f'{donde}: una hora pasada no avisa del salto a mañana («{nota()}»)')
        if ev("document.querySelector('#adv-dias [aria-pressed=\"true\"]')?.dataset.fecha") != manana or (pedidas[-1].get('fecha'), pedidas[-1].get('hora')) != (manana, '08:00'):
            fallos.append(f'{donde}: una hora pasada debe pedir mañana a las 08:00 y marcar Mañana ({pedidas[-1]})')
        # Dentro del desplegable, las cuatro opciones van en columna, a todo lo ancho y dentro de la pantalla; la fila de días
        # enseña «Hoy» entero con Mañana elegido
        cuando = ev("""(() => { const c = (s) => document.querySelector(s).getBoundingClientRect(), p = c('#adv-hora-menu .adv-hora-panel'),
          f = c('#adv-dias'), hoy = c('#adv-dias button'), bs = [...document.querySelectorAll('#adv [data-cuando]')].map((b) => b.getBoundingClientRect());
          return { columna: bs.every((r, i) => !i || r.top >= bs[i - 1].bottom - 1), ancho: bs.every((r) => r.width >= p.width - 34),
                   dentro: p.left >= 0 && p.right <= innerWidth, alto: Math.min(...bs.map((r) => Math.round(r.height))),
                   hoyIzq: Math.round(hoy.left - f.left), hoyDer: Math.round(f.right - hoy.right) }; })()""")
        if not (cuando['columna'] and cuando['ancho'] and cuando['dentro']) or cuando['alto'] < 44 or cuando['hoyIzq'] < -1 or cuando['hoyDer'] < -1:
            fallos.append(f'{donde}: el desplegable de la hora no va en columna, se sale, tiene botones de menos de 44 px o corta «Hoy» ({cuando})')
        medir('hora pasada')
        foto('5-hora-pasada')
        # «Listo» cierra el desplegable con la hora en el botón y las opciones a la vista desde la primera
        pulsar('#adv-hora-listo')
        pag.wait_for_timeout(300)
        listo = ev("""(() => { const c = document.querySelector('#hoja-cuerpo').getBoundingClientRect(), f = document.querySelector('#adv-fila-0').getBoundingClientRect();
          return { abierto: document.querySelector('#adv-hora-menu').open, texto: document.querySelector('#adv-hora-texto').textContent,
                   arriba: document.querySelector('#hoja-cuerpo').scrollTop, baja: document.querySelector('#hoja-buses').classList.contains('baja'),
                   empieza: f.top <= Math.min(c.bottom, document.querySelector('.barra-pestanas').getBoundingClientRect().top || innerHeight) - 24,
                   fila: f.top >= c.top - 1 && f.bottom <= c.bottom + 1 }; })()""")
        # Con la hoja más baja (el encuadre de un viaje que no cabe, PR4 de frontend-mapa) basta con que la primera fila empiece a verse
        listo['fila'] = listo['fila'] or (listo.pop('baja') and listo['empieza'])
        if listo['abierto'] or '08:00' not in listo['texto'] or listo['arriba'] > 1 or not listo['fila']:
            fallos.append(f'{donde}: «Listo» cierra el desplegable con «… · 08:00» y deja la primera opción a la vista ({listo})')
        foto('5b-listo')
        pulsar('#adv-hora-menu summary')
        # El tercer día (pasado mañana) también cabe sin cortar «Hoy»: la fila se mueve solo si el elegido no se ve entero
        # Sin el desplazamiento que hace Playwright al tocar algo medio oculto: lo que se mide es si la app mueve la fila
        pag.locator('#adv-dias button:nth-child(3)').dispatch_event('click')
        pag.wait_for_timeout(200)
        dias = ev("(() => { const f = document.querySelector('#adv-dias').getBoundingClientRect(), h = document.querySelector('#adv-dias button').getBoundingClientRect(),"
                 " e = document.querySelector('#adv-dias [aria-pressed=\"true\"]').getBoundingClientRect();"
                 " return { hoyIzq: Math.round(h.left - f.left), elegidoDer: Math.round(f.right - e.right) }; })()")
        if dias['elegidoDer'] >= 0 and dias['hoyIzq'] < -1:
            fallos.append(f'{donde}: con el tercer día elegido y a la vista, la fila de días corta «Hoy» ({dias})')
        # Hoy a las 22:00, un búho que llega pasada la medianoche (24:21): hora de reloj y sin «(+1 día)», que es para dentro de 2 h (#480)
        pulsar(f'#adv-dias [data-fecha="{hoy.isoformat()}"]')
        pag.fill('#adv-hora', '22:00')
        pag.wait_for_function("document.querySelector('#adv-lista .adv-fila .adv-placas')?.textContent.includes('B4')", timeout=8000)
        fila = ev("document.querySelector('#adv-fila-0').innerText.replace(/\\s+/g, ' ')")
        if '00:21' not in fila or ev("t('(+1 día)')") in fila or '24:' in fila:
            fallos.append(f'{donde}: la llegada de madrugada (24:21) debe salir como 00:21 y sin «(+1 día)» a 2 h vista («{fila}»)')
        medir('madrugada')
        foto('6-madrugada')
        # Sin viajes: lo dice y ofrece el primero del día siguiente
        pag.fill('#adv-hora', '23:30')
        pag.wait_for_selector('#adv-siguiente:not([hidden])', timeout=8000)
        pulsar('#adv-hora-listo')
        if ev("t('No hay viajes ese día a partir de esa hora.')") not in nota():
            fallos.append(f'{donde}: sin viajes no lo dice («{nota()}»)')
        medir('sin viajes')
        foto('7-sin-viajes')
        pulsar('#adv-siguiente')
        esperar_filas('primero del día siguiente')
        if (pedidas[-1].get('fecha'), pedidas[-1].get('hora')) != (manana, '00:00'):
            fallos.append(f'{donde}: «Ver el primero del día siguiente» debe pedir mañana desde las 00:00 ({pedidas[-1]})')
        # ✕ borra el destino y deja Origen y Destino abiertos (#349: el foco en Destino, para escribir otro); «Cerrar» devuelve Cerca: su lista
        # (o su panel) y sus marcas. Con opciones la caja va en una línea (#387): ✕ sale al tocar Destino
        pulsar('#adv-hasta')
        pulsar('#adv-borrar')
        pag.wait_for_selector('#adv-viaje', state='hidden', timeout=3000)
        if ev("document.activeElement?.id !== 'adv-hasta' || !!document.querySelector('#adv-hasta').value || !document.querySelector('#panel-cerca.od-abierto')"):
            fallos.append(f'{donde}: ✕ borra el destino, deja el panel abierto y el foco en Destino')
        pulsar('#adv-cerrar')
        pag.wait_for_selector('#adv-cerrar', state='hidden', timeout=3000)
        if ev("document.querySelectorAll('.leaflet-plan-pane path, .leaflet-planPuntos-pane path').length"):
            fallos.append(f'{donde}: al borrar el destino el viaje sigue dibujado')
        if con_ubicacion and not ev("[...document.querySelectorAll('.cerca-marca')].some((e) => e.checkVisibility())"):
            fallos.append(f'{donde}: al borrar el destino no vuelven las marcas de Cerca')
        if not con_ubicacion and not ev("document.querySelector('#cerca-nota').checkVisibility()"):
            fallos.append(f'{donde}: al borrar el destino no vuelve el panel de Cerca')
        foto('8-vuelta')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# Líneas de Cerca (#217): las vías de Renfe y Euskotren y el tramo de un tren hasta su próxima estación, cerca del origen
VIAS_217 = {'type': 'FeatureCollection', 'features': [
    {'type': 'Feature', 'properties': {'grupo': g, 'tunel': False},
     'geometry': {'type': 'LineString', 'coordinates': [[ORIGEN[1] + d, ORIGEN[0] - 0.004 + k * 0.001] for k in range(11)]}}
    for g, d in (('euskotren', 0.0), ('renfe', 0.006))]}
TRENES_217 = [{**SALIDAS['/api/plan/vehiculos']['vehiculos'][0]},
              {'grupo': 'renfe', 'linea': 'C1', 'destino': 'Irun', 'operador': 'Renfe', 'lat': ORIGEN[0] + 0.001, 'lon': ORIGEN[1] + 0.006, 'viaje': 'r1',
               'proxima': 'Loiola', 'tiempo_real': True, 'retraso_s': 0, 'fuente': 'gps', 'edad_s': 30,
               'hacia_siguiente': [[ORIGEN[0] + 0.001, ORIGEN[1] + 0.006], [ORIGEN[0] + 0.002, ORIGEN[1] + 0.006], [ORIGEN[0] + 0.003, ORIGEN[1] + 0.006]]}]
# Líneas que se ven en el mapa fuera del viaje: polilíneas con puntos cuyo pane se ve (una opacidad del 25 % también se ve)
JS_LINEAS_217 = """() => {
  const fuera = [], plan = [];
  window.__mapa.eachLayer((l) => {
    if (!(l instanceof L.Polyline) || !l.getLatLngs().flat(3).length) return;
    const pane = window.__mapa.getPane(l.options.pane);
    if (pane.classList.contains('leaflet-plan-pane')) plan.push(l.options.color);
    else if (pane.checkVisibility({ opacityProperty: true, visibilityProperty: true })) fuera.push(`${l.options.pane}:${l.options.color}`);
  });
  return { fuera, plan: plan.length, puntos: document.querySelectorAll('.leaflet-planPuntos-pane path').length };
}"""


def comprobar_viaje_sin_lineas(nav, base, cache, lengua, ancho=390, con_ubicacion=False, capturas=None):
    """#217: con «¿A dónde vas?», ninguna línea de Cerca (vías de tren, tramos de los trenes, recorridos) se dibuja bajo el viaje. Con
    opciones y ninguna abierta, solo la salida y el destino; con una abierta, solo su viaje; al cerrarla, otra vez solo los dos puntos;
    y al borrar el destino vuelven las líneas de antes. Cuenta las polilíneas visibles en cada estado."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'viaje sin líneas de Cerca ({lengua}, {ancho} px, {"con" if con_ubicacion else "sin"} ubicación)'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    salidas = {**SALIDAS, '/api/plan/vias': VIAS_217, '/api/plan/vehiculos': {'vehiculos': TRENES_217}}

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS if q.get('q', '').lower().startswith('ama') else ADV_ORIGENES}
        elif ruta == '/api/plan/planificar':
            hora = q.get('hora')
            cuerpo = {'fecha': q.get('fecha'), 'hora': hora, 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario(hora, hora, hora, 'BU08'), adv_itinerario(hora, hora, hora, '28', '#2b8a3e')]}
        else:
            cuerpo = salidas.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    movil = ancho < 900
    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if con_ubicacion else None,
                          permissions=['geolocation'] if con_ubicacion else [])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""if (!sessionStorage.getItem('humo.217')) {{ sessionStorage.setItem('humo.217', '1');
      localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]'); }}""")
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    ev = pag.evaluate
    pulsar = (lambda sel: tocar(pag, sel)) if movil else pag.click

    def foto(nombre):
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-217-{lengua}-{ancho}-{"ubic" if con_ubicacion else "sin"}-{nombre}.png')

    def lineas(paso, plan_minimo=0, plan_maximo=0):
        m = ev(JS_LINEAS_217)
        if m['fuera']:
            fallos.append(f'{donde}: {paso}: se ven {len(m["fuera"])} líneas que no son del viaje ({m["fuera"]})')
        if not plan_minimo <= m['plan'] <= plan_maximo or m['puntos'] < 2:
            fallos.append(f'{donde}: {paso}: el viaje dibuja {m["plan"]} líneas (entre {plan_minimo} y {plan_maximo}) y {m["puntos"]} puntos (≥ 2)')
        return m
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pulsar('.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        # Antes del viaje, Cerca dibuja las vías y el tramo de cada tren (si no, la prueba no prueba nada)
        pag.wait_for_function(f'() => ({JS_LINEAS_217})().fuera.length >= 3', timeout=8000)
        antes = sorted(ev(JS_LINEAS_217)['fuera'])
        foto('0-cerca')
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        pulsar('#adv-sug-hasta .lugar-sug')
        if not con_ubicacion:
            pag.wait_for_selector('#adv-desde', state='visible', timeout=3000)
            pag.fill('#adv-desde', 'oke')
            pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
            pulsar('#adv-sug-desde .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length > 0", timeout=8000)
        pag.wait_for_timeout(450)
        lineas('con opciones y ninguna abierta')
        foto('1-opciones')
        pulsar('#adv-fila-0')
        pag.wait_for_selector('#adv-det-0 .adv-pasos', timeout=3000)
        pag.wait_for_timeout(450)
        lineas('con una opción abierta', 4, 4)          # a pie, bus (borde blanco y color) y a pie
        foto('2-abierta')
        pulsar('#adv-fila-0')
        pag.wait_for_selector('#adv-det-0', state='hidden', timeout=3000)
        lineas('al cerrar la opción')
        pulsar('#adv-hasta')
        pulsar('#adv-borrar')
        pag.wait_for_selector('#adv-viaje', state='hidden', timeout=3000)
        try:
            pag.wait_for_function(f'(n) => ({JS_LINEAS_217})().fuera.length === n', arg=len(antes), timeout=5000)
        except PlaywrightTimeout:
            pass
        despues = sorted(ev(JS_LINEAS_217)['fuera'])
        if despues != antes:
            fallos.append(f'{donde}: al borrar el destino, las líneas de Cerca no vuelven como estaban ({antes} → {despues})')
        foto('3-vuelta')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #255: los tramos a pie dibujados (polilíneas punteadas del pane del viaje), con sus puntos
JS_PIE_255 = """() => {
  const pies = [];
  window.__mapa.eachLayer((l) => {
    if (l instanceof L.Polyline && l.options.pane === 'plan' && l.options.dashArray) pies.push(l.getLatLngs().map((p) => [p.lat, p.lng]));
  });
  return pies;
}"""


def comprobar_pie_trazado(nav, base, cache, lengua, ancho=390, con_ubicacion=False, capturas=None):
    """#255: un tramo a pie con `trazado` se dibuja por esos puntos (punteado) y el viaje se encuadra con ellos a la vista; uno con
    `trazado` malo (texto en vez de números) se dibuja con la recta de siempre, sin excepción."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'a pie por la calle ({lengua}, {ancho} px, {"con" if con_ubicacion else "sin"} ubicación)'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    a = ORIGEN
    # Un rodeo hacia el este (unos 900 m): fuera de la caja de la recta, así el encuadre solo lo enseña si cuenta el trazado
    trazado = [list(a), [a[0], a[1] + 0.011], [a[0] - 0.001, a[1] + 0.011], [a[0] - 0.001, a[1]]]
    buena = adv_itinerario('18:00', '18:05', '18:20', 'BU08')
    buena['tramos'][0]['trazado'] = trazado
    mala = adv_itinerario('18:00', '18:05', '18:30', '28', '#2b8a3e')
    mala['tramos'][0]['trazado'] = [['43.3', '-1.98'], ['x', None]]
    recta = mala['tramos'][0]['trazo']

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS if q.get('q', '').lower().startswith('ama') else ADV_ORIGENES}
        elif ruta == '/api/plan/planificar':
            cuerpo = {'fecha': q.get('fecha'), 'hora': q.get('hora'), 'desde': {'nombre': 'x', 'lat': a[0], 'lon': a[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [mala, buena]}
        else:
            cuerpo = SALIDAS.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    movil = ancho < 900
    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                          geolocation={'latitude': a[0], 'longitude': a[1]} if con_ubicacion else None,
                          permissions=['geolocation'] if con_ubicacion else [])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""if (!sessionStorage.getItem('humo.255')) {{ sessionStorage.setItem('humo.255', '1');
      localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]'); }}""")
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    ev = pag.evaluate
    pulsar = (lambda sel: tocar(pag, sel)) if movil else pag.click
    cerca = lambda p, q: len(p) == len(q) and all(abs(x[0] - y[0]) < 1e-9 and abs(x[1] - y[1]) < 1e-9 for x, y in zip(p, q))

    def abrir(fila):
        """Abre la opción de la fila y devuelve sus tramos a pie dibujados."""
        pulsar(f'#adv-fila-{fila}')
        pag.wait_for_selector(f'#adv-det-{fila} .adv-pasos', timeout=3000)
        return ev(JS_PIE_255)
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pulsar('.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        pulsar('#adv-sug-hasta .lugar-sug')
        if not con_ubicacion:
            pag.wait_for_selector('#adv-desde', state='visible', timeout=3000)
            pag.fill('#adv-desde', 'oke')
            pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
            pulsar('#adv-sug-desde .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 2", timeout=8000)
        # La lista va por llegada: la buena (18:26) primero, la del trazado malo (18:36) después
        pies = abrir(0)
        if not pies or not cerca(pies[0], trazado):
            fallos.append(f'{donde}: el tramo a pie con trazado no sigue sus puntos ({pies[:1]} en vez de {trazado})')
        if movil:
            try:
                pag.wait_for_function(f'() => {{ const m = ({JS_VIAJE_A_LA_VISTA})(); return m.n >= 4 && !m.fuera.length; }}', timeout=5000)
            except PlaywrightTimeout:
                fallos.append(f'{donde}: el rodeo a pie no queda a la vista entre la cabecera y la hoja: {ev(JS_VIAJE_A_LA_VISTA)}')
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-pie-{lengua}-{ancho}-{"ubic" if con_ubicacion else "sin"}-trazado.png')
        pies = abrir(1)
        if not pies or not cerca(pies[0], recta):
            fallos.append(f'{donde}: con un trazado malo, el tramo a pie no vuelve a la recta ({pies[:1]} en vez de {recta})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# Intervalos de 30 s vivos en la página (los de la revisión de la lista, #236): se espían setInterval y clearInterval
JS_ESPIAR_INTERVALOS = """() => {
  const poner = window.setInterval, quitar = window.clearInterval;
  window.__revisiones = new Set();
  window.setInterval = (f, ms, ...r) => { const id = poner(f, ms, ...r); if (ms === 30000) window.__revisiones.add(id); return id; };
  window.clearInterval = (id) => { window.__revisiones.delete(id); return quitar(id); };
}"""

# #236: todo lo que se mide de la lista y de ↻ para comparar antes y después de que caduquen opciones
JS_LISTA_QUIETA = """() => {
  const caja = (el) => { const r = el?.getBoundingClientRect(); return r ? { top: r.top, left: r.left, right: r.right, bottom: r.bottom, width: r.width, height: r.height } : null; };
  const cuerpo = document.querySelector('#hoja-cuerpo'), c = cuerpo.getBoundingClientRect(), barra = document.querySelector('.barra-pestanas')?.getBoundingClientRect();
  const arriba = Math.max(c.top, 0), abajo = Math.min(c.bottom, barra && barra.height ? barra.top : innerHeight, innerHeight);
  const filas = [...document.querySelectorAll('#adv-lista > li')].map((li) => {
    const r = li.getBoundingClientRect(), f = li.querySelector('.adv-fila');
    // Lo que se ve de la fila: el centro y las cuatro esquinas (4 px hacia dentro) caen en ella, nada la tapa
    const t = Math.max(r.top, arriba) + 4, b = Math.min(r.bottom, abajo) - 4, l = r.left + 4, d = r.right - 4;
    const puntos = b - t > 10 ? [[(l + d) / 2, (t + b) / 2], [l, t], [d, t], [l, b], [d, b]] : [];
    const tapada = puntos.filter(([x, y]) => !(document.elementFromPoint(x, y)?.closest('#adv-lista > li') === li)).map((p) => p.map(Math.round));
    const l3 = f.querySelector('.adv-llega'), aviso = l3?.querySelector('.adv-caducada'), ra = caja(aviso), rl = caja(l3);
    return { top: r.top, height: r.height, pasada: f.classList.contains('adv-pasada'), placas: f.querySelector('.adv-placas')?.textContent.trim() || '',
      tachada: getComputedStyle(f.querySelector('.adv-sal time') || f).textDecorationLine.includes('line-through'),
      aviso: aviso ? aviso.textContent : '', avisoFuera: !!(ra && rl && (ra.right > rl.right + 1 || ra.bottom > rl.bottom + 1 || ra.left < rl.left - 1)),
      l3Desborda: !!(l3 && l3.scrollWidth > l3.clientWidth + 1), tapada };
  });
  const flotan = [...document.querySelectorAll('#adv-viaje, #adv-viaje *')].filter((e) => ['fixed', 'sticky'].includes(getComputedStyle(e).position)).map((e) => e.id || e.className);
  const b = document.querySelector('#adv-actualizar');
  return { filas, flotan, asa: document.querySelector('#hoja-asa').getBoundingClientRect().height, scroll: cuerpo.scrollTop,
    activo: document.activeElement?.id || document.activeElement?.tagName, boton: b && b.checkVisibility() ? caja(b) : null,
    caducada: !!b?.classList.contains('caducada'), nombre: b?.getAttribute('aria-label'), ocupado: b?.getAttribute('aria-busy'),
    titulo: caja(document.querySelector('#resumen')), sub: caja(document.querySelector('#subresumen')),
    oido: document.querySelector('#adv-caduca')?.textContent || '', avisos: window.__avisos ?? -1, revisiones: window.__revisiones ? window.__revisiones.size : -1 };
}"""


def comprobar_salida_pasada(nav, base, cache, lengua, ancho=360, grande=False, capturas=None):
    """#236: la lista de «¿A dónde vas?» envejece sin moverse ni taparse. Cuatro opciones (con etiqueta, con la L3 larga, una más
    tarde y una a pie), una abierta, la hoja desplazada y el foco en una fila. A los 10 min caducan las dos primeras; a los 20,
    todas las de vehículo (la de andar nunca). En cada momento, cada fila tiene el mismo sitio y alto, nada la tapa ni flota, el
    aviso cabe en su L3, la hora de salir se tacha y ↻ (44×44, en la cabecera) tiene la misma caja y solo cambia de color. El lector
    oye el aviso una vez y la lista no se pide sola. ↻ deja la lista vieja hasta que llega la nueva, que sale sin marcas y con el foco
    en la nota. En segundo plano no se revisa; tras ✕ no queda ninguna revisión."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'salida pasada ({lengua}, {ancho} px{", letra grande" if grande else ""})'
    pedidas, retenidas = [], []

    def plan(q):
        m = int(q['hora'][:2]) * 60 + int(q['hora'][3:])
        mas = lambda n: f'{(m + n) // 60:02d}:{(m + n) % 60:02d}'
        its = [adv_itinerario(mas(5), mas(8), mas(22), '28', '#2b8a3e', 'Dbus') | {'etiqueta': 'la más directa'},    # L3 larga (dos líneas con letra grande)
               adv_andando(q['hora'], mas(45)),
               adv_itinerario(mas(15), mas(18), mas(35), 'E21'),
               adv_itinerario(mas(2), mas(6), mas(20), 'BU08') | {'etiqueta': 'la más rápida'}]
        return json.dumps({'fecha': q.get('fecha'), 'hora': q['hora'], 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                           'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None, 'itinerarios': its})

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        if ruta == '/api/plan/planificar':
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
            pedidas.append(q)
            if len(pedidas) == 2:              # la de ↻: se retiene para ver que la lista vieja sigue mientras llega
                retenidas.append((route, q))
                return None
            return route.fulfill(status=200, content_type='application/json', body=plan(q))
        cuerpo = {'lugares': ADV_DESTINOS} if ruta == '/api/plan/lugares' else SALIDAS.get(ruta)
        if cuerpo is None:
            return route.fulfill(status=404, content_type='application/json', body='{}')
        return route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    ctx = nav.new_context(viewport={'width': ancho, 'height': 740}, is_mobile=True, has_touch=True, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    pag.clock.install(time=datetime(hoy.year, hoy.month, hoy.day, 11, 0, tzinfo=ZoneInfo('Europe/Madrid')))   # corre solo; fast_forward salta
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.textoGrande', '{"si" if grande else "no"}');""")
    ev = pag.evaluate

    def oculta(si):
        ev("(si) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => si }); document.dispatchEvent(new Event('visibilitychange')); }", si)

    def foto(nombre):
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-236-{lengua}-{ancho}{"-grande" if grande else ""}-{nombre}.png')

    def pisa(a, b):
        return a and b and a['width'] and b['width'] and a['left'] < b['right'] - 1 and b['left'] < a['right'] - 1 and a['top'] < b['bottom'] - 1 and b['top'] < a['bottom'] - 1

    def comparar(paso, antes, ahora, pasadas):
        """Lo que no puede cambiar al caducar opciones, y cómo debe verse cada fila (`pasadas`: placas de las que ya pasaron)."""
        for i, (a, b) in enumerate(zip(antes['filas'], ahora['filas'])):
            if abs(a['top'] - b['top']) > 0.5 or abs(a['height'] - b['height']) > 0.5:
                fallos.append(f'{donde}: {paso}: la fila {i} se ha movido o ha cambiado de alto (top {a["top"]:.1f} → {b["top"]:.1f}, alto {a["height"]:.1f} → {b["height"]:.1f})')
        for clave in ('asa', 'scroll', 'activo'):
            if abs(antes[clave] - ahora[clave]) > 0.5 if isinstance(antes[clave], (int, float)) else antes[clave] != ahora[clave]:
                fallos.append(f'{donde}: {paso}: ha cambiado {clave} ({antes[clave]} → {ahora[clave]})')
        # ↻ va dentro de la hoja (#387): con Texto grande crece con ella (44 × 1,2); nunca por debajo de 44
        if not ahora['boton'] or not 43.5 <= ahora['boton']['width'] <= 56 or not 43.5 <= ahora['boton']['height'] <= 56 \
                or any(abs(antes['boton'][k] - ahora['boton'][k]) > 0.5 for k in ('top', 'left')):
            fallos.append(f'{donde}: {paso}: ↻ debe medir de 44 a 56 px y no moverse ({antes["boton"]} → {ahora["boton"]})')
        if pisa(ahora['boton'], ahora['titulo']) or pisa(ahora['boton'], ahora['sub']):
            fallos.append(f'{donde}: {paso}: ↻ se solapa con el título ({ahora["boton"]}, {ahora["titulo"]}, {ahora["sub"]})')
        if any(abs(antes['titulo'][k] - ahora['titulo'][k]) > 0.5 for k in ('width', 'height')):
            fallos.append(f'{donde}: {paso}: el título se parte distinto ({antes["titulo"]} → {ahora["titulo"]})')
        if ahora['flotan']:
            fallos.append(f'{donde}: {paso}: hay algo fijo o pegado (sticky) dentro del viaje: {ahora["flotan"]}')
        texto = ev("t('Hora de salir pasada')")
        for f in ahora['filas']:
            if f['tapada']:
                fallos.append(f'{donde}: {paso}: algo tapa la fila {f["placas"] or "a pie"} en {f["tapada"]}')
            debe = f['placas'] in pasadas
            if f['pasada'] != debe or f['tachada'] != debe or f['aviso'] != (texto if debe else ''):
                fallos.append(f'{donde}: {paso}: la fila {f["placas"] or "a pie"} debía {"" if debe else "no "}estar pasada, tachada y con «{texto}»: {f}')
            if f['avisoFuera'] or f['l3Desborda']:
                fallos.append(f'{donde}: {paso}: «{texto}» no cabe en la L3 de {f["placas"]}: {f}')
        if ahora['caducada'] != bool(pasadas):
            fallos.append(f'{donde}: {paso}: ↻ debía estar {"caducado" if pasadas else "fresco"}')

    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        ev(JS_ESPIAR_INTERVALOS)
        ev("""() => { window.__avisos = 0; new MutationObserver(() => { if (document.querySelector('#adv-caduca').textContent) window.__avisos++; })
          .observe(document.querySelector('#adv-caduca'), { childList: true, characterData: true, subtree: true }); }""")
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('.cerca-marca', timeout=5000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 4", timeout=8000)
        orden = [f['placas'] for f in ev(JS_LISTA_QUIETA)['filas']]
        if orden != ['BU08', '28', 'E21', '']:
            fallos.append(f'{donde}: las opciones van por llegada (BU08, 28, E21, a pie): {orden}')
        # Una fila abierta (la del E21), el foco en ella y la hoja desplazada: nada de eso puede cambiar al caducar
        tocar(pag, '#adv-fila-2')
        pag.wait_for_selector('#adv-det-2 .adv-pasos', timeout=3000)
        pag.wait_for_timeout(700)
        ev("document.querySelector('#adv-fila-2').focus({ preventScroll: true }); const c = document.querySelector('#hoja-cuerpo'); if (c.scrollTop < 8) c.scrollTop += 8;")
        pag.wait_for_timeout(200)
        t0 = ev(JS_LISTA_QUIETA)
        if t0['scroll'] <= 0:
            fallos.append(f'{donde}: la prueba necesita la hoja desplazada (scrollTop {t0["scroll"]})')
        comparar('recién pedida', t0, t0, [])
        if t0['revisiones'] != 1 or t0['nombre'] != ev("t('Actualizar')"):
            fallos.append(f'{donde}: recién pedida, una revisión viva y ↻ con su nombre ({t0["revisiones"]}, {t0["nombre"]})')
        foto('t0')
        pag.clock.fast_forward(10 * 60_000)        # 11:10: caducan la del BU08 (sal 11:02) y la del 28 (sal 11:05)
        pag.wait_for_timeout(300)
        t10 = ev(JS_LISTA_QUIETA)
        comparar('a los 10 min', t0, t10, ['BU08', '28'])
        if t10['nombre'] != ev("t('Actualizar. Hay opciones con la hora de salir pasada')"):
            fallos.append(f'{donde}: ↻ caducado debe decir al lector que hay opciones pasadas ({t10["nombre"]})')
        if lengua != 'es':
            fallos.extend(f'{donde}: sin traducir: «{x}»' for x in ev(JS_VISIBLE, CASTELLANO.pattern))
        foto('t10')
        pag.clock.fast_forward(10 * 60_000)        # 11:20: todas las de vehículo; la de andar nunca
        pag.wait_for_timeout(300)
        t20 = ev(JS_LISTA_QUIETA)
        comparar('a los 20 min', t0, t20, ['BU08', '28', 'E21'])
        if t20['oido'] != ev("t('Algunas opciones ya no dan tiempo.')") or t20['avisos'] != 1:
            fallos.append(f'{donde}: el lector debe oír una sola vez que hay opciones que ya no dan tiempo ({t20["oido"]!r}, {t20["avisos"]} avisos)')
        if len(pedidas) != 1:
            fallos.append(f'{donde}: la lista no se vuelve a pedir sola ({len(pedidas)} peticiones)')
        foto('t20')
        # ↻: mientras llega la nueva, la vieja sigue y ↻ está ocupado; después, sin marcas, ↻ fresco y el foco en la nota
        tocar(pag, '#adv-actualizar')
        for _ in range(50):
            if retenidas:
                break
            pag.wait_for_timeout(100)
        e = ev(JS_LISTA_QUIETA)
        if not retenidas or len(e['filas']) != 4 or e['ocupado'] != 'true':
            fallos.append(f'{donde}: mientras se actualiza, la lista vieja sigue y ↻ está ocupado ({len(e["filas"])} filas, aria-busy {e["ocupado"]})')
        if retenidas:
            route, q = retenidas.pop()
            route.fulfill(status=200, content_type='application/json', body=plan(q))
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 4 && !document.querySelector('.adv-pasada') && !document.querySelector('#adv-actualizar').ariaBusy", timeout=8000)
        e = ev(JS_LISTA_QUIETA)
        if pedidas[-1].get('hora') != '11:20' or e['caducada'] or e['activo'] != 'adv-nota' or e['revisiones'] != 1:
            fallos.append(f'{donde}: ↻ pide desde las 11:20 y deja la lista sin marcas, ↻ fresco, el foco en la nota y una revisión ({pedidas[-1:]}, {e["caducada"]}, {e["activo"]}, {e["revisiones"]})')
        foto('actualizada')
        # En segundo plano no hay revisión; al volver (11:26: la del BU08 salía a las 11:22) se marca en el acto
        oculta(True)
        if ev(JS_LISTA_QUIETA)['revisiones'] != 0:
            fallos.append(f'{donde}: con la app en segundo plano la revisión sigue viva')
        pag.clock.fast_forward(6 * 60_000)
        pag.wait_for_timeout(200)
        if ev(JS_LISTA_QUIETA)['filas'][0]['pasada']:
            fallos.append(f'{donde}: en segundo plano no debe revisarse')
        oculta(False)
        pag.wait_for_timeout(200)
        e = ev(JS_LISTA_QUIETA)
        if not e['filas'][0]['pasada'] or e['revisiones'] != 1:
            fallos.append(f'{donde}: al volver a primer plano se marca en el acto y vuelve una sola revisión ({e["filas"][0]}, {e["revisiones"]})')
        tocar(pag, '#adv-hasta')
        tocar(pag, '#adv-borrar')
        pag.wait_for_selector('#adv-viaje', state='hidden', timeout=3000)
        e = ev(JS_LISTA_QUIETA)
        if e['revisiones'] != 0 or e['boton']:
            fallos.append(f'{donde}: al cerrar el viaje no queda revisión ni ↻ ({e["revisiones"]}, {e["boton"]})')
        pag.clock.fast_forward(60_000)
        pag.wait_for_timeout(200)
        if len(pedidas) != 2:
            fallos.append(f'{donde}: tras cerrar el viaje no debe pedirse nada ({len(pedidas)} peticiones)')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_reintentos_plan(nav, base, cache, lengua, modo):
    """#203: los reintentos de planifica.js tienen tope. `modo='lejos'`: la respuesta habla de otro sitio (a más de 1 km del
    destino elegido); se repite UNA vez con coordenadas y se pintan sus opciones. `modo='404'`: el planificador no encuentra el id del destino;
    se repite UNA vez con coordenadas (lat,lon de 5 decimales como mucho) y, si vuelve a dar 404, «No se pudo calcular el
    viaje.» sin una tercera petición. `modo='503'`: «se está preparando» sin fin; 1 + MAX_REINTENTOS (8) peticiones y el
    aviso «El planificador no responde…». El reloj de la página es falso: las esperas entre reintentos se saltan."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'reintentos del viaje ({lengua}, {modo})'
    pedidas = []
    coord = re.compile(r'^-?\d+\.\d{1,5},-?\d+\.\d{1,5}$')

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        if ruta == '/api/plan/planificar':
            pedidas.append({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()})
            if modo == '404':
                return route.fulfill(status=404, content_type='application/json', body='{"detail":"Lugar desconocido"}')
            if modo == 'lejos':      # el id L1 es otro sitio en la red de ese día (a 11 km); con coordenadas, el bueno
                d = ADV_DESTINOS[0]
                hasta = {'nombre': 'Aristegi', 'lat': d['lat'] + 0.1, 'lon': d['lon']} if pedidas[-1].get('hasta') == 'L1' else {'nombre': 'y', 'lat': d['lat'], 'lon': d['lon']}
                return route.fulfill(status=200, content_type='application/json', body=json.dumps(
                    {'fecha': pedidas[-1].get('fecha'), 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]}, 'hasta': hasta,
                     'tiempo_real': None, 'itinerarios': [adv_itinerario('18:00', '18:05', '18:20', '28', '#2b8a3e')]}))
            return route.fulfill(status=503, headers={'Retry-After': '3'}, content_type='application/json',
                                 body=json.dumps({'detail': 'La red de ese día aún se está preparando'}))
        cuerpo = {'lugares': ADV_DESTINOS} if ruta == '/api/plan/lugares' else SALIDAS.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    ctx = nav.new_context(viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    pag.clock.install(time=datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))   # corre solo; fast_forward salta
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]');""")
    ev = pag.evaluate
    nota = lambda: ev("document.querySelector('#adv-nota').textContent")

    def esperar(n, paso):
        for _ in range(80):
            if len(pedidas) >= n:
                return True
            pag.wait_for_timeout(100)
        fallos.append(f'{donde}: {paso}: se esperaban {n} peticiones a planificar y hay {len(pedidas)} (nota «{nota()}»)')
        return False

    def sin_mas(n, paso):
        pag.clock.fast_forward(60_000)        # más que la espera más larga (30 s): si quedara un reintento, ya habría salido
        pag.wait_for_timeout(400)
        if len(pedidas) != n:
            fallos.append(f'{donde}: {paso}: debía quedarse en {n} peticiones y hay {len(pedidas)}')

    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('.cerca-marca', timeout=5000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        if modo == 'lejos':
            if esperar(2, 'respuesta de otro sitio'):
                if not (coord.match(pedidas[1].get('hasta', '')) and pedidas[0].get('hasta') == 'L1'):
                    fallos.append(f'{donde}: con la respuesta a 11 km debía repetirse con las coordenadas del destino ({pedidas[:2]})')
                try:
                    pag.wait_for_selector('#adv-lista .adv-fila', timeout=5000)
                except PlaywrightTimeout:
                    fallos.append(f'{donde}: tras repetir con coordenadas no salen opciones («{nota()}»)')
                sin_mas(2, 'tras repetir con coordenadas')
        elif modo == '404':
            if esperar(2, 'tras el 404'):
                p1, p2 = pedidas[0], pedidas[1]
                if p1.get('hasta') != 'L1':
                    fallos.append(f'{donde}: la primera petición debía ir con el id del lugar ({p1})')
                if not (coord.match(p2.get('desde', '')) and coord.match(p2.get('hasta', ''))):
                    fallos.append(f'{donde}: el reintento debía ir con lat,lon (5 decimales como mucho) en desde y hasta ({p2})')
                if not coord.match(p1.get('desde', '')):
                    fallos.append(f'{donde}: tu posición sale con más de 5 decimales ({p1})')
                no_se = ev("t('No se pudo calcular el viaje.')")
                try:
                    pag.wait_for_function("(t) => document.querySelector('#adv-nota').textContent === t", arg=no_se, timeout=5000)
                except PlaywrightTimeout:
                    fallos.append(f'{donde}: tras el segundo 404 debía decir «{no_se}» («{nota()}»)')
                sin_mas(2, 'tras el segundo 404')
        else:
            for k in range(1, 9):
                if not esperar(k, f'reintento {k - 1}'):
                    break
                pag.clock.fast_forward(31_000)
            if esperar(9, 'último reintento'):
                no_responde = ev("t('El planificador no responde. Inténtalo de nuevo en unos segundos.')")
                try:
                    pag.wait_for_function("(t) => document.querySelector('#adv-nota').textContent === t", arg=no_responde, timeout=5000)
                except PlaywrightTimeout:
                    fallos.append(f'{donde}: tras 8 reintentos debía decir «{no_responde}» («{nota()}»)')
                sin_mas(9, 'tras 1 + 8 peticiones')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_viaje_largo(nav, base, cache, lengua, ancho, alto, grande=False, hasta=(43.1352, -2.0782), nombre='Tolosa', lento=False, gesto=None, ver=False):
    """#203: un viaje largo (Donostia → Tolosa, ~20 km de norte a sur) en el móvil. Sin tocar nada, la salida y el destino quedan
    entre la cabecera y la hoja (con un zoom menos o la hoja más baja), también con una opción abierta; al cerrar el viaje vuelven
    el zoom mínimo y los límites del mapa de siempre. Con `hasta` más lejos (Oñati, ~45 km) la hoja tiene que bajar más.
    `lento`: con 6000 paradas más en su grupo y la CPU 8 veces más lenta (un móvil corriente con datos reales), ninguna se pierde
    al abrir y cerrar el viaje (rehacer la rejilla por trozos las perdía).
    `gesto` ('zoom' o 'ubicacion'): con la hoja tardando en bajar (un móvil cargado), acercar o pulsar ⌖ antes de que acabe; al
    acabar, el mapa no vuelve al viaje (los reencuadres pendientes se cancelan con cualquier gesto).
    `ver`: con una opción abierta, «Ver en el mapa» pliega la hoja y el viaje sigue entero entre la cabecera y la hoja (con la hoja
    plegada cabe sin alejar más, y setMinZoom acercaba con animación sobre el centro viejo: la salida quedaba bajo la cabecera)."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'viaje largo a {nombre} ({lengua}, {ancho}×{alto}{", letra grande" if grande else ""}{", CPU lenta" if lento else ""}{f", gesto {gesto}" if gesto else ""}{", ver en el mapa" if ver else ""})'
    tolosa = hasta
    destino = {**ADV_DESTINOS[0], 'nombre': f'{nombre} Geltokia', 'lat': tolosa[0], 'lon': tolosa[1]}

    def it():
        a, b = ORIGEN, tolosa
        medio = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 0.02)
        lugar = lambda n, q: {'id': n, 'nombre': n, 'lat': q[0], 'lon': q[1]}
        return {'salida': '18:05', 'llegada': '18:50', 'duracion_min': 45, 'transbordos': 0, 'caminando_m': 300, 'con_tiempo_real': 0, 'vehiculos': 1, 'etiqueta': None,
                'tramos': [{'tipo': 'pie', 'desde': lugar('origen', a), 'hasta': lugar('Boulevard', a), 'salida': '18:05', 'llegada': '18:08', 'minutos': 3, 'metros': 200, 'trazo': [list(a), list(a)]},
                           {'tipo': 'viaje', 'desde': lugar('Boulevard', a), 'hasta': lugar('Tolosa', b), 'salida': '18:08', 'llegada': '18:48', 'minutos': 40, 'modo': 'bus',
                            'modo_texto': 'Bus', 'linea': 'TO01', 'color': '#c62828', 'operador': 'Lurraldebus', 'destino_linea': 'Tolosa', 'paradas': 14,
                            'trazo': [list(a), list(medio), list(b)], 'intermedias': [], 'tiempo_real': None},
                           {'tipo': 'pie', 'desde': lugar('Tolosa', b), 'hasta': lugar('destino', b), 'salida': '18:48', 'llegada': '18:50', 'minutos': 2, 'metros': 100, 'trazo': [list(b), list(b)]}]}

    def api(route):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta == '/api/plan/planificar':
            cuerpo = {'fecha': '2099-01-01', 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': tolosa[0], 'lon': tolosa[1]}, 'tiempo_real': None, 'itinerarios': [it(), it()]}
        else:
            cuerpo = {'lugares': [destino]} if ruta == '/api/plan/lugares' else SALIDAS.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=True, has_touch=True, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    if not lento:      # con el reloj fijo, Date.now no avanza y markercluster nunca trocea (justo lo que se quiere probar)
        pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.textoGrande', '{"si" if grande else "no"}');""")
    ev = pag.evaluate
    limites = "(() => { const b = window.mapa.options.maxBounds; return [window.mapa.getMinZoom(), b && b.toBBoxString()]; })()"
    js_puntos = """() => {
      const r = (s) => document.querySelector(s)?.getBoundingClientRect();
      const cab = r('.cabecera'), hoja = r('#hoja-buses');
      const arriba = cab && cab.height ? cab.bottom : 0, abajo = hoja && hoja.height ? hoja.top : innerHeight;
      const ps = [...document.querySelectorAll('.leaflet-planPuntos-pane path')].map((p) => p.getBoundingClientRect()).filter((b) => b.width);
      // Que nada de la interfaz lo tape (⌖, la «i», + y −): las marcas del viaje no reciben toques (interactive: false), así que en
      // su centro elementFromPoint da lo que hay debajo; si es un botón o un control, el punto no se ve
      const tapa = (b) => { const e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
        return e && (!e.closest('#mapa') || e.closest('.leaflet-control-container')) ? (e.closest('[id], .leaflet-control')?.id || e.closest('.leaflet-control')?.className || e.tagName) : null; };
      return { arriba: Math.round(arriba), abajo: Math.round(abajo), n: ps.length,
        fuera: ps.filter((b) => b.top < arriba - 1 || b.bottom > abajo + 1 || b.left < -1 || b.right > innerWidth + 1).map((b) => [b.top, b.bottom, b.left, b.right].map(Math.round)),
        tapados: ps.map(tapa).filter(Boolean) };
    }"""

    def a_la_vista(paso, minimo):
        pag.wait_for_timeout(900)        # la hoja baja (0,2 s), puede bajar otra vez si el viaje no cabe, y se reencuadra
        m = ev(js_puntos)
        if m['n'] < minimo or m['fuera'] or m['tapados']:
            fallos.append(f'{donde}: la salida o el destino no quedan entre la cabecera y la hoja ({paso}): {m}')

    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('.cerca-marca', timeout=5000)
        # Como en el iPhone en el centro de Donostia: Cerca de cerca (zoom 16, con las paradas y estaciones en su grupo). Bajar de
        # golpe al zoom del viaje rompía markercluster (sin rejilla bajo el zoom mínimo con que se creó) y salía «no responde»
        ev("window.mapa.setView([%f, %f], 16, { animate: false })" % ORIGEN)
        pag.wait_for_timeout(300)
        if lento:       # 6000 paradas más (como los datos reales) y la CPU de un móvil corriente
            ev("""(() => { const ms = []; for (let i = 0; i < 6000; i++) ms.push(L.marker([43.20 + (i % 80) * 0.002, -2.10 + Math.floor(i / 80) * 0.002]));
              estado.grupoParadas.addLayers(ms); })()""")
            pag.wait_for_function("estado.grupoParadas.getLayers().length > 6000", timeout=30000)
            pag.wait_for_timeout(1500)
        cuantas = "estado.grupoParadas.getLayers().length"
        paradas_antes = ev(cuantas)
        cdp = None
        if lento:
            cdp = ctx.new_cdp_session(pag)
            cdp.send('Emulation.setCPUThrottlingRate', {'rate': 8})
        antes = ev(limites)
        vista_antes = ev("[window.mapa.getCenter().lat.toFixed(4), window.mapa.getCenter().lng.toFixed(4), window.mapa.getZoom()]")
        marcas = "[...document.querySelectorAll('.leaflet-marker-pane > *')].filter((e) => e.checkVisibility()).length"
        marcas_antes = ev(marcas)
        if gesto:       # la hoja empieza a bajar 2,5 s tarde, pasado el plazo de 2 s del reencuadre
            pag.add_style_tag(content='.hoja-buses { transition-delay: 2.5s !important; }')
        pag.fill('#adv-hasta', 'tol')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_selector('#adv-lista .adv-fila', timeout=8000)
        pag.wait_for_function("document.querySelectorAll('.leaflet-planPuntos-pane path').length >= 2", timeout=8000)
        if gesto:
            pag.wait_for_timeout(700)
            if gesto == 'zoom':
                ev("window.mapa.zoomIn(1, { animate: false })")     # lo mismo que + o un pellizco (sin dragstart)
            else:
                tocar(pag, '#btn-ubicacion')
            pag.wait_for_timeout(900)                              # ⌖ centra con animación; la hoja aún no ha bajado (2,7 s)
            tras = ev("[window.mapa.getZoom(), window.mapa.getCenter().lat.toFixed(4), window.mapa.getCenter().lng.toFixed(4)]")
            pag.wait_for_timeout(3500)                             # la hoja termina de bajar (2,5 s + 0,2 s) y algo más
            fin = ev("[window.mapa.getZoom(), window.mapa.getCenter().lat.toFixed(4), window.mapa.getCenter().lng.toFixed(4)]")
            if fin != tras:
                fallos.append(f'{donde}: al terminar de bajar la hoja el mapa deshace el gesto ({tras} → {fin})')
            ctx.close()
            print(f'{donde}: {len(fallos)} fallos', flush=True)
            return fallos
        a_la_vista('salida y destino', 2)
        # Con el mapa por debajo del zoom 11, los grupos de markercluster del mapa (paradas, autobuses) siguen admitiendo altas y
        # bajas: llegan autobuses nuevos y se van otros mientras el viaje está abierto
        roto = ev("""(() => { const r = []; window.mapa.eachLayer((g) => { if (!(g instanceof L.MarkerClusterGroup)) return;
          try { const m = L.marker(window.mapa.getCenter()); g.addLayer(m); g.removeLayer(m); } catch (e) { r.push(String(e)); } });
          // El de paradas está fuera del mapa por debajo de 15: se pone un momento (de una vez, sin trozos, para poder quitarlo enseguida)
          const g = estado.grupoParadas, ch = g?.options.chunkedLoading;
          if (g && !g._map) try { g.options.chunkedLoading = false; const m = L.marker(window.mapa.getCenter()); g.addTo(window.mapa).addLayer(m);
            g.removeLayer(m); g.remove(); } catch (e) { r.push('paradas: ' + e); } finally { g.options.chunkedLoading = ch; }
          return [window.mapa.getZoom(), r]; })()""")
        if roto[1]:
            fallos.append(f'{donde}: a zoom {roto[0]} los grupos de marcas fallan al añadir o quitar: {roto[1]}')
        nota = ev("document.querySelector('#adv-nota').textContent")
        if nota != ev("t('{n} opciones', { n: 2 })"):
            fallos.append(f'{donde}: con opciones, la nota debía decir cuántas hay y dice «{nota}»')
        # Con la caja en una línea (#387) las opciones van primero: la hoja empieza arriba, con la hora a la vista y la primera opción empezada
        primera = ev("""(() => { const c = document.querySelector('#hoja-cuerpo'), r = c.getBoundingClientRect(), f = document.querySelector('#adv-lista .adv-fila').getBoundingClientRect();
          return { scroll: c.scrollTop, arriba: Math.round(f.top - r.top), asoma: Math.round(r.bottom - f.top), corta: Math.round(f.bottom - r.bottom) }; })()""")
        if primera['scroll'] > 1 or primera['arriba'] < 0 or primera['asoma'] < 24:
            fallos.append(f'{donde}: la hoja no empieza arriba con la primera opción a la vista ({primera})')
        if primera['corta'] > 1:        # #439: a 360×640 la hoja bajaba tanto que la primera opción salía cortada
            fallos.append(f'{donde}: la primera opción no se ve entera antes de abrir ninguna ({primera})')
        tocar(pag, '#adv-fila-0')
        pag.wait_for_selector('#adv-det-0 .adv-pasos', timeout=3000)
        a_la_vista('opción abierta', 3)
        if ver:
            tocar(pag, '#adv-det-0 .adv-ver')
            pag.wait_for_timeout(600)                              # la hoja se pliega (0,2 s) y cualquier animación del mapa acaba
            a_la_vista('ver en el mapa', 3)
            ctx.close()
            print(f'{donde}: {len(fallos)} fallos', flush=True)
            return fallos
        # Ir al mapa y volver (#413): el viaje sigue tal como estaba, también el desplazamiento de la hoja (±2 px; a 375×667 la hoja en
        # «mitad baja» ya baja 14 px al abrir la opción: no es 0). Luego se cierra con ✕ y se sigue desde Cerca sin viaje
        desplazada_antes = ev("document.querySelector('#hoja-cuerpo').scrollTop")
        tocar(pag, '.pestana-app[data-vista="mapa"]')
        pag.wait_for_timeout(300)
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_timeout(500)
        if not ev("document.querySelector('#panel-cerca').classList.contains('viajando') && document.querySelectorAll('#adv-lista .adv-fila').length > 0"):
            fallos.append(f'{donde}: al volver a Cerca desde el mapa, el viaje se ha perdido')
        desplazada = ev("document.querySelector('#hoja-cuerpo').scrollTop")
        if abs(desplazada - desplazada_antes) > 2:
            fallos.append(f'{donde}: al volver a Cerca, la hoja no está donde la dejaste ({desplazada_antes} → {desplazada} px)')
        tocar(pag, '#adv-hasta')
        tocar(pag, '#adv-borrar')
        pag.wait_for_selector('#adv-viaje', state='hidden', timeout=3000)
        pag.wait_for_timeout(800)
        vista_antes = ev("[window.mapa.getCenter().lat.toFixed(4), window.mapa.getCenter().lng.toFixed(4), window.mapa.getZoom()]")
        marcas_antes = ev(marcas)
        pag.fill('#adv-hasta', 'tol')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_selector('#adv-lista .adv-fila', timeout=8000)
        tocar(pag, '#adv-hasta')
        tocar(pag, '#adv-borrar')
        pag.wait_for_selector('#adv-viaje', state='hidden', timeout=3000)
        if cdp:
            pag.wait_for_timeout(3000)
            cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1})
        pag.wait_for_timeout(1500)
        if ev(cuantas) != paradas_antes:
            fallos.append(f'{donde}: tras abrir y cerrar el viaje el grupo de paradas ha perdido marcas ({paradas_antes} → {ev(cuantas)})')
        if ev(limites) != antes:
            fallos.append(f'{donde}: al cerrar el viaje no vuelven el zoom mínimo y los límites del mapa ({antes} → {ev(limites)})')
        pag.wait_for_timeout(300)
        vista = ev("[window.mapa.getCenter().lat.toFixed(4), window.mapa.getCenter().lng.toFixed(4), window.mapa.getZoom()]")
        if vista != vista_antes:
            fallos.append(f'{donde}: al cerrar el viaje el mapa no vuelve a donde estabas ({vista_antes} → {vista})')
        # Y con las mismas marcas (paradas, autobuses y trenes): rehacer las rejillas de markercluster no pierde ninguna
        pag.wait_for_timeout(500)
        if ev(marcas) != marcas_antes or not marcas_antes:
            fallos.append(f'{donde}: al cerrar el viaje no vuelven las mismas marcas al mapa ({marcas_antes} → {ev(marcas)})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_alejar_cargando(nav, base, cache, lengua):
    """#203 (revisión de ae8c35b): acercar a 16 con las paradas sin cargar todavía en el mapa y alejar enseguida, con el reloj real y
    la CPU 8 veces más lenta (markercluster mete las marcas por trozos). Sin excepción de la página (sacar el grupo en el aviso del
    último trozo rompía su último paso: getMinZoom de null), al acabar el grupo queda fuera del mapa y no se pierde ninguna marca."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'alejar mientras cargan las paradas ({lengua}, 390×844, CPU lenta)'
    ctx = nav.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale=lengua)
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))

    def api(route):
        cuerpo = SALIDAS.get(re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0])
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo) if cuerpo is not None else '{}')
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    ev = pag.evaluate
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_function("window.mapa && window.estado && estado.grupoParadas", timeout=10000)
        ev("window.mapa.setView([43.3183, -1.9812], 12, { animate: false })")
        pag.wait_for_timeout(500)
        # Fuera del mapa, 6000 marcas más esperan a que el grupo entre (como las 2000 reales con un móvil corriente)
        ev("""(() => { const ms = []; for (let i = 0; i < 6000; i++) ms.push(L.marker([43.20 + (i % 80) * 0.002, -2.10 + Math.floor(i / 80) * 0.002]));
          estado.grupoParadas.addLayers(ms); })()""")
        antes = ev("estado.grupoParadas.getLayers().length")
        # Trozos pequeños (cada 200 marcas): la carga dura varios trozos aunque esta máquina sea rápida, y alejar cae a mitad
        ev("estado.grupoParadas.options.chunkInterval = 1")
        cdp = ctx.new_cdp_session(pag)
        cdp.send('Emulation.setCPUThrottlingRate', {'rate': 8})
        ev("window.mapa.setZoom(16, { animate: false })")       # entra el grupo y empieza a meter las marcas por trozos
        pag.wait_for_timeout(40)
        a_medias = ev("estado.grupoParadas.getLayers().length")   # con el grupo en el mapa, solo cuenta las ya metidas
        ev("window.mapa.setZoom(12, { animate: false })")       # y se aleja enseguida, como al pellizcar
        if a_medias >= antes:
            fallos.append(f'{donde}: la prueba no ha alejado a mitad de la carga ({a_medias} de {antes} marcas ya metidas)')
        pag.wait_for_function("!window.mapa.hasLayer(estado.grupoParadas)", timeout=60000)
        pag.wait_for_timeout(1500)
        cdp.send('Emulation.setCPUThrottlingRate', {'rate': 1})
        pag.wait_for_timeout(300)
        if ev("window.mapa.hasLayer(estado.grupoParadas)"):
            fallos.append(f'{donde}: a zoom 12 el grupo de paradas sigue en el mapa')
        despues = ev("estado.grupoParadas.getLayers().length")
        if despues != antes:
            fallos.append(f'{donde}: el grupo de paradas ha perdido marcas ({antes} → {despues})')
        # De vuelta a 16 están todas (más las estaciones de tren, que de cerca también entran en el grupo)
        ev("window.mapa.setZoom(16, { animate: false })")
        pag.wait_for_function(f"window.mapa.hasLayer(estado.grupoParadas) && estado.grupoParadas.getLayers().length >= {antes}", timeout=30000)
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_paradas_tras_cerca(nav, base, cache, lengua, capturas=None):
    """#215: en el móvil (390×844, con ubicación), Mapa en Urbieta a zoom 17 → Cerca → el centro a zoom 16 → Mapa → Urbieta a zoom 17.
    Con las paradas reales de Donostia, al volver se ven todas las del área visible sin mover el mapa (antes faltaba casi la mitad:
    markercluster, con animación, al acercar saltando a otra zona no metía las que ya iban sueltas fuera del encuadre de antes)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    urbieta, centro = (43.3150, -1.9810), (43.3218, -1.9850)
    filas = json.loads((Path(__file__).resolve().parent / 'paradas-donostia.json').read_text(encoding='utf-8'))['paradas']
    salidas = {**SALIDAS, '/api/plan/paradas': {'paradas': filas}}
    fallos, donde = [], f'paradas tras Cerca ({lengua}, 390×844, Urbieta a zoom 17)'
    ctx = nav.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale=lengua,
                          geolocation={'latitude': centro[0], 'longitude': centro[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200, content_type='application/json',
              body=json.dumps(salidas.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0], {}))))
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    # Paradas del grupo dentro del área visible y cuántas tienen su marca (suelta o en una pila) pintada en la página
    contar = """() => { const g = estado.grupoParadas, b = __mapa.getBounds(), dentro = g.getLayers().filter((m) => b.contains(m.getLatLng()));
      return { dentro: dentro.length, pintadas: dentro.filter((m) => g.getVisibleParent(m)?._icon?.isConnected).length }; }"""
    ver = lambda c, z: (pag.evaluate(f"__mapa.setView([{c[0]}, {c[1]}], {z}, {{animate: false}}); 0"), pag.wait_for_timeout(1500))
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        pag.wait_for_function("window.__mapa && window.estado && estado.grupoParadas", timeout=15000)
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_timeout(1000)
        ver(urbieta, 17)
        antes = pag.evaluate(contar)
        if antes['dentro'] < 10 or antes['pintadas'] != antes['dentro']:
            fallos.append(f'{donde}: al entrar, {antes["pintadas"]} de {antes["dentro"]} paradas pintadas')
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_function("document.body.dataset.vista === 'cerca'", timeout=3000)
        pag.wait_for_timeout(1500)
        ver(centro, 16)
        tocar(pag, '.pestana-app[data-vista="mapa"]')
        pag.wait_for_function("document.body.dataset.vista === 'mapa'", timeout=3000)
        pag.wait_for_timeout(800)
        ver(urbieta, 17)
        despues = pag.evaluate(contar)
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/{lengua}-urbieta-tras-cerca.png')
        if despues['pintadas'] != despues['dentro'] or despues['dentro'] != antes['dentro']:
            fallos.append(f'{donde}: al volver de Cerca, {despues["pintadas"]} de {despues["dentro"]} paradas pintadas '
                          f'(antes de Cerca, {antes["pintadas"]} de {antes["dentro"]})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos

# #139: accesibilidad para salir a las tiendas. axe-core solo en la prueba (de la caché del humo, nunca en la app)
AXE = 'https://unpkg.com/axe-core@4.10.3/axe.min.js'
# SHA-384 de ese fichero (comprobado en unpkg y en jsDelivr el 14/12/2026): un axe cambiado podría dar 0 violaciones
AXE_SHA384 = '17w4i/EfU4m8vRTTBQs69gAb/fjBpQi0/OOcQTspZXbRlDA0OcGoZX3ZUxQpgTYL'


def axe_verificado(cache: Path) -> str:
    """axe-core de la caché del humo, solo si su SHA-384 es el fijado; si no coincide, la prueba se para."""
    import base64
    import hashlib
    cuerpo = desde_cache(cache, AXE)
    huella = base64.b64encode(hashlib.sha384(cuerpo).digest()).decode()
    if huella != AXE_SHA384:
        raise RuntimeError(f'axe-core no coincide con el fijado (sha384-{huella}): no se usa')
    return cuerpo.decode()
# Lo pulsable que se mide; los enlaces dentro de un párrafo quedan fuera (WCAG 2.5.5 los exime) y las marcas del mapa tienen su prueba (#165)
JS_TACTILES = """() => {
  const sel = 'button, a[href], input:not([type=hidden]), select, summary, [role=button], [role=tab], [role=link], [tabindex]:not([tabindex="-1"])';
  const fuera = '.leaflet-marker-icon, .leaflet-marker-pane *, .leaflet-control-attribution a, .leaflet-control-attribution *';
  return [...document.querySelectorAll(sel)].filter((e) => e.checkVisibility({ visibilityProperty: true, opacityProperty: true })
      && !e.closest(fuera) && !e.closest('[inert], [aria-hidden=true]') && !(e.tagName === 'A' && e.closest('p, li.texto, .nota, .acerca-texto')))
    .map((e) => { const r = e.getBoundingClientRect();
      return { que: (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.')) + ' «' + (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 30) + '»',
        w: Math.round(r.width), h: Math.round(r.height) }; })
    .filter((m) => m.w > 0 && m.h > 0 && (m.w < 44 || m.h < 44));
}"""
# Lo que axe no mide: los bordes de control y los iconos (3:1, WCAG 1.4.11) y el texto de las pestañas sobre la barra translúcida
# (axe lo deja «incompleto»). El fondo es la mezcla de los fondos de los antepasados sobre blanco
JS_CONTRASTE = """() => {
  const rgba = (c) => { const m = c.match(/[\\d.]+/g); return m ? [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] : null; };
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
  const razon = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const sobre = (c, f) => [0, 1, 2].map((i) => c[i] * c[3] + f[i] * (1 - c[3]));
  const fondo = (e) => { const capas = []; for (let x = e; x; x = x.parentElement) { const c = rgba(getComputedStyle(x).backgroundColor); if (c && c[3] > 0) capas.push(c); if (c && c[3] === 1) break; }
    return capas.reverse().reduce((f, c) => sobre(c, f), [255, 255, 255]); };
  const nombre = (e) => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.')) + ' «' + (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 30) + '»';
  const visible = (e) => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && e.getBoundingClientRect().width > 0;
  const mal = [];
  for (const e of document.querySelectorAll('button, input:not([type=checkbox]):not([type=radio]), select, [role=tab]')) {
    if (!visible(e) || e.closest('.leaflet-marker-pane')) continue;
    const st = getComputedStyle(e), w = parseFloat(st.borderTopWidth), c = rgba(st.borderTopColor);
    if (!(w >= 1 && st.borderTopStyle !== 'none' && c && c[3] > 0)) continue;
    const f = fondo(e.parentElement), r = razon(sobre(c, f), f), propio = razon(fondo(e), f);
    if (r < 3 && propio < 3) mal.push(`borde de ${nombre(e)}: ${r.toFixed(2)}:1 (mínimo 3:1)`);
  }
  for (const v of document.querySelectorAll('button svg, .control svg')) {
    if (!visible(v)) continue;
    const pintado = [...v.querySelectorAll('path, circle, rect')].find((x) => getComputedStyle(x).fill !== 'none') || v, st = getComputedStyle(pintado);
    const c = rgba(st.fill !== 'none' ? st.fill : st.stroke); if (!c) continue;
    let degradado = false; for (let x = v.parentElement; x && x !== document.body; x = x.parentElement) { if (getComputedStyle(x).backgroundImage !== 'none') degradado = true; if (x.matches('button')) break; }
    if (degradado) continue;      // sobre un degradado (el disco de Dbus) no se puede medir así
    const f = fondo(v.parentElement), r = razon(sobre(c, f), f);
    if (r < 3) mal.push(`icono de ${nombre(v.closest('button') || v)}: ${r.toFixed(2)}:1 (mínimo 3:1)`);
  }
  for (const e of document.querySelectorAll('.pestana-app span')) {
    if (!visible(e)) continue;
    const r = razon(rgba(getComputedStyle(e).color), fondo(e));
    if (r < 4.5) mal.push(`texto de la pestaña «${e.textContent}»: ${r.toFixed(2)}:1 (mínimo 4,5:1)`);
  }
  return mal;
}"""
JS_AXE = """async () => { const r = await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    resultTypes: ['violations'] });
  return r.violations.map((v) => ({ id: v.id, impacto: v.impact, n: v.nodes.length, nodos: v.nodes.slice(0, 4).map((n) => n.target.join(' ') + (n.any[0]?.message ? ' — ' + n.any[0].message : '')) })); }"""


def comprobar_accesibilidad(nav, base, cache, lengua, ancho, capturas=None, informe=None):
    """#139: en Mapa, Cerca, «¿A dónde vas?» con opciones, ficha de parada, ficha de línea, Favoritos e Información, axe-core sin
    violaciones «serious» ni «critical» (WCAG 2.1 A y AA: contraste, nombres accesibles…) y todo lo pulsable de 44×44 px o más.
    Las «moderate» y «minor» no fallan: van a `informe` (una lista) para el PR."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde, movil = [], f'accesibilidad ({lengua}, {ancho} px)', ancho < 900

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS if q.get('q', '').lower().startswith('ama') else ADV_ORIGENES}
        elif ruta == '/api/plan/planificar':
            h = q.get('hora', '18:00')
            cuerpo = {'fecha': q.get('fecha'), 'hora': h, 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario(h, h, h, 'BU08'), adv_itinerario(h, h, h, '28', '#2b8a3e'), adv_andando(h, h)]}
        elif ruta == '/api/plan/favoritas':
            pedidas = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('l', [])
            modelo = SALIDAS[ruta]['favoritas'][0]
            cuerpo = {'favoritas': [{**modelo, 'operador': x.split(':')[0], 'linea': x.split(':')[1]} for x in pedidas]}
        elif ruta == '/api/plan/parada':       # colores de línea que con blanco no llegan a 4,5:1: la 29 de Dbus y un naranja
            cuerpo = {**SALIDAS[ruta], 'lineas': SALIDAS[ruta]['lineas'] + [
                {'grupo': 'dbus', 'linea': '29', 'destino': 'Intxaurrondo', 'color': None, 'operador_id': 'dbus',
                 'pasos': [{'minutos': 6, 'hora': '10:06', 'tiempo_real': False, 'viaje': 'v29', 'posicion': False}]},
                {'grupo': 'lurraldebus', 'linea': 'E21', 'destino': 'Hernani', 'color': '#ef6c00', 'operador_id': 'lurraldebus',
                 'pasos': [{'minutos': 8, 'hora': '10:08', 'tiempo_real': False, 'viaje': 'v21', 'posicion': False}]}]}
        elif ruta == '/api/datos':            # un bus de la 21 (naranja, tinta oscura): su número en el mapa, como su placa
            d = SALIDAS[ruta]
            cuerpo = {**d, 'lineas': d['lineas'] + ['21'], 'vehiculos': d['vehiculos'] + [{**d['vehiculos'][0], 'id': 'bus-21', 'viaje_id': 'v21b', 'linea': '21',
                                                                                             'lat': ORIGEN[0] - 0.0015, 'lon': ORIGEN[1] + 0.002, 'destino': 'Intxaurrondo'}]}
        elif ruta == '/api/parada':
            cuerpo = {**SALIDAS[ruta], 'grupos': SALIDAS[ruta]['grupos'] + [{'linea': '29', 'destino': 'Intxaurrondo', 'pasos': [{'minutos': 5, 'origen': 'gps'}]}]}
        else:
            cuerpo = SALIDAS.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      if (localStorage.getItem('plataforma.paradas') === null) localStorage.setItem('plataforma.paradas', JSON.stringify([{{id: 'euskotren:1', nombre: 'Amara',
        grupo: 'euskotren', tipo: 'tren', lat: {ORIGEN[0] + 0.001}, lon: {ORIGEN[1]}}}]));""")
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    ev = pag.evaluate
    pulsar = (lambda sel: tocar(pag, sel)) if movil else (lambda sel: pag.locator(sel).first.click(timeout=5000))

    def medir(pantalla):
        pag.wait_for_timeout(400)          # transiciones de la hoja (0,2 s)
        if not ev('!!window.axe'):
            pag.add_script_tag(content=axe_verificado(cache))
        for v in ev(JS_AXE):
            linea = f'{donde} {pantalla}: axe {v["impacto"]} {v["id"]} ×{v["n"]}: {v["nodos"]}'
            if v['impacto'] in ('serious', 'critical'):
                fallos.append(linea)
            elif informe is not None:
                informe.append(linea)
        fallos.extend(f'{donde} {pantalla}: contraste: {x}' for x in ev(JS_CONTRASTE))
        fallos.extend(f'{donde} {pantalla}: objetivo táctil de {m["w"]}×{m["h"]} px (mínimo 44×44): {m["que"]}' for m in ev(JS_TACTILES))
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-a11y-{lengua}-{ancho}-{pantalla}.png')

    def vista(v):
        pulsar(f'.pestana-app[data-vista="{v}"]')
        pag.wait_for_function('v => document.body.dataset.vista === v', arg=v, timeout=3000)
        pag.wait_for_load_state('networkidle')

    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_selector('.icono-parada.leaflet-marker-icon', timeout=8000)
        medir('mapa')
        esperar_mapa_quieto(pag)
        punto = ev("""(() => { const m = document.querySelector('#mapa').getBoundingClientRect();
          for (const i of document.querySelectorAll('.icono-parada.leaflet-marker-icon')) { const r = i.getBoundingClientRect();
            const x = r.x + r.width / 2, y = r.y + r.height / 2;
            if (x > 10 && x < innerWidth - 10 && y > m.y + 70 && y < innerHeight - 200 && i.contains(document.elementFromPoint(x, y))) return [x, y]; }
          return null; })()""")
        if not punto:
            raise PlaywrightTimeout('ninguna parada tocable en el mapa')
        (pag.touchscreen.tap if movil else pag.mouse.click)(*punto)
        if movil:        # en el móvil, la ficha sale en la hoja; en el ordenador, en una ventana sobre el mapa
            pag.wait_for_function("!document.querySelector('#hoja-parada').hidden", timeout=5000)
        else:
            pag.wait_for_selector('.leaflet-popup .popup-parada', timeout=5000)
        pag.wait_for_load_state('networkidle')
        medir('parada')
        pulsar('#hoja-parada-cerrar' if movil else '.leaflet-popup-close-button')
        vista('cerca')
        pag.wait_for_selector('.cerca-marca', timeout=5000)
        if ev("document.querySelector('#hoja-buses').dataset.abierta") != 'true':
            pulsar('#hoja-asa')
        medir('cerca')
        # El asa (#139, probador del PR #270; #349): en el móvil no tiene nombre propio (aria-label): se llama por lo que se ve más lo que
        # hará al tocarla (#hoja-accion, para el lector), y su estado es el de la lista; en el ordenador la lista no se oculta, así que ni
        # acción, ni estado, ni foco con el tabulador, y tocarla no cambia nada
        asa = "(() => { const a = document.querySelector('#hoja-asa'); return { nombre: a.getAttribute('aria-label'), estado: a.getAttribute('aria-expanded'), " \
              "tab: a.tabIndex, accion: document.querySelector('#hoja-accion').textContent.trim(), abierta: document.querySelector('#hoja-buses').dataset.abierta, " \
              "esperada: t({ barra: 'Mostrar la lista', reposo: (c => c.scrollHeight <= c.clientHeight + 1 ? 'Recoger la lista' : 'Ampliar la lista')(document.querySelector('#hoja-cuerpo')), " \
              "entera: 'Recoger la lista' }[document.querySelector('#hoja-buses').dataset.pos]) }; })()"     # #468: si todo cabe en el reposo, el asa lo recoge
        a1 = ev(asa)
        if movil and (a1['nombre'] is not None or a1['accion'] != a1['esperada'] or a1['estado'] != a1['abierta']):
            fallos.append(f'{donde}: el asa: nombre propio «{a1["nombre"]}», dice «{a1["accion"]}» (debe decir «{a1["esperada"]}») con aria-expanded={a1["estado"]} y la lista abierta={a1["abierta"]}')
        if not movil:
            pag.click('#hoja-asa')
            a2 = ev(asa)
            if any(x['nombre'] is not None or x['estado'] is not None or x['tab'] != -1 or x['accion'] for x in (a1, a2)):
                fallos.append(f'{donde}: en el ordenador la cabecera de la lista no se oculta y no debe anunciar nombre propio, estado ni foco: {a1} → {a2}')
            if not ev("document.querySelector('#hoja-cuerpo').checkVisibility()"):
                fallos.append(f'{donde}: en el ordenador, tocar la cabecera oculta la lista')
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        pulsar('#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length > 1", timeout=8000)
        medir('a-donde-vas')
        pulsar('#adv-fila-0')
        pag.wait_for_selector('#adv-det-0 .adv-pasos', timeout=3000)
        medir('a-donde-vas-opcion')
        vista('lineas')
        pulsar('.vl-linea[data-linea="E5"]')
        pag.wait_for_selector('#vl-fav', timeout=5000)
        pag.wait_for_load_state('networkidle')
        medir('linea')
        vista('favoritos')
        pag.wait_for_selector('#fav-paradas li.salida', timeout=5000)
        medir('favoritos')
        vista('info')
        medir('info')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se llega a todas las pantallas: {e}')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-a11y-{lengua}-{ancho}-error.png')
    ctx.close()
    return fallos


def main(argv=None) -> int:
    from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
    ap = argparse.ArgumentParser()
    ap.add_argument('--lengua', default='es', choices=['es', 'eu', 'en'])
    ap.add_argument('--con-ubicacion', action='store_true')
    ap.add_argument('--modo', default='todos', choices=['todos', 'directo', 'simulacion'])   # todos: una pasada por modo
    ap.add_argument('--cache', default=str(Path(tempfile.gettempdir()) / 'humo-cdn'))
    ap.add_argument('--junto-al-bus', action='store_true', help='fixture con una parada junto al bus: solo comprueba los toques a vehículos')
    ap.add_argument('--ancho', type=int, default=390, help='ancho del móvil simulado (360 y 390 en la revisión)')
    ap.add_argument('--texto-grande', action='store_true', help='con «Texto grande» activado (L1, #162)')
    ap.add_argument('--capturas', help='carpeta donde guardar una captura por pestaña')
    a = ap.parse_args(argv)
    if a.modo == 'todos' and a.junto_al_bus:
        # --junto-al-bus solo vale en directo (el bus está quieto): en simulación se mueve por su recorrido y el toque a su centro fallaba
        # (así «--junto-al-bus» sin --modo daba un fallo falso en el pase de simulación)
        return main([x for x in (sys.argv[1:] if argv is None else argv)] + ['--modo', 'directo'])
    if a.modo == 'todos':
        resto = [x for x in (sys.argv[1:] if argv is None else argv)]
        return max([main(resto + ['--modo', m]) for m in ('directo', 'simulacion')] + [main(resto + ['--modo', 'directo', '--junto-al-bus'])])
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    srv = servidor_estatico()
    base = f'http://127.0.0.1:{srv.server_port}'
    fallos, sin_dato, avisos_a11y = [], set(), []
    estado_humo = {'pasado': False, 'linea': 0, 'parada': 0, 'tramo': 0}
    if a.junto_al_bus:
        SALIDAS['/api/plan/paradas'] = {'paradas': SALIDAS['/api/plan/paradas']['paradas'] + [PARADA_JUNTO_AL_BUS]}
    salidas = {**SALIDAS, '/api/datos': {**SALIDAS['/api/datos'], **(SIMULACION if a.modo == 'simulacion' else {})}}

    def api(route):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if ruta == '/api/plan/linea':
            estado_humo['linea'] += 1
        if ruta in ('/api/plan/parada', '/api/plan/tramo'):
            estado_humo['parada' if ruta.endswith('parada') else 'tramo'] += 1
        if ruta == '/api/plan/linea' and 'linea=B2' in route.request.url:     # sin servicio en días: 404 como el servidor
            route.fulfill(status=404, content_type='application/json', body='{"detail":"Línea desconocida"}')
        elif ruta == '/api/plan/linea' and 'linea=B1' in route.request.url:   # hoy no circula: la ficha del próximo día
            ficha = {**salidas[ruta], 'linea': 'B1', 'nombre': '', 'fecha': '2099-01-03', 'servicio_hoy': False}
            route.fulfill(status=200, content_type='application/json', body=json.dumps(ficha))
        elif ruta == '/api/plan/favoritas':        # una entrada por línea pedida (`l=operador:linea`), como el servidor
            pedidas = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query).get('l', [])
            modelo = salidas[ruta]['favoritas'][0]
            route.fulfill(status=200, content_type='application/json', body=json.dumps(
                {'favoritas': [{**modelo, 'operador': x.split(':')[0], 'linea': x.split(':')[1]} for x in pedidas]}))
        elif ruta == '/api/plan/tramo' and 'lat=' not in route.request.url:        # sin posición: el recorrido según horario
            route.fulfill(status=200, content_type='application/json', body=json.dumps({**salidas[ruta], 'aproximado': True, 'programado': True}))
        elif ruta == '/api/plan/parada' and 'id=euskotren%3A2' in route.request.url:     # el andén 2 de Amara: sin salidas propias (no repite las del 1)
            route.fulfill(status=200, content_type='application/json', body=json.dumps({**salidas[ruta], 'lineas': []}))
        elif ruta == '/api/plan/parada' and estado_humo['pasado'] and 'id=euskotren' in route.request.url:     # el v1 ya pasó: sale otro
            ficha = json.loads(json.dumps(salidas[ruta]))
            ficha['lineas'][0]['pasos'] = [{'minutos': 9, 'hora': '10:13', 'tiempo_real': True, 'viaje': 'v2', 'posicion': True}]
            route.fulfill(status=200, content_type='application/json', body=json.dumps(ficha))
        elif ruta == '/api/plan/parada' and 'id=dbus%3A903' in route.request.url:     # PA2: una parada de la pila que no carga
            route.fulfill(status=503, content_type='application/json', body='{}')
        elif ruta == '/api/plan/parada' and 'id=renfe%3A1' in route.request.url:     # una parada sin salidas
            route.fulfill(status=200, content_type='application/json', body=json.dumps({**salidas[ruta], 'nombre': 'Donostia-Atotxa', 'lineas': []}))
        elif ruta in salidas:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(salidas[ruta]))
        else:
            sin_dato.add(ruta)
            route.fulfill(status=404, content_type='application/json', body='{}')

    with sync_playwright() as p:
        nav = p.chromium.launch()
        ctx = nav.new_context(
            viewport={'width': a.ancho, 'height': 800}, is_mobile=True, has_touch=True, locale=a.lengua,
            geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if a.con_ubicacion else None,
            permissions=['geolocation'] if a.con_ubicacion else [])
        pag = ctx.new_page()
        def consola(m):
            # Lo abortado a propósito fuera del servidor local (teselas, fuentes) no cuenta
            if m.type == 'error' and ('linea=B2' in m.location.get('url', '') or 'id=dbus%3A903' in m.location.get('url', '')):
                return   # el 404 del búho sin servicio y el 503 de la parada que no carga son lo que se prueba
            if m.type == 'error' and (m.location.get('url', '').startswith(base) or not m.location.get('url')
                                      or 'Failed to load resource' not in m.text):
                fallos.append(f'consola: {m.text} {m.location.get("url", "")}')
        pag.on('console', consola)
        pag.on('pageerror', lambda e: fallos.append(f'excepción: {e.stack or e}'))
        vigilar_invariante(pag, fallos, f'humo {a.lengua} {a.modo}')
        pag.route(CDN, lambda r: r.fulfill(
            body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        # Fuera del servidor local y del CDN no sale nada (teselas, fuentes...)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{a.lengua}')")
        if a.texto_grande:
            pag.add_init_script("localStorage.setItem('plataforma.textoGrande', 'si')")
        # A9-1 (#176): con `humo.fallo` en la sesión, la ubicación falla con el código 3 (fallo temporal); con ubicación, se siembra un «último lugar»
        # (tras tocar ⌖, #295) que no manda sobre el GPS ni se borra
        pag.add_init_script("if (sessionStorage.getItem('humo.fallo')) { const g = navigator.geolocation; g.watchPosition = (ok, err) => { setTimeout(() => err({ code: 3, message: 'humo' }), 200); return 1; }; "
                            "g.getCurrentPosition = (ok, err) => { setTimeout(() => err({ code: 3, message: 'humo' }), 200); }; "
                            "navigator.permissions.query = async () => ({ state: 'granted', addEventListener() {} }); }")      # #349: con permiso, falla igual
        if a.con_ubicacion:
            pag.add_init_script("if (!sessionStorage.getItem('humo.lugar')) { sessionStorage.setItem('humo.lugar', '1'); localStorage.setItem('plataforma.origen.modo', 'gps'); "
                                "localStorage.setItem('plataforma.cerca.punto', JSON.stringify("
                                f"{{lat: {ORIGEN[0] + 0.002}, lon: {ORIGEN[1]}, nombre: 'Centro del mapa', origen: 'centro'}})); }}")
        # El aviso de una vez («ahora están en Favoritos») ya visto, salvo cuando se prueba (comprobar_aviso_unico)
        pag.add_init_script("if (localStorage.getItem('plataforma.favoritos.visto') === null && !sessionStorage.getItem('humo.sinvisto')) localStorage.setItem('plataforma.favoritos.visto', 'si')")
        # Una parada ya guardada (Amara, a ~110 m): Tus paradas sale en Cerca aunque no haya ubicación
        pag.add_init_script("if (localStorage.getItem('plataforma.paradas') === null) localStorage.setItem('plataforma.paradas', JSON.stringify("
                            f"[{{id: 'euskotren:1', nombre: 'Amara', grupo: 'euskotren', tipo: 'tren', lat: {ORIGEN[0] + 0.001}, lon: {ORIGEN[1]}}}, "
                            f"{{id: 'renfe:1', nombre: 'Donostia-Atotxa', grupo: 'renfe', tipo: 'tren', lat: {ORIGEN[0] + 0.004}, lon: {ORIGEN[1]}}}]))")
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
            fallos += comprobar_fila_idioma(pag, '#bienvenida', a.lengua, a.capturas)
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
                # #317: siempre rotulada como grabación, en su idioma, empezando por los buses del mapa, con el día y la hora de la grabación:
                # los de su reloj (`reloj_utc`, que en el servidor recorre la grabación; aquí, el de los datos de prueba)
                aviso, rotulo = pag.inner_text('#modo'), GRABACION[a.lengua]
                dia = datetime.fromisoformat(SIMULACION['reloj_utc']).astimezone(ZoneInfo('Europe/Madrid')).strftime('%d/%m')
                if not aviso.startswith(rotulo) or dia not in aviso or '×10' not in aviso:
                    fallos.append(f'modo simulación: el aviso no dice «{rotulo}» con el día de la grabación ({dia}) ({aviso!r})')
                if pag.is_hidden('#marcador'):
                    fallos.append('modo simulación: el marcador no se muestra')
                fallos += comprobar_franja_grabacion(nav, base, cache, a.lengua, a.con_ubicacion, a.capturas)
        except PlaywrightTimeout:
            fallos.append('el autobús no se pinta (o, en simulación, no se coloca sobre su recorrido)')
        if a.ancho >= 900:         # pantalla ancha: solo lo de la ventana de la pila (el resto del humo es del móvil)
            fallos += comprobar_pila_ancha(pag, a.lengua, a.capturas)
            fallos += comprobar_en_el_mapa(pag, a.con_ubicacion, a.lengua, a.ancho, a.capturas)
            fallos += comprobar_pie_datos(pag, a.lengua, a.capturas)
            nav.close()
            srv.shutdown()
            fallos += [f'sin dato de prueba para {r}' for r in sorted(sin_dato)]
            print('\n'.join(fallos) if fallos else f'humo OK ({a.lengua}, {a.ancho} px, solo la pila)')
            return 1 if fallos else 0
        fallos += comprobar_etiquetas_pestanas(pag, a.ancho)
        fallos += comprobar_iconos_pestanas(pag, a.lengua, a.capturas)
        fallos += comprobar_cabecera_ancha(pag, a.lengua, a.capturas)
        fallos += comprobar_idioma_cabecera(pag, a.lengua, a.ancho, a.capturas)
        pag.wait_for_selector('.bus-animado .cuerpo', timeout=5000)
        fallos += comprobar_mapa(pag)
        fallos += comprobar_toque_bus(pag)
        fallos += comprobar_toque_tren(pag)
        if a.junto_al_bus:
            fallos += comprobar_vehiculos_junto_a_paradas(pag)
        else:
            fallos += comprobar_toque_parada(pag, a.lengua, a.capturas)
            fallos += comprobar_pila(pag, a.lengua, a.capturas)
        for vista in (() if a.junto_al_bus else ('mapa', 'lineas', 'cerca', 'favoritos', 'info')):
            pag.click(f'.pestana-app[data-vista="{vista}"]')
            try:
                pag.wait_for_function('v => document.body.dataset.vista === v', arg=vista, timeout=3000)
            except PlaywrightTimeout:
                fallos.append(f'la pestaña {vista} no se abre')
            pag.wait_for_load_state('networkidle')
            if vista == 'mapa':
                fallos += comprobar_pie_datos(pag, a.lengua, a.capturas)
            if vista == 'cerca' and a.con_ubicacion:
                # Cerca: 3 tarjetas (los dos andenes de Amara, una sola), numeradas 1..3 como sus marcas y por distancia
                try:
                    pag.wait_for_selector('#cerca-salidas-1 .num', timeout=5000)
                    numeros = pag.evaluate("[...document.querySelectorAll('#cerca-lista .cerca-num')].map((e) => e.textContent).join()")
                    marcas = pag.evaluate("[...document.querySelectorAll('.cerca-marca')].map((e) => e.textContent).join()")
                    if numeros != '1,2,3' or marcas != numeros:
                        fallos.append(f'Cerca: numeración de la lista ({numeros}) y del mapa ({marcas})')
                    if 'Amara' not in pag.evaluate("document.querySelector('#cerca-lista .cerca-tarjeta[data-i=\"0\"]').textContent"):
                        fallos.append('Cerca: la estación más cercana no va la primera')
                except PlaywrightTimeout:
                    fallos.append('Cerca: no salen las tres paradas con sus salidas')
                if a.modo == 'simulacion':
                    fallos += comprobar_repeticion_sin_directo(pag, a.lengua)
                fallos += comprobar_ubicacion_con_lugar_sembrado(pag, a.lengua)
                fallos += comprobar_recoger_hoja(pag)
            if vista == 'cerca':
                if a.capturas:
                    Path(a.capturas).mkdir(parents=True, exist_ok=True)
                fallos += comprobar_creditos(pag, a.lengua)
                if pag.evaluate("document.querySelector('#hoja-buses').dataset.abierta") != 'true':
                    pag.click('#hoja-asa')
                if a.con_ubicacion:
                    fallos += comprobar_ubicacion_centrada(pag, a.lengua, a.capturas)
                    fallos += comprobar_seguir(pag, estado_humo, a.lengua, a.modo == 'directo', a.capturas)
                fallos += comprobar_cerca_sin_tus(pag, a.con_ubicacion, a.lengua, a.capturas)
                if not a.con_ubicacion:
                    fallos += comprobar_lugar_elegido(pag, estado_humo, a.lengua, a.modo == 'directo', a.capturas)
            if vista == 'favoritos':
                fallos += comprobar_favoritos(pag, a.con_ubicacion, a.lengua, a.capturas)
                fallos += comprobar_seguir_favoritos(pag, estado_humo, a.lengua, a.modo == 'directo', a.con_ubicacion, a.capturas)
                fallos += comprobar_toques(pag, a.lengua, a.capturas)
                fallos += comprobar_sin_peticiones_de_favoritas(pag, estado_humo, a.con_ubicacion)
                tocar(pag, '.pestana-app[data-vista="favoritos"]')
                pag.wait_for_function("document.body.dataset.vista === 'favoritos'", timeout=3000)
            if vista == 'info':
                fallos += comprobar_fila_idioma(pag, '#vista-info', a.lengua, a.capturas)
            if vista == 'lineas':
                fallos += comprobar_lineas(pag, a.con_ubicacion, a.lengua, a.capturas)
            if a.lengua != 'es':
                # Con «Acerca de los datos» desplegado, nada en castellano en ninguna pestaña
                pag.evaluate("document.querySelector('details.acerca').open = true")
                fallos += [f'sin traducir al {a.lengua} ({vista}): «{x}»' for x in pag.evaluate(JS_VISIBLE, CASTELLANO.pattern)]
            fallos += comprobar_app_quieta(pag, f'{vista}, {a.lengua}, {a.ancho} px{", texto grande" if a.texto_grande else ""}')    # #461
            if a.capturas:
                Path(a.capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{a.capturas}/{a.lengua}-{vista}.png')
        if a.con_ubicacion and not a.junto_al_bus:       # tras Líneas: la línea E5 ya es favorita; se elige en Favoritos y su bus llega a su parada
            tocar(pag, '.pestana-app[data-vista="favoritos"]')
            tocar(pag, '.tl-mapa[data-clave="dbus|E5"]')
            pag.click('.pestana-app[data-vista="mapa"]')
            fallos += comprobar_seguimiento(pag, f'{a.capturas}/{a.lengua}-mapa-seguimiento.png' if a.capturas else None)
        if not a.junto_al_bus and a.modo == 'directo':
            fallos += comprobar_en_el_mapa(pag, a.con_ubicacion, a.lengua, a.ancho, a.capturas)
            fallos += comprobar_vacios_y_aviso(pag, a.lengua, a.capturas)
        if not a.con_ubicacion and not a.junto_al_bus and a.modo == 'directo':
            fallos += comprobar_lugar_persistente(pag, a.lengua, a.capturas)
        if not a.junto_al_bus:
            fallos += comprobar_idioma_recarga(pag, a.lengua)
        if a.con_ubicacion and not a.junto_al_bus and a.modo == 'directo' and a.ancho < 900:
            fallos += comprobar_ubicacion_escritorio(nav, base, cache, a.lengua, a.capturas)
        if not a.junto_al_bus and a.modo == 'directo' and a.ancho < 900:
            fallos += comprobar_ficha_con_panel(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_enlace_parada_visible(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_ficha_suelta_cabe(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_ficha_corta_arriba(nav, base, cache, a.lengua, a.capturas)
        if not a.junto_al_bus and a.modo == 'directo' and a.ancho < 900:
            fallos += comprobar_lasarte(nav, base, cache, a.lengua, a.ancho, a.capturas)
            fallos += comprobar_cerca_largos(nav, base, cache, a.lengua, 360, a.capturas)
            fallos += comprobar_cerca_reposo(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_tren_gps_o_estimado(nav, base, cache, a.lengua, a.capturas)
            for caso in ('denegada', 'imprecisa', 'siempre', 'sinapi'):     # sinapi: sin navigator.permissions (WebView), #368 (6)
                fallos += comprobar_de_donde_a_donde(nav, base, cache, a.lengua, caso, a.capturas)
            fallos += comprobar_cerca_vivo(nav, base, cache, a.lengua, a.ancho, a.capturas)
            fallos += comprobar_cerca_vivo(nav, base, cache, a.lengua, 1280, a.capturas)
            fallos += comprobar_bienvenida_pronto(nav, base, cache, a.lengua, a.ancho, a.con_ubicacion, a.capturas)
            fallos += comprobar_bienvenida_446(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_bienvenida_ahora_no(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_aviso_unico_446(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_sin_permiso_468(nav, base, cache, a.lengua, a.capturas)    # #468: píldora sin promesas y asa
            fallos += comprobar_estados_carga(nav, base, cache, a.lengua, a.ancho, a.capturas)
            fallos += comprobar_estados_carga(nav, base, cache, a.lengua, 1280, a.capturas)
            fallos += comprobar_origen_unico(nav, base, cache, a.lengua, a.ancho, a.capturas)
            fallos += comprobar_a_donde_vas(nav, base, cache, a.lengua, a.ancho, a.con_ubicacion, a.capturas, a.texto_grande)
            fallos += comprobar_a_donde_vas(nav, base, cache, a.lengua, 1280, a.con_ubicacion, a.capturas)
            if a.lengua == 'eu':       # #431, en una sola lengua: el humo va justo de tiempo en la CI (25 min)
                fallos += comprobar_a_donde_vas(nav, base, cache, a.lengua, 360, a.con_ubicacion, a.capturas, alto=640)
            for ancho, alto in VENTANAS_IPHONE:     # #444-1: el viaje del director en su iPhone, sin ubicación
                fallos += comprobar_viaje_costa(nav, base, cache, a.lengua, ancho, alto, a.capturas)
            fallos += comprobar_salida_pasada(nav, base, cache, a.lengua, 360, False, a.capturas)
            fallos += comprobar_salida_pasada(nav, base, cache, a.lengua, 360, True, a.capturas)
            fallos += comprobar_viaje_sin_lineas(nav, base, cache, a.lengua, a.ancho, a.con_ubicacion, a.capturas)
            fallos += comprobar_viaje_sin_lineas(nav, base, cache, a.lengua, 1280, a.con_ubicacion, a.capturas)
            fallos += comprobar_pie_trazado(nav, base, cache, a.lengua, a.ancho, a.con_ubicacion, a.capturas)
            if a.lengua != 'es' and a.con_ubicacion:
                # PR4 de #391: en eu a 360 sin ubicación, la píldora «Aktibatu kokapena» (más ancha) dejaba el viaje bajo la hoja y la CI
                # no lo veía (eu solo pasaba con ubicación a 390): desde la pasada con ubicación de eu (o en), también sin ella a 360
                fallos += comprobar_a_donde_vas(nav, base, cache, a.lengua, 360, False, a.capturas)
                fallos += comprobar_pie_trazado(nav, base, cache, a.lengua, 360, False, a.capturas)
            if a.lengua == 'es':
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 390, 844)
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 390, 844, False, (43.0330, -2.4110), 'Oñati', lento=True)   # muchas paradas y CPU de móvil
                fallos += comprobar_alejar_cargando(nav, base, cache, a.lengua)
                fallos += comprobar_paradas_tras_cerca(nav, base, cache, a.lengua, a.capturas)
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 390, 844, gesto='zoom')     # acercar mientras baja la hoja
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 390, 844, ver=True)        # «Ver en el mapa»
                for ancho, alto in ((390, 844), (412, 915), (375, 667)):      # móviles comunes: iPhone 14, Android grande, iPhone SE
                    fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, ancho, alto, False, (43.0330, -2.4110), 'Oñati')
            if a.con_ubicacion:
                fallos += comprobar_reintentos_plan(nav, base, cache, a.lengua, '404')
                fallos += comprobar_reintentos_plan(nav, base, cache, a.lengua, '503')
                fallos += comprobar_reintentos_plan(nav, base, cache, a.lengua, 'lejos')
                fallos += comprobar_a_donde_vas(nav, base, cache, a.lengua, 360, a.con_ubicacion, a.capturas, True)   # 360 px y letra grande
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 360, 740, True)
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 360, 740, True, (43.0330, -2.4110), 'Oñati')
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 390, 844, False, (43.0330, -2.4110), 'Oñati')
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 360, 640, False, (43.0330, -2.4110), 'Oñati')    # #439
                fallos += comprobar_viaje_largo(nav, base, cache, a.lengua, 390, 844, gesto='ubicacion')   # ⌖ mientras baja la hoja
        if a.lengua == 'es' and not a.con_ubicacion and not a.junto_al_bus and a.modo == 'directo' and a.ancho < 900:
            fallos += comprobar_marcas_parada(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_caras_de_pila(nav, base, cache, a.lengua, a.capturas)
            fallos += comprobar_pilas_reales(nav, base, cache, a.lengua, a.capturas)
        if not a.junto_al_bus and a.modo == 'directo' and a.ancho < 900:
            fallos += comprobar_buscalugar_cerca(nav, base, cache, a.lengua, a.ancho, a.capturas)
            for ancho in sorted({360, a.ancho, 1280}):        # #349 y #386: chincheta y ⌖ sin permiso, en el móvil y en el ordenador
                fallos += comprobar_chincheta(nav, base, cache, a.lengua, ancho, a.capturas)
            fallos += comprobar_historial_chincheta(nav, base, cache, a.lengua, a.ancho)
            fallos += comprobar_capas_atras(nav, base, cache, a.lengua, a.ancho)       # #366: seguir y la chincheta, con Atrás
            fallos += comprobar_sin_aviso_zoom(nav, base, cache, a.lengua, a.capturas)    # #368 (3) y #391
            fallos += comprobar_teclado(nav, base, cache, a.lengua, a.capturas)    # #386 (1)
            fallos += comprobar_caja_386(nav, base, cache, a.lengua, a.capturas)    # #386 (2 y 4)
            for grande in (False, True):
                fallos += comprobar_resultados_387(nav, base, cache, a.lengua, grande, a.capturas)    # #387
            fallos += comprobar_info_ancho(nav, base, cache, a.lengua, a.capturas)    # #316, #444
            fallos += comprobar_mensajes_391(nav, base, cache, a.lengua, a.capturas)    # #391 B
            fallos += comprobar_idioma_viaje(nav, base, cache, a.lengua, a.capturas)    # #400
            fallos += comprobar_elegir_en_mapa_410(nav, base, cache, a.lengua, a.capturas)    # #410
            fallos += comprobar_pasos_ubicacion_425(nav, base, cache, a.lengua, a.capturas)    # #425
            fallos += comprobar_viaje_aproximado_368(nav, base, cache, a.lengua, a.capturas)    # #368
            for tam in ((360, 640), (393, 659)):    # probador de #447: con la salida aproximada, las 3 opciones siguen a la vista
                fallos += comprobar_aprox_cabe_447(nav, base, cache, a.lengua, tam, a.capturas)
            fallos += comprobar_ubicacion_recordada(nav, base, cache, a.lengua, a.capturas)    # #422
            fallos += comprobar_viaje_al_volver(nav, base, cache, a.lengua, a.capturas)    # #413
            for ancho, grande in ((a.ancho, False), (1280, False), (360, True)):    # #486: etiqueta por rol, lo andado y el bus alcanzado
                fallos += comprobar_opciones_486(nav, base, cache, a.lengua, ancho, a.capturas, grande)
            for ancho, grande in ((a.ancho, False), (1280, False), (360, True)):    # #503: opciones de ruta y «Llegar a las…»
                fallos += comprobar_opciones_503(nav, base, cache, a.lengua, ancho, a.capturas, grande)
            fallos += comprobar_opciones_503(nav, base, cache, a.lengua, 360, a.capturas, True, alto=640)    # #511: móvil pequeño
            for viaje in ('topo', 'sagues'):        # #486: entrar y salir del Topo; Sagüés, una sola opción
                fallos += comprobar_opciones_486(nav, base, cache, a.lengua, a.ancho, a.capturas, viaje=viaje)
            for ancho in (a.ancho, 1280):        # #139: axe, objetivos de 44 px y contraste, en el móvil y en el ordenador
                fallos += comprobar_accesibilidad(nav, base, cache, a.lengua, ancho, a.capturas, avisos_a11y)
            for grande in (False, True):         # #306: con el teclado, ningún foco queda tapado (en el móvil; letra normal y grande)
                fallos += comprobar_foco_tapado(nav, base, cache, a.lengua, a.ancho, a.capturas, grande)
            for ancho, vista in ((360, 'mapa'), (1280, 'mapa'), (1280, 'info')):    # #306, punto 2: las marcas del mapa
                fallos += comprobar_foco_marcas(nav, base, cache, a.lengua, ancho, vista, a.con_ubicacion)
            fallos += comprobar_ayuda_teclado(nav, base, cache, a.lengua, a.capturas)      # #466: la ayuda del teclado no pisa nada
            fallos += comprobar_marcador_no_tapa(nav, base, cache, a.lengua, a.capturas)      # #464: nada encuadrado bajo el marcador
        nav.close()
    srv.shutdown()
    # 404 de /api/plan/... sin dato: un fallo de la prueba (falta fixture), no de la app
    fallos += [f'sin dato de prueba para {r}' for r in sorted(sin_dato)]
    print(''.join(f'aviso (no falla): {x}\n' for x in avisos_a11y), end='')        # axe «moderate» y «minor» (#139)
    print('\n'.join(fallos) if fallos else f'humo OK ({a.lengua}, {"con" if a.con_ubicacion else "sin"} ubicación, {a.modo})')
    return 1 if fallos else 0


# #250: «Anoeta» desde Gros. La API simulada ordena como la de #249: con `cerca` en Donostia, primero la estación de Donostia;
# sin `cerca`, primero el pueblo
CERCA_GROS = (43.32456, -1.97349)
CERCA_ANOETA = [{'valor': 'E1', 'id': 'E1', 'nombre': 'Anoeta', 'municipio': 'Donostia', 'tipo': 'estación', 'lat': 43.3047, 'lon': -1.9737},
                {'valor': 'M1', 'id': 'M1', 'nombre': 'Anoeta', 'municipio': 'Anoeta', 'tipo': 'municipio', 'lat': 43.1610, 'lon': -2.0710}]
CERCA_DESDE = [{'valor': 'B1', 'id': 'B1', 'nombre': 'Gros', 'municipio': 'Donostia', 'tipo': 'barrio', 'lat': CERCA_GROS[0], 'lon': CERCA_GROS[1]}]


def comprobar_buscalugar_cerca(nav, base, cache, lengua, ancho=390, capturas=None):
    """#250: el buscador manda `cerca` con 3 decimales. Con ubicación en Gros, «Anoeta» propone primero la estación de Donostia.
    Sin ubicación ni origen, no se manda (primero el pueblo); el «Desde» tampoco lo lleva; elegido Gros en «Desde», el destino
    se busca cerca de Gros y vuelve a salir primero Donostia."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    esperado = f'{CERCA_GROS[0]:.3f},{CERCA_GROS[1]:.3f}'
    for con_ubicacion in (True, False):
        donde = f'buscador con cercanía ({lengua}, {ancho} px, {"con" if con_ubicacion else "sin"} ubicación)'
        pedidas = []

        def api(route):
            url = route.request.url
            ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
            if ruta == '/api/plan/lugares':
                pedidas.append(q)
                if q.get('q', '').lower().startswith('gro'):
                    cuerpo = {'lugares': CERCA_DESDE}
                else:
                    lat, _, lon = q.get('cerca', ',').partition(',')
                    cerca_donostia = bool(lat) and abs(float(lat) - 43.31) < 0.05 and abs(float(lon) + 1.98) < 0.05
                    cuerpo = {'lugares': CERCA_ANOETA if cerca_donostia else CERCA_ANOETA[::-1]}
            elif ruta == '/api/plan/planificar':
                cuerpo = {'fecha': q.get('fecha'), 'hora': q.get('hora'), 'tiempo_real': None, 'itinerarios': []}
            else:
                cuerpo = SALIDAS.get(ruta)
            route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo or {}))

        ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=True, has_touch=True, locale=lengua,
                              geolocation={'latitude': CERCA_GROS[0], 'longitude': CERCA_GROS[1]} if con_ubicacion else None,
                              permissions=['geolocation'] if con_ubicacion else [])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); "
                            "localStorage.setItem('plataforma.paradas', '[]'); localStorage.removeItem('plataforma.cerca.punto');")

        def sugerencias(campo, texto, paso):
            n = len(pedidas)
            pag.fill(f'#adv-{campo}', texto)
            try:
                pag.wait_for_function(f"document.querySelectorAll('#adv-sug-{campo} .lugar-sug').length > 0", timeout=5000)
            except PlaywrightTimeout:
                fallos.append(f'{donde}: no salen sugerencias ({paso})')
                return {}, []
            pedida = pedidas[-1] if len(pedidas) > n else {}
            return pedida, pag.evaluate(f"[...document.querySelectorAll('#adv-sug-{campo} .lugar-sug')].map((b) => b.getAttribute('aria-label'))")

        def primera_de_donostia(sug, paso):
            if not sug or 'Donostia' not in sug[0]:
                fallos.append(f'{donde}: «Anoeta» desde Gros no propone primero Donostia ({paso}): {sug}')

        pag.goto(f'{base}/index.html', wait_until='load')
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
            if con_ubicacion:
                pag.wait_for_function('!!(window.estado && estado.yo)', timeout=5000)
                pedida, sug = sugerencias('hasta', 'Anoeta', 'con ubicación')
                if pedida.get('cerca') != esperado:
                    fallos.append(f'{donde}: el destino no se busca cerca de ti con 3 decimales: {pedida}')
                primera_de_donostia(sug, 'con ubicación')
                if capturas:
                    Path(capturas).mkdir(parents=True, exist_ok=True)
                    pag.screenshot(path=f'{capturas}/frontend-250-{lengua}-{ancho}-ubic-anoeta.png')
            else:
                pedida, sug = sugerencias('hasta', 'Anoeta', 'sin ubicación ni origen')
                if 'cerca' in pedida:
                    fallos.append(f'{donde}: sin ubicación ni origen se ha mandado `cerca`: {pedida}')
                if sug:
                    tocar(pag, '#adv-sug-hasta .lugar-sug')
                pag.wait_for_selector('#adv-desde', state='visible', timeout=3000)
                pedida, _ = sugerencias('desde', 'Gros', '«Desde» sin ubicación')
                if 'cerca' in pedida:
                    fallos.append(f'{donde}: «Desde» sin ubicación ha mandado `cerca`: {pedida}')
                tocar(pag, '#adv-sug-desde .lugar-sug')
                pedida, sug = sugerencias('hasta', 'Anoeta', 'con Gros en «Desde»')
                if pedida.get('cerca') != esperado:
                    fallos.append(f'{donde}: el destino no se busca cerca del origen elegido: {pedida}')
                primera_de_donostia(sug, 'con Gros en «Desde»')
                if capturas:
                    Path(capturas).mkdir(parents=True, exist_ok=True)
                    pag.screenshot(path=f'{capturas}/frontend-250-{lengua}-{ancho}-sin-desde-gros-anoeta.png')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        ctx.close()
        print(f'{donde}: {len([f for f in fallos if f.startswith(donde)])} fallos', flush=True)
    return fallos


# ---------------------------------------------------------------------------------------------- #349 (chincheta y ⌖): inicio
TEXTOS_CHINCHETA = {
    'es': {'activar': 'Activar ubicación', 'junto': 'Junto a {p}', 'punto': 'Punto del mapa', 'fuera': 'Fuera de Gipuzkoa'},
    'eu': {'activar': 'Aktibatu kokapena', 'junto': '{p} ondoan', 'punto': 'Mapako puntua', 'fuera': 'Gipuzkoatik kanpo'},
    'en': {'activar': 'Turn on location', 'junto': 'Next to {p}', 'punto': 'Point on the map', 'fuera': 'Outside Gipuzkoa'},
}
# #386: la punta de la chincheta (el div `.chincheta-centro`, de 0×0) y el centro de lo que se ve, medido aparte: entre la cabecera y la
# barra de la chincheta (y la barra de pestañas si se ve) y, en el ordenador, a la derecha del panel. `sitio`: el punto bajo la punta
JS_CHINCHETA = """() => { const b = document.querySelector('#chincheta-barra'), c = document.querySelector('#chincheta-confirmar');
  const caja = (q) => { const e = document.querySelector(q); if (!e) return null; const r = e.getBoundingClientRect(); return r.width && r.height ? r : null; };
  const pin = document.querySelector('.chincheta-centro'), m = __mapa.getContainer().getBoundingClientRect(), p = pin && pin.getBoundingClientRect();
  const bandas = ['.cabecera', '.barra-pestanas', '#chincheta-barra'].map(caja).filter((r) => r && r.width >= m.width * 0.6 && r.bottom > m.top && r.top < m.bottom);
  const arriba = Math.max(m.top, ...bandas.filter((r) => r.top - m.top <= m.bottom - r.bottom).map((r) => r.bottom));
  const abajo = Math.min(m.bottom, ...bandas.filter((r) => r.top - m.top > m.bottom - r.bottom).map((r) => r.top));
  const panel = caja('#hoja-buses'), izq = panel && panel.width < m.width * 0.6 && panel.height >= m.height * 0.5 ? Math.max(m.left, panel.right) : m.left;
  const sitio = pin ? __mapa.containerPointToLatLng([p.left - m.left, p.top - m.top]) : null;
  const botones = [...b.querySelectorAll('button')].map((x) => { const q = x.getBoundingClientRect(); return { alto: q.height, recortado: x.scrollWidth > x.clientWidth + 1 || q.right > innerWidth + 1 || q.left < -1 }; });
  return { barra: !b.hidden, texto: document.querySelector('#chincheta-texto').textContent, desactivado: c.getAttribute('aria-disabled') === 'true',
    pin: !!pin, punta: p && [p.left, p.top], centro: [(izq + m.right) / 2, (arriba + abajo) / 2], sitio: sitio && [sitio.lat, sitio.lng],
    centroMapa: [__mapa.getCenter().lat, __mapa.getCenter().lng], zoom: __mapa.getZoom(), hoja: !!document.querySelector('#hoja-buses').offsetParent && innerWidth < 900,
    ficha: !document.querySelector('#hoja-parada').hidden, pila: !!document.querySelector('.pila-lista, #hoja-parada .pila'), botones,
    textoRecortado: document.querySelector('#chincheta-texto').scrollWidth > b.clientWidth, foco: document.activeElement && document.activeElement.id,
    oido: document.querySelector('#chincheta-oido').textContent, res: window.__ch }; }"""
ABRIR_CHINCHETA = """(inicial) => { window.__ch = { confirmado: null, cancelado: 0, ubicacion: 0 };
  const t0 = performance.now();
  window.Chincheta.elegir({ inicial, alConfirmar: (p) => { window.__ch.confirmado = { p, n: p.nombre }; }, alCancelar: () => { window.__ch.cancelado++; },
    alUsarUbicacion: () => { window.__ch.ubicacion++; } });
  const pin = document.querySelector('.chincheta-centro');
  return { ms: performance.now() - t0, pin: !!pin && !!pin.isConnected }; }"""


def comprobar_chincheta(nav, base, cache, lengua, ancho=390, capturas=None):
    """#349 y #386: la chincheta como en Uber y ⌖ sin permiso en el navegador, a 360, 390 y 1280 px. (1) Con la zona aproximada: al abrir,
    la chincheta ya está (en menos de 100 ms) en el centro de lo visible (±2 px), con el nombre del sitio y «Confirmar» activo; la app no
    mueve el mapa; arrastrar el mapa 200 px cambia el nombre antes de soltar y lo confirmado es el punto de la punta a 5 decimales; tocar una
    parada la lleva a la punta sin abrir su ficha; ⌖ con la aproximada no cierra; fuera de Gipuzkoa «Confirmar» desactivado; cambiar de
    pestaña cierra como «Cancelar». (2) Sin permiso: «Activar ubicación» de 44 px; el «no» del navegador abre los pasos; tras verlos, ⌖
    tachado. (3) Con una precisa, ⌖ cierra el modo y usa la ubicación."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, tx = [], TEXTOS_CHINCHETA[lengua]
    donde = f'chincheta ({lengua}, {ancho} px)'

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        route.fulfill(status=200 if ruta in SALIDAS else 404, content_type='application/json', body=json.dumps(SALIDAS.get(ruta, {})))

    def abrir(geo, permiso):
        movil = ancho < 900
        ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                              geolocation=geo, permissions=['geolocation'] if permiso else [])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');")
        pag.goto(f'{base}/index.html', wait_until='load')
        if ancho < 900:
            entrar_en_cerca(pag)
        else:                                   # en el ordenador no hay pantalla táctil: clics
            pag.wait_for_load_state('networkidle')
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=1500)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            pag.wait_for_selector('.bus-animado .cuerpo', timeout=15000)
            pag.click('.pestana-app[data-vista="cerca"]')
            pag.wait_for_function("document.body.dataset.vista === 'cerca'", timeout=3000)
        return ctx, pag

    def pulsar(pag, selector):
        if ancho < 900:
            tocar(pag, selector)
        else:
            pag.click(selector)

    def leer(pag):
        return pag.evaluate(JS_CHINCHETA)

    def toque(pag, x, y):
        if ancho < 900:
            pag.touchscreen.tap(x, y)
        else:
            pag.mouse.click(x, y)
        pag.wait_for_timeout(250)

    def captura(pag, nombre):
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/{lengua}-{ancho}-chincheta-{nombre}.png')

    def fijar_vista(pag, lat, lon, z):
        # Cerca encuadra sus paradas cuando llegan (y la zona aproximada al llegar la posición): se repite hasta que la vista se queda
        for _ in range(5):
            pag.evaluate(f'() => __mapa.setView([{lat}, {lon}], {z}, {{ animate: false }})')
            pag.wait_for_timeout(700)
            esperar_mapa_quieto(pag)
            if pag.evaluate(f'() => __mapa.getZoom() === {z} && Math.abs(__mapa.getCenter().lat - {lat}) < 1e-6 && Math.abs(__mapa.getCenter().lng - {lon}) < 1e-6'):
                return
        fallos.append(f'{donde}: la vista de la prueba no se queda quieta')

    def en_la_punta(d, que):
        if not d['punta'] or abs(d['punta'][0] - d['centro'][0]) > 2 or abs(d['punta'][1] - d['centro'][1]) > 2:
            fallos.append(f'{donde}: {que}: la punta de la chincheta en el centro de lo visible, ±2 px ({d["punta"]} frente a {d["centro"]})')

    # (1) Zona aproximada (±5 km), con permiso
    ctx, pag = abrir({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 5000}, True)
    try:
        pag.wait_for_function('() => !!window.estado.aprox', timeout=8000)
        pag.wait_for_load_state('networkidle')
        fijar_vista(pag, PAR[0], PAR[1] - 0.004, 17)
        a = pag.evaluate(ABRIR_CHINCHETA, None)
        if not a['pin'] or a['ms'] >= 100:
            fallos.append(f'{donde}: la chincheta, en la página en menos de 100 ms al abrir ({a})')
        d = leer(pag)
        en_la_punta(d, 'al abrir')
        if not d['barra'] or d['texto'] in ('', tx['fuera']) or d['desactivado'] or d['zoom'] != 17:
            fallos.append(f'{donde}: al abrir, el nombre del sitio y «Confirmar» activo, sin cambiar el zoom ({d})')
        if d['foco'] != 'chincheta-barra' or d['oido']:
            fallos.append(f'{donde}: al abrir, el foco en la barra y la región viva callada ({d["foco"]}, «{d["oido"]}»)')
        if d['hoja']:
            fallos.append(f'{donde}: en el móvil la hoja se aparta mientras se elige')
        if any(b['alto'] < 44 or b['recortado'] for b in d['botones']) or d['textoRecortado']:
            fallos.append(f'{donde}: botones de la barra de 44 px sin recortar ({d["botones"]})')
        captura(pag, 'abrir')
        # La app no mueve el mapa mientras dura (un encuadre, el GPS…)
        pag.evaluate('() => { __mapa.setView([43.30, -2.00], 13); __mapa.fitBounds([[43.2, -2.1], [43.25, -2.0]]); }')
        pag.wait_for_timeout(400)
        q = leer(pag)
        if q['centroMapa'] != d['centroMapa'] or q['zoom'] != d['zoom']:
            fallos.append(f'{donde}: la app ha movido el mapa con la chincheta abierta ({d["centroMapa"]} → {q["centroMapa"]})')
        # Arrastrar 200 px desde Par Uno (a zoom 16, unos 340 m): el nombre cambia antes de soltar; lo confirmado es el punto de la punta
        # a 5 decimales
        pag.click('#chincheta-cancelar')
        pag.evaluate('() => __mapa.setZoom(16, { animate: false })')
        esperar_mapa_quieto(pag)
        pag.evaluate(ABRIR_CHINCHETA, {'lat': PAR[0], 'lon': PAR[1]})
        esperar_mapa_quieto(pag)
        d = leer(pag)
        en_la_punta(d, 'con `inicial`')
        if d['texto'] != tx['junto'].format(p='Par Uno') or not d['sitio'] or abs(d['sitio'][0] - PAR[0]) > 2e-5 or abs(d['sitio'][1] - PAR[1]) > 2e-5:
            fallos.append(f'{donde}: con `inicial` en Par Uno, la punta en Par Uno y su nombre ({d})')
        x, y = d['centro']
        pag.mouse.move(x, y)
        pag.mouse.down()
        for i in range(1, 11):
            pag.mouse.move(x - 20 * i, y)
            pag.wait_for_timeout(30)
        medio = leer(pag)
        pag.mouse.up()
        pag.wait_for_timeout(1200)          # inercia incluida
        esperar_mapa_quieto(pag)
        d = leer(pag)
        if medio['texto'] == tx['junto'].format(p='Par Uno'):
            fallos.append(f'{donde}: el nombre debe cambiar mientras se arrastra, antes de soltar ({medio["texto"]})')
        if d['texto'] != tx['punto'] or d['desactivado'] or d['oido'] != tx['punto']:
            fallos.append(f'{donde}: tras arrastrar 200 px, «{tx["punto"]}», «Confirmar» activo y la región viva lo dice al parar ({d})')
        captura(pag, 'arrastrada')
        pag.click('#chincheta-confirmar')
        pag.wait_for_timeout(300)
        c = (leer(pag)['res'] or {}).get('confirmado')
        if not c or [c['p']['lat'], c['p']['lon']] != [round(d['sitio'][0], 5), round(d['sitio'][1], 5)]:
            fallos.append(f'{donde}: lo confirmado ({c}) es el punto de la punta a 5 decimales ({d["sitio"]})')
        elif leer(pag)['pin'] or leer(pag)['barra']:
            fallos.append(f'{donde}: al confirmar se quita la chincheta y la barra')
        # Tocar una parada: no abre su ficha, la lleva a la punta y da su nombre
        fijar_vista(pag, PAR[0] - 0.0002, PAR[1] - 0.0003, 18)
        pag.evaluate(ABRIR_CHINCHETA, None)
        m = pag.evaluate("() => { const e = [...document.querySelectorAll('.icono-parada.leaflet-marker-icon')].find((x) => x.title === 'Par Uno'); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }")
        if not m:
            fallos.append(f'{donde}: no se ve la marca de «Par Uno» para tocarla')
        else:
            toque(pag, m['x'] + 3, m['y'] + 2)
            pag.wait_for_timeout(600)
            esperar_mapa_quieto(pag)
            d = leer(pag)
            if d['ficha'] or d['pila']:
                fallos.append(f'{donde}: tocar una parada con la chincheta abre su ficha ({d})')
            if d['texto'] != tx['junto'].format(p='Par Uno') or not d['sitio'] or abs(d['sitio'][0] - PAR[0]) > 2e-5 or abs(d['sitio'][1] - PAR[1]) > 2e-5:
                fallos.append(f'{donde}: tocar «Par Uno» la lleva a la punta con su nombre ({d})')
            captura(pag, 'parada')
        # ⌖ con la aproximada: el modo sigue
        pulsar(pag, '#btn-ubicacion')
        pag.wait_for_timeout(1500)
        if not leer(pag)['barra']:
            fallos.append(f'{donde}: ⌖ con una posición aproximada ha cerrado la chincheta')
        pag.click('#chincheta-cancelar')
        # Fuera de Gipuzkoa (sin el límite del mapa, como durante un viaje): «Confirmar» desactivado y no entrega nada
        pag.evaluate('() => { window.__limites = __mapa.options.maxBounds; __mapa.setMaxBounds(null); }')
        pag.evaluate(ABRIR_CHINCHETA, {'lat': 43.40, 'lon': -1.60})
        d = leer(pag)
        if d['texto'] != tx['fuera'] or not d['desactivado']:
            fallos.append(f'{donde}: fuera de Gipuzkoa, «{tx["fuera"]}» y «Confirmar» desactivado ({d})')
        captura(pag, 'fuera')
        pag.evaluate("() => document.querySelector('#chincheta-confirmar').click()")     # Playwright no pulsa lo que tiene aria-disabled
        pag.wait_for_timeout(200)
        d = leer(pag)
        if not d['barra'] or (d['res'] or {}).get('confirmado'):
            fallos.append(f'{donde}: fuera de Gipuzkoa, «Confirmar» no entrega nada ({d})')
        pag.click('#chincheta-cancelar')
        pag.evaluate('() => __mapa.setMaxBounds(window.__limites)')
        # Cambiar de pestaña cierra como «Cancelar», sin chincheta ni barra al volver
        pag.evaluate(ABRIR_CHINCHETA, None)
        pulsar(pag, '.pestana-app[data-vista="mapa"]')
        pag.wait_for_timeout(300)
        pulsar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_timeout(300)
        d = leer(pag)
        if d['barra'] or d['pin'] or (d['res'] or {}).get('cancelado') != 1 or (d['res'] or {}).get('confirmado'):
            fallos.append(f'{donde}: cambiar de pestaña debe cerrar la chincheta como «Cancelar» ({d})')
        # Revisor de #355: abrir justo después de cerrar (Cancelar) no se cierra sola
        pag.evaluate(ABRIR_CHINCHETA, None)
        pag.click('#chincheta-cancelar')
        pag.evaluate(ABRIR_CHINCHETA, None)
        pag.wait_for_timeout(600)
        d = leer(pag)
        if not d['barra'] or (d['res'] or {}).get('cancelado'):
            fallos.append(f'{donde}: abrir la chincheta justo después de cancelarla la cierra sola ({d})')
        pag.click('#chincheta-cancelar')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: zona aproximada: {e}')
    ctx.close()

    # (2) Sin permiso: píldora, el «no» del navegador abre los pasos y, tras verlos, ⌖ tachado
    ctx, pag = abrir(None, False)
    try:
        pag.wait_for_selector('#btn-ubicacion.pildora', timeout=8000)
        b = pag.evaluate("() => { const e = document.querySelector('#btn-ubicacion'), r = e.getBoundingClientRect(); return { alto: r.height, texto: e.textContent.trim(), etiqueta: e.getAttribute('aria-label'), dentro: r.left >= 0 && r.right <= innerWidth, recortado: e.scrollWidth > e.clientWidth + 1 }; }")
        # #468: con el permiso ya denegado (Chromium de la CI lo da así sin permisos) no promete activarla: «Sin permiso de ubicación»
        quiere = pag.evaluate("navigator.permissions.query({ name: 'geolocation' }).then((p) => p.state === 'denied' ? t('Sin permiso de ubicación') : t('Activar ubicación'))")
        if b['alto'] < 44 or b['texto'] != quiere or b['etiqueta'] != quiere or not b['dentro'] or b['recortado']:
            fallos.append(f'{donde}: sin permiso, ⌖ es «{quiere}» de 44 px y cabe ({b})')
        captura(pag, 'activar')
        pulsar(pag, '#btn-ubicacion')
        # #446: en Cerca sin origen, con su aviso a la vista, los pasos los da la hoja (un solo aviso) y el foco va a él; si no, la nota
        pag.wait_for_function("!document.querySelector('#nota-ubicacion').hidden || document.activeElement?.id === 'cerca-nota'", timeout=5000)
        n = pag.evaluate("""() => { const nota = !document.querySelector('#nota-ubicacion').hidden;
          return { nota, pasos: document.querySelector(nota ? '#nota-ubicacion-pasos' : '#cerca-nota').textContent, foco: document.activeElement.id,
                   aviso: !document.querySelector('#aviso-breve').hidden }; }""")
        if '›' not in n['pasos'] or n['foco'] != ('nota-ubicacion' if n['nota'] else 'cerca-nota') or n['aviso']:
            fallos.append(f'{donde}: los pasos de los ajustes (en la nota o en la hoja de Cerca), enfocados y sin el aviso breve encima ({n})')
        captura(pag, 'nota')
        if n['nota']:
            pag.click('#nota-ubicacion-cerrar')
        pag.wait_for_selector('#btn-ubicacion.tachada', timeout=3000)
        t = pag.evaluate("() => { const e = document.querySelector('#btn-ubicacion'); return { ancho: e.getBoundingClientRect().width, raya: getComputedStyle(e.querySelector('.tacha')).display }; }")
        if t['ancho'] > 50 or t['raya'] == 'none':
            fallos.append(f'{donde}: tras la nota, ⌖ tachado (pequeño y con la raya) ({t})')
        captura(pag, 'tachada')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: sin permiso: {e}')
    ctx.close()

    # (3) Con una posición precisa: ⌖ normal y, con la chincheta abierta, ⌖ la cierra y usa la ubicación
    ctx, pag = abrir({'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 10}, True)
    try:
        pag.wait_for_function('() => !!window.estado.yo', timeout=8000)
        if pag.evaluate("() => document.querySelector('#btn-ubicacion').classList.contains('pildora')"):
            fallos.append(f'{donde}: con ubicación, ⌖ de siempre (no la píldora)')
        pag.evaluate(ABRIR_CHINCHETA, None)
        pulsar(pag, '#btn-ubicacion')
        pag.wait_for_timeout(1000)
        d = leer(pag)
        if d['barra'] or (d['res'] or {}).get('ubicacion') != 1:
            fallos.append(f'{donde}: ⌖ con una posición precisa debe cerrar la chincheta y usar la ubicación ({d})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: precisa: {e}')
    ctx.close()
    return fallos


def comprobar_historial_chincheta(nav, base, cache, lengua, ancho=390):
    """#355 (decisión del director): la chincheta no vuelve nunca atrás en el historial. Se entra en la app desde otra página para ver si
    algo «saca» de ella (una variable de `window` sobrevive mientras sigue el mismo documento). Cada secuencia en un solo `evaluate`:
    a) elegir; elegir; cerrar. b) elegir; elegir + Atrás. c) cancelar() + elegir(). d) 20 ciclos. e) Atrás, Adelante y otra vez."""
    fallos, donde = [], f'historial de la chincheta ({lengua}, {ancho} px)'
    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=ancho < 900, has_touch=ancho < 900, locale=lengua)
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    respuestas = {**SALIDAS, '/api/plan/lugares': {'lugares': ADV_DESTINOS}}     # «¿A dónde vas?» con sugerencias que tabular

    def api(r):
        ruta = re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]
        r.fulfill(status=200 if ruta in respuestas else 404, content_type='application/json', body=json.dumps(respuestas.get(ruta, {})))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    pag.goto(f'{base}/LEEME.md', wait_until='load')            # la página de antes: volver a ella es salir de la app
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('() => !!window.Chincheta && !!window.estado', timeout=15000)
    pag.evaluate("""() => { window.__vivo = 1; window.__c = []; window.__h0 = history.length;
      window.__abrir = (k) => { window.__c[k] = 0; return Chincheta.elegir({ alConfirmar() {}, alCancelar: () => { window.__c[k]++; } }); }; }""")
    leer = "() => ({ vivo: window.__vivo === 1, abierta: !!(window.Chincheta && Chincheta.abierta()), c: window.__c, h: history.length - window.__h0 })"

    def atras(paso=700):
        pag.evaluate('() => history.back()')
        pag.wait_for_timeout(paso)

    def paso(nombre, cond, d):
        if not cond:
            fallos.append(f'{donde}: {nombre} ({d})')

    def vivo():
        try:
            return pag.evaluate(leer)
        except Exception as e:  # noqa: BLE001 — fuera de la app no hay `window.__vivo` (o ni siquiera la página)
            return {'vivo': False, 'error': str(e)}

    # a)
    pag.evaluate("() => { __abrir(0); __abrir(1); Chincheta.cerrar(); }")
    pag.wait_for_timeout(700)
    d = vivo()
    paso('a) elegir; elegir; cerrar debe seguir en la app y cerrada', d.get('vivo') and not d['abierta'], d)
    atras()
    d = vivo()
    paso('a) un Atrás posterior no puede sacar de la app', d.get('vivo'), d)
    # b)
    if d.get('vivo'):
        pag.evaluate("() => { __abrir(2); __abrir(3); }")
        atras()
        d = vivo()
        paso('b) elegir; elegir + Atrás: la segunda cancelada una vez, la primera ninguna, en la app',
             d.get('vivo') and not d['abierta'] and d['c'][2] == 0 and d['c'][3] == 1, d)
    # c)
    if d.get('vivo'):
        pag.evaluate("() => { __abrir(4).cancelar(); __abrir(5); }")
        pag.wait_for_timeout(700)
        d = vivo()
        paso('c) cancelar() + elegir(): la segunda sigue abierta a los 700 ms', d.get('vivo') and d['abierta'] and d['c'][5] == 0, d)
        atras()
        d = vivo()
        paso('c) y Atrás la cancela, sin salir', d.get('vivo') and not d['abierta'] and d['c'][5] == 1, d)
    # d)
    if d.get('vivo'):
        pag.evaluate("() => { window.__h1 = history.length; for (let k = 0; k < 20; k++) { __abrir(6); Chincheta.cerrar(); } }")
        pag.wait_for_timeout(300)
        h = pag.evaluate('() => history.length - window.__h1')
        paso('d) 20 ciclos de abrir y cerrar: como mucho una entrada de más', h <= 1, h)
    # e)
    if d.get('vivo'):
        pag.evaluate("() => { __abrir(7); }")
        atras()
        pag.evaluate('() => history.forward()')
        pag.wait_for_timeout(700)
        d = vivo()
        paso('e) Atrás y Adelante: no reabre', d.get('vivo') and not d['abierta'] and d['c'][7] == 1, d)
        pag.evaluate("() => { __abrir(8); }")
        atras()
        d = vivo()
        paso('e) un elegir() posterior funciona y Atrás lo cancela', d.get('vivo') and not d['abierta'] and d['c'][8] == 1, d)
    ctx.close()
    return fallos
# ---------------------------------------------------------------------------------------------- #349 (chincheta y ⌖): fin


# ---------------------------------------------------------------------------------------------- #366 (capa con Atrás): inicio
# #306 (WCAG 2.4.11): el elemento con el foco no queda debajo de lo que flota encima (cabecera, barra de pestañas, hojas, píldora).
# Se tabula desde el primer elemento enfocable de cada contenedor que se desplaza hasta salir de él
JS_FOCO_TAPADO = """async (cont) => {
  const e = document.activeElement, c = document.querySelector(cont);
  if (!e || !c || !c.contains(e)) return { fuera: true };
  // El navegador desplaza la caja para enseñar lo enfocado, a veces en varios fotogramas: se mide cuando la posición deja de cambiar
  // (dos fotogramas seguidos iguales, hasta ~1 s). Medir antes daba «tapado por el borde» al azar en la CI (#438)
  const cuadro = () => new Promise((ok) => requestAnimationFrame(ok));
  for (let i = 0, antes = '', iguales = 0; i < 60 && iguales < 2; i++) {
    await cuadro();
    const b = e.getBoundingClientRect(), ahora = `${b.top}|${b.left}`;
    iguales = ahora === antes ? iguales + 1 : 0;
    antes = ahora;
  }
  const r = e.getBoundingClientRect(), que = (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.')) + ' «' + (e.getAttribute('aria-label') || e.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 30) + '»';
  const tapan = new Set(); let fuera = 0;
  // Rejilla de 5×3 puntos dentro del elemento: ¿qué hay encima de verdad en cada uno? (respeta el apilado, no solo la geometría)
  for (const fx of [.1, .3, .5, .7, .9]) for (const fy of [.2, .5, .8]) {
    const x = r.left + r.width * fx, y = r.top + r.height * fy;
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) { fuera++; continue; }
    const arriba = document.elementFromPoint(x, y);
    if (!arriba || e.contains(arriba) || arriba.contains(e)) continue;
    const q = arriba.closest('.cabecera, .barra-pestanas, #hoja-buses, #hoja-parada, #pildora-bus');
    if (q && !q.contains(e)) tapan.add(q.id || q.className.split(' ')[0]);
  }
  return { fuera: false, que, tapan: [...tapan], visto: fuera === 0 };
}"""


def comprobar_foco_tapado(nav, base, cache, lengua, ancho=390, capturas=None, grande=False):
    """#306 (WCAG 2.4.11): tabulando con el teclado en Cerca, «¿A dónde vas?», Líneas, la ficha de una línea y Favoritos, ningún
    elemento enfocado queda tapado (ni en parte) por la cabecera, la barra de pestañas, la hoja o la píldora."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'foco tapado ({lengua}, {ancho} px{", letra grande" if grande else ""})'
    ctx = nav.new_context(viewport={'width': ancho, 'height': 740}, is_mobile=ancho < 900, has_touch=ancho < 900, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    respuestas = {**SALIDAS, '/api/plan/lugares': {'lugares': ADV_DESTINOS}}     # «¿A dónde vas?» con sugerencias que tabular

    def api(r):
        ruta = re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]
        r.fulfill(status=200 if ruta in respuestas else 404, content_type='application/json', body=json.dumps(respuestas.get(ruta, {})))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');"
                        "localStorage.setItem('plataforma.paradas', JSON.stringify([{id: 'euskotren:1', nombre: 'Amara', grupo: 'euskotren', tipo: 'tren', lat: 43.3125, lon: -1.9783}]));")
    if grande:
        pag.add_init_script("localStorage.setItem('plataforma.textoGrande', 'si')")
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('() => !!window.estado', timeout=15000)
    if pag.is_visible('#bienvenida-todo'):
        pag.click('#bienvenida-todo')

    def tabular(nombre, cont, primero, minimo=3):
        """Enfoca `primero` (dentro de `cont`) y tabula hasta salir del contenedor; cada parada del foco se mide."""
        try:
            pag.wait_for_selector(primero, timeout=6000)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: {nombre}: no aparece {primero}')
            return
        pag.focus(primero)
        vistos = 0
        for _ in range(80):
            m = pag.evaluate(JS_FOCO_TAPADO, cont)
            if m['fuera']:
                break
            vistos += 1
            if m['tapan'] or not m['visto']:
                fallos.append(f'{donde}: {nombre}: {m["que"]} queda tapado por {", ".join(m["tapan"]) or "el borde de la pantalla"}')
                if capturas:
                    Path(capturas).mkdir(parents=True, exist_ok=True)
                    pag.screenshot(path=f'{capturas}/foco-tapado-{lengua}-{ancho}-{nombre.split()[0].lower()}.png')
                break
            pag.keyboard.press('Tab')
        if vistos < minimo:
            fallos.append(f'{donde}: {nombre}: solo {vistos} elementos enfocables (¿no se ha cargado?)')

    pag.click('.pestana-app[data-vista="cerca"]')
    pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=8000)
    for objetivo in ('reposo', 'entera'):   # #349: el asa da el paso siguiente (barra, media altura, entera); se prueban las dos abiertas
        for _ in range(3):
            if pag.evaluate("document.querySelector('#hoja-buses').dataset.pos") == objetivo:
                break
            pag.evaluate("document.querySelector('#hoja-asa').click()")
            pag.wait_for_timeout(300)
        if pag.evaluate("document.querySelector('#hoja-buses').dataset.pos") != objetivo:
            fallos.append(f'{donde}: la hoja de Cerca no llega a «{objetivo}» con el asa')
            continue
        tabular(f'Cerca (hoja {objetivo})', '#hoja-buses', '#hoja-asa')
    pag.click('#adv-hasta')
    pag.fill('#adv-hasta', 'Amara')
    pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=6000)
    tabular('¿A dónde vas?', '#hoja-buses', '#adv-hasta')
    pag.click('.pestana-app[data-vista="lineas"]')
    tabular('Líneas', '#vista-lineas', '.vl-linea[data-linea]')
    pag.click('.vl-linea[data-linea="E5"]')
    tabular('Ficha de línea', '#vista-lineas', '#vl-volver')
    pag.click('.pestana-app[data-vista="favoritos"]')
    try:     # las salidas de la favorita llegan después (en la CI, más tarde): se tabula con ellas ya pintadas
        pag.wait_for_function("document.querySelectorAll('#fav-cuerpo a, #fav-cuerpo button').length >= 3", timeout=8000)
    except PlaywrightTimeout:
        pass     # lo dirá la cuenta de tabular
    tabular('Favoritos', '#vista-favoritos', '#fav-cuerpo a, #fav-cuerpo button')
    pag.click('.pestana-app[data-vista="info"]')
    tabular('Información', '#vista-info', '#info-volver')
    # Ficha de parada (hoja propia) y Cerca con un bus seguido (la píldora flota encima de la hoja)
    pag.click('.pestana-app[data-vista="cerca"]')
    pag.wait_for_selector('#cerca-lista .cerca-cab', state='attached', timeout=8000)
    pag.evaluate("document.querySelector('#cerca-lista .cerca-cab').click()")
    tabular('Ficha de parada', '#hoja-parada', '#hoja-parada-cerrar', minimo=2)   # la × y la ★
    pag.click('#hoja-parada-cerrar')
    try:
        sel = '#cerca-lista li.salida[data-viaje]:not([data-viaje=""]) .salida-fila'
        pag.wait_for_selector(sel, state='attached', timeout=6000)
        pag.evaluate('(s) => document.querySelector(s).click()', sel)
        pag.wait_for_selector('#pildora-bus:not([hidden])', timeout=6000)
        pag.click('.pestana-app[data-vista="cerca"]')
        tabular('Cerca siguiendo un bus', '#hoja-buses', '#hoja-asa')
    except PlaywrightTimeout:
        fallos.append(f'{donde}: no se pudo seguir un bus desde Cerca')
    ctx.close()
    return fallos



JS_FOCO_MARCA = """() => {
  const e = document.activeElement, mapa = document.querySelector('#mapa');
  if (!e || !e.classList.contains('leaflet-marker-icon')) return null;
  const r = e.getBoundingClientRect(), que = [...e.classList].filter((c) => !c.startsWith('leaflet-')).join('.') + ' ' + [r.left, r.top].map(Math.round).join(',');
  const tapan = new Set(); let fuera = 0;
  // Rejilla de 3×3 con elementFromPoint (respeta el apilado). Lo que no es del mapa (cabecera, barra, hoja, panel, píldora), un control o
  // una ventana no puede tapar ningún punto; otra marca, solo el centro (solapar un poco con otra no la esconde). El fondo no tapa: las
  // esquinas transparentes del icono lo dejan ver.
  for (const fx of [.2, .5, .8]) for (const fy of [.2, .5, .8]) {
    const x = r.left + r.width * fx, y = r.top + r.height * fy;
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) { fuera++; continue; }
    const a = document.elementFromPoint(x, y);
    if (!a || e.contains(a)) continue;
    const centro = fx === .5 && fy === .5;
    const otro = !mapa.contains(a) ? a : a.closest(centro ? '.leaflet-marker-icon, .leaflet-control, .leaflet-popup' : '.leaflet-control, .leaflet-popup');
    if (otro) tapan.add(otro.id || [...otro.classList].filter((c) => !c.startsWith('leaflet-z')).slice(0, 2).join('.') || otro.tagName);
  }
  return { que, fuera, tapan: [...tapan] };
}"""


def comprobar_foco_marcas(nav, base, cache, lengua, ancho, vista='mapa', con_ubicacion=True):
    """#306, punto 2 (WCAG 2.4.11): tabulando desde el principio de la página, el foco solo cae en marcas del mapa (pilas, vehículos,
    bicis) que se ven enteras: ni bajo la cabecera, la barra, la hoja, el panel, la píldora u otra marca, ni fuera de la pantalla."""
    fallos, donde = [], f'foco en las marcas ({lengua}, {ancho} px, {vista}, {"con" if con_ubicacion else "sin"} ubicación)'
    ctx = nav.new_context(viewport={'width': ancho, 'height': 740 if ancho < 900 else 800}, is_mobile=ancho < 900, has_touch=ancho < 900,
                          locale=lengua, geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]} if con_ubicacion else None,
                          permissions=['geolocation'] if con_ubicacion else [])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))

    def api(r):
        ruta = re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]
        r.fulfill(status=200 if ruta in SALIDAS else 404, content_type='application/json', body=json.dumps(SALIDAS.get(ruta, {})))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('() => !!window.estado', timeout=15000)
    if pag.is_visible('#bienvenida-todo'):
        pag.click('#bienvenida-todo')
    try:      # con las marcas ya pintadas (los vehículos llegan después)
        pag.wait_for_function("document.querySelectorAll('#mapa .leaflet-marker-icon').length >= 3", timeout=10000)
    except Exception:
        fallos.append(f'{donde}: no se pintan las marcas del mapa')
    pag.wait_for_timeout(1500)
    if vista != 'mapa':
        pag.click(f'.pestana-app[data-vista="{vista}"]')
        pag.wait_for_timeout(600)
    pag.evaluate('document.activeElement?.blur()')
    vistas = set()
    for _ in range(90):
        pag.keyboard.press('Tab')
        m = pag.evaluate(JS_FOCO_MARCA)
        if not m:
            continue
        vistas.add(m['que'])
        if m['fuera'] or m['tapan']:
            fallos.append(f'{donde}: el foco cae en una marca que no se ve entera: {m["que"]} '
                          f'({"fuera de la pantalla" if m["fuera"] else "tapada por " + ", ".join(m["tapan"])})')
            break
    if not vistas:
        fallos.append(f'{donde}: el tabulador no llega a ninguna marca del mapa (deben seguir alcanzándose las que se ven)')
    if ancho >= 900 and vista == 'mapa':
        fallos += _coste_del_tab(pag, donde)
    ctx.close()
    return fallos


# Probador de #440: con 120 marcas, cada Tab en el mapa tardaba 225 ms en la Raspberry (main, 0): el repaso probaba cinco toques por marca
# y escribía entre medida y medida. Con 600 marcas de teclado más, tabulando a ritmo de persona (cada 300 ms, más que el plazo de 250 ms
# del repaso: cada Tab repasa), desde la tecla hasta el foco nuevo; en la CI va más rápido que en la Raspberry (allí, ~12 ms con 745)
TAB_MS_MAXIMO = 50


def _coste_del_tab(pag, donde):
    n = pag.evaluate("""(() => { const m = window.__mapa, b = m.getBounds(), sw = b.getSouthWest(), ne = b.getNorthEast();
      for (let i = 0; i < 600; i++) {
        const lat = sw.lat + (ne.lat - sw.lat) * (0.1 + 0.8 * (Math.floor(i / 25) + 0.5) / 24), lon = sw.lng + (ne.lng - sw.lng) * (0.1 + 0.8 * ((i % 25) + 0.5) / 25);
        L.marker([lat, lon], { icon: L.divIcon({ className: 'humo-marca', iconSize: [18, 18] }), title: 'humo ' + i }).addTo(m);
      }
      window.__tab = []; let t0 = 0;
      addEventListener('keydown', (e) => { if (e.key === 'Tab') t0 = performance.now(); }, true);
      document.addEventListener('focusin', () => { if (t0) { window.__tab.push(performance.now() - t0); t0 = 0; } }, true);
      return document.querySelectorAll('#mapa .leaflet-marker-icon[tabindex]').length; })()""")
    pag.wait_for_timeout(600)
    pag.focus('#mapa')
    for _ in range(15):
        pag.keyboard.press('Tab')
        pag.wait_for_timeout(300)
    tiempos = sorted(pag.evaluate('window.__tab'))
    if not tiempos:
        return [f'{donde}: con {n} marcas, el tabulador no se mueve por el mapa']
    mediana = tiempos[len(tiempos) // 2]
    if mediana > TAB_MS_MAXIMO:
        return [f'{donde}: con {n} marcas, cada Tab en el mapa tarda {mediana:.0f} ms (mediana; máximo {tiempos[-1]:.0f}); como mucho {TAB_MS_MAXIMO}']
    return []



# #466 (revisor 1): la ayuda del teclado («Flechas para moverte por el mapa…»), con el foco en el mapa, no pisa lo que ya flota sobre él: la
# píldora de Seguir, el panel de Cerca, el marcador de la repetición, los controles, los créditos ni el vehículo seguido con sus etiquetas
# (vuelta 2: a 900 tapaba el vehículo); y queda dentro del mapa. En `bottom: 24px` tapaba la píldora a 900 y 1280, y centrada en toda la zona del mapa caía sobre el panel a 900
JS_AYUDA_TECLADO = """() => { const a = document.querySelector('#mapa-ayuda');
  if (!a.checkVisibility()) return { visible: false, foco: document.activeElement.id, visible_foco: document.querySelector('#mapa').matches(':focus-visible') };
  const r = a.getBoundingClientRect(), m = document.querySelector('#mapa').getBoundingClientRect();
  const cortan = (x, y) => Math.min(x.right, y.right) > Math.max(x.left, y.left) && Math.min(x.bottom, y.bottom) > Math.max(x.top, y.top);
  const pisa = new Set();
  const siguiendo = !!document.querySelector('#mapa .destino-bus, #mapa .parada-seguida');     // entonces solo queda ese vehículo en el mapa
  for (const s of ['#pildora-bus', '#hoja-buses', '#hoja-parada', '#marcador', '.controles .control', '.leaflet-control', '#vista-lineas', '#vista-favoritos', '#vista-info',
                   ...(siguiendo ? ['.destino-bus', '.parada-seguida', '.leaflet-marker-icon:has(.vehiculo)', '.tren-mapa', '.bus-animado'] : [])])
    for (const e of document.querySelectorAll(s)) if (e.checkVisibility() && cortan(r, e.getBoundingClientRect())) pisa.add(s);
  return { visible: true, pisa: [...pisa], fuera: r.left < m.left - 0.5 || r.right > m.right + 0.5 || r.top < m.top - 0.5 || r.bottom > m.bottom + 0.5,
    caja: [r.left, r.top, r.right, r.bottom].map(Math.round), mapa: [m.left, m.top, m.right, m.bottom].map(Math.round) }; }"""


def comprobar_ayuda_teclado(nav, base, cache, lengua, capturas=None):
    fallos = []
    for ancho, caso in ((1280, 'seguir'), (900, 'seguir'), (360, 'seguir'), (900, 'repeticion'), (1280, 'repeticion')):
        donde = f'ayuda del teclado ({lengua}, {ancho} px, {"siguiendo un bus desde Cerca" if caso == "seguir" else "repetición, con el marcador"})'
        movil = ancho < 900
        ctx = nav.new_context(viewport={'width': ancho, 'height': 740 if movil else 800}, is_mobile=movil, has_touch=movil, locale=lengua,
                              geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        datos = {**SALIDAS['/api/datos'], **(SIMULACION if caso == 'repeticion' else {})}

        def api(r, *_, datos=datos):
            ruta = re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]
            cuerpo = datos if ruta == '/api/datos' else SALIDAS.get(ruta)
            r.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo or {}))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); "
                            "localStorage.setItem('plataforma.paradas', JSON.stringify("
                            f"[{{id: 'euskotren:1', nombre: 'Amara', grupo: 'euskotren', tipo: 'tren', lat: {ORIGEN[0] + 0.001}, lon: {ORIGEN[1]}}}]));")
        try:
            pag.goto(f'{base}/index.html', wait_until='load')
            pag.wait_for_function('() => !!window.estado', timeout=15000)
            if pag.is_visible('#bienvenida-todo'):
                pag.click('#bienvenida-todo')
            pag.wait_for_timeout(1200)
            if caso == 'seguir':
                pag.click('.pestana-app[data-vista="cerca"]')
                pag.wait_for_selector('#cerca-lista li.salida[data-linea="E1"] .salida-fila', timeout=10000)
                pag.evaluate("document.querySelector('#cerca-lista li.salida[data-linea=\"E1\"] .salida-fila').focus()")
                pag.keyboard.press('Enter')
                pag.wait_for_function("!document.querySelector('#pildora-bus').hidden", timeout=5000)
                pag.wait_for_selector('.destino-bus', state='attached', timeout=5000)
                pag.wait_for_timeout(600)
                # El vehículo seguido, arriba y en el centro de lo que se ve del mapa (a la derecha del panel): donde iría la ayuda si no lo esquivara
                pag.evaluate("""(() => { const v = document.querySelector('#mapa :is(.leaflet-marker-icon:has(.vehiculo), .tren-mapa, .bus-animado)');
                  if (!v) return; const r = v.getBoundingClientRect(), m = document.querySelector('#mapa').getBoundingClientRect();
                  const h = document.querySelector('#hoja-buses').getBoundingClientRect(), panel = h.width < m.width * 0.6 && h.right > m.left ? h.right : m.left;
                  const cab = document.querySelector('.cabecera').getBoundingClientRect().bottom, arriba = Math.max(m.top, cab);
                  window.__mapa.panBy([r.left + r.width / 2 - (panel + m.right) / 2, r.top + r.height / 2 - (arriba + 30)], { animate: false }); })()""")
            else:
                pag.wait_for_function("document.querySelector('#marcador')?.checkVisibility()", timeout=8000)
                pag.keyboard.press('Shift')        # con el teclado: el foco que pone el código también es «visible»
            pag.wait_for_timeout(600)
            pag.evaluate("document.querySelector('#mapa').focus()")
            pag.wait_for_timeout(300)
            m = pag.evaluate(JS_AYUDA_TECLADO)
            if capturas:
                pag.screenshot(path=f'{capturas}/frontend-466-ayuda-{lengua}-{ancho}-{caso}.png')
            if not m['visible']:
                fallos.append(f'{donde}: con el foco del teclado en el mapa no sale la ayuda ({m})')
            elif m['pisa'] or m['fuera']:
                fallos.append(f'{donde}: la ayuda {"pisa " + ", ".join(m["pisa"]) if m["pisa"] else "se sale del mapa"} (ayuda {m["caja"]}, mapa {m["mapa"]})')
            if m['visible']:
                # #471: en el móvil, una línea; y se va con la primera flecha (lo que tapaba vuelve al Tab)
                lineas = pag.evaluate("(() => { const a = document.querySelector('#mapa-ayuda'), lh = parseFloat(getComputedStyle(a).lineHeight) || 20;"
                                      " return Math.round((a.clientHeight - parseFloat(getComputedStyle(a).paddingTop) - parseFloat(getComputedStyle(a).paddingBottom)) / lh); })()")
                if movil and lineas > 1:
                    fallos.append(f'{donde}: en el móvil la ayuda ocupa {lineas} líneas (debe ser una)')
                pag.keyboard.press('ArrowRight')
                pag.wait_for_timeout(200)
                if pag.evaluate("document.querySelector('#mapa-ayuda').checkVisibility()"):
                    fallos.append(f'{donde}: la ayuda sigue a la vista tras la primera flecha')
        except Exception as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        ctx.close()
    print(f'ayuda del teclado ({lengua}): {len(fallos)} fallos')
    return fallos

# #464: en la repetición, el marcador plegado ocupa en el móvil tres cuartos del ancho bajo la cabecera. Lo que la app encuadra en lo que se
# ve (el vehículo seguido con su destino, la chincheta) no puede quedar debajo: devuelve lo que pisa el marcador
JS_BAJO_MARCADOR = """(sel) => { const mc = document.querySelector('#marcador'), m = mc.getBoundingClientRect();
  if (mc.hidden || mc.open || !m.width) return { marcador: mc.hidden ? 'oculto' : mc.open ? 'abierto' : 'sin caja' };
  const pisa = (r) => r.width && r.height && r.left < m.right && r.right > m.left && r.top < m.bottom && r.bottom > m.top;
  const nombre = (e) => e.id || [...e.classList].filter((c) => !c.startsWith('leaflet-')).slice(0, 2).join('.') || e.tagName;
  const lo = [...document.querySelectorAll(sel)], d = lo[0]?.closest('.destino-bus')?.getBoundingClientRect();
  // Seguir: el vehículo seguido es el que lleva el destino junto a él (los demás trenes siguen en el mapa)
  const cerca = d && [...document.querySelectorAll('.tren-mapa, .bus-animado, .leaflet-marker-icon:has(.vehiculo)')].map((e) => [e, e.getBoundingClientRect()])
    .filter(([, r]) => r.width).sort(([, a], [, b]) => Math.hypot(a.x - d.x, a.y - d.y) - Math.hypot(b.x - d.x, b.y - d.y))[0];
  if (cerca && Math.hypot(cerca[1].x - d.x, cerca[1].y - d.y) < 60) lo.push(cerca[0]);
  return { caja: [m.left, m.top, m.right, m.bottom].map(Math.round), vistos: lo.filter((e) => e.getBoundingClientRect().width).map(nombre),
    pisados: lo.filter((e) => pisa(e.getBoundingClientRect())).map((e) => nombre(e) + ' ' + JSON.stringify([e.getBoundingClientRect().top, e.getBoundingClientRect().bottom].map(Math.round))) }; }"""


def comprobar_marcador_no_tapa(nav, base, cache, lengua, capturas=None):
    """#464: repetición con ubicación, a 360×640 y 390×664 (donde el marcador plegado es más ancho que el 60 % del mapa). Seguir un bus desde
    Cerca deja el vehículo y su destino fuera del marcador; la chincheta abre entera por debajo de él."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    salidas = {**SALIDAS, '/api/datos': {**SALIDAS['/api/datos'], **SIMULACION}}
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        route.fulfill(status=200 if ruta in salidas else 404, content_type='application/json', body=json.dumps(salidas.get(ruta, {})))

    for ancho, alto in ((360, 640), (390, 664), (768, 1024)):      # #471: y en la tableta en vertical (601–899 px)
        donde = f'marcador de la repetición ({lengua}, {ancho}×{alto})'
        ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=True, has_touch=True, locale=lengua,
                              geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, donde=donde: fallos.append(f'{donde}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');")

        def mirar(paso, sel, cuantos=1):
            pag.wait_for_timeout(1500)         # el encuadre (animado) termina
            m = pag.evaluate(JS_BAJO_MARCADOR, sel)
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/frontend-464-{lengua}-{ancho}-{paso.split(" ")[0]}.png')
            if 'marcador' in m:
                fallos.append(f'{donde}: {paso}: el marcador debería verse plegado ({m["marcador"]})')
            elif len(m['vistos']) < cuantos:
                fallos.append(f'{donde}: {paso}: no se ve lo que hay que comprobar ({m["vistos"]})')
            elif m['pisados']:
                fallos.append(f'{donde}: {paso}: queda bajo el marcador {m["caja"]}: {m["pisados"]}')

        try:
            pag.goto(f'{base}/index.html', wait_until='load')
            entrar_en_cerca(pag)
            pag.wait_for_selector('#marcador:not([hidden])', timeout=5000)
            if pag.evaluate("document.querySelector('#hoja-buses').dataset.abierta") != 'true':
                tocar(pag, '#hoja-asa')
            tocar(pag, '#cerca-lista li.salida[data-linea="E1"] .salida-fila')
            pag.wait_for_selector('.destino-bus', state='attached', timeout=5000)
            mirar('seguir un bus', '.destino-bus > *', 2)     # el destino y el vehículo
            # #471: lo que se encuadra descuenta el marcador plegado en todos los anchos del móvil y la tableta (a 768 ocupaba el 47 % y no contaba)
            cuenta = pag.evaluate("""async () => { const { rectVisible } = await import('./centrar.js'); const { caja, m } = rectVisible(window.mapa);
              const r = document.querySelector('#marcador').getBoundingClientRect(); return { arriba: Math.round(m.arriba), hasta: Math.round(r.bottom - caja.top) }; }""")
            if cuenta['arriba'] < cuenta['hasta']:
                fallos.append(f'{donde}: lo que se ve del mapa no descuenta el marcador plegado ({cuenta})')
            tocar(pag, '#pb-cerrar')
            pag.wait_for_selector('#pildora-bus', state='hidden', timeout=3000)
            pag.evaluate("window.Chincheta.elegir({ alConfirmar() {}, alCancelar() {}, alUsarUbicacion() {} })")
            pag.wait_for_selector('.chincheta-cabeza', state='attached', timeout=3000)
            mirar('chincheta', '.chincheta-cabeza')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        ctx.close()
    print(f'marcador de la repetición ({lengua}): {len(fallos)} fallos')
    return fallos

# #444-1: el viaje del director en su iPhone (0.98.3): Txara II → Pasai San Pedro, sin ubicación. De oeste a este y junto a la costa: con
# la salida y el destino bajo la hoja, lo que quedaba a la vista era el mar
COSTA_DESDE = {'valor': 'TX2', 'id': 'TX2', 'nombre': 'Txara II', 'municipio': 'Donostia', 'tipo': 'parada', 'lat': 43.3112, 'lon': -1.9595, 'operadores': ['Dbus']}
COSTA_HASTA = {'valor': 'PSP', 'id': 'PSP', 'nombre': 'Pasai San Pedro', 'municipio': 'Pasaia', 'tipo': 'parada', 'lat': 43.3234, 'lon': -1.9236, 'operadores': ['Dbus']}
# Ventanas de Safari en el iPhone con sus barras (lo que queda para la página): 15 Pro, 12–14, SE / mini, y el Android pequeño de siempre
VENTANAS_IPHONE = ((393, 659), (390, 664), (375, 553), (360, 640))
PANTALLA_BAJA = 600      # por debajo, basta con que la salida y el destino queden enteros a la vista, aunque la franja mida menos de 160 px


def comprobar_viaje_costa(nav, base, cache, lengua, ancho, alto, capturas=None):
    """#444-1: sin ubicación, con un viaje calculado y la lista de resultados abierta (sin tocar ninguna opción), la salida y el destino
    se ven enteros en la franja del mapa entre la cabecera y la hoja, sin nada encima (la píldora, la «i», otra marca); también con una
    opción abierta. En pantallas de 600 px o más, la franja mide al menos 160 px (como en «¿a dónde vas?»); en las más bajas basta con
    que los dos marcadores quepan enteros."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'viaje junto a la costa ({lengua}, {ancho}×{alto}, sin ubicación)'
    a, b = (COSTA_DESDE['lat'], COSTA_DESDE['lon']), (COSTA_HASTA['lat'], COSTA_HASTA['lon'])

    def it(sale):
        lugar = lambda n, q: {'id': n, 'nombre': n, 'lat': q[0], 'lon': q[1]}
        medio = ((a[0] + b[0]) / 2 + 0.002, (a[1] + b[1]) / 2)
        return {'salida': sale, 'llegada': '18:31', 'duracion_min': 25, 'transbordos': 0, 'caminando_m': 300, 'con_tiempo_real': 0, 'vehiculos': 1,
                'etiqueta': None, 'tramos': [
                    {'tipo': 'pie', 'desde': lugar('origen', a), 'hasta': lugar('Txara II', a), 'salida': sale, 'llegada': sale, 'minutos': 2, 'metros': 150, 'trazo': [list(a), list(a)]},
                    {'tipo': 'viaje', 'desde': lugar('Txara II', a), 'hasta': lugar('Pasai San Pedro', b), 'salida': sale, 'llegada': '18:29', 'minutos': 22,
                     'modo': 'bus', 'modo_texto': 'Bus', 'linea': '29', 'color': '#00843d', 'operador': 'Dbus', 'destino_linea': 'Pasai San Pedro',
                     'paradas': 12, 'trazo': [list(a), list(medio), list(b)], 'intermedias': [], 'tiempo_real': None},
                    {'tipo': 'pie', 'desde': lugar('Pasai San Pedro', b), 'hasta': lugar('destino', b), 'salida': '18:29', 'llegada': '18:31', 'minutos': 2, 'metros': 150, 'trazo': [list(b), list(b)]}]}

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get('q', [''])[0].lower()
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': [COSTA_HASTA] if q.startswith('pas') else [COSTA_DESDE]}
        elif ruta == '/api/plan/planificar':
            cuerpo = {'fecha': '2099-01-01', 'hora': '18:00', 'desde': {'nombre': 'Txara II', 'lat': a[0], 'lon': a[1]},
                      'hasta': {'nombre': 'Pasai San Pedro', 'lat': b[0], 'lon': b[1]}, 'tiempo_real': None,
                      'itinerarios': [it('18:06'), it('18:21'), it('18:36')]}
        else:
            cuerpo = SALIDAS.get(ruta)
        if cuerpo is None:
            route.fulfill(status=404, content_type='application/json', body='{}')
        else:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))

    ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=True, has_touch=True, locale=lengua, permissions=[])
    pag = ctx.new_page()
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); "
                        "localStorage.setItem('plataforma.paradas', '[]');")

    def a_la_vista(paso):
        pag.wait_for_timeout(900)          # la hoja sube o baja (0,2 s), se para y el mapa se encuadra una vez (#431)
        m = pag.evaluate(JS_VIAJE_A_LA_VISTA)
        extremos = pag.evaluate("""() => { const r = (s) => document.querySelector(s)?.getBoundingClientRect();
          const cab = r('.cabecera'), hoja = r('#hoja-buses'), arriba = cab && cab.height ? cab.bottom : 0, abajo = hoja && hoja.height ? hoja.top : innerHeight;
          // ¿Algo encima? ● y ■ no reciben toques (interactive: false), así que elementFromPoint da lo que hay debajo o encima de ellos: el
          // fondo del mapa o el trazado no tapan; sí la píldora, la «i», cualquier control, una ventana, otra marca o lo de fuera del mapa
          const mapa = document.querySelector('#mapa');
          const tapa = (x, y) => { const a = document.elementFromPoint(x, y);
            if (!a) return null;
            const o = !mapa.contains(a) ? a : a.closest('.leaflet-control, .leaflet-popup, .leaflet-marker-icon');
            return o ? (o.id || [...o.classList].filter((c) => !c.startsWith('leaflet-z')).slice(0, 2).join('.') || o.tagName) : null; };
          return [...document.querySelectorAll('.plan-extremo')].map((e) => e.getBoundingClientRect()).filter((b) => b.width)
            .map((b) => ({ dentro: b.top >= arriba - 1 && b.bottom <= abajo + 1 && b.left >= -1 && b.right <= innerWidth + 1, caja: [b.left, b.top, b.width, b.height].map(Math.round),
              tapan: [...new Set([[.5, .5], [.25, .25], [.75, .25], [.25, .75], [.75, .75]].map(([fx, fy]) => tapa(b.left + b.width * fx, b.top + b.height * fy)).filter(Boolean))] })); }""")
        franja = m['abajo'] - m['arriba']
        if len(extremos) < 2 or not all(e['dentro'] for e in extremos) or m['fuera']:
            fallos.append(f'{donde}: la salida y el destino no se ven enteros entre la cabecera y la hoja ({paso}): {m}, extremos {extremos}')
        elif any(e['tapan'] for e in extremos):
            fallos.append(f'{donde}: la salida o el destino quedan tapados ({paso}): {[e for e in extremos if e["tapan"]]}')
        elif alto >= PANTALLA_BAJA and franja < 160:
            fallos.append(f'{donde}: la franja del mapa con el viaje mide {franja} px, menos de 160 ({paso}): {m}')
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-444-{lengua}-{ancho}x{alto}-{paso.split(":")[0].replace(" ", "-")}.png')

    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.fill('#adv-hasta', 'pas')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_selector('#adv-desde', state='visible', timeout=3000)
        pag.fill('#adv-desde', 'txa')
        pag.wait_for_selector('#adv-sug-desde .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-desde .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length > 0", timeout=8000)
        a_la_vista('resultados: la lista abierta')
        tocar(pag, '#adv-fila-0')
        pag.wait_for_selector('#adv-det-0 .adv-pasos', timeout=3000)
        a_la_vista('opción abierta')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({e})')
    ctx.close()
    return fallos


def comprobar_capas_atras(nav, base, cache, lengua, ancho=390):
    """#366: seguir un bus y la chincheta con la misma regla del historial (capa.js: marca con id, nunca back()). Se entra desde otra
    página para ver si algo «saca» de la app. 1) dejar de seguir y abrir la chincheta en el mismo manejador: sigue abierta y Atrás la
    cancela. 2) seguir, abrir la chincheta y cerrarla con su botón: el primer Atrás no cierra el seguimiento, el segundo sí. 3) 20 ciclos
    de seguir y dejar de seguir: como mucho una entrada de más."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'capas con Atrás ({lengua}, {ancho} px)'
    ctx = nav.new_context(viewport={'width': ancho, 'height': 800}, is_mobile=ancho < 900, has_touch=ancho < 900, locale=lengua,
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    respuestas = {**SALIDAS, '/api/plan/lugares': {'lugares': ADV_DESTINOS}}     # «¿A dónde vas?» con sugerencias que tabular

    def api(r):
        ruta = re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]
        r.fulfill(status=200 if ruta in respuestas else 404, content_type='application/json', body=json.dumps(respuestas.get(ruta, {})))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    pag.goto(f'{base}/LEEME.md', wait_until='load')            # la página de antes: volver a ella es salir de la app
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('() => !!window.Chincheta && !!window.estado', timeout=15000)
    if pag.is_visible('#bienvenida-todo'):
        pag.click('#bienvenida-todo')
    pag.evaluate("""() => { document.querySelector('.pestana-app[data-vista="cerca"]')?.click(); window.__vivo = 1; window.__c = [];
      window.__abrir = (k) => { window.__c[k] = 0; return Chincheta.elegir({ alConfirmar() {}, alCancelar: () => { window.__c[k]++; } }); };
      window.__seguir = () => document.querySelector('#cerca-lista li.salida[data-viaje]:not([data-viaje=""]) .salida-fila').click(); }""")
    try:
        pag.wait_for_selector('#cerca-lista li.salida[data-viaje]:not([data-viaje=""]) .salida-fila', state='attached', timeout=8000)
    except PlaywrightTimeout:
        ctx.close()
        return fallos + [f'{donde}: Cerca no muestra ninguna salida que se pueda seguir']
    leer = """() => ({ vivo: window.__vivo === 1, chincheta: !!(window.Chincheta && Chincheta.abierta()), c: window.__c,
      siguiendo: !document.querySelector('#pildora-bus').hidden, h: history.length })"""

    def vivo():
        try:
            return pag.evaluate(leer)
        except Exception as e:  # noqa: BLE001 — fuera de la app no hay `window.__vivo` (o ni siquiera la página)
            return {'vivo': False, 'error': str(e)}

    def atras():
        pag.evaluate('() => history.back()')
        pag.wait_for_timeout(700)

    def paso(nombre, cond, d):
        if not cond:
            fallos.append(f'{donde}: {nombre} ({d})')

    # 1)
    pag.evaluate('() => __seguir()')
    pag.wait_for_timeout(500)
    d = vivo()
    paso('1) tocar una salida debe empezar a seguirla', d.get('siguiendo'), d)
    pag.evaluate("() => { document.querySelector('#pb-cerrar').click(); __abrir(0); }")
    pag.wait_for_timeout(700)
    d = vivo()
    paso('1) dejar de seguir y abrir la chincheta a la vez: la chincheta sigue abierta a los 700 ms',
         d.get('vivo') and d['chincheta'] and not d['siguiendo'] and d['c'][0] == 0, d)
    atras()
    d = vivo()
    paso('1) y Atrás la cancela, sin salir de la app', d.get('vivo') and not d['chincheta'] and d['c'][0] == 1, d)
    # 2)
    if d.get('vivo'):
        pag.evaluate('() => __seguir()')
        pag.wait_for_timeout(500)
        pag.evaluate("() => { __abrir(1); }")
        pag.wait_for_timeout(300)
        pag.evaluate("() => document.querySelector('#chincheta-cancelar').click()")
        pag.wait_for_timeout(700)
        d = vivo()
        paso('2) cerrar la chincheta con su botón no deja de seguir', d.get('vivo') and not d['chincheta'] and d['siguiendo'], d)
        atras()
        d = vivo()
        paso('2) el primer Atrás después no cierra el seguimiento', d.get('vivo') and d['siguiendo'], d)
        atras()
        d = vivo()
        paso('2) el segundo Atrás lo cierra, sin salir de la app', d.get('vivo') and not d['siguiendo'], d)
    # 3)
    if d.get('vivo'):
        h0 = d['h']
        for _ in range(20):
            pag.evaluate("() => { __seguir(); document.querySelector('#pb-cerrar').click(); }")
        pag.wait_for_timeout(300)
        d = vivo()
        paso('3) 20 ciclos de seguir y dejar de seguir: como mucho una entrada de más', d.get('vivo') and d['h'] - h0 <= 1 and not d['siguiendo'],
             {**d, 'h0': h0})
    ctx.close()
    return fallos
# ---------------------------------------------------------------------------------------------- #366 (capa con Atrás): fin


# ==== #368 (3) y #391 (decisión del director): «Acerca el mapa para ver las paradas» ya no existe. En Mapa, a zoom 13 (donde salía), en el
# móvil a 360 y 390 px, con y sin ubicación: no hay aviso ni su texto, y ⌖ sigue siendo la píldora «Activar ubicación» sin ubicación
FRASES_AVISO_ZOOM = ('Acerca el mapa para ver las paradas', 'Hurbildu mapa geltokiak ikusteko', 'Zoom in to see the stops')
JS_AVISO_ACTIVAR = """(frases) => ({ aviso: !!document.querySelector('#aviso-zoom, .aviso-zoom'), texto: frases.filter((f) => document.body.innerText.includes(f)),
  pildora: document.querySelector('#btn-ubicacion').classList.contains('pildora') })"""


def comprobar_sin_aviso_zoom(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        route.fulfill(status=200 if ruta in SALIDAS else 404, content_type='application/json', body=json.dumps(SALIDAS.get(ruta, {})))

    for ancho in (360, 390):
        for con_ubicacion in (False, True):
            donde = f'sin aviso de zoom ({lengua}, {ancho} px, {"con" if con_ubicacion else "sin"} ubicación)'
            ctx = nav.new_context(viewport={'width': ancho, 'height': 760}, is_mobile=True, has_touch=True, locale=lengua,
                                  geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 20} if con_ubicacion else None,
                                  permissions=['geolocation'] if con_ubicacion else [])
            pag = ctx.new_page()
            pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
            pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                                content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
            pag.route(re.compile(r'/api/'), api)
            pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
            pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
            pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
            pag.goto(f'{base}/index.html', wait_until='load')
            try:
                try:
                    pag.wait_for_selector('#bienvenida:not([hidden])', timeout=2000)
                    pag.click('#bienvenida-todo')
                except PlaywrightTimeout:
                    pass
                pag.wait_for_selector('.bus-animado .cuerpo', timeout=15000)
                if con_ubicacion:
                    pag.wait_for_function('() => !!window.estado.yo', timeout=8000)
                pag.wait_for_timeout(600)
                pag.evaluate('() => __mapa.setZoom(13, { animate: false })')
                esperar_mapa_quieto(pag)
                pag.wait_for_timeout(800)
                d = pag.evaluate(JS_AVISO_ACTIVAR, list(FRASES_AVISO_ZOOM))
                if d['aviso'] or d['texto']:
                    fallos.append(f'{donde}: sale el aviso «Acerca el mapa para ver las paradas», que el director quitó (#391) ({d})')
                if not con_ubicacion and not d['pildora']:
                    fallos.append(f'{donde}: sin ubicación, ⌖ es la píldora «Activar ubicación» ({d})')
                if capturas:
                    pag.screenshot(path=f'{capturas}/frontend-368-aviso-{lengua}-{ancho}-{"con" if con_ubicacion else "sin"}.png', clip={'x': 0, 'y': 0, 'width': ancho, 'height': 200})
            except PlaywrightTimeout as e:
                fallos.append(f'{donde}: no se llega al mapa a zoom 13: {e}')
            ctx.close()
    print(f'sin aviso de zoom ({lengua}): {len(fallos)} fallos', flush=True)
    return fallos
# ==== fin #368 (3) y #391


# #386 (1): en iOS el teclado no encoge la página, solo `visualViewport`; Chromium sí la encoge, así que se simula con uno falso que
# pierde `tec` px por abajo. Con el teclado, el campo activo y su primera sugerencia quedan dentro de lo visible y sin nada encima
TECLADO_FALSO = """(() => { let tec = 0; const vv = new EventTarget();
  Object.defineProperties(vv, { offsetTop: { get: () => 0 }, offsetLeft: { get: () => 0 }, scale: { get: () => 1 },
    width: { get: () => innerWidth }, height: { get: () => innerHeight - tec } });
  Object.defineProperty(window, 'visualViewport', { configurable: true, get: () => vv });
  window.__teclado = (px) => { tec = px; vv.dispatchEvent(new Event('resize')); }; })();"""
JS_TECLADO = """(vis) => {
  const a = document.activeElement, li = document.querySelector(a?.id === 'adv-desde' ? '#adv-sug-desde li' : '#adv-sug-hasta li');
  const caja = (e) => { if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom)]; };
  const libre = (e) => { if (!e) return false; const r = e.getBoundingClientRect(), y = Math.min(r.top + r.height / 2, vis - 1);   // a la izquierda,
    return [r.left + 8, r.left + r.width / 2, r.right - 8].every((x) => { const d = document.elementFromPoint(x, y); return !!d && e.contains(d); }); };   // centro y derecha
  return { id: a?.id, campo: caja(a), sug: caja(li), libres: [libre(a?.closest('.adv-campo') || a), libre(li)], hoja: document.querySelector('#hoja-buses').style.bottom };
}"""


def comprobar_teclado(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query).get('q', [''])[0]
        cuerpo = ({'lugares': DDAD_GROS if q.lower().startswith('gr') else DDAD_SEIS} if ruta == '/api/plan/lugares' else SALIDAS.get(ruta))
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo or {}))

    # Con «Texto grande» (probador de #389): al elegir el origen, lo de encima de Destino cambia de alto después de que `aLaVista` desplace
    for ancho, alto, tecla, grande in ((360, 640, 300, False), (360, 640, 300, True), (390, 844, 336, True)):
        vis = alto - tecla
        donde = f'teclado sobre «¿A dónde vas?» ({lengua}, {ancho}×{alto}, teclado de {tecla} px{", texto grande" if grande else ""})'
        ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce')
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(TECLADO_FALSO)
        pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si'); "
                            f"localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.textoGrande', '{'si' if grande else 'no'}');")
        pag.goto(f'{base}/index.html', wait_until='load')
        medida = f'{ancho}{"-grande" if grande else ""}'

        def mirar(campo):
            m = pag.evaluate(JS_TECLADO, vis)
            if capturas:
                pag.screenshot(path=f'{capturas}/frontend-386-teclado-{lengua}-{medida}-{campo[1:]}.png')
            if m['id'] != campo[1:]:
                fallos.append(f'{donde}: el foco sigue en {campo} ({m["id"]})')
            if not m['campo'] or m['campo'][0] < 0 or m['campo'][1] > vis or not m['libres'][0]:
                fallos.append(f'{donde}: {campo} queda a la vista sobre el teclado (lo visible acaba en {vis}; {m})')
            # Sin botones entre los campos (#386), la primera sugerencia entera en todos los casos, también con «Texto grande» a 360
            if not m['sug'] or m['sug'][0] < 0 or m['sug'][1] > vis or not m['libres'][1]:
                fallos.append(f'{donde}: la primera sugerencia de {campo} queda a la vista sobre el teclado (lo visible acaba en {vis}; {m})')
        antes = len(fallos)
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            tocar(pag, '#adv-hasta')
            # Como la persona: Origen «gr», toca la sugerencia (el foco pasa a Destino) y escribe «am», con el teclado abierto todo el rato
            pag.focus('#adv-desde')
            pag.evaluate(f'window.__teclado({tecla})')
            pag.keyboard.type('gr')
            pag.wait_for_selector('#adv-sug-desde li', state='attached', timeout=5000)
            pag.wait_for_timeout(350)                  # el rAF de hoja.js y la transición de la hoja
            mirar('#adv-desde')
            pag.tap('#adv-sug-desde li button')
            pag.wait_for_function("document.activeElement?.id === 'adv-hasta'", timeout=3000)
            pag.keyboard.type('am')
            pag.wait_for_selector('#adv-sug-hasta li', state='attached', timeout=5000)
            pag.wait_for_timeout(500)
            mirar('#adv-hasta')
            pag.evaluate('window.__teclado(0)')
            pag.evaluate("document.activeElement.blur()")
            pag.wait_for_timeout(100)
            if pag.evaluate("document.querySelector('#hoja-buses').style.bottom"):
                fallos.append(f'{donde}: sin teclado ni campo activo, la hoja vuelve a su sitio')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: {e}')
        finally:
            ctx.close()
        print(f'{donde}: {len(fallos) - antes} fallos', flush=True)
    return fallos


# #386 (2 y 4): «Desde dónde / A dónde» en una sola caja, sin botones entre los campos; debajo el historial (al menos dos filas enteras sobre la
# barra de pestañas) y, bajando, las paradas y «Acerca de los datos». Con ubicación (?yo=), sin «Elegir en el mapa» arriba: está como fila al
# enfocar «Desde dónde». Sin ubicación, la píldora arriba abre la chincheta y al cancelar devuelve el foco. Atrás cierra el panel sin salir de la app
JS_CAJA_386 = """() => { const $ = (s) => document.querySelector(s), r = (e) => e.getBoundingClientRect();
  const desde = $('#adv-desde'), hasta = $('#adv-hasta'), barra = r($('.barra-pestanas')), hoja = r($('#hoja-buses'));
  const entre = [...document.querySelectorAll('button')].filter((b) => b.checkVisibility() && (desde.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
    && (b.compareDocumentPosition(hasta) & Node.DOCUMENT_POSITION_FOLLOWING)).map((b) => b.id || b.className);
  const fondo = Math.min(hoja.bottom, barra.height ? barra.top : innerHeight);
  const filas = [...document.querySelectorAll('#adv-recientes .adv-reciente')].filter((b) => b.checkVisibility());
  const enteras = filas.filter((b) => r(b).bottom <= fondo + 0.5 && r(b).top >= hoja.top).length;
  const lineas = [...document.querySelectorAll('.adv-linea')].filter((e) => e.checkVisibility()).map((e) => Math.round(r(e).height));
  return { lineas, campos: [desde, hasta].every((e) => e.checkVisibility() && r(e).bottom <= fondo), entre, filas: filas.length, enteras,
    pildora: $('#od-mapa').checkVisibility(), placeholders: [desde.placeholder, hasta.placeholder], quiere: [t('Desde dónde'), t('A dónde')],
    abierto: $('#panel-cerca').classList.contains('od-abierto'), fijas: $('#adv-fijas').checkVisibility(), mapa: $('#adv-mapa').checkVisibility(),
    yo: $('#adv-yo').checkVisibility(), foco: document.activeElement?.id || '', origen: desde.value, vista: document.body.dataset.vista,
    retirados: ['#adv-usar-yo', '#cerca-donde', '#cerca-usar-yo', '#cerca-reintentar'].filter((x) => $(x)), acercaCaja: $('.acerca-caja').checkVisibility() }; }"""
CAJA_RECIENTES = [{'valor': f'R{i}', 'nombre': n, 'lat': 43.31 + i / 1000, 'lon': -1.98} for i, n in enumerate(('Zuloagatarren plaza', 'Anoeta', 'Amara Geltokia'))]


def comprobar_caja_386(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        route.fulfill(status=200 if ruta in SALIDAS else 404, content_type='application/json', body=json.dumps(SALIDAS.get(ruta, {})))

    for con in (True, False):
        antes = len(fallos)
        donde = f'caja de Cerca ({lengua}, 360×640, {"con" if con else "sin"} ubicación)'
        ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce')
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
          localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.destinos', {json.dumps(json.dumps(CAJA_RECIENTES))});""")
        foto = lambda nombre, c=con: capturas and pag.screenshot(path=f'{capturas}/frontend-386-{lengua}-{"con" if c else "sin"}-{nombre}.png')
        pag.goto(f'{base}/index.html' + (f'?yo={ORIGEN[0]},{ORIGEN[1]}' if con else ''), wait_until='load')
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_selector('#cerca-salidas-0 li.salida' if con else '#od-mapa', state='attached' if con else 'visible', timeout=8000)
            pag.wait_for_timeout(600)
            m = pag.evaluate(JS_CAJA_386)
            foto('1-reposo')
            if m['lineas'] != [44, 44] or not m['campos'] or m['placeholders'] != m['quiere']:
                fallos.append(f'{donde}: una caja con dos líneas de 44 px, «{m["quiere"][0]}» y «{m["quiere"][1]}», a la vista ({m})')
            if m['entre']:
                fallos.append(f'{donde}: hay botones entre los dos campos: {m["entre"]}')
            if m['enteras'] < 2:
                fallos.append(f'{donde}: en reposo, al menos dos filas del historial enteras sobre la barra ({m["enteras"]} de {m["filas"]})')
            if m['pildora'] == con:
                fallos.append(f'{donde}: «Elegir en el mapa» arriba solo sin ubicación (se ve: {m["pildora"]})')
            if m['retirados'] or m['acercaCaja']:
                fallos.append(f'{donde}: quedan botones retirados ({m["retirados"]}) o la caja plegable «Acerca de los datos» ({m["acercaCaja"]})')
            if con:
                pag.evaluate("document.querySelector('#hoja-cuerpo').scrollTop = 99999")
                pag.wait_for_timeout(300)
                bajo = pag.evaluate("""() => { const c = document.querySelector('#hoja-cuerpo').getBoundingClientRect(), t = document.querySelector('#cerca-lista .cerca-tarjeta'),
                  a = document.querySelector('#cerca-acerca').getBoundingClientRect();
                  return { paradas: !!t, acerca: a.height >= 44 && a.bottom <= c.bottom + 1 && a.top >= c.top - 1 }; }""")
                if not bajo['paradas'] or not bajo['acerca']:
                    fallos.append(f'{donde}: bajando, las paradas y al final «Acerca de los datos» ({bajo})')
                foto('2-bajando')
                pag.evaluate("document.querySelector('#hoja-cuerpo').scrollTop = 0")
                # Escribiendo en «Desde dónde»: la fila «Elegir en el mapa» (la vía discreta con ubicación); «Ubicación actual» no, el campo ya lo dice
                tocar(pag, '#adv-desde')
                pag.wait_for_timeout(300)
                m = pag.evaluate(JS_CAJA_386)
                foto('3-desde')
                if not m['abierto'] or m['foco'] != 'adv-desde' or not m['fijas'] or not m['mapa'] or m['yo']:
                    fallos.append(f'{donde}: al tocar «Desde dónde», el panel con el foco ahí y la fila «Elegir en el mapa» ({m})')
                # Atrás hace lo mismo que «‹»: cierra el panel y sigue en Cerca
                pag.go_back()
                pag.wait_for_timeout(400)
                m = pag.evaluate(JS_CAJA_386)
                if m['abierto'] or m['vista'] != 'cerca' or not pag.url.startswith(base):
                    fallos.append(f'{donde}: Atrás cierra el panel y sigue en Cerca ({m["abierto"]}, {m["vista"]}, {pag.url})')
            else:
                tocar(pag, '#od-mapa')
                pag.wait_for_selector('#chincheta-barra', state='visible', timeout=3000)
                foto('2-chincheta')
                pag.click('#chincheta-cancelar')
                pag.wait_for_timeout(300)
                if pag.evaluate("document.activeElement?.id") != 'od-mapa':
                    fallos.append(f'{donde}: al cancelar la chincheta, el foco vuelve a «Elegir en el mapa» ({pag.evaluate("document.activeElement?.id")})')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: {e}')
            foto('error')
        ctx.close()
        print(f'{donde}: {len(fallos) - antes} fallos', flush=True)
    # Sin permiso de ubicación, «Elegir en el mapa» y «Activar ubicación» no se pisan (#393: a 360 px en es se cortaban), con y sin
    # Texto grande; cuenta la píldora que se ve (el ::before, 4 px más baja que el botón por arriba y por abajo)
    for ancho in (360, 390):
        for grande in (False, True):
            donde = f'caja de Cerca ({lengua}, {ancho} px{", texto grande" if grande else ""}, sin ubicación)'
            ctx = nav.new_context(viewport={'width': ancho, 'height': 740}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce')
            pag = ctx.new_page()
            pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                                content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
            pag.route(re.compile(r'/api/'), api)
            pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
            pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
              localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.textoGrande', '{"si" if grande else "no"}');""")
            pag.goto(f'{base}/index.html', wait_until='load')
            try:
                try:
                    pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                    pag.click('#bienvenida-todo')
                except PlaywrightTimeout:
                    pass
                tocar(pag, '.pestana-app[data-vista="cerca"]')
                pag.wait_for_selector('#od-mapa', state='visible', timeout=8000)
                pag.wait_for_selector('#btn-ubicacion.pildora', state='visible', timeout=8000)
                pag.wait_for_timeout(300)
                c = pag.evaluate("""() => { const r = (e) => { const b = e.getBoundingClientRect(); return { l: b.left, r: b.right, t: b.top, b: b.bottom }; };
                  const p = r(document.querySelector('#od-mapa')), u = r(document.querySelector('#btn-ubicacion')); p.t += 4; p.b -= 4;
                  return { pildora: p, ubicacion: u, pisan: p.l < u.r && u.l < p.r && p.t < u.b && u.t < p.b, dentro: p.l >= 0 && p.r <= innerWidth }; }""")
                if c['pisan'] or not c['dentro']:
                    fallos.append(f'{donde}: «Elegir en el mapa» pisa «Activar ubicación» o se sale ({c})')
                if capturas and ancho == 360:
                    pag.screenshot(path=f'{capturas}/frontend-386-{lengua}-sin-{ancho}{"-grande" if grande else ""}-pildoras.png')
            except PlaywrightTimeout as e:
                fallos.append(f'{donde}: {e}')
            ctx.close()
    return fallos



# #316 (probador de #404): Información cabe en el móvil. A 360 px en euskera con Texto grande la tabla de precisión movía de lado toda la
# vista. La tabla se fue (#444), pero la vista sigue sin poder moverse de lado: a 360 y 390, con y sin Texto grande, en su idioma
JS_INFO_ANCHO = """() => { const v = document.querySelector('#vista-info');
  return { vista: v.scrollWidth - v.clientWidth, visible: !v.hidden,
    anchos: [...v.querySelectorAll('*')].filter((e) => e.getClientRects().length && e.getBoundingClientRect().right > innerWidth + 1).slice(0, 3)
      .map((e) => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.'))) }; }"""


def comprobar_info_ancho(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    for ancho in (360, 390):
        for grande in (False, True):
            donde = f'Información a lo ancho ({lengua}, {ancho} px{", texto grande" if grande else ""})'
            antes = len(fallos)
            ctx = nav.new_context(viewport={'width': ancho, 'height': 740}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce')
            pag = ctx.new_page()
            pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                                content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
            pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=404, content_type='application/json', body='{}'))
            pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
            pag.add_init_script(f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');"
                                f"localStorage.setItem('plataforma.textoGrande', '{'si' if grande else 'no'}');")
            pag.goto(f'{base}/index.html', wait_until='load')
            try:
                pag.wait_for_function('() => !!window.estado', timeout=15000)
                if pag.is_visible('#bienvenida-todo'):
                    pag.click('#bienvenida-todo')
                pag.click('.pestana-app[data-vista="info"]')
                pag.wait_for_selector('#vista-info:not([hidden])', timeout=5000)
                pag.wait_for_timeout(200)
                m = pag.evaluate(JS_INFO_ANCHO)
                if m['vista'] > 1 or m['anchos']:
                    fallos.append(f'{donde}: algo se sale y mueve de lado la vista ({m})')
                if capturas and grande:
                    pag.screenshot(path=f'{capturas}/info-{lengua}-{ancho}-grande.png', full_page=True)
            except PlaywrightTimeout as e:
                fallos.append(f'{donde}: {e}')
            ctx.close()
            print(f'{donde}: {len(fallos) - antes} fallos', flush=True)
    return fallos


# #387: con opciones, la caja en una línea, las opciones primero (3 a 360×640; con Texto grande, 2 enteras y la 3.ª asomando), sin título,
# la hora en un desplegable que se maneja con teclado, Atrás desde la edición y desde las opciones, y la caja pegada al asa
JS_RESULTADOS_387 = """() => {
  const c = (s) => document.querySelector(s)?.getBoundingClientRect(), cuerpo = c('#hoja-cuerpo'), barra = c('.barra-pestanas');
  const fondo = Math.min(cuerpo.bottom, barra && barra.height ? barra.top : innerHeight);
  const filas = [...document.querySelectorAll('#adv-lista > li')].map((li) => li.getBoundingClientRect());
  const caja = c('#adv .adv-caja'), d = c('#adv-desde'), h = c('#adv-hasta'), hoja = c('#hoja-buses');
  return { enteras: filas.filter((r) => r.top >= cuerpo.top - 1 && r.bottom <= fondo + 1).length,
    asoma: filas.length > 2 && filas[2].top < fondo - 24, n: filas.length, primera: filas.length ? Math.round(fondo - filas[0].top) : 0,
    primeraEntera: !!filas.length && filas[0].bottom <= fondo + 1, notaAncho: Math.round(c('#adv-nota').width / c('.adv-fila-viaje').width * 100),
    scroll: document.querySelector('#hoja-cuerpo').scrollTop, baja: document.querySelector('#hoja-buses').classList.contains('baja'),
    titulo: [...document.querySelectorAll('#resumen, #subresumen, .hoja-resumen')].some((e) => e.checkVisibility() && e.textContent.trim()),
    unaLinea: Math.abs(d.top - h.top) < 2 && caja.height <= 64, alAsa: Math.round(caja.top - hoja.top),
    editando: document.querySelector('#panel-cerca').classList.contains('editando'), od: document.querySelector('#panel-cerca').classList.contains('od-abierto'),
    menu: document.querySelector('#adv-hora-menu').open, chip: document.querySelector('#adv-hora-texto').textContent,
    foco: document.activeElement === document.querySelector('#adv-hora-menu summary') ? 'chip' : document.activeElement?.dataset?.cuando || document.activeElement?.id };
}"""


def comprobar_aprox_cabe_447(nav, base, cache, lengua, tam, capturas=None):
    """Probador de #447: desde la zona aproximada, el aviso y «Afinar» en dos filas (90 px) dejaban la 3.ª opción bajo la barra a 360×640.
    Ahora el aviso va en una línea con «Afinar» a su derecha y, plegada, el origen dice «≈ Tu zona» entero, con sitio para el destino."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'salida aproximada a la vista ({lengua}, {tam[0]}×{tam[1]})'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS}
        elif ruta == '/api/plan/planificar':
            cuerpo = {'fecha': q.get('fecha'), 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario(f'18:{k}0', f'18:{k}4', f'18:{k + 2}0', linea) for k, linea in enumerate(('28', 'BU08', '5', '13'))]}
        else:
            cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))

    ctx = nav.new_context(viewport={'width': tam[0], 'height': tam[1]}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 5000}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.ubicacion.activada', '"si"');""")
    ev = pag.evaluate
    try:
        pag.goto(f'{base}/index.html', wait_until='load')
        entrar_en_cerca(pag)
        pag.wait_for_function('!!window.estado.aprox', timeout=8000)
        tocar(pag, '#adv-hasta')
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 4", timeout=8000)
        pag.wait_for_timeout(600)
        m = ev(JS_RESULTADOS_387)
        capturas and pag.screenshot(path=f'{capturas}/frontend-447-{lengua}-{tam[0]}x{tam[1]}.png')
        if m['enteras'] < 3 or not m['unaLinea']:
            fallos.append(f'{donde}: 3 opciones enteras sobre la barra y la caja en una línea ({m})')
        aviso = ev("""() => { const p = document.querySelector('#adv-aprox'), b = document.querySelector('#adv-aprox-afinar');
          const rp = p.getBoundingClientRect(), rb = b.getBoundingClientRect(), lh = parseFloat(getComputedStyle(p).lineHeight) || 20;
          return { texto: p.textContent, lineas: Math.round(rp.height / lh), alto: Math.round(rb.height), mismaFila: rp.right <= rb.left + 1 && rp.bottom > rb.top && rp.top < rb.bottom,
            boton: b.checkVisibility() ? b.textContent : '' }; }""")
        if aviso['texto'] != ev("t('Salida aproximada')") or aviso['lineas'] != 1 or not aviso['mismaFila'] or aviso['alto'] < 44 or aviso['boton'] != ev("t('Afinar')"):
            fallos.append(f'{donde}: el aviso, en una línea con «Afinar» (44 px) a su derecha ({aviso})')
        caja = ev("""() => { const o = document.querySelector('#adv-desde-corto'), h = document.querySelector('#adv-hasta-corto');
          return { origen: o.checkVisibility() ? o.textContent : '', origenEntero: o.scrollWidth <= o.clientWidth + 1, destino: h.textContent,
            destinoAncho: Math.round(h.getBoundingClientRect().width), oculto: o.getAttribute('aria-hidden'), campo: document.querySelector('#adv-desde').value }; }""")
        if (caja['origen'] != ev("t('≈ Tu zona')") or not caja['origenEntero'] or caja['oculto'] != 'true'
                or caja['campo'] != ev("t('Ubicación aproximada')") or caja['destinoAncho'] < 110):
            fallos.append(f'{donde}: plegada, el origen dice «≈ Tu zona» entero, el lector oye «Ubicación aproximada» y el destino tiene sitio ({caja})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_resultados_387(nav, base, cache, lengua, grande=False, capturas=None):
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, pedidas = [], []
    donde = f'opciones primero ({lengua}, 360×640{", texto grande" if grande else ""})'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS}
        elif ruta == '/api/plan/planificar':
            pedidas.append(q)
            h = q.get('hora', '18:00')
            m = int(h[:2]) * 60 + int(h[3:])
            hm = lambda n: f'{(m + n) // 60:02d}:{(m + n) % 60:02d}'
            cuerpo = {'fecha': q.get('fecha'), 'hora': h, 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario(hm(k * 10), hm(k * 10 + 4), hm(k * 10 + 20), linea) for k, linea in enumerate(('28', 'BU08', '5', '13'))]}
        else:
            cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))

    ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.textoGrande', '{"si" if grande else "no"}');""")
    ev = pag.evaluate
    foto = lambda nombre: capturas and pag.screenshot(path=f'{capturas}/frontend-387-{lengua}{"-grande" if grande else ""}-{nombre}.png')
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 4", timeout=8000)
        pag.wait_for_timeout(600)
        m = ev(JS_RESULTADOS_387)
        foto('1-opciones')
        if (m['enteras'] < 2 or not m['asoma']) if grande else m['enteras'] < 3:
            fallos.append(f'{donde}: a la vista, {"2 opciones enteras y la tercera asomando" if grande else "3 opciones enteras"} ({m})')
        if m['titulo'] or not m['unaLinea'] or m['editando']:
            fallos.append(f'{donde}: sin título y con la caja en una línea ({m})')
        # #446 (repaso del probador, 4): plegada, el destino se ve por lo que lo distingue (sin «Donostia-San Sebastián» delante) y con sitio
        corto = ev("""(grande) => { const c = document.querySelector('#adv-hasta-corto'), d = document.querySelector('#adv-desde');
          if (!c) return { visible: false, texto: '' };
          const r = c.getBoundingClientRect();
          const lienzo = document.createElement('canvas').getContext('2d'); lienzo.font = getComputedStyle(c).font;
          const z = parseFloat(getComputedStyle(document.documentElement).zoom) || 1, mide = (x) => Math.ceil(lienzo.measureText(x).width * z);
          return { texto: c.textContent, visible: c.checkVisibility(), ancho: Math.round(r.width), necesita: mide(grande ? 'Amara Gelt' : 'Amara Geltokia'),
            origenCabe: d.scrollWidth <= d.clientWidth + 1, oculto: c.getAttribute('aria-hidden') }; }""", grande)     # con el texto grande, al menos «Amara Gelt…»
        if (not corto['visible'] or not corto['texto'].startswith('Amara Geltokia') or corto.get('ancho', 0) < corto.get('necesita', 1) or corto.get('oculto') != 'true'
                or (not grande and not corto.get('origenCabe'))):
            fallos.append(f'{donde}: con la caja plegada, el destino enseña lo que lo distingue («Amara Geltokia…») y el origen cabe ({corto})')
        if m['alAsa'] > 40:
            fallos.append(f'{donde}: la caja queda a {m["alAsa"]} px del borde de la hoja (sin el hueco de unos 40 px de antes)')
        # El desplegable con teclado: Enter abre, Escape cierra con el foco en el botón; Tab llega a las opciones y Enter elige
        ev("document.querySelector('#adv-hora-menu summary').focus({ preventScroll: true })")
        pag.keyboard.press('Enter')
        abierto = ev(JS_RESULTADOS_387)['menu']
        pag.keyboard.press('Escape')
        m = ev(JS_RESULTADOS_387)
        if not abierto or m['menu'] or m['foco'] != 'chip' or not m['od']:
            fallos.append(f'{donde}: Enter abre el desplegable y Escape lo cierra, con el foco en el botón y el viaje abierto ({abierto}, {m})')
        n = len(pedidas)
        pag.keyboard.press('Enter')
        pag.keyboard.press('Tab')
        pag.keyboard.press('Tab')
        llega = ev(JS_RESULTADOS_387)['foco']
        pag.keyboard.press('Enter')
        pag.wait_for_function("(n) => document.querySelectorAll('#adv-lista .adv-fila').length === 4", arg=4, timeout=8000)
        pag.wait_for_timeout(300)
        m = ev(JS_RESULTADOS_387)
        if llega != '30' or m['menu'] or m['chip'] != '+30 min' or m['foco'] != 'chip' or len(pedidas) != n + 1 or pedidas[-1].get('hora') != '18:30':
            fallos.append(f'{donde}: con Tab y Enter, «+30 min» pide las 18:30, cierra y lo dice en el botón ({llega}, {m}, {pedidas[-1:]})')
        foto('2-mas-30')
        # Regresión de #234: con un aviso de varias líneas (hora pasada → mañana) la primera opción se ve, al menos empezada, sin desplazar;
        # el aviso va en su línea a todo lo ancho, no en una columna estrecha entre la hora y ↻
        tocar(pag, '#adv-hora-menu summary')
        tocar(pag, '#adv [data-cuando="elegir"]')
        pag.wait_for_selector('#adv-elegir:not([hidden]) #adv-hora', timeout=3000)
        pag.fill('#adv-hora', '08:00')
        pag.wait_for_function("(t) => document.querySelector('#adv-nota').textContent.includes(t) && document.querySelectorAll('#adv-lista .adv-fila').length === 4",
                              arg=ev("t('Esa hora ya ha pasado hoy. Te enseñamos mañana.')"), timeout=8000)
        tocar(pag, '#adv-hora-listo')
        pag.wait_for_timeout(500)
        m = ev(JS_RESULTADOS_387)
        foto('2b-aviso-largo')
        if m['primera'] < 24 or m['scroll'] > 1 or m['notaAncho'] < 90 or m['menu']:
            fallos.append(f'{donde}: con un aviso largo, la primera opción a la vista (al menos empezada) y el aviso a todo lo ancho ({m})')
        # Tocar Destino abre la caja; Atrás la pliega sin pedir otra vez; otro Atrás cierra el viaje y sigue en Cerca
        n = len(pedidas)
        tocar(pag, '#adv-hasta')
        pag.wait_for_timeout(300)
        editando = ev(JS_RESULTADOS_387)['editando']
        foto('3-editando')
        pag.go_back()
        pag.wait_for_timeout(400)
        m = ev(JS_RESULTADOS_387)
        if not editando or m['editando'] or not m['unaLinea'] or not m['od'] or len(pedidas) != n or m['n'] != 4:
            fallos.append(f'{donde}: tocar Destino abre la caja y Atrás vuelve a las opciones sin pedir otra vez ({editando}, {m}, {len(pedidas) - n} peticiones)')
        pag.go_back()
        pag.wait_for_timeout(400)
        m = ev(JS_RESULTADOS_387)
        if m['od'] or not pag.url.startswith(base) or ev("document.body.dataset.vista") != 'cerca':
            fallos.append(f'{donde}: desde las opciones, Atrás cierra el viaje y sigue en Cerca ({m["od"]}, {pag.url})')
        if lengua != 'es':
            fallos.extend(f'{donde}: sin traducir: «{x}»' for x in ev(JS_VISIBLE, CASTELLANO.pattern))
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        foto('error')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #391 B: en Mapa y Cerca solo quedan errores, resultados vacíos o una acción imprescindible. Ningún texto retirado se ve (sí puede ir para
# el lector, en .sr), con ubicación, sin ella, con el permiso denegado y mientras cargan las paradas; lo que queda se provoca y se ve
JS_TEXTO_VISIBLE_391 = """() => {
  const oculto = (e) => { for (let x = e; x && x !== document.body; x = x.parentElement) { const c = getComputedStyle(x);
    if (x.classList.contains('sr') || c.clipPath === 'inset(50%)' || (c.position === 'absolute' && x.offsetWidth <= 1 && x.offsetHeight <= 1)) return true; } return false; };
  const partes = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const n = w.currentNode, e = n.parentElement;
    if (n.nodeValue.trim() && !e.closest('script,style') && e.checkVisibility() && !oculto(e)) partes.push(n.nodeValue.trim()); }
  return partes.join(' | ');
}"""
RETIRADOS_391 = {
    'es': ['Toca para ver la lista', 'Toca una parada para ver todas sus salidas', 'Dinos dónde estás para ver paradas', 'No hay muchas paradas a menos de 1 km'],
    'eu': ['Ukitu zerrenda ikusteko', 'Ukitu geltoki bat bere irteera guztiak ikusteko', 'Esan non zauden geltokiak ikusteko', 'Ez dago geltoki askorik 1 km baino gutxiagora'],
    'en': ['Tap to see the list', 'Tap a stop to see all its departures', 'Tell us where you are to see stops', 'There are few stops within 1 km'],
}
# Lo que sigue en i18n.js porque el lector lo oye (o es el nombre de la lista): no se ve
CLAVES_SOLO_LECTOR_391 = ['Buscando tu ubicación…', 'Cargando las paradas…', 'Cerca de ti', 'Desde el punto elegido', 'Paradas cerca de ti',
                          'Sin tu ubicación, elige un lugar', 'Fuera de Gipuzkoa, elige un lugar']


def comprobar_mensajes_391(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    for caso in ('con', 'sin', 'denegada', 'cargando', 'vacia', 'nada'):
        donde = f'mensajes de Mapa y Cerca ({lengua}, 360×640, {caso})'
        antes = len(fallos)

        retenidas = []

        def api(route, *_):
            ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
            if caso == 'cargando' and ruta == '/api/plan/paradas' and not retenidas:
                retenidas.append(route)            # las paradas tardan: el esqueleto, sin «Cargando las paradas…» a la vista
                return
            if caso == 'vacia' and ruta == '/api/plan/paradas':      # lo que queda: el resultado vacío se dice (solo Dbus a la vista, solo Renfe cerca)
                return route.fulfill(status=200, content_type='application/json',
                                     body=json.dumps({'paradas': [p for p in SALIDAS[ruta]['paradas'] if p[5] == 'renfe']}))
            if caso == 'nada' and ruta == '/api/plan/parada':
                return route.fulfill(status=200, content_type='application/json', body=json.dumps({**SALIDAS[ruta], 'lineas': []}))
            route.fulfill(status=200 if ruta in SALIDAS else 404, content_type='application/json', body=json.dumps(SALIDAS.get(ruta, {})))
        ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce')
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
          localStorage.setItem('plataforma.paradas', '[]');""")
        if caso == 'vacia':
            pag.add_init_script("localStorage.setItem('mapa.operadores', '[\"dbus\"]')")
        ev = pag.evaluate
        vistos = []

        def mirar(paso):
            texto = ev(JS_TEXTO_VISIBLE_391)
            vistos.append(texto)
            prohibidos = RETIRADOS_391[lengua] + [ev('(k) => t(k)', k) for k in CLAVES_SOLO_LECTOR_391]
            for x in prohibidos:
                if x in texto:
                    fallos.append(f'{donde}: se ve «{x}» ({paso})')
            if re.search(r'\d+ (paradas cerca|geltoki (zure inguruan|aukeratutako)|stops near)', texto):
                fallos.append(f'{donde}: se ve el título de Cerca con el número de paradas ({paso})')
        foto = lambda n: capturas and pag.screenshot(path=f'{capturas}/frontend-391-{lengua}-{caso}-{n}.png')
        pag.goto(f'{base}/index.html' + (f'?yo={ORIGEN[0]},{ORIGEN[1]}' if caso in ('con', 'cargando', 'vacia', 'nada') else ''), wait_until='load')
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)     # la app ya arrancó (con la Raspberry cargada tarda)
            if caso == 'con':                      # Mapa: el resumen de vehículos de la hoja, sin «Toca para ver la lista»
                pag.wait_for_timeout(1500)
                mirar('mapa')
                foto('1-mapa')
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            if caso == 'cargando':
                pag.wait_for_timeout(600)
                mirar('cargando las paradas')
                if not ev("document.querySelector('#cerca-lista').ariaBusy === 'true' && !!document.querySelector('#cerca-lista .esqueleto, #cerca-lista [aria-hidden=true]')"):
                    fallos.append(f'{donde}: mientras cargan las paradas, el esqueleto (aria-busy) lo dice')
                if ev("document.querySelector('#cerca-nota').textContent") != ev("t('Cargando las paradas…')"):
                    fallos.append(f'{donde}: el lector sigue oyendo «Cargando las paradas…» en la nota')
                foto('1-cargando')
                if retenidas:
                    retenidas[0].fulfill(status=200, content_type='application/json', body=json.dumps(SALIDAS['/api/plan/paradas']))
            if caso in ('con', 'cargando'):
                pag.wait_for_selector('#cerca-salidas-0 li.salida', state='attached', timeout=10000)
                pag.wait_for_timeout(500)
                mirar('lista de Cerca')
                foto('2-cerca')
            if caso in ('sin', 'denegada'):
                pag.wait_for_selector('#od-mapa', state='visible', timeout=8000)
                mirar('panel sin ubicación')
                foto('1-panel')
            if caso == 'denegada':                 # ⌖ sin permiso: el error con su acción se ve; «Buscando tu ubicación…», nunca
                tocar(pag, '#btn-ubicacion')
                pag.wait_for_timeout(150)
                mirar('buscando')
                pag.wait_for_function("window.estado.ubicacion === 'denegada'", timeout=5000)
                pag.wait_for_timeout(300)
                mirar('denegada')
                permiso = ev("async () => { const { pasosDeAqui } = await import('./pasosubicacion.js');      // #446: el aviso de la hoja, con los pasos de aquí\n"
                             "  return t('No tenemos permiso para usar tu ubicación. Para darlo, {pasos}. Mientras tanto, elige un lugar.', { pasos: pasosDeAqui() }); }")
                if permiso not in vistos[-1]:
                    fallos.append(f'{donde}: con el permiso denegado no se ve «{permiso}»')
                if ev("document.querySelector('#btn-ubicacion').ariaBusy || document.querySelector('#ubicacion-oido').textContent"):
                    fallos.append(f'{donde}: tras el «no», ⌖ sigue ocupado o el lector sigue oyendo «Buscando tu ubicación…»')
                foto('2-denegada')
            def queda(k):                          # lo imprescindible sigue a la vista
                if (x := ev('(k) => t(k)', k)) not in vistos[-1]:
                    fallos.append(f'{donde}: no se ve «{x}»')
            if caso == 'vacia':
                pag.wait_for_function("document.querySelector('#cerca-nota').textContent === t('No hay paradas de los operadores activos.')", timeout=10000)
                pag.wait_for_timeout(500)
                mirar('sin paradas')
                queda('No hay paradas de los operadores activos.')
                foto('1-vacia')
            if caso == 'nada':
                pag.wait_for_selector('#cerca-salidas-0 li', state='attached', timeout=10000)
                pag.wait_for_timeout(500)
                mirar('sin salidas')
                queda('Nada en las próximas 2 horas')
                foto('1-nada')
                tocar(pag, '#btn-operadores')      # quitar todos los transportes menos uno: el último no se deja quitar y se dice
                for _ in range(12):
                    activos = pag.locator('#chips .chip.operador[aria-pressed="true"]')
                    if activos.count() <= 1:
                        break
                    activos.last.dispatch_event('click')
                    pag.wait_for_timeout(100)
                pag.locator('#chips .chip.operador[aria-pressed="true"]').first.dispatch_event('click')
                pag.wait_for_selector('#aviso-breve:not([hidden])', timeout=3000)
                mirar('último transporte')
                queda('Deja al menos un transporte en el mapa.')
                foto('2-ultimo-transporte')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
            foto('error')
        ctx.close()
        print(f'{donde}: {len(fallos) - antes} fallos', flush=True)
    return fallos


# #400: cambiar de idioma con «¿A dónde vas?» y sus opciones a la vista (con la opción 1 abierta): sin recargar ni volver a pedir el plan,
# el destino, las opciones y la abierta siguen; Origen, «Salir ahora», la nota y las filas, en la lengua nueva (`castellano_tras_cambio`), y
# ↻ vuelve a pedir desde tu ubicación (antes, «Ubicación actual» en castellano anulaba el origen: «Elige desde dónde sales.»)
def comprobar_idioma_viaje(nav, base, cache, lengua, capturas=None):
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, pedidas = [], []
    otro = 'eu' if lengua != 'eu' else 'en'
    donde = f'idioma con el viaje a la vista ({lengua} → {otro}, 360×640)'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS}
        elif ruta == '/api/plan/planificar':
            pedidas.append(q)
            cuerpo = {'fecha': q.get('fecha'), 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario(f'18:{k}0', f'18:{k}4', f'18:{k + 2}0', linea) for k, linea in enumerate(('28', 'BU08', '5', '13'))]}
        else:
            cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))

    ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 17, 55, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]');""")
    ev = pag.evaluate
    foto = lambda nombre: capturas and pag.screenshot(path=f'{capturas}/frontend-400-{lengua}-{otro}-{nombre}.png')
    estado_viaje = """() => ({ desde: document.querySelector('#adv-desde').value, hasta: document.querySelector('#adv-hasta').value,
      filas: document.querySelectorAll('#adv-lista .adv-fila').length, hora: document.querySelector('#adv-hora-texto').textContent,
      nota: document.querySelector('#adv-nota').textContent, abierta: document.querySelector('#adv-lista .adv-fila[data-i="0"]')?.ariaExpanded,
      detalle: !!document.querySelector('#adv-det-0:not([hidden]) .adv-ver'), viajando: document.querySelector('#panel-cerca').classList.contains('viajando') })"""
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.wait_for_function("document.querySelector('#adv-desde').value === t('Ubicación actual')", timeout=8000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 4", timeout=8000)
        tocar(pag, '#adv-lista .adv-fila[data-i="0"]')
        pag.wait_for_selector('#adv-det-0 .adv-ver', timeout=3000)
        antes, n = ev(estado_viaje), len(pedidas)
        ev("window.__antes = 1")
        tocar(pag, '#btn-idioma')
        pag.wait_for_timeout(200)
        tocar(pag, f'#menu-idioma [data-idioma="{otro}"]')
        pag.wait_for_timeout(600)
        if ev("window.__antes") != 1:
            raise PlaywrightTimeout('la página se recargó al cambiar de idioma')
        d = ev(estado_viaje)
        foto('1-cambiado')
        esperado = {**antes, 'desde': ev("t('Ubicación actual')"), 'hora': ev("t('Salir ahora')"), 'nota': ev("t('{n} opciones', { n: 4 })")}
        if d != esperado:
            fallos.append(f'{donde}: tras cambiar de idioma, el viaje debe seguir igual y en la lengua nueva ({d} ≠ {esperado})')
        if len(pedidas) != n:
            fallos.append(f'{donde}: cambiar de idioma vuelve a pedir el plan ({len(pedidas) - n} peticiones)')
        fallos += [f'{donde}: {x}' for x in castellano_tras_cambio(pag, otro)]
        tocar(pag, '#adv-actualizar')               # ↻ con el idioma nuevo: tu ubicación sigue valiendo como origen
        pag.wait_for_function("(n) => document.querySelectorAll('#adv-lista .adv-fila').length === 4", arg=4, timeout=8000)
        pag.wait_for_timeout(400)
        nota = ev("document.querySelector('#adv-nota').textContent")
        if len(pedidas) != n + 1 or nota == ev("t('Elige desde dónde sales.')"):
            fallos.append(f'{donde}: ↻ tras cambiar de idioma no vuelve a pedir desde tu ubicación ({len(pedidas) - n} peticiones, nota «{nota}»)')
        foto('2-actualizado')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        foto('error')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #422 (orden de la dirección): «activada una vez, activada siempre». Con el permiso concedido, cerrar y abrir la app (recargar) muestra tu
# posición sin tocar nada, sin «Activar ubicación», en Mapa y en Cerca. Dos casos: Chromium (`granted`) y como Safari de iOS, que con el sitio
# en «Preguntar» dice `prompt` en cada visita aunque luego dé la posición: la primera vez se toca «Activar ubicación»; al recargar, ya no
def comprobar_ubicacion_recordada(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    for permiso in ('prompt', 'granted'):
        donde = f'ubicación recordada ({lengua}, 360×640, permiso «{permiso}»)'
        antes = len(fallos)
        ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                              geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 20}, permissions=['geolocation'])
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200 if SALIDAS.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]) is not None else 404,
                  content_type='application/json', body=json.dumps(SALIDAS.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]) or {})))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""if (!localStorage.getItem('humo.preparado')) {{ localStorage.setItem('humo.preparado', '1'); localStorage.setItem('plataforma.idioma', '{lengua}');
          localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]'); }}""")
        if permiso == 'prompt':
            pag.add_init_script("""(() => { const q = navigator.permissions.query.bind(navigator.permissions);
              navigator.permissions.query = (d) => (d?.name === 'geolocation' ? Promise.resolve({ state: 'prompt', addEventListener() {} }) : q(d)); })()""")
        ev = pag.evaluate
        foto = lambda n: capturas and pag.screenshot(path=f'{capturas}/frontend-422-{lengua}-{permiso}-{n}.png')
        pildora = "document.querySelector('#btn-ubicacion').classList.contains('pildora')"
        try:
            pag.goto(f'{base}/index.html', wait_until='load')
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
            if permiso == 'prompt':                 # la primera vez, como en Safari: «Activar ubicación» y se toca
                pag.wait_for_function(pildora, timeout=5000)
                tocar(pag, '#btn-ubicacion')
            pag.wait_for_function("!!window.estado.yo", timeout=8000)
            pag.wait_for_timeout(300)
            foto('1-primera')
            # Cerrar y abrir la app: sin tocar nada, la posición; en ningún momento «Activar ubicación»
            pag.reload(wait_until='load')
            pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
            vistas = ev(f"""() => new Promise((ok) => {{ const t0 = performance.now(), vistas = [];
              const mirar = () => {{ vistas.push({pildora}); if (window.estado.yo || performance.now() - t0 > 6000) ok({{ yo: !!window.estado.yo, pildora: vistas.some(Boolean) }}); else setTimeout(mirar, 50); }};
              mirar(); }})""")
            pag.wait_for_timeout(600)
            foto('2-al-volver-mapa')
            if not vistas['yo'] or vistas['pildora'] or ev(pildora):
                fallos.append(f'{donde}: al volver a abrir, la posición debe salir sola y sin «Activar ubicación» ({vistas})')
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_selector('#adv-desde', state='visible', timeout=5000)
            pag.wait_for_timeout(600)
            foto('3-al-volver-cerca')
            desde = ev("document.querySelector('#adv-desde').value")
            if desde != ev("t('Ubicación actual')") or ev(pildora):
                fallos.append(f'{donde}: en Cerca, el origen es tu ubicación sin tocar nada («{desde}»)')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
            foto('error')
        ctx.close()
        print(f'{donde}: {len(fallos) - antes} fallos', flush=True)
    return fallos


# #368 (1 y 8): desde la zona aproximada (±5 km), el viaje no da los minutos ni los metros del primer tramo a pie (sale de un sitio que no se sabe),
# el total a pie de la fila no lo cuenta y el resto del viaje sigue igual. Con 6 sugerencias en Origen, la última y «Elegir en el mapa» se alcanzan
# enteras sobre la barra de pestañas (a 360×640, desplazando la lista)
def comprobar_viaje_aproximado_368(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'viaje desde la zona aproximada ({lengua}, 360×640)'
    seis = [dict(d, nombre=f'{d["nombre"]} {i}', id=f'S{i}', valor=f'{d["valor"]}{i}' if d.get('id') else d['valor']) for i, d in enumerate((ADV_DESTINOS * 3)[:6])]

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': seis}
        elif ruta == '/api/plan/planificar':
            cuerpo = {'fecha': q.get('fecha'), 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario('18:00', '18:06', '18:26', '28'), adv_andando('18:00', '18:40')]}
        else:
            cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))
    ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1], 'accuracy': 5000}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]'); localStorage.setItem('plataforma.ubicacion.activada', '"si"');""")
    ev = pag.evaluate
    foto = lambda n: capturas and pag.screenshot(path=f'{capturas}/frontend-368-{lengua}-{n}.png')
    try:
        pag.goto(f'{base}/index.html', wait_until='load')
        entrar_en_cerca(pag)
        pag.wait_for_function('!!window.estado.aprox', timeout=8000)
        pag.wait_for_selector('#cerca-lista .cerca-tarjeta', timeout=8000)
        foto('1-cerca')
        # 8) Origen con 6 sugerencias: al fondo de la lista, la última y «Elegir en el mapa», enteras sobre la barra
        tocar(pag, '#adv-desde')
        pag.fill('#adv-desde', 'Amara')
        pag.wait_for_selector('#adv-sug-desde .lugar-sug >> nth=5', timeout=5000)
        ev("document.querySelector('#hoja-cuerpo').scrollTop = 1e6")
        pag.wait_for_timeout(300)
        abajo = ev("""() => { const barra = document.querySelector('.barra-pestanas').getBoundingClientRect().top;
          return ['#adv-sug-desde li:last-child', '#adv-mapa'].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [s, Math.round(r.bottom - barra)]; }); }""")
        if any(d > 1 for _, d in abajo):
            fallos.append(f'{donde}: con 6 sugerencias en Origen, al fondo de la lista lo último queda bajo la barra (px por debajo: {abajo})')
        foto('2-origen-6')
        pag.fill('#adv-desde', '')
        pag.keyboard.press('Escape')
        pag.wait_for_timeout(300)
        # 1d) El viaje: el primer tramo a pie sin minutos ni metros; el último, con los suyos; la fila cuenta solo lo que se sabe
        tocar(pag, '#adv-hasta')
        pag.fill('#adv-hasta', 'Amara')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_selector('#adv-lista .adv-fila >> nth=1', timeout=8000)
        filas = ev("[...document.querySelectorAll('#adv-lista .adv-fila')].map((b) => ({ i: b.dataset.i, texto: b.innerText, bus: !!b.querySelector('.adv-placas') }))")
        fila = next(f['texto'] for f in filas if f['bus'])
        andar = next((f['texto'] for f in filas if not f['bus']), '')
        if andar.replace('›', '').strip() != ev("t('A pie')"):     # revisor de #434: «llegas {h}» menos ahora da la duración que no se sabe
            fallos.append(f'{donde}: ir andando desde la zona aproximada dice solo «A pie», sin duración, metros ni hora ({andar!r})')
        aviso = ev("""() => { const b = document.querySelector('#adv-aprox-afinar'), r = b.getBoundingClientRect();
          return { texto: document.querySelector('#adv-aprox').textContent, rol: document.querySelector('#adv-aprox').getAttribute('role'), boton: b.checkVisibility() ? b.textContent : '', alto: r.height }; }""")
        if (aviso['texto'] != ev("t('Salida aproximada')") or aviso['rol'] != 'status'
                or aviso['boton'] != ev("t('Afinar')") or aviso['alto'] < 44):
            fallos.append(f'{donde}: el viaje lleva el aviso fijo de la salida aproximada con «Afinar» de 44 px ({aviso})')
        if A_PIE.search(fila) or '18:00' in fila or '18:06' not in fila:      # Q43 (#446): «bus 18:06 → llegas …», sin salida, duración ni minutos a pie
            fallos.append(f'{donde}: desde la zona aproximada la fila no da la salida ni minutos a pie inventados, sí la hora del bus ({fila!r})')
        i = next(f['i'] for f in filas if f['bus'])
        tocar(pag, f'#adv-fila-{i}')
        pag.wait_for_selector(f'#adv-det-{i} .adv-pie', timeout=3000)
        pies = ev(f"[...document.querySelectorAll('#adv-det-{i} .adv-pie')].map((e) => e.innerText)")
        minutos = re.compile(r'\d+\s*min')          # #553: «Camina 6 min (450 m)»
        if len(pies) != 2 or minutos.search(pies[0]) or METROS.search(pies[0]) or ev("t('A pie')") not in pies[0] or not minutos.search(pies[1]):
            fallos.append(f'{donde}: el primer tramo a pie va sin minutos ni metros y el último con los suyos ({pies})')
        foto('3-viaje')
        tocar(pag, '#adv-aprox-afinar')                   # «Afinar», como el de Cerca: Origen con el foco
        pag.wait_for_timeout(400)
        if ev("document.activeElement && document.activeElement.id") != 'adv-desde':
            fallos.append(f'{donde}: «Afinar» del viaje abre Origen con el foco ({ev("document.activeElement && document.activeElement.id")})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        foto('error')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #425 (el director en su iPhone): con el permiso denegado, la nota da los pasos del navegador de cada uno. Safari de iOS no tiene candado
# en la barra: «aA › Ajustes del sitio web…»; Chrome de Android, su menú «⋮»; el ordenador, el icono junto a la dirección. Nunca el candado
UA_425 = {
    'iphone': ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1', 'aA › '),
    'android': ('Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36', '⋮ › '),
    'mac': ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15', 'Safari › '),
}
CANDADO = re.compile(r'candado|padlock|giltzarrapo', re.I)


def comprobar_pasos_ubicacion_425(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    for quien, (ua, empieza) in UA_425.items():
        movil = quien != 'mac'
        donde = f'pasos de la ubicación ({lengua}, {quien}, {"360×640" if movil else "1280×800"})'
        ctx = nav.new_context(viewport={'width': 360, 'height': 640} if movil else {'width': 1280, 'height': 800}, is_mobile=movil, has_touch=movil,
                              locale=lengua, reduced_motion='reduce', user_agent=ua)
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), lambda r: r.fulfill(status=200 if SALIDAS.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]) is not None else 404,
                  content_type='application/json', body=json.dumps(SALIDAS.get(re.sub(r'^https?://[^/]+', '', r.request.url).split('?')[0]) or {})))
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
          localStorage.setItem('plataforma.paradas', '[]');""")
        try:
            pag.goto(f'{base}/index.html', wait_until='load')
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            pag.wait_for_selector('#btn-ubicacion.pildora', timeout=8000)
            if movil:
                tocar(pag, '#btn-ubicacion')
            else:
                pag.click('#btn-ubicacion')
            pag.wait_for_selector('#nota-ubicacion:not([hidden])', timeout=5000)
            pasos = pag.inner_text('#nota-ubicacion-pasos')
            if quien == 'iphone' and '⋯' not in pasos:          # revisor de #442: en iOS 26, aA está dentro de ⋯ (como dice #417)
                fallos.append(f'{donde}: en Safari de iOS, los pasos dicen qué hacer si no se ve aA (el menú ⋯) («{pasos}»)')
            if not pasos.startswith(empieza) or CANDADO.search(pasos):
                fallos.append(f'{donde}: los pasos son los de su navegador, empiezan por «{empieza.strip()}» y no nombran el candado («{pasos}»)')
            if capturas:
                pag.screenshot(path=f'{capturas}/frontend-425-{lengua}-{quien}.png')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        ctx.close()
        print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #410 (orden de la dirección; forma Uber): «Elegir en el mapa» también para el destino. A 360×640, con y sin ubicación: tocar «A dónde» (1) ya
# enseña la fila, entera a la vista; tocarla (2) abre la chincheta; al confirmar, ese punto es el destino y se pide el viaje (sin ubicación,
# falta el origen y lo dice). Una búsqueda sin resultados dice «No lo encontramos» con la fila del mapa debajo, en Destino y en Origen
JS_FILA_410 = """(sel) => { const e = document.querySelector(sel), r = e?.getBoundingClientRect(), barra = document.querySelector('.barra-pestanas').getBoundingClientRect();
  return !!e && e.checkVisibility() && r.height >= 44 && r.top >= 0 && r.bottom <= barra.top + 1 && document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)?.closest(sel) === e; }"""

JS_CHINCHETA_PARA = """() => { const p = document.querySelector('.chincheta-centro');
  return { para: document.querySelector('#chincheta-para').textContent, boton: document.querySelector('#chincheta-confirmar').textContent,
    forma: p?.classList.contains('chincheta-destino') ? 'destino' : p?.classList.contains('chincheta-origen') ? 'origen' : null,
    cuadrado: !!p?.querySelector('rect'), circulo: !!p?.querySelector('circle') }; }"""


def comprobar_elegir_en_mapa_410(nav, base, cache, lengua, capturas=None):
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []
    for con in (True, False):
        donde = f'elegir en el mapa ({lengua}, 360×640, {"con" if con else "sin"} ubicación)'
        antes, pedidas = len(fallos), []

        def api(route):
            url = route.request.url
            ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
            if ruta == '/api/plan/lugares':
                cuerpo = {'lugares': [] if q.get('q', '').startswith('zz') else ADV_DESTINOS}
            elif ruta == '/api/plan/planificar':
                pedidas.append(q)
                cuerpo = {'fecha': q.get('fecha'), 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                          'hasta': {'nombre': 'y', 'lat': ORIGEN[0] + 0.004, 'lon': ORIGEN[1]}, 'tiempo_real': None,
                          'itinerarios': [adv_itinerario('18:10', '18:14', '18:30', '28')]}
            else:
                cuerpo = SALIDAS.get(ruta)
            route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))
        ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce')
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, d=donde: fallos.append(f'{d}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
          localStorage.setItem('plataforma.paradas', '[]');""")
        ev = pag.evaluate
        foto = lambda n: capturas and pag.screenshot(path=f'{capturas}/frontend-410-{lengua}-{"con" if con else "sin"}-{n}.png')
        pag.goto(f'{base}/index.html' + (f'?yo={ORIGEN[0]},{ORIGEN[1]}' if con else ''), wait_until='load')
        try:
            try:
                pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
                pag.click('#bienvenida-todo')
            except PlaywrightTimeout:
                pass
            pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
            pag.wait_for_timeout(500)
            tocar(pag, '#adv-hasta')                              # toque 1
            pag.wait_for_timeout(400)
            foto('1-a-donde')
            if not ev(JS_FILA_410, '#adv-mapa-hasta') or ev("document.querySelector('#adv-mapa-hasta .lugar-texto').innerText.trim()") != ev("t('Elegir en el mapa')"):
                fallos.append(f'{donde}: al tocar «A dónde», «Elegir en el mapa» no está entera a la vista (44 px, sin tapar)')
            tocar(pag, '#adv-mapa-hasta')                         # toque 2
            pag.wait_for_selector('#chincheta-barra', state='visible', timeout=3000)
            pag.wait_for_timeout(400)
            foto('2-chincheta')
            # #410 (3): eligiendo el destino, la barra dice «A dónde», el botón «Voy aquí» y la chincheta es la del destino (■)
            ch = ev(JS_CHINCHETA_PARA)
            if ch != {'para': ev("t('A dónde')"), 'boton': ev("t('Voy aquí')"), 'forma': 'destino', 'cuadrado': True, 'circulo': False}:
                fallos.append(f'{donde}: la chincheta del destino debe decir «A dónde» / «Voy aquí» y llevar el cuadrado ({ch})')
            dice = ev("document.querySelector('#chincheta-texto').textContent")
            pag.click('#chincheta-confirmar')
            pag.wait_for_timeout(800)
            hasta = ev("document.querySelector('#adv-hasta').value")
            if hasta != dice:
                fallos.append(f'{donde}: tras confirmar, «A dónde» debe decir lo que decía la chincheta («{hasta}» ≠ «{dice}»)')
            if not ev("document.querySelector('#adv-fijas-hasta').hidden"):
                fallos.append(f'{donde}: con el viaje abierto, «Elegir en el mapa» no se queda encima de las opciones')
            if con:
                pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 1", timeout=8000)
                if not pedidas or not re.match(r'^-?\d+\.\d+,-?\d+\.\d+$', pedidas[-1].get('hasta', '')):
                    fallos.append(f'{donde}: el viaje se pide hasta el punto del mapa ({pedidas[-1:] })')
            elif ev("document.querySelector('#adv-nota').textContent") != ev("t('Elige desde dónde sales.')") or pedidas:
                fallos.append(f'{donde}: sin origen, el destino queda puesto y se pide el origen, sin pedir el viaje')
            if con:
                ex = ev("""() => ['origen', 'destino'].map((p) => { const e = document.querySelector(`.leaflet-planPuntos-pane .plan-${p}`);
                  return e && e.checkVisibility() ? e.querySelector('path').getAttribute('d') : null; })""")
                if not all(ex) or ex[0] == ex[1]:
                    fallos.append(f'{donde}: en el viaje dibujado, la salida y el destino se ven y con forma distinta ({ex})')
            foto('3-destino')
            # Y eligiendo la salida: «Desde dónde», «Salgo de aquí» y el círculo. Se cancela
            tocar(pag, '#adv-desde')
            pag.wait_for_selector('#adv-mapa', state='visible', timeout=3000)
            tocar(pag, '#adv-mapa')
            pag.wait_for_selector('#chincheta-barra', state='visible', timeout=3000)
            ch = ev(JS_CHINCHETA_PARA)
            if ch != {'para': ev("t('Desde dónde')"), 'boton': ev("t('Salgo de aquí')"), 'forma': 'origen', 'cuadrado': False, 'circulo': True}:
                fallos.append(f'{donde}: la chincheta de la salida debe decir «Desde dónde» / «Salgo de aquí» y llevar el círculo ({ch})')
            foto('3b-chincheta-salida')
            pag.click('#chincheta-cancelar')
            pag.wait_for_selector('#chincheta-barra', state='hidden', timeout=3000)
            # Sin resultados: «No lo encontramos» y la fila del mapa debajo, en Destino y en Origen
            for campo, fila in (('#adv-hasta', '#adv-mapa-hasta'), ('#adv-desde', '#adv-mapa')):
                tocar(pag, campo)
                pag.wait_for_timeout(300)
                pag.fill(campo, 'zzqx')
                lista = '#adv-sug-hasta' if campo == '#adv-hasta' else '#adv-sug-desde'
                pag.wait_for_selector(f'{lista} .lugar-vacio', timeout=5000)
                pag.wait_for_timeout(300)
                vacio = ev(f"document.querySelector('{lista} .lugar-vacio').textContent")
                r = ev(f"""() => {{ const v = document.querySelector('{lista} .lugar-vacio').getBoundingClientRect(), f = document.querySelector('{fila}').getBoundingClientRect();
                  return f.top >= v.bottom - 1 && f.top - v.bottom < 60; }}""")
                if vacio != ev("t('No lo encontramos')") or not ev(JS_FILA_410, fila) or not r:
                    fallos.append(f'{donde}: sin resultados en {campo}, «No lo encontramos» y justo debajo «Elegir en el mapa», a la vista ({vacio})')
                foto(f'4-sin-resultados-{campo[5:]}')
                pag.keyboard.press('Escape')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
            foto('error')
        ctx.close()
        print(f'{donde}: {len(fallos) - antes} fallos', flush=True)
    return fallos


# #413: con un viaje calculado (+30 min y la opción 1 abierta), ir a Info y cambiar allí el idioma, y también al Mapa y a Líneas, y volver a
# Cerca: el origen (en la lengua nueva), el destino, la hora, las opciones y la abierta siguen, dibujadas en el mapa, sin pedir el plan otra
# vez. Fuera de Cerca el viaje no se ve en el mapa. Antes, salir de Cerca lo cerraba: al volver, destino vacío y sin opciones
def comprobar_viaje_al_volver(nav, base, cache, lengua, capturas=None):
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, pedidas = [], []
    otro = 'eu' if lengua != 'eu' else 'es'
    donde = f'viaje al volver a Cerca ({lengua} → {otro} desde Info, 360×640)'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': ADV_DESTINOS}
        elif ruta == '/api/plan/planificar':
            pedidas.append(q)
            cuerpo = {'fecha': q.get('fecha'), 'hora': '18:00', 'desde': {'nombre': 'x', 'lat': ORIGEN[0], 'lon': ORIGEN[1]},
                      'hasta': {'nombre': 'y', 'lat': ADV_DESTINOS[0]['lat'], 'lon': ADV_DESTINOS[0]['lon']}, 'tiempo_real': None,
                      'itinerarios': [adv_itinerario(f'18:{k}0', f'18:{k}4', f'18:{k + 2}0', linea) for k, linea in enumerate(('28', 'BU08', '5', '13'))]}
        else:
            cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))

    ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': ORIGEN[0], 'longitude': ORIGEN[1]}, permissions=['geolocation'])
    pag = ctx.new_page()
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, 17, 25, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]');""")
    ev = pag.evaluate
    foto = lambda nombre: capturas and pag.screenshot(path=f'{capturas}/frontend-413-{lengua}-{otro}-{nombre}.png')
    estado_viaje = """() => ({ desde: document.querySelector('#adv-desde').value, hasta: document.querySelector('#adv-hasta').value,
      filas: document.querySelectorAll('#adv-lista .adv-fila').length, hora: document.querySelector('#adv-hora-texto').textContent,
      abierta: document.querySelector('#adv-lista .adv-fila[data-i="0"]')?.ariaExpanded,
      detalle: !!document.querySelector('#adv-det-0:not([hidden]) .adv-ver'), viajando: document.querySelector('#panel-cerca').classList.contains('viajando'),
      dibujado: [...document.querySelectorAll('.leaflet-plan-pane path')].some((p) => p.getBoundingClientRect().width > 0) })"""
    dibujado = "[...document.querySelectorAll('.leaflet-plan-pane path, .leaflet-planPuntos-pane path')].some((p) => p.getBoundingClientRect().width > 0)"
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.wait_for_function("document.querySelector('#adv-desde').value === t('Ubicación actual')", timeout=8000)
        pag.fill('#adv-hasta', 'ama')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        tocar(pag, '#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 4", timeout=8000)
        tocar(pag, '#adv-hora-menu summary')
        tocar(pag, '#adv [data-cuando="30"]')
        pag.wait_for_function("(n) => document.querySelectorAll('#adv-lista .adv-fila').length === 4", arg=4, timeout=8000)
        pag.wait_for_timeout(300)
        tocar(pag, '#adv-lista .adv-fila[data-i="0"]')
        pag.wait_for_selector('#adv-det-0 .adv-ver', timeout=3000)
        pag.wait_for_timeout(300)
        antes, n = ev(estado_viaje), len(pedidas)
        if antes['hora'] != '+30 min' or not antes['dibujado']:
            fallos.append(f'{donde}: el viaje de partida no es el esperado ({antes})')
        foto('1-viaje')
        recorridos = [('mapa', None), ('lineas', None), ('info', otro)]
        for vista, idioma in recorridos:
            tocar(pag, f'.pestana-app[data-vista="{vista}"]')
            pag.wait_for_timeout(400)
            if ev(dibujado):
                fallos.append(f'{donde}: en {vista}, el viaje de Cerca sigue dibujado en el mapa')
            if idioma:
                tocar(pag, f'#vista-info [data-idioma="{idioma}"]')
                pag.wait_for_timeout(400)
                foto('2-info')
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_timeout(700)
            d = ev(estado_viaje)
            esperado = {**antes, 'desde': ev("t('Ubicación actual')")}
            if d != esperado:
                fallos.append(f'{donde}: de {vista} a Cerca, el viaje debe seguir igual ({d} ≠ {esperado})')
            if len(pedidas) != n:
                fallos.append(f'{donde}: de {vista} a Cerca se vuelve a pedir el plan ({len(pedidas) - n} peticiones)')
            if ev("[...document.querySelectorAll('.cerca-marca')].some((e) => e.checkVisibility())"):
                fallos.append(f'{donde}: de {vista} a Cerca, las marcas de Cerca vuelven sobre el viaje')
        foto('3-de-vuelta')
        fallos += [f'{donde}: {x}' for x in castellano_tras_cambio(pag, otro)] if otro != 'es' else []
        tocar(pag, '#adv-actualizar')               # ↻ de vuelta: tu ubicación sigue valiendo como origen
        pag.wait_for_timeout(800)
        nota = ev("document.querySelector('#adv-nota').textContent")
        if len(pedidas) != n + 1 or nota == ev("t('Elige desde dónde sales.')"):
            fallos.append(f'{donde}: ↻ de vuelta no pide desde tu ubicación ({len(pedidas) - n} peticiones, nota «{nota}»)')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        foto('error')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_bienvenida_446(nav, base, cache, lengua, capturas=None):
    """#446 (repaso como usuario nuevo de #415, puntos 2 y 3), a 360×640 y con toques. (1) Al abrir, el foco no cae en una opción (su
    anillo hacía creer que Dbus ya estaba elegido) y «Ver el mapa», sin nada elegido, dice qué falta en vez de salir gris y mudo; «Ver todo»
    se ve sin desplazar. (2) Con la bienvenida abierta, tocar «Info» en la barra no cambia nada (antes marcaba la pestaña y la pantalla
    seguía igual): es un <dialog> modal, también al cruzar los 900 px con ella abierta (899→1000, tableta que gira). Al elegir y pulsar «Ver el mapa» se cierra y la barra vuelve a responder.
    axe sobre la bienvenida abierta, sin violaciones graves."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, retenidas, donde = [], [], f'bienvenida clara ({lengua}, 360×640)'
    ctx, pag = _contexto_carga(nav, base, cache, lengua, 360, lambda r, *_: retenidas.append(r), geo=False)
    pag.set_viewport_size({'width': 360, 'height': 640})
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    ev = pag.evaluate
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        pag.wait_for_selector('#bienvenida:not([hidden])', timeout=8000)
        pag.wait_for_timeout(300)
        a = ev("""() => { const f = document.activeElement, v = document.querySelector('#bienvenida-ver'), todo = document.querySelector('#bienvenida-todo').getBoundingClientRect();
          return { foco: f.id || f.className, opcion: !!f.closest('.opcion'), texto: v.textContent.trim(), falta: t('Elige uno o más'),
                   aria: v.getAttribute('aria-disabled'), disabled: v.disabled, todoAbajo: Math.round(todo.bottom), alto: innerHeight }; }""")
        if a['opcion']:
            fallos.append(f'{donde}: al abrir, el foco cae en una opción ({a["foco"]}): parece elegida sin estarlo')
        if (a['texto'], a['aria'], a['disabled']) != (a['falta'], 'true', False):
            fallos.append(f'{donde}: sin nada elegido, el botón no dice qué falta (texto «{a["texto"]}», aria-disabled {a["aria"]}, disabled {a["disabled"]})')
        if a['todoAbajo'] > a['alto']:
            fallos.append(f'{donde}: «Ver todo» queda bajo el borde ({a["todoAbajo"]} > {a["alto"]} px): hay que desplazar para verlo')
        if capturas:
            Path(capturas).mkdir(parents=True, exist_ok=True)
            pag.screenshot(path=f'{capturas}/frontend-cerca-2-bienvenida-{lengua}-1-abrir.png')
        if not ev('!!window.axe'):
            pag.add_script_tag(content=axe_verificado(cache))
        fallos.extend(f'{donde}: axe {v["impacto"]} {v["id"]} ×{v["n"]}: {v["nodos"]}' for v in ev(JS_AXE) if v['impacto'] in ('serious', 'critical'))
        # (2) donde estaba «Info» ya no hay pestaña (lo tapa la bienvenida), es modal y el tabulador no sale del diálogo. También al
        # cruzar los 900 px con ella abierta (revisor 2 de #452: hoja.js reescribía el `inert` y lo de fuera volvía a responder)
        def modal_y_encerrada(cuando):
            caja = pag.locator('.pestana-app[data-vista="info"]').bounding_box()
            b = ev("""([x, y]) => { const e = document.elementFromPoint(x, y), m = document.querySelector('#btn-mas').getBoundingClientRect(),
                     f = document.elementFromPoint(m.left + m.width / 2, m.top + m.height / 2);
              return { tapa: !!e?.closest('#bienvenida'), tapaMas: !f || !!f.closest('#bienvenida'), modal: document.querySelector('#bienvenida').matches(':modal') }; }""",
                   [caja['x'] + caja['width'] / 2, caja['y'] + caja['height'] / 2])
            if b != {'tapa': True, 'tapaMas': True, 'modal': True}:
                fallos.append(f'{donde}, {cuando}: con la bienvenida abierta, lo de fuera se puede tocar o no es modal ({b})')
            fuera = []
            for _ in range(14):
                pag.keyboard.press('Tab')
                if not ev("document.activeElement === document.body || !!document.activeElement.closest('#bienvenida')"):   # el body: el foco sale a la barra del navegador
                    fuera.append(ev("document.activeElement.id || document.activeElement.className || document.activeElement.tagName"))
            if fuera:
                fallos.append(f'{donde}, {cuando}: con el tabulador, el foco sale de la bienvenida ({fuera[:3]})')
        modal_y_encerrada('al abrir')
        for antes, despues, cuando in (((899, 800), (1000, 800), 'de 899 a 1000 px'), ((820, 1180), (1180, 820), 'tableta que gira'),
                                       ((1180, 820), (820, 1180), 'tableta que vuelve')):
            pag.set_viewport_size({'width': antes[0], 'height': antes[1]})
            pag.wait_for_timeout(250)
            pag.set_viewport_size({'width': despues[0], 'height': despues[1]})
            pag.wait_for_timeout(400)
            modal_y_encerrada(cuando)
        pag.set_viewport_size({'width': 360, 'height': 640})
        pag.wait_for_timeout(300)
        vista = ev("() => ({ vista: document.body.dataset.vista || 'mapa', marcada: document.querySelector('.pestana-app[aria-current=\"page\"]')?.dataset.vista })")
        if vista != {'vista': 'mapa', 'marcada': 'mapa'}:
            fallos.append(f'{donde}: con la bienvenida abierta cambió la pestaña ({vista})')
        pag.locator('#bienvenida-ver').tap(force=True, timeout=5000)    # sin elegir (aria-disabled: Playwright no lo toca sin force): no cierra
        if ev("document.querySelector('#bienvenida').hidden"):
            fallos.append(f'{donde}: «Ver el mapa» sin nada elegido cierra la bienvenida')
        tocar(pag, '.opcion[data-grupo="dbus"]')
        c = ev("""() => { const v = document.querySelector('#bienvenida-ver'); return { texto: v.textContent.trim(), ver: t('Ver el mapa'), aria: v.getAttribute('aria-disabled') }; }""")
        if (c['texto'], c['aria']) != (c['ver'], 'false'):
            fallos.append(f'{donde}: con Dbus elegido, el botón no vuelve a «{c["ver"]}» ({c})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-cerca-2-bienvenida-{lengua}-2-elegido.png')
        tocar(pag, '#bienvenida-ver')
        pag.wait_for_selector('#bienvenida', state='hidden', timeout=3000)
        tocar(pag, '.pestana-app[data-vista="info"]')
        pag.wait_for_function("document.body.dataset.vista === 'info'", timeout=3000)
        if ev("document.querySelector('#bienvenida').matches(':modal') || document.querySelector('.cabecera').inert || document.querySelector('.barra-pestanas').inert"):
            fallos.append(f'{donde}: al cerrar la bienvenida, sigue modal o la cabecera o la barra siguen inertes')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    for r in retenidas:
        try:
            r.abort()
        except Exception:     # la página ya se cerró: nada que soltar
            pass
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


def comprobar_bienvenida_ahora_no(nav, base, cache, lengua, capturas=None):
    """#446 (probador de #452 y decisión del equipo): Escape y Atrás cierran la bienvenida a la primera, sin haber tocado nada, como «ahora
    no»: queda `hidden` y sin modal, no se guarda ningún transporte, el foco va al selector de transportes y en la próxima carga se vuelve a
    preguntar. Antes Escape se anulaba (y Chromium la cerraba igual a la primera, dejándola sin `hidden`) y Atrás no la cerraba. 360×640."""
    from playwright.sync_api import Error as PlaywrightError
    fallos, retenidas = [], []
    for gesto in ('Escape', 'Atrás'):
        donde = f'bienvenida «ahora no» ({lengua}, 360×640, {gesto})'
        ctx, pag = _contexto_carga(nav, base, cache, lengua, 360, lambda r, *_: retenidas.append(r), geo=False)
        pag.set_viewport_size({'width': 360, 'height': 640})
        pag.on('pageerror', lambda e, donde=donde: fallos.append(f'{donde}: excepción: {e.stack or e}'))
        try:
            pag.goto(f'{base}/index.html', wait_until='load')
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=8000)
            pag.wait_for_timeout(300)
            if gesto == 'Escape':
                pag.keyboard.press('Escape')
            else:
                pag.go_back(wait_until='commit')
            pag.wait_for_timeout(500)
            r = pag.evaluate("""() => { const d = document.querySelector('#bienvenida');
              return { hidden: d.hidden, abierta: d.open, modal: d.matches(':modal'), guardado: localStorage.getItem('mapa.operadores'),
                       foco: document.activeElement?.id || document.activeElement?.tagName, url: location.pathname }; }""")
            if r != {'hidden': True, 'abierta': False, 'modal': False, 'guardado': None, 'foco': 'btn-operadores', 'url': '/index.html'}:
                fallos.append(f'{donde}: no se cierra como «ahora no» ({r})')
            if capturas:
                Path(capturas).mkdir(parents=True, exist_ok=True)
                pag.screenshot(path=f'{capturas}/frontend-cerca-2-bienvenida-{lengua}-ahora-no-{"escape" if gesto == "Escape" else "atras"}.png')
            pag.reload(wait_until='load')
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=8000)
        except PlaywrightError as e:          # también si Atrás saca de la app (la página ya no está) o al recargar no vuelve a preguntar
            fallos.append(f'{donde}: no se pudo recorrer, Atrás sale de la app o al recargar no vuelve a preguntar ({str(e).splitlines()[0]})')
        for q in retenidas:
            try:
                q.abort()
            except Exception:     # la página ya se cerró: nada que soltar
                pass
        retenidas.clear()
        ctx.close()
        print(f'{donde}: {len([f for f in fallos if donde in f])} fallos', flush=True)
    return fallos


def comprobar_aviso_unico_446(nav, base, cache, lengua, capturas=None):
    """#446 (repaso como usuario nuevo de #415, punto 5): en Cerca sin permiso de ubicación, el mismo aviso salía dos veces (la hoja y, al
    tocar «Activar ubicación», la nota flotante encima del mapa). Ahora uno solo, el de la hoja, con los pasos del navegador: al tocar el
    botón la nota no sale, el aviso de la hoja se ve y recibe el foco. En Mapa, la nota sigue saliendo. A 360×640 con toques, con la API de
    permisos («denied») y sin ella (WebView: el «no» llega al pedir)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos = []

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=404 if cuerpo is None else 200, content_type='application/json', body=json.dumps({} if cuerpo is None else cuerpo))

    for caso in ('denegado', 'sinapi'):
        donde = f'aviso único sin permiso ({lengua}, 360×640, {caso})'
        quieto = caso == 'sinapi'           # probador de #467: con «reducir movimiento», el resalte sin animación
        ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, permissions=[],
                              reduced_motion='reduce' if quieto else 'no-preference')
        pag = ctx.new_page()
        pag.on('pageerror', lambda e, donde=donde: fallos.append(f'{donde}: excepción: {e.stack or e}'))
        pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                            content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
        pag.route(re.compile(r'/api/'), api)
        pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
        permisos = ("navigator.permissions.query = async () => ({ state: 'denied', addEventListener() {} });" if caso == 'denegado'
                    else "Object.defineProperty(Navigator.prototype, 'permissions', { get: () => undefined, configurable: true });")
        pag.add_init_script(f"{permisos} localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
        ev = pag.evaluate
        foto = lambda nombre, caso=caso: capturas and pag.screenshot(path=f'{capturas}/frontend-cerca-2-aviso-{lengua}-{caso}-{nombre}.png')
        estado = """async () => { const { pasosDeAqui } = await import('./pasosubicacion.js'); const pasos = pasosDeAqui(), n = document.querySelector('#cerca-nota');
          const r = n.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          const visibles = [...document.querySelectorAll('body *')].filter((x) => x.children.length === 0 && x.checkVisibility() && x.textContent.includes(pasos));
          return { nota: !document.querySelector('#nota-ubicacion').hidden, hoja: n.textContent.trim(), pasos, conPasos: n.textContent.includes(pasos),
                   seVe: !!e?.closest('#cerca-nota'), foco: !!document.activeElement?.closest('#cerca-nota'), veces: visibles.length }; }"""
        pag.goto(f'{base}/index.html', wait_until='load')
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=8000)
            pag.click('#bienvenida-todo')
            tocar(pag, '.pestana-app[data-vista="cerca"]')
            pag.wait_for_selector('#btn-ubicacion', state='visible', timeout=5000)
            pag.wait_for_timeout(800)
            if caso == 'denegado':
                a = ev(estado)
                if a['nota'] or not a['conPasos'] or not a['seVe']:
                    fallos.append(f'{donde}: al entrar en Cerca, la hoja no da el aviso con los pasos o la nota está abierta ({a})')
            tocar(pag, '#btn-ubicacion')
            # sin API de permisos, el «no» llega tras preguntar (y centrar.js lo mira cada 500 ms): se espera al resalte, no un tiempo fijo
            try:
                pag.wait_for_function("document.querySelector('#cerca-nota').classList.contains('resalte')", timeout=3000)
            except PlaywrightTimeout:
                pass
            # Probador de #467: con el dedo el foco no pinta anillo; el toque tiene que verse: el aviso resaltado, entero en pantalla
            rs = ev("""() => { const n = document.querySelector('#cerca-nota'), r = n.getBoundingClientRect(), b = document.querySelector('.barra-pestanas').getBoundingClientRect();
              return { resalte: n.classList.contains('resalte'), fondo: getComputedStyle(n).backgroundColor, animacion: getComputedStyle(n).animationName,
                       entero: r.top >= 0 && r.bottom <= b.top }; }""")
            if not rs['resalte'] or rs['fondo'] in ('rgba(0, 0, 0, 0)', 'transparent') or not rs['entero']:
                fallos.append(f'{donde}: en Cerca, tocar el botón no resalta el aviso de la hoja o no queda entero a la vista ({rs})')
            if (rs['animacion'] == 'none') != quieto:
                fallos.append(f'{donde}: el resalte {"se anima con «reducir movimiento»" if quieto else "no destella"} ({rs})')
            foto('1b-resalte')
            pag.wait_for_timeout(1500)
            if ev("document.querySelector('#cerca-nota').classList.contains('resalte')"):
                fallos.append(f'{donde}: el resalte del aviso no se va solo')
            b = ev(estado)
            foto('1-cerca-boton')
            if b['nota']:
                fallos.append(f'{donde}: en Cerca, tocar el botón de ubicación abre la nota encima del aviso de la hoja (dos avisos)')
            if not (b['conPasos'] and b['seVe'] and b['foco']):
                fallos.append(f'{donde}: en Cerca, el aviso de la hoja no da los pasos, no se ve o no recibe el foco ({b})')
            if b['veces'] != 1:
                fallos.append(f'{donde}: los pasos salen {b["veces"]} veces a la vista (deben salir una)')
            tocar(pag, '.pestana-app[data-vista="mapa"]')
            pag.wait_for_timeout(500)
            tocar(pag, '#btn-ubicacion')
            pag.wait_for_timeout(800)
            if not ev("!document.querySelector('#nota-ubicacion').hidden"):
                fallos.append(f'{donde}: en Mapa, el botón de ubicación sin permiso ya no abre la nota con los pasos')
            foto('2-mapa-boton')
        except PlaywrightTimeout as e:
            fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        ctx.close()
        print(f'{donde}: {len([f for f in fallos if donde in f])} fallos', flush=True)
    return fallos


def comprobar_sin_permiso_468(nav, base, cache, lengua, capturas=None):
    """#468 (probador de #467): en Cerca con el permiso denegado, la píldora decía «Activar ubicación» (tocarla no puede activarla) y el asa
    no recogía la hoja: todo cabía en el reposo y el primer toque iba a «entera», que medía lo mismo. Ahora la píldora dice «Sin permiso
    de ubicación», el asa baja la hoja a la barra al primer toque y la vuelve a subir, y tocar el mapa también la recoge. 360×640, con toques."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    fallos, donde = [], f'sin permiso en Cerca ({lengua}, 360×640)'

    def api(route, *_):
        ruta = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        cuerpo = SALIDAS.get(ruta)
        route.fulfill(status=404 if cuerpo is None else 200, content_type='application/json', body=json.dumps({} if cuerpo is None else cuerpo))

    ctx = nav.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True, has_touch=True, locale=lengua, permissions=[], reduced_motion='reduce')
    pag = ctx.new_page()
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script("navigator.permissions.query = async () => ({ state: 'denied', addEventListener() {} });"
                        f"localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');")
    leer = """() => { const h = document.querySelector('#hoja-buses'), b = document.querySelector('#btn-ubicacion');
      return { pos: h.dataset.pos, top: Math.round(h.getBoundingClientRect().top), texto: b.textContent.trim(), etiqueta: b.getAttribute('aria-label'),
               esperado: t('Sin permiso de ubicación') }; }"""
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        pag.wait_for_selector('#bienvenida:not([hidden])', timeout=8000)
        pag.click('#bienvenida-todo')
        tocar(pag, '.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#btn-ubicacion.pildora', state='visible', timeout=5000)
        pag.wait_for_timeout(800)
        a = pag.evaluate(leer)
        if a['texto'] != a['esperado'] or a['etiqueta'] != a['esperado']:
            fallos.append(f'{donde}: con el permiso denegado la píldora debe decir «{a["esperado"]}», no prometer activarla ({a})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-468-{lengua}-1-reposo.png')
        tocar(pag, '#hoja-asa')
        pag.wait_for_timeout(500)
        b = pag.evaluate(leer)
        if b['pos'] != 'barra' or b['top'] < a['top'] + 100:
            fallos.append(f'{donde}: el primer toque del asa no recoge la hoja (antes {a}, después {b})')
        if capturas:
            pag.screenshot(path=f'{capturas}/frontend-468-{lengua}-2-recogida.png')
        tocar(pag, '#hoja-asa')
        pag.wait_for_timeout(500)
        c = pag.evaluate(leer)
        if c['pos'] != 'reposo' or abs(c['top'] - a['top']) > 2:
            fallos.append(f'{donde}: el segundo toque del asa no vuelve a subir la hoja ({c})')
        pag.touchscreen.tap(180, 230)
        pag.wait_for_timeout(900)
        d = pag.evaluate(leer)
        if d['pos'] != 'barra':
            fallos.append(f'{donde}: tocar el mapa no recoge la hoja ({d})')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


# #486 (dirección): los viajes del director con el planificador nuevo. Las respuestas salen de `itinerario_json` de #488 (planes-486.json):
# casa → Zurriola (11:04, con el 8 alcanzado), casa → Sagüés (11:10, una sola opción) y el Topo desde Intxaurrondo con acceso a las estaciones y
# transbordo al bus. Lo esperado sale de la propia respuesta: cada fila con la etiqueta de su `rol` («Sale ya» solo si sale en 2 min o menos con
# «Salir ahora»), los minutos de calle (`a_pie_total_s` menos el acceso) con sus metros y el acceso aparte, la línea del alcance donde la hay, y
# en el detalle los pasos de acceso. Todo visible, dentro de su fila, sin cortar ni tapar nada y en el texto que lee el lector de pantalla
PLANES_486 = json.loads((Path(__file__).parent / 'planes-486.json').read_text(encoding='utf-8'))
ROLES_486 = {'menos_a_pie': 'Menos a pie', 'cercana': 'Desde cerca', 'mas_rapida': 'Más rápida', 'sale_ya': 'Sale antes', 'intermedia': 'Equilibrada',
             'a_pie': 'Sin esperas'}


def _min486(h):
    return int(h[:2]) * 60 + int(h[3:5])


def _metros486(m):
    return f'{int(m / 10 + .5) * 10} m' if m < 1000 else f'{m / 1000:.1f}'.replace('.', ',') + ' km'


def esperado_486(plan):
    """Por cada opción: la clave de su etiqueta, los minutos de calle, los metros, los minutos de estación y el alcance."""
    ahora, filas = _min486(plan['hora']), []
    for it in plan['itinerarios']:
        acc = sum(x.get('duracion_s', 180) for x in it['tramos'] if x.get('modo') == 'acceso' or x['tipo'] == 'acceso')
        etq = 'Sale ya' if it['rol'] == 'sale_ya' and 0 <= _min486(it['salida']) - ahora <= 2 else ROLES_486.get(it['rol'], '')
        a = it.get('alcance')
        filas.append({'etq': etq, 'min': int((it['a_pie_total_s'] - acc) / 60 + .5), 'm': _metros486(it['a_pie_total_m']), 'estacion': int(acc / 60 + .5),
                      'alcance': a and {'p': a['parada_cercana'], 'h': a['paso_cercana'], 'q': a['parada_alcance']},
                      'accesos': [(x['salida'], x['accion'], int(x.get('duracion_s', 180) / 60 + .5)) for x in it['tramos'] if x['tipo'] == 'acceso' or x.get('modo') == 'acceso']})
    # «Más rápida» solo si llega antes que todas; «Sale ya»/«Sale antes» solo si sale antes que todas; si no, sin etiqueta
    for f, it in zip(filas, plan['itinerarios']):
        otras = [x for x in plan['itinerarios'] if x is not it]
        if (it['rol'] == 'mas_rapida' and any(_min486(x['llegada']) <= _min486(it['llegada']) for x in otras)) or \
                (it['rol'] == 'sale_ya' and any(_min486(x['salida']) <= _min486(it['salida']) for x in otras)):
            f['etq'] = ''
    # «menos_a_pie», comparada con toda la lista (revisor de #487): nadie anda menos → «Menos a pie»; alguna anda menos y ninguna llega
    # antes → «Llega antes»; si no, «Equilibrada» solo si lo es (#503: otra llega antes, otra anda menos y ninguna es mejor o igual en las
    # dos cosas); si no lo es, sin etiqueta. «intermedia», igual
    for f, it in zip(filas, plan['itinerarios']):
        otras = [(g, x) for g, x in zip(filas, plan['itinerarios']) if x is not it]
        anda, llega = f['min'] + f['estacion'], _min486(it['llegada'])
        equilibrada = any(_min486(x['llegada']) < llega for _, x in otras) and any(g['min'] + g['estacion'] < anda for g, _ in otras) and \
            not any(_min486(x['llegada']) <= llega and g['min'] + g['estacion'] <= anda for g, x in otras)
        if it['rol'] == 'menos_a_pie' and any(g['min'] + g['estacion'] < anda for g, _ in otras):
            f['etq'] = 'Equilibrada' if equilibrada else '' if any(_min486(x['llegada']) <= llega for _, x in otras) else 'Llega antes'
        elif it['rol'] == 'intermedia':
            f['etq'] = 'Equilibrada' if equilibrada else ''
    return filas


JS_OPCIONES_486 = """() => { const filas = [...document.querySelectorAll('#adv-lista .adv-fila')];
  const cajas = filas.map((b) => b.getBoundingClientRect());      // todas a la vez, sin desplazar: si una se monta sobre otra
  return filas.map((b, i) => {
  b.scrollIntoView({ block: 'center' });
  const r = b.getBoundingClientRect(), caja = (x) => x.getBoundingClientRect();
  const ve = (x) => !!x && x.checkVisibility() && caja(x).width > 0 && caja(x).height > 0;
  const dentro = (x) => { const c = caja(x); return c.left >= r.left - 1 && c.right <= r.right + 1 && c.top >= r.top - 1 && c.bottom <= r.bottom + 1; };
  const libre = (x) => { const c = caja(x), e = document.elementFromPoint(c.left + Math.min(c.width / 2, 12), c.top + c.height / 2); return !!e && x.contains(e); };
  const e = b.querySelector('.adv-etiqueta'), a = b.querySelector('.adv-alcance'), l = b.querySelector('.adv-llega');
  return { etiqueta: e ? e.textContent : null, etq: e ? [ve(e), dentro(e), libre(e)] : null, piezas: l ? [...l.children].map((x) => x.textContent.trim()) : [],
    alcance: a ? a.textContent : null, alc: a ? [ve(a), dentro(a), libre(a), a.scrollWidth <= a.clientWidth + 1] : null,
    lector: b.textContent.replace(/\\s+/g, ' '), oculto: !!b.closest('[aria-hidden="true"], [inert]'),
    topAbs: Math.round(cajas[i].top), bottomAbs: Math.round(cajas[i].bottom) };
}); }"""


def comprobar_opciones_486(nav, base, cache, lengua, ancho, capturas=None, grande=False, viaje='zurriola'):
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    plan = PLANES_486[viaje]
    alto = 844 if ancho < 900 else 800
    fallos, donde = [], f'opciones con rol, {viaje} ({lengua}, {ancho}×{alto}{", texto grande" if grande else ""})'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    o, h = plan['desde'], plan['hasta']
    destino = {'valor': f'{h["lat"]},{h["lon"]}', 'nombre': h['nombre'], 'municipio': 'Donostia', 'tipo': 'calle', 'lat': h['lat'], 'lon': h['lon']}

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        cuerpo = ({'lugares': [destino]} if ruta == '/api/plan/lugares' else {**plan, 'fecha': q.get('fecha')} if ruta == '/api/plan/planificar'
                  else SALIDAS.get(ruta))
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))

    ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=ancho < 900, has_touch=ancho < 900, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': o['lat'], 'longitude': o['lon'], 'accuracy': 20}, permissions=['geolocation'])
    pag = ctx.new_page()
    hh, mm = map(int, plan['hora'].split(':'))         # «Salir ahora» a la hora de la búsqueda del director
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, hh, mm, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""localStorage.setItem('plataforma.idioma', '{lengua}'); localStorage.setItem('plataforma.favoritos.visto', 'si');
      localStorage.setItem('plataforma.paradas', '[]'); {"localStorage.setItem('plataforma.textoGrande', 'si');" if grande else ''}""")
    pulsar = (lambda sel: tocar(pag, sel)) if ancho < 900 else pag.click
    nombre = f'{capturas}/frontend-cerca-486-{viaje}-{lengua}-{ancho}{"-grande" if grande else ""}'
    esperado = esperado_486(plan)
    pag.goto(f'{base}/index.html', wait_until='load')
    try:
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
        pulsar('.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.wait_for_function("document.querySelector('#adv-desde').value === t('Ubicación actual')", timeout=8000)
        pag.fill('#adv-hasta', 'dest')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        pulsar('#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("(n) => document.querySelectorAll('#adv-lista .adv-fila').length === n", arg=len(esperado), timeout=8000)
        pag.wait_for_timeout(700)
        if capturas:
            pag.screenshot(path=f'{nombre}-1-lista.png')
        textos = pag.evaluate("""(e) => e.map((f) => ({ etq: f.etq ? t(f.etq) : null, pie: t('{n} min a pie', { n: f.min }),
          estacion: f.estacion ? t('+{n} min estación', { n: f.estacion }) : null,
          alcance: f.alcance ? t('En {p} pasa a las {h}, antes de que llegues; lo alcanzas en {q}', f.alcance) : null }))""", esperado)
        filas = pag.evaluate(JS_OPCIONES_486)
        if [f['etiqueta'] for f in filas] != [x['etq'] for x in textos]:
            fallos.append(f'{donde}: las etiquetas no son las de cada `rol`, en su orden ({[f["etiqueta"] for f in filas]} ≠ {[x["etq"] for x in textos]})')
        for i, (f, x, e) in enumerate(zip(filas, textos, esperado)):
            if f['etq'] != [True, True, True]:
                fallos.append(f'{donde}: la etiqueta de la opción {i + 1} no se ve entera dentro de su fila o algo la tapa ({f})')
            if f['oculto'] or (f['etiqueta'] and f['etiqueta'] not in f['lector']):
                fallos.append(f'{donde}: la etiqueta de la opción {i + 1} no la lee el lector de pantalla ({f})')
            if i and f['topAbs'] < filas[i - 1]['bottomAbs'] - 1:
                fallos.append(f'{donde}: la opción {i + 1} se monta sobre la anterior ({filas[i - 1]["bottomAbs"]} > {f["topAbs"]})')
            # minutos de calle y sus metros, el acceso aparte (revisor de #487: «12 min a pie · 380 m» no cuadraba)
            quiere = [x['pie'], e['m']] + ([x['estacion']] if x['estacion'] else [])
            if any(q not in f['piezas'] for q in quiere):
                fallos.append(f'{donde}: la opción {i + 1} no dice {quiere} ({f["piezas"]})')
            if f['alcance'] != x['alcance'] or (x['alcance'] and f['alc'] != [True, True, True, True]):
                fallos.append(f'{donde}: la línea del bus alcanzado de la opción {i + 1} falta, sobra o no se ve entera ({f["alcance"]} {f["alc"]} ≠ {x["alcance"]})')
        abrir = next((k for k, e in enumerate(esperado) if e['accesos'] or e['alcance']), None)
        if abrir is not None:
            pag.evaluate(f"document.querySelector('#adv-fila-{abrir}').scrollIntoView({{ block: 'center' }})")
            pulsar(f'#adv-fila-{abrir}')
            pag.wait_for_selector(f'#adv-det-{abrir} .adv-pasos', timeout=3000)
            pag.wait_for_timeout(500)
            if esperado[abrir]['accesos']:
                pasos = pag.evaluate(f"""(acc) => [...document.querySelectorAll('#adv-det-{abrir} li.adv-acceso')].map((li, k) => {{
                  li.scrollIntoView({{ block: 'center' }}); const r = li.getBoundingClientRect();
                  return {{ texto: li.textContent.trim(), ve: li.checkVisibility() && r.width > 0 && r.height > 0,
                    quiere: acc[k] ? t(acc[k][1] === 'salir' ? '{{n}} min · salir de la estación' : '{{n}} min · bajar al andén', {{ n: acc[k][2] }}) : null }}; }})""",
                                      esperado[abrir]['accesos'])
                if len(pasos) != len(esperado[abrir]['accesos']) or any(p['texto'] != p['quiere'] or not p['ve'] for p in pasos):
                    fallos.append(f'{donde}: en el detalle, bajar al andén y salir de la estación no son pasos propios a la vista ({pasos})')
                pag.evaluate(f"document.querySelector('#adv-det-{abrir} li.adv-acceso').scrollIntoView({{ block: 'start' }})")
            if capturas:
                pag.screenshot(path=f'{nombre}-2-detalle.png')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        if capturas:
            pag.screenshot(path=f'{nombre}-error.png')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


NOTA_503 = "document.querySelector('#adv-nota').textContent"
# #511: dónde está la hoja y si lo último del desplegable abierto se ve dentro de la hoja, sobre la barra de pestañas y sin nada encima
HOJA_511 = """(sel) => { const h = document.querySelector('#hoja-buses').getBoundingClientRect(), c = document.querySelector('#hoja-cuerpo').getBoundingClientRect();
  const b = document.querySelector('.barra-pestanas')?.getBoundingClientRect(), tope = b && b.top > innerHeight / 2 ? b.top : innerHeight;
  const u = [...document.querySelectorAll(sel)].filter((e) => e.checkVisibility()).at(-1)?.getBoundingClientRect();
  const e = u && document.elementFromPoint(u.left + Math.min(12, u.width / 2), u.top + u.height / 2);
  return { arriba: Math.round(h.top), ultima: u ? [Math.round(u.top), Math.round(u.bottom)] : null, tope: Math.round(tope),
           ve: !!u && u.top >= c.top - 1 && u.bottom <= Math.min(c.bottom, tope) + 1, libre: !!e?.closest('details[open]') }; }"""


def comprobar_opciones_503(nav, base, cache, lengua, ancho, capturas=None, grande=False, alto=None):
    """#503 (dirección): «Opciones» abre un grupo de radio con «Mejor ruta» marcada; elegir «Menos transbordos» lo pide (`criterio`), cierra,
    pone «✓ Menos transbordos» en la fila de la hora (dentro de la pantalla, 44 px) y ninguna etiqueta dice «Equilibrada»; al volver a abrir
    la app sigue elegido; tocar el botón lo quita. «Llegar a las…» pide `llegada` y no `hora`, y la nota dice «Llegar antes de las 12:00»."""
    from zoneinfo import ZoneInfo
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    plan = PLANES_486['zurriola']
    alto = alto or (844 if ancho < 900 else 800)
    fallos, donde = [], f'opciones de ruta ({lengua}, {ancho}×{alto}{", texto grande" if grande else ""})'
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    o, h = plan['desde'], plan['hasta']
    destino = {'valor': f'{h["lat"]},{h["lon"]}', 'nombre': h['nombre'], 'municipio': 'Donostia', 'tipo': 'calle', 'lat': h['lat'], 'lon': h['lon']}
    pedidas = []

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        cuerpo = SALIDAS.get(ruta)
        if ruta == '/api/plan/lugares':
            cuerpo = {'lugares': [destino]}
        elif ruta == '/api/plan/planificar':
            pedidas.append(q)
            criterio = q.get('criterio', 'mejor')
            # el contrato: con otro criterio, los roles que no casan no vienen (aquí, «intermedia»)
            its = [x if criterio == 'mejor' or x['rol'] != 'intermedia' else {k: v for k, v in x.items() if k != 'rol'} for x in plan['itinerarios']]
            cuerpo = {**plan, 'itinerarios': its, 'fecha': q.get('fecha'), 'criterio': criterio, 'modo': 'llegada' if 'llegada' in q else 'salida',
                      **({'llegada_max': q['llegada']} if 'llegada' in q else {})}
        route.fulfill(status=200 if cuerpo is not None else 404, content_type='application/json', body=json.dumps(cuerpo if cuerpo is not None else {}))

    ctx = nav.new_context(viewport={'width': ancho, 'height': alto}, is_mobile=ancho < 900, has_touch=ancho < 900, locale=lengua, reduced_motion='reduce',
                          geolocation={'latitude': o['lat'], 'longitude': o['lon'], 'accuracy': 20}, permissions=['geolocation'])
    pag = ctx.new_page()
    hh, mm = map(int, plan['hora'].split(':'))
    pag.clock.set_fixed_time(datetime(hoy.year, hoy.month, hoy.day, hh, mm, tzinfo=ZoneInfo('Europe/Madrid')))
    pag.on('pageerror', lambda e: fallos.append(f'{donde}: excepción: {e.stack or e}'))
    pag.route(CDN, lambda r: r.fulfill(body=desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                        content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or CDN.match(u)), lambda r: r.abort())
    pag.add_init_script(f"""if (!sessionStorage.getItem('humo503')) {{ sessionStorage.setItem('humo503', '1'); localStorage.setItem('plataforma.idioma', '{lengua}');
      localStorage.setItem('plataforma.favoritos.visto', 'si'); localStorage.setItem('plataforma.paradas', '[]');
      {"localStorage.setItem('plataforma.textoGrande', 'si');" if grande else ''} }}""")
    pulsar = (lambda sel: tocar(pag, sel)) if ancho < 900 else pag.click
    nombre = f'{capturas}/frontend-cerca-503-{lengua}-{ancho}x{alto}{"-grande" if grande else ""}'
    ev = pag.evaluate
    # Lo de la fila de la hora, dentro de la pantalla y sin montarse; el botón del filtro, de 44 px y con su nombre para el lector
    fila_js = """() => { const r = (s) => { const e = document.querySelector(s); if (!e || !e.checkVisibility()) return null; const c = e.getBoundingClientRect();
        return { l: Math.round(c.left), r: Math.round(c.right), t: Math.round(c.top), b: Math.round(c.bottom), h: Math.round(c.height) }; };
      const f = document.querySelector('#adv-filtro');
      return { hora: r('#adv-hora-menu summary'), op: r('#adv-ruta-menu summary'), filtro: r('#adv-filtro'), recargar: r('#adv-actualizar'), ancho: innerWidth,
        texto: f.hidden ? '' : f.innerText.replace(/\\s+/g, ' ').trim(), nombre: f.getAttribute('aria-label'),
        etiquetas: [...document.querySelectorAll('#adv-lista .adv-etiqueta')].map((e) => e.textContent), nota: document.querySelector('#adv-nota').textContent,
        chip: document.querySelector('#adv-hora-texto').textContent }; }"""

    def abrir_viaje():
        pag.goto(f'{base}/index.html', wait_until='load')
        try:
            pag.wait_for_selector('#bienvenida:not([hidden])', timeout=3000)
            pag.click('#bienvenida-todo')
        except PlaywrightTimeout:
            pass
        pag.wait_for_function("!!window.mapa && !!window.estado", timeout=20000)
        pulsar('.pestana-app[data-vista="cerca"]')
        pag.wait_for_selector('#adv-hasta', state='visible', timeout=5000)
        pag.wait_for_function("document.querySelector('#adv-desde').value === t('Ubicación actual')", timeout=8000)
        pag.fill('#adv-hasta', 'dest')
        pag.wait_for_selector('#adv-sug-hasta .lugar-sug', timeout=5000)
        pulsar('#adv-sug-hasta .lugar-sug')
        pag.wait_for_function("document.querySelectorAll('#adv-lista .adv-fila').length === 3", timeout=8000)
        pag.wait_for_timeout(500)

    def dentro(f, que):
        for k in ('hora', 'op', 'filtro', 'recargar'):
            c = f.get(k)
            if c and (c['l'] < 0 or c['r'] > f['ancho'] + 1):
                fallos.append(f'{donde}: {que}: «{k}» se sale de la pantalla ({c}, ancho {f["ancho"]})')

    try:
        abrir_viaje()
        f = ev(fila_js)
        if 'criterio' in pedidas[-1] or f['filtro']:
            fallos.append(f'{donde}: de entrada, «Mejor ruta» pide como siempre (sin `criterio`) y sin filtro ({pedidas[-1]}, {f["filtro"]})')
        dentro(f, 'de entrada')
        if capturas:
            pag.screenshot(path=f'{nombre}-1-lista.png')
        movil = ancho < 900
        antes = ev(HOJA_511, '#adv-lista .adv-fila')
        pulsar('#adv-ruta-menu summary')
        pag.wait_for_timeout(450)
        # #511 (dirección): con el desplegable abierto, la hoja sube arriba y se ve hasta la última opción, sin que la tape la barra
        abierta = ev(HOJA_511, '#adv-ruta .adv-ruta-op')
        if not abierta['ve'] or not abierta['libre'] or (movil and abierta['arriba'] > 130):
            fallos.append(f'{donde}: con «Opciones» abierto la hoja no sube o la última opción no se ve entera ({abierta}; antes {antes})')
        menu = ev("""() => [...document.querySelectorAll('#adv-ruta .adv-ruta-op')].map((l) => { const c = l.getBoundingClientRect(), k = l.querySelector('.adv-check');
            return { valor: l.querySelector('input').value, marcado: l.querySelector('input').checked, check: getComputedStyle(k).visibility === 'visible',
                     alto: Math.round(c.height), dentro: c.left >= 0 && c.right <= innerWidth + 1 && c.bottom <= innerHeight + 1 }; })""")
        if [m['valor'] for m in menu] != ['mejor', 'transbordos', 'a_pie', 'llegada'] or [m['marcado'] for m in menu] != [True, False, False, False] \
                or [m['check'] for m in menu] != [True, False, False, False] or any(m['alto'] < 44 or not m['dentro'] for m in menu):
            fallos.append(f'{donde}: el desplegable de opciones no tiene las cuatro, con el check solo en «Mejor ruta», de 44 px y a la vista ({menu})')
        if ev("document.querySelector('#adv-ruta legend').textContent") != ev("t('Opciones de ruta')"):
            fallos.append(f'{donde}: el grupo de radio no se llama «Opciones de ruta»')
        if capturas:
            pag.screenshot(path=f'{nombre}-2-opciones.png')
        n = len(pedidas)
        pulsar('#adv-ruta .adv-ruta-op:nth-of-type(2)')
        pag.wait_for_function("(n) => document.querySelectorAll('#adv-lista .adv-fila').length === 3 && !document.querySelector('#adv-filtro').hidden", arg=n, timeout=8000)
        pag.wait_for_timeout(400)
        despues = ev(HOJA_511, '#adv-lista .adv-fila')
        if movil and despues['arriba'] < abierta['arriba'] + 100:
            fallos.append(f'{donde}: al elegir, la hoja no vuelve a bajar para ver el mapa ({despues}; abierta {abierta})')
        f = ev(fila_js)
        nombre_filtro = ev("t('Menos transbordos')")
        if len(pedidas) <= n or pedidas[-1].get('criterio') != 'transbordos':
            fallos.append(f'{donde}: elegir «Menos transbordos» no lo pide ({pedidas[n:]})')
        if ev("document.querySelector('#adv-ruta-menu').open"):
            fallos.append(f'{donde}: al elegir con un toque el desplegable no se cierra')
        if not f['filtro'] or f['filtro']['h'] < 44 or nombre_filtro not in f['texto'] or not f['texto'].startswith('✓') \
                or f['nombre'] != ev("(x) => t('Quitar el filtro {x}', { x })", nombre_filtro):
            fallos.append(f'{donde}: falta «✓ {nombre_filtro}» de 44 px con su nombre para el lector ({f})')
        if ev("t('Equilibrada')") in f['etiquetas']:
            fallos.append(f'{donde}: con un filtro, una opción dice «Equilibrada» ({f["etiquetas"]})')
        dentro(f, 'con el filtro')
        if capturas:
            pag.screenshot(path=f'{nombre}-3-filtro.png')
        # Al volver a abrir la app, la elección sigue y se pide con ella
        abrir_viaje()
        f = ev(fila_js)
        if pedidas[-1].get('criterio') != 'transbordos' or not f['filtro']:
            fallos.append(f'{donde}: al volver a abrir la app no se recuerda «Menos transbordos» ({pedidas[-1]}, {f["filtro"]})')
        n = len(pedidas)
        pulsar('#adv-filtro')
        pag.wait_for_function("document.querySelector('#adv-filtro').hidden && document.querySelectorAll('#adv-lista .adv-fila').length === 3", timeout=8000)
        if len(pedidas) <= n or 'criterio' in pedidas[-1] or ev("localStorage.getItem('plataforma.criterioRuta')") is not None:
            fallos.append(f'{donde}: tocar el filtro no lo quita o no vuelve a pedir la mejor ruta ({pedidas[n:]})')
        if ev("document.activeElement === document.querySelector('#adv-ruta-menu summary')") is not True:
            fallos.append(f'{donde}: al quitar el filtro el foco se pierde (debe ir a «Opciones»)')
        # Llegar a las 12:00
        pulsar('#adv-hora-menu summary')
        pulsar('#adv [data-cuando="llegada"]')
        pag.wait_for_selector('#adv-elegir:not([hidden]) .adv-dias button', timeout=3000)
        if ev("document.querySelector('#adv-hora-etq').textContent") != ev("t('Hora de llegada')"):
            fallos.append(f'{donde}: con «Llegar a las…» el campo no dice «Hora de llegada»')
        # #511: la llegada propone dentro de una hora, redondeada al cuarto (el reloj está en la hora del plan); y todo el desplegable a la vista
        hh2, mm2 = divmod(-(-(hh * 60 + mm + 60) // 15) * 15, 60)
        propuesta = ev("document.querySelector('#adv-hora').value")
        if propuesta != f'{hh2 % 24:02d}:{mm2:02d}':
            fallos.append(f'{donde}: «Llegar a las…» no propone dentro de una hora ({propuesta})')
        pag.wait_for_timeout(300)
        hora_abierta = ev(HOJA_511, '#adv-hora-menu .adv-hora-panel button')
        if not hora_abierta['ve'] or not hora_abierta['libre'] or (movil and hora_abierta['arriba'] > 130):
            fallos.append(f'{donde}: con la hora abierta la hoja no sube o «Listo» no se ve entero ({hora_abierta})')
        # #504: antes de las 04:00 la API no busca por llegada: no se pide y se dice que se busque por salida
        n = len(pedidas)
        pag.fill('#adv-hora', '03:30')
        try:
            pag.wait_for_function("(x) => document.querySelector('#adv-nota').textContent === x",
                                  arg=ev("t('Para llegar antes de las {h}, busca por hora de salida.', { h: '04:00' })"), timeout=5000)
        except PlaywrightTimeout:
            fallos.append(f'{donde}: llegar a las 03:30 no dice que se busque por hora de salida («{ev(NOTA_503)}»)')
        if any('llegada' in q for q in pedidas[n:]) or ev("document.querySelectorAll('#adv-lista .adv-fila').length"):
            fallos.append(f'{donde}: llegar a las 03:30 se pide o deja opciones a la vista ({pedidas[n:]})')
        if capturas:
            pag.screenshot(path=f'{nombre}-4b-llegada-temprana.png')
        pag.fill('#adv-hora', '12:00')
        pag.wait_for_function("(x) => document.querySelector('#adv-nota').textContent.includes(x)", arg=ev("t('Llegar antes de las {h}', { h: '12:00' })"), timeout=8000)
        pag.wait_for_timeout(400)
        tras_buscar = ev(HOJA_511, '#adv-hora-menu .adv-hora-panel button')      # al llegar el plan nuevo, el desplegable sigue a la vista
        if not tras_buscar['ve'] or not tras_buscar['libre']:
            fallos.append(f'{donde}: al cambiar la hora con el desplegable abierto, «Listo» deja de verse ({tras_buscar})')
        if capturas:
            pag.screenshot(path=f'{nombre}-4-llegada-menu.png')
        q = pedidas[-1]
        if q.get('llegada') != '12:00' or 'hora' in q or q.get('fecha') != hoy.isoformat():
            fallos.append(f'{donde}: «Llegar a las 12:00» debe pedir `llegada=12:00` de hoy y no `hora` ({q})')
        pulsar('#adv-hora-listo')
        pag.wait_for_timeout(400)
        cerrada = ev(HOJA_511, '#adv-lista .adv-fila')
        if movil and cerrada['arriba'] < hora_abierta['arriba'] + 100:
            fallos.append(f'{donde}: con «Listo» la hoja no vuelve a bajar ({cerrada}; abierta {hora_abierta})')
        f = ev(fila_js)
        if ev("t('Llegada')") not in f['chip'] or '12:00' not in f['chip']:
            fallos.append(f'{donde}: la hora no dice que es de llegada («{f["chip"]}»)')
        dentro(f, 'con la llegada')
        if capturas:
            pag.screenshot(path=f'{nombre}-5-llegada.png')
    except PlaywrightTimeout as e:
        fallos.append(f'{donde}: no se pudo recorrer ({str(e).splitlines()[0]})')
        if capturas:
            pag.screenshot(path=f'{nombre}-error.png')
    ctx.close()
    print(f'{donde}: {len(fallos)} fallos', flush=True)
    return fallos


if __name__ == '__main__':
    sys.exit(main())
