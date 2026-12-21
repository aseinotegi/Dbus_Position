"""Batería de viajes de referencia frente a Google Maps (#227): red fija por huella, día fijo y métricas."""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from plataforma.ingesta import servicios
from plataforma.planificador import raptor, referencia
from plataforma.planificador.raptor import Itinerario, Tramo
from plataforma.red_multimodal import gtfs
from plataforma.red_multimodal.red import ZONA_GIPUZKOA


def gtfs_zip(ruta):
    """Una línea A → B → C. El servicio LUN solo circula el lunes 14/12/2026; OTRO, todos los días menos ese."""
    with zipfile.ZipFile(ruta, 'w') as z:
        z.writestr('stops.txt', 'stop_id,stop_name,stop_lat,stop_lon\n'
                                'A,Origen,43.3000,-1.9800\nB,Medio,43.3100,-1.9800\nC,Destino,43.3200,-1.9800\n')
        z.writestr('routes.txt', 'route_id,route_short_name,route_long_name,route_type\n7,7,Línea,3\n'
                                 '9,9,Otra,3\n')
        z.writestr('calendar.txt', 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,'
                                   'start_date,end_date\nOTRO,1,1,1,1,1,1,1,20200101,20351231\n')
        z.writestr('calendar_dates.txt', 'service_id,date,exception_type\nLUN,20261214,1\nOTRO,20261214,2\n')
        z.writestr('trips.txt', 'route_id,service_id,trip_id\n7,LUN,lunes\n9,OTRO,otro\n')
        z.writestr('stop_times.txt', 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                                     'lunes,08:05:00,08:05:00,A,1\nlunes,08:10:00,08:10:00,B,2\n'
                                     'lunes,08:15:00,08:15:00,C,3\n'
                                     'otro,08:01:00,08:01:00,A,1\notro,08:06:00,08:06:00,C,2\n')


def archivo(raiz, carpeta, contenido_de=gtfs_zip, prefijo='20261213'):
    """Escribe un GTFS con la estructura de los recolectores y devuelve su entrada de manifiesto."""
    temporal = Path(raiz) / 'temporal.zip'
    contenido_de(temporal)
    datos = temporal.read_bytes()
    temporal.unlink()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(raiz) / 'serv' / 'red' / 'gtfs' / carpeta / f'{prefijo}-{sha[:10]}.zip'
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    return {'carpeta': carpeta, 'servicio': 'serv', 'sha256': sha, 'bytes': len(datos), 'url': destino.as_uri()}


def bateria(manifiesto, llegada_maps='08:20'):
    return {'version': 1, 'fecha': '2026-12-14', 'gtfs': manifiesto,
            'objetivo': {'principales_max_retraso_s': 300, 'principales_minimo_dentro': 9, 'nunca_mas_de_s': 600},
            'viajes': [{'id': '1', 'nombre': 'Origen → Destino', 'principal': True, 'hora': '08:00',
                        'origen': {'nombre': 'Origen', 'lat': 43.3000, 'lon': -1.9800},
                        'destino': {'nombre': 'Destino', 'lat': 43.3200, 'lon': -1.9800},
                        'maps': {'salida': '08:00', 'llegada': llegada_maps, 'lineas': ['7', 'X9'],
                                 'resumen': '', 'otras': []}}]}


def it(salida, llegada, tramos_viaje, andar=0):
    """Itinerario con un tramo a pie de ``andar`` metros al final y los tramos en vehículo dados."""
    tramos = [Tramo('viaje', a, b, s, ll, patron=0, viaje=0, i_sube=0, i_baja=2) for a, b, s, ll in tramos_viaje]
    tramos.append(Tramo('pie', tramos[-1].hasta, 'destino', llegada, llegada, metros=andar))
    return Itinerario(salida, llegada, tramos)


class TestBateriaVersionada(unittest.TestCase):
    def test_los_14_viajes_del_director_para_el_lunes_14(self):
        b = referencia.cargar_bateria()
        self.assertEqual(date.fromisoformat(b['fecha']), date(2026, 12, 14))
        self.assertEqual(date.fromisoformat(b['fecha']).weekday(), 0)
        self.assertEqual(len(b['viajes']), 14)
        self.assertEqual(sum(v['principal'] for v in b['viajes']), 10)
        la0, la1, lo0, lo1 = ZONA_GIPUZKOA
        for v in b['viajes']:
            for p in (v['origen'], v['destino']):
                self.assertTrue(la0 <= p['lat'] <= la1 and lo0 <= p['lon'] <= lo1, v['id'])
            self.assertTrue(v['maps']['lineas'], v['id'])
        # Un GTFS por carpeta de recolector, de un servicio que existe
        self.assertTrue({g['servicio'] for g in b['gtfs']} <= set(servicios.SERVICIOS))
        self.assertIn('lurraldebus-tbh', {g['carpeta'] for g in b['gtfs']})
        self.assertIn('renfe-cercanias', {g['carpeta'] for g in b['gtfs']})

    def test_rechaza_huella_corta_y_maps_que_llega_antes_de_salir(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'b.json'
            mala = bateria([{'carpeta': 'x', 'servicio': 's', 'sha256': 'abc', 'bytes': 1, 'url': ''}])
            ruta.write_text(json.dumps(mala))
            with self.assertRaises(ValueError):
                referencia.cargar_bateria(ruta)
            mala = bateria([], llegada_maps='07:50')
            ruta.write_text(json.dumps(mala))
            with self.assertRaises(ValueError):
                referencia.cargar_bateria(ruta)


class TestBateriaMaps491(unittest.TestCase):
    """Los 30 viajes de #491 frente a Google Maps, con el criterio del director para cada uno."""

    def test_los_30_viajes_del_lunes_21_con_su_criterio(self):
        ruta = referencia.FICHERO.with_name('referencia_maps_491.json')
        self.assertTrue(ruta.is_file())
        b = referencia.cargar_bateria(ruta)
        self.assertEqual(date.fromisoformat(b['fecha']), date(2026, 12, 21))
        self.assertEqual(date.fromisoformat(b['fecha']).weekday(), 0)
        self.assertEqual([v['id'] for v in b['viajes']], [str(n) for n in range(1, 31)])
        la0, la1, lo0, lo1 = ZONA_GIPUZKOA
        for v in b['viajes']:
            for p in (v['origen'], v['destino']):
                self.assertTrue(la0 <= p['lat'] <= la1 and lo0 <= p['lon'] <= lo1, v['id'])
        juzgables = [v for v in b['viajes'] if v['acepta'] is not None]
        self.assertEqual(len(juzgables), 28)
        # los viajes desde o hasta casa salen de la parada Txara II, nunca de otro punto
        txara = [p for v in b['viajes'] for p in (v['origen'], v['destino']) if p['nombre'].startswith('Txara II')]
        self.assertEqual(len(txara), 8)
        self.assertEqual({(p['lat'], p['lon']) for p in txara}, {(43.314034, -1.95581)})
        self.assertEqual({g['carpeta'] for g in b['gtfs']},
                         {g['carpeta'] for g in referencia.cargar_bateria()['gtfs']})

    def test_acepta_no_valido(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'b.json'
            mala = bateria([])
            mala['viajes'][0]['acepta'] = ['']
            ruta.write_text(json.dumps(mala))
            with self.assertRaises(ValueError):
                referencia.cargar_bateria(ruta)


class TestCriterioYLejanas(unittest.TestCase):
    def red(self):
        return {'patrones': [{'linea': 'T0'}, {'linea': '17'}],
                'paradas': {'a': {'nombre': 'Intxaurrondo'}, 'b': {'nombre': 'Anoeta'}, 'c': {'nombre': 'Otra'}}}

    def opcion(self, lineas, inicio_m=0, llegada=9 * 3600):
        tramos = [Tramo('pie', 'origen', 'a', 8 * 3600, 8 * 3600 + 60, metros=inicio_m / referencia.RODEO)]
        paradas = ['a', 'b', 'c', 'a']
        for k, pt in enumerate(lineas):
            tramos.append(Tramo('viaje', paradas[k], paradas[k + 1], 8 * 3600 + 60, llegada, patron=pt, i_sube=0,
                                i_baja=1))
        return Itinerario(8 * 3600, llegada, tramos)

    def test_patron_de_lineas_parada_y_exacto(self):
        red, topo_17, topo = self.red(), self.opcion([0, 1]), self.opcion([0])
        self.assertTrue(referencia.casa_patron(red, topo_17, 'T0+17'))
        self.assertTrue(referencia.casa_patron(red, topo_17, 'T0@Intxa+17@Anoeta'))
        self.assertTrue(referencia.casa_patron(red, topo_17, '*+17'))
        self.assertTrue(referencia.casa_patron(red, topo_17, 'T0'))
        self.assertFalse(referencia.casa_patron(red, topo_17, '=T0'))
        self.assertTrue(referencia.casa_patron(red, topo, '=T0'))
        self.assertFalse(referencia.casa_patron(red, topo, 'T0+17'))
        self.assertFalse(referencia.casa_patron(red, topo_17, 'T0@Anoeta'))
        self.assertFalse(referencia.casa_patron(red, topo_17, '17'))

    def test_lejana_primera_con_otra_cerca_que_llega_hasta_10_min_despues(self):
        lejos = self.opcion([0], inicio_m=referencia.LEJANA_M + 50)
        for retraso, cuenta in ((referencia.LEJANA_MARGEN_S, True), (referencia.LEJANA_MARGEN_S + 60, False)):
            cerca = self.opcion([0, 1], inicio_m=300, llegada=9 * 3600 + retraso)
            self.assertEqual(referencia.lejana([lejos, cerca]), cuenta, retraso)
        self.assertFalse(referencia.lejana([self.opcion([0], inicio_m=700), self.opcion([1], inicio_m=100)]))
        self.assertFalse(referencia.lejana([lejos, self.opcion([0, 1, 0], inicio_m=100)]))

    def test_lejana_mira_las_cercanas_validas_aunque_el_filtro_las_quite(self):
        # Aiete → Boulevard (#499): el filtro de rodeos quitaba el 19 desde la puerta y solo se enseñaba el 31 lejano
        lejos = self.opcion([0], inicio_m=referencia.LEJANA_M + 50)
        cerca = self.opcion([1], inicio_m=126, llegada=9 * 3600 + 480)
        self.assertFalse(referencia.lejana([lejos]))
        self.assertTrue(referencia.lejana([lejos], [lejos, cerca]))
        self.assertFalse(referencia.lejana([lejos], [lejos]))

    def test_la_bateria_pide_las_validas_al_planificador(self):
        lejos = self.opcion([0], inicio_m=referencia.LEJANA_M + 50)
        cerca = self.opcion([1], inicio_m=126, llegada=9 * 3600 + 480)

        class Plan:
            def opciones(self, *_a, traza=None):
                if traza is not None:
                    traza['validas'] = [lejos, cerca]
                return [lejos]
        viaje = bateria([])['viajes'][0]
        red = self.red()
        for k, pid in enumerate(red['paradas']):
            red['paradas'][pid].update(lat=43.30 + k * 0.005, lon=-1.98)
        self.assertIs(referencia.medir_viaje(red, Plan(), viaje).get('lejana'), True)


class TestLlegar503(unittest.TestCase):
    """«Llegar a» se mide contra un barrido en modo salida, no contra sí mismo (revisor en #504)."""

    def test_el_barrido_encuentra_una_salida_mas_tarde_que_llega_a_tiempo(self):
        self.assertEqual(referencia.LLEGAR_BARRIDO_S, 300)
        temprana = it(8 * 3600, 8 * 3600 + 1200, [('P', 'Q', 8 * 3600, 8 * 3600 + 1200)])
        tardia = it(8 * 3600 + 1800, 8 * 3600 + 3000, [('P', 'Q', 8 * 3600 + 1800, 8 * 3600 + 3000)])

        class Plan:
            def opciones(self, *_a, llegada_max=None):
                if llegada_max is not None:
                    return [temprana]
                salida = _a[4]
                return [r for r in (temprana, tardia) if r.salida >= salida]
        viaje = bateria([])['viajes'][0]                                  # hora 08:00
        x = referencia.medir_llegar(Plan(), viaje, 60)
        self.assertEqual((x['llegada_max'], x['primera'], x['mas_tarde'], x['tarde']),
                         ('09:00', '08:00–08:20', '08:30–08:50', 0))
        tardia.llegada = 9 * 3600 + 60                                    # ya no llega a tiempo
        self.assertIsNone(referencia.medir_llegar(Plan(), viaje, 60)['mas_tarde'])


class TestRedFija(unittest.TestCase):
    def test_localiza_por_huella_completa_y_nunca_otra_version(self):
        with tempfile.TemporaryDirectory() as d:
            g = archivo(d, 'op')
            encontrados = referencia.localizar_gtfs([g], [Path(d)])
            self.assertEqual(referencia.sha256_de(encontrados['op'][1]), g['sha256'])
            # Otra versión del mismo operador con el mismo prefijo de nombre: no vale
            falsa = dict(g, sha256=g['sha256'][:10] + '0' * 54)
            with self.assertRaises(referencia.RedNoDisponible) as e:
                referencia.localizar_gtfs([falsa], [Path(d)])
            self.assertIn('op', str(e.exception))

    def test_construye_la_red_del_dia_de_la_bateria_no_la_de_hoy(self):
        with tempfile.TemporaryDirectory() as d:
            red = referencia.construir_red(bateria([archivo(d, 'op')]), [Path(d)])
        self.assertEqual(red['fecha'], '2026-12-14')
        viajes = {v['id'] for p in red['patrones'] for v in p['viajes']}
        self.assertEqual(viajes, {'lunes'})

    def test_descarga_solo_guarda_lo_que_casa_con_la_huella(self):
        with tempfile.TemporaryDirectory() as origen, tempfile.TemporaryDirectory() as destino:
            buena = archivo(origen, 'buena')
            mala = dict(archivo(origen, 'mala'), sha256='f' * 64)
            avisos = []
            distintos = referencia.descargar([buena, mala], Path(destino), avisar=avisos.append)
            self.assertEqual(distintos, ['mala'])
            self.assertEqual(len(avisos), 1)
            guardados = list(Path(destino).rglob('*.zip'))
            self.assertEqual([p.parent.name for p in guardados], ['buena'])
            self.assertEqual(referencia.localizar_gtfs([buena], [Path(destino)])['buena'][1], guardados[0])

    def test_sin_gtfs_la_orden_falla_y_dice_cual_falta(self):
        with tempfile.TemporaryDirectory() as d:
            g = archivo(d, 'op')
            ruta = Path(d) / 'b.json'
            ruta.write_text(json.dumps(bateria([g])))
            vacia = Path(d) / 'vacia'
            vacia.mkdir()
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(referencia.main(['--bateria', str(ruta), '--gtfs', str(vacia)]), 2)
            self.assertIn('op', err.getvalue())

    def test_descargar_en_el_archivo_de_los_recolectores_se_rechaza_sin_escribir(self):
        # Una descarga dentro del archivo congelaría la red de la API: ultimo_por_carpeta la tomaría por la última
        with tempfile.TemporaryDirectory() as d:
            g = archivo(d, 'op')
            ruta = Path(d) / 'b.json'
            ruta.write_text(json.dumps(bateria([g])))
            antes = sorted(Path(d).rglob('*'))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = referencia.main(['--bateria', str(ruta), '--gtfs', d, '--descargar', d])
            self.assertEqual(rc, 2)
            self.assertIn('--descargar', err.getvalue())
            self.assertEqual(sorted(Path(d).rglob('*')), antes)
            with self.assertRaises(ValueError):
                referencia.descargar([g], Path(d) / 'serv' / 'red' / 'gtfs', avisar=lambda *_: None)
            self.assertEqual(sorted(Path(d).rglob('*')), antes)

    def test_lo_descargado_no_lo_recoge_la_red_de_la_api(self):
        with tempfile.TemporaryDirectory() as origen, tempfile.TemporaryDirectory() as destino:
            g = archivo(origen, 'op')
            self.assertEqual(referencia.descargar([g], Path(destino)), [])
            self.assertEqual(gtfs.ultimo_por_carpeta(destino), {})
            self.assertEqual(referencia.sha256_de(referencia.localizar_gtfs([g], [Path(destino)])['op'][1]),
                             g['sha256'])

    def test_no_vuelve_a_descargar_lo_que_ya_esta_en_gtfs(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as destino:
            otra = Path(d) / 'otra.zip'
            otra.write_bytes(b'otra version')
            g = dict(archivo(d, 'op'), url=otra.as_uri())     # Moveuskadi ya publica otra cosa
            ruta = Path(d) / 'b.json'
            ruta.write_text(json.dumps(bateria([g])))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = referencia.main(['--bateria', str(ruta), '--gtfs', d, '--descargar', destino])
            self.assertNotEqual(rc, 2)
            self.assertNotIn('otra versión', err.getvalue())
            self.assertEqual(list(Path(destino).iterdir()), [])

class TestMetricas(unittest.TestCase):
    RED = {'paradas': {'P': {'lat': 43.30, 'lon': -1.98}, 'Q': {'lat': 43.31, 'lon': -1.98},
                       'LEJOS': {'lat': 43.29, 'lon': -1.98}},
           'patrones': [{'linea': '7'}]}
    DESTINO = (43.32, -1.98)

    def test_rodeo_por_alejarse_del_destino_y_por_ir_mucho_a_bordo(self):
        directa = it(0, 1200, [('P', 'Q', 0, 600)])
        aleja = it(0, 1300, [('P', 'LEJOS', 0, 300), ('LEJOS', 'Q', 400, 1000)])
        larga = it(0, 3000, [('P', 'Q', 0, 2500)])            # 2500 s > 1,5 × 600 + 600
        marcas = referencia.rodeos(self.RED, [directa, aleja, larga], *self.DESTINO)
        self.assertEqual(marcas, [False, True, True])
        self.assertEqual(referencia.rodeos_justificados([directa, aleja, larga], marcas), [False, False, False])
        # Un rodeo que llega 10 min antes que todas las directas está justificado (excepción de #224)
        rapida = it(0, 500, [('P', 'LEJOS', 0, 100), ('LEJOS', 'Q', 150, 400)])
        marcas = referencia.rodeos(self.RED, [directa, rapida], *self.DESTINO)
        self.assertEqual(referencia.rodeos_justificados([directa, rapida], marcas), [False, True])

    def test_gemela_sale_antes_y_llega_igual_sin_andar_bastante_menos(self):
        antes = it(0, 1800, [('P', 'Q', 300, 1700)], andar=300)
        despues = it(600, 1800, [('P', 'Q', 900, 1700)], andar=400)
        self.assertEqual(referencia.gemelas([antes, despues]), [True, False])
        anda_menos = it(0, 1800, [('P', 'Q', 300, 1700)], andar=0)
        lejos = it(600, 1800, [('P', 'Q', 900, 1700)], andar=500)
        self.assertEqual(referencia.gemelas([anda_menos, lejos]), [False, False])
        # Con un transbordo más la que sale después no la convierte en gemela
        transbordo = it(600, 1800, [('P', 'Q', 900, 1200), ('Q', 'P', 1300, 1700)], andar=0)
        self.assertEqual(referencia.gemelas([antes, transbordo]), [False, False])

    def test_entrar_y_salir_de_la_estacion_cuenta_como_andar_en_las_gemelas(self):
        # El 33 sale antes y llega 2 min después que el Topo, pero este baja y sube 12 min de estación (#486, #491)
        bus = it(0, 1800, [('P', 'Q', 300, 1700)], andar=300)
        topo = it(60, 1680, [('P', 'Q', 900, 1500)], andar=100)
        topo.tramos[-1].acceso = (360, 360)
        self.assertEqual(referencia.gemelas([bus, topo]), [False, False])
        self.assertGreater(referencia.andado_m(topo), referencia.andado_m(bus) + referencia.GEMELA_ANDA_MENOS_M)
        # Igual con la estación como tramos propios, como los devuelve ``opciones`` (``con_accesos``)
        separado = raptor.Planificador.con_accesos(None, topo)
        self.assertIn('acceso', [t.tipo for t in separado.tramos])
        self.assertEqual(referencia.gemelas([bus, separado]), [False, False])
        topo.tramos[-1].acceso = (0, 0)
        self.assertEqual(referencia.gemelas([bus, topo]), [True, False])

    def test_la_llegada_se_compara_en_minutos_enteros_como_maps(self):
        class Plan:
            def opciones(self, *_a):
                return [it(0, 8 * 3600 + 25 * 60 + 30, [('P', 'Q', 8 * 3600, 8 * 3600 + 25 * 60 + 30)])]
        viaje = bateria([])['viajes'][0]                 # Maps llega 08:20; nosotros 08:25:30, que se ve «08:25»
        self.assertEqual(referencia.medir_viaje(self.RED, Plan(), viaje)['retraso_s'], 300)

    def test_si_la_primera_es_andar_ir_a_bordo_no_es_rodeo_por_comparar_con_cero(self):
        andando = Itinerario(0, 900, [Tramo('pie', 'origen', 'destino', 0, 900, metros=1100)])
        bus = it(0, 1000, [('P', 'Q', 0, 900)])
        self.assertEqual(referencia.rodeos(self.RED, [andando, bus], *self.DESTINO), [False, False])

    def test_veredicto_nueve_de_diez_y_nunca_mas_de_diez_minutos(self):
        b = {'objetivo': {'principales_max_retraso_s': 300, 'principales_minimo_dentro': 9, 'nunca_mas_de_s': 600},
             'viajes': [{'id': str(i), 'principal': i < 10} for i in range(11)]}

        def res(retrasos, rodeos=0):
            return [{'id': str(i), 'retraso_s': r, 'rodeos': rodeos if i == 0 else 0, 'rodeos_sin_justificar': 0,
                     'gemelas': 0} for i, r in enumerate(retrasos)]
        self.assertTrue(referencia.veredicto(b, res([0] * 9 + [480, 3000]))['cumple'])    # el extra no cuenta
        self.assertFalse(referencia.veredicto(b, res([0] * 9 + [660, 0]))['cumple'])
        self.assertFalse(referencia.veredicto(b, res([0] * 8 + [400, 400, 0]))['cumple'])
        self.assertFalse(referencia.veredicto(b, res([0] * 9 + [None, 0]))['cumple'])
        self.assertFalse(referencia.veredicto(b, res([0] * 11, rodeos=1))['cumple'])

    def test_mide_y_compara_otro_raptor_sobre_la_red_fija(self):
        with tempfile.TemporaryDirectory() as d:
            b = bateria([archivo(d, 'op')])
            red = referencia.construir_red(b, [Path(d)])
        otro = referencia.cargar_raptor(Path(raptor.__file__), 'prueba')
        self.assertIsNot(otro, raptor)
        por = {n: [referencia.medir_viaje(red, m.Planificador(red), v) for v in b['viajes']]
               for n, m in (('actual', raptor), ('otro', otro))}
        primera = por['actual'][0]
        self.assertEqual(primera['opciones'][0]['lineas'], '7')
        self.assertEqual(primera['retraso_s'], 15 * 60 - 20 * 60)          # llega 08:15, Maps 08:20
        self.assertEqual(por['otro'][0]['opciones'], primera['opciones'])
        texto = referencia.informe(b, red, por)
        self.assertIn('| actual | otro |', texto)
        self.assertIn('(**-5**)', texto)
        self.assertIn('no en la red: X9', texto)


if __name__ == '__main__':
    unittest.main()
