"""#317 (premios c2): durante la repetición (una grabación que corre a su ritmo) la app no puede decir «en directo». La hora
que trae datos se rotula «grabación» (la palabra de la franja) y el marcador de aciertos sale en la lengua elegida, no siempre en castellano. Se
ejecutan salidas.js y datos.js de verdad en Node, con los textos cargados como en index.html."""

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
  marcador: d.htmlMarcador(sim), espera: d.htmlMarcador(espera),
  pildora: { grabada: sg.textosPildora(seg, { enVivo: true, repeticion: modo === 'simulacion', grabacion: s.enRepeticion() }).etiqueta,
    directo: sg.textosPildora(seg, { enVivo: true }).etiqueta },
}));
"""

DIRECTO = {'es': 'en directo', 'eu': 'zuzenean', 'en': 'live'}
GRABADO = {'es': 'grabación', 'eu': 'grabazioa', 'en': 'recording'}   # la palabra de la franja («Grabación, no es en directo»)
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
    def test_en_la_repeticion_la_hora_con_datos_es_grabacion_nunca_en_directo(self):
        for modo in ('simulacion', 'reproduccion'):
            for lengua in ('es', 'eu', 'en'):
                with self.subTest(modo=modo, lengua=lengua):
                    et = ejecutar(self, lengua, modo)['etiqueta']
                    self.assertNotIn('etq-directo', et)
                    self.assertNotIn(f'>{DIRECTO[lengua]}<', et, 'una grabación no es «en directo»')
                    self.assertIn(f'>{GRABADO[lengua]}<', et)
        for lengua in ('es', 'eu', 'en'):
            with self.subTest(modo='directo', lengua=lengua):
                et = ejecutar(self, lengua, 'directo')['etiqueta']
                self.assertIn('etq-directo', et, 'en directo sigue diciendo «en directo»')
                self.assertIn(f'>{DIRECTO[lengua]}<', et)

    def test_la_pildora_de_seguir_dice_grabacion_en_la_repeticion(self):
        # Revisor de #445: la píldora decía «en directo» con el bus de la grabación
        for modo in ('simulacion', 'reproduccion'):
            with self.subTest(modo=modo):
                p = ejecutar(self, 'es', modo)['pildora']
                self.assertEqual(p['grabada'], 'grabación', 'el bus dibujado sale de una grabación')
                self.assertEqual(p['directo'], 'en directo', 'sin repetición, nada cambia')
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
