"""Comprobar el Compose resuelto, sin imprimir variables ni secretos."""
import json
import re
import subprocess
from pathlib import Path
from plataforma.ingesta.servicios import SERVICIOS

config = json.loads(subprocess.check_output(['docker', 'compose', '--profile', '*', 'config', '--format', 'json']))
esperados = {s: f'ingesta_{s}' for s in SERVICIOS}
esperados.update(recolector='ingesta_respaldo', copias='copias')
esperados.update({s: 'lector' for s in ('backend', 'vigilante', 'planificador', 'dbus-mapa', 'dbus-simulacion', 'dbus-analisis')})
for servicio, rol in esperados.items():
    actual = config['services'][servicio]
    entorno = actual['environment']
    assert entorno['PGUSER'] == rol, f'Rol incorrecto: {servicio}'
    assert not entorno.get('PGPASSWORD'), f'Contraseña heredada inesperada: {servicio}'
    assert entorno['PGPASSWORD_FILE'] == '/run/secrets/pg_password', servicio
    assert any(s['source'] == f'pg_{rol}' and s['target'] == 'pg_password' for s in actual['secrets']), servicio
assert config['services']['copias-externas']['profiles'] == ['copias-externas']
sin_limite = sorted(n for n, s in config['services'].items() if not s.get('mem_limit'))
assert not sin_limite, f'Servicios sin mem_limit (pueden tumbar la Raspberry): {sin_limite}'
tunel = config['services']['tunel']
assert tunel['profiles'] == ['tunel'], 'El túnel público no debe arrancar sin token'
assert not tunel.get('ports'), 'El túnel no abre puertos'
assert '@sha256:' in tunel['image'], 'Imagen del túnel sin fijar'
assert config['services']['dbus-mapa']['environment']['MAPA_CABECERA_IP'] == 'CF-Connecting-IP'
# #350: el plan de movimiento se enciende en el mapa en vivo y nunca en la simulación a ×10, que no está medida con él
assert config['services']['dbus-mapa']['environment']['MAPA_PLAN_DIBUJO'] == '1', 'El mapa debe llevar el plan'
assert config['services']['dbus-simulacion']['environment']['MAPA_PLAN_DIBUJO'] == '0', 'La simulación, sin plan'
# #358: la variante W del dibujo, en el mapa en vivo; la simulación la fija apagada
assert config['services']['dbus-mapa']['environment']['MAPA_PLAN_V2'] == 'W', 'El mapa debe llevar la variante W'
assert config['services']['dbus-simulacion']['environment']['MAPA_PLAN_V2'] == '0', 'La simulación, sin variante'
# #354: el mapa con plan tiene 1,5 GiB; la simulación, que hereda de él y va sin plan, se queda en 1 GiB
assert int(config['services']['dbus-mapa']['mem_limit']) == 1536 << 20, config['services']['dbus-mapa']['mem_limit']
assert int(config['services']['dbus-simulacion']['mem_limit']) == 1 << 30, config['services']['dbus-simulacion']['mem_limit']
# #106: con 2g el análisis diario moría por memoria; el vigilante lee sus métricas sin poder escribirlas
assert int(config['services']['dbus-analisis']['mem_limit']) >= 4 << 30, 'dbus-analisis necesita al menos 4g'
vigilante = config['services']['vigilante']
ruta_metricas = vigilante['environment']['ANALISIS_DIARIOS'].partition('=')[2]
montaje = [v for v in vigilante['volumes'] if v['target'] == '/app/analisis/dbus']
assert montaje and montaje[0].get('read_only'), 'El vigilante debe montar el análisis de Dbus en solo lectura'
assert ruta_metricas == '/app/analisis/dbus/metricas_diarias.jsonl', ruta_metricas
# #313: la app sigue en pie tras un reinicio o un corte de luz sin que nadie la levante. Docker (systemd, enabled)
# vuelve a arrancar al encenderse todo contenedor con `unless-stopped` que no se hubiera parado a mano; solo las
# tareas de una vez (preparar-bd, migrar) terminan y no deben repetirse en bucle.
UNA_VEZ = {'preparar-bd', 'migrar'}
sin_reinicio = sorted(n for n, s in config['services'].items()
                      if n not in UNA_VEZ and s.get('restart') not in ('unless-stopped', 'always'))
assert not sin_reinicio, f'Servicios que no volverían solos tras reiniciar la Raspberry: {sin_reinicio}'
assert all(config['services'][n].get('restart') == 'no' for n in UNA_VEZ), 'Una tarea de una vez se repetiría'


def unidad(fichero):
    """Líneas `clave=valor` de una unidad systemd del despliegue nocturno (sin comentarios)."""
    texto = (Path(__file__).resolve().parents[1] / 'plataforma/despliegue/nocturno' / fichero).read_text(encoding='utf-8')
    return {linea.strip() for linea in texto.splitlines() if '=' in linea and not linea.lstrip().startswith('#')}


# Al arrancar, tras Docker: recupera un despliegue que el apagado dejó a medias. El temporizador vuelve solo y no
# recupera de día una noche perdida (Persistent=false).
arranque = unidad('mugituz-despliegue-arranque.service')
assert 'WantedBy=multi-user.target' in arranque, arranque
despues = {u for linea in arranque if linea.startswith('After=') for u in linea[len('After='):].split()}
assert 'docker.service' in despues, f'El servicio de arranque debe ir tras Docker: {despues}'
assert {'WantedBy=timers.target', 'Persistent=false'} <= unidad('mugituz-despliegue.timer')
print('Reinicio: todos los servicios permanentes con política de reinicio; arranque y temporizador nocturno enganchados.')


def disparadores(fichero):
    """Bloque `on:` de un workflow, sin comentarios ni líneas vacías (no hay PyYAML en las dependencias)."""
    texto = (Path(__file__).resolve().parents[1] / '.github' / 'workflows' / fichero).read_text(encoding='utf-8')
    bloque = re.search(r'^on:\n((?:[ #].*\n|\n)*)', texto, re.M).group(1)
    return [linea.rstrip() for linea in bloque.splitlines() if linea.strip() and not linea.lstrip().startswith('#')]


# Avisos de fallo constantes: push solo en main; las ramas */prueba-* van a falla-antes.yml, que invierte el veredicto
assert disparadores('calidad.yml') == ['  push:', '    branches: [main]', '  pull_request:', '  workflow_dispatch:'], \
    disparadores('calidad.yml')
assert disparadores('falla-antes.yml') == ['  push:', "    branches: ['*/prueba-*']"], disparadores('falla-antes.yml')
# #519: la prueba de carga nunca sale sola con un PR ni en main, y solo apunta a la dirección pública fija
assert [d.split('#')[0].rstrip() for d in disparadores('carga.yml') if not d.startswith('      ')] == \
    ['  workflow_dispatch:', '    inputs:', '  push:', "    branches: ['operacion/carga-externa']"], disparadores('carga.yml')
assert re.search(r'^  BASE: https://gipuzkoa\.garaiz\.eus$', (Path(__file__).resolve().parents[1] / '.github' / 'workflows'
                 / 'carga.yml').read_text(encoding='utf-8'), re.M), 'La prueba de carga debe ir contra la dirección fija'
# #117: la prueba de humo vive junto al frontend, pero no entra en la imagen y el mapa no la sirve
ignorados = (Path(__file__).resolve().parents[1] / '.dockerignore').read_text(encoding='utf-8').splitlines()
assert 'operadores/*/frontend/humo/' in ignorados, 'La imagen incluiría la prueba de humo'
print('Disparadores de los workflows comprobados.')
print('Roles, secretos y límites de memoria del Compose comprobados; copia externa y túnel optativos.')
