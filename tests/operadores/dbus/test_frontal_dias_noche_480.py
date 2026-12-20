"""Orden de la dirección #480 (amplía #479): días y horas de después de medianoche en el cliente.

- Una sola regla para «Hoy», «Mañana» y los días siguientes: la fecha de reloj de Europe/Madrid, decidida por la fecha y no por
  el puesto en la lista que manda el servidor. A las 00:02 y a las 00:03 del domingo 20 la fila salía distinta
  («Hoy · Mañana · mar 22» y «Hoy · Mañana · lun 21»).
- «(+1 día)» solo si el viaje es de verdad de otro día: no a las 23:55 para el bus de las 00:01.
- Horas de madrugada del día de servicio («24:21») como hora de reloj, y fechas y horas en Europe/Madrid aunque el móvil esté
  en otra zona.

Reloj fijo (se sustituye `Date`) a las 23:55, 00:03 y 03:00 de sábado a domingo, de domingo a lunes y de víspera de festivo a
festivo (24/25 y 31/12–1/01), con el proceso en Europe/Madrid y, para lo que no debe depender del móvil, también en otra zona.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

ARNES = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
const ctx = {}; vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('\n') + '\nglobalThis.__d = { eu: EU, en: EN };', ctx);
const DIC = ctx.__d;
globalThis.idioma = 'es';
globalThis.t = (k, p) => { const s = (idioma === 'es' ? k : DIC[idioma][k] ?? k); return p ? Object.entries(p).reduce((a, [x, y]) => a.replaceAll(`{${x}}`, y), s) : s; };
// Reloj fijo: `new Date()` y `Date.now()` dan el instante del caso; `new Date(x)` sigue igual
const RealDate = Date;
let FIJO = 0;
globalThis.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [FIJO])); } static now() { return FIJO; } };
const h = await import(dir + '/horarios.js');
const v = await import(dir + '/viaje.js');
const b = await import(dir + '/buhos.js');
const s = await import(dir + '/salidas.js');
const u = await import(dir + '/util.js');
const c = await import(dir + '/carga.js');
const texto = (x) => x.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();

// Los casos: hora de Gipuzkoa (invierno, UTC+1) y el instante UTC que le corresponde
const CASOS = {
  'sab-dom': [['2026-12-19 23:55', '2026-12-19T22:55:00Z'], ['2026-12-20 00:02', '2026-12-19T23:02:00Z'], ['2026-12-20 00:03', '2026-12-19T23:03:00Z'], ['2026-12-20 03:00', '2026-12-20T02:00:00Z']],
  'dom-lun': [['2026-12-20 23:55', '2026-12-20T22:55:00Z'], ['2026-12-21 00:03', '2026-12-20T23:03:00Z'], ['2026-12-21 03:00', '2026-12-21T02:00:00Z']],
  'nochebuena': [['2026-12-24 23:55', '2026-12-24T22:55:00Z'], ['2026-12-25 00:03', '2026-12-24T23:03:00Z'], ['2026-12-25 03:00', '2026-12-25T02:00:00Z']],
  'nochevieja': [['2026-12-31 23:55', '2026-12-31T22:55:00Z'], ['2027-01-01 00:03', '2026-12-31T23:03:00Z'], ['2027-01-01 03:00', '2027-01-01T02:00:00Z']],
};
const mas = (f, n) => { const d = new RealDate(`${f}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
// Lo que el servidor manda en `dias`: unas veces desde el día de reloj y otras desde el de servicio (a las 00:03, aún ayer)
const diasDesde = (f) => Array.from({ length: 7 }, (_, i) => ({ fecha: mas(f, i), salidas: 40, estado: i === 1 ? 'reducido' : 'normal' }));
const linea = { operador: 'euskotren', linea: 'T1', sentidos: [{ destino: 'Lasarte-Oria' }] };
function filaHorarios(hoyReloj, desde) {
  const horario = { estado: 'normal', fecha: hoyReloj, salidas: 40, dias: diasDesde(desde), sentidos: [{ destino: 'Lasarte-Oria',
    paradas: [{ id: 'intx', nombre: 'Intxaurrondo', horas: ['06:04', '23:34', '00:04', '00:34'] }] }] };
  const vl = { horarios: {}, dia: null, dias: null, abierto: null, sentido: 0 };
  // La misma respuesta bajo cualquier clave que use el cliente (la de hoy con o sin fecha)
  for (const f of ['', hoyReloj, desde]) vl.horarios[h.claveHorario(linea, f)] = horario;
  const html = h.crearHorarios({ vl }).htmlHorario(linea, linea.sentidos[0], h.hhmm(new Date()));
  return { chips: [...html.matchAll(/data-fecha="([^"]+)"[^>]*>([^<]+)/g)].slice(0, 3).map((m) => [m[1], m[2]]),
    elegido: (/data-fecha="([^"]+)" aria-selected="true"/.exec(html) || [])[1] ?? null,
    siguiente: (/<span class="siguiente">([^<]+)/.exec(html) || [])[1] ?? null };
}
const ahoraMadrid = () => (h.relojMadrid ? h.relojMadrid() : v.ahoraEn());

const salida = {};
for (const [nombre, casos] of Object.entries(CASOS)) {
  salida[nombre] = casos.map(([local, utc]) => {
    FIJO = RealDate.parse(utc);
    const reloj = ahoraMadrid(), hoy = reloj.fecha, r = { local, reloj };
    for (const id of ['es', 'eu', 'en']) {
      idioma = id;
      const deReloj = filaHorarios(hoy, hoy), deServicio = filaHorarios(hoy, mas(hoy, -1));
      r[id] = { horarios: deReloj.chips, horariosDesdeAyer: deServicio.chips, elegido: [deReloj.elegido, deServicio.elegido],
        ir: v.diasElegibles(hoy).slice(0, 3).map((f) => [f, h.textoDia(f, hoy)]),
        buho: b.textoProximo({ servicio_hoy: false, dias: [mas(hoy, 1)] }, b.fechaMadrid()),
        momento: v.textoMomento({ fecha: mas(hoy, 1), hora: '08:00' }, hoy) };
    }
    idioma = 'es';
    r.siguiente = filaHorarios(hoy, hoy).siguiente;
    return r;
  });
}

// «(+1 día)»: la fila y el detalle de una opción con el momento pedido
const pie = (sal, lle) => ({ tipo: 'pie', salida: sal, llegada: lle, minutos: 2, metros: 150, desde: { nombre: 'origen' }, hasta: { nombre: 'Txara II' }, trazo: [] });
const bus = (sal, lle, linea = '9') => ({ tipo: 'viaje', salida: sal, llegada: lle, linea, color: null, operador: 'Dbus', destino_linea: 'Okendo',
  paradas: 6, desde: { nombre: 'Txara II' }, hasta: { nombre: 'Okendo' }, tiempo_real: null, trazo: [] });
const it = (tramos, sal, lle) => ({ salida: sal, llegada: lle, duracion_min: 20, tramos });
const opcion = (m, itn) => ({ fila: texto(v.htmlFila(itn, 0, [itn], false, m)), detalle: texto(v.htmlDetalle(itn, 'Okendo', false, m)) });
idioma = 'es';
salida.dia = {
  // sábado 23:55 (Txara II, #479): el 9 de las 00:01 y el B3 de las 00:21 son «dentro de unos minutos»
  nueve: opcion({ fecha: '2026-12-19', hora: '23:55' }, it([pie('23:59', '24:01'), bus('24:01', '24:15')], '23:59', '24:15')),
  b3: opcion({ fecha: '2026-12-19', hora: '23:55' }, it([pie('24:19', '24:21'), bus('24:21', '24:40', 'B3')], '24:19', '24:40')),
  // a las 03:00 el plan ya es del día nuevo: nada que marcar
  tres: opcion({ fecha: '2026-12-20', hora: '03:00' }, it([pie('03:10', '03:12'), bus('03:12', '03:30', 'B3')], '03:10', '03:30')),
  // a las 20:00, el primero de la mañana (06:30) sí es «mañana»: la marca va en la primera hora que pasa de las 6 h, y una sola vez
  manana: opcion({ fecha: '2026-12-24', hora: '20:00' }, it([pie('30:20', '30:30'), bus('30:30', '31:00')], '30:20', '31:00')),
  // a las 23:00, sale a las 00:10 (sin marca) y llega a las 05:30 (+6 h 30 min: con marca)
  mixta: opcion({ fecha: '2026-12-31', hora: '23:00' }, it([pie('24:05', '24:10'), bus('24:10', '29:30')], '24:05', '29:30')),
  // sin momento (otra pantalla): la referencia es la salida de la propia opción
  sinMomento: texto(v.htmlFila(it([pie('23:58', '24:01'), bus('24:01', '24:20')], '23:58', '24:20'), 0)),
};
// Las horas de madrugada que dan las salidas de una parada («24:21») y la próxima de un horario que cruza la medianoche
const reloj = u.horaReloj ?? ((x) => x);
salida.horas = {
  minutos: [s.textoMinutos({ minutos: 66, hora: '24:21' }), s.textoMinutos({ minutos: 75, hora: '00:21' }), s.textoMinutos({ minutos: 5, hora: '24:01' })],
  reloj: [reloj('24:21'), reloj('25:03'), reloj('07:05'), reloj(''), reloj(undefined) ?? null],
  pildora: (await import(dir + '/seguir.js')).textosPildora({ linea: 'B3', destino: 'Boulevard', minutos: 66, hora: '24:21' }, { enVivo: false }).aviso.hora,
  vigentes: c.pasosVigentes({ lineas: [{ linea: 'B3', pasos: [{ minutos: 26, hora: '24:21' }] }] }, FIJO, FIJO).lineas[0].pasos[0].reloj,
  proxima: [h.indiceProxima(['06:04', '23:34', '00:04', '00:34'], '23:55', true), h.indiceProxima(['06:04', '23:34', '00:04', '00:34'], '00:10', true),
    h.indiceProxima(['00:34', '01:04', '06:04', '23:34'], '00:03', true), h.indiceProxima(['06:04', '23:34'], '23:50', true)],
};
// Lo que no debe depender de la zona del móvil: la hora del GPS, la fecha de un aviso y «ahora» en Horarios
FIJO = RealDate.parse('2026-12-31T23:30:00Z');
salida.zona = { gps: u.horaLocal('2026-12-31T23:30:00Z'), aviso: s.fechaAviso({ fecha_utc: '2026-12-31T23:30:00Z' }), hhmm: h.hhmm(new Date()),
  hoy: b.fechaMadrid() };
console.log(JSON.stringify(salida));
"""


def ejecutar(zona):
    node = shutil.which('node')
    if node is None:
        raise AssertionError('hace falta Node para ejecutar el frontal (la CI de GitHub lo trae)')
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / 'arnes480.mjs'
        guion.write_text(ARNES, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False,
                           env={'TZ': zona, 'PATH': '/usr/bin:/bin:/usr/local/bin'})
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestDiasNoche480(unittest.TestCase):
    _madrid = _fuera = None

    @property
    def m(self):
        if TestDiasNoche480._madrid is None:
            TestDiasNoche480._madrid = ejecutar('Europe/Madrid')
        return TestDiasNoche480._madrid

    @property
    def f(self):
        if TestDiasNoche480._fuera is None:
            TestDiasNoche480._fuera = ejecutar('America/New_York')
        return TestDiasNoche480._fuera

    def test_la_fila_de_dias_sale_de_la_fecha_de_reloj_de_gipuzkoa(self):
        esperado = {  # (fecha de hoy, tercer día en es/eu/en)
            '2026-12-19 23:55': ('2026-12-19', 'lun 21', 'al. 21', 'Mon 21'), '2026-12-20 00:02': ('2026-12-20', 'mar 22', 'ar. 22', 'Tue 22'),
            '2026-12-20 00:03': ('2026-12-20', 'mar 22', 'ar. 22', 'Tue 22'), '2026-12-20 03:00': ('2026-12-20', 'mar 22', 'ar. 22', 'Tue 22'),
            '2026-12-20 23:55': ('2026-12-20', 'mar 22', 'ar. 22', 'Tue 22'), '2026-12-21 00:03': ('2026-12-21', 'mié 23', 'az. 23', 'Wed 23'),
            '2026-12-21 03:00': ('2026-12-21', 'mié 23', 'az. 23', 'Wed 23'), '2026-12-24 23:55': ('2026-12-24', 'sáb 26', 'lr. 26', 'Sat 26'),
            '2026-12-25 00:03': ('2026-12-25', 'dom 27', 'ig. 27', 'Sun 27'), '2026-12-25 03:00': ('2026-12-25', 'dom 27', 'ig. 27', 'Sun 27'),
            '2026-12-31 23:55': ('2026-12-31', 'sáb 2', 'lr. 2', 'Sat 2'), '2027-01-01 00:03': ('2027-01-01', 'dom 3', 'ig. 3', 'Sun 3'),
            '2027-01-01 03:00': ('2027-01-01', 'dom 3', 'ig. 3', 'Sun 3'),
        }
        palabras = {'es': ('Hoy', 'Mañana'), 'eu': ('Gaur', 'Bihar'), 'en': ('Today', 'Tomorrow')}
        for caso in [x for k in ('sab-dom', 'dom-lun', 'nochebuena', 'nochevieja') for x in self.m[k]]:
            hoy, *tercero = esperado[caso['local']]
            self.assertEqual(caso['reloj']['fecha'], hoy, caso['local'])
            for i, idioma in enumerate(('es', 'eu', 'en')):
                with self.subTest(caso=caso['local'], idioma=idioma):
                    fila = [[hoy, palabras[idioma][0]], [self._mas(hoy, 1), palabras[idioma][1]], [self._mas(hoy, 2), tercero[i]]]
                    r = caso[idioma]
                    self.assertEqual([x[1] for x in r['horarios']][:3], [x[1] for x in fila], 'Horarios, con los días desde hoy')
                    self.assertEqual([x[0] for x in r['horarios']][:3], [x[0] for x in fila])
                    self.assertEqual(r['horariosDesdeAyer'], r['horarios'],
                                     'si el servidor empieza por el día de servicio (ayer), la fila no cambia: ayer no se ofrece')
                    self.assertEqual(r['elegido'], [hoy, hoy], 'el día elegido por defecto es hoy de reloj')

    def test_la_fila_no_cambia_de_un_minuto_a_otro_sin_cambiar_el_dia(self):
        a, b = self.m['sab-dom'][1], self.m['sab-dom'][2]
        self.assertEqual((a['local'], b['local']), ('2026-12-20 00:02', '2026-12-20 00:03'))
        # Lo que vio el director: a las 00:02 el servidor daba los días desde el 20 y a las 00:03 desde el 19 (el día de servicio)
        for idioma in ('es', 'eu', 'en'):
            self.assertEqual(b[idioma]['horariosDesdeAyer'], a[idioma]['horarios'], f'00:02 y 00:03 del domingo 20 dan la misma fila ({idioma})')
            self.assertEqual(a[idioma], b[idioma], idioma)
        self.assertEqual([x[1] for x in b['es']['horariosDesdeAyer']], ['Hoy', 'Mañana', 'mar 22'], 'el caso del director: «Mañana» es el lunes 21')

    def test_ir_horarios_y_buhos_dicen_el_mismo_dia(self):
        for k in ('sab-dom', 'dom-lun', 'nochebuena', 'nochevieja'):
            for caso in self.m[k]:
                for idioma in ('es', 'eu', 'en'):
                    with self.subTest(caso=caso['local'], idioma=idioma):
                        r = caso[idioma]
                        self.assertEqual(r['ir'], r['horarios'][:3], '«Cuándo» de Ir y la fila de Horarios, iguales')
                        manana = r['horarios'][1][1]
                        self.assertTrue(r['buho'].endswith(manana), f'el próximo servicio de un búho que vuelve mañana: {r["buho"]}')
                        self.assertTrue(r['momento'].startswith(manana + ' · '), r['momento'])

    def test_mas_un_dia_solo_si_el_viaje_es_de_verdad_de_otro_dia(self):
        d = self.m['dia']
        self.assertEqual(d['nueve']['fila'].count('(+1 día)') + d['nueve']['detalle'].count('(+1 día)'), 0,
                         f'a las 23:55, el 9 de las 00:01 es dentro de 6 min: {d["nueve"]}')
        self.assertIn('00:01', d['nueve']['fila'])
        self.assertNotIn('24:', d['nueve']['fila'] + d['nueve']['detalle'])
        self.assertEqual(d['b3']['fila'].count('(+1 día)') + d['b3']['detalle'].count('(+1 día)'), 0, d['b3'])
        self.assertEqual(d['tres']['fila'].count('(+1 día)'), 0, d['tres'])
        self.assertEqual(d['sinMomento'].count('(+1 día)'), 0, d['sinMomento'])
        self.assertEqual(d['manana']['fila'].count('(+1 día)'), 1, d['manana'])
        self.assertTrue(d['manana']['fila'].startswith('Sal a las 06:20 (+1 día)'), d['manana'])
        self.assertEqual(d['manana']['detalle'].count('(+1 día)'), 1, d['manana'])
        self.assertTrue(d['mixta']['fila'].startswith('Sal a las 00:05 – llegas 05:30 (+1 día)'),
                        f'la marca va en la primera hora a más de 6 h, no en la primera que cruza la medianoche: {d["mixta"]}')
        self.assertEqual(d['mixta']['fila'].count('(+1 día)'), 1, d['mixta'])

    def test_las_horas_de_madrugada_se_leen_como_hora_de_reloj(self):
        h = self.m['horas']
        self.assertEqual(h['minutos'], ['00:21', '00:21', '5 min'], '«24:21» de /api/plan/parada se lee «00:21»')
        self.assertEqual(h['reloj'], ['00:21', '01:03', '07:05', '', None])
        self.assertEqual(h['vigentes'], '00:21', 'la lista vieja pasa a hora de reloj sin «24:»')
        self.assertEqual(h['pildora'], '00:21', 'seguir un bus sin posición: «según horario 00:21»')

    def test_la_proxima_salida_de_un_horario_que_cruza_la_medianoche(self):
        self.assertEqual(self.m['horas']['proxima'], [2, 0, 0, -1],
                         'a las 23:55 la próxima es la de las 00:04 (va después de las 23:34); a las 00:10, las del final son de la noche '
                         'siguiente: la próxima es la de las 06:04; a las 00:03, con la madrugada al principio, la de las 00:34')
        self.assertEqual(self.m['sab-dom'][0]['siguiente'], '00:04', 'en la ficha: a las 23:55 del sábado, la siguiente es la de las 00:04')

    def test_horas_y_fechas_de_gipuzkoa_aunque_el_movil_este_en_otra_zona(self):
        esperado = {'gps': '00:30', 'aviso': '1 ene', 'hhmm': '00:30', 'hoy': '2027-01-01'}
        self.assertEqual(self.m['zona'], esperado)
        self.assertEqual(self.f['zona'], esperado, 'con el móvil en Nueva York, la hora y el día siguen siendo los de Gipuzkoa')
        for k in ('sab-dom', 'nochevieja'):
            self.assertEqual([x['es'] for x in self.f[k]], [x['es'] for x in self.m[k]], f'la fila de días no depende de la zona del móvil ({k})')

    @staticmethod
    def _mas(fecha, n):
        from datetime import date, timedelta
        return (date.fromisoformat(fecha) + timedelta(days=n)).isoformat()


if __name__ == '__main__':
    unittest.main()
