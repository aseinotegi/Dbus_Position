"""Zonas del equipo: qué agente es dueño de cada ruta del repositorio.

Tres usos:
  python .claude/equipo/zonas.py                     hook PreToolUse: lee la llamada por stdin y bloquea
                                                     (código 2) un Edit/Write de un agente fuera de su zona
  python .claude/equipo/zonas.py dueno RUTA...       dice el dueño de cada ruta
  python .claude/equipo/zonas.py comprobar AGENTE [BASE]
                                                     lista los ficheros del diff BASE...HEAD del árbol actual
                                                     (por defecto origin/main, renombrados por los dos lados) que
                                                     no son de AGENTE; código 1 si hay alguno

El mapa está en zonas.json. Gana el patrón más específico: el que tenga más caracteres fijos. La ruta se mide desde
el árbol que la contiene (el repositorio o el worktree del agente), no desde donde está este script.
El hook no cubre lo que se escribe con Bash; por eso el revisor comprueba siempre el diff con `comprobar`.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
HERRAMIENTAS_DE_ESCRITURA = {'Edit', 'Write', 'MultiEdit', 'NotebookEdit'}


def cargar(ruta=AQUI / 'zonas.json'):
    with open(ruta, encoding='utf-8') as fichero:
        return json.load(fichero)


def _regex(patron):
    partes = re.split(r'(\*\*/?|\*)', patron)
    salida = []
    for parte in partes:
        if parte in ('**', '**/'):
            salida.append('.*')
        elif parte == '*':
            salida.append('[^/]*')
        else:
            salida.append(re.escape(parte))
    return re.compile(''.join(salida) + r'\Z')


def dueno(ruta, mapa):
    """Agente dueño de una ruta relativa con «/», o None si nadie la tiene."""
    mejor, peso = None, -1
    for agente, patrones in mapa['zonas'].items():
        for patron in patrones:
            if _regex(patron).match(ruta):
                fijos = len(patron.replace('*', ''))
                if fijos > peso:
                    mejor, peso = agente, fijos
    return mejor


def puede_escribir(agente, ruta, mapa):
    return ruta in mapa.get('compartidos', []) or dueno(ruta, mapa) == agente


def raiz_de(ruta):
    """Raíz del árbol de trabajo del equipo que contiene la ruta (repositorio o worktree), o None.

    Sube desde la ruta hasta la primera carpeta con `.git` (carpeta en el repositorio, fichero en un worktree).
    Solo cuenta si ese árbol tiene el mapa de zonas: un worktree dentro de `.claude/worktrees/` es su propia raíz.
    """
    actual = os.path.dirname(os.path.abspath(ruta))
    while True:
        if os.path.exists(os.path.join(actual, '.git')):
            return actual if os.path.isfile(os.path.join(actual, '.claude', 'equipo', 'zonas.json')) else None
        padre = os.path.dirname(actual)
        if padre == actual:
            return None
        actual = padre


def relativa(ruta, raiz):
    """Ruta relativa a la raíz con «/», o None si está fuera."""
    absoluta = os.path.normcase(os.path.abspath(ruta))
    base = os.path.normcase(os.path.abspath(raiz))
    if absoluta != base and not absoluta.startswith(base + os.sep):
        return None
    return os.path.relpath(os.path.abspath(ruta), os.path.abspath(raiz)).replace(os.sep, '/')


def decidir(llamada, mapa):
    """Motivo del bloqueo, o None si la llamada puede seguir."""
    agente = llamada.get('agent_type')
    if not agente or agente not in mapa['zonas'] or llamada.get('tool_name') not in HERRAMIENTAS_DE_ESCRITURA:
        return None
    entrada = llamada.get('tool_input') or {}
    ruta = entrada.get('file_path') or entrada.get('notebook_path')
    if not ruta:
        return None
    if not os.path.isabs(ruta):
        ruta = os.path.join(llamada.get('cwd') or os.getcwd(), ruta)
    raiz = raiz_de(ruta)
    if raiz is None:
        return None  # fuera de cualquier árbol del proyecto (borradores): no es zona de nadie
    rel = relativa(ruta, raiz)
    if puede_escribir(agente, rel, mapa):
        return None
    propietario = dueno(rel, mapa) or 'nadie (falta en .claude/equipo/zonas.json)'
    return (f'{rel} es de {propietario}, no de {agente}. No lo escribas: pide el cambio al maestro '
            f'en tu resumen para que lo encargue a su dueño.')


def ficheros_del_diff(base, cwd=None):
    """Ficheros tocados entre BASE y HEAD, con los renombrados como origen y destino."""
    salida = subprocess.run(['git', 'diff', '--name-only', '--no-renames', '-z', f'{base}...HEAD'], cwd=cwd,
                            capture_output=True, text=True, check=True).stdout
    return [f for f in salida.split('\0') if f]


def fuera_de_zona(agente, ficheros, mapa):
    return [f for f in ficheros if not puede_escribir(agente, f, mapa)]


def _hook():
    try:
        llamada = json.load(sys.stdin)
    except ValueError:
        return 0  # sin llamada legible no se bloquea a ciegas
    try:
        motivo = decidir(llamada, cargar())
    except Exception as error:  # un fallo del control no puede dejar escribir a un agente sin comprobar
        if not llamada.get('agent_type'):
            return 0
        motivo = f'No se pudo comprobar la zona ({error!r}); avisa al maestro.'
    if motivo:
        print(motivo, file=sys.stderr)
        return 2
    return 0


def main(argv):
    if not argv:
        return _hook()
    mapa = cargar()
    if argv[0] == 'dueno':
        for ruta in argv[1:]:
            print(f'{ruta}\t{dueno(ruta, mapa) or "SIN DUEÑO"}')
        return 0
    if argv[0] == 'comprobar' and len(argv) in (2, 3):
        agente, base = argv[1], argv[2] if len(argv) == 3 else 'origin/main'
        if agente not in mapa['zonas']:
            print(f'Agente desconocido: {agente}', file=sys.stderr)
            return 2
        malos = fuera_de_zona(agente, ficheros_del_diff(base), mapa)
        for f in malos:
            print(f'{f}\t{dueno(f, mapa) or "SIN DUEÑO"}')
        return 1 if malos else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
