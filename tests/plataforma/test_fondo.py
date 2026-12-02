"""Script del fondo de mapa (``plataforma/despliegue/fondo/fondo.sh``): lo que Planetiler y el bucle necesitan."""

import re
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'plataforma' / 'despliegue' / 'fondo' / 'fondo.sh'


class TestScriptFondo(unittest.TestCase):
    def setUp(self):
        self.texto = SCRIPT.read_text(encoding='utf-8')

    def test_salidas_con_extension_que_planetiler_reconoce(self):
        # Regresión 2/12/2026: «.gipuzkoa.pmtiles.tmp» hizo fallar la primera generación en la Raspberry
        for variable in ('DESTINO', 'TEMPORAL'):
            ruta = re.search(rf'^{variable}=(\S+)', self.texto, re.M).group(1)
            self.assertTrue(ruta.endswith('.pmtiles'), f'{variable}={ruta}')
        self.assertIn('--output="$TEMPORAL"', self.texto)
        self.assertIn('mv "$TEMPORAL" "$DESTINO"', self.texto)       # sustitución de golpe

    def test_reintenta_pronto_si_falla(self):
        self.assertIn('generar || espera=3600', self.texto)

    def test_finales_de_linea_unix(self):
        self.assertNotIn(b'\r\n', SCRIPT.read_bytes())               # sh no acepta CRLF


if __name__ == '__main__':
    unittest.main()
