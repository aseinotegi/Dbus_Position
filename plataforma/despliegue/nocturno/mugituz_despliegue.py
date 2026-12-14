#!/usr/bin/python3 -I
"""Despliegue nocturno de Garaiz en la Raspberry (#91).

Se instala como /usr/local/sbin/mugituz-despliegue (de root, 0755) y se ejecuta como `as` mediante una regla de
sudo con órdenes fijas, sin argumentos libres ni variables de entorno:

  nocturno  Despliega lo último de main si hay novedades, la comprobación «Calidad obligatoria» está en verde y
            hay una copia verificada reciente. Como mucho un intento al día. Si después del despliegue algún
            servicio no queda sano, vuelve solo a la revisión y a las imágenes de antes, y avisa.
  revertir  Vuelve a la revisión e imágenes anteriores al último despliegue nocturno, o al de antes de uno
            interrumpido.
  estado    Muestra el último despliegue y la reversión guardada.
  recuperar Al arrancar la máquina: si un despliegue quedó a medias o su vuelta atrás falló, vuelve a lo de antes.
  aprobar   Solo `as`, sin sudo: autoriza que esta noche se despliegue lo último de main aunque cambie la
            configuración de Docker (Compose o Dockerfile), que se ejecuta con los privilegios de `as`.

Solo usa la biblioteca estándar: corre con el Python del sistema, fuera de los contenedores.
"""

import datetime as dt
import fcntl
import json
import fnmatch
import http.client
import os
import pwd
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

# Copia literal de plataforma.comun.identidad.USER_AGENT: el guion se instala como un único fichero y no importa
# el paquete; tests/plataforma/test_despliegue_nocturno.py comprueba que coinciden (#276).
USER_AGENT = 'Garaiz (+https://gipuzkoa.garaiz.eus)'


@dataclass
class Config:
    repo: Path = Path('/home/as/Dbus_Position')
    estado: Path = Path('/var/lib/mugituz-despliegue')
    github: str = 'https://api.github.com/repos/aseinotegi/Dbus_Position'
    comprobacion: str = 'Calidad obligatoria'
    imagen: str = 'transporte-app:local'
    reversion: str = 'transporte-reversion'
    copia_max_h: float = 20
    espera_s: int = 600
    estabilidad_s: int = 120
    intervalo_s: int = 15
    conservar: int = 5
    # Cambios que se ejecutan con el Docker de `as` (equivale a root): no se despliegan sin `aprobar`
    infra: tuple = ('docker-compose*.yml', 'Dockerfile*', '.dockerignore', '*/despliegue/*.yml', '*/despliegue/*.yaml',
                    'plataforma/despliegue/nocturno/*')
    # Servicio -> (puerto del contenedor, ruta) que debe responder 2xx después de desplegar
    http: dict = field(default_factory=lambda: {
        'backend': (8000, '/salud'),
        'dbus-mapa': (8080, '/salud'),
        'dbus-simulacion': (8080, '/'),
        'planificador': (8000, '/api/v1/estado'),
    })


class Fallo(Exception):
    """Una orden externa ha fallado."""


class Interrumpido(Exception):
    """Llegó SIGTERM (systemd paró el servicio o la máquina se apaga)."""


class Sistema:
    """Todo lo que toca el exterior: órdenes, red, reloj y avisos. Las pruebas lo sustituyen."""

    def __init__(self, cfg):
        self.cfg = cfg

    def orden(self, *args, timeout=600, comprobar=True):
        entorno = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': pwd.getpwuid(os.getuid()).pw_dir,
                   'LANG': 'C.UTF-8'}
        r = subprocess.run(args, cwd=self.cfg.repo, env=entorno, capture_output=True, text=True, timeout=timeout)
        if comprobar and r.returncode:
            raise Fallo(f'{" ".join(args[:4])}: código {r.returncode}: {(r.stderr or r.stdout).strip()[-600:]}')
        return r

    def http(self, url, timeout=15):
        """Código HTTP, o 0 si no hubo respuesta; el motivo (rechazada, tiempo agotado…) queda en el registro."""
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (URL de la propia máquina)
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except (OSError, ValueError, http.client.HTTPException) as e:
            motivo = getattr(e, 'reason', None) or e
            self.registrar(f'{url}: sin respuesta ({type(motivo).__name__}: {motivo})'[:300])
            return 0

    def json_url(self, url):
        peticion = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json',
                                                        'User-Agent': USER_AGENT})
        with urllib.request.urlopen(peticion, timeout=30) as r:  # noqa: S310 (API pública de GitHub)
            return json.load(r)

    def ahora(self):
        return dt.datetime.now(dt.timezone.utc)

    def hoy(self):
        return dt.datetime.now().date().isoformat()

    def proteger(self):
        """Desde que empieza una vuelta atrás, ni SIGTERM ni Ctrl-C la cortan a medias."""
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)

    def dormir(self, segundos):
        time.sleep(segundos)

    def registrar(self, texto):
        linea = f'{self.ahora().isoformat(timespec="seconds")} {texto}'
        print(linea, flush=True)
        try:
            with open(self.cfg.estado / 'registro.log', 'a', encoding='utf-8') as f:
                f.write(linea + '\n')
        except OSError:
            pass

    def avisar(self, texto, urgente=False):
        self.registrar(f'AVISO: {texto}')
        tema = leer_env(self.cfg.repo).get('AVISOS_NTFY')
        if not tema:
            return
        cabeceras = {'Title': 'Mugituz: despliegue nocturno', 'Priority': 'high' if urgente else 'default'}
        try:
            urllib.request.urlopen(urllib.request.Request(tema, data=texto.encode(), headers=cabeceras),  # noqa: S310
                                   timeout=20).close()
        except OSError as e:
            self.registrar(f'No se pudo enviar el aviso: {e}')


# ---------------------------------------------------------------- utilidades

def leer_json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def escribir_json(ruta, datos):
    tmp = Path(f'{ruta}.tmp')
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, ruta)


def leer_env(repo):
    valores = {}
    try:
        lineas = (Path(repo) / '.env').read_text(encoding='utf-8').splitlines()
    except OSError:
        return valores
    for linea in lineas:
        linea = linea.strip()
        if linea and not linea.startswith('#') and '=' in linea:
            clave, valor = linea.split('=', 1)
            valores[clave.strip()] = valor.strip().strip('"\'')
    return valores


def git(s, *args, **kw):
    return s.orden('git', *args, **kw).stdout.strip()


def compose(s, *args, **kw):
    return s.orden('docker', 'compose', *args, **kw)


def servicios(s):
    """{servicio: {id, estado, salud, salida}} de los contenedores del proyecto, también los parados."""
    salida = compose(s, 'ps', '-a', '--format', 'json').stdout.strip()
    if salida.startswith('['):
        filas = json.loads(salida)
    else:
        filas = [json.loads(linea) for linea in salida.splitlines() if linea.strip()]
    return {f['Service']: {'id': f['ID'], 'estado': f.get('State', ''), 'salud': f.get('Health', ''),
                           'salida': f.get('ExitCode', 0)} for f in filas}


def configuracion(s):
    return json.loads(compose(s, 'config', '--format', 'json').stdout).get('services', {})


def instantanea(s):
    """Revisión y, de cada servicio de la imagen de la app en marcha, la imagen exacta que usa."""
    ps = servicios(s)
    app = {n for n, d in configuracion(s).items() if d.get('image') == s.cfg.imagen}
    en_marcha = sorted(n for n, c in ps.items() if c['estado'] == 'running')
    imagenes = {n: s.orden('docker', 'inspect', '-f', '{{.Image}}', ps[n]['id']).stdout.strip()
                for n in en_marcha if n in app}
    etiqueta = s.orden('docker', 'image', 'inspect', '-f', '{{.Id}}', s.cfg.imagen, comprobar=False)
    return {'commit': git(s, 'rev-parse', 'HEAD'), 'en_marcha': en_marcha, 'imagenes': imagenes,
            'etiqueta': etiqueta.stdout.strip() if etiqueta.returncode == 0 else '',
            'guardada': s.ahora().isoformat(timespec='seconds')}


def segundos(duracion):
    """'30m0s', '1h', '90s' → segundos (formato de Go que da `docker compose config`)."""
    unidades = {'h': 3600, 'm': 60, 's': 1, 'ms': 0.001, 'us': 1e-6, 'ns': 1e-9}
    return sum(float(n) * unidades[u] for n, u in re.findall(r'(\d+(?:\.\d+)?)(ms|us|ns|h|m|s)', str(duracion)))


def lentos(s, config=None):
    """Servicios cuya primera comprobación de salud llega después de la espera: «starting» basta."""
    config = configuracion(s) if config is None else config
    return {n for n, d in config.items()
            if segundos((d.get('healthcheck') or {}).get('interval', '0s')) > s.cfg.espera_s}


def cambios_de_infra(s, desde, hasta):
    ficheros = git(s, 'diff', '--name-only', desde, hasta).splitlines()
    return sorted(f for f in ficheros if any(fnmatch.fnmatch(f, patron) for patron in s.cfg.infra))


def estado_ci(s, commit):
    nombre = urllib.parse.quote(s.cfg.comprobacion)
    try:
        datos = s.json_url(f'{s.cfg.github}/commits/{commit}/check-runs?check_name={nombre}&per_page=20')
    except (OSError, ValueError) as e:
        return f'sin consultar ({e})'
    ejecuciones = sorted(datos.get('check_runs', []), key=lambda r: r.get('id', 0))
    if not ejecuciones:
        return 'sin resultado'
    ultima = ejecuciones[-1]
    if ultima.get('status') != 'completed':
        return 'en curso'
    return 'verde' if ultima.get('conclusion') == 'success' else (ultima.get('conclusion') or 'desconocido')


def copia_reciente(s):
    datos = leer_env(s.cfg.repo).get('DATOS', './datos')
    ultima = leer_json((s.cfg.repo / datos) / 'copias' / 'ultima.json')
    if not ultima.get('ok') or not ultima.get('fin_utc'):
        return False, 'la última copia no está verificada'
    fin = dt.datetime.fromisoformat(ultima['fin_utc'].replace('Z', '+00:00'))
    horas = (s.ahora() - fin).total_seconds() / 3600
    return horas <= s.cfg.copia_max_h, f'copia verificada de hace {horas:.1f} h'


def version(s, commit):
    try:
        changelog = git(s, 'show', f'{commit}:CHANGELOG.md')
    except Fallo:
        return ''
    for linea in changelog.splitlines():
        if linea.startswith('## ['):
            return linea[4:].split(']', 1)[0]
    return ''


# ---------------------------------------------------------------- verificación

def problemas_contenedores(s, esperados, lentos=frozenset(), preparar=True):
    ps = servicios(s)
    problemas = []
    for n in esperados:
        c = ps.get(n)
        if not c:
            problemas.append(f'{n}: no existe')
        elif c['estado'] != 'running':
            problemas.append(f'{n}: {c["estado"]}')
        elif c['salud'] not in ('', 'healthy') and not (c['salud'] == 'starting' and n in lentos):
            problemas.append(f'{n}: {c["salud"]}')
    bd = ps.get('preparar-bd') if preparar else None
    if bd and bd['estado'] == 'running':
        problemas.append('preparar-bd: todavía en marcha')
    elif bd and bd['estado'] == 'exited' and bd['salida']:
        problemas.append(f'preparar-bd: terminó con código {bd["salida"]}')
    return problemas, ps


def problemas_http(s, esperados):
    """Cada servicio con HTTP debe responder 2xx. Un servicio sano según Docker puede tardar en contestar a una ruta
    distinta de la de su healthcheck (la simulación, recién arrancada, entrena su modelo): se reintenta hasta
    `espera_s` y solo cuenta como problema lo que sigue sin responder al final (el motivo, en el registro)."""
    pendientes = {}
    problemas = []
    for n, (puerto, ruta) in s.cfg.http.items():
        if n not in esperados:
            continue
        r = compose(s, 'port', n, str(puerto), comprobar=False)
        direccion = r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ''
        if not direccion:
            problemas.append(f'{n}: sin puerto publicado')
            continue
        pendientes[n] = (f'http://{direccion.replace("0.0.0.0:", "127.0.0.1:")}{ruta}', ruta)
    limite = s.ahora() + dt.timedelta(seconds=s.cfg.espera_s)
    while True:
        fallos = {}
        for n, (url, ruta) in pendientes.items():
            codigo = s.http(url)
            if not 200 <= codigo < 300:
                fallos[n] = f'{n}: {ruta} responde {codigo or "nada"}'
        pendientes = {n: pendientes[n] for n in fallos}
        if not pendientes or s.ahora() >= limite:
            return problemas + list(fallos.values())
        s.dormir(s.cfg.intervalo_s)


def reinicios(s, ps, esperados):
    """{servicio: (contenedor, reinicios)}: si cambia cualquiera de los dos, el servicio no está estable."""
    nombres = [n for n in esperados if n in ps]
    if not nombres:
        return {}
    cuentas = s.orden('docker', 'inspect', '-f', '{{.RestartCount}}', *[ps[n]['id'] for n in nombres]).stdout.split()
    return {n: (ps[n]['id'], cuenta) for n, cuenta in zip(nombres, cuentas)}


def verificar(s, esperados, preparar=True):
    """Lista de problemas; vacía si todo queda sano, responde y sigue estable tras `estabilidad_s`.

    `preparar=False` en una reversión: no vuelve a ejecutar la migración, así que su resultado no cuenta.
    """
    limite = s.ahora() + dt.timedelta(seconds=s.cfg.espera_s)
    lento = lentos(s)
    while True:
        problemas, ps = problemas_contenedores(s, esperados, lento, preparar)
        if not problemas:
            break
        if s.ahora() >= limite:
            return problemas
        s.dormir(s.cfg.intervalo_s)
    # La cuenta de reinicios empieza aquí: la espera de HTTP puede durar minutos y un reinicio en ella también cuenta
    antes = reinicios(s, ps, esperados)
    problemas = problemas_http(s, esperados)
    if problemas:
        return problemas
    s.dormir(s.cfg.estabilidad_s)
    problemas, ps = problemas_contenedores(s, esperados, lento, preparar)
    if problemas:
        return problemas
    despues = reinicios(s, ps, esperados)
    return [f'{n}: se ha reiniciado' for n in esperados if antes.get(n) != despues.get(n)]


# ---------------------------------------------------------------- reversión

def revertir_a(s, previo):
    """Vuelve a la revisión y a las imágenes exactas de `previo` y comprueba que queda sano."""
    s.proteger()
    if git(s, 'rev-parse', 'HEAD') != previo['commit']:
        git(s, 'reset', '--keep', previo['commit'])
    otros = [n for n in previo['en_marcha'] if n not in previo['imagenes']]
    if otros:
        compose(s, 'up', '-d', '--no-deps', '--no-build', '--remove-orphans', *otros, timeout=1200)
    for n, imagen in sorted(previo['imagenes'].items()):
        s.orden('docker', 'tag', imagen, s.cfg.imagen)
        compose(s, 'up', '-d', '--no-deps', '--no-build', '--force-recreate', '--remove-orphans', n, timeout=600)
    if previo.get('etiqueta'):
        s.orden('docker', 'tag', previo['etiqueta'], s.cfg.imagen)
    sobran = [n for n, c in servicios(s).items() if c['estado'] == 'running' and n not in previo['en_marcha']]
    if sobran:
        compose(s, 'stop', *sobran)
    return verificar(s, previo['en_marcha'], preparar=False)


def en_su_sitio(s, previo):
    """¿Está producción exactamente como en `previo` (revisión e imagen de cada servicio)?"""
    try:
        ahora = instantanea(s)
        return ahora['commit'] == previo['commit'] and ahora['imagenes'] == previo['imagenes']
    except Fallo:
        return False


def recuperar(s, ultimo):
    """Un despliegue que quedó «en curso» (interrumpido) o en «reversión fallida»: vuelve a lo de antes, salvo que
    producción ya esté así y sana. Se repite cada noche y en cada arranque hasta conseguirlo."""
    previo = leer_json(s.cfg.estado / 'previo.json')
    nombre = f'{ultimo.get("version") or ""} ({str(ultimo.get("hasta", ""))[:7]})'
    cabeza = git(s, 'rev-parse', 'HEAD')
    if previo and cabeza not in (previo['commit'], ultimo.get('hasta')):
        # Alguien ha puesto a mano otra revisión: no se deshace su reparación
        en_marcha = sorted(n for n, x in servicios(s).items() if x['estado'] == 'running')
        problemas, _ = problemas_contenedores(s, en_marcha, lentos(s), preparar=False)
        if problemas:
            s.avisar(f'URGENTE: producción está en {cabeza[:7]}, puesta a mano tras el despliegue de {nombre}, y no '
                     f'está sana ({"; ".join(problemas)[:300]}). No la toco.', urgente=True)
            return 2
        ultimo.update(resultado='resuelto a mano', resuelto_en=cabeza, fin=s.ahora().isoformat(timespec='seconds'))
        escribir_json(s.cfg.estado / 'ultimo.json', ultimo)
        s.avisar(f'Producción está en {cabeza[:7]}, puesta a mano tras el despliegue de {nombre}, y sana: doy el '
                 f'despliegue por resuelto.')
        return 0
    if previo and en_su_sitio(s, previo) and not problemas_contenedores(s, previo['en_marcha'], lentos(s), False)[0]:
        fallida = ultimo.get('resultado') == 'reversión fallida'
        ultimo.update(resultado='revertido' if fallida else 'interrumpido sin cambios',
                      fin=s.ahora().isoformat(timespec='seconds'))
        escribir_json(s.cfg.estado / 'ultimo.json', ultimo)
        s.avisar(f'El despliegue de {nombre} no terminó; producción está en {previo["commit"][:7]} y sana.',
                 urgente=True)
        return 1
    try:
        tras = revertir_a(s, previo) if previo else ['no hay reversión guardada']
    except Exception as e:
        tras = [f'error al revertir: {e}']
    ultimo.update(resultado='interrumpido, revertido' if not tras else 'reversión fallida',
                  fin=s.ahora().isoformat(timespec='seconds'), tras_revertir=tras)
    escribir_json(s.cfg.estado / 'ultimo.json', ultimo)
    if tras:
        s.avisar(f'URGENTE: el despliegue de {nombre} se interrumpió y la vuelta atrás no quedó sana: '
                 f'{"; ".join(tras)[:400]}', urgente=True)
        return 2
    s.avisar(f'El despliegue de {nombre} se interrumpió; he vuelto a {previo["commit"][:7]} y todo está sano.',
             urgente=True)
    return 1


def podar(s):
    """Conserva las imágenes de reversión de los `conservar` últimos despliegues nocturnos."""
    historial = [json.loads(linea) for linea in
                 (s.cfg.estado / 'historial.jsonl').read_text(encoding='utf-8').splitlines() if linea.strip()] \
        if (s.cfg.estado / 'historial.jsonl').exists() else []
    vivos = {h['desde'][:7] for h in historial[-s.cfg.conservar:]}
    etiquetas = s.orden('docker', 'images', s.cfg.reversion, '--format', '{{.Tag}}').stdout.split()
    for etiqueta in etiquetas:
        partes = etiqueta.split('-')
        if len(partes) > 2 and partes[0] == 'noche' and partes[1] not in vivos:
            s.orden('docker', 'rmi', f'{s.cfg.reversion}:{etiqueta}', comprobar=False)


# ---------------------------------------------------------------- órdenes

def nocturno(s):
    c = s.cfg
    hoy = s.hoy()
    ultimo = leer_json(c.estado / 'ultimo.json')
    if ultimo.get('resultado') in ('en curso', 'reversión fallida'):  # cortado a medias o sin volver atrás
        return recuperar(s, ultimo)
    if ultimo.get('fecha') == hoy:
        s.registrar(f'Ya hubo un intento hoy ({ultimo.get("resultado")}); el siguiente, mañana.')
        return 0
    if git(s, 'status', '--porcelain', '--untracked-files=no'):
        s.avisar('No despliego: la copia de producción tiene cambios sin guardar.', urgente=True)
        return 1
    git(s, 'fetch', '--quiet', 'origin', 'main', timeout=300)
    actual = git(s, 'rev-parse', 'HEAD')
    nuevo = git(s, 'rev-parse', 'origin/main')
    if actual == nuevo:
        s.registrar(f'Sin novedades: producción ya está en {actual[:7]}.')
        return 0
    if ultimo.get('resultado') in ('revertido', 'resuelto a mano') and ultimo.get('hasta') == nuevo:
        s.registrar(f'main sigue en {nuevo[:7]}, que se revirtió: espero a un arreglo.')
        return 0
    if s.orden('git', 'merge-base', '--is-ancestor', actual, nuevo, comprobar=False).returncode:
        s.avisar(f'No despliego: producción ({actual[:7]}) no es un antecesor de main ({nuevo[:7]}).', urgente=True)
        return 1
    ci = estado_ci(s, nuevo)
    if ci != 'verde':
        s.avisar(f'No despliego {nuevo[:7]}: «{c.comprobacion}» está {ci}.')
        return 0
    infra = cambios_de_infra(s, actual, nuevo)
    if infra and leer_json(c.estado / 'aprobado.json').get('commit') != nuevo:
        s.avisar(f'No despliego {nuevo[:7]}: cambia la configuración de Docker ({", ".join(infra)[:300]}), que se '
                 f'ejecuta con privilegios. Revísalo y, si está bien, como as: '
                 f'/usr/local/sbin/mugituz-despliegue aprobar', urgente=True)
        return 0
    en_marcha = sorted(n for n, x in servicios(s).items() if x['estado'] == 'running')
    # preparar-bd no cuenta: tras revertir una migración fallida queda su contenedor con código ≠ 0
    antes, _ = problemas_contenedores(s, en_marcha, lentos(s), preparar=False)
    if antes:
        s.avisar(f'No despliego {nuevo[:7]}: producción ya no estaba sana ({"; ".join(antes)[:300]}).', urgente=True)
        return 1
    hay_copia, motivo = copia_reciente(s)
    if not hay_copia:
        s.registrar(f'{motivo}: hago una copia ahora.')
        compose(s, 'run', '--rm', 'copias', 'ahora', timeout=3600, comprobar=False)
        hay_copia, motivo = copia_reciente(s)
        if not hay_copia:
            s.avisar(f'No despliego: sin copia verificada reciente ({motivo}).', urgente=True)
            return 1

    previo = instantanea(s)
    for n, imagen in previo['imagenes'].items():
        s.orden('docker', 'tag', imagen, f'{c.reversion}:noche-{previo["commit"][:7]}-{n}')
    escribir_json(c.estado / 'previo.json', previo)
    registro = {'fecha': hoy, 'desde': actual, 'hasta': nuevo, 'version': version(s, nuevo),
                'inicio': s.ahora().isoformat(timespec='seconds'), 'copia': motivo, 'resultado': 'en curso'}
    escribir_json(c.estado / 'ultimo.json', registro)
    with open(c.estado / 'historial.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps({'fecha': hoy, 'desde': actual, 'hasta': nuevo}) + '\n')
    nombre = f'{registro["version"] or nuevo[:7]} ({nuevo[:7]})'

    def terminar(resultado, texto, codigo, urgente=False, **extra):
        registro.update(resultado=resultado, fin=s.ahora().isoformat(timespec='seconds'), **extra)
        escribir_json(c.estado / 'ultimo.json', registro)
        s.avisar(texto, urgente=urgente)
        return codigo

    try:
        git(s, 'merge', '--ff-only', nuevo)
    except Fallo as e:
        return terminar('fallo', f'No despliego {nombre}: git no avanza ({e}). Producción sin tocar.', 1, True)
    try:
        compose(s, 'build', timeout=3600)
    except Fallo as e:
        try:
            git(s, 'reset', '--keep', actual)
            if previo.get('etiqueta'):
                s.orden('docker', 'tag', previo['etiqueta'], c.imagen)
        except Fallo as e2:
            return terminar('fallo de construcción', f'No despliego {nombre}: la imagen no se construye y git no '
                            f'vuelve a {actual[:7]} ({e2}). Contenedores sin tocar.', 2, True)
        return terminar('fallo de construcción', f'No despliego {nombre}: la imagen no se construye. '
                        f'Producción sin tocar. {e}', 1, True)
    try:
        compose(s, 'up', '-d', timeout=1800)
        nuevos = {n for n, d in configuracion(s).items() if d.get('restart') not in (None, 'no')}
        problemas = verificar(s, sorted(set(previo['en_marcha']) | nuevos))
    except Exception as e:  # cualquier error después de tocar producción obliga a revertir
        problemas = [f'error al desplegar: {e}']
    if not problemas:
        podar(s)
        return terminar('desplegado', f'Desplegada {nombre}. Todo sano.', 0)

    s.registrar('Problemas tras desplegar: ' + '; '.join(problemas))
    try:
        tras = revertir_a(s, previo)
    except Exception as e:
        tras = [f'error al revertir: {e}']
    if not tras:
        return terminar('revertido', f'{nombre} no quedó sana ({"; ".join(problemas)[:400]}). '
                        f'He vuelto a {actual[:7]} y todo está sano.', 1, True, problemas=problemas)
    return terminar('reversión fallida', f'URGENTE: {nombre} no quedó sana y la vuelta a {actual[:7]} '
                    f'tampoco: {"; ".join(tras)[:400]}', 2, True, problemas=problemas, tras_revertir=tras)


def revertir(s):
    ultimo = leer_json(s.cfg.estado / 'ultimo.json')
    previo = leer_json(s.cfg.estado / 'previo.json')
    if not ultimo or not previo:
        print('No hay ningún despliegue nocturno que revertir.')
        return 1
    if ultimo.get('resultado') in ('en curso', 'reversión fallida'):  # cortado a medias o sin volver atrás
        return recuperar(s, ultimo)
    if ultimo.get('resultado') != 'desplegado':
        print(f'El último despliegue terminó en «{ultimo.get("resultado")}»: no hay nada que revertir.')
        return 1
    actual = git(s, 'rev-parse', 'HEAD')
    if actual != ultimo['hasta']:
        print(f'Producción está en {actual[:7]}, no en la revisión del último despliegue nocturno '
              f'({ultimo["hasta"][:7]}). Revertir a mano.')
        return 1
    s.registrar(f'Reversión pedida por {os.environ.get("SUDO_USER", "?")}: {actual[:7]} -> {previo["commit"][:7]}.')
    try:
        tras = revertir_a(s, previo)
    except Exception as e:
        tras = [f'error al revertir: {e}']
    ultimo.update(resultado='revertido' if not tras else 'reversión fallida',
                  revertido=s.ahora().isoformat(timespec='seconds'), tras_revertir=tras)
    escribir_json(s.cfg.estado / 'ultimo.json', ultimo)
    if tras:
        s.avisar(f'URGENTE: la reversión manual a {previo["commit"][:7]} no quedó sana: {"; ".join(tras)[:400]}',
                 urgente=True)
        return 2
    s.avisar(f'Revertido a {previo["commit"][:7]} a petición de {os.environ.get("SUDO_USER", "?")}. Todo sano.')
    return 0


def estado(s):
    print(json.dumps({'produccion': git(s, 'rev-parse', 'HEAD'),
                      'ultimo': leer_json(s.cfg.estado / 'ultimo.json'),
                      'reversion': leer_json(s.cfg.estado / 'previo.json')}, ensure_ascii=False, indent=1))
    return 0


def recuperar_al_arrancar(s):
    ultimo = leer_json(s.cfg.estado / 'ultimo.json')
    if ultimo.get('resultado') in ('en curso', 'reversión fallida'):
        return recuperar(s, ultimo)
    return 0


def aprobar(s):
    if pwd.getpwuid(os.getuid()).pw_name != 'as' or os.environ.get('SUDO_USER'):
        print('Solo lo aprueba as directamente (sin sudo).', file=sys.stderr)
        return 64
    git(s, 'fetch', '--quiet', 'origin', 'main', timeout=300)
    actual, nuevo = git(s, 'rev-parse', 'HEAD'), git(s, 'rev-parse', 'origin/main')
    infra = cambios_de_infra(s, actual, nuevo)
    escribir_json(s.cfg.estado / 'aprobado.json', {'commit': nuevo, 'infra': infra,
                                                    'fecha': s.ahora().isoformat(timespec='seconds')})
    print(f'Aprobado {nuevo[:7]} para esta noche. Cambios de Docker: {", ".join(infra) or "ninguno"}.')
    return 0


ORDENES = {'nocturno': nocturno, 'revertir': revertir, 'estado': estado, 'aprobar': aprobar,
           'recuperar': recuperar_al_arrancar}


def _sigterm(_senal, _marco):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)  # la vuelta atrás no se interrumpe
    raise Interrumpido('SIGTERM')


def main(argv, cfg=None):
    if len(argv) != 2 or argv[1] not in ORDENES:
        print(f'Uso: {argv[0]} {{{"|".join(ORDENES)}}}', file=sys.stderr)
        return 64
    if os.geteuid() == 0:
        print('Se ejecuta como el usuario de producción, no como root.', file=sys.stderr)
        return 64
    s = Sistema(cfg or Config())
    if argv[1] == 'estado':
        return estado(s)
    with open(s.cfg.estado / 'cerrojo', 'w') as cerrojo:
        try:
            fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Ya hay un despliegue o una reversión en marcha.', file=sys.stderr)
            return 75
        signal.signal(signal.SIGTERM, _sigterm)
        try:
            return ORDENES[argv[1]](s)
        except Exception as e:
            ultimo = leer_json(s.cfg.estado / 'ultimo.json')
            if ultimo.get('resultado') == 'en curso':
                s.registrar(f'Interrumpido a mitad de «{argv[1]}»: {e}')
                return recuperar(s, ultimo)
            s.avisar(f'Error inesperado en «{argv[1]}»: {e}', urgente=True)
            return 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
