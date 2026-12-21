"""#503 (dirección): en «Ir», opciones de ruta con selector (Mejor ruta, la de siempre; Menos transbordos; Menos distancia a pie;
Llegada más temprano), una sola elegida, recordada en el móvil, y con un filtro puesto un botón «✓ Menos transbordos» que lo quita con un
toque. Y programar la llegada: «Llegar a las…» pide `llegada` en lugar de `hora` y la lista dice «Llegar antes de las 10:30». Contrato
aditivo de /api/v1/planificar: `criterio=mejor|transbordos|a_pie|llegada`, `llegada=HH:MM` (con `hora` también, 422) y en la respuesta
`criterio`, `modo` («salida» o «llegada») y `llegada_max`. Lo que la respuesta no dice haber hecho no se afirma. «Equilibrada» solo si lo
es frente a toda la lista, y nunca con un filtro puesto."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
const dir = process.argv[2];
const caja = { localStorage: { getItem: () => null }, navigator: { languages: ['es'] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
vm.createContext(caja);
vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => readFileSync(dir + '/' + f, 'utf8')).join('') + '\n;globalThis.__dic = { eu: EU, en: EN };', caja);
const DIC = { es: {}, ...caja.__dic };
globalThis.idioma = 'es';
globalThis.t = (k, p) => { let s = DIC[globalThis.idioma][k] || k; if (p) s = s.replace(/\{(\w+)\}/g, (_, a) => p[a] ?? ''); return s; };
const en = (l, f) => { globalThis.idioma = l; try { return f(); } finally { globalThis.idioma = 'es'; } };
const tres = (f) => Object.fromEntries(['es', 'eu', 'en'].map((l) => [l, en(l, f)]));

// Un almacén en memoria; uno que falla siempre (modo privado de Safari)
const mem = (ini = {}) => { const d = { ...ini }; return { d, getItem: (k) => (k in d ? d[k] : null), setItem: (k, x) => { d[k] = String(x); }, removeItem: (k) => { delete d[k]; } }; };
const roto = { getItem() { throw new Error('no'); }, setItem() { throw new Error('no'); }, removeItem() { throw new Error('no'); } };

// Un DOM mínimo para la pieza: el desplegable, el grupo de radio y el botón del filtro
const oyentes = (o) => { o.on = {}; o.addEventListener = (e, f) => { (o.on[e] ||= []).push(f); }; o.fire = (e, ev = {}) => (o.on[e] || []).forEach((f) => f({ preventDefault() {}, stopPropagation() {}, ...ev })); return o; };
function dom() {
  const enfocado = { el: null };
  const summary = { focus() { enfocado.el = 'summary'; } };
  const menu = oyentes({ open: false, clases: new Set(), classList: { toggle(c, si) { si ? menu.clases.add(c) : menu.clases.delete(c); } },
    querySelector: () => summary, contains: () => false });
  const filtro = oyentes({ hidden: true, attrs: {}, title: '', setAttribute(k, x) { this.attrs[k] = x; } });
  const texto = { textContent: '' };
  const radios = ['mejor', 'transbordos', 'a_pie', 'llegada'].map((value) => oyentes({ value, checked: false }));
  const doc = oyentes({ querySelector: (s) => ({ '#adv-ruta-menu': menu, '#adv-filtro': filtro, '#adv-filtro-texto': texto, '#adv-hora-menu': null })[s],
    querySelectorAll: (s) => (s.includes('adv-criterio') ? radios : []) });
  globalThis.document = doc;
  return { menu, filtro, texto, radios, enfocado, doc };
}
const estado = (d) => ({ filtroVisible: !d.filtro.hidden, texto: d.texto.textContent, etiqueta: d.filtro.attrs['aria-label'],
  marcado: d.radios.filter((r) => r.checked).map((r) => r.value) });

const v = await import(dir + '/viaje.js');
const o = await import(dir + '/opcionesruta.js');
const q = (m, c) => Object.fromEntries(new URLSearchParams(v.consultaPlan('43.3,-1.98', 'L97', m, c)));
const hoy = { fecha: '2026-12-21', hora: '09:00' };

// El viaje: elegir «Menos transbordos» llama a buscar() y se recuerda; el filtro aparece; tocarlo vuelve a «Mejor ruta» y vuelve a buscar
const r = {};
{
  const alm = mem(), d = dom(); let pedidas = 0;
  const ruta = o.crearOpcionesRuta({ almacen: alm, alCambiar: () => { pedidas++; } });
  r.inicio = { ...estado(d), criterio: ruta.criterio };
  d.menu.open = true;
  const rb = d.radios[1]; rb.checked = true; rb.fire('change'); rb.fire('click', { detail: 1 });
  r.elegido = { ...estado(d), criterio: ruta.criterio, guardado: alm.d[o.CLAVE_CRITERIO], pedidas, menuAbierto: d.menu.open, clase: d.menu.clases.has('con-filtro') };
  r.consulta = q(hoy, ruta.criterio);
  r.elegidoEu = en('eu', () => { ruta.pintar(); return estado(d); });
  r.elegidoEn = en('en', () => { ruta.pintar(); return estado(d); });
  ruta.pintar();
  // al volver a abrir la app, la elección sigue
  const d2 = dom(), otra = o.crearOpcionesRuta({ almacen: alm });
  r.recordado = { ...estado(d2), criterio: otra.criterio };
  globalThis.document = d.doc;                    // una sola página: vuelve la primera
  // las flechas cambian la elegida sin cerrar el desplegable (su «click» llega con detail 0)
  d.menu.open = true; d.radios[2].checked = true; d.radios[2].fire('change'); d.radios[2].fire('click', { detail: 0 });
  r.flechas = { criterio: ruta.criterio, menuAbierto: d.menu.open, pedidas };
  // quitar el filtro con un toque
  d.menu.open = false; d.filtro.fire('click');
  r.quitado = { ...estado(d), criterio: ruta.criterio, guardado: alm.d[o.CLAVE_CRITERIO] ?? null, pedidas, foco: d.enfocado.el };
  r.consultaMejor = q(hoy, ruta.criterio);
}
r.leer = { vacio: o.leerCriterio(mem()), raro: o.leerCriterio(mem({ [o.CLAVE_CRITERIO]: 'rapidisimo' })), json: o.leerCriterio(mem({ [o.CLAVE_CRITERIO]: '{"x":1}' })),
  roto: o.leerCriterio(roto), bueno: o.leerCriterio(mem({ [o.CLAVE_CRITERIO]: 'a_pie' })), sinAlmacen: o.leerCriterio(null) };
try { o.guardarCriterio('transbordos', roto); r.guardarRoto = 'ok'; } catch (e) { r.guardarRoto = String(e); }

// La llegada: `llegada` en vez de `hora`, nunca las dos; una hora ya pasada salta a mañana como la salida
const ll = v.momentoPedido('llegada', hoy, { fecha: '2026-12-21', hora: '10:30' });
r.llegada = { momento: ll, consulta: q(ll, 'mejor'), conCriterio: q(ll, 'llegada'), pasada: v.momentoPedido('llegada', hoy, { fecha: '2026-12-21', hora: '08:00' }),
  salida: q(v.momentoPedido('elegir', hoy, { fecha: '2026-12-21', hora: '10:30' }), 'mejor'),
  actualizar: [v.cuandoAlActualizar('llegada', { fecha: '2026-12-21', hora: '11:00' }, { fecha: '2026-12-21', hora: '10:30' }),
    v.cuandoAlActualizar('llegada', { fecha: '2026-12-21', hora: '09:00' }, { fecha: '2026-12-21', hora: '10:30' })] };
// Lo que la respuesta dice que ha hecho
r.cumple = [o.cumple({ modo: 'llegada', criterio: 'mejor' }, ll, 'mejor'), o.cumple({}, ll, 'mejor'), o.cumple({ criterio: 'transbordos' }, hoy, 'transbordos'),
  o.cumple({}, hoy, 'transbordos'), o.cumple({}, hoy, 'mejor')];
r.tope = [o.horaTope({ llegada_max: '10:25' }, ll), o.horaTope({ llegada_max: 'x' }, ll), o.horaTope({}, ll)];
r.textos = tres(() => [t('Llegar antes de las {h}', { h: '10:30' }), ...o.CRITERIOS.map((c) => t(o.NOMBRE_CRITERIO[c])), t('Llegar a las…'), t('Hora de llegada')]);

// Etiquetas: con un filtro puesto ninguna contradice la lista; «Equilibrada» solo si lo es de verdad
const lugar = (nombre) => ({ id: nombre, nombre, lat: 43.31, lon: -1.96 });
const pie = (salida, llegada, minutos, metros) => ({ tipo: 'pie', salida, llegada, minutos, metros, desde: lugar('a'), hasta: lugar('b'), trazo: [] });
const bus = (salida, llegada) => ({ tipo: 'viaje', salida, llegada, linea: '5', color: '#d62d20', operador: 'Dbus', destino_linea: 'X', paradas: 4, desde: lugar('a'), hasta: lugar('b'), tiempo_real: null, trazo: [] });
const it = (tramos, rol) => ({ salida: tramos[0].salida, llegada: tramos.at(-1).llegada, duracion_min: 30, transbordos: 0, etiqueta: null, tramos, rol });
const rapida = it([pie('10:00', '10:15', 15, 1100), bus('10:15', '10:20')], 'mas_rapida');                   // llega 10:20, anda 15
const media = it([pie('10:00', '10:08', 8, 600), bus('10:08', '10:25')], 'intermedia');                     // llega 10:25, anda 8
const comoda = it([pie('10:00', '10:02', 2, 150), bus('10:02', '10:35')], 'menos_a_pie');                    // llega 10:35, anda 2
const peor = it([pie('10:00', '10:10', 10, 750), bus('10:10', '10:30')], 'intermedia');                     // llega 10:30, anda 10: «media» es mejor en todo
const fila = (x, lista, c) => (v.htmlFila(x, 0, lista, false, null, null, c).match(/<span class="adv-etiqueta">([^<]*)<\/span>/) || [null, ''])[1];
r.etiquetas = { mejor: [rapida, media, comoda].map((x) => v.etiquetaOpcion(x, [rapida, media, comoda])),
  dominada: v.etiquetaOpcion(peor, [rapida, media, peor]),
  sola: v.etiquetaOpcion(media, [media]),
  filtro: Object.fromEntries(['transbordos', 'a_pie', 'llegada'].map((c) => [c, [rapida, media, comoda].map((x) => fila(x, [rapida, media, comoda], c))])),
  filaMejor: fila(media, [rapida, media, comoda], 'mejor') };

// #504: la API da 422 a una llegada antes de las 04:00: no se pide y se dice que se busque por salida
r.temprana = { casos: [['03:59', true], ['00:30', true], ['4:00', false], ['04:00', false], ['12:00', false]].map(([h]) => o.llegadaMuyTemprana({ fecha: '2026-12-21', hora: h, llegada: true })),
  salida: o.llegadaMuyTemprana({ fecha: '2026-12-21', hora: '03:00' }), sinMomento: o.llegadaMuyTemprana(null), texto: tres(() => o.textoLlegadaTemprana()) };
console.log(JSON.stringify(r));
process.exit(0);
"""


class TestOpcionesDeRuta503(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        assert node, 'hace falta Node (la CI de GitHub lo trae)'
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'arnes.mjs'
            f.write_text(ARNES, encoding='utf-8')
            p = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        cls.error = None if p.returncode == 0 else p.stderr[-3000:]
        cls.r = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 else {}

    def setUp(self):
        if self.error:
            self.fail(self.error)

    def test_el_selector_manda_el_criterio(self):
        self.assertEqual(self.r['inicio'], {'filtroVisible': False, 'texto': '', 'etiqueta': '', 'marcado': ['mejor'], 'criterio': 'mejor'},
                         'de entrada, «Mejor ruta» marcada y sin filtro')
        e = self.r['elegido']
        self.assertEqual((e['criterio'], e['marcado'], e['pedidas'], e['menuAbierto']), ('transbordos', ['transbordos'], 1, False),
                         'elegir con un toque marca una sola, cierra el desplegable y vuelve a buscar una vez')
        self.assertEqual(self.r['consulta'].get('criterio'), 'transbordos')
        self.assertNotIn('criterio', self.r['consultaMejor'], '«Mejor ruta» pide lo mismo que hoy (sin `criterio`)')
        self.assertEqual(self.r['flechas'], {'criterio': 'a_pie', 'menuAbierto': True, 'pedidas': 2}, 'con las flechas, cambia sin cerrar')

    def test_la_eleccion_se_recuerda_y_un_valor_raro_vuelve_a_mejor_ruta(self):
        self.assertEqual(self.r['elegido']['guardado'], 'transbordos')
        self.assertEqual(self.r['recordado']['criterio'], 'transbordos')
        self.assertEqual(self.r['recordado']['marcado'], ['transbordos'])
        self.assertTrue(self.r['recordado']['filtroVisible'], 'al volver, el filtro sigue a la vista')
        self.assertEqual(self.r['leer'], {'vacio': 'mejor', 'raro': 'mejor', 'json': 'mejor', 'roto': 'mejor', 'bueno': 'a_pie', 'sinAlmacen': 'mejor'})
        self.assertEqual(self.r['guardarRoto'], 'ok', 'sin almacén no se rompe nada')
        self.assertIsNone(self.r['quitado']['guardado'], 'volver a «Mejor ruta» borra la clave')

    def test_el_boton_del_filtro_aparece_y_se_quita_con_un_toque(self):
        e = self.r['elegido']
        self.assertTrue(e['filtroVisible'])
        self.assertEqual(e['texto'], 'Menos transbordos')
        self.assertEqual(e['etiqueta'], 'Quitar el filtro Menos transbordos', 'el lector dice qué hace el botón')
        self.assertTrue(e['clase'])
        self.assertEqual(self.r['elegidoEu']['texto'], 'Aldaketa gutxiago')
        self.assertEqual(self.r['elegidoEn']['texto'], 'Fewer changes')
        q = self.r['quitado']
        self.assertEqual((q['filtroVisible'], q['criterio'], q['marcado'], q['pedidas']), (False, 'mejor', ['mejor'], 3))
        self.assertEqual(q['foco'], 'summary', 'el botón desaparece: el foco va a «Opciones», no se pierde')

    def test_llegada_manda_llegada_y_no_hora(self):
        ll = self.r['llegada']
        self.assertEqual(ll['consulta'], {'desde': '43.3,-1.98', 'hasta': 'L97', 'fecha': '2026-12-21', 'llegada': '10:30'})
        self.assertEqual(ll['conCriterio'].get('criterio'), 'llegada')
        self.assertNotIn('hora', ll['conCriterio'])
        self.assertEqual(ll['salida'].get('hora'), '10:30')
        self.assertNotIn('llegada', ll['salida'])
        self.assertEqual(ll['pasada'], {'fecha': '2026-12-22', 'hora': '08:00', 'salto': True, 'llegada': True}, 'una hora pasada salta a mañana')
        self.assertEqual(ll['actualizar'], ['ahora', 'llegada'], '«Actualizar» con una llegada ya pasada pide desde ahora')

    def test_no_se_afirma_lo_que_la_respuesta_no_dice(self):
        self.assertEqual(self.r['cumple'], [
            {'llegada': True, 'criterio': True},
            {'llegada': False, 'criterio': True},          # un planificador anterior ignora `llegada`: sus salidas desde ahora no valen
            {'llegada': True, 'criterio': True},
            {'llegada': True, 'criterio': False},          # sin `criterio` en la respuesta, la lista es la de siempre
            {'llegada': True, 'criterio': True}])
        self.assertEqual(self.r['tope'], ['10:25', '10:30', '10:30'])

    def test_textos_en_los_tres_idiomas(self):
        x = self.r['textos']
        self.assertEqual(x['es'], ['Llegar antes de las 10:30', 'Mejor ruta', 'Menos transbordos', 'Menos distancia a pie', 'Llegada más temprano',
                                   'Llegar a las…', 'Hora de llegada'])
        for lengua in ('eu', 'en'):
            self.assertTrue(all(a != b for a, b in zip(x[lengua], x['es'])), (lengua, x[lengua]))
            self.assertIn('10:30', x[lengua][0])
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        menu = html.split('id="adv-ruta-menu"')[1].split('</details>')[0]
        self.assertIn('<fieldset class="adv-ruta" id="adv-ruta">', menu, 'un grupo de radio con su nombre (legend)')
        self.assertIn('<legend class="adv-ruta-titulo">Opciones de ruta</legend>', menu)
        self.assertEqual(re.findall(r'type="radio" name="adv-criterio" value="(\w+)"', menu), ['mejor', 'transbordos', 'a_pie', 'llegada'])
        self.assertEqual(menu.count('class="adv-check" aria-hidden="true">✓<'), 4, 'el check se ve; el lector anuncia «marcado» del radio')
        self.assertIn('data-cuando="llegada"', html)

    def test_con_un_filtro_ninguna_etiqueta_lo_contradice_y_equilibrada_es_verdad(self):
        e = self.r['etiquetas']
        self.assertEqual(e['mejor'], ['Más rápida', 'Equilibrada', 'Menos a pie'])
        self.assertEqual(e['dominada'], '', '«Equilibrada» no, si otra llega antes y anda menos')
        self.assertEqual(e['sola'], '', 'sola en la lista no es «equilibrada» frente a nada')
        for c, etqs in e['filtro'].items():
            self.assertNotIn('Equilibrada', etqs, c)
            self.assertEqual(etqs, ['Más rápida', '', 'Menos a pie'], c)
        self.assertEqual(e['filaMejor'], 'Equilibrada')

    def test_llegada_antes_de_las_4_no_se_pide_y_dice_que_busques_por_salida(self):
        tp = self.r['temprana']
        self.assertEqual(tp['casos'], [True, True, False, False, False])
        self.assertFalse(tp['salida'], 'salir a las 03:00 sí se pide')
        self.assertFalse(tp['sinMomento'])
        self.assertEqual(tp['texto'], {'es': 'Para llegar antes de las 04:00, busca por hora de salida.',
                                       'eu': '04:00 baino lehen iristeko, bilatu irteteko orduaren arabera.',
                                       'en': 'To arrive before 04:00, search by departure time.'})
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        antes = js.split('/api/plan/planificar?')[0]
        self.assertIn('if (llegadaMuyTemprana(m)) { nota(textoLlegadaTemprana); return; }', antes, 'se corta antes de pedir')
        self.assertIn("r.status === 422 && m.llegada ? textoLlegadaTemprana()", js, 'y si aun así llega un 422, el mismo texto')

    def test_planifica_pide_con_el_criterio_elegido(self):
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertRegex(js, r'consultaPlan\([^)]*\), valor\(v\.hasta, coords\), m, ruta\.criterio\)')
        self.assertRegex(js, r"import \{ crearOpcionesRuta, horaTope, cumple[^}]*\} from './opcionesruta.js';")


if __name__ == '__main__':
    unittest.main()
