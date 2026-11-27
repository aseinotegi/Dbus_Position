"""Reparto de fuentes: una URL pertenece a un único recolector ordinario."""

import argparse
import json
from collections import Counter
from pathlib import Path

from . import catalogo

SERVICIOS = {
    'dbus': 'dbus',
    'lurraldebus': 'lurraldebus/',
    'renfe': 'renfe_cercanias,renfe_media',
    'euskotren': 'euskotren',
    'hernani': 'hernaniko_hiribusa',
    'irunbus': 'irunbus',
    'lasarte': 'muittu_manttangorri_lasarte',
    'oiartzun': 'oiartzun',
    'eibar': 'eibar',
    'zarautz': 'zarauzko_hiribusa',
    'arrasate': 'arrasate',
    'errenteria': 'errenteria',
    'onati': 'onati',
}
ESQUEMAS = (*SERVICIOS, 'respaldo', 'legado')


def construir(indice, servicio, nucleos=('61',), **opciones):
    return catalogo.construir(indice, SERVICIOS[servicio], nucleos if servicio == 'renfe' else (), **opciones)


def servicio_de(operador):
    """Mismo reparto para la migración; lo desconocido se conserva en legado."""
    if operador == 'renfe-cercanias-rt':
        return 'renfe'
    for servicio, seleccion in SERVICIOS.items():
        for carpeta in seleccion.split(','):
            prefijo = carpeta.strip('/').replace('_', '-')
            if operador == prefijo or (carpeta.endswith('/') and operador.startswith(prefijo + '-')):
                return servicio
    return 'legado'


def cobertura(indice, nucleos=('61',), **opciones):
    esperados = {f['url'] for f in catalogo.construir(indice, 'gipuzkoa', nucleos, **opciones)}
    reparto = {s: construir(indice, s, nucleos, **opciones) for s in SERVICIOS}
    cuenta = Counter(f['url'] for feeds in reparto.values() for f in feeds)
    faltan = sorted(esperados - cuenta.keys())
    sobran = sorted(cuenta.keys() - esperados)
    repetidas = sorted(url for url, n in cuenta.items() if n > 1)
    return {'ok': not (faltan or sobran or repetidas), 'total': len(esperados),
            'por_servicio': {s: len(f) for s, f in reparto.items()},
            'faltan': faltan, 'sobran': sobran, 'repetidas': repetidas}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--indice', type=Path, help='copia local; si se omite, descarga el índice oficial')
    ap.add_argument('--renfe-nucleos', default='61')
    args = ap.parse_args()
    indice = json.loads(args.indice.read_text(encoding='utf-8')) if args.indice else catalogo.descargar_indice()
    resultado = cobertura(indice, tuple(n.strip() for n in args.renfe_nucleos.split(',') if n.strip()))
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0 if resultado['ok'] else 1
