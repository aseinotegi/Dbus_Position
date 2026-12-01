import os
import secrets
import tempfile
import unittest
from pathlib import Path

from plataforma.persistencia.permisos import ROLES, configurar
from tests.verificar import comprobar_base

DSN = os.environ.get('TEST_DATABASE_URL')


@unittest.skipUnless(DSN, 'requiere PostgreSQL de pruebas: TEST_DATABASE_URL')
class TestPermisos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from plataforma.persistencia.postgres import inicializar
        comprobar_base(DSN)
        cls.pg = psycopg
        inicializar(DSN)
        cls.secretos = {r: secrets.token_urlsafe(36) for r in ROLES}
        with tempfile.TemporaryDirectory() as carpeta:
            for rol, clave in cls.secretos.items():
                (Path(carpeta) / rol).write_text(clave)
            with psycopg.connect(DSN) as con:
                configurar(con, carpeta)
                configurar(con, carpeta)

    def conectar(self, rol):
        return self.pg.connect(DSN, user=rol, password=self.secretos[rol], autocommit=True)

    def test_api_no_puede_escribir_ni_crear_aunque_desactive_read_only(self):
        with self.conectar('lector') as con:
            con.execute('SET default_transaction_read_only=off')
            con.execute('SELECT * FROM dbus.posiciones LIMIT 1')
            for consulta in ('DELETE FROM dbus.posiciones', 'CREATE TABLE dbus.intruso(id int)',
                             'CREATE TABLE public.intruso(id int)', 'CREATE TEMP TABLE intruso(id int)'):
                with self.subTest(consulta=consulta), self.assertRaises(self.pg.errors.InsufficientPrivilege):
                    con.execute(consulta)

    def test_ingesta_solo_escribe_en_su_esquema_sin_borrar(self):
        with self.conectar('ingesta_dbus') as con:
            con.execute("INSERT INTO dbus.consultas(operador,feed,recepcion_utc,estado) VALUES ('test','test',now(),'ok')")
            for consulta in ('SELECT * FROM renfe.posiciones', 'DELETE FROM dbus.consultas',
                             'DROP TABLE dbus.consultas', 'CREATE TABLE dbus.intruso(id int)'):
                with self.subTest(consulta=consulta), self.assertRaises(self.pg.errors.InsufficientPrivilege):
                    con.execute(consulta)

    def test_roles_sin_superusuario_y_tablas_futuras_legado_legibles(self):
        with self.pg.connect(DSN, autocommit=True) as con:
            roles = con.execute('SELECT rolsuper,rolcreaterole,rolbypassrls FROM pg_roles WHERE rolname=ANY(%s)',
                                (list(ROLES),)).fetchall()
            self.assertEqual(len(roles), len(ROLES))
            self.assertTrue(all(not any(r) for r in roles))
            con.execute('CREATE TABLE IF NOT EXISTS legado_dbus.test_permisos(id int)')
        with self.conectar('lector') as con:
            con.execute('SELECT * FROM legado_dbus.test_permisos')
