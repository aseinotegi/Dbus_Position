"""Despliegue nocturno y base de experimentos (#91).

El despliegue solo despliega lo verificado y nunca deja en producción una versión que no queda sana. La base de
experimentos solo restaura la copia verificada, fuera de producción, en solo lectura y sin los días reservados.
"""

import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from zoneinfo import ZoneInfo

RUTA = Path(__file__).resolve().parents[2] / 'plataforma' / 'despliegue' / 'nocturno' / 'mugituz_despliegue.py'
_spec = importlib.util.spec_from_file_location('mugituz_despliegue', RUTA)
md = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(md)

RUTA_EXP = RUTA.parents[1] / 'experimentos' / 'mugituz_experimentos.py'
_spec_exp = importlib.util.spec_from_file_location('mugituz_experimentos', RUTA_EXP)
me = importlib.util.module_from_spec(_spec_exp)
_spec_exp.loader.exec_module(me)

APP = ['backend', 'dbus', 'dbus-mapa', 'planificador']
AHORA = dt.datetime(2026, 12, 12, 3, 0, tzinfo=dt.timezone.utc)
VIEJO, NUEVO = 'a' * 40, 'b' * 40


class Corte(BaseException):
    """Corte de luz o SIGKILL: nada del guion llega a ejecutarse después."""


class Mundo(md.Sistema):
    """Raspberry simulada: git, Docker Compose, GitHub, reloj y avisos."""

    def __init__(self, cfg, **opciones):
        super().__init__(cfg)
        self.head, self.origin = VIEJO, NUEVO
        self.ci = opciones.get('ci', ('completed', 'success'))
        self.sucio = opciones.get('sucio', False)
        self.antecesor = opciones.get('antecesor', True)
        self.falla_build = opciones.get('falla_build', False)
        self.enfermos_tras_up = set(opciones.get('enfermos_tras_up', ()))
        self.http_roto = set(opciones.get('http_roto', ()))
        # {puerto: segundos}: recién arrancado, no contesta (sin respuesta) hasta pasados esos segundos
        self.http_lento = dict(opciones.get('http_lento', {}))
        self.lento_solo_nuevo = opciones.get('lento_solo_nuevo', False)
        # (servicio, segundos): la versión nueva se reinicia una vez al llevar esos segundos en marcha
        self.reinicia_a_los = opciones.get('reinicia_a_los')
        self.reinicia = set(opciones.get('reinicia', ()))
        self.reversion_enferma = opciones.get('reversion_enferma', False)
        self.copia_ahora_ok = opciones.get('copia_ahora_ok', True)
        self.cambios = opciones.get('cambios', ['plataforma/api/app.py'])
        self.falla_preparar = opciones.get('falla_preparar', False)
        self.corte = opciones.get('corte')  # 'sigterm' o 'luz' justo después de `up -d`
        self.sigterm_al_revertir = opciones.get('sigterm_al_revertir', False)
        self.protegido = False
        self.reloj = AHORA - dt.timedelta(days=1)  # los contenedores de antes llevan un día en marcha
        self.avisos, self.ordenes = [], []
        self.n = 0
        self.imagenes = {'transporte-app:local': 'img-viejo'}
        self.contenedores = {s: self._nuevo('img-viejo') for s in APP}
        self.contenedores['postgres'] = self._nuevo('img-postgres')
        self.contenedores['fondo-mapa'] = self._nuevo('img-fondo', 'starting')  # salud cada 30 min
        self.contenedores['preparar-bd'] = {**self._nuevo('img-viejo'), 'estado': 'exited'}
        self.reloj = AHORA

    def _nuevo(self, imagen, salud='healthy'):
        self.n += 1
        return {'id': f'c{self.n}', 'imagen': imagen, 'estado': 'running', 'salud': salud, 'reinicios': 0,
                'creado': self.reloj}

    def ahora(self):
        return self.reloj

    def hoy(self):
        return '2026-12-12'

    def dormir(self, segundos):
        self.reloj += dt.timedelta(seconds=segundos)
        for s in self.reinicia:  # solo la versión nueva es inestable
            if self.contenedores[s]['imagen'] == 'img-nuevo':
                self.contenedores[s]['reinicios'] += 1
        if self.reinicia_a_los:
            s, segundos = self.reinicia_a_los
            c = self.contenedores[s]
            if c['imagen'] == 'img-nuevo' and self.reloj - c['creado'] >= dt.timedelta(seconds=segundos):
                c['reinicios'] += 1
                self.reinicia_a_los = None

    def proteger(self):
        self.protegido = True  # el guion real ignora SIGTERM y SIGINT desde aquí

    def avisar(self, texto, urgente=False):
        self.avisos.append((texto, urgente))

    def registrar(self, texto):
        pass

    def http(self, url, timeout=15):
        puertos = {8001: 'backend', 8002: 'dbus-mapa', 8004: 'planificador'}
        rotos = [p for p in self.http_roto
                 if f':{p}/' in url and self.contenedores[puertos[p]]['imagen'] == 'img-nuevo']
        for p, segundos in self.http_lento.items():
            c = self.contenedores[puertos[p]]
            if f':{p}/' in url and (c['imagen'] == 'img-nuevo' or not self.lento_solo_nuevo) \
                    and self.reloj - c['creado'] < dt.timedelta(seconds=segundos):
                return 0
        return 500 if rotos else 200  # solo la versión nueva falla

    def json_url(self, url):
        assert f'/commits/{self.origin}/check-runs' in url
        if self.ci is None:
            return {'check_runs': []}
        return {'check_runs': [{'id': 1, 'status': self.ci[0], 'conclusion': self.ci[1]}]}

    def orden(self, *args, timeout=600, comprobar=True):
        self.ordenes.append(args)
        rc, out = self._ejecutar(list(args))
        if comprobar and rc:
            raise md.Fallo(f'{args}: {rc}')
        return subprocess.CompletedProcess(args, rc, out, '')

    def _ejecutar(self, a):
        if a[:2] == ['git', 'status']:
            return 0, ' M x.py' if self.sucio else ''
        if a[:2] == ['git', 'fetch']:
            return 0, ''
        if a[:2] == ['git', 'rev-parse']:
            return 0, self.head if a[2] == 'HEAD' else self.origin
        if a[:2] == ['git', 'merge-base']:
            return (0 if self.antecesor else 1), ''
        if a[:2] == ['git', 'diff']:
            return 0, '\n'.join(self.cambios)
        if a[:3] == ['docker', 'image', 'inspect']:
            return 0, self.imagenes['transporte-app:local']
        if a[:2] == ['git', 'show']:
            return 0, '# Cambios\n\n## [0.74.0] · 12/12/2026 · Algo nuevo\n'
        if a[:2] == ['git', 'merge']:
            self.head = a[-1]
            return 0, ''
        if a[:2] == ['git', 'reset']:
            self.head = a[-1]
            return 0, ''
        if a[:2] == ['docker', 'compose']:
            return self._compose(a[2:])
        if a[:2] == ['docker', 'inspect']:
            ids = a[4:]
            por_id = {c['id']: c for c in self.contenedores.values()}
            if a[3] == '{{.Image}}':
                return 0, por_id[ids[0]]['imagen']
            return 0, '\n'.join(str(por_id[i]['reinicios']) for i in ids)
        if a[:2] == ['docker', 'tag']:
            self.imagenes[a[3]] = self.imagenes.get(a[2], a[2])
            return 0, ''
        if a[:2] in (['docker', 'images'], ['docker', 'rmi']):
            return 0, ''
        raise AssertionError(f'orden inesperada: {a}')

    def _compose(self, a):
        if a[0] == 'ps':
            return 0, '\n'.join(json.dumps({'Service': s, 'ID': c['id'], 'State': c['estado'], 'Health': c['salud'],
                                            'ExitCode': c.get('salida', 0)}) for s, c in self.contenedores.items())
        if a[0] == 'config':
            servicios = {s: {'image': 'transporte-app:local', 'restart': 'unless-stopped'} for s in APP}
            for s in APP:
                servicios[s]['healthcheck'] = {'interval': '30s'}
            servicios['postgres'] = {'image': 'postgres:17', 'restart': 'unless-stopped'}
            servicios['fondo-mapa'] = {'image': 'planetiler', 'restart': 'unless-stopped',
                                       'healthcheck': {'interval': '30m0s', 'start_period': '2h0m0s'}}
            servicios['preparar-bd'] = {'image': 'transporte-app:local', 'restart': 'no'}
            return 0, json.dumps({'services': servicios})
        if a[0] == 'build':
            if self.falla_build:
                return 1, ''
            self.imagenes['transporte-app:local'] = 'img-nuevo'
            return 0, ''
        if a == ['up', '-d']:
            for s in APP:
                salud = 'unhealthy' if s in self.enfermos_tras_up else 'healthy'
                self.contenedores[s] = self._nuevo('img-nuevo', salud)
            # `up -d` vuelve a ejecutar la migración (preparar-bd) antes de los servicios que dependen de ella
            self.contenedores['preparar-bd'] = {**self._nuevo('img-nuevo'), 'estado': 'exited',
                                                'salida': 1 if self.falla_preparar else 0}
            if self.corte == 'sigterm':
                self.corte = None
                raise md.Interrumpido('SIGTERM')
            if self.corte == 'luz':
                self.corte = None
                raise Corte()
            return 0, ''
        if a[0] == 'up':
            servicio = a[-1]
            if servicio in APP and self.sigterm_al_revertir and servicio == 'dbus':
                self.sigterm_al_revertir = False
                if not self.protegido:
                    raise md.Interrumpido('SIGTERM')
            if servicio in APP:
                imagen = self.imagenes['transporte-app:local']
                self.contenedores[servicio] = self._nuevo(imagen, 'unhealthy' if self.reversion_enferma else 'healthy')
            return 0, ''
        if a[0] == 'port':
            return 0, {'backend': '192.168.1.144:8001', 'dbus-mapa': '192.168.1.144:8002',
                       'planificador': '192.168.1.144:8004'}.get(a[1], '')
        if a[:3] == ['run', '--rm', 'copias']:
            if self.copia_ahora_ok:
                escribir_copia(self.cfg, self.reloj)
            return 0, ''
        if a[0] == 'stop':
            return 0, ''
        raise AssertionError(f'compose inesperado: {a}')

    def llamadas(self, *prefijo):
        return [o for o in self.ordenes if list(o[:len(prefijo)]) == list(prefijo)]


def escribir_copia(cfg, fin, ok=True):
    copias = cfg.repo / 'datos' / 'copias'
    copias.mkdir(parents=True, exist_ok=True)
    (copias / 'ultima.json').write_text(json.dumps({'ok': ok, 'fin_utc': fin.strftime('%Y-%m-%dT%H:%M:%SZ')}))


class DespliegueNocturno(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        (raiz / 'repo').mkdir()
        (raiz / 'estado').mkdir()
        self.cfg = md.Config(repo=raiz / 'repo', estado=raiz / 'estado', http={
            'backend': (8000, '/salud'), 'dbus-mapa': (8080, '/salud'), 'planificador': (8000, '/api/v1/estado')})
        escribir_copia(self.cfg, AHORA - dt.timedelta(minutes=30))

    def tearDown(self):
        self.tmp.cleanup()

    def mundo(self, **opciones):
        return Mundo(self.cfg, **opciones)

    def ultimo(self):
        return json.loads((self.cfg.estado / 'ultimo.json').read_text())

    def test_despliega_lo_nuevo_y_guarda_la_reversion(self):
        m = self.mundo()
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(m.head, NUEVO)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-nuevo' for s in APP))
        ultimo = self.ultimo()
        self.assertEqual((ultimo['resultado'], ultimo['version'], ultimo['desde']), ('desplegado', '0.74.0', VIEJO))
        previo = json.loads((self.cfg.estado / 'previo.json').read_text())
        self.assertEqual(previo['commit'], VIEJO)
        self.assertEqual(previo['imagenes'], {s: 'img-viejo' for s in APP})
        self.assertIn(['docker', 'tag', 'img-viejo', f'transporte-reversion:noche-{VIEJO[:7]}-backend'],
                      [list(o) for o in m.ordenes])
        self.assertIn('Desplegada 0.74.0', m.avisos[-1][0])

    def test_sin_novedades_no_toca_nada(self):
        m = self.mundo()
        m.origin = VIEJO
        self.assertEqual(md.nocturno(m), 0)
        self.assertFalse(m.llamadas('docker', 'compose', 'build') or m.llamadas('git', 'merge'))
        self.assertFalse((self.cfg.estado / 'ultimo.json').exists())
        self.assertEqual(m.avisos, [])

    def test_ci_que_no_esta_en_verde_no_se_despliega(self):
        for ci in (('completed', 'failure'), ('in_progress', None), None):
            with self.subTest(ci=ci):
                m = self.mundo(ci=ci)
                self.assertEqual(md.nocturno(m), 0)
                self.assertEqual(m.head, VIEJO)
                self.assertFalse(m.llamadas('docker', 'compose', 'build'))
                self.assertIn('No despliego', m.avisos[-1][0])

    def test_copia_vieja_hace_una_nueva_antes_de_desplegar(self):
        escribir_copia(self.cfg, AHORA - dt.timedelta(hours=23))
        m = self.mundo()
        self.assertEqual(md.nocturno(m), 0)
        self.assertTrue(m.llamadas('docker', 'compose', 'run', '--rm', 'copias', 'ahora'))
        self.assertEqual(m.head, NUEVO)

    def test_sin_copia_verificada_no_se_despliega(self):
        escribir_copia(self.cfg, AHORA - dt.timedelta(minutes=5), ok=False)
        m = self.mundo(copia_ahora_ok=False)
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertFalse(m.llamadas('docker', 'compose', 'build'))
        self.assertTrue(m.avisos[-1][1])

    def test_copia_de_produccion_con_cambios_no_se_toca(self):
        m = self.mundo(sucio=True)
        self.assertEqual(md.nocturno(m), 1)
        self.assertFalse(m.llamadas('git', 'fetch'))

    def test_produccion_fuera_de_la_historia_de_main_no_se_toca(self):
        m = self.mundo(antecesor=False)
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)

    def test_como_mucho_un_intento_al_dia(self):
        m = self.mundo()
        self.assertEqual(md.nocturno(m), 0)
        m.origin = 'c' * 40
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(m.head, NUEVO)
        self.assertEqual(len(m.llamadas('docker', 'compose', 'build')), 1)

    def test_servicio_enfermo_tras_desplegar_vuelve_solo_a_la_version_anterior(self):
        m = self.mundo(enfermos_tras_up={'dbus'})
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))
        self.assertTrue(all(m.contenedores[s]['salud'] == 'healthy' for s in APP))
        ultimo = self.ultimo()
        self.assertEqual(ultimo['resultado'], 'revertido')
        self.assertIn('dbus: unhealthy', ultimo['problemas'])
        self.assertTrue(m.avisos[-1][1])
        self.assertIn('He vuelto', m.avisos[-1][0])

    def test_api_que_no_responde_tambien_revierte(self):
        m = self.mundo(http_roto={8001})
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertIn('backend: /salud responde 500', self.ultimo()['problemas'])

    def test_servicio_sano_que_tarda_en_contestar_tras_arrancar_no_revierte(self):
        # 11/12/2026: la simulación, sana para Docker, no contestaba aún a «/» justo tras arrancar; el guion lo
        # comprobaba una sola vez, revertía la 0.75.0 y daba por fallida también la vuelta atrás (por lo mismo)
        m = self.mundo(http_lento={8002: 180})
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(self.ultimo()['resultado'], 'desplegado')
        self.assertEqual(m.head, NUEVO)

    def test_servicio_que_no_contesta_revierte_tras_esperar_lo_previsto(self):
        m = self.mundo(http_lento={8002: 10 ** 6}, lento_solo_nuevo=True)
        self.assertEqual(md.nocturno(m), 1)
        ultimo = self.ultimo()
        self.assertEqual(ultimo['resultado'], 'revertido')
        self.assertIn('dbus-mapa: /salud responde nada', ultimo['problemas'])
        self.assertGreaterEqual(m.reloj - AHORA, dt.timedelta(seconds=self.cfg.espera_s))

    def test_reinicio_mientras_se_espera_a_que_contesten_revierte(self):
        # La espera de HTTP puede durar minutos (la simulación entrenando); un reinicio en ella (p. ej. un OOM)
        # tiene que contar aunque después el servicio aguante los 2 minutos de estabilidad
        m = self.mundo(http_lento={8002: 180}, reinicia_a_los=('planificador', 60))
        self.assertEqual(md.nocturno(m), 1)
        ultimo = self.ultimo()
        self.assertEqual(ultimo['resultado'], 'revertido')
        self.assertIn('planificador: se ha reiniciado', ultimo['problemas'])

    def test_servicio_que_se_reinicia_tras_quedar_sano_revierte(self):
        m = self.mundo(reinicia={'planificador'})
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(self.ultimo()['resultado'], 'revertido')

    def test_reversion_que_tampoco_queda_sana_avisa_urgente(self):
        m = self.mundo(enfermos_tras_up={'dbus'}, reversion_enferma=True)
        self.assertEqual(md.nocturno(m), 2)
        self.assertEqual(self.ultimo()['resultado'], 'reversión fallida')
        self.assertTrue(m.avisos[-1][0].startswith('URGENTE'))

    def test_imagen_que_no_se_construye_deja_produccion_sin_tocar(self):
        m = self.mundo(falla_build=True)
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertFalse(m.llamadas('docker', 'compose', 'up'))
        self.assertEqual(self.ultimo()['resultado'], 'fallo de construcción')

    def test_no_reintenta_la_revision_que_se_revirtio(self):
        m = self.mundo(enfermos_tras_up={'dbus'})
        md.nocturno(m)
        m.hoy = lambda: '2026-12-13'
        construcciones = len(m.llamadas('docker', 'compose', 'build'))
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(len(m.llamadas('docker', 'compose', 'build')), construcciones)


    def test_migracion_que_falla_revierte_y_no_da_falsa_alarma(self):
        m = self.mundo(falla_preparar=True)
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(self.ultimo()['resultado'], 'revertido')
        self.assertIn('preparar-bd: terminó con código 1', self.ultimo()['problemas'])
        self.assertFalse(m.avisos[-1][0].startswith('URGENTE'))

    def test_tras_una_migracion_fallida_el_arreglo_se_despliega_la_noche_siguiente(self):
        m = self.mundo(falla_preparar=True)
        md.nocturno(m)
        m.hoy, m.origin, m.falla_preparar = (lambda: '2026-12-13'), 'c' * 40, False
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(m.head, 'c' * 40)
        self.assertEqual(self.ultimo()['resultado'], 'desplegado')

    def test_sigterm_durante_la_vuelta_atras_no_la_corta(self):
        m = self.mundo(enfermos_tras_up={'dbus'}, sigterm_al_revertir=True)
        self.assertEqual(md.nocturno(m), 1)
        self.assertTrue(m.protegido)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))
        self.assertEqual(self.ultimo()['resultado'], 'revertido')

    def test_reversion_fallida_se_reintenta_y_avisa_cada_noche(self):
        m = self.mundo(enfermos_tras_up={'dbus'}, reversion_enferma=True)
        self.assertEqual(md.nocturno(m), 2)
        m.hoy, m.reversion_enferma = (lambda: '2026-12-13'), False
        m.avisos.clear()
        self.assertEqual(md.nocturno(m), 1)
        self.assertTrue(all(m.contenedores[s]['salud'] == 'healthy' for s in APP))
        self.assertEqual(self.ultimo()['resultado'], 'interrumpido, revertido')
        self.assertTrue(m.avisos and m.avisos[-1][1])

    def test_reparacion_a_mano_tras_reversion_fallida_no_se_deshace(self):
        m = self.mundo(enfermos_tras_up={'dbus'}, reversion_enferma=True)
        md.nocturno(m)
        m.head = 'e' * 40  # el director pone otra revisión a mano, sana
        for s in APP:
            m.contenedores[s] = m._nuevo('img-arreglo')
        m.hoy = lambda: '2026-12-13'
        for orden in (md.recuperar_al_arrancar, md.nocturno):
            with self.subTest(orden=orden.__name__):
                orden(m)
                self.assertEqual(m.head, 'e' * 40)
                self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-arreglo' for s in APP))
        self.assertEqual(self.ultimo()['resultado'], 'resuelto a mano')

    def test_reparacion_a_mano_que_sigue_enferma_avisa_y_no_se_toca(self):
        m = self.mundo(enfermos_tras_up={'dbus'}, reversion_enferma=True)
        md.nocturno(m)
        m.head = 'e' * 40
        m.contenedores['dbus'] = m._nuevo('img-arreglo', 'unhealthy')
        self.assertEqual(md.recuperar_al_arrancar(m), 2)
        self.assertEqual(m.head, 'e' * 40)
        self.assertEqual(m.contenedores['dbus']['imagen'], 'img-arreglo')
        self.assertEqual(self.ultimo()['resultado'], 'reversión fallida')
        self.assertTrue(m.avisos[-1][0].startswith('URGENTE'))

    def test_al_arrancar_recupera_solo_lo_que_quedo_a_medias(self):
        m = self.mundo()
        self.assertEqual(md.recuperar_al_arrancar(m), 0)
        self.assertFalse(m.llamadas('docker', 'compose', 'up'))
        m = self.mundo(corte='luz', enfermos_tras_up={'dbus'})
        with self.assertRaises(Corte):
            md.nocturno(m)
        self.assertEqual(md.recuperar_al_arrancar(m), 1)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))

    def test_tras_revertir_la_etiqueta_de_la_imagen_vuelve_a_la_anterior(self):
        m = self.mundo(enfermos_tras_up={'dbus'})
        md.nocturno(m)
        self.assertEqual(m.imagenes['transporte-app:local'], 'img-viejo')

    def test_sigterm_a_mitad_vuelve_atras_en_el_momento(self):
        m = self.mundo(corte='sigterm')
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))
        self.assertEqual(self.ultimo()['resultado'], 'revertido')

    def test_corte_a_mitad_se_revierte_en_la_siguiente_ejecucion(self):
        m = self.mundo(corte='luz', enfermos_tras_up={'dbus'})
        with self.assertRaises(Corte):
            md.nocturno(m)
        self.assertEqual(self.ultimo()['resultado'], 'en curso')
        m.hoy = lambda: '2026-12-13'
        self.assertEqual(md.nocturno(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))
        self.assertEqual(self.ultimo()['resultado'], 'interrumpido, revertido')
        self.assertTrue(m.avisos[-1][1])

    def test_corte_antes_de_tocar_contenedores_no_recrea_nada(self):
        m = self.mundo()
        md.escribir_json(self.cfg.estado / 'previo.json', md.instantanea(m))
        md.escribir_json(self.cfg.estado / 'ultimo.json', {'fecha': '2026-12-11', 'hasta': NUEVO,
                                                            'resultado': 'en curso'})
        self.assertEqual(md.nocturno(m), 1)
        self.assertFalse(m.llamadas('docker', 'compose', 'up'))
        self.assertEqual(self.ultimo()['resultado'], 'interrumpido sin cambios')

    def test_cambios_de_docker_esperan_a_la_aprobacion_de_as(self):
        for fichero in ('docker-compose.yml', 'Dockerfile', 'operadores/dbus/despliegue/compose.yml',
                        'plataforma/despliegue/recolector.yml'):
            with self.subTest(fichero=fichero):
                m = self.mundo(cambios=['plataforma/api/app.py', fichero])
                self.assertEqual(md.nocturno(m), 0)
                self.assertEqual(m.head, VIEJO)
                self.assertFalse(m.llamadas('docker', 'compose', 'build'))
                self.assertIn('aprobar', m.avisos[-1][0])
        md.escribir_json(self.cfg.estado / 'aprobado.json', {'commit': NUEVO})
        m = self.mundo(cambios=['Dockerfile'])
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(m.head, NUEVO)

    def test_produccion_ya_enferma_no_se_despliega(self):
        m = self.mundo()
        m.contenedores['dbus']['salud'] = 'unhealthy'
        self.assertEqual(md.nocturno(m), 1)
        self.assertFalse(m.llamadas('git', 'merge'))
        self.assertIn('ya no estaba sana', m.avisos[-1][0])

    def test_salud_lenta_en_arranque_no_cuenta_como_fallo(self):
        m = self.mundo()
        self.assertEqual(m.contenedores['fondo-mapa']['salud'], 'starting')
        self.assertEqual(md.nocturno(m), 0)
        self.assertEqual(self.ultimo()['resultado'], 'desplegado')


class ReversionManual(unittest.TestCase):
    setUp = DespliegueNocturno.setUp
    tearDown = DespliegueNocturno.tearDown

    def test_revierte_el_ultimo_despliegue(self):
        m = Mundo(self.cfg)
        md.nocturno(m)
        self.assertEqual(md.revertir(m), 0)
        self.assertEqual(m.head, VIEJO)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))
        ultimo = json.loads((self.cfg.estado / 'ultimo.json').read_text())
        self.assertEqual(ultimo['resultado'], 'revertido')
        self.assertEqual(md.revertir(m), 1)  # dos veces no

    def test_no_revierte_si_produccion_cambio_despues(self):
        m = Mundo(self.cfg)
        md.nocturno(m)
        m.head = 'd' * 40
        self.assertEqual(md.revertir(m), 1)
        self.assertEqual(m.head, 'd' * 40)
        self.assertFalse(m.llamadas('docker', 'compose', 'up', '-d', '--no-deps'))

    def test_revierte_un_despliegue_interrumpido(self):
        m = Mundo(self.cfg, corte='luz')
        with self.assertRaises(Corte):
            md.nocturno(m)
        self.assertEqual(md.revertir(m), 1)
        self.assertEqual(m.head, VIEJO)
        self.assertTrue(all(m.contenedores[s]['imagen'] == 'img-viejo' for s in APP))

    def test_sin_despliegue_no_hay_nada_que_revertir(self):
        self.assertEqual(md.revertir(Mundo(self.cfg)), 1)


class Entrada(unittest.TestCase):
    def test_solo_acepta_las_ordenes_fijas(self):
        for argv in (['x'], ['x', 'desplegar'], ['x', 'nocturno', 'extra']):
            with self.subTest(argv=argv):
                self.assertEqual(md.main(argv), 64)


# ---------------------------------------------------------------- base de experimentos

AHORA_EXP = dt.datetime(2026, 12, 14, 7, 0, tzinfo=dt.timezone.utc)
COPIA = 'transporte-20261214-0330.dump'
DSN = os.environ.get('TEST_DATABASE_URL')


class Raspberry(me.Sistema):
    """Docker y el PostgreSQL de experimentos simulados: órdenes, bases y SQL recibido."""

    def __init__(self, cfg, entrada='', total=1234, falla_restaurar=False, contenedor='no existe'):
        super().__init__(cfg)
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

    def test_cada_conexion_da_solo_su_rol_y_su_base(self):
        for orden, esperado in (('conexion-investigacion', 'lector_investigacion:'),
                                ('conexion-evaluacion', 'lector_evaluacion:')):
            with self.subTest(orden), unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as salida:
                self.assertEqual(self.correr(orden), 0)
                uri = salida.getvalue().strip()
                self.assertTrue(uri.startswith(f'postgresql://{esperado}'))
                self.assertIn('@127.0.0.1:55432/', uri)
        self.assertTrue(uri.endswith('/exp_completa'))
        self.assertEqual(os.stat(self.cfg.estado / 'claves.json').st_mode & 0o777, 0o600)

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

    @classmethod
    def tearDownClass(cls):
        with cls.pg.connect(DSN, autocommit=True) as con:
            for esquema in (cls.ESQUEMA, cls.AJENO):
                con.execute(f'DROP SCHEMA IF EXISTS {esquema} CASCADE')

    def filas(self, sql):
        with self.pg.connect(DSN) as con:
            return con.execute(f'SELECT {sql}'.replace('FROM ', f'FROM {self.ESQUEMA}.')).fetchall()

    def test_quita_el_dia_reservado_en_hora_de_madrid_con_sus_bordes(self):
        quedan = {r[0] for r in self.filas('vehiculo_id FROM posiciones')}
        self.assertEqual(quedan, {str(i) for i, (_, _, quitar) in enumerate(self.posiciones) if not quitar})
        self.assertEqual([r[0] for r in self.filas('viaje_id FROM previsiones')], ['b'])
        self.assertEqual(self.quitadas, 4)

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
                        f'UPDATE {self.ESQUEMA}.otra SET momento = now()', f'SELECT * FROM {self.AJENO}.posiciones'):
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
