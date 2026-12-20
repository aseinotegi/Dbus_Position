"""Horarios de línea e «Ir» alrededor de la medianoche (#479, #480): una sola regla de qué día es cada salida.

Red sintética con el calendario de estas semanas, construida desde GTFS como en producción:

- T1 (tren, como Euskotren): el sábado 19/12 trae los trenes de la noche del viernes (00:34–02:34) y el último del
  sábado como «24:04»; el domingo 20/12, los de toda la noche del sábado (00:34–06:34). De lunes a viernes, el
  último es «24:04»; el viernes 25/12 (festivo) se quita el laborable y entra un servicio de festivo.
- B3 (búho, como Dbus): sus viajes de madrugada son del día de servicio siguiente («00:21» del domingo).

Regla (#480): «hoy» es el día del reloj en Madrid y cada salida va en el día del reloj en que ocurre. Se comprueba
a las 23:55, 00:03 y 03:00 de sábado a domingo, de domingo a lunes y de víspera de festivo a festivo, que el
horario de línea («Hoy») y el planificador («Ir») dan la misma próxima salida, y que nada cambia de un minuto a
otro sin que cambie el día.
"""

import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador import api as api_mod, criterio, servicio as srv
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from tests.plataforma import test_reloj_fijo as reloj_fijo
from tests.plataforma.test_red_multimodal import escribir_zip

MADRID = reloj_fijo.MADRID
SABADO = date(2026, 12, 19)
INT = (43.3142, -1.9549)        # «Intxaurrondo»
LAS = (43.2700, -2.0200)        # «Lasarte», a 7 km: andando no compite (#251)
TXARA = (43.3140, -1.9558)      # «Txara II»
BOULEVARD = (43.3220, -1.9850)  # 2,6 km: tampoco compite con el búho a esas horas de la noche si llega antes


def hm(h, m=0):
    return f'{h:02d}:{m:02d}:00'


def mas(hora, minutos):
    h, m, _s = (int(x) for x in hora.split(':'))
    t = h * 60 + m + minutos
    return hm(t // 60, t % 60)


def tren(salidas_int):
    """stop_times de la T1 de INT a LAS (20 min)."""
    return [(hora, [('INT', hora), ('ANO', mas(hora, 10)), ('LAS', mas(hora, 20))]) for hora in salidas_int]


NOCHE_VIERNES = [hm((34 + 30 * i) // 60, (34 + 30 * i) % 60) for i in range(5)]    # 00:34 … 02:34
NOCHE_SABADO = [hm((34 + 30 * i) // 60, (34 + 30 * i) % 60) for i in range(13)]   # 00:34 … 06:34
VIAJES_T1 = {
    'SAB': NOCHE_VIERNES + [hm(7, 4), hm(12, 4), hm(23, 34), hm(24, 4)],
    'DOM': NOCHE_SABADO + [hm(7, 4), hm(12, 4), hm(23, 4)],
    'LAB': [hm(7, 4), hm(12, 4), hm(23, 34), hm(24, 4)],
    'FES': [hm(9, 4), hm(21, 4)],
}


def gtfs_euskotren(ruta):
    trips, stop_times = [], []
    for servicio, horas in VIAJES_T1.items():
        for i, (hora, paradas) in enumerate(tren(horas)):
            tid = f'{servicio}{i}'
            trips.append(f'T1,{servicio},{tid},Lasarte-Oria')
            stop_times += [f'{tid},{h},{h},{pid},{n}' for n, (pid, h) in enumerate(paradas, 1)]
    escribir_zip(ruta, {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n'
                     f'INT,Intxaurrondo,{INT[0]},{INT[1]}\nANO,Añorga,43.2950,-2.0100\nLAS,Lasarte-Oria,{LAS[0]},{LAS[1]}\n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type\nT1,T1,Hendaia-Lasarte,2\n',
        'calendar.txt': 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                        'SAB,0,0,0,0,0,1,0,20261219,20261219\nDOM,0,0,0,0,0,0,1,20261220,20261220\n'
                        'LAB,1,1,1,1,1,0,0,20261214,20261231\n',
        'calendar_dates.txt': 'service_id,date,exception_type\nLAB,20261225,2\nFES,20261225,1\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign\n' + '\n'.join(trips) + '\n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n' + '\n'.join(stop_times) + '\n',
    })


def gtfs_dbus(ruta):
    """B3: búho del día de servicio siguiente (domingo 00:21 y 01:21 de Txara II a Boulevard)."""
    escribir_zip(ruta, {
        'stops.txt': 'stop_id,stop_name,stop_lat,stop_lon\n'
                     f'93,Txara II,{TXARA[0]},{TXARA[1]}\nBLV,Boulevard,{BOULEVARD[0]},{BOULEVARD[1]}\n',
        'routes.txt': 'route_id,route_short_name,route_long_name,route_type\nB3,B3,Egia - Boulevard,3\n',
        'calendar.txt': 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                        'DOM,0,0,0,0,0,0,1,20261214,20261231\n',
        'trips.txt': 'route_id,service_id,trip_id,trip_headsign\nB3,DOM,b1,Boulevard\nB3,DOM,b2,Boulevard\n',
        'stop_times.txt': 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                          'b1,00:21:00,00:21:00,93,1\nb1,00:40:00,00:40:00,BLV,2\n'
                          'b2,01:21:00,01:21:00,93,1\nb2,01:40:00,01:40:00,BLV,2\n',
    })


def madrid(dia, h, m):
    return datetime(dia.year, dia.month, dia.day, h, m, tzinfo=MADRID)


def minutos(hhmm):
    h, m = (int(x) for x in hhmm.split(':')[:2])
    return h * 60 + m


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = Path(cls.tmp.name)
        for carpeta, crear in (('euskotren', gtfs_euskotren), ('dbus', gtfs_dbus)):
            ruta = raiz / 'gtfs' / carpeta / 'red' / 'gtfs' / carpeta / '20261213-abc.zip'
            ruta.parent.mkdir(parents=True)
            crear(ruta)
        cls.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        cls.s.arrancar = lambda: None                    # sin hilos de fondo: la prueba prepara redes y horarios
        with cls.reloj(madrid(SABADO, 12, 0)), mock.patch.object(srv, 'log'):
            for n in range(7):                           # del sábado 19 al viernes 25 (festivo)
                cls.s.asegurar_red(SABADO + timedelta(days=n))
            cls.s.revisar_horarios(hoy=SABADO)
        cls.cliente = TestClient(crear_app(cls.s, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                           vias=mock.Mock()), raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        cls.cliente.close()
        cls.tmp.cleanup()

    @staticmethod
    @contextmanager
    def reloj(instante):
        """El reloj de producción (TZ=Europe/Madrid) en el servicio y en la API, solo dentro del bloque."""
        falso_date, falso_datetime, _dia = reloj_fijo.reloj_en(instante)
        with ExitStack() as pila:
            pila.enter_context(mock.patch.object(srv, 'date', falso_date))
            pila.enter_context(mock.patch.object(srv, 'datetime', falso_datetime))
            pila.enter_context(mock.patch.object(api_mod, 'datetime', falso_datetime))
            yield

    def horario(self, instante, fecha=None, operador='euskotren', linea='T1'):
        q = {'operador': operador, 'linea': linea, **({'fecha': fecha.isoformat()} if fecha else {})}
        with self.reloj(instante):
            r = self.cliente.get('/api/v1/horario', params=q)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    @staticmethod
    def horas(h, parada):
        return next((p['horas'] for s in h['sentidos'] for p in s['paradas'] if p['id'].endswith(f':{parada}')), [])

    def proxima_en_horario(self, instante, parada, operador='euskotren', linea='T1', margen_min=0):
        """Próxima salida según los horarios de línea, como la vería alguien: la primera de «Hoy» desde la hora del
        reloj (más ``margen_min``) y, si hoy no quedan, la primera de «Mañana». Minutos desde la medianoche de hoy."""
        hoy = self.horario(instante, operador=operador, linea=linea)
        ahora = instante.hour * 60 + instante.minute + margen_min
        quedan = [minutos(x) for x in self.horas(hoy, parada) if minutos(x) >= ahora]
        if quedan:
            return quedan[0]
        manana = self.horario(instante, fecha=instante.date() + timedelta(days=1), operador=operador, linea=linea)
        return 1440 + minutos(self.horas(manana, parada)[0])

    def proxima_en_plan(self, instante, desde, hasta, linea):
        """Primera salida de ``linea`` que ofrece «Ir» saliendo ahora, en minutos desde la medianoche de hoy; None si
        no ofrece ninguna (más allá de su ventana de ``VENTANA_PLAN_S`` no busca)."""
        with self.reloj(instante):
            r = self.cliente.get('/api/v1/planificar', params={'desde': f'{desde[0]},{desde[1]}',
                                                               'hasta': f'{hasta[0]},{hasta[1]}'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['fecha'], instante.date().isoformat(), 'el plan es del día del reloj')
        salidas = [minutos(t['salida']) for it in r.json()['itinerarios'] for t in it['tramos']
                   if t['tipo'] == 'viaje' and t['linea'] == linea]
        return min(salidas, default=None)


DOMINGO, LUNES = SABADO + timedelta(days=1), SABADO + timedelta(days=2)
VISPERA, FESTIVO = date(2026, 12, 24), date(2026, 12, 25)
NOCHE_COMPLETA = ['00:04'] + [x[:5] for x in NOCHE_SABADO]
CAMBIOS = (('sábado → domingo', SABADO, DOMINGO), ('domingo → lunes', DOMINGO, LUNES),
           ('víspera → festivo', VISPERA, FESTIVO))


class TestHorarioDeLineaPorDiaDelReloj(Base):
    def test_t1_desde_intxaurrondo_el_domingo_trae_toda_la_noche_y_el_de_las_0004(self):
        """#479: el domingo 20 a las 00:03, «Hoy» es el domingo y trae los trenes de toda la noche, incluido el de
        las 00:04 (el «24:04» del sábado). Antes faltaba: era del horario del sábado, que ya no se puede abrir."""
        for instante in (madrid(DOMINGO, 0, 2), madrid(DOMINGO, 0, 3), madrid(DOMINGO, 3, 0)):
            with self.subTest(instante=instante.strftime('%H:%M')):
                h = self.horario(instante)
                self.assertEqual((h['fecha'], h['dias'][0]['fecha']), (DOMINGO.isoformat(), DOMINGO.isoformat()))
                self.assertEqual(self.horas(h, 'INT')[:14], NOCHE_COMPLETA)

    def test_cada_salida_en_el_dia_del_reloj_una_sola_vez(self):
        """El sábado ya no acaba con un «00:04» (es del domingo), y el festivo empieza con el «24:04» del jueves."""
        esperado = {
            SABADO: ['00:04'] + [x[:5] for x in NOCHE_VIERNES] + ['07:04', '12:04', '23:34'],
            DOMINGO: NOCHE_COMPLETA + ['07:04', '12:04', '23:04'],
            LUNES: ['07:04', '12:04', '23:34'],
            VISPERA: ['00:04', '07:04', '12:04', '23:34'],
            FESTIVO: ['00:04', '09:04', '21:04'],
        }
        for dia, horas in esperado.items():
            with self.subTest(dia=dia.isoformat()):
                self.assertEqual(self.horas(self.horario(madrid(SABADO, 12, 0), fecha=dia), 'INT'), horas)


class TestHoyIgualQueIr(Base):
    def test_a_las_2355_0003_y_0300_horario_e_ir_dan_la_misma_proxima_salida(self):
        """#480: a la misma hora, la próxima T1 de Intxaurrondo es la misma en los horarios de línea y en «Ir». Desde
        #486, «Ir» cuenta los 3 min de bajar al andén: es la primera del horario a la que se llega con ellos."""
        bajar = criterio.ACCESO_EUSKOTREN_S // 60
        for nombre, antes, despues in CAMBIOS:
            for instante in (madrid(antes, 23, 55), madrid(despues, 0, 3), madrid(despues, 3, 0)):
                with self.subTest(cambio=nombre, instante=instante.strftime('%d %H:%M')):
                    horario = self.proxima_en_horario(instante, 'INT', margen_min=bajar)
                    plan = self.proxima_en_plan(instante, INT, LAS, 'T1')
                    if plan is None:             # «Ir» no mira más allá de su ventana: el horario tampoco da nada antes
                        ahora = instante.hour * 60 + instante.minute
                        self.assertGreater(horario - ahora, srv.VENTANA_PLAN_S // 60)
                    else:
                        self.assertEqual(horario, plan)


class TestSinSaltosDeUnMinutoAOtro(Base):
    """Lo que ya se cumplía en el servidor y se conserva (el salto de #479 era de la caché del navegador)."""

    def test_hoy_no_cambia_de_un_minuto_a_otro_sin_que_cambie_el_dia(self):
        for nombre, antes, despues in CAMBIOS:
            with self.subTest(cambio=nombre):
                tarde = [self.horario(madrid(antes, 23, m)) for m in (55, 57, 59)]
                noche = [self.horario(madrid(despues, h, m)) for h, m in ((0, 0), (0, 2), (0, 3), (2, 59), (3, 0))]
                self.assertTrue(all(x == tarde[0] for x in tarde))
                self.assertTrue(all(x == noche[0] for x in noche))
                self.assertEqual((tarde[0]['hoy'], noche[0]['hoy']), (antes.isoformat(), despues.isoformat()))
                self.assertEqual(noche[0]['dias'][0]['fecha'], despues.isoformat(), 'la fila empieza en hoy')

    def test_el_festivo_tiene_su_servicio_y_se_ve_desde_la_vispera(self):
        h = self.horario(madrid(VISPERA, 23, 55), fecha=FESTIVO)
        self.assertEqual(self.horas(h, 'INT'), ['00:04', '09:04', '21:04'])
        self.assertEqual({d['fecha']: d['salidas'] for d in h['dias']}, {VISPERA.isoformat(): 4, FESTIVO.isoformat(): 3})

    def test_buho_de_dbus_del_dia_de_servicio_siguiente(self):
        """B3 (Txara II): sus salidas de madrugada salen en el domingo, en el horario y en «Ir»."""
        for instante in (madrid(SABADO, 23, 55), madrid(DOMINGO, 0, 3)):
            with self.subTest(instante=instante.strftime('%d %H:%M')):
                self.assertEqual(self.proxima_en_horario(instante, '93', 'dbus', 'B3') % 1440, 21)
                self.assertEqual(self.proxima_en_plan(instante, TXARA, BOULEVARD, 'B3') % 1440, 21)
        self.assertEqual(self.horas(self.horario(madrid(DOMINGO, 0, 3), operador='dbus', linea='B3'), '93'),
                         ['00:21', '01:21'])


class TestFichaDeParadaHoraDeReloj(unittest.TestCase):
    def test_paso_de_despues_de_medianoche_con_hora_de_reloj(self):
        """#479: a las 23:55 la ficha de parada decía «24:21» del B3; la hora del reloj es 00:21, en 26 minutos."""
        servicio = mock.Mock()
        paso = {'salida_s': 86400 + 21 * 60, 'programada_s': 86400 + 21 * 60, 'tiempo_real': False}
        servicio.salidas_parada.return_value = (
            {'nombre': 'Txara II', 'operador': 'dbus'},
            [{'linea': 'B3', 'destino': 'Boulevard', 'operador': 'dbus', 'grupo': 'dbus', 'modo': 'bus',
              'color': None, 'pasos': [paso]}],
            23 * 3600 + 55 * 60)
        with TestClient(crear_app(servicio, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                  vias=mock.Mock())) as cliente:
            r = cliente.get('/api/v1/parada', params={'id': 'dbus:93'})
        self.assertEqual(r.status_code, 200, r.text)
        x = r.json()['lineas'][0]['pasos'][0]
        self.assertEqual((x['hora'], x['programada'], x['minutos']), ('00:21', '00:21', 26))
        self.assertEqual(r.json()['hora_local'], '23:55')


if __name__ == '__main__':
    unittest.main()
