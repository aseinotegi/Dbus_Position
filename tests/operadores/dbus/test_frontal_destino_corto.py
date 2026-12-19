"""#446 (repaso del probador como usuario nuevo, punto 4): en los resultados de un viaje, con la caja plegada en una línea, el destino se
cortaba antes de lo que lo distingue («Ubicación actual → Donosti…»). Con la caja plegada se enseña su nombre corto: sin el municipio del
principio ni el «· municipio» del final. El campo conserva el nombre entero (es lo que oye el lector). Lo puro, en Node."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

HARNES = r"""
globalThis.t = (k) => k;
const b = await import(process.argv[2] + '/buscalugar.js');
const casos = {
  amara: { nombre: 'Donostia-San Sebastián Amara Geltokia / Estación de Amara', municipio: 'Donostia', tipo: 'estación' },
  elegido: { nombre: 'Donostia-San Sebastián Amara Geltokia / Estación de Amara · Donostia', tipo: 'estación' },
  barra: { nombre: 'Donostia / San Sebastián Boulevard 19', municipio: 'Donostia', tipo: 'parada' },
  irun: { nombre: 'Irun Rotonda En Jaizubia', municipio: 'Irun', tipo: 'parada' },
  sinMunicipio: { nombre: 'Errondo Illunbe Etorbidea', municipio: 'Donostia', tipo: 'calle' },
  municipio: { nombre: 'Hernani', municipio: 'Hernani', tipo: 'municipio' },
  soloMunicipio: { nombre: 'Tolosa Geltokia', municipio: 'Tolosa', tipo: 'estación' },
  pegado: { nombre: 'Irunberri kalea', municipio: 'Irun', tipo: 'calle' },
};
console.log(JSON.stringify(Object.fromEntries(Object.entries(casos).map(([k, l]) => [k, b.nombreCorto(l)]))));
"""


class TestDestinoCorto446(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestDestinoCorto446._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar buscalugar.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h446.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestDestinoCorto446._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestDestinoCorto446._salida

    def test_el_nombre_corto_quita_el_municipio_del_principio_y_del_final(self):
        self.assertEqual(self.s['amara'], 'Amara Geltokia / Estación de Amara')
        self.assertEqual(self.s['elegido'], 'Amara Geltokia / Estación de Amara', 'el elegido ya trae «· Donostia» al final')
        self.assertEqual(self.s['barra'], 'Boulevard 19')
        self.assertEqual(self.s['irun'], 'Rotonda En Jaizubia')
        self.assertEqual(self.s['soloMunicipio'], 'Geltokia', 'lo que queda tras el municipio, si tiene algo')
        # Sin el municipio delante, o con el municipio como parte de otra palabra, el nombre se queda entero
        self.assertEqual(self.s['sinMunicipio'], 'Errondo Illunbe Etorbidea')
        self.assertEqual(self.s['pegado'], 'Irunberri kalea')
        self.assertEqual(self.s['municipio'], 'Hernani')

    def test_con_la_caja_plegada_se_ve_el_nombre_corto_y_el_lector_oye_el_campo(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'<span class="adv-corto" id="adv-hasta-corto" aria-hidden="true"></span>')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertIn('#panel-cerca.viajando:not(.editando) .adv-corto:not(:empty)', css)
        plan = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertIn("$p('#adv-hasta-corto').textContent = nombreCorto(v.hasta);", plan)


if __name__ == '__main__':
    unittest.main()
