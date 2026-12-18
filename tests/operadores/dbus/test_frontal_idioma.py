"""#400 (orden de la dirección): cambiar de idioma no recarga la página. Antes `cambiarIdioma` hacía `location.reload()`: la app
arrancaba de cero, volvía a mirar la ubicación (en Safari de iOS, a pedir el permiso) y perdía la pestaña, lo abierto y el origen y
destino. Ahora el diccionario cambia en caliente, lo fijo de la página se vuelve a traducir y cada vista repinta lo suyo al recibir
`garaiz:idioma`. Se ejecuta i18n.js (script clásico) en Node con un DOM mínimo, contando recargas y llamadas a la geolocalización."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
const cuenta = { recargas: 0, geo: 0, guardado: [] }, avisos = [];
const texto = (v) => ({ nodeValue: v, parentElement: { closest: () => null } });
const nodos = { pestana: texto(' Líneas '), aviso: texto('Activar ubicación'), propio: texto('Garaiz'), suelto: texto('Cerrar') };
const buscador = { attrs: { placeholder: 'Busca una línea o un destino' }, getAttribute(k) { return this.attrs[k]; }, setAttribute(k, v) { this.attrs[k] = v; } };
const ctx = {
  localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? 'es' : null), setItem: (k, v) => cuenta.guardado.push([k, v]) },
  navigator: { languages: ['es'], geolocation: { getCurrentPosition: () => cuenta.geo++, watchPosition: () => cuenta.geo++ } },
  location: { reload: () => cuenta.recargas++ },
  NodeFilter: { SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2 },
  CustomEvent: class { constructor(tipo, o) { this.type = tipo; this.detail = o?.detail; } },
  dispatchEvent: (e) => avisos.push([e.type, e.detail]),
  document: { documentElement: { dataset: {}, classList: { add() {} } }, body: { querySelectorAll: (s) => (s === '[placeholder]' ? [buscador] : []) },
    createTreeWalker: () => { const lista = Object.values(nodos); let i = -1; return { nextNode: () => (++i < lista.length), get currentNode() { return lista[i]; } }; } },
};
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('') + '\nglobalThis.__i = { t: (k) => t(k), idioma: () => idioma, traducirPagina, cambiarIdioma };', ctx);
const i = ctx.__i, foto = () => ({ idioma: i.idioma(), lang: ctx.document.documentElement.lang, marca: ctx.document.documentElement.dataset.idioma,
  t: i.t('Activar ubicación'), pestana: nodos.pestana.nodeValue, aviso: nodos.aviso.nodeValue, propio: nodos.propio.nodeValue,
  suelto: nodos.suelto.nodeValue, buscador: buscador.attrs.placeholder });
i.traducirPagina();
const r = { es: foto() };
i.cambiarIdioma('eu'); r.eu = foto();
i.cambiarIdioma('en'); r.en = foto();
i.cambiarIdioma('en');                               // el mismo: nada
i.cambiarIdioma('fr');                               // uno que no hay: nada
i.cambiarIdioma('es'); r.vuelta = foto();
Object.assign(r, { cuenta, avisos });
console.log(JSON.stringify(r));
"""

# El botón de ubicación (centrar.js): con la misma forma, sus textos no se rehacían; `repintar` los pone en el idioma nuevo
ARNES_BOTON = r"""
const dir = process.argv[2];
let dicc = {};
globalThis.t = (k) => dicc[k] || k;
const el = (id) => ({ id, hidden: true, classList: { toggle() {} }, ariaLabel: '', texto: { textContent: '' },
  querySelector() { return this.texto; }, addEventListener() {}, focus() {} });
const nodos = {};
const doc = { getElementById: (id) => (nodos[id] ||= el(id)), addEventListener() {}, visibilityState: 'visible' };
const c = await import(dir + '/centrar.js');
const estado = { yo: null, aprox: null, ubicacion: null };
const b = c.crearBotonUbicacion({ estado, tocar() {}, permiso: { estado: () => 'prompt' }, doc, almacen: { getItem: () => null, setItem() {} } });
const antes = nodos['btn-ubicacion'].texto.textContent;
dicc = { 'Activar ubicación': 'Aktibatu kokapena' };
b.pintar();
const sinRepintar = nodos['btn-ubicacion'].texto.textContent;
b.repintar();
console.log(JSON.stringify({ antes, sinRepintar, despues: nodos['btn-ubicacion'].texto.textContent, etiqueta: nodos['btn-ubicacion'].ariaLabel }));
process.exit(0);
"""


# Créditos del mapa (revisor de #403): Leaflet rehace su pie con el texto que se le dio y no pasa por los fijos de i18n.js; se
# imita su control de atribución (cuenta por texto y rehace el contenido en cada cambio) y se cambia de idioma con el aviso
ARNES_CREDITOS = r"""
const dir = process.argv[2];
let dicc = {};
const oyentes = [];
Object.assign(globalThis, {
  t: (k) => dicc[k] || k,
  addEventListener: (tipo, f) => { if (tipo === 'garaiz:idioma') oyentes.push(f); },
  matchMedia: () => ({ matches: true }),
});
Object.defineProperty(globalThis, 'navigator', { value: { userAgent: '', platform: '', maxTouchPoints: 0 }, configurable: true });
const caja = () => ({ classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, style: { setProperty() {} }, attrs: {},
  setAttribute(k, v) { this.attrs[k] = v; }, addEventListener() {} });
globalThis.document = { getElementById: () => caja() };
const contenedor = caja();
const control = { cuentas: {}, getContainer: () => contenedor, setPosition() {},
  _update() { contenedor.innerHTML = Object.keys(this.cuentas).filter((k) => this.cuentas[k]).join(' | '); },
  addAttribution(x) { this.cuentas[x] = (this.cuentas[x] || 0) + 1; this._update(); return this; },
  removeAttribution(x) { if (this.cuentas[x]) { this.cuentas[x]--; this._update(); } return this; } };
const mapa = { attributionControl: control, setView() { return this; }, createPane: () => ({ style: {} }), on() {}, getZoom: () => 14 };
const L = { map: () => mapa, tileLayer: (u, o) => ({ addTo: () => control.addAttribution(o.attribution) }), layerGroup: () => ({ remove() {}, addTo() {} }),
  DomEvent: { on() {}, stop() {} } };
const m = await import(dir + '/mapa.js'), b = await import(dir + '/bici.js');
m.crearMapa(L, new URLSearchParams('fondo=osm'), { abrirVista() {} });
b.crearBici({ estado: {}, L, mapa, verGrupo: () => false, lineaFoco: () => null, abrirTarjeta() {} }).iniciar();
const foto = () => ({ pie: contenedor.innerHTML, etiqueta: contenedor.attrs['aria-label'] });
const r = { es: foto() };
dicc = { 'Datos: Open Data Euskadi · Moveuskadi': 'Datuak: Open Data Euskadi · Moveuskadi', 'Bici: dBizi': 'Bizikleta: dBizi', 'Créditos del mapa': 'Maparen kredituak' };
oyentes.forEach((f) => f());
r.eu = foto();
dicc = { 'Datos: Open Data Euskadi · Moveuskadi': 'Data: Open Data Euskadi · Moveuskadi', 'Bici: dBizi': 'Bike: dBizi', 'Créditos del mapa': 'Map credits' };
oyentes.forEach((f) => f());
r.en = foto();
console.log(JSON.stringify(r));
process.exit(0);
"""

# «Sin resultados» de «¿A dónde vas?» (buscalugar.js): con la lista abierta, el aviso pasa a la lengua nueva
ARNES_BUSCA = r"""
const dir = process.argv[2];
let dicc = {};
const oyentes = [];
Object.assign(globalThis, {
  t: (k, p) => (dicc[k] || k).replace('{n}', p?.n),
  addEventListener: (tipo, f) => { if (tipo === 'garaiz:idioma') oyentes.push(f); },
  fetch: async () => ({ ok: true, json: async () => ({ lugares: [] }) }),
  setTimeout: (f) => { f(); return 0; }, clearTimeout() {},
});
const el = () => ({ hidden: true, innerHTML: '', textContent: '', value: '', id: 'adv-hasta', manejadores: {},
  addEventListener(tipo, f) { this.manejadores[tipo] = f; }, querySelectorAll: () => [] });
const input = el(), lista = el(), recuento = el();
const m = await import(dir + '/buscalugar.js');
m.crearBuscaLugar({ input, lista, recuento, alElegir() {}, cerca: () => null });
input.value = 'zzzz';
input.manejadores.input?.();
await new Promise((ok) => setImmediate(ok));
const r = { es: lista.innerHTML };
dicc = { 'Sin resultados. Prueba con otro nombre.': 'Ez dago emaitzarik. Saiatu beste izen batekin.' };
oyentes.forEach((f) => f());
await new Promise((ok) => setImmediate(ok));
r.eu = lista.innerHTML; r.recuento = recuento.textContent;
console.log(JSON.stringify(r));
process.exit(0);
"""


def ejecutar(test, arnes):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(arnes, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestIdiomaSinRecarga400(unittest.TestCase):
    _s = None

    @property
    def s(self):
        if TestIdiomaSinRecarga400._s is None:
            TestIdiomaSinRecarga400._s = ejecutar(self, ARNES)
        return TestIdiomaSinRecarga400._s

    def test_es_eu_en_sin_recargar_ni_volver_a_pedir_la_ubicacion(self):
        self.assertEqual(self.s['cuenta']['recargas'], 0, 'cambiar de idioma no recarga la página')
        self.assertEqual(self.s['cuenta']['geo'], 0, 'ni vuelve a pedir la ubicación')
        self.assertEqual([k for k, _ in self.s['cuenta']['guardado']], ['plataforma.idioma'] * 3)
        self.assertEqual([v for _, v in self.s['cuenta']['guardado']], ['eu', 'en', 'es'], 'cada idioma elegido se guarda')

    def test_el_diccionario_cambia_en_caliente(self):
        self.assertEqual([self.s[k]['t'] for k in ('es', 'eu', 'en', 'vuelta')], ['Activar ubicación', 'Aktibatu kokapena', 'Turn on location', 'Activar ubicación'])
        self.assertEqual([(self.s[k]['idioma'], self.s[k]['lang'], self.s[k]['marca']) for k in ('eu', 'en')], [('eu', 'eu', 'eu'), ('en', 'en', 'en')])

    def test_lo_fijo_de_la_pagina_se_vuelve_a_traducir(self):
        self.assertEqual([self.s[k]['pestana'] for k in ('es', 'eu', 'en', 'vuelta')], [' Líneas ', ' Lineak ', ' Lines ', ' Líneas '])
        self.assertEqual([self.s[k]['buscador'] for k in ('eu', 'en')], ['Bilatu linea edo helmuga bat', 'Search line or destination'])
        self.assertEqual(self.s['en']['suelto'], 'Close')
        self.assertEqual(self.s['en']['propio'], 'Garaiz', 'lo que no es una clave no se toca')

    def test_avisa_a_cada_vista_para_que_repinte(self):
        self.assertEqual(self.s['avisos'], [['garaiz:idioma', 'eu'], ['garaiz:idioma', 'en'], ['garaiz:idioma', 'es']],
                         'un aviso por cambio; repetir el idioma o uno que no hay no avisa')

    def test_el_boton_de_ubicacion_repinta_sus_textos(self):
        r = ejecutar(self, ARNES_BOTON)
        self.assertEqual((r['antes'], r['sinRepintar']), ('Activar ubicación', 'Activar ubicación'))
        self.assertEqual((r['despues'], r['etiqueta']), ('Aktibatu kokapena', 'Aktibatu kokapena'))

    def test_las_vistas_escuchan_el_cambio(self):
        app = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertIn("globalThis.addEventListener('garaiz:idioma'", app, 'app.js repinta cada vista al cambiar de idioma')
        manejador = app[app.index("globalThis.addEventListener('garaiz:idioma'"):]
        manejador = manejador[:manejador.index('\n});') + 4]
        for llamada in ('pintarChips()', 'seguir.pintar()', 'botonUbicacion.repintar()', 'lineas.repintar()', 'favoritos.pintar({ pedir: false })',
                        "cargarCercanas(false)", 'abrirParadaDe(p); mapa.setView(c, z, { animate: false })'):
            self.assertIn(llamada, manejador)
        self.assertNotIn('pedirUbicacion', manejador)
        self.assertNotIn('tocarUbicacion', manejador)
        for f in ('informacion.js', 'hoja.js', 'bienvenida.js'):
            self.assertIn("addEventListener?.('garaiz:idioma'", (FRONTAL / f).read_text(encoding='utf-8'), f)

    def test_los_creditos_del_mapa_cambian_de_idioma(self):
        r = ejecutar(self, ARNES_CREDITOS)
        self.assertIn('Datos: Open Data Euskadi · Moveuskadi', r['es']['pie'])
        for lengua, datos, bici, etiqueta in (('eu', 'Datuak:', 'Bizikleta: dBizi', 'Maparen kredituak'), ('en', 'Data:', 'Bike: dBizi', 'Map credits')):
            self.assertIn(f'{datos} Open Data Euskadi · Moveuskadi', r[lengua]['pie'], lengua)
            self.assertIn(bici, r[lengua]['pie'], lengua)
            self.assertNotIn('Datos:', r[lengua]['pie'], f'{lengua}: el pie viejo se quita')
            self.assertNotIn('Bici: dBizi', r[lengua]['pie'], lengua)
            self.assertEqual(r[lengua]['etiqueta'], etiqueta, f'{lengua}: la «i» de los créditos se lee en la lengua nueva')
        self.assertEqual(r['en']['pie'].count('dBizi'), 1, 'cada crédito una vez')

    def test_sin_resultados_cambia_de_idioma_con_la_lista_abierta(self):
        r = ejecutar(self, ARNES_BUSCA)
        self.assertIn('Sin resultados. Prueba con otro nombre.', r['es'])
        self.assertIn('Ez dago emaitzarik. Saiatu beste izen batekin.', r['eu'])
        self.assertEqual(r['recuento'], 'Ez dago emaitzarik. Saiatu beste izen batekin.')


if __name__ == '__main__':
    unittest.main()
