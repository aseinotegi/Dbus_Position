"""Una red guardada de versión anterior se rehace en segundo plano (#210).

Subir ``red.VERSION`` (3 → 4 en #210) deja en disco redes de mañana y de los días +2…+7 al día con el GTFS pero de
la versión anterior. Antes solo se rehacían si faltaban o eran más antiguas que el GTFS: la ficha de línea de otro
día (búhos) daba 503 sin fin y desde las 20:00 se perdían los búhos de madrugada (la red de mañana no se usaba).
La versión se lee de la cabecera del fichero, sin cargar la red entera en cada vuelta.
"""

import gzip
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from plataforma.planificador import horarios as horarios_mod
from plataforma.planificador import servicio as servicio_mod
from plataforma.planificador.servicio import Servicio
from plataforma.red_multimodal import red as red_mod
from tests.plataforma import test_reloj_fijo as reloj_fijo
from tests.plataforma.test_lugares_fecha import red_del_dia

ANTERIOR = red_mod.VERSION - 1


def red_version(dia, version):
    """Red de ``dia`` como la deja ``construir``: ``version`` es la primera clave."""
    return {'version': version, **red_del_dia(dia.isoformat())}


class TestRedDeVersionAnterior(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name)
        self.s = Servicio(carpeta_gtfs=raiz / 'gtfs', carpeta_red=raiz / 'red', tiempo_real=False)
        self.hoy = reloj_fijo.fijar(self, reloj_fijo.UTC_2330, (servicio_mod,))
        self.manana = self.hoy + timedelta(days=1)
        self.tercero = self.hoy + timedelta(days=3)
        # GTFS más antiguo que todas las redes: solo la versión puede hacerlas «viejas»
        p = mock.patch.object(self.s, 'gtfs_mas_reciente', return_value=({'x': 1}, 0))
        p.start()
        self.addCleanup(p.stop)
        self.construir = mock.patch.object(red_mod, 'construir',
                                           side_effect=lambda feeds, dia, avisar=None: red_version(dia, red_mod.VERSION))
        self.construido = self.construir.start()
        self.addCleanup(self.construir.stop)
        red_mod.guardar(red_version(self.hoy, red_mod.VERSION), self.s.ruta(self.hoy))
        for dia in (self.manana, self.tercero):
            red_mod.guardar(red_version(dia, ANTERIOR), self.s.ruta(dia))

    def version(self, dia):
        return red_mod.cargar(self.s.ruta(dia))['version']

    def test_revisar_redes_rehace_la_de_manana_y_los_buhos_de_madrugada_vuelven(self):
        self.assertIsNone(self.s._red_manana_lista())              # versión anterior: no se usa
        self.s.revisar_redes()
        self.assertEqual(self.version(self.manana), red_mod.VERSION)
        self.assertEqual(self.version(self.hoy), red_mod.VERSION)
        self.assertIsNotNone(self.s._red_manana_lista())
        self.assertEqual([c.args[1] for c in self.construido.call_args_list], [self.manana])   # hoy ya estaba al día

    def test_revisar_horarios_rehace_la_de_un_dia_posterior_y_su_ficha_se_sirve(self):
        # Horario y resumen de +3 ya preparados y al día: antes eso bastaba para no mirar la red
        horarios_mod.guardar({'lineas': {}}, self.s.ruta_horario(self.tercero))
        horarios_mod.guardar({'version': horarios_mod.VERSION, 'fecha': self.tercero.isoformat(), 'salidas': {}},
                             self.s.ruta_resumen(self.tercero))
        with self.assertRaises(servicio_mod.FichaEnPreparacion):
            self.s._ficha_de_dia('bus', '1', self.tercero)
        self.assertTrue(self.s.asegurar_horario(self.tercero))
        self.assertEqual(self.version(self.tercero), red_mod.VERSION)
        ficha = self.s._ficha_de_dia('bus', '1', self.tercero)
        self.assertEqual(ficha['fecha'], self.tercero.isoformat())
        self.assertFalse(self.s.asegurar_horario(self.tercero))      # ya al día: no se rehace en cada vuelta

    def test_comprobar_la_version_no_carga_la_red_entera(self):
        red_mod.guardar(red_version(self.manana, red_mod.VERSION), self.s.ruta(self.manana))
        with mock.patch.object(red_mod, 'cargar', wraps=red_mod.cargar) as cargar, \
                mock.patch.object(red_mod.json, 'load', wraps=red_mod.json.load) as load:
            self.s.revisar_redes()
        cargar.assert_not_called()
        load.assert_not_called()
        self.construido.assert_not_called()

    def test_una_red_de_version_posterior_no_se_rehace(self):
        """Tras revertir el código, las redes que dejó la versión nueva siguen valiendo (``version`` mayor)."""
        red_mod.guardar(red_version(self.manana, red_mod.VERSION + 1), self.s.ruta(self.manana))
        self.assertFalse(self.s.asegurar_red(self.manana))
        self.assertEqual(self.version(self.manana), red_mod.VERSION + 1)

    def test_una_red_rota_no_se_pisa_en_segundo_plano(self):
        """Un gzip ilegible se aparta a cuarentena al cargarlo (``_apartar_si_roto``); comprobar la versión no lo
        sobrescribe. (Una red con solo la cola cortada y cabecera de versión anterior sí se rehace encima.)"""
        self.s.ruta(self.manana).write_bytes(b'no es gzip')
        self.assertFalse(self.s.asegurar_red(self.manana))
        self.assertEqual(self.s.ruta(self.manana).read_bytes(), b'no es gzip')


class TestVersionGuardada(unittest.TestCase):
    def test_cabecera_al_final_sin_clave_y_rota(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'red.json.gz'
            red_mod.guardar({'version': 12, 'fecha': 'x'}, ruta)
            self.assertEqual(red_mod.version_guardada(ruta), 12)
            red_mod.guardar({'fecha': 'x', 'version': 3}, ruta)        # escrita a mano: se lee entera
            self.assertEqual(red_mod.version_guardada(ruta), 3)
            red_mod.guardar({'fecha': 'x'}, ruta)
            self.assertEqual(red_mod.version_guardada(ruta), 1)
            with gzip.open(ruta, 'wb') as f:
                f.write(b'{"version":4,"fecha"')                      # cortada: la cabecera basta
            self.assertEqual(red_mod.version_guardada(ruta), 4)
            ruta.write_bytes(b'\x1f\x8b roto')
            self.assertIsNone(red_mod.version_guardada(ruta))


if __name__ == '__main__':
    unittest.main()
