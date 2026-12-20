"""Paseos por la calle (#255): red peatonal sintética con una «bahía» como la de Pasaia.

    A ·  1 ─────────── (agua) ─────────── 6  · B        A y B a 320 m en línea recta, 2,3 km por la calle
         │                                 │
         2                                 5
         │                                 │
         3 ─────────────────────────────── 4            fondo de la bahía (``FONDO`` m más abajo)
"""

import math
import tempfile
from array import array
import unittest
from pathlib import Path
from unittest import mock

from plataforma.planificador import pie
from plataforma.planificador.api import itinerario_json
from plataforma.planificador.raptor import (ANDAR_MAX_S, Itinerario, Planificador, Tramo, a_pie, andar_detras)
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal.red import RODEO, VELOCIDAD_PIE, calcular_transbordos, distancia_m

LAT, LON = 43.320, -1.920
M_LAT = 111_195.0
M_LON = M_LAT * math.cos(math.radians(LAT))
H = 3600


def en(x, y):
    """(lat, lon) a ``x`` m al este y ``y`` m al norte de (LAT, LON)."""
    return LAT + y / M_LAT, LON + x / M_LON


def grafo_bahia(fondo=1000, ancho=300, extra=()):
    """La bahía del dibujo; ``extra``: vías [(x, y), …] más."""
    vias = [[(0, fondo), (0, fondo / 2), (0, 0)], [(0, 0), (ancho, 0)],
            [(ancho, 0), (ancho, fondo / 2), (ancho, fondo)], *extra]
    ids, listas = {}, []
    for v in vias:
        listas.append([ids.setdefault(p, len(ids) + 1) for p in v])
    nodos = [(n, *en(*p)) for p, n in ids.items()]
    return pie.construir_de_vias(listas, lambda _ids: iter(nodos))


def parada(nombre, lat, lon):
    return {'nombre': nombre, 'lat': lat, 'lon': lon, 'operador': 'bus', 'modos': ['bus']}


def patron(pid, linea, paradas, horas):
    viajes = [{'id': f'{pid}-{n}', 'llegadas': h, 'salidas': h, 'sube': None, 'baja': None}
              for n, h in enumerate(horas)]
    return {'id': pid, 'operador': 'bus', 'linea': linea, 'modo': 'bus', 'destino': paradas[-1],
            'paradas': paradas, 'viajes': viajes}


def red_de(paradas, patrones):
    red = {'fecha': '2026-12-14', 'paradas': paradas, 'patrones': patrones}
    red['transbordos'] = calcular_transbordos(paradas)
    return red


A, B = en(-10, 1000), en(310, 1000)


class TestQueEsCalle(unittest.TestCase):
    def test_se_anda_por_calles_y_sendas_pero_no_por_autovias_ni_fincas_privadas(self):
        self.assertTrue(pie.transitable({'highway': 'footway'}))
        self.assertTrue(pie.transitable({'highway': 'residential', 'bridge': 'yes'}))
        self.assertTrue(pie.transitable({'highway': 'steps'}))
        self.assertFalse(pie.transitable({'highway': 'motorway'}))
        self.assertFalse(pie.transitable({'highway': 'trunk'}))
        self.assertTrue(pie.transitable({'highway': 'trunk', 'foot': 'yes'}))
        self.assertFalse(pie.transitable({'highway': 'service', 'access': 'private'}))
        self.assertTrue(pie.transitable({'highway': 'service', 'access': 'private', 'foot': 'yes'}))
        self.assertFalse(pie.transitable({'highway': 'path', 'foot': 'no'}))
        self.assertFalse(pie.transitable({'route': 'ferry'}))           # la motora no es calle
        self.assertFalse(pie.transitable({'highway': 'construction'}))


class TestGrafo(unittest.TestCase):
    def test_rodea_la_bahia_en_vez_de_cruzar_el_agua(self):
        g = grafo_bahia()
        metros, puntos = g.camino(*A, *B)
        self.assertAlmostEqual(metros, 2320, delta=15)            # 1.000 + 300 + 1.000 + 10 + 10
        self.assertEqual(puntos[0], A)
        self.assertEqual(puntos[-1], B)
        self.assertLess(min(p[0] for p in puntos), en(0, 5)[0])   # pasa por el fondo de la bahía

    def test_sin_llegar_en_el_tope_no_hay_camino_y_lejos_de_toda_calle_no_hay_grafo(self):
        g = grafo_bahia()
        self.assertEqual(g.camino(*A, *B, max_m=1500), (math.inf, None))
        self.assertIsNone(g.camino(*en(-3000, 1000), *B))         # a 3 km de cualquier calle

    def test_cruza_la_avenida_donde_esta_en_vez_de_ir_al_cruce(self):
        """Dos calzadas (o aceras) dibujadas aparte, a 30 m, unidas solo a 1 km: se cruza donde uno está."""
        g = grafo_bahia(extra=[[(-1000, 2000), (0, 2000), (1000, 2000)],
                               [(-1000, 2030), (0, 2030), (1000, 2030)],
                               [(-1000, 2000), (-1000, 2030)], [(-1000, 2000), (0, 1000)]])
        metros, _ = g.camino(*en(0, 1995), *en(0, 2035))
        self.assertLess(metros, 60)

    def test_se_queda_con_la_red_conexa_mayor(self):
        """Un trozo suelto (paseo privado mal etiquetado, isla) no se usa: daría paseos imposibles."""
        g = grafo_bahia(extra=[[(5000, 5000), (5100, 5000)]])
        self.assertEqual(g.pegar(*en(5050, 5000)), [])
        self.assertIsNotNone(g.camino(*A, *B))

    def test_misma_calle(self):
        g = grafo_bahia()
        metros, puntos = g.camino(*en(-5, 1000), *en(-5, 500))
        self.assertAlmostEqual(metros, 510, delta=3)
        self.assertEqual(len(puntos), 4)                          # punto, 2 nodos de la calle, punto

    def test_guardar_y_cargar(self):
        g = grafo_bahia()
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / pie.ARCHIVO
            g.guardar(ruta)
            otro = pie.Grafo.cargar(ruta)
        self.assertEqual(otro.camino(*A, *B), g.camino(*A, *B))
        self.assertEqual(otro.vertices, g.vertices)

    def test_trazado_simplificado_y_redondeado(self):
        puntos = [en(x, 30 * math.sin(x / 20)) for x in range(0, 3000, 5)]
        corto = pie.redondear(pie.simplificar(puntos))
        self.assertLessEqual(len(corto), pie.MAX_PUNTOS)
        self.assertEqual(corto[0], [round(puntos[0][0], 5), round(puntos[0][1], 5)])
        self.assertEqual(corto[-1], [round(puntos[-1][0], 5), round(puntos[-1][1], 5)])
        self.assertTrue(all(len(str(c).split('.')[-1]) <= 5 for p in corto for c in p))


class TestSoloAPie(unittest.TestCase):
    def setUp(self):
        self.red = red_de({'bus:X': parada('X', *en(-5000, -5000))}, [])

    def test_solo_a_pie_rodea_la_bahia(self):
        """Pasai San Pedro → Pasai Donibane salía «9 min a pie» cruzando el puerto."""
        plan = Planificador(self.red, pie.Calles(grafo_bahia()))
        it = plan.andando(*A, *B, 8 * H)
        tramo = it.tramos[0]
        self.assertGreaterEqual(it.llegada - it.salida, 2300 / VELOCIDAD_PIE)
        self.assertAlmostEqual(tramo.metros * RODEO, 2320, delta=15)   # los metros cuadran con los minutos
        self.assertAlmostEqual(a_pie(tramo.metros), it.llegada - it.salida, delta=2)
        self.assertEqual(tramo.trazado[0], [round(A[0], 5), round(A[1], 5)])
        self.assertEqual(tramo.trazado[-1], [round(B[0], 5), round(B[1], 5)])
        self.assertLessEqual(len(tramo.trazado), pie.MAX_PUNTOS)

    def test_si_por_la_calle_pasa_de_90_min_no_se_propone(self):
        g = grafo_bahia(fondo=4000)                                     # 8,3 km por la calle
        lejos_a, lejos_b = en(-10, 4000), en(310, 4000)
        self.assertLess(a_pie(distancia_m(*lejos_a, *lejos_b)), ANDAR_MAX_S)
        self.assertIsNone(Planificador(self.red, pie.Calles(g)).andando(*lejos_a, *lejos_b, 8 * H))

    def test_sin_grafo_en_linea_recta(self):
        for calles in (None, pie.Calles()):
            it = Planificador(self.red, calles).andando(*A, *B, 8 * H)
            self.assertEqual(it.llegada - it.salida, a_pie(distancia_m(*A, *B)))
            self.assertIsNone(it.tramos[0].trazado)


class TestBajarseAlOtroLado(unittest.TestCase):
    """OR03 a Donibane acababa con 713 m a pie desde Trintxerpe, al otro lado del puerto."""

    def red(self):
        o = en(-3000, 1000)                                             # lejos de toda calle: acceso en recta
        paradas = {'bus:O': parada('O', *o), 'bus:T': parada('T (Trintxerpe)', *en(-15, 1000)),
                   'bus:E': parada('E (Donibane)', *en(315, 1000))}
        return red_de(paradas, [patron('bus:1', '1', ['bus:O', 'bus:T'], [[8 * H, 8 * H + 600]]),
                                patron('bus:2', '2', ['bus:O', 'bus:E'], [[8 * H + 300, 8 * H + 1200]])])

    def opciones(self, calles):
        red = self.red()
        plan = Planificador(red, calles)
        o = red['paradas']['bus:O']
        return plan, plan.opciones(o['lat'], o['lon'], *B, 8 * H - 60, 3, ['bus:O'])

    def lineas(self, plan, it):
        return [plan.patrones[t.patron]['datos']['linea'] for t in it.tramos if t.tipo == 'viaje']

    def test_no_se_baja_al_otro_lado_del_agua(self):
        # en línea recta, la búsqueda da el 1 (con #486 ya no sale en las opciones: el 2 anda menos)
        red = self.red()
        plan = Planificador(red)
        o = red['paradas']['bus:O']
        todos = plan._planificar(o['lat'], o['lon'], *B, 8 * H - 60, paradas_o=['bus:O'])[1]
        self.assertIn(['1'], [self.lineas(plan, r) for r in todos])
        plan, res = self.opciones(pie.Calles(grafo_bahia()))
        self.assertEqual(self.lineas(plan, res[0]), ['2'])
        self.assertNotIn(['1'], [self.lineas(plan, r) for r in res])
        bajada = res[0].tramos[-1]
        self.assertEqual(bajada.tipo, 'pie')
        self.assertTrue(bajada.trazado)                                 # el tramo a pie lleva su trazado


class TestAndarLargoNoVaPrimero(unittest.TestCase):
    def test_paseo_de_mas_de_30_min_no_sale_si_el_bus_llega_9_min_despues(self):
        """#486: más de 30 min a pie solo se ofrece si llega 20 min antes que la primera (antes iba detrás, #255)."""
        o, d = en(0, 0), en(0, 2000)                                    # 2 km: 34,7 min a pie en recta
        andar = a_pie(distancia_m(*o, *d))
        paradas = {'bus:P': parada('P', *en(0, 50)), 'bus:Q': parada('Q', *en(0, 1950))}
        red = red_de(paradas, [patron('bus:1', '1', ['bus:P', 'bus:Q'],
                                      [[8 * H + 120, 8 * H + andar + 540 - 50]])])
        res = Planificador(red).opciones(*o, *d, 8 * H, 3)
        self.assertEqual(len(res), 1)
        self.assertTrue(res[0].vehiculos, 'el bus')

    def test_regla(self):
        pie_largo = Itinerario(0, 31 * 60, [Tramo('pie', 'origen', 'destino', 0, 31 * 60, metros=2000)])
        bus = Itinerario(0, 41 * 60, [Tramo('viaje', 'a', 'b', 0, 41 * 60, patron=0, viaje=0, i_sube=0, i_baja=2)])
        tarde = Itinerario(0, 42 * 60, bus.tramos)
        self.assertTrue(andar_detras(pie_largo, [bus]))
        self.assertFalse(andar_detras(pie_largo, [tarde]))
        corto = Itinerario(0, 30 * 60, [Tramo('pie', 'origen', 'destino', 0, 30 * 60, metros=1900)])
        self.assertFalse(andar_detras(corto, [bus]))


class TestContrato(unittest.TestCase):
    def test_tramo_a_pie_con_trazado_y_metros_que_cuadran(self):
        red = red_de({}, [])
        trazado = [[43.32, -1.92], [43.321, -1.921]]
        con = Itinerario(0, 600, [Tramo('pie', 'origen', 'destino', 0, 600, metros=577, trazado=trazado)])
        sin = Itinerario(0, 600, [Tramo('pie', 'origen', 'destino', 0, 600, metros=577)])
        j = itinerario_json(red, None, con, (*A, 'a'), (*B, 'b'))
        self.assertEqual(j['tramos'][0]['trazado'], trazado)
        self.assertEqual(j['tramos'][0]['metros'], 750)                 # 10 min a 1,25 m/s
        self.assertEqual(j['caminando_m'], 750)
        self.assertNotIn('trazado', itinerario_json(red, None, sin, (*A, 'a'), (*B, 'b'))['tramos'][0])


class TestServicioSinGrafo(unittest.TestCase):
    def test_si_no_se_puede_construir_sigue_en_linea_recta_y_lo_dice(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Servicio(carpeta_gtfs=Path(tmp) / 'gtfs', carpeta_red=Path(tmp) / 'red', tiempo_real=False)
            with mock.patch.object(s.extracto, 'asegurar', side_effect=OSError('sin red')), \
                    mock.patch('plataforma.planificador.servicio.log'):
                s.actualizar_calles()
            self.assertIsNone(s.calles.grafo)
            self.assertIn('sin red', s.estado()['osm']['calles']['ultimo_error'])
            self.assertFalse(any(Path(tmp).rglob('calles-*')))

    def test_carga_el_grafo_guardado_y_los_planificadores_lo_usan(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Servicio(carpeta_gtfs=Path(tmp) / 'gtfs', carpeta_red=Path(tmp) / 'red', tiempo_real=False)
            grafo_bahia().guardar(s.carpeta_calles / pie.ARCHIVO)
            with mock.patch('plataforma.planificador.servicio.log'):
                s.actualizar_calles()
            self.assertIsNotNone(s.calles.grafo)
            self.assertIsNone(s.estado()['osm']['calles']['ultimo_error'])
            plan = Planificador(red_de({}, []), s.calles)
            self.assertGreater(plan.andando(*A, *B, 0).llegada, 2300 / VELOCIDAD_PIE)


class TestFicheroDeCalles(unittest.TestCase):
    """Bloqueo del revisor en #259: un fichero de calles roto no se rehacía en una semana, y uno incoherente se
    cargaba y daba un error en cada consulta."""

    def servicio(self, tmp):
        return Servicio(carpeta_gtfs=Path(tmp) / 'gtfs', carpeta_red=Path(tmp) / 'red', tiempo_real=False)

    def pasar(self, s):
        """Una pasada de ``actualizar_calles``; la reconstrucción guarda la bahía (sin extracto ni red)."""
        hechas = []

        def construir(_pbf, ruta, avisar=print):
            hechas.append(ruta)
            grafo_bahia().guardar(ruta)
        with mock.patch('plataforma.planificador.servicio.log'), \
                mock.patch.object(pie, 'construir_y_guardar', side_effect=construir), \
                mock.patch.object(s.extracto, 'asegurar', return_value=Path('extracto.osm.pbf')):
            s.actualizar_calles()
        return hechas

    def roto_se_rehace_en_la_misma_pasada(self, estropear):
        with tempfile.TemporaryDirectory() as tmp:
            s = self.servicio(tmp)
            ruta = s.carpeta_calles / pie.ARCHIVO
            grafo_bahia().guardar(ruta)
            estropear(ruta)
            self.assertEqual(len(self.pasar(s)), 1)
            self.assertIsNotNone(s.calles.grafo)
            self.assertIsNone(s.estado()['osm']['calles']['ultimo_error'])
            self.assertTrue(ruta.with_name(ruta.name + '.corrupto').exists())       # apartado, no borrado
            self.assertGreater(Planificador(red_de({}, []), s.calles).andando(*A, *B, 0).llegada, 2300 / VELOCIDAD_PIE)
            self.assertEqual(self.pasar(s), [])                                    # y la siguiente ya no rehace

    def test_fichero_truncado(self):
        self.roto_se_rehace_en_la_misma_pasada(lambda r: r.write_bytes(r.read_bytes()[:len(r.read_bytes()) // 2]))

    def test_fichero_lleno_de_ceros(self):
        self.roto_se_rehace_en_la_misma_pasada(lambda r: r.write_bytes(b'\0' * len(r.read_bytes())))

    def test_fichero_con_indices_fuera_de_rango(self):
        def estropear(ruta):
            g = grafo_bahia()
            g.ady = array('i', [10 ** 6] * len(g.ady))
            g.guardar(ruta)
        self.roto_se_rehace_en_la_misma_pasada(estropear)

    def test_cargar_rechaza_lo_incoherente(self):
        def cambia(nombre, valor):
            def f(g):
                getattr(g, nombre)[0] = valor
            return f
        estropeos = {
            'arista a un vértice que no existe': cambia('a_u', 10 ** 6),
            'adyacencia negativa': cambia('ady', -1),
            'vértice fuera de los nodos': cambia('vnodo', 10 ** 7),
            'posición fuera de los nodos': cambia('pos', 10 ** 7),
            'arista fuera de las posiciones': cambia('a_b', 10 ** 7),
            'rejilla fuera de las posiciones': cambia('celda_pos', 10 ** 7),
            'largo negativo': cambia('a_m', -5.0),
            'una arista de menos': lambda g: g.a_v.pop(),
            'cabecera que no cuadra': cambia('cab', 3),
            'celda fuera de la rejilla': lambda g: g.celdas.update({1: (0, 10 ** 6)}),
        }
        for que, estropear in estropeos.items():
            with self.subTest(que), tempfile.TemporaryDirectory() as tmp:
                g = grafo_bahia()
                estropear(g)
                ruta = Path(tmp) / pie.ARCHIVO
                g.guardar(ruta)
                with self.assertRaises(pie.GrafoInvalido):
                    pie.Grafo.cargar(ruta)
        with tempfile.TemporaryDirectory() as tmp:                     # y nada que sobre al final
            ruta = Path(tmp) / pie.ARCHIVO
            grafo_bahia().guardar(ruta)
            ruta.write_bytes(ruta.read_bytes() + b'x')
            with self.assertRaises(pie.GrafoInvalido):
                pie.Grafo.cargar(ruta)

    def test_guardar_no_deja_el_temporal_si_falla(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / pie.ARCHIVO
            g = grafo_bahia()
            g.pos = mock.Mock(tofile=mock.Mock(side_effect=OSError('disco lleno')), __len__=lambda _s: 3)
            with self.assertRaises(OSError):
                g.guardar(ruta)
            self.assertEqual(list(Path(tmp).iterdir()), [])


class TestGrafoQueFallaEnLaConsulta(unittest.TestCase):
    """Si el grafo falla al consultarlo, el plan sale en línea recta (no un 500) y queda el error."""

    def test_solo_a_pie_y_accesos_en_recta(self):
        roto = mock.Mock(camino=mock.Mock(side_effect=IndexError('roto')),
                         a_paradas=mock.Mock(side_effect=IndexError('roto')))
        calles = pie.Calles(roto)
        red = red_de({'bus:P': parada('P', *en(0, 50)), 'bus:Q': parada('Q', *en(0, 1950))},
                     [patron('bus:1', '1', ['bus:P', 'bus:Q'], [[8 * H + 120, 8 * H + 600]])])
        plan = Planificador(red, calles)
        it = plan.andando(*A, *B, 8 * H)
        self.assertEqual(it.llegada - it.salida, a_pie(distancia_m(*A, *B)))
        recta = Planificador(red).cercanas(*en(0, 0))
        self.assertEqual(plan.cercanas(*en(0, 0)), recta)
        res = plan.opciones(*en(0, 0), *en(0, 2000), 8 * H, 3)
        self.assertTrue(any(r.vehiculos for r in res))
        self.assertIn('roto', calles.error)


class TestAndenesDeUnaEstacion(unittest.TestCase):
    """Probador en #259: los andenes Q1 y Q2 de Amara quedan pegados a vías distintas de OSM; a la del andén hacia
    Irun (un ``highway=platform``) solo se entra por el otro extremo. Morlans → Amara salía por 1,4 km y «T1 › T1»."""

    ANDEN = [[(500, 2080), (1500, 2080)], [(1500, 2080), (1500, 2000)]]       # se entra solo por el este
    CALLE = [[(0, 2000), (500, 2000), (1500, 2000)], [(0, 2000), (0, 1000)]]

    def red(self):
        q1, q2 = parada('Amara', *en(500, 2020)), parada('Amara', *en(500, 2075))   # 55 m entre andenes
        q1['lugar'] = q2['lugar'] = 'amara'
        paradas = {'tren:Q1': q1, 'tren:Q2': q2, 'tren:Z': parada('Irun', *en(6000, 6000))}
        return red_de(paradas, [patron('tren:1', 'T1', ['tren:Q2', 'tren:Z'], [[8 * H + 300, 8 * H + 1500]]),
                                patron('tren:2', 'T1', ['tren:Z', 'tren:Q1'], [[7 * H, 7 * H + 1200]])])

    def test_el_anden_mal_pegado_vale_lo_que_su_hermano(self):
        red = self.red()
        plan = Planificador(red, pie.Calles(grafo_bahia(extra=self.CALLE + self.ANDEN)))
        x = en(500, 1995)
        por_parada = {plan.ids[i]: (seg, m) for i, seg, m in plan.cercanas(*x)}
        self.assertIn('tren:Q2', por_parada)
        self.assertLess(por_parada['tren:Q2'][1] * RODEO, 150)              # no 2 km dando la vuelta al andén
        z = red['paradas']['tren:Z']
        res = plan.opciones(*x, z['lat'], z['lon'], 8 * H, 3)
        primera = res[0]
        self.assertEqual([plan.patrones[t.patron]['datos']['id'] for t in primera.tramos if t.tipo == 'viaje'],
                         ['tren:1'])
        acceso = primera.tramos[0]
        self.assertLess(acceso.metros * RODEO, 150)
        self.assertEqual(acceso.trazado[-1], [round(red['paradas']['tren:Q2']['lat'], 5),
                                              round(red['paradas']['tren:Q2']['lon'], 5)])

    def test_transbordo_al_anden_mal_pegado(self):
        red = self.red()
        red['paradas']['bus:B'] = parada('B', *en(500, 1960))
        red['transbordos'] = calcular_transbordos(red['paradas'])
        calles = pie.Calles(grafo_bahia(extra=self.CALLE + self.ANDEN))
        calles.medir_transbordos(red)
        self.assertLess(calles.transbordos[('bus:B', 'tren:Q2')], 200)
        self.assertLess(calles.transbordos[('tren:Q2', 'bus:B')], 200)


if __name__ == '__main__':
    unittest.main()
