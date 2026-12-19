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
        self.assertAlmostEqual(hi, 90, delta=2)
        comprobacion = c.comprobar(tabla, '20261129')
        # p10–p95: dentro el 85 % (antes era p10–p90, el 80 %)
        self.assertAlmostEqual(comprobacion['cobertura'], margen.COBERTURA_OBJETIVO, delta=0.02)
        # La línea con muestras suficientes tiene su propia fila
        self.assertIn('4–6', tabla['linea']['13|en ruta'])

    def test_intervalo(self):
        tabla = self.calibrador().calibrar()
        lo, hi = margen.intervalo(tabla, '13', 'en ruta', 5)
        # previsto 5 min; error p10 −80 s (llega más tarde) y p95 +90 s (llega antes)
        self.assertAlmostEqual(lo, 5 - 90 / 60, delta=0.05)
        self.assertAlmostEqual(hi, 5 + 80 / 60, delta=0.05)
        self.assertIsNone(margen.intervalo(tabla, '13', 'en ruta', 70))
        self.assertIsNone(margen.intervalo(None, '13', 'en ruta', 5))

    def test_temprano_por_linea_cubre_el_95(self):
        """#264, nivel prudente: en días no usados para calibrar, el bus llega antes del extremo temprano como
        mucho 1 de cada 20 veces en cada línea, aunque las líneas tengan errores muy distintos."""
        c = margen.Calibrador()
        for fecha in ('20261127', '20261128', '20261129'):
            for i in range(1000):
                c.anotar(fecha, 'en ruta', '5', 5, i % 200 - 100)        # −100…+99 s
                c.anotar(fecha, 'en ruta', '46', 5, (i % 200 - 100) * 3 + 60)   # más ancha y adelantada
        tabla = c.calibrar(excluir='20261129')
        self.assertAlmostEqual(tabla['linea']['5|en ruta']['4–6'][2], 90, delta=2)      # p95 de la línea 5
        self.assertAlmostEqual(tabla['linea']['46|en ruta']['4–6'][2], 330, delta=6)    # y el de la 46
        comprobacion = c.comprobar(tabla, '20261129')
        for linea in ('5', '46'):
            antes = comprobacion['por_linea'][linea]['antes_del_temprano']
            self.assertLessEqual(antes, margen.ANTES_OBJETIVO + 0.01, linea)
            self.assertGreaterEqual(antes, 0.03, linea)                 # y no más ancho de lo necesario
        self.assertLessEqual(comprobacion['antes_del_temprano'], 0.06)

    def test_respaldo_global_con_pocas_muestras(self):
        """Una línea con menos de MIN_LINEA llegadas usa el extremo temprano global (p95), no uno propio."""
        c = margen.Calibrador()
        for fecha in ('20261127', '20261128'):
            for i in range(1000):
                c.anotar(fecha, 'en ruta', '13', 5, i % 200 - 100)
            for i in range(20):                                  # 40 en total, menos que MIN_LINEA
                c.anotar(fecha, 'en ruta', '99', 5, 300)                 # pocas y raras: no deben mandar
        tabla = c.calibrar()
        self.assertNotIn('99|en ruta', tabla['linea'])
        fila = margen.fila_para(tabla, '99', 'en ruta', '4–6')
        self.assertEqual(fila, tabla['situacion']['en ruta']['4–6'])
        self.assertAlmostEqual(fila[2], 95, delta=6)                     # p95 de los errores de la situación
        temprano, _ = margen.intervalo(tabla, '99', 'en ruta', 5)
        self.assertAlmostEqual(temprano, 5 - fila[2] / 60, delta=0.01)

    def test_centro_y_tardio_no_cambian(self):
        """Solo se adelanta el extremo temprano: la mediana (hora central) y el p10 (extremo tardío) siguen igual."""
        tabla = self.calibrador().calibrar()
        lo, med, hi, _n = tabla['linea']['13|en ruta']['4–6']
        self.assertAlmostEqual(lo, -80, delta=2)
        self.assertAlmostEqual(med, 0, delta=2)
        self.assertAlmostEqual(hi, 90, delta=2)
        temprano, tardio = margen.intervalo(tabla, '13', 'en ruta', 5)
        self.assertAlmostEqual(tardio, 5 + 80 / 60, delta=0.05)
        self.assertAlmostEqual(temprano, 5 - 90 / 60, delta=0.05)

    def test_espera_de_mas_frente_a_referencia(self):
        """Comparada con la tabla anterior, la comprobación dice cuánto se adelanta el extremo temprano por línea."""
        c = self.calibrador()
        tabla = c.calibrar(excluir='20261129')
        self.assertAlmostEqual(tabla['linea']['13|en ruta']['4–6'][2], 90, delta=2)
        referencia = json.loads(json.dumps(tabla))
        referencia['linea']['13|en ruta']['4–6'][2] -= 10
        comprobacion = c.comprobar(tabla, '20261129', referencia=referencia)
        self.assertEqual(comprobacion['por_linea']['13']['espera_de_mas_s'], 10)
        self.assertIsNone(c.comprobar(tabla, '20261129')['por_linea']['13']['espera_de_mas_s'])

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
