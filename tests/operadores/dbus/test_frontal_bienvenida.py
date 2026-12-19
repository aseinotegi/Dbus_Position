"""#446 (orden de la dirección; repaso como usuario nuevo de #415, puntos 2 y 3). La bienvenida, en Node con un DOM mínimo:

1. Al abrir, el foco caía en la primera opción (Dbus) con su anillo azul y «Ver el mapa» salía gris (`disabled`) sin decir por qué:
   parecía que Dbus ya estaba elegido y el botón no hacía nada. Ahora el foco va al diálogo, y sin nada elegido el botón dice qué falta
   («Elige uno o más») con `aria-disabled` (sigue en el orden del tabulador y el lector lo lee).
2. Con la bienvenida abierta, la barra de pestañas seguía respondiendo: marcaba «Info» y la pantalla no cambiaba. Ahora es un <dialog>
   abierto con showModal(): el navegador vuelve inerte todo lo de fuera sin que la bienvenida escriba `inert` en nada (hoja.js lo reescribe
   al cruzar los 900 px: revisor 2 de #452; eso lo prueba el humo `comprobar_bienvenida_446` cambiando el ancho). Escape y Atrás la
   cierran a la primera como «ahora no»: nada guardado, `hidden` y el foco al selector de transportes.
   En castellano y en euskera."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const [dir, lengua] = process.argv.slice(2);
const ctx = {}; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(dir + '/i18n-eu.js', 'utf8') + '\nglobalThis.__eu = EU;', ctx);
const DIC = lengua === 'eu' ? ctx.__eu : {};
globalThis.t = (k) => DIC[k] || k;
let foco = null;
const escritosInert = [], modales = [];
// Un nodo mínimo: árbol (parentElement, children), inert, hidden, atributos y escuchas
function nodo(tag, id, hijos = []) {
  let inerte = false;
  const n = { tagName: tag, id, hidden: false, open: false, get inert() { return inerte; }, set inert(v) { inerte = v; escritosInert.push(id); },
    showModal() { if (this.open) throw new Error('InvalidStateError'); this.open = true; modales.push(id); }, close() { if (!this.open) return; this.open = false; this.onclose?.(); }, textContent: '', innerHTML: '', onclick: null, ariaDisabled: null, dataset: {},
    attrs: {}, children: [], parentElement: null, escuchas: {},
    setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k]; },
    addEventListener(tipo, f) { (this.escuchas[tipo] ||= []).push(f); }, click() { this.onclick?.(); (this.escuchas.click || []).forEach((f) => f()); },
    focus() { foco = this; }, querySelector(s) { return this.querySelectorAll(s)[0] || null; },
    querySelectorAll(s) { return s === '.opcion' ? this.opciones || [] : []; } };
  hijos.forEach((h) => { h.parentElement = n; n.children.push(h); });
  return n;
}
const ver = nodo('BUTTON', 'bienvenida-ver'), todo = nodo('BUTTON', 'bienvenida-todo'), opciones = nodo('DIV', 'bienvenida-opciones');
const dialogo = nodo('SECTION', 'bienvenida', [nodo('H2', 'bienvenida-titulo'), opciones, ver, todo]);
dialogo.hidden = true;
const hojaInerte = nodo('SECTION', 'hoja-buses');
const zona = nodo('MAIN', 'zona-mapa', [nodo('DIV', 'mapa'), hojaInerte, dialogo]);
const cabecera = nodo('HEADER', 'cabecera', [nodo('BUTTON', 'btn-operadores')]), barra = nodo('NAV', 'barra-pestanas'), modo = nodo('DIV', 'modo');
const app = nodo('DIV', 'app', [cabecera, modo, zona, barra]);
const body = nodo('BODY', 'body', [app, nodo('DIV', 'velo'), nodo('SECTION', 'selector'), nodo('SCRIPT', 'guion')]);
const todos = []; (function rec(n) { todos.push(n); n.children.forEach(rec); })(body);
// Las opciones: las que pinta htmlOpcionesBienvenida (un botón por grupo)
Object.defineProperty(opciones, 'innerHTML', { set(v) { this.opciones = [...v.matchAll(/data-grupo="(\w+)"/g)].map(([, g]) => {
  const b = nodo('BUTTON', 'op-' + g); b.dataset.grupo = g; b.attrs['aria-pressed'] = 'false'; b.parentElement = this; return b; }); }, get() { return ''; } });
globalThis.document = { body, querySelector: (s) => todos.find((n) => '#' + n.id === s) || null, querySelectorAll: () => [] };
// Historial y popstate, para la capa de Atrás (capa.js)
const entradas = [{}], oyentes = {};
globalThis.history = { get state() { return entradas.at(-1); }, pushState(st) { entradas.push(st); }, replaceState(st) { entradas[entradas.length - 1] = st; } };
globalThis.addEventListener = (tp, f) => { (oyentes[tp] ||= []).push(f); };
const atras = () => { entradas.pop(); (oyentes.popstate || []).forEach((f) => f({ stopImmediatePropagation() {} })); };
const w = await import(dir + '/bienvenida.js');
let elegidos = null;
const b = w.crearBienvenida({ estado: { todas: [] }, L: {}, mapa: {}, zona: { contains: () => false }, verGrupo: () => true,
  ajustarVista() {}, cambiarOperadores: (l) => { elegidos = l; } });
const r = {};
b.abrirBienvenida();
r.abierta = { foco: foco?.id, ver: { aria: ver.ariaDisabled, texto: ver.textContent }, modal: dialogo.open, modales: [...modales] };
ver.click();
r.verSinElegir = { cerrada: dialogo.hidden, elegidos };
opciones.opciones.find((o) => o.dataset.grupo === 'dbus').click();
r.conDbus = { aria: ver.ariaDisabled, texto: ver.textContent };
ver.click();
r.cerrada = { cerrada: dialogo.hidden, elegidos, modal: dialogo.open, escritosInert };
// «Ahora no»: Escape (el navegador lanza «cancel» y, si nadie lo evita, cierra) y Atrás (la capa de capa.js) la cierran sin guardar nada
const ahoraNo = (cerrar) => { elegidos = null; foco = null; b.abrirBienvenida(); cerrar();
  return { cerrada: dialogo.hidden, modal: dialogo.open, elegidos, foco: foco?.id ?? null }; };
r.escape = ahoraNo(() => { const e = { evitado: false, preventDefault() { this.evitado = true; } }; dialogo.oncancel?.(e); if (!e.evitado) dialogo.close(); });
r.atras = ahoraNo(atras);
console.log(JSON.stringify(r));
"""


class TestBienvenidaClara446(unittest.TestCase):
    """#446: la bienvenida dice qué falta para «Ver el mapa» y, abierta, nada de fuera (la barra de pestañas) responde."""

    TEXTOS = {'es': ('Elige uno o más', 'Ver el mapa'), 'eu': ('Aukeratu bat edo gehiago', 'Mapa ikusi')}

    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        assert node, 'hace falta Node para ejecutar bienvenida.js (la CI de GitHub lo trae)'
        cls.s = {}
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'bienvenida.mjs'
            guion.write_text(ARNES, encoding='utf-8')
            for lengua in cls.TEXTOS:
                r = subprocess.run([node, str(guion), str(FRONTAL), lengua], capture_output=True, text=True, timeout=60, check=False)
                assert r.returncode == 0, r.stderr[-2000:]
                cls.s[lengua] = json.loads(r.stdout.strip().splitlines()[-1])

    def test_sin_nada_elegido_el_boton_dice_que_falta_y_no_esta_mudo(self):
        for lengua, (falta, _) in self.TEXTOS.items():
            with self.subTest(lengua=lengua):
                # antes: `disabled`, gris y con «Ver el mapa»: ni lo enfocaba el tabulador ni decía por qué no respondía
                self.assertEqual(self.s[lengua]['abierta']['ver'], {'aria': 'true', 'texto': falta})
                self.assertEqual(self.s[lengua]['verSinElegir'], {'cerrada': False, 'elegidos': None}, 'sin elegir nada, no cierra')

    def test_al_elegir_el_boton_vuelve_a_ver_el_mapa_y_cierra_con_lo_elegido(self):
        for lengua, (_, ver) in self.TEXTOS.items():
            with self.subTest(lengua=lengua):
                self.assertEqual(self.s[lengua]['conDbus'], {'aria': 'false', 'texto': ver})
                c = self.s[lengua]['cerrada']
                self.assertEqual((c['cerrada'], c['elegidos']), (True, ['dbus']))

    def test_al_abrir_el_foco_va_al_dialogo_no_a_la_primera_opcion(self):
        for lengua in self.TEXTOS:
            with self.subTest(lengua=lengua):
                # antes: 'op-dbus', con el anillo azul de 3 px que hacía creer que Dbus estaba elegido
                self.assertEqual(self.s[lengua]['abierta']['foco'], 'bienvenida')

    def test_modal_y_escape_o_atras_la_cierran_a_la_primera_como_ahora_no(self):
        # Decisión del equipo tras el probador de #452: Chromium ya la cerraba con Escape sin haber tocado nada (norma HTML), y la
        # prueba decía lo contrario. Ahora Escape y Atrás la cierran siempre: hidden de verdad, nada guardado (vuelve en la próxima carga)
        # y el foco al selector de transportes. Antes: Escape se evitaba (o la dejaba visible sin `hidden`) y Atrás no hacía nada
        for lengua in self.TEXTOS:
            a, c = self.s[lengua]['abierta'], self.s[lengua]['cerrada']
            self.assertEqual((a['modal'], a['modales']), (True, ['bienvenida']), 'se abre con showModal()')
            self.assertEqual((c['modal'], c['escritosInert']), (False, []),
                             'al cerrar deja de ser modal; nunca escribe `inert` (es de hoja.js y origendestino.js)')
            for gesto in ('escape', 'atras'):
                with self.subTest(lengua=lengua, gesto=gesto):
                    g = self.s[lengua][gesto]
                    self.assertEqual({k: g[k] for k in ('cerrada', 'modal', 'elegidos', 'foco')},
                                     {'cerrada': True, 'modal': False, 'elegidos': None, 'foco': 'btn-operadores'})

if __name__ == '__main__':
    unittest.main()
