#!/usr/bin/python3 -I
"""Vigía de contenedores de Garaiz (#547): revisa producción desde fuera de Docker y avisa por correo.

Se instala como /usr/local/sbin/mugituz-vigia (de root, 0755) y lo lanza mugituz-vigia.timer cada 5 minutos con el
usuario `as` (el que ya maneja Docker en producción):

  revisar  Comprueba que cada servicio permanente de Compose (los que tienen `restart` distinto de «no») está en
           marcha y sano, y que la web pública responde. Avisa si un fallo sigue en dos revisiones seguidas, lo
           recuerda cada 6 horas mientras dure y avisa al resolverse. Un fallo de una sola revisión no avisa.
  probar   Manda un correo de prueba (y un aviso al móvil si .env tiene AVISOS_NTFY). Como root, al instalar.
  estado   Muestra los fallos en curso, la última revisión y el último envío. No lee credenciales.

Mientras el despliegue nocturno está en marcha no revisa (los contenedores se recrean y el guion ya avisa).
El correo sale por SMTP con TLS; la configuración, con la contraseña de aplicación, está en
/etc/mugituz-vigia/vigia.env (root, 0600), que systemd entrega al servicio con LoadCredential.

Solo usa la biblioteca estándar: corre con el Python del sistema, fuera de los contenedores, como un único fichero.
"""

import datetime as dt
import json
import os
import pwd
import re
import smtplib
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

# Copia literal de plataforma.comun.identidad.USER_AGENT (el guion no importa el paquete; una prueba las compara)
USER_AGENT = 'Garaiz (+https://gipuzkoa.garaiz.eus)'


@dataclass
class Config:
    repo: Path = Path('/home/as/Dbus_Position')
    estado: Path = Path('/var/lib/mugituz-vigia')
    entorno: Path = Path('/etc/mugituz-vigia/vigia.env')
    despliegue: Path = Path('/var/lib/mugituz-despliegue')
    # (dirección, texto que debe aparecer en la respuesta): la portada debe ser la app, no una página de error
    web: tuple = (('https://gipuzkoa.garaiz.eus/salud', '"ok": true'), ('https://gipuzkoa.garaiz.eus/', 'Garaiz'))
    rondas: int = 2
    recordatorio: dt.timedelta = field(default_factory=lambda: dt.timedelta(hours=6))
    intervalo_s: int = 300
    # Un despliegue nocturno «en curso» más antiguo que esto se dio por muerto (TimeoutStartSec=4h del servicio)
    despliegue_max: dt.timedelta = field(default_factory=lambda: dt.timedelta(hours=4))


class Fallo(Exception):
    """Una orden externa ha fallado."""


def leer_env(ruta):
    valores = {}
    try:
        lineas = Path(ruta).read_text(encoding='utf-8').splitlines()
    except OSError:
        return valores
    for linea in lineas:
        linea = linea.strip()
        if linea and not linea.startswith('#') and '=' in linea:
            clave, valor = linea.split('=', 1)
            valores[clave.strip()] = valor.strip().strip('"\'')
    return valores


def leer_json(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def escribir_json(ruta, datos):
    tmp = Path(f'{ruta}.tmp')
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, ruta)


def segundos(duracion):
    """'30m0s', '1h', '90s' → segundos (formato de Go que da `docker compose config`)."""
    unidades = {'h': 3600, 'm': 60, 's': 1, 'ms': 0.001, 'us': 1e-6, 'ns': 1e-9}
    return sum(float(n) * unidades[u] for n, u in re.findall(r'(\d+(?:\.\d+)?)(ms|us|ns|h|m|s)', str(duracion)))


class Sistema:
    """Todo lo que toca el exterior: Docker, red, reloj, correo y móvil. Las pruebas lo sustituyen."""

    def __init__(self, cfg):
        self.cfg = cfg

    def orden(self, *args, timeout=60):
        entorno = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': pwd.getpwuid(os.getuid()).pw_dir,
                   'LANG': 'C.UTF-8'}
        try:
            r = subprocess.run(args, cwd=self.cfg.repo, env=entorno, capture_output=True, text=True,
                               timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Fallo(f'{" ".join(args[:3])}: {type(e).__name__}') from e
        if r.returncode:
            raise Fallo(f'{" ".join(args[:3])}: código {r.returncode}: {(r.stderr or r.stdout).strip()[-300:]}')
        return r.stdout

    def http(self, url, timeout=20):
        """(código, primeros 64 KB del cuerpo); código 0 si no hubo respuesta."""
        peticion = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Cache-Control': 'no-cache'})
        try:
            with urllib.request.urlopen(peticion, timeout=timeout) as r:  # noqa: S310 (web pública propia)
                return r.status, r.read(65536).decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            return e.code, ''
        except (OSError, ValueError) as e:
            return 0, type(getattr(e, 'reason', None) or e).__name__

    def ahora(self):
        return dt.datetime.now(dt.timezone.utc)

    def registrar(self, texto):
        print(texto, flush=True)  # al diario de systemd: journalctl -u mugituz-vigia

    def credenciales(self):
        """La configuración del correo: la copia que systemd deja en $CREDENTIALS_DIRECTORY o, como root, el
        fichero original."""
        directorio = os.environ.get('CREDENTIALS_DIRECTORY')
        if directorio and (Path(directorio) / 'vigia.env').is_file():
            return leer_env(Path(directorio) / 'vigia.env')
        return leer_env(self.cfg.entorno)

    def correo(self, conf, asunto, cuerpo):
        """Envía por SMTP con TLS obligatorio (465 directo, cualquier otro puerto con STARTTLS). True si sale."""
        mensaje = EmailMessage()
        mensaje['Subject'] = asunto
        mensaje['From'] = conf.get('VIGIA_CORREO_DE') or conf['VIGIA_SMTP_USUARIO']
        mensaje['To'] = conf['VIGIA_CORREO_PARA']
        mensaje['Date'] = formatdate(localtime=True)
        mensaje['Message-ID'] = make_msgid(domain='garaiz.eus')
        mensaje.set_content(cuerpo)
        servidor, puerto = conf['VIGIA_SMTP_SERVIDOR'], int(conf.get('VIGIA_SMTP_PUERTO') or 587)
        contexto = ssl.create_default_context()
        try:
            if puerto == 465:
                smtp = smtplib.SMTP_SSL(servidor, puerto, timeout=30, context=contexto)
            else:
                smtp = smtplib.SMTP(servidor, puerto, timeout=30)
                smtp.starttls(context=contexto)
            with smtp:
                smtp.login(conf['VIGIA_SMTP_USUARIO'], conf['VIGIA_SMTP_CLAVE'])
                smtp.send_message(mensaje)
            return True
        except (smtplib.SMTPException, OSError, ValueError) as e:
            # Solo el tipo: el mensaje de algunos servidores repite el usuario
            self.registrar(f'No salió el correo: {type(e).__name__}')
            return False

    def movil(self, tema, asunto, cuerpo, urgente):
        cabeceras = {'Title': asunto, 'Priority': 'high' if urgente else 'default', 'User-Agent': USER_AGENT}
        try:
            urllib.request.urlopen(urllib.request.Request(tema, data=cuerpo.encode(), headers=cabeceras),  # noqa: S310
                                   timeout=20).close()
            return True
        except (OSError, ValueError) as e:
            self.registrar(f'No salió el aviso al móvil: {type(e).__name__}')
            return False


# ---------------------------------------------------------------- canales

CAMPOS_CORREO = ('VIGIA_SMTP_SERVIDOR', 'VIGIA_SMTP_USUARIO', 'VIGIA_SMTP_CLAVE', 'VIGIA_CORREO_PARA')


def canales(s):
    conf = s.credenciales()
    correo = conf if all(conf.get(c) for c in CAMPOS_CORREO) else None
    tema = leer_env(s.cfg.repo / '.env').get('AVISOS_NTFY') or None
    return correo, tema


def avisar(s, asunto, cuerpo, urgente=False):
    """Manda por todos los canales configurados. True si salió por alguno (o si no hay ninguno: queda en el
    diario). Devuelve también qué pasó con cada canal, para `estado`."""
    s.registrar(f'AVISO {asunto} | {cuerpo}'.replace('\n', ' / ')[:2000])
    correo, tema = canales(s)
    resultado = {}
    if correo:
        resultado['correo'] = s.correo(correo, asunto, cuerpo)
    if tema:
        resultado['movil'] = s.movil(tema, asunto, cuerpo, urgente)
    return (any(resultado.values()) if resultado else True), resultado


# ---------------------------------------------------------------- revisión

def despliegue_en_marcha(s):
    ultimo = leer_json(s.cfg.despliegue / 'ultimo.json')
    if ultimo.get('resultado') != 'en curso':
        return False
    try:
        inicio = dt.datetime.fromisoformat(ultimo['inicio'])
    except (KeyError, TypeError, ValueError):
        return False
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=dt.timezone.utc)
    return s.ahora() - inicio < s.cfg.despliegue_max


def filas_ps(salida):
    salida = salida.strip()
    if salida.startswith('['):
        return json.loads(salida)
    return [json.loads(linea) for linea in salida.splitlines() if linea.strip()]


def fallos_contenedores(s):
    try:
        config = json.loads(s.orden('docker', 'compose', 'config', '--format', 'json')).get('services', {})
        filas = filas_ps(s.orden('docker', 'compose', 'ps', '-a', '--format', 'json'))
    except (Fallo, ValueError) as e:
        return [{'clave': 'docker', 'texto': f'Docker no responde ({str(e)[:200]})'}]
    ps = {}
    for f in filas:  # un `compose run` deja otra fila del mismo servicio: cuenta la que está en marcha
        previa = ps.get(f.get('Service'))
        if previa is None or (previa.get('State') != 'running' and f.get('State') == 'running'):
            ps[f.get('Service')] = f
    fallos = []
    for nombre, d in sorted(config.items()):
        if d.get('restart') in (None, 'no'):
            continue  # tareas de una vez (preparar-bd, migrar)
        c = ps.get(nombre)
        clave, cabeza = f'contenedor:{nombre}', f'Contenedor {nombre}'
        lento = segundos((d.get('healthcheck') or {}).get('interval', '0s')) >= s.cfg.intervalo_s
        if not c:
            fallos.append({'clave': clave, 'texto': f'{cabeza}: no existe'})
        elif c.get('State') != 'running':
            fallos.append({'clave': clave, 'texto': f'{cabeza}: {c.get("State") or "?"} '
                                                    f'(código {c.get("ExitCode", "?")})'})
        elif c.get('Health') == 'unhealthy':
            fallos.append({'clave': clave, 'texto': f'{cabeza}: unhealthy'})
        elif c.get('Health') == 'starting' and not lento:
            fallos.append({'clave': clave, 'texto': f'{cabeza}: sigue arrancando (starting)'})
    return fallos


def fallos_web(s):
    fallos = []
    for url, palabra in s.cfg.web:
        codigo, cuerpo = s.http(url)
        if not 200 <= codigo < 300:
            fallos.append({'clave': f'web:{url}', 'texto': f'Web pública {url}: '
                                                         f'{"responde " + str(codigo) if codigo else "sin respuesta (" + cuerpo + ")"}'})
        elif palabra not in cuerpo:
            fallos.append({'clave': f'web:{url}', 'texto': f'Web pública {url}: responde {codigo} sin «{palabra}»'})
    return fallos


def procesar(activas, fallos, ahora, rondas, recordatorio):
    """Mismas reglas que el vigilante de Docker (plataforma/vigilancia/vigilante.py): avisa a la segunda revisión
    seguida, recuerda cada `recordatorio` y avisa al resolverse; un fallo de una sola revisión se olvida.
    Devuelve (nuevos, recordatorios, resueltos) sin marcar nada: se marcan solo si el aviso sale."""
    vistos = set()
    nuevos, recordar = [], []
    for f in fallos:
        vistos.add(f['clave'])
        e = activas.setdefault(f['clave'], {'rondas': 0, 'desde': ahora.isoformat(timespec='seconds'),
                                            'avisado': None})
        e['texto'] = f['texto']
        e['rondas'] += 1
        if not e['avisado'] and e['rondas'] >= rondas:
            nuevos.append(f['clave'])
        elif e['avisado'] and ahora - dt.datetime.fromisoformat(e['avisado']) >= recordatorio:
            recordar.append(f['clave'])
    resueltos = []
    for clave in [c for c in activas if c not in vistos]:
        if activas[clave]['avisado']:
            resueltos.append(clave)  # se borra cuando salga el aviso de resuelto
        else:
            del activas[clave]  # fallo puntual: no se avisa
    return nuevos, recordar, resueltos


def duracion(activa, ahora):
    minutos = int((ahora - dt.datetime.fromisoformat(activa['desde'])).total_seconds() // 60)
    return f'{minutos} min' if minutos < 120 else f'{minutos // 60} h'


def mensaje(activas, nuevos, recordar, resueltos, ahora):
    if nuevos:
        asunto = 'Garaiz: problema en producción'
    elif recordar:
        asunto = 'Garaiz: sigue el problema en producción'
    else:
        asunto = 'Garaiz: resuelto'
    partes = []
    if nuevos:
        partes.append('Problema detectado (dos revisiones seguidas):\n' +
                      '\n'.join(f'- {activas[c]["texto"]}' for c in nuevos))
    if recordar:
        partes.append('Sigue:\n' + '\n'.join(f'- {activas[c]["texto"]} (desde hace {duracion(activas[c], ahora)})'
                                             for c in recordar))
    if resueltos:
        partes.append('Resuelto:\n' + '\n'.join(f'- {activas[c]["texto"]} (duró unos {duracion(activas[c], ahora)})'
                                                for c in resueltos))
    local = ahora.astimezone().strftime('%d/%m/%Y %H:%M')
    partes.append(f'Revisión de las {local} desde la Raspberry (mugituz-vigia). Registro: '
                  f'journalctl -u mugituz-vigia. Si producción falla de día: '
                  f'sudo -u as /usr/local/sbin/mugituz-despliegue revertir')
    return asunto, '\n\n'.join(partes)


def revisar(s):
    c = s.cfg
    ahora = s.ahora()
    if despliegue_en_marcha(s):
        s.registrar('Despliegue nocturno en marcha: no reviso esta vez.')
        return 0
    fallos = fallos_contenedores(s) + fallos_web(s)
    datos = leer_json(c.estado / 'estado.json')
    activas = datos.get('activas', {})
    nuevos, recordar, resueltos = procesar(activas, fallos, ahora, c.rondas, c.recordatorio)
    correo, tema = canales(s)
    datos.update(activas=activas, ultima_revision=ahora.isoformat(timespec='seconds'),
                 fallos_ahora=[f['texto'] for f in fallos],
                 canales={'correo': bool(correo), 'movil': bool(tema)})
    if nuevos or recordar or resueltos:
        asunto, cuerpo = mensaje(activas, nuevos, recordar, resueltos, ahora)
        salio, por_canal = avisar(s, asunto, cuerpo, urgente=bool(nuevos))
        datos['ultimo_envio'] = {'fecha': ahora.isoformat(timespec='seconds'), 'asunto': asunto, **por_canal}
        if salio:
            for clave in nuevos + recordar:
                activas[clave]['avisado'] = ahora.isoformat(timespec='seconds')
            for clave in resueltos:
                del activas[clave]
    s.registrar(f'Revisión: {len(fallos)} fallo(s)' + ''.join(f'\n  - {f["texto"]}' for f in fallos))
    escribir_json(c.estado / 'estado.json', datos)
    return 0


def probar(s):
    correo, tema = canales(s)
    if not correo:
        print(f'Falta la configuración del correo en {s.cfg.entorno} ({", ".join(CAMPOS_CORREO)}).',
              file=sys.stderr)
        return 1
    cuerpo = (f'Correo de prueba del vigía de contenedores de Garaiz, enviado desde {socket.gethostname()}.\n'
              'Si lo lees, los avisos de producción te llegarán aquí: un contenedor caído o sin salud, o la web '
              'pública sin responder durante dos revisiones seguidas (unos 10 minutos), un recordatorio cada 6 '
              'horas y otro correo cuando se resuelva.')
    ok = s.correo(correo, 'Garaiz: correo de prueba del vigía', cuerpo)
    if tema:
        s.movil(tema, 'Garaiz: prueba del vigía', 'Prueba del vigía de contenedores (también por correo).', False)
    print('Correo de prueba enviado.' if ok else 'No se pudo enviar el correo de prueba (ver arriba).')
    return 0 if ok else 1


def estado(s):
    print(json.dumps(leer_json(s.cfg.estado / 'estado.json'), ensure_ascii=False, indent=1))
    return 0


ORDENES = {'revisar': revisar, 'probar': probar, 'estado': estado}


def main(argv, cfg=None, sistema=None):
    if len(argv) != 2 or argv[1] not in ORDENES:
        print(f'Uso: {argv[0]} {{{"|".join(ORDENES)}}}', file=sys.stderr)
        return 64
    if argv[1] == 'revisar' and os.geteuid() == 0:
        print('La revisión se ejecuta como as (mugituz-vigia.timer), no como root.', file=sys.stderr)
        return 64
    s = sistema or Sistema(cfg or Config())
    return ORDENES[argv[1]](s)


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
