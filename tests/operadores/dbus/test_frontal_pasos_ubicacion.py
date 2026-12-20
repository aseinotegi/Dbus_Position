"""#425: los pasos para dar el permiso de ubicación, según dónde corre la app. Safari de iOS no tiene candado en la barra de direcciones:
su menú «aA › Ajustes del sitio web»; si la ubicación está apagada para todo Safari, los ajustes de iOS. Chrome y Firefox de iOS, en los
ajustes de iOS como apps; Chrome de Android, su menú «⋮»; el resto (el ordenador), el icono junto a la dirección. En ningún navegador se
nombra el candado. En castellano, euskera e inglés; lo puro, en Node."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

UA = {
    'iphone_safari': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1',
    'ipad_como_mac': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15',
    'iphone_chrome': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1',
    'iphone_firefox': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/133.0 Mobile/15E148 Safari/605.1.15',
    'android_chrome': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'android_samsung': 'Mozilla/5.0 (Linux; Android 14; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36',
    'mac_safari': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15',
    'mac_chrome': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'windows_chrome': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
}
# El iPad con iPadOS se presenta como un Mac, pero con pantalla táctil
TOQUES = {'ipad_como_mac': 5}

HARNES = r"""
const fs = await import('node:fs'), vm = await import('node:vm');
const dir = process.argv[2], ua = JSON.parse(process.argv[3]), toques = JSON.parse(process.argv[4]);
const ctx = { localStorage: { getItem: () => null, setItem() {} }, navigator: { languages: ['es'] }, document: { documentElement: { dataset: {}, classList: { add() {} } } },
  dispatchEvent() {}, CustomEvent: class {} };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('')
  + '\nglobalThis.__i = { t: (k, p) => t(k, p), cambiarIdioma, idioma: () => idioma };', ctx);
globalThis.t = (k, p) => ctx.__i.t(k, p);
const m = await import(dir + '/pasosubicacion.js');
const r = { tipo: {}, pasos: {} };
for (const [n, u] of Object.entries(ua)) r.tipo[n] = m.navegadorWeb(u, toques[n] || 0);
for (const l of ['es', 'eu', 'en']) {
  ctx.__i.cambiarIdioma(l);
  r.pasos[l] = { app_android: m.pasosAjustes('android'), app_ios: m.pasosAjustes('ios'), sin_navegador: m.pasosAjustes('web') };
  for (const n of Object.keys(ua)) r.pasos[l][n] = m.pasosAjustes('web', r.tipo[n]);
}
console.log(JSON.stringify(r));
"""


class TestPasosUbicacion425(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestPasosUbicacion425._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar pasosubicacion.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h425.mjs'
                guion.write_text(HARNES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL), json.dumps(UA), json.dumps(TOQUES)], capture_output=True, text=True,
                                   timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestPasosUbicacion425._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestPasosUbicacion425._salida

    def test_en_safari_de_ios_los_pasos_son_los_de_su_menu_aa_y_no_el_candado(self):
        for ua in ('iphone_safari', 'ipad_como_mac'):
            self.assertEqual(self.s['tipo'][ua], {'tipo': 'ios-safari'}, ua)
        es = self.s['pasos']['es']['iphone_safari']
        self.assertTrue(es.startswith('aA › Ajustes del sitio web › Ubicación › Permitir'), es)
        # Revisor de #442: en iOS 26, con las pestañas por defecto, aA no se ve: se abre desde ⋯ (lo mismo que dice #417 para Compartir)
        self.assertIn('si no ves aA, abre antes el menú ⋯', es)
        self.assertIn('aA ikusten ez baduzu, ireki lehenik ⋯ menua', self.s['pasos']['eu']['iphone_safari'])
        self.assertIn('open the ⋯ menu first', self.s['pasos']['en']['iphone_safari'])
        self.assertIn('Ajustes › Privacidad y seguridad › Localización › Sitios web de Safari', es, 'con la ubicación apagada para todo Safari')
        self.assertTrue(self.s['pasos']['eu']['iphone_safari'].startswith('aA › Webgunearen ezarpenak › Kokapena › Baimendu'))
        self.assertTrue(self.s['pasos']['en']['iphone_safari'].startswith('aA › Website Settings › Location › Allow'))
        self.assertIn('Safari Websites', self.s['pasos']['en']['iphone_safari'])
        self.assertEqual(self.s['pasos']['es']['ipad_como_mac'], es, 'el iPad que se presenta como un Mac es Safari de iOS')

    def test_en_ningun_navegador_ni_idioma_se_nombra_el_candado(self):
        for lengua, pasos in self.s['pasos'].items():
            for donde, texto in pasos.items():
                self.assertNotRegex(texto.lower(), r'candado|padlock|lock icon|giltzarrapo', f'{lengua}, {donde}: «{texto}»')

    def test_cada_navegador_tiene_sus_pasos_y_las_apps_los_suyos(self):
        tipo, es, eu, en = self.s['tipo'], self.s['pasos']['es'], self.s['pasos']['eu'], self.s['pasos']['en']
        self.assertEqual(tipo['iphone_chrome'], {'tipo': 'ios-app', 'app': 'Chrome'})
        self.assertEqual(tipo['iphone_firefox'], {'tipo': 'ios-app', 'app': 'Firefox'})
        self.assertEqual(es['iphone_chrome'], 'Ajustes › Privacidad y seguridad › Localización › Chrome')
        self.assertEqual(eu['iphone_firefox'], 'Ezarpenak › Pribatutasuna eta segurtasuna › Kokapen-zerbitzuak › Firefox')
        self.assertEqual(tipo['android_chrome'], {'tipo': 'android-chrome'})
        # Revisor de #442: el camino acaba en el sitio, dentro de «Bloqueados», y Permitir
        self.assertEqual(es['android_chrome'], '⋮ › Configuración › Configuración de sitios › Ubicación › Bloqueados › este sitio › Permitir')
        self.assertEqual(en['android_chrome'], '⋮ › Settings › Site settings › Location › Blocked › this site › Allow')
        self.assertEqual(eu['android_chrome'], '⋮ › Ezarpenak › Webguneen ezarpenak › Kokapena › Blokeatuta › webgune hau › Baimendu')
        # Safari de Mac no tiene icono junto a la dirección (revisor de #442); Chrome de Mac sí
        self.assertEqual(tipo['mac_safari'], {'tipo': 'mac-safari'})
        self.assertEqual(es['mac_safari'], 'Safari › Ajustes › Sitios web › Ubicación › Permitir')
        self.assertEqual(eu['mac_safari'], 'Safari › Ezarpenak › Webguneak › Kokapena › Baimendu')
        self.assertEqual(en['mac_safari'], 'Safari › Settings › Websites › Location › Allow')
        self.assertEqual(tipo['mac_chrome'], {'tipo': 'otro'})
        for ua in ('android_samsung', 'mac_chrome', 'windows_chrome'):
            self.assertEqual(tipo[ua], {'tipo': 'otro'}, ua)
            self.assertEqual(es[ua], 'Icono a la izquierda de la dirección › Ubicación › Permitir', ua)
        self.assertEqual(eu['windows_chrome'], 'Helbidearen ezkerreko ikonoa › Kokapena › Baimendu')
        self.assertEqual(es['sin_navegador'], es['windows_chrome'], 'sin saber el navegador, el icono junto a la dirección')
        # Las apps (Capacitor), sus ajustes de siempre
        self.assertEqual(es['app_android'], 'Ajustes › Aplicaciones › Garaiz › Permisos › Ubicación')
        self.assertEqual(es['app_ios'], 'Ajustes › Privacidad y seguridad › Localización › Garaiz')


if __name__ == '__main__':
    unittest.main()
