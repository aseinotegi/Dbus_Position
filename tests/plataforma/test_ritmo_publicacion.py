"""Recoger el GPS en cuanto se publica: ritmo del recolector y aviso al mapa de que hay lote nuevo."""

import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

from operadores.dbus.backend.mapa.servidor import Motor
from plataforma.ingesta import recolector as r

# Escrituras de Dbus medidas el 9/12/2026 (Last-Modified): cada ~2 min, con unos segundos de variación
T0 = 1_796_000_000.0
DBUS = [T0, T0 + 115, T0 + 243, T0 + 363]


class TestRitmo(unittest.TestCase):
    def test_espera_a_la_siguiente_escritura_y_luego_mira_cada_pocos_segundos(self):
        # Usuario (9/12/2026): recortar lo que tarda en llegarnos el GPS. Antes, cada 20 s pasara lo que pasara
        ultima = DBUS[-1]
        espera = r.proxima_consulta(DBUS, ultima + 5, 20)
        self.assertAlmostEqual(espera, (ultima + 120 - r.ADELANTO_S) - (ultima + 5), delta=1)
        self.assertEqual(r.proxima_consulta(DBUS, ultima + 112, 20), r.RAPIDO_S)
        self.assertEqual(r.proxima_consulta(DBUS, ultima + 140, 20), r.RAPIDO_S)

    def test_menos_peticiones_y_menos_espera_que_cada_20_s(self):
        # Ciclo de 2 min con escritura a los 120 s: se simula el calendario de consultas
        ultima, t, consultas = DBUS[-1], DBUS[-1] + 2, 0
        while t < ultima + 120:
            t += r.proxima_consulta(DBUS, t, 20)
            consultas += 1
        self.assertLessEqual(t - (ultima + 120), r.RAPIDO_S, 'se recoge como mucho RAPIDO_S después de escribirse')
        self.assertLessEqual(consultas, 6, 'no más peticiones que leyendo cada 20 s')

    def test_si_no_sale_a_su_hora_o_el_ritmo_es_irregular_vuelve_a_la_cadencia(self):
        self.assertEqual(r.proxima_consulta(DBUS, DBUS[-1] + 120 + r.MARGEN_S + 1, 20), 20)
        irregular = [T0, T0 + 120, T0 + 280, T0 + 400]          # episodio del 9/12 7:47–8:40: hasta 160 s
        self.assertEqual(r.proxima_consulta(irregular, T0 + 405, 20), 20)
        self.assertEqual(r.proxima_consulta(DBUS[:3], DBUS[2] + 5, 20), 20, 'sin historia suficiente')
        rapido = [T0, T0 + 15, T0 + 30, T0 + 45]                 # feeds que cambian cada 15 s: cadencia normal
        self.assertEqual(r.proxima_consulta(rapido, T0 + 50, 20), 20)

    def test_anotar_escritura(self):
        escrituras = []
        for t in [T0, T0, T0 + 120, None, 'basura', T0 + 240, T0 + 360, T0 + 480]:
            lm = format_datetime(datetime.fromtimestamp(t, timezone.utc), usegmt=True) if isinstance(t, float) else t
            r.anotar_escritura(escrituras, lm)
        self.assertEqual(escrituras, [T0 + 120, T0 + 240, T0 + 360, T0 + 480])


class TestLoteNuevo(unittest.TestCase):
    def test_el_mapa_lee_en_cuanto_el_recolector_guarda(self):
        hora = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)
        respuestas = [hora, hora, hora + timedelta(seconds=120), RuntimeError('base caída'), None]

        def ultima_recepcion():
            x = respuestas.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        m = SimpleNamespace(origen=SimpleNamespace(ultima_recepcion=ultima_recepcion))
        self.assertEqual([Motor._hay_lote_nuevo(m) for _ in range(5)], [True, False, True, False, False])


if __name__ == '__main__':
    unittest.main()
