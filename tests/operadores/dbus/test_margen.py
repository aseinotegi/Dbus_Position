import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from operadores.dbus.backend.prediccion import margen
from plataforma.vigilancia.estado import resumenes_operadores


class TestMargen(unittest.TestCase):
    def calibrador(self):
        c = margen.Calibrador()
        for fecha in ('20261127', '20261128', '20261129'):
            for i in range(1000):                       # errores uniformes de −100 a +99 s
                c.anotar(fecha, 'en ruta', '13', 5, i % 200 - 100)
        return c

    def test_tramos(self):
        self.assertEqual(margen.tramo(5), '4–6')
        self.assertEqual(margen.tramo(0), '0–2')
        self.assertIsNone(margen.tramo(75))

    def test_calibra_y_comprueba(self):
        c = self.calibrador()
        tabla = c.calibrar(excluir='20261129')
        lo, med, hi, n = tabla['situacion']['en ruta']['4–6']
        self.assertEqual(n, 2000)
        self.assertAlmostEqual(lo, -80, delta=2)
        self.assertAlmostEqual(hi, 80, delta=2)
        comprobacion = c.comprobar(tabla, '20261129')
        self.assertAlmostEqual(comprobacion['cobertura'], 0.8, delta=0.02)
        # La línea con muestras suficientes tiene su propia fila
        self.assertIn('4–6', tabla['linea']['13|en ruta'])

    def test_intervalo(self):
        tabla = self.calibrador().calibrar()
        lo, hi = margen.intervalo(tabla, '13', 'en ruta', 5)
        # previsto 5 min; error p10 −80 s (llega más tarde) y p90 +80 s (llega antes)
        self.assertAlmostEqual(lo, 5 - 80 / 60, delta=0.05)
        self.assertAlmostEqual(hi, 5 + 80 / 60, delta=0.05)
        self.assertIsNone(margen.intervalo(tabla, '13', 'en ruta', 70))
        self.assertIsNone(margen.intervalo(None, '13', 'en ruta', 5))

    def test_guardar_cargar(self):
        ruta = Path(tempfile.mkdtemp()) / 'cal.json'
        margen.guardar({'a': 1}, ruta)
        self.assertEqual(margen.cargar(ruta), {'a': 1})
        self.assertIsNone(margen.cargar(ruta.with_name('no.json')))


class TestResumenesOperadores(unittest.TestCase):
    def test_solo_recientes(self):
        ahora = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)
        carpeta = Path(tempfile.mkdtemp())
        (carpeta / 'dbus').mkdir()
        (carpeta / 'dbus' / 'dbus.json').write_text(json.dumps(
            {'texto': 'Dbus · llegadas…', 'generado_utc': (ahora - timedelta(hours=4)).isoformat()}))
        (carpeta / 'dbus' / 'viejo.json').write_text(json.dumps(
            {'texto': 'viejo', 'generado_utc': (ahora - timedelta(days=3)).isoformat()}))
        self.assertEqual(resumenes_operadores(ahora, carpeta), ['Dbus · llegadas…'])


if __name__ == '__main__':
    unittest.main()
