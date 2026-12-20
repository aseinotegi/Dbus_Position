"""#471 (probador de #466): en el móvil con teclado, la ayuda «Flechas para moverte…» ocupaba 3–4 líneas en mitad del mapa, tapaba tu
posición o el recorrido seguido y las marcas que tapaba salían del orden del Tab mientras se veía. Ahora se va con la primera flecha, + o −,
o a los pocos segundos (y lo que tapaba vuelve al Tab); en el móvil es una frase corta en una línea; y no se pone encima de tu posición."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# crearFocoMapa de verdad con un documento de mentira: mapa de 360×700, la ayuda de 200×30 y tu posición justo donde iría (arriba, centrada)
ARNES = r"""
const url = await import('node:url'), vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
const rect = (left, top, w, h) => ({ left, top, right: left + w, bottom: top + h, width: w, height: h });
const oyentes = {}, plazos = [];
globalThis.requestAnimationFrame = (f) => { f(); return 0; };
globalThis.MutationObserver = class { observe() {} takeRecords() {} };
globalThis.ResizeObserver = class { observe() {} };
globalThis.setTimeout = (f, ms) => { plazos.push({ f, ms }); return plazos.length; };
globalThis.clearTimeout = (n) => { if (plazos[n - 1]) plazos[n - 1].f = null; };
globalThis.innerWidth = 360; globalThis.innerHeight = 700;
const yo = { getBoundingClientRect: () => rect(169, 9, 22, 22) };
const contenedor = { attrs: {}, parentElement: { children: [] }, getBoundingClientRect: () => rect(0, 0, 360, 700),
  querySelector: () => null, querySelectorAll: (s) => (s === '.yo-marca' ? [yo] : []),
  addEventListener: (t, f) => { (oyentes['mapa:' + t] ||= []).push(f); }, contains: (e) => e === contenedor,
  setAttribute(k, v) { this.attrs[k] = String(v); }, removeAttribute(k) { delete this.attrs[k]; }, hasAttribute(k) { return k in this.attrs; } };
const ayuda = { style: {}, offsetParent: null, checkVisibility: () => !('data-sin-ayuda' in contenedor.attrs), getBoundingClientRect: () => rect(0, 0, 200, 30) };
const doc = { activeElement: contenedor, querySelector: (s) => (s === '#mapa-ayuda' ? ayuda : null), addEventListener: (t, f) => { (oyentes[t] ||= []).push(f); } };
const mapa = { on() {}, getPane: () => ({ querySelectorAll: () => [] }), getContainer: () => contenedor };
const m = await import(url.pathToFileURL(dir + '/focomapa.js'));
m.crearFocoMapa({ mapa, doc, medir: () => ({ caja: rect(0, 0, 360, 700), m: { arriba: 0, abajo: 0, izq: 0, der: 0 } }), estilo: () => ({ pointerEvents: 'auto', zIndex: '0' }) });
const enfocar = () => (oyentes['mapa:focus'] || []).forEach((f) => f());
const tecla = (key) => (oyentes['mapa:keydown'] || []).forEach((f) => f({ key, target: contenedor }));
const r = {};
enfocar();
r.alEnfocar = { oculta: 'data-sin-ayuda' in contenedor.attrs, top: ayuda.style.top, left: ayuda.style.left };
tecla('a');
r.otraTecla = 'data-sin-ayuda' in contenedor.attrs;
tecla('ArrowLeft');
r.flecha = 'data-sin-ayuda' in contenedor.attrs;
enfocar();
r.vuelve = !('data-sin-ayuda' in contenedor.attrs);
const p = plazos.filter((x) => x.f).at(-1);
r.plazo = p ? p.ms : null;
p?.f();
r.trasPlazo = 'data-sin-ayuda' in contenedor.attrs;
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n') + '\nglobalThis.__d = { eu: EU, en: EN };', ctx);
r.corta = { eu: ctx.__d.eu['Flechas para mover · zoom + −'] ?? null, en: ctx.__d.en['Flechas para mover · zoom + −'] ?? null };
console.log(JSON.stringify(r));
process.exit(0);
"""


class TestAyudaDiscreta471(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        assert node, 'hace falta Node (la CI de GitHub lo trae)'
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        assert r.returncode == 0, r.stderr[-2000:]
        cls.s = json.loads(r.stdout.strip().splitlines()[-1])

    def test_se_va_con_la_primera_flecha_y_vuelve_al_enfocar_otra_vez(self):
        self.assertEqual((self.s['alEnfocar']['oculta'], self.s['otraTecla'], self.s['flecha'], self.s['vuelve']), (False, False, True, True))

    def test_se_va_sola_a_los_pocos_segundos(self):
        self.assertTrue(self.s['plazo'] and self.s['plazo'] <= 8000, self.s)
        self.assertTrue(self.s['trasPlazo'], self.s)

    def test_no_se_pone_encima_de_tu_posicion(self):
        top = float(self.s['alEnfocar']['top'].rstrip('px'))
        self.assertGreaterEqual(top, 9 + 22, f'tu posición está en y 9–31 y la ayuda empieza en {top}')

    def test_en_el_movil_una_frase_corta_en_una_linea(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        corta = re.search(r'<span class="ayuda-corta">([^<]+)</span>', html)
        self.assertIsNotNone(corta, 'falta la frase corta')
        self.assertLessEqual(len(corta.group(1)), 30)
        self.assertEqual(self.s['corta'], {'eu': 'Geziekin mugitu · zooma + −', 'en': 'Arrows to move · zoom + −'})
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'@media \(max-width: 899px\) \{\s*\.mapa-ayuda \.ayuda-larga \{ display: none; \}\s*\.mapa-ayuda \.ayuda-corta \{ display: inline; white-space: nowrap; \}')
        self.assertIn('#mapa[data-sin-ayuda]:focus-visible:not([data-puntero]) ~ .mapa-ayuda { display: none; }', css)


if __name__ == '__main__':
    unittest.main()
