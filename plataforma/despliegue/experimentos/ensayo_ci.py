"""Ensayo de la base de experimentos con Docker y PostgreSQL de verdad (#91). Solo para la CI, nunca en producción.

  python plataforma/despliegue/experimentos/ensayo_ci.py sembrar             filas de prueba alrededor de un día
                                                                               reservado, en TEST_DATABASE_URL
  python plataforma/despliegue/experimentos/ensayo_ci.py comprobar CARPETA   prepara la base desde la copia de
                                                                               CARPETA (copias.sh ahora) y comprueba
                                                                               solo lectura, días quitados y permisos
  python plataforma/despliegue/experimentos/ensayo_ci.py sudo                con la regla instalada y los usuarios
                                                                               as, equipo y direccion: lo permitido
                                                                               se ejecuta como as y lo demás se deniega

Usa su propio contenedor, volumen y puerto (mugituz-experimentos-ci, 55433) y los borra al terminar.
"""

import datetime as dt
import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

RUTA = Path(__file__).resolve().parent / 'mugituz_experimentos.py'
_spec = importlib.util.spec_from_file_location('mugituz_experimentos', RUTA)
me = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(me)

MADRID = ZoneInfo('Europe/Madrid')
RESERVADO = dt.datetime.now(MADRID).date() - dt.timedelta(days=2)
VEHICULO = 'ensayo-experimentos'


def instante(dia, hora, minuto):
    return dt.datetime.combine(dia, dt.time(hora, minuto), MADRID)


# (instante, ¿cae en el día reservado?) en hora de Madrid, con los bordes de la medianoche
FILAS = [(instante(RESERVADO - dt.timedelta(days=1), 23, 59), False), (instante(RESERVADO, 0, 0), True),
         (instante(RESERVADO, 12, 0), True), (instante(RESERVADO, 23, 59), True),
         (instante(RESERVADO + dt.timedelta(days=1), 0, 0), False)]


def sembrar():
    import psycopg
    with psycopg.connect(os.environ['TEST_DATABASE_URL'], autocommit=True) as con:
        for t, _ in FILAS:
            con.execute('INSERT INTO dbus.posiciones(operador, vehiculo_id, gps_utc, recepcion_utc) '
                        "VALUES ('dbus', %s, %s, %s) ON CONFLICT DO NOTHING", (VEHICULO, t, t))
    print(f'Sembradas {len(FILAS)} posiciones alrededor de {RESERVADO}.')


class Ensayo(me.Sistema):
    def __init__(self, cfg, entrada=''):
        super().__init__(cfg)
        self.entrada = entrada

    def leer_entrada(self):
        return self.entrada


def comprobar(carpeta):
    import psycopg
    estado = Path(tempfile.mkdtemp(prefix='experimentos-'))
    cfg = me.Config(copias=Path(carpeta), estado=estado, ajustes=estado / 'no-existe.json',
                    contenedor='mugituz-experimentos-ci', volumen='mugituz-experimentos-ci', puerto=55433,
                    cgroup=None, memoria='1g', espera_s=180,
                    disco_max=0.98)  # el disco del ejecutor de GitHub va lleno; el umbral del 85 % lo prueban las unitarias
    fallos = []

    def exigir(condicion, texto):
        print(('ok    ' if condicion else 'FALLO ') + texto, flush=True)
        if not condicion:
            fallos.append(texto)

    def correr(orden, entrada=''):
        return me.main(['mugituz-experimentos', orden], cfg, lambda c: Ensayo(c, entrada))

    try:
        exigir(correr('preparar') == 1, 'sin días reservados no se prepara')
        exigir(correr('reservar', 'mañana-no') == 65, 'reservar rechaza lo que no es una fecha')
        exigir(correr('reservar', f'{RESERVADO}\n') == 0, 'reservar acepta el día')
        exigir(correr('preparar') == 0, 'primera preparación')
        base = me.leer_json(estado / 'base.json')
        exigir(base.get('filas_quitadas_investigacion', 0) >= 3, f'filas quitadas: {base.get("filas_quitadas_investigacion")}')
        exigir(str(RESERVADO) not in (estado / 'base.json').read_text(), 'el estado no muestra el día reservado')
        preparada = base.get('preparada_utc')
        exigir(correr('preparar') == 0 and me.leer_json(estado / 'base.json').get('preparada_utc') == preparada,
               'la segunda preparación con la misma copia no rehace nada')

        claves = me.leer_json(estado / 'claves.json')

        def conectar(rol, base_):
            return psycopg.connect(host='127.0.0.1', port=cfg.puerto, user=rol, password=claves[rol], dbname=base_,
                                   autocommit=True, connect_timeout=10)

        consulta = 'SELECT count(*) FROM dbus.posiciones WHERE vehiculo_id = %s'
        with conectar('lector_investigacion', me.INVESTIGACION) as con:
            n = con.execute(consulta, (VEHICULO,)).fetchone()[0]
            exigir(n == sum(1 for _, r in FILAS if not r), f'exp_investigacion sin el día reservado ({n} filas)')
            con.execute('SET default_transaction_read_only = off')
            for sql in ('DELETE FROM dbus.posiciones', 'CREATE TABLE dbus.intruso(id int)',
                        'CREATE TABLE public.intruso(id int)', 'CREATE TEMP TABLE intruso(id int)',
                        "SELECT lo_from_bytea(0, '\\x00'::bytea)", 'SELECT lo_create(0)', 'SELECT lo_creat(-1)'):
                try:
                    con.execute(sql)
                    exigir(False, f'lector_investigacion no puede: {sql}')
                except psycopg.errors.InsufficientPrivilege:
                    exigir(True, f'lector_investigacion no puede: {sql}')
        with conectar('lector_evaluacion', me.COMPLETA) as con:
            n = con.execute(consulta, (VEHICULO,)).fetchone()[0]
            exigir(n == len(FILAS), f'exp_completa entera ({n} filas)')
            con.execute('SET default_transaction_read_only = off')
            try:
                con.execute("SELECT lo_from_bytea(0, '\\x00'::bytea)")
                exigir(False, 'lector_evaluacion no crea objetos grandes en exp_completa')
            except psycopg.errors.InsufficientPrivilege:
                exigir(True, 'lector_evaluacion no crea objetos grandes en exp_completa')
        for rol, base_ in (('lector_investigacion', me.COMPLETA), ('lector_investigacion', 'postgres'),
                           ('lector_evaluacion', 'postgres')):
            try:
                conectar(rol, base_).close()
                exigir(False, f'{rol} no entra en {base_}')
            except psycopg.OperationalError:
                exigir(True, f'{rol} no entra en {base_}')
        puertos = subprocess.run(['docker', 'port', cfg.contenedor], capture_output=True, text=True).stdout
        exigir(puertos.strip() == f'5432/tcp -> 127.0.0.1:{cfg.puerto}', f'solo en 127.0.0.1: {puertos.strip()}')
        exigir(correr('parar') == 0 and correr('arrancar') == 0, 'parar y arrancar conservan la base')
        with conectar('lector_evaluacion', me.INVESTIGACION) as con:
            exigir(con.execute(consulta, (VEHICULO,)).fetchone()[0] == 2, 'lector_evaluacion lee exp_investigacion')
    finally:
        subprocess.run(['docker', 'rm', '-f', cfg.contenedor], capture_output=True)
        subprocess.run(['docker', 'volume', 'rm', cfg.volumen], capture_output=True)
    if fallos:
        print(f'{len(fallos)} comprobaciones fallidas', file=sys.stderr)
        return 1
    return 0


GUION = '/usr/local/sbin/mugituz-experimentos'


def regla_sudo():
    """Ejecuta de verdad, como equipo o direccion, lo permitido y lo prohibido por la regla instalada."""
    fallos = []

    def como(usuario, *orden):
        r = subprocess.run(['sudo', '-n', '-u', usuario, 'sudo', '-n', *orden], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60)
        return r.returncode, (r.stdout + r.stderr).strip()[-200:]

    # Permitido: llega al guion como as (sin la carpeta de estado instalada responde 78, «Falta …»)
    for usuario, orden in [('equipo', o) for o in me.ORDENES] + [('direccion', 'estado')]:
        codigo, salida = como(usuario, '-u', 'as', GUION, orden)
        bien = codigo == 78 and 'Falta /var/lib/mugituz-experimentos' in salida
        print(('ok    ' if bien else 'FALLO ') + f'{usuario} puede «{orden}» como as ({codigo}: {salida})')
        if not bien:
            fallos.append(orden)
    # Denegado: otro argumento, otra orden, otro usuario de destino, variables de entorno u otro programa
    denegados = [('equipo', '-u', 'as', GUION, 'preparar', 'extra'), ('equipo', '-u', 'as', GUION, 'borrar'),
                 ('equipo', '-u', 'as', GUION), ('equipo', '-u', 'root', GUION, 'estado'),
                 ('equipo', '-u', 'as', 'PYTHONPATH=/tmp', GUION, 'estado'), ('equipo', '-u', 'as', '/bin/sh'),
                 ('equipo', '-u', 'as', '/usr/bin/docker', 'ps'), ('direccion', '-u', 'as', GUION, 'preparar'),
                 ('direccion', '-u', 'as', GUION, 'conexion-evaluacion')]
    for usuario, *orden in denegados:
        codigo, salida = como(usuario, *orden)
        bien = codigo == 1 and 'Falta' not in salida
        print(('ok    ' if bien else 'FALLO ') + f'{usuario} no puede «{" ".join(orden)}» ({codigo}: {salida})')
        if not bien:
            fallos.append(' '.join(orden))
    return 1 if fallos else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['sembrar']:
        sembrar()
    elif sys.argv[1:] == ['sudo']:
        raise SystemExit(regla_sudo())
    elif len(sys.argv) == 3 and sys.argv[1] == 'comprobar':
        raise SystemExit(comprobar(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
