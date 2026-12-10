"""Procedimiento «falla antes del arreglo» para las ramas ``*/prueba-*``.

La rama solo puede añadir o cambiar ``tests/**/test_*.py`` sobre ``origin/main`` (base de fusión = origin/main).
Se ejecutan solo los métodos ``test_*`` nuevos o cambiados (comparando el AST con main) y **sale con 0 solo si
cada uno de ellos falla** por una aserción, o por un ``ImportError``/``AttributeError`` de un nombre de
``plataforma``/``operadores`` que aún no existe. Cualquier otra cosa da 1 (rojo): que alguna pase, un error de
entorno, de base o una errata, omisiones, ``expectedFailure`` o ``unexpectedSuccess``, otros ficheros cambiados,
borrados o una base antigua. El detalle, prueba a prueba, queda en ``$GITHUB_STEP_SUMMARY`` para el revisor.
"""

import ast
import importlib
import os
import subprocess
import sys
import traceback
import types
import unittest
from pathlib import PurePosixPath

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'origin/main'
PAQUETES = ('plataforma', 'operadores')
LINEAS_ERROR = 25
# Estados de cada prueba nueva o cambiada; solo los dos primeros demuestran el fallo
DEMUESTRAN = {'falla', 'falta-en-main'}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=RAIZ, text=True)


def es_fichero_de_prueba(ruta):
    p = PurePosixPath(ruta)
    return p.parts[:1] == ('tests',) and p.name.startswith('test_') and p.suffix == '.py'


def comprobar_ficheros(name_status):
    """De la salida de ``git diff --name-status``: (ficheros de prueba, problemas)."""
    ficheros, problemas = [], []
    for linea in name_status.splitlines():
        if not linea.strip():
            continue
        estado, *rutas = linea.split('\t')
        ruta = rutas[-1]
        if estado[0] not in 'AM':
            problemas.append(f'`{" → ".join(rutas)}`: estado {estado} (solo se admite añadir o cambiar pruebas)')
        elif not es_fichero_de_prueba(ruta):
            problemas.append(f'`{ruta}`: la rama solo puede cambiar tests/**/test_*.py')
        else:
            ficheros.append(ruta)
    return ficheros, problemas


def metodos_de_prueba(fuente):
    """{'Clase.test_x': volcado del AST} de las clases de nivel de módulo."""
    metodos = {}
    for clase in ast.parse(fuente).body:
        if isinstance(clase, ast.ClassDef):
            for f in clase.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith('test'):
                    metodos[f'{clase.name}.{f.name}'] = ast.dump(f)
    return metodos


def pruebas_cambiadas(fuente_main, fuente_rama):
    antes = metodos_de_prueba(fuente_main) if fuente_main is not None else {}
    return sorted(n for n, volcado in metodos_de_prueba(fuente_rama).items() if antes.get(n) != volcado)


def _de_paquete(nombre):
    return bool(nombre) and nombre.split('.')[0] in PAQUETES


def error_permitido(exc):
    """ImportError/AttributeError de un nombre de plataforma/operadores que no existe (lo que el arreglo añadirá)."""
    if isinstance(exc, ImportError):
        return _de_paquete(exc.name)
    if isinstance(exc, AttributeError):
        obj = getattr(exc, 'obj', None)
        if isinstance(obj, types.ModuleType):
            return _de_paquete(obj.__name__)
        if isinstance(obj, type):
            return _de_paquete(obj.__module__)
    return False


def estado_de_error(exc):
    return ('falta-en-main' if error_permitido(exc) else 'error'), type(exc).__name__


class Resultado(unittest.TestResult):
    """Registra cada prueba por id: lista de (estado, tipo de excepción, traza)."""

    def __init__(self):
        super().__init__()
        self.por_prueba = {}

    def _anotar(self, test, estado, tipo='', err=None):
        traza = ''.join(traceback.format_exception(*err)) if err else ''
        self.por_prueba.setdefault(test.id(), []).append((estado, tipo, traza))

    def addSuccess(self, test):
        self._anotar(test, 'pasa')

    def addFailure(self, test, err):
        self._anotar(test, 'falla', err[0].__name__, err)

    def addError(self, test, err):
        self._anotar(test, *estado_de_error(err[1]), err)

    def addSubTest(self, test, subtest, err):
        if err is None:
            return
        if issubclass(err[0], test.failureException):
            self._anotar(test, 'falla', err[0].__name__, err)
        else:
            self._anotar(test, *estado_de_error(err[1]), err)

    def addSkip(self, test, reason):
        self._anotar(test, 'omitida', reason)

    def addExpectedFailure(self, test, err):
        self._anotar(test, 'fallo-esperado', err[0].__name__, err)

    def addUnexpectedSuccess(self, test):
        self._anotar(test, 'exito-inesperado')


def veredicto(problemas, objetivos, por_prueba):
    """(correcto, motivos). ``por_prueba``: id → [(estado, tipo, traza)], incluidos fixtures de clase o módulo."""
    if problemas:
        return False, list(problemas)
    motivos = []
    if not objetivos:
        motivos.append('La rama no añade ni cambia ningún método test_*: no hay nada que demuestre el fallo.')
    for prueba in objetivos:
        estados = {e for e, _, _ in por_prueba.get(prueba, [])}
        if not estados:
            motivos.append(f'`{prueba}`: no se ejecutó.')
        elif not estados <= DEMUESTRAN:
            motivos.append(f'`{prueba}`: {", ".join(sorted(estados - DEMUESTRAN))} (debe fallar por una aserción).')
    for prueba, entradas in por_prueba.items():
        if prueba not in objetivos and any(e != 'pasa' for e, _, _ in entradas):
            motivos.append(f'`{prueba}`: {", ".join(sorted({e for e, _, _ in entradas}))} fuera de las pruebas nuevas.')
    return not motivos, motivos


def ejecutar(objetivos_por_modulo):
    resultado = Resultado()
    for modulo, metodos in objetivos_por_modulo.items():
        try:
            importlib.import_module(modulo)
        except Exception as exc:  # noqa: BLE001 - el error de importación es el resultado que se informa
            err = (type(exc), exc, exc.__traceback__)
            for m in metodos:
                resultado.por_prueba[f'{modulo}.{m}'] = [(*estado_de_error(exc), ''.join(traceback.format_exception(*err)))]
            continue
        unittest.defaultTestLoader.loadTestsFromNames([f'{modulo}.{m}' for m in metodos]).run(resultado)
    return resultado.por_prueba


def resumen(motivos, correcto, objetivos, por_prueba, base):
    lineas = ['## Falla antes del arreglo', '', f'**{"Correcto" if correcto else "Incorrecto"}** (base `{base}`).', '']
    lineas += [f'- {m}' for m in motivos]
    lineas += ['', '| Prueba nueva o cambiada | Resultado |', '| --- | --- |']
    for prueba in objetivos:
        entradas = por_prueba.get(prueba, [])
        texto = '; '.join(f'{e} ({t})' if t else e for e, t, _ in entradas) or 'no ejecutada'
        lineas.append(f'| `{prueba}` | {texto} |')
    for prueba, entradas in por_prueba.items():
        for estado, tipo, traza in entradas:
            if traza:
                cola = '\n'.join(traza.rstrip().splitlines()[-LINEAS_ERROR:])
                lineas += ['', f'### {estado} ({tipo}): `{prueba}`', '', '````', cola, '````']
    return '\n'.join(lineas) + '\n'


def main():
    sys.path.insert(0, RAIZ)
    from tests.verificar import comprobar_base
    comprobar_base(os.environ.get('TEST_DATABASE_URL'))
    problemas, objetivos_por_modulo = [], {}
    if git('merge-base', BASE, 'HEAD').strip() != git('rev-parse', BASE).strip():
        problemas.append(f'La rama no sale del {BASE} actual: haz rebase sobre {BASE} y vuelve a subirla.')
    else:
        ficheros, problemas = comprobar_ficheros(git('diff', '--name-status', f'{BASE}...HEAD'))
        for ruta in ficheros:
            try:
                fuente_main = git('show', f'{BASE}:{ruta}')
            except subprocess.CalledProcessError:
                fuente_main = None
            try:
                metodos = pruebas_cambiadas(fuente_main, open(os.path.join(RAIZ, ruta), encoding='utf-8').read())
            except SyntaxError as exc:
                problemas.append(f'`{ruta}`: no compila ({exc.msg}, línea {exc.lineno}).')
                continue
            if metodos:
                objetivos_por_modulo['.'.join(PurePosixPath(ruta).with_suffix('').parts)] = metodos
    objetivos = [f'{mod}.{m}' for mod, metodos in objetivos_por_modulo.items() for m in metodos]
    por_prueba = ejecutar(objetivos_por_modulo) if not problemas else {}
    correcto, motivos = veredicto(problemas, objetivos, por_prueba)
    texto = resumen(motivos, correcto, objetivos, por_prueba, BASE)
    print(texto)
    destino = os.environ.get('GITHUB_STEP_SUMMARY')
    if destino:
        with open(destino, 'a', encoding='utf-8') as f:
            f.write(texto)
    return 0 if correcto else 1


if __name__ == '__main__':
    raise SystemExit(main())
