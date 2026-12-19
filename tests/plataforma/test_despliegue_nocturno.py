"""Despliegue nocturno (#91): solo despliega lo verificado y nunca deja en producción una versión que no queda sana."""

import datetime as dt
import importlib.util
import io
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUTA = Path(__file__).resolve().parents[2] / 'plataforma' / 'despliegue' / 'nocturno' / 'mugituz_despliegue.py'
_spec = importlib.util.spec_from_file_location('mugituz_despliegue', RUTA)
md = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(md)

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


class CalidadObligatoriaConMargen(unittest.TestCase):
    """El guion nocturno solo despliega con «Calidad obligatoria» en verde: un trabajo cancelado por su tope deja la
    noche sin despliegue aunque el código esté bien (Q-humo, Q40). En serie, el humo llegó a 24 min con tope de 25 y
    GitHub canceló el de #434; desde #436 va en una matriz lengua × pasada."""

    RAIZ = Path(__file__).resolve().parents[2]
    CALIDAD = RAIZ / '.github' / 'workflows' / 'calidad.yml'
    HUMO = RAIZ / 'operadores' / 'dbus' / 'frontend' / 'humo' / 'humo.py'
    # Lo que ejecutaba el trabajo en serie antes de #436: tres llamadas, cada una con `--modo todos`
    LLAMADAS_EN_SERIE = (['--lengua', 'es'], ['--lengua', 'eu', '--con-ubicacion'], ['--lengua', 'en'])
    # Última medida de la combinación más lenta (es, directo: 8 min 41 s en la CI de #441; 7 min 59 s en #437). Es solo
    # la referencia del tope: quien vigila que no crezca de más es el paso «Vigía del tope del humo» (60 % del tope)
    HUMO_PASADA_MAX_MIN = 9

    def trabajo(self, nombre):
        """Las líneas del trabajo ``nombre`` de calidad.yml (sin PyYAML, que no está en las dependencias)."""
        lineas, dentro = [], False
        for linea in self.CALIDAD.read_text(encoding='utf-8').splitlines():
            if re.fullmatch(r'  [\w-]+:', linea):
                dentro = linea == f'  {nombre}:'
            elif dentro:
                lineas.append(linea)
        self.assertTrue(lineas, f'no hay trabajo {nombre}')
        return lineas

    def tope(self, nombre):
        for linea in self.trabajo(nombre):
            if m := re.fullmatch(r'    timeout-minutes: (\d+)', linea):
                return int(m.group(1))
        self.fail(f'el trabajo {nombre} no tiene timeout-minutes')

    def matriz(self):
        """Las combinaciones de ``strategy.matrix`` del humo, expandidas como GitHub (``include`` añade claves)."""
        ejes, incluir, dentro, en_include = {}, [], False, False
        for linea in self.trabajo('humo'):
            if linea == '      matrix:':
                dentro = True
            elif dentro and not linea.startswith('        '):
                break
            elif dentro and linea == '        include:':
                en_include = True
            elif dentro and en_include and (m := re.fullmatch(r'          (- |  )([\w-]+): (.*)', linea)):
                if m.group(1) == '- ':
                    incluir.append({})
                incluir[-1][m.group(2)] = m.group(3)
            elif dentro and (m := re.fullmatch(r'        ([\w-]+): \[(.*)\]', linea)):
                ejes[m.group(1)] = [x.strip() for x in m.group(2).split(',')]
        self.assertTrue(ejes, 'el humo no tiene matriz')
        combinaciones = [{}]
        for eje, valores in ejes.items():
            combinaciones = [{**c, eje: v} for c in combinaciones for v in valores]
        for extra in incluir:
            originales = {k: v for k, v in extra.items() if k in ejes}
            self.assertTrue(originales, f'include sin clave de la matriz: {extra}')
            for c in combinaciones:
                if all(c[k] == v for k, v in originales.items()):
                    c.update({k: v for k, v in extra.items() if k not in ejes})
        return combinaciones

    def pasadas_de_todos(self, argv):
        """Las llamadas a sí mismo que hace ``humo.main(argv)`` con ``--modo todos`` (sin abrir ningún navegador)."""
        falso = mock.MagicMock()
        with mock.patch.dict('sys.modules', {'playwright': falso, 'playwright.sync_api': falso}):
            spec = importlib.util.spec_from_file_location('humo_matriz', self.HUMO)
            humo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(humo)
            original, llamadas = humo.main, []
            humo.main = lambda a=None: llamadas.append(list(a)) or 0
            self.assertEqual(original(list(argv)), 0)
        return llamadas

    def test_la_matriz_ejecuta_las_mismas_pasadas_que_el_humo_en_serie(self):
        """Ni una pasada menos ni una de más: cada combinación es una de las que hacía `--modo todos`. Si humo.py
        añade una pasada a `todos`, esta prueba pide añadirla a la matriz."""
        esperadas = sorted(p for argv in self.LLAMADAS_EN_SERIE for p in self.pasadas_de_todos(argv))
        self.assertEqual(len(esperadas), 9)
        paso = [x.strip() for x in self.trabajo('humo') if 'humo/humo.py' in x]
        self.assertEqual(paso, ['run: python operadores/dbus/frontend/humo/humo.py --lengua "$LENGUA" $UBICACION $OPCIONES '
                                '--cache "$RUNNER_TEMP/humo-cdn"'])
        matriz = sorted(['--lengua', c['lengua'], *c.get('ubicacion', '').split(), *c['opciones'].split()]
                        for c in self.matriz())
        self.assertEqual(matriz, esperadas)

    def test_la_matriz_no_se_corta_al_primer_fallo(self):
        """Con fail-fast, un fallo cancela las demás combinaciones y esconde sus fallos."""
        self.assertIn('      fail-fast: false', self.trabajo('humo'))

    def test_calidad_obligatoria_exige_todas_las_combinaciones_del_humo(self):
        """`needs.humo.result` de una matriz solo vale «success» si salen bien todas sus combinaciones."""
        self.assertEqual(len(self.matriz()), 9)
        calidad = '\n'.join(self.trabajo('calidad'))
        self.assertRegex(calidad, r'needs: \[[^\]]*\bhumo\b')
        self.assertIn('HUMO: ${{ needs.humo.result }}', calidad)
        self.assertIn('test "$HUMO" = success', calidad)
        # Sin `if: always()`, con un trabajo en rojo «Calidad obligatoria» queda saltada y GitHub da por buena una obligatoria saltada
        self.assertIn('    if: always()', self.trabajo('calidad'))

    def test_el_humo_tiene_al_menos_vez_y_media_su_duracion(self):
        # La duración medida es la de un trabajo con una sola pasada (nunca `--modo todos`, que son tres)
        self.assertTrue(all(c['opciones'].startswith('--modo ') and '--modo todos' not in c['opciones'] for c in self.matriz()))
        self.assertGreaterEqual(self.tope('humo'), 1.5 * self.HUMO_PASADA_MAX_MIN)
        # Y sitio para que el humo siga creciendo sin volver a rozar el tope (cada PR de frontend le añade algo)
        self.assertGreaterEqual(self.tope('humo'), 2 * self.HUMO_PASADA_MAX_MIN)


class VigiaDelTopeDelHumo(unittest.TestCase):
    """Q40 (#436): la duración del humo crece con cada PR de frontend y una cifra escrita a mano se queda vieja. El
    último paso de cada combinación avisa en el PR (``::warning``) al pasar del 60 % de su tope, y siempre deja su
    duración en el resumen de la ejecución."""

    def pasos(self):
        """Los pasos del trabajo humo: {nombre: [líneas]} en orden."""
        pasos = {}
        nombre = None
        for linea in CalidadObligatoriaConMargen().trabajo('humo'):
            if m := re.fullmatch(r'      - (?:name: (.*)|.*)', linea):
                nombre = m.group(1) or linea.strip()
                pasos[nombre] = [linea]
            elif nombre:
                pasos[nombre].append(linea)
        return pasos

    def vigia(self):
        pasos = self.pasos()
        self.assertIn('Vigía del tope del humo', pasos, 'el humo no tiene vigía del tope')
        return pasos['Vigía del tope del humo']

    def ejecutar(self, minutos):
        """Ejecuta el guion del vigía como si la combinación llevara ``minutos``; devuelve (salida, resumen)."""
        lineas = self.vigia()
        entorno = dict(re.fullmatch(r'          (\w+): (\d+)', x).groups() for x in lineas if re.fullmatch(r'          (\w+): (\d+)', x))
        inicio = lineas.index('        run: |') + 1
        guion = '\n'.join(x[10:] for x in lineas[inicio:])
        with tempfile.TemporaryDirectory() as tmp:
            resumen = Path(tmp) / 'resumen'
            r = subprocess.run(['sh', '-ec', guion], capture_output=True, text=True, check=True, env={
                **entorno, 'PATH': '/usr/bin:/bin', 'LENGUA': 'es', 'PASADA': 'directo',
                'HUMO_INICIO': str(int(dt.datetime.now().timestamp()) - minutos * 60), 'GITHUB_STEP_SUMMARY': str(resumen)})
            return r.stdout, resumen.read_text(encoding='utf-8')

    def test_avisa_al_pasar_del_60_por_ciento_del_tope(self):
        salida, resumen = self.ejecutar(13)
        self.assertIn('::warning title=Humo cerca de su tope::Humo es directo: 13 min', salida)
        self.assertIn('Humo es directo: 13 min', resumen)

    def test_no_avisa_con_margen_pero_deja_la_duracion(self):
        salida, resumen = self.ejecutar(9)
        self.assertNotIn('::warning', salida)
        self.assertIn('Humo es directo: 9 min', resumen)

    def test_el_vigia_mide_desde_el_principio_y_usa_el_tope_real(self):
        pasos = list(self.pasos().items())
        self.assertIn('HUMO_INICIO=$(date +%s)', '\n'.join(pasos[0][1]))
        self.assertEqual(pasos[-1][0], 'Vigía del tope del humo')
        self.assertIn('        if: always()', self.vigia())      # también cuando el humo falla
        self.assertIn(f'          TOPE_MIN: {CalidadObligatoriaConMargen().tope("humo")}', self.vigia())
        self.assertIn('          AVISO_PORCENTAJE: 60', self.vigia())


class VarianteWEnProduccion(unittest.TestCase):
    """#358 (decisión del director del 18/12, opción a): el despliegue nocturno enciende la variante W del dibujo en el
    mapa en vivo y nunca en la simulación a ×10. Se lee el Compose versionado y su valor pasa por el mismo lector que
    usa el servidor del mapa al arrancar (la CI comprueba además el Compose resuelto en ``tests/compose.py``)."""

    COMPOSE = Path(__file__).resolve().parents[2] / 'operadores' / 'dbus' / 'despliegue' / 'compose.yml'

    def valor(self, servicio, variable):
        """Valor de ``variable`` en ``environment`` de ``servicio``, con ``${X:-defecto}`` resuelto sin ``.env``."""
        dentro = entorno = False
        for linea in self.COMPOSE.read_text(encoding='utf-8').splitlines():
            if re.fullmatch(r'  [\w-]+:', linea):
                dentro, entorno = linea == f'  {servicio}:', False
            elif dentro and re.fullmatch(r'    \w+:.*', linea):
                entorno = linea.startswith('    environment:')
            elif dentro and entorno and (m := re.fullmatch(rf'      {variable}: "([^"]*)".*', linea)):
                return re.sub(r'\$\{\w+:-([^}]*)\}', r'\1', m.group(1))
        self.fail(f'{servicio} no declara {variable} en environment')

    def test_el_mapa_en_vivo_dibuja_con_la_variante_w_y_con_el_plan_encendido(self):
        from operadores.dbus.backend.mapa.servidor import plan_dibujo_por_defecto, plan_v2_por_defecto
        valor = self.valor('dbus-mapa', 'MAPA_PLAN_V2')
        self.assertEqual(plan_v2_por_defecto({'MAPA_PLAN_V2': valor})[0], 'W')
        # W solo actúa con el plan encendido: sin él, la variable no tendría efecto
        self.assertIs(plan_dibujo_por_defecto({'MAPA_PLAN_DIBUJO': self.valor('dbus-mapa', 'MAPA_PLAN_DIBUJO')})[0], True)

    def test_la_simulacion_la_fija_apagada_aunque_herede_del_mapa(self):
        from operadores.dbus.backend.mapa.servidor import plan_v2_por_defecto
        valor = self.valor('dbus-simulacion', 'MAPA_PLAN_V2')
        self.assertEqual(valor, '0')
        self.assertIsNone(plan_v2_por_defecto({'MAPA_PLAN_V2': valor})[0])


class NombreHaciaFuera(unittest.TestCase):
    """#276: lo que se ve desde fuera dice «Garaiz»; los nombres internos (órdenes, servicios, rutas) se quedan."""

    RAIZ = Path(__file__).resolve().parents[2]

    def test_licencia_y_ficheros_de_operacion_no_presentan_el_nombre_antiguo(self):
        ficheros = [self.RAIZ / 'LICENSE']
        for carpeta in ('plataforma/despliegue', 'plataforma/vigilancia'):
            ficheros += [f for f in sorted((self.RAIZ / carpeta).rglob('*')) if f.is_file() and '__pycache__' not in f.parts]
        for f in ficheros:
            with self.subTest(f.relative_to(self.RAIZ)):
                texto = f.read_text(encoding='utf-8').lower()
                # Solo se admite la mención histórica de la licencia, junto al nombre nuevo
                texto = texto.replace('«garaiz» (antes «gipuzkoa mugituz»)', '')
                self.assertNotIn('gipuzkoa mugituz', texto)
        self.assertIn('«Garaiz» (antes «gipuzkoa mugituz»), es obra y propiedad de Ander Sein Otegui.',
                      (self.RAIZ / 'LICENSE').read_text(encoding='utf-8'))

    def test_github_ve_el_user_agent_comun(self):
        """El guion se instala como un único fichero y no importa el paquete: copia la cadena y aquí se compara."""
        from plataforma.comun import identidad
        vistas = []

        class Respuesta(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        def urlopen(peticion, timeout):
            vistas.append(peticion.get_header('User-agent'))
            return Respuesta(b'{}')

        with mock.patch.object(md.urllib.request, 'urlopen', urlopen):
            self.assertEqual(md.Sistema(md.Config()).json_url('https://api.github.com/repos/x/y'), {})
        self.assertEqual(vistas, [identidad.USER_AGENT])


if __name__ == '__main__':
    unittest.main()
