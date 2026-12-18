"""#316 (Premios Open Data Euskadi, parte C de #305): «Cómo de bien acertamos» en Información. La cifra vigente del evaluador, su
definición, el método, la fecha y las llegadas medidas, con el documento que la respalda, en es, eu y en. Sin datos válidos la
sección queda oculta (nunca una cifra que no esté medida). ?info=precision abre Información en ella. Las cifras de aquí son de
prueba: las reales las publica el evaluador."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

FIXTURE = {
    'cifras': [{'nombre': {'es': 'llegadas con menos de 1 min de error', 'eu': 'minutu bat baino gutxiagoko errorea', 'en': 'arrivals within 1 min'},
                'valor': 81.5, 'unidad': '%'},
               {'nombre': 'MAE', 'valor': 42, 'unidad': 's'}],
    'definicion': {'es': 'De cada 100 llegadas, cuántas acertamos.', 'eu': 'Ehun iritsieratik, zenbat asmatzen ditugun.', 'en': 'Out of 100 arrivals, how many we get right.'},
    'metodo': {'es': 'Comparamos la hora prevista con la real.', 'eu': 'Aurreikusitako ordua benetakoarekin alderatzen dugu.', 'en': 'We compare the predicted time with the real one.'},
    'fecha': '2026-12-18', 'llegadas': 12345, 'fuente': 'docs/modelos/06-evaluacion-e-iteracion.md',
}

PURAS = r"""
const dir = process.argv[2], fixture = JSON.parse(process.argv[3]);
globalThis.t = (k) => k;
const m = await import(dir + '/informacion.js');
const r = { valida: !!m.validarPrecision(fixture), url: m.PRECISION_URL };
const roto = (cambio) => !!m.validarPrecision({ ...structuredClone(fixture), ...cambio });
r.rotos = {
  sinCifras: roto({ cifras: [] }), valorNoNumero: roto({ cifras: [{ nombre: 'x', valor: 'mucho', unidad: '%' }] }),
  sinEuskera: roto({ definicion: { es: 'a', en: 'b' } }), metodoVacio: roto({ metodo: { es: ' ', eu: 'a', en: 'b' } }),
  fechaMala: roto({ fecha: 'ayer' }), llegadasCero: roto({ llegadas: 0 }), llegadasDecimal: roto({ llegadas: 1.5 }),
  fuenteFuera: roto({ fuente: '../../etc/passwd' }), fuenteHttp: roto({ fuente: 'http://ejemplo.com/a' }),
  fuenteJs: roto({ fuente: 'javascript:alert(1)' }), nada: !!m.validarPrecision(null),
};
r.textos = Object.fromEntries(['es', 'eu', 'en'].map((l) => [l, m.textosPrecision(fixture, l)]));
console.log(JSON.stringify(r));
"""

DOM = r"""
const dir = process.argv[2], fixture = JSON.parse(process.argv[3]), modo = process.argv[4];
globalThis.t = (k) => k;
globalThis.idioma = 'eu';
globalThis.IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };
globalThis.traducirPagina = () => {};
globalThis.cambiarIdioma = () => {};
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.location = { search: modo === 'enlace' || modo === 'enlace-sin-datos' ? '?info=precision' : '' };
const nodo = (id) => ({ id, hidden: id === 'info-precision' || id === 'vista-info', textContent: '', href: '#', hijos: [], dataset: {}, onclick: null, foco: 0,
  setAttribute() {}, addEventListener() {}, querySelector: () => null, scrollIntoView() {}, focus() { this.foco++; },
  replaceChildren(...h) { this.hijos = h; }, contains: () => false });
const nodos = {}, ranuras = {};
const de = (id) => (nodos[id] ||= nodo(id));
de('info-precision').querySelectorAll = (sel) => { const k = sel.match(/data-precision="(\w+)"/)[1]; return (ranuras[k] ||= [nodo(k), nodo(k), nodo(k)]); };
globalThis.document = { querySelector: (s) => de(s.replace('#', '')), querySelectorAll: () => [], addEventListener() {},
  documentElement: { classList: { contains: () => false, toggle: () => false } },
  createElement: (tag) => ({ tag, hijos: [], textContent: '', append(...h) { this.hijos.push(...h); } }) };
let pedido = null;
globalThis.fetch = async (u) => { pedido = String(u); if (modo === 'enlace-sin-datos' || modo === 'fallo') throw new Error('sin red');
  return { ok: true, json: async () => (modo === 'invalido' ? { ...fixture, llegadas: 0 } : fixture) }; };
const vistas = [];
let observado = null, antesDeAbrir = 'sin observador';
if (modo === 'perezoso') globalThis.MutationObserver = class { constructor(fn) { this.fn = fn; } observe(n) { observado = this; } disconnect() {} };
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
  cifras: s.hidden ? [] : nodos['precision-cifras'].hijos.map((li) => li.hijos.map((h) => (typeof h === 'string' ? h : h.textContent)).join('')),
  ranuras: Object.fromEntries(Object.entries(ranuras).map(([k, v]) => [k, v.map((x) => x.textContent)])), fuente: nodos['precision-fuente']?.href }));
"""


def nodo(test, guion, *args):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(guion, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL), json.dumps(FIXTURE), *args], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestPrecisionPublica316(unittest.TestCase):
    _puras = None

    @property
    def puras(self):
        if TestPrecisionPublica316._puras is None:
            TestPrecisionPublica316._puras = nodo(self, PURAS)
        return TestPrecisionPublica316._puras

    def html(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        info = html[html.index('id="vista-info"'):html.index('id="vista-lineas"')]
        m = re.search(r'<div class="info-precision" id="info-precision" hidden>[\s\S]*?</div>', info)
        self.assertIsNotNone(m, 'la sección va dentro de Información y empieza oculta')
        return info, m.group(0)

    def test_la_seccion_esta_en_informacion_en_tres_lenguas_y_empieza_oculta(self):
        info, s = self.html()
        self.assertIn('id="info-precision-titulo" tabindex="-1"', s)
        for frase in ('Cómo de bien acertamos', 'Zenbat asmatzen dugun', 'How accurate we are', 'Método:', 'Metodoa:', 'Method:',
                      'El método y las cifras, en el repositorio', 'Metodoa eta zifrak, biltegian', 'Method and figures, in the repository'):
            self.assertIn(frase, s)
        for k in ('fecha', 'llegadas'):
            self.assertEqual(s.count(f'data-precision="{k}"'), 3, f'cada lengua dice la frase entera con su {k}')
        self.assertLess(info.index('id="info-precision"'), info.index('id="info-datos"'))
        self.assertNotRegex(s, r'\d+\s*%', 'en el HTML no hay ninguna cifra: solo la que llega medida')

    def test_valida_solo_datos_completos_y_fuentes_del_repositorio(self):
        self.assertTrue(self.puras['valida'])
        self.assertEqual({k: v for k, v in self.puras['rotos'].items() if v}, {}, 'cada dato roto deja la sección oculta')

    def test_textos_en_cada_lengua_con_numeros_y_fecha_locales(self):
        x = self.puras['textos']
        self.assertEqual(x['es']['cifras'][0], {'valor': '81,5 %', 'nombre': 'llegadas con menos de 1 min de error'})
        self.assertEqual(x['en']['cifras'][0]['valor'], '81.5 %')
        self.assertEqual(x['eu']['cifras'][0]['nombre'], 'minutu bat baino gutxiagoko errorea')
        self.assertEqual(x['es']['cifras'][1], {'valor': '42 s', 'nombre': 'MAE'})
        self.assertEqual((x['es']['llegadas'], x['en']['llegadas']), ('12.345', '12,345'))
        self.assertEqual(x['es']['fecha'], '18 de diciembre de 2026')
        self.assertEqual(x['en']['fecha'], 'December 18, 2026')
        self.assertEqual(x['eu']['fecha'], '2026(e)ko abenduaren 18(a)', 'a mano: Chromium no trae Intl para el euskera')
        self.assertEqual((x['eu']['llegadas'], x['eu']['cifras'][0]['valor']), ('12.345', '81,5\u00a0%'))
        self.assertEqual(x['eu']['definicion'], FIXTURE['definicion']['eu'])
        self.assertEqual(x['es']['fuente'], 'https://github.com/aseinotegi/Dbus_Position/blob/main/docs/modelos/06-evaluacion-e-iteracion.md')

    def test_con_datos_se_pinta_en_la_lengua_elegida(self):
        r = nodo(self, DOM, 'normal')
        self.assertEqual(r['pedido'], self.puras['url'])
        self.assertFalse(r['oculta'])
        self.assertEqual(r['cifras'][1], '42 s MAE')
        self.assertEqual(r['ranuras']['metodo'][0], FIXTURE['metodo']['eu'])
        self.assertEqual(set(r['ranuras']['llegadas']), {'12.345'})
        self.assertTrue(r['fuente'].endswith('/docs/modelos/06-evaluacion-e-iteracion.md'))
        self.assertEqual(r['vistas'], [], 'sin ?info=precision no cambia de pestaña')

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
            self.assertEqual(r['ranuras'], {}, modo)

    def test_el_enlace_propio_abre_informacion_en_la_seccion(self):
        r = nodo(self, DOM, 'enlace')
        self.assertEqual((r['vistas'], r['foco']), (['info'], 1))
        r = nodo(self, DOM, 'enlace-sin-datos')
        self.assertEqual((r['vistas'], r['foco'], r['oculta']), (['info'], 0, True), 'sin datos, Información sin la sección')
        app = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertRegex(app, r"!params\.get\('info'\)\) bienvenida\.abrirBienvenida\(\)", 'la bienvenida no tapa el enlace')


if __name__ == '__main__':
    unittest.main()
