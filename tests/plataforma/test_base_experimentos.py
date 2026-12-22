"""Base de experimentos (#91): solo la copia verificada, fuera de producción, en solo lectura y sin los días reservados."""

import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

from plataforma.despliegue.experimentos import mugituz_experimentos as me

RUTA_EXP = Path(me.__file__).resolve()

AHORA_EXP = dt.datetime(2026, 12, 14, 7, 0, tzinfo=dt.timezone.utc)
COPIA = 'transporte-20261214-0330.dump'
DSN = os.environ.get('TEST_DATABASE_URL')


class Raspberry(me.Sistema):
    """Docker y el PostgreSQL de experimentos simulados: órdenes, bases y SQL recibido."""

    def __init__(self, cfg, entrada='', total=1234, falla_restaurar=False, contenedor='no existe',
                 disco=(500 * 10**9, 388 * 10**9)):
        super().__init__(cfg)
        self.espacio = disco
        self.entrada, self.total, self.falla_restaurar = entrada, total, falla_restaurar
        self.contenedor = contenedor
        self.ordenes, self.sqls, self.restauradas = [], [], []
        self.bases = set()
        self.claves = 0

    def orden(self, *args, entrada=None, timeout=600, comprobar=True):
        self.ordenes.append(args)
        codigo, salida = 0, ''
        if args[:2] == ('docker', 'inspect'):
            if self.contenedor == 'no existe':
                codigo = 1
            else:
                salida = {'{{.State.Running}}': str(self.contenedor == 'running').lower(),
                          '{{.State.Status}}': self.contenedor}[args[3]]
        elif args[:2] in (('docker', 'run'), ('docker', 'start')):
            self.contenedor = 'running'
        elif args[:2] == ('docker', 'stop'):
            self.contenedor = 'exited'
        return subprocess.CompletedProcess(args, codigo, salida, '')

    def psql(self, base, sql, timeout=3600):
        self.sqls.append((base, sql))
        for nombre in re.findall(r'DROP DATABASE IF EXISTS (\w+)', sql):
            self.bases.discard(nombre)
        for nombre in re.findall(r'CREATE DATABASE (\w+)', sql):
            self.bases.add(nombre)
        for viejo, nuevo in re.findall(r'ALTER DATABASE (\w+) RENAME TO (\w+)', sql):
            self.bases.discard(viejo)
            self.bases.add(nuevo)
        if 'FROM pg_database WHERE datname LIKE' in sql:
            return '\n'.join(sorted(self.bases))
        if sql == me.SQL_CONTAR:
            return str(self.total)
        if 'experimentos.quitadas' in sql:
            return '7'
        if 'NOT IN (' in sql and 'timestamp without time zone' in sql:
            return 'dbus.otra.momento'
        if 'pg_database_size' in sql:
            return 'exp_completa|1000\nexp_investigacion|900'
        return ''

    def restaurar(self, ruta, base):
        if self.falla_restaurar:
            raise me.Fallo('pg_restore: código 1: disco lleno')
        self.restauradas.append(base)
        return self.huella(ruta)

    def leer_entrada(self):
        return self.entrada

    def ahora(self):
        return AHORA_EXP

    def dormir(self, segundos):
        pass

    def disco(self):
        return self.espacio

    def clave_nueva(self):
        self.claves += 1
        return f'clave{self.claves:02d}' + 'x' * 24


class BaseExperimentos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        (raiz / 'estado').mkdir()
        (raiz / 'copias').mkdir()
        self.cfg = me.Config(copias=raiz / 'copias', estado=raiz / 'estado', ajustes=raiz / 'ajustes.json')
        self.cfg.conexiones = raiz / 'conexion'
        self.cfg.conexiones.mkdir()
        self.contenido = b'PGDMP' + bytes(range(256)) * 40
        self.copia()
        self.reservar_dias('2026-12-10\n2026-12-12')

    def tearDown(self):
        self.tmp.cleanup()

    def copia(self, **cambios):
        (self.cfg.copias / COPIA).write_bytes(self.contenido)
        ultima = {'fin_utc': '2026-12-14T02:30:49Z', 'ok': True, 'fichero': COPIA, 'bytes': len(self.contenido),
                  'duracion_s': 49, 'total': 1234, 'filas': {}, 'error': None, **cambios}
        (self.cfg.copias / 'ultima.json').write_text(json.dumps(ultima))

    def correr(self, orden, mundo=None, **opciones):
        self.mundo = mundo or Raspberry(self.cfg, **opciones)
        return me.main(['mugituz-experimentos', orden], self.cfg, lambda _cfg: self.mundo)

    def reservar_dias(self, texto):
        return self.correr('reservar', entrada=texto)

    def base_json(self):
        return me.leer_json(self.cfg.estado / 'base.json')

    def sql_de(self, texto):
        return [(b, s) for b, s in self.mundo.sqls if texto in s]


class PrepararBase(BaseExperimentos):
    def test_restaura_la_copia_verificada_y_anota_su_huella_sin_los_dias(self):
        self.assertEqual(self.correr('preparar'), 0)
        base = self.base_json()
        self.assertEqual(base['sha256'], hashlib.sha256(self.contenido).hexdigest())
        self.assertEqual((base['copia'], base['filas'], base['dias_reservados']), (COPIA, 1234, 2))
        self.assertEqual(self.mundo.bases, {'exp_completa', 'exp_investigacion'})
        self.assertEqual(self.mundo.restauradas, ['exp_completa_nueva'])
        # Los días solo van a la base de investigación, y nunca al estado que ve cualquiera
        quitar = self.sql_de('DELETE FROM')
        self.assertEqual([b for b, _ in quitar], ['exp_investigacion_nueva'])
        self.assertIn('{2026-12-10,2026-12-12}', quitar[0][1])
        for dia in ('2026-12-10', '2026-12-12'):
            self.assertNotIn(dia, (self.cfg.estado / 'base.json').read_text())
        self.assertIn('dbus.otra.momento', base['columnas_sin_filtrar'])

    def test_investigacion_sale_de_la_copia_completa_ya_verificada(self):
        self.correr('preparar')
        crear = [s for _, s in self.mundo.sqls if 'CREATE DATABASE' in s]
        self.assertEqual(crear, ['CREATE DATABASE exp_completa_nueva;',
                                 'CREATE DATABASE exp_investigacion_nueva TEMPLATE exp_completa_nueva;'])

    def test_permisos_de_lectura_por_base(self):
        self.correr('preparar')
        permisos = {b: s for b, s in self.mundo.sqls if 'GRANT CONNECT' in s}
        self.assertIn('TO lector_evaluacion;', permisos['exp_completa'])
        self.assertNotIn('lector_investigacion', permisos['exp_completa'])
        self.assertIn('TO lector_evaluacion, lector_investigacion;', permisos['exp_investigacion'])
        roles = self.sql_de('CREATE ROLE')[0][1]
        self.assertIn('default_transaction_read_only = on', roles)
        self.assertIn('NOSUPERUSER', roles)
        self.assertIn('REVOKE ALL ON DATABASE postgres FROM PUBLIC', roles)
        for base in ('exp_completa', 'exp_investigacion'):
            self.assertIn(me.SQL_SIN_OBJETOS_GRANDES, [s for b, s in self.mundo.sqls if b == base and 'GRANT' in s][0])

    def test_crea_el_contenedor_aparte_solo_en_local_y_con_topes(self):
        self.correr('preparar')
        run = next(o for o in self.mundo.ordenes if o[:2] == ('docker', 'run'))
        texto = ' '.join(run)
        self.assertIn('-p 127.0.0.1:55432:5432', texto)
        self.assertIn('--memory 1g --memory-swap 1g --cpus 2', texto)
        self.assertIn('--cgroup-parent user-1002.slice', texto)
        self.assertIn('-v mugituz-experimentos:/var/lib/postgresql/data', texto)
        self.assertNotIn('/home/as', texto)               # ni la copia de producción ni sus datos
        self.assertNotIn('POSTGRES_PASSWORD', texto)      # la clave no se ve con ps
        self.assertNotIn('dbus_position', texto)          # ni la red ni el proyecto de producción
        self.assertEqual(os.stat(self.cfg.estado / 'postgres.env').st_mode & 0o777, 0o600)

    def test_sin_dias_reservados_no_prepara(self):
        (self.cfg.estado / 'reservados.json').unlink()
        self.assertEqual(self.correr('preparar'), 1)
        self.assertEqual(self.mundo.ordenes, [])

    def test_copia_no_verificada_o_dudosa_no_toca_nada(self):
        casos = {'sin verificar': {'ok': False}, 'ok como texto': {'ok': 'true'},
                 'vieja': {'fin_utc': '2026-12-13T04:30:00Z'}, 'del futuro': {'fin_utc': '2026-12-14T09:00:00Z'},
                 'tamaño distinto': {'bytes': 10}, 'fuera de la carpeta': {'fichero': '../transporte-20261214-0330.dump'},
                 'otro nombre': {'fichero': 'ultima.json'}, 'sin total': {'total': None}}
        for nombre, cambios in casos.items():
            with self.subTest(nombre):
                self.copia(**cambios)
                self.assertEqual(self.correr('preparar'), 1)
                self.assertFalse([o for o in self.mundo.ordenes if o[:2] == ('docker', 'run')])
                self.assertEqual(self.mundo.sqls, [])
                self.assertEqual(self.base_json(), {})

    def test_copia_que_no_esta_o_es_un_enlace_no_se_restaura(self):
        (self.cfg.copias / COPIA).unlink()
        self.assertEqual(self.correr('preparar'), 1)
        (self.cfg.copias / COPIA).symlink_to(self.cfg.copias / 'ultima.json')
        self.assertEqual(self.correr('preparar'), 1)
        self.assertEqual(self.mundo.sqls, [])

    def test_lee_la_carpeta_de_copias_del_env_de_produccion(self):
        repo = Path(self.tmp.name) / 'repo'
        repo.mkdir()
        (repo / '.env').write_text('# comentario\nOTRA=1\nDATOS="/srv/datos"\n')
        cfg = me.Config(repo=repo)
        self.assertEqual(me.carpeta_copias(cfg), Path('/srv/datos/copias'))
        (repo / '.env').write_text('API_PUERTO=8001\n')
        self.assertEqual(me.carpeta_copias(cfg), repo / 'datos' / 'copias')

    def test_misma_copia_y_mismas_reservas_no_rehace_nada(self):
        mundo = Raspberry(self.cfg)
        self.correr('preparar', mundo)
        restauradas = list(mundo.restauradas)
        self.assertEqual(self.correr('preparar', mundo), 0)
        self.assertEqual(mundo.restauradas, restauradas)

    def test_reservas_nuevas_rehacen_la_base(self):
        mundo = Raspberry(self.cfg)
        self.correr('preparar', mundo)
        mundo.entrada = '2026-12-13'
        self.correr('reservar', mundo)
        self.assertEqual(self.correr('preparar', mundo), 0)
        self.assertEqual(len(mundo.restauradas), 2)
        self.assertIn('{2026-12-13}', [s for _, s in mundo.sqls if 'DELETE FROM' in s][-1])

    def test_filas_que_no_cuadran_dejan_las_bases_anteriores(self):
        mundo = Raspberry(self.cfg)
        self.correr('preparar', mundo)
        antes = self.base_json()
        self.contenido += b'mas'
        self.copia(total=1300, fin_utc='2026-12-14T03:00:00Z')
        self.assertEqual(self.correr('preparar', mundo), 1)
        self.assertEqual(mundo.bases, {'exp_completa', 'exp_investigacion'})   # las nuevas se borran
        self.assertEqual(self.base_json(), antes)
        borradas = [n for _, s in mundo.sqls for n in re.findall(r'DROP DATABASE IF EXISTS (\w+)', s)]
        self.assertEqual(borradas.count('exp_completa'), 1)                     # solo en la primera preparación

    def test_restauracion_que_falla_limpia_y_no_cambia_nada(self):
        self.assertEqual(self.correr('preparar', falla_restaurar=True), 1)
        self.assertEqual(self.mundo.bases, set())
        self.assertEqual(self.base_json(), {})
        self.assertIn('disco lleno', (self.cfg.estado / 'registro.log').read_text())

    def test_disco_que_pasaria_del_85_por_ciento_no_prepara(self):
        # 10 245 bytes de copia × 25 × 2 bases ≈ 512 kB: con 400 kB de margen hasta el 85 % se niega
        total = 10**9
        self.assertEqual(self.correr('preparar', disco=(total, total - int(0.85 * total) + 400_000)), 1)
        self.assertEqual(self.mundo.restauradas, [])
        self.assertIn('pasaría del 85%', (self.cfg.estado / 'registro.log').read_text())
        self.assertEqual(self.correr('preparar', disco=(total, total - int(0.85 * total) + 600_000)), 0)

    def test_disco_tiene_en_cuenta_el_tamano_de_la_base_anterior(self):
        mundo = Raspberry(self.cfg)
        self.correr('preparar', mundo)              # base anterior de 1000 bytes según pg_database_size
        self.contenido += b'mas'
        self.copia()
        mundo.espacio = (10**9, 10**9 - int(0.85 * 10**9) + 2 * len(self.contenido) * 25 - 1)
        self.assertEqual(self.correr('preparar', mundo), 1)

    def test_contenedor_parado_se_arranca_y_espera_por_tcp(self):
        self.correr('preparar', contenedor='exited')
        self.assertIn(('docker', 'start', 'mugituz-experimentos'), self.mundo.ordenes)
        espera = [o for o in self.mundo.ordenes if 'pg_isready' in o]
        self.assertTrue(espera and '127.0.0.1' in espera[0])
        self.assertFalse([o for o in self.mundo.ordenes if o[:2] == ('docker', 'run')])


class ReservarDias(BaseExperimentos):
    def test_dias_no_validos_no_se_guardan(self):
        guardado = (self.cfg.estado / 'reservados.json').read_text()
        for texto in ('', '   ', 'ayer', '2026-02-30', '2026-12-15', '2025-01-01', '20261210',
                      "2026-12-10'; DROP DATABASE exp_completa; --", ' '.join(['2026-12-01'] * 32)):
            with self.subTest(texto=texto[:30]):
                self.assertEqual(self.reservar_dias(texto), 65)
                self.assertEqual((self.cfg.estado / 'reservados.json').read_text(), guardado)

    def test_guarda_los_dias_en_privado_y_no_los_muestra(self):
        with unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida:
            self.assertEqual(self.reservar_dias('2026-12-12, 2026-12-10 2026-12-12\n2026-12-14'), 0)
        for dia in ('2026-12-10', '2026-12-12'):
            self.assertNotIn(dia, salida.getvalue())
        ruta = self.cfg.estado / 'reservados.json'
        self.assertEqual(me.leer_json(ruta)['dias'], ['2026-12-10', '2026-12-12', '2026-12-14'])
        self.assertEqual(os.stat(ruta).st_mode & 0o777, 0o600)


class OtrasOrdenes(BaseExperimentos):
    def test_estado_no_muestra_los_dias_ni_su_huella(self):
        self.correr('preparar')
        with unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida:
            self.assertEqual(self.correr('estado', self.mundo), 0)
        datos = json.loads(salida.getvalue())
        self.assertEqual(datos['contenedor'], 'running')
        self.assertFalse(datos['reservas_pendientes_de_aplicar'])
        for dia in ('2026-12-10', '2026-12-12'):
            self.assertNotIn(dia, salida.getvalue())
        self.assertNotIn(me.huella_reservas(['2026-12-10', '2026-12-12']), salida.getvalue())

    def test_conexion_antes_de_preparar_no_crea_claves(self):
        self.assertEqual(self.correr('conexion-investigacion'), 1)
        self.assertFalse((self.cfg.estado / 'claves.json').exists())

    def test_cada_conexion_da_solo_su_rol_y_su_base(self):
        self.correr('preparar')
        for orden, esperado in (('conexion-investigacion', 'lector_investigacion:'),
                                ('conexion-evaluacion', 'lector_evaluacion:')):
            with self.subTest(orden), unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida:
                self.assertEqual(self.correr(orden), 0)
                uri = salida.getvalue().strip()
                self.assertTrue(uri.startswith(f'postgresql://{esperado}'))
                self.assertIn('@127.0.0.1:55432/', uri)
        self.assertTrue(uri.endswith('/exp_completa'))
        self.assertEqual(os.stat(self.cfg.estado / 'claves.json').st_mode & 0o777, 0o600)

    def test_conexion_tapa_la_clave_y_la_deja_solo_en_su_fichero(self):
        # La cadena se mostraba entera y quedaba en la pantalla y en los registros de las sesiones
        self.correr('preparar')
        claves = me.leer_json(self.cfg.estado / 'claves.json')
        for orden, rol in (('conexion-investigacion', 'lector_investigacion'),
                           ('conexion-evaluacion', 'lector_evaluacion')):
            with self.subTest(orden), unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida, \
                    unittest.mock.patch('sys.stderr', new_callable=io.StringIO) as errores:
                self.assertEqual(self.correr(orden), 0)
                visto = salida.getvalue() + errores.getvalue()
                self.assertNotIn(claves[rol], visto)
                self.assertEqual(salida.getvalue().strip(),
                                 f'postgresql://{rol}:***@127.0.0.1:55432/{me.LECTORES[rol][0]}')
                fichero = self.cfg.conexiones / f'{rol}.url'
                self.assertEqual(fichero.read_text().strip(),
                                 f'postgresql://{rol}:{claves[rol]}@127.0.0.1:55432/{me.LECTORES[rol][0]}')
                self.assertEqual(os.stat(fichero).st_mode & 0o777, 0o640)
        self.assertNotIn(claves['lector_investigacion'], (self.cfg.estado / 'registro.log').read_text())

    def test_conexion_sin_su_carpeta_no_muestra_nada(self):
        self.correr('preparar')
        shutil.rmtree(self.cfg.conexiones)
        with unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida:
            self.assertEqual(self.correr('conexion-investigacion'), 1)
        self.assertNotIn('postgresql://', salida.getvalue())
        self.assertIn('instalar.sh', salida.getvalue())

    def test_instalar_crea_la_carpeta_de_conexiones_solo_para_equipo(self):
        instalar = (RUTA_EXP.parent / 'instalar.sh').read_text(encoding='utf-8')
        self.assertIn('install -d -o as -g equipo -m 2750 /var/lib/mugituz-experimentos-conexion', instalar)
        self.assertEqual(me.Config().conexiones, Path('/var/lib/mugituz-experimentos-conexion'))

    def test_ocultar_clave_en_url_y_en_clave_valor(self):
        ocultar = getattr(me, 'ocultar_clave', None)
        self.assertIsNotNone(ocultar, 'falta la función que tapa la clave')
        # Claves inventadas y montadas al ejecutar: en el fichero no queda ninguna cadena con clave literal
        clave = 'pass' + 'word'
        normal = secrets.token_urlsafe(18)
        rara = secrets.token_urlsafe(6) + "@:/%23!'#"
        con_espacios = secrets.token_urlsafe(6) + ' con espacio @ y: /'
        entre_comillas = secrets.token_urlsafe(6) + " con espacio \\' y comilla"
        sitio, sitio_ev = '@127.0.0.1:55432/exp_investigacion', '@127.0.0.1:55432/exp_completa'
        casos = [
            ('postgresql://lector_investigacion:' + normal + sitio, 'postgresql://lector_investigacion:***' + sitio),
            ('postgresql://lector_evaluacion:' + rara + sitio_ev, 'postgresql://lector_evaluacion:***' + sitio_ev),
            ('postgresql://lector_evaluacion:' + con_espacios + sitio_ev,
             'postgresql://lector_evaluacion:***' + sitio_ev),
            (f'host=127.0.0.1 user=lector_evaluacion {clave}={rara} dbname=exp_completa',
             f'host=127.0.0.1 user=lector_evaluacion {clave}=*** dbname=exp_completa'),
            (f"host=127.0.0.1 {clave}='{entre_comillas}' dbname=exp_completa",
             f'host=127.0.0.1 {clave}=*** dbname=exp_completa'),
            ('postgresql://127.0.0.1:55432/exp_completa', 'postgresql://127.0.0.1:55432/exp_completa'),
        ]
        for n, (entrada, esperado) in enumerate(casos):
            with self.subTest(caso=n):
                tapada = ocultar(entrada)
                self.assertEqual(tapada, esperado)
                for secreto in (normal, rara, con_espacios, entre_comillas):
                    self.assertNotIn(secreto, tapada)

    def test_parar_conserva_el_volumen(self):
        self.assertEqual(self.correr('parar', contenedor='running'), 0)
        self.assertEqual(self.mundo.ordenes, [('docker', 'stop', 'mugituz-experimentos')])

    def test_solo_acepta_las_ordenes_fijas(self):
        for argv in (['x'], ['x', 'borrar'], ['x', 'preparar', 'extra'], ['x', 'reservar', '2026-12-10'],
                     ['x', 'conexion'], ['x', 'estado', '--json']):
            with self.subTest(argv=argv):
                self.assertEqual(me.main(argv, self.cfg, lambda _c: Raspberry(self.cfg)), 64)

    def test_ajustes_validos_se_aplican_y_los_demas_paran(self):
        self.cfg.ajustes.write_text(json.dumps({'memoria': '2g', 'cgroup': None, 'puerto': 55440}))
        self.correr('preparar')
        texto = ' '.join(next(o for o in self.mundo.ordenes if o[:2] == ('docker', 'run')))
        self.assertIn('--memory 2g', texto)
        self.assertIn('127.0.0.1:55440:5432', texto)
        self.assertNotIn('--cgroup-parent', texto)
        for malo in ({'imagen': 'otra:latest'}, {'memoria': '2g --privileged'}, {'puerto': 80},
                     {'cgroup': 'system.slice/../x'}, {'cpus': '8'}, ['memoria']):
            with self.subTest(malo=malo):
                self.cfg.ajustes.write_text(json.dumps(malo))
                cfg = me.Config(**{f: getattr(self.cfg, f) for f in ('copias', 'estado', 'ajustes')})
                mundos = []
                self.assertEqual(me.main(['x', 'preparar'], cfg, lambda c: mundos.append(Raspberry(c))), 78)
                self.assertEqual(mundos, [])


class ReglaDeSudo(unittest.TestCase):
    """La regla solo deja órdenes exactas del guion, como as; lo demás queda denegado."""

    def setUp(self):
        self.ruta = RUTA_EXP.parent / 'sudoers'
        self.lineas = [linea for linea in self.ruta.read_text().splitlines()
                       if linea.strip() and not linea.startswith('#')]

    def test_sintaxis_valida_para_visudo(self):
        visudo = shutil.which('visudo') or '/usr/sbin/visudo'
        r = subprocess.run([visudo, '-cf', str(self.ruta)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_solo_ordenes_exactas_como_as(self):
        permisos = {}
        for linea in self.lineas:
            if linea.startswith('Defaults'):
                self.assertEqual(linea, 'Defaults!/usr/local/sbin/mugituz-experimentos env_reset, !setenv')
                continue
            usuario, resto = linea.split(None, 1)
            self.assertTrue(resto.startswith('ALL=(as) NOPASSWD: '), linea)
            ordenes = [o.strip() for o in resto.split('NOPASSWD: ', 1)[1].split(',')]
            for orden in ordenes:
                self.assertRegex(orden, r'^/usr/local/sbin/mugituz-experimentos [a-z-]+$')
                self.assertNotRegex(orden, r'[*?\[\]\\"=]|ALL')
            permisos[usuario] = {o.split()[1] for o in ordenes}
        self.assertEqual(permisos, {'equipo': set(me.ORDENES), 'direccion': {'estado'}})

    def test_el_instalador_valida_la_regla_antes_de_activarla(self):
        texto = (RUTA_EXP.parent / 'instalar.sh').read_text()
        self.assertLess(texto.index('visudo -cf'), texto.index('mv /etc/sudoers.d/.030'))
        self.assertIn('install -o root -g root -m 0755 mugituz_experimentos.py /usr/local/sbin/', texto)
        self.assertIn('-m 0700 /var/lib/mugituz-experimentos', texto)


@unittest.skipUnless(DSN, 'requiere PostgreSQL de pruebas: TEST_DATABASE_URL')
class SQLExperimentos(unittest.TestCase):
    """El SQL del guion sobre PostgreSQL 17 de verdad, en un esquema aparte de la base desechable."""

    ESQUEMA, AJENO = 'exp_prueba', 'exp_prueba_ajeno'
    DIA = dt.date(2026, 12, 10)

    @classmethod
    def setUpClass(cls):
        import psycopg
        from tests.verificar import comprobar_base
        comprobar_base(DSN)
        cls.pg = psycopg
        madrid = ZoneInfo('Europe/Madrid')

        def t(dia, h, m=0, s=0):
            return dt.datetime.combine(dia, dt.time(h, m, s), madrid)
        antes, despues = cls.DIA - dt.timedelta(days=1), cls.DIA + dt.timedelta(days=1)
        # (gps, recepcion, ¿se quita?)
        cls.posiciones = [(t(antes, 23, 59, 59), t(antes, 23, 59, 59), False), (t(cls.DIA, 0), t(cls.DIA, 0), True),
                          (t(cls.DIA, 23, 59, 59), t(cls.DIA, 23, 59, 59), True), (t(despues, 0), t(despues, 0), False),
                          (t(antes, 23, 59), t(cls.DIA, 0, 0, 30), True)]   # recibida ya en el día reservado
        with psycopg.connect(DSN, autocommit=True) as con:
            for esquema in (cls.ESQUEMA, cls.AJENO):
                con.execute(f'DROP SCHEMA IF EXISTS {esquema} CASCADE')
                con.execute(f'CREATE SCHEMA {esquema}')
            con.execute(f'CREATE TABLE {cls.AJENO}.posiciones (vehiculo_id text)')
            con.execute(f'SET search_path = {cls.ESQUEMA}')
            con.execute('CREATE TABLE posiciones (vehiculo_id text, gps_utc timestamptz, recepcion_utc timestamptz)')
            con.execute('CREATE TABLE previsiones (viaje_id text, recepcion_utc timestamptz, llegada_utc timestamptz)')
            con.execute('CREATE TABLE previsiones_actuales (viaje_id text)')
            con.execute('CREATE TABLE otra (momento timestamptz)')
            # Como renfe.viajes_vistos (#537): un tramo por viaje mientras sale en el feed
            con.execute('CREATE TABLE viajes_vistos (operador text, viaje_id text, '
                        'primera_vista_utc timestamptz, ultima_vista_utc timestamptz)')
            con.execute('INSERT INTO viajes_vistos VALUES (%s, %s, %s, %s), (%s, %s, %s, %s), (%s, %s, %s, %s)',
                        ('renfe', 'antes', t(antes, 23, 50), t(antes, 23, 59, 59),
                         'renfe', 'cruza', t(antes, 23, 58), t(cls.DIA, 0, 1),       # termina ya en el día reservado
                         'renfe', 'despues', t(despues, 0), t(despues, 0, 5)))
            # Como legado_dbus: fechas ISO en UTC guardadas como texto, alguna ilegible
            con.execute(f'CREATE TABLE {cls.ESQUEMA}.legado (id text, gps_utc text, hecha_utc text, nota text)')
            u = dt.timezone.utc
            cls.legado = [('a', t(antes, 23, 59).astimezone(u).isoformat(), None, False),
                          ('b', t(cls.DIA, 0, 5).astimezone(u).isoformat(), None, True),            # 23:05Z de la víspera
                          ('c', t(cls.DIA, 23, 30).astimezone(u).strftime('%Y-%m-%dT%H:%M:%SZ'), None, True),
                          ('d', 'ilegible', t(cls.DIA, 12).astimezone(u).isoformat(), True),        # por la otra columna
                          ('e', '2026-13-45T00:00:00', None, False), ('f', None, None, False),
                          ('g', t(despues, 0, 0).astimezone(u).isoformat(), cls.DIA.isoformat(), True)]   # solo fecha: medianoche UTC, ya el día en Madrid
            for id_, gps, hecha, _ in cls.legado:
                con.execute(f'INSERT INTO {cls.ESQUEMA}.legado VALUES (%s, %s, %s, %s)',
                            (id_, gps, hecha, gps))
            for i, (gps, rec, _) in enumerate(cls.posiciones):
                con.execute('INSERT INTO posiciones VALUES (%s, %s, %s)', (str(i), gps, rec))
            # Prevista el día anterior para llegar en el día reservado: también se quita
            con.execute('INSERT INTO previsiones VALUES (%s, %s, %s), (%s, %s, %s)',
                        ('a', t(antes, 22), t(cls.DIA, 0, 10), 'b', t(antes, 22), t(antes, 23)))
            con.execute("INSERT INTO previsiones_actuales VALUES ('a')")
            con.execute('INSERT INTO otra VALUES (%s)', (t(cls.DIA, 12),))
            con.execute(me.sql_quitar_reservados([cls.DIA.isoformat()], esquemas=[cls.ESQUEMA]))
            cls.quitadas = int(con.execute("SELECT current_setting('experimentos.quitadas')").fetchone()[0])
            cls.sin_filtrar = [f[0] for f in con.execute(me.sql_sin_filtrar([cls.ESQUEMA])).fetchall()]
            cls.claves = {rol: f'prueba-{rol}-' + 'k' * 20 for rol in me.LECTORES}
            con.execute(me.sql_roles(cls.claves))
            con.execute(me.sql_esquemas(['lector_investigacion'], esquemas=[cls.ESQUEMA]))
            con.execute(me.SQL_SIN_OBJETOS_GRANDES)

    @classmethod
    def tearDownClass(cls):
        with cls.pg.connect(DSN, autocommit=True) as con:
            con.execute(me.SQL_SIN_OBJETOS_GRANDES.replace('REVOKE EXECUTE', 'GRANT EXECUTE').replace(' FROM PUBLIC',
                                                                                                      ' TO PUBLIC'))
            for esquema in (cls.ESQUEMA, cls.AJENO):
                con.execute(f'DROP SCHEMA IF EXISTS {esquema} CASCADE')

    def filas(self, sql):
        with self.pg.connect(DSN) as con:
            return con.execute(f'SELECT {sql}'.replace('FROM ', f'FROM {self.ESQUEMA}.')).fetchall()

    def test_quita_el_dia_reservado_en_hora_de_madrid_con_sus_bordes(self):
        quedan = {r[0] for r in self.filas('vehiculo_id FROM posiciones')}
        self.assertEqual(quedan, {str(i) for i, (_, _, quitar) in enumerate(self.posiciones) if not quitar})
        self.assertEqual([r[0] for r in self.filas('viaje_id FROM previsiones')], ['b'])
        self.assertEqual(self.quitadas, 4 + 4 + 1)

    def test_quita_los_tramos_de_viajes_vistos_que_tocan_el_dia_reservado(self):
        self.assertEqual({r[0] for r in self.filas('viaje_id FROM viajes_vistos')}, {'antes', 'despues'})
        self.assertNotIn(f'{self.ESQUEMA}.viajes_vistos.primera_vista_utc', self.sin_filtrar)
        self.assertNotIn(f'{self.ESQUEMA}.viajes_vistos.ultima_vista_utc', self.sin_filtrar)

    def test_quita_tambien_las_fechas_en_texto_del_legado(self):
        quedan = {r[0] for r in self.filas('id FROM legado')}
        self.assertEqual(quedan, {id_ for id_, *_, quitar in self.legado if not quitar})

    def test_vacia_el_estado_operativo_y_deja_las_otras_tablas(self):
        self.assertEqual(self.filas('count(*) FROM previsiones_actuales'), [(0,)])
        self.assertEqual(self.filas('count(*) FROM otra'), [(1,)])
        self.assertEqual(self.sin_filtrar, [f'{self.ESQUEMA}.otra.momento'])

    def test_lector_solo_lee_aunque_quite_el_modo_de_solo_lectura(self):
        with self.pg.connect(DSN, user='lector_investigacion', password=self.claves['lector_investigacion'],
                             autocommit=True) as con:
            con.execute(f'SELECT count(*) FROM {self.ESQUEMA}.posiciones').fetchone()
            con.execute('SET default_transaction_read_only = off')
            for sql in (f'DELETE FROM {self.ESQUEMA}.posiciones', f'CREATE TABLE {self.ESQUEMA}.intruso (id int)',
                        f'UPDATE {self.ESQUEMA}.otra SET momento = now()', f'SELECT * FROM {self.AJENO}.posiciones',
                        "SELECT lo_from_bytea(0, '\\x00'::bytea)", 'SELECT lo_create(0)', 'SELECT lo_creat(-1)',
                        'SELECT lo_unlink(1)'):
                with self.subTest(sql=sql), self.assertRaises(self.pg.errors.InsufficientPrivilege):
                    con.execute(sql)

    def test_roles_sin_privilegios_y_en_solo_lectura(self):
        with self.pg.connect(DSN, autocommit=True) as con:
            filas = con.execute('SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolconfig '
                                'FROM pg_roles WHERE rolname = ANY(%s)', (list(me.LECTORES),)).fetchall()
        self.assertEqual(len(filas), 2)
        for nombre, *privilegios, config in filas:
            with self.subTest(nombre):
                self.assertFalse(any(privilegios))
                self.assertIn('default_transaction_read_only=on', config)



# --------------------------------------------------------------------------- MOTIS de pruebas (#492)

from plataforma.despliegue.experimentos.motis import comparar as mc, datos as md, muestra as mm  # noqa: E402

RUTA_MOTIS_SH = Path(md.__file__).resolve().parent / 'motis.sh'


def _gtfs(ruta, ficheros):
    with zipfile.ZipFile(ruta, 'w') as z:
        for nombre, texto in ficheros.items():
            z.writestr(nombre, texto)


def _leer_zip(ruta, nombre):
    with zipfile.ZipFile(ruta) as z:
        return list(csv.DictReader(io.TextIOWrapper(z.open(nombre), encoding='utf-8')))


class RecorteMotis(unittest.TestCase):
    """MOTIS recibe los mismos viajes que «Ir»: solo la parte dentro de Gipuzkoa (#492)."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        _gtfs(self.dir / 'o.zip', {
            'agency.txt': 'agency_id,agency_name,agency_url,agency_timezone\nR,Renfe,https://x,Europe/Madrid\n',
            'stops.txt': ('stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station   \n'
                          'EST,Estación,43.31,-1.98,1,\n'
                          'A  ,Donostia,43.317,-1.977,0,EST\n'
                          'B,Irun,43.339,-1.789,0,\n'
                          'M,Madrid,40.40,-3.69,0,\n'
                          'S,Sin hora,43.30,-1.90,0,\n'),
            'routes.txt': 'route_id,route_short_name,route_type\nC1  ,C1  ,2\nX,X,2\n',
            'trips.txt': 'route_id,service_id,trip_id,shape_id\nC1,L,t1,sh\nX,L,t2,sh\n',
            'stop_times.txt': ('trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                               't1,08:00:00,08:00:00,M,1\nt1,13:00:00,13:01:00,A,2\nt1,,,S,3\n'
                               't1,13:30:00,,B,4\n'
                               't2,07:00:00,07:00:00,M,1\nt2,12:00:00,12:00:00,B,2\n'),
            'calendar.txt': 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                            'L,1,1,1,1,1,0,0,20261201,20261231\n',
            'shapes.txt': 'shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\nsh,43,-2,1\n'})

    def test_misma_zona_que_ir(self):
        from plataforma.red_multimodal.red import ZONA_GIPUZKOA
        self.assertEqual(md.ZONA, ZONA_GIPUZKOA)

    def test_recorta_a_la_zona_como_ir(self):
        r = md.recortar(self.dir / 'o.zip', self.dir / 'r.zip')
        self.assertEqual(r['viajes'], 1)                     # t2 solo tiene una parada dentro
        horas = _leer_zip(self.dir / 'r.zip', 'stop_times.txt')
        self.assertEqual([(h['stop_id'], h['arrival_time'], h['departure_time']) for h in horas],
                         [('A', '13:00:00', '13:01:00'), ('B', '13:30:00', '13:30:00')])
        paradas = {p['stop_id']: p for p in _leer_zip(self.dir / 'r.zip', 'stops.txt')}
        self.assertEqual(set(paradas), {'A', 'B', 'EST'})    # sin Madrid ni la parada sin hora; con su estación
        self.assertEqual(paradas['A']['parent_station'], 'EST')
        self.assertEqual([x['route_id'] for x in _leer_zip(self.dir / 'r.zip', 'routes.txt')], ['C1'])
        self.assertNotIn('shape_id', _leer_zip(self.dir / 'r.zip', 'trips.txt')[0])
        with zipfile.ZipFile(self.dir / 'r.zip') as z:
            self.assertNotIn('shapes.txt', z.namelist())
            self.assertIn('calendar.txt', z.namelist())

    def test_sin_viajes_en_la_zona_no_escribe_nada(self):
        self.assertIsNone(md.recortar(self.dir / 'o.zip', self.dir / 'r.zip', zona=(0, 1, 0, 1)))
        self.assertFalse((self.dir / 'r.zip').exists())

    def test_config_solo_local_y_sin_extras(self):
        cfg = md.config_yml(Path('/d/o.pbf'), {'lurraldebus_pesa': Path('/d/p.zip')}, dt.date(2026, 12, 20), 9)
        self.assertIn('  host: 127.0.0.1\n', cfg)
        self.assertNotIn('0.0.0.0', cfg)
        self.assertNotIn('tiles', cfg)
        self.assertIn('geocoding: false', cfg)
        self.assertIn('    lurraldebus-pesa:\n', cfg)          # MOTIS rechaza «_» en el identificador
        self.assertIn('first_day: 2026-12-20', cfg)


class GuionMotis(unittest.TestCase):
    """Versión fija con su suma, tope propio, solo 127.0.0.1 y nada permanente (#492)."""

    def test_version_fija_tope_y_sin_servicio_permanente(self):
        texto = RUTA_MOTIS_SH.read_text(encoding='utf-8')
        self.assertIn('VERSION=v2.11.4', texto)
        self.assertIn('SHA256=76f41df5bb4db14ccd163dad0a23dd85bebbb9f21a9736834e9b3d4201080f3b', texto)
        self.assertIn('sha256sum -c', texto)
        self.assertIn('MemoryMax=$TOPE', texto)
        self.assertIn('TOPE=2G', texto)
        self.assertIn('Nice=19', texto)
        self.assertNotIn('enable', texto)
        self.assertNotIn('linger', texto)
        self.assertEqual(md.PUERTO, int(re.search(r'^PUERTO=(\d+)$', texto, re.M).group(1)))

    def test_sintaxis_del_guion(self):
        subprocess.run(['sh', '-n', str(RUTA_MOTIS_SH)], check=True)


def _op(salida, llegada, pie=0, tr=0, veh=1):
    """``pie`` en minutos andando (lo que se compara); los metros, a 75 m/min."""
    return mc.Opcion(salida, llegada, pie * 75, tr, veh, ['1'] * veh, pie)


class DiscrepanciasMotis(unittest.TestCase):
    """Los cuatro tipos de la orden #492, con sus umbrales."""

    def tipos(self, ir, motis, **umbrales):
        return [t for t, _g, _e in mc.discrepancias(ir, motis, mc.Umbrales(**umbrales))]

    def test_iguales_no_discrepan(self):
        self.assertEqual(self.tipos([_op(500, 520, 4)], [_op(500, 520, 4)]), [])
        self.assertEqual(self.tipos([], []), [])

    def test_sin_viaje_en_los_dos_sentidos_y_arriba(self):
        self.assertEqual(self.tipos([], [_op(500, 520)]), ['sin_viaje'])
        self.assertEqual(self.tipos([_op(500, 520)], []), ['sin_viaje'])
        self.assertEqual(mc.discrepancias([], [_op(500, 520)])[0][1], mc.SIN_VIAJE)

    def test_sin_viaje_dice_la_espera_y_lo_lejano_pesa_menos(self):
        cerca = mc.discrepancias([], [_op(500, 520, 4)], pedida=490)[0]
        lejos = mc.discrepancias([], [_op(1500, 1520, 4)], pedida=490)[0]
        self.assertIn('sale 0 h 10 min después', cerca[2])
        self.assertIn('16 h 50 min', lejos[2])
        self.assertGreater(cerca[1], lejos[1])
        self.assertIn('anda 4 min', mc.discrepancias([_op(500, 520, 4)], [], pedida=500)[0][2])

    def test_llegada_tarde_desde_el_umbral(self):
        self.assertEqual(self.tipos([_op(500, 535)], [_op(500, 520)]), ['llegada_tarde'])
        self.assertEqual(self.tipos([_op(500, 534)], [_op(500, 520)]), [])
        self.assertEqual(self.tipos([_op(500, 534)], [_op(500, 520)], llegada=10), ['llegada_tarde'])

    def test_anda_mas_solo_con_llegada_parecida(self):
        self.assertEqual(self.tipos([_op(500, 520, 12)], [_op(500, 524, 5)]), ['anda_mas'])
        self.assertEqual(self.tipos([_op(500, 520, 12)], [_op(500, 526, 5)]), [])   # llega 6 min después
        self.assertEqual(self.tipos([_op(500, 520, 9)], [_op(500, 520, 5)]), [])    # 4 min < 5

    def test_mas_transbordos_sin_ganar_nada(self):
        self.assertEqual(self.tipos([_op(500, 520, 4, tr=1, veh=2)], [_op(500, 522, 5)]), ['mas_transbordos'])
        self.assertEqual(self.tipos([_op(500, 520, 4, tr=1, veh=2)], [_op(500, 522, 8)]), [])  # anda 4 min más

    def test_la_primera_es_la_de_la_app(self):
        """Orden de ``ordenarOpciones`` (viaje.js): llegada, transbordos, solo andando, salida más tarde, a pie."""
        tramo = lambda l: {'tipo': 'viaje', 'linea': l}
        r = {'itinerarios': [
            {'salida': '08:00', 'llegada': '08:40', 'caminando_m': 100, 'transbordos': 1, 'vehiculos': 2,
             'tramos': [tramo('A'), tramo('B')]},
            {'salida': '08:10', 'llegada': '08:40', 'caminando_m': 100, 'transbordos': 0, 'vehiculos': 1,
             'tramos': [tramo('C')]},
            {'salida': '08:20', 'llegada': '08:40', 'caminando_m': 900, 'transbordos': 0, 'vehiculos': 1,
             'tramos': [tramo('D')]},
            {'salida': '08:00', 'llegada': '24:10', 'caminando_m': 0, 'transbordos': 0, 'vehiculos': 1,
             'tramos': [tramo('E')]}]}
        r['itinerarios'][0]['tramos'].insert(0, {'tipo': 'pie', 'minutos': 7, 'metros': 100})
        ops = mc.opciones_ir(r)
        self.assertEqual([o.lineas for o in ops], [['D'], ['C'], ['A', 'B'], ['E']])
        self.assertEqual(ops[2].pie_min, 7)                     # de los tramos a pie
        self.assertEqual(ops[0].pie_min, 12)                    # sin tramos a pie: 900 m a 75 m/min
        self.assertEqual(ops[-1].llegada, 24 * 60 + 10)

    def test_motis_horas_locales_y_metros_a_pie(self):
        r = {'itineraries': [{'startTime': '2026-12-21T07:20:00Z', 'endTime': '2026-12-21T23:39:00Z', 'transfers': 1,
                              'legs': [{'mode': 'WALK', 'distance': 42.4, 'duration': 300},
                                       {'mode': 'BUS', 'routeShortName': '29'},
                                       {'mode': 'WALK', 'distance': 0, 'duration': 120},
                                       {'mode': 'WALK', 'distance': 100, 'duration': 90},
                                       {'mode': 'RAIL', 'displayName': 'C1'}]}],
             'direct': [{'startTime': '2026-12-21T07:15:00Z', 'endTime': '2026-12-21T08:15:00Z',
                         'legs': [{'mode': 'WALK', 'distance': 4000, 'duration': 3600}]}]}
        ops = mc.opciones_motis(r, dt.date(2026, 12, 21))
        # los minutos andando cuentan la duración (no los metros) y no los cambios de 0 m en la misma parada
        self.assertEqual([(o.salida, o.llegada, o.pie_m, o.pie_min, o.transbordos, o.lineas) for o in ops],
                         [(8 * 60 + 15, 9 * 60 + 15, 4000, 60, 0, []),
                          (8 * 60 + 20, 24 * 60 + 39, 142, 6, 1, ['29', 'C1'])])


class ConsultasMotis(unittest.TestCase):

    def respuesta(self, cuerpo):
        r = unittest.mock.MagicMock()
        r.__enter__.return_value = io.BytesIO(json.dumps(cuerpo).encode())
        return r

    def error(self, codigo, cabeceras=None):
        import urllib.error
        return urllib.error.HTTPError('u', codigo, 'x', cabeceras or {}, None)

    def test_reintenta_503_con_retry_after_y_429(self):
        esperas, salidas = [], [self.error(503, {'Retry-After': '7'}), self.error(429), self.respuesta({'ok': 1})]

        def abrir(_req, timeout):
            s = salidas.pop(0)
            if isinstance(s, Exception):
                raise s
            return s
        self.assertEqual(mc.pedir_json('http://x', esperar=esperas.append, abrir=abrir), ({'ok': 1}, None))
        self.assertEqual(esperas, [7, 30])

    def test_se_rinde_y_404_aborta(self):
        def siempre(codigo):
            def abrir(_req, timeout):
                raise self.error(codigo)
            return abrir
        self.assertEqual(mc.pedir_json('http://x', intentos=3, esperar=lambda s: None, abrir=siempre(503)),
                         (None, 'sin respuesta tras reintentos'))
        with self.assertRaises(mc.Abortar):          # con coordenadas «Ir» no da 404: URL o puerto equivocados
            mc.pedir_json('http://x', abrir=siempre(404))
        self.assertEqual(mc.pedir_json('http://x', abrir=siempre(500)), (None, 'HTTP 500'))

    def test_cortes_de_red_son_error_del_viaje(self):
        import http.client
        for exc in (ConnectionResetError(), http.client.RemoteDisconnected('x'), http.client.IncompleteRead(b''),
                    TimeoutError()):
            def abrir(_req, timeout, exc=exc):
                raise exc
            with self.subTest(type(exc).__name__):
                datos, error = mc.pedir_json('http://x', abrir=abrir)
                self.assertIsNone(datos)
                self.assertEqual(error, type(exc).__name__)

    def test_lo_hecho_se_guarda_aunque_se_corte(self):
        v = {'id': 'X', 'origen_lat': 1, 'origen_lon': 1, 'destino_lat': 2, 'destino_lon': 2, 'fecha': '2026-12-21',
             'hora': '08:00', 'modo': 'salir'}
        guardados, llamadas = [], []

        def pedir(url):
            llamadas.append(url)
            if len(llamadas) > 2:
                raise mc.Abortar('404')
            return {'itinerarios': []} if 'planificar' in url else {'itineraries': []}, None
        with self.assertRaises(mc.Abortar):
            mc.comparar([v, dict(v, id='Y')], 'http://ir', pedir=pedir, pausa=0, avisar=lambda s: None,
                        guardar=lambda r: guardados.append([x['viaje']['id'] for x in r]))
        self.assertEqual(guardados[-1], ['X'])                  # el primero quedó escrito antes de parar

    def test_orden_por_hora_como_hora(self):
        base = {'origen_lat': 1, 'origen_lon': 1, 'destino_lat': 2, 'destino_lon': 2, 'fecha': '2026-12-21'}
        viajes = mc.validar([dict(base, id='B', hora='10:00'), dict(base, id='A', hora='9:05')])
        self.assertEqual(viajes[1]['hora'], '09:05')
        vistos = []
        mc.comparar(viajes, 'http://ir', pausa=0, avisar=lambda s: vistos.append(s.split()[1]),
                    pedir=lambda u: ({'itinerarios': []} if 'planificar' in u else {'itineraries': []}, None))
        self.assertEqual(vistos, ['A', 'B'])

    def test_servicios_que_no_son_los_esperados_abortan(self):
        with self.assertRaises(mc.Abortar):
            mc.comprobar_servicios('http://ir', 'http://m', pedir=lambda u: ({'otra': 'cosa'}, None))
        with self.assertRaises(mc.Abortar):
            mc.comprobar_servicios('http://ir', 'http://m',
                                   pedir=lambda u: ({'redes_en_memoria': []}, None) if 'estado' in u else (None, 'x'))
        mc.comprobar_servicios('http://ir', 'http://m', pedir=lambda u: ({'redes_en_memoria': []}, None))

    def test_a_pie_total_de_la_api_incluye_los_accesos(self):
        r = {'itinerarios': [{'salida': '08:00', 'llegada': '08:30', 'caminando_m': 300, 'transbordos': 0,
                              'vehiculos': 1, 'a_pie_total_s': 540,
                              'tramos': [{'tipo': 'pie', 'minutos': 4}, {'tipo': 'acceso', 'minutos': 3},
                                         {'tipo': 'viaje', 'linea': 'E1'}]}]}
        self.assertEqual(mc.opciones_ir(r)[0].pie_min, 9)
        del r['itinerarios'][0]['a_pie_total_s']
        self.assertEqual(mc.opciones_ir(r)[0].pie_min, 7)

    def test_urls_como_la_app_y_hora_local(self):
        v = {'origen_lat': '43.3', 'origen_lon': '-1.9', 'destino_lat': '43.2', 'destino_lon': '-2.0',
             'fecha': '2026-12-21', 'hora': '08:15', 'modo': 'salir'}
        self.assertIn('opciones=3', mc.url_ir('http://ir/', v))
        self.assertIn('hora=08%3A15', mc.url_ir('http://ir/', v))
        self.assertIn('time=2026-12-21T08%3A15%3A00%2B01%3A00', mc.url_motis('http://m', v))
        self.assertIn('arriveBy=false', mc.url_motis('http://m', v))
        self.assertIn('maxPreTransitTime=1800', mc.url_motis('http://m', v, {'maxPreTransitTime': '1800'}))

    def test_limites_a_pie_alineados_con_ir(self):
        from plataforma.planificador import raptor
        from plataforma.red_multimodal import red
        acceso = raptor.RADIO_ACCESO_M * red.RODEO / red.VELOCIDAD_PIE + red.MARGEN_TRANSBORDO_S
        self.assertAlmostEqual(int(mc.ALINEADO_CON_IR['maxPreTransitTime']), acceso, delta=30)
        self.assertEqual(mc.ALINEADO_CON_IR['maxPostTransitTime'], mc.ALINEADO_CON_IR['maxPreTransitTime'])
        self.assertEqual(float(mc.ALINEADO_CON_IR['pedestrianSpeed']), red.VELOCIDAD_PIE)
        self.assertEqual(int(mc.ALINEADO_CON_IR['maxDirectTime']), raptor.ANDAR_MAX_S)

    def test_llegar_a_no_se_pide_a_ir(self):
        pedidas = []
        v = {'id': 'X', 'origen_lat': 1, 'origen_lon': 1, 'destino_lat': 2, 'destino_lon': 2, 'fecha': '2026-12-21',
             'hora': '08:00', 'modo': 'llegar'}
        r = mc.comparar([v], 'http://ir', pedir=lambda u: pedidas.append(u), avisar=lambda s: None)
        self.assertEqual(pedidas, [])
        self.assertIn('llegar a', r[0]['error'])

    def test_reclasificar_sin_preguntar_a_ir(self):
        guardado = [{'viaje': {'id': 'X', 'fecha': '2026-12-21', 'hora': '08:00', 'origen_lat': 1, 'origen_lon': 1,
                               'destino_lat': 2, 'destino_lon': 2}, 'error': None, 'discrepancias': [],
                     'ir': [_op(480, 520, 12).__dict__ | {'pie_min': 0}], 'motis': [_op(480, 518, 4).__dict__]}]
        r = mc.reclasificar(guardado, mc.Umbrales())
        self.assertEqual([t for t, _g, _e in r[0]['discrepancias']], ['anda_mas'])   # 900 m de «Ir» = 12 min
        pedidas = []
        mc.reclasificar(guardado, mc.Umbrales(), 'http://m', {'k': 'v'},
                        pedir=lambda u: (pedidas.append(u), ({}, None))[1])
        self.assertEqual(len(pedidas), 1)
        self.assertIn('k=v', pedidas[0])
        self.assertEqual([t for t, _g, _e in guardado[0]['discrepancias']], ['sin_viaje'])

    def test_informe_ordenado_por_gravedad(self):
        def res(i, d):
            return {'viaje': {'id': i, 'fecha': '2026-12-21', 'hora': '08:00', 'comarca_origen': 'Goierri'},
                    'ir': [], 'motis': [], 'error': None, 'discrepancias': d}
        md_ = mc.informe([res('B', [('llegada_tarde', 20, 'x')]), res('A', [('sin_viaje', mc.SIN_VIAJE, 'y')]),
                          res('C', [('anda_mas', 40, 'z')])])
        filas = [l for l in md_.splitlines() if re.match(r'^\| \d+ \|', l)]
        self.assertEqual([f.split('|')[2].strip()[0] for f in filas], ['A', 'C', 'B'])
        self.assertIn('| Goierri | 1 | 1 | 1 | 0 |', md_)


class MuestraMotis(unittest.TestCase):
    """Muestra al azar por las nueve comarcas, con mínimo por comarca y repetible (#492)."""

    PARADAS = {'campos': ['id', 'nombre', 'municipio', 'lat', 'lon', 'grupo', 'tipo'],
               'paradas': [[f'p{i}', f'P{i}', m, la, lo, 'bus', 'bus'] for i, (m, la, lo) in enumerate([
                   ('Irun', 43.338, -1.789), ('Lezo', 43.320, -1.899), ('Donostia', 43.318, -1.981),
                   ('Hernani', 43.266, -1.976), ('Tolosa', 43.135, -2.078), ('Zarautz', 43.284, -2.170),
                   ('Beasain', 43.047, -2.201), ('Eibar', 43.184, -2.472), ('Arrasate', 43.064, -2.490),
                   ('Ermua', 43.187, -2.502), (None, 43.2, -2.0)])]}

    def test_cada_municipio_en_una_sola_comarca(self):
        todos = [m for ms in mm.COMARCAS.values() for m in ms]
        self.assertEqual(len(todos), len(set(todos)))
        self.assertEqual(len(mm.COMARCAS), 9)

    def test_minimo_por_comarca_mitad_dentro_y_repetible(self):
        dias = mm.dias_de_muestra(dt.date(2026, 12, 20))
        viajes = mm.aleatoria(self.PARADAS, por_comarca=6, semilla=1, dias=dias)
        self.assertEqual(viajes, mm.aleatoria(self.PARADAS, por_comarca=6, semilla=1, dias=dias))
        por = {}
        for v in viajes:
            por.setdefault(v['comarca_origen'], []).append(v)
        self.assertEqual({c: len(l) for c, l in por.items()}, {c: 6 for c in mm.COMARCAS})
        for c, l in por.items():
            self.assertEqual(sum(v['comarca_destino'] == c for v in l), 3)
        self.assertTrue({v['fecha'] for v in viajes} <= {f for _t, f, _p in dias})
        self.assertEqual(len({v['id'] for v in viajes}), len(viajes))

    def test_comarca_sin_paradas_es_un_error(self):
        with self.assertRaises(ValueError):
            mm.aleatoria({'campos': self.PARADAS['campos'], 'paradas': self.PARADAS['paradas'][:3]})

    def test_tuberias_y_csv_que_lee_comparar(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        (d / 'v.txt').write_text('1|08:15|Txara II|43.314034,-1.95581|Gros|43.32349,-1.97462\n', encoding='utf-8')
        viajes = mm.tuberias(d / 'v.txt', '2026-12-21', self.PARADAS)
        buf = io.StringIO()
        mm.escribir(viajes, buf)
        (d / 'v.csv').write_text(buf.getvalue(), encoding='utf-8')
        leidos = mc.leer_viajes(d / 'v.csv')
        self.assertEqual((leidos[0]['id'], leidos[0]['hora'], leidos[0]['comarca_origen']), ('M1', '08:15', 'Donostialdea'))

    def test_dias_desde_dos_fechas_de_partida(self):
        """La muestra no caduca: los días salen de ``--desde``, dentro de la semana que acepta «Ir»."""
        for desde in (dt.date(2026, 12, 20), dt.date(2027, 3, 3)):
            with self.subTest(desde=desde):
                dias = mm.dias_de_muestra(desde)
                fechas = [dt.date.fromisoformat(f) for _t, f, _p in dias]
                self.assertTrue(all(desde < f <= desde + dt.timedelta(days=7) for f in fechas))
                tipos = [t for t, _f, _p in dias]
                self.assertEqual(tipos, ['laborable', 'laborable', 'sabado', 'domingo'])
                self.assertEqual([f.weekday() for f in fechas[2:]], [5, 6])
                self.assertTrue(all(f.weekday() < 5 for f in fechas[:2]))
        self.assertNotEqual(mm.dias_de_muestra(dt.date(2026, 12, 20)), mm.dias_de_muestra(dt.date(2027, 3, 3)))

    def test_festivo_con_el_calendario_de_la_red(self):
        from plataforma.red_de_transporte.calendario import Calendario, tipo_semana
        inicio = dt.date(2026, 11, 23)
        viajes = {}
        for i in range(40):
            d = inicio + dt.timedelta(days=i)
            viajes[d] = {'L': 3000, 'S': 2600, 'D': 1900}[tipo_semana(d)]
        viajes[dt.date(2026, 12, 25)] = 1500                    # viernes con servicio de domingo
        dias = mm.dias_de_muestra(dt.date(2026, 12, 20), Calendario(viajes))
        self.assertIn(('festivo', '2026-12-25', 0.5), dias)
        self.assertIn(('domingo', '2026-12-27', 0.5), dias)
        self.assertNotIn('2026-12-25', [f for t, f, _p in dias if t == 'laborable'])
        for i in range(7):
            d = dt.date(2026, 12, 20) + dt.timedelta(days=i)
            self.assertEqual(mm.tipo_semana(d), tipo_semana(d))

    def test_viajes_por_dia_del_gtfs(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        _gtfs(d / 'g.zip', {
            'trips.txt': 'route_id,service_id,trip_id\nr,L,1\nr,L,2\nr,D,3\n',
            'calendar.txt': 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                            'L,1,1,1,1,1,0,0,20261201,20261231\nD,0,0,0,0,0,0,1,20261201,20261231\n',
            'calendar_dates.txt': 'service_id,date,exception_type\nL,20261225,2\nD,20261225,1\n'})
        n = mm.viajes_por_dia(d / 'g.zip', dt.date(2026, 12, 24), dt.date(2026, 12, 27))
        self.assertEqual(n, {dt.date(2026, 12, 24): 2, dt.date(2026, 12, 25): 1, dt.date(2026, 12, 26): 0,
                             dt.date(2026, 12, 27): 1})


class EntradaMotis(unittest.TestCase):
    """La lista de viajes se lee de CSV o JSON y se valida entera antes de preguntar a nadie (#492)."""

    BUENO = {'id': 'V1', 'origen_lat': '43.31', 'origen_lon': '-1.95', 'destino_lat': '43.32', 'destino_lon': '-1.97',
             'fecha': '2026-12-21', 'hora': '8:15', 'modo': 'salir'}

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def test_json_lista_y_objeto_con_viajes(self):
        (self.dir / 'l.json').write_text(json.dumps([self.BUENO]), encoding='utf-8')
        (self.dir / 'o.json').write_text(json.dumps({'viajes': [self.BUENO]}), encoding='utf-8')
        for nombre in ('l.json', 'o.json'):
            with self.subTest(nombre):
                v = mc.leer_viajes(self.dir / nombre)
                self.assertEqual((v[0]['id'], v[0]['hora']), ('V1', '08:15'))

    def test_errores_de_entrada_dicen_la_fila(self):
        malos = {'faltan destino_lat': dict(self.BUENO, destino_lat=''),
                 'fecha «21/12/2026»': dict(self.BUENO, fecha='21/12/2026'),
                 'hora «25:00»': dict(self.BUENO, hora='25:00'),
                 'origen_lon «x»': dict(self.BUENO, origen_lon='x'),
                 'origen_lat fuera de rango': dict(self.BUENO, origen_lat='95'),
                 'modo «ir»': dict(self.BUENO, modo='ir')}
        for mensaje, fila in malos.items():
            with self.subTest(mensaje), self.assertRaises(mc.EntradaMala) as e:
                mc.validar([self.BUENO, dict(fila, id='V2')])
            self.assertIn('fila 2 (V2)', str(e.exception))
            self.assertIn(mensaje, str(e.exception))
        for contenido in ('{no es json', '{"otra": 1}', '[]'):
            (self.dir / 'm.json').write_text(contenido, encoding='utf-8')
            with self.subTest(contenido), self.assertRaises(mc.EntradaMala):
                mc.leer_viajes(self.dir / 'm.json')

    def test_entrada_mala_para_sin_preguntar_ni_escribir(self):
        (self.dir / 'v.json').write_text(json.dumps([self.BUENO, dict(self.BUENO, hora='mañana')]), encoding='utf-8')
        with unittest.mock.patch.object(mc, 'pedir_json') as pedir, \
                unittest.mock.patch('sys.stderr', new_callable=io.StringIO):
            codigo = mc.main([str(self.dir / 'v.json'), '--ir', 'http://ir', '--salida', str(self.dir / 'inf')])
        self.assertEqual(codigo, 2)
        pedir.assert_not_called()
        self.assertFalse((self.dir / 'inf.json').exists())

    def test_aviso_si_casi_todo_es_error_o_sin_viaje(self):
        r = [{'viaje': {'id': str(i), 'fecha': '2026-12-21', 'hora': '08:00'}, 'ir': [], 'motis': [],
              'error': 'HTTP 422' if i else None, 'discrepancias': []} for i in range(3)]
        self.assertIn('**Aviso**', mc.informe(r))
        self.assertNotIn('**Aviso**', mc.informe(r[:1]))


if __name__ == '__main__':
    unittest.main()
