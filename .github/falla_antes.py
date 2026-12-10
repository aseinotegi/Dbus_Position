"""Procedimiento «falla antes del arreglo» para las ramas ``*/prueba-*``.

Ejecuta solo los ficheros ``tests/**/test_*.py`` que la rama cambia respecto a la base (``origin/main``) y
**sale con 0 si esas pruebas fallan** y con 1 si pasan (entonces no demuestran nada), si la rama no cambia
ninguna prueba o si alguna no compila (un SyntaxError no es un fallo que demuestre el error). Deja en
``$GITHUB_STEP_SUMMARY`` qué pruebas fallan y con qué error, para el revisor.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
LINEAS_ERROR = 25


def modulos_cambiados(base):
    salida = subprocess.check_output(
        ['git', 'diff', '--name-only', '--diff-filter=AMR', f'{base}...HEAD', '--', 'tests'], cwd=RAIZ, text=True)
    rutas = [Path(p) for p in salida.splitlines() if p.strip()]
    return sorted('.'.join(p.with_suffix('').parts) for p in rutas if p.suffix == '.py' and p.name.startswith('test_'))


def veredicto(modulos, resultado):
    """(correcto, motivo) según las reglas del procedimiento."""
    if not modulos:
        return False, 'La rama no cambia ningún fichero tests/**/test_*.py: no hay nada que demuestre el fallo.'
    if not resultado.testsRun:
        return False, 'No se ejecutó ninguna prueba.'
    fallos = resultado.failures + resultado.errors
    if any('SyntaxError' in tb for _, tb in fallos):
        return False, 'Alguna prueba no compila (SyntaxError): eso no demuestra el fallo que se quiere arreglar.'
    if not fallos:
        return False, 'Las pruebas nuevas **pasan** sobre main: no demuestran el fallo.'
    return True, f'{len(fallos)} prueba(s) fallan sobre main, como se espera antes del arreglo.'


def resumen(base, modulos, resultado, correcto, motivo):
    lineas = ['## Falla antes del arreglo', '', f'**{"Correcto" if correcto else "Incorrecto"}**: {motivo}', '',
              f'Base: `{base}`. Ficheros de prueba de la rama: '
              + (', '.join(f'`{m}`' for m in modulos) or 'ninguno') + '.', '']
    if resultado is not None:
        lineas.append(f'Ejecutadas: {resultado.testsRun}; fallos: {len(resultado.failures)}; '
                      f'errores: {len(resultado.errors)}.')
        for tipo, lista in (('FALLO', resultado.failures), ('ERROR', resultado.errors)):
            for prueba, tb in lista:
                cola = '\n'.join(tb.rstrip().splitlines()[-LINEAS_ERROR:])
                lineas += ['', f'### {tipo}: `{prueba.id()}`', '', '````', cola, '````']
    return '\n'.join(lineas) + '\n'


def main():
    sys.path.insert(0, str(RAIZ))
    from tests.verificar import comprobar_base
    comprobar_base(os.environ.get('TEST_DATABASE_URL'))
    base = os.environ.get('BASE_FALLA_ANTES', 'origin/main')
    modulos = modulos_cambiados(base)
    resultado = None
    if modulos:
        suite = unittest.defaultTestLoader.loadTestsFromNames(modulos)
        resultado = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    correcto, motivo = veredicto(modulos, resultado)
    texto = resumen(base, modulos, resultado, correcto, motivo)
    print(texto)
    destino = os.environ.get('GITHUB_STEP_SUMMARY')
    if destino:
        with open(destino, 'a', encoding='utf-8') as f:
            f.write(texto)
    return 0 if correcto else 1


if __name__ == '__main__':
    raise SystemExit(main())
