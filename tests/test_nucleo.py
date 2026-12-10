"""El núcleo del equipo (.claude/equipo: zonas.py y uso.py) es el de equipo-agentes, sin cambios locales.

Un arreglo del núcleo se hace en equipo-agentes, con su prueba, y se instala con `instalar.py`.
"""

import hashlib
import json
import unittest
from pathlib import Path

EQUIPO = Path(__file__).resolve().parents[1] / ".claude" / "equipo"


class TestNucleo(unittest.TestCase):
    def test_el_nucleo_no_tiene_cambios_locales(self):
        registro = json.loads((EQUIPO / "NUCLEO.json").read_text(encoding="utf-8"))
        for nombre, esperada in registro["ficheros"].items():
            datos = (EQUIPO / nombre).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(
                hashlib.sha256(datos).hexdigest(),
                esperada,
                f"{nombre} difiere de equipo-agentes {registro['version']}: arréglalo en la base e instálalo",
            )

    def test_el_proyecto_tiene_su_configuracion(self):
        config = json.loads((EQUIPO / "equipo.json").read_text(encoding="utf-8"))
        self.assertTrue(config.get("nombre") and config.get("carpeta"))
        json.loads((EQUIPO / "zonas.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
