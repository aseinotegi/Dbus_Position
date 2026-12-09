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


class Hook(unittest.TestCase):
    def llamada(self, agente, ruta, herramienta='Edit'):
        datos = {'tool_name': herramienta, 'tool_input': {'file_path': str(RAIZ / ruta)}, 'cwd': str(RAIZ)}
        if agente:
            datos['agent_type'] = agente
        return datos

    def test_bloquea_fuera_de_zona_y_dice_el_dueno(self):
        motivo = zonas.decidir(self.llamada('frontend', 'plataforma/api/app.py'), MAPA, RAIZ)
        self.assertIn('backend', motivo)

    def test_permite_su_zona_los_compartidos_y_fuera_del_repositorio(self):
        self.assertIsNone(zonas.decidir(self.llamada('frontend', 'operadores/dbus/frontend/app.js'), MAPA, RAIZ))
        self.assertIsNone(zonas.decidir(self.llamada('backend', 'tests/verificar.py'), MAPA, RAIZ))
        fuera = {'tool_name': 'Write', 'agent_type': 'frontend',
                 'tool_input': {'file_path': os.path.join(tempfile.gettempdir(), 'borrador.txt')}}
        self.assertIsNone(zonas.decidir(fuera, MAPA, RAIZ))

    def test_la_sesion_principal_y_la_lectura_no_se_bloquean(self):
        self.assertIsNone(zonas.decidir(self.llamada(None, 'plataforma/api/app.py'), MAPA, RAIZ))
        self.assertIsNone(zonas.decidir(self.llamada('frontend', 'plataforma/api/app.py', 'Read'), MAPA, RAIZ))

    def test_ruta_relativa_se_resuelve_desde_cwd(self):
        datos = {'tool_name': 'Write', 'agent_type': 'revisor', 'cwd': str(RAIZ),
                 'tool_input': {'file_path': 'plataforma/api/app.py'}}
        self.assertIsNotNone(zonas.decidir(datos, MAPA, RAIZ))

    def test_el_proceso_devuelve_2_al_bloquear(self):
        resultado = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(
            self.llamada('lanzamiento', 'operadores/dbus/frontend/app.js', 'Write')),
            capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 2)
        self.assertIn('frontend', resultado.stderr)

    def test_entrada_ilegible_no_bloquea(self):
        resultado = subprocess.run([sys.executable, str(SCRIPT)], input='no es json', capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 0)


if __name__ == '__main__':
    unittest.main()
