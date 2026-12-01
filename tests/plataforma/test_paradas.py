"""Nombres limpios, municipios, lugares y buscador de la red multimodal."""

import unittest

from plataforma.red_multimodal import paradas

CONOCIDOS = {paradas.normalizar(m): m for m in ('Donostia', 'Tolosa', 'Lasarte-Oria', 'Errenteria', 'Hernani',
                                                    'Hondarribia', 'Arrasate')}


class TestNombres(unittest.TestCase):
    def test_separar_por_operador(self):
        s = paradas.separar
        self.assertEqual(s('Hernani - Urbieta Kalea', 'lurraldebus-tbh', ['bus'], CONOCIDOS), ('Urbieta Kalea', 'Hernani'))
        self.assertEqual(s('Amara-Donostia', 'euskotren', ['tren'], CONOCIDOS), ('Amara', 'Donostia'))
        self.assertEqual(s('Lasarte-Oria', 'euskotren', ['tren'], CONOCIDOS), ('Lasarte-Oria', 'Lasarte-Oria'))
        self.assertEqual(s('Boulevard 9', 'dbus', ['bus'], CONOCIDOS), ('Boulevard 9', 'Donostia'))
        # Dbus no pone municipio delante: «Ibaeta - …» no es un municipio
        self.assertEqual(s('Ibaeta - Tolosa 80', 'dbus', ['bus'], CONOCIDOS), ('Ibaeta - Tolosa 80', 'Donostia'))
        self.assertEqual(s('Gros', 'renfe-cercanias', ['tren'], CONOCIDOS), ('Gros', None))

    def test_base_para_agrupar(self):
        self.assertEqual(paradas.base('Boulevard 17'), paradas.base('Boulevard 9'))
        self.assertEqual(paradas.base('Kosta Kalea 3 Hondarribirantz'), paradas.base('Kosta Kalea 17'))
        self.assertEqual(paradas.base('Galtzaraborda Etorbidea 67, Beraungo Osasun Zentroa'), 'galtzaraborda etorbidea')

    def test_sinonimos(self):
        self.assertEqual(paradas.terminos('Estación de Rentería'), ['geltokia', 'errenteria'])
        self.assertEqual(paradas.terminos('San Sebastián'), ['donostia'])


def red_prueba():
    def p(nombre, operador, modos, lat, lon):
        return {'nombre': nombre, 'operador': operador, 'modos': modos, 'lat': lat, 'lon': lon}
    paradas_ = {
        'dbus:1': p('Boulevard 9', 'dbus', ['bus'], 43.3220, -1.9850),
        'dbus:2': p('Boulevard 17', 'dbus', ['bus'], 43.3222, -1.9840),
        'dbus:3': p('Tolosa 80', 'dbus', ['bus'], 43.3100, -2.0000),
        'dbus:4': p('Groseko Anbulatorioa', 'dbus', ['bus'], 43.3230, -1.9750),
        'renfe-cercanias:1': p('Gros', 'renfe-cercanias', ['tren'], 43.3205, -1.9760),
        'renfe-cercanias:2': p('Tolosa', 'renfe-cercanias', ['tren'], 43.1380, -2.0750),
        'renfe-media:2': p('Tolosa', 'renfe-media', ['tren'], 43.1381, -2.0751),
        'lurraldebus-tbh:1': p('Tolosa - Rondilla Kalea 34', 'lurraldebus-tbh', ['bus'], 43.1370, -2.0760),
        'arrasate:1': p('Hondarribia', 'arrasate', ['bus'], 43.0640, -2.4900),
        'lurraldebus-ekialdebus:1': p('Hondarribia - Kosta Kalea 17', 'lurraldebus-ekialdebus', ['bus'], 43.3680, -1.7930),
    }
    patrones = [{'paradas': ['dbus:1', 'dbus:3']}, {'paradas': ['renfe-cercanias:1', 'renfe-cercanias:2']},
                {'paradas': ['renfe-media:2', 'renfe-cercanias:1']}]
    return paradas.anotar({'paradas': paradas_, 'patrones': patrones})


class TestLugaresYBuscador(unittest.TestCase):
    def setUp(self):
        self.red = red_prueba()

    def test_lugares(self):
        p = self.red['paradas']
        self.assertEqual(p['dbus:1']['lugar'], p['dbus:2']['lugar'])                     # las dos aceras
        self.assertEqual(p['renfe-cercanias:2']['lugar'], p['renfe-media:2']['lugar'])   # una estación, dos servicios
        self.assertEqual(p['renfe-cercanias:2']['municipio'], 'Tolosa')                  # por la parada más cercana
        self.assertEqual(self.red['lugares'][p['dbus:1']['lugar']]['nombre'], 'Boulevard')

    def test_buscar(self):
        def primero(q):
            return paradas.buscar(self.red, q, 1)[0]
        self.assertEqual(primero('Gros')['tipo'], 'estación')                    # antes que el ambulatorio
        tolosa = primero('Tolosa')
        self.assertEqual((tolosa['municipio'], tolosa['tipo']), ('Tolosa', 'estación'))   # no la parada de Donostia
        self.assertEqual(primero('boulevard')['nombre'], 'Boulevard')
        self.assertEqual(primero('Hondarribia')['municipio'], 'Hondarribia')     # no la parada de Arrasate
        self.assertEqual(paradas.buscar(self.red, 'zzzz'), [])

    def test_etiqueta(self):
        self.assertEqual(paradas.etiqueta(self.red, 'lurraldebus-tbh:1'), 'Rondilla Kalea 34 · Tolosa')
        self.assertEqual(paradas.etiqueta(self.red, 'renfe-cercanias:1'), 'Gros (estación Renfe Cercanías) · Donostia')


if __name__ == '__main__':
    unittest.main()
