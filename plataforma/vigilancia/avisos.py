"""Avisos al móvil con ntfy (https://ntfy.sh o un servidor propio).

AVISOS_NTFY es la URL completa del tema, p. ej. https://ntfy.sh/<tema-largo-y-aleatorio>. Quien conozca el tema
puede leer los avisos: usar un nombre imposible de adivinar. Los avisos no llevan datos personales.
"""

import json
import logging
import os
import urllib.request

from plataforma.comun.identidad import USER_AGENT

log = logging.getLogger('vigilante')


class Ntfy:
    def __init__(self, destino=None, token=None):
        self.destino = (destino if destino is not None else os.environ.get('AVISOS_NTFY', '')).strip().rstrip('/')
        self.token = token if token is not None else os.environ.get('AVISOS_NTFY_TOKEN', '').strip()

    @property
    def activo(self):
        return bool(self.destino)

    def peticion(self, titulo, mensaje, prioridad=3, etiquetas=()):
        servidor, _, tema = self.destino.rpartition('/')
        cuerpo = json.dumps({'topic': tema, 'title': titulo, 'message': mensaje, 'priority': prioridad,
                             'tags': list(etiquetas)}, ensure_ascii=False).encode('utf-8')
        cabeceras = {'Content-Type': 'application/json', 'User-Agent': USER_AGENT}
        if self.token:
            cabeceras['Authorization'] = 'Bearer ' + self.token
        return urllib.request.Request(servidor, data=cuerpo, headers=cabeceras, method='POST')

    def __call__(self, titulo, mensaje, prioridad=3, etiquetas=()):
        log.info('AVISO %s | %s', titulo, mensaje.replace('\n', ' / '))
        if not self.activo:
            return True  # Sin destino: el aviso queda solo en el log

        try:
            with urllib.request.urlopen(self.peticion(titulo, mensaje, prioridad, etiquetas), timeout=15) as r:
                return 200 <= r.status < 300
        except OSError as e:
            log.warning('No se pudo enviar el aviso: %s', type(e).__name__)
            return False
