"""#316 (Premios Open Data Euskadi, parte C de #305): «Cómo de bien acertamos» en Información. La cifra vigente del evaluador
(docs/modelos/experimentos/precision-publica.json, copiado byte a byte junto al frontal porque docs/ no se sirve): las cifras
principales, qué significa cada una, la definición, el método, el contexto, la tabla por antelación, el periodo, la fecha, los
recuentos y el documento que lo respalda, en es, eu y en. Sin datos válidos la sección queda oculta (nunca una cifra que no esté
medida). ?info=precision abre Información en ella. Las pruebas de formato fijan sus propios valores: no dependen de la medición."""

import copy
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
FRONTAL = RAIZ / 'operadores' / 'dbus' / 'frontend'
ORIGINAL = RAIZ / 'docs' / 'modelos' / 'experimentos' / 'precision-publica.json'
COPIA = FRONTAL / 'precision-publica.json'


def fixture():
    """El esquema real con valores fijados aquí (los de la medición cambian)."""
    d = copy.deepcopy(json.loads(ORIGINAL.read_text(encoding='utf-8')))
    valores = {'error_mediano_s': (49.5, 's'), 'error_p90_s': (165.0, 's'), 'dentro_1min_pc': (57.3, '%'), 'dentro_2min_pc': (82.0, '%')}
    for c in d['cifras']:
        if c['id'] in valores:
            c['valor'], c['unidad'] = valores[c['id']]
    d['fecha_medicion'], d['previsiones_aprox'], d['llegadas_aprox'] = '2026-12-18', 2000000, 300000
    d['por_antelacion'][0].update({'desde_min': 0, 'hasta_min': 3, 'dentro_1min_pc': 83.4, 'dentro_2min_pc': 97.3, 'error_mediano_s': 27.5})
    d['eu_revision_humana_pendiente'] = True
    return d


PURAS = r"""
const dir = process.argv[2], fx = JSON.parse(process.argv[3]), real = JSON.parse(process.argv[4]);
globalThis.t = (k) => k;
const m = await import(dir + '/informacion.js');
const r = { valida: !!m.validarPrecision(fx), real: !!m.validarPrecision(real), url: m.PRECISION_URL };
const roto = (f) => { const d = structuredClone(fx); f(d); return !!m.validarPrecision(d); };
r.rotos = {
  version: roto((d) => { d.version = 2; }), sinPrincipal: roto((d) => { d.cifras = d.cifras.filter((c) => c.id !== 'error_p90_s'); }),
  valorTexto: roto((d) => { d.cifras[0].valor = 'mucho'; }), unidadRara: roto((d) => { d.cifras[0].unidad = 'km'; }),
  sinEuskera: roto((d) => { delete d.cifras[0].etiqueta.eu; }), metodoVacio: roto((d) => { d.textos.metodo.es = ' '; }),
  sinContexto: roto((d) => { delete d.textos.contexto; }), fechaMala: roto((d) => { d.fecha_medicion = 'ayer'; }),
  llegadasCero: roto((d) => { d.llegadas_aprox = 0; }), previsionesDecimal: roto((d) => { d.previsiones_aprox = 1.5; }),
  sinPeriodo: roto((d) => { delete d.periodo; }), fuenteFuera: roto((d) => { d.fuente.url = 'https://ejemplo.com/a.md'; }),
  fuenteJs: roto((d) => { d.fuente.url = 'javascript:alert(1)'; }), fuenteSubida: roto((d) => { d.fuente.url += '/../../x'; }),
  nada: !!m.validarPrecision(null),
};
const tablaRota = structuredClone(fx); tablaRota.por_antelacion[2].dentro_1min_pc = null;
r.tablaRota = m.validarPrecision(tablaRota)?.por_antelacion.length;
r.formato = Object.fromEntries(['es', 'eu', 'en'].map((l) => { const f = m.formatoPrecision(l);
  return [l, { s165: f.seg(165), s49: f.seg(49.5), s180: f.seg(180), s59: f.seg(59.4), pc: f.pc(57.3), pc82: f.pc(82), num: f.num(2000000), fecha: f.fecha('2026-12-18'), fechas: ['2025-03-01', '2030-01-11', '2027-05-21', '2020-06-05'].map(f.fecha) }]; }));
r.textos = Object.fromEntries(['es', 'eu', 'en'].map((l) => [l, m.textosPrecision(m.validarPrecision(fx), l)]));
console.log(JSON.stringify(r));
"""

DOM = r"""
const dir = process.argv[2], fx = JSON.parse(process.argv[3]), modo = process.argv[5], lengua = process.argv[6] || 'eu';
globalThis.t = (k) => k;
globalThis.idioma = lengua;
globalThis.IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };
globalThis.traducirPagina = () => {};
globalThis.cambiarIdioma = () => {};
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.location = { search: modo === 'enlace' || modo === 'enlace-sin-datos' ? '?info=precision' : '' };
const el = (tag) => ({ tag, hijos: [], attrs: {}, textContent: '', className: '',
  append(...h) { this.hijos.push(...h); }, replaceChildren(...h) { this.hijos = h; }, setAttribute(k, v) { this.attrs[k] = v; },
  get firstElementChild() { return this.hijos[0]; } });
const texto = (n) => (typeof n === 'string' ? n : n.textContent + n.hijos.map(texto).join(''));
const nodo = (id) => ({ id, hidden: ['info-precision', 'vista-info', 'precision-tabla', 'precision-eu'].includes(id), textContent: '', href: '#',
  hijos: [], dataset: {}, onclick: null, foco: 0, setAttribute() {}, addEventListener() {}, querySelector: () => null, scrollIntoView() {},
  focus() { this.foco++; }, replaceChildren(...h) { this.hijos = h; }, contains: () => false });
const nodos = {}, ranuras = {};
const de = (id) => (nodos[id] ||= nodo(id));
const cabecera = el('tr'); cabecera.append(Object.assign(el('th'), { textContent: 'Si faltan' }));
const cuerpoTabla = el('tbody');
de('precision-tabla').querySelector = (s) => (s === 'thead tr' ? cabecera : s === 'tbody' ? cuerpoTabla : null);
de('info-precision').querySelectorAll = (sel) => { const k = sel.match(/data-precision="(\w+)"/)[1]; return (ranuras[k] ||= [nodo(k), nodo(k), nodo(k)]); };
globalThis.document = { querySelector: (s) => de(s.replace('#', '')), querySelectorAll: () => [], addEventListener() {},
  documentElement: { classList: { contains: () => false, toggle: () => false } }, createElement: el };
let pedido = null, observado = null, antesDeAbrir = 'sin observador';
globalThis.fetch = async (u) => { pedido = String(u); if (modo === 'enlace-sin-datos' || modo === 'fallo') throw new Error('sin red');
  return { ok: true, json: async () => (modo === 'invalido' ? { ...fx, llegadas_aprox: 0 } : fx) }; };
if (modo === 'perezoso') globalThis.MutationObserver = class { constructor(fn) { this.fn = fn; } observe() { observado = this; } disconnect() {} };
const vistas = [];
const m = await import(dir + '/informacion.js');
m.iniciarInformacion({ abrirVista: (v) => { vistas.push(v); de('vista-info').hidden = v !== 'info'; } });
if (modo === 'perezoso') {
  await new Promise((ok) => setTimeout(ok, 20));
  antesDeAbrir = pedido;
  de('vista-info').hidden = false;                   // se abre Información
  observado.fn();
}
await new Promise((ok) => setTimeout(ok, 20));
const s = nodos['info-precision'];
console.log(JSON.stringify({ antesDeAbrir, pedido, oculta: s.hidden, vistas, foco: nodos['info-precision-titulo']?.foco || 0,
  cifras: s.hidden ? [] : nodos['precision-cifras'].hijos.map((li) => li.hijos.map(texto)),
  significado: s.hidden ? [] : nodos['precision-significado'].hijos.map(texto),
  cabecera: cabecera.hijos.map(texto), filas: cuerpoTabla.hijos.map((tr) => tr.hijos.map(texto)), tablaOculta: nodos['precision-tabla']?.hidden,
  euOculto: nodos['precision-eu']?.hidden, ranuras: Object.fromEntries(Object.entries(ranuras).map(([k, v]) => [k, v.map((x) => x.textContent)])),
  fuente: nodos['precision-fuente']?.href }));
"""


def nodo(test, guion, *args):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(guion, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL), json.dumps(fixture()), ORIGINAL.read_text(encoding='utf-8'), *args],
                           capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestPrecisionPublica316(unittest.TestCase):
    _puras = None

    @property
    def puras(self):
        if TestPrecisionPublica316._puras is None:
            TestPrecisionPublica316._puras = nodo(self, PURAS)
        return TestPrecisionPublica316._puras

    def test_la_copia_del_frontal_es_identica_a_la_del_evaluador(self):
        self.assertTrue(COPIA.exists(), 'docs/ no se sirve: el frontal lleva su copia')
        self.assertEqual(COPIA.read_bytes(), ORIGINAL.read_bytes(),
                         'precision-publica.json del frontal y el de docs/modelos/experimentos/ deben ser idénticos byte a byte')
        self.assertEqual(self.puras['url'], COPIA.name)
        self.assertTrue(self.puras['real'], 'la cifra vigente del evaluador pasa la validación: si no, la sección no se vería')

    def test_la_seccion_esta_en_informacion_en_tres_lenguas_y_empieza_oculta(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        info = html[html.index('id="vista-info"'):html.index('id="vista-lineas"')]
        m = re.search(r'<div class="info-precision" id="info-precision" hidden>([\s\S]*?)\n      </div>', info)
        self.assertIsNotNone(m, 'la sección va dentro de Información y empieza oculta')
        s = m.group(1)
        self.assertIn('id="info-precision-titulo" tabindex="-1"', s)
        for frase in ('Cómo de bien acertamos', 'Zenbat asmatzen dugun', 'How accurate we are', 'Qué significa cada cifra',
                      'Zer esan nahi du zifra bakoitzak', 'What each figure means', 'Método:', 'Metodoa:', 'Method:',
                      'Según cuánto falta', 'Falta denaren arabera', 'By time left',
                      'El método y las cifras, en el repositorio', 'Metodoa eta zifrak, biltegian', 'Method and figures, in the repository'):
            self.assertIn(frase, s)
        for k in ('periodo', 'fecha', 'previsiones', 'llegadas'):
            self.assertEqual(s.count(f'data-precision="{k}"'), 3, f'cada lengua dice la frase entera con su {k}')
        self.assertIn('<table class="precision-tabla" id="precision-tabla" hidden>', s)
        self.assertIn('<p class="precision-eu" id="precision-eu" lang="eu" hidden>', s)
        self.assertLess(info.index('id="info-precision"'), info.index('id="info-datos"'))
        self.assertNotRegex(s, r'\d+[.,]\d', 'en el HTML no hay ninguna cifra: solo las que llegan medidas')

    def test_valida_solo_datos_completos_y_fuentes_del_repositorio(self):
        self.assertTrue(self.puras['valida'])
        self.assertEqual({k: v for k, v in self.puras['rotos'].items() if v}, {}, 'cada dato roto deja la sección oculta')
        self.assertEqual(self.puras['tablaRota'], 0, 'una tabla por antelación rota no se enseña; lo demás, sí')

    def test_formato_de_segundos_porcentajes_numeros_y_fecha_en_cada_lengua(self):
        f = self.puras['formato']
        for l in ('es', 'eu', 'en'):
            self.assertEqual((f[l]['s165'], f[l]['s49'], f[l]['s180'], f[l]['s59']),
                             ('2 min 45 s', '50 s', '3 min', '59 s'))
        self.assertEqual((f['es']['pc'], f['eu']['pc'], f['en']['pc'], f['es']['pc82']), ('57,3 %', '% 57,3', '57.3%', '82 %'))
        self.assertEqual((f['es']['num'], f['eu']['num'], f['en']['num']), ('2.000.000', '2.000.000', '2,000,000'))
        self.assertEqual(f['es']['fecha'], '18 de diciembre de 2026')
        self.assertEqual(f['en']['fecha'], 'December 18, 2026')
        self.assertEqual(f['eu']['fecha'], '2026ko abenduaren 18a', 'a mano: Chromium no trae Intl para el euskera')
        # -eko tras bat, bost y hamar (2025eko, 2030eko, 2021eko); el día 11 (hamaika) ya acaba en «a»
        self.assertEqual(f['eu']['fechas'], ['2025eko martxoaren 1a', '2030eko urtarrilaren 11', '2027ko maiatzaren 21a', '2020ko ekainaren 5a'])

    def test_la_tabla_no_mueve_de_lado_la_vista(self):
        """Probador de #404: a 360 px en euskera con Texto grande la tabla medía 349 px en 316 y desplazaba toda Información. Las
        cabeceras parten línea y, de respaldo, la tabla va en su caja con desplazamiento propio. El humo lo mide en el navegador
        (`comprobar_precision_ancho`, es/eu/en a 360 y 390, con y sin Texto grande)."""
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<div class="precision-tabla-caja">\n        <table class="precision-tabla"', html, 'la tabla va dentro de su caja')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.precision-tabla-caja \{[^}]*overflow-x: auto', 'si aún no cabe, se desplaza la caja, no la vista')
        self.assertRegex(css, r'\.precision-tabla thead th \{[^}]*overflow-wrap: anywhere', 'las cabeceras largas parten línea')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_precision_ancho(nav, base, cache, a.lengua', humo, 'el humo mide la tabla en cada lengua')

    def test_el_desplegable_de_las_cifras_se_toca_con_el_dedo(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('.precision-significado summary {', css, 'el desplegable «Qué significa cada cifra» tiene su regla')
        regla = css[css.index('.precision-significado summary {'):]
        regla = regla[:regla.index('}')]
        self.assertIn('min-height: 44px', regla, '«Qué significa cada cifra»: 44 px de alto como mínimo, también con Texto grande')

    def test_textos_en_cada_lengua(self):
        x = self.puras['textos']
        d = fixture()
        self.assertEqual([c['id'] for c in x['es']['principales']], ['dentro_1min_pc', 'dentro_2min_pc', 'error_mediano_s', 'error_p90_s'])
        self.assertEqual(x['es']['principales'][3]['valor'], '2 min 45 s')
        self.assertEqual(len(x['es']['todas']), len(d['cifras']), '«Qué significa cada cifra» las explica todas')
        self.assertEqual(x['eu']['columnas'][0], next(c for c in d['cifras'] if c['id'] == 'dentro_1min_pc')['etiqueta']['eu'])
        self.assertEqual(x['es']['filas'][0], ['0–3 min', '83,4 %', '97,3 %', '28 s'])
        self.assertEqual(len(x['es']['filas']), len(d['por_antelacion']))
        for l in ('es', 'eu', 'en'):
            self.assertEqual((x[l]['contexto'], x[l]['periodo']), (d['textos']['contexto'][l], d['periodo'][l]))
        self.assertEqual(x['es']['fuente'], d['fuente']['url'])
        self.assertEqual((x['es']['euPendiente'], x['eu']['euPendiente'], x['en']['euPendiente']), (False, True, False))

    def test_con_datos_se_pinta_en_la_lengua_elegida(self):
        r = nodo(self, DOM, 'normal', 'eu')
        d = fixture()
        self.assertEqual(r['pedido'], self.puras['url'])
        self.assertFalse(r['oculta'])
        self.assertEqual(r['cifras'][0], ['% 57,3', d['cifras'][2]['etiqueta']['eu']])
        self.assertEqual(len(r['significado']), len(d['cifras']))
        self.assertEqual(len(r['cabecera']), 4)
        self.assertEqual((len(r['filas']), r['tablaOculta']), (len(d['por_antelacion']), False))
        self.assertEqual(r['ranuras']['metodo'][0], d['textos']['metodo']['eu'])
        self.assertEqual(set(r['ranuras']['llegadas']), {'300.000'})
        self.assertEqual(r['fuente'], d['fuente']['url'])
        self.assertFalse(r['euOculto'], 'en euskera, la marca de «pendiente de revisión»')
        self.assertEqual(r['vistas'], [], 'sin ?info=precision no cambia de pestaña')
        self.assertTrue(nodo(self, DOM, 'normal', 'es')['euOculto'], 'en castellano, sin la marca')

    def test_se_pide_al_abrir_informacion_no_al_arrancar(self):
        r = nodo(self, DOM, 'perezoso')
        self.assertIsNone(r['antesDeAbrir'], 'al arrancar la app no se pide nada')
        self.assertEqual(r['pedido'], self.puras['url'])
        self.assertFalse(r['oculta'])

    def test_sin_datos_o_con_datos_rotos_no_se_ensena_nada(self):
        for modo in ('fallo', 'invalido'):
            r = nodo(self, DOM, modo)
            self.assertEqual(r['pedido'], self.puras['url'], 'se pide la cifra vigente')
            self.assertTrue(r['oculta'], modo)
            self.assertEqual((r['ranuras'], r['cifras'], r['filas']), ({}, [], []), modo)

    def test_el_enlace_propio_abre_informacion_en_la_seccion(self):
        r = nodo(self, DOM, 'enlace')
        self.assertEqual((r['vistas'], r['foco']), (['info'], 1))
        r = nodo(self, DOM, 'enlace-sin-datos')
        self.assertEqual((r['vistas'], r['foco'], r['oculta']), (['info'], 0, True), 'sin datos, Información sin la sección')
        app = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertRegex(app, r"!params\.get\('info'\)\) bienvenida\.abrirBienvenida\(\)", 'la bienvenida no tapa el enlace')


if __name__ == '__main__':
    unittest.main()
