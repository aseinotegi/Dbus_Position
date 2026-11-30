"""Vigilante: revisa la recogida cada pocos minutos y avisa al móvil si algo se rompe.

  python -m plataforma vigilar                  bucle (servicio «vigilante» de Docker)
  python -m plataforma vigilar --una-vez        imprime la revisión y las alertas, sin avisar
  python -m plataforma vigilar --probar-aviso   envía un aviso de prueba a AVISOS_NTFY

Una alerta se avisa cuando persiste dos revisiones seguidas (evita falsas alarmas por un fallo puntual),
se recuerda cada 6 horas mientras siga activa y se avisa también cuando se resuelve. Cada día, a
AVISOS_RESUMEN_HORA (09:00 por defecto), envía un resumen: si un día no llega, el propio vigilante falla.
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from ..persistencia.postgres import conexion_config
from . import estado
from .avisos import Ntfy

log = logging.getLogger('vigilante')
LATIDO = Path(os.environ.get('VIGILANTE_LATIDO', '/tmp/vigilante.latido'))


class Vigilante:
    def __init__(self, notificar, rondas=2, recordatorio=timedelta(hours=6), hora_resumen='09:00'):
        self.notificar = notificar
        self.rondas = rondas
        self.recordatorio = recordatorio
        self.hora_resumen = tuple(int(x) for x in hora_resumen.split(':')) if hora_resumen else None
        self.activas = {}            # clave -> {alerta, rondas, desde, avisada, ultimo_aviso}
        self.ultimo_resumen = None   # fecha local del último resumen

    def procesar(self, alertas, ahora):
        """Actualiza el estado con las alertas de esta revisión y devuelve los avisos enviados."""
        enviados = []
        vistas = set()
        for a in alertas:
            vistas.add(a['clave'])
            e = self.activas.setdefault(a['clave'], {'rondas': 0, 'desde': ahora, 'avisada': False,
                                                     'ultimo_aviso': None})
            e['alerta'] = a
            e['rondas'] += 1
            if not e['avisada'] and e['rondas'] >= self.rondas:
                prioridad = 5 if a['nivel'] == 'critico' else 3
                if self.notificar('Transporte: problema detectado', a['texto'], prioridad, ['warning']):
                    e.update(avisada=True, ultimo_aviso=ahora)
                    enviados.append(('alerta', a['clave']))
            elif e['avisada'] and ahora - e['ultimo_aviso'] >= self.recordatorio:
                horas = int((ahora - e['desde']).total_seconds() // 3600)
                if self.notificar('Transporte: sigue el problema', f"{a['texto']} (hace {horas} h)", 4, ['warning']):
                    e['ultimo_aviso'] = ahora
                    enviados.append(('recordatorio', a['clave']))
        for clave in [c for c in self.activas if c not in vistas]:
            e = self.activas.pop(clave)
            if e['avisada']:
                minutos = int((ahora - e['desde']).total_seconds() // 60)
                self.notificar('Transporte: resuelto', f"{e['alerta']['texto']} (duró unos {minutos} min)", 3,
                               ['white_check_mark'])
                enviados.append(('resuelto', clave))
        return enviados

    def toca_resumen(self, ahora):
        if not self.hora_resumen:
            return False
        local = ahora.astimezone(estado.LOCAL)
        if local.date() == self.ultimo_resumen or (local.hour, local.minute) < self.hora_resumen:
            return False
        if self.ultimo_resumen is None and (local.hour, local.minute) > (self.hora_resumen[0] + 1, self.hora_resumen[1]):
            self.ultimo_resumen = local.date()  # arrancado más tarde: el primer resumen, mañana
            return False
        self.ultimo_resumen = local.date()
        return True


def conectar():
    return psycopg.connect(conexion_config(), row_factory=dict_row, autocommit=True,
                           options='-c default_transaction_read_only=on -c statement_timeout=60000 -c timezone=UTC')


def revisar_una_vez():
    with conectar() as con:
        return estado.revisar(con)


def bucle(vigilante, intervalo):
    log.info('Vigilante en marcha: revisión cada %s s; avisos %s', intervalo,
             'por ntfy' if vigilante.notificar.activo else 'solo en el log (AVISOS_NTFY vacío)')
    vigilante.notificar('Transporte: vigilante en marcha', 'Recibirás aquí los avisos y el resumen diario.', 2,
                        ['eyes'])
    while True:
        ahora = datetime.now(timezone.utc)
        try:
            revision = revisar_una_vez()
            alertas = revision['alertas']
        except psycopg.Error as e:
            revision = None
            alertas = [{'clave': 'base-de-datos', 'nivel': 'critico',
                        'texto': f'No se puede consultar PostgreSQL ({type(e).__name__})'}]
        vigilante.procesar(alertas, ahora)
        if revision and vigilante.toca_resumen(ahora):
            vigilante.notificar('Transporte: resumen diario', estado.resumen(revision), 2, ['bar_chart'])
        log.info('Revisión: %d alerta(s)%s', len(alertas), ''.join(f"\n  - {a['texto']}" for a in alertas))
        LATIDO.write_text(ahora.isoformat(), encoding='utf-8')
        time.sleep(intervalo)


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', stream=sys.stdout)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--intervalo', type=int, default=int(os.environ.get('VIGILANTE_INTERVALO', '300')))
    ap.add_argument('--una-vez', action='store_true', help='imprime la revisión y sale')
    ap.add_argument('--probar-aviso', action='store_true', help='envía un aviso de prueba y sale')
    args = ap.parse_args()
    notificar = Ntfy()
    if args.probar_aviso:
        if not notificar.activo:
            print('AVISOS_NTFY está vacío: no hay a dónde enviar.')
            return 1
        ok = notificar('Transporte: aviso de prueba', 'Si lees esto, los avisos funcionan.', 3, ['test_tube'])
        print('Aviso enviado.' if ok else 'No se pudo enviar el aviso.')
        return 0 if ok else 1
    if args.una_vez:
        revision = revisar_una_vez()
        print(json.dumps(revision, ensure_ascii=False, indent=2, default=str))
        print('\n' + estado.resumen(revision))
        return 0
    bucle(Vigilante(notificar, hora_resumen=os.environ.get('AVISOS_RESUMEN_HORA', '09:00')), args.intervalo)
