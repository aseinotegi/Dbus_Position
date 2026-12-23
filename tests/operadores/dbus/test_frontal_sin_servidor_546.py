"""#546 (decisión del director, 23/12): si el servidor no responde (la Raspberry caída, sin red hasta ella, un 5xx o un 52x de
Cloudflare), quien ya abrió la app ve una pantalla propia de Garaiz con «Reintentar», en las tres lenguas, y no la del navegador ni la de
Cloudflare. El service worker solo actúa en ese fallo: no guarda la app ni los datos, y una versión nueva se ve al momento.
"""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# sw.js de verdad en un contexto de service worker falso (self, caches, clients y fetch); Request y Response, los de Node
GUION = r"""
import fs from 'node:fs';
import vm from 'node:vm';
const dir = process.argv[2];
const oyentes = {}, almacen = new Map(), pedidas = [];
let red = async () => new Response('app v1', { status: 200, headers: { 'Content-Type': 'text/html' } });
const caches = {
  async open(n) { if (!almacen.has(n)) almacen.set(n, new Map()); const m = almacen.get(n);
    return { async add(req) { pedidas.push({ url: req.url, cache: req.cache }); m.set(req.url, new Response(fs.readFileSync(dir + '/sin-servidor.html'), { headers: { 'Content-Type': 'text/html' } })); } }; },
  async keys() { return [...almacen.keys()]; },
  async delete(n) { return almacen.delete(n); },
  async match(url, { cacheName } = {}) { const r = almacen.get(cacheName)?.get(url); return r ? r.clone() : undefined; },
};
let saltado = false, reclamado = false, precarga = false;
const self = { addEventListener: (t, f) => { oyentes[t] = f; }, skipWaiting: async () => { saltado = true; },
  registration: { scope: 'https://gipuzkoa.garaiz.eus/', navigationPreload: { enable: async () => { precarga = true; } } },
  clients: { claim: async () => { reclamado = true; } } };
const ctx = vm.createContext({ self, caches, fetch: (r) => { pedidas.push({ url: r.url ?? String(r) }); return red(r); }, Request, Response, URL, console });
vm.runInContext(fs.readFileSync(dir + '/sw.js', 'utf8'), ctx);
const esperarEn = async (t, extra = {}) => { let p = null; const e = { waitUntil: (x) => { p = x; }, respondWith: (x) => { p = x; e.respondido = true; }, ...extra }; oyentes[t](e); return { e, r: await p }; };
const out = {};
almacen.set('sin-servidor-viejo', new Map());
await esperarEn('install');
out.instalado = { cachesTrasInstalar: [...almacen.keys()], guardado: [...[...almacen.values()].at(-1).keys()], pedidas: pedidas.splice(0), saltado };
await esperarEn('activate');
out.activado = { caches: [...almacen.keys()], reclamado, precarga };
// Request de Node no deja crear navegaciones: se marca el modo antes de que el oyente lo lea
const navegacion = async (url, modo = 'navigate', preload) => {
  const req = new Request(url ?? 'https://gipuzkoa.garaiz.eus/');
  Object.defineProperty(req, 'mode', { value: modo });
  let p = null, respondido = false;
  oyentes.fetch({ request: req, preloadResponse: Promise.resolve(preload), respondWith: (x) => { p = x; respondido = true; }, waitUntil() {} });
  const r = await p;
  return { respondido, estado: r?.status ?? null, texto: r ? (await r.text()).slice(0, 4000) : null, tipo: r?.type ?? null };
};
const conEstado = (n, cuerpo = 'error del origen') => async () => new Response(cuerpo, { status: n });
out.v1 = await navegacion();
red = async () => new Response('app v2', { status: 200 });
out.v2 = await navegacion();
out.pedidasNavegando = pedidas.splice(0).length;
for (const n of [500, 502, 503, 521, 522, 404]) { red = conEstado(n); out['e' + n] = await navegacion(); }
red = async () => { throw new TypeError('Failed to fetch'); };
out.sinRed = await navegacion();
red = async () => new Response('no debería pedirse', { status: 200 });
out.conPrecarga = await navegacion(undefined, 'navigate', new Response('precargada', { status: 200 }));
out.precargaCaida = await navegacion(undefined, 'navigate', new Response('caida', { status: 502 }));
out.script = await navegacion('https://gipuzkoa.garaiz.eus/app.js', 'cors');
out.api = await navegacion('https://gipuzkoa.garaiz.eus/api/plan/parada?id=1', 'cors');
out.version = /const VERSION = '([^']+)'/.exec(fs.readFileSync(dir + '/sw.js', 'utf8'))?.[1];
console.log(JSON.stringify(out));
"""


def ejecutar():
    node = shutil.which('node')
    if node is None:
        raise AssertionError('hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'guion.mjs'
        f.write_text(GUION, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestSinServidor546(unittest.TestCase):
    _r = None

    @property
    def r(self):
        if TestSinServidor546._r is None:
            TestSinServidor546._r = ejecutar()
        return TestSinServidor546._r

    def test_con_el_servidor_caido_sale_la_pantalla_propia(self):
        for n in (500, 502, 503, 521, 522):
            x = self.r[f'e{n}']
            self.assertEqual(x['estado'], 503, f'{n}: la pantalla propia')
            self.assertIn('El servidor no está disponible ahora mismo', x['texto'], n)
            self.assertIn('id="reintentar"', x['texto'])
        self.assertIn('El servidor no está disponible ahora mismo', self.r['sinRed']['texto'], 'sin red hasta el servidor, también')
        self.assertEqual(self.r['e404']['estado'], 404, 'un 404 no es el servidor caído: tal cual')
        self.assertIn('El servidor no está disponible', self.r['precargaCaida']['texto'], 'también con la precarga de la navegación')

    def test_no_guarda_la_app_ni_los_datos_y_una_version_nueva_se_ve_al_momento(self):
        i = self.r['instalado']
        self.assertEqual(len(i['guardado']), 1, 'en la caché, solo la pantalla propia')
        self.assertTrue(i['guardado'][0].endswith('/sin-servidor.html'))
        self.assertEqual(i['pedidas'][0]['cache'], 'reload', 'la pantalla, recién pedida al instalar')
        self.assertTrue(i['saltado'])
        self.assertEqual(len(self.r['activado']['caches']), 1, 'lo de versiones anteriores, fuera')
        self.assertTrue(self.r['activado']['reclamado'])
        self.assertEqual(self.r['v1']['texto'], 'app v1')
        self.assertEqual(self.r['v2']['texto'], 'app v2', 'la versión nueva, a la primera: siempre a la red')
        self.assertEqual(self.r['pedidasNavegando'], 2)
        self.assertEqual(self.r['conPrecarga']['texto'], 'precargada')
        self.assertFalse(self.r['script']['respondido'], 'los ficheros de la app no pasan por él')
        self.assertFalse(self.r['api']['respondido'], 'ni los datos')
        huella = hashlib.sha256((FRONTAL / 'sin-servidor.html').read_bytes()).hexdigest()[:12]
        self.assertEqual(self.r['version'], f'sin-servidor-{huella}', 'si la pantalla cambia, VERSION cambia y se instala la nueva')

    def test_la_pantalla_en_tres_lenguas_accesible_y_solo_registrado_en_un_origen_de_verdad(self):
        pagina = FRONTAL / 'sin-servidor.html'
        self.assertTrue(pagina.is_file(), 'la pantalla propia, en el frontal')
        html = pagina.read_text(encoding='utf-8')
        bloque = html[html.index('const TEXTOS = {'):html.index('};', html.index('const TEXTOS = {'))]
        lenguas = re.findall(r'^    (es|eu|en): \{\n((?:      \w+: .*\n)+)    \},', bloque, re.M)
        self.assertEqual([x[0] for x in lenguas], ['es', 'eu', 'en'])
        claves = [re.findall(r'^      (\w+): ', x[1], re.M) for x in lenguas]
        self.assertTrue(all(c == claves[0] for c in claves), 'las mismas claves, cada una en su línea')
        for _, cuerpo in lenguas:
            for texto in re.findall(r": '(.*)',$", cuerpo, re.M):
                self.assertNotIn(':', texto, 'sin dos puntos (#444)')
        self.assertRegex(html, r'<svg[^>]*aria-hidden="true"', 'la G, solo adorno')
        self.assertRegex(html, r'button \{[^}]*min-height: (4[4-9]|[5-9]\d)px', 'botón de 44 px o más')
        self.assertNotRegex(html, r'<(link|script)[^>]+(src|href)=', 'todo dentro: cuando se enseña, no se puede pedir nada más')
        app = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertRegex(app, r"isSecureContext && !/\^\(localhost\|127.*\.test\(location\.hostname\)\) globalThis\.navigator\?\.serviceWorker\?\.register\('sw\.js'\)",
                         'solo en un origen seguro que no sea localhost (humo, desarrollo, Capacitor)')


if __name__ == '__main__':
    unittest.main()
