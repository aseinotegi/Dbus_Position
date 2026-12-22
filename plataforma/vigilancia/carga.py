"""Prueba de carga de Garaiz (#519): usuarios parecidos a los reales, por escalones, con tope y parada automática.

Cada usuario virtual abre la app como un navegador (la página, sus módulos, los datos de arranque, los recorridos de
los buses y trozos del fondo) y se queda con ella abierta: pide el directo cada 15 s, los trenes y las bicis cada
30 s y, según su perfil, mira una parada, sigue un bus, busca viajes en «Ir» con orígenes y destinos variados o
consulta Cerca. Se sube por escalones de usuarios a la vez y, al terminar o pararse, se baja a uno solo para ver si
el servidor se recupera.

Parada automática, fijada antes de empezar: ``/salud`` sin respuesta correcta dos veces seguidas, más del
``--umbral-errores`` de errores (5xx, tiempo agotado o conexión rota) en los últimos 30 s, un escalón con el peor 5 %
por encima de ``--umbral-lento`` segundos, o la ventana de la copia y el despliegue nocturno (03:20–04:40).

Límites por IP: el servidor del mapa cuenta las peticiones por la IP de ``CF-Connecting-IP`` (la pone Cloudflare).
En la red local, ``--ip-simulada`` da a cada usuario virtual su propia dirección de pruebas (198.18.0.0/15, RFC
2544), así que cada uno tiene su cubo de fichas como una persona real y los límites siguen puestos. Desde fuera,
Cloudflare pone la IP de la máquina: todos los usuarios de una máquina comparten cubo, y por eso el workflow
«Prueba de carga» reparte los usuarios entre varias máquinas. Los 429 se cuentan aparte de los errores.

Uso (sin dependencias fuera de la biblioteca estándar; los navegadores necesitan Playwright en un venv aparte):
    python -m plataforma.vigilancia.carga --base http://<raspberry>:8002 --ip-simulada --vigilar-local \\
        --escalones 5,10,20,40 --duracion 120 --salida carga.json
    python -m plataforma.vigilancia.carga --base https://<dominio> --escalones 2,5,10 --duracion 90
Con ``--solo-vigilar SEGUNDOS`` no genera carga: solo mide la Raspberry (para acompañar la prueba desde fuera).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import ssl
import sys
import time
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo('Europe/Madrid')
VENTANA_NOCTURNA = (dtime(3, 20), dtime(4, 40))   # copia verificada 03:30 y despliegue 04:00, con margen
USER_AGENT = 'garaiz-carga/1 (prueba de carga del propio equipo)'
TIEMPO_MAX_S = 30.0                               # una petición que tarda más cuenta como error
CONCURRENCIA_NAVEGADOR = 6                        # conexiones a la vez por usuario, como un navegador con HTTP/1.1
MEZCLA_POR_DEFECTO = {'mapa': 25, 'parada': 20, 'seguir': 15, 'ir': 20, 'cerca': 20}
APIS_INICIO = ('/api/datos', '/api/rutas', '/api/lineas', '/api/plan/paradas', '/api/plan/vias',
               '/api/plan/bidegorris', '/api/plan/bici', '/api/plan/vehiculos', '/api/plan/avisos')
TROZOS_FONDO = 14                                 # peticiones Range al fondo al abrir (medido en un navegador)
REFRESCO_DATOS_S, REFRESCO_TRENES_S, REFRESCO_PARADA_S = 15, 30, 20
CADA_SALUD_S = CADA_ERRORES_S = CADA_MUESTRA_S = 5   # vigías: /salud, tasa de errores y recursos


# ---------------------------------------------------------------------------------------------------- configuración

def escalones(texto, tope):
    """'5,10,20' -> [5, 10, 20]: crecientes, positivos y sin pasar del tope (se valida todo antes de empezar)."""
    try:
        valores = [int(x) for x in texto.split(',') if x.strip()]
    except ValueError:
        raise ValueError(f'Escalones no numéricos: {texto!r}') from None
    if not valores or any(v <= 0 for v in valores) or valores != sorted(set(valores)):
        raise ValueError('Los escalones deben ser enteros positivos y crecientes')
    if valores[-1] > tope:
        raise ValueError(f'El escalón {valores[-1]} pasa del tope de {tope} usuarios')
    return valores


def mezcla(texto):
    """'mapa=1,ir=3' -> pesos por perfil (perfiles conocidos, pesos ≥ 0 y alguno positivo)."""
    if not texto:
        return dict(MEZCLA_POR_DEFECTO)
    pesos = {}
    for trozo in texto.split(','):
        nombre, _, peso = trozo.partition('=')
        nombre = nombre.strip()
        if nombre not in MEZCLA_POR_DEFECTO:
            raise ValueError(f'Perfil desconocido: {nombre!r} (hay {", ".join(MEZCLA_POR_DEFECTO)})')
        try:
            pesos[nombre] = float(peso)
        except ValueError:
            raise ValueError(f'Peso no numérico para {nombre}') from None
    if any(p < 0 for p in pesos.values()) or not any(pesos.values()):
        raise ValueError('Los pesos deben ser ≥ 0 y alguno positivo')
    return pesos


def en_ventana_nocturna(instante, ventana=VENTANA_NOCTURNA):
    h = instante.astimezone(LOCAL).time()
    return ventana[0] <= h < ventana[1]


def pisa_ventana_nocturna(inicio, duracion_s, ventana=VENTANA_NOCTURNA):
    """¿Algún momento entre ``inicio`` y ``inicio + duracion_s`` cae en la ventana nocturna? (por minutos)"""
    paso = timedelta(minutes=1)
    t, fin = inicio, inicio + timedelta(seconds=duracion_s)
    while t <= fin:
        if en_ventana_nocturna(t, ventana):
            return True
        t += paso
    return en_ventana_nocturna(fin, ventana)


def ip_simulada(n):
    """Dirección de pruebas única para el usuario ``n`` dentro de 198.18.0.0/15 (RFC 2544, nunca enrutable)."""
    if not 0 <= n < 2 ** 17 - 2:
        raise ValueError('Demasiados usuarios para 198.18.0.0/15')
    n += 1
    return f'198.{18 + (n >> 16)}.{(n >> 8) & 255}.{n & 255}'


# ---------------------------------------------------------------------------------------------------- medida

@dataclass
class Peticion:
    t: float          # segundos desde el inicio de la prueba
    tipo: str         # pagina, estatico, fondo, datos, api, plan, parada, salud…
    estado: int       # 0: tiempo agotado o conexión rota
    s: float          # duración (conexión incluida)
    bytes: int
    cache: str | None = None    # cf-cache-status si pasa por Cloudflare


def percentil(valores, p):
    """Percentil por rango más cercano (None si no hay valores)."""
    if not valores:
        return None
    orden = sorted(valores)
    return orden[max(0, math.ceil(p / 100 * len(orden)) - 1)]


def es_error(estado):
    return estado == 0 or estado >= 500


def resumen(peticiones, duracion_s):
    """Cifras de un tramo: peticiones/s, mediana y peor 5 % de las atendidas, errores y 429 aparte, caché."""
    atendidas = [p.s for p in peticiones if 200 <= p.estado < 400]
    errores = sum(1 for p in peticiones if es_error(p.estado))
    limitadas = sum(1 for p in peticiones if p.estado == 429)
    total = len(peticiones)
    por_tipo = {}
    for tipo in sorted({p.tipo for p in peticiones}):
        de_tipo = [p for p in peticiones if p.tipo == tipo]
        bien = [p.s for p in de_tipo if 200 <= p.estado < 400]
        por_tipo[tipo] = {'n': len(de_tipo), 'mediana_s': redondear(percentil(bien, 50)),
                          'p95_s': redondear(percentil(bien, 95)),
                          'errores': sum(1 for p in de_tipo if es_error(p.estado)),
                          'limitadas': sum(1 for p in de_tipo if p.estado == 429)}
    cache = Counter(p.cache or 'sin cabecera' for p in peticiones if p.estado)
    return {'peticiones': total, 'por_s': round(total / duracion_s, 2) if duracion_s > 0 else None,
            'mediana_s': redondear(percentil(atendidas, 50)), 'p95_s': redondear(percentil(atendidas, 95)),
            'max_s': redondear(max(atendidas) if atendidas else None),
            'errores': errores, 'tasa_errores': round(errores / total, 4) if total else 0.0,
            'limitadas_429': limitadas, 'otros_4xx': sum(1 for p in peticiones if 400 <= p.estado < 500
                                                         and p.estado != 429),
            'codigos': dict(Counter(str(p.estado) for p in peticiones)),
            'bytes': sum(p.bytes for p in peticiones), 'cache': dict(cache), 'por_tipo': por_tipo}


def redondear(x, n=3):
    return None if x is None else round(x, n)


def decidir_parada(ventana, umbral_errores, minimo=50):
    """Motivo para parar por errores en una ventana reciente de peticiones, o None. Con menos de ``minimo``
    peticiones no se decide (un fallo suelto con poca carga no es una tasa)."""
    if len(ventana) < minimo:
        return None
    errores = sum(1 for p in ventana if es_error(p.estado))
    tasa = errores / len(ventana)
    if tasa > umbral_errores:
        return f'errores {tasa:.1%} > {umbral_errores:.0%} en los últimos 30 s ({errores} de {len(ventana)})'
    return None


class Vigia:
    """Cuenta los fallos seguidos de /salud: con ``seguidos`` o más, hay que parar."""

    def __init__(self, seguidos=2):
        self.seguidos, self.fallos, self.historial = seguidos, 0, []

    def anotar(self, t, estado, s):
        bien = estado == 200
        self.fallos = 0 if bien else self.fallos + 1
        self.historial.append({'t': round(t, 1), 'estado': estado, 's': round(s, 3)})
        return None if self.fallos < self.seguidos else f'/salud falla {self.fallos} veces seguidas (último: {estado})'


# ---------------------------------------------------------------------------------------------------- HTTP

class Cliente:
    """GET mínimo sobre asyncio (una conexión por petición, como el servidor del mapa, que habla HTTP/1.0)."""

    def __init__(self, base, tiempo_max=TIEMPO_MAX_S):
        u = urlsplit(base.rstrip('/'))
        if u.scheme not in ('http', 'https') or not u.hostname:
            raise ValueError(f'Base no válida: {base!r}')
        self.host, self.tls = u.hostname, u.scheme == 'https'
        self.puerto = u.port or (443 if self.tls else 80)
        self.cabecera_host = u.netloc
        self.prefijo = u.path
        self.tiempo_max = tiempo_max
        self.ctx = ssl.create_default_context() if self.tls else None

    async def get(self, ruta, cabeceras=None):
        """(estado, bytes, segundos, cabeceras en minúsculas). Estado 0 si se agota el tiempo o se corta."""
        t0 = time.monotonic()
        try:
            return await asyncio.wait_for(self._get(ruta, cabeceras or {}, t0), self.tiempo_max)
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
            return 0, 0, time.monotonic() - t0, {}

    async def _get(self, ruta, cabeceras, t0):
        lector, escritor = await asyncio.open_connection(self.host, self.puerto, ssl=self.ctx,
                                                         server_hostname=self.host if self.tls else None)
        try:
            lineas = [f'GET {self.prefijo}{ruta} HTTP/1.1', f'Host: {self.cabecera_host}', 'Connection: close',
                      f'User-Agent: {USER_AGENT}', 'Accept-Encoding: gzip, br']
            lineas += [f'{k}: {v}' for k, v in cabeceras.items()]
            escritor.write(('\r\n'.join(lineas) + '\r\n\r\n').encode('latin-1'))
            await escritor.drain()
            crudo = await lector.readuntil(b'\r\n\r\n')
            primera, *resto = crudo.decode('latin-1').split('\r\n')
            estado = int(primera.split()[1])
            cab = {}
            for linea in resto:
                if ':' in linea:
                    k, v = linea.split(':', 1)
                    cab[k.strip().lower()] = v.strip()
            leidos = await self._cuerpo(lector, cab)
            return estado, leidos, time.monotonic() - t0, cab
        finally:
            escritor.close()
            try:
                await escritor.wait_closed()
            except (OSError, ssl.SSLError):
                pass

    @staticmethod
    async def _cuerpo(lector, cab):
        if 'content-length' in cab:
            falta, leidos = int(cab['content-length']), 0
            while falta > 0:
                trozo = await lector.read(min(falta, 65536))
                if not trozo:
                    raise asyncio.IncompleteReadError(b'', falta)
                falta -= len(trozo)
                leidos += len(trozo)
            return leidos
        if 'chunked' in cab.get('transfer-encoding', '').lower():
            leidos = 0
            while True:
                tam = int((await lector.readuntil(b'\r\n')).split(b';')[0].strip() or b'0', 16)
                if tam == 0:
                    await lector.readuntil(b'\r\n')
                    return leidos
                leidos += len(await lector.readexactly(tam + 2)) - 2
        leidos = 0
        while trozo := await lector.read(65536):
            leidos += len(trozo)
        return leidos


# ---------------------------------------------------------------------------------------------------- escenario

@dataclass
class Escenario:
    """Lo que pide la app real, sacado del propio servidor antes de empezar (datos públicos, nada de usuarios)."""
    estaticos: list = field(default_factory=list)     # módulos, estilo e imágenes que pide la página
    shapes: list = field(default_factory=list)        # recorridos de los buses que se ven
    vehiculos: list = field(default_factory=list)     # (viaje, parada, lat, lon, shape)
    paradas: list = field(default_factory=list)       # (id, nombre, lat, lon)
    paradas_dbus: list = field(default_factory=list)  # ids de Dbus para /api/parada
    fondo_bytes: int = 0


REF_ESTATICA = re.compile(r'''["'(](\.?/?[A-Za-z0-9_./-]+\.(?:js|css|svg|webp|png|webmanifest)'''
                          r'''(?:\?v=[0-9a-f]+)?)["')]''')
IMPORT_MODULO = re.compile(r"""from\s*['"]\./([A-Za-z0-9_-]+\.js\?v=[0-9a-f]+)['"]""")


def referencias_estaticas(html):
    """Rutas propias (no CDN) que una página o un módulo referencian, normalizadas con '/' delante."""
    salida = []
    for ref in REF_ESTATICA.findall(html):
        if '//' in ref:
            continue
        ruta = '/' + ref.lstrip('./')
        if ruta not in salida:
            salida.append(ruta)
    return salida


def preparar_escenario(base, cabeceras=None, tiempo_max=20):
    def leer(ruta, extra=None):
        pet = urllib.request.Request(base.rstrip('/') + ruta,
                                     headers={'User-Agent': USER_AGENT, **(cabeceras or {}), **(extra or {})})
        # la base ya pasó por Cliente (solo http o https)
        with urllib.request.urlopen(pet, timeout=tiempo_max) as r:   # nosec B310
            return r.read(), r.headers

    esc = Escenario()
    html = leer('/')[0].decode('utf-8', 'replace')
    pendientes = referencias_estaticas(html)
    vistos = set()
    while pendientes:                    # los módulos importan otros módulos versionados
        ruta = pendientes.pop(0)
        if ruta in vistos:
            continue
        vistos.add(ruta)
        esc.estaticos.append(ruta)
        if ruta.split('?')[0].endswith('.js'):
            texto = leer(ruta)[0].decode('utf-8', 'replace')
            pendientes += ['/' + m for m in IMPORT_MODULO.findall(texto) if '/' + m not in vistos]
    for grupo in ('bus', 'euskotren', 'renfe'):
        if f'/vehiculos/{grupo}.webp' not in esc.estaticos:
            esc.estaticos.append(f'/vehiculos/{grupo}.webp')
    datos = json.loads(leer('/api/datos')[0])
    for v in datos.get('vehiculos', []):
        shape = (v.get('via') or {}).get('shape')
        if shape and shape not in esc.shapes:
            esc.shapes.append(shape)
        if v.get('viaje_id') and (v.get('parada') or {}).get('id') and v.get('lat') is not None:
            esc.vehiculos.append((v['viaje_id'], v['parada']['id'], v['lat'], v['lon'], shape))
    paradas = json.loads(leer('/api/plan/paradas')[0])
    campos = paradas.get('campos', [])
    for fila in paradas.get('paradas', []):
        p = dict(zip(campos, fila))
        esc.paradas.append((p['id'], p.get('nombre') or '', p['lat'], p['lon']))
        if str(p['id']).startswith('dbus:'):
            esc.paradas_dbus.append(str(p['id']).split(':', 1)[1])
    try:
        _, cab = leer('/fondo/gipuzkoa.pmtiles', {'Range': 'bytes=0-16383'})
        esc.fondo_bytes = int((cab.get('Content-Range') or '/0').rsplit('/', 1)[1])
    except (OSError, ValueError):
        esc.fondo_bytes = 0
    if not esc.paradas:
        raise RuntimeError('El servidor no devuelve paradas: no se puede preparar la prueba')
    return esc


def distancia_m(a, b):
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371000 * math.hypot(dlat, dlon)


def viaje_al_azar(esc, azar, minimo_m=1000):
    """(desde, hasta) en «lat,lon» de dos paradas distintas a más de ``minimo_m``: orígenes y destinos variados."""
    for _ in range(50):
        a, b = azar.sample(esc.paradas, 2)
        if distancia_m(a[2:], b[2:]) >= minimo_m:
            return f'{a[2]:.6f},{a[3]:.6f}', f'{b[2]:.6f},{b[3]:.6f}'
    a, b = azar.sample(esc.paradas, 2)
    return f'{a[2]:.6f},{a[3]:.6f}', f'{b[2]:.6f},{b[3]:.6f}'


def cercanas(esc, punto, n=4):
    return [p[0] for p in sorted(esc.paradas, key=lambda p: distancia_m(punto, p[2:]))[:n]]


# ---------------------------------------------------------------------------------------------------- usuarios

class Prueba:
    def __init__(self, cliente, esc, ip_simulada_on, semilla=None, apertura=True):
        self.cliente, self.esc, self.ip_on, self.apertura = cliente, esc, ip_simulada_on, apertura
        self.peticiones = []
        self.aperturas = []                 # (t, segundos hasta tener la app cargada)
        self.t0 = time.monotonic()
        self.azar = random.Random(semilla)

    def ahora(self):
        return time.monotonic() - self.t0

    async def pedir(self, ip, ruta, tipo, extra=None):
        cab = dict(extra or {})
        if ip:
            cab['CF-Connecting-IP'] = ip
        t = self.ahora()
        estado, n, s, resp = await self.cliente.get(ruta, cab)
        pet = Peticion(t, tipo, estado, round(s, 4), n, resp.get('cf-cache-status'))
        self.peticiones.append(pet)
        return pet

    async def en_paralelo(self, ip, trabajos):
        sem = asyncio.Semaphore(CONCURRENCIA_NAVEGADOR)

        async def uno(ruta, tipo, extra):
            async with sem:
                await self.pedir(ip, ruta, tipo, extra)
        await asyncio.gather(*(uno(*t) for t in trabajos))

    async def abrir(self, ip, azar):
        """Lo que hace el navegador al abrir la app (medido el 22/12/2026: ~145 peticiones propias en 1 min)."""
        t = self.ahora()
        await self.pedir(ip, '/', 'pagina')
        await self.en_paralelo(ip, [(r, 'estatico', None) for r in self.esc.estaticos])
        apis = [(r, 'datos' if r == '/api/datos' else 'api', None) for r in APIS_INICIO]
        apis += [(f'/api/recorrido?shape={s}', 'recorrido', None) for s in self.esc.shapes]
        trozos = [('/fondo/gipuzkoa.pmtiles', 'fondo', {'Range': 'bytes=0-16383'})]
        if self.esc.fondo_bytes > 200000:
            for _ in range(TROZOS_FONDO - 1):
                inicio = azar.randrange(16384, self.esc.fondo_bytes - 70000)
                trozos.append(('/fondo/gipuzkoa.pmtiles', 'fondo',
                               {'Range': f'bytes={inicio}-{inicio + azar.randrange(8000, 64000)}'}))
        await self.en_paralelo(ip, apis + trozos)
        self.aperturas.append((t, self.ahora() - t))

    async def usuario(self, n, perfil, parar):
        ip = ip_simulada(n) if self.ip_on else None
        azar = random.Random(self.azar.random())
        try:
            if self.apertura:
                await self.abrir(ip, azar)
            proximo = {'datos': REFRESCO_DATOS_S * azar.random(), 'trenes': REFRESCO_TRENES_S * azar.random(),
                       'perfil': 5 * azar.random(), 'recorrido': 60 + 30 * azar.random()}
            inicio = self.ahora()
            estado = {'parada': None, 'vehiculo': None, 'punto': None}
            while not parar.is_set():
                ya = self.ahora() - inicio
                if ya >= proximo['datos']:
                    proximo['datos'] += REFRESCO_DATOS_S
                    await self.pedir(ip, '/api/datos', 'datos')
                if ya >= proximo['trenes']:
                    proximo['trenes'] += REFRESCO_TRENES_S
                    await self.en_paralelo(ip, [('/api/plan/vehiculos', 'api', None), ('/api/plan/bici', 'api', None)])
                if ya >= proximo['recorrido'] and self.esc.shapes:     # aparece un bus con recorrido nuevo
                    proximo['recorrido'] += 60 + 30 * azar.random()
                    await self.pedir(ip, f'/api/recorrido?shape={azar.choice(self.esc.shapes)}', 'recorrido')
                if ya >= proximo['perfil']:
                    proximo['perfil'] += await self.accion(perfil, ip, azar, estado)
                await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            pass

    async def accion(self, perfil, ip, azar, estado):
        """Lo propio de cada perfil; devuelve los segundos hasta la siguiente vez."""
        esc = self.esc
        if perfil == 'parada' and esc.paradas_dbus:
            if estado['parada'] is None or azar.random() < 0.2:
                estado['parada'] = azar.choice(esc.paradas_dbus)
                await self.pedir(ip, f'/api/plan/parada?id=dbus:{estado["parada"]}', 'parada')
            await self.pedir(ip, f'/api/parada?id={estado["parada"]}', 'parada')
            return REFRESCO_PARADA_S
        if perfil == 'seguir' and esc.vehiculos:
            if estado['vehiculo'] is None or azar.random() < 0.1:
                estado['vehiculo'] = azar.choice(esc.vehiculos)
            viaje, parada, lat, lon, shape = estado['vehiculo']
            q = urlencode({'viaje': viaje, 'parada': f'dbus:{parada}', 'lat': f'{lat:.6f}', 'lon': f'{lon:.6f}'})
            await self.pedir(ip, f'/api/plan/tramo?{q}', 'api')
            return REFRESCO_PARADA_S
        if perfil == 'ir':
            desde, hasta = viaje_al_azar(esc, azar)
            nombre = azar.choice(esc.paradas)[1] or 'Gros'
            for largo in (3, 6):          # se escribe un nombre: el buscador pregunta mientras tanto
                await self.pedir(ip, '/api/plan/lugares?' + urlencode({'q': nombre[:largo]}), 'api')
            await self.pedir(ip, '/api/plan/planificar?' + urlencode({'desde': desde, 'hasta': hasta}), 'plan')
            return 60 + 60 * azar.random()
        if perfil == 'cerca':
            if estado['punto'] is None or azar.random() < 0.1:
                p = azar.choice(esc.paradas)
                estado['punto'] = (p[2] + azar.uniform(-0.003, 0.003), p[3] + azar.uniform(-0.003, 0.003))
            await self.en_paralelo(ip, [(f'/api/plan/parada?id={i}', 'parada', None)
                                        for i in cercanas(esc, estado['punto'])])
            return REFRESCO_PARADA_S
        return 3600                        # «mapa»: solo el directo de fondo


def repartir(n, pesos, azar):
    """Perfil de cada uno de ``n`` usuarios según los pesos (proporcional, el resto al azar)."""
    total = sum(pesos.values())
    perfiles = []
    for nombre, peso in pesos.items():
        perfiles += [nombre] * int(n * peso / total)
    candidatos = [k for k, v in pesos.items() if v > 0]
    while len(perfiles) < n:
        perfiles.append(azar.choices(candidatos, [pesos[k] for k in candidatos])[0])
    azar.shuffle(perfiles)
    return perfiles


# ---------------------------------------------------------------------------------------------------- vigilancia local

PROCESOS = {
    'mapa': lambda c: 'operadores.dbus mapa' in c and '--intervalo' in c and '--simular' not in c,
    'simulacion': lambda c: 'operadores.dbus mapa' in c and '--simular' in c,
    'planificador': lambda c: 'plataforma.planificador.api' in c,
    'postgres': lambda c: c.startswith('postgres: ') and ' transporte ' in c,
    'tunel': lambda c: c.startswith('cloudflared') and '/run/secrets/tunel_token' in c,
}


def localizar_cgroups(proc=Path('/proc'), raiz=Path('/sys/fs/cgroup')):
    """{servicio: carpeta del cgroup} de los contenedores de Garaiz, buscando sus procesos (si es único)."""
    encontrados = {k: set() for k in PROCESOS}
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            c = (d / 'cmdline').read_bytes().replace(b'\0', b' ').decode('utf-8', 'replace').strip()
            if not c:
                continue
            for nombre, coincide in PROCESOS.items():
                if coincide(c):
                    ruta = (d / 'cgroup').read_text().strip().split('::', 1)[-1]
                    encontrados[nombre].add(raiz / ruta.lstrip('/'))
        except OSError:
            continue
    return {k: next(iter(v)) for k, v in encontrados.items() if len(v) == 1}


def leer_clave(fichero, clave):
    for linea in Path(fichero).read_text().splitlines():
        partes = linea.split()
        if partes and partes[0] == clave:
            return int(partes[1])
    return None


def cpu_host():
    campos = [int(x) for x in Path('/proc/stat').read_text().split('\n', 1)[0].split()[1:]]
    inactivo = campos[3] + campos[4]
    return sum(campos) - inactivo, sum(campos)


def red_bytes(texto=None):
    """(recibidos, enviados) por las interfaces físicas de la máquina (sin lo, docker, br-, veth, wg ni tun)."""
    texto = texto if texto is not None else Path('/proc/net/dev').read_text()
    rx = tx = 0
    for linea in texto.splitlines()[2:]:
        nombre, _, datos = linea.partition(':')
        nombre = nombre.strip()
        if not datos or nombre == 'lo' or nombre.startswith(('docker', 'br-', 'veth', 'wg', 'tun')):
            continue
        campos = datos.split()
        rx, tx = rx + int(campos[0]), tx + int(campos[8])
    return rx, tx


def memoria_host_mb():
    info = {x.split(':')[0]: int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines() if ':' in x}
    return round((info['MemTotal'] - info['MemAvailable']) / 1024)


class Muestreo:
    """Procesador y memoria de la Raspberry, de cada contenedor y del propio generador (cgroup v2, sin sudo)."""

    def __init__(self, cgroups, propio=None):
        self.cgroups = cgroups
        self.propio = propio
        self.muestras = []
        self.antes = None

    def leer(self):
        lectura = {'t': time.monotonic(), 'host': cpu_host(), 'proc': time.process_time(), 'grupos': {}}
        try:
            lectura['red'] = red_bytes()
        except (OSError, ValueError, IndexError):
            lectura['red'] = None
        for nombre, ruta in {**self.cgroups, **({'generador_slice': self.propio} if self.propio else {})}.items():
            try:
                lectura['grupos'][nombre] = (leer_clave(ruta / 'cpu.stat', 'usage_usec'),
                                             leer_clave(ruta / 'cpu.stat', 'nr_throttled'),
                                             int((ruta / 'memory.current').read_text()))
            except (OSError, ValueError, TypeError):
                continue
        return lectura

    def muestra(self, t_prueba):
        ahora = self.leer()
        if self.antes:
            dt = ahora['t'] - self.antes['t']
            ocupado = ahora['host'][0] - self.antes['host'][0]
            total = ahora['host'][1] - self.antes['host'][1]
            m = {'t': round(t_prueba, 1), 'ts': round(time.time(), 1),
                 'cpu_host_pct': round(100 * ocupado / total, 1) if total else None,
                 'mem_host_mb': memoria_host_mb(),
                 'generador_proceso_pct_nucleo': round(100 * (ahora['proc'] - self.antes['proc']) / dt, 1)}
            if ahora['red'] and self.antes['red']:      # subida de casa: lo que sale hacia el túnel y los clientes
                m['red_subida_mbit_s'] = round((ahora['red'][1] - self.antes['red'][1]) * 8 / dt / 1e6, 2)
                m['red_bajada_mbit_s'] = round((ahora['red'][0] - self.antes['red'][0]) * 8 / dt / 1e6, 2)
            for nombre, (uso, frenado, mem) in ahora['grupos'].items():
                if nombre in self.antes['grupos'] and uso is not None:
                    previo = self.antes['grupos'][nombre]
                    m[f'{nombre}_cpu_pct_nucleo'] = round((uso - previo[0]) / 1e4 / dt, 1)
                    m[f'{nombre}_mem_mb'] = round(mem / 2 ** 20)
                    if frenado is not None and previo[1] is not None:
                        m[f'{nombre}_frenado'] = frenado - previo[1]
            self.muestras.append(m)
        self.antes = ahora


def resumen_muestras(muestras, desde, hasta):
    tramo = [m for m in muestras if desde <= m['t'] <= hasta]
    if not tramo:
        return {}
    salida = {}
    for clave in sorted({k for m in tramo for k in m if k not in ('t', 'ts')}):
        valores = [m[clave] for m in tramo if m.get(clave) is not None]
        if valores:
            salida[clave] = {'media': round(sum(valores) / len(valores), 1), 'max': max(valores)}
    return salida


# ---------------------------------------------------------------------------------------------------- navegadores

def otros_navegadores(proc=Path('/proc')):
    """Navegadores sin cabeza en marcha en la máquina: las pruebas con navegador van de una en una."""
    n = 0
    for d in proc.iterdir():
        if d.name.isdigit():
            try:
                linea = (d / 'cmdline').read_bytes()
                if b'chrome-headless' in linea[:300] and b'--type=' not in linea:
                    n += 1
            except OSError:
                continue
    return n


def medir_navegador(base, ip=None, tiempo_max_s=60):
    """Lo que nota una persona: segundos hasta la carga de la página, hasta recibir el directo y hasta ver los buses.

    Si el directo llega pronto y los buses tardan, el retraso está en la app y no en el servidor (#519).
    """
    from playwright.sync_api import sync_playwright   # venv aparte: no es dependencia del proyecto
    resultado = {'carga_s': None, 'datos_s': None, 'buses_s': None, 'error': None}
    with sync_playwright() as p:
        nav = p.chromium.launch()
        try:
            ctx = nav.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True,
                                  locale='es-ES')
            if ip:
                ctx.route(base.rstrip('/') + '/**',
                          lambda ruta: ruta.continue_(headers={**ruta.request.headers, 'cf-connecting-ip': ip}))
            pagina = ctx.new_page()
            t0 = time.monotonic()

            def directo_recibido(peticion):
                if resultado['datos_s'] is None and '/api/datos' in peticion.url:
                    resultado['datos_s'] = round(time.monotonic() - t0, 2)
            pagina.on('requestfinished', directo_recibido)
            pagina.goto(base.rstrip('/') + '/', wait_until='load', timeout=tiempo_max_s * 1000)
            resultado['carga_s'] = round(time.monotonic() - t0, 2)
            pagina.wait_for_selector('.bus-animado', state='attached', timeout=tiempo_max_s * 1000)
            resultado['buses_s'] = round(time.monotonic() - t0, 2)
        except Exception as e:      # noqa: BLE001 — cualquier fallo del navegador es un dato, no rompe la prueba
            resultado['error'] = f'{type(e).__name__}: {str(e)[:120]}'
        finally:
            nav.close()
    return resultado


# ---------------------------------------------------------------------------------------------------- ejecución

async def vigilar_salud(prueba, vigia, parar, motivos):
    while not parar.is_set():
        pet = await prueba.pedir('198.19.255.254' if prueba.ip_on else None, '/salud', 'salud')
        motivo = vigia.anotar(pet.t, pet.estado, pet.s)
        if motivo:
            motivos.append(motivo)
            parar.set()
        if en_ventana_nocturna(datetime.now(LOCAL)):
            motivos.append('entra la ventana de la copia y el despliegue nocturno')
            parar.set()
        try:
            await asyncio.wait_for(parar.wait(), CADA_SALUD_S)
        except asyncio.TimeoutError:
            pass


async def vigilar_errores(prueba, parar, motivos, umbral):
    while not parar.is_set():
        try:
            await asyncio.wait_for(parar.wait(), CADA_ERRORES_S)
            return
        except asyncio.TimeoutError:
            pass
        ahora = prueba.ahora()
        ventana = [p for p in prueba.peticiones if p.t >= ahora - 30 and p.tipo != 'salud']
        motivo = decidir_parada(ventana, umbral)
        if motivo:
            motivos.append(motivo)
            parar.set()


async def muestrear(muestreo, prueba, fin):
    while not fin.is_set():
        muestreo.muestra(prueba.ahora())
        try:
            await asyncio.wait_for(fin.wait(), CADA_MUESTRA_S)
        except asyncio.TimeoutError:
            pass


async def ejecutar(args, esc, cliente, muestreo=None):
    prueba = Prueba(cliente, esc, args.ip_simulada, args.semilla, apertura=not args.sin_apertura)
    pesos = mezcla(args.mezcla)
    pasos = escalones(args.escalones, args.tope)
    perfiles = repartir(pasos[-1], pesos, random.Random(args.semilla))
    parar, fin_muestreo = asyncio.Event(), asyncio.Event()
    motivos, resultados, usuarios = [], [], []
    vigia = Vigia(args.salud_seguidos)
    tareas = [asyncio.create_task(vigilar_salud(prueba, vigia, parar, motivos)),
              asyncio.create_task(vigilar_errores(prueba, parar, motivos, args.umbral_errores))]
    if muestreo:
        muestreo.muestra(0)
        tareas.append(asyncio.create_task(muestrear(muestreo, prueba, fin_muestreo)))
    for n in pasos:
        if parar.is_set():
            break
        inicio = prueba.ahora()
        rampa = min(args.rampa, args.duracion / 2)
        nuevos = range(len(usuarios), n)
        for i in nuevos:
            usuarios.append(asyncio.create_task(prueba.usuario(i, perfiles[i], parar)))
            if not parar.is_set() and len(nuevos) > 1:
                await asyncio_sleep_o_parar(parar, rampa / len(nuevos))
        navegador = None
        if args.navegadores:
            await asyncio_sleep_o_parar(parar, max(0.0, args.duracion / 3 - (prueba.ahora() - inicio)))
            navegador = asyncio.create_task(navegadores_escalon(args, n))
        await asyncio_sleep_o_parar(parar, max(0.0, args.duracion - (prueba.ahora() - inicio)))
        fin = prueba.ahora()
        tramo = [p for p in prueba.peticiones if inicio <= p.t < fin and p.tipo != 'salud']
        abrir = [a[1] for a in prueba.aperturas if inicio <= a[0] < fin]
        r = {'usuarios': n, 'inicio_s': round(inicio, 1), 'duracion_s': round(fin - inicio, 1),
             'inicio_epoch': round(time.time() - (prueba.ahora() - inicio), 1),
             **resumen(tramo, fin - inicio),
             'tiempos_ms': sorted(round(p.s * 1000) for p in tramo if 200 <= p.estado < 400),
             'abrir_app_s': {'mediana': redondear(percentil(abrir, 50)), 'p95': redondear(percentil(abrir, 95))},
             'salud': [h for h in vigia.historial if inicio <= h['t'] < fin]}
        if navegador:
            r['navegadores'] = await navegador
        if muestreo:
            r['recursos'] = resumen_muestras(muestreo.muestras, inicio, fin)
        resultados.append(r)
        imprimir_escalon(r)
        if r['p95_s'] is not None and r['p95_s'] > args.umbral_lento and not parar.is_set():
            motivos.append(f'peor 5 % de {r["p95_s"]} s > {args.umbral_lento} s con {n} usuarios')
            parar.set()
    parar.set()
    for u in usuarios:
        u.cancel()
    await asyncio.gather(*usuarios, return_exceptions=True)
    recuperacion = await recuperar(args, prueba, muestreo)
    fin_muestreo.set()
    for t in tareas:
        t.cancel()
    await asyncio.gather(*tareas, return_exceptions=True)
    return {'resultados': resultados, 'motivo_parada': motivos[0] if motivos else None, 'motivos': motivos,
            'recuperacion': recuperacion, 'peticiones_totales': len(prueba.peticiones)}


async def asyncio_sleep_o_parar(parar, segundos):
    try:
        await asyncio.wait_for(parar.wait(), max(0.0, segundos))
    except asyncio.TimeoutError:
        pass


async def navegadores_escalon(args, n):
    salida = []
    for k in range(args.navegadores):
        otros = otros_navegadores()
        if otros:
            salida.append({'error': f'hay {otros} navegador(es) de otra prueba en marcha: no se mide'})
            continue
        ip = ip_simulada(100000 + n * 10 + k) if args.ip_simulada else None
        salida.append(await asyncio.to_thread(medir_navegador, args.base, ip))
    return salida


async def recuperar(args, prueba, muestreo):
    """Tras bajar la carga: ¿vuelve /salud y responde normal un usuario solo? (hasta ``--recuperacion`` s)"""
    inicio = prueba.ahora()
    vuelta = None
    parar = asyncio.Event()
    usuario = asyncio.create_task(prueba.usuario(2 ** 16, 'mapa', parar))
    while prueba.ahora() - inicio < args.recuperacion:
        pet = await prueba.pedir(None if not args.ip_simulada else '198.19.255.253', '/salud', 'salud')
        if pet.estado == 200 and vuelta is None:
            vuelta = round(prueba.ahora() - inicio, 1)
        await asyncio.sleep(CADA_SALUD_S)
    parar.set()
    usuario.cancel()
    await asyncio.gather(usuario, return_exceptions=True)
    fin = prueba.ahora()
    tramo = [p for p in prueba.peticiones if inicio <= p.t < fin and p.tipo != 'salud']
    errores = [p.t - inicio for p in tramo if es_error(p.estado)]
    r = {'salud_ok_a_los_s': vuelta, 'ultimo_error_a_los_s': redondear(max(errores), 1) if errores else None,
         **resumen(tramo, fin - inicio)}
    if muestreo:
        r['recursos'] = resumen_muestras(muestreo.muestras, inicio, fin)
    print(f'Recuperación: /salud bien a los {vuelta} s, último error a los {r["ultimo_error_a_los_s"]} s; '
          f'mediana {r["mediana_s"]} s, peor 5 % {r["p95_s"]} s, '
          f'errores {r["errores"]}', flush=True)
    return r


def imprimir_escalon(r):
    rec = r.get('recursos', {})
    cpu = rec.get('cpu_host_pct', {}).get('media')
    print(f'{r["usuarios"]:>4} usuarios · {r["por_s"]} pet/s · mediana {r["mediana_s"]} s · peor 5 % {r["p95_s"]} s · '
          f'errores {r["errores"]} ({r["tasa_errores"]:.1%}) · 429 {r["limitadas_429"]} · abrir '
          f'{r["abrir_app_s"]["mediana"]} s · CPU {cpu} %', flush=True)


def tabla_markdown(informe):
    filas = ['| Usuarios a la vez | Pet./s | Mediana | Peor 5 % | Errores | 429 | Abrir la app (mediana / peor 5 %) '
             '| CPU Raspberry (media / máx.) | Memoria usada | Mapa CPU | Planificador CPU | PostgreSQL CPU '
             '| Generador CPU (proceso / usuario) | Navegador: directo / ver buses |',
             '|' + '---|' * 14]

    def mm(rec, clave, suf=''):
        v = rec.get(clave)
        return f'{v["media"]} / {v["max"]}{suf}' if v else '—'

    for r in informe['resultados']:
        rec = r.get('recursos', {})
        navs = [f'{n.get("datos_s") or "—"} / {n["buses_s"]}' for n in r.get('navegadores', []) if n.get('buses_s')]
        filas.append(f'| {r["usuarios"]} | {r["por_s"]} | {r["mediana_s"]} s | {r["p95_s"]} s | '
                     f'{r["errores"]} ({r["tasa_errores"]:.1%}) | {r["limitadas_429"]} | '
                     f'{r["abrir_app_s"]["mediana"]} / {r["abrir_app_s"]["p95"]} s | {mm(rec, "cpu_host_pct", " %")} | '
                     f'{mm(rec, "mem_host_mb", " MB")} | {mm(rec, "mapa_cpu_pct_nucleo", " %")} | '
                     f'{mm(rec, "planificador_cpu_pct_nucleo", " %")} | {mm(rec, "postgres_cpu_pct_nucleo", " %")} | '
                     f'{mm(rec, "generador_proceso_pct_nucleo", " %")} · '
                     f'{mm(rec, "generador_slice_cpu_pct_nucleo", " %")} | '
                     f'{", ".join(f"{x} s" for x in navs) or "—"} |')
    return '\n'.join(filas)


def juntar(informes):
    """Suma los informes de varias máquinas lanzadas a la vez (workflow «Prueba de carga»), escalón a escalón."""
    salida = []
    for k in range(max((len(i['resultados']) for i in informes), default=0)):
        pasos = [i['resultados'][k] for i in informes if len(i['resultados']) > k]   # las que no se pararon antes
        tiempos = sorted(t for r in pasos for t in r.get('tiempos_ms', []))
        total = sum(r['peticiones'] for r in pasos)
        errores = sum(r['errores'] for r in pasos)
        cache = Counter()
        for r in pasos:
            cache.update(r.get('cache', {}))
        salida.append({'usuarios': sum(r['usuarios'] for r in pasos), 'maquinas': len(pasos),
                       'por_s': round(sum(r['por_s'] or 0 for r in pasos), 2), 'peticiones': total,
                       'mediana_s': redondear(percentil(tiempos, 50) / 1000 if tiempos else None),
                       'p95_s': redondear(percentil(tiempos, 95) / 1000 if tiempos else None),
                       'errores': errores, 'tasa_errores': round(errores / total, 4) if total else 0.0,
                       'limitadas_429': sum(r['limitadas_429'] for r in pasos),
                       'abrir_app_s': {'mediana': max((r['abrir_app_s']['mediana'] or 0) for r in pasos),
                                       'p95': max((r['abrir_app_s']['p95'] or 0) for r in pasos)},
                       'cache': dict(cache), 'inicio_epoch': min(r.get('inicio_epoch', 0) for r in pasos)})
    motivos = [i['motivo_parada'] for i in informes if i.get('motivo_parada')]
    return {'resultados': salida, 'motivo_parada': motivos[0] if motivos else None, 'motivos': motivos}


def crear_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--base', help='http(s)://servidor del mapa (sin barra final)')
    p.add_argument('--juntar', nargs='+', type=Path, help='no genera carga: suma informes JSON de varias máquinas')
    p.add_argument('--escalones', default='5,10,20,40', help='usuarios a la vez en cada escalón, crecientes')
    p.add_argument('--duracion', type=float, default=120, help='segundos por escalón')
    p.add_argument('--rampa', type=float, default=30, help='segundos para repartir la llegada de usuarios nuevos')
    p.add_argument('--tope', type=int, default=300, help='usuarios a la vez que nunca se pasan')
    p.add_argument('--umbral-errores', type=float, default=0.05, help='fracción de errores en 30 s que para la prueba')
    p.add_argument('--umbral-lento', type=float, default=10.0, help='peor 5 %% (s) de un escalón que para la prueba')
    p.add_argument('--salud-seguidos', type=int, default=2, help='fallos seguidos de /salud que paran la prueba')
    p.add_argument('--recuperacion', type=float, default=60, help='segundos con un solo usuario al final')
    p.add_argument('--mezcla', default='', help=f'pesos de perfiles, p. ej. ir=1 (por defecto {MEZCLA_POR_DEFECTO})')
    p.add_argument('--sin-apertura', action='store_true',
                   help='los usuarios ya tienen la app abierta: sin la ráfaga de abrirla (aísla el uso continuo)')
    p.add_argument('--ip-simulada', action='store_true',
                   help='una IP de pruebas por usuario en CF-Connecting-IP (solo en la red local, ver arriba)')
    p.add_argument('--vigilar-local', action='store_true', help='medir CPU y memoria de la Raspberry (corre en ella)')
    p.add_argument('--navegadores', type=int, default=0, help='navegadores reales por escalón (Playwright)')
    p.add_argument('--solo-vigilar', type=float, default=0, help='no genera carga: mide la Raspberry N segundos')
    p.add_argument('--semilla', type=int, default=519)
    p.add_argument('--salida', type=Path, help='fichero JSON con todo el detalle')
    return p


def main(argv=None):
    parser = crear_parser()
    args = parser.parse_args(argv)
    if args.juntar:
        informe = juntar([json.loads(f.read_text()) for f in args.juntar])
        print(tabla_markdown(informe))
        print(f'Parada: {informe["motivo_parada"] or "no"}')
        if args.salida:
            args.salida.write_text(json.dumps(informe, ensure_ascii=False, indent=1))
        return 0
    if not args.base and not args.solo_vigilar:
        parser.error('falta --base')
    if not 0 < args.umbral_errores < 1:
        raise SystemExit('--umbral-errores debe estar entre 0 y 1')
    try:
        pasos = escalones(args.escalones, args.tope)
        mezcla(args.mezcla)
        cliente = Cliente(args.base) if args.base else None
    except ValueError as e:
        raise SystemExit(str(e)) from None
    duracion_prevista = (args.solo_vigilar or len(pasos) * args.duracion + args.recuperacion) + 120
    if pisa_ventana_nocturna(datetime.now(LOCAL), duracion_prevista):
        raise SystemExit('La prueba pisaría la ventana de la copia y el despliegue nocturno (03:20–04:40): no se lanza')
    muestreo = None
    if args.vigilar_local or args.solo_vigilar:
        cgroups = localizar_cgroups()
        propio = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().strip().split('::', 1)[-1].lstrip('/')
        slice_usuario = next((pp for pp in [propio, *propio.parents] if pp.name.startswith('user-')
                              and pp.name.endswith('.slice')), None)
        muestreo = Muestreo(cgroups, slice_usuario)
        print(f'Vigilando: {", ".join(sorted(cgroups)) or "solo la máquina"}'
              f'{" y el propio usuario" if slice_usuario else ""}', flush=True)
    informe = {'inicio': datetime.now(LOCAL).isoformat(timespec='seconds'), 'base_publica': bool(cliente and cliente.tls),
               'parametros': {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()
                              if k not in ('base',)}}
    if args.solo_vigilar:
        async def solo():
            fin = asyncio.Event()
            prueba = Prueba(cliente, Escenario(), False)
            tarea = asyncio.create_task(muestrear(muestreo, prueba, fin))
            await asyncio.sleep(args.solo_vigilar)
            fin.set()
            await tarea
        asyncio.run(solo())
        informe['muestras'] = muestreo.muestras
    else:
        cab = {'CF-Connecting-IP': '198.19.255.252'} if args.ip_simulada else None
        esc = preparar_escenario(args.base, cab)
        informe['escenario'] = {'estaticos': len(esc.estaticos), 'recorridos': len(esc.shapes),
                                'vehiculos': len(esc.vehiculos), 'paradas': len(esc.paradas),
                                'fondo_bytes': esc.fondo_bytes}
        print(f'Escenario: {informe["escenario"]}', flush=True)
        informe.update(asyncio.run(ejecutar(args, esc, cliente, muestreo)))
        if muestreo:
            informe['muestras'] = muestreo.muestras
        print(tabla_markdown(informe))
        print(f'Parada: {informe["motivo_parada"] or "no; se completaron todos los escalones"}')
    informe['fin'] = datetime.now(LOCAL).isoformat(timespec='seconds')
    if args.salida:
        args.salida.write_text(json.dumps(informe, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
