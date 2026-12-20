"""RAPTOR sobre una red sintética pequeña con respuestas conocidas.

    A ──bus 1── B ──bus 1── C          (bus 1: A 08:00, B 08:10, C 08:20; cada 30 min)
                │ 50 m andando
                B' ──tren── D           (tren: B' 08:15 → D 08:30; y 08:45 → 09:00)
    A ──bus 2 (directo, lento)── D      (bus 2: A 08:05 → D 08:40)
"""

import unittest

from plataforma.planificador.raptor import Planificador
from plataforma.red_multimodal.red import calcular_transbordos

H = 3600


def red_prueba():
    paradas = {
        'bus:A': {'nombre': 'A', 'lat': 43.300, 'lon': -1.980, 'operador': 'bus', 'modos': ['bus']},
        'bus:B': {'nombre': 'B', 'lat': 43.310, 'lon': -1.980, 'operador': 'bus', 'modos': ['bus']},
        'bus:C': {'nombre': 'C', 'lat': 43.320, 'lon': -1.980, 'operador': 'bus', 'modos': ['bus']},
        'tren:B2': {'nombre': "B'", 'lat': 43.3104, 'lon': -1.980, 'operador': 'tren', 'modos': ['tren']},
        'tren:D': {'nombre': 'D', 'lat': 43.400, 'lon': -1.900, 'operador': 'tren', 'modos': ['tren']},
        'bus:D': {'nombre': 'D bus', 'lat': 43.4002, 'lon': -1.9002, 'operador': 'bus', 'modos': ['bus']},
    }

    def viaje(i, salidas, sube=None):
        return {'id': i, 'llegadas': salidas, 'salidas': salidas, 'sube': sube, 'baja': None}
    patrones = [
        {'id': 'bus:0', 'operador': 'bus', 'linea': '1', 'modo': 'bus', 'destino': 'C',
         'paradas': ['bus:A', 'bus:B', 'bus:C'],
         'viajes': [viaje('b1', [8 * H, 8 * H + 600, 8 * H + 1200]),
                    viaje('b2', [8 * H + 1800, 8 * H + 2400, 8 * H + 3000])]},
        {'id': 'tren:1', 'operador': 'tren', 'linea': 'C1', 'modo': 'tren', 'destino': 'D',
         'paradas': ['tren:B2', 'tren:D'],
         'viajes': [viaje('t1', [8 * H + 900, 8 * H + 1800]), viaje('t2', [8 * H + 2700, 9 * H])]},
        {'id': 'bus:2', 'operador': 'bus', 'linea': '2', 'modo': 'bus', 'destino': 'D',
         'paradas': ['bus:A', 'bus:D'], 'viajes': [viaje('d1', [8 * H + 300, 8 * H + 2400])]},
    ]
    red = {'fecha': '2026-12-02', 'paradas': paradas, 'patrones': patrones}
    red['transbordos'] = calcular_transbordos(paradas)
    return red


class TestRaptor(unittest.TestCase):
    def setUp(self):
        self.red = red_prueba()
        self.plan = Planificador(self.red)
        self.A = (43.300, -1.980)
        self.D = (43.400, -1.900)

    def lineas(self, it):
        return [self.plan.patrones[t.patron]['datos']['linea'] for t in it.tramos if t.tipo == 'viaje']

    def test_mas_rapido_con_transbordo_y_directo(self):
        res = self.plan.planificar(*self.A, *self.D, 7 * H + 55 * 60)
        # Con 1 vehículo: bus 2 directo (llega 08:40). Con 2: bus 1 + andar + tren (llega 08:30)
        self.assertEqual([self.lineas(r) for r in res], [['2'], ['1', 'C1']])
        rapido = res[-1]
        self.assertEqual(rapido.llegada, 8 * H + 1800 + 0)
        andando = [t for t in rapido.tramos if t.tipo == 'pie' and t.desde == 'bus:B']
        self.assertEqual(andando[0].hasta, 'tren:B2')           # transbordo a pie entre operadores

    def test_espera_al_siguiente_viaje(self):
        res = self.plan.planificar(*self.A, *self.D, 8 * H + 10 * 60)
        # Ya se fueron b1 y d1: b2 (08:30) + tren t2 (08:45) llega a las 09:00
        self.assertEqual(len(res), 1)
        self.assertEqual(self.lineas(res[0]), ['1', 'C1'])
        self.assertEqual(res[0].llegada, 9 * H)

    def test_sin_subida_permitida(self):
        self.red['patrones'][0]['viajes'][0]['sube'] = [False, True, True]   # b1 no admite subir en A
        plan = Planificador(self.red)
        res = plan.planificar(*self.A, *self.D, 7 * H + 55 * 60)
        # Sin b1, lo mejor es el bus 2 directo (08:40); bus + tren llegaría a las 09:00: no se propone
        self.assertEqual([self.lineas(r) for r in res], [['2']])
        self.assertLess(res[0].llegada, 8 * H + 41 * 60)

    def test_salida_ajustada_y_tiempo_total(self):
        res = self.plan.planificar(*self.A, *self.D, 7 * H)
        it = res[-1]
        primero = it.tramos[1]
        # Sale de casa justo para coger el primer bus, no a las 07:00
        self.assertEqual(it.tramos[0].llegada, primero.salida)
        self.assertGreater(it.salida, 7 * H + 50 * 60)

    def test_opciones_transbordo_que_llega_10_min_antes_y_directo(self):
        """#491: un transbordo cuesta como 10 min más de viaje. Bus + tren llega 10 min antes que el bus 2 directo,
        que deja a 27 m del destino: cuestan casi lo mismo (45,8 y 46,0 min) y salen los dos, el más barato primero."""
        res = self.plan.opciones(*self.A, *self.D, 7 * H + 55 * 60, n=3)
        self.assertEqual([(self.lineas(r), getattr(r, 'rol', None)) for r in res],
                         [(['1', 'C1'], 'menos_a_pie'), (['2'], 'intermedia')])
        self.assertEqual(res[0].llegada, 8 * H + 1800)

    def test_cerca_andando(self):
        res = self.plan.planificar(43.300, -1.980, 43.3008, -1.980, 8 * H)
        self.assertEqual(res[0].vehiculos, 0)                   # 90 m: mejor andar


class TestOrdenHumano(unittest.TestCase):
    """Caso real comparado con Google Maps (1/12, Gros → Bentaberri a las 12:08)."""

    def itinerario(self, salida, llegada, tramos):
        from plataforma.planificador.raptor import Itinerario, Tramo
        ts = [Tramo('viaje', 'a', 'b', salida, llegada, patron=n, i_sube=0, i_baja=n) for n in tramos]
        return Itinerario(salida, llegada, ts)

    def elegir(self, candidatas, salida):
        from plataforma.planificador.raptor import elegir_opciones
        return elegir_opciones(candidatas, 3, salida, lambda r: ((r.tramos[0].patron,), r.tramos[0].patron, r.tramos[0].patron))

    def test_directo_antes_que_dos_transbordos_por_4_minutos(self):
        directo = self.itinerario(12 * H + 11 * 60, 12 * H + 36 * 60, [6])          # bus 33, 6 paradas
        enrevesado = self.itinerario(12 * H + 10 * 60, 12 * H + 32 * 60, [2, 1, 1])  # 13 + 28 + topo 1 parada
        res = self.elegir([enrevesado, directo], 12 * H + 8 * 60)
        self.assertEqual(res, [directo])                # 2 transbordos (20 min de coste) para ganar 4 min: no

    def test_transbordo_que_si_compensa_y_etiquetas(self):
        """#491: el transbordo que llega 9 min antes cuesta 1 min más que el directo: sale debajo, como «más
        rápida»; si llega 11 min antes, cuesta menos y va primero."""
        from plataforma.planificador.raptor import etiquetas
        s = 11 * H + 21 * 60
        directo = self.itinerario(s, 11 * H + 47 * 60, [6])
        casi = self.itinerario(s, 11 * H + 38 * 60, [4, 3])           # 9 min antes con 1 transbordo
        res = self.elegir([casi, directo], s)
        self.assertEqual([(r, r.rol) for r in res], [(directo, 'menos_a_pie'), (casi, 'mas_rapida')])
        self.assertEqual(etiquetas(res), ['la más directa', 'la más rápida'])
        rapido = self.itinerario(s, 11 * H + 36 * 60, [4, 3])         # 11 min antes
        self.assertEqual([(r, r.rol) for r in self.elegir([rapido, directo], s)],
                         [(rapido, 'menos_a_pie'), (directo, 'intermedia')])


class TestSinTramosAndandoDobles(unittest.TestCase):
    def test_solo_se_camina_desde_donde_uno_se_baja(self):
        # El bus 1 baja en B; de B se puede andar a B2 (tren) y de B2 a B3 (otro tren). Nunca B -> B2 -> B3 andando.
        red = red_prueba()
        red['paradas']['tren:B3'] = {'nombre': 'B3', 'lat': 43.3135, 'lon': -1.980, 'operador': 'tren',
                                     'modos': ['tren']}
        red['patrones'].append({'id': 'tren:9', 'operador': 'tren', 'linea': 'X', 'modo': 'tren', 'destino': 'D',
                                'paradas': ['tren:B3', 'tren:D'],
                                'viajes': [{'id': 'x1', 'llegadas': [8 * H + 1000, 8 * H + 1500],
                                            'salidas': [8 * H + 1000, 8 * H + 1500], 'sube': None, 'baja': None}]})
        red['transbordos'] = calcular_transbordos(red['paradas'])
        plan = Planificador(red)
        resultados = plan.planificar(43.300, -1.980, 43.400, -1.900, 7 * H + 55 * 60)
        self.assertTrue(resultados)
        for it in resultados:
            tipos = [t.tipo for t in it.tramos]
            self.assertNotIn(('pie', 'pie'), list(zip(tipos, tipos[1:])))


if __name__ == '__main__':
    unittest.main()
