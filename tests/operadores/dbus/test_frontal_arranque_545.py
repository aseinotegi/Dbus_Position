"""#545 (decisión del director, 23/12): al abrir la app, la G de Garaiz tapa la carga del mapa y no se suma a ella. Se va cuando están el
fondo y la primera lectura, nunca antes de un mínimo corto (no parpadea) y, como mucho, al máximo aunque falte algo; si el JavaScript no
llega, la quita el CSS. Con «reducir movimiento», sin movimiento. Solo adorno: el lector de pantalla no la lee y no recibe el foco.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# arranque.js de verdad, con un reloj falso (performance.now y setTimeout) y un elemento falso
GUION = r"""
const a = await import(process.argv[2] + '/arranque.js');
function caso(pasos) {
  let ahora = 0; const cola = [];
  const el = { classList: { c: new Set(), add(x) { this.c.add(x); } }, dataset: {}, quitado: false, remove() { this.quitado = true; } };
  const doc = { getElementById: (id) => (id === 'arranque' && !el.quitado ? el : null) };
  const esperar = (f, ms) => cola.push({ f, en: ahora + ms });
  const avanzar = (hasta) => { for (;;) { cola.sort((x, y) => x.en - y.en); const s = cola[0]; if (!s || s.en > hasta) break; cola.shift(); ahora = s.en; s.f(); } ahora = hasta; };
  const ar = a.crearArranque({ doc, ahora: () => ahora, esperar });
  const visto = [];
  for (const [t, que] of pasos) {
    avanzar(t);
    if (que === 'mirar') visto.push({ t, fuera: el.classList.c.has('fuera'), motivo: el.dataset.motivo ?? null, quitado: el.quitado });
    else ar.listo(que);
  }
  return visto;
}
console.log(JSON.stringify({
  MINIMO_MS: a.MINIMO_MS, MAXIMO_MS: a.MAXIMO_MS,
  rapido: caso([[200, 'fondo'], [250, 'datos'], [a.MINIMO_MS - 1, 'mirar'], [a.MINIMO_MS, 'mirar'], [a.MINIMO_MS + 800, 'mirar']]),
  normal: caso([[1200, 'datos'], [1500, 'mirar'], [2100, 'fondo'], [2100, 'mirar']]),
  tarde: caso([[900, 'datos'], [a.MAXIMO_MS - 1, 'mirar'], [a.MAXIMO_MS, 'mirar'], [a.MAXIMO_MS + 5000, 'fondo'], [a.MAXIMO_MS + 5000, 'mirar']]),
}));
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


class TestArranque545(unittest.TestCase):
    _r = None

    @property
    def r(self):
        if TestArranque545._r is None:
            TestArranque545._r = ejecutar()
        return TestArranque545._r

    def test_se_quita_sola_al_estar_el_mapa_sin_parpadear_y_si_tarda_al_maximo(self):
        self.assertLessEqual(self.r['MINIMO_MS'], 800, 'el mínimo, corto')
        self.assertLessEqual(self.r['MAXIMO_MS'], 5000, 'el máximo, antes de los 6 s del CSS')
        rapido = self.r['rapido']
        self.assertFalse(rapido[0]['fuera'], 'todo listo a los 250 ms: espera al mínimo, no parpadea')
        self.assertEqual(rapido[1]['motivo'], 'listo')
        self.assertTrue(rapido[2]['quitado'], 'al terminar de abrirse sale del DOM')
        normal = self.r['normal']
        self.assertFalse(normal[0]['fuera'], 'con los datos y sin el fondo, aún no')
        self.assertEqual(normal[1], {'t': 2100, 'fuera': True, 'motivo': 'listo', 'quitado': False}, 'con el fondo, en el acto: no se suma a la carga')
        tarde = self.r['tarde']
        self.assertFalse(tarde[0]['fuera'])
        self.assertEqual(tarde[1]['motivo'], 'maximo', 'el fondo no llega: se va al máximo igualmente')
        self.assertTrue(tarde[2]['quitado'])

    def test_se_pinta_antes_del_javascript_sin_lector_ni_foco_y_el_css_la_quita_solo(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        m = re.search(r'<div class="arranque" id="arranque"([^>]*)>(.*?)\n</div>', html, re.S)
        self.assertIsNotNone(m, 'la G va en index.html')
        self.assertIn('aria-hidden="true"', m.group(1))
        self.assertLess(html.index('id="arranque"'), html.index('<script'), 'antes de cualquier script')
        self.assertNotRegex(m.group(2), r'<(a|button|input)\b|tabindex', 'nada que reciba el foco')
        self.assertIn('class="arranque-aguja"', m.group(2), 'la aguja, aparte, para moverla')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        bloque = css[css.index('/* #545'):]
        self.assertRegex(bloque, r'\.arranque \{[^}]*animation: arranque-solo [^;]*\b6s\b', 'sin JavaScript, se va sola a los 6 s')
        reducido = bloque[bloque.index('@media (prefers-reduced-motion: reduce)'):]
        self.assertRegex(reducido, r'\.arranque-g, \.arranque-aguja \{ animation: none; \}', 'reducir movimiento: la G quieta')
        self.assertRegex(reducido, r'\.arranque\.fuera \{[^}]*mask: none;[^}]*transition: opacity', 'y un fundido, sin abrirse')
        self.assertIn("avisarListo('fondo')", (FRONTAL / 'mapa.js').read_text(encoding='utf-8'))
        self.assertIn("avisarListo('datos')", (FRONTAL / 'app.js').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
