"""Zonas del equipo de agentes (.claude/equipo): cada fichero tiene un dueño y nadie escribe en la zona de otro.

Usuario (9/12/2026): «cada fichero compartido tiene un único agente que escribe en él, para evitar conflictos»
y «si te parece útil, un hook que impida a un agente escribir fuera de su zona».
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / '.claude' / 'equipo' / 'zonas.py'


def _modulo():
    spec = importlib.util.spec_from_file_location('zonas_equipo', SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


zonas = _modulo()
MAPA = zonas.cargar()


class DuenoDeCadaRuta(unittest.TestCase):
    def test_todo_fichero_versionado_tiene_dueno(self):
        ficheros = subprocess.run(['git', 'ls-files'], cwd=RAIZ, capture_output=True, text=True,
                                  check=True).stdout.splitlines()
        self.assertGreater(len(ficheros), 100)
        sin_dueno = [f for f in ficheros if f not in MAPA['compartidos'] and zonas.dueno(f, MAPA) is None]
        self.assertEqual(sin_dueno, [], 'añadir estas rutas a .claude/equipo/zonas.json')

    def test_gana_el_patron_mas_especifico(self):
        casos = {
            'operadores/dbus/backend/prediccion/evaluacion_posicion.py': 'modelos-evaluador',
            'operadores/dbus/backend/prediccion/margen.py': 'modelos-investigador',
            'tests/operadores/dbus/test_frontal.py': 'frontend',
            'tests/operadores/dbus/test_margen.py': 'modelos-investigador',
            'tests/plataforma/test_vigilancia.py': 'operacion',
            'tests/plataforma/test_postgres.py': 'backend',
            'operadores/dbus/frontend/legal/privacidad.html': 'lanzamiento',
            'operadores/dbus/frontend/app.js': 'frontend',
            'operadores/renfe/backend/fuentes.py': 'backend',
            'operadores/renfe/despliegue/compose.yml': 'operacion',
            'docs/modelos/06-evaluacion-e-iteracion.md': 'modelos-evaluador',
            'docs/modelos/05-posicion-en-el-mapa.md': 'modelos-investigador',
            'docs/calidad/README.md': 'revisor',
            'docs/calidad/operacion.md': 'operacion',
            'CHANGELOG.md': 'maestro',
            'AGENTS.md': 'maestro',
        }
        for ruta, esperado in casos.items():
            with self.subTest(ruta=ruta):
                self.assertEqual(zonas.dueno(ruta, MAPA), esperado)

    def test_un_asterisco_no_cruza_carpetas(self):
        self.assertNotEqual(zonas.dueno('operadores/dbus/backend/prediccion/sub/evaluacion_x.py', MAPA),
                            'modelos-evaluador')


def _arbol(raiz, con_mapa=True, git_como_fichero=False):
    """Crea un árbol mínimo: `.git` (carpeta, o fichero como en un worktree) y, si se pide, el mapa de zonas."""
    raiz = Path(raiz)
    (raiz / 'plataforma' / 'api').mkdir(parents=True, exist_ok=True)
    if git_como_fichero:
        (raiz / '.git').write_text('gitdir: /otro/sitio/.git/worktrees/x\n', encoding='utf-8')
    else:
        (raiz / '.git').mkdir(exist_ok=True)
    if con_mapa:
        (raiz / '.claude' / 'equipo').mkdir(parents=True, exist_ok=True)
        (raiz / '.claude' / 'equipo' / 'zonas.json').write_text('{}', encoding='utf-8')
    return raiz


def _llamada(agente, ruta, herramienta='Edit', cwd=None):
    datos = {'tool_name': herramienta, 'tool_input': {'file_path': str(ruta)}}
    if cwd:
        datos['cwd'] = str(cwd)
    if agente:
        datos['agent_type'] = agente
    return datos


class Hook(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = _arbol(Path(self._tmp.name) / 'repo')

    def tearDown(self):
        self._tmp.cleanup()

    def test_bloquea_fuera_de_zona_y_dice_el_dueno(self):
        motivo = zonas.decidir(_llamada('frontend', self.repo / 'plataforma/api/app.py'), MAPA)
        self.assertIn('backend', motivo)

    def test_permite_su_zona_los_compartidos_y_fuera_del_repositorio(self):
        self.assertIsNone(zonas.decidir(_llamada('frontend', self.repo / 'operadores/dbus/frontend/app.js'), MAPA))
        self.assertIsNone(zonas.decidir(_llamada('backend', self.repo / 'tests/verificar.py'), MAPA))
        borrador = Path(self._tmp.name) / 'borradores' / 'nota.txt'
        self.assertIsNone(zonas.decidir(_llamada('frontend', borrador, 'Write'), MAPA))

    def test_worktree_dentro_del_repositorio_es_su_propia_raiz(self):
        # Revisión del PR #88: con `isolation: worktree` en .claude/worktrees/<id>/ todo caía en `.claude/**`
        worktree = _arbol(self.repo / '.claude' / 'worktrees' / 'a1', git_como_fichero=True)
        self.assertIsNone(zonas.decidir(_llamada('backend', worktree / 'plataforma/api/app.py'), MAPA))
        self.assertIn('backend', zonas.decidir(_llamada('frontend', worktree / 'plataforma/api/app.py'), MAPA))
        self.assertIsNotNone(zonas.decidir(_llamada('maestro', worktree / 'plataforma/api/app.py'), MAPA))

    def test_worktree_fuera_del_repositorio_tambien_se_comprueba(self):
        worktree = _arbol(Path(self._tmp.name) / 'fuera' / 'wt', git_como_fichero=True)
        self.assertIsNotNone(zonas.decidir(_llamada('frontend', worktree / 'plataforma/api/app.py'), MAPA))

    def test_otro_repositorio_sin_mapa_no_es_del_equipo(self):
        ajeno = _arbol(Path(self._tmp.name) / 'ajeno', con_mapa=False)
        self.assertIsNone(zonas.decidir(_llamada('frontend', ajeno / 'plataforma/api/app.py'), MAPA))

    def test_escribir_en_git_no_se_permite(self):
        motivo = zonas.decidir(_llamada('backend', self.repo / '.git' / 'hooks' / 'pre-commit', 'Write'), MAPA)
        self.assertIsNotNone(motivo)

    def test_la_sesion_principal_y_la_lectura_no_se_bloquean(self):
        self.assertIsNone(zonas.decidir(_llamada(None, self.repo / 'plataforma/api/app.py'), MAPA))
        self.assertIsNone(zonas.decidir(_llamada('frontend', self.repo / 'plataforma/api/app.py', 'Read'), MAPA))

    def test_ruta_relativa_se_resuelve_desde_cwd(self):
        datos = _llamada('revisor', 'plataforma/api/app.py', 'Write', cwd=self.repo)
        self.assertIsNotNone(zonas.decidir(datos, MAPA))

    def test_el_proceso_devuelve_2_al_bloquear(self):
        resultado = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(
            _llamada('lanzamiento', RAIZ / 'operadores/dbus/frontend/app.js', 'Write')),
            capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 2)
        self.assertIn('frontend', resultado.stderr)

    def test_entrada_ilegible_no_bloquea(self):
        resultado = subprocess.run([sys.executable, str(SCRIPT)], input='no es json', capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 0)

    def test_si_el_control_falla_bloquea_a_los_agentes_y_no_a_la_sesion_principal(self):
        rota = {'tool_name': 'Write', 'agent_type': 'frontend', 'tool_input': {'file_path': 7}}
        resultado = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(rota), capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 2)
        del rota['agent_type']
        resultado = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(rota), capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 0)


class ComprobarDiff(unittest.TestCase):
    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=self.repo, check=True,
                       capture_output=True)

    def setUp(self):
        # Un repositorio propio: sin heredar GIT_DIR/GIT_WORK_TREE (pruebas.sh los pone al correr en un worktree)
        limpio = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        entorno = mock.patch.dict(os.environ, limpio, clear=True)
        entorno.start()
        self.addCleanup(entorno.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.git('init', '-q', '-b', 'main')
        (self.repo / 'plataforma' / 'api').mkdir(parents=True)
        (self.repo / 'plataforma' / 'api' / 'app.py').write_text('x = 1\n' * 20, encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'base')
        self.git('switch', '-q', '-c', 'frontend/tema')

    def tearDown(self):
        self._tmp.cleanup()

    def test_un_renombrado_cuenta_por_el_origen(self):
        # Revisión del PR #88: con --name-only, mover un fichero de backend a la zona de frontend pasaba
        (self.repo / 'operadores' / 'dbus' / 'frontend').mkdir(parents=True)
        self.git('mv', 'plataforma/api/app.py', 'operadores/dbus/frontend/app movido.py')
        self.git('commit', '-q', '-m', 'mover')
        ficheros = zonas.ficheros_del_diff('main', cwd=self.repo)
        self.assertIn('plataforma/api/app.py', ficheros)
        self.assertIn('operadores/dbus/frontend/app movido.py', ficheros)
        self.assertEqual(zonas.fuera_de_zona('frontend', ficheros, MAPA), ['plataforma/api/app.py'])


if __name__ == '__main__':
    unittest.main()
