"""Búhos (#111): servicios de madrugada del día siguiente y líneas que solo circulan algún día de la semana."""

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from unittest import mock

from fastapi.testclient import TestClient

from operadores.dbus.backend.mapa.servidor import catalogo_lineas
from plataforma.planificador.api import crear_app
from plataforma.red_multimodal import red as red_mod
from plataforma.planificador import horarios as horarios_mod, lineas as lineas_mod, paradas_mapa
from plataforma.planificador.servicio import FichaEnPreparacion, Servicio
from plataforma.tiempo_real import previsto

H = 3600


def red_dia(dia, patrones):
    paradas = {f'dbus:{x}': {'nombre': x, 'lat': 43.3, 'lon': -1.98, 'operador': 'dbus', 'modos': ['bus']}
               for x in 'ABC'}
    return {'fecha': dia.isoformat(), 'paradas': paradas, 'transbordos': {}, 'patrones': patrones}


def patron(linea, viajes):
    return {'id': f'dbus:{linea}', 'operador': 'dbus', 'linea': linea, 'modo': 'bus', 'destino': 'C',
            'paradas': ['dbus:A', 'dbus:B', 'dbus:C'], 'viajes': viajes}


def viaje(i, t0):
    s = [t0, t0 + 600, t0 + 1200]
    return {'id': i, 'llegadas': s, 'salidas': s, 'sube': None, 'baja': None}


class TestMadrugada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.hoy = date.today()
        manana = self.hoy + timedelta(days=1)
        # hoy: solo la línea 8 de día; mañana (sábado): el búho B1 a las 00:05 y un nocturno @ayer de hoy
        self.s.redes[self.hoy] = red_dia(self.hoy, [patron('8', [viaje('d1', 8 * H)])])
        self.s.redes[manana] = red_dia(manana, [patron('B1', [viaje('n1', 5 * 60), viaje('n2', 5 * H),
                                                              viaje('x@ayer', -H)])])
        self.ahora = datetime.combine(self.hoy, datetime.min.time(), previsto.LOCAL).replace(hour=23, minute=30)

    def tearDown(self):
        self.tmp.cleanup()

    def test_salidas_de_la_parada_incluyen_el_buho_de_las_0005(self):
        _p, grupos, _ahora = self.s.salidas_parada('dbus:A', self.ahora)
        buho = [g for g in grupos if g['linea'] == 'B1']
        self.assertEqual(len(buho), 1)
        self.assertEqual(buho[0]['pasos'][0]['salida_s'], 86400 + 5 * 60)
        self.assertEqual([p['salida_s'] for p in buho[0]['pasos']], [86400 + 300])   # B1 de las 05:00 queda fuera
        self.assertFalse(any(g['linea'] == '8' for g in grupos))                      # el de las 08:00 ya pasó

    def test_tramo_del_buho_de_mañana_a_las_2350(self):
        """Regresión (revisor, PR 151): el viaje de la salida es ``n1@manana`` y el tramo buscaba solo en la red de hoy."""
        ahora = self.ahora.replace(minute=50)
        _p, grupos, _a = self.s.salidas_parada('dbus:A', ahora)
        viaje_id = next(g for g in grupos if g['linea'] == 'B1')['pasos'][0].get('viaje')
        self.assertEqual(viaje_id, 'n1@manana')
        t = self.s.tramo(viaje_id, 'dbus:C', ahora=ahora)                         # sin posición: programado
        self.assertIsNotNone(t)
        self.assertTrue(t['programado'])
        t = self.s.tramo(viaje_id, 'dbus:C', 43.3, -1.98, ahora=ahora)             # con posición
        self.assertIsNotNone(t)
        self.assertIs(self.s._cache_tramos[0], self.s._cache_madrugada[3])         # índice ligado a la red ampliada
        self.assertIsNone(self.s.tramo('no-existe@manana', 'dbus:C', ahora=ahora))

    def test_de_dia_no_se_mezcla_mañana(self):
        antes = self.ahora.replace(hour=12)
        _p, grupos, _ahora = self.s.salidas_parada('dbus:A', antes)
        self.assertEqual([g['linea'] for g in grupos], [])

    def test_detalle_de_linea_incluye_el_buho(self):
        d = self.s.linea('dbus', 'B1', self.ahora)
        self.assertIsNotNone(d)
        prox = d['sentidos'][0]['paradas'][0]['proximas']
        self.assertEqual(prox[0]['hora'], '00:05')
        self.assertEqual(prox[0]['minutos'], 35)

    def test_sin_red_de_manana_sigue_como_antes(self):
        del self.s.redes[self.hoy + timedelta(days=1)]
        _p, grupos, _ahora = self.s.salidas_parada('dbus:A', self.ahora)
        self.assertEqual(grupos, [])

    def test_detalle_no_cuenta_los_viajes_de_mañana(self):
        d = self.s.linea('dbus', 'B1', self.ahora)
        self.assertEqual(d['sentidos'][0]['viajes'], 0)          # ninguno es de hoy
        self.assertEqual(d['sentidos'][0]['horario'], [])
        self.assertEqual(len(d['sentidos'][0]['paradas'][0]['proximas']), 1)   # pero sale como próxima

    def test_red_ampliada_se_reutiliza_en_el_tramo(self):
        a = self.s._con_madrugada(self.s.redes[self.hoy], 23 * H + 1800)
        b = self.s._con_madrugada(self.s.redes[self.hoy], 23 * H + 1830)
        self.assertIs(a[0], b[0])
        self.assertIs(a[1], b[1])

    def test_alternar_tramos_y_redes_da_lo_mismo_que_sin_cache(self):
        """Regresión: la caché por ``id()`` servía el índice de otra red cuando CPython reutilizaba el id."""
        manana = self.hoy + timedelta(days=1)
        for vuelta in range(60):
            extra = [patron(f'X{i}', [viaje(f'x{i}', 5 * 60 + i)]) for i in range(vuelta % 4)]
            self.s.redes[self.hoy] = red_dia(self.hoy, [patron('8', [viaje('d1', 8 * H)])] + extra)
            self.s.redes[manana] = red_dia(manana, [patron('B1', [viaje('n1', 5 * 60 + vuelta % 7)])] + extra)
            ahora = self.ahora.replace(minute=(vuelta * 7) % 60, hour=23)
            ahora_s = ahora.hour * H + ahora.minute * 60
            esperado = paradas_mapa.salidas(paradas_mapa.con_madrugada(
                self.s.redes[self.hoy], self.s.redes[manana], ahora_s), 'dbus:A', ahora_s)
            _p, grupos, _a = self.s.salidas_parada('dbus:A', ahora)
            self.assertEqual(grupos, esperado)
            # la caché retiene las redes mismas (no su id()): el índice guardado es el de la red ampliada vigente
            c = self.s._cache_madrugada
            self.assertIs(c[0], self.s.redes[self.hoy])
            self.assertEqual(c[4], paradas_mapa.indice(c[3]))
            self.s.linea('dbus', 'B1', ahora)               # alterna con el detalle, que usa la misma caché

    def test_red_de_mañana_de_version_antigua_no_se_construye(self):
        manana = self.hoy + timedelta(days=1)
        antigua = dict(self.s.redes.pop(manana), version=red_mod.VERSION - 1)
        red_mod.guardar(antigua, self.s.ruta(manana))
        with mock.patch.object(self.s, 'asegurar_red') as asegurar:
            _p, grupos, _ahora = self.s.salidas_parada('dbus:A', self.ahora)
            with self.assertRaises(FichaEnPreparacion):     # sin resúmenes aún: no afirmar «sin servicio»
                self.s.linea('dbus', 'B1', self.ahora)
        asegurar.assert_not_called()
        self.assertEqual(grupos, [])
        self.assertNotIn(manana, self.s.redes)

    def test_red_de_mañana_actual_en_disco_se_usa(self):
        manana = self.hoy + timedelta(days=1)
        red = self.s.redes.pop(manana)
        red_mod.guardar(dict(red, version=red_mod.VERSION), self.s.ruta(manana))
        _p, grupos, _ahora = self.s.salidas_parada('dbus:A', self.ahora)
        self.assertEqual([g['linea'] for g in grupos], ['B1'])

    def test_no_duplica_nocturnos_de_la_victima(self):
        red = paradas_mapa.con_madrugada(self.s.redes[self.hoy], self.s.redes[self.hoy + timedelta(days=1)],
                                         23 * H + 1800)
        ids = [v['id'] for p in red['patrones'] for v in p['viajes']]
        self.assertNotIn('x@ayer@manana', ids)


class TestLineasSemana(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.hoy = date.today()
        self.s.redes[self.hoy] = red_dia(self.hoy, [patron('8', [viaje('d1', 8 * H)])])
        for n in range(3):
            d = self.hoy + timedelta(days=n)
            salidas = {'dbus:8': 1}
            if n == 2:
                salidas['dbus:B3'] = 12
            horarios_mod.guardar({'version': horarios_mod.VERSION, 'fecha': d.isoformat(), 'salidas': salidas},
                                 self.s.ruta_resumen(d))

    def tearDown(self):
        self.tmp.cleanup()

    def test_por_defecto_solo_hoy_sin_campos_nuevos(self):
        _f, lista = self.s.lineas()
        self.assertEqual([l['linea'] for l in lista], ['8'])
        self.assertNotIn('dias', lista[0])

    def test_con_dias_aparece_el_buho_con_su_dia(self):
        _f, lista = self.s.lineas(None, 7)
        por = {l['linea']: l for l in lista}
        self.assertEqual(set(por), {'8', 'B3'})
        self.assertTrue(por['8']['servicio_hoy'])
        self.assertFalse(por['B3']['servicio_hoy'])
        self.assertEqual(por['B3']['dias'], [(self.hoy + timedelta(days=2)).isoformat()])
        self.assertEqual(len(por['8']['dias']), 3)

    def test_dias_fuera_de_rango_dan_422(self):
        cliente = TestClient(crear_app(self.s))
        for n in (0, 8):
            self.assertEqual(cliente.get('/api/v1/lineas', params={'dias': n}).status_code, 422)
        self.assertEqual(cliente.get('/api/v1/lineas', params={'dias': 7}).status_code, 200)

    def test_orden_natural(self):
        self.assertEqual(lineas_mod.orden_natural('B3'), lineas_mod.orden_natural('b3'))


class GtfsFalso:
    disponible = True
    resumen = {'rutas': {'1': {'corto': 'B1', 'largo': 'x'}, '2': {'corto': 'B5', 'largo': 'y'}},
               'viajes': {'t1': ['1', '', '', '', '1805']}}


class TestCatalogoSinViajes(unittest.TestCase):
    def test_marca_rutas_sin_viajes(self):
        por = {c['linea']: c for c in catalogo_lineas(GtfsFalso, ())}
        self.assertFalse(por['B1']['sin_viajes'])
        self.assertTrue(por['B5']['sin_viajes'])


if __name__ == '__main__':
    unittest.main()
