"""Cifras públicas de precisión de la llegada (#316): el resumen de las previsiones exportadas y el JSON de la página
«cómo de bien acertamos», que debe coincidir con su documento fuente y no llevar fechas de días ni recuentos exactos.
"""

import gzip
import json
import re
import tempfile
import unittest
from pathlib import Path

from operadores.dbus.backend.prediccion import evaluacion_llegada_paradas as ll
from operadores.dbus.backend.prediccion import evaluacion_precision as ep

RAIZ = Path(__file__).resolve().parents[3]
JSON = RAIZ / 'docs/modelos/experimentos/precision-publica.json'
DOC = RAIZ / 'docs/modelos/experimentos/precision-publica.md'
LENGUAS = ('es', 'eu', 'en')
T0 = 1_796_883_000_000


def par(viaje, idx, emitida_s, prevista_s, real_s):
    """(clave, valor) como ``evaluacion_llegada_paradas.filas``; tiempos en s desde T0 (real None: sin paso)."""
    ms = lambda s: None if s is None else T0 + round(s * 1000)   # noqa: E731
    return (viaje, ms(emitida_s), idx, f'P{idx}'), ('5', '20261210', ms(prevista_s), ms(real_s))


class CifrasTest(unittest.TestCase):
    def test_error_cuantiles_y_aciertos_con_signo(self):
        # errores (prevista − real): −100, −30, 0, +30, +90 s, todos a ~5 min de antelación
        pares = [par('v', i, 0, 300 + e, 300) for i, e in enumerate((-100, -30, 0, 30, 90))]
        r = ep.cifras(pares)
        self.assertEqual(r['mediana_abs_s'], 30.0)
        self.assertEqual(r['p90_abs_s'], 100.0)
        self.assertEqual(r['sesgo_mediano_s'], 0.0)
        self.assertEqual(r['dentro_1min_pc'], 60.0)          # 0 y ±30 s
        self.assertEqual(r['dentro_2min_pc'], 100.0)
        self.assertEqual(list(r['por_antelacion']), ['3–6 min'])

    def test_fuera_de_la_ventana_no_cuenta(self):
        pares = [par('v', 1, 0, 100, 100),                   # dentro: error 0
                 par('v', 2, 0, 9000, None),                 # sin paso observado
                 par('v', 3, 0, 4000, 3700),                 # paso a más de 60 min
                 par('v', 4, 100, 100, 50)]                  # paso antes de recibir el GPS
        r = ep.cifras(pares)
        self.assertEqual((r['mediana_abs_s'], r['p90_abs_s'], r['dentro_1min_pc']), (0.0, 0.0, 100.0))
        with self.assertRaises(ValueError):
            ep.cifras(pares[1:])

    def test_llega_antes_solo_con_2_a_10_min_restantes_segun_la_prevision(self):
        pares = [par('v', 1, 0, 300, 200),     # restante 300 s; llega 100 s antes: cuenta
                 par('v', 2, 0, 300, 250),     # llega 50 s antes: no pasa de 60 s
                 par('v', 3, 0, 60, 0.5),      # restante 60 s: fuera de la población
                 par('v', 4, 0, 900, 700)]     # restante 900 s: fuera
        self.assertEqual(ep.cifras(pares)['llega_antes_pc'], 50.0)

    def test_llegadas_distintas_y_recuentos_redondeados(self):
        # el mismo paso (viaje, parada) previsto desde tres GPS cuenta como una llegada y tres previsiones
        pares = [par('v', 1, t, 600, 600) for t in (0, 100, 200)] + [par('w', 1, 0, 600, 600)]
        r = ep.cifras(pares)
        self.assertEqual((r['previsiones_aprox'], r['llegadas_aprox']), (4, 2))
        self.assertEqual(ep.redondear_recuento(1_849_000), 2_000_000)
        self.assertEqual(ep.redondear_recuento(1_712_345), 2_000_000)
        self.assertEqual(ep.redondear_recuento(251_000), 300_000)
        self.assertEqual(ep.redondear_recuento(0), 0)

    def test_lee_el_fichero_de_la_exportacion(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'antiguas.csv.gz'
            with gzip.open(ruta, 'wt', encoding='utf-8') as f:
                f.write(','.join(ll.CAMPOS) + '\n')
                f.write(f'v|20261210,{T0},1,P1,5,20261210,{T0 + 130_000},{T0 + 100_000}\n')
            r = ep.cifras(ll.filas(ruta))
        self.assertEqual((r['mediana_abs_s'], r['dentro_1min_pc'], r['dentro_2min_pc']), (30.0, 100.0, 100.0))


def tabla_del_documento():
    """{id: valor} de la tabla «Cifras vigentes» del documento fuente (coma decimal)."""
    return {m[1]: float(m[2].replace(',', '.'))
            for m in re.finditer(r'^\| `(\w+)` \| (-?[\d,]+) \|$', DOC.read_text(encoding='utf-8'), re.M)}


def antelacion_del_documento():
    filas = {}
    for m in re.finditer(r'^\| (\d+)–(\d+) min \| (.+) \|$', DOC.read_text(encoding='utf-8'), re.M):
        valores = [float(v.replace(',', '.')) for v in m[3].split(' | ')]
        filas[(int(m[1]), int(m[2]))] = valores[:4]
    return filas


class JsonPublicoTest(unittest.TestCase):
    def setUp(self):
        self.datos = json.loads(JSON.read_text(encoding='utf-8'))

    def test_campos(self):
        d = self.datos
        self.assertRegex(d['fecha_medicion'], r'^\d{4}-\d{2}-\d{2}$')
        self.assertIs(d['eu_revision_humana_pendiente'], True)
        self.assertEqual(d['fuente']['documento'], 'docs/modelos/experimentos/precision-publica.md')
        self.assertTrue(d['fuente']['url'].endswith('/blob/main/' + d['fuente']['documento']))
        self.assertTrue((RAIZ / d['fuente']['documento']).is_file())
        for clave in ('periodo',):
            self.assertEqual(set(d[clave]), set(LENGUAS))
        for clave in ('definicion', 'metodo', 'contexto'):
            self.assertEqual(set(d['textos'][clave]), set(LENGUAS), clave)
            self.assertTrue(all(d['textos'][clave][lg].strip() for lg in LENGUAS))
        self.assertGreater(d['previsiones_aprox'], d['llegadas_aprox'])
        for c in d['cifras']:
            self.assertIn(c['unidad'], ('s', '%'))
            self.assertIsInstance(c['valor'], (int, float))
            for campo in ('etiqueta', 'definicion'):
                self.assertEqual(set(c[campo]), set(LENGUAS), (c['id'], campo))
                self.assertTrue(all(c[campo][lg].strip() for lg in LENGUAS))

    def test_cifras_coinciden_con_el_documento_fuente(self):
        doc = tabla_del_documento()
        publicas = {c['id']: c['valor'] for c in self.datos['cifras']}
        self.assertEqual(set(publicas) - set(doc), set())
        for clave in ('error_mediano_s', 'error_p90_s', 'dentro_1min_pc', 'dentro_2min_pc', 'llega_antes_pc'):
            self.assertEqual(publicas[clave], doc[clave], clave)
        filas = antelacion_del_documento()
        self.assertEqual(len(filas), len(self.datos['por_antelacion']))
        for f in self.datos['por_antelacion']:
            self.assertEqual([f['error_mediano_s'], f['error_p90_s'], f['dentro_1min_pc'], f['dentro_2min_pc']],
                             filas[(f['desde_min'], f['hasta_min'])])

    def test_recuentos_redondeados_y_sin_fechas_de_dias(self):
        d = self.datos
        for clave in ('previsiones_aprox', 'llegadas_aprox'):
            self.assertEqual(ep.redondear_recuento(d[clave]), d[clave], clave)
            self.assertIn(f'{d[clave]:,}'.replace(',', ' '), DOC.read_text(encoding='utf-8'))
        texto = JSON.read_text(encoding='utf-8').replace(d['fecha_medicion'], '')
        self.assertIsNone(re.search(r'\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}|2026-?12-?\d\d|202612\d\d', texto))


if __name__ == '__main__':
    unittest.main()
