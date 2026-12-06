"""Comprobar el Compose resuelto, sin imprimir variables ni secretos."""
import json
import subprocess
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
print('Roles, secretos y límites de memoria del Compose comprobados; copia externa y túnel optativos.')
