"""#461: con texto grande, después de abrir «Acerca de los datos» en Cerca, el contenedor `.app` quedaba desplazado: la cabecera
salía de la pantalla y bajo la barra de pestañas quedaban 190–340 px vacíos, y no volvía. `.app` tenía `overflow: hidden`, que
corta lo que sobresale pero deja que un foco o un `scrollIntoView` lo desplacen. Con `overflow: clip` no se puede desplazar.
El humo lo comprueba en cada pestaña forzando el desplazamiento (`comprobar_app_quieta`)."""

import re
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'


class TestAppQuieta461(unittest.TestCase):
    def test_app_corta_con_clip_y_no_se_puede_desplazar(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        regla = re.search(r'^\.app \{([^}]*)\}', css, re.M).group(1)
        self.assertRegex(regla, r'overflow: hidden; overflow: clip;', '`clip` (y `hidden` antes, para navegadores sin `clip`)')
        for otra in re.findall(r'\.app \{([^}]*)\}', css):
            self.assertNotRegex(otra, r'overflow(-y)?: (auto|scroll)', 'ninguna regla deja que .app se desplace')

    def test_el_humo_intenta_desplazar_app_en_cada_pestana(self):
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn("app.append(alto); app.scrollTop = 400; const tras = app.scrollTop;", humo, 'con algo que sobresale siempre: no depende del momento')
        self.assertIn("fallos += comprobar_app_quieta(pag, f'{vista}, {a.lengua}, {a.ancho} px", humo)

    def test_solo_comprueba_la_disposicion_del_movil(self):
        # Revisor de #463: la barra de pestañas y la cabecera que mide son las de menos de 900 px
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        cuerpo = humo[humo.index('def comprobar_app_quieta'):humo.index('m = pag.evaluate(JS_APP_QUIETA)')]
        self.assertIn("if pag.viewport_size['width'] >= 900:", cuerpo)


if __name__ == '__main__':
    unittest.main()
