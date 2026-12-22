"""Avisos de horarios sin publicar (orden #520, F6 #498).

GTFS sintéticos en un temporal, con el día fijado y sin red. Dos casos reales del 22/12/2026: siete urbanos con servicio
solo hasta el 31/12 y Euskotren sin trenes de lunes a viernes en enero (con sábados, domingos y tranvía hasta el 31/01).
El módulo nuevo se importa dentro de cada prueba: en main fallan por ``ImportError``, no por una errata.
"""

import tempfile
import unittest
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from plataforma.planificador import avisos
from plataforma.planificador.api import crear_app

DENTRO = (43.30, -1.98)        # Donostia
FUERA = (43.26, -2.93)         # Bilbao


def gtfs_zip(ruta, servicios, viajes, excepciones=(), paradas=None):
    """``servicios``: {sid: (días L..D «1111100», inicio, fin)}; ``viajes``: [(línea, sid, parada)]."""
    paradas = paradas or {'P1': DENTRO, 'P2': DENTRO}
    lineas = sorted({l for l, _s, _p in viajes})
    with zipfile.ZipFile(ruta, 'w') as z:
        z.writestr('agency.txt', 'agency_id,agency_name,agency_url,agency_timezone\nA,A,https://a.eus,Europe/Madrid\n')
        z.writestr('stops.txt', 'stop_id,stop_name,stop_lat,stop_lon\n'
                   + ''.join(f'{p},{p},{la},{lo}\n' for p, (la, lo) in paradas.items()))
        z.writestr('routes.txt', 'route_id,route_short_name,route_type\n' + ''.join(f'R{l},{l},3\n' for l in lineas))
        z.writestr('calendar.txt', 'service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,'
                   'end_date\n' + ''.join(f"{s},{','.join(d)},{a},{b}\n" for s, (d, a, b) in servicios.items()))
        if excepciones:
            z.writestr('calendar_dates.txt', 'service_id,date,exception_type\n'
                       + ''.join(f'{s},{d},{t}\n' for s, d, t in excepciones))
        z.writestr('trips.txt', 'route_id,service_id,trip_id\n'
                   + ''.join(f'R{l},{s},T{i}\n' for i, (l, s, _p) in enumerate(viajes)))
        z.writestr('stop_times.txt', 'trip_id,arrival_time,departure_time,stop_id,stop_sequence\n'
                   + ''.join(f'T{i},08:00:00,08:00:00,{p},1\nT{i},08:10:00,08:10:00,{p},2\n'
                             for i, (_l, _s, p) in enumerate(viajes)))
    return ruta


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.raiz = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def feed(self, operador, *args, **kw):
        """Como lo dejan los recolectores: <raiz>/<servicio>/red/gtfs/<carpeta>/<AAAAMMDD>-<hash>.zip"""
        carpeta = self.raiz / 'gtfs' / 'moveuskadi' / 'red' / 'gtfs' / operador
        carpeta.mkdir(parents=True, exist_ok=True)
        return gtfs_zip(carpeta / '20261222-abc.zip', *args, **kw)

    def urbano(self):
        # Como Hernani, Oiartzun o Tolosa: de lunes a sábado hasta el 31/12, sin domingos
        return self.feed('arrasate', {'LV': ('1111100', '20261201', '20261231'), 'S': ('0000010', '20261201', '20261231')},
                         [('URBANO ARR', 'LV', 'P1'), ('URBANO ARR', 'S', 'P1')])

    def euskotren(self):
        # Como el GTFS del 22/12/2026: trenes de lunes a viernes solo hasta el 31/12; fines de semana y tranvía de
        # Bilbao (fuera de la zona) hasta el 31/01; el 6/1 marcado por el operador
        return self.feed('euskotren', {
            'TREN_LV': ('1111100', '20261201', '20261231'), 'TREN_FS': ('0000011', '20261201', '20270131'),
            'TRANVIA_LV': ('1111100', '20261201', '20270129')},
            [('E1', 'TREN_LV', 'P1'), ('E1', 'TREN_FS', 'P1'), ('T1', 'TREN_LV', 'P2'), ('T1', 'TREN_FS', 'P2'),
             ('TR', 'TRANVIA_LV', 'B1')],
            excepciones=[('TREN_LV', '20270106', '2')], paradas={'P1': DENTRO, 'P2': DENTRO, 'B1': FUERA})

    def resumenes(self, hoy):
        from plataforma.red_de_transporte import vigencia
        from plataforma.red_multimodal import gtfs
        return vigencia.Vigencias().actualizar(gtfs.ultimo_por_carpeta(self.raiz / 'gtfs'), hoy)


class FinDelGtfs(Base):
    def test_avisa_desde_siete_dias_antes_del_primer_dia_sin_horario(self):
        self.urbano()
        self.assertEqual(avisos.avisos_vigencia(self.resumenes(date(2026, 12, 22)), date(2026, 12, 22)), [],
                         'el 1/1 está a 10 días: aún no se avisa')
        lista = avisos.avisos_vigencia(self.resumenes(date(2026, 12, 25)), date(2026, 12, 25))
        self.assertEqual(len(lista), 1)
        a = lista[0]
        self.assertEqual((a['operador'], a['grupo'], a['lineas'], a['fuente']),
                         ('arrasate', 'urbano', ['URBANO ARR'], 'garaiz'))
        self.assertEqual(a['sin_horario_desde'], '2027-01-01')
        self.assertIn('1 de enero', a['titulo']['es'])

    def test_sigue_avisando_cuando_ya_paso(self):
        self.urbano()
        lista = avisos.avisos_vigencia(self.resumenes(date(2027, 1, 11)), date(2027, 1, 11))
        self.assertEqual([a['sin_horario_desde'] for a in lista], ['2027-01-01'])

    def test_un_gtfs_con_2027_no_avisa(self):
        self.feed('dbus', {'LV': ('1111100', '20261201', '20270320')}, [('5', 'LV', 'P1')])
        self.assertEqual(avisos.avisos_vigencia(self.resumenes(date(2026, 12, 28)), date(2026, 12, 28)), [])


class HuecoPorTipoDeDia(Base):
    def test_euskotren_sin_trenes_de_lunes_a_viernes(self):
        self.euskotren()
        self.assertEqual(avisos.avisos_vigencia(self.resumenes(date(2026, 12, 22)), date(2026, 12, 22)), [])
        lista = avisos.avisos_vigencia(self.resumenes(date(2026, 12, 28)), date(2026, 12, 28))
        self.assertEqual(len(lista), 1, lista)
        a = lista[0]
        # El 1/1 es festivo: el primer laborable sin trenes es el lunes 4/1. El tranvía de Bilbao no entra (zona).
        self.assertEqual((a['lineas'], a['sin_horario_desde']), (['E1', 'T1'], '2027-01-04'))
        self.assertIn('de lunes a viernes', a['titulo']['es'])
        self.assertIn('Monday to Friday', a['titulo']['en'])

    def test_un_servicio_especial_de_un_dia_no_avisa(self):
        # Una línea que solo sale un miércoles (un evento) no es un horario de laborables que se acaba
        self.feed('dbus', {'LV': ('1111100', '20261201', '20270320'), 'EVENTO': ('0010000', '20261230', '20261230')},
                  [('5', 'LV', 'P1'), ('ESPECIAL', 'EVENTO', 'P1')])
        self.assertEqual(avisos.avisos_vigencia(self.resumenes(date(2026, 12, 28)), date(2026, 12, 28)), [])


class Textos(unittest.TestCase):
    def test_tres_idiomas_sin_dos_puntos(self):
        from plataforma.red_de_transporte import vigencia
        for tipo in (None, 'laborable', 'sabado', 'domingo'):
            t = vigencia.titulo(date(2027, 1, 4), tipo)
            self.assertEqual(sorted(t), ['en', 'es', 'eu'])
            for idioma, texto in t.items():
                self.assertNotIn(':', texto, f'{tipo} {idioma}: frases sin dos puntos (#444)')
                self.assertNotIn('lurraldebus', texto.lower(), 'no se manda a una web que quizá no tenga el horario')

    def test_fecha_en_euskera(self):
        from plataforma.red_de_transporte import vigencia
        self.assertTrue(vigencia.titulo(date(2027, 1, 1), None)['eu'].startswith('Urtarrilaren 1etik'))
        self.assertTrue(vigencia.titulo(date(2027, 1, 4), None)['eu'].startswith('Urtarrilaren 4tik'))


class Api(Base):
    def test_el_aviso_sale_en_la_api_junto_a_los_de_los_operadores(self):
        self.urbano()

        def caido(url):
            raise OSError('sin red en la prueba')
        av = avisos.Avisos(leer=caido, reloj=lambda: datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc).timestamp())
        av.poner_renfe([{'id': 'renfe-A1', 'operador': 'renfe-cercanias', 'lineas': ['C1']}])
        av.vigencia = self.resumenes(date(2026, 12, 27))
        servicio = Mock()
        servicio.avisos = av
        r = TestClient(crear_app(servicio)).get('/api/v1/avisos')
        self.assertEqual(r.status_code, 200)
        ids = [a['id'] for a in r.json()['avisos']]
        self.assertEqual(ids, ['renfe-A1', 'vigencia-arrasate-todo-20270101'])
        self.assertEqual(r.json()['avisos'][1]['operador_nombre'], 'Arrasate')

    def test_el_servicio_lee_los_gtfs_y_los_pasa_a_los_avisos(self):
        from plataforma.planificador import servicio as servicio_mod
        self.urbano()
        self.euskotren()
        s = servicio_mod.Servicio(carpeta_gtfs=self.raiz / 'gtfs', carpeta_red=self.raiz / 'red', tiempo_real=False)
        res = servicio_mod.Servicio.revisar_vigencia(s, date(2026, 12, 28))
        self.assertEqual({op: r['fin'] for op, r in res.items()},
                         {'arrasate': date(2026, 12, 31), 'euskotren': date(2027, 1, 31)})
        lista = avisos.avisos_vigencia(s.avisos.vigencia, date(2026, 12, 28))
        self.assertEqual([a['id'] for a in lista],
                         ['vigencia-arrasate-todo-20270101', 'vigencia-euskotren-laborable-20270104'])


if __name__ == '__main__':
    unittest.main()
