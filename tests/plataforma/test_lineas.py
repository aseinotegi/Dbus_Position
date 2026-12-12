"""Líneas para la pestaña «Líneas» (``planificador.lineas``) y su API."""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import lineas as ln
from plataforma.planificador.api import crear_app

H = 3600


def red():
    paradas = {f'dbus:{k}': {'nombre': f'Parada {k}', 'lat': 43.31 + k / 1000, 'lon': -1.98, 'operador': 'dbus',
                             'modos': ['bus']} for k in range(4)}
    paradas['lurraldebus-x:9'] = {'nombre': 'Tolosa', 'lat': 43.13, 'lon': -2.07, 'operador': 'lurraldebus-x',
                                  'modos': ['bus']}

    def viaje(salidas, real=None, id='v'):
        v = {'id': id, 'llegadas': salidas, 'salidas': salidas, 'sube': None, 'baja': None}
        if real is not None:
            v.update(salidas=[t + real for t in salidas], salidas_prog=salidas, tiempo_real='GPS')
        return v
    ida = ['dbus:0', 'dbus:1', 'dbus:2', 'dbus:3']
    return {'paradas': paradas, 'trazados': {'dbus:S': [[43.31, -1.98], [43.313, -1.98]]}, 'patrones': [
        {'id': 'dbus:0', 'operador': 'dbus', 'linea': '5', 'nombre': 'Benta Berri', 'color': None, 'modo': 'bus',
         'destino': 'Benta Berri', 'trazado': 'dbus:S', 'paradas': ida,
         'viajes': [viaje([8 * H, 8 * H + 60, 8 * H + 120, 8 * H + 180], real=120, id='ida8'),
                    viaje([9 * H, 9 * H + 60, 9 * H + 120, 9 * H + 180], id='ida9')]},
        {'id': 'dbus:1', 'operador': 'dbus', 'linea': '5', 'nombre': 'Benta Berri', 'color': None, 'modo': 'bus',
         'destino': 'Benta Berri', 'trazado': None, 'paradas': ida[1:],               # variante corta
         'viajes': [viaje([8 * H + 600, 8 * H + 660, 8 * H + 720])]},
        {'id': 'dbus:2', 'operador': 'dbus', 'linea': '5', 'nombre': 'Benta Berri', 'color': None, 'modo': 'bus',
         'destino': 'Boulevard', 'trazado': None, 'paradas': ida[::-1], 'viajes': [viaje([8 * H + 300] * 4)]},
        {'id': 'dbus:3', 'operador': 'dbus', 'linea': '10', 'nombre': '', 'color': None, 'modo': 'bus',
         'destino': 'Altza', 'trazado': None, 'paradas': ida[:2], 'viajes': [viaje([7 * H, 7 * H + 60])]},
        {'id': 'lu:0', 'operador': 'lurraldebus-x', 'linea': 'E20', 'nombre': '', 'color': '00A650', 'modo': 'bus',
         'destino': 'Tolosa', 'trazado': None, 'paradas': ['dbus:0', 'lurraldebus-x:9'],
         'viajes': [viaje([8 * H, 8 * H + 1800])]},
    ]}


class TestLista(unittest.TestCase):
    def test_orden_natural_y_destinos(self):
        lineas = ln.lista(red(), 'dbus')
        self.assertEqual([l['linea'] for l in lineas], ['5', '10'])          # 5 antes que 10
        self.assertEqual(lineas[0]['destinos'], ['Benta Berri', 'Boulevard'])  # el de más viajes primero
        self.assertEqual(lineas[0]['viajes'], 4)
        self.assertEqual({l['grupo'] for l in ln.lista(red())}, {'dbus', 'lurraldebus'})

    def test_orden_natural(self):
        self.assertEqual(sorted(['10', 'B1', '2', 'A1', '1'], key=ln.orden_natural), ['1', '2', '10', 'A1', 'B1'])


class TestDetalle(unittest.TestCase):
    def test_sentidos_paradas_proximas_y_horario(self):
        d = ln.detalle(red(), 'dbus', '5', 8 * H)
        self.assertEqual([s['destino'] for s in d['sentidos']], ['Benta Berri', 'Boulevard'])
        ida = d['sentidos'][0]
        self.assertEqual([p['id'] for p in ida['paradas']], ['dbus:0', 'dbus:1', 'dbus:2', 'dbus:3'])
        self.assertEqual(ida['trazado'], [[43.31, -1.98], [43.313, -1.98]])
        self.assertEqual(ida['horario'], ['08:00', '08:10', '09:00'])        # programadas, también la variante
        p0 = ida['paradas'][0]['proximas']
        self.assertEqual([(x['hora'], x['minutos'], x['tiempo_real']) for x in p0], [('08:02', 2, True), ('09:00', 60, False)])
        self.assertEqual([x['viaje'] for x in p0], ['ida8', 'ida9'])        # para dibujar el bus que viene
        # Etiqueta de cada salida (8/12/2026): retraso frente al horario solo si hay tiempo real
        self.assertEqual([x['retraso_s'] for x in p0], [120, None])
        # En la parada 1 pasan las dos variantes: la prevista de las 8:03 y la corta de las 8:10
        self.assertEqual([x['hora'] for x in ida['paradas'][1]['proximas']], ['08:03', '08:10'])
        self.assertEqual(ida['paradas'][3]['proximas'], [])                  # final: no se sube

    def test_trazado_aligerado(self):
        puntos = [[43.0 + i / 1e4, -2.0] for i in range(1000)]
        corto = ln.aligerar(puntos, 400)
        self.assertEqual((len(corto), corto[0], corto[-1]), (400, puntos[0], puntos[-1]))
        self.assertEqual(len(ln.aligerar(puntos[:10])), 10)

    def test_sin_trazado_usa_las_paradas_y_linea_desconocida(self):
        d = ln.detalle(red(), 'dbus', '10', 8 * H)
        self.assertEqual(len(d['sentidos'][0]['trazado']), 2)
        self.assertIsNone(ln.detalle(red(), 'dbus', '99', 8 * H))


class TestFavoritas(unittest.TestCase):
    def test_parada_mas_cercana_de_cada_sentido(self):
        # Junto a la parada 2 (43.312): en la ida es la 2; a la vuelta (3→0) también, nunca la última
        f = ln.favoritas(red(), [('dbus', '5')], 43.3121, -1.98, 8 * H)[0]
        self.assertEqual((f['linea'], f['nombre']), ('5', 'Benta Berri'))
        ida, vuelta = f['sentidos']
        self.assertEqual((ida['destino'], ida['parada']['id']), ('Benta Berri', 'dbus:2'))
        self.assertLess(ida['parada']['distancia_m'], 20)
        self.assertEqual([x['hora'] for x in ida['proximas']], ['08:04', '08:11'])   # prevista y variante corta
        self.assertEqual(vuelta['parada']['id'], 'dbus:2')

    def test_nunca_la_ultima_parada(self):
        f = ln.favoritas(red(), [('dbus', '5')], 43.3131, -1.98, 8 * H)[0]         # junto a la final (3)
        self.assertEqual(f['sentidos'][0]['parada']['id'], 'dbus:2')

    def test_sin_ubicacion_desde_la_cabecera_y_sin_servicio(self):
        fs = ln.favoritas(red(), [('dbus', '10'), ('dbus', '99')], None, None, 8 * H)
        self.assertEqual(fs[0]['sentidos'][0]['parada']['id'], 'dbus:0')
        self.assertIsNone(fs[0]['sentidos'][0]['parada']['distancia_m'])
        self.assertEqual(fs[1], {'operador': 'dbus', 'linea': '99', 'sin_servicio': True})

    def test_sentidos_que_no_pasan_cerca_se_omiten(self):
        # Regresión 2/12/2026: la E1 proponía «Hacia Ermua» desde Eibar, a 42 km, a quien estaba en Amara
        r = red()
        r['paradas']['dbus:9'] = {'nombre': 'Lejos', 'lat': 43.6, 'lon': -1.98, 'operador': 'dbus', 'modos': ['bus']}
        r['paradas']['dbus:10'] = {'nombre': 'Más lejos', 'lat': 43.61, 'lon': -1.98, 'operador': 'dbus', 'modos': ['bus']}
        r['patrones'].append(dict(r['patrones'][3], id='corto', destino='Más lejos', paradas=['dbus:9', 'dbus:10'],
                                  viajes=r['patrones'][3]['viajes'] * 5))
        destinos = [s['destino'] for s in ln.favoritas(r, [('dbus', '10')], 43.31, -1.98, 7 * H)[0]['sentidos']]
        self.assertEqual(destinos, ['Altza'])
        # Si ninguno pasa cerca, se queda el más cercano (mejor algo que nada)
        destinos = [s['destino'] for s in ln.favoritas(r, [('dbus', '10')], 43.7, -1.98, 7 * H)[0]['sentidos']]
        self.assertEqual(destinos, ['Más lejos'])

    def test_destinos_del_mismo_sentido_se_juntan(self):
        # Tres destinos más de la 10 por las mismas paradas (0 → 1): mismo sentido físico, una sola entrada
        r = red()
        for i, dest in enumerate(['A', 'B', 'C']):
            r['patrones'].append(dict(r['patrones'][3], id=f'x{i}', destino=dest))
        f = ln.favoritas(r, [('dbus', '10')], None, None, 7 * H)[0]
        self.assertEqual(len(f['sentidos']), 1)
        self.assertEqual(sorted(f['sentidos'][0]['destinos']), ['A', 'Altza', 'B', 'C'])

    def test_dos_sentidos_como_mucho_y_proximas_con_su_destino(self):
        # Como la E1 en Anoeta: hacia el este (Pasaia) y hacia el oeste (Bilbao y Zumaia, con salidas juntas)
        r = red()
        este = ['dbus:0', 'dbus:1', 'dbus:2']
        oeste = ['dbus:2', 'dbus:1', 'dbus:0']
        for i, (dest, paradas, t) in enumerate([('Pasaia', este, 8 * H + 300), ('Bilbao', oeste, 8 * H + 120),
                                                 ('Zumaia', oeste, 8 * H + 240)]):
            r['patrones'].append({'id': f'e{i}', 'operador': 'dbus', 'linea': 'E1', 'nombre': '', 'color': None,
                                  'modo': 'tren', 'destino': dest, 'trazado': None, 'paradas': paradas,
                                  'viajes': [{'id': f'v{dest}', 'llegadas': [t] * 3, 'salidas': [t] * 3,
                                              'sube': None, 'baja': None}]})
        f = ln.favoritas(r, [('dbus', 'E1')], 43.3111, -1.98, 8 * H)[0]           # junto a la parada 1
        self.assertEqual(len(f['sentidos']), 2)
        oeste_s = next(s for s in f['sentidos'] if 'Bilbao' in s['destinos'])
        self.assertEqual(sorted(oeste_s['destinos']), ['Bilbao', 'Zumaia'])
        self.assertEqual(oeste_s['parada']['id'], 'dbus:1')
        self.assertEqual([(x['destino'], x['minutos'], x['viaje']) for x in oeste_s['proximas']],
                         [('Bilbao', 2, 'vBilbao'), ('Zumaia', 4, 'vZumaia')])
        self.assertEqual(oeste_s['destino'], 'Bilbao')                           # el de la próxima salida


def red_cabecera(lineas):
    """Red sintética: ``lineas`` es [(linea, destino, [(id, lat, lon)], [horas de salida])]. Paradas en una recta
    norte-sur (0,001° de latitud son unos 111 m)."""
    r = {'paradas': {}, 'trazados': {}, 'patrones': []}
    for i, (linea, destino, paradas, salidas) in enumerate(lineas):
        for pid, lat, lon in paradas:
            r['paradas'][pid] = {'nombre': pid, 'lat': lat, 'lon': lon, 'operador': 'dbus', 'modos': ['bus']}
        r['patrones'].append({'id': f'c{i}', 'operador': 'dbus', 'linea': linea, 'nombre': '', 'color': None,
                              'modo': 'bus', 'destino': destino, 'trazado': None, 'paradas': [p[0] for p in paradas],
                              'viajes': [{'id': f'{destino}-{t}', 'llegadas': [t + 60 * k for k in range(len(paradas))],
                                          'salidas': [t + 60 * k for k in range(len(paradas))], 'sube': None,
                                          'baja': None} for t in salidas]})
    return r


class TestReglaCabecera(unittest.TestCase):
    """#199: junto a la cabecera, la favorita no te manda a subir a la penúltima parada para volver a donde estás."""
    # Ida A → P → Z y vuelta Z → P → A; Z (cabecera) en 43,300, P a 900 m y A a 1,8 km al norte
    Z, P, A = ('Z', 43.300, -1.98), ('P', 43.3081, -1.98), ('A', 43.3162, -1.98)

    def linea(self):
        return red_cabecera([('7', 'Zubieta', [self.A, self.P, self.Z], [8 * H + 300, 9 * H]),
                             ('7', 'Altza', [self.Z, self.P, self.A], [8 * H + 600, 9 * H + 600])])

    def test_a_junto_a_la_cabecera_un_solo_sentido_desde_ella(self):
        # Usuario a 300 m al sur de Z y a 1200 m de P: antes salía también «→ Zubieta» subiendo en P, a 1,2 km
        f = ln.favoritas(self.linea(), [('dbus', '7')], 43.2973, -1.98, 8 * H)[0]
        self.assertEqual(len(f['sentidos']), 1)
        s = f['sentidos'][0]
        self.assertEqual((s['destino'], s['parada']['id']), ('Altza', 'Z'))
        self.assertAlmostEqual(s['parada']['distancia_m'], 300, delta=10)
        self.assertEqual(s['proximas'][0]['destino'], s['destino'])
        self.assertEqual(s['proximas'][0]['viaje'], f'Altza-{8 * H + 600}')

    def test_b_a_mitad_de_linea_dos_sentidos(self):
        f = ln.favoritas(self.linea(), [('dbus', '7')], 43.3081, -1.98, 8 * H)[0]
        self.assertEqual(sorted((s['destino'], s['parada']['id']) for s in f['sentidos']),
                         [('Altza', 'P'), ('Zubieta', 'P')])

    def test_c_circular_con_cabecera_y_final_juntas_se_conserva(self):
        # Circular en los dos sentidos: la cabecera C0 y la última parada C3 a 40 m. Desde C0, el sentido contrario
        # sube en C3 (40 m) y acaba en C0 (0 m): sin el margen caería
        c0, c1, c2, c3 = ('C0', 43.300, -1.98), ('C1', 43.304, -1.98), ('C2', 43.304, -1.975), ('C3', 43.30036, -1.98)
        r = red_cabecera([('C', 'Horario', [c0, c1, c2, c3], [8 * H + 300]),
                          ('C', 'Antihorario', [c3, c2, c1, c0], [8 * H + 600])])
        f = ln.favoritas(r, [('dbus', 'C')], 43.300, -1.98, 8 * H)[0]
        self.assertEqual(sorted(s['destino'] for s in f['sentidos']), ['Antihorario', 'Horario'])

    def test_d_viaje_corto_que_acaba_en_tu_parada_cae_y_sigue_el_largo(self):
        # Mismo sentido A → B → C (→ D): el corto, con más viajes, acaba en C, donde estás; solo queda el largo
        a, b, c, d = ('A', 43.300, -1.98), ('B', 43.304, -1.98), ('C', 43.308, -1.98), ('D', 43.312, -1.98)
        r = red_cabecera([('8', 'Corto', [a, b, c], [8 * H + 60, 8 * H + 120, 8 * H + 180]),
                          ('8', 'Largo', [a, b, c, d], [8 * H + 600])])
        f = ln.favoritas(r, [('dbus', '8')], 43.308, -1.98, 8 * H)[0]
        self.assertEqual(len(f['sentidos']), 1)
        s = f['sentidos'][0]
        self.assertEqual((s['destino'], s['destinos'], s['parada']['id']), ('Largo', ['Largo'], 'C'))

    def test_e_contrato_cada_proxima_lleva_su_destino(self):
        for lat in (43.2973, 43.3081, 43.3162, None):
            f = ln.favoritas(self.linea(), [('dbus', '7')], lat, None if lat is None else -1.98, 8 * H)[0]
            self.assertTrue(f['sentidos'])
            for s in f['sentidos']:
                self.assertTrue(s['proximas'])
                for px in s['proximas']:
                    self.assertIn(px['destino'], s['destinos'])

    # La 27 en Amerika Plaza (probador, PR #200): el sentido «→ Antiguo» acaba en U, a 665 m, y se subiría en J, a
    # 1,1 km; su variante corta (1 viaje al día, ya pasado) va de A a R por el mismo tronco y acaba más lejos que su
    # subida en M. Distancias al usuario (en 43,300): U 665 m, J 1100, M 1170, R 1350 y A 2,7 km
    U, J, M, R, A27 = (('U', 43.30599, -1.98), ('J', 43.30990, -1.98), ('M', 43.31053, -1.98),
                       ('R', 43.31215, -1.98), ('A', 43.32430, -1.98))

    def linea_27(self, corto):
        t = [13 * H + 600, 13 * H + 2400]
        return red_cabecera([('27', 'Largo', [self.A27, self.M, self.R, self.J, self.U], t),
                             ('27', 'Vuelta', [self.U, self.J, self.M, self.A27], t),
                             ('27', 'Corto', corto, [8 * H])])

    def test_f_la_variante_corta_del_sentido_que_cae_cae_con_el(self):
        f = ln.favoritas(self.linea_27([self.A27, self.M, self.R]), [('dbus', '27')], 43.300, -1.98, 13 * H)[0]
        # Antes quedaba un segundo sentido «Corto» en M sin ninguna salida («sin más hoy»), con la línea pasando
        self.assertEqual([s['destinos'] for s in f['sentidos']], [['Vuelta']])
        self.assertTrue(all(s['proximas'] for s in f['sentidos']))

    def test_g_un_ramal_que_se_aparta_del_sentido_que_cae_se_conserva(self):
        # Guarda: si la variante deja el tronco (acaba en K, que el largo no toca), no es una parte de ese sentido
        k = ('K', 43.31215, -1.97)
        f = ln.favoritas(self.linea_27([self.A27, self.M, k]), [('dbus', '27')], 43.300, -1.98, 13 * H)[0]
        self.assertEqual(sorted(s['destinos'] for s in f['sentidos']), [['Corto'], ['Vuelta']])


class TestSentidoPorOrden(unittest.TestCase):
    def test_el_orden_de_paso_manda_sobre_el_rumbo(self):
        # Regresión 3/12/2026: la E1 en Anoeta juntaba Pasaia con Bilbao porque las dos salen «hacia el norte»
        # (a Amara y a Lugaritz). En forma de L: desde B, A queda al noroeste y C al noreste (54° de diferencia)
        r = red()
        r['paradas'].update({'l:A': {'nombre': 'A', 'lat': 43.301, 'lon': -1.9805}, 'l:B': {'nombre': 'B', 'lat': 43.300, 'lon': -1.980},
                             'l:C': {'nombre': 'C', 'lat': 43.301, 'lon': -1.9795}})
        for i, (dest, paradas) in enumerate([('Este', ['l:A', 'l:B', 'l:C']), ('Oeste', ['l:C', 'l:B', 'l:A'])]):
            r['patrones'].append({'id': f'l{i}', 'operador': 'dbus', 'linea': 'L', 'nombre': '', 'color': None,
                                  'modo': 'bus', 'destino': dest, 'trazado': None, 'paradas': paradas,
                                  'viajes': [{'id': f'v{i}', 'llegadas': [9 * H] * 3, 'salidas': [9 * H] * 3,
                                              'sube': None, 'baja': None}]})
        f = ln.favoritas(r, [('dbus', 'L')], 43.3001, -1.980, 8 * H)[0]
        self.assertEqual(sorted(s['destino'] for s in f['sentidos']), ['Este', 'Oeste'])

    def test_andenes_distintos_de_la_misma_estacion(self):
        # Como Euskotren: cada sentido para en su andén (ids distintos, mismo nombre de estación)
        r = red()
        for k, n in enumerate(['Lugaritz', 'Anoeta', 'Loiola']):
            for q in ('Q1', 'Q2'):
                r['paradas'][f'e:{n}_{q}'] = {'nombre': n, 'lat': 43.30 + k * 0.004, 'lon': -1.98 + (0.0001 if q == 'Q2' else 0)}
        for i, (dest, q, orden) in enumerate([('Pasaia', 'Q1', ['Lugaritz', 'Anoeta', 'Loiola']),
                                              ('Bilbao', 'Q2', ['Loiola', 'Anoeta', 'Lugaritz']),
                                              ('Zumaia', 'Q2', ['Loiola', 'Anoeta', 'Lugaritz'])]):
            r['patrones'].append({'id': f'q{i}', 'operador': 'dbus', 'linea': 'Q', 'nombre': '', 'color': None,
                                  'modo': 'tren', 'destino': dest, 'trazado': None,
                                  'paradas': [f'e:{n}_{q}' for n in orden],
                                  'viajes': [{'id': f'w{i}', 'llegadas': [9 * H] * 3, 'salidas': [9 * H] * 3,
                                              'sube': None, 'baja': None}]})
        f = ln.favoritas(r, [('dbus', 'Q')], 43.304, -1.98, 8 * H)[0]
        self.assertEqual(sorted(sorted(s['destinos']) for s in f['sentidos']), [['Bilbao', 'Zumaia'], ['Pasaia']])

    def test_un_destino_raro_en_otro_anden_no_tapa_el_principal(self):
        # Regresión 7/12/2026: la T1 en Intxaurrondo decía «→ Añorga 22:34» por la mañana. Los 2 viajes del día a
        # Añorga figuran en el andén Q1 (a pocos metros más cerca) y los 69 a Lasarte en el Q2; se mostraban solo
        # las salidas del andén más cercano
        r = red()
        for k, n in enumerate(['Irun', 'Intxaurrondo', 'Loiola']):
            for q in ('Q1', 'Q2'):
                r['paradas'][f'e:{n}_{q}'] = {'nombre': n, 'lat': 43.30 + k * 0.004, 'lon': -1.98 + (0.00005 if q == 'Q2' else 0)}

        def pat(i, dest, q, viajes):
            return {'id': f'm{i}', 'operador': 'dbus', 'linea': 'M', 'nombre': '', 'color': None, 'modo': 'tren',
                    'destino': dest, 'trazado': None, 'paradas': [f'e:{n}_{q}' for n in ['Irun', 'Intxaurrondo', 'Loiola']],
                    'viajes': [{'id': f'm{i}-{t}', 'llegadas': [t, t + 60, t + 120], 'salidas': [t, t + 60, t + 120],
                                'sube': None, 'baja': None} for t in viajes]}
        r['patrones'] += [pat(0, 'Lasarte', 'Q2', [9 * H, 9 * H + 900, 9 * H + 1800]), pat(1, 'Añorga', 'Q1', [22 * H])]
        f = ln.favoritas(r, [('dbus', 'M')], 43.304, -1.98, 8 * H + 3000)[0]
        s = f['sentidos'][0]
        self.assertEqual(s['destino'], 'Lasarte')
        self.assertEqual([px['destino'] for px in s['proximas']][:2], ['Lasarte', 'Lasarte'])


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.servicio = Mock()
        self.cliente = TestClient(crear_app(self.servicio))
        self.addCleanup(self.cliente.close)

    def test_lineas_y_linea(self):
        self.servicio.lineas.return_value = ('2026-12-02', ln.lista(red(), 'lurraldebus'))
        d = self.cliente.get('/api/v1/lineas', params={'grupo': 'lurraldebus'}).json()
        self.assertEqual((d['lineas'][0]['linea'], d['lineas'][0]['operador_nombre'], d['lineas'][0]['color']),
                         ('E20', 'Lurraldebus', '#00A650'))
        self.servicio.linea.return_value = ln.detalle(red(), 'dbus', '5', 8 * H)
        d = self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '5'}).json()
        self.assertEqual((d['operador_nombre'], len(d['sentidos'])), ('Dbus', 2))

    def test_favoritas(self):
        self.servicio.favoritas.return_value = ln.favoritas(red(), [('lurraldebus-x', 'E20')], None, None, 7 * H)
        d = self.cliente.get('/api/v1/favoritas', params=[('l', 'lurraldebus-x:E20'), ('lat', '43.3'), ('lon', '-1.98')]).json()
        self.servicio.favoritas.assert_called_with([('lurraldebus-x', 'E20')], 43.3, -1.98)
        self.assertEqual((d['favoritas'][0]['operador_nombre'], d['favoritas'][0]['color']), ('Lurraldebus', '#00A650'))

    def test_favoritas_limites(self):
        self.servicio.favoritas.return_value = []
        g = lambda params: self.cliente.get('/api/v1/favoritas', params=params).status_code  # noqa: E731
        self.assertEqual(g([('l', 'dbus:5')] * 13), 422)                     # como mucho 12
        self.assertEqual(g([('l', 'dbus')]), 422)                            # falta la línea
        self.assertEqual(g([('l', 'dbus:5'), ('lat', '95'), ('lon', '0')]), 422)
        self.assertEqual(g([('l', 'dbus:5'), ('lat', '43.3')]), 422)         # lat sin lon
        self.assertEqual(g([('l', 'dbus:5')]), 200)

    def test_entradas_invalidas_y_desconocida(self):
        self.assertEqual(self.cliente.get('/api/v1/lineas', params={'grupo': 'metro'}).status_code, 422)
        self.assertEqual(self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '<x>'}).status_code, 422)
        self.servicio.linea.return_value = None
        self.assertEqual(self.cliente.get('/api/v1/linea', params={'operador': 'dbus', 'linea': '99'}).status_code, 404)


if __name__ == '__main__':
    unittest.main()
