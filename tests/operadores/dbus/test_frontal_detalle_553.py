"""#553 (dirección): el detalle de un viaje en «Ir» estaba saturado. Pasa a ser una cronología limpia, como Google Maps pero con lo de
Garaiz: la fila abierta deja la salida y, debajo, tres líneas: la duración en grande, la llegada y las fichas («andar 13 › [35] › andar 4»),
sin repetir nada (probador: la hora y la parada de subida, los metros y «→ destino» salían dos veces); y una
fila por cosa con la hora a la derecha: la salida, «Camina N min (X m)», la parada de subida con la hora en grande y, dentro de la barra
del color de la línea, la línea y el sentido, si es en directo, con retraso o según horario y «en N min»; las paradas que se pasan,
plegadas en «N paradas (M min)» (al tocarlas, las intermedias que manda el planificador en `intermedias`); la parada de bajada con su
hora, el siguiente paseo y la llegada. Se quita el operador. Se quedan los avisos que protegen: festivo estimado, alcance, acceso a la
estación y «aprox.» de Renfe. Un paseo de relleno (< 50 m y ≤ 1 min) no lleva fila. Al abrirla, la opción sube arriba de la hoja (la 3.ª se abría fuera de la vista).
Con datos reales del planificador (humo/planes-486.json, Ibaeta → Miramon)."""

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
const dir = process.argv[2], PLANES = JSON.parse(readFileSync(dir + '/humo/planes-486.json', 'utf8'));
const caja = { localStorage: { getItem: () => null }, navigator: { languages: ['es'] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
vm.createContext(caja);
vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => readFileSync(dir + '/' + f, 'utf8')).join('') + '\n;globalThis.__dic = { eu: EU, en: EN };', caja);
const DIC = { es: {}, ...caja.__dic };
globalThis.idioma = 'es';
globalThis.t = (k, p) => { let s = DIC[globalThis.idioma][k] || k; if (p) s = s.replace(/\{(\w+)\}/g, (_, a) => p[a] ?? ''); return s; };
const v = await import(dir + '/viaje.js');
const en = (l, f) => { globalThis.idioma = l; try { return f(); } finally { globalThis.idioma = 'es'; } };
const tres = (f) => Object.fromEntries(['es', 'eu', 'en'].map((l) => [l, en(l, f)]));
// lo que no se ve: lo del lector y «Hora de salir pasada» mientras no aplica (oculta en su sitio)
const visible = (h) => h.replace(/<span class="(sr|vj-pasada)"[^>]*>[^<]*<\/span>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const bloque = (h, c) => { const m = h.match(new RegExp(`<(p|div) class="${c}"[^>]*>([\\s\\S]*?)</\\1>`)); return m ? visible(m[2]) : null; };
const filas = (h) => [...h.split('<ol class="adv-pasos vj-crono">')[1].matchAll(/<li class="([^"]+)"[^>]*>([\s\S]*?)<\/li>(?=\s*(<li class=|<\/ol>\s*<button))/g)]
  .map((m) => [m[1], visible(m[2])]);
// Ibaeta → Miramon, lunes 14:17: la «cercana», bus 33 y bus 17 con un paseo entre medias; reloj a las 14:20
const momento = { fecha: '2026-12-21', hora: '14:17' }, ya = { fecha: '2026-12-21', hora: '14:20' };
const [uno, dos] = PLANES.ibaeta.itinerarios;
const det = (it, extra = {}) => v.htmlDetalle({ ...it, ...extra }, 'Miramon', false, momento, 'Ubicación actual', ya);
const conTramo = (it, k, cambio) => ({ ...it, tramos: it.tramos.map((x, i) => (i === k ? { ...x, ...cambio } : x)) });
const pie = (salida, llegada, minutos, metros) => ({ tipo: 'pie', salida, llegada, minutos, metros, desde: { id: 'origen', nombre: 'casa' }, hasta: { id: 'destino', nombre: 'Destino' } });
const andando = { salida: '14:17', llegada: '14:42', duracion_min: 25, transbordos: 0, tramos: [pie('14:17', '14:42', 25, 1900)] };
console.log(JSON.stringify({
  cab: tres(() => ({ dura: bloque(det(uno), 'vj-dura'), fichas: bloque(det(uno), 'vj-fichas'),
    pasada: /<p class="vj-fichas">[\s\S]*<span class="vj-pasada" aria-hidden="true">Hora de salir pasada<\/span><\/p>/.test(det(uno)), pasadaAndando: /vj-pasada/.test(det(andando)),
    oidas: (det(uno).split('vj-fichas')[1].split('</p>')[0].match(/<span class="sr">([^<]*)<\/span>/g) || []).map((x) => x.replace(/<[^>]+>/g, '')) })),
  filas: tres(() => filas(det(uno))),
  transbordo: filas(det(dos)).map((f) => f[0]), barras: (det(dos).match(/<li class="adv-bus" style="--c:#[0-9a-f]{6}">/gi) || []).length,
  dentro: tres(() => bloque(det(uno), 'vj-dentro')),
  plegadas: (() => { const h = det(uno); return { resumen: (h.match(/<summary>([^<]*)<\/summary>/) || [])[1], cerradas: /<details class="vj-paradas">/.test(h),
    intermedias: (h.split('<details')[1]?.match(/<li>/g) || []).length }; })(),
  sinIntermedias: (() => { const h = det(conTramo(uno, 1, { intermedias: undefined })); return { details: /<details/.test(h), texto: bloque(h, 'vj-paradas') }; })(),
  html: det(uno),
  festivo: tres(() => [bloque(det(conTramo(uno, 1, { servicio_estimado: 'festivo' })), 'vj-aviso'), bloque(det(uno), 'vj-aviso')]),
  alcance: bloque(det(uno, { alcance: { parada_cercana: 'Pakea', parada_alcance: 'Arriola 32', paso_cercana: '14:25' } }), 'vj-alcance'),
  retraso: bloque(det(conTramo(uno, 1, { tiempo_real: true, retraso_salida_min: 4 })), 'vj-estado'),
  directo: bloque(det(conTramo(uno, 1, { tiempo_real: true, retraso_salida_min: 0 })), 'vj-estado'),
  falta: [v.textoFalta('14:20', momento, ya), v.textoFalta('15:20', momento, ya), v.textoFalta('15:21', momento, ya), v.textoFalta('14:19', momento, ya)],
  aprox: (() => { const h = v.htmlDetalle(uno, 'Miramon', true, momento, '', ya); return { dura: bloque(h, 'vj-dura'), origen: filas(h)[0], fin: filas(h).at(-1) }; })(),
  aproxAndando: bloque(v.htmlDetalle(andando, 'Miramon', true, momento, '', ya), 'vj-dura'),
  // un paseo de relleno (≤ 50 m y ≤ 1 min: cruzar a la parada de al lado) no lleva fila ni ficha; el acceso a la estación, siempre
  relleno: (() => { const it = conTramo(dos, 2, { minutos: 1, metros: 20 }), h = det(it);
    return { filas: filas(h).map((f) => f[0]), fichas: bloque(h, 'vj-fichas'), corto: v.relleno({ tipo: 'pie', minutos: 1, metros: 60 }), acceso: v.relleno({ tipo: 'acceso', minutos: 0 }) }; })(),
  andando: tres(() => ({ fichas: bloque(det(andando), 'vj-fichas'), filas: filas(det(andando)) })),
}));
"""


class TestDetalleCronologia553(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.error = None
        node = shutil.which('node')
        if not node:
            cls.error = 'falta node'
            return
        with tempfile.TemporaryDirectory() as tmp:
            arnes = Path(tmp) / 'arnes.mjs'
            arnes.write_text(ARNES, encoding='utf-8')
            r = subprocess.run([node, str(arnes), str(FRONTAL)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            cls.error = r.stderr[-2000:]
            return
        cls.r = json.loads(r.stdout)

    def setUp(self):
        if self.error:
            self.fail(self.error)

    def test_cabecera_duracion_y_llegada_en_una_linea_y_las_fichas(self):
        c = self.r['cab']
        self.assertEqual([c['es']['dura'], c['es']['fichas']], ['41 min · Llegada 14:58', '13 › 35 › 4'], 'probador: dos líneas, no tres (40 px)')
        self.assertEqual(c['eu']['dura'], '41 min · Iritsiera 14:58')
        self.assertEqual(c['en']['dura'], '41 min · Arrival 14:58')
        self.assertTrue(c['es']['pasada'], '«Hora de salir pasada» tiene su sitio a la derecha de las fichas (oculto; planifica.js lo enciende)')
        self.assertFalse(c['es']['pasadaAndando'], 'andando no caduca')
        self.assertEqual(c['es']['oidas'], ['13 min a pie', '4 min a pie'], 'las fichas de andar se oyen con su unidad')
        self.assertEqual(c['eu']['oidas'], ['13 min oinez', '4 min oinez'])

    def test_una_cosa_por_fila_con_la_hora_a_la_derecha(self):
        f = self.r['filas']
        self.assertEqual(f['es'], [['vj-punto vj-origen', 'Ubicación actual 14:17'], ['adv-pie', 'Camina 13 min (1,0 km)'],
                                   ['adv-bus', 'Arriola 32 - Igerilekuak / Piscinas 14:30 35 hacia Antiguo-Aiete-Ospitaleak horario en 10 min '
                                    '22 paradas (24 min) ' + ' '.join(
                                        ['Pakea', 'Arriola 15', 'Elhuyar Plaza', 'Majisteritza', 'Zumalakarregi 21', 'Esklabak', 'Pío Baroja 4',
                                         'Pío Baroja 10', 'Melodi-Pío Baroja', 'Lazkano 41', 'Lazkano 3', 'La Cumbre', 'Izaburu', 'Munto',
                                         'Aiete jauregia I / Palacio Aiete I', 'Oriamendi-Etxadi', 'Oriamendi 20', 'Oriamendi 60', 'Oriamendi 86',
                                         'Oriamendi 112', 'Mikeletegi 6']) + ' Mikeletegi 12 14:54'],
                                   ['adv-pie', 'Camina 4 min (300 m)'], ['vj-punto adv-fin', 'Miramon 14:58']])
        self.assertEqual(f['eu'][1][1], 'Oinez 13 min (1,0 km)')
        self.assertIn('35 Antiguo-Aiete-Ospitaleak aldera ordutegia 10 min barru 22 geltoki (24 min)', f['eu'][2][1])
        self.assertEqual(f['en'][1][1], 'Walk 13 min (1,0 km)')
        self.assertIn('35 to Antiguo-Aiete-Ospitaleak scheduled in 10 min 22 stops (24 min)', f['en'][2][1])

    def test_con_transbordo_cada_vehiculo_con_su_barra_y_el_paseo_entre_medias(self):
        self.assertEqual(self.r['transbordo'], ['vj-punto vj-origen', 'adv-pie', 'adv-bus', 'adv-pie', 'adv-bus', 'vj-punto adv-fin'],
                         'los 31 m del final, de relleno, no llevan fila')
        self.assertEqual(self.r['barras'], 2, 'cada vehículo lleva el color de su línea')

    def test_las_paradas_intermedias_van_plegadas(self):
        p = self.r['plegadas']
        self.assertEqual(p['resumen'], '22 paradas (24 min)')
        self.assertTrue(p['cerradas'], 'plegadas por defecto: <details> sin «open»')
        self.assertEqual(p['intermedias'], 21)
        s = self.r['sinIntermedias']
        self.assertFalse(s['details'], 'sin la lista, nada que desplegar')
        self.assertEqual(s['texto'], '22 paradas (24 min)')

    def test_se_quita_el_operador(self):
        self.assertNotIn('Dbus', visible(self.r['html']))

    def test_los_avisos_que_protegen_se_quedan_en_una_linea_corta(self):
        f = self.r['festivo']
        self.assertEqual(f['es'], ['Festivo, horario estimado', None], 'solo cuando aplica')
        self.assertEqual(f['eu'][0], 'Jaieguna, ordutegi estimatua')
        self.assertEqual(f['en'][0], 'Holiday, estimated timetable')
        self.assertEqual(self.r['alcance'], 'En Pakea pasa a las 14:25, antes de que llegues; lo alcanzas en Arriola 32')

    def test_en_directo_con_retraso_u_horario_y_en_cuanto_sale(self):
        self.assertEqual(self.r['retraso'], 'con retraso en 10 min')
        self.assertEqual(self.r['directo'], 'en directo en 10 min')
        self.assertEqual(self.r['falta'], ['ahora', 'en 60 min', '', ''], 'pasado o a más de una hora, nada')

    def test_desde_la_zona_aproximada_ni_duracion_ni_hora_de_salir(self):
        a = self.r['aprox']
        self.assertEqual(a['dura'], 'Llegada 14:58', 'sin duración, la llegada del bus sí')
        self.assertEqual(a['origen'], ['vj-punto vj-origen', 'Salida'], 'la hora de salir sale del paseo inventado (Q43)')
        self.assertEqual(a['fin'], ['vj-punto adv-fin', 'Miramon 14:58'], 'la llegada del bus sí se sabe')
        self.assertIsNone(self.r['aproxAndando'], 'andando desde ±5 km, la llegada no se sabe')

    def test_los_paseos_de_relleno_no_llevan_fila_ni_ficha(self):
        r = self.r['relleno']
        self.assertEqual(r['filas'], ['vj-punto vj-origen', 'adv-pie', 'adv-bus', 'adv-bus', 'vj-punto adv-fin'])
        self.assertEqual(r['fichas'], '5 › 33 › 17')
        self.assertFalse(r['corto'], 'a 60 m ya es un paseo')
        self.assertFalse(r['acceso'], 'el acceso a la estación nunca es relleno')

    def test_todo_andando(self):
        a = self.r['andando']
        self.assertEqual(a['es']['fichas'], '25')
        self.assertEqual(a['es']['filas'], [['vj-punto vj-origen', 'Ubicación actual 14:17'], ['adv-pie', 'Camina 25 min (1,9 km)'],
                                            ['vj-punto adv-fin', 'Miramon 14:42']])
        self.assertEqual(a['en']['filas'][1][1], 'Walk 25 min (1,9 km)')

    def test_en_n_min_se_repinta_con_la_revision_y_las_paradas_se_tocan_con_el_dedo(self):
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertRegex(js, r"querySelectorAll\('#adv-lista \.vj-en'\)\.forEach\(\(e\) => \{ e\.textContent = textoFalta\(")
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.vj-paradas summary \{[^}]*min-height: 44px')

    def test_al_abrirla_la_opcion_sube_arriba_y_la_fila_no_repite_la_cronologia(self):
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertRegex(js, r"v\.desplazar = false; const ir = \(\) => \$p\(`#adv-fila-\$\{i\}`\)\?\.scrollIntoView\(\{ block: 'start' \}\)")
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('.adv-fila[aria-expanded="true"] :is(.adv-dura, .adv-que, .adv-llega, .adv-alcance) { display: none; }', css)
        # probador: la fila abierta dejaba arriba la hora de salida sola, con hueco (≈ 90 px); se queda en su ⌄, arriba a la derecha
        self.assertRegex(css, r'\.adv-fila\[aria-expanded="true"\] \{ position: absolute; top: 0; right: 0;[^}]*height: 48px;')
        self.assertIn('.adv-fila[aria-expanded="true"] .adv-hora { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }', css)
        self.assertRegex(js, r"\$p\(`#adv-det-\$\{b\.dataset\.i\} \.vj-pasada`\);[^\n]*\n\s*aviso\?\.classList\.toggle\('si', pasada\);")
        self.assertIn('.vj-pasada:not(.si) { visibility: hidden; }', css, 'el aviso ocupa su sitio siempre: encenderlo no mueve nada (#247)')


def visible(h):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', h)).strip()


if __name__ == '__main__':
    unittest.main()
