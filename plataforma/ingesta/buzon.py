"""Capturas pendientes en disco: escritura atómica, checksum y confirmación tras persistir.

El buzón no sustituye al archivo histórico. Protege las respuestas ya recibidas entre la
descarga y su incorporación a PostgreSQL; conserva su instante de recepción al reintentarlas.
"""

import hashlib
import json
import os
import struct
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

MAX_CUERPO = 200_000_000


def sincronizar_directorio(carpeta):
    if os.name == 'posix':
        fd = os.open(carpeta, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def escribir_atomico(ruta, partes):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, nombre = tempfile.mkstemp(prefix='.', suffix='.tmp', dir=ruta.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            for parte in partes:
                f.write(parte)
            f.flush()
            os.fsync(f.fileno())
        os.replace(nombre, ruta)
        sincronizar_directorio(ruta.parent)
    finally:
        Path(nombre).unlink(missing_ok=True)


class Buzon:
    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def carpeta(self, url):
        return self.ruta / hashlib.sha256(url.encode()).hexdigest()

    def pendientes(self, url=None):
        archivos = self.carpeta(url).glob('*.captura') if url else self.ruta.glob('*/*.captura')
        return sorted(archivos, key=lambda p: p.name)

    def encolar(self, feed, cuerpo, recepcion, http=200):
        sha = hashlib.sha256(cuerpo).hexdigest()
        # Si la base está caída, una respuesta idéntica no debe llenar el disco.
        pendientes = self.pendientes(feed['url'])
        if pendientes and pendientes[-1].stem.endswith(sha):
            return pendientes[-1]
        meta = {'version': 1, 'feed': feed, 'recepcion': recepcion.isoformat(), 'http': http,
                'sha256': sha, 'bytes': len(cuerpo)}
        cabecera = json.dumps(meta, ensure_ascii=False).encode('utf-8')
        if len(cabecera) > 65536 or len(cuerpo) > MAX_CUERPO:
            raise ValueError('Captura demasiado grande')
        nombre = f'{recepcion.astimezone(timezone.utc):%Y%m%dT%H%M%S%f}-{uuid.uuid4().hex}-{sha}.captura'
        ruta = self.carpeta(feed['url']) / nombre
        escribir_atomico(ruta, (struct.pack('!I', len(cabecera)), cabecera, cuerpo))
        sincronizar_directorio(self.ruta)
        return ruta

    def leer(self, ruta):
        with Path(ruta).open('rb') as f:
            longitud = f.read(4)
            if len(longitud) != 4:
                raise ValueError('Cabecera del buzón incompleta')
            n = struct.unpack('!I', longitud)[0]
            if n > 65536:
                raise ValueError('Cabecera del buzón demasiado grande')
            meta = json.loads(f.read(n))
            cuerpo = f.read(MAX_CUERPO + 1)
        if (meta.get('version') != 1 or len(cuerpo) > MAX_CUERPO or len(cuerpo) != meta.get('bytes')
                or hashlib.sha256(cuerpo).hexdigest() != meta.get('sha256')):
            raise ValueError('Captura corrupta: longitud, versión o checksum incorrectos')
        recepcion = datetime.fromisoformat(meta['recepcion'])
        if recepcion.tzinfo is None:
            raise ValueError('Recepción sin zona horaria')
        # JSON convierte en lista los prefijos usados por str.startswith.
        if meta['feed'].get('filtro_viaje'):
            meta['feed']['filtro_viaje'] = tuple(meta['feed']['filtro_viaje'])
        return meta, cuerpo, recepcion

    def confirmar(self, ruta):
        Path(ruta).unlink()
        sincronizar_directorio(Path(ruta).parent)

    def rechazar(self, ruta, motivo):
        ruta = Path(ruta)
        destino = self.ruta / 'cuarentena' / ruta.parent.name / ruta.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(ruta, destino)
        escribir_atomico(destino.with_suffix('.json'), (json.dumps({'motivo': motivo}, ensure_ascii=False).encode(),))
        sincronizar_directorio(ruta.parent)

    def estado(self):
        pendientes = self.pendientes()
        antigua = None
        if pendientes:
            antigua = datetime.strptime(pendientes[0].name.split('-')[0], '%Y%m%dT%H%M%S%f').replace(tzinfo=timezone.utc)
        return {'pendientes': len(pendientes),
                'mas_antigua_utc': antigua.isoformat() if antigua else None,
                'cuarentena': sum(1 for _ in self.ruta.glob('cuarentena/*/*.captura'))}
