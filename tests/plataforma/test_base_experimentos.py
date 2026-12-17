"""Base de experimentos (#91): solo la copia verificada, fuera de producción, en solo lectura y sin los días reservados."""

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
        self.assertEqual(self.quitadas, 4 + 4)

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



if __name__ == '__main__':
    unittest.main()
