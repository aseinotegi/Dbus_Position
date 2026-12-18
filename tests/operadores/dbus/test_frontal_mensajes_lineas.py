"""#391 (orden de la dirección, punto 4): la ficha de una línea sin mensajes secundarios. Se ejecuta lineas.js en Node con un DOM
mínimo: mientras carga, esqueleto (el texto, solo para el lector); sin ubicación, «Cerca de ti» no se enseña ni pide nada («Activa la
ubicación…», «Buscando tus paradas…» fuera), pero el bloque queda oculto en la ficha y el refresco lo pinta cuando llega la ubicación."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const dir = process.argv[2];
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, a, b, p = {}) => t(n === 1 ? a : b, { n, ...p });
globalThis.localStorage = { getItem: () => null, setItem() {} };
const nodos = {}, cambios = [];
const nodo = (q) => (nodos[q] ||= { innerHTML: '', scrollTop: 0, onclick: null, hidden: false, dataset: {}, addEventListener() {},
  querySelectorAll: () => [], querySelector: () => null, focus() {}, set outerHTML(v) { cambios.push(v); } });
globalThis.document = { querySelector: nodo, querySelectorAll: () => [], hidden: false,
  body: { classList: { toggle() {} }, dataset: { vista: 'lineas' } }, activeElement: null };
const l = await import(dir + '/lineas.js');
const sentido = (dist) => ({ destino: 'Amara', parada: { id: 'dbus:1', nombre: 'Boulevard', distancia_m: dist },
  proximas: [{ minutos: 3, tiempo_real: true, viaje: 'v1', destino: 'Amara' }] });
const ficha = { operador: 'dbus', linea: 'E5', nombre: 'Amara ↔ Boulevard', grupo: 'dbus', operador_nombre: 'Dbus',
  sentidos: [{ destino: 'Amara', paradas: [{ id: 'dbus:1', nombre: 'Boulevard', proximas: [] }] }] };
let fav = { operador: 'dbus', linea: 'E5', sentidos: [sentido(20)] }, cargando = null;
globalThis.fetch = async (u) => {
  if (String(u).includes('/api/plan/linea')) { cargando = nodos['#vl-cuerpo'].innerHTML; return { ok: true, status: 200, json: async () => ficha }; }
  return { ok: true, status: 200, json: async () => ({ favoritas: [fav] }) };
};
const estado = { avisos: [], fav: [], yo: null };
const lin = l.crearLineas({ estado, L: {}, vl: { listas: {}, favoritas: [], filtro: '', horarios: {} },
  lm: { esFavorita: () => false, verLineaEnMapa() {} }, favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} },
  horarios: { htmlHorario: () => '', pintarHorario() {}, activarHorario() {} }, verGrupo: () => true,
  fuera: { abrirVista() {}, htmlEstacionesBici: () => '', hayEstacionesBici: () => false, cargarEstacionesBici() {} } });
const r = {};
await lin.abrirLinea('dbus', 'E5');
r.cargando = cargando;
r.sinUbicacion = nodos['#vl-cuerpo'].innerHTML;
estado.yo = { lat: 43.3183, lon: -1.9812 };          // llega la ubicación: el siguiente refresco pinta «Cerca de ti»
await lin.refrescarCerca();
r.alLlegar = [...cambios];
await lin.refrescarCerca();                          // con lo mismo, no se vuelve a tocar el bloque
r.sinCambio = cambios.length;
fav = { operador: 'dbus', linea: 'E5', sin_servicio: true, sentidos: [] };
estado.yo = null;
await lin.abrirLinea('dbus', 'E5');
r.sinServicio = nodos['#vl-cuerpo'].innerHTML;
console.log(JSON.stringify(r));
process.exit(0);
"""


class TestMensajesFichaLinea391(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestMensajesFichaLinea391._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar lineas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'mensajes.mjs'
                guion.write_text(ARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestMensajesFichaLinea391._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestMensajesFichaLinea391._salida

    def test_mientras_carga_la_ficha_hay_esqueleto_y_el_texto_solo_para_el_lector(self):
        html = self.s['cargando']
        self.assertIn('<p class="sr">Cargando la línea…</p>', html)
        self.assertIn('class="esqueleto"', html)
        self.assertNotIn('<p class="vl-nota">Cargando la línea…', html)

    def test_sin_ubicacion_cerca_de_ti_no_se_ensena_ni_pide_nada(self):
        html = self.s['sinUbicacion']
        for quitado in ('Activa la ubicación', 'Buscando tus paradas', 'Cerca de ti'):
            self.assertNotIn(quitado, html)
        self.assertIn('<div class="vl-cerca" hidden></div>', html, 'el bloque queda, oculto, para que el refresco lo encuentre')
        self.assertIn('Hoy no tiene servicio.', self.s['sinServicio'], 'lo que avisa de algo se queda')

    def test_al_llegar_la_ubicacion_el_refresco_pinta_cerca_de_ti_una_sola_vez(self):
        self.assertEqual(len(self.s['alLlegar']), 1)
        self.assertIn('Cerca de ti', self.s['alLlegar'][0])
        self.assertIn('Boulevard', self.s['alLlegar'][0])
        self.assertNotIn(' hidden', self.s['alLlegar'][0].split('>')[0])
        self.assertEqual(self.s['sinCambio'], 1, 'con los mismos datos no se vuelve a pintar el bloque (foco y scroll intactos)')


if __name__ == '__main__':
    unittest.main()
