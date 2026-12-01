"""Roles de ejecución separados del propietario de los datos. Solo lo ejecuta preparar-bd."""

from pathlib import Path
from ..ingesta.servicios import ESQUEMAS, SERVICIOS

ROLES_INGESTA = {f'ingesta_{s}': s for s in (*SERVICIOS, 'respaldo')}
ROLES = ('lector', 'copias', *ROLES_INGESTA)


def configurar(con, directorio):
    from psycopg import sql
    secretos = {r: (Path(directorio) / r).read_text(encoding='utf-8').strip() for r in ROLES}
    if any(len(s) < 32 for s in secretos.values()):
        raise ValueError('Se requieren secretos distintos de al menos 32 caracteres por rol')
    if len(set(secretos.values())) != len(secretos):
        raise ValueError('Los roles no pueden compartir contraseña')
    for rol, secreto in secretos.items():
        if not con.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (rol,)).fetchone():
            con.execute(sql.SQL('CREATE ROLE {}').format(sql.Identifier(rol)))
        con.execute(sql.SQL('ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEROLE NOREPLICATION NOBYPASSRLS {} PASSWORD {}')
                    .format(sql.Identifier(rol), sql.SQL('CREATEDB' if rol == 'copias' else 'NOCREATEDB'),
                            sql.Literal(secreto)))
    bd = con.execute('SELECT current_database()').fetchone()[0]
    con.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(sql.Identifier(bd)))
    for rol in ROLES:
        con.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(sql.Identifier(bd), sql.Identifier(rol)))
    con.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
    con.execute('CREATE SCHEMA IF NOT EXISTS legado_dbus')
    for esquema in (*ESQUEMAS, 'legado_dbus'):
        ident = sql.Identifier(esquema)
        con.execute(sql.SQL('REVOKE ALL ON SCHEMA {} FROM PUBLIC').format(ident))
        for rol in ROLES:
            rid = sql.Identifier(rol)
            con.execute(sql.SQL('REVOKE ALL ON SCHEMA {} FROM {}').format(ident, rid))
            con.execute(sql.SQL('REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM {}').format(ident, rid))
            con.execute(sql.SQL('REVOKE ALL ON ALL SEQUENCES IN SCHEMA {} FROM {}').format(ident, rid))
            propios = ROLES_INGESTA.get(rol) == esquema
            if rol not in ('lector', 'copias') and not propios:
                continue
            con.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(ident, rid))
            permisos = sql.SQL('SELECT, INSERT, UPDATE' if propios else 'SELECT')
            con.execute(sql.SQL('GRANT {} ON ALL TABLES IN SCHEMA {} TO {}').format(permisos, ident, rid))
            con.execute(sql.SQL('ALTER DEFAULT PRIVILEGES IN SCHEMA {} GRANT {} ON TABLES TO {}')
                        .format(ident, permisos, rid))
            secuencias = sql.SQL('USAGE, SELECT' if propios else 'SELECT')
            con.execute(sql.SQL('GRANT {} ON ALL SEQUENCES IN SCHEMA {} TO {}').format(secuencias, ident, rid))
            con.execute(sql.SQL('ALTER DEFAULT PRIVILEGES IN SCHEMA {} GRANT {} ON SEQUENCES TO {}')
                        .format(ident, secuencias, rid))
