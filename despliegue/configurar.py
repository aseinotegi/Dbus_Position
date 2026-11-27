"""Prepara .env sin sobrescribir opciones existentes ni mostrar la contraseña."""

import re
import secrets
from pathlib import Path

ruta = Path(__file__).resolve().parents[1] / '.env'
texto = ruta.read_text(encoding='utf-8-sig') if ruta.exists() else ''
patron = r'(?m)^POSTGRES_PASSWORD=(.*)$'
coincidencia = re.search(patron, texto)
if not coincidencia or not coincidencia.group(1).strip():
    linea = 'POSTGRES_PASSWORD=' + secrets.token_urlsafe(36)
    texto = re.sub(patron, linea, texto) if coincidencia else texto.rstrip() + '\n' + linea + '\n'
    ruta.write_text(texto.lstrip('\n'), encoding='utf-8')
    print('.env preparado con una contraseña local aleatoria para PostgreSQL.')
else:
    print('.env ya contiene la configuración de PostgreSQL; se conserva.')
