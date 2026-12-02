"""Capturas pendientes en disco: escritura atómica, checksum y confirmación tras persistir.

El buzón no sustituye al archivo histórico. Protege las respuestas ya recibidas entre la
descarga y su incorporación a PostgreSQL; conserva su instante de recepción al reintentarlas.

Cuarentena: una captura que no se puede interpretar se aparta con su motivo y su **origen**:

- ``fuente``: el cuerpo publicado ni siquiera es un protobuf decodificable (p. ej. Euskotren a medianoche del
  1/12/2026: cabecera válida seguida de ceros). No hay nada que corregir en el lector; se conserva como prueba y
  no pone el recolector en rojo.
- ``revisar``: el resto (checksum roto, protobuf válido que el lector no entiende...). Exige revisión humana.

Una captura revisada se mueve a ``revisadas/`` con una nota (``python -m plataforma buzon``): nunca se borra.
"""

import hashlib
import json
import os
import struct
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .moveuskadi import protobuf

MAX_CUERPO = 200_000_000
TIPOS_GTFS_RT = ('posiciones', 'previsiones', 'alertas')
ORIGENES = ('fuente', 'revisar')


def origen_del_fallo(meta, cuerpo):
    """'fuente' si lo publicado no es un protobuf decodificable; 'revisar' en cualquier otro caso (prudente)."""
    if meta and (meta.get('feed') or {}).get('tipo') in TIPOS_GTFS_RT and cuerpo is not None:
        try:
            protobuf(cuerpo)
        except ValueError:
            return 'fuente'
    return 'revisar'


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

    def rechazar(self, ruta, motivo, origen='revisar'):
        ruta = Path(ruta)
        destino = self.ruta / 'cuarentena' / ruta.parent.name / ruta.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(ruta, destino)
        escribir_atomico(destino.with_suffix('.json'), (json.dumps(
            {'motivo': motivo, 'origen': origen if origen in ORIGENES else 'revisar'}, ensure_ascii=False).encode(),))
        sincronizar_directorio(ruta.parent)

    def en_cuarentena(self):
        """[(ruta, nota)] de la cuarentena. Las anteriores a guardar el origen se clasifican al leerlas."""
        salida = []
        for ruta in sorted(self.ruta.glob('cuarentena/*/*.captura')):
            try:
                nota = json.loads(ruta.with_suffix('.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                nota = {}
            if nota.get('origen') not in ORIGENES:
                try:
                    meta, cuerpo, _r = self.leer(ruta)
                    nota['origen'] = origen_del_fallo(meta, cuerpo)
                except (OSError, ValueError, KeyError, TypeError):
                    nota['origen'] = 'revisar'
            salida.append((ruta, nota))
        return salida

    def revisar(self, ruta, nota):
        """Da por revisada una captura en cuarentena: pasa a ``revisadas/`` con la nota. No se borra nada."""
        ruta = Path(ruta)
        if ruta.parent.parent != self.ruta / 'cuarentena' or ruta.suffix != '.captura' or not ruta.exists():
            raise ValueError(f'No es una captura en cuarentena: {ruta}')
        if len((nota or '').strip()) < 10:
            raise ValueError('La revisión necesita una nota de al menos 10 caracteres')
        anterior = {}
        try:
            anterior = json.loads(ruta.with_suffix('.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
        destino = self.ruta / 'revisadas' / ruta.parent.name / ruta.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(ruta, destino)
        escribir_atomico(destino.with_suffix('.json'), (json.dumps(dict(anterior, revision={
            'nota': nota.strip(), 'utc': datetime.now(timezone.utc).isoformat(timespec='seconds')}),
            ensure_ascii=False).encode(),))
        ruta.with_suffix('.json').unlink(missing_ok=True)
        sincronizar_directorio(ruta.parent)
        return destino

    def estado(self):
        pendientes = self.pendientes()
        antigua = None
        if pendientes:
            antigua = datetime.strptime(pendientes[0].name.split('-')[0], '%Y%m%dT%H%M%S%f').replace(tzinfo=timezone.utc)
        origenes = [nota['origen'] for _r, nota in self.en_cuarentena()]
        return {'pendientes': len(pendientes),
                'mas_antigua_utc': antigua.isoformat() if antigua else None,
                'cuarentena': origenes.count('revisar'),          # exige revisión: pone la salud en rojo
                'cuarentena_fuente': origenes.count('fuente'),    # publicado inválido: solo se informa
                'revisadas': sum(1 for _ in self.ruta.glob('revisadas/*/*.captura'))}


def main():
    """python -m plataforma buzon: listar la cuarentena y dar capturas por revisadas (con nota)."""
    import argparse
    from .recolector import RED
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument('--revisar', nargs='+', metavar='CAPTURA', help='rutas de capturas en cuarentena')
    ap.add_argument('--nota', help='qué se ha comprobado (obligatoria con --revisar)')
    ap.add_argument('--origen', choices=ORIGENES, help='con --revisar: solo las de este origen')
    args = ap.parse_args()
    buzon = Buzon(RED / 'pendientes')
    if args.revisar:
        objetivo = {Path(r).name for r in args.revisar}
        hechas = 0
        for ruta, nota in buzon.en_cuarentena():
            if ruta.name in objetivo and (not args.origen or nota['origen'] == args.origen):
                print('revisada:', buzon.revisar(ruta, args.nota or ''))
                hechas += 1
        return 0 if hechas else 1
    for ruta, nota in buzon.en_cuarentena():
        print(f"{nota['origen']:8} {ruta.name}  {nota.get('motivo', '')}")
    print(json.dumps(buzon.estado(), ensure_ascii=False))
    return 0
