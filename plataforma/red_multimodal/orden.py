"""Construye la red multimodal de un día con los GTFS que guardan los recolectores.

  python -m plataforma red-multimodal                          # hoy
  python -m plataforma red-multimodal --fecha 2026-12-02
  python -m plataforma red-multimodal --gtfs datos/operadores --salida datos/red_multimodal

Escribe ``red-AAAAMMDD.json.gz`` (la red) e ``informe-AAAAMMDD.md`` (volumen, conectividad, nudos y salidas de
ejemplo para comprobar a mano).
"""

from __future__ import annotations

import argparse
import time
from datetime import date, datetime
from pathlib import Path

from ..comun.config import DATOS
from . import gtfs, red


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fecha', help='AAAA-MM-DD (por defecto, hoy)')
    ap.add_argument('--gtfs', type=Path, default=DATOS / 'operadores',
                    help='carpeta con <servicio>/red/gtfs/<carpeta>/*.zip (la de los recolectores)')
    ap.add_argument('--salida', type=Path, default=DATOS / 'red_multimodal')
    args = ap.parse_args()
    dia = datetime.strptime(args.fecha, '%Y-%m-%d').date() if args.fecha else date.today()
    feeds = gtfs.ultimo_por_carpeta(args.gtfs)
    if not feeds:
        ap.error(f'No hay GTFS en {args.gtfs}')
    print(f'Red multimodal del {dia}: {len(feeds)} GTFS', flush=True)
    inicio = time.monotonic()
    r = red.construir(feeds, dia, avisar=lambda t: print(t, flush=True))
    ruta = args.salida / f'red-{dia:%Y%m%d}.json.gz'
    red.guardar(r, ruta)
    texto = red.informe(r)
    (args.salida / f'informe-{dia:%Y%m%d}.md').write_text(texto, encoding='utf-8')
    print(texto)
    print(f'\nRed en {ruta} ({ruta.stat().st_size / 1e6:.1f} MB) · {time.monotonic() - inicio:.0f} s')
    return 0
