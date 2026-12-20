"""Paso de medianoche en las salidas de una parada (#479, #480).

Caso real: sábado 19/12/2026 a las 23:51, parada 93 (Txara II). Dbus da el 9 a Okendo a las 00:01 y el B3 a
Boulevard a las 00:21, y Garaiz decía «No hay buses de estas líneas en las próximas 2 horas». El GTFS de Dbus:

- pone los búhos de la noche del sábado en el servicio del **domingo** (B3 a las 00:21), y la ficha de parada del
  Mapa solo miraba los servicios de hoy y de ayer;
- escribe «00:00:00», no «24:00:00», el último 9 del sábado, que arranca a medianoche (el domingo no lo tiene).

El ZIP imita esos datos (horas de la parada 93 del GTFS de Dbus del 19/12/2026, con menos viajes). La matriz de
#480 compara, a las 23:55, 00:03 y 03:00 de varias noches (sábado, domingo y vísperas de festivo), la ficha del
mapa (``GtfsEstatico.salidas``), la de «Ir» (``Servicio.salidas_parada``) y lo que circula de verdad esa noche.
"""

import tempfile
import unittest
import zipfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from plataforma.planificador import servicio as servicio_mod
from plataforma.planificador.servicio import Servicio
from plataforma.red_de_transporte.gtfs_estatico import GtfsEstatico, construir_resumen
from plataforma.red_multimodal import red as red_mod
from tests.plataforma.test_reloj_fijo import MADRID, fijar

VIERNES, SABADO, DOMINGO = date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20)

# Calendario a lo Dbus: laborable (lunes a jueves), viernes, sábado, domingo y festivo (25/12, 1/01 y 6/01 por
# calendar_dates, que quitan el servicio de ese día de la semana)
CALENDARIO = ('service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
              'LAB,1,1,1,1,0,0,0,20261214,20270313\nVIE,0,0,0,0,1,0,0,20261214,20270313\n'
              'SAB,0,0,0,0,0,1,0,20261214,20270313\nDOM,0,0,0,0,0,0,1,20261214,20270313\n')
FESTIVOS = ('service_id,date,exception_type\n'
            'FES,20261225,1\nVIE,20261225,2\nFES,20270101,1\nVIE,20270101,2\nFES,20270106,1\nLAB,20270106,2\n')


def viajes_9(servicio, con_medianoche=True):
    """El 9 de la tarde de ``servicio`` (23:31 en la 93) y, como en Dbus, su último viaje escrito a las «00:00»."""
    v = [(f'{servicio}-n23', '9', servicio, [('E', '23:30:00'), ('93', '23:31:15'), ('O', '23:50:00')])]
    if con_medianoche:
        v.append((f'{servicio}-n00', '9', servicio,
                  [('E', '00:00:00'), ('93', '00:01:15'), ('M', '00:15:00'), ('O', '00:21:55')]))
    return v


def buhos(servicio, horas):
    """B3 del servicio de la mañana (la noche anterior): sale de Egia un minuto y diez segundos antes de la 93."""
    def hms(s):
        return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'
    res = []
    for h in horas:
        s = int(h[:2]) * 3600 + int(h[3:5]) * 60
        res.append((f'{servicio}-b{h[:2]}{h[3:5]}', '103', servicio,
                    [('E', hms(s - 60)), ('93', hms(s + 10)), ('BV', hms(s + 19 * 60))]))
    return res


def escribir_gtfs(ruta, viajes, calendario=CALENDARIO, festivos=None):
    """E (Egia) → 93 (Txara II) → M → O (Okendo) para el 9; E → 93 → BV (Boulevard) para el B3."""
    ficheros = {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n'
                     'E,Egia,43.3180,-1.9700\n93,Txara II,43.3140,-1.9558\nM,Medio,43.3120,-1.9500\n'
                     'O,Okendo,43.3100,-1.9450\nBV,Boulevard,43.3220,-1.9840\n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type\n9,9,Egia - Okendo,3\n'
                      '103,B3,Egia - Boulevard,3\n',
        'calendar.txt': calendario,
        'shapes.txt': 'shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n'
                      's9,43.3180,-1.9700,1\ns9,43.3100,-1.9450,2\nsb3,43.3180,-1.9700,1\nsb3,43.3220,-1.9840,2\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign,direction_id,shape_id\n' + ''.join(
            f'{r},{s},{t},{"Egia - Okendo" if r == "9" else "Egia - Boulevard"},0,{"s9" if r == "9" else "sb3"}\n'
            for t, r, s, _p in viajes),
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n' + ''.join(
            f'{t},{h},{h},{p},{i}\n' for t, _r, _s, paradas in viajes for i, (p, h) in enumerate(paradas, 1)),
    }
    if festivos:
        ficheros['calendar_dates.txt'] = festivos
    with zipfile.ZipFile(ruta, 'w') as z:
        for nombre, texto in ficheros.items():
            z.writestr(nombre, texto)


def gtfs_dbus(ruta):
    """Lo justo del sábado 19 y el domingo 20/12 (con el B3 de la noche del viernes, que no debe salir el sábado)."""
    escribir_gtfs(ruta, viajes_9('SAB') + [('m9', '9', 'DOM', [('E', '09:00:00'), ('93', '09:01:15'),
                                                               ('O', '09:20:00')])]
                  + [('bvie', '103', 'SAB', [('E', '00:20:00'), ('93', '00:21:10'), ('BV', '00:40:00')]),
                     ('b1', '103', 'DOM', [('E', '00:20:00'), ('93', '00:21:15'), ('BV', '00:40:00')]),
                     ('b2', '103', 'DOM', [('E', '00:50:00'), ('93', '00:51:15'), ('BV', '01:10:00')])])


def local(dia, h, m, s=0):
    return datetime(dia.year, dia.month, dia.day, h, m, s, tzinfo=MADRID)


def servicio_con_redes(raiz, ruta, dias):
    s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
    for dia in dias:
        s.redes[dia] = red_mod.construir({'dbus': ('dbus', ruta)}, dia, avisar=lambda t: None)
    return s


def salidas_ir(test, s, instante):
    """{línea: [HH:MM]} de ``Servicio.salidas_parada`` (lo que sirve ``/api/v1/parada``) desde ``instante``."""
    fijar(test, instante.astimezone(timezone.utc), (servicio_mod,))
    _p, grupos, ahora_s = s.salidas_parada('dbus:93')
    res = {}
    for g in grupos:
        for p in g['pasos']:
            if p['salida_s'] >= ahora_s:
                t = p['salida_s'] % 86400
                res.setdefault(g['linea'], []).append(f'{t // 3600:02d}:{t % 3600 // 60:02d}')
    return res


class TestFichaDeParadaDelMapa(unittest.TestCase):
    """``GtfsEstatico.salidas``: lo que usa ``/api/parada`` del mapa de Dbus (ventana de -20 a +120 min)."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'gtfs_dbus.zip'
            gtfs_dbus(ruta)
            cls.gtfs = GtfsEstatico(construir_resumen(ruta))

    def salidas(self, parada, ahora):
        return self.gtfs.salidas(parada, ahora, antes_min=20, despues_min=120)

    def test_sabado_2351_salen_el_9_de_las_0001_y_el_b3_de_las_0021(self):
        res = self.salidas('93', local(SABADO, 23, 51))
        self.assertIn((local(DOMINGO, 0, 1, 15), 'SAB-n00'), res)  # el 9 «00:00» del sábado es su último viaje
        self.assertIn((local(DOMINGO, 0, 21, 15), 'b1'), res)      # el búho es del servicio del domingo
        self.assertIn((local(DOMINGO, 0, 51, 15), 'b2'), res)
        self.assertNotIn('bvie', [t for _h, t in res])             # el B3 de la noche del viernes, no
        self.assertEqual(len({t for _h, t in res}), len(res))      # cada viaje, una vez

    def test_viernes_noche_0030_no_sale_el_9_del_sabado_noche(self):
        """A las 00:30 del sábado (noche del viernes) el 9 «00:00» del servicio del sábado aún no ha circulado."""
        self.assertEqual(self.salidas('M', local(SABADO, 0, 30)), [])
        self.assertEqual([t for _h, t in self.salidas('93', local(SABADO, 0, 30))], ['bvie'])

    def test_domingo_0030_siguen_los_buhos_y_no_se_repiten(self):
        res = self.salidas('93', local(DOMINGO, 0, 30))
        self.assertEqual(res, [(local(DOMINGO, 0, 21, 15), 'b1'), (local(DOMINGO, 0, 51, 15), 'b2')])


class TestSalidasDelPlanificador(unittest.TestCase):
    """``Servicio.salidas_parada`` (la lista de salidas de una parada en «Ir») con las redes del sábado y del domingo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        ruta = raiz / 'gtfs_dbus.zip'
        gtfs_dbus(ruta)
        self.s = servicio_con_redes(raiz, ruta, (SABADO, DOMINGO))

    def tearDown(self):
        self.tmp.cleanup()

    def test_sabado_2351_el_9_a_las_0001_y_el_b3_a_las_0021(self):
        horas = salidas_ir(self, self.s, local(SABADO, 23, 51))
        self.assertEqual(horas.get('9'), ['00:01'])
        self.assertEqual(horas.get('B3'), ['00:21', '00:51'])

    def test_domingo_0030_el_b3_de_las_0051(self):
        horas = salidas_ir(self, self.s, local(DOMINGO, 0, 30))
        self.assertEqual(horas.get('B3'), ['00:51'])
        self.assertNotIn('9', horas)                               # el de las 00:01 ya pasó; el siguiente, a las 9

    def test_el_9_de_medianoche_es_del_sabado_por_la_noche(self):
        def viajes(dia):
            return {v['id']: v['salidas'] for p in self.s.redes[dia]['patrones'] for v in p['viajes']}
        self.assertEqual(viajes(SABADO)['SAB-n00'][0], 86400)      # 24:00 del sábado, no 00:00
        self.assertEqual(viajes(DOMINGO)['SAB-n00@ayer'][0], 0)    # en la red del domingo, como los nocturnos
        self.assertNotIn('SAB-n00', viajes(DOMINGO))


# Noches de #480: (víspera, festivo o día siguiente). Lo que circula de verdad en la 93 esa noche, en hora del reloj:
# el 9 de las 23:31 y el de las 00:01 del servicio de la víspera (el domingo no tiene el de medianoche) y los búhos
# del servicio del día siguiente (no hay la noche del domingo al lunes).
NOCHES = {
    'sábado a domingo': (date(2026, 12, 19), {'9': ['23:31', '00:01'], 'B3': ['00:21', '00:51', '02:21', '03:21']}),
    'domingo a lunes': (date(2026, 12, 20), {'9': ['23:31']}),
    'Nochebuena a Navidad': (date(2026, 12, 24), {'9': ['23:31', '00:01'], 'B3': ['00:21', '01:21', '03:21']}),
    'Nochevieja a Año Nuevo': (date(2026, 12, 31), {'9': ['23:31', '00:01'], 'B3': ['00:21', '01:21', '03:21']}),
    'víspera de Reyes a Reyes': (date(2027, 1, 5), {'9': ['23:31', '00:01'], 'B3': ['00:21', '01:21', '03:21']}),
}


def gtfs_noches(ruta):
    viajes = (viajes_9('LAB') + viajes_9('VIE') + viajes_9('SAB') + viajes_9('DOM', con_medianoche=False)
              + viajes_9('FES', con_medianoche=False)
              + buhos('VIE', ['00:21']) + buhos('SAB', ['00:21', '01:21'])               # no deben salir
              + buhos('DOM', ['00:21', '00:51', '02:21', '03:21']) + buhos('FES', ['00:21', '01:21', '03:21']))
    escribir_gtfs(ruta, viajes, festivos=FESTIVOS)


class TestNochesDe480(unittest.TestCase):
    """A las 23:55, 00:03 y 03:00 de cada noche, mapa e «Ir» dan lo mismo y es lo que circula (#480)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = Path(cls.tmp.name)
        ruta = raiz / 'gtfs_noches.zip'
        gtfs_noches(ruta)
        cls.gtfs = GtfsEstatico(construir_resumen(ruta))
        dias = sorted({v + timedelta(days=n) for v, _e in NOCHES.values() for n in (0, 1)})
        cls.s = servicio_con_redes(raiz, ruta, dias)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def esperado(self, vispera, instante):
        """Las dos primeras salidas de cada línea en [instante, instante + 2 h) de lo que circula esa noche."""
        res = {}
        for linea, horas in NOCHES_POR_VISPERA[vispera].items():
            for h in horas:
                t = datetime.combine(vispera + timedelta(days=h < '12:00'), time.fromisoformat(h), MADRID)
                if instante <= t < instante + timedelta(hours=2) and len(res.get(linea, [])) < 2:
                    res.setdefault(linea, []).append(h)
        return res

    def mapa(self, instante):
        res = {}
        for t, trip in self.gtfs.salidas('93', instante, antes_min=20, despues_min=120):
            linea = self.gtfs.resumen['rutas'][self.gtfs.viaje(trip)['ruta']]['corto']
            if instante <= t < instante + timedelta(hours=2) and len(res.get(linea, [])) < 2:
                res.setdefault(linea, []).append(t.strftime('%H:%M'))
        return res

    def test_mapa_e_ir_dan_lo_que_circula(self):
        for nombre, (vispera, _e) in NOCHES.items():
            for dia, h, m in ((vispera, 23, 55), (vispera + timedelta(days=1), 0, 3),
                              (vispera + timedelta(days=1), 3, 0)):
                instante = local(dia, h, m)
                with self.subTest(noche=nombre, hora=f'{h:02d}:{m:02d}'):
                    esperado = self.esperado(vispera, instante)
                    self.assertEqual(self.mapa(instante), esperado, 'ficha del mapa')
                    self.assertEqual(salidas_ir(self, self.s, instante), esperado, '«Ir»')


NOCHES_POR_VISPERA = {v: e for v, e in NOCHES.values()}


if __name__ == '__main__':
    unittest.main()
