"""Festivos que el operador no marca (#494): el 25/12 sale su servicio de domingo, no el de un laborable.

Red sintética construida desde GTFS como en producción, con tres operadores:

- BU08 (``lurraldebus-tbh``) e Irunbus L1: calendar.txt sin calendar_dates para el 25/12 (Irunbus sí trae
  calendar_dates de otro día). Laborable a las :15 y :45, domingo cuatro viajes al día.
- Dbus 28: marca el 25/12 en calendar_dates con su propio servicio de festivo, que se respeta.

Se comprueba «Ir», el horario de línea, la ficha de parada y la de línea, y las llegadas programadas de Dbus.
``servicio_estimado`` se comprueba en el horario, la ficha de línea, la ficha de parada (en cada línea) y «Ir» (arriba y
en cada tramo), donde lo lee el frontal (``esFestivoEstimado``, #500).
"""

import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador import api as api_mod, servicio as srv
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_de_transporte.gtfs_estatico import GtfsEstatico
from tests.plataforma import test_reloj_fijo as reloj_fijo
from tests.plataforma.test_red_multimodal import escribir_zip

MADRID = reloj_fijo.MADRID
DOMINGO, LUNES, NAVIDAD = date(2026, 12, 20), date(2026, 12, 21), date(2026, 12, 25)

LAB = [f'{h:02d}:{m:02d}:00' for h in range(6, 22) for m in (15, 45)]      # 06:15 … 21:45, 32 viajes
DOM = ['08:00:00', '12:00:00', '16:00:00', '20:00:00']
FES_DBUS = ['09:30:00', '18:30:00']

CABECERA_CAL = 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
CALENDARIO = CABECERA_CAL + 'LAB,1,1,1,1,1,0,0,20261201,20271231\nDOM,0,0,0,0,0,0,1,20261201,20271231\n'


def mas(hora, minutos):
    h, m, _s = (int(x) for x in hora.split(':'))
    t = h * 60 + m + minutos
    return f'{t // 60:02d}:{t % 60:02d}:00'


def gtfs(ruta, linea, origen, destino, minutos, servicios, calendar_dates=None):
    """Una línea de ``origen`` a ``destino`` (``(id, nombre, lat, lon)``) con ``servicios`` {service_id: horas}."""
    trips, stop_times = [], []
    for servicio, horas in servicios.items():
        for i, hora in enumerate(horas):
            tid = f'{servicio}{i}'
            trips.append(f'{linea},{servicio},{tid},{destino[1]}')
            stop_times += [f'{tid},{hora},{hora},{origen[0]},1',
                           f'{tid},{mas(hora, minutos)},{mas(hora, minutos)},{destino[0]},2']
    ficheros = {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n'
                     + ''.join(f'{p[0]},{p[1]},{p[2]},{p[3]}\n' for p in (origen, destino)),
        'routes.txt': f'route_id,route_short_name,route_long_name,route_type\n{linea},{linea},{linea},3\n',
        'calendar.txt': CALENDARIO + ''.join(f'{s},0,0,0,0,0,0,0,20261201,20271231\n'
                                             for s in servicios if s not in ('LAB', 'DOM')),
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign\n' + '\n'.join(trips) + '\n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n' + '\n'.join(stop_times) + '\n',
    }
    if calendar_dates is not None:
        ficheros['calendar_dates.txt'] = 'service_id,date,exception_type\n' + calendar_dates
    escribir_zip(ruta, ficheros)


DONOSTIA = ('DON', 'Donostia geltokia', 43.3128, -1.9750)
TOLOSA = ('TOL', 'Tolosa geltokia', 43.1360, -2.0740)
IRUN_A = ('IRA', 'Irun Colon', 43.3380, -1.7890)
IRUN_B = ('IRB', 'Behobia', 43.3700, -1.7950)
DBUS_A = ('D1', 'Boulevard', 43.3220, -1.9850)
DBUS_B = ('D2', 'Altza', 43.3200, -1.9300)

FEEDS = {
    'lurraldebus-tbh': lambda r: gtfs(r, 'BU08', DONOSTIA, TOLOSA, 40, {'LAB': LAB, 'DOM': DOM}),
    # calendar_dates de otro día: la regla mira el día, no si el fichero existe
    'irunbus': lambda r: gtfs(r, 'L1', IRUN_A, IRUN_B, 10, {'LAB': LAB, 'DOM': DOM}, 'LAB,20261208,2\nDOM,20261208,1\n'),
    'dbus': lambda r: gtfs(r, '28', DBUS_A, DBUS_B, 20, {'LAB': LAB, 'DOM': DOM, 'FES': FES_DBUS},
                           'LAB,20261225,2\nFES,20261225,1\n'),
}


def madrid(dia, h, m):
    return datetime(dia.year, dia.month, dia.day, h, m, tzinfo=MADRID)


def regla():
    """El módulo de festivos, importado en cada prueba (las de la API no dependen de que exista)."""
    from plataforma.red_de_transporte import festivos
    return festivos


class TestReglaDeFestivos(unittest.TestCase):
    """La función común: calendar.txt + calendar_dates.txt + festivos oficiales."""

    CAL = {'LAB': ('1111100', '20261201', '20271231'), 'SAB': ('0000010', '20261201', '20271231'),
           'DOM': ('0000001', '20261201', '20271231')}

    def test_festivo_sin_marcar_es_domingo(self):
        self.assertEqual(regla().servicios_del_dia(self.CAL, {}, NAVIDAD), ({'DOM'}, 'festivo'))
        self.assertEqual(regla().servicios_del_dia(self.CAL, {}, date(2027, 1, 1)), ({'DOM'}, 'festivo'))
        self.assertEqual(regla().servicios_del_dia(self.CAL, {}, date(2027, 1, 6)), ({'DOM'}, 'festivo'))

    def test_festivo_en_sabado_tambien_es_domingo(self):
        self.assertEqual(regla().servicios_del_dia(self.CAL, {}, date(2027, 7, 31)), ({'DOM'}, 'festivo'))

    def test_si_el_operador_marca_el_dia_manda_lo_suyo(self):
        exc = {'20261225': (['FES'], ['LAB'])}
        self.assertEqual(regla().servicios_del_dia(self.CAL, exc, NAVIDAD), ({'FES'}, None))

    def test_servicio_de_un_solo_dia_en_calendar_es_marcar_el_dia(self):
        """Renfe Cercanías no trae calendar_dates: publica cada fecha como un servicio de un día en calendar.txt."""
        cal = {'D1224': ('0001000', '20261224', '20261224'), 'D1225': ('0000100', '20261225', '20261225'),
               'D1227': ('0000001', '20261227', '20261227')}
        self.assertEqual(regla().servicios_del_dia(cal, {}, NAVIDAD), ({'D1225'}, None))

    def test_un_gtfs_que_empieza_el_festivo_no_lo_marca(self):
        cal = {k: (d, '20270101', f) for k, (d, _i, f) in self.CAL.items()}
        self.assertEqual(regla().servicios_del_dia(cal, {}, date(2027, 1, 1)), ({'DOM'}, 'festivo'))

    def test_solo_excepciones_de_quitar_tambien_marcan_el_dia(self):
        """Comportamiento elegido: si el operador solo quita servicios ese día (tipo 2), ha revisado la fecha; se
        respeta su calendario menos lo quitado y no se pasa a domingo ni se marca como estimado."""
        cal = dict(self.CAL, ESC=('1111100', '20261201', '20271231'))
        exc = {'20261225': ([], ['ESC'])}
        self.assertEqual(regla().servicios_del_dia(cal, exc, NAVIDAD), ({'LAB'}, None))

    def test_dia_normal_y_domingo_sin_cambios(self):
        self.assertEqual(regla().servicios_del_dia(self.CAL, {}, LUNES), ({'LAB'}, None))
        self.assertEqual(regla().servicios_del_dia(self.CAL, {}, DOMINGO), ({'DOM'}, None))

    def test_calendario_caducado_no_inventa_servicio(self):
        cal = {k: (d, i, '20261231') for k, (d, i, _f) in self.CAL.items()}
        self.assertEqual(regla().servicios_del_dia(cal, {}, date(2027, 1, 1)), (set(), 'festivo'))

    def test_festivos_de_2026_y_2027(self):
        festivos = regla().FESTIVOS
        for dia in (NAVIDAD, date(2027, 1, 1), date(2027, 1, 6), date(2027, 12, 25), date(2026, 7, 31),
                    date(2027, 11, 1)):          # Todos los Santos 2027: el JSON de Euskadi lo omite (revisor de #495)
            self.assertIn(dia, festivos)
        # 12 fiestas de Euskadi (las que pide la ley) más San Ignacio en Gipuzkoa: un hueco de la fuente hace fallar
        self.assertEqual({a: sum(d.year == a for d in festivos) for a in (2026, 2027)}, {2026: 13, 2027: 13})
        self.assertTrue(all(d.year in (2026, 2027) for d in festivos))


class TestLlegadasProgramadasDbus(unittest.TestCase):
    """``GtfsEstatico`` (llegadas programadas del mapa de Dbus) usa la misma regla."""

    def resumen(self, excepciones):
        return {'calendario': {'LAB': ['1111100', '20261201', '20271231'], 'DOM': ['0000001', '20261201', '20271231'],
                               'FES': ['0000000', '20261201', '20271231']},
                'excepciones': excepciones,
                'viajes': {'l': ['28', 'Altza', 0, None, 'LAB'], 'd': ['28', 'Altza', 0, None, 'DOM'],
                           'f': ['28', 'Altza', 0, None, 'FES']},
                'tiempos': {'l': [['D1', 7 * 3600], ['D2', 7 * 3600 + 1200]],
                            'd': [['D1', 8 * 3600], ['D2', 8 * 3600 + 1200]],
                            'f': [['D1', 9 * 3600], ['D2', 9 * 3600 + 1200]]}}

    def test_dbus_marca_el_festivo_y_se_respeta(self):
        g = GtfsEstatico(self.resumen({'20261225': [['FES'], ['LAB']]}))
        self.assertEqual(g.servicios_activos(NAVIDAD), {'FES'})
        trips = [t for _h, t in g.salidas('D1', madrid(NAVIDAD, 6, 30), despues_min=240)]
        self.assertEqual(trips, ['f'])

    def test_sin_marca_el_festivo_es_domingo(self):
        g = GtfsEstatico(self.resumen({}))
        self.assertEqual(g.servicios_activos(NAVIDAD), {'DOM'})
        trips = [t for _h, t in g.salidas('D1', madrid(NAVIDAD, 6, 30), despues_min=240)]
        self.assertEqual(trips, ['d'])


class TestFestivosEnLaApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = Path(cls.tmp.name)
        for carpeta, crear in FEEDS.items():
            ruta = raiz / 'gtfs' / carpeta / 'red' / 'gtfs' / carpeta / '20261213-abc.zip'
            ruta.parent.mkdir(parents=True)
            crear(ruta)
        cls.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        cls.s.arrancar = lambda: None
        with cls.reloj(madrid(DOMINGO, 12, 0)), mock.patch.object(srv, 'log'):
            for n in range(7):                           # del domingo 20 al sábado 26
                cls.s.asegurar_red(DOMINGO + timedelta(days=n))
            cls.s.revisar_horarios(hoy=DOMINGO)
        cls.cliente = TestClient(crear_app(cls.s, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                           vias=mock.Mock()), raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        cls.cliente.close()
        cls.tmp.cleanup()

    @staticmethod
    @contextmanager
    def reloj(instante):
        falso_date, falso_datetime, _dia = reloj_fijo.reloj_en(instante)
        with ExitStack() as pila:
            pila.enter_context(mock.patch.object(srv, 'date', falso_date))
            pila.enter_context(mock.patch.object(srv, 'datetime', falso_datetime))
            pila.enter_context(mock.patch.object(api_mod, 'datetime', falso_datetime))
            yield

    def get(self, instante, ruta, **params):
        with self.reloj(instante):
            r = self.cliente.get(ruta, params=params)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def horario(self, operador, linea, fecha):
        return self.get(madrid(DOMINGO, 12, 0), '/api/v1/horario', operador=operador, linea=linea,
                        fecha=fecha.isoformat())

    @staticmethod
    def horas(h, parada):
        return next(p['horas'] for s in h['sentidos'] for p in s['paradas'] if p['id'].endswith(f':{parada}'))

    def test_horario_del_25_es_el_del_domingo_en_bu08_e_irunbus(self):
        for operador, linea, parada in (('lurraldebus-tbh', 'BU08', 'DON'), ('irunbus', 'L1', 'IRA')):
            with self.subTest(linea=linea):
                navidad, domingo = self.horario(operador, linea, NAVIDAD), self.horario(operador, linea, DOMINGO)
                self.assertEqual(self.horas(navidad, parada), self.horas(domingo, parada))
                self.assertEqual(self.horas(navidad, parada), [h[:5] for h in DOM])
                self.assertEqual(navidad.get('servicio_estimado'), 'festivo')
                self.assertNotIn('servicio_estimado', domingo)

    def test_dbus_conserva_su_calendario(self):
        h = self.horario('dbus', '28', NAVIDAD)
        self.assertEqual(self.horas(h, 'D1'), [x[:5] for x in FES_DBUS])
        self.assertNotIn('servicio_estimado', h)

    def test_un_dia_normal_no_cambia(self):
        for operador, linea, parada in (('lurraldebus-tbh', 'BU08', 'DON'), ('irunbus', 'L1', 'IRA'),
                                        ('dbus', '28', 'D1')):
            with self.subTest(linea=linea):
                h = self.horario(operador, linea, LUNES)
                self.assertEqual(self.horas(h, parada), [x[:5] for x in LAB])
                self.assertNotIn('servicio_estimado', h)

    def test_ficha_de_parada_el_25(self):
        r = self.get(madrid(NAVIDAD, 10, 0), '/api/v1/parada', id='lurraldebus-tbh:DON')
        (bu08,) = r['lineas']
        self.assertEqual([p['hora'] for p in bu08['pasos']][:1], ['12:00'])
        dbus = self.get(madrid(NAVIDAD, 9, 0), '/api/v1/parada', id='dbus:D1')['lineas'][0]
        self.assertEqual([p['hora'] for p in dbus['pasos']][:1], ['09:30'])

    def test_ficha_de_parada_un_dia_normal(self):
        r = self.get(madrid(LUNES, 10, 0), '/api/v1/parada', id='lurraldebus-tbh:DON')
        self.assertEqual([p['hora'] for p in r['lineas'][0]['pasos']][:1], ['10:15'])

    def test_ficha_de_linea_el_25(self):
        r = self.get(madrid(NAVIDAD, 10, 0), '/api/v1/linea', operador='irunbus', linea='L1')
        self.assertEqual(r.get('servicio_estimado'), 'festivo')
        r = self.get(madrid(LUNES, 10, 0), '/api/v1/linea', operador='irunbus', linea='L1')
        self.assertNotIn('servicio_estimado', r)

    def ir(self, dia, hora):
        return self.get(madrid(DOMINGO, 12, 0), '/api/v1/planificar', desde=f'{DONOSTIA[2]},{DONOSTIA[3]}',
                        hasta=f'{TOLOSA[2]},{TOLOSA[3]}', hora=hora, fecha=dia.isoformat())

    @staticmethod
    def bu08(plan):
        return [t for it in plan['itinerarios'] for t in it['tramos'] if t['tipo'] == 'viaje' and t['linea'] == 'BU08']

    def test_ir_el_25_con_el_servicio_del_domingo(self):
        plan = self.ir(NAVIDAD, '07:50')
        self.assertEqual(min(t['salida'] for t in self.bu08(plan)), '08:00')

    def test_ir_un_dia_normal(self):
        plan = self.ir(LUNES, '07:50')
        self.assertEqual(min(t['salida'] for t in self.bu08(plan)), '08:15')

    def test_ficha_de_parada_el_25_avisa_en_cada_linea_estimada(self):
        bu08 = self.get(madrid(NAVIDAD, 10, 0), '/api/v1/parada', id='lurraldebus-tbh:DON')['lineas'][0]
        self.assertEqual(bu08.get('servicio_estimado'), 'festivo')
        dbus = self.get(madrid(NAVIDAD, 9, 0), '/api/v1/parada', id='dbus:D1')['lineas'][0]
        self.assertNotIn('servicio_estimado', dbus)            # Dbus marca su festivo: no es estimado

    def test_ir_el_25_avisa_arriba_y_en_cada_tramo(self):
        plan = self.ir(NAVIDAD, '07:50')
        tramos = self.bu08(plan)
        self.assertTrue(tramos)
        self.assertEqual({t.get('servicio_estimado') for t in tramos}, {'festivo'})
        self.assertEqual(plan.get('servicio_estimado'), 'festivo')

    def test_sin_festivo_no_hay_campo_en_parada_ni_en_ir(self):
        r = self.get(madrid(LUNES, 10, 0), '/api/v1/parada', id='lurraldebus-tbh:DON')
        self.assertFalse(any('servicio_estimado' in l for l in r['lineas']))
        plan = self.ir(LUNES, '07:50')
        self.assertNotIn('servicio_estimado', plan)
        self.assertFalse(any('servicio_estimado' in t for it in plan['itinerarios'] for t in it['tramos']))
