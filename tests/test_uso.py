"""Control de los límites de uso del equipo (.claude/equipo/uso.py).

Director (9/12/2026): «cuando quede poco, que ordene parar a los agentes y esperemos con una tarea cron hasta que
reinicien y continúen con la tarea».
"""

import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / '.claude' / 'equipo' / 'uso.py'

# Evento real de Claude Code 2.1.340 (9/12/2026), recortado
EVENTO = {'type': 'rate_limit_event', 'rate_limit_info': {
    'status': 'allowed_warning', 'resetsAt': 1797008400, 'rateLimitType': 'seven_day', 'utilization': 0.9,
    'unifiedWindows': {'five_hour': {'utilization': 0.49, 'resetsAt': 1796854200, 'status': 'allowed'},
                       'seven_day': {'utilization': 0.9, 'resetsAt': 1797008400, 'status': 'allowed_warning'}}}}


def _modulo(directorio):
    with mock.patch.dict(os.environ, {'EQUIPO_USO_DIR': directorio, 'EQUIPO_REPO': directorio,
                                      'EQUIPO_CLAUDE': '/no/existe/claude'}):
        spec = importlib.util.spec_from_file_location('uso_equipo', SCRIPT)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
    return modulo


def _ventanas(cinco, siete, ahora=1_000_000):
    return {'five_hour': {'utilizacion': cinco, 'reinicio': ahora + 3600},
            'seven_day': {'utilizacion': siete, 'reinicio': ahora + 86400}}


class TestUso(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.uso = _modulo(self.dir)
        self.crontab = ''

        def leer():
            return self.crontab

        def poner(texto):
            self.crontab = texto

        parches = [mock.patch.object(self.uso, '_crontab_actual', leer),
                   mock.patch.object(self.uso, '_poner_crontab', poner)]
        for p in parches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_extrae_las_dos_ventanas_del_stream_json(self):
        lineas = ['{"type":"system","subtype":"init"}', 'texto suelto', json.dumps(EVENTO),
                  '{"type":"result"}']
        ventanas = self.uso.extraer_ventanas(lineas)
        self.assertEqual(ventanas, {'five_hour': {'utilizacion': 0.49, 'reinicio': 1796854200},
                                    'seven_day': {'utilizacion': 0.9, 'reinicio': 1797008400}})

    def test_sin_evento_no_inventa_margen(self):
        self.assertIsNone(self.uso.extraer_ventanas(['{"type":"result"}', '{roto']))
        self.assertEqual(self.uso.decidir(None), ('desconocido', None))

    def test_solo_la_ventana_dominante(self):
        info = {'type': 'rate_limit_event', 'rate_limit_info': {
            'rateLimitType': 'five_hour', 'utilization': 0.95, 'resetsAt': 123}}
        self.assertEqual(self.uso.extraer_ventanas([json.dumps(info)]),
                         {'five_hour': {'utilizacion': 0.95, 'reinicio': 123}})

    def test_niveles_por_ventana(self):
        d = self.uso.decidir
        self.assertEqual(d(_ventanas(0.49, 0.50)), ('normal', None))
        self.assertEqual(d(_ventanas(0.49, 0.89)), ('normal', None))
        self.assertEqual(d(_ventanas(0.49, 0.91)), ('ahorro', 'seven_day'))
        self.assertEqual(d(_ventanas(0.95, 0.10)), ('ahorro', 'five_hour'))
        self.assertEqual(d(_ventanas(0.97, 0.97)), ('ahorro', 'seven_day'))
        self.assertEqual(d(_ventanas(0.98, 0.10)), ('pausa', 'five_hour'))
        self.assertEqual(d(_ventanas(0.10, 0.99)), ('pausa', 'seven_day'))
        # Las dos en pausa: manda la que se reinicia más tarde
        self.assertEqual(d(_ventanas(0.99, 0.98)), ('pausa', 'seven_day'))

    def test_reanuda_tras_el_reinicio_mas_tardio_en_pausa(self):
        ahora = 1_000_000
        v = _ventanas(0.99, 0.50, ahora)
        self.assertEqual(self.uso.instante_reanudar(v, ahora), ahora + 3600 + 300)
        v = _ventanas(0.99, 0.98, ahora)
        self.assertEqual(self.uso.instante_reanudar(v, ahora), ahora + 86400 + 300)
        # Reinicio ya pasado o desconocido: se vuelve a mirar en 1 h
        self.assertEqual(self.uso.instante_reanudar({}, ahora), ahora + 3600)

    def test_pausar_programa_una_sola_linea_de_cron_y_conserva_las_ajenas(self):
        self.crontab = '0 3 * * * /usr/bin/otra-tarea\n'
        ahora = 1_000_000
        self.uso.pausar('terminar PR #100', _ventanas(0.99, 0.5, ahora), ahora)
        self.uso.pausar('terminar PR #100', _ventanas(0.99, 0.5, ahora), ahora)
        lineas = self.crontab.splitlines()
        self.assertIn('0 3 * * * /usr/bin/otra-tarea', lineas)
        propias = [l for l in lineas if self.uso.MARCA_CRON in l]
        self.assertEqual(len(propias), 1)
        self.assertIn('uso.py reanudar', propias[0])
        pausa = json.loads((Path(self.dir) / 'pausa.json').read_text())
        self.assertTrue(pausa['activa'])
        self.assertEqual(pausa['tarea'], 'terminar PR #100')

    def test_el_hook_bloquea_agentes_solo_con_pausa(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(self.uso.hook('{}'), 0)
            self.uso.pausar('x', _ventanas(0.99, 0.5), 1_000_000)
            with mock.patch.object(self.uso.time, 'time', return_value=1_000_000):
                self.assertEqual(self.uso.hook('{}'), 2)
        self.assertIn('límite de uso', err.getvalue())

    def test_el_hook_no_bloquea_por_un_estado_ilegible(self):
        (Path(self.dir) / 'pausa.json').write_text('{roto')
        with redirect_stderr(io.StringIO()), mock.patch('sys.stdin', io.StringIO('{}')):
            self.assertEqual(self.uso.main(['hook']), 0)

    def test_una_pausa_vencida_no_bloquea_para_siempre(self):
        # Si cron no llegó a reanudar (equipo apagado, cron parado), el control falla en abierto
        ahora = 1_000_000
        self.uso.pausar('x', _ventanas(0.99, 0.5, ahora), ahora)
        reanudar = self.uso.pausa_activa()['reanudar']
        err = io.StringIO()
        with redirect_stderr(err):
            with mock.patch.object(self.uso.time, 'time', return_value=reanudar + 60):
                self.assertEqual(self.uso.hook('{}'), 2)
            with mock.patch.object(self.uso.time, 'time', return_value=reanudar + 16 * 60):
                self.assertEqual(self.uso.hook('{}'), 0)
        self.assertIn('vencida', err.getvalue())

    def test_reanudar_sin_margen_reprograma_y_no_lanza_al_maestro(self):
        ahora = 1_000_000
        self.uso.pausar('seguir', _ventanas(0.99, 0.5, ahora), ahora)
        nuevo = {'medido': ahora, 'ventanas': _ventanas(0.985, 0.5, ahora + 7200)}
        with mock.patch.object(self.uso, 'medir', return_value=nuevo), \
                mock.patch.object(self.uso.subprocess, 'Popen') as popen, redirect_stdout(io.StringIO()):
            self.uso.reanudar(ahora + 3900)
        popen.assert_not_called()
        self.assertIsNotNone(self.uso.pausa_activa())
        self.assertEqual(sum(self.uso.MARCA_CRON in l for l in self.crontab.splitlines()), 1)

    def test_reanudar_sin_medida_no_presume_margen(self):
        ahora = 1_000_000
        self.uso.pausar('seguir', _ventanas(0.99, 0.5, ahora), ahora)
        with mock.patch.object(self.uso, 'medir', return_value=None), \
                mock.patch.object(self.uso.subprocess, 'Popen') as popen, redirect_stdout(io.StringIO()):
            self.uso.reanudar(ahora + 3900)
        popen.assert_not_called()
        self.assertIsNotNone(self.uso.pausa_activa())

    def test_reanudar_con_margen_quita_pausa_y_cron_y_relanza_al_maestro_con_la_tarea(self):
        ahora = 1_000_000
        self.crontab = '0 3 * * * /usr/bin/otra-tarea\n'
        self.uso.pausar('terminar PR #100', _ventanas(0.99, 0.5, ahora), ahora)
        nuevo = {'medido': ahora, 'ventanas': _ventanas(0.02, 0.5, ahora)}
        with mock.patch.object(self.uso, 'medir', return_value=nuevo), \
                mock.patch.object(self.uso.subprocess, 'Popen') as popen, redirect_stdout(io.StringIO()):
            self.uso.reanudar(ahora + 3900)
        self.assertIsNone(self.uso.pausa_activa())
        self.assertEqual(self.crontab, '0 3 * * * /usr/bin/otra-tarea\n')
        orden = popen.call_args.args[0]
        self.assertIn('--agent', orden)
        self.assertEqual(orden[orden.index('--agent') + 1], 'maestro')
        self.assertIn('terminar PR #100', orden[2])

    def test_dos_reanudaciones_a_la_vez_no_lanzan_dos_maestros(self):
        import fcntl
        ahora = 1_000_000
        self.uso.pausar('seguir', _ventanas(0.99, 0.5, ahora), ahora)
        with open(Path(self.dir) / 'reanudar.lock', 'a') as otro:
            fcntl.flock(otro, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with mock.patch.object(self.uso, 'medir') as medir, \
                    mock.patch.object(self.uso.subprocess, 'Popen') as popen, redirect_stdout(io.StringIO()):
                self.uso.reanudar(ahora + 3900)
        medir.assert_not_called()
        popen.assert_not_called()
        self.assertIsNotNone(self.uso.pausa_activa())


if __name__ == '__main__':
    unittest.main()
