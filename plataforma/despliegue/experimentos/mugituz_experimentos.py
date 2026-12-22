#!/usr/bin/python3 -I
"""Base de experimentos de Garaiz en la Raspberry (#91).

Restaura la copia verificada de las 03:30 en un PostgreSQL 17 aparte (contenedor «mugituz-experimentos», con su
propio volumen y solo en 127.0.0.1), nunca en la base de producción. Deja dos bases de solo lectura:

  exp_completa       la copia entera; solo la usa el evaluador (rol lector_evaluacion).
  exp_investigacion  la copia sin los días reservados por el evaluador (roles lector_investigacion y
                     lector_evaluacion).

Se instala como /usr/local/sbin/mugituz-experimentos (de root, 0755) y el usuario `equipo` lo ejecuta como `as`
mediante una regla de sudo con órdenes fijas, sin argumentos libres ni variables de entorno:

  preparar                Restaura la última copia verificada (ok: true, menos de 26 h, mismo tamaño) y anota su
                          huella sha256. No hace nada si la base ya tiene esa copia y esas reservas.
  reservar                Lee de la entrada estándar los días reservados (AAAA-MM-DD, hora de Madrid) y los guarda
                          para la próxima preparación. No los muestra nunca.
  estado                  Copia restaurada, huella, tamaños y estado del contenedor (sin los días reservados).
  conexion-investigacion  Cadena de conexión de solo lectura a exp_investigacion.
  conexion-evaluacion     Cadena de conexión de solo lectura a exp_completa (y exp_investigacion).
                          Muestra la cadena con la clave tapada (`usuario:***@`) y deja la completa, sin mostrarla,
                          en <conexiones>/<rol>.url (0640, grupo equipo) para leerla desde el programa.
  arrancar / parar        Arranca o para el contenedor (parar libera la memoria; los datos se quedan).

El PostgreSQL de experimentos corre dentro del slice del usuario `equipo` (user-1002.slice: 4 GB y 2 núcleos en
total) y con su propio tope de memoria. Se puede cambiar con /etc/mugituz-experimentos.json (de root).
Solo usa la biblioteca estándar: corre con el Python del sistema, fuera de los contenedores.
"""

import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

COMPLETA, INVESTIGACION = 'exp_completa', 'exp_investigacion'
LECTORES = {'lector_evaluacion': (COMPLETA, INVESTIGACION), 'lector_investigacion': (INVESTIGACION,)}
# Columnas de tiempo por tabla del histórico: una fila se quita si cualquiera cae en un día reservado
COLUMNAS_RESERVADAS = {
    'posiciones': ('gps_utc', 'recepcion_utc'),
    'previsiones': ('recepcion_utc', 'hora_utc', 'llegada_utc', 'salida_utc'),
    'consultas': ('recepcion_utc', 'hora_feed_utc'),
    'alertas': ('primera_vista_utc', 'ultima_vista_utc'),
    'viajes_vistos': ('primera_vista_utc', 'ultima_vista_utc'),   # renfe, esquema v2 (#537): tramos en el feed
}
# Además, toda columna de TEXTO cuyo nombre acaba en _utc (legado_dbus guarda así sus fechas ISO en UTC)
# Estado de funcionamiento (no histórico) que retrata el momento de la copia: se vacía en exp_investigacion
OPERATIVAS = ('previsiones_actuales', 'estado_recolector')
FICHERO_COPIA = re.compile(r'transporte-\d{8}-\d{4}\.dump')


@dataclass
class Config:
    repo: Path = Path('/home/as/Dbus_Position')
    copias: Path | None = None          # None: ${DATOS}/copias según el .env de producción
    estado: Path = Path('/var/lib/mugituz-experimentos')
    conexiones: Path = Path('/var/lib/mugituz-experimentos-conexion')   # de as, grupo equipo, 2750 (instalar.sh)
    ajustes: Path = Path('/etc/mugituz-experimentos.json')
    contenedor: str = 'mugituz-experimentos'
    volumen: str = 'mugituz-experimentos'
    imagen: str = 'postgres:17-bookworm'
    puerto: int = 55432
    cgroup: str | None = 'user-1002.slice'
    memoria: str = '1g'
    cpus: str = '2'
    copia_max_h: float = 26
    zona: str = 'Europe/Madrid'
    max_reservados: int = 31
    espera_s: int = 120
    disco: Path = Path('/var/lib')     # mismo sistema de ficheros que /var/lib/docker (y que producción)
    disco_max: float = 0.85            # el umbral del vigilante
    bytes_por_byte_de_copia: int = 25  # base restaurada / copia: 1,6 GB / 75 MB el 14/12/2026, con margen


# Lo único que se puede cambiar sin reinstalar el guion, con su validación
AJUSTABLES = {
    'cgroup': lambda v: v is None or (isinstance(v, str) and re.fullmatch(r'[a-z0-9-]+\.slice', v)),
    'memoria': lambda v: isinstance(v, str) and re.fullmatch(r'[1-9]\d{0,4}[mg]', v),
    'cpus': lambda v: isinstance(v, str) and re.fullmatch(r'[1-4](\.\d)?|0\.[1-9]', v),
    'puerto': lambda v: isinstance(v, int) and not isinstance(v, bool) and 1024 <= v <= 65535,
}


class Fallo(Exception):
    """Una orden externa ha fallado."""


class Rechazo(Exception):
    """No se cumplen las condiciones: no se toca nada."""


def cargar_ajustes(cfg):
    try:
        datos = json.loads(cfg.ajustes.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return cfg
    if not isinstance(datos, dict):
        raise Rechazo(f'{cfg.ajustes}: debe ser un objeto JSON')
    for clave, valor in datos.items():
        if clave not in AJUSTABLES or not AJUSTABLES[clave](valor):
            raise Rechazo(f'{cfg.ajustes}: ajuste no válido «{clave}»')
        setattr(cfg, clave, valor)
    return cfg


class Sistema:
    """Todo lo que toca el exterior: órdenes, ficheros de la copia, reloj y entrada. Las pruebas lo sustituyen."""

    def __init__(self, cfg):
        self.cfg = cfg

    def _entorno(self):
        return {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': os.path.expanduser('~'), 'LANG': 'C.UTF-8'}

    def orden(self, *args, entrada=None, timeout=600, comprobar=True):
        r = subprocess.run(args, cwd='/', env=self._entorno(), input=entrada, capture_output=True, text=True,
                           timeout=timeout)
        if comprobar and r.returncode:
            raise Fallo(f'{" ".join(args[:4])}: código {r.returncode}: {(r.stderr or r.stdout).strip()[-600:]}')
        return r

    def psql(self, base, sql, timeout=3600):
        """SQL por la entrada estándar (no en la línea de órdenes, que ve cualquiera con ps): sentencia a sentencia."""
        return self.orden('docker', 'exec', '-i', self.cfg.contenedor, 'psql', '-U', 'postgres', '-d', base, '-X',
                          '-q', '-At', '-v', 'ON_ERROR_STOP=1', entrada=sql, timeout=timeout).stdout.strip()

    def huella(self, ruta):
        h, n = hashlib.sha256(), 0
        with open(ruta, 'rb') as f:
            while bloque := f.read(1 << 20):
                h.update(bloque)
                n += len(bloque)
        return h.hexdigest(), n

    def restaurar(self, ruta, base):
        """pg_restore dentro del contenedor leyendo la copia por la entrada; devuelve (sha256, bytes) de lo leído."""
        h, n = hashlib.sha256(), 0
        args = ['docker', 'exec', '-i', self.cfg.contenedor, 'pg_restore', '-U', 'postgres', '-d', base,
                '--no-owner', '--no-acl', '--exit-on-error']
        with open(ruta, 'rb') as f, tempfile.TemporaryFile() as errores:
            p = subprocess.Popen(args, cwd='/', env=self._entorno(), stdin=subprocess.PIPE,
                                 stdout=errores, stderr=errores)
            try:
                while bloque := f.read(1 << 20):
                    h.update(bloque)
                    n += len(bloque)
                    p.stdin.write(bloque)
                p.stdin.close()
            except BrokenPipeError:
                pass
            codigo = p.wait(timeout=3600)
            if codigo:
                errores.seek(0)
                raise Fallo(f'pg_restore: código {codigo}: {errores.read().decode(errors="replace").strip()[-600:]}')
        return h.hexdigest(), n

    def leer_entrada(self):
        if sys.stdin is None or sys.stdin.isatty():
            return ''
        return sys.stdin.read(4096)

    def ahora(self):
        return dt.datetime.now(dt.timezone.utc)

    def disco(self):
        """(total, libres) en bytes del disco de Docker."""
        v = os.statvfs(self.cfg.disco)
        return v.f_blocks * v.f_frsize, v.f_bavail * v.f_frsize

    def dormir(self, segundos):
        time.sleep(segundos)

    def clave_nueva(self):
        return secrets.token_urlsafe(24)

    def registrar(self, texto):
        linea = f'{self.ahora().isoformat(timespec="seconds")} {texto}'
        print(linea, flush=True)
        try:
            with open(self.cfg.estado / 'registro.log', 'a', encoding='utf-8') as f:
                f.write(linea + '\n')
        except OSError:
            pass


# ---------------------------------------------------------------- ficheros de estado

def leer_json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def escribir_json(ruta, datos, privado=False):
    tmp = Path(f'{ruta}.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if privado else 0o644)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600 if privado else 0o644)
    os.replace(tmp, ruta)


def carpeta_copias(cfg):
    if cfg.copias:
        return Path(cfg.copias)
    datos = './datos'
    try:
        for linea in (cfg.repo / '.env').read_text(encoding='utf-8').splitlines():
            clave, _, valor = linea.strip().partition('=')
            if clave.strip() == 'DATOS' and valor.strip():
                datos = valor.strip().strip('"\'')
    except OSError:
        pass
    ruta = Path(datos)
    return (ruta if ruta.is_absolute() else cfg.repo / ruta) / 'copias'


def copia_verificada(s):
    """La última copia del servicio «copias», solo si salió bien, es reciente y está entera."""
    carpeta = carpeta_copias(s.cfg)
    try:
        ultima = leer_json(carpeta / 'ultima.json')
    except (OSError, ValueError) as e:
        raise Rechazo(f'no se puede leer {carpeta}/ultima.json: {e}') from e
    if ultima.get('ok') is not True:
        raise Rechazo('la última copia no está verificada (ok no es true)')
    fichero = str(ultima.get('fichero') or '')
    if not FICHERO_COPIA.fullmatch(fichero):
        raise Rechazo(f'nombre de copia inesperado: {fichero[:80]!r}')
    try:
        fin = dt.datetime.fromisoformat(str(ultima['fin_utc']).replace('Z', '+00:00'))
        bytes_, total = int(ultima['bytes']), int(ultima['total'])
    except (KeyError, TypeError, ValueError) as e:
        raise Rechazo(f'ultima.json incompleto: {e}') from e
    horas = (s.ahora() - fin).total_seconds() / 3600
    if not -0.1 <= horas <= s.cfg.copia_max_h:
        raise Rechazo(f'la copia verificada es de hace {horas:.1f} h (máximo {s.cfg.copia_max_h:g} h)')
    ruta = carpeta / fichero
    if ruta.is_symlink() or not ruta.is_file():
        raise Rechazo(f'no está el fichero de la copia {fichero}')
    return {'ruta': ruta, 'fichero': fichero, 'bytes': bytes_, 'total': total,
            'fin_utc': fin.astimezone(dt.timezone.utc).isoformat(timespec='seconds')}


def dias_reservados(texto, hoy, maximo):
    """Valida la lista de días: fechas AAAA-MM-DD, no futuras, del último año, sin repetir."""
    piezas = [p for p in re.split(r'[\s,]+', texto.strip()) if p]
    if not piezas:
        raise Rechazo('no se ha recibido ningún día por la entrada estándar')
    if len(piezas) > maximo:
        raise Rechazo(f'como mucho {maximo} días reservados')
    dias = set()
    for p in piezas:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', p):
            raise Rechazo(f'día no válido: {p[:20]!r} (formato AAAA-MM-DD)')
        try:
            dia = dt.date.fromisoformat(p)
        except ValueError as e:
            raise Rechazo(f'día no válido: {p}') from e
        if dia > hoy or (hoy - dia).days > 400:
            raise Rechazo(f'día fuera de rango: {p}')
        dias.add(dia)
    return sorted(d.isoformat() for d in dias)


def huella_reservas(dias):
    return hashlib.sha256(','.join(dias).encode()).hexdigest()


def claves(s, crear=False):
    """Claves de los lectores. Solo `preparar` (bajo el cerrojo) las crea; `conexion-*` solo las lee."""
    ruta = s.cfg.estado / 'claves.json'
    actuales = leer_json(ruta)
    if set(actuales) != set(LECTORES):
        if not crear:
            raise Rechazo('la base de experimentos aún no está preparada (falta «preparar»)')
        actuales = {rol: s.clave_nueva() for rol in LECTORES}
        escribir_json(ruta, actuales, privado=True)
    for clave in actuales.values():
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,}', clave):
            raise Rechazo(f'clave no válida en {ruta}')
    return actuales


# ---------------------------------------------------------------- SQL

def _lista_dias(dias):
    for d in dias:  # ya validados; se vuelve a exigir el formato antes de escribirlos en SQL
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', d):
            raise ValueError(d)
    return '{' + ','.join(dias) + '}'


def _filtro_esquemas(columna, esquemas):
    if esquemas is None:
        return f"{columna} NOT IN ('pg_catalog', 'information_schema') AND {columna} NOT LIKE 'pg\\_%'"
    for e in esquemas:
        if not re.fullmatch(r'[a-z_][a-z0-9_]*', e):
            raise ValueError(e)
    return f"{columna} IN ({', '.join(repr(e) for e in esquemas)})"


SQL_CONTAR = """
SELECT coalesce(sum((xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I.%I',
       table_schema, table_name), false, true, '')))[1]::text::bigint), 0)
FROM information_schema.tables
WHERE table_type = 'BASE TABLE' AND table_name IN ('posiciones', 'previsiones', 'alertas', 'consultas')
  AND table_schema NOT IN ('pg_catalog', 'information_schema');
"""


def sql_quitar_reservados(dias, zona='Europe/Madrid', esquemas=None):
    """Borra de la copia de investigación las filas de los días reservados y comprueba que no queda ninguna.

    Devuelve en la última línea cuántas filas se quitaron. Si después queda alguna, falla toda la preparación.
    """
    if not re.fullmatch(r'[A-Za-z_]+/[A-Za-z_]+', zona):
        raise ValueError(zona)
    pares = ', '.join(f"('{t}', '{c}')" for t, cols in COLUMNAS_RESERVADAS.items() for c in cols)
    operativas = ', '.join(f"'{t}'" for t in OPERATIVAS)
    filtro = _filtro_esquemas('c.table_schema', esquemas)
    filtro_op = _filtro_esquemas('table_schema', esquemas)
    return f"""
SET TimeZone = 'UTC';
CREATE OR REPLACE FUNCTION pg_temp.fecha_utc(texto text) RETURNS timestamptz LANGUAGE plpgsql STABLE AS $f$
BEGIN
  IF texto !~ '^\d{{4}}-\d{{2}}-\d{{2}}' THEN RETURN NULL; END IF;
  RETURN texto::timestamptz;
EXCEPTION WHEN others THEN
  RETURN NULL;
END $f$;
DO $$
DECLARE r record; n bigint; total bigint := 0;
BEGIN
  FOR r IN
    SELECT c.table_schema AS s, c.table_name AS t,
           string_agg(format(CASE WHEN c.data_type = 'text'
                                  THEN '(pg_temp.fecha_utc(%I) AT TIME ZONE %L)::date = ANY(%L::date[])'
                                  ELSE '(%I AT TIME ZONE %L)::date = ANY(%L::date[])' END,
                             c.column_name, '{zona}', '{_lista_dias(dias)}'), ' OR ' ORDER BY c.column_name) AS cond
    FROM information_schema.columns c
    JOIN information_schema.tables tb ON tb.table_schema = c.table_schema AND tb.table_name = c.table_name
    WHERE tb.table_type = 'BASE TABLE'
      AND ((c.data_type = 'timestamp with time zone' AND (c.table_name, c.column_name) IN ({pares}))
           OR (c.data_type = 'text' AND c.column_name LIKE '%\_utc'))
      AND {filtro}
    GROUP BY 1, 2 ORDER BY 1, 2
  LOOP
    EXECUTE format('DELETE FROM %I.%I WHERE %s', r.s, r.t, r.cond);
    GET DIAGNOSTICS n = ROW_COUNT;
    total := total + n;
    EXECUTE format('SELECT count(*) FROM %I.%I WHERE %s', r.s, r.t, r.cond) INTO n;
    IF n > 0 THEN
      RAISE EXCEPTION 'quedan % filas de días reservados en %.%', n, r.s, r.t;
    END IF;
  END LOOP;
  FOR r IN SELECT table_schema AS s, table_name AS t FROM information_schema.tables
           WHERE table_type = 'BASE TABLE' AND table_name IN ({operativas}) AND {filtro_op}
  LOOP
    EXECUTE format('TRUNCATE %I.%I', r.s, r.t);
  END LOOP;
  PERFORM set_config('experimentos.quitadas', total::text, false);
END $$;
SELECT current_setting('experimentos.quitadas');
"""


def sql_sin_filtrar(esquemas=None):
    """Columnas de fecha de otras tablas, que no se filtran: el evaluador las ve en `estado`."""
    pares = ', '.join(f"('{t}', '{c}')" for t, cols in COLUMNAS_RESERVADAS.items() for c in cols)
    excluidas = ', '.join(f"'{t}'" for t in ('version_esquema', 'gtfs_versiones') + OPERATIVAS)
    filtro = _filtro_esquemas('c.table_schema', esquemas)
    return f"""
SELECT c.table_schema || '.' || c.table_name || '.' || c.column_name
FROM information_schema.columns c
JOIN information_schema.tables tb ON tb.table_schema = c.table_schema AND tb.table_name = c.table_name
WHERE tb.table_type = 'BASE TABLE' AND c.data_type IN ('timestamp with time zone', 'timestamp without time zone', 'date')
  AND (c.table_name, c.column_name) NOT IN ({pares})
  AND c.table_name NOT IN ({excluidas})
  AND {filtro}
ORDER BY 1;
"""


def sql_roles(claves_):
    """Roles de lectura: sin privilegios, solo lectura por defecto, con topes de tiempo y de disco temporal."""
    partes = []
    for rol in LECTORES:
        clave = claves_[rol]
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,}', clave):
            raise ValueError('clave')
        partes.append(f"""
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{rol}') THEN CREATE ROLE {rol}; END IF;
END $$;
ALTER ROLE {rol} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS
  CONNECTION LIMIT 6 PASSWORD '{clave}';
ALTER ROLE {rol} SET default_transaction_read_only = on;
ALTER ROLE {rol} SET statement_timeout = '30min';
ALTER ROLE {rol} SET idle_in_transaction_session_timeout = '10min';
ALTER ROLE {rol} SET temp_file_limit = '2GB';
ALTER ROLE {rol} SET work_mem = '32MB';""")
    return '\n'.join(partes) + '\n'


def sql_base(base, roles):
    """Solo los lectores indicados pueden conectarse a la base; nadie más crea nada en ella."""
    if not re.fullmatch(r'[a-z_]+', base) or not all(r in LECTORES for r in roles):
        raise ValueError(base)
    lista = ', '.join(roles)
    return f"""
REVOKE ALL ON DATABASE {base} FROM PUBLIC;
GRANT CONNECT ON DATABASE {base} TO {lista};
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
"""


def sql_esquemas(roles, esquemas=None):
    """SELECT en todas las tablas de todos los esquemas (o de los indicados), sin ningún otro permiso."""
    if not all(r in LECTORES for r in roles):
        raise ValueError(roles)
    lista, filtro = ', '.join(roles), _filtro_esquemas('nspname', esquemas)
    return f"""
DO $$ DECLARE e text; BEGIN
  FOR e IN SELECT nspname FROM pg_namespace WHERE {filtro} LOOP
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO {lista}', e);
    EXECUTE format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO {lista}', e);
  END LOOP;
END $$;
"""


# lo_create, lo_from_bytea, lowrite… no piden ningún privilegio y cualquiera puede ejecutarlas: un lector
# escribiría objetos grandes en pg_largeobject. En las copias no hay ninguno, así que se quitan todas.
SQL_SIN_OBJETOS_GRANDES = """
DO $$ DECLARE f regprocedure; BEGIN
  FOR f IN SELECT oid::regprocedure FROM pg_proc WHERE pronamespace = 'pg_catalog'::regnamespace
           AND (proname LIKE 'lo\\_%' OR proname IN ('lowrite', 'loread')) LOOP
    EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', f);
  END LOOP;
END $$;
"""

SQL_CERRAR_POSTGRES = 'REVOKE ALL ON DATABASE postgres FROM PUBLIC;\nREVOKE ALL ON DATABASE template1 FROM PUBLIC;\n'


# ---------------------------------------------------------------- contenedor

def argumentos_contenedor(cfg):
    """`docker run` del PostgreSQL de experimentos: volumen propio, solo 127.0.0.1, con topes."""
    args = ['docker', 'run', '-d', '--name', cfg.contenedor, '--label', 'mugituz=experimentos',
            '--restart', 'unless-stopped', '--memory', cfg.memoria, '--memory-swap', cfg.memoria,
            '--cpus', cfg.cpus, '--pids-limit', '256', '--shm-size', '256m',
            '--security-opt', 'no-new-privileges']
    if cfg.cgroup:
        args += ['--cgroup-parent', cfg.cgroup]
    args += ['-p', f'127.0.0.1:{cfg.puerto}:5432',
             '-v', f'{cfg.volumen}:/var/lib/postgresql/data',
             '--env-file', str(cfg.estado / 'postgres.env'),
             cfg.imagen, 'postgres',
             '-c', 'shared_buffers=128MB', '-c', 'max_connections=20', '-c', 'work_mem=32MB',
             '-c', 'maintenance_work_mem=256MB', '-c', 'effective_cache_size=512MB',
             '-c', 'wal_level=minimal', '-c', 'max_wal_senders=0', '-c', 'synchronous_commit=off',
             '-c', 'idle_in_transaction_session_timeout=10min']
    return args


def arrancar_contenedor(s):
    r = s.orden('docker', 'inspect', '-f', '{{.State.Running}}', s.cfg.contenedor, comprobar=False)
    if r.returncode:
        entorno = s.cfg.estado / 'postgres.env'
        if not entorno.exists():  # la clave del superusuario no sale nunca en la línea de órdenes
            fd = os.open(entorno, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(f'POSTGRES_PASSWORD={s.clave_nueva()}\n')
        s.registrar(f'Creando el contenedor {s.cfg.contenedor} (volumen {s.cfg.volumen}).')
        s.orden(*argumentos_contenedor(s.cfg))
    elif r.stdout.strip() != 'true':
        s.orden('docker', 'start', s.cfg.contenedor)
    # Por TCP: el servidor temporal de la primera inicialización solo escucha en el socket y no cuenta
    limite = s.ahora() + dt.timedelta(seconds=s.cfg.espera_s)
    while s.orden('docker', 'exec', s.cfg.contenedor, 'pg_isready', '-q', '-h', '127.0.0.1', '-U', 'postgres',
                  comprobar=False).returncode:
        if s.ahora() >= limite:
            raise Fallo(f'el PostgreSQL de experimentos no responde tras {s.cfg.espera_s} s')
        s.dormir(2)


def bases(s):
    salida = s.psql('postgres', "SELECT datname FROM pg_database WHERE datname LIKE 'exp\\_%';")
    return set(salida.split())


# ---------------------------------------------------------------- órdenes

def preparar(s):
    reservas = leer_json(s.cfg.estado / 'reservados.json').get('dias') or []
    if not reservas:
        print('Faltan los días reservados: el evaluador los indica antes con '
              '«printf "AAAA-MM-DD\\n…" | sudo -u as /usr/local/sbin/mugituz-experimentos reservar».',
              file=sys.stderr)
        return 1
    copia = copia_verificada(s)
    sha, n = s.huella(copia['ruta'])
    if n != copia['bytes']:
        raise Rechazo(f'la copia {copia["fichero"]} tiene {n} bytes y ultima.json dice {copia["bytes"]}')
    huella_res = huella_reservas(reservas)
    previa = leer_json(s.cfg.estado / 'base.json')
    privada = leer_json(s.cfg.estado / 'preparada.json')
    arrancar_contenedor(s)
    existentes = bases(s)
    if (previa.get('sha256') == sha and privada.get('reservados_huella') == huella_res
            and {COMPLETA, INVESTIGACION} <= existentes):
        print(f'La base de experimentos ya tiene la copia {copia["fichero"]} ({sha[:12]}) y estas reservas.')
        return 0

    # Mientras se renueva conviven las bases anteriores y las dos nuevas
    una = max(n * s.cfg.bytes_por_byte_de_copia, int((previa.get('bytes_bases') or {}).get(COMPLETA, 0)))
    total_disco, libres = s.disco()
    if total_disco - libres + 2 * una > s.cfg.disco_max * total_disco:
        raise Rechazo(f'preparar necesitaría unos {2 * una / 1e9:.1f} GB y el disco pasaría del '
                      f'{s.cfg.disco_max:.0%} ({libres / 1e9:.1f} GB libres)')
    nuevas = {COMPLETA: f'{COMPLETA}_nueva', INVESTIGACION: f'{INVESTIGACION}_nueva'}
    s.registrar(f'Preparando con {copia["fichero"]} ({sha[:12]}), pedido por {os.environ.get("SUDO_USER", "?")}.')
    try:
        for nueva in nuevas.values():
            s.psql('postgres', f'DROP DATABASE IF EXISTS {nueva} WITH (FORCE);')
        s.psql('postgres', f'CREATE DATABASE {nuevas[COMPLETA]};')
        if s.restaurar(copia['ruta'], nuevas[COMPLETA]) != (sha, n):
            raise Rechazo('la copia ha cambiado mientras se restauraba')
        total = int(s.psql(nuevas[COMPLETA], SQL_CONTAR).splitlines()[-1])
        if total != copia['total']:
            raise Rechazo(f'la copia restaurada tiene {total} filas y la verificación contó {copia["total"]}')
        s.psql('postgres', f'CREATE DATABASE {nuevas[INVESTIGACION]} TEMPLATE {nuevas[COMPLETA]};')
        quitadas = int(s.psql(nuevas[INVESTIGACION], sql_quitar_reservados(reservas, s.cfg.zona)).splitlines()[-1])
        sin_filtrar = s.psql(nuevas[INVESTIGACION], sql_sin_filtrar()).split()
        for nueva in nuevas.values():
            s.psql(nueva, 'ANALYZE;')
    except BaseException:
        for nueva in nuevas.values():
            s.psql('postgres', f'DROP DATABASE IF EXISTS {nueva} WITH (FORCE);')
        raise

    # Cambio: las sesiones abiertas en las bases anteriores se cortan (son copias derivadas, se rehacen siempre)
    for base, nueva in nuevas.items():
        s.psql('postgres', f'DROP DATABASE IF EXISTS {base} WITH (FORCE);\nALTER DATABASE {nueva} RENAME TO {base};')
    s.psql('postgres', sql_roles(claves(s, crear=True)) + SQL_CERRAR_POSTGRES)
    for base in (COMPLETA, INVESTIGACION):
        roles = [r for r, permitidas in LECTORES.items() if base in permitidas]
        s.psql(base, sql_base(base, roles) + SQL_SIN_OBJETOS_GRANDES + sql_esquemas(roles))
    tamanos = dict(linea.split('|') for linea in s.psql(
        'postgres', f"SELECT datname, pg_database_size(datname) FROM pg_database "
                    f"WHERE datname IN ('{COMPLETA}', '{INVESTIGACION}');").splitlines())
    escribir_json(s.cfg.estado / 'base.json', {
        'copia': copia['fichero'], 'sha256': sha, 'bytes': n, 'copia_fin_utc': copia['fin_utc'], 'filas': total,
        'filas_quitadas_investigacion': quitadas, 'dias_reservados': len(reservas),
        'columnas_sin_filtrar': sin_filtrar, 'bytes_bases': {k: int(v) for k, v in tamanos.items()},
        'preparada_utc': s.ahora().isoformat(timespec='seconds'), 'pedida_por': os.environ.get('SUDO_USER', '?')})
    escribir_json(s.cfg.estado / 'preparada.json', {'reservados_huella': huella_res}, privado=True)
    s.registrar(f'Base de experimentos lista: {total} filas, {quitadas} quitadas en {INVESTIGACION}.')
    return 0


def reservar(s):
    hoy = s.ahora().astimezone(ZoneInfo(s.cfg.zona)).date()
    dias = dias_reservados(s.leer_entrada(), hoy, s.cfg.max_reservados)
    escribir_json(s.cfg.estado / 'reservados.json', {
        'dias': dias, 'fecha': s.ahora().isoformat(timespec='seconds'), 'por': os.environ.get('SUDO_USER', '?')},
        privado=True)
    s.registrar(f'Reservados {len(dias)} días por {os.environ.get("SUDO_USER", "?")}; '
                f'se aplican en la próxima preparación.')
    return 0


def estado(s):
    base = leer_json(s.cfg.estado / 'base.json')
    reservas = leer_json(s.cfg.estado / 'reservados.json').get('dias') or []
    privada = leer_json(s.cfg.estado / 'preparada.json')
    r = s.orden('docker', 'inspect', '-f', '{{.State.Status}}', s.cfg.contenedor, comprobar=False)
    print(json.dumps({
        'base': base,
        'dias_reservados_guardados': len(reservas),
        'reservas_pendientes_de_aplicar': bool(reservas) and privada.get('reservados_huella') != huella_reservas(reservas),
        'contenedor': r.stdout.strip() if r.returncode == 0 else 'no existe',
        'conexion': {'host': '127.0.0.1', 'puerto': s.cfg.puerto, 'bases': [COMPLETA, INVESTIGACION]},
    }, ensure_ascii=False, indent=1))
    return 0


def ocultar_clave(texto):
    """Tapa la clave en las dos formas de conexión de libpq: URL (`postgresql://usuario:clave@host`, hasta la última
    arroba de la línea, por si la clave lleva `@`, `:`, `/` o espacios sin codificar; si sobra, tapa de más) y
    clave-valor (`password=clave` o `password='cla ve'`)."""
    texto = re.sub(r'(postgres(?:ql)?://[^:/@\s]*:).*@', r'\1***@', texto)
    return re.sub(r"(password\s*=\s*)(?:'(?:[^'\\]|\\.)*'|\S+)", r'\1***', texto)


def guardar_conexion(s, rol, cadena):
    """Escribe la cadena completa para que la lea el programa de `equipo` sin que pase por la pantalla ni el registro.
    La carpeta es setgid del grupo equipo: el fichero hereda el grupo y se deja en 0640."""
    carpeta = Path(s.cfg.conexiones)
    if not carpeta.is_dir():
        raise Rechazo(f'falta {carpeta}: volver a instalar con plataforma/despliegue/experimentos/instalar.sh')
    ruta, tmp = carpeta / f'{rol}.url', carpeta / f'.{rol}.url.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(cadena + '\n')
    os.chmod(tmp, 0o640)
    os.replace(tmp, ruta)
    return ruta


def conexion(rol):
    def orden(s):
        cadena = f'postgresql://{rol}:{claves(s)[rol]}@127.0.0.1:{s.cfg.puerto}/{LECTORES[rol][0]}'
        ruta = guardar_conexion(s, rol, cadena)
        print(ocultar_clave(cadena))
        print(f'Cadena completa (no se muestra) en {ruta}', file=sys.stderr)
        return 0
    return orden


def arrancar(s):
    arrancar_contenedor(s)
    print(f'{s.cfg.contenedor} en marcha en 127.0.0.1:{s.cfg.puerto}.')
    return 0


def parar(s):
    s.orden('docker', 'stop', s.cfg.contenedor)
    s.registrar(f'{s.cfg.contenedor} parado por {os.environ.get("SUDO_USER", "?")} (los datos se conservan).')
    return 0


ORDENES = {'preparar': preparar, 'reservar': reservar, 'estado': estado,
           'conexion-investigacion': conexion('lector_investigacion'),
           'conexion-evaluacion': conexion('lector_evaluacion'), 'arrancar': arrancar, 'parar': parar}
SIN_CERROJO = {'estado', 'conexion-investigacion', 'conexion-evaluacion'}


def main(argv, cfg=None, sistema=Sistema):
    if len(argv) != 2 or argv[1] not in ORDENES:
        print(f'Uso: {argv[0] if argv else "mugituz-experimentos"} {{{"|".join(ORDENES)}}}', file=sys.stderr)
        return 64
    if os.geteuid() == 0:
        print('Se ejecuta como el usuario de producción (as), no como root.', file=sys.stderr)
        return 64
    try:
        s = sistema(cargar_ajustes(cfg or Config()))
    except Rechazo as e:
        print(f'No se toca nada: {e}', file=sys.stderr)
        return 78
    if not s.cfg.estado.is_dir():
        print(f'Falta {s.cfg.estado}: instalar con plataforma/despliegue/experimentos/instalar.sh', file=sys.stderr)
        return 78
    if argv[1] in SIN_CERROJO:
        return ejecutar(s, argv[1])
    with open(s.cfg.estado / 'cerrojo', 'w') as cerrojo:
        try:
            fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Ya hay una preparación en marcha.', file=sys.stderr)
            return 75
        return ejecutar(s, argv[1])


def ejecutar(s, nombre):
    try:
        return ORDENES[nombre](s)
    except Rechazo as e:
        s.registrar(f'No se toca nada ({nombre}): {e}')
        return 65 if nombre == 'reservar' else 1
    except (Fallo, OSError, subprocess.TimeoutExpired) as e:
        s.registrar(f'Error en «{nombre}»: {e}')
        return 1

if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
