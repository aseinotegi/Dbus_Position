"""Programar una salida (#202): búhos de la madrugada siguiente, red del día sin preparar y días en memoria."""

import gc
import sys
import tempfile
import threading
import time
import types
import unittest
from datetime import date, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from plataforma.planificador import api as api_mod, servicio as srv
from plataforma.planificador.api import crear_app
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import red as red_mod
from plataforma.red_multimodal.red import calcular_transbordos
from tests.plataforma import test_reloj_fijo as reloj_fijo

H = 3600
A = '43.3000,-1.9800'          # junto a la parada A
C = '43.3500,-1.9800'          # junto a la parada C (5,6 km: andando, más de 90 min, no se ofrece; #251)


def red_dia(dia, patrones):
    paradas = {f'dbus:{x}': {'nombre': x, 'lat': lat, 'lon': -1.98, 'operador': 'dbus', 'modos': ['bus']}
               for x, lat in (('A', 43.300), ('B', 43.325), ('C', 43.350))}
    return {'fecha': dia.isoformat(), 'version': red_mod.VERSION, 'paradas': paradas,
            'transbordos': calcular_transbordos(paradas), 'patrones': patrones}


def patron(linea, viajes):
    return {'id': f'dbus:{linea}', 'operador': 'dbus', 'linea': linea, 'modo': 'bus', 'destino': 'C',
            'paradas': ['dbus:A', 'dbus:B', 'dbus:C'], 'viajes': viajes}


def viaje(i, t0, **extra):
    s = [t0, t0 + 600, t0 + 1200]
    return {'id': i, 'llegadas': s, 'salidas': list(s), 'sube': None, 'baja': None, **extra}


class Base(unittest.TestCase):
    INSTANTE = reloj_fijo.MEDIODIA          # reloj fijo con zona: nada depende de la hora ni la zona de la máquina

    def setUp(self):
        # Como en producción (TZ=Europe/Madrid): el servicio y la API ven el mismo instante y el mismo día de Madrid
        self.hoy = reloj_fijo.fijar(self, self.INSTANTE, (srv,), solo_datetime=(api_mod,))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.s.arrancar = lambda: None                     # sin hilos de fondo: la prueba controla las redes
        self.cliente = TestClient(crear_app(self.s, estaciones_bici=mock.Mock(), bidegorris=mock.Mock(),
                                            vias=mock.Mock()), raise_server_exceptions=False)
        self.addCleanup(self.cliente.close)

    def planificar(self, dia, hora):
        return self.cliente.get('/api/v1/planificar', params={'desde': A, 'hasta': C, 'fecha': dia.isoformat(),
                                                              'hora': hora})

    @staticmethod
    def lineas(respuesta):
        return [[(t['linea'], t['salida']) for t in it['tramos'] if t['tipo'] == 'viaje']
                for it in respuesta.json()['itinerarios']]


class TestRelojMedianocheUTC(Base):
    """#214: en la CI (máquina en UTC), a las 23:37 UTC la API ya está en el día siguiente de Madrid."""
    INSTANTE = reloj_fijo.UTC_2337

    def setUp(self):
        # La máquina de la CI está en UTC: su ``date.today()`` aún da el 14/12, y la API (Madrid) ya el 15/12
        reloj_fijo.fijar(self, self.INSTANTE, (sys.modules[__name__], srv), solo_datetime=(api_mod,),
                         zona=timezone.utc)
        super().setUp()

    def test_a_las_2337_utc_se_planifica_hoy_en_madrid(self):
        """Regresión (#214): la prueba pedía el día de la máquina (UTC) y la API respondía 422 «entre hoy y los
        próximos 7 días»."""
        madrid = date(2026, 12, 15)
        red_mod.guardar(red_dia(self.hoy, [patron('8', [viaje('d1', 8 * H)])]), self.s.ruta(self.hoy))
        r = self.planificar(self.hoy, '07:30')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['fecha'], madrid.isoformat())
        self.assertEqual(self.lineas(r), [[('8', '08:00')]])
        for fuera in (madrid - timedelta(days=1), madrid + timedelta(days=8)):    # el límite no se rebaja
            with self.subTest(fecha=fuera):
                self.assertEqual(self.planificar(fuera, '07:30').status_code, 422)


class TestMadrugada(Base):
    def setUp(self):
        super().setUp()
        # sábado (mañana): línea 8 de día; domingo (pasado mañana): el búho B1 a las 00:05, del servicio del domingo
        self.sabado, self.domingo = self.hoy + timedelta(days=1), self.hoy + timedelta(days=2)
        self.s.redes[self.sabado] = red_dia(self.sabado, [patron('8', [viaje('d1', 8 * H)])])
        self.s.redes[self.domingo] = red_dia(self.domingo, [patron('B1', [viaje('n1', 5 * 60), viaje('n2', 5 * H)])])

    def test_sabado_a_las_2330_sale_el_buho_de_las_0005(self):
        """Regresión: la red del sábado no tiene el búho de las 00:05 (es del día de servicio del domingo)."""
        r = self.planificar(self.sabado, '23:30')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn([('B1', '24:05')], self.lineas(r))
        self.assertEqual(r.json()['fecha'], self.sabado.isoformat())


class TestOtroDia(Base):
    def test_fecha_futura_sin_horas_previstas_ni_avisos(self):
        """Contrato: otro día solo da horario programado, aunque la red guardada traiga marcas de tiempo real."""
        dia = self.hoy + timedelta(days=2)
        self.s.redes[dia] = red_dia(dia, [patron('8', [viaje('d1', 8 * H, tiempo_real='gps',
                                                             salidas_prog=[8 * H, 8 * H + 600, 8 * H + 1200],
                                                             llegadas_prog=[8 * H, 8 * H + 600, 8 * H + 1200])])])
        r = self.planificar(dia, '07:30')
        self.assertEqual(r.status_code, 200, r.text)
        cuerpo = r.json()
        self.assertIsNone(cuerpo['tiempo_real'])
        self.assertNotIn('avisos', cuerpo)
        tramos = [t for it in cuerpo['itinerarios'] for t in it['tramos'] if t['tipo'] == 'viaje']
        self.assertEqual([t['linea'] for t in tramos], ['8'])
        self.assertFalse(any(t.get('tiempo_real') or 'retraso_salida_min' in t for t in tramos))
        self.assertEqual([it['con_tiempo_real'] for it in cuerpo['itinerarios']], [0])


class TestRedSinPreparar(Base):
    def test_red_del_dia_sin_preparar_da_503_y_no_se_construye_en_la_peticion(self):
        """Regresión: la petición construía la red (≈19 s) o fallaba con 500."""
        dia = self.hoy + timedelta(days=3)
        hilos = []
        hecho = threading.Event()

        def asegurar(dia_, forzar=False):
            hilos.append(threading.current_thread().name)
            hecho.set()

        with mock.patch.object(red_mod, 'construir') as construir, \
                mock.patch.object(self.s, 'asegurar_red', side_effect=asegurar):
            r = self.planificar(dia, '10:00')
            self.assertEqual(r.status_code, 503, r.text)
            self.assertTrue(hecho.wait(5))                  # se prepara aparte...
        self.assertEqual(r.headers.get('Retry-After'), '30')
        self.assertEqual(hilos, [f'red-{dia}'])             # ...en su hilo, no en el de la petición
        construir.assert_not_called()

    def test_red_de_version_antigua_da_503_sin_reconstruirla_en_la_peticion(self):
        dia = self.hoy + timedelta(days=3)
        red_mod.guardar(dict(red_dia(dia, []), version=red_mod.VERSION - 1), self.s.ruta(dia))
        peticion = []

        def asegurar(dia_, forzar=False):
            peticion.append(threading.current_thread().name)

        with mock.patch.object(red_mod, 'construir') as construir, \
                mock.patch.object(self.s, 'asegurar_red', side_effect=asegurar):
            r = self.planificar(dia, '10:00')
            self.assertEqual(r.status_code, 503, r.text)
            for _ in range(500):
                if peticion:
                    break
                time.sleep(0.01)
        self.assertEqual(peticion, [f'red-{dia}'])        # la reconstrucción va aparte
        construir.assert_not_called()

    def test_tras_prepararla_aparte_se_planifica(self):
        dia = self.hoy + timedelta(days=3)

        def construir(dia_, forzar=False):
            red_mod.guardar(red_dia(dia, [patron('8', [viaje('d1', 8 * H)])]), self.s.ruta(dia))

        with mock.patch.object(self.s, 'asegurar_red', side_effect=construir):
            self.assertEqual(self.planificar(dia, '07:30').status_code, 503)
            for _ in range(500):                           # el hilo de fondo termina en milisegundos
                if self.planificar(dia, '07:30').status_code == 200:
                    break
                time.sleep(0.01)
            r = self.planificar(dia, '07:30')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.lineas(r), [[('8', '08:00')]])


class TestDiasEnMemoria(Base):
    def test_como_mucho_hoy_manana_y_un_dia_mas(self):
        """Regresión: quedaban en memoria hasta 9 redes (de ayer a hoy+7) y el contenedor tiene 1 GiB."""
        for n in range(6):
            d = self.hoy + timedelta(days=n)
            red_mod.guardar(red_dia(d, [patron('8', [viaje('d1', 8 * H)])]), self.s.ruta(d))
        for n in range(6):
            r = self.planificar(self.hoy + timedelta(days=n), '07:30')
            self.assertEqual(r.status_code, 200, r.text)
        ultimo = self.hoy + timedelta(days=5)
        self.assertLessEqual(set(self.s.redes), {self.hoy, self.hoy + timedelta(days=1), ultimo})
        self.assertIn(ultimo, self.s.redes)
        self.assertLessEqual(set(self.s.planes), set(self.s.redes))


def redes_vivas(servicio):
    """Redes de prueba que retiene el servicio por cualquier camino (atributos, cachés, planificadores...)."""
    gc.collect()
    vistos, pendientes, redes = set(), [servicio], []
    while pendientes:
        o = pendientes.pop()
        if id(o) in vistos or isinstance(o, (type, types.ModuleType, types.FunctionType, threading.Thread)):
            continue
        vistos.add(id(o))
        if isinstance(o, dict) and str(o.get('marca', '')).startswith('red-'):
            redes.append(o)
        pendientes.extend(gc.get_referents(o))
    return redes


def guardar_marcada(s, dia, patrones):
    red_mod.guardar(dict(red_dia(dia, patrones), marca=f'red-{dia}'), s.ruta(dia))


class TestMemoriaDeVerdad(Base):
    def test_tras_la_madrugada_y_una_expulsion_no_queda_ninguna_red_fuera(self):
        """Regresión (#204): la caché de planificar de madrugada retenía la red expulsada de pasado mañana y la
        ampliada con su Planificador; la prueba anterior solo miraba ``redes``."""
        dias = [self.hoy + timedelta(days=n) for n in (0, 1, 2, 3, 5)]
        for d in dias:
            guardar_marcada(self.s, d, [patron('8', [viaje('d1', 8 * H), viaje('n1', 5 * 60)])])
        self.assertEqual(self.planificar(dias[0], '10:00').status_code, 200)
        self.assertEqual(self.planificar(dias[1], '23:30').status_code, 200)   # suma la madrugada de hoy+2
        for d in dias[3:]:                                                      # hoy+3 y hoy+5 la expulsan
            self.assertEqual(self.planificar(d, '10:00').status_code, 200)
        vivas = redes_vivas(self.s)
        en_redes = list(self.s.redes.values())
        fuera = [r['marca'] for r in vivas if not any(r is x for x in en_redes)]
        self.assertEqual(fuera, [])
        self.assertLessEqual(len(vivas), 3)

    def test_la_prevista_sustituida_no_queda_retenida(self):
        """Regresión (#204): tras medianoche la caché seguía reteniendo la prevista de ayer hasta las 20:00."""
        manana = self.hoy + timedelta(days=1)
        guardar_marcada(self.s, manana, [patron('B1', [viaje('n1', 5 * 60)])])
        prevista = dict(red_dia(self.hoy, [patron('8', [viaje('d1', 22 * H)])]), marca='red-prevista-1')
        ahora = srv.datetime.now(srv.timezone.utc)
        self.s.previsto = (self.hoy, prevista, srv.Planificador(prevista), ahora, {'viajes': {}})
        self.assertEqual(self.planificar(self.hoy, '23:30').status_code, 200)
        nueva = dict(red_dia(self.hoy, []), marca='red-prevista-2')
        with self.s.lock:                                  # lo que hace refrescar_previsto cada 30 s
            self.s.previsto = (self.hoy, nueva, srv.Planificador(nueva), ahora, {'viajes': {}})
        del prevista
        self.s.limpiar_caches()
        self.assertNotIn('red-prevista-1', [r['marca'] for r in redes_vivas(self.s)])

    def test_la_cache_de_madrugada_sin_uso_se_vacia(self):
        manana = self.hoy + timedelta(days=1)
        for d in (self.hoy, manana):
            guardar_marcada(self.s, d, [patron('8', [viaje('d1', 22 * H), viaje('n1', 5 * 60)])])
        self.assertEqual(self.planificar(self.hoy, '23:30').status_code, 200)
        self.assertIsNotNone(self.s._cache_plan_madrugada)
        self.s.limpiar_caches()
        self.assertIsNotNone(self.s._cache_plan_madrugada)            # recién usada: se queda
        reloj = time.monotonic() + srv.CACHE_MADRUGADA_S + 1
        with mock.patch.object(srv.time, 'monotonic', return_value=reloj):
            self.s.limpiar_caches()
        self.assertIsNone(self.s._cache_plan_madrugada)


class TestPlanificadorUnaVez(Base):
    def test_peticiones_a_la_vez_construyen_un_solo_planificador(self):
        """Regresión (#204): cuatro peticiones simultáneas a un día recién cargado construían cuatro."""
        dia = self.hoy + timedelta(days=3)
        red_mod.guardar(red_dia(dia, [patron('8', [viaje('d1', 8 * H)])]), self.s.ruta(dia))
        construidos = []
        real = srv.Planificador

        def lento(red, *resto):
            construidos.append(red['fecha'])
            time.sleep(0.3)
            return real(red, *resto)

        respuestas = []
        with mock.patch.object(srv, 'Planificador', side_effect=lento):
            hilos = [threading.Thread(target=lambda: respuestas.append(self.planificar(dia, '07:30').status_code))
                     for _ in range(4)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()
        self.assertEqual(respuestas, [200] * 4)
        self.assertEqual(construidos, [dia.isoformat()])


def esperar(condicion, segundos=5):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return condicion()


class TestFicheroRoto(Base):
    def test_gzip_con_deflate_danado_da_503_se_aparta_y_se_rehace(self):
        """Regresión (#204): un gzip con el contenido dañado (``zlib.error``) daba 500 para siempre."""
        dia = self.hoy + timedelta(days=3)
        ruta = self.s.ruta(dia)
        red_mod.guardar(red_dia(dia, [patron('8', [viaje('d1', 8 * H)])]), ruta)
        datos = bytearray(ruta.read_bytes())
        for i in range(30, min(len(datos) - 10, 300)):
            datos[i] ^= 0xFF                               # cabecera gzip intacta, deflate dañado
        ruta.write_bytes(bytes(datos))
        roto = bytes(datos)
        rehechas = []

        def rehacer(dia_, forzar=False):
            rehechas.append(dia_)
            red_mod.guardar(red_dia(dia, [patron('8', [viaje('d1', 8 * H)])]), ruta)

        with mock.patch.object(self.s, 'asegurar_red', side_effect=rehacer):
            r = self.planificar(dia, '07:30')
            self.assertEqual(r.status_code, 503, r.text)
            self.assertEqual(r.headers.get('Retry-After'), '30')
            self.assertTrue(esperar(lambda: self.planificar(dia, '07:30').status_code == 200))
        self.assertEqual(rehechas, [dia])
        apartados = list((self.s.carpeta_red / 'cuarentena').glob(f'red-{dia:%Y%m%d}-*.json.gz'))
        self.assertEqual([p.read_bytes() for p in apartados], [roto])     # no se borra: queda para examinarlo

    def test_json_que_no_es_una_red_da_503(self):
        dia = self.hoy + timedelta(days=3)
        red_mod.guardar(['no', 'es', 'una', 'red'], self.s.ruta(dia))
        with mock.patch.object(self.s, 'asegurar_red'):
            self.assertEqual(self.planificar(dia, '07:30').status_code, 503)
            self.assertTrue(esperar(lambda: not self.s._preparando))


class TestEsperaTrasFallo(Base):
    def test_si_la_preparacion_falla_no_se_relanza_hasta_pasada_la_espera(self):
        """Regresión (Q31): cada petición relanzaba una construcción de ≈19 s que fallaba otra vez."""
        dia = self.hoy + timedelta(days=3)
        intentos = []

        def falla(dia_, forzar=False):
            intentos.append(dia_)
            raise RuntimeError('No hay GTFS')

        with mock.patch.object(self.s, 'asegurar_red', side_effect=falla):
            self.assertEqual(self.planificar(dia, '07:30').status_code, 503)
            self.assertTrue(esperar(lambda: intentos and not self.s._preparando))
            for _ in range(3):
                self.assertEqual(self.planificar(dia, '07:30').status_code, 503)
            time.sleep(0.2)
            self.assertEqual(len(intentos), 1)
            despues = time.monotonic() + srv.ESPERA_FALLO_S + 1
            with mock.patch.object(srv.time, 'monotonic', return_value=despues):
                self.assertEqual(self.planificar(dia, '07:30').status_code, 503)
            self.assertTrue(esperar(lambda: len(intentos) == 2))


# Las pruebas que piden hoy, repetidas en instantes en que una zona equivocada da otro día de Madrid (#214). Solo las
# que una mutación del «hoy» hace fallar: el servicio en UTC (23:37 UTC), con +1 fijo (víspera del horario de invierno)
# o la API o el servicio con +2 fijo (víspera del de verano). Las que piden mañana o más tarde no detectan nada.
_PREVISTA = ['test_la_prevista_sustituida_no_queda_retenida']
for _clase, _sufijo, _instante, _pruebas in (
        (TestMemoriaDeVerdad, 'A2337UTC', reloj_fijo.UTC_2337, _PREVISTA),
        (TestMemoriaDeVerdad, 'VisperaDelHorarioDeInvierno', reloj_fijo.VISPERA_INVIERNO, _PREVISTA),
        (TestMemoriaDeVerdad, 'VisperaDelHorarioDeVerano', reloj_fijo.VISPERA_VERANO,
         [n for n in dir(TestMemoriaDeVerdad) if n.startswith('test')]),
        (TestDiasEnMemoria, 'VisperaDelHorarioDeVerano', reloj_fijo.VISPERA_VERANO,
         ['test_como_mucho_hoy_manana_y_un_dia_mas'])):
    _c = reloj_fijo.repetir(_clase, _sufijo, _instante, _pruebas)
    globals()[_c.__name__] = _c
del _clase, _sufijo, _instante, _pruebas, _c
