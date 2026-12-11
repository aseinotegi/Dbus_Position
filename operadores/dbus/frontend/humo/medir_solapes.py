"""Medición de solapes de paradas en el mapa (PA1 #165 y PA2 #166): cuántas marcas quedan tapadas por otras.

Herramienta MANUAL, no forma parte de la CI. No usa la red: sirve el frontend de una carpeta (`--frontend`, por defecto
el de este árbol) con la API simulada y las paradas de `paradas-donostia.json` (513 paradas a menos de 1,7 km de las
cuatro zonas medidas; copia de `/api/plan/paradas`). Sin vehículos: solo mide paradas contra paradas. Las librerías del
CDN se descargan una vez a `--cache` (la primera vez hace falta red solo para eso).

Uso (venv aparte, como humo.py):
    python operadores/dbus/frontend/humo/medir_solapes.py                       # este árbol, 390 px, modo «Todo», zooms 15 a 18
    python operadores/dbus/frontend/humo/medir_solapes.py --frontend /ruta/a/otro/operadores/dbus/frontend   # p. ej. el main de antes
    ... --ancho 360 --modo dbus --zooms 16-17 --toque-real 12
    python operadores/dbus/frontend/humo/medir_solapes.py --capturar http://servidor:puerto   # solo refresca las paradas (manual, lee producción)

Qué se cuenta (todo por zona y zoom; zonas: Boulevard, Amara, Gros y Antiguo de Donostia):
  - marca: cada icono de parada visible (una parada suelta o una pila); las de debajo de la cabecera, la hoja o los
    controles no cuentan. Una pila es UNA marca que representa a varias paradas.
  - «tapada»: la parte del disco de la marca (hasta 29 puntos de muestra por disco; se descartan los que quedan bajo la
    cabecera, una hoja o un control) que no recibiría el toque.
  - DOM (simulación): el elemento de más arriba en cada punto no es la marca (`elementFromPoint`).
  - Toque efectivo (simulación): con la regla de la app (gana la marca más cercana a 22 px o menos), sobre los mismos puntos.
  - Toque real (`--toque-real N`): `touchscreen.tap` en 3 puntos del disco de N marcas por vista (las N repartidas por la
    vista, siempre las mismas); acierta si lo que se abre es esa parada o, en una pila, solo paradas de esa pila.
    Es una muestra, no el total.
  - Por combinaciones marca×zoom: cada marca cuenta una vez por cada zoom en que sale (como en PA1).
  - Por paradas distintas: cada parada cuenta una sola vez; está tapada si lo está en alguno de los zooms medidos
    (una parada dentro de una pila hereda la tapada de su pila).
"""
import argparse
import functools
import http.server
import json
import mimetypes
import re
import sys
import tempfile
import threading
from pathlib import Path

import humo

AQUI = Path(__file__).resolve().parent
PARADAS = AQUI / 'paradas-donostia.json'
ZONAS = {'Boulevard': (43.3224, -1.9835), 'Amara': (43.3105, -1.9795), 'Gros': (43.3250, -1.9725), 'Antiguo': (43.3070, -2.0100)}

JS_MARCAS = """() => {
  const mapa = document.querySelector('#mapa').getBoundingClientRect();
  const cromo = '.cabecera,.barra-pestanas,.hoja-buses,#hoja-parada,.controles-abajo,.chip-lineas,.leaflet-control,.aviso-zoom,.pildora-bus';
  const clave = (m) => `${m.options.title}|${m.getLatLng().lat.toFixed(6)}|${m.getLatLng().lng.toFixed(6)}`;
  const todos = [...document.querySelectorAll('.icono-parada.leaflet-marker-icon')].map((ic) => {
    const r = ic.getBoundingClientRect(), ip = [...ic.querySelectorAll('.ip')].pop().getBoundingClientRect();    // la de delante
    const capa = window.__mapa._targets[ic._leaflet_id];
    const hijas = capa?.getAllChildMarkers ? capa.getAllChildMarkers() : capa ? [capa] : [];
    return { ic, cx: r.x + r.width / 2, cy: r.y + r.height / 2, R: ip.width / 2, pila: !!capa?.getAllChildMarkers,
             paradas: hijas.map(clave), titulos: hijas.map((m) => m.options.title) }; })
    .filter((p) => p.cx > mapa.x && p.cx < mapa.right && p.cy > mapa.y && p.cy < mapa.bottom && !document.elementFromPoint(p.cx, p.cy)?.closest(cromo));
  return todos.map((p) => {
    let n = 0, dom = 0, efectivo = 0;
    for (let dx = -p.R; dx <= p.R; dx += p.R / 3) for (let dy = -p.R; dy <= p.R; dy += p.R / 3) {
      if (dx * dx + dy * dy > p.R * p.R) continue;
      const x = p.cx + dx, y = p.cy + dy, hit = document.elementFromPoint(x, y);
      if (hit?.closest(cromo)) continue;           // bajo un control o una hoja: no es un solape entre paradas
      n++;
      if (hit && p.ic.contains(hit)) dom++;
      if (hit?.closest('.icono-parada')) {
        let mejor = null, dm = Infinity;
        for (const q of todos) { const d = Math.hypot(q.cx - x, q.cy - y); if (d <= 22 && d < dm) { dm = d; mejor = q; } }
        if (mejor === p) efectivo++;
      }
    }
    return { cx: p.cx, cy: p.cy, R: p.R, pila: p.pila, paradas: p.paradas, titulos: p.titulos, dom: dom / Math.max(n, 1), efectivo: efectivo / Math.max(n, 1) };
  });
}"""


def servidor(carpeta):
    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Silencioso, directory=str(carpeta)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def capturar(url):
    import urllib.request
    with urllib.request.urlopen(url.rstrip('/') + '/api/plan/paradas', timeout=30) as r:
        d = json.load(r)
    sys.exit(f'Descargadas {len(d["paradas"])} paradas. Filtra a las cuatro zonas (a menos de 1,7 km) y guárdalas en {PARADAS} a mano:\n'
             'la copia versionada es solo de esas zonas, para que la medición siempre use las mismas paradas.')


def tapada(x, clave):
    return 1 - x[clave]


class Acumulado:
    """Paradas tapadas de una vista: por marcas (combinaciones marca×zoom) y por paradas distintas (peor zoom)."""
    def __init__(self):
        self.marcas = {k: [0, 0, 0] for k in ('dom', 'efectivo')}      # [marcas, >=50 %, >25 %]
        self.paradas = {k: {} for k in ('dom', 'efectivo')}            # clave de parada -> mayor tapada vista
        self.pilas = 0
        self.real = [0, 0, 0]                                          # marcas muestreadas, tapadas >=50 %, tapadas >25 %

    def suma(self, marcas):
        for m in marcas:
            self.pilas += m['pila']
            for k in ('dom', 'efectivo'):
                t = tapada(m, k)
                c = self.marcas[k]
                c[0] += 1
                c[1] += t >= .5
                c[2] += t > .25
                for p in set(m['paradas']):
                    self.paradas[k][p] = max(self.paradas[k].get(p, 0), t)

    def informe(self):
        pc = lambda a, b: f'{100 * a / max(b, 1):.1f} %'
        filas = []
        for k, nombre in (('dom', 'DOM (simulación)'), ('efectivo', 'toque efectivo (simulación)')):
            n, a, b = self.marcas[k]
            ps = self.paradas[k]
            filas.append(f'  {nombre}: marcas×zoom {n} ({self.pilas} son pilas): tapadas ≥50 % {pc(a, n)}, >25 % {pc(b, n)} | '
                         f'paradas distintas {len(ps)}: tapadas ≥50 % en algún zoom {pc(sum(v >= .5 for v in ps.values()), len(ps))}, '
                         f'>25 % {pc(sum(v > .25 for v in ps.values()), len(ps))}')
        if self.real[0]:
            n, a, b = self.real
            filas.append(f'  toque real (muestra de {n} marcas×zoom): tapadas ≥50 % {pc(a, n)}, >25 % {pc(b, n)}')
        return '\n'.join(filas)


def abrir_pagina(p, base, a, cache, paradas, pedidos):
    nav = p.chromium.launch()
    ctx = nav.new_context(viewport={'width': a.ancho, 'height': 800}, is_mobile=True, has_touch=True, locale='es-ES')
    pag = ctx.new_page()
    ficha = humo.SALIDAS['/api/plan/parada']
    salidas = {**humo.SALIDAS, '/api/plan/paradas': {'paradas': paradas}, '/api/datos': {**humo.SALIDAS['/api/datos'], 'vehiculos': []},
               '/api/plan/vehiculos': {'vehiculos': []}}

    def api(route):
        url = route.request.url
        ruta = re.sub(r'^https?://[^/]+', '', url).split('?')[0]
        if ruta in ('/api/plan/parada', '/api/parada'):
            pedidos.append(re.search(r'id=([^&]*)', url).group(1).replace('%3A', ':'))
            cuerpo = ficha if ruta == '/api/plan/parada' else salidas['/api/parada']
        else:
            cuerpo = salidas.get(ruta, {})
        route.fulfill(status=200, content_type='application/json', body=json.dumps(cuerpo))
    pag.route(humo.CDN, lambda r: r.fulfill(body=humo.desde_cache(cache, r.request.url), headers={'access-control-allow-origin': '*'},
                                             content_type=mimetypes.guess_type(r.request.url.split('?')[0])[0] or 'application/octet-stream'))
    pag.route(re.compile(r'/api/'), api)
    pag.route(lambda u: not (u.startswith(base) or humo.CDN.match(u)), lambda r: r.abort())
    pag.add_init_script("(() => { let _L; Object.defineProperty(window, 'L', { configurable: true, get() { return _L; }, "
                        "set(v) { _L = v; v.Map.addInitHook(function () { window.__mapa = this; }); } }); })();")
    pag.add_init_script("localStorage.setItem('plataforma.idioma', 'es')")
    pag.goto(f'{base}/index.html', wait_until='load')
    pag.wait_for_function('window.__mapa', timeout=15000)
    if a.modo == 'todo':
        pag.click('#bienvenida-todo')
    else:
        pag.locator('.opcion[data-grupo=dbus]').tap()
        pag.locator('#bienvenida-ver').tap()
    pag.wait_for_timeout(2000)
    return nav, pag


def tocar_real(pag, marca, pedidos, nombres, centro, z):
    """3 toques en el disco (centro y dos puntos a 0,7 R); devuelve cuántos aciertan."""
    R = marca['R']
    aciertos = 0
    for dx, dy in ((0, 0), (.7 * R, 0), (-.7 * R, 0)):
        pag.evaluate(f"document.querySelector('#hoja-parada').hidden = true; __mapa.closePopup(); __mapa.setView([{centro[0]},{centro[1]}],{z},{{animate:false}}); 0")
        pag.wait_for_timeout(500)
        pedidos.clear()
        pag.touchscreen.tap(marca['cx'] + dx, marca['cy'] + dy)
        pag.wait_for_timeout(450)
        abiertos = {nombres.get(i) for i in pedidos}
        aciertos += bool(abiertos) and abiertos <= set(marca['titulos'])
    return aciertos


def main(argv=None):
    from playwright.sync_api import sync_playwright
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--frontend', default=str(AQUI.parent), help='carpeta del frontend que se mide (por defecto, la de este árbol)')
    ap.add_argument('--ancho', type=int, default=390)
    ap.add_argument('--modo', choices=['todo', 'dbus'], default='todo')
    ap.add_argument('--zooms', default='15-18')
    ap.add_argument('--toque-real', type=int, default=0, metavar='N', help='además, toques reales en N marcas por vista')
    ap.add_argument('--cache', default=str(Path(tempfile.gettempdir()) / 'humo-cdn'))
    ap.add_argument('--capturar', metavar='URL', help='descarga /api/plan/paradas de un servidor (manual) y termina')
    a = ap.parse_args(argv)
    if a.capturar:
        capturar(a.capturar)
    z0, z1 = (int(x) for x in a.zooms.split('-'))
    datos = json.loads(PARADAS.read_text(encoding='utf-8'))['paradas']
    nombres = {p[0]: p[1] for p in datos}
    nombres.update({p[0].split(':', 1)[1]: p[1] for p in datos if p[0].startswith('dbus:')})      # /api/parada?id=135 (Dbus, sin prefijo)
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    srv = servidor(a.frontend)
    base = f'http://127.0.0.1:{srv.server_port}'
    pedidos = []
    total = Acumulado()
    with sync_playwright() as p:
        nav, pag = abrir_pagina(p, base, a, cache, datos, pedidos)
        for z in range(z0, z1 + 1):
            vista = Acumulado()
            for nombre, centro in ZONAS.items():
                pag.evaluate(f"__mapa.setView([{centro[0]},{centro[1]}],{z},{{animate:false}}); 0")
                pag.wait_for_timeout(1500)
                marcas = pag.evaluate(JS_MARCAS)
                for acc in (vista, total):
                    acc.suma(marcas)
                if a.toque_real:
                    muestra = sorted(marcas, key=lambda m: (round(m['cy'] / 40), m['cx']))
                    paso = max(1, len(muestra) // a.toque_real)
                    for m in muestra[::paso][:a.toque_real]:
                        ok = tocar_real(pag, m, pedidos, nombres, centro, z)
                        for acc in (vista, total):
                            acc.real[0] += 1
                            acc.real[1] += (3 - ok) / 3 >= .5
                            acc.real[2] += (3 - ok) / 3 > .25
                    pag.evaluate("document.querySelector('#hoja-parada').hidden = true; __mapa.closePopup(); 0")     # la hoja abierta tapa lo que se mide después
            print(f'zoom {z}, {a.ancho} px, modo {a.modo}:\n{vista.informe()}', flush=True)
        nav.close()
    print(f'TOTAL zooms {z0}-{z1}, {a.ancho} px, modo {a.modo}:\n{total.informe()}')
    srv.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
