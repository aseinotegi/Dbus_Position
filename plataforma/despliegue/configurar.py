"""Prepara .env y secretos independientes sin sobrescribir valores ni mostrarlos."""

import os
import re
import secrets
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from plataforma.persistencia.permisos import ROLES  # noqa: E402


def configurar(raiz=RAIZ):
    ruta = raiz / '.env'
    texto = ruta.read_text(encoding='utf-8-sig') if ruta.exists() else ''
    patron = r'(?m)^POSTGRES_PASSWORD=(.*)$'
    coincidencia = re.search(patron, texto)
    if not coincidencia or not coincidencia.group(1).strip():
        linea = 'POSTGRES_PASSWORD=' + secrets.token_urlsafe(36)
        texto = re.sub(patron, linea, texto) if coincidencia else texto.rstrip() + '\n' + linea + '\n'
        ruta.write_text(texto.lstrip('\n'), encoding='utf-8')
    ruta.chmod(0o600)
    carpeta = raiz / '.secretos' / 'postgres'
    carpeta.mkdir(parents=True, exist_ok=True, mode=0o700)
    for rol in ROLES:
        destino = carpeta / rol
        if not destino.exists():
            fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(secrets.token_urlsafe(36))
        destino.chmod(0o600)
    print('.env y secretos por servicio preparados; los valores existentes se conservan.')


if __name__ == '__main__':
    configurar()
