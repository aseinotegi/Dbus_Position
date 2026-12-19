"""#444 (orden de la dirección, punto 3): Información, a lo que le sirve a quien usa la app. Fuera lo que describe cómo se prueba la
accesibilidad (la declaración con axe, 44 px, el probador y la lista de lo que falta) y el bloque de cifras de «Cómo de bien acertamos»
(57,3 %, 82 %, error típico, peor error, tabla). Se quedan la privacidad, el aviso legal, el contacto, las fuentes de los datos y cómo
instalarla. De la precisión, una frase llana con la cifra del evaluador (82 % a 2 min como mucho → «8 de cada 10»); de la
accesibilidad, una línea con a quién escribir. En castellano, euskera e inglés."""

import json
import math
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
FRONTAL = RAIZ / 'operadores' / 'dbus' / 'frontend'
MEDIDA = RAIZ / 'docs' / 'modelos' / 'experimentos' / 'precision-publica.json'

QUEDA = {
    'es': ('<h2>Privacidad</h2>', '<h2>Aviso legal y contacto</h2>', '<h2>Cómo instalarla</h2>', 'mailto:aseinotegi@gmail.com'),
    'eu': ('<h2>Pribatutasuna</h2>', '<h2>Lege-oharra eta harremana</h2>', '<h2>Nola instalatu</h2>', 'mailto:aseinotegi@gmail.com'),
    'en': ('<h2>Privacy</h2>', '<h2>Legal notice and contact</h2>', '<h2>How to install it</h2>', 'mailto:aseinotegi@gmail.com'),
}
PRECISION = {
    'es': '<b>8 de cada 10</b> veces acertamos cuándo llega un autobús de Dbus, con 2 minutos de diferencia como mucho.',
    'eu': '<b>10etik 8</b> aldiz asmatzen dugu Dbuseko autobus bat noiz iristen den, gehienez 2 minutuko aldearekin.',
    'en': '<b>8 out of 10</b> times we predict when a Dbus bus will arrive to within 2 minutes.',
}
ACCESIBILIDAD = {'es': 'Accesibilidad', 'eu': 'Irisgarritasuna', 'en': 'Accessibility'}
# Lo que describía pruebas y método, o las cifras que no se entendían
FUERA = re.compile(r'WCAG|axe|44 ?× ?44|44 px|agente de IA|IA agente|AI agent|Chromium|VoiceOver|TalkBack|certificaci|ziurtagiri|certification|'
                   r'57,3|57\.3|82 ?%|% ?82|Error típico|Ohiko errorea|Typical error|10 % peor|worst 10', re.I)


class TestInformacionUtil444(unittest.TestCase):
    """Una prueba por lengua y por cosa, para que el fallo diga en cuál."""

    def setUp(self):
        self.info = (FRONTAL / 'index.html').read_text(encoding='utf-8').split('id="vista-info"')[1].split('</section>')[0]

    def bloque(self, idioma):
        return self.info.split(f'<div lang="{idioma}">')[1].split('</div>')[0]

    def comprobar_sin_metodo_ni_cifras(self, idioma):
        texto = re.sub(r'<[^>]+>', ' ', self.bloque(idioma))
        self.assertIsNone(FUERA.search(texto), f'{idioma}: queda «{(FUERA.search(texto) or [""])[0]}»')

    def comprobar_queda_lo_que_sirve(self, idioma):
        div = self.bloque(idioma)
        for cosa in QUEDA[idioma]:
            self.assertIn(cosa, div, f'{idioma}: se queda {cosa}')

    def comprobar_precision_y_accesibilidad_en_una_linea(self, idioma):
        div = self.bloque(idioma)
        self.assertEqual(div.count(PRECISION[idioma]), 1, f'{idioma}: la precisión, en una frase llana')
        acc = div.split(f'<h2>{ACCESIBILIDAD[idioma]}</h2>')[1].split('<h2>')[0]
        self.assertEqual(acc.count('<p>'), 1, f'{idioma}: de accesibilidad, una línea')
        self.assertIn('mailto:aseinotegi@gmail.com', acc, f'{idioma}: con a quién escribir')

    def test_fuera_los_bloques_de_cifras_y_de_limites_y_se_quedan_las_fuentes(self):
        self.assertNotIn('info-precision', self.info, 'fuera el bloque de cifras de «Cómo de bien acertamos»')
        self.assertNotIn('info-limites', self.info, 'fuera la lista de lo que falta de accesibilidad')
        self.assertIn('id="info-datos"', self.info, 'las fuentes de los datos se quedan')
        self.assertGreaterEqual(self.info.split('class="info-fuentes"')[1].split('</ul>')[0].count('<li>'), 6)

    def test_privacidad_dice_dispositivo_y_no_movil(self):
        for frase in ('se guardan solo en tu dispositivo.', 'zure gailuan bakarrik gordetzen dira', 'are stored only on your device.'):
            self.assertIn(frase, self.info, 'decisión del director (#446): «tu dispositivo», no «tu móvil»')
        self.assertIsNone(re.search(r'tu móvil|zure mugikorrean|your phone', self.info))

    def test_sin_estilos_de_lo_quitado(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'\.precision-|#info-precision|\.info-precision|\.info-limites', css), 'sin reglas que ya no pintan nada')

    def test_el_humo_sigue_midiendo_que_informacion_no_se_sale(self):
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('fallos += comprobar_info_ancho(nav, base, cache, a.lengua, a.capturas)', humo,
                      'sin la tabla, la vista sigue sin poder moverse de lado (#316, probador de #404)')


for _l in ('es', 'eu', 'en'):
    for _q in ('sin_metodo_ni_cifras', 'queda_lo_que_sirve', 'precision_y_accesibilidad_en_una_linea'):
        setattr(TestInformacionUtil444, f'test_{_l}_{_q}', (lambda l, q: lambda self: getattr(self, f'comprobar_{q}')(l))(_l, _q))


class TestInformacionSinCifra444(unittest.TestCase):
    def test_ya_no_se_sirve_la_copia_de_la_cifra(self):
        self.assertFalse((FRONTAL / 'precision-publica.json').exists(), 'la copia del frontal ya no hace falta')

    def test_informacion_js_ya_no_la_pide(self):
        js = (FRONTAL / 'informacion.js').read_text(encoding='utf-8')
        self.assertNotIn('precision', js.lower(), 'ni se pide ni se pinta')


if __name__ == '__main__':
    unittest.main()


class TestPrecisionMedida444(unittest.TestCase):
    """La frase de precisión está escrita a mano en index.html, pero la ata la medición del evaluador (#404): si publica otra
    cifra, falla esta prueba y no se queda en la app una frase que ya no está medida. «N de cada 10» redondea hacia abajo
    dentro_2min_pc, y los minutos son los de ese campo («como mucho», que es lo que mide: ni antes ni después de ese margen)."""

    FORMAS = {'es': ('<b>{n} de cada 10</b> veces', '{m} minutos de diferencia como mucho'),
              'eu': ('<b>10etik {n}</b> aldiz', 'gehienez {m} minutuko aldearekin'),
              'en': ('<b>{n} out of 10</b> times', 'to within {m} minutes')}

    def test_la_frase_de_cada_lengua_dice_la_cifra_medida(self):
        medida = json.loads(MEDIDA.read_text(encoding='utf-8'))
        cifra = next(c for c in medida['cifras'] if c['id'] == 'dentro_2min_pc')
        self.assertEqual(cifra['unidad'], '%')
        self.assertIn('como mucho 2 minutos', cifra['definicion']['es'], 'lo que mide: «como mucho», no «menos de»')
        minutos = int(re.fullmatch(r'dentro_(\d+)min_pc', cifra['id']).group(1))
        n = math.floor(cifra['valor'] / 10)
        self.assertTrue(1 <= n <= 10, cifra['valor'])
        info = (FRONTAL / 'index.html').read_text(encoding='utf-8').split('id="vista-info"')[1].split('</section>')[0]
        for idioma, (cuantos, margen) in self.FORMAS.items():
            frase = PRECISION[idioma]
            self.assertIn(frase, info, f'{idioma}: la frase está en Información')
            self.assertIn(cuantos.format(n=n), frase, f'{idioma}: {cifra["valor"]} % son {n} de cada 10')
            self.assertIn(margen.format(m=minutos), frase, f'{idioma}: el margen medido es de {minutos} minutos como mucho')


class TestHumoAccesibilidad(unittest.TestCase):
    """El humo comprueba la accesibilidad en cada pasada: axe con las reglas WCAG 2.1 A y AA, el tamaño táctil de 44×44, también
    a 1280 px, en las tres lenguas, y que el foco no quede tapado. Antes lo exigía la declaración de Información (#315); al irse
    la declaración (#444) el control se queda: si alguien quita algo de esto del humo, falla aquí."""

    def test_el_humo_sigue_pasando_axe_44_px_1280_y_foco_tapado(self):
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn("values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']", humo)
        self.assertIn('(mínimo 44×44)', humo)
        self.assertRegex(humo, r"for idioma in|--lengua', default='es', choices=\['es', 'eu', 'en'\]")
        self.assertRegex(humo, r'for ancho in \(a\.ancho, 1280\):\s+# #139')
        self.assertIn('fallos += comprobar_foco_tapado(nav, base, cache, a.lengua, a.ancho', humo)


class TestInformacionTrenesYPrecision444(unittest.TestCase):
    """Probador de #449: sin la pastilla «Posición estimada» (#448), el «≈» de los trenes no se explicaba en ningún sitio, y la
    frase de precisión quedaba suelta tras los avisos. «Cómo leer los datos» explica el ≈, y la precisión va en su apartado."""

    LEER = {'es': 'Cómo leer los datos', 'eu': 'Nola irakurri datuak', 'en': 'How to read the data'}
    PRECISION = {'es': 'Cuánto acertamos', 'eu': 'Zenbat asmatzen dugu', 'en': 'How accurate we are'}
    GPS = {'es': 'no da su posición por GPS', 'eu': 'ez du bere kokapena GPS bidez ematen', 'en': 'does not send its position by GPS'}

    def setUp(self):
        self.info = (FRONTAL / 'index.html').read_text(encoding='utf-8').split('id="vista-info"')[1].split('</section>')[0]

    def seccion(self, idioma, titulo):
        div = self.info.split(f'<div lang="{idioma}">')[1].split('</div>')[0]
        self.assertIn(f'<h2>{titulo}</h2>', div, f'{idioma}: falta el apartado «{titulo}»')
        return div.split(f'<h2>{titulo}</h2>')[1].split('<h2>')[0]

    def test_como_leer_los_datos_explica_el_aproximado_de_los_trenes(self):
        for idioma in ('es', 'eu', 'en'):
            leer = self.seccion(idioma, self.LEER[idioma])
            self.assertIn('<b>≈</b>', leer, f'{idioma}: el ≈ de los trenes, explicado')
            self.assertIn(self.GPS[idioma], leer, f'{idioma}: que no es una posición GPS')
        trenes = (FRONTAL / 'trenes.js').read_text(encoding='utf-8')
        self.assertIn("""gps ? '' : '<i class="aprox" aria-hidden="true">≈</i>'""", trenes, 'el mapa sigue pintando el ≈ que se explica')

    COMO = {'es': ('GPS', 'modelo', 'aprendido'), 'eu': ('GPS', 'eredu', 'ikasitako'), 'en': ('GPS', 'model', 'trained')}

    def test_la_precision_va_en_su_propio_apartado(self):
        # Dato del director (19/12, #444): bloque propio y arriba, con título; la cifra grande y, en una línea, GPS y modelo aprendido
        for idioma in ('es', 'eu', 'en'):
            div = self.info.split(f'<div lang="{idioma}">')[1]
            self.assertTrue(div.lstrip().startswith(f'<h2>{self.PRECISION[idioma]}</h2>'), f'{idioma}: la precisión, el primer apartado')
            propia = self.seccion(idioma, self.PRECISION[idioma])
            partes = re.findall(r'<p class="([^"]+)">(.*?)</p>', propia)
            self.assertEqual([c for c, _ in partes], ['info-cifra', 'info-como'], f'{idioma}: la cifra y cómo se calcula, nada más')
            self.assertEqual(partes[0][1], PRECISION[idioma], f'{idioma}: la cifra grande, la medida')
            for palabra in self.COMO[idioma]:
                self.assertIn(palabra, partes[1][1], f'{idioma}: dice {palabra}')
            self.assertNotIn(PRECISION[idioma], self.seccion(idioma, self.LEER[idioma]), f'{idioma}: ya no suelta tras los avisos')
