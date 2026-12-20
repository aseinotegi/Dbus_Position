"""#486 (dirección): «Ir» mandaba andar casi un kilómetro sin decir por qué. El planificador da ahora a cada opción su `rol` (como mucho
tres, de roles distintos, la de menos a pie siempre primera) y, si el bus se alcanza andando hasta una parada posterior, `alcance`. La
lista dice por qué está cada opción con una etiqueta de texto («Menos a pie», «Más rápida», «Sale ya», «Equilibrada»), lo que se anda
en minutos y metros, y la línea «En Basotxiki pasa antes que tú (11:10); lo alcanzas en Zubiaurre 39». Sin `rol` (un planificador
anterior), todo como antes: misma etiqueta, mismo orden por llegada y ni metros ni línea nueva. Entrar y salir de una estación de
Euskotren (3 min, decisión del director) llega como tramo propio (`modo: "acceso"`): en el detalle, «3 min · bajar al andén» y «3 min ·
salir de la estación», no dentro de «a pie»; en la fila, suma a lo que se anda; sin esos tramos, el detalle de siempre."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# viaje.js de verdad, con los diccionarios de verdad; el viaje del director (casa → Zurriola, domingo 20/12 a las 11:04)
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
const v = await import(dir + '/viaje.js');

const lugar = (nombre) => ({ id: nombre, nombre, lat: 43.31, lon: -1.96 });
const pie = (salida, llegada, minutos, metros, desde = 'origen', hasta = 'destino') => ({ tipo: 'pie', salida, llegada, minutos, metros, desde: lugar(desde), hasta: lugar(hasta), trazo: [] });
const bus = (salida, llegada, linea, desde, hasta, tr = null) => ({ tipo: 'viaje', salida, llegada, linea, color: '#d62d20', operador: 'Dbus', destino_linea: 'Boulevard',
  paradas: 9, desde: lugar(desde), hasta: lugar(hasta), tiempo_real: tr, trazo: [] });
const min = (h) => { const [a, b] = h.split(':').map(Number); return a * 60 + b; };
const it = (tramos, extra = {}) => ({ salida: tramos[0].salida, llegada: tramos.at(-1).llegada, duracion_min: min(tramos.at(-1).llegada) - min(tramos[0].salida),
  transbordos: 0, etiqueta: null, tramos, ...extra });
const comoda = it([pie('11:20', '11:21', 1, 70, 'origen', 'Txara II'), bus('11:21', '11:30', '33', 'Txara II', 'Gros'), pie('11:30', '11:37', 7, 490, 'Gros')], { rol: 'menos_a_pie' });
const alcanzada = it([pie('11:04', '11:16', 12, 940, 'origen', 'Zubiaurre 39'), bus('11:16', '11:21', '8', 'Zubiaurre 39', 'Gran Vía 21'), pie('11:21', '11:27', 6, 440, 'Gran Vía 21')],
  { rol: 'mas_rapida', etiqueta: 'la más rápida', alcance: { parada_cercana_id: 'dbus:1', parada_cercana: 'Basotxiki', paso_cercana: '11:10', parada_alcance_id: 'dbus:2', parada_alcance: 'Zubiaurre 39' } });
const ya = it([pie('11:07', '11:08', 1, 70, 'origen', 'Txara II'), bus('11:08', '11:25', '9', 'Txara II', 'Ategorrieta'), pie('11:25', '11:35', 10, 700, 'Ategorrieta')], { rol: 'sale_ya' });

const visible = (h) => h.replace(/<span class="sr">[^<]*<\/span>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const pieza = (h, c) => { const m = h.match(new RegExp(`<span class="${c}"[^>]*>([\\s\\S]*?)</span>(?=\\s*(<span class="(adv-alcance|chev)"))`)); return m ? visible(m[1]) : null; };
const en = (l, f) => { globalThis.idioma = l; try { return f(); } finally { globalThis.idioma = 'es'; } };
const tres = (f) => Object.fromEntries(['es', 'eu', 'en'].map((l) => [l, en(l, f)]));
const quita = (x, ...k) => Object.fromEntries(Object.entries(x).filter(([a]) => !k.includes(a)));

// El Topo desde Intxaurrondo (#486, el director): 3 min para bajar al andén y 3 para salir de la estación, tramos propios
const acceso = (accion, estacion, salida, llegada, duracion_s = 180) => ({ tipo: 'acceso', modo: 'acceso', accion, estacion, estacion_id: 'euskotren:' + estacion,
  duracion_s, salida, llegada, desde: lugar(estacion), hasta: lugar(estacion) });
const topo = it([pie('11:00', '11:04', 4, 300, 'origen', 'Intxaurrondo'), acceso('entrar', 'Intxaurrondo', '11:04', '11:07'),
  { ...bus('11:07', '11:15', 'E2', 'Intxaurrondo', 'Amara'), operador: 'Euskotren', destino_linea: 'Lasarte-Oria' }, acceso('salir', 'Amara', '11:15', '11:18'),
  pie('11:18', '11:23', 5, 350, 'Amara')]);
const todas = [comoda, alcanzada, ya];
const fila = (x) => v.htmlFila(x, 0, todas);
console.log(JSON.stringify({
  etiquetas: Object.fromEntries(['menos_a_pie', 'mas_rapida', 'sale_ya', 'intermedia', 'a_pie', 'otra_cosa'].map((rol) => [rol, tres(() => v.etiquetaOpcion({ ...comoda, rol }, todas))])),
  // la etiqueta de la API («la más rápida») ya no manda cuando hay `rol`
  conAmbas: v.etiquetaOpcion({ ...comoda, etiqueta: 'la más rápida' }, todas),
  l3: tres(() => pieza(fila(alcanzada), 'adv-llega')),
  l3Comoda: pieza(fila(comoda), 'adv-llega'),
  alcance: tres(() => pieza(fila(alcanzada), 'adv-alcance') ?? visible((fila(alcanzada).match(/<span class="adv-alcance">([\s\S]*?)<\/span>/) || ['', ''])[1])),
  sinHora: v.textoAlcance({ alcance: { ...alcanzada.alcance, paso_cercana: undefined } }),
  horaMadrugada: v.textoAlcance({ alcance: { ...alcanzada.alcance, paso_cercana: '24:10' } }),
  alcanceRoto: [v.textoAlcance({}), v.textoAlcance({ alcance: null }), v.textoAlcance({ alcance: { parada_cercana: 'Basotxiki' } }),
    v.textoAlcance({ alcance: { parada_cercana: '', parada_alcance: 'Zubiaurre 39' } })],
  conAlcance: { clase: /class="adv-fila adv-con-alcance"/.test(fila(alcanzada)), otras: [comoda, ya].map((x) => /adv-alcance|adv-con-alcance/.test(fila(x))),
    oculta: /<span class="adv-alcance"[^>]*aria-hidden/.test(fila(alcanzada)), etiquetaOculta: /<span class="adv-etiqueta"[^>]*aria-hidden/.test(fila(alcanzada)) },
  // el planificador ordena (la de menos a pie primera, o ir andando si es corto): se respeta aunque otra llegue antes
  orden: v.ordenarOpciones([{ ...it([pie('11:04', '11:12', 8, 600)]), rol: 'a_pie' }, comoda, alcanzada]).map((x) => x.rol),
  ordenApi: v.ordenarOpciones(todas).map((x) => x.rol),
  andado: [v.andado(alcanzada), v.andado(alcanzada, true)],
  // Los totales del planificador (contrato de #486: a_pie_inicio/final/total en metros y segundos) mandan sobre la suma de los tramos
  contrato: (() => { const c = { ...alcanzada, a_pie_inicio_m: 940, a_pie_inicio_s: 752, a_pie_final_m: 400, a_pie_final_s: 320, a_pie_total_m: 1340, a_pie_total_s: 1072 };
    return { l3: pieza(v.htmlFila(c, 0, todas), 'adv-llega'), andado: [v.andado(c), v.andado(c, true)],
             roto: v.andado({ ...alcanzada, a_pie_total_m: 'x', a_pie_total_s: 1072 }) }; })(),
  acceso: {
    l3: pieza(v.htmlFila(topo, 0), 'adv-llega'),
    l3Rol: pieza(v.htmlFila({ ...topo, rol: 'menos_a_pie', a_pie_total_m: 650, a_pie_total_s: 900 }, 0), 'adv-llega'),
    placas: (v.htmlFila(topo, 0).match(/class="placa-linea"/g) || []).length, vehiculos: v.tramosVehiculo(topo).length,
    pasos: tres(() => [...v.htmlDetalle(topo, 'Amara').matchAll(/<li class="([^"]+)">([\s\S]*?)<\/li>/g)].map((m) => [m[1], visible(m[2])])),
    sinAcceso: /adv-acceso/.test(v.htmlDetalle(comoda, 'Zurriola')),
    duracionRara: v.minutosAcceso({ modo: 'acceso', salida: '11:04', llegada: '11:06' }),
    // Revisor de #488: nunca un vehículo fantasma («hacia undefined»), ni con solo `tipo: "acceso"` ni con solo `modo` (y `tipo: "pie"`)
    fantasma: (() => { const variantes = [topo, { ...topo, tramos: topo.tramos.map((x) => (x.modo === 'acceso' ? quita(x, 'modo') : x)) },
      { ...topo, tramos: topo.tramos.map((x) => (x.modo === 'acceso' ? { ...quita(x, 'duracion_s'), tipo: 'pie' } : x)) }];
      return variantes.map((x) => tres(() => { const h = v.htmlFila(x, 0) + v.htmlDetalle(x, 'Amara'), vis = visible(h);
        return [/undefined|null|NaN/.test(vis), (h.match(/class="adv-bus"/g) || []).length, (h.match(/adv-acceso/g) || []).length, v.tramosVehiculo(x).length]; })); })(),
  },
  aPie: pieza(v.htmlFila({ ...it([pie('11:04', '11:40', 36, 2500)]), caminando_m: 2500, rol: 'a_pie' }, 0), 'adv-llega'),
  soloAndar: pieza(v.htmlFila({ ...it([pie('11:04', '11:40', 36, 2500)]), caminando_m: 2500, rol: 'mas_rapida' }, 0), 'adv-llega'),
  // Un planificador anterior: sin `rol` ni `alcance`, la fila es la de siempre (etiqueta de la API, sin metros) y el orden, por llegada
  antiguo: (() => {
    const viejas = todas.map((x) => quita(x, 'rol', 'alcance'));
    const h = v.htmlFila(viejas[1], 0, viejas);
    return { l3: pieza(h, 'adv-llega'), alcance: /adv-alcance/.test(h), orden: v.ordenarOpciones(viejas).map((x) => x.llegada),
             etiqueta: en('eu', () => v.etiquetaOpcion(viejas[1], viejas)) };
  })(),
}));
process.exit(0);
"""


def _ejecutar():
    node = shutil.which('node')
    if node is None:
        raise AssertionError('hace falta Node (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'arnes.mjs'
        f.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(f), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestOpcionesPorRol486(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.r, cls.error = _ejecutar(), None
        except AssertionError as e:
            cls.r, cls.error = None, str(e)

    def setUp(self):
        if self.error:
            self.fail(self.error)

    def test_cada_rol_lleva_su_etiqueta_en_los_tres_idiomas(self):
        e = self.r['etiquetas']
        self.assertEqual(e['menos_a_pie'], {'es': 'Menos a pie', 'eu': 'Oinez gutxien', 'en': 'Least walking'})
        self.assertEqual(e['mas_rapida'], {'es': 'Más rápida', 'eu': 'Azkarrena', 'en': 'Fastest'})
        self.assertEqual(e['sale_ya'], {'es': 'Sale ya', 'eu': 'Orain irteten da', 'en': 'Leaves now'})
        self.assertEqual(e['intermedia'], {'es': 'Equilibrada', 'eu': 'Orekatua', 'en': 'Balanced'})
        self.assertEqual(e['a_pie'], {'es': 'Sin esperas', 'eu': 'Itxaron gabe', 'en': 'No waiting'})
        self.assertEqual(e['otra_cosa'], {'es': '', 'eu': '', 'en': ''}, 'un rol que no conocemos no se pinta')
        self.assertEqual(self.r['conAmbas'], 'Menos a pie', 'con `rol`, la etiqueta vieja de la API no manda')

    def test_lo_andado_en_minutos_y_metros_junto_a_la_etiqueta(self):
        # 12 min · 940 m hasta Zubiaurre 39 y 6 min · 440 m al final: 18 min y 1,4 km
        self.assertEqual(self.r['l3'], {'es': 'Más rápida 18 min a pie 1,4 km horario', 'eu': 'Azkarrena 18 min oinez 1,4 km ordutegia',
                                        'en': 'Fastest 18 min walk 1,4 km scheduled'})
        self.assertEqual(self.r['l3Comoda'], 'Menos a pie 8 min a pie 560 m horario')
        self.assertEqual(self.r['andado'], [{'min': 18, 'm': 1380}, {'min': 6, 'm': 440}], 'desde la zona aproximada no cuenta el primer tramo')
        self.assertEqual(self.r['soloAndar'], 'Más rápida', 'también la de solo andar dice por qué está')
        self.assertEqual(self.r['aPie'], 'Sin esperas', 'ir andando dice por qué está (la fila ya dice «A pie»)')
        c = self.r['contrato']
        self.assertEqual(c['l3'], 'Más rápida 18 min a pie 1,3 km horario', 'con los totales del planificador: 1072 s y 1340 m')
        self.assertEqual(c['andado'], [{'min': 18, 'm': 1340}, {'min': 5, 'm': 400}])
        self.assertEqual(c['roto'], {'min': 18, 'm': 1380}, 'un total que no es un número no se cree: la suma de los tramos')

    def test_la_linea_del_bus_alcanzado(self):
        self.assertEqual(self.r['alcance'], {
            'es': 'En Basotxiki pasa antes que tú (11:10); lo alcanzas en Zubiaurre 39',
            'eu': 'Basotxiki geltokitik zu baino lehen pasatzen da (11:10); Zubiaurre 39 geltokian harrapatuko duzu',
            'en': 'It passes Basotxiki before you get there (11:10); catch it at Zubiaurre 39'})
        self.assertEqual(self.r['sinHora'], 'En Basotxiki pasa antes que tú; lo alcanzas en Zubiaurre 39')
        self.assertEqual(self.r['horaMadrugada'], 'En Basotxiki pasa antes que tú (00:10); lo alcanzas en Zubiaurre 39')
        self.assertEqual(self.r['alcanceRoto'], ['', '', '', ''], 'sin las dos paradas no se afirma nada')
        c = self.r['conAlcance']
        self.assertTrue(c['clase'], 'la fila reserva la fila de la rejilla para la línea')
        self.assertEqual(c['otras'], [False, False], 'solo la opción con `alcance` lleva la línea')
        self.assertFalse(c['oculta'] or c['etiquetaOculta'], 'la etiqueta y la línea se leen con el lector de pantalla')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.adv-fila\.adv-con-alcance \{ grid-template-areas: "hora chev" "que chev" "llega chev" "alcance chev"; \}')
        self.assertRegex(css, r'\.adv-alcance \{ grid-area: alcance;[^}]*color: var\(--tinta\)')

    def test_con_rol_manda_el_orden_del_planificador(self):
        self.assertEqual(self.r['orden'], ['a_pie', 'menos_a_pie', 'mas_rapida'])
        self.assertEqual(self.r['ordenApi'], ['menos_a_pie', 'mas_rapida', 'sale_ya'], 'no se reordena por llegada')

    def test_sin_rol_todo_como_antes(self):
        a = self.r['antiguo']
        self.assertEqual(a['l3'], 'Llega antes 18 min a pie horario', 'sin `rol`: la etiqueta de la API y sin metros')
        self.assertFalse(a['alcance'])
        self.assertEqual(a['orden'], ['11:27', '11:35', '11:37'], 'sin `rol`, por hora de llegada')
        self.assertEqual(a['etiqueta'], 'Lehenago iristen da')


class TestAccesoEstaciones486(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TestOpcionesPorRol486.setUpClass.__func__(cls)

    def setUp(self):
        if self.error:
            self.fail(self.error)

    def test_bajar_al_anden_y_salir_de_la_estacion_son_pasos_propios(self):
        p = self.r['acceso']['pasos']
        self.assertEqual(p['es'], [['adv-pie', '11:00 4 min a pie · 300 m → Intxaurrondo'], ['adv-pie adv-acceso', '11:04 3 min · bajar al andén'],
                                   ['adv-bus', '11:07 E2 hacia Lasarte-Oria Intxaurrondo → Amara · 9 paradas · Euskotren horario'],
                                   ['adv-pie adv-acceso', '11:15 3 min · salir de la estación'], ['adv-pie', '11:18 5 min a pie · 350 m → destino'],
                                   ['adv-fin', '11:23 Amara']])
        self.assertEqual([x[1] for x in p['eu'] if 'adv-acceso' in x[0]], ['11:04 3 min · nasara jaitsi', '11:15 3 min · geltokitik irten'])
        self.assertEqual([x[1] for x in p['en'] if 'adv-acceso' in x[0]], ['11:04 3 min · down to the platform', '11:15 3 min · out of the station'])
        self.assertFalse(self.r['acceso']['sinAcceso'], 'sin tramos de acceso, el detalle de siempre')
        self.assertEqual(self.r['acceso']['duracionRara'], 2, 'sin `duracion_s`, de las horas del tramo')

    def test_el_acceso_nunca_es_un_vehiculo_fantasma(self):
        for k, x in enumerate(self.r['acceso']['fantasma']):
            for lengua, (raro, buses, accesos, vehiculos) in x.items():
                self.assertFalse(raro, f'variante {k}, {lengua}: «undefined», «null» o «NaN» a la vista')
                self.assertEqual([buses, accesos, vehiculos], [1, 2, 1], f'variante {k}, {lengua}: un solo vehículo y dos accesos')

    def test_el_acceso_cuenta_como_andado_y_no_como_vehiculo(self):
        a = self.r['acceso']
        self.assertEqual(a['l3'], '15 min a pie horario', '4 + 3 + 3 + 5 min')
        self.assertEqual(a['l3Rol'], 'Menos a pie 15 min a pie 650 m horario', 'a_pie_total_s ya trae los dos accesos de 3 min (contrato): 900 s, sin sumarlos otra vez')
        self.assertEqual([a['placas'], a['vehiculos']], [1, 1], 'el acceso no es otro vehículo ni otra placa')


class TestTextosNuevos486(unittest.TestCase):
    def test_cada_clave_nueva_en_su_propia_linea_en_eu_y_en(self):
        claves = ['Menos a pie', 'Más rápida', 'Sale ya', 'Equilibrada', 'En {p} pasa antes que tú ({h}); lo alcanzas en {q}',
                  'En {p} pasa antes que tú; lo alcanzas en {q}', 'Sin esperas', '{n} min · bajar al andén', '{n} min · salir de la estación']
        for nombre in ('i18n-eu.js', 'i18n-en.js'):
            lineas = (FRONTAL / nombre).read_text(encoding='utf-8').splitlines()
            for k in claves:
                con = [x for x in lineas if re.search(r"'" + re.escape(k) + r"':", x)]
                self.assertEqual(len(con), 1, f'{nombre}: «{k}» una vez')
                self.assertEqual(len(re.findall(r"'[^']+': '", con[0])), 1, f'{nombre}: «{k}» sola en su línea')


if __name__ == '__main__':
    unittest.main()
