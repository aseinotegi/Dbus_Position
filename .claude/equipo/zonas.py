"""Zonas del equipo: qué agente es dueño de cada ruta del repositorio.

Tres usos:
  python .claude/equipo/zonas.py                     hook PreToolUse: lee la llamada por stdin y bloquea
                                                     (código 2) un Edit/Write de un agente fuera de su zona
  python .claude/equipo/zonas.py dueno RUTA...       dice el dueño de cada ruta
  python .claude/equipo/zonas.py comprobar AGENTE [BASE]
                                                     lista los ficheros del diff BASE...HEAD (por defecto
                                                     origin/main) que no son de AGENTE; código 1 si hay alguno

El mapa está en zonas.json. Gana el patrón más específico: el que tenga más caracteres fijos.
El hook no cubre lo que se escribe con Bash; por eso el revisor comprueba siempre el diff con `comprobar`.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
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


def relativa(ruta, raiz=RAIZ):
    """Ruta relativa al repositorio con «/», o None si está fuera."""
    absoluta = os.path.normcase(os.path.abspath(ruta))
    base = os.path.normcase(os.path.abspath(raiz))
    if absoluta != base and not absoluta.startswith(base + os.sep):
        return None
    return os.path.relpath(os.path.abspath(ruta), os.path.abspath(raiz)).replace(os.sep, '/')


def decidir(llamada, mapa, raiz=RAIZ):
    """Motivo del bloqueo, o None si la llamada puede seguir."""
    agente = llamada.get('agent_type')
    if not agente or agente not in mapa['zonas'] or llamada.get('tool_name') not in HERRAMIENTAS_DE_ESCRITURA:
        return None
    entrada = llamada.get('tool_input') or {}
    ruta = entrada.get('file_path') or entrada.get('notebook_path')
    if not ruta:
        return None
    if not os.path.isabs(ruta):
        ruta = os.path.join(llamada.get('cwd') or raiz, ruta)
    rel = relativa(ruta, raiz)
    if rel is None or rel.startswith('.git/'):
        return None  # fuera del repositorio (borradores): no es zona de nadie
    if puede_escribir(agente, rel, mapa):
        return None
    propietario = dueno(rel, mapa) or 'nadie (falta en .claude/equipo/zonas.json)'
    return (f'{rel} es de {propietario}, no de {agente}. No lo escribas: pide el cambio al maestro '
            f'en tu resumen para que lo encargue a su dueño.')


def fuera_de_zona(agente, ficheros, mapa):
    return [f for f in ficheros if not puede_escribir(agente, f, mapa)]


def _hook():
    try:
        llamada = json.load(sys.stdin)
    except ValueError:
        return 0  # sin llamada legible no se bloquea a ciegas
    motivo = decidir(llamada, cargar())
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
        diff = subprocess.run(['git', 'diff', '--name-only', f'{base}...HEAD'], cwd=RAIZ,
                              capture_output=True, text=True, check=True).stdout.split()
        malos = fuera_de_zona(agente, diff, mapa)
        for f in malos:
            print(f'{f}\t{dueno(f, mapa) or "SIN DUEÑO"}')
        return 1 if malos else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
