"""#317 (premios c2): durante la repetición (una grabación que corre a su ritmo) los buses del mapa son una grabación, pero las
horas del planificador son de ahora. Lo grabado (la ficha que sirve el mapa, la píldora de Seguir) dice «grabación», lo de ahora
sigue diciendo «en directo», la franja lo aclara y el marcador de aciertos sale en la lengua elegida. Se ejecutan salidas.js,
datos.js y seguir.js de verdad en Node, con los textos cargados como en index.html."""

import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs'), url = await import('node:url');
const [dir, idioma, modo] = process.argv.slice(2);
globalThis.localStorage = { getItem: (k) => (k === 'plataforma.idioma' ? idioma : null), setItem() {} };
Object.defineProperty(globalThis, 'navigator', { value: { languages: [idioma] }, configurable: true });
globalThis.document = { documentElement: { dataset: {}, classList: { add() {} } } };
const textos = ['i18n-eu.js', 'i18n-en.js', 'i18n.js'].filter((f) => fs.existsSync(dir + '/' + f));
for (const f of textos) vm.runInThisContext(fs.readFileSync(dir + '/' + f, 'utf8')
  + '\n;if (typeof t === "function") Object.assign(globalThis, { t, tn });', { filename: f });
globalThis.estado = { datos: { modo } };
const s = await import(url.pathToFileURL(dir + '/salidas.js'));
const d = await import(url.pathToFileURL(dir + '/datos.js'));
const sg = await import(url.pathToFileURL(dir + '/seguir.js'));
const seg = { linea: '28', destino: 'Amara', minutos: 4, hora: '10:04' };
const met = (e, p) => ({ n: 40, error_medio_s: e, dentro_2min: p });
const marcador = { pendientes: 1234, total: { gps: met(70, .8), dbus: met(130, .6), horario: met(200, .4) },
  antelacion: { '0-5 min': { gps: met(40, .9), dbus: met(90, .7) } },
  ultimos: [{ linea: '28', parada: 'Easo', real: '2026-12-18T09:00:00Z', antelacion_min: 5, errores: { gps: 30, dbus: -90, horario: 200 } }] };
const sim = { simulacion: { vuelta: 2, marcador } };
const espera = { simulacion: { vuelta: 1, marcador: { ...marcador, total: { ...marcador.total, gps: { n: 0 } } } } };
console.log(JSON.stringify({
  etiqueta: s.etiquetaSalida({ tiempo_real: true, retraso_s: 0, minutos: 5 }),
  grabada: s.etiquetaSalida({ tiempo_real: true, retraso_s: 0, minutos: 5, grabada: true }),
  franja: d.avisosModo({ modo, ritmo: 10, fuentes: {}, gtfs: { disponible: true }, simulacion: { inicio_utc: '2026-12-14T06:30:00Z', fin_utc: '2026-12-14T09:30:00Z' } },
    null, Date.parse('2026-12-14T07:12:00Z'), t).avisos,
  modo: d.htmlModo(['Buses <b>', 'Horas']),
  marcador: d.htmlMarcador(sim), espera: d.htmlMarcador(espera),
  pildora: { grabada: sg.textosPildora(seg, { enVivo: true, repeticion: modo === 'simulacion', grabacion: s.enRepeticion() }).etiqueta,
    cuando: sg.textosPildora(seg, { enVivo: true, repeticion: true, grabacion: true }, 'Amara').cuando,
    directo: sg.textosPildora(seg, { enVivo: true }).etiqueta },
}));
"""

ACLARACION = {'es': 'Horas y viajes: de ahora', 'eu': 'Orduak eta bidaiak: oraingoak', 'en': 'Times and trips: current'}
GRABACION = {'es': 'Buses del mapa: grabación del lun. 14/12, 08:12 (×10)', 'eu': 'Mapako autobusak: al. 14/12, 08:12ko grabazioa (×10)',
             'en': 'Map buses: recorded on Mon 14/12 at 08:12 (×10)'}
DIRECTO = {'es': 'en directo', 'eu': 'zuzenean', 'en': 'live'}
GRABADO = {'es': 'grabación', 'eu': 'grabazioa', 'en': 'recording'}   # la palabra de lo grabado
# Trozos del marcador que antes salían siempre en castellano
CASTELLANO = ('Nuestra previsión', 'Solo horario', 'Método', 'Error medio', 'Acierta a', 'llegadas comparadas', 'vuelta 2',
              'Por antelación', 'frente a', 'Últimas llegadas', 'pasó', 'nosotros', 'previsiones esperando')


def ejecutar(test, idioma, modo):
    node = shutil.which('node')
    test.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL), idioma, modo], capture_output=True, text=True, timeout=60, check=False)
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestRepeticionSinDirecto317(unittest.TestCase):
    def test_en_la_repeticion_solo_lo_grabado_dice_grabacion(self):
        # Vuelta 3 (#445): las horas del planificador (Cerca, fichas, Tus líneas) son de ahora también en la repetición: «en directo».
        # Solo lo que sale de la grabación (/api/parada) dice «grabación»
        for modo in ('simulacion', 'reproduccion'):
            for lengua in ('es', 'eu', 'en'):
                with self.subTest(modo=modo, lengua=lengua):
                    r = ejecutar(self, lengua, modo)
                    self.assertNotIn('etq-grabado', r['etiqueta'], 'una hora de ahora no es una grabación')
                    self.assertIn(f'>{DIRECTO[lengua]}<', r['etiqueta'])
                    self.assertNotIn('etq-directo', r['grabada'])
                    self.assertIn(f'>{GRABADO[lengua]}<', r['grabada'], 'lo grabado no es «en directo»')
        for lengua in ('es', 'eu', 'en'):
            with self.subTest(modo='directo', lengua=lengua):
                r = ejecutar(self, lengua, 'directo')
                for et in (r['etiqueta'], r['grabada']):
                    self.assertIn('etq-directo', et, 'fuera de la repetición, todo sigue diciendo «en directo»')
                    self.assertIn(f'>{DIRECTO[lengua]}<', et)
        cerca = (FRONTAL / 'cerca.js').read_text(encoding='utf-8')
        self.assertIn('${etiquetaSalida(x)}', cerca, 'Cerca, con horas del planificador, sin `grabada`')
        paradas = (FRONTAL / 'paradas.js').read_text(encoding='utf-8')
        self.assertIn("const x = { ...g.pasos[0], grabada: true }", paradas, 'la ficha que sirve el mapa (/api/parada) es de la grabación')

    def test_la_franja_aclara_que_es_grabacion_y_que_es_de_ahora(self):
        # Probador de #445: empieza por lo que separa (antes, «Grabación, no es en directo», que chocaba con el «en directo» de Cerca)
        # y el reloj de la grabación no se llama «ahora»
        for lengua in ('es', 'eu', 'en'):
            with self.subTest(lengua=lengua):
                franja = ejecutar(self, lengua, 'simulacion')['franja']
                self.assertEqual(franja[:2], [GRABACION[lengua], ACLARACION[lengua]])

    def test_el_humo_cuenta_las_lineas_de_la_franja_sin_line_height(self):
        # Revisor de #465: contaba dividiendo entre `line-height`; con «normal» daba NaN, `NaN > 2` es falso y el humo salía en verde
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('JS_LINEAS_FRANJA = """', humo, 'el humo cuenta las líneas de la franja')
        js = humo[humo.index('JS_LINEAS_FRANJA = """'):]
        js = js[:js.index('"""', 25)]
        self.assertIn('getClientRects()', js, 'las líneas, contadas en el texto pintado')
        self.assertNotIn('lineHeight', js)

    def test_la_franja_se_parte_entre_los_avisos(self):
        # Probador de #465: se partía donde caía el ancho; «(×10)» empezaba la línea de «de ahora» y parecía que las horas iban aceleradas.
        # Un bloque por aviso (en el móvil, cada uno en su línea); el «·», oculto para el lector de pantalla, que los lee seguidos
        # Revisor de #465: con el «·» oculto al lector y sin espacio, oía «(×10)Horas y viajes»: un punto solo para el lector, en cualquier ancho
        self.assertEqual(ejecutar(self, 'es', 'simulacion')['modo'], '<span class="modo-parte">Buses &lt;b&gt;</span>'
                         '<span class="modo-sep" aria-hidden="true"> · </span><span class="sr">. </span><span class="modo-parte">Horas</span>')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn("oido = pag.locator('#modo').aria_snapshot()", humo, 'el humo mira lo que oye el lector')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('@media (max-width: 899px) { .estado-modo .modo-parte { display: block; } .estado-modo .modo-sep { display: none; } }', css)
        self.assertIn('modo.innerHTML = htmlModo(avisos);', (FRONTAL / 'datos.js').read_text(encoding='utf-8'))
        spec = importlib.util.spec_from_file_location('humo465', FRONTAL / 'humo' / 'humo.py')
        humo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(humo)
        mal = humo.lineas_franja_mal
        self.assertTrue(mal({'total': float('nan'), 'partes': [1, 1]}, 360), 'lo que no es un número es un fallo')
        self.assertTrue(mal({'total': 2, 'partes': [2, 1]}, 360), 'a 360, la primera mitad en una línea')
        self.assertTrue(mal({'total': 2, 'partes': [1, 2]}, 390), 'la segunda mitad, en una línea')
        self.assertTrue(mal({'total': 1, 'partes': [1]}, 360), 'dos bloques en el móvil')
        self.assertFalse(mal({'total': 2, 'partes': [1, 1]}, 360))
        self.assertFalse(mal({'total': 3, 'partes': [2, 1]}, 320), 'a 320, el corte dentro de la primera mitad')
        self.assertTrue(mal({'total': 3, 'partes': [1, 2]}, 320))
        self.assertTrue(mal({'total': 3, 'partes': [1, 1]}, 1280), 'en pantalla ancha, dos líneas como mucho')
        self.assertFalse(mal({'total': 1, 'partes': [1, 1]}, 1280))

    def test_la_pildora_de_seguir_dice_grabacion_en_la_repeticion(self):
        # Revisor de #445: la píldora decía «en directo» con el bus de la grabación
        for modo in ('simulacion', 'reproduccion'):
            with self.subTest(modo=modo):
                p = ejecutar(self, 'es', modo)['pildora']
                self.assertEqual(p['grabada'], 'grabación', 'el bus dibujado sale de una grabación')
                self.assertEqual(p['directo'], 'en directo', 'sin repetición, nada cambia')
                self.assertEqual(p['cuando'], 'Amara', '«grabación» no acompaña a una hora: los minutos de la fila son de ahora')
        seguir = (FRONTAL / 'seguir.js').read_text(encoding='utf-8')
        self.assertIn("etiqueta: sg.sinPosicion ? (enRepeticion() ? 'grabación' : 'en directo') : 'horario'", seguir, 'tampoco sin recorrido')

    def test_el_marcador_sale_en_la_lengua_elegida(self):
        for lengua in ('eu', 'en'):
            with self.subTest(lengua=lengua):
                r = ejecutar(self, lengua, 'simulacion')
                for trozo in CASTELLANO:
                    self.assertNotIn(trozo, r['marcador'] + r['espera'], f'{lengua}: «{trozo}» sigue en castellano')
        en = ejecutar(self, 'en', 'simulacion')
        self.assertIn('Our prediction', en['marcador'])
        self.assertIn('1,234 predictions waiting', en['espera'], 'los números con el separador de la lengua')
        es = ejecutar(self, 'es', 'simulacion')
        self.assertIn('Nuestra previsión', es['marcador'])
        self.assertIn('1234 previsiones esperando', es['espera'].replace('.', ''))

    def test_el_titulo_del_marcador_no_dice_simulacion_y_esta_traducido(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('Acierto de las previsiones en esta simulación', html)
        self.assertIn('<summary>Acierto de las previsiones en esta repetición</summary>', html)
        for f in ('i18n-eu.js', 'i18n-en.js'):
            self.assertIn("'Acierto de las previsiones en esta repetición':", (FRONTAL / f).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
