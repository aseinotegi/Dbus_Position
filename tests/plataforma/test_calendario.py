import unittest
from datetime import date, datetime, timedelta

from plataforma.red_de_transporte import calendario


def calendario_prueba():
    viajes, d = {}, date(2026, 11, 23)                       # lunes
    while d <= date(2027, 1, 10):
        viajes[d] = {5: 2676, 6: 1955}.get(d.weekday(), 3118)
        d += timedelta(days=1)
    viajes[date(2026, 12, 8)] = 1881                         # martes festivo
    viajes[date(2026, 12, 24)] = 2785                        # jueves de servicio reducido
    viajes[date(2026, 12, 25)] = 1518
    viajes[date(2027, 1, 6)] = 0                             # sin horario publicado
    viajes[date(2026, 12, 19)] = 3118                        # sábado con más servicio: sigue siendo sábado
    return calendario.Calendario(viajes)


class TestCalendario(unittest.TestCase):
    def setUp(self):
        self.cal = calendario_prueba()

    def tearDown(self):
        calendario.establecer(None)

    def test_tipos(self):
        t = self.cal.tipo
        self.assertEqual(t(date(2026, 12, 9)), 'L')
        self.assertEqual(t(date(2026, 12, 8)), 'D')
        self.assertEqual(t(date(2026, 12, 24)), 'S')
        self.assertEqual(t(date(2026, 12, 25)), 'D')
        self.assertEqual(t(date(2027, 1, 6)), 'D')
        self.assertEqual(t(date(2026, 12, 19)), 'S')           # nunca «sube» de tipo
        self.assertEqual(t(date(2027, 3, 2)), 'L')             # fuera del rango: día de la semana

    def test_especiales(self):
        fechas = [d for d, _t, _n in self.cal.especiales()]
        self.assertEqual(fechas, [date(2026, 12, 8), date(2026, 12, 24), date(2026, 12, 25), date(2027, 1, 6)])

    def test_registro_global(self):
        momento = datetime(2026, 12, 8, 9, 0)
        self.assertEqual(calendario.tipo_dia(momento), 'L')    # sin calendario: martes
        calendario.establecer(self.cal)
        self.assertEqual(calendario.tipo_dia(momento), 'D')
        from operadores.dbus.backend.prediccion.tiempos_de_tramo import clave_franja
        self.assertEqual(clave_franja(momento), 'D|09')         # el modelo de tramos lo usa


if __name__ == '__main__':
    unittest.main()
