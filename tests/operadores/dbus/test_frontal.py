"""Comprobaciones del frontal del mapa que no necesitan navegador."""

import os
import json
import math
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FRONTAL = Path(__file__).resolve().parents[3] / 'operadores' / 'dbus' / 'frontend'

# Catálogo de textos: el motor (i18n.js) y sus diccionarios por lengua, que index.html carga antes que él
CATALOGO_I18N = ('i18n-eu.js', 'i18n-en.js', 'i18n.js')


def texto_i18n():
    """Los tres ficheros del catálogo, juntos: las pruebas de claves y traducciones valen para todos."""
    return ''.join((FRONTAL / f).read_text(encoding='utf-8') for f in CATALOGO_I18N)


MODULOS_R1 = ('vias.js', 'paradas.js', 'trenes.js', 'cerca.js', 'salidas.js', 'seguimiento.js', 'lineasmapa.js', 'favoritas.js', 'horarios.js', 'lineas.js', 'bici.js', 'operadores.js', 'bienvenida.js', 'hoja.js', 'trazados.js', 'buhos.js', 'tusparadas.js', 'pilas.js', 'seguir.js', 'favoritos.js')   # R1 (#117): paradas, trenes y Cerca fuera de app.js


def frontend_js():
    """app.js y los módulos que cuelgan de él, juntos (menos el catálogo de i18n y planifica.js, que tienen sus propias pruebas)."""
    return '\n'.join(f.read_text(encoding='utf-8') for f in sorted(FRONTAL.glob('*.js')) if f.name not in ('planifica.js',) + CATALOGO_I18N)


class TestEstilo(unittest.TestCase):
    def setUp(self):
        self.css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)

    def test_llaves_equilibradas_y_sin_declaraciones_huerfanas(self):
        # Regresión 5/12/2026: al retirar un bloque quedaron un selector sin cuerpo y declaraciones sueltas; el
        # navegador descartaba la regla que oculta el panel de tus líneas en Cerca y tapaba «Usar mi ubicación»
        profundidad = 0
        for n, linea in enumerate(self.css.splitlines(), 1):
            for c in linea:
                profundidad += (c == '{') - (c == '}')
                self.assertGreaterEqual(profundidad, 0, f'cierre de más en la línea {n}')
        self.assertEqual(profundidad, 0)
        self.assertNotRegex(self.css, r',\s*\n\s*\n', 'lista de selectores sin cuerpo')

    def test_en_una_pila_cada_cara_tiene_su_orden_de_apilado_explicito(self):
        # #190: las caras llevan `transform` y sin z-index la de detrás se pintaba encima. #195: dos caras, delante z 1 y detrás 0;
        # tres o más, en triángulo, z 2/1/0; desplazamientos de 10 px (horizontal) y 8 px (vertical)
        def regla(selector):
            m = re.search(re.escape(selector) + r' \{([^}]*)\}', self.css)
            self.assertIsNotNone(m, selector)
            return m.group(1)
        z = lambda r: int(re.search(r'z-index:\s*(-?\d+)', r).group(1))
        esperado = {'.pila-caja.de2 .c1': ('-10px, 0', 1), '.pila-caja.de2 .c2': ('10px, 0', 0),
                    '.pila-caja.de3 .c1': ('-10px, 8px', 2), '.pila-caja.de3 .c2': ('10px, 8px', 1), '.pila-caja.de3 .c3': ('0, -8px', 0)}
        for sel, (desplazo, capa) in esperado.items():
            r = regla(sel)
            self.assertIn(f'translate({desplazo})', r, sel)
            self.assertEqual(z(r), capa, sel)

    def test_ninguna_regla_de_la_pila_pinta_color_propio(self):
        # #195 (12/12/2026): la cara de detrás de Lurraldebus salía en verde liso; la parada de verdad es blanca con aro verde. La pila
        # no declara color: cada cara hereda el estilo de su operador (`.g-lurraldebus .ip`, …)
        for m in re.finditer(r'([^{}]*)\{([^}]*)\}', self.css):
            sel, cuerpo = m.group(1), m.group(2)
            if re.search(r'\.pila(?![-\w])|\.atras\b', sel):
                self.assertNotRegex(cuerpo, r'background|border-color|fill', f'color propio en la pila: {sel.strip()}')
                self.assertNotRegex(cuerpo, r'(?<![-\w])border:', f'borde propio en la pila: {sel.strip()}')

    def test_el_panel_de_tus_lineas_no_tapa_lineas_ni_cerca(self):
        self.assertRegex(self.css, r'body\[data-vista="lineas"\] \.favoritas-mapa, body\[data-vista="favoritos"\] \.favoritas-mapa, body\[data-vista="cerca"\] \.favoritas-mapa\s*\{\s*display: none')

    def test_en_mapa_no_hay_hoja_de_vehiculos_salvo_en_diagnostico(self):
        # 7/12/2026: el recuento «107 autobuses · 11 con posición antigua» es un dato interno; el mapa, a pantalla completa
        self.assertRegex(self.css, r'body\[data-vista="mapa"\]:not\(\.diag\) \.hoja-buses\s*\{\s*display: none')
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertIn("document.body.dataset.vista = 'mapa';", js.split('function ')[0], 'la vista inicial debe ser Mapa')


class TestPagina(unittest.TestCase):
    def test_sin_boton_usar_mi_ubicacion(self):
        # 7/12/2026: la ubicación se pide al empezar; Cerca sin ella solo muestra una nota, sin botón que ocupe pantalla
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('usar-ubicacion', html + js)
        self.assertNotIn("abrirVista('cerca'); pedirUbicacion", js, '⌖ solo centra el mapa, no abre Cerca')

    def test_transportes_en_la_cabecera_y_sin_boton_de_toda_la_zona(self):
        # 7/12/2026: el icono de capas no se entendía como «qué transportes ver»; va en la cabecera con lo elegido
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        cabecera = html.split('<header class="cabecera">')[1].split('</header>')[0]
        self.assertIn('id="btn-operadores"', cabecera)
        self.assertNotIn('btn-norte', html)

    def test_el_bus_se_dibuja_estimado_por_defecto(self):
        # 7/12/2026: en su último GPS el bus va ~2 min tarde (error mediano 622 m); estimado, 135 m. Solo quien lo
        # desactiva a mano («no» guardado) lo ve en el GPS
        self.assertTrue((FRONTAL / 'estado.js').exists(), 'el estado inicial está en estado.js')
        js = (FRONTAL / 'estado.js').read_text(encoding='utf-8')
        self.assertIn("verEstimacion: almacen.getItem('mapa-buses.estimacion') !== 'no'", js)

    def test_no_se_puede_quitar_el_ultimo_transporte(self):
        # Ronda 6 del tester: quitar el único transporte dejaba el mapa vacío con «Ninguno»
        self.assertTrue((FRONTAL / 'operadores.js').exists(), 'operadores.js existe (R1: módulo propio)')
        js = (FRONTAL / 'operadores.js').read_text(encoding='utf-8')
        self.assertIn("actuales.size === 1) return avisoBreve(", js)
        self.assertIn('if (!Array.isArray(v) || !v.length) return null;', js, 'una lista vacía guardada vale por todos')

    def test_el_mapa_no_sale_de_lo_que_cubre_el_fondo(self):
        # 7/12/2026: al alejarse o arrastrar fuera de Gipuzkoa el fondo quedaba en blanco y parecía que no cargaba
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        fondo = (FRONTAL.parents[2] / 'plataforma' / 'despliegue' / 'fondo' / 'fondo.sh').read_text(encoding='utf-8')
        oeste, sur, este, norte = re.search(r'FONDO_ZONA:-(-?[\d.]+),(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)', fondo).groups()
        self.assertIn(f'L.latLngBounds([{sur}, {oeste}], [{norte}, {este}])', js, 'el recuadro del mapa y el del fondo')
        self.assertIn('mapa.setMaxBounds(GIPUZKOA)', js)
        self.assertIn('mapa.options.maxBoundsViscosity = 1', js)
        self.assertIn('getBoundsZoom(GIPUZKOA, true)', js)

    def test_bici_es_un_transporte_sin_lineas_y_enlaza_la_app_oficial(self):
        # 7/12/2026: «Bici» (dBizi y bidegorris) va en el selector, pero no en Líneas (no tiene)
        js = frontend_js()
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        self.assertIn("bici: { nombre: 'Bici'", js)
        self.assertIn("const GRUPOS_LINEAS = Object.keys(GRUPOS).filter((g) => g !== 'bici');", js)
        for enlace in ('apps.apple.com/es/app/pbsc/id557237724', 'play.google.com/store/apps/details?id=pbsc.bikes'):
            self.assertIn(enlace, js)          # las de dbizi.eus (la app de PBSC), no una no oficial
        servidor = (FRONTAL.parent / 'backend' / 'mapa' / 'servidor.py').read_text(encoding='utf-8')
        self.assertIn("'/api/plan/bici', '/api/plan/bidegorris'", servidor)

    def test_al_volver_a_la_pestana_los_buses_no_arrastran_el_atraso(self):
        # Vídeo del usuario (7/12/2026): al volver a la pestaña los buses corrían y giraban durante segundos
        self.assertTrue((FRONTAL / 'movimiento.js').exists(), 'el movimiento de los buses está en movimiento.js')
        js = (FRONTAL / 'movimiento.js').read_text(encoding='utf-8')
        self.assertIn("document.addEventListener('visibilitychange'", js)
        self.assertIn('if (ahora - ultimoFotograma > PAUSA_LARGA_MS) colocarYa();', js)
        self.assertIn('.sin-transicion .bus2 .cuerpo { transition: none !important; }',
                      (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))

    def test_una_correccion_grande_no_se_dibuja_como_un_salto(self):
        # Usuario (9/12/2026): al llegar el GPS el bus avanzaba cientos de metros en un par de segundos
        self.assertTrue((FRONTAL / 'movimiento.js').exists(), 'el movimiento de los buses está en movimiento.js')
        js = (FRONTAL / 'movimiento.js').read_text(encoding='utf-8')
        cte = {n: float(re.search(rf'const {n} = ([\d.]+);', js).group(1))
               for n in ('PERSECUCION_S', 'VEL_MIN_MS', 'VEL_MAX_MS')}
        self.assertIn('return Math.min(falta, Math.max(falta * k, VEL_MIN_MS * dt), VEL_MAX_MS * dt);', js)
        self.assertLessEqual(cte['VEL_MAX_MS'], 25, 'no más rápido que un bus a ~90 km/h')
        self.assertGreater(cte['VEL_MAX_MS'], 15, 'un bus real a 50 km/h no se queda atrás')
        # 300 m de corrección a 60 fotogramas por segundo: debe repartirse en más de 10 s
        dt, m, t = 1 / 60, 0.0, 0.0
        k = 1 - 2.718281828 ** (-dt / cte['PERSECUCION_S'])
        while 300 - m > 0.3:
            falta = 300 - m
            m += min(falta, max(falta * k, cte['VEL_MIN_MS'] * dt), cte['VEL_MAX_MS'] * dt)
            t += dt
        self.assertGreater(t, 10)

    def test_dbizi_en_el_ordenador_ofrece_las_dos_tiendas(self):
        # El usuario (7/12/2026): «no me lleva a PBSC». Sin móvil reconocido el enlace iba a dbizi.eus
        self.assertTrue((FRONTAL / 'bici.js').exists(), 'bici.js existe (R1: módulo propio)')
        js = (FRONTAL / 'bici.js').read_text(encoding='utf-8')
        self.assertNotIn("'https://www.dbizi.eus/es/bienvenido'", js)
        self.assertIn("plataforma === 'MacIntel' && toques > 1", js, 'el iPad, como iOS')
        self.assertIn('href="${TIENDAS_DBIZI.ios}"', js)
        self.assertIn('href="${TIENDAS_DBIZI.android}"', js)

    def test_estacion_de_bici_eléctricas_mecánicas_y_anclajes_de_un_vistazo(self):
        # Usuario (7/12/2026): ver de un vistazo cuántas eléctricas (verde), cuántas mecánicas (azul) y si hay sitio
        # para dejar la bici (anclajes libres); la barra reparte la estación entera
        self.assertTrue((FRONTAL / 'bici.js').exists(), 'bici.js existe (R1: módulo propio)')
        js = (FRONTAL / 'bici.js').read_text(encoding='utf-8')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        for seg in ('<span class="seg e', '<span class="seg m', '<span class="seg h'):
            self.assertIn(seg, js)
        self.assertIn("const total = Math.max(1, elec + mec + huecos);", js)
        self.assertIn('var(--bici-elec) 0 var(--pe), var(--bici-mec) var(--pe) var(--pm), var(--bici-hueco) var(--pm) 100%', css)

    def test_vehiculos_con_su_imagen(self):
        # Usuario (9/12/2026): autobús de Dbus, tren de Renfe y de Euskotren vistos desde arriba en vez de recuadros
        self.assertTrue((FRONTAL / 'buses.js').exists(), 'el dibujo de los autobuses está en buses.js')
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        buses = (FRONTAL / 'buses.js').read_text(encoding='utf-8')
        for grupo, fichero in (('dbus', 'bus'), ('renfe', 'renfe'), ('euskotren', 'euskotren')):
            self.assertIn(f"{grupo}: 'vehiculos/{fichero}.webp'", buses)
            datos = (FRONTAL / 'vehiculos' / f'{fichero}.webp').read_bytes()
            self.assertEqual((datos[:4], datos[8:12]), (b'RIFF', b'WEBP'))
            self.assertLess(len(datos), 10_000, 'ligera: se dibuja decenas de veces')
        self.assertTrue((FRONTAL / 'trenes.js').exists(), 'el dibujo de los trenes está en trenes.js')
        trenes = (FRONTAL / 'trenes.js').read_text(encoding='utf-8')
        self.assertNotIn('SVG_BUS', js + buses)
        # Usuario (9/12/2026): con el mapa alejado los autobuses salían enormes (54 px fijos ≈ 94 m a zoom 16). El
        # largo crece con el zoom y el autobús no es tan largo como un tren
        self.assertTrue((FRONTAL / 'util.js').exists(), 'las funciones puras están en util.js')
        util = (FRONTAL / 'util.js').read_text(encoding='utf-8')
        tabla = re.search(r'const LARGO_VEHICULO = \{ bus: (\[.*?\]\]), tren: (\[.*?\]\]) \};', util)
        bus, tren = (json.loads(tabla.group(i)) for i in (1, 2))
        for serie in (bus, tren):
            self.assertEqual([z for z, _ in serie], sorted(z for z, _ in serie))
            self.assertEqual([l for _, l in serie], sorted(l for _, l in serie), 'más zoom, más grande')
        self.assertLessEqual(dict(bus)[16], 30)
        self.assertTrue(all(b < t for (_, b), (_, t) in zip(bus, tren)))
        self.assertIn('height: var(--largo-bus', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))
        # Producción (python slim, sin /etc/mime.types) las servía como application/octet-stream: el tipo va fijado
        from operadores.dbus.backend.mapa.servidor import crear_manejador
        manejador = crear_manejador(None)
        self.assertEqual(manejador.extensions_map['.webp'], 'image/webp')
        self.assertEqual(manejador.guess_type(manejador.__new__(manejador), 'vehiculos/bus.webp'), 'image/webp')
        self.assertIn("<div class=\"cuerpo\" style=\"transform:rotate(${rumbo}deg)\">${imgVehiculo('dbus')}</div>", buses)
        self.assertIn('${imgVehiculo(t.grupo)}', trenes)
        self.assertIn('const rumbo = IMG_VEHICULO[t.grupo] ? rumboTren(tramo ? { hacia_siguiente: tramo } : t) : null;', trenes)

    def test_informacion_ensena_la_version_del_changelog(self):
        # Usuario (9/12/2026): comprobar en Información si la versión desplegada es la última
        import tempfile
        from operadores.dbus.backend.mapa.servidor import CHANGELOG, pagina_con_versiones, version_publicada
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        info = html.split('id="vista-info"')[1].split('</section>')[0]
        self.assertIn('<p class="info-version">', info)
        self.assertIn('{{VERSION}}', info)
        primera = re.search(r'^## \[([\d.]+)\]', CHANGELOG.read_text(encoding='utf-8'), re.M).group(1)
        self.assertEqual(version_publicada(), primera)
        pagina = pagina_con_versiones(FRONTAL).decode('utf-8')
        self.assertNotIn('{{VERSION}}', pagina)
        self.assertIn(f'<span lang="en">Version</span> {primera}</p>', pagina)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(version_publicada(Path(d) / 'no-existe.md'), 'desarrollo')
        self.assertIn('COPY CHANGELOG.md ./', (FRONTAL.parents[2] / 'Dockerfile').read_text(encoding='utf-8'))

    def test_los_buses_no_giran_al_moverse(self):
        # Usuario (7/12/2026): al moverse por tandas muchos buses giraban sin parar. La burbuja (markercluster) los
        # quitaba y ponía en cada fotograma y el icono renacía con el rumbo viejo; la transición lo hacía girar
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        # v0.51.0: de cerca, en una capa sin agrupar (moverlos sin avisar a la burbuja la descuadraba)
        self.assertIn('const grupoBuses = () => (busesSueltos() ? capaBusesSueltos : clusterBuses);', js)
        self.assertTrue((FRONTAL / 'buses.js').exists() and (FRONTAL / 'movimiento.js').exists())
        self.assertIn('grupoBuses().addLayer(marker);', (FRONTAL / 'buses.js').read_text(encoding='utf-8'))
        mov = (FRONTAL / 'movimiento.js').read_text(encoding='utf-8')
        self.assertIn('if (!sueltos && a.plan && a.enBurbuja === a.plan.t0) return false;', mov)   # en la burbuja: una vez por respuesta
        self.assertIn('avanzar(m.anim, ahora, dt, estado.busesSueltos)', mov)
        self.assertNotIn('transition: transform .4s', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))

    def test_sin_textos_de_relleno(self):
        # Usuario (7/12/2026): interfaz minimalista, solo los textos imprescindibles
        texto = (FRONTAL / 'app.js').read_text(encoding='utf-8') + (FRONTAL / 'index.html').read_text(encoding='utf-8')
        for relleno in ('En negrita, la hora prevista', 'Elige origen y destino', 'en transporte público, con Google Maps',
                        'Para dejar la bici', 'Toca una línea para verla', 'Puedes cambiarlo cuando quieras',
                        'Directos, sin transbordo', 'Actualizado a las', 'Se alquila con la app'):
            self.assertNotIn(relleno, texto)

    def test_vias_de_tren_una_sola_y_por_la_via_real(self):
        # Usuario (7/12/2026): vías paralelas que se cortaban y rectas por el campo. La red sale de OpenStreetMap
        # fundida por operador y el tramo de cada tren va por la vía (si no hay camino, no se dibuja)
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'trenes y vías están en sus módulos')
        trenes = (FRONTAL / 'trenes.js').read_text(encoding='utf-8')
        vias = (FRONTAL / 'vias.js').read_text(encoding='utf-8')
        self.assertIn("fetch('/api/plan/vias')", trenes)
        self.assertIn('superficie: redDeVias(de(false)), tuneles: redDeVias(de(true))', vias)
        self.assertIn('const { punto, tramo } = estado.trenesEnVia.get(t.viaje) || enVia(estado, t);', trenes)
        self.assertIn('ENGANCHE_M = 120', vias)

    def test_lineas_obedece_al_selector_de_arriba(self):
        # Usuario (7/12/2026): dos selectores (arriba y en Líneas) que no se hablaban. Manda el de arriba: Líneas
        # enseña por secciones los transportes activos (la bici, con sus estaciones) y no tiene pestañas propias
        js = frontend_js()
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        self.assertIn('const gruposEnLineas = () => GRUPOS_LINEAS.filter(verGrupo);', js)
        self.assertNotIn('class="vl-op"', js)
        self.assertIn("if (document.body.dataset.vista === 'lineas' && !vl.detalle) fuera.cargarLineas();", js)
        self.assertNotIn('function htmlDD(', js, '«¿De dónde a dónde?» retirado: duplicaba «¿A dónde vas?»')
        # De Donostia hacia la provincia: Dbus, bici, Euskotren, Lurraldebus, Renfe, urbanos (también en Líneas)
        orden = re.findall(r"^  (\w+): \{ nombre:", js.split('export const GRUPOS = {')[1].split('};')[0], re.M)
        self.assertEqual(orden, ['dbus', 'bici', 'euskotren', 'lurraldebus', 'renfe', 'urbano'])
        self.assertIn("if (g === 'bici') return htmlEstacionesBici('');", js)

    def test_el_menu_de_transportes_se_cierra_tocando_fuera(self):
        # Usuario (7/12/2026): en el móvil había que volver a pulsar el selector para cerrar «Qué ver en el mapa»
        self.assertTrue((FRONTAL / 'operadores.js').exists(), 'operadores.js existe (R1: módulo propio)')
        js = (FRONTAL / 'operadores.js').read_text(encoding='utf-8')
        self.assertIn("if ($('#menu-operadores').hidden || e.target.closest('#menu-operadores, #btn-operadores')) return;", js)
        self.assertIn('}, true);', js.split("e.target.closest('#menu-operadores, #btn-operadores')")[1][:200])

    def test_movil_mapa_limpio_y_numeros_de_cerca_solo_en_cerca(self):
        # Usuario (7/12/2026): los números de Cerca se quedaban en Mapa; créditos que ocupaban una franja; + y −
        # sobran en el móvil (se hace zoom con los dedos)
        self.assertTrue((FRONTAL / 'hoja.js').exists(), 'hoja.js existe (R1: módulo propio)')
        js = (FRONTAL / 'hoja.js').read_text(encoding='utf-8')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn("if (v === 'cerca') estado.capaCerca.addTo(mapa); else estado.capaCerca.remove();", js)
        self.assertEqual(js.count('estado.capaCerca.addTo(mapa)'), 1, 'solo al abrir Cerca')
        self.assertTrue((FRONTAL / 'mapa.js').exists(), 'los créditos compactos están en mapa.js')
        self.assertIn("creditos.classList.add('compacta');", (FRONTAL / 'mapa.js').read_text(encoding='utf-8'))
        self.assertIn('.controles-abajo, body[data-vista="mapa"]:not(.diag) .controles-abajo { display: none !important; }', css)

    def test_boton_de_alquilar_bici_centrado_aunque_se_parta_en_dos_lineas(self):
        # C3 (#145): «Alquilar · App Store» salía pegado a la izquierda al partirse en dos líneas
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        regla = re.search(r'\n\.bici-app \{([^}]*)\}', css).group(1)
        self.assertIn('text-align: center', regla)
        self.assertIn('align-items: center', regla)
        self.assertIn('justify-content: center', regla)
        self.assertIn('align-items: stretch', re.search(r'\.bici-botones \{([^}]*)\}', css).group(1),
                      'los dos botones con la misma altura')

    def test_todo_texto_traducible_tiene_euskera(self):
        # 7/12/2026: castellano y euskera. Cada texto que el código pasa por t() debe estar en el diccionario: si
        # no, saldría en castellano con la app en euskera sin que nadie lo note
        js = frontend_js()
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        i18n = texto_i18n()
        claves = set(re.findall(r"'([^']*)':\s*'", i18n.split('const EU = {')[1].split('};')[0]))
        usadas = set(re.findall(r"\btr?\('([^']+)'", js))
        for par in (re.findall(r"\btn\([^,]+,\s*'([^']+)',\s*'([^']+)'", js)
                    + re.findall(r"\bt\([^()']*\?\s*'([^']+)'\s*:\s*'([^']+)'", js)):
            usadas |= set(par)
        self.assertGreater(len(usadas), 100)
        self.assertEqual(sorted(u for u in usadas if u not in claves), [])

    def test_sin_importmap_ni_especificadores_desnudos(self):
        # Safari/iOS < 16.4 no entiende los mapas de importación: un `import ... from 'util'` deja la app en blanco
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('importmap', html)
        for nombre in ('app.js', 'planifica.js', 'viaje.js', 'buscalugar.js', 'util.js', 'estado.js', 'informacion.js', 'mapa.js', 'datos.js', 'movimiento.js', 'buses.js',
                       'vias.js', 'paradas.js', 'trenes.js', 'cerca.js', 'salidas.js', 'seguimiento.js', 'lineasmapa.js', 'favoritas.js', 'horarios.js', 'lineas.js', 'bici.js', 'operadores.js', 'bienvenida.js', 'hoja.js', 'trazados.js', 'tusparadas.js', 'pilas.js', 'seguir.js', 'favoritos.js', 'marca.js'):
            self.assertTrue((FRONTAL / nombre).exists(), nombre)
            js = (FRONTAL / nombre).read_text(encoding='utf-8')
            for m in re.finditer(r"""^\s*(?:import|export)\b[^;'"]*?from\s*['"]([^'"]+)['"]|^\s*import\s*['"]([^'"]+)['"]""", js, re.M):
                ruta = m.group(1) or m.group(2)
                self.assertRegex(ruta, r'^\.{1,2}/', f'{nombre}: especificador desnudo «{ruta}»')

    def test_informacion_en_dos_idiomas_e_i18n_antes_que_app(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<script type="module" src="app.js"></script>', html)
        self.assertLess(html.index('<script src="i18n.js"></script>'), html.index('<script type="module" src="app.js"></script>'))
        info = html.split('id="vista-info"')[1].split('</section>')[0]
        for texto in ('No es una app oficial', 'Privacidad', 'Ez da aplikazio ofiziala', 'Pribatutasuna',
                      'Aviso legal y contacto', 'Lege-oharra eta harremana', 'mailto:',
                      'Sobre el proyecto', 'Proiektuari buruz', 'Todos los derechos reservados',
                      'Eskubide guztiak erreserbatuta'):
            self.assertIn(texto, info)
        cabecera = html.split('<header class="cabecera">')[1].split('</header>')[0]
        for control in ('id="btn-idioma"', 'aria-haspopup="true"', 'aria-expanded="false"', 'aria-controls="menu-idioma"'):
            self.assertIn(control, cabecera, 'idioma arriba a la derecha, junto al selector')
        barra = html.split('<nav class="barra-pestanas"')[1].split('</nav>')[0]
        self.assertIn('data-vista="info"', barra, 'Información, cuarta pestaña (usuario, 7/12/2026)')

    def test_l1_selector_de_idioma_compacto(self):
        # L1 (#162): «ES ▾» en la cabecera con menú (Euskara, Castellano, English), fila visible en la bienvenida y en Información
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        js = (FRONTAL / 'informacion.js').read_text(encoding='utf-8')
        cabecera = html.split('<header class="cabecera">')[1].split('</header>')[0]
        self.assertNotIn('idioma-mini', html + css, 'el trío «EU ES EN» de la cabecera desaparece')
        self.assertLess(cabecera.index('id="btn-idioma"'), cabecera.index('id="btn-operadores"'))
        self.assertRegex(cabecera, r'<span id="idioma-codigo">ES</span>')
        orden = [('eu', 'Euskara'), ('es', 'Castellano'), ('en', 'English')]
        botones = ''.join(f'<button data-idioma="{c}" lang="{c}">{n}</button>' for c, n in orden)
        menu = html.split('id="menu-idioma"')[1].split('</div>')[0]
        self.assertEqual(re.findall(r'<button data-idioma="(\w+)" lang="(\w+)">(\w+)</button>', menu),
                         [(c, c, n) for c, n in orden], 'menú: Euskara, Castellano y English, cada uno con su lang')
        for donde in (html.split('id="bienvenida-titulo"')[0].split('id="bienvenida"')[1],
                      html.split('id="vista-info"')[1].split('id="texto-grande"')[0]):
            self.assertIn(botones, donde.replace('\n', '').replace('  ', ''), 'fila de idiomas arriba, antes del resto')
            self.assertIn('class="idioma-fila"', donde)
        self.assertLess(html.index('class="idioma-fila"', html.index('id="vista-info"')), html.index('id="texto-grande"'))
        for fragmento in ('.selector-idioma { display: inline-flex', '.selector-operadores { display: inline-flex'):
            regla = css[css.index(fragmento):].split('}')[0]
            self.assertIn('height: 44px', regla, 'botones de la cabecera de 44 px de alto')
        self.assertIn('.menu-idioma button, .idioma-fila button { min-height: 44px', css)
        self.assertIn(':not([data-idioma])', css, 'la regla que oculta los otros idiomas de Información no esconde la fila')
        # Comportamiento: Escape y tocar fuera cierran (foco al botón), etiqueta con el idioma vigente, y se sigue guardando y recargando
        for texto in ("`Hizkuntza / Idioma / Language: ${IDIOMAS[idioma]}`", "e.key === 'Escape'", "boton.focus()", "e.preventDefault()",
                      "cambiarIdioma(b.dataset.idioma)"):
            self.assertIn(texto, js)
        i18n = texto_i18n()
        self.assertIn("localStorage.setItem('plataforma.idioma', nuevo);", i18n, 'elegir guarda el idioma')
        self.assertNotIn('location.reload()', i18n, '#400: cambiar de idioma no recarga (perdía la ubicación en uso y lo abierto)')
        self.assertIn("localStorage.getItem('plataforma.idioma')", i18n, 'la detección automática no cambia')

    def test_cada_hora_dice_de_donde_sale(self):
        # Competencia C1 (8/12/2026): «en directo», «+N min» u «horario» en tarjetas, Cerca, Tus líneas y la ficha
        js = frontend_js()
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        self.assertIn('function etiquetaSalida(x)', js)
        self.assertGreaterEqual(js.count('etiquetaSalida(x)'), 6, 'definición y cinco sitios')
        cuerpo = js.split('function etiquetaSalida(x)')[1].split('\n}\n')[0]
        for texto in ("t('horario')", "t('en directo')", "t('con retraso')", "t('adelantado')"):
            self.assertIn(texto, cuerpo)
        # Usuario (9/12/2026): «3 min» con «+3 min» debajo no se entendía (¿llega en 3 o en 6?). La etiqueta no lleva
        # cifras; los minutos de retraso, solo en la ayuda, que dice que el tiempo que falta ya los incluye
        visibles = re.findall(r'>\$\{([^}]*)\}</small>', cuerpo)
        self.assertTrue(visibles)
        for texto in visibles:
            self.assertNotIn('{n}', texto, f'cifra en la etiqueta visible: {texto}')
        self.assertIn('el tiempo que falta ya lo tiene en cuenta', cuerpo)
        self.assertIn('.etq-horario', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))
        info = (FRONTAL / 'index.html').read_text(encoding='utf-8').split('id="vista-info"')[1].split('</section>')[0]
        for texto in ('<b>en directo</b>', '<b>zuzenean</b>', '<b>con retraso</b>', '<b>delayed</b>', 'con el retraso ya incluido'):
            self.assertIn(texto, info)
        self.assertNotIn('<b>+3 min</b>', info)

    def test_avisos_de_los_operadores_en_ficha_tus_lineas_y_paradas(self):
        # Competencia C2 (8/12/2026): obras, desvíos y ascensores de Dbus y Renfe donde se mira la línea o la parada
        servidor = (FRONTAL.parent / 'backend' / 'mapa' / 'servidor.py').read_text(encoding='utf-8')
        self.assertIn("'/api/plan/avisos'", servidor, 'el mapa reenvía los avisos al planificador')
        self.assertTrue((FRONTAL / 'salidas.js').exists() and (FRONTAL / 'lineas.js').exists(), 'avisos en salidas.js y lineas.js')
        js = frontend_js()
        self.assertIn("fetch('/api/plan/avisos')", (FRONTAL / 'lineas.js').read_text(encoding='utf-8'))
        self.assertIn('setInterval(cargarAvisos, REFRESCO_AVISOS_MS);', js)
        self.assertIn('${htmlAvisosFicha(avisosLinea(d.operador, d.linea))}', js.split('function pintarDetalle()')[1])
        def funcion(nombre, texto=js, fin='\n  }\n'):
            return texto.split(f'function {nombre}(')[1].split(fin)[0]
        self.assertIn('function htmlTarjetaLinea(', js, 'cada línea guardada (en Favoritos y en «Viendo en el mapa») sale de una sola tarjeta')
        self.assertIn('avisosLinea(l.operador, l.linea).length', funcion('htmlTarjetaLinea'))
        self.assertTrue((FRONTAL / 'paradas.js').exists(), 'las tarjetas de parada están en paradas.js')
        paradas = (FRONTAL / 'paradas.js').read_text(encoding='utf-8')
        for tarjeta in ('htmlParadaPlataforma', 'htmlParada'):
            self.assertIn('htmlAvisosTarjeta(avisosParada(', funcion(tarjeta, paradas, '\n  }\n'), tarjeta)
        self.assertIn('lineasDeParada(d)', funcion('htmlParadaPlataforma', paradas, '\n  }\n'))
        self.assertIn("l.grupo !== 'renfe'", js.split('export const lineasDeParada')[1].split('\n')[0], 'un ascensor de Loiola no sale en Donostia')
        lista = funcion('htmlListaAvisos', fin='\n}\n')
        self.assertIn('esc(textoAviso(a))', lista, 'el texto del operador se escapa')
        self.assertIn('rel="noopener"', lista)
        self.assertIn(r'/^https:\/\//.test(url)', lista, 'solo enlaces https')
        i18n = texto_i18n()
        for clave in ("'Avisos': 'Oharrak'", "'Más información':", "'{n} avisos':"):
            self.assertIn(clave, i18n)

    def test_ingles_completo_y_texto_grande(self):
        # Competencia C3 (8/12/2026): inglés para quien visita Gipuzkoa y texto grande, como Euskadi Go
        literal = r"'((?:[^'\\]|\\.)*)'"
        i18n = texto_i18n()

        def claves(nombre):
            cuerpo = i18n.split(f'const {nombre} = {{')[1].split('\n};')[0]
            return set(re.findall(literal + r":\s*'", cuerpo))
        eu, en = claves('EU'), claves('EN')
        self.assertEqual(en ^ eu, set(), 'euskera e inglés con las mismas claves')
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        usadas = set()
        for js in (frontend_js(), (FRONTAL / 'planifica.js').read_text(encoding='utf-8')):
            usadas |= set(re.findall(r"\bt\(" + literal, js))
            for uno, varios in re.findall(r"\btn\([^,]+,\s*" + literal + r",\s*" + literal, js):
                usadas |= {uno, varios}
        self.assertGreater(len(usadas), 100)
        self.assertEqual(usadas - en, set(), 'todo texto de la interfaz tiene inglés')
        self.assertIn("const IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };", i18n)
        self.assertIn("if (/^(es|ca|gl)\\b/i.test(l)) return 'es';", i18n, 'castellano, catalán y gallego → castellano')
        self.assertIn("return lista.length ? 'en' : 'es';", i18n, 'cualquier otro idioma del móvil → inglés')
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<button data-idioma="en" lang="en">English</button>', html)
        info = html.split('id="vista-info"')[1].split('</section>')[0]
        for idioma in ('es', 'eu', 'en'):
            self.assertIn(f'<div lang="{idioma}">', info)
            self.assertEqual(info.count(f'<span lang="{idioma}">'), info.count('<span lang="es">'), idioma)
        self.assertIn('<b>live</b>', info)
        # Texto grande: interruptor en Información, guardado en el móvil y aplicado antes de pintar
        self.assertIn('id="texto-grande" aria-pressed="false"', info)
        self.assertIn("if (localStorage.getItem('plataforma.textoGrande') === 'si') document.documentElement.classList.add('grande');", i18n)
        self.assertTrue((FRONTAL / 'informacion.js').exists(), 'el texto grande está en informacion.js')
        js = (FRONTAL / 'informacion.js').read_text(encoding='utf-8')
        self.assertIn("localStorage.setItem('plataforma.textoGrande', grande ? 'si' : 'no');", js)
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        regla = re.search(r'html\.grande :is\(([^)]*)\) \{ zoom: 1\.2; \}', css)
        self.assertIsNotNone(regla)
        self.assertNotIn('#mapa', regla.group(1), 'el mapa no se agranda (Leaflet calcula con píxeles)')
        self.assertIn('html:not([data-idioma="en"]) .vista-info [lang="en"]', css)

    def test_horarios_de_otro_dia_en_la_ficha(self):
        # Competencia C5 (9/12/2026): horario de hoy a 6 días vista, desde cualquier parada, con servicio reducido
        servidor = (FRONTAL.parent / 'backend' / 'mapa' / 'servidor.py').read_text(encoding='utf-8')
        self.assertIn("'/api/plan/horario'", servidor, 'el mapa reenvía el horario al planificador')
        js = frontend_js()
        ficha = js.split('function pintarDetalle()')[1].split('\n  }\n')[0]
        self.assertIn('${htmlHorario(d, s, hhmmAhora)}', ficha)
        self.assertIn("if (k === 'horarios' && e.target.open) pintarHorario();", ficha, 'se pide al abrirlo')
        self.assertNotIn('s.horario.map', ficha, 'ya no solo el de hoy')
        horario = js.split('function htmlHorario(')[1].split('\n  }\n')[0]
        self.assertIn("if (vl.abierto === 'horarios') cargarHorario(d, dia);", horario, '#480: el día vigente (el elegido si es futuro; si no, hoy)')
        for texto in ("t('Sin servicio este día.')", "t('Servicio reducido. {n} salidas (un día normal, {m}).'",
                      "id=\"vl-hor-parada\"", 'esc(p.nombre)'):
            self.assertIn(texto, horario)
        self.assertIn("fetch(`/api/plan/horario?${q}`)", js)

    def test_una_sola_linea_en_el_mapa_y_se_quita_con_la_x(self):
        # Usuario (7/12/2026): las líneas abiertas con «Ver en el mapa» se apilaban, el resto de iconos seguía y no
        # había forma de quitarla. Ahora una sola, el mapa solo con ella, y ✕ para volver a verlo todo
        js = frontend_js()
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        ver = js.split('function verLineaEnMapa(')[1].split('function quitarVista(')[0]
        self.assertIn('estado.vistas = [{', ver, 'sustituye a la anterior, no se suma')
        self.assertIn("estado.vistas = leerLS('plataforma.vistas', [], localStorage).slice(-1);", js)
        self.assertIn('if (!foco && deCerca) estado.grupoParadas.addTo(mapa);', js)   # con una línea elegida, sin paradas generales
        self.assertIn("const ver = verGrupo('bici') && !lineaFoco();", js)
        self.assertIn("if (foco) { quitarVista(foco); return; }", js, 'con una línea elegida, la ✕ la quita como siempre')

    def test_a_donde_vas_oculto_pero_conservado(self):
        # Usuario (7/12/2026): ocultar «¿A dónde vas?» (Google Maps) en Líneas, sin borrarlo, por si vuelve
        self.assertTrue((FRONTAL / 'lineas.js').exists(), 'la pestaña Líneas está en lineas.js')
        js = (FRONTAL / 'lineas.js').read_text(encoding='utf-8')
        self.assertIn('const MOSTRAR_ADONDE = false;', js)
        self.assertIn('function htmlADonde()', js)
        self.assertIn('MOSTRAR_ADONDE ? htmlADonde()', js)

    def test_letrero_dice_pasando_sin_confirmar(self):
        # 7/12/2026: «Pasando» mientras ningún GPS haya dejado atrás la parada (nunca «ha pasado» sin confirmar)
        js = frontend_js()
        self.assertTrue(all((FRONTAL / m).exists() for m in MODULOS_R1), 'paradas, trenes y Cerca están en sus módulos')
        self.assertIn("const textoMinutos = (x) => (x.pasando ? t('Pasando')", js)
        self.assertGreaterEqual(js.count("x.pasando ? t('Pasando')"), 4, 'en todos los letreros')


class TestPrivacidad(unittest.TestCase):
    def test_el_planificador_no_registra_peticiones(self):
        # Auditoría S05 (7/12/2026): el registro de uvicorn guardaba la ubicación (lat, lon) de cada consulta
        compose = (FRONTAL.parents[2] / 'plataforma' / 'despliegue' / 'compose.yml').read_text(encoding='utf-8')
        linea = next(l for l in compose.splitlines() if 'plataforma.planificador.api:app' in l)
        self.assertIn('--no-access-log', linea)


# Ejecuta app.js de verdad (Node, sin navegador): Leaflet y el DOM son un doble que acepta cualquier llamada; /api/*
# responde lo que pide cada caso. Lo que se mira es qué peticiones se hacen, el aviso y el reintento.
HARNES_CARGA = r"""
const vm = require('vm'), fs = require('fs');
process.on('unhandledRejection', () => {});
const [dir, modo] = process.argv.slice(2);
const crear = () => {
  const p = new Proxy(function () {}, {
    get: (_, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : k === Symbol.iterator ? function* () {} : p),
    set: () => true, apply: () => p, construct: () => p, has: () => true,
  });
  return p;
};
const stub = crear();
const llamadas = [], temporizadores = [], avisos = [];
const aviso = new Proxy({}, { set(o, k, v) { if (k === 'textContent') avisos.push(v); o[k] = v; return true; }, get: (o, k) => (k in o ? o[k] : stub) });
// #282: la bienvenida (lo único que se mira es si se ve) y cuántas respuestas de /api/* han llegado cuando sale
const bienvenida = new Proxy({ hidden: true, parentElement: null }, { get: (o, k) => (k in o ? o[k] : stub) });   // sin padre: #446 aparta lo de fuera subiendo hasta el body
let respondidas = 0, respondidasAlAbrir = null;
const espiaBienvenida = new Proxy(bienvenida, { set(o, k, v) { if (k === 'hidden' && !v && respondidasAlAbrir === null) respondidasAlAbrir = respondidas; o[k] = v; return true; } });
const respuesta = (ok, status, cuerpo, cabeceras = {}) => { respondidas++; return { ok, status, json: async () => cuerpo, headers: { get: (k) => cabeceras[k] ?? null } }; };
let lineasOk = false, paradasOk = false;
const activas = new Set(), manejadores = {};
let encuadres = 0;
const capa = (datos) => { const suya = (datos?.features || []).some((f) => f?.properties?.destino);   // solo las de /api/lineas
  const c = { addTo() { if (suya) activas.add(c); return c; }, remove() { activas.delete(c); return c; } }; return new Proxy(c, { get: (o, k) => (k in o ? o[k] : stub) }); };
const mapaFalso = new Proxy({}, { get: (o, k) => (k === 'fitBounds' ? () => { encuadres++; } : k === 'setView' || k === 'on' ? () => mapaFalso
  : k === 'getContainer' ? () => ({ addEventListener: (ev, fn) => { manejadores[ev] = fn; } }) : stub) });
const L = new Proxy({}, { get: (o, k) => (k === 'geoJSON' ? capa : k === 'map' ? () => mapaFalso : stub) });
const mala = { features: [
  { properties: { linea: 'A', tipo: 'recorrido', destino: 'x', principal: true }, geometry: { type: 'LineString', coordinates: [[0, 0], [1, 1]] } },
  { properties: { linea: 'B', tipo: 'parada', stop_id: '1', nombre: 'p' }, geometry: null }] };
const buena = { features: [
  { properties: { linea: 'A', tipo: 'recorrido', destino: 'x', principal: true }, geometry: { type: 'LineString', coordinates: [[0, 0], [1, 1]] } },
  { properties: { linea: 'B', tipo: 'recorrido', destino: 'y', principal: true }, geometry: { type: 'LineString', coordinates: [[0, 0], [1, 1]] } }] };
const ctx = {
  console: { warn() {}, log() {}, error() {} }, URL, URLSearchParams, JSON, Promise, Math, Date, Number, String, Array, Object, Set, Map, Symbol,
  Error, isFinite, parseInt, parseFloat, encodeURIComponent, decodeURIComponent, Intl, RegExp, Infinity, NaN, WeakMap, Boolean, Proxy, Reflect,
  location: { search: modo.includes('parcial') ? '?lineas=A,B' : modo.includes('enlace') ? '?parada=135' : '', origin: 'http://x', href: 'http://x/', hash: '', pathname: '/', toString: () => 'http://x/' },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  navigator: { languages: [modo.endsWith('eu') ? 'eu' : 'es'], language: 'es' },
  document: { querySelector: (s) => (s === '#aviso-breve' ? aviso : s === '#bienvenida' ? espiaBienvenida : stub), querySelectorAll: () => [],
    documentElement: { dataset: {}, classList: { add() {}, contains: () => false } },
    body: { dataset: {}, querySelectorAll: () => [], classList: { toggle() {}, add() {}, remove() {}, contains: () => false } },
    addEventListener() {}, createElement: () => stub, createTreeWalker: () => ({ nextNode: () => false }), getElementById: () => stub },
  setTimeout: (fn, ms) => { temporizadores.push({ fn, ms }); return temporizadores.length; }, clearTimeout() {},
  setInterval: (fn, ms) => { temporizadores.push({ fn, ms, intervalo: true }); return 0; }, clearInterval() {},
  fetch: async (url) => {
    llamadas.push(url);
    if (modo.startsWith('colgado')) return new Promise(() => {});        // la red no contesta nunca (#282)
    if (url === '/api/plan/paradas' && modo.startsWith('paradas') && !paradasOk) {      // #140: las paradas fallan; las líneas, bien
      if (modo === 'paradasred') throw new TypeError('Failed to fetch');
      return modo === 'paradas429' ? respuesta(false, 429, {}, { 'Retry-After': '120' }) : respuesta(false, 503, {});
    }
    if (url === '/api/lineas' && modo.startsWith('paradas')) return respuesta(true, 200, { features: [] });
    if (url === '/api/lineas') {
      if (lineasOk) return respuesta(true, 200, modo.includes('parcial') ? buena : { features: [] });
      if (modo.includes('parcial')) return respuesta(true, 200, mala);
      if (modo.startsWith('red')) throw new TypeError('Failed to fetch');
      return respuesta(false, modo.startsWith('429') ? 429 : 503, {});
    }
    if (url === '/api/plan/paradas') return respuesta(true, 200, { paradas: [] });
    if (url === '/api/plan/vehiculos') return respuesta(true, 200, { vehiculos: [] });
    if (url === '/api/datos') return respuesta(true, 200, { modo: 'real', fuentes: {}, gtfs: { disponible: true }, vehiculos: [], fusion: {}, discrepancias: [] });
    if (url === '/api/rutas') return respuesta(true, 200, []);
    return respuesta(true, 200, {});
  },
  L,
};
ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
for (const n of ['history', 'matchMedia', 'requestAnimationFrame', 'ResizeObserver', 'Image', 'Capacitor', 'screen', 'visualViewport',
  'addEventListener', 'dispatchEvent', 'getComputedStyle', 'innerWidth', 'innerHeight', 'Audio', 'Notification', 'IntersectionObserver',
  'AbortController', 'CustomEvent', 'Event', 'sessionStorage', 'performance', 'alert', 'open', 'caches', 'structuredClone', 'NodeFilter',
  'MutationObserver']) ctx[n] = stub;
vm.createContext(ctx);
const pausa = () => new Promise((r) => setImmediate(r));
const esperar = async () => { for (let i = 0; i < 200; i++) await pausa(); };
(async () => {
  // app.js es un módulo ES: se ejecuta como guion con sus importaciones ya en el ámbito (util.js como objeto; estado.js,
  // informacion.js, mapa.js, datos.js, movimiento.js y buses.js, que usan los globales del doble, como guiones previos sin `export`)
  const util = await import(`${dir}/util.js`);
  Object.assign(ctx, util);
  // Un módulo que aún no existe se salta: así las pruebas de #282 y #140 fallan sobre main por lo que miran, no por el fichero
  for (const f of ['i18n-eu.js', 'i18n-en.js', 'i18n.js', 'estado.js', 'marca.js', 'carga.js', 'fichaviva.js', 'pasosubicacion.js', 'centrar.js', 'focomapa.js', 'informacion.js', 'arranque.js', 'mapa.js', 'datos.js', 'movimiento.js', 'buses.js', 'vias.js', 'paradas.js', 'trenes.js', 'origen.js', 'capa.js', 'chincheta.js', 'cerca.js', 'salidas.js', 'seguimiento.js', 'lineasmapa.js', 'buhos.js', 'favoritas.js', 'horarios.js', 'lineas.js', 'bici.js', 'operadores.js', 'bienvenida.js', 'hoja.js', 'trazados.js', 'tusparadas.js', 'pilas.js', 'seguir.js', 'favoritos.js', 'barra.js', 'app.js']) {
    if (!fs.existsSync(`${dir}/${f}`)) continue;
    const cod = (f === 'app.js' ? "'use strict';" : '') + fs.readFileSync(`${dir}/${f}`, 'utf8').replace(/^import .*$/gm, '').replace(/^export \{[^}]*\} from .*$/gm, '').replace(/^export /gm, '');
    vm.runInContext(cod, ctx, { filename: f });
  }
  await esperar();
  const arranque = { llamadas: [...llamadas], avisos: [...avisos], intervalos: temporizadores.filter((t) => t.intervalo).map((t) => t.ms),
    bienvenida: !bienvenida.hidden, respondidasAlAbrir };
  if (modo.startsWith('colgado')) { console.log(JSON.stringify({ arranque })); return; }
  if (modo.startsWith('paradas')) {
    // #140: se ejecutan los reintentos que la app deja programados, uno tras otro, hasta que no quede ninguno (o 10 vueltas)
    const hechos = new Set(), esperas = [];
    for (let vuelta = 0; vuelta < 10; vuelta++) {
      const t = temporizadores.find((x) => !x.intervalo && x.ms >= 5000 && x.ms <= 300000 && !hechos.has(x));   // los de carga.js, no otros relojes largos
      if (!t) break;
      hechos.add(t); esperas.push(t.ms); t.fn(); await esperar();
    }
    const pedidas = llamadas.filter((u) => u === '/api/plan/paradas').length;
    paradasOk = true;
    console.log(JSON.stringify({ arranque, esperas, pedidas, trenes: llamadas.filter((u) => u === '/api/plan/vehiculos').length }));
    return;
  }
  const activasAntes = activas.size, encuadresAntes = encuadres;
  if (modo.includes('tocado')) manejadores.wheel();      // la persona mueve el mapa antes del reintento
  lineasOk = true;                                    // el servidor se recupera y salta el reintento
  const reintento = temporizadores.find((t) => !t.intervalo && t.ms >= 5000 && t.ms <= 120000);
  if (reintento) reintento.fn();
  await esperar();
  console.log(JSON.stringify({ arranque, reintentado: !!reintento, final: llamadas, activasAntes, activas: activas.size, encuadres: encuadres - encuadresAntes }));
})().catch((e) => console.log(JSON.stringify({ error: String(e && e.stack || e) })));
"""


class TestCargaResistente(unittest.TestCase):
    """Issue #95 (Q24.2): que falle /api/lineas al arrancar no puede cortar el resto de la carga."""

    def ejecutar(self, modo):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar app.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'harnes.js'
            guion.write_text(HARNES_CARGA, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL), modo], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        salida = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertNotIn('error', salida, salida.get('error'))
        return salida

    def comprobar(self, modo, aviso):
        s = self.ejecutar(modo)
        a = s['arranque']
        self.assertIn('/api/lineas', a['llamadas'])
        # Lo que va detrás de los recorridos sigue: paradas de otros operadores y trenes (con su refresco periódico)
        self.assertIn('/api/plan/paradas', a['llamadas'])
        self.assertIn('/api/plan/vehiculos', a['llamadas'])
        self.assertIn(30000, a['intervalos'])
        # Aviso visible (en el idioma elegido) y reintento
        self.assertEqual(a['avisos'], [aviso])
        self.assertTrue(s['reintentado'], 'sin reintento de /api/lineas')
        self.assertEqual(s['final'].count('/api/lineas'), 2)
        # El reintento solo repite los recorridos: no vuelve a pedir las paradas ni a duplicar el refresco de trenes
        self.assertEqual(s['final'].count('/api/plan/paradas'), 1)

    def test_lineas_503_no_corta_la_carga(self):
        self.comprobar('503', 'No se pudieron cargar los recorridos. Reintentando…')

    def test_lineas_429_no_corta_la_carga(self):
        self.comprobar('429', 'No se pudieron cargar los recorridos. Reintentando…')

    def test_lineas_sin_red_no_corta_la_carga(self):
        self.comprobar('red', 'No se pudieron cargar los recorridos. Reintentando…')

    def test_un_fallo_a_mitad_no_deja_ni_duplica_lineas_en_el_mapa(self):
        # Revisión de #100: /api/lineas da 200 pero un elemento no se puede procesar; las capas ya creadas se
        # quedaban en el mapa y cada reintento añadía otras (1 → 2 → 3 líneas)
        s = self.ejecutar('parcial')
        self.assertEqual(s['activasAntes'], 0)
        self.assertEqual(s['activas'], 2)
        self.assertEqual(s['arranque']['avisos'], ['No se pudieron cargar los recorridos. Reintentando…'])

    def test_un_reintento_que_acierta_reencuadra_solo_si_nadie_ha_movido_el_mapa(self):
        self.assertEqual(self.ejecutar('503')['encuadres'], 1)
        self.assertEqual(self.ejecutar('503tocado')['encuadres'], 0)

    def test_el_aviso_sale_en_euskera(self):
        self.comprobar('503eu', 'Ezin izan dira ibilbideak kargatu. Berriro saiatzen…')

    def test_los_fetch_comprueban_r_ok(self):
        # Una respuesta 4xx/5xx con JSON de error no es un dato: tras cada fetch de app.js y planifica.js, antes del
        # siguiente, se mira `.ok`. Es una comprobación textual (no prueba que la rama de error esté bien tratada: eso
        # lo hacen las pruebas de arriba para los recorridos), pero no se le escapa ninguna forma de encadenar .json().
        for nombre in ('app.js', 'planifica.js', 'buscalugar.js'):
            self.assertTrue((FRONTAL / nombre).exists(), nombre)
            js = (FRONTAL / nombre).read_text(encoding='utf-8')
            inicios = [m.start() for m in re.finditer(r'\bfetch\(', js)]
            self.assertTrue(inicios, nombre)
            for k, a in enumerate(inicios):
                b = inicios[k + 1] if k + 1 < len(inicios) else len(js)
                self.assertRegex(js[a:min(b, a + 600)], r'\.ok\b', f'{nombre}:{js[:a].count(chr(10)) + 1}: fetch sin mirar r.ok')


class TestBienvenidaSinEsperar282(unittest.TestCase):
    """#282 (punto 1): la bienvenida salía a los 7–8 s, tras cuatro peticiones en fila (/api/rutas, /api/datos, /api/lineas y
    /api/plan/paradas), encima de un mapa que ya se podía tocar. Ahora sale al arrancar, sin esperar a ninguna respuesta."""

    def test_sale_aunque_la_red_no_conteste_nada_salvo_con_un_enlace_a_una_parada(self):
        a = TestCargaResistente.ejecutar(self, 'colgado')['arranque']
        self.assertTrue(a['bienvenida'], 'con la red colgada la bienvenida no sale: espera a algún dato')
        self.assertEqual(a['respondidasAlAbrir'], 0, 'sale antes de cualquier respuesta de /api/*')
        self.assertFalse(TestCargaResistente.ejecutar(self, 'colgadoenlace')['arranque']['bienvenida'], '?parada= abre la parada, no la bienvenida')


class TestParadasConReintento140(unittest.TestCase):
    """#140: si /api/plan/paradas fallaba, Cerca se quedaba en «Cargando las paradas…» para siempre. Ahora se reintenta solo con
    espera creciente y tope (3), respetando el Retry-After de un 429, y lo demás (trenes) sigue sin esperar."""

    def test_503_reintenta_con_espera_creciente_y_tope(self):
        s = TestCargaResistente.ejecutar(self, 'paradas503')
        self.assertEqual(s['esperas'], [10000, 30000, 90000])
        self.assertEqual(s['pedidas'], 4, 'la primera y tres reintentos; después, solo si la persona pulsa «Reintentar»')
        self.assertEqual(s['trenes'], 1, 'los trenes no esperan a las paradas ni se piden en cada reintento')

    def test_sin_red_igual(self):
        s = TestCargaResistente.ejecutar(self, 'paradasred')
        self.assertEqual((s['esperas'], s['pedidas']), ([10000, 30000, 90000], 4))

    def test_429_espera_lo_que_pide_el_servidor(self):
        s = TestCargaResistente.ejecutar(self, 'paradas429')
        self.assertEqual(s['esperas'], [120000, 120000, 120000], 'Retry-After: 120 manda sobre la espera propia, más corta')
        self.assertEqual(s['pedidas'], 4)


# #140: lo puro de carga.js (clase de fallo, Retry-After, esperas y textos en las tres lenguas, con el diccionario de verdad)
HARNES_CARGA_PURA = r"""
const vm = await import('node:vm'), fs = await import('node:fs');
const dir = process.argv[2];
const c = await import(dir + '/carga.js');
const tDe = (lengua) => {
  const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? lengua : null) }, navigator: { languages: [lengua] },
    document: { documentElement: { dataset: {}, classList: { add() {} } } } };
  vm.createContext(ctx);
  vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(dir + '/' + f, 'utf8')).join('') + '\nglobalThis.__t = t;', ctx);
  return ctx.__t;
};
const AHORA = Date.parse('2026-12-14T10:00:00Z');
const r = {
  retry: [c.segundosRetry('120', AHORA), c.segundosRetry(' 0 ', AHORA), c.segundosRetry('99999', AHORA), c.segundosRetry('Mon, 14 Dec 2026 10:00:30 GMT', AHORA),
    c.segundosRetry('Mon, 14 Dec 2026 09:00:00 GMT', AHORA), c.segundosRetry('pronto', AHORA), c.segundosRetry(null, AHORA), c.segundosRetry('', AHORA)],
  fallo: [c.clasificarFallo({ online: false }), c.clasificarFallo({}), c.clasificarFallo({ status: 500 }), c.clasificarFallo({ status: 503, retryAfter: '20' }),
    c.clasificarFallo({ status: 429, retryAfter: '45' }), c.clasificarFallo({ status: 429 }), c.clasificarFallo({ status: 502, retryAfter: '20' }), c.clasificarFallo({ status: 500, online: false })],
  esperas: [0, 1, 2, 3, -1].map(c.esperaAuto),
  ronda: [c.resumirRonda([{}, {}], AHORA),
    c.resumirRonda([{}, { fallo: { tipo: 'red', espera: null }, recibido: AHORA - 200000 }, { fallo: { tipo: 'saturado', espera: 30 }, recibido: AHORA - 90000 }], AHORA),
    c.resumirRonda([{ fallo: { tipo: 'servidor', espera: null }, recibido: null }], AHORA)],
  esqueleto: c.htmlEsqueleto(2),
  textos: {},
};
for (const l of ['es', 'eu', 'en']) {
  const t = tDe(l), tx = (f, h) => c.textosFallo(f, h, t);
  r.textos[l] = [tx({ tipo: 'red' }, null), tx({ tipo: 'servidor' }, 30), tx({ tipo: 'saturado', espera: 45 }, 180), tx({ tipo: 'saturado', espera: null }, 7200)];
}
// pedirJson con un fetch de mentira: sin red, 503 y 429 con su espera, y 200
const respuesta = (status, cab = {}) => ({ ok: status < 300, status, headers: { get: (k) => cab[k] ?? null }, json: async () => ({ bien: true }) });
const casos = [() => { throw new TypeError('Failed to fetch'); }, () => respuesta(503), () => respuesta(429, { 'Retry-After': '45' }), () => respuesta(200)];
r.pedir = [];
for (const f of casos) {
  globalThis.fetch = async () => f();
  try { r.pedir.push(await c.pedirJson('/api/x')); } catch (e) { r.pedir.push({ clase: e instanceof c.FalloCarga, ...c.falloDe(e) }); }
}
r.raro = c.falloDe(new Error('JSON roto'));
r.vigentes = c.pasosVigentes({ nombre: 'P', lineas: [{ linea: 'A', pasos: [{ minutos: 2 }, { minutos: 20, hora: '10:20' }] }, { linea: 'B', pasos: [{ pasando: true }] },
  { linea: 'C', pasos: [{ minutos: 10, tiempo_real: true }] }] }, AHORA, AHORA + 5 * 60000);
console.log(JSON.stringify(r));
"""


class TestCargaPura140(unittest.TestCase):
    """#140: qué ha fallado (sin conexión, servidor o saturado), cuánto esperar y qué se dice, sin navegador."""

    _salida = None

    @property
    def s(self):
        if TestCargaPura140._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar carga.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'carga.mjs'
                guion.write_text(HARNES_CARGA_PURA, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCargaPura140._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCargaPura140._salida

    def test_retry_after_en_segundos_o_fecha_y_acotado(self):
        self.assertEqual(self.s['retry'], [120, 1, 600, 30, 1, None, None, None])

    def test_sin_conexion_servidor_o_saturado(self):
        red, sin_status, s500, s503, s429, s429_sin, s502, s500_sin_red = self.s['fallo']
        self.assertEqual((red['tipo'], sin_status['tipo']), ('red', 'red'), 'sin respuesta es «sin conexión»')
        self.assertEqual(s500, {'tipo': 'servidor', 'espera': None})
        self.assertEqual(s503, {'tipo': 'servidor', 'espera': 20}, 'un 503 con Retry-After también pide esperar')
        self.assertEqual(s429, {'tipo': 'saturado', 'espera': 45})
        self.assertEqual(s429_sin, {'tipo': 'saturado', 'espera': None})
        self.assertEqual(s502, {'tipo': 'servidor', 'espera': None}, 'Retry-After solo cuenta en 429 y 503')
        self.assertEqual(s500_sin_red['tipo'], 'red', 'el navegador dice que no hay conexión: manda eso')

    def test_esperas_crecientes_con_tope(self):
        self.assertEqual(self.s['esperas'], [10000, 30000, 90000, None, None])

    def test_la_ronda_dice_el_primer_fallo_la_espera_mayor_y_la_edad_de_lo_mas_viejo(self):
        nada, mezcla, sin_previo = self.s['ronda']
        self.assertIsNone(nada)
        self.assertEqual(mezcla, {'fallo': {'tipo': 'red', 'espera': 30}, 'haceS': 200})
        self.assertEqual(sin_previo, {'fallo': {'tipo': 'servidor', 'espera': None}, 'haceS': None})

    def test_el_esqueleto_no_es_contenido_para_el_lector(self):
        self.assertEqual(self.s['esqueleto'].count('class="esqueleto" aria-hidden="true"'), 2)
        self.assertNotRegex(re.sub(r'<[^>]+>', '', self.s['esqueleto']), r'\S', 'sin texto: el lector no lee filas vacías')

    def test_textos_en_las_tres_lenguas(self):
        # Espacio duro entre la cifra y la unidad y, en euskera, guion que no parte: «30 / s» y «3 min- / ko» se cortaban (revisor de #286)
        q = lambda l: [(x['que'], x['de']) for x in self.s['textos'][l]]
        n, g = '\u00a0', '\u2011'
        self.assertEqual(q('es'), [('Sin conexión', ''), ('El servidor no responde', f'Datos de hace menos de 1{n}min'),
                                   (f'Servidor ocupado, prueba en 45{n}s', f'Datos de hace 3{n}min'), ('Servidor ocupado', f'Datos de hace 2{n}h')])
        self.assertEqual(q('eu'), [('Konexiorik gabe', ''), ('Zerbitzariak ez du erantzuten', 'Duela minutu bat baino gutxiagoko datuak'),
                                   (f'Zerbitzaria lanpetuta, saiatu 45{n}s barru', f'Duela 3{n}min{g}ko datuak'), ('Zerbitzaria lanpetuta', f'Duela 2{n}h{g}ko datuak')])
        self.assertEqual(q('en'), [('No connection', ''), ('The server is not responding', f'Data from less than 1{n}min ago'),
                                   (f'Server busy, try again in 45{n}s', f'Data from 3{n}min ago'), ('Server busy', f'Data from 2{n}h ago')])

    def test_pasos_vigentes_hora_de_reloj_y_sin_lo_que_ya_paso(self):
        v = self.s['vigentes']
        self.assertEqual(v['nombre'], 'P')
        self.assertEqual([(l['linea'], [(x['reloj'], x['minutos'], x['pasando']) for x in l['pasos']]) for l in v['lineas']],
                         [('C', [('11:10', 5, False)]), ('A', [('10:20', 15, False)])],
                         'B (pasando) y el paso de A a 2 min ya pasaron; la hora del servidor manda; orden por lo que falta')

    def test_pedir_json_clasifica_cada_fallo(self):
        red, s503, s429, bien = self.s['pedir']
        self.assertEqual(red, {'clase': True, 'tipo': 'red', 'espera': None})
        self.assertEqual(s503, {'clase': True, 'tipo': 'servidor', 'espera': None})
        self.assertEqual(s429, {'clase': True, 'tipo': 'saturado', 'espera': 45})
        self.assertEqual(bien, {'bien': True})
        self.assertEqual(self.s['raro']['tipo'], 'servidor', 'una respuesta que no se puede leer cuenta como fallo del servidor')


# #140: Cerca con un DOM de mentira. Lo que se mira: la lista anterior no se vacía, la nota dice qué pasa y de cuándo es lo que se ve,
# no se roba el foco, un 429 frena el refresco solo y «Reintentar» pide en el acto; sin paradas, esqueleto o la nota del fallo
HARNES_CERCA_FALLOS = r"""
const dir = process.argv[2];
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const enfocados = [], els = {}, tarjeta = { clases: new Set() };
const el = (s) => (els[s] ||= { hidden: s.endsWith('-boton'), textContent: '', innerHTML: '', className: '', ariaBusy: null, ariaDisabled: null, listeners: {}, dataset: {},
  classList: { toggle(c, v) { (v ? tarjeta.clases.add(c) : tarjeta.clases.delete(c)); }, remove() {}, add() {} },
  addEventListener(e, f) { els[s].listeners[e] = f; }, getBoundingClientRect: () => ({ top: 0, bottom: 0, height: 0, width: 0 }), focus() { enfocados.push(s); },
  querySelectorAll: () => [], querySelector: (q) => (q === 'li.salida' && els[s].innerHTML.includes('class="salida"') ? {} : null),
  closest: () => ({ classList: { add: (c) => tarjeta.clases.add(c), remove: (c) => tarjeta.clases.delete(c), toggle: (c, v) => (v ? tarjeta.clases.add(c) : tarjeta.clases.delete(c)) } }),
  contains: () => false });
globalThis.document = { querySelector: el, querySelectorAll: () => [], body: { dataset: { vista: 'cerca' } }, activeElement: null };
globalThis.window = { isSecureContext: true };
Object.defineProperty(globalThis, 'navigator', { value: { geolocation: {}, onLine: true }, configurable: true });
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.setInterval = () => 1; globalThis.clearInterval = () => {};
const pendientes = []; globalThis.setTimeout = (fn, ms) => { pendientes.push({ fn, ms }); return pendientes.length; }; globalThis.clearTimeout = () => {};
let ahora = Date.parse('2026-12-14T10:00:00Z'); Date.now = () => ahora;
const c = await import(dir + '/carga.js');
const ce = await import(dir + '/cerca.js');
const L = { latLng: (a, b) => ({ lat: a, lng: b }), latLngBounds: () => ({ extend() { return this; }, pad() { return this; } }), divIcon: (o) => o,
  marker: () => { const m = { on() { return m; }, addTo() { return m; } }; return m; } };
const PARADA = { id: 'dbus:1', nombre: 'Boulevard', grupo: 'dbus', tipo: 'bus', lat: 43.3183, lon: -1.9812 };
const linea = { grupo: 'dbus', linea: '5', destino: 'Amara', pasos: [{ minutos: 7, tiempo_real: true, viaje: 'v1' }] };
let modo = 'ok', pedidas = 0;
const salidasDe = async () => { pedidas++;
  if (modo === 'red') throw new c.FalloCarga({ tipo: 'red', espera: null });
  if (modo === '429') throw new c.FalloCarga({ tipo: 'saturado', espera: 30 });
  return { lineas: [linea] }; };
const montar = (todas, falloParadas = null) => {
  const estado = { yo: null, yoMarker: null, capaCerca: { clearLayers() {} }, cerca: null, cercaTimer: null, ubicacion: 'denegada', cercaTitulo: null, todas, falloParadas, datos: null };
  const log = { recargas: 0 };
  globalThis.localStorage = { getItem: (k) => (k === 'plataforma.cerca.punto' ? JSON.stringify({ lat: 43.318, lon: -1.981, nombre: 'Centro del mapa', origen: 'centro' }) : null), setItem() {}, removeItem() {} };
  const cerca = ce.crearCerca({ estado, tus: { ponerEstrella() {} }, L, mapa: { fitBounds() {} }, paradas: { salidasDe, abrirParadaDe() {} }, verGrupo: () => true, avisoBreve() {},
    cargarFavoritas() {}, pintarLista() {}, visible: () => true, refrescoMs: 20000, alSalidas() {}, abrirVista() {}, hayFavoritos: () => false,
    etiquetaSalida: (x) => (x.tiempo_real ? '<small class="etq etq-directo">en directo</small>' : '<small class="etq etq-horario">horario</small>'),
    recargarParadas: () => { log.recargas++; } });
  return { estado, cerca, log };
};
const esperar = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };
const ul = () => el('#cerca-salidas-0').innerHTML;
const foto = () => ({ filas: (ul().match(/class="salida"/g) || []).length, sinDatos: ul().includes('Sin datos ahora'), esqueleto: ul().includes('esqueleto'),
  listaEsqueleto: el('#cerca-lista').innerHTML.includes('esqueleto'), directo: /etq-(directo|retraso|adelanto)/.test(ul()),
  relativo: /\d+ min|Pasando|ahora/.test(ul()), reloj: [...new Set(ul().match(/\b\d{2}:\d{2}\b/g) || [])],
  viejo: tarjeta.clases.has('viejo'), texto: el('#cerca-fallo-texto').textContent, boton: !el('#cerca-fallo-boton').hidden, desactivado: el('#cerca-fallo-boton').ariaDisabled,
  activa: el('#cerca-fallo').className.includes('activa'), ocupada: el('#cerca-lista').ariaBusy, pedidas, foco: enfocados.length });
const r = {};
{
  const { cerca } = montar([PARADA]);
  cerca.cargarCercanas(false); r.cargando = foto(); await esperar(); r.bien = foto();
  ahora += 3 * 60000; modo = 'red';
  cerca.cargarCercanas(false); r.alRepintar = foto(); await esperar(); r.sinRed = foto();
  modo = '429';
  cerca.cargarCercanas(false); await esperar(); r.saturado = foto();
  cerca.cargarCercanas(false); await esperar(); r.refrescoEnEspera = foto();
  el('#cerca-fallo-boton').listeners.click(); await esperar(); r.pulsarEnEspera = foto();
  ahora += 31000; pendientes.filter((p) => p.ms === 30000).forEach((p) => p.fn()); modo = 'ok';
  r.trasEspera = foto();
  el('#cerca-fallo-boton').listeners.click(); await esperar(); r.reintento = foto();
}
{
  tarjeta.clases.clear(); delete els['#cerca-salidas-0']; delete els['#cerca-fallo-boton']; delete els['#cerca-fallo-texto']; delete els['#cerca-fallo']; modo = 'red';
  const { cerca } = montar([{ ...PARADA, id: 'dbus:2' }]);
  cerca.cargarCercanas(false); await esperar(); r.sinPrevio = foto();
}
{
  delete els['#cerca-fallo-boton']; delete els['#cerca-fallo-texto']; delete els['#cerca-fallo'];
  const cargando = montar([]); cargando.cerca.cargarCercanas(false);
  r.paradasCargando = { lista: el('#cerca-lista').innerHTML, ocupada: el('#cerca-lista').ariaBusy, nota: el('#cerca-nota').textContent, boton: !el('#cerca-fallo-boton').hidden };
  const fallo = montar([], { tipo: 'servidor', espera: null }); fallo.cerca.cargarCercanas(false);
  r.paradasFallo = { lista: el('#cerca-lista').innerHTML, ocupada: el('#cerca-lista').ariaBusy, texto: el('#cerca-fallo-texto').textContent, boton: !el('#cerca-fallo-boton').hidden };
  el('#cerca-fallo-boton').listeners.click(); r.paradasRecarga = fallo.log.recargas;
}
{
  // #286 (probador): una hora sin conexión. El tren de «7 min» ya pasó: no se enseña (antes, «4 min» en gris)
  tarjeta.clases.clear(); delete els['#cerca-salidas-0']; delete els['#cerca-fallo-boton']; delete els['#cerca-fallo-texto']; delete els['#cerca-fallo']; modo = 'ok';
  const { cerca } = montar([{ ...PARADA, id: 'dbus:3' }]);
  cerca.cargarCercanas(false); await esperar();
  ahora += 60 * 60000; modo = 'red';
  cerca.cargarCercanas(false); r.unaHoraAlRepintar = foto(); await esperar(); r.unaHora = foto();
}
console.log(JSON.stringify(r));
"""


class TestCercaFallos140(unittest.TestCase):
    """#140: Cerca no se vacía al fallar, dice qué pasa sin robar el foco y no pide de más."""

    _salida = None

    @property
    def s(self):
        if TestCercaFallos140._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar cerca.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'cerca.mjs'
                guion.write_text(HARNES_CERCA_FALLOS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCercaFallos140._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCercaFallos140._salida

    def test_mientras_carga_esqueleto_y_aria_busy(self):
        self.assertTrue(self.s['cargando']['listaEsqueleto'], 'filas grises, no «Cargando…»')
        self.assertEqual(self.s['cargando']['ocupada'], 'true')
        self.assertEqual((self.s['bien']['filas'], self.s['bien']['ocupada'], self.s['bien']['boton']), (1, 'false', False))

    def test_sin_red_la_lista_anterior_se_queda_con_su_edad(self):
        a, s = self.s['alRepintar'], self.s['sinRed']
        self.assertEqual((a['filas'], a['esqueleto']), (1, False), 'al repintar, lo que ya se sabía en vez del esqueleto')
        self.assertEqual(s['filas'], 1, 'la fila de antes sigue a la vista')
        self.assertTrue(s['viejo'], 'marcada como vieja')
        self.assertEqual(s['texto'], 'Sin conexión. Datos de hace 3\u00a0min.')
        self.assertTrue(s['boton'] and s['activa'])
        self.assertEqual(s['desactivado'], 'false')
        self.assertEqual(s['foco'], 0, 'el aviso no roba el foco')

    def test_un_dato_viejo_no_dice_en_directo(self):
        # Revisor de #286: tras 3 min sin conexión la fila seguía con «● en directo» (C1, salidas.js); ni en pantalla ni al lector
        self.assertTrue(self.s['bien']['directo'], 'con datos frescos sí dice «en directo»')
        for caso in ('alRepintar', 'sinRed', 'saturado', 'refrescoEnEspera'):
            self.assertFalse(self.s[caso]['directo'], f'{caso}: una fila vieja sigue diciendo «en directo»')
        self.assertTrue(self.s['reintento']['directo'], 'al llegar datos nuevos vuelve la etiqueta')

    def test_una_fila_vieja_da_la_hora_de_reloj_y_no_ensena_lo_que_ya_paso(self):
        # Probador de #286 (C1): sin conexión, una hora después la fila seguía con «Hendaia 4 min» en gris, y ese tren ya había pasado.
        # En una fila vieja, la hora de reloj (cierta aunque pase el tiempo) en vez de minutos; lo que ya pasó, fuera
        for caso in ('alRepintar', 'sinRed', 'saturado'):
            self.assertFalse(self.s[caso]['relativo'], f'{caso}: una fila vieja sigue diciendo minutos relativos')
            self.assertEqual(self.s[caso]['reloj'], ['11:07'], f'{caso}: 10:00 UTC + 7 min es 11:07 en Gipuzkoa')
        self.assertTrue(self.s['bien']['relativo'], 'con datos frescos, minutos')
        for caso in ('unaHoraAlRepintar', 'unaHora'):
            u = self.s[caso]
            self.assertEqual((u['filas'], u['reloj'], u['sinDatos']), (0, [], True), f'{caso}: el paso de hace una hora sigue a la vista')

    def test_un_429_frena_el_refresco_solo_y_reintentar_espera_lo_pedido(self):
        s = self.s['saturado']
        self.assertEqual(s['texto'], 'Servidor ocupado, prueba en 30\u00a0s. Datos de hace 3\u00a0min.')
        self.assertEqual(s['desactivado'], 'true')
        self.assertEqual(self.s['refrescoEnEspera']['pedidas'], s['pedidas'], 'el refresco solo no pide durante la espera')
        self.assertEqual(self.s['refrescoEnEspera']['filas'], 1)
        self.assertEqual(self.s['pulsarEnEspera']['pedidas'], s['pedidas'], '«Reintentar» desactivado no pide')
        self.assertEqual(self.s['trasEspera']['desactivado'], 'false')

    def test_reintentar_pide_en_el_acto_y_la_nota_se_va(self):
        r, antes = self.s['reintento'], self.s['trasEspera']
        self.assertEqual(r['pedidas'], antes['pedidas'] + 1)
        self.assertEqual((r['filas'], r['viejo'], r['texto'], r['boton'], r['activa']), (1, False, '', False, False))

    def test_sin_nada_previo_sin_datos_ahora_y_la_nota_sin_edad(self):
        s = self.s['sinPrevio']
        self.assertTrue(s['sinDatos'])
        self.assertEqual(s['texto'], 'Sin conexión.')

    def test_sin_paradas_esqueleto_y_si_fallan_la_nota_con_reintentar(self):
        c, f = self.s['paradasCargando'], self.s['paradasFallo']
        self.assertIn('esqueleto', c['lista'])
        self.assertEqual((c['ocupada'], c['nota'], c['boton']), ('true', 'Cargando las paradas…', False))
        self.assertEqual((f['lista'], f['ocupada'], f['texto'], f['boton']), ('', 'false', 'El servidor no responde.', True),
                         'antes se quedaba en «Cargando las paradas…» para siempre')
        self.assertEqual(self.s['paradasRecarga'], 1, '«Reintentar» vuelve a pedir las paradas')


# #140: Líneas con un DOM de mentira y un fetch que falla por grupos: esqueleto mientras carga, nota con «Reintentar» que solo pide lo que falta
HARNES_LINEAS_FALLOS = r"""
const dir = process.argv[2];
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, a, b, p = {}) => t(n === 1 ? a : b, { n, ...p });
const els = {};
const el = (s) => (els[s] ||= { hidden: s.endsWith('-boton'), textContent: '', innerHTML: '', className: '', ariaBusy: null, ariaDisabled: null, listeners: {}, value: '',
  addEventListener(e, f) { els[s].listeners[e] = f; }, querySelectorAll: () => [], focus() {} });
globalThis.document = { querySelector: el, querySelectorAll: () => [], body: { dataset: { vista: 'lineas' } }, activeElement: null };
globalThis.localStorage = { getItem: () => null, setItem() {} };
const l = await import(dir + '/lineas.js');
let modo = '503', pedidas = [], ocupadaAlPedir = null;
const respuesta = (status, cuerpo, cab = {}) => ({ ok: status < 300, status, headers: { get: (k) => cab[k] ?? null }, json: async () => cuerpo });
globalThis.fetch = async (url) => {
  const g = new URL(url, 'http://x').searchParams.get('grupo'); pedidas.push(g); ocupadaAlPedir ??= { ocupada: el('#vl-cuerpo').ariaBusy, html: el('#vl-cuerpo').innerHTML };
  if (g === 'renfe' && modo !== 'ok') return modo === 'red' ? Promise.reject(new TypeError('Failed to fetch')) : respuesta(modo === '429' ? 429 : 503, {}, { 'Retry-After': '40' });
  return respuesta(200, { lineas: [{ operador: g, linea: 'L1', nombre: 'Una', grupo: g, destinos: ['A', 'B'] }] });
};
const vl = { listas: {}, detalle: null, filtro: '', favoritas: [], horarios: {} };
const lineas = l.crearLineas({ estado: { avisos: [] }, L: {}, vl, lm: { esFavorita: () => false, verLineaEnMapa() {} },
  favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} }, horarios: { htmlHorario() {}, pintarHorario() {}, activarHorario() {} },
  verGrupo: (g) => g === 'dbus' || g === 'renfe', fuera: { abrirVista() {}, htmlEstacionesBici: () => '', hayEstacionesBici: () => true, cargarEstacionesBici() {} } });
const nota = () => ({ texto: el('#vl-fallo-texto').textContent, boton: !el('#vl-fallo-boton').hidden, desactivado: el('#vl-fallo-boton').ariaDisabled,
  ocupada: el('#vl-cuerpo').ariaBusy, dbus: el('#vl-cuerpo').innerHTML.includes('data-operador="dbus"') });
const r = {};
await lineas.cargarLineas(); r.carga = ocupadaAlPedir; r.fallo = { ...nota(), pedidas: [...pedidas] };
modo = '429'; pedidas = []; await lineas.cargarLineas(); r.saturado = { ...nota(), pedidas: [...pedidas] };
modo = 'ok'; pedidas = []; await el('#vl-fallo-boton').listeners.click(); await new Promise((res) => setTimeout(res, 10));
r.pulsarEnEspera = { pedidas: [...pedidas] };
el('#vl-fallo-boton').ariaDisabled = 'false';
await el('#vl-fallo-boton').listeners.click(); await new Promise((res) => setTimeout(res, 10)); r.reintento = { ...nota(), pedidas: [...pedidas] };
console.log(JSON.stringify(r));
process.exit(0);
"""


class TestLineasFallos140(unittest.TestCase):
    """#140: Líneas enseña un esqueleto mientras carga; si un transporte falla, la nota dice por qué y «Reintentar» pide solo ese."""

    _salida = None

    @property
    def s(self):
        if TestLineasFallos140._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar lineas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'lineas.mjs'
                guion.write_text(HARNES_LINEAS_FALLOS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestLineasFallos140._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestLineasFallos140._salida

    def test_mientras_carga_esqueleto_ocupado(self):
        self.assertEqual(self.s['carga']['ocupada'], 'true')
        self.assertIn('class="esqueleto"', self.s['carga']['html'], 'filas grises, no «Cargando líneas…» suelto')

    def test_un_fallo_del_servidor_se_dice_y_lo_que_llego_se_ve(self):
        f = self.s['fallo']
        self.assertEqual((f['texto'], f['boton'], f['ocupada'], f['dbus']), ('El servidor no responde.', True, 'false', True))
        self.assertEqual(sorted(f['pedidas']), ['dbus', 'renfe'])

    def test_un_429_desactiva_reintentar_y_solo_se_pide_lo_que_falta(self):
        s = self.s['saturado']
        self.assertEqual(s['pedidas'], ['renfe'], 'Dbus ya estaba: no se vuelve a pedir')
        self.assertEqual((s['texto'], s['desactivado']), ('Servidor ocupado, prueba en 40\u00a0s.', 'true'))
        self.assertEqual(self.s['pulsarEnEspera']['pedidas'], [], 'desactivado no pide')

    def test_reintentar_pide_lo_que_falta_y_la_nota_se_va(self):
        r = self.s['reintento']
        self.assertEqual(r['pedidas'], ['renfe'])
        self.assertEqual((r['texto'], r['boton']), ('', False))


# util.js son funciones puras: se importan desde Node tal cual (sin DOM ni Leaflet) y se comprueba lo que devuelven.
HARNES_UTIL = r"""
const u = await import(process.argv[2] + '/util.js');
const r = { esc: u.esc(`<a href="x" t='y'>&</a>`), escNulo: [u.esc(null), u.esc(undefined), u.esc(0)],
  color: [u.color('8'), u.color('E5') === u.color('E5'), u.PALETA.includes(u.color('E5')), u.PALETA.includes(u.color(12))],
  metros: [u.metros(null), u.metros(0), u.metros(94), u.metros(1000), u.metros(1500), u.metros(12345)],
  mmss: [u.mmss(0), u.mmss(75), u.mmss(-75), u.mmss(3599.6)],
  sinTildes: [u.sinTildes('  Añorga-Txiki ÁÉÍ '), u.sinTildes(null)],
  largo: [u.largoVehiculo('bus', 10), u.largoVehiculo('bus', 16), u.largoVehiculo('bus', 22), u.largoVehiculo('tren', 17.5)],
  distM: [u.distM([43, -2], [43, -2]), Math.round(u.distM([43, -2], [43.001, -2]))],
  rumboTren: [u.rumboTren({}), u.rumboTren({ hacia_siguiente: [[43, -2]] }), u.rumboTren({ hacia_siguiente: [[43, -2], [43.00001, -2]] }),
    Math.round(u.rumboTren({ hacia_siguiente: [[43, -2], [43, -1.99]] })), Math.round(u.rumboTren({ hacia_siguiente: [[43, -2], [42.99, -2]] }))] };
const rec = { puntos: [[43, -2], [43, -1.99], [43.01, -1.99]], acum: [0, 1000, 2000] };
r.puntoEn = [u.puntoEn(rec, -5), u.puntoEn(rec, 500), u.puntoEn(rec, 1500), u.puntoEn(rec, 9999)];
r.rumboEn = [Math.round(u.rumboEn(rec, 500)), Math.round(u.rumboEn(rec, 1500))];
r.tramo = u.tramoEntre(rec, 500, 1500);
r.extremos = ['origen', 'destino', 'otro'].map((p) => u.svgExtremo?.(p) ?? null);
console.log(JSON.stringify(r));
"""


HARNES_ESTADO = r"""
const e = await import(process.argv[2] + '/estado.js');
const L = { layerGroup: () => 'capa' };
const guardado = (v) => ({ getItem: (k) => (k === 'mapa-buses.estimacion' ? v : null) });
const a = e.crearEstado(new URLSearchParams('lineas=A,,B'), L, guardado(null));
const b = e.crearEstado(new URLSearchParams(''), L, guardado('no'));
console.log(JSON.stringify({ sel: [...a.seleccion], vacia: b.seleccion.size, est: [a.verEstimacion, b.verEstimacion],
  capa: a.capaCerca, tab: a.tab, propios: a.marcadores !== b.marcadores && a.capasLinea !== b.capasLinea,
  refresco: [e.REFRESCO_MS, e.REFRESCO_CERCA_MS] }));
"""


HARNES_INFORMACION = r"""
// DOM mínimo: <html data-idioma> y tres botones con data-idioma; solo los botones deben recibir marca y clic
const mk = (id, idioma) => { const a = {}, l = {}; return { id, dataset: idioma ? { idioma } : {}, attrs: a, listeners: l, hidden: true, textContent: '',
  setAttribute: (k, v) => { a[k] = String(v); }, addEventListener: (t, f) => { (l[t] ||= []).push(f); }, click() { (l.click || []).forEach((f) => f({ target: this, stopPropagation() {}, preventDefault() {} })); },
  contains: () => false, focus() {}, querySelector: () => null, classList: { contains: () => false, toggle: () => false } }; };
const html = mk('html', 'es'), botones = ['eu', 'es', 'en'].map((c) => mk(null, c));
const porId = { 'info-volver': mk('info-volver'), 'texto-grande': mk('texto-grande'), 'idioma-codigo': mk('idioma-codigo'), 'btn-idioma': mk('btn-idioma'), 'menu-idioma': mk('menu-idioma') };
const llamadas = [];
globalThis.idioma = 'es'; globalThis.IDIOMAS = { eu: 'Euskara', es: 'Castellano', en: 'English' };
globalThis.traducirPagina = () => {}; globalThis.t = (s) => s; globalThis.cambiarIdioma = (c) => llamadas.push(c); globalThis.localStorage = { setItem() {} };
html.classList = { contains: () => false, toggle: () => false };
globalThis.document = { documentElement: html, activeElement: null, addEventListener() {},
  querySelector: (sel) => porId[sel.slice(1)],
  querySelectorAll: (sel) => (sel === 'button[data-idioma]' ? botones : sel === '[data-idioma]' ? [html, ...botones] : []) };
const m = await import(process.argv[2] + '/informacion.js');
m.iniciarInformacion({ abrirVista() {} });
html.click();
botones[0].click();
console.log(JSON.stringify({ htmlMarca: html.attrs['aria-current'] ?? null, marcados: botones.map((b) => b.attrs['aria-current'] ?? null), llamadas }));
"""


class TestDatosYFuentes312(unittest.TestCase):
    """#312 (Premios Open Data Euskadi, a1 y f2): Información dice de dónde sale cada dato, con qué licencia y su enlace, en las
    tres lenguas; el pie del mapa nombra Open Data Euskadi y Moveuskadi (no solo Dbus) y lleva a esa sección."""

    MOVEUSKADI = ('https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-'
                  'horarios-paradas-calendario-tarifas-etc/')

    def fuentes(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        info = html.split('id="vista-info"')[1].split('</section>')[0]
        return info, {re.search(r'href="([^"]+)"', li).group(1): li
                      for li in re.findall(r'<li>(.*?)</li>', info.split('<ul class="info-fuentes">')[1].split('</ul>')[0])}

    def test_cada_fuente_con_lo_que_aporta_su_licencia_y_su_enlace_en_tres_lenguas(self):
        info, fuentes = self.fuentes()
        titulo = re.search(r'<h2 id="info-datos" tabindex="-1">(.*?)</h2>', info)
        self.assertIsNotNone(titulo, 'la sección «Datos y fuentes» tiene un ancla para el pie del mapa')
        for idioma, texto in (('es', 'Datos y fuentes'), ('eu', 'Datuak eta iturriak'), ('en', 'Data and sources')):
            self.assertIn(f'<span lang="{idioma}">{texto}</span>', titulo.group(1))
        licencia = {'es': 'Licencia CC BY 4.0', 'eu': 'CC BY 4.0 lizentzia', 'en': 'Licence CC BY 4.0'}
        esperado = {
            self.MOVEUSKADI: licencia,                    # comprobada en su ficha de Open Data Euskadi
            'https://data.renfe.com/': licencia,          # conjuntos de gtfsrt.renfe.com en Renfe Data: CC-BY-4.0
            'https://www.dbizi.eus/': {'es': 'Licencia sin confirmar', 'eu': 'Lizentzia baieztatu gabe', 'en': 'Licence not confirmed'},
            'https://dbus.eus/es/category/avisos/': {'es': 'No son datos abiertos', 'eu': 'Ez dira datu irekiak', 'en': 'Not open data'},
            'https://www.openstreetmap.org/copyright': {'es': 'Licencia ODbL', 'eu': 'ODbL lizentzia', 'en': 'Licence ODbL'},
            'https://openfreemap.org': {'es': 'OpenStreetMap (ODbL)', 'eu': 'OpenStreetMap-eko datuekin (ODbL)', 'en': 'OpenStreetMap data (ODbL)'},
        }
        for url, textos in esperado.items():
            self.assertIn(url, fuentes, f'falta la fuente {url}')
            li = fuentes[url]
            for idioma, texto in textos.items():
                trozo = re.search(f'<span lang="{idioma}">— ([^<]+)</span>', li)
                self.assertIsNotNone(trozo, f'{url}: sin texto en {idioma}')
                self.assertIn(texto, trozo.group(1), f'{url} ({idioma})')
                self.assertGreater(len(trozo.group(1).split('.')[0]), 15, f'{url} ({idioma}): dice qué aporta')
        for li in fuentes.values():
            for a in re.findall(r'<a [^>]*>', li):
                self.assertRegex(a, r'href="https://[^"]+" target="_blank" rel="noopener"', 'enlaces externos en pestaña nueva')
        self.assertNotIn('Fuentes y licencias', info, 'un solo título para las fuentes')

    def test_el_pie_del_mapa_nombra_el_catalogo_y_lleva_a_datos_y_fuentes(self):
        mapa = (FRONTAL / 'mapa.js').read_text(encoding='utf-8')
        i18n = texto_i18n()
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn("`<a href=\"#\" data-info>${t('Datos de Open Data Euskadi · Moveuskadi')}</a>`", mapa)
        self.assertIn('addAttribution(credito', mapa)
        self.assertIn("'Datos de Open Data Euskadi · Moveuskadi': 'Open Data Euskadiren datuak · Moveuskadi'", i18n)
        self.assertIn("'Datos de Open Data Euskadi · Moveuskadi': 'Data from Open Data Euskadi · Moveuskadi'", i18n)
        self.assertIn("getElementById('info-datos')", mapa, 'el enlace lleva a la sección, no al principio de Información')
        self.assertIn('>Open Data Euskadi · Moveuskadi</a>', html.split('class="atribucion"')[1].split('</p>')[0])
        for viejo in ('Datos: operadores', 'Dbus / Open Data Euskadi'):
            for nombre, texto in (('mapa.js', mapa), ('i18n.js', i18n), ('index.html', html)):
                self.assertNotIn(viejo, texto, f'{nombre}: queda el pie antiguo «{viejo}»')


class TestParaQueSirve331(unittest.TestCase):
    """#331 (Premios, a3 y a2): «Para qué sirve» en Información, en las tres lenguas, enlaza con las metas 11.2 y 16.10 de los ODS
    y solo dice hechos comprobables: qué transporte cubre, gratis y sin cuenta, sin ubicación, datos abiertos, tres lenguas, texto y
    botones grandes. Sin cifras inventadas ni cómo se prueba (#444: eso no es para quien usa la app)."""

    TITULO = {'es': 'Para qué sirve', 'eu': 'Zertarako balio du', 'en': 'What it is for'}
    HECHOS = {
        'es': ('Dbus', 'Lurraldebus', 'Euskotren', 'Renfe', 'urbanos', 'dBizi', 'gratis', 'no pide cuenta', 'sin compartir tu ubicación',
               'euskera, castellano e inglés', 'texto grande', 'contribuye a dos metas', 'fáciles de tocar', 'datos abiertos', 'Datos y fuentes'),
        'eu': ('Dbus', 'Lurraldebus', 'Euskotren', 'Renfe', 'hiri-autobusak', 'dBizi', 'Doakoa', 'ez du konturik', 'kokapena partekatu gabe',
               'Euskaraz, gaztelaniaz eta ingelesez', 'testu handia', 'laguntzen du', 'botoi handiak ditu, ukitzeko errazak', 'datu irekiak', 'Datuak eta iturriak'),
        'en': ('Dbus', 'Lurraldebus', 'Euskotren', 'Renfe', 'town buses', 'dBizi', 'free', 'no account', 'without sharing your location',
               'Basque, Spanish and English', 'large text', 'In this way it contributes to', 'easy to tap', 'open public transport data', 'Data and sources'),
    }

    def bloque(self, idioma):
        info = (FRONTAL / 'index.html').read_text(encoding='utf-8').split('id="vista-info"')[1].split('</section>')[0]
        return info.split(f'<div lang="{idioma}">')[1].split('</div>')[0]

    def test_para_que_sirve_en_tres_lenguas_con_hechos_y_las_metas_de_los_ods(self):
        for idioma in ('es', 'eu', 'en'):
            div = self.bloque(idioma)
            self.assertIn(f'<h2>{self.TITULO[idioma]}</h2>', div, idioma)
            seccion = div.split(f'<h2>{self.TITULO[idioma]}</h2>')[1].split('<h2>')[0]
            for hecho in self.HECHOS[idioma]:
                self.assertIn(hecho, seccion, f'{idioma}: falta «{hecho}»')
            base = 'https://www.un.org/sustainabledevelopment/' + ('' if idioma == 'en' else 'es/')
            self.assertIn(f'<a href="{base}cities/" target="_blank" rel="noopener">11.2</a>', seccion, idioma)
            self.assertIn(f'<a href="{base}peace-justice/" target="_blank" rel="noopener">16.10</a>', seccion, idioma)
            texto = re.sub(r'<[^>]+>', ' ', seccion).replace('un.org', '')
            self.assertEqual(set(re.findall(r'\d+(?:\.\d+)*', texto)) - {'11.2', '16.10'}, set(),
                             f'{idioma}: ninguna cifra que no se pueda comprobar')
            # Sobre el proyecto nombra el catálogo, arriba (probador de #312); desde el 20/12 (#444) es el primer apartado
            sobre = div.split('<h2>')[1]
            for nombre in ('Open Data Euskadi', 'Moveuskadi'):
                self.assertIn(nombre, sobre, idioma)
            self.assertLess(div.index('Open Data Euskadi'), div.index(f'<h2>{self.TITULO[idioma]}</h2>'))

    def test_enlaces_de_datos_y_fuentes_sin_separar_las_lineas(self):
        # Probador de #312: con `min-height: 44px` en los enlaces cada línea con enlace se separaba de las demás. El toque sigue
        # midiendo 44 px (relleno que el margen negativo devuelve; lo mide el humo). Probador de #382: `li { min-height: 44px }`
        # dejaba una línea en blanco bajo las fuentes de una sola línea; la separación entre fuentes es un margen igual (el humo
        # mide que todos los huecos sean iguales)
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        reglas = ' '.join(re.findall(r'\.info-fuentes a \{([^}]*)\}', css))
        self.assertNotIn('min-height', reglas)
        self.assertIn('padding: 11px 6px; margin: -11px -6px;', reglas)
        self.assertNotRegex(css, r'\.info-fuentes li[^{]*\{[^}]*min-height', 'una altura mínima deja huecos según las líneas')
        self.assertIn('.info-fuentes li + li { margin-top: 22px; }', css)


class TestInformacionJs(unittest.TestCase):
    """L1 (#162, Q28 b): el idioma se marca y se cambia solo desde los botones, no desde <html data-idioma>."""

    def test_solo_los_botones_de_idioma_reciben_marca_y_clic(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar informacion.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'informacion.mjs'
            guion.write_text(HARNES_INFORMACION, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertIsNone(s['htmlMarca'], '<html> no recibe aria-current')
        self.assertEqual(s['marcados'], [None, 'true', None], 'solo el botón del idioma vigente queda marcado')
        self.assertEqual(s['llamadas'], ['eu'], 'un clic fuera de la fila no llama a cambiarIdioma; el del botón, sí')


class TestEstadoJs(unittest.TestCase):
    """R1 (#117): el estado inicial vive en estado.js y se prueba sin navegador."""

    def test_estado_inicial(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar estado.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'estado.mjs'
            guion.write_text(HARNES_ESTADO, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(s['sel'], ['A', 'B'], 'las líneas de la dirección, sin vacías')
        self.assertEqual(s['vacia'], 0, 'sin ?lineas, selección vacía (todas con GPS)')
        self.assertEqual(s['est'], [True, False], 'estimada por defecto; «no» en el almacén la desactiva')
        self.assertEqual((s['capa'], s['tab'], s['propios']), ('capa', 'buses', True))
        self.assertEqual(s['refresco'], [15000, 20000])


HARNES_MAPA = r"""
const m = await import(process.argv[2] + '/mapa.js');
const estilo = { sources: { a: 1 }, layers: [{ id: 'x', 'source-layer': 'water' }, { id: 'p', 'source-layer': 'poi' }, { id: 'q', 'source-layer': 'poi_label' }, { id: 'n' }] };
const limpio = m.sinComercios(estilo);
console.log(JSON.stringify({ capas: limpio.layers.map((c) => c.id), original: estilo.layers.length, fuentes: limpio.sources,
  url: [m.urlEstilo('claro'), m.urlEstilo('rara'), m.urlEstilo(null)], panes: m.PANES }));
"""


class TestMapaJs(unittest.TestCase):
    """R1 (#117): el mapa vive en mapa.js; sus funciones puras se prueban sin navegador."""

    def test_funciones_puras(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar mapa.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'mapa.mjs'
            guion.write_text(HARNES_MAPA, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(s['capas'], ['x', 'n'], 'sin las capas de comercios (poi*); las sin source-layer se conservan')
        self.assertEqual(s['original'], 4, 'no modifica el estilo recibido')
        self.assertEqual(s['fuentes'], {'a': 1})
        self.assertEqual(s['url'][1], s['url'][2], 'un fondo desconocido o ausente es «color»')
        self.assertIn('positron', s['url'][0])
        self.assertIn('liberty', s['url'][1])
        p = s['panes']
        self.assertEqual(sorted(p, key=p.get), ['bidegorris', 'paradas', 'tramos', 'lineaSel'], 'orden de apilado')

    def test_modulos_sin_ciclos_de_imports_y_cortos(self):
        # Recorre los módulos reales del frontend: un ciclo entre ellos rompería la carga en el navegador
        grafo = {}
        for f in FRONTAL.glob('*.js'):
            js = f.read_text(encoding='utf-8')
            grafo[f.name] = [Path(r).name for r in re.findall(r"^\s*(?:import|export)\b[^;'\"]*?from\s*['\"](\./[^'\"]+)['\"]|^\s*import\s*['\"](\./[^'\"]+)['\"]", js, re.M) for r in [r[0] or r[1]]]
            # app.js es solo arranque y enlace de módulos: tope propio, más bajo (ver LEEME.md)
            self.assertLessEqual(len(js.splitlines()), 300 if f.name == 'app.js' else 400, f'{f.name} pasa de su tope de líneas')
        for modulo in ('mapa.js', 'datos.js', 'movimiento.js', 'buses.js', 'lineasmapa.js', 'favoritas.js', 'horarios.js', 'lineas.js', 'bici.js', 'operadores.js', 'bienvenida.js', 'hoja.js', 'trazados.js'):
            self.assertIn(modulo, grafo['app.js'])
        estado = {}

        def visitar(n, ruta):
            self.assertNotEqual(estado.get(n), 1, f"ciclo de imports: {' -> '.join(ruta + [n])}")
            if estado.get(n) == 2:
                return
            estado[n] = 1
            for v in grafo.get(n, []):
                self.assertIn(v, grafo, f'{n} importa {v}, que no existe')
                visitar(v, ruta + [n])
            estado[n] = 2
        for n in grafo:
            visitar(n, [])


HARNES_BUSES = r"""
const d = await import(process.argv[2] + '/datos.js');
const m = await import(process.argv[2] + '/movimiento.js');
const b = await import(process.argv[2] + '/buses.js');
const tr = (k, p) => (p ? k.replace(/\{(\w+)\}/g, (_, x) => p[x]) : k);
const sim = { modo: 'simulacion', etiqueta: 'Simulación con lunes', ritmo: 10, reloj_utc: '2026-12-01T10:00:00Z', fuentes: {}, gtfs: { disponible: true } };
const base = { modo: 'directo', fuentes: { Posiciones: { estado: 'ok' }, Previsiones: { estado: 'error' } }, gtfs: { disponible: true } };
const marcador = (n) => ({ simulacion: { vuelta: 2, marcador: { pendientes: 4, total: { gps: { n, error_medio_s: 30, dentro_2min: 0.8 }, dbus: { n, error_medio_s: 70, dentro_2min: 0.5 },
  horario: { n, error_medio_s: 200, dentro_2min: 0.1 } }, antelacion: {}, ultimos: [{ linea: 'E5', parada: 'X', real: '2026-12-01T10:00:00Z', antelacion_min: 5, errores: { gps: 10, dbus: -70, horario: 200 } }] } } });
const dec = (a, sh, o) => m.objetivoNuevo(a, sh, o);
const paso = (falta, dt) => m.pasoM(falta, dt);
let acumulado = 0, tiempo = 0;
while (300 - acumulado > 0.3) { acumulado += paso(300 - acumulado, 1 / 60); tiempo += 1 / 60; }
console.log(JSON.stringify({
  reloj: [d.relojDe(null, 0, 0, 777), d.relojDe({ reloj_utc: '2026-12-01T10:00:00Z' }, 1000, 3000, 0) - Date.parse('2026-12-01T10:00:00Z'),
    d.relojDe({ reloj_utc: '2026-12-01T10:00:00Z', ritmo: 10 }, 1000, 3000, 0) - Date.parse('2026-12-01T10:00:00Z')],
  antiguo: [d.esAntiguoPor(301, null), d.esAntiguoPor(300, null), d.esAntiguoPor(61, { umbral_antiguo_s: 60 })],
  hace: [d.haceTexto(30, tr), d.haceTexto(120, tr), d.haceTexto(7300, tr)],
  modos: [d.avisosModo(null, 'caído', 0, tr), d.avisosModo(sim, null, Date.parse('2026-12-01T10:00:00Z'), tr).avisos[0],
    d.avisosModo({ ...base, modo: 'muestra' }, null, 0, tr).avisos, d.avisosModo({ ...base, fuentes: { Posiciones: { estado: 'error' } } }, null, 0, tr),
    d.avisosModo({ ...base, gtfs: { disponible: false } }, null, 0, tr)],
  marcador: [d.htmlMarcador(marcador(0)).includes('4 previsiones esperando'), d.htmlMarcador(marcador(12)).includes('12 llegadas comparadas'),
    d.htmlMarcador(marcador(12)).includes('vuelta 2'), d.htmlMarcador(marcador(12)).includes('Nuestra previsión')],
  paso: [paso(0.2, 1 / 60), paso(1000, 1 / 60), paso(0.5, 1), Math.round(tiempo)],
  giro: [m.giroSinVueltas(null, 20), m.giroSinVueltas(350, 10), m.giroSinVueltas(10, 350), m.giroSinVueltas(90, 100)],
  objetivo: [dec(null, 'S', 10), dec({ shape: 'S', m: 500, t: 500 }, 'T', 510), dec({ shape: 'S', m: 500, t: 500 }, 'S', 340),
    dec({ shape: 'S', m: 500, t: 500 }, 'S', 3600), dec({ shape: 'S', m: 500, t: 500 }, 'S', 400), dec({ shape: 'S', m: 500, t: 500 }, 'S', 900)],
  rumbo: [b.rumboDibujado({ anim: { rot: 0 } }, { rumbo: 90, estimado: { rumbo: 45 } }), b.rumboDibujado({ anim: null }, { rumbo: 90, estimado: { rumbo: 45 } }),
    b.rumboDibujado(null, { rumbo: 90 })],
  html: [b.htmlBus({ linea: 'E5', rumbo: null }, false).includes('sin-rumbo'), b.htmlBus({ linea: '<b>', rumbo: 90 }, true).includes('&lt;b&gt;'),
    b.htmlBus({ linea: '8', rumbo: 90 }, true).includes('bus2 antiguo'), b.flechaMini(null, '#000'), b.imgVehiculo('renfe').includes('vehiculos/renfe.webp')],
}));
"""


class TestBusesJs(unittest.TestCase):
    """R1 (#117): datos.js, movimiento.js y buses.js; lo puro se prueba sin navegador."""

    _salida = None

    @property
    def s(self):
        if TestBusesJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar los módulos (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'buses.mjs'
                guion.write_text(HARNES_BUSES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestBusesJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestBusesJs._salida

    def test_reloj_corre_al_ritmo_de_la_repeticion(self):
        sin_datos, directo, x10 = self.s['reloj']
        self.assertEqual(sin_datos, 777, 'sin datos, la hora del móvil')
        self.assertEqual(directo, 2000, 'en directo, lo transcurrido desde que llegaron los datos')
        self.assertEqual(x10, 20000, 'en repetición ×10, diez veces más deprisa')

    def test_posicion_antigua_y_hace(self):
        self.assertEqual(self.s['antiguo'], [True, False, True], 'umbral de 300 s salvo que el servidor diga otro')
        self.assertEqual(self.s['hace'], ['hace <1 min', 'hace 2 min', 'hace 2 h'])

    def test_aviso_de_modo(self):
        caido, simulacion, muestra, sin_fuentes, sin_gtfs = self.s['modos']
        self.assertEqual(caido, {'avisos': ['caído'], 'grave': True})
        self.assertEqual(simulacion, 'Buses del mapa grabados el mar. 01/12 a las 11:00 (×10)', 'el día y la hora, los del reloj de la grabación (#317)')
        self.assertEqual(muestra, ['MUESTRA DE PRUEBA · datos inventados'])
        self.assertEqual(sin_fuentes, {'avisos': ['Sin datos nuevos, el servicio de posiciones no responde'], 'grave': True},
                         '«Previsiones» no cuenta: solo las fuentes de posición')
        self.assertEqual(sin_gtfs, {'avisos': ['Sin recorridos, solo posiciones'], 'grave': False})

    def test_marcador_de_la_repeticion(self):
        self.assertEqual(self.s['marcador'], [True, True, True, True],
                         'sin llegadas puntuadas, el texto de espera; con ellas, la tabla y la vuelta')

    def test_el_bus_persigue_su_objetivo_sin_saltar_ni_pasarse(self):
        corto, lejos, resto, segundos = self.s['paso']
        self.assertEqual(corto, 0, 'a menos de 0,3 m se da por llegado')
        self.assertAlmostEqual(lejos, 22 / 60, places=6, msg='tope de velocidad (22 m/s)')
        self.assertEqual(resto, 0.5, 'nunca avanza más de lo que falta: no inventa recorrido')
        self.assertGreater(segundos, 10, '300 m de corrección se reparten en más de 10 s')

    def test_giro_sin_vueltas_de_360(self):
        self.assertEqual(self.s['giro'], [20, 370, -10, 100])

    def test_cuando_se_reinicia_la_animacion(self):
        sin_anim, otro_viaje, atras, salto, poco_atras, adelante = self.s['objetivo']
        self.assertEqual([sin_anim, otro_viaje, atras, salto], ['reiniciar'] * 4)
        self.assertEqual([poco_atras, adelante], ['seguir', 'seguir'], 'un retroceso corto no echa al bus hacia atrás: espera')

    def test_rumbo_dibujado_y_html_del_bus(self):
        self.assertEqual(self.s['rumbo'], [0, 45, 90], 'el de la calle si se anima; si no, el estimado; si no, el del GPS')
        sin_rumbo, escapado, antiguo, flecha, imagen = self.s['html']
        self.assertEqual((sin_rumbo, escapado, antiguo, flecha, imagen), (True, True, True, '', True))


HARNES_PLAN = r"""
const m = await import(process.argv[2] + '/movimiento.js');
const S = 'S', FPS = 60;
// Plan de 31 metros (paso 1 s) a partir de una lista de velocidades por segundo (m/s)
const plan = (m0, vel) => { const x = [m0]; for (let i = 0; i < 30; i++) x.push(Math.round((x[i] + vel(i)) * 10) / 10); return { paso_s: 1, metros: x }; };
const v9 = () => 9, conPausa = (i) => (i >= 10 && i < 15 ? 0 : 9);
// Película: respuestas [{t (s), plan?, objetivo?, ritmo?}] y fotogramas a 60 por segundo, como pintar() y animar()
// `sueltos`: verdadero/falso, o una función del segundo (cambio de zoom). `colocaciones`: veces que se llama a colocar()
// (recolocado al llegar la respuesta o avanzar() que se mueve), contadas entre una respuesta y la siguiente
function pelicula(resp, T, sueltos = true) {
  let a = null, colocados = 0; const pos = [], porSeg = [], colocaciones = [];
  const pend = resp.slice();
  for (let k = 0; k <= T * FPS; k++) {
    const ahora = (k * 1000) / FPS;
    while (pend.length && pend[0].t * 1000 <= ahora + 1e-6) {
      const r = pend.shift(), t0 = r.t * 1000;
      const u = m.actualizarAnim(a, { shape: S, r: {}, objetivo: r.objetivo ?? r.plan?.metros[0], plan: r.plan, t0, ritmo: r.ritmo, ahora });
      a = u.anim; colocaciones.push(0); if (u.colocar) { colocados++; colocaciones[colocaciones.length - 1]++; }
    }
    const suelto = typeof sueltos === 'function' ? sueltos(ahora / 1000) : sueltos;
    if (a && k > 0 && m.avanzar(a, ahora, 1 / FPS, suelto)) colocaciones[colocaciones.length - 1]++;
    pos.push(a ? a.m : null);
    if (k % FPS === 0) porSeg.push(a ? a.m : null);
  }
  const vel = porSeg.slice(1).map((x, i) => Math.round((x - porSeg[i]) * 100) / 100);
  const pasos = pos.slice(1).map((x, i) => x - pos[i]);
  return { vel, porSeg, fin: Math.round(pos[pos.length - 1] * 10) / 10, maxPaso: Math.max(...pasos) * FPS, minPaso: Math.min(...pasos), colocados, colocaciones };
}
const p1 = plan(1000, conPausa);
const enMarcha = pelicula([{ t: 0, plan: p1 }], 30);
const fin = pelicula([{ t: 0, plan: p1 }], 40);
// Plan nuevo a los 12,3 s: 15 m por delante de lo dibujado, o 40 m por detrás
const dibujadoA = (t) => { let a = null; const u = m.actualizarAnim(a, { shape: S, r: {}, objetivo: 1000, plan: p1, t0: 0, ritmo: 1, ahora: 0 }); a = u.anim;
  for (let k = 1; k <= t * FPS; k++) m.avanzar(a, (k * 1000) / FPS, 1 / FPS, true); return a.m; };
const mE = dibujadoA(12.3);
const delante = pelicula([{ t: 0, plan: p1 }, { t: 12.3, plan: plan(mE + 15, v9) }], 30);
const detras = pelicula([{ t: 0, plan: p1 }, { t: 12.3, plan: plan(mE - 40, v9) }], 30);
const x10 = pelicula([{ t: 0, plan: plan(1000, v9), ritmo: 10 }], 4);
const x10a1s = pelicula([{ t: 0, plan: plan(1000, v9), ritmo: 10 }], 1);
const recolocaAtras = pelicula([{ t: 0, plan: p1 }, { t: 5, plan: plan(800, v9) }], 6);
const recolocaLejos = pelicula([{ t: 0, plan: p1 }, { t: 5, plan: plan(5000, v9) }], 6);
// Repintado con la misma respuesta (mismo t0): el plan en curso sigue igual
const r0 = m.actualizarAnim(null, { shape: S, r: {}, objetivo: 1000, plan: p1, t0: 0, ritmo: 1, ahora: 0 }).anim;
for (let k = 1; k <= 5 * FPS; k++) m.avanzar(r0, (k * 1000) / FPS, 1 / FPS, true);
const antes = { m: r0.m, plan: r0.plan };
const r1 = m.actualizarAnim(r0, { shape: S, r: {}, objetivo: 1000, plan: p1, t0: 0, ritmo: 1, ahora: 5000 });
// Sin plan: la persecución de siempre (pasoM), y un plan roto cuenta como sin plan
const sinPlan = pelicula([{ t: 0, objetivo: 1000 }, { t: 1, objetivo: 1300 }], 4);
let ref = 1000; for (let k = 0; k <= 3 * FPS; k++) ref += m.pasoM(1300 - ref, 1 / FPS);
const roto = m.actualizarAnim(null, { shape: S, r: {}, objetivo: 1000, plan: { paso_s: 1, metros: [1000, null] }, t0: 0, ritmo: 1, ahora: 0 }).anim;
// Burbuja con dos respuestas (a los 0 y 15 s), y una que se suelta (zoom) a los 7 s, a mitad del plan
const burbuja = pelicula([{ t: 0, plan: p1 }, { t: 15, plan: plan(1100, v9) }], 30, false);
const soltarse = pelicula([{ t: 0, plan: plan(1000, v9) }], 20, (s) => s >= 7);
const soltarseEn8 = (() => { const p = plan(1000, v9); return p.metros[8]; })();
const a0 = { m: 1050, t: 1050, plan: m.crearPlan(p1, 0, 1) };
// Respuesta guardada 0,8 s en el servidor (plan.edad_s): al llegar, el bus empieza en el punto del plan de 0,8 s
const conEdad = m.actualizarAnim(null, { shape: S, r: {}, objetivo: 1000, plan: plan(1000, v9), t0: 5000, ritmo: 1, edad: 0.8, ahora: 5000 }).anim;
const conEdadX10 = m.actualizarAnim(null, { shape: S, r: {}, objetivo: 1000, plan: plan(1000, v9), t0: 5000, ritmo: 10, edad: 0.8, ahora: 5000 }).anim;
const sinEdad = m.actualizarAnim(null, { shape: S, r: {}, objetivo: 1000, plan: plan(1000, v9), t0: 5000, ritmo: 1, ahora: 5000 }).anim;
const edadRota = m.actualizarAnim(null, { shape: S, r: {}, objetivo: 1000, plan: plan(1000, v9), t0: 5000, ritmo: 1, edad: -3, ahora: 5000 }).anim;
const repintaEdad = m.actualizarAnim(conEdad, { shape: S, r: {}, objetivo: 1000, plan: plan(1000, v9), t0: 5000, ritmo: 1, edad: 0.8, ahora: 6000 });
console.log(JSON.stringify({
  enMarcha: { vel: enMarcha.vel, plan: p1.metros.slice(1).map((x, i) => Math.round((x - p1.metros[i]) * 100) / 100), maxPaso: enMarcha.maxPaso, minPaso: enMarcha.minPaso },
  fin: [fin.fin, p1.metros[30]],
  delante: { vel: delante.vel, maxPaso: delante.maxPaso, minPaso: delante.minPaso, colocados: delante.colocados },
  detras: { vel: detras.vel, minPaso: detras.minPaso, colocados: detras.colocados },
  x10: [x10.fin, plan(1000, v9).metros[30], x10a1s.fin, plan(1000, v9).metros[10]],
  recoloca: [recolocaAtras.colocados, recolocaLejos.colocados],
  repintado: [r1.anim === r0, r1.anim.plan === antes.plan, r1.anim.m === antes.m, r1.colocar],
  sinPlan: [sinPlan.fin, Math.round(ref * 10) / 10, roto.plan],
  burbuja: { colocaciones: burbuja.colocaciones, vel: burbuja.vel },
  soltarse: { vel: soltarse.vel, minPaso: soltarse.minPaso, en8: soltarse.porSeg[8], plan8: soltarseEn8 },
  edad: [Math.round(conEdad.m * 10) / 10, Math.round(conEdadX10.m * 10) / 10, sinEdad.m, edadRota.m, repintaEdad.anim === conEdad && repintaEdad.anim.plan === conEdad.plan,
    Math.round(m.metrosDelPlan(conEdad.plan, 6000) * 10) / 10],
  objetivoAhora: [m.objetivoAhora(a0, 2000), m.objetivoAhora(a0, 12000), m.objetivoAhora({ m: 5, t: 9, plan: null }, 0)],
}));
"""


class TestPlanPorTiempo(unittest.TestCase):
    """#326 y orden #334: con `via.plan` el bus sigue por tiempo el plan del servidor (ficha E-2026-12-17-P2)."""

    _salida = None

    @property
    def s(self):
        if TestPlanPorTiempo._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar movimiento.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'plan.mjs'
                guion.write_text(HARNES_PLAN, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestPlanPorTiempo._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestPlanPorTiempo._salida

    def test_con_plan_avanza_seguido_a_su_velocidad_y_para_solo_donde_para_el_plan(self):
        e = self.s['enMarcha']
        for seg, (v, vp) in enumerate(zip(e['vel'], e['plan'])):
            self.assertAlmostEqual(v, vp, delta=0.3, msg=f'segundo {seg}: dibujado {v} m/s, plan {vp} m/s')
            if v < 0.5:
                self.assertEqual(vp, 0, f'segundo {seg}: parado donde el plan va en marcha')
        self.assertLessEqual(e['maxPaso'], 13.9 + 1e-6, 'nunca más de 50 km/h')
        self.assertGreaterEqual(e['minPaso'], 0, 'nunca hacia atrás')

    def test_sin_respuesta_nueva_se_queda_en_el_ultimo_punto_del_plan(self):
        dibujado, ultimo = self.s['fin']
        self.assertEqual(dibujado, ultimo)

    def test_plan_nuevo_por_delante_empalma_sin_salto(self):
        e = self.s['delante']
        self.assertEqual(e['colocados'], 1, 'solo la primera respuesta coloca el bus; la segunda empalma')
        self.assertLessEqual(e['maxPaso'], 13.9 + 1e-6, 'alcanza el plan nuevo a 50 km/h como mucho, sin saltar')
        self.assertGreaterEqual(e['minPaso'], 0)
        self.assertTrue(all(abs(v - 9) <= 0.3 for v in e['vel'][16:]), f'después sigue el plan nuevo: {e["vel"]}')

    def test_plan_nuevo_por_detras_el_bus_espera_y_no_retrocede(self):
        e = self.s['detras']
        self.assertEqual(e['colocados'], 1)
        self.assertGreaterEqual(e['minPaso'], 0, 'nunca hacia atrás')
        self.assertTrue(all(v <= 0.05 for v in e['vel'][13:16]), f'espera a que el plan lo alcance: {e["vel"]}')
        self.assertTrue(all(abs(v - 9) <= 0.3 for v in e['vel'][18:]), f'luego sigue el plan: {e["vel"]}')

    def test_recoloca_si_el_plan_queda_muy_atras_o_muy_adelante(self):
        self.assertEqual(self.s['recoloca'], [2, 2], 'más de 150 m atrás o más de 3 km adelante: sin animar')

    def test_en_la_repeticion_los_segundos_del_plan_son_de_reloj_simulado(self):
        fin, ultimo, al_segundo, a_los_10 = self.s['x10']
        self.assertEqual(fin, ultimo, 'a ×10 el plan de 30 s se recorre en 3 s')
        self.assertAlmostEqual(al_segundo, a_los_10, delta=1, msg='al segundo real, el punto de los 10 s simulados')

    def test_un_repintado_con_la_misma_respuesta_no_reinicia_el_plan(self):
        self.assertEqual(self.s['repintado'], [True, True, True, False])

    def test_sin_plan_igual_que_antes(self):
        dibujado, persecucion, roto = self.s['sinPlan']
        self.assertEqual(dibujado, persecucion, 'sin via.plan, la persecución de siempre (pasoM)')
        self.assertIsNone(roto, 'un plan mal formado se ignora')

    def test_en_la_burbuja_se_coloca_como_mucho_una_vez_por_respuesta(self):
        # Revisor (#341): con plan, la burbuja recolocaba el bus en cada fotograma (markercluster lo recreaba)
        b = self.s['burbuja']
        self.assertEqual(len(b['colocaciones']), 2)
        self.assertTrue(all(n <= 1 for n in b['colocaciones']), f'colocar() entre dos respuestas: {b["colocaciones"]}')
        self.assertTrue(all(v == 0 for v in b['vel'][:14] + b['vel'][15:]), f'quieto entre respuestas: {b["vel"]}')

    def test_al_soltarse_de_la_burbuja_sigue_el_plan_sin_saltar_atras(self):
        e = self.s['soltarse']
        self.assertGreaterEqual(e['minPaso'], 0, 'nunca hacia atrás al cambiar de zoom')
        self.assertTrue(all(v == 0 for v in e['vel'][:6]), f'en la burbuja, quieto: {e["vel"]}')
        self.assertAlmostEqual(e['en8'], e['plan8'], delta=0.5, msg='al soltarse, en el punto del plan de ese instante')
        self.assertTrue(all(abs(v - 9) <= 0.3 for v in e['vel'][8:]), f'y desde ahí lo sigue a su velocidad: {e["vel"]}')

    def test_la_edad_de_la_respuesta_adelanta_el_inicio_del_plan(self):
        # Backend guarda la respuesta 1 s (plan.edad_s): el segundo edad_s del plan es el instante en que llega
        con_edad, x10, sin_edad, edad_rota, repintado, un_segundo_despues = self.s['edad']
        self.assertEqual(con_edad, 1007.2, 'con edad_s = 0,8, el bus empieza en el punto del plan de 0,8 s (9 m/s)')
        self.assertEqual(x10, 1007.2, 'edad_s es de reloj, como los segundos del plan: vale igual a ×10')
        self.assertEqual(sin_edad, 1000, 'si no viene, vale 0')
        self.assertEqual(edad_rota, 1000, 'una edad negativa o no numérica se ignora')
        self.assertTrue(repintado, 'un repintado con la misma respuesta no rehace el plan')
        self.assertEqual(un_segundo_despues, 1016.2, 'y sigue por tiempo desde ahí')

    def test_hasta_donde_puede_llegar_ahora(self):
        self.assertEqual(self.s['objetivoAhora'], [1050, 1090, 9], 'el punto del plan de ese instante, nunca detrás de lo dibujado')


class TestUtilJs(unittest.TestCase):
    """R1 (#117): las funciones puras de app.js viven en util.js y se prueban sin navegador."""

    _salida = None

    @property
    def s(self):
        if TestUtilJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar util.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'util.mjs'
                guion.write_text(HARNES_UTIL, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestUtilJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestUtilJs._salida

    def test_esc_escapa_html_y_tolera_nulos(self):
        self.assertEqual(self.s['esc'], '&lt;a href=&quot;x&quot; t=&#39;y&#39;&gt;&amp;&lt;/a&gt;')
        self.assertEqual(self.s['escNulo'], ['', '', '0'])

    def test_color_de_linea_es_estable_y_de_la_paleta(self):
        c8, estable, en_paleta, numero = self.s['color']
        self.assertEqual(c8, '#d9480f')
        self.assertTrue(estable and en_paleta and numero)

    def test_metros_redondea_a_decenas_y_pasa_a_km_con_coma(self):
        self.assertEqual(self.s['metros'], ['', '0 m', '90 m', '1,0 km', '1,5 km', '12,3 km'])

    def test_mmss(self):
        self.assertEqual(self.s['mmss'], ['0:00', '1:15', '1:15', '60:00'])

    def test_sin_tildes_y_mayusculas(self):
        self.assertEqual(self.s['sinTildes'], ['anorga-txiki aei', ''])

    def test_largo_del_vehiculo_crece_con_el_zoom(self):
        self.assertEqual(self.s['largo'], [18, 26, 40, 54])

    def test_distancia_en_metros(self):
        self.assertEqual(self.s['distM'][0], 0)
        self.assertAlmostEqual(self.s['distM'][1], 111, delta=1)

    def test_rumbo_del_tren_solo_si_hay_camino(self):
        sin, un_punto, ruido, este, sur = self.s['rumboTren']
        self.assertIsNone(sin)
        self.assertIsNone(un_punto)
        self.assertIsNone(ruido, 'puntos a menos de ~20 m: no se sabe hacia dónde mira')
        self.assertEqual((este, sur), (90, 180))

    def test_punto_en_el_recorrido_se_queda_dentro_y_interpola(self):
        antes, medio, tramo2, despues = self.s['puntoEn']
        self.assertEqual(antes, [43, -2])
        self.assertAlmostEqual(medio[1], -1.995)
        self.assertEqual(despues, [43.01, -1.99])
        self.assertAlmostEqual(tramo2[0], 43.005)

    def test_salida_y_destino_del_viaje_se_distinguen_por_forma_y_color(self):
        # #410 (3): no solo el color. ● verde la salida (como «Desde dónde»), ■ rojo el destino (como «A dónde»); un trazo (path) en los dos
        origen, destino, otro = self.s['extremos']
        self.assertTrue(origen and destino, 'util.js da el dibujo de los extremos del viaje')
        forma = lambda svg: re.search(r'<path d="([^"]+)"', svg).group(1)
        self.assertEqual(forma(origen).count('a8 8 '), 2, f'la salida es un círculo: dos arcos ({forma(origen)})')
        self.assertRegex(forma(destino), r'^M[\d.]+ [\d.]+h[\d.]+v[\d.]+H[\d.]+z$', f'el destino es un cuadrado ({forma(destino)})')
        self.assertNotEqual(forma(origen), forma(destino))
        color = lambda svg: re.search(r'fill="(#[0-9a-f]{6})"', svg).group(1)
        self.assertEqual((color(origen), color(destino)), ('#2e7d32', '#c62828'))
        self.assertEqual(otro, origen, 'un valor raro dibuja la salida, no nada')
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        for llamada in ("'origen');", "'destino');"):
            self.assertEqual(js.count(llamada), 2, f'los extremos del viaje usan esas formas, sin opción abierta y con ella ({llamada})')
        self.assertIn('html: svgExtremo(para)', js)

    def test_rumbo_y_tramo_en_el_recorrido(self):
        self.assertEqual(self.s['rumboEn'][1], 0)
        self.assertEqual(len(self.s['tramo']), 3, 'extremos y el vértice intermedio')
        self.assertEqual(self.s['tramo'][1], [43, -1.99])



HARNES_PARADAS = r"""
const v = await import(process.argv[2] + '/vias.js');
const p = await import(process.argv[2] + '/paradas.js');
const c = await import(process.argv[2] + '/cerca.js');
const u = await import(process.argv[2] + '/util.js');
const est = (id, nombre, grupo, lat, lon) => ({ id, nombre, grupo, tipo: 'tren', lat, lon });
const agrupadas = p.agruparEstaciones([
  est('a1', 'Amara', 'euskotren', 43.3, -1.98), est('a2', 'AMARA ', 'euskotren', 43.3004, -1.98),       // andenes a ~45 m: una
  est('a3', 'Amara', 'euskotren', 43.302, -1.98), est('r1', 'Amara', 'renfe', 43.3, -1.98),            // ~220 m / otro operador: aparte
  { id: 'dbus:1', nombre: 'Amara', grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98 }, { id: 'dbus:2', nombre: 'Amara', grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98 }]);
// Una vía recta cada 25 m y otra paralela a ~5 m: una sola red; el grafo une los dos tramos y el camino va por ella
const recta = (lat0, lon0, n, dlon = 0.0003) => Array.from({ length: n }, (_, i) => [lat0, lon0 + i * dlon]);
const red = v.redDeVias([recta(43, -2, 40), recta(43.00005, -2, 40)]);
const grafo = v.grafoVias([recta(43, -2, 20), recta(43, -2 + 19 * 0.0003, 20)]);
const camino = v.caminoPorVia(grafo, [43, -2], [43, -2 + 38 * 0.0003]);
const sinCamino = v.caminoPorVia(grafo, [43, -2], [43.5, -2]);
const yo = { lat: 43.3, lon: -1.98 };
const todas = [est('x', 'Lejos', 'dbus', 43.31, -1.98), est('y', 'Cerca', 'renfe', 43.3005, -1.98), est('z', 'Oculta', 'urbano', 43.3001, -1.98)];
const ord = c.conDistancia(todas, yo, (g) => g !== 'urbano');
const sel = c.seleccionarCercanas(ord.map((x) => ({ ...x })), c.CERCA_RADIO_M, c.CERCA_MAX, c.CERCA_MIN);
console.log(JSON.stringify({
  agrupadas: agrupadas.map((e) => [e.id, e.ids]),
  red: [red.length, Math.round(red.flat().length / 10)],
  camino: [camino && camino.length > 30, camino && camino[0], sinCamino],
  fundir: Object.keys(v.fundirVias({ features: [] }, ['euskotren', 'renfe'])),
  haversine: [u.distHaversine([43, -2], [43, -2]), Math.round(u.distHaversine([43, -2], [43.001, -2]))],
  orden: [ord.map((x) => x.id), ord.map((x) => x.distancia_m), sel.dentro, sel.lista.length],
  pie: [c.minutosAPie(10), c.minutosAPie(400), c.minutosAPie(401)],
}));
"""


class TestParadasTrenesCercaJs(unittest.TestCase):
    """R1 (#117): vias.js, paradas.js y cerca.js; lo puro se prueba sin navegador."""

    _salida = None

    @property
    def s(self):
        if TestParadasTrenesCercaJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar los módulos (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'paradas.mjs'
                guion.write_text(HARNES_PARADAS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestParadasTrenesCercaJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestParadasTrenesCercaJs._salida

    def test_los_andenes_de_una_estacion_son_una_sola_marca(self):
        self.assertEqual(self.s['agrupadas'], [['a1', ['a1', 'a2']], ['a3', ['a3']], ['r1', ['r1']], ['dbus:1', None], ['dbus:2', None]],
                         'mismo operador, mismo nombre y a menos de 120 m: juntos; Dbus, siempre una marca por parada')

    def test_las_vias_paralelas_se_funden_y_el_camino_sigue_la_via(self):
        lineas, _ = self.s['red']
        self.assertEqual(lineas, 1, 'dos trazados a 5 m de distancia son una sola vía')
        hay_camino, origen, sin_camino = self.s['camino']
        self.assertTrue(hay_camino)
        self.assertEqual(origen, [43, -2])
        self.assertIsNone(sin_camino, 'si la vía no llega, no se inventa un camino en recta')
        self.assertEqual(self.s['fundir'], ['euskotren', 'renfe'])

    def test_distancia_haversine_como_la_de_leaflet(self):
        self.assertEqual(self.s['haversine'], [0, 111])

    def test_cerca_ordena_por_distancia_y_respeta_los_operadores_activos(self):
        ids, distancias, dentro, n = self.s['orden']
        self.assertEqual(ids, ['y', 'x'], 'la oculta (operador desactivado) no cuenta y la más cercana va primero')
        self.assertEqual(distancias, sorted(distancias))
        self.assertFalse(dentro, 'solo una dentro del kilómetro: salen las más cercanas')
        self.assertEqual(n, 2)
        self.assertEqual(self.s['pie'], [1, 5, 5])


HARNES_TOQUE_PARADA = r"""
const p = await import(process.argv[2] + '/paradas.js');
const c = (id, x, y) => ({ id, x, y });
const dedo = { x: 100, y: 100 };
console.log(JSON.stringify({
  radio: p.RADIO_TOQUE_PX,
  mas_cercana: p.paradaDelToque(dedo, [c('lejos', 100, 118), c('cerca', 106, 100), c('media', 100, 112)])?.id,
  al_borde: p.paradaDelToque(dedo, [c('a', 122, 100)])?.id,
  pasado_el_radio: p.paradaDelToque(dedo, [c('a', 123, 100), c('b', 100, 77)]) ?? null,
  sin_candidatos: p.paradaDelToque(dedo, []) ?? null,
  radio_propio: [p.paradaDelToque(dedo, [c('a', 130, 100)], 30)?.id, p.paradaDelToque(dedo, [c('a', 131, 100)], 30) ?? null],
  empate: [p.paradaDelToque(dedo, [c('b', 110, 100), c('a', 90, 100)])?.id, p.paradaDelToque(dedo, [c('a', 90, 100), c('b', 110, 100)])?.id],
  empate_numerico: p.paradaDelToque(dedo, [c('dbus:10', 110, 100), c('dbus:9', 90, 100)])?.id,
  datos_propios: p.paradaDelToque(dedo, [{ id: 'x', x: 101, y: 100, parada: { nombre: 'Amara' } }])?.parada.nombre,
}));
"""


class TestToqueDeParadaJs(unittest.TestCase):
    """PA1 (#165): la caja tocable de cada marca mide 44 px y gana la parada más cercana al dedo, no la que está encima."""

    _salida = None

    @property
    def s(self):
        if TestToqueDeParadaJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar paradas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'toque.mjs'
                guion.write_text(HARNES_TOQUE_PARADA, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestToqueDeParadaJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestToqueDeParadaJs._salida

    def test_gana_la_marca_mas_cercana_al_dedo(self):
        self.assertEqual(self.s['mas_cercana'], 'cerca')

    def test_el_radio_es_de_22_px_incluido_el_borde(self):
        self.assertEqual(self.s['radio'], 22)
        self.assertEqual(self.s['al_borde'], 'a', 'a 22 px justos todavía cuenta')
        self.assertIsNone(self.s['pasado_el_radio'], 'a más de 22 px el toque es del mapa')
        self.assertIsNone(self.s['sin_candidatos'])
        self.assertEqual(self.s['radio_propio'], ['a', None])

    def test_el_empate_es_determinista(self):
        self.assertEqual(self.s['empate'], ['a', 'a'], 'a igual distancia, el id menor, venga en el orden que venga')

    def test_devuelve_el_candidato_entero(self):
        self.assertEqual(self.s['datos_propios'], 'Amara')

    def test_el_empate_compara_los_ids_como_numeros(self):
        self.assertEqual(self.s['empate_numerico'], 'dbus:9', 'dbus:9 va antes que dbus:10')


HARNES_TOQUE_MARCAS = r"""
globalThis.t = (s) => s;
globalThis.window = { matchMedia: () => ({ matches: true }) };
globalThis.MouseEvent = class { constructor(tipo, o) { this.tipo = tipo; Object.assign(this, o); } };
const el = () => ({ hidden: true, innerHTML: '', offsetHeight: 200, onclick: null, dataset: {}, querySelectorAll: () => [], querySelector: () => null });
const els = {}, despachados = [], iconosDom = [];
const iconoDom = { style: { pointerEvents: '' } };
const debajo = { dispatchEvent: (e) => despachados.push([e.tipo, e.clientX, e.clientY, iconoDom.style.pointerEvents]) };
globalThis.document = { querySelector: (s) => (els[s] ||= el()), addEventListener() {}, body: { dataset: {} },
  querySelectorAll: () => [iconoDom],
  elementFromPoint: () => { despachados.push(['sin-marcas-encima', iconoDom.style.pointerEvents]); return debajo; } };
const pedidos = [];
globalThis.fetch = (url) => { pedidos.push(url); return Promise.reject(new Error('sin red')); };
const capa = () => { const ms = new Set(); return { addTo() { return this; }, remove() {}, clearLayers() { ms.clear(); }, addLayers(l) { l.forEach((m) => ms.add(m)); },
  addLayer(m) { ms.add(m); }, removeLayer(m) { ms.delete(m); }, removeLayers(l) { l.forEach((m) => ms.delete(m)); }, on() { return this; },
  hasLayer: (m) => ms.has(m), getVisibleParent: (m) => (ms.has(m) ? m : null) }; };
const iconos = [], marcadores = {};
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => { iconos.push(o); return o; }, latLng: (a, b) => [a, b],
  marker: (ll, o) => { const m = { ll, o, on(ev, f) { if (ev === 'click') m.click = f; return m; }, getLatLng: () => ll }; marcadores[o.title] = m; return m; } };
const mapa = { on() {}, getZoom: () => 17, setView() {}, panBy() {}, hasLayer: () => true,
  latLngToContainerPoint: ([lat, lon]) => ({ x: lon, y: lat }), mouseEventToContainerPoint: (e) => ({ x: e.clientX, y: e.clientY }) };
const { crearParadas } = await import(process.argv[2] + '/paradas.js');
const estado = { seleccion: new Set(), todas: [
  { id: 'dbus:1', nombre: 'A', grupo: 'dbus', tipo: 'bus', lat: 100, lon: 100 },
  { id: 'dbus:2', nombre: 'B', grupo: 'dbus', tipo: 'bus', lat: 100, lon: 112 },
  { id: 'euskotren:1', nombre: 'Estacion', grupo: 'euskotren', tipo: 'tren', lat: 300, lon: 300 }] };
const par = crearParadas({ estado, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} },
  alAbrir() {} });
par.pintarParadas();
const toque = (marca, x, y) => { pedidos.length = 0; despachados.length = 0; marcadores[marca].click({ originalEvent: { clientX: x, clientY: y } }); return [pedidos.slice(), despachados.slice()]; };
console.log(JSON.stringify({
  cajas: iconos.map((i) => [i.iconSize, i.iconAnchor]),
  // el dedo cae en la caja de A pero a 3 px del centro de B: abre B
  mas_cercana: toque('A', 110, 100)[0].map((u) => u.match(/id=([^&]*)/)[1]),
  // a 26 px de A (dentro de su caja de 44) no abre ninguna: el click pasa a lo que haya debajo, ya sin las marcas por encima
  lejano: toque('A', 100 - 19, 100 + 18).concat([iconoDom.style.pointerEvents]),
  estacion: toque('Estacion', 300 + 5, 300)[0].map((u) => u.match(/id=([^&]*)/)[1]),
}));
"""


class TestToqueDeMarcasJs(unittest.TestCase):
    """PA1 (#165): el manejador real de las marcas (paradas.js con Leaflet simulado)."""

    _salida = None

    @property
    def s(self):
        if TestToqueDeMarcasJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar paradas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'marcas.mjs'
                guion.write_text(HARNES_TOQUE_MARCAS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestToqueDeMarcasJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestToqueDeMarcasJs._salida

    def test_cada_marca_tiene_una_caja_tocable_de_44(self):
        self.assertTrue(self.s['cajas'])
        for tam, ancla in self.s['cajas']:
            self.assertEqual((tam, ancla), ([44, 44], [22, 22]), 'paradas y estaciones: caja de 44×44 con el disco centrado')

    def test_un_toque_en_la_caja_de_una_marca_abre_la_mas_cercana_al_dedo(self):
        self.assertEqual(self.s['mas_cercana'], ['2'], 'Dbus pide su parada sin prefijo: la B, no la A cuya caja recibió el toque')
        self.assertEqual([x.replace('%3A', ':') for x in self.s['estacion']], ['euskotren:1'])

    def test_un_toque_lejano_dentro_de_la_caja_no_abre_nada_y_llega_a_lo_de_debajo(self):
        pedidos, despachos, pointer = self.s['lejano']
        self.assertEqual(pedidos, [], 'a 26 px del centro no se abre ninguna parada')
        self.assertEqual(despachos[0], ['sin-marcas-encima', 'none'], 'se mira qué hay debajo con las marcas de parada sin recibir toques')
        self.assertEqual(despachos[1][0], 'click', 'y lo de debajo recibe el click (clúster, bici, mapa: cierra menú, hoja y ficha)')
        self.assertEqual(pointer, '', 'las marcas recuperan sus toques')


HARNES_PILAS = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { matchMedia: () => ({ matches: true }) };
globalThis.MouseEvent = class { constructor(tipo, o) { this.tipo = tipo; Object.assign(this, o); } };
const el = () => ({ hidden: true, innerHTML: '', offsetHeight: 200, onclick: null, dataset: {}, querySelectorAll: () => [], querySelector: () => null });
const els = {}, despachados = [];
const iconoDom = { style: { pointerEvents: '' } };
const debajo = { dispatchEvent: (e) => despachados.push(e.tipo) };
globalThis.document = { querySelector: (s) => (els[s] ||= el()), addEventListener() {}, body: { dataset: {} },
  querySelectorAll: () => [iconoDom], elementFromPoint: () => debajo };
const pedidos = [];
globalThis.fetch = (url) => { pedidos.push(url); return Promise.reject(new Error('sin red')); };
// enMapa: lo que de verdad se pinta. Como Leaflet: añadir lo que ya está no hace nada, y quitarlo de una capa lo saca del mapa
const enMapa = new Set();
const capa = () => { const ms = new Set(); return { addTo() { return this; }, remove() {}, clearLayers() { ms.clear(); }, addLayers(l) { l.forEach((m) => { ms.add(m); enMapa.add(m); }); },
  addLayer(m) { ms.add(m); enMapa.add(m); }, removeLayer(m) { if (ms.has(m)) { ms.delete(m); enMapa.delete(m); } }, removeLayers(l) { l.forEach((m) => { ms.delete(m); enMapa.delete(m); }); }, on() { return this; },
  hasLayer: (m) => ms.has(m), getVisibleParent: (m) => (ms.has(m) ? m : null) }; };
// Un markerClusterGroup de mentira que agrupa como el de verdad: a 24 px o menos del centro de un grupo, se une a él
const opcionesGrupo = [], grupos = [];
const grupo = (opciones) => {
  opcionesGrupo.push(opciones);
  const ms = new Set(), clusters = [], manejadores = {};
  const g = { opciones, manejadores, addTo() { return this; }, remove() {}, on(ev, f) { manejadores[ev] = f; return this; }, clearLayers() { ms.clear(); },
    addLayers(l) { l.forEach((m) => { ms.add(m); enMapa.add(m); }); g.recalcular(); }, addLayer(m) { ms.add(m); enMapa.add(m); g.recalcular(); },
    removeLayers(l) { l.forEach((m) => { ms.delete(m); enMapa.delete(m); }); g.recalcular(); }, hasLayer: (m) => ms.has(m),
    recalcular() {
      clusters.length = 0;
      for (const m of ms) {
        const [la, lo] = m.getLatLng();
        const c = clusters.find((k) => Math.hypot(k.la - la, k.lo - lo) <= opciones.maxClusterRadius);
        if (c) c.hijas.push(m); else clusters.push({ la, lo, hijas: [m] });
      }
      for (const c of clusters) { c.getAllChildMarkers = () => c.hijas; c.getLatLng = () => [c.la, c.lo]; }
    },
    getVisibleParent(m) { g.recalcular(); const c = clusters.find((k) => k.hijas.includes(m)); return !c ? null : c.hijas.length === 1 ? m : c; },
    clusters: () => { g.recalcular(); return clusters.filter((c) => c.hijas.length > 1); } };
  grupos.push(g);
  return g;
};
let marcadores = {};
const L = { markerClusterGroup: grupo, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b],
  marker: (ll, o) => { const m = { ll, o, on(ev, f) { if (ev === 'click') m.click = f; return m; }, getLatLng: () => ll }; marcadores[o.title] = m; return m; } };
let zoom = 17;
const mapa = { on() {}, getZoom: () => zoom, setView() {}, panBy() {}, hasLayer: () => true,
  latLngToContainerPoint: ([lat, lon]) => ({ x: lon, y: lat }), mouseEventToContainerPoint: (e) => ({ x: e.clientX, y: e.clientY }) };
const p = await import(process.argv[2] + '/paradas.js');
const todas = [
  { id: 'dbus:1', nombre: 'A', grupo: 'dbus', tipo: 'bus', lat: 100, lon: 100 },
  { id: 'lurraldebus:1', nombre: 'B', grupo: 'lurraldebus', tipo: 'bus', lat: 100, lon: 100 },
  { id: 'dbus:2', nombre: 'C', grupo: 'dbus', tipo: 'bus', lat: 100, lon: 130 },
  { id: 'euskotren:1', nombre: 'Estacion', grupo: 'euskotren', tipo: 'tren', lat: 300, lon: 300 }];
const crear = (verGrupo) => {
  marcadores = {};
  const abiertas = [], estado = { seleccion: new Set(), todas };
  const par = p.crearParadas({ estado, L, mapa, params: new URLSearchParams(), verGrupo, lineaFoco: () => null,
    lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} },
    alAbrir() {}, abrirPila: (lista, ll) => abiertas.push([lista.map((x) => x.id), ll]) });
  zoom = 17;
  par.pintarParadas();
  return { par, estado, abiertas, g: estado.grupoParadas, marcas: marcadores };
};
const todos = crear(() => true);
const nGrupos = grupos.length;
const pila = todos.g.clusters()[0];
const icono = todos.g.opciones.iconCreateFunction(pila);
const tocar = (x, y) => { todos.abiertas.length = 0; pedidos.length = 0; despachados.length = 0;
  todos.g.manejadores.clusterclick({ layer: pila, originalEvent: { clientX: x, clientY: y } }); return [todos.abiertas.slice(), pedidos.slice(), despachados.slice()]; };
const sinMouse = (() => { todos.abiertas.length = 0; todos.g.manejadores.clusterclick({ layer: pila }); return todos.abiertas.slice(); })();
const lejos = (() => { zoom = 14; todos.par.actualizarParadasPorZoom(); return [todos.g.hasLayer(todos.marcas.Estacion), enMapa.has(todos.marcas.Estacion)]; })();
const cerca = (() => { zoom = 15; todos.par.actualizarParadasPorZoom(); return [todos.g.hasLayer(todos.marcas.Estacion), enMapa.has(todos.marcas.Estacion)]; })();
const ocultaLurra = crear((g) => g !== 'lurraldebus');
const cuenta = (c) => [c.g.clusters().length, Object.keys(c.marcas).filter((n) => c.g.hasLayer(c.marcas[n]))];
const ordenar = (l) => p.ordenarPila(l).map((x) => x.id);
const T = (id, grupo, nombre, tipo = 'bus') => ({ id, grupo, nombre, tipo });
console.log(JSON.stringify({
  grupos: nGrupos, opciones: { radio: opcionesGrupo[0].maxClusterRadius, sinZoomDetalle: !('disableClusteringAtZoom' in opcionesGrupo[0]),
    zoomAlTocar: opcionesGrupo[0].zoomToBoundsOnClick, abanico: opcionesGrupo[0].spiderfyOnMaxZoom, panel: opcionesGrupo[0].clusterPane },
  desplaza: p.DESPLAZA_PILA_PX, pilas: todos.g.clusters().map((c) => c.hijas.length), icono,
  iconos: [1, 3, 4].map((n) => p.htmlIconoPila(['a', 'b', 'c', 'd'].slice(0, n).map((x, i) => T(x + i, ['dbus', 'lurraldebus', 'euskotren', 'renfe'][i], x, i == 2 ? 'tren' : 'bus')))),
  toca_pila: tocar(104, 100), toca_cercana: tocar(118, 100), toca_lejos: tocar(112, 120), sin_mouse: sinMouse,
  oculta: cuenta(ocultaLurra), lejos, cerca,
  orden: [ordenar([T('dbus:2', 'dbus', 'B'), T('lurraldebus:1', 'lurraldebus', 'A'), T('renfe:1', 'renfe', 'Z', 'tren'), T('euskotren:9', 'euskotren', 'Y', 'tren')]),
          ordenar([T('dbus:10', 'dbus', 'Plaza'), T('dbus:9', 'dbus', 'Plaza'), T('dbus:3', 'dbus', 'ábaco'), T('bici:1', 'bici', 'A')]),
          ordenar([T('x:1', 'inventado', 'A'), T('dbus:1', 'dbus', 'Z')])],
  mismo_orden: (() => { const l = [T('a', 'dbus', 'N'), T('b', 'renfe', 'M', 'tren')], c = JSON.stringify(l); p.ordenarPila(l); return JSON.stringify(l) === c; })(),
  etiqueta: p.etiquetaPila([T('a', 'dbus', 'Plaza'), T('b', 'renfe', 'Atotxa', 'tren')]),
}));
"""


class TestPilasDeParadasJs(unittest.TestCase):
    """PA2 (#166): las paradas a 24 px o menos se juntan en una marca de pila (un único grupo de Leaflet); su orden y su toque."""

    _salida = None

    @property
    def s(self):
        if TestPilasDeParadasJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar paradas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'pilas.mjs'
                guion.write_text(HARNES_PILAS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestPilasDeParadasJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestPilasDeParadasJs._salida

    def test_un_solo_grupo_de_24_px_sin_zoom_ni_abanico(self):
        self.assertEqual(self.s['grupos'], 1, 'un único markerClusterGroup para todas las paradas, no uno por operador')
        o = self.s['opciones']
        self.assertEqual((o['radio'], o['sinZoomDetalle'], o['zoomAlTocar'], o['abanico']), (24, True, False, False))

    def test_dos_paradas_de_operadores_distintos_en_el_mismo_punto_son_una_pila(self):
        self.assertEqual(self.s['pilas'], [2], 'A y B juntas; C, a 30 px, suelta')

    def test_la_marca_de_pila_es_el_icono_de_delante_con_un_disco_detras_y_sin_numero(self):
        i = self.s['icono']
        self.assertEqual((i['iconSize'], i['iconAnchor']), ([44, 44], [22, 22]), 'caja tocable de 44 px')
        self.assertIn('icono-parada', i['className'])
        html = i['html']
        self.assertEqual(self.s['opciones']['panel'], 'markerPane', '#197: la pila en la capa de las paradas sueltas, por encima de las vías (no en `paradas`, 450)')
        self.assertIn('pila-caja de2', html)
        self.assertLess(html.index('cara c2 g-lurraldebus'), html.index('cara c1 g-dbus'), 'la cara de detrás (2.ª parada) va antes en el DOM que la de delante (1.ª)')
        self.assertEqual(html.count('<svg'), 2, '#195: cada cara lleva su glifo (la de detrás ya no es un disco liso)')
        self.assertNotIn('atras', html)
        self.assertIn('aria-label="2 paradas aquí, A, B"', html)
        self.assertNotRegex(re.sub(r'aria-label="[^"]*"', '', html), r'>\s*\d', 'sin número en la marca')

    def test_una_pila_pinta_hasta_tres_caras_sin_contador(self):
        # #195: con 3 o más, triángulo con las tres primeras (la 4.ª solo cuenta en el aria-label y en la hoja); la cara del tren es la 3.ª
        uno, tres, cuatro = self.s['iconos']
        self.assertEqual(self.s['desplaza'], 10, 'el desplazamiento de las caras coincide con el del CSS (translate de 10 px)')
        self.assertEqual((uno.count('class="cara '), tres.count('class="cara '), cuatro.count('class="cara ')), (1, 3, 3))
        self.assertIn('pila-caja de3', tres)
        self.assertIn('pila-caja de3', cuatro)
        self.assertIn('t-tren', cuatro)
        self.assertIn('4 paradas aquí', cuatro)
        self.assertNotRegex(re.sub(r'aria-label="[^"]*"', '', cuatro), r'>\s*\d')

    def test_tocar_la_pila_abre_la_lista_y_gana_la_marca_mas_cercana_al_dedo(self):
        self.assertEqual(self.s['toca_pila'][0], [[['dbus:1', 'lurraldebus:1'], [100, 100]]], 'la lista, con la parada de delante primero')
        self.assertEqual(self.s['toca_cercana'][0], [], 'a 12 px de C y 18 de la pila: gana C, que abre su ficha')
        self.assertEqual(len(self.s['toca_cercana'][1]), 1)
        self.assertIn('id=2', self.s['toca_cercana'][1][0])
        self.assertEqual(self.s['sin_mouse'], [[['dbus:1', 'lurraldebus:1'], [100, 100]]], 'sin evento de ratón (teclado), abre la pila tocada')

    def test_un_toque_lejano_sobre_una_pila_llega_a_lo_de_debajo(self):
        abiertas, pedidos, despachos = self.s['toca_lejos']
        self.assertEqual((abiertas, pedidos), ([], []))
        self.assertEqual(despachos, ['click'], 'a más de 22 px de toda marca y pila, el click se repite sobre lo que haya debajo')

    def test_un_operador_oculto_no_cuenta_en_la_pila(self):
        pilas, marcas = self.s['oculta']
        self.assertEqual(pilas, 0, 'sin Lurraldebus, A queda sola')
        self.assertEqual(sorted(marcas), ['A', 'C', 'Estacion'], 'solo las marcas de los operadores elegidos entran en el grupo: la B (Lurraldebus) no')

    def test_las_estaciones_entran_en_el_grupo_desde_el_zoom_15(self):
        self.assertEqual(self.s['lejos'][0], False, 'a zoom 14, fuera del grupo (en su capa de estaciones)')
        self.assertEqual(self.s['cerca'][0], True, 'a zoom 15, en el grupo (pueden formar pila con una parada de bus)')

    def test_una_estacion_suelta_sigue_pintada_al_bajar_de_zoom_15_a_14(self):
        # Revisión de #173: se añadía a su capa (ya estaba en el mapa: nada) y después el grupo la quitaba del mapa
        self.assertTrue(self.s['lejos'][1], 'a zoom 14 la estación suelta debe seguir en el mapa')
        self.assertTrue(self.s['cerca'][1])

    def test_orden_tren_delante_despues_grupos_nombre_e_id(self):
        tren, nombre, raro = self.s['orden']
        self.assertEqual(tren, ['euskotren:9', 'renfe:1', 'dbus:2', 'lurraldebus:1'],
                         'los trenes primero (por orden de GRUPOS: euskotren antes que renfe); luego dbus antes que lurraldebus')
        self.assertEqual(nombre, ['dbus:3', 'dbus:9', 'dbus:10', 'bici:1'], 'mismo grupo: por nombre sin tildes (ábaco antes que Plaza); mismo nombre: id numérico (9 antes que 10); bici, después en GRUPOS')
        self.assertEqual(raro, ['dbus:1', 'x:1'], 'un operador que no está en GRUPOS va al final')
        self.assertTrue(self.s['mismo_orden'], 'ordenar no altera la lista recibida')

    def test_la_etiqueta_accesible_dice_cuantas_y_cuales(self):
        self.assertEqual(self.s['etiqueta'], '2 paradas aquí, Plaza, Atotxa')


HARNES_CARAS_OPERADORES = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
globalThis.window = { matchMedia: () => ({ matches: true }) };
globalThis.document = { querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, body: { dataset: {} } };
const p = await import(process.argv[2] + '/paradas.js');
const T = (id, grupo, nombre, tipo = 'bus') => ({ id, grupo, nombre, tipo });
// las caras pintadas, de delante (c1) hacia atrás: [grupo, tipo]
const caras = (lista) => [...p.htmlIconoPila(p.ordenarPila(lista)).matchAll(/class="cara c(\d) g-(\w+) t-(\w+)"/g)]
  .sort((a, b) => a[1] - b[1]).map((m) => [m[2], m[3]]);
// pilas al azar (generador fijo): para cada una, sus operadores y los de sus caras
let semilla = 198;
const azar = (n) => { semilla = (semilla * 1103515245 + 12345) % 2147483648; return semilla % n; };
const grupos = ['dbus', 'lurraldebus', 'euskotren', 'renfe', 'urbano', 'bici'];
const pilas = Array.from({ length: 400 }, (_, k) => Array.from({ length: 2 + azar(5) }, (_, i) => {
  const g = grupos[azar(azar(2) ? 2 : grupos.length)];
  return T(`${g}:${k}-${i}`, g, `N${azar(9)}`, g === 'euskotren' || g === 'renfe' ? 'tren' : 'bus');
}));
console.log(JSON.stringify({
  loiola: caras([T('dbus:12', 'dbus', 'Renfe Loiola'), T('dbus:13', 'dbus', 'Loiola 4'), T('lurraldebus-tbh:87', 'lurraldebus', 'Aintzieta Pasealekua, Loiola Renfe'),
                 T('renfe-cercanias:11510', 'renfe', 'Loiola', 'tren')]),
  martutene: caras([T('dbus:1', 'dbus', 'Martutene'), T('dbus:2', 'dbus', 'Martutene II'), T('lurraldebus:5', 'lurraldebus', 'Martutene'),
                    T('renfe:2', 'renfe', 'Martutene', 'tren')]),
  tres_dbus: caras([T('dbus:1', 'dbus', 'A'), T('dbus:2', 'dbus', 'B'), T('dbus:3', 'dbus', 'C'), T('lurraldebus:1', 'lurraldebus', 'Z')]),
  cuatro: caras([T('lurraldebus:1', 'lurraldebus', 'A'), T('dbus:1', 'dbus', 'B'), T('renfe:1', 'renfe', 'C', 'tren'), T('euskotren:1', 'euskotren', 'D', 'tren')]),
  tres: caras([T('lurraldebus:1', 'lurraldebus', 'A'), T('dbus:1', 'dbus', 'B'), T('renfe:1', 'renfe', 'C', 'tren')]),
  solo_dbus: caras([T('dbus:1', 'dbus', 'A'), T('dbus:2', 'dbus', 'B'), T('dbus:3', 'dbus', 'C'), T('dbus:4', 'dbus', 'D')]),
  etiqueta: p.htmlIconoPila(p.ordenarPila([T('dbus:1', 'dbus', 'A'), T('dbus:2', 'dbus', 'B'), T('dbus:3', 'dbus', 'C'), T('lurraldebus:1', 'lurraldebus', 'Z')])),
  azar: pilas.map((l) => [l.length, [...new Set(l.map((x) => x.grupo))].sort(), caras(l).map((c) => c[0])]),
}));
"""


class TestCarasDePilaPorOperadorJs(unittest.TestCase):
    """#198: en una pila de 4 paradas o más, las caras llevan primero una parada por operador (en el orden de la pila) y después el resto,
    hasta 3. Antes se pintaban las tres primeras de `ordenarPila` y dos de Dbus escondían la única de Lurraldebus (Renfe Loiola, Martutene)."""

    _salida = None

    @property
    def s(self):
        if TestCarasDePilaPorOperadorJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar paradas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'caras.mjs'
                guion.write_text(HARNES_CARAS_OPERADORES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCarasDePilaPorOperadorJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCarasDePilaPorOperadorJs._salida

    def test_renfe_loiola_y_martutene_pintan_la_cara_de_lurraldebus(self):
        for sitio in ('loiola', 'martutene'):
            self.assertEqual(self.s[sitio], [['renfe', 'tren'], ['dbus', 'bus'], ['lurraldebus', 'bus']],
                             f'{sitio}: el tren delante, después Dbus y Lurraldebus; la segunda de Dbus solo cuenta en el aria-label y en la lista')

    def test_dos_operadores_en_cuatro_paradas_se_ven_los_dos(self):
        self.assertEqual(self.s['tres_dbus'], [['dbus', 'bus'], ['lurraldebus', 'bus'], ['dbus', 'bus']],
                         'una por operador primero (Dbus, Lurraldebus) y el hueco que queda, con la siguiente de Dbus')
        self.assertIn('4 paradas aquí, A, B, C, Z', self.s['etiqueta'], 'la etiqueta accesible sigue nombrando las cuatro')
        self.assertIn('pila-caja de3', self.s['etiqueta'])
        # lo que no cambia: hasta tres paradas, sus caras en el orden de la pila; un solo operador, sus tres primeras
        self.assertEqual([c[0] for c in self.s['tres']], ['renfe', 'dbus', 'lurraldebus'])
        self.assertEqual(self.s['solo_dbus'], [['dbus', 'bus']] * 3)

    def test_ninguna_pila_de_tres_operadores_o_menos_esconde_uno(self):
        vistas = 0
        for n, operadores, caras in self.s['azar']:
            self.assertEqual(len(caras), min(3, n), f'una pila de {n} pinta {min(3, n)} caras')
            if len(operadores) <= 3:
                vistas += 1
                self.assertEqual(sorted(set(caras)), operadores, f'pila con {operadores}: caras {caras}')
            else:
                self.assertEqual(len(set(caras)), 3, f'con {len(operadores)} operadores, tres caras distintas: {caras}')
        self.assertGreater(vistas, 100, 'el generador debe dar muchas pilas de 2 o 3 operadores')
        self.assertEqual([c[0] for c in self.s['cuatro']], ['euskotren', 'renfe', 'dbus'],
                         'con cuatro operadores no caben todos: los tres primeros de la pila (trenes delante, después el orden de GRUPOS)')


HARNES_LISTA_PILA = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
const m = await import(process.argv[2] + '/pilas.js');
const tus = await import(process.argv[2] + '/tusparadas.js');
const lista = [
  { id: 'lurraldebus:7', nombre: 'Plaza', grupo: 'lurraldebus', tipo: 'bus', lat: 1, lon: 1 },
  { id: 'dbus:12', nombre: 'Plaza', grupo: 'dbus', tipo: 'bus', lat: 1, lon: 1 },
  { id: 'euskotren:3', nombre: 'Amara', grupo: 'euskotren', tipo: 'tren', lat: 1, lon: 1 }];
// DOM mínimo: lo que pilas.js busca en la hoja
const boton = (n) => { const i = String(n); const b = { dataset: { i }, clics: [], addEventListener(ev, f) { if (ev === 'click') b.clics.push(f); }, closest: () => ({ dataset: { i } }) }; return b; };
const botones = [0, 1, 2].map(boton), tarjetas = [0, 1, 2].map((i) => ({ dataset: { i: String(i) } }));
const uls = [0, 1, 2].map(() => ({ isConnected: true, innerHTML: '', querySelectorAll: () => [] }));
const titulo = { focus(o) { titulo.enfocado = o; } };
const raiz = { querySelectorAll: (s) => (s === '.cerca-cab' ? botones : s === '.cerca-tarjeta' ? tarjetas : []),
  querySelector: (s) => (s === '.pila-titulo' ? titulo : uls[Number(s.match(/salidas-(\d)/)?.[1])] ?? null) };
const html = [], abiertas = [], estrellas = [], pedidasSalidas = [];
const paradas = { abrirTarjeta: async (ll, cargar, parada, op) => { html.push(await cargar(), ll, parada, op.zoomMin); op.alMostrar(raiz); },
  abrirParadaDe: (x) => abiertas.push(x.id),
  salidasDe: async (x) => { pedidasSalidas.push(x.id); if (x.id === 'dbus:12') throw new Error('sin datos');
    return { lineas: [1, 2, 3].map((n) => ({ linea: 'L' + n, destino: 'D' + n, grupo: x.grupo, color: '#123', parada: x.id, pasos: [{ minutos: n, viaje: 'v' + n, tiempo_real: true }] })) }; } };
const pilas = m.crearPilas({ paradas, tus: { ponerEstrella: (el, x) => estrellas.push([el.dataset.i, x.id]) }, etiquetaSalida: () => '',
  htmlSalidas: (d, e, id) => tus.htmlSalidasTus(d, e, id) });
await pilas.abrir(lista, [1, 1]);
await new Promise((r) => setImmediate(r));
botones[1].clics.forEach((f) => f());
console.log(JSON.stringify({ html: html[0], ll: html[1], parada: html[2], zoomMin: html[3], estrellas, abiertas, pedidasSalidas, foco: titulo.enfocado,
  uls: uls.map((u) => u.innerHTML), orden: [...html[0].matchAll(/data-id="([^"]+)"/g)].map((x) => x[1]) }));
"""


class TestListaDePilaJs(unittest.TestCase):
    """PA2 (#166): la lista de una pila: una tarjeta por parada, su estrella, sus 2 salidas y «Sin datos ahora» si una falla."""

    _salida = None

    @property
    def s(self):
        if TestListaDePilaJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar pilas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'lista.mjs'
                guion.write_text(HARNES_LISTA_PILA, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestListaDePilaJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestListaDePilaJs._salida

    def test_las_tarjetas_van_en_orden_tren_dbus_lurraldebus(self):
        self.assertEqual(self.s['orden'], ['euskotren:3', 'dbus:12', 'lurraldebus:7'])

    def test_titulo_y_subtitulo_con_el_numero_de_paradas(self):
        self.assertIn('<h3 class="pila-titulo" tabindex="-1">3 paradas aquí</h3>', self.s['html'])
        self.assertNotIn('Toca una parada para ver todas sus salidas', self.s['html'], '#391: sin subtítulo: el título y las tarjetas bastan')
        self.assertNotIn('pila-sub', self.s['html'])
        self.assertNotIn('lo que falta', self.s['html'])

    def test_se_abre_como_una_parada_sin_acercar_el_mapa_y_con_el_foco_en_el_titulo(self):
        self.assertEqual(self.s['ll'], [1, 1])
        self.assertIsNone(self.s['parada'], 'la pila no es una parada: no lleva la estrella de una sola')
        self.assertEqual(self.s['zoomMin'], 0, 'no acerca el mapa: la pila que tocas sigue siendo la que ves')
        self.assertEqual(self.s['foco'], {'preventScroll': True})

    def test_cada_tarjeta_lleva_la_estrella_de_su_parada(self):
        self.assertEqual(self.s['estrellas'], [['0', 'euskotren:3'], ['1', 'dbus:12'], ['2', 'lurraldebus:7']])

    def test_cada_parada_enseña_sus_dos_primeras_salidas_y_la_que_falla_lo_dice_sin_afectar_a_las_demas(self):
        self.assertEqual(sorted(self.s['pedidasSalidas']), ['dbus:12', 'euskotren:3', 'lurraldebus:7'])
        uls = self.s['uls']
        self.assertEqual(uls[0].count('<li class="salida"'), 2)
        self.assertEqual(uls[2].count('<li class="salida"'), 2)
        self.assertEqual(uls[1], '<li class="sin-pasos">Sin datos ahora</li>')

    def test_las_filas_no_siguen_ningun_bus_y_llevan_a_la_ficha_de_su_parada(self):
        self.assertNotIn('data-viaje="v', self.s['uls'][0], 'en la lista no se sigue un viaje (eso es de Cerca)')
        self.assertIn('Abrir la parada, ', self.s['uls'][0])

    def test_la_cadena_nueva_esta_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave, eu, en in (('{n} paradas aquí', '{n} geltoki hemen', '{n} stops here'),
                              ('{n} paradas aquí, {lista}', '{n} geltoki hemen, {lista}', '{n} stops here, {lista}')):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera e inglés')
            for traduccion in (eu, en):
                if traduccion:
                    self.assertIn(f"'{clave}': '{traduccion}'", i18n)
        self.assertNotIn("'Toca una parada para ver todas sus salidas':", i18n, '#391: el subtítulo se fue y su texto con él')

    def test_tocar_la_cabecera_de_una_tarjeta_abre_la_ficha_de_esa_parada(self):
        self.assertEqual(self.s['abiertas'], ['dbus:12'], 'la 2.ª tarjeta (data-i=1) es la parada dbus:12')


HARNES_HOJA_PILA = r"""
globalThis.t = (s, o) => (o ? s.replace(/\{(\w+)\}/g, (_, k) => o[k]) : s);
const modo = process.argv[3] || 'movil';
globalThis.window = { matchMedia: () => ({ matches: modo !== 'ancho' }) };
const hijo = () => ({ isConnected: true, innerHTML: '', querySelectorAll: () => [], focus() {} });
const el = () => ({ hidden: true, innerHTML: '', offsetHeight: 200, onclick: null, dataset: {}, querySelectorAll: () => [], querySelector: hijo });
const els = {}, teclas = [];
globalThis.document = { querySelector: (s) => (els[s] ||= el()), createElement: () => ({ className: '', innerHTML: '' }), addEventListener: (ev, f) => { if (ev === 'keydown') teclas.push(f); }, body: { dataset: {} } };
globalThis.fetch = () => Promise.reject(new Error('sin red'));
const capa = () => ({ addTo() { return this; }, remove() {}, clearLayers() {}, addLayers() {}, addLayer() {}, removeLayer() {}, removeLayers() {}, on() { return this; }, hasLayer: () => false });
const L = { markerClusterGroup: capa, layerGroup: capa, divIcon: (o) => o, latLng: (a, b) => [a, b], marker: () => ({ on() { return this; } }),
  popup: (o) => { const p = { o, setLatLng() { return this; }, setContent(c) { contenidos.push(typeof c); return this; }, openOn() { return this; }, getElement: () => el(), update() { reencajes++; } }; return p; } };
let desplazado = 0, popups = 0, reencajes = 0;
const contenidos = [];
const mapa = { on() {}, getZoom: () => 17, setView() {}, hasLayer: () => true, getSize: () => ({ y: 800 }), getContainer: () => ({ getBoundingClientRect: () => ({ top: 0 }) }), panBy: (d) => { desplazado -= d[1]; },
  latLngToContainerPoint: ([lat]) => ({ x: 0, y: lat + desplazado }), closePopup: () => { popups++; } };
const { crearParadas } = await import(process.argv[2] + '/paradas.js');
const { crearPilas } = await import(process.argv[2] + '/pilas.js');
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} }, alAbrir() {} });
const pilas = crearPilas({ paradas: par, tus: { ponerEstrella() {} }, etiquetaSalida: () => '', htmlSalidas: () => '' });
const hoja = document.querySelector('#hoja-parada');
const lista = [{ id: 'dbus:1', nombre: 'A', grupo: 'dbus', tipo: 'bus' }, { id: 'dbus:2', nombre: 'B', grupo: 'dbus', tipo: 'bus' }];
hoja.getBoundingClientRect = () => ({ top: 800 - 480 });      // 60 % de 800 al llenarse con muchas paradas
const icono = { isConnected: true, focos: 0, focus() { this.focos++; } };
const abierta = pilas.abrir(lista, [700, 0], icono);
const base = desplazado;
if (modo === 'oculta') hoja.hidden = true;       // la persona cierra la hoja antes de que lleguen las salidas
await abierta;
for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r));
const yMarca = mapa.latLngToContainerPoint([700]).y;
const esc = () => teclas.forEach((f) => f({ key: 'Escape' }));
hoja.hidden = false; popups = 0; icono.focos = 0; esc();
const trasPrimera = { hoja: hoja.hidden, popups, focos: icono.focos };
esc();
const trasSegunda = { hoja: hoja.hidden, popups, focos: icono.focos };
console.log(JSON.stringify({ desplazado: desplazado - (modo === 'movil' ? 0 : base), reencajes, contenidos, yMarca, bordeHoja: hoja.getBoundingClientRect().top, trasPrimera, trasSegunda }));
"""


class TestHojaDePilaJs(unittest.TestCase):
    """Revisión de #173: la marca de la pila queda visible sobre la hoja (sin acercar el mapa) y Escape cierra solo lo de arriba."""

    _salida = {}

    def ejecutar(self, modo):
        if modo not in TestHojaDePilaJs._salida:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar paradas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'hoja.mjs'
                guion.write_text(HARNES_HOJA_PILA, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL), modo], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestHojaDePilaJs._salida[modo] = json.loads(r.stdout.strip().splitlines()[-1])
        return TestHojaDePilaJs._salida[modo]

    @property
    def s(self):
        return self.ejecutar('movil')

    def test_la_marca_queda_por_encima_de_la_hoja_ya_llena(self):
        self.assertLessEqual(self.s['yMarca'], self.s['bordeHoja'] - 40, 'con la hoja al 60 % la marca sigue a la vista, con 40 px de aire')

    def test_escape_cierra_primero_la_hoja_y_devuelve_el_foco_a_la_marca(self):
        self.assertEqual(self.s['trasPrimera'], {'hoja': True, 'popups': 0, 'focos': 1}, 'con la hoja abierta, Escape cierra la hoja y no toca la ventana')

    def test_escape_sin_hoja_cierra_la_ventana(self):
        self.assertEqual(self.s['trasSegunda']['popups'], 1)


    def test_en_pantalla_ancha_no_se_desplaza_el_mapa_y_la_ventana_se_vuelve_a_encajar(self):
        # Revisión de #173: con #hoja-parada oculta su borde vale 0 y el mapa saltaba +230 y +285 px (la ventana quedaba bajo la cabecera)
        r = self.ejecutar('ancho')
        self.assertEqual(r['desplazado'], 0)
        self.assertGreaterEqual(r['reencajes'], 1, 'al llegar las salidas la ventana crece: se vuelve a encajar')
        # Leaflet vuelve a poner el contenido en update(): con un texto borraría las salidas recién cargadas, con un nodo no
        self.assertEqual(r['contenidos'][-1], 'object', 'el contenido final de la ventana debe ser un nodo, no un texto')

    def test_con_la_hoja_cerrada_antes_de_las_salidas_el_mapa_no_se_mueve(self):
        r = self.ejecutar('oculta')
        self.assertEqual(r['desplazado'], 0)


HARNES_CERCA = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[2] + '/cerca.js', 'utf8');
const i = src.indexOf('function seleccionarCercanas(');
if (i < 0) { console.log(JSON.stringify({ error: 'no existe seleccionarCercanas' })); process.exit(0); }
const f = src.slice(i, src.indexOf('\n}\n', i) + 3);
const ctx = {}; vm.createContext(ctx); vm.runInContext(f, ctx);
const todas = JSON.parse(process.argv[3]);
console.log(JSON.stringify(ctx.seleccionarCercanas(todas, 1000, 8, 3)));
"""


class TestCercaOrden(unittest.TestCase):
    """Issue #115 (C1): en Cerca las paradas van siempre por distancia."""

    def seleccionar(self, paradas):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar app.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'harnes.js'
            guion.write_text(HARNES_CERCA, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL), json.dumps(paradas)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        salida = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertNotIn('error', salida, salida.get('error'))
        return salida

    @staticmethod
    def p(n, grupo, d):
        return {'nombre': n, 'grupo': grupo, 'distancia_m': d}

    def test_la_estacion_lejana_no_se_cuela_delante_de_un_bus_cercano(self):
        s = self.seleccionar([self.p('b1', 'dbus', 100), self.p('b2', 'dbus', 200), self.p('b3', 'dbus', 300), self.p('tren', 'topo', 900)])
        self.assertEqual([x['nombre'] for x in s['lista']], ['b1', 'b2', 'b3', 'tren'])
        self.assertTrue(s['dentro'])

    def test_la_mas_cercana_de_cada_operador_entra_aunque_haya_mas_de_ocho_buses_antes(self):
        buses = [self.p(f'b{i}', 'dbus', 100 + i * 10) for i in range(10)]
        s = self.seleccionar(buses + [self.p('tren', 'topo', 900)])
        nombres = [x['nombre'] for x in s['lista']]
        self.assertEqual(len(nombres), 8)
        self.assertIn('tren', nombres)
        self.assertEqual(nombres[-1], 'tren')
        d = [x['distancia_m'] for x in s['lista']]
        self.assertEqual(d, sorted(d))

    def test_pocas_en_el_radio_devuelve_las_mas_cercanas_por_distancia(self):
        s = self.seleccionar([self.p('a', 'dbus', 1200), self.p('b', 'dbus', 1500), self.p('c', 'dbus', 1800), self.p('d', 'dbus', 2500)])
        self.assertEqual([x['nombre'] for x in s['lista']], ['a', 'b', 'c'])
        self.assertFalse(s['dentro'])

    def test_varios_operadores_ademas_del_bus_con_mas_de_ocho_buses_delante(self):
        buses = [self.p(f'b{i}', 'dbus', 100 + i * 10) for i in range(10)]
        s = self.seleccionar(buses + [self.p('tren', 'topo', 900), self.p('bici', 'bizi', 950)])
        nombres = [x['nombre'] for x in s['lista']]
        self.assertEqual(len(nombres), 8)
        self.assertEqual(nombres[-2:], ['tren', 'bici'])
        self.assertEqual(nombres[:6], [f'b{i}' for i in range(6)])

    def test_empate_de_distancia_conserva_el_orden_de_entrada(self):
        s = self.seleccionar([self.p('x', 'dbus', 100), self.p('y', 'dbus', 200), self.p('z', 'topo', 200), self.p('w', 'dbus', 200)])
        self.assertEqual([x['nombre'] for x in s['lista']], ['x', 'y', 'z', 'w'])


# R1 (#117): salidas.js, horarios.js y favoritas.js (Líneas, ficha y favoritas) son funciones puras: se prueban en Node.
HARNES_LINEAS = r"""
globalThis.idioma = process.argv[3];
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const s = await import(process.argv[2] + '/salidas.js');
const h = await import(process.argv[2] + '/horarios.js');
const f = await import(process.argv[2] + '/favoritas.js');
const etq = (x) => (s.etiquetaSalida(x).match(/etq-(\w+)/) || [, ''])[1];
const coche = (c, hora) => `0001${'0002'}${c}${hora}0000`.slice(0, 20);
const aviso = (extra) => ({ titulo: { es: 'Obras', eu: 'Lanak', en: 'Works' }, url: { es: 'https://x.eus/a', eu: 'http://no.seguro' }, operador_nombre: 'Dbus',
  fecha_utc: '2026-12-01T10:00:00Z', lineas: ['5'], paradas: ['p1'], operador: 'dbus', grupo: 'dbus', ...extra });
const fav = [{ clave: 'dbus|5', operador: 'dbus', linea: '5' }];
const datos = [{ grupo: 'euskotren', color: '#123456', sentidos: [{ destino: 'Hendaia' }, { destino: 'Bilbo' }] }];
console.log(JSON.stringify({
  minutos: [s.textoMinutos({ pasando: true }), s.textoMinutos({ minutos: 0 }), s.textoMinutos({ minutos: 7 }), s.textoMinutos({ minutos: 75, hora: '10:15' })],
  etiqueta: [etq(null), etq({ pasando: true }), etq({ origen: 'horario' }), etq({ tiempo_real: false }), etq({ tiempo_real: true }), etq({ tiempo_real: true, retraso_s: 119 }),
    etq({ tiempo_real: true, retraso_s: 120 }), etq({ tiempo_real: true, retraso_s: -300 }), etq({ origen: 'gps' })],
  ayuda: s.etiquetaSalida({ tiempo_real: true, retraso_s: 300 }).includes('Va 5 min tarde'),
  distancia: [s.textoDistancia(null), s.textoDistancia(80), s.textoDistancia(999), s.textoDistancia(1500)],
  ubicacion: [s.conUbicacion({ sentidos: [{ parada: { distancia_m: 5 } }] }, null), s.conUbicacion({ sentidos: [{ parada: { distancia_m: 5 } }] }, { lat: 1 }),
    s.conUbicacion({ sin_servicio: true, sentidos: [{ parada: { distancia_m: 5 } }] }, { lat: 1 }), s.conUbicacion({ sentidos: [{ parada: {} }] }, { lat: 1 })],
  parada: [s.paradaDe({ grupo: 'dbus', modo: 'bus' }, { parada: { id: 'a', lat: 1, lon: 2 } }).tipo, s.paradaDe({ grupo: 'renfe', modo: 'tren' }, { parada: { id: 'a', lat: 1, lon: 2 } }).tipo],
  tono: [s.tonoSentido('#102030', 0), s.tonoSentido('#000000', 1), s.tonoSentido('#ffffff', 1), s.tonoSentido('rojo', 1), s.tonoSentido(undefined, 1)],
  tinta: [s.tintaSobre('#ffffff'), s.tintaSobre('#000000'), s.tintaSobre('#ffcc00'), s.tintaSobre(null)],
  corto: [s.destinoCorto('Amara - Gros - Centro'), s.destinoCorto('Hendaia'), s.destinoCorto(null)],
  coche: [s.anteriorDelCoche(coche('0007', '0800'), coche('0007', '0900')), s.anteriorDelCoche(coche('0007', '0900'), coche('0007', '0800')),
    s.anteriorDelCoche(coche('0007', '0800'), coche('0008', '0900')), s.anteriorDelCoche('abc', coche('0007', '0900')), s.anteriorDelCoche(coche('0007', '0800'), coche('0007', '0800'))],
  colorLinea: [s.colorLinea({ color: '#abc' }), s.colorLinea({ grupo: 'dbus', linea: '5' }) === s.colorLinea({ grupo: 'dbus', linea: '5' }), s.colorLinea({ grupo: 'nada' }), s.claveFav({ operador: 'dbus', linea: '5' })],
  fechas: [s.fechaAviso(aviso({})).replace(/\d+/, 'N'), s.fechaAviso({}), s.fechaAviso({ fecha_utc: 'rota' })],
  textoAviso: [s.textoAviso(aviso({})), s.textoAviso(aviso({ titulo: { eu: 'Lanak' } })), s.textoAviso(aviso({ titulo: {} }))],
  lista: s.htmlListaAvisos([aviso({ titulo: { es: '<b>x</b>' } }), aviso({ url: { es: 'http://no.seguro' } })]),
  ficha: [s.htmlAvisosFicha([]), s.htmlAvisosFicha([aviso({})]).includes('vl-titulo'), s.htmlAvisosTarjeta([]), s.htmlAvisosTarjeta([aviso({})]).includes('1 aviso'),
    s.htmlAvisosTarjeta([aviso({}), aviso({})]).includes('2 avisos')],
  deLinea: [s.avisosDeLinea([aviso({})], 'dbus', '5').length, s.avisosDeLinea([aviso({})], 'dbus', '6').length, s.avisosDeLinea([aviso({ operador: 'otro', grupo: 'otro' })], 'dbus', '5').length,
    s.avisosDeLinea([aviso({ operador: undefined })], 'dbus', '5').length],
  deParada: [s.avisosDeParada([aviso({})], ['p1'], []).length, s.avisosDeParada([aviso({})], ['p9'], []).length, s.avisosDeParada([aviso({})], ['p9'], [['dbus', '5']]).length,
    s.avisosDeParada([aviso({ lineas: ['5'] })], ['p9'], [['renfe', '5']]).length],
  dias: [h.textoDia('2026-12-10', '2026-12-10'), h.textoDia('2026-12-11', '2026-12-10'), h.textoDia('2026-12-12', '2026-12-10'), h.textoDia('2026-12-13', '2026-12-10'), h.claveHorario({ operador: 'dbus', linea: '5' }, null), h.claveHorario({ operador: 'dbus', linea: '5' }, '2026-12-12')],
  hhmm: [h.hhmm(new Date('2026-12-10T06:05:00Z')), h.hhmm(new Date('2026-12-10T22:59:00Z'))],
  parar: [h.paradaElegida([{ id: 'a' }, { id: 'b' }, { id: 'c' }], 'c', 'b').id, h.paradaElegida([{ id: 'a' }, { id: 'b' }], 'z', 'b').id, h.paradaElegida([{ id: 'a' }, { id: 'b' }], null, null).id,
    h.paradaElegida([], 'a', 'b') ?? null],
  proxima: [h.indiceProxima(['06:00', '12:00', '23:30'], '12:00', true), h.indiceProxima(['06:00', '12:00'], '12:01', true), h.indiceProxima(['06:00', '12:00'], '05:00', false), h.indiceProxima([], '05:00', true)],
  pedidas: [f.pedidasDelEnlace('dbus:5,dbus:5,euskotren:E1', fav), f.pedidasDelEnlace('dbus:5', fav), f.pedidasDelEnlace(null, fav), f.pedidasDelEnlace('mal formado,<x>:1,a:b;c,' + 'x'.repeat(101) + ':1', []),
    f.pedidasDelEnlace(Array.from({ length: 20 }, (_, i) => `dbus:L${i}`).join(','), []).length],
  importadas: [f.favoritasConImportadas(fav, ['euskotren:E1', 'dbus:7'], datos).map((x) => [x.clave, x.grupo ?? null, x.color ?? null, x.destinos]),
    f.favoritasConImportadas(Array.from({ length: 11 }, (_, i) => ({ clave: `dbus|${i}` })), ['a:1', 'a:2', 'a:3'], []).length],
  enlace: [f.enlaceDeFavoritas('https://x.eus/mapa', [{ operador: 'dbus', linea: '5' }, { operador: 'euskotren', linea: 'E1' }]).href, f.enlaceDeFavoritas('https://x.eus/', []).href],
}));
"""


class TestLineasJs(unittest.TestCase):
    """R1 (#117): salidas.js, horarios.js y favoritas.js (Líneas, ficha, horarios y favoritas); lo puro se prueba sin navegador."""

    _salidas = {}

    def salida(self, idioma='es'):
        if idioma not in TestLineasJs._salidas:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar los módulos (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'lineas.mjs'
                guion.write_text(HARNES_LINEAS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL), idioma], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestLineasJs._salidas[idioma] = json.loads(r.stdout.strip().splitlines()[-1])
        return TestLineasJs._salidas[idioma]

    def test_pasando_ahora_y_minutos(self):
        self.assertEqual(self.salida()['minutos'], ['Pasando', 'ahora', '7 min', '10:15'], 'a partir de una hora, la hora de salida')

    def test_cada_hora_dice_de_donde_sale_y_el_retraso_es_de_dos_minutos(self):
        # Nunca un horario que parezca tiempo real; «con retraso» y «adelantado» desde 120 s
        self.assertEqual(self.salida()['etiqueta'],
                         ['', '', 'horario', 'horario', 'directo', 'directo', 'retraso', 'adelanto', 'directo'])
        self.assertTrue(self.salida()['ayuda'], 'los minutos de retraso, solo en la ayuda')

    def test_distancia_y_ubicacion(self):
        s = self.salida()
        self.assertEqual(s['distancia'], ['', '80\u00a0m', '999\u00a0m', '1,5\u00a0km'], 'espacio duro: «153 m» no se parte en dos líneas')
        self.assertEqual(s['ubicacion'], [False, True, False, False], 'sin tu ubicación, sin servicio o sin distancias: no son «tus paradas»')
        self.assertEqual(s['parada'], ['bus', 'tren'])

    def test_tonos_de_los_dos_sentidos_y_tinta_legible(self):
        s = self.salida()
        self.assertEqual(s['tono'], ['#102030', '#737373', '#ffffff', 'rojo', None], 'el sentido 2 aclarado; lo que no es color, igual')
        self.assertEqual(s['tinta'], ['#111418', '#fff', '#111418', '#fff'])
        self.assertEqual(s['corto'], ['Amara', 'Hendaia', ''])

    def test_el_coche_del_viaje_anterior(self):
        self.assertEqual(self.salida()['coche'], [True, False, False, False, False],
                         'solo el mismo coche con un viaje anterior; nada con identificadores raros ni el mismo viaje')

    def test_color_y_clave_de_la_linea(self):
        self.assertEqual(self.salida()['colorLinea'], ['#abc', True, '#555', 'dbus|5'])

    def test_avisos_texto_fecha_y_enlaces_seguros(self):
        s = self.salida()
        self.assertEqual(s['fechas'], ['N dic', '', ''])
        self.assertEqual(s['textoAviso'], ['Obras', 'Lanak', ''])
        self.assertIn('&lt;b&gt;x&lt;/b&gt;', s['lista'], 'el texto del operador se escapa')
        self.assertEqual(s['lista'].count('<a href="https://x.eus/a"'), 1, 'solo https: el enlace http no se pinta')
        self.assertNotIn('no.seguro', s['lista'])
        self.assertEqual(s['ficha'], ['', True, '', True, True])
        eu = self.salida('eu')
        self.assertEqual(eu['fechas'][0], 'abe. N', 'en euskera, mes y día')
        self.assertEqual(eu['textoAviso'][0], 'Lanak')

    def test_avisos_de_una_linea_y_de_una_parada(self):
        s = self.salida()
        self.assertEqual(s['deLinea'], [1, 0, 0, 1], 'por operador o por grupo')
        self.assertEqual(s['deParada'], [1, 0, 1, 0], 'por parada o por la línea de ese grupo; un aviso de Renfe no sale en Dbus')

    def test_horarios_dias_parada_y_proxima_salida(self):
        s = self.salida()
        self.assertEqual(s['dias'][:2], ['Hoy', 'Mañana'])
        self.assertRegex(s['dias'][2], r'^(sáb|vie|dom|lun|mar|mié|jue) 12$')
        self.assertEqual(s['dias'][4:], ['dbus:5:', 'dbus:5:2026-12-12'])
        self.assertEqual(s['hhmm'], ['07:05', '23:59'])
        self.assertEqual(s['parar'], ['c', 'b', 'a', None], 'la elegida, si no la cercana, si no la primera')
        self.assertEqual(s['proxima'], [1, -1, -1, -1], 'la próxima es la primera de hoy a partir de ahora; otro día o ninguna: -1')

    def test_enlace_de_favoritas_validacion_y_limite(self):
        s = self.salida()
        self.assertEqual(s['pedidas'][:3], [['euskotren:E1'], [], []], 'sin repetidas ni las que ya tienes')
        self.assertEqual(s['pedidas'][3], [], 'formato inválido, caracteres raros o demasiado largo: fuera')
        self.assertEqual(s['pedidas'][4], 12)
        añadidas, tope = s['importadas']
        self.assertEqual(añadidas, [['dbus|5', None, None, None], ['euskotren|E1', 'euskotren', '#123456', ['Hendaia', 'Bilbo']], ['dbus|7', None, None, []]],
                         'sin respuesta del servidor se añaden sin destinos')
        self.assertEqual(tope, 12)
        self.assertEqual(s['enlace'], ['https://x.eus/mapa?favoritas=dbus%3A5%2Ceuskotren%3AE1', 'https://x.eus/?favoritas='])


HARNES_R1_FINAL = r"""
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, uno, varios, datos) => t(n === 1 ? uno : varios, { n, ...datos });
const dir = process.argv[2];
const b = await import(dir + '/bici.js');
const o = await import(dir + '/operadores.js');
const w = await import(dir + '/bienvenida.js');
const h = await import(dir + '/hoja.js');
const z = await import(dir + '/trazados.js');
const est = (id, nombre, extra) => ({ id, nombre, lat: 43, lon: -2, bicis: 5, huecos: 7, alquila: true, devuelve: true, ...extra });
const rutas = [{ linea: '5', nombre: 'Amara', gps: true }, { linea: '10', nombre: 'Intxaurrondo', gps: false }, { linea: '28', nombre: 'Antiguo', gps: true }, { linea: '51', nombre: 'Loiola', gps: true }];
console.log(JSON.stringify({
  sistema: [b.sistemaDe('Mozilla iPhone', '', 0), b.sistemaDe('Mozilla Android 14', 'Linux', 5), b.sistemaDe('Mozilla Macintosh', 'MacIntel', 5), b.sistemaDe('Mozilla Macintosh', 'MacIntel', 0), b.sistemaDe('X11', 'Linux x86_64', 0)],
  cuentas: [b.cuentasBici({ electricas: 2, mecanicas: 3, huecos: 5 }), b.cuentasBici({ bicis: 4, electricas: 1, huecos: 0 }), b.cuentasBici({ bicis: 0, huecos: 0 })],
  orden: [b.ordenarEstaciones([est('a', 'Zubieta'), est('b', 'Amara'), est('c', 'Boulevard', { direccion: 'Calle Mayor' })], '', null).map((x) => x.s.id),
    b.ordenarEstaciones([est('a', 'Zubieta'), est('b', 'Amara')], '', (s) => (s.id === 'a' ? 10 : 50)).map((x) => x.s.id),
    b.ordenarEstaciones([est('a', 'Zubieta'), est('c', 'Boulevard', { direccion: 'Calle Mayor' })], 'mayor', null).map((x) => x.s.id), b.ordenarEstaciones([est('a', 'Zubieta')], 'zzz', null).length],
  lista: [b.htmlEstacionesDe([]), b.htmlEstacionesDe(b.ordenarEstaciones([est('a', '<b>Z</b>', { electricas: 1, mecanicas: 4 })], '', () => 80)).replace(/\s+/g, ' ')],
  tarjeta: [b.htmlEstacionBici(est('a', 'Amara', { electricas: 2, mecanicas: 3 }), 'ios'), b.htmlEstacionBici(est('a', 'Amara', { huecos: 0, alquila: false, devuelve: false }), null)],
  visibles: [o.leerVisibles(null), o.leerVisibles('roto'), o.leerVisibles('[]'), [...o.leerVisibles('["dbus","renfe"]')], [...o.leerVisibles('["dbus","lurraldebus","euskotren","renfe","urbano"]')], [...o.leerVisibles('["dbus","bici"]')]],
  resumen: [o.resumenOperadores(['dbus', 'bici'], 2), o.resumenOperadores(['dbus'], 6), o.resumenOperadores(['dbus', 'renfe'], 6), o.resumenOperadores([], 6)],
  rutas: [o.filtrarRutas(rutas, '', ['51']).map((r) => r.linea), o.filtrarRutas(rutas, ' 2', []).map((r) => r.linea), o.filtrarRutas(rutas, 'loio', []).map((r) => r.linea), o.filtrarRutas(rutas, 'zzz', [])],
  rejilla: [o.htmlRejilla([], [], new Set()), o.htmlRejilla([rutas[1], rutas[0]], ['5'], new Set(['5'])).replace(/\s+/g, ' ')],
  bienvenida: w.htmlOpcionesBienvenida().match(/data-grupo="(\w+)"/g).join(),
  tipos: [...w.htmlOpcionesBienvenida().matchAll(/g-(\w+) t-(\w+)/g)].map((m) => `${m[1]}:${m[2]}`).join(),
  hoja: [h.panelesDe('buses'), h.panelesDe('cerca'), h.gestoHoja(-40, true), h.gestoHoja(40, true), h.gestoHoja(-20, true), h.gestoHoja(-80, false)],
  recoge: [h.recogeAlTocarMapa(true), h.recogeAlTocarMapa(false), h.recogeAlTocarMapa(undefined)],
  teclado: [
    h.huecoTeclado?.({ top: 76, bottom: 780 }, { offsetTop: 0, height: 844 }),      // sin teclado: nada que mover
    h.huecoTeclado?.({ top: 76, bottom: 780 }, { offsetTop: 0, height: 508 }),      // teclado de 336 px en un iPhone de 844
    h.huecoTeclado?.({ top: 76, bottom: 780 }, { offsetTop: 120, height: 400 }),    // iOS desplazó lo visible para enseñar el campo
    h.huecoTeclado?.({ top: 76, bottom: 780 }, null),                                // navegador sin visualViewport
  ],
  toque: (() => {
    const cola = []; let n = 0, hechos = 0;
    const plazo = (f, ms) => { cola.push({ id: ++n, f, ms }); return n; };
    const anular = (id) => { const i = cola.findIndex((c) => c.id === id); if (i >= 0) cola.splice(i, 1); };
    const disparar = () => { const c = cola.shift(); if (c) c.f(); };
    const r = h.toqueSimple(() => { hechos++; }, { plazo, anular });
    r.toque(); const antes = hechos; disparar();                    // toque simple: recoge al vencer el plazo
    const simple = [antes, hechos];
    r.toque(); r.doble(); disparar();                               // doble toque: click y luego dblclick, no recoge
    const doble = hechos;
    r.toque(); r.toque(); disparar(); disparar();                   // dos toques seguidos sin dblclick: uno solo
    return [simple, doble, hechos, h.ESPERA_DOBLE_TOQUE, cola.length];
  })(),
  trazados: [[0, 1, 2, 3, 4, 9].map(z.esperaTrazados), z.paradasDeFeatures([{ properties: { tipo: 'parada', stop_id: 's1', nombre: 'A' }, geometry: { coordinates: [-2, 43] } }, { properties: { tipo: 'linea' }, geometry: {} }])],
}));
"""


class TestBiciOperadoresJs(unittest.TestCase):
    """R1 (#117): bici.js, operadores.js, bienvenida.js, hoja.js y trazados.js; lo puro se prueba sin navegador."""

    _salida = None

    def salida(self):
        if TestBiciOperadoresJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar los módulos (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'r1final.mjs'
                guion.write_text(HARNES_R1_FINAL, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestBiciOperadoresJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestBiciOperadoresJs._salida

    def test_sistema_del_movil_para_la_tienda_de_dbizi(self):
        self.assertEqual(self.salida()['sistema'], ['ios', 'android', 'ios', None, None], 'el iPad se presenta como Mac: solo con pantalla táctil')

    def test_cuentas_de_la_estacion_y_barra_en_proporcion(self):
        a, b, c = self.salida()['cuentas']
        self.assertEqual(a, {'elec': 2, 'mec': 3, 'huecos': 5, 'pe': 20, 'pm': 50})
        self.assertEqual((b['mec'], b['pm']), (3, 100), 'sin dato de mecánicas: las bicis que no son eléctricas')
        self.assertEqual((c['pe'], c['pm']), (0, 0), 'estación vacía: sin dividir entre cero')

    def test_estaciones_por_cercania_nombre_y_busqueda(self):
        s = self.salida()
        self.assertEqual(s['orden'], [['b', 'c', 'a'], ['a', 'b'], ['c'], 0])
        self.assertEqual(s['lista'][0], '')
        self.assertIn('&lt;b&gt;Z&lt;/b&gt;', s['lista'][1], 'el nombre se escapa')
        self.assertIn('dBizi · 1 estación', s['lista'][1])

    def test_tarjeta_de_estacion_avisa_y_ofrece_la_app_segun_el_sistema(self):
        con, sin = self.salida()['tarjeta']
        self.assertIn('2 eléctricas', con)
        self.assertIn('apps.apple.com', con)
        self.assertNotIn('play.google.com', con, 'en un iPhone, solo su tienda')
        self.assertNotIn('sin-pasos', con)
        for texto in ('Llena, no se puede dejar', 'Ahora no se pueden dejar bicis', 'Ahora no se puede alquilar', 'App Store', 'Google Play'):
            self.assertIn(texto, sin)

    def test_operadores_guardados_lista_rota_o_vacia_vale_por_todos_y_la_bici_se_suma(self):
        v = self.salida()['visibles']
        self.assertEqual(v[:3], [None, None, None])
        self.assertEqual(sorted(v[3]), ['dbus', 'renfe'])
        self.assertIn('bici', v[4], 'quien lo veía todo antes de la bici también la ve')
        self.assertEqual(sorted(v[5]), ['bici', 'dbus'])
        self.assertEqual(self.salida()['resumen'], ['Todos', 'Dbus', '2/6', 'Ninguno'])

    def test_selector_de_lineas_con_gps_primero_favoritas_y_buscador(self):
        s = self.salida()
        self.assertEqual(s['rutas'], [['51', '5', '28', '10'], ['28'], ['51'], []])
        self.assertIn('No hay líneas que coincidan', s['rejilla'][0])
        self.assertIn('aria-selected="true"', s['rejilla'][1])
        self.assertEqual(s['rejilla'][1].count('disabled'), 2, 'sin GPS: ni se abre ni se marca')

    def test_con_el_teclado_abierto_la_hoja_sube_hasta_su_borde_y_cabe_en_lo_visible(self):
        sin, teclado, desplazado, sin_api = self.salida()['teclado']
        self.assertEqual(teclado, {'abajo': 272, 'alto': 424}, '#386: el borde de abajo, sobre el teclado; el alto, lo que queda a la vista')
        self.assertEqual(desplazado, {'abajo': 260, 'alto': 392}, 'con lo visible desplazado, la hoja no sube por encima de su borde de arriba')
        self.assertEqual((sin, sin_api), (None, None), 'sin teclado (o sin la API) la hoja no se mueve')

    def test_bienvenida_ofrece_cada_transporte_con_su_icono(self):
        s = self.salida()
        self.assertEqual(s['bienvenida'].count('data-grupo'), 6)
        self.assertIn('bici:bus', s['tipos'])
        self.assertIn('renfe:tren,', s['tipos'] + ',')
        self.assertIn('euskotren:tren', s['tipos'])

    def test_hoja_paneles_por_pestana_y_gesto_de_arrastre(self):
        buses, cerca, subir, bajar, corto, quieto = self.salida()['hoja']
        self.assertEqual(buses, {'cerca': True, 'lista': False})
        self.assertEqual(cerca, {'cerca': False, 'lista': True})
        self.assertEqual([subir, bajar, corto, quieto], [True, False, None, None], 'solo un arrastre de más de 30 px abre o cierra')

    def test_un_toque_en_el_mapa_recoge_la_hoja_salvo_cerrada(self):
        self.assertEqual(self.salida()['recoge'], [True, False, False])

    def test_un_doble_toque_en_el_mapa_no_recoge_la_hoja_y_uno_simple_si(self):
        simple, doble, hechos, espera, pendientes = self.salida()['toque']
        self.assertEqual(simple, [0, 1], 'el toque simple recoge al vencer el plazo, no antes')
        self.assertEqual(doble, 1, 'click + dblclick (zoom) no recoge')
        self.assertEqual(hechos, 2, 'dos clics seguidos sin dblclick recogen una sola vez')
        self.assertLessEqual(espera, 300, 'el retraso no se nota')
        self.assertEqual(pendientes, 0)

    def test_el_pie_de_creditos_se_traduce_y_la_i_va_en_la_fila_acerca(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<span>Mapa ©</span>', html, 'texto propio: si no, el traductor no lo encuentra («Mapa ©» en inglés)')
        self.assertIn('id="acerca-i"', html)
        # El comportamiento (visible, de 44 px y sin solaparse en cada vista) lo exige el humo en un navegador real
        mapa = (FRONTAL / 'mapa.js').read_text(encoding='utf-8')
        self.assertIn("setPosition(compacta ? 'topright' : 'bottomright')", mapa, 'en el móvil, la «i» va arriba, donde no la tapan hojas ni fichas')
        i18n = texto_i18n()
        self.assertIn("'Mapa ©': 'Map ©'", i18n)

    def test_trazados_espera_creciente_con_tope_y_paradas_de_la_linea(self):
        espera, paradas = self.salida()['trazados']
        self.assertEqual(espera, [5000, 15000, 45000, 120000, 120000, 120000])
        self.assertEqual(paradas, [{'id': 's1', 'nombre': 'A', 'lat': 43, 'lon': -2}])

    def test_el_selector_de_lineas_parte_de_las_favoritas_guardadas(self):
        # El humo reforzado (R1) lo destapó: estado.favoritas empezaba en null y el selector fallaba al pintar cualquier línea
        self.assertTrue((FRONTAL / 'operadores.js').exists(), 'operadores.js existe (R1: módulo propio)')
        js = (FRONTAL / 'operadores.js').read_text(encoding='utf-8')
        self.assertIn("estado.favoritas ||= leerLS(CLAVE_FAV, [], localStorage);", js)


# B2 (#137): búhos. Lo que se ofrece y lo que se dice son funciones puras de buhos.js.
HARNES_BUHOS = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const b = await import(process.argv[2] + '/buhos.js');
const bus = (linea, extra) => ({ operador: 'dbus', grupo: 'dbus', linea, ...extra });
const lista = [bus('5', { servicio_hoy: true, dias: ['2026-12-11'] }),
  bus('B1', { servicio_hoy: false, dias: ['2026-12-12', '2026-12-13'] }), bus('B5', { servicio_hoy: false, dias: [] }),
  bus('B2', { servicio_hoy: true, dias: ['2026-12-12'] }), bus('B7'), { operador: 'euskotren', grupo: 'euskotren', linea: 'B1' }];
const r = b.repartirBuhos(lista);
console.log(JSON.stringify({
  repartir: [r.normales.map((l) => l.operador + l.linea), r.buhos.map((l) => l.linea)],
  es: [b.esBuho(bus('B1')), b.esBuho(bus('B12')), b.esBuho(bus('E5')), b.esBuho(bus('5')), b.esBuho({ operador: 'euskotren', linea: 'B1' })],
  proximo: [b.proximoServicio(lista[1], '2026-12-11'), b.proximoServicio(lista[1], '2026-12-12'), b.proximoServicio(lista[3], '2026-12-12'), b.proximoServicio(lista[4], '2026-12-11'),
    b.proximoServicio(lista[2], '2026-12-11')],
  texto: [b.textoProximo(lista[1], '2026-12-11'), b.textoProximo(lista[3], '2026-12-12')],
  // Viernes 11/12 a las 20:00 en Madrid; un móvil en Kiritimati (UTC+14, TZ del proceso) ya está en sábado 12
  fecha: [b.fechaMadrid(new Date('2026-12-11T19:00:00Z')), new Date('2026-12-11T19:00:00Z').getDate(), b.fechaMadrid(new Date('2026-07-01T22:30:00Z')), b.fechaMadrid(new Date('2026-01-05T22:59:00Z'))],
  proximo_movil_adelantado: b.proximoServicio(lista[1], b.fechaMadrid(new Date('2026-12-11T19:00:00Z'))),
  sin_hoy: [b.textoSinServicioHoy({ servicio_hoy: false, fecha: '2026-12-12' }), b.textoSinServicioHoy({ servicio_hoy: true, fecha: '2026-12-11' }),
    b.textoSinServicioHoy({ linea: 'B1' }), b.textoSinServicioHoy({ servicio_hoy: false })],
}));
"""


class TestBuhosJs(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestBuhosJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar buhos.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'buhos.mjs'
                guion.write_text(HARNES_BUHOS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False,
                                   env={**os.environ, 'TZ': 'Pacific/Kiritimati'})
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestBuhosJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestBuhosJs._salida

    def test_los_buhos_sin_ningun_dia_con_viajes_no_se_ofrecen(self):
        normales, buhos = self.s['repartir']
        self.assertEqual(normales, ['dbus5', 'euskotrenB1'], 'la B1 de Euskotren no es un búho')
        self.assertEqual(buhos, ['B1', 'B2', 'B7'], 'B5 (sin viajes en la ventana) fuera; B7 sin datos de días: no se oculta lo que no se sabe')

    def test_que_es_un_buho(self):
        self.assertEqual(self.s['es'], [True, True, False, False, False])

    def test_proximo_dia_solo_si_hoy_no_circula(self):
        viernes, sabado, circula_hoy, sin_datos, sin_dias = self.s['proximo']
        self.assertEqual(viernes, '2026-12-12', 'el viernes, el próximo es el sábado')
        self.assertEqual(sabado, '2026-12-13', 'el sábado, ya circulando, el siguiente día de la lista')
        self.assertIsNone(circula_hoy)
        self.assertIsNone(sin_datos)
        self.assertIsNone(sin_dias)
        self.assertEqual(self.s['texto'], ['Próximo servicio, Mañana', ''], '#480: la misma regla de días que Horarios')

    def test_hoy_es_el_de_madrid_y_no_el_del_movil(self):
        madrid, movil, verano, invierno = self.s['fecha']
        self.assertEqual(movil, 12, 'el móvil de la prueba (UTC+14) ya está en sábado')
        self.assertEqual(madrid, '2026-12-11', 'en Madrid sigue siendo viernes')
        self.assertEqual(verano, '2026-07-02', 'verano: UTC+2, 22:30 UTC ya es el día siguiente')
        self.assertEqual(invierno, '2026-01-05', 'invierno: UTC+1, 22:59 UTC sigue siendo el mismo día')
        self.assertEqual(self.s['proximo_movil_adelantado'], '2026-12-12', 'el sábado 12 no se salta')

    def test_nota_de_la_ficha_sin_servicio_hoy(self):
        con_dia, circula, api_antigua, sin_fecha = self.s['sin_hoy']
        self.assertEqual(con_dia, 'Sin servicio hoy · horario del sáb 12')
        self.assertEqual((circula, api_antigua, sin_fecha), ('', '', ''), 'sin servicio_hoy:false y fecha no se afirma nada')

    def test_ficha_de_un_buho_sin_servicio_en_siete_dias_lo_explica(self):
        lineas = (FRONTAL / 'lineas.js').read_text(encoding='utf-8')
        self.assertIn('r.status === 404 && esBuho(', lineas)
        self.assertIn('textoSinServicioHoy(d)', lineas)
        self.assertIn('r.status === 503', lineas)
        self.assertNotIn('7 días', lineas)
        self.assertNotIn('fechaLocal', lineas)
        i18n = texto_i18n()
        for clave in ("'Sin servicio hoy · horario del {d}'", "'Esta línea no tiene servicio en los próximos días.'", "'Estamos preparando la línea. Vuelve a intentarlo en un momento.'"):
            self.assertEqual(i18n.count(clave + ':'), 2, f'{clave} en euskera e inglés')

    def test_lista_de_lineas_pide_los_dias_y_la_ficha_y_la_tarjeta_lo_dicen(self):
        lineas = (FRONTAL / 'lineas.js').read_text(encoding='utf-8')
        self.assertIn('&dias=${DIAS_VENTANA}', lineas)
        self.assertIn("t('Búhos')", lineas)
        self.assertIn('htmlNotaBuho(d)', lineas)
        self.assertIn('esBuho(l)', (FRONTAL / 'favoritas.js').read_text(encoding='utf-8'))
        i18n = texto_i18n()
        for clave in ("'Búhos'", "'Solo madrugadas de fin de semana y festivos'", "'Próximo servicio, {d}'"):
            self.assertEqual(i18n.count(clave + ':'), 2, f'{clave} en euskera e inglés')


# P3 (#138): «Tus paradas». Lo que se guarda, lo que se lee del móvil y las filas de salida son funciones puras.
HARNES_TUS_PARADAS = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const m = await import(process.argv[2] + '/tusparadas.js');
const c = await import(process.argv[2] + '/cerca.js');
const sal = await import(process.argv[2] + '/salidas.js');
const par = (id, extra) => ({ id, nombre: 'Parada ' + id, grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98, ...extra });
const una = m.alternarParada([], par('dbus:1'));
const dos = m.alternarParada(una, par('dbus:2'));
const quitada = m.alternarParada(dos, par('dbus:1'));
const llena = Array.from({ length: m.MAX_PARADAS }, (_, i) => par('x' + i));
const estacion = m.paradaGuardada(par('e:1', { tipo: 'tren', ids: ['e:1', 'e:2'], municipio: 'no se guarda', distancia_m: 5 }));
const filas = c.htmlSalidasCerca({ lineas: [{ grupo: 'dbus', linea: 'E5', destino: 'Amara "x"', pasos: [{ minutos: 3, tiempo_real: true, viaje: 'v9' }] }] }, () => '', 'dbus:135');
// Guardar desde una favorita (paradaDe) con un DOM mínimo: la estrella, lo que se escribe en el móvil y lo que se vuelve a leer
globalThis.setInterval = () => 0;
globalThis.document = { querySelector: () => null, querySelectorAll: () => [], body: { dataset: {} } };
const nuevoH3 = () => { const h3 = { html: '', boton: null, insertAdjacentHTML(_, h) { this.html = h; this.boton = { alClic: null, addEventListener(_e, f) { this.alClic = f; } }; },
  querySelector(sel) { return sel === '.estrella-parada' ? this.boton : null; } }; return h3; };
const probarGuardar = (p, almacen) => {
  const avisos = [], h3 = nuevoH3();
  const tus = m.crearTusParadas({ estado: {}, paradas: {}, avisoBreve: (x) => avisos.push(x), etiquetaSalida: () => '', refrescoMs: 1, almacen });
  tus.ponerEstrella({ querySelector: () => h3 }, p);
  const antes = h3.html;
  h3.boton?.alClic({ stopPropagation() {} });
  return { antes, avisos, lista: tus.lista().map((x) => [x.id, x.nombre]) };
};
const favorita = { grupo: 'dbus', modo: 'bus' }, sentido = { parada: { id: 'dbus:1', nombre: 'Boulevard', lat: 43.3, lon: -1.98, distancia_m: 20 } };
const memoria = {}; const bien = { getItem: (k) => memoria[k] ?? null, setItem: (k, v) => { memoria[k] = v; } };
const guardando = probarGuardar(sal.paradaDe(favorita, sentido), bien);
const sinEspacio = probarGuardar(sal.paradaDe(favorita, sentido), { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); } });
const sinNombre = probarGuardar({ id: 'x', grupo: 'dbus', tipo: 'bus', lat: 1, lon: 1 }, bien);
const trasRecargar = m.paradasValidas(JSON.parse(memoria[m.CLAVE_PARADAS])).map((x) => [x.id, x.nombre]);
const tres = { lineas: [1, 2, 3].map((n) => ({ grupo: 'dbus', linea: 'L' + n, destino: 'D', pasos: [{ minutos: n }] })) };
console.log(JSON.stringify({
  guardar: [guardando.antes, guardando.lista, trasRecargar, sinEspacio.lista, sinEspacio.avisos.length, sinEspacio.antes.includes('aria-pressed="false"'), sinNombre.antes],
  cercana: m.htmlTusParadas([par('dbus:1')], {}, { lat: 43.3011, lon: -1.98 }),
  lejana: m.htmlTusParadas([par('dbus:1', { lat: 43.4 })], {}, { lat: 43.3, lon: -1.98 }),
  sinUbicacion: m.htmlTusParadas([par('dbus:1')], {}, null),
  ordenGuardado: m.htmlTusParadas([par('dbus:9', { lat: 43.9 }), par('dbus:1')], {}, { lat: 43.3, lon: -1.98 }).match(/tus-parada" data-id="[^"]+"/g),
  salidas_tus: [(m.htmlSalidasTus(tres, () => '', 'dbus:1').match(/<li /g) || []).length, m.htmlSalidasTus({ lineas: [] }, () => '', 'dbus:1')],
  alternar: [una.map((p) => p.id), dos.map((p) => p.id), quitada.map((p) => p.id), m.alternarParada(llena, par('nueva')) === llena, m.alternarParada(llena, par('x3')).length],
  validas: [m.paradasValidas(null), m.paradasValidas('x'), m.paradasValidas([par('a'), par('a'), { id: 'b' }, par('c', { lat: 'x' }), null, par('d')]).map((p) => p.id),
    m.paradasValidas(Array.from({ length: 20 }, (_, i) => par('p' + i))).length],
  estacion: [Object.keys(estacion).sort(), estacion.ids],
  vacio: m.htmlTusParadas([]),
  html: m.htmlTusParadas([par('dbus:1'), par('e:1', { tipo: 'tren' })], { 'dbus:1': '<li>FILAS</li>' }),
  estrella: [m.htmlEstrella(par('dbus:1'), true), m.htmlEstrella(par('dbus:1', { nombre: 'A "b" <c>' }), false)],
  filas,
}));
"""


class TestTusParadasJs(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestTusParadasJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar tusparadas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'tus.mjs'
                guion.write_text(HARNES_TUS_PARADAS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestTusParadasJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestTusParadasJs._salida

    def test_guardar_quitar_y_el_tope(self):
        una, dos, quitada, lleno_igual, lleno_quita = self.s['alternar']
        self.assertEqual((una, dos, quitada), (['dbus:1'], ['dbus:1', 'dbus:2'], ['dbus:2']))
        self.assertTrue(lleno_igual, 'con el tope lleno no se guarda otra (la lista vuelve igual, para avisar)')
        self.assertEqual(lleno_quita, 7, 'con el tope lleno, la estrella de una guardada sí la quita')

    def test_lo_que_hay_en_el_movil_se_valida(self):
        nulo, texto, mezcla, muchas = self.s['validas']
        self.assertEqual((nulo, texto), ([], []))
        self.assertEqual(mezcla, ['a', 'd'], 'sin repetidas ni incompletas ni coordenadas rotas')
        self.assertEqual(muchas, 20, 'al leer nunca se recorta: el tope de 8 se aplica solo al añadir')

    def test_de_una_parada_solo_se_guarda_lo_necesario(self):
        claves, ids = self.s['estacion']
        self.assertEqual(claves, ['grupo', 'id', 'ids', 'lat', 'lon', 'nombre', 'tipo'])
        self.assertEqual(ids, ['e:1', 'e:2'], 'una estación con varios andenes los conserva')

    def test_tus_paradas_sin_ninguna_no_pinta_nada_y_con_ellas_titulo_y_filas(self):
        self.assertEqual(self.s['vacio'], '')
        h = self.s['html']
        self.assertEqual(h.count('class="parada-card cerca-tarjeta tus-parada"'), 2)
        self.assertIn('Tus paradas', h)
        self.assertIn('<li>FILAS</li>', h, 'lo último que llegó se conserva al repintar (sin volver a «Cargando…»)')
        self.assertIn('Cargando…', h)
        self.assertIn('Estación Parada e:1', h)

    def test_la_estrella_dice_su_estado_y_escapa_el_nombre(self):
        guardada, nueva = self.s['estrella']
        self.assertIn('aria-pressed="true"', guardada)
        self.assertIn('aria-label="Quitar de tus paradas"', guardada)
        self.assertIn('aria-pressed="false"', nueva)
        self.assertIn('aria-label="Añadir a tus paradas"', nueva)

    def test_las_filas_de_salida_llevan_los_datos_del_viaje_para_seguirlo_despues(self):
        # #150 (seguir este bus) leerá esto de la fila: la misma en Cerca y en Tus paradas
        f = self.s['filas']
        for a in ('data-parada="dbus:135"', 'data-grupo="dbus"', 'data-linea="E5"', 'data-viaje="v9"', 'data-destino="Amara &quot;x&quot;"'):
            self.assertIn(a, f)

    def test_guardar_desde_una_favorita_conserva_el_nombre_y_se_vuelve_a_leer(self):
        # Regresión del revisor: paradaDe no traía el nombre; la estrella decía «Guardar…: », guardaba `nombre: undefined` y al recargar se descartaba
        antes, lista, tras_recargar, _, _, _, _ = self.s['guardar']
        self.assertIn('aria-label="Añadir a tus paradas"', antes)
        self.assertEqual(lista, [['dbus:1', 'Boulevard']])
        self.assertEqual(tras_recargar, [['dbus:1', 'Boulevard']], 'tras recargar sigue ahí')

    def test_si_el_movil_no_deja_guardar_no_cambia_nada_y_avisa(self):
        _, _, _, lista, avisos, sigue_sin_guardar, _ = self.s['guardar']
        self.assertEqual(lista, [], 'el estado en memoria no cambia si no se pudo escribir')
        self.assertEqual(avisos, 1)
        self.assertTrue(sigue_sin_guardar, 'la estrella sigue diciendo que no está guardada')

    def test_una_parada_sin_nombre_no_ofrece_estrella(self):
        self.assertEqual(self.s['guardar'][6], '', 'no se ofrece guardar lo que luego no se podría leer')

    def test_una_guardada_dice_a_cuanto_esta_si_hay_ubicacion_y_sigue_su_orden(self):
        # F2 (#159): en Favoritos no hay marcas numeradas en el mapa; la distancia sí, y el orden es el que guardaste (no el de cercanía)
        h = self.s['cercana']
        self.assertNotIn('cerca-num', h)
        self.assertIn('120 m', h)
        self.assertIn('2 min a pie', h)
        self.assertIn('11,1 km', self.s['lejana'])
        self.assertNotIn('a pie', self.s['lejana'], 'a 11 km no se anda')
        self.assertNotIn(' m<', self.s['sinUbicacion'])
        self.assertNotIn('a pie', self.s['sinUbicacion'])
        self.assertEqual(self.s['ordenGuardado'], ['tus-parada" data-id="dbus:9"', 'tus-parada" data-id="dbus:1"'])

    def test_tus_paradas_da_como_mucho_dos_salidas_y_dice_cuando_no_hay(self):
        dos, vacio = self.s['salidas_tus']
        self.assertEqual(dos, 2)
        self.assertIn('Sin salidas próximas', vacio)

    def test_tus_paradas_ya_no_estan_en_cerca_sino_en_favoritos(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('cerca-tus', html + (FRONTAL / 'tusparadas.js').read_text(encoding='utf-8'), 'Tus paradas se movieron, no se duplican')
        self.assertNotIn("fuera.avisoCerca('');", (FRONTAL / 'hoja.js').read_text(encoding='utf-8'), 'A9-1: sin ubicación Cerca ya no se queda vacía: pinta su panel')
        self.assertIn('id="cerca-panel"', html, 'A9-1: el panel para elegir un lugar')
        favoritos = html.split('id="vista-favoritos"')[1].split('</section>\n    <!-- Favoritas')[0]
        self.assertLess(favoritos.index('id="fav-paradas"'), favoritos.index('id="fav-lineas"'), 'paradas primero, líneas después')

    def test_tus_paradas_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('Tus paradas', 'Quitar de tus paradas', 'Añadir a tus paradas', 'Máximo {n} paradas guardadas', 'Sin salidas próximas',
                      'No se pudo guardar la parada en este dispositivo'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera e inglés')
        self.assertNotIn("'a menos de {r}':", i18n, '#391: sin «Cerca de ti · a menos de 1 km» visible, la clave sobra')


# #150 S2: «seguimiento» (seguimiento.js). Qué vehículo se elige y qué se dibuja, con un Leaflet de mentira que anota las capas.
HARNES_SEGUIMIENTO = r"""
globalThis.idioma = 'es';
globalThis.t = (k) => k;
const m = await import(process.argv[2] + '/seguimiento.js');
const coche = (c, hora) => `0001${'0002'}${c}${hora}0000`.slice(0, 20);
const datos = { vehiculos: [{ id: 'b1', viaje_id: coche('0007', '0800'), lat: 1, lon: 2 }, { id: 'b2', viaje_id: coche('0009', '0800'), lat: 3, lon: 4 }] };
const trenes = [{ viaje: 'T1', lat: 5, lon: 6 }, { viaje: 'T2', lat: 7, lon: 8 }];
const el = (a) => (a ? { id: a.veh.id ?? a.veh.viaje, desde: a.desde } : null);
const capas = [];
const L = {
  latLng: (a, b) => { const [la, lo] = Array.isArray(a) ? a : [a, b]; return { lat: la, lng: lo, distanceTo(o) { return Math.hypot(la - (o.lat ?? o[0]), lo - (o.lng ?? o[1])) * 111000; } }; },
  polyline: (p, o) => { const x = { tipo: 'linea', p, o, addTo() { capas.push(x); return x; } }; return x; },
  circleMarker: (p, o) => { const x = { tipo: 'halo', p, o, addTo() { capas.push(x); return x; } }; return x; },
  marker: (p, o) => { const x = { tipo: o.icon.o.className, p, addTo() { capas.push(x); return x; } }; return x; },
  divIcon: (o) => ({ o }),
};
const estado = { datos, trenes, tramos: {}, siguen: new Map(), marcadores: new Map() };
const peticiones = [];
globalThis.fetch = (u) => { peticiones.push(String(u)); return new Promise(() => {}); };
let repintados = 0;
const s = m.crearSeguimiento({ estado, L, capa: {}, alCambiar: () => { repintados++; } });
const seg = { viaje: coche('0007', '0800'), parada: 'dbus:1', grupo: 'dbus', linea: '5', destino: 'Amara - Gros', color: '#336699' };
const enc = { extend() {} };
const tipos = () => capas.map((c) => c.tipo + (c.o?.dashArray ? ':discontinua' : ''));
// 1) el vehículo del viaje existe pero aún no hay recorrido: se pide y no se dibuja nada
const sinRecorrido = s.pintarSeguimiento(seg, enc);
const tras1 = [capas.length, peticiones.length, peticiones[0]];
// 2) con recorrido: línea blanca, línea de color, flechas, halo y destino
estado.tramos[`${seg.viaje}|dbus:1|`] = { r: { puntos: [[1, 2], [1.01, 2], [1.01, 2.01]], aproximado: false }, lat: 1, lon: 2, t: Date.now() };
const conRecorrido = s.pintarSeguimiento(seg, enc);
const dibujo = tipos();
// 3) el mismo bus para un segundo sentido: un solo halo
const nHalos = () => capas.filter((c) => c.tipo === 'halo').length;
s.pintarSeguimiento(seg, enc);
// 4) recorrido aproximado: discontinuo
capas.length = 0; estado.siguen = new Map();
estado.tramos[`${seg.viaje}|dbus:1|`].r.aproximado = true;
s.pintarSeguimiento(seg, enc);
const aprox = tipos();
const halosBus = nHalos();
// 5) dos trenes (sin `id`) a la vez: cada uno su halo, no comparten la clave undefined
capas.length = 0; estado.siguen = new Map();
for (const v of ['T1', 'T2']) estado.tramos[`${v}|renfe:1|`] = { r: { puntos: [[5, 6], [5.01, 6]], aproximado: false }, lat: 5, lon: 6, t: Date.now() };
estado.tramos['T2|renfe:1|'].lat = 7; estado.tramos['T2|renfe:1|'].lon = 8;
for (const v of ['T1', 'T2']) s.pintarSeguimiento({ ...seg, grupo: 'renfe', viaje: v, parada: 'renfe:1' }, enc);
const halosTrenes = capas.filter((c) => c.tipo === 'halo').length;
console.log(JSON.stringify({
  halosTrenes,
  elegir: {
    propio: el(m.vehiculoQueViene('dbus', coche('0007', '0800'), datos, trenes)),
    anterior: el(m.vehiculoQueViene('dbus', coche('0007', '0900'), datos, trenes)),
    otroCoche: el(m.vehiculoQueViene('dbus', coche('0008', '0900'), datos, trenes)),
    yaPasado: el(m.vehiculoQueViene('dbus', coche('0007', '0700'), datos, trenes)),
    tren: el(m.vehiculoQueViene('renfe', 'T1', datos, trenes)),
    trenAusente: el(m.vehiculoQueViene('renfe', 'T9', datos, trenes)),
    sinViaje: el(m.vehiculoQueViene('dbus', null, datos, trenes)),
    sinDatos: el(m.vehiculoQueViene('dbus', coche('0007', '0800'), null, null)),
  },
  tras1, sinRecorrido, conRecorrido, dibujo, halos: halosBus, aprox,
  sinVehiculo: (() => { const n = capas.length; const r = s.pintarSeguimiento({ ...seg, viaje: coche('0042', '0800') }, enc); return [r, capas.length - n]; })(),
}));
"""


class TestSeguimientoJs(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestSeguimientoJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar seguimiento.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'seg.mjs'
                guion.write_text(HARNES_SEGUIMIENTO, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestSeguimientoJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestSeguimientoJs._salida

    def test_el_vehiculo_es_el_del_viaje_o_el_coche_que_hace_el_anterior(self):
        e = self.s['elegir']
        self.assertEqual(e['propio'], {'id': 'b1', 'desde': None})
        self.assertEqual(e['anterior'], {'id': 'b1', 'desde': '000100020007' + '0800' + '0000'}, 'el mismo coche, aún en su viaje anterior')
        self.assertIsNone(e['otroCoche'], 'otro coche no vale')
        self.assertIsNone(e['yaPasado'], 'un viaje anterior al que hace el coche no es el suyo')
        self.assertEqual(e['tren'], {'id': 'T1', 'desde': None})
        for k in ('trenAusente', 'sinViaje', 'sinDatos'):
            self.assertIsNone(e[k], k)

    def test_sin_recorrido_se_pide_y_no_se_dibuja_nada_nunca_una_recta(self):
        self.assertFalse(self.s['sinRecorrido'])
        self.assertEqual(self.s['tras1'][:2], [0, 1])
        self.assertIn('viaje=', self.s['tras1'][2])
        self.assertIn('lat=', self.s['tras1'][2])

    def test_con_recorrido_se_dibuja_recorrido_flechas_halo_y_destino_una_sola_vez(self):
        self.assertTrue(self.s['conRecorrido'])
        d = self.s['dibujo']
        self.assertEqual(d[:2], ['linea', 'linea'])
        self.assertEqual((d.count('halo'), d.count('destino-bus')), (1, 1))
        self.assertGreaterEqual(d.count('flecha-tramo'), 1)
        self.assertEqual(self.s['halos'], 1, 'el mismo autobús en los dos sentidos: un solo halo')

    def test_un_recorrido_aproximado_se_dibuja_discontinuo(self):
        self.assertIn('linea:discontinua', self.s['aprox'])

    def test_dos_trenes_sin_id_no_comparten_halo(self):
        self.assertEqual(self.s['halosTrenes'], 2)

    def test_replacestate_conserva_el_estado_del_historial(self):
        # «seguir este bus» guarda {seguir} en el historial: cambiar la URL de la selección no debe borrarlo
        for nombre in ('app.js', 'favoritas.js'):
            js = (FRONTAL / nombre).read_text(encoding='utf-8')
            self.assertNotIn('replaceState(null', js, nombre)

    def test_sin_vehiculo_en_el_mapa_no_se_inventa_uno(self):
        self.assertEqual(self.s['sinVehiculo'], [False, 0])


# #150 S3: «seguir este bus» (seguir.js). Lo puro, y el ciclo abrir/cerrar con un DOM de mentira que anota lo que ocurre.
HARNES_SEGUIR = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const m = await import(process.argv[2] + '/seguir.js');
const c = await import(process.argv[2] + '/cerca.js');
const tp = await import(process.argv[2] + '/tusparadas.js');
const ds = { viaje: 'v1', parada: 'euskotren:1', grupo: 'euskotren', operador: 'euskotren', linea: 'E1', destino: 'Hendaia', color: '#1747a6', hora: '10:04', minutos: '4', pasando: '0', posicion: '1' };
const paso = (viaje, minutos, extra) => ({ viaje, minutos, hora: '10:0' + minutos, tiempo_real: true, posicion: true, ...extra });
const dato = (pasos, extra) => ({ lineas: [{ grupo: 'euskotren', linea: 'E1', destino: 'Hendaia', pasos, ...extra }] });
const seg = m.seguimientoDeFila(ds);
const RELOJ = Date.parse('2026-12-10T17:10:00Z');
const fila = c.htmlSalidasCerca({ lineas: [{ grupo: 'euskotren', linea: 'E1', destino: 'Hendaia', color: '#1747a6', parada: 'euskotren:2', pasos: [{ minutos: 4, hora: '10:04', tiempo_real: true, viaje: 'v1', posicion: true }] },
  { grupo: 'dbus', linea: '5', destino: 'Amara', pasos: [{ minutos: 7, hora: '10:07' }] }] }, () => '', 'euskotren:1');
// El ciclo: un DOM de mentira
const elem = (extra) => ({ focus() { document.activeElement = this; }, hidden: false, dataset: {}, style: { setProperty() {} }, textContent: '', disabled: false, oyentes: {}, addEventListener(e, f) { this.oyentes[e] = f; },
  getBoundingClientRect: () => ({ top: 700, bottom: 800, height: 100 }), ...extra });
const e = {};
for (const id of ['#vista-favoritos', '#hoja-asa', '#pildora-bus', '#pb-linea', '#pb-destino', '#pb-cuando', '#pb-etiqueta', '#pb-aviso', '#pb-siguiente', '#pb-abrir', '#pb-cerrar', '#panel-cerca']) e[id] = elem();
e['#hoja-buses'] = elem({ parentElement: { getBoundingClientRect: () => ({ bottom: 800 }) } });
e['#pildora-bus'].hidden = true;
const botonFila = elem(); const filasEnPantalla = [{ dataset: { parada: 'euskotren:1', viaje: 'v1' }, querySelector: () => botonFila }];
e['#panel-cerca'].querySelectorAll = () => filasEnPantalla.filter((f) => !f.deFavoritos);       // lo que hay dentro de Cerca
globalThis.document = { querySelector: (s) => e[s], querySelectorAll: () => filasEnPantalla, activeElement: null, body: { dataset: { vista: 'cerca' } } };
const nombreFoco = () => (document.activeElement === e['#pb-cerrar'] ? 'cerrar' : document.activeElement === botonFila ? 'fila' : document.activeElement === e['#hoja-asa'] ? 'asa' : 'ninguno');

const registro = [];
const ventana = {}; globalThis.window = { innerWidth: 390, addEventListener: (ev, f) => { ventana[ev] = f; } };
globalThis.addEventListener = (ev, f) => { ventana[ev] = f; };      // capa.js (#366) escucha Atrás en la ventana
// replaceState anota si deja la entrada libre (cierre con ✕); back() no debe llamarse nunca (#366)
const historial = { state: null, pushState(s) { this.state = s; registro.push('push'); }, replaceState(s) { this.state = s; registro.push(s.seguir === 'libre' ? 'libre' : 'reusa'); },
  back() { registro.push('back'); } };
globalThis.history = historial;
const temporizadores = [];
globalThis.setTimeout = (f, ms) => { temporizadores.push({ f, ms }); return temporizadores.length; }; globalThis.clearTimeout = () => {};
const capa = (n) => ({ addTo: () => { registro.push('+' + n); } });
const estado = { todas: [{ id: 'euskotren:1', nombre: 'Amara' }], datos: { modo: 'directo', vehiculos: [] }, trenes: [], seguido: null };
const mapa = { getCenter: () => ({ lat: 43.3, lng: -1.98 }), getZoom: () => 15, removeLayer: () => registro.push('-capa'), setView: (c2, z) => registro.push(`vista ${c2.lat} ${z}`), on() {} };
const vivos = { alternarHoja: (a) => registro.push('hoja ' + a), abrirVista: (v) => registro.push('vista ' + v), abrirParadaDe: (p) => registro.push('parada ' + p.id), abrirLinea: (o, l) => registro.push(`ficha ${o} ${l}`),
  repintar: () => registro.push('repintar') };
const s = m.crearSeguir({ estado, mapa, capas: [capa(1), capa(2)], fuera: vivos });
s.iniciar();
const panel = e['#panel-cerca'];
const toca = (dataset, dentroDeFila = true) => panel.oyentes.click({ target: { closest: (sel) => (sel === 'li.salida' ? { dataset } : sel === '.salida-fila' && dentroDeFila ? {} : null) } });
toca(ds);
const focoAlAbrir = nombreFoco();
const tras = { seguido: estado.seguido && [estado.seguido.viaje, estado.seguido.tocado], registro: registro.splice(0), pildora: [e['#pildora-bus'].hidden, e['#pb-linea'].textContent, e['#pb-destino'].textContent, e['#pb-cuando'].textContent, e['#pildora-bus'].dataset.estado, e['#pildora-bus'].style.bottom] };
// otra fila mientras se sigue: no se guarda otro «antes» ni se vuelve a empujar el historial
toca({ ...ds, viaje: 'v2', minutos: '9' });
const otra = { viaje: estado.seguido.viaje, registro: registro.splice(0) };
// una fila sin viaje: abre la parada, no sigue nada
estado.seguido = null; e['#pildora-bus'].hidden = true;
toca({ ...ds, viaje: '' });
const sinViaje = { seguido: estado.seguido, registro: registro.splice(0) };
// fuera de un botón de fila (otra cosa del panel): nada
toca(ds, false);
const fuera = estado.seguido;
toca(ds);
registro.splice(0);
// ya ha pasado: lo que llega no trae el viaje
s.alSalidas('euskotren:1', dato([paso('v2', 9)]));
const pasado = { estado: e['#pildora-bus'].dataset.estado, sig: [e['#pb-siguiente'].hidden, e['#pb-siguiente'].textContent], aviso: e['#pb-aviso'].hidden, cierra: temporizadores.at(-1).ms, registro: registro.splice(0) };
e['#pb-siguiente'].oyentes.click();
const siguiente = { viaje: estado.seguido.viaje, estado: e['#pildora-bus'].dataset.estado, cuando: e['#pb-cuando'].textContent };
registro.splice(0);
// llega la posición del viaje (antes horario): se repinta
s.alSalidas('euskotren:1', dato([paso('v2', 8, { posicion: false })]));
const sinPosicion = { estado: e['#pildora-bus'].dataset.estado, aviso: e['#pb-aviso'].textContent, registro: registro.splice(0) };
// otra parada no cuenta; la repetición tampoco
s.alSalidas('dbus:9', { lineas: [] });
const otraParada = estado.seguido.viaje;
estado.datos.modo = 'simulacion'; s.alSalidas('euskotren:1', dato([])); const enRepeticion = e['#pildora-bus'].dataset.estado; estado.datos.modo = 'directo';
// ✕
e['#pb-cerrar'].oyentes.click();
await new Promise((r) => setImmediate(r));      // el navegador responde al history.back() con un popstate
const focoAlCerrar = nombreFoco();
const cerrado = { seguido: estado.seguido, oculta: e['#pildora-bus'].hidden, registro: registro.splice(0) };
// Cerrar con la fila ya repintada sin ese viaje: el foco va al asa de la hoja
toca(ds); filasEnPantalla.length = 0;
e['#pb-cerrar'].oyentes.click(); await new Promise((r) => setImmediate(r));
const focoSinFila = nombreFoco();
filasEnPantalla.push({ dataset: { parada: 'euskotren:1', viaje: 'v1' }, querySelector: () => botonFila });
// La ficha de la línea: la píldora la abre ya (sin pedir nada antes); sus errores (404, 503) son de la ficha
toca(ds); registro.splice(0);
const habilitada = !e['#pb-abrir'].disabled;
e['#pb-abrir'].oyentes.click();
const abreFicha = { seguido: estado.seguido, registro: registro.splice(0) };
await new Promise((r) => setImmediate(r));      // el popstate del history.back() del cierre
toca(ds);
const trasFicha = e['#pb-abrir'].disabled;      // un 503 de la ficha no deja la píldora desactivada: no se mira
toca({ ...ds, operador: '' });
const sinOperador = e['#pb-abrir'].disabled;
// Atrás y subir la hoja
toca(ds); registro.splice(0);
historial.state = {};      // Atrás: la entrada anterior, sin la marca del seguimiento
ventana.popstate({});
const atras = { seguido: estado.seguido, oculta: e['#pildora-bus'].hidden, registro: registro.splice(0) };
toca(ds); registro.splice(0);
s.cerrar({ hoja: false });
const alSubir = registro.splice(0);
// F2 (#159): una fila de Favoritos (`data-origen`) lleva al mapa sin cerrar lo que empieza y, al cerrar, vuelve con el foco en su fila
vivos.abrirVista = (v, o) => { document.body.dataset.vista = v; registro.push(`vista ${v}${o?.conservarSeguimiento ? ' conservando' : ''}`); };
document.body.dataset.vista = 'favoritos';
const botonFav = elem(), pestanaFav = elem();
e['.pestana-app[data-vista="favoritos"]'] = pestanaFav;
const filasFav = [{ dataset: { parada: 'euskotren:1', viaje: 'v1' }, querySelector: () => botonFav }];
e['#vista-favoritos'].querySelectorAll = () => filasFav;
const tocaFav = (dataset) => e['#vista-favoritos'].oyentes.click({ target: { closest: (sel) => (sel === 'li.salida' ? { dataset } : sel === '.salida-fila' ? {} : null) } });
const nombreFocoFav = () => (document.activeElement === botonFav ? 'fila' : document.activeElement === pestanaFav ? 'pestaña' : 'ninguno');
registro.splice(0);
tocaFav({ ...ds, origen: 'favoritos' });
const favAbre = { seguido: estado.seguido?.origen, registro: registro.splice(0), vista: document.body.dataset.vista };
e['#pb-cerrar'].oyentes.click(); await new Promise((r) => setImmediate(r));
const favCierra = { seguido: estado.seguido, registro: registro.splice(0), foco: nombreFocoFav(), vista: document.body.dataset.vista };
// si la fila ya no está (se quitó la parada), el foco va a la pestaña
tocaFav({ ...ds, origen: 'favoritos' }); filasFav.length = 0; registro.splice(0);
e['#pb-cerrar'].oyentes.click(); await new Promise((r) => setImmediate(r));
const favSinFila = nombreFocoFav();
// una fila sin viaje desde Favoritos: primero el mapa, luego su parada
document.body.dataset.vista = 'favoritos'; registro.splice(0);
tocaFav({ ...ds, viaje: '', origen: 'favoritos' });
const favSinViaje = registro.splice(0);
// el foco no se busca en Cerca: una fila de Cerca con el mismo viaje no lo roba
const cercaIgual = { dataset: { parada: 'euskotren:1', viaje: 'v1' }, querySelector: () => botonFila };
filasEnPantalla.length = 0; filasEnPantalla.push(cercaIgual); filasFav.push({ dataset: { parada: 'euskotren:1', viaje: 'v1' }, querySelector: () => botonFav });
document.body.dataset.vista = 'favoritos'; tocaFav({ ...ds, origen: 'favoritos' });
e['#pb-cerrar'].oyentes.click(); await new Promise((r) => setImmediate(r));
const favFocoPropio = nombreFocoFav();
// y cerrar sin origen (Cerca) no abre ninguna otra vista
document.body.dataset.vista = 'cerca'; registro.splice(0); filasEnPantalla.length = 0; filasEnPantalla.push({ deFavoritos: true, dataset: { parada: 'euskotren:1', viaje: 'v1' }, querySelector: () => botonFav }, cercaIgual);
toca(ds); e['#pb-cerrar'].oyentes.click(); await new Promise((r) => setImmediate(r));
const cercaFocoPropio = nombreFoco();      // Favoritos (oculta) tiene una fila con el mismo viaje: no roba el foco
const cercaSigueIgual = registro.splice(0).filter((x) => x.startsWith('vista ') && x !== 'vista 43.3 15');
// #366: 20 veces seguir y cerrar con ✕ en el mismo turno: reutiliza su entrada y nunca vuelve atrás desde el código
for (let k = 0; k < 20; k++) { toca(ds); e['#pb-cerrar'].oyentes.click(); }
const veinte = { push: registro.filter((x) => x === 'push').length, back: registro.filter((x) => x === 'back').length, abierto: !!estado.seguido };
registro.splice(0);
console.log(JSON.stringify({
  veinte,
  favoritos: { favAbre, favCierra, favSinFila, favSinViaje, favFocoPropio, cercaFocoPropio, cercaSigueIgual },
  fila: [seg, m.seguimientoDeFila({ ...ds, viaje: '' }), m.seguimientoDeFila(null), m.seguimientoDeFila({ ...ds, posicion: '0' }).posicion],
  reubicar: {
    sigue: m.reubicar(dato([paso('v1', 4), paso('v2', 9)]), seg, 'euskotren:1'), pasado: m.reubicar(dato([paso('v2', 9)]), seg, 'euskotren:1'), sinMas: m.reubicar(dato([]), seg, 'euskotren:1'),
    lineaFuera: m.reubicar(dato([paso('v1', 4)]), seg, 'dbus:9'), otraParada: m.reubicar(dato([paso('v1', 4)], { parada: 'euskotren:2' }), seg, 'euskotren:2'),
    delAnden: m.reubicar(dato([paso('v1', 4)], { parada: 'euskotren:2' }), seg, 'euskotren:1').sigue, otroDestino: m.reubicar(dato([paso('v1', 4)], { destino: 'Bilbo' }), seg, 'euskotren:1'),
  },
  textos: { vivo: m.textosPildora(seg, { enVivo: true }, 'Amara'), horario: m.textosPildora(seg, { enVivo: false }, 'Amara'),
    pasado: m.textosPildora({ ...seg, pasado: { siguiente: { minutos: 9 } } }, { enVivo: true }), pasadoSin: m.textosPildora({ ...seg, pasado: { siguiente: null } }, { enVivo: true }),
    repeticion: m.textosPildora(seg, { enVivo: true, repeticion: true }, 'Amara').cuando, pasando: m.textosPildora({ ...seg, pasando: true }, { enVivo: true }).cuando,
    hora: m.textosPildora({ ...seg, minutos: 75 }, { enVivo: true }).cuando,
    simulada: m.textosPildora(seg, { enVivo: true, repeticion: true, relojMs: RELOJ }, 'Amara').cuando,
    simuladaEsperada: `${String(new Date(RELOJ + 4 * 60000).getHours()).padStart(2, '0')}:${String(new Date(RELOJ + 4 * 60000).getMinutes()).padStart(2, '0')}`,
    horarioRepeticion: m.textosPildora(seg, { enVivo: false, repeticion: true, relojMs: RELOJ }).aviso },
  html: fila,
  ciclo: { focoAlAbrir, focoAlCerrar, focoSinFila, habilitada, trasFicha, abreFicha, sinOperador, tras, otra, sinViaje, fuera, pasado, siguiente, sinPosicion, otraParada, enRepeticion, cerrado, atras, alSubir },
}));
"""


class TestSeguirJs(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestSeguirJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar seguir.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'seguir.mjs'
                guion.write_text(HARNES_SEGUIR, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestSeguirJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestSeguirJs._salida

    def test_una_fila_sin_viaje_no_se_sigue(self):
        seg, sin_viaje, nulo, posicion = self.s['fila']
        self.assertEqual((seg['viaje'], seg['parada'], seg['minutos'], seg['posicion']), ('v1', 'euskotren:1', 4, True))
        self.assertEqual(seg.get('origen', 'falta'), '', 'sin vista de origen, no hay a dónde volver')
        self.assertIsNone(sin_viaje)
        self.assertIsNone(nulo)
        self.assertFalse(posicion)

    def test_reubicar_distingue_si_sigue_o_ya_paso_y_no_mezcla_paradas(self):
        r = self.s['reubicar']
        self.assertEqual((r['sigue']['sigue'], r['sigue']['minutos'], r['sigue']['posicion']), (True, 4, True))
        self.assertFalse(r['pasado']['sigue'])
        self.assertEqual(r['pasado']['siguiente']['viaje'], 'v2', 'el siguiente es el próximo viaje de esa línea y sentido')
        self.assertIsNone(r['sinMas']['siguiente'])
        self.assertIsNone(r['lineaFuera'], 'lo que llega de otra parada no cuenta')
        self.assertIsNone(r['sinMas']['siguiente'])
        self.assertIsNone(r['otraParada'])
        self.assertFalse(r['delAnden'], 'la misma línea en otro andén no es tu viaje')
        self.assertFalse(r['otroDestino']['sigue'], 'otro sentido de la misma línea no es tu viaje')

    def test_textos_de_la_pildora(self):
        x = self.s['textos']
        self.assertEqual((x['vivo']['cuando'], x['vivo']['etiqueta'], x['vivo']['aviso']), ('4 min · Amara', 'en directo', None))
        self.assertEqual((x['horario']['etiqueta'], x['horario']['aviso']['hora']), ('horario', '10:04'), 'sin posición: según horario, nunca «en directo»')
        self.assertEqual(x['pasado']['aviso'], {'clave': 'Ya ha pasado · seguir el siguiente ({n} min)', 'n': 9, 'accion': True})
        self.assertEqual(x['pasadoSin']['aviso'], {'clave': 'Ya ha pasado'})
        # #317 (revisor de #445): en la repetición, los minutos de la fila son de ahora (planificador) y el bus, de la grabación: sin hora
        self.assertEqual((x['repeticion'], x['simulada']), ('Amara', 'Amara'), 'en repetición, ni hora ni cuenta atrás: solo la parada')
        self.assertEqual(x['horarioRepeticion'], {'clave': 'Sin posición en directo · según horario'}, 'la hora no sale dos veces')
        self.assertEqual(x['pasando'], 'Pasando')
        self.assertEqual(x['hora'], '10:04', 'pasada la hora, la hora y no «75 min»')

    def test_las_filas_son_botones_con_flecha_y_dicen_a_donde_llevan(self):
        h = self.s['html']
        self.assertEqual(h.count('class="salida-fila"'), 2)
        self.assertEqual(h.count('<span class="chev" aria-hidden="true">›</span>'), 2)
        self.assertIn('aria-label="Ver en el mapa, E1 → Hendaia, 4 min"', h)
        self.assertIn('aria-label="Abrir la parada, 5 → Amara, 7 min"', h, 'sin viaje que seguir, la fila abre la parada')
        self.assertIn('data-parada="euskotren:2"', h, 'el andén del que sale cada línea, no el de la estación')
        self.assertIn('data-parada="euskotren:1"', h)
        self.assertIn('data-posicion="1"', h)
        self.assertIn('data-hora="10:04"', h)

    def test_tocar_una_fila_la_sigue_y_la_hoja_se_recoge(self):
        c = self.s['ciclo']
        self.assertEqual(c['tras']['seguido'], ['v1', False])
        self.assertEqual(c['tras']['registro'], ['-capa', '-capa', 'push', 'hoja false', 'repintar'])
        hidden, linea, destino, cuando, estado, bottom = c['tras']['pildora']
        self.assertEqual((hidden, linea, destino, cuando, estado), (False, 'E1', '→ Hendaia', '4 min · Amara', 'horario'), 'sin vehículo en el mapa del arnés: según horario')
        self.assertEqual(bottom, '110px', 'justo encima del borde real de la hoja (100 px de alto + 10)')

    def test_otra_fila_cambia_de_viaje_sin_apilar_historial(self):
        c = self.s['ciclo']
        self.assertEqual(c['otra']['viaje'], 'v2')
        self.assertNotIn('push', c['otra']['registro'])
        self.assertNotIn('-capa', c['otra']['registro'])

    def test_una_fila_sin_viaje_abre_la_parada_y_fuera_del_boton_no_hace_nada(self):
        c = self.s['ciclo']
        self.assertIsNone(c['sinViaje']['seguido'])
        self.assertEqual(c['sinViaje']['registro'], ['parada euskotren:1'])
        self.assertIsNone(c['fuera'])

    def test_ya_ha_pasado_ofrece_el_siguiente_y_se_cierra_solo_si_nadie_toca(self):
        c = self.s['ciclo']
        p = c['pasado']
        self.assertEqual(p['estado'], 'pasado')
        self.assertEqual((p['sig'], p['aviso']), ([False, 'Ya ha pasado · seguir el siguiente (9 min)'], True))
        self.assertEqual(p['cierra'], 20000)
        self.assertIn('repintar', p['registro'], 'ya no se enseña el vehículo ni su recorrido')
        self.assertEqual((c['siguiente']['viaje'], c['siguiente']['estado']), ('v2', 'horario'))
        self.assertIn('9 min', c['siguiente']['cuando'])

    def test_si_cambia_si_da_posicion_se_repinta_y_otras_paradas_y_la_repeticion_no_cuentan(self):
        c = self.s['ciclo']
        self.assertIn('repintar', c['sinPosicion']['registro'])
        self.assertIn('Sin posición en directo · según horario', c['sinPosicion']['aviso'])
        self.assertEqual(c['otraParada'], 'v2')
        self.assertNotEqual(c['enRepeticion'], 'pasado', 'en repetición los viajes no se comparan con el reloj del servidor')

    def test_veinte_ciclos_de_seguir_sin_back_y_sin_apilar_366(self):
        self.assertEqual(self.s['veinte'], {'push': 0, 'back': 0, 'abierto': False}, 'reutiliza la entrada libre del seguimiento anterior, sin back()')

    def test_cerrar_devuelve_la_vista_la_hoja_y_las_capas_y_atras_hace_lo_mismo(self):
        c = self.s['ciclo']
        self.assertTrue(c['cerrado']['oculta'])
        self.assertIsNone(c['cerrado']['seguido'])
        self.assertEqual(c['cerrado']['registro'], ['libre', '+1', '+2', 'repintar', 'vista 43.3 15', 'hoja true'], 'el ✕ deja libre la entrada, sin back() (#366)')
        self.assertIsNone(c['atras']['seguido'])
        self.assertFalse({'back', 'libre'} & set(c['atras']['registro']), 'si el cierre viene de Atrás, no se toca el historial')
        self.assertIn('hoja true', c['atras']['registro'])
        self.assertNotIn('hoja true', c['alSubir'], 'al subir la hoja ya está abierta: no se vuelve a abrir')
        self.assertIn('vista 43.3 15', c['alSubir'])

    def test_el_foco_va_a_la_pildora_y_vuelve_a_la_fila(self):
        c = self.s['ciclo']
        self.assertEqual(c['focoAlAbrir'], 'cerrar', 'al recoger la hoja, el foco a la ✕ (no se queda en body)')
        self.assertEqual(c['focoAlCerrar'], 'fila', 'al cerrar, a la fila de la que venías')
        self.assertEqual(c['focoSinFila'], 'asa', 'si la fila ya no está, al asa de la hoja')

    def test_la_pildora_abre_la_ficha_de_su_operador_sin_pedir_nada_antes(self):
        c = self.s['ciclo']
        self.assertTrue(c['habilitada'])
        self.assertEqual(c['abreFicha']['registro'][-2:], ['vista lineas', 'ficha euskotren E1'], 'la vista y la ficha, a la vez y sin comprobar nada antes')
        self.assertIsNone(c['abreFicha']['seguido'])
        self.assertFalse(c['trasFicha'], 'si la ficha falla (503…), la píldora sigue activa para el próximo toque')
        self.assertTrue(c['sinOperador'], 'sin operador_id no hay ficha que abrir')

    def test_seguir_desde_favoritos_lleva_al_mapa_sin_cerrarse_y_al_cerrar_vuelve_con_el_foco_en_la_fila(self):
        f = self.s['favoritos']
        self.assertEqual(f['favAbre']['seguido'], 'favoritos')
        self.assertEqual(f['favAbre']['vista'], 'mapa', 'Favoritos cubre el mapa: se pasa al mapa')
        self.assertIn('vista mapa conservando', f['favAbre']['registro'], 'sin cerrar el seguimiento que empieza')
        self.assertIsNone(f['favCierra']['seguido'])
        self.assertEqual((f['favCierra']['vista'], f['favCierra']['foco']), ('favoritos', 'fila'), 'vuelve a Favoritos con el foco en la fila de la que venías')
        self.assertEqual(f['favSinFila'], 'pestaña', 'si la fila ya no está, al botón de Favoritos de la barra (nunca a body)')
        self.assertEqual(f['favFocoPropio'], 'fila', 'la fila se busca solo en Favoritos')

    def test_una_fila_de_favoritos_sin_viaje_abre_el_mapa_y_luego_la_parada(self):
        self.assertEqual(self.s['favoritos']['favSinViaje'], ['vista mapa', 'parada euskotren:1'])

    def test_cerrar_un_seguimiento_de_cerca_no_abre_otra_vista_y_su_foco_no_va_a_favoritos(self):
        self.assertEqual(self.s['favoritos']['cercaSigueIgual'], [])
        self.assertEqual(self.s['favoritos']['cercaFocoPropio'], 'fila', 'una fila oculta de Favoritos con el mismo viaje no roba el foco de Cerca')

    def test_textos_nuevos_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('Ver en el mapa, {fila}', 'Abrir la parada, {fila}', 'Ya ha pasado · seguir el siguiente ({n} min)', 'Ya ha pasado',
                      'Sin posición en directo · según horario {hora}', 'Sin posición en directo · según horario'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera e inglés')

    def test_la_pildora_y_sus_avisos_estan_en_la_pagina(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="pb-cuando" role="status" aria-live="polite"', html)
        self.assertIn('id="pb-aviso" role="status" aria-live="polite"', html)
        self.assertIn('aria-label="Cerrar">✕', html)


# F1 (#158): preparación de Favoritos. Orden y deshacer son funciones puras; el tope de 12 líneas se aplica al añadir (nunca al
# leer) y el guardado está protegido. `crearFavoritas` se prueba con un DOM mínimo y un localStorage que puede fallar.
HARNES_F1 = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const f = await import(process.argv[2] + '/favoritas.js');
const lm = await import(process.argv[2] + '/lineasmapa.js');
const sg = await import(process.argv[2] + '/seguir.js');
const nodos = [];
const crear = () => { const n = { hijos: [], clases: new Set(), _texto: '', get textContent() { return this._texto; }, set textContent(v) { this._texto = v; this.hijos = []; }, hidden: true, listeners: {},
  append(...x) { this.hijos.push(...x); }, addEventListener(e, fn) { this.listeners[e] = fn; },
  classList: { toggle: (c, v) => (v ? n.clases.add(c) : n.clases.delete(c)) } }; return n; };
const toast = crear();
globalThis.document = { querySelector: (s) => (s === '#toast' ? toast : null), createElement: () => crear(), body: { dataset: { vista: 'lineas' } } };
const linea = (i) => ({ clave: `dbus|L${i}`, operador: 'dbus', linea: `L${i}`, grupo: 'dbus', color: '#123456', destinos: ['A', 'B'] });
const montar = (n, almacen) => {
  globalThis.localStorage = almacen;
  const vl = { favoritas: Array.from({ length: n }, (_, i) => linea(i)) };
  const estado = { enMapa: new Set() };
  let cambios = 0;
  const lmx = { lineasEnMapa: () => lm.unirLineas(vl.favoritas, []), lineasMostradas: () => [], lineaFoco: () => null, favEnMapa: () => [], modoDe: () => 'cerca',
    esVista: () => false, esFavorita: (l) => vl.favoritas.some((x) => x.clave === `${l.operador}|${l.linea}`), cambiaronLineasMapa: () => { cambios++; }, quitarVista() {}, pintarMias() {} };
  const fav = f.crearFavoritas({ estado, L: {}, mapa: {}, vl, lm: lmx, fuera: {} });
  return { fav, vl, cambios: () => cambios };
};
const memoria = {};
const bien = { getItem: (k) => memoria[k] ?? null, setItem: (k, v) => { memoria[k] = v; } };
const lleno = montar(14, bien);                                   // 14 sembradas (de una versión sin tope): se ven todas y no se reescribe nada
const vistas14 = lm.unirLineas(lleno.vl.favoritas, []).length;
const escrituras = Object.keys(memoria).length;
const quince = lleno.fav.alternarFavoritaLinea({ operador: 'dbus', linea: 'NUEVA', grupo: 'dbus' });
const aviso15 = toast.hijos[0].textContent;
const sinEscribir = escrituras === Object.keys(memoria).length;
const doce = montar(11, bien);
const treceava = [doce.fav.alternarFavoritaLinea({ operador: 'dbus', linea: 'X12' }), doce.vl.favoritas.length,
  doce.fav.alternarFavoritaLinea({ operador: 'dbus', linea: 'X13' }), doce.vl.favoritas.length];
const quitando = montar(14, bien);                                // con el tope superado, quitar sí se puede
const quitada = [quitando.fav.alternarFavoritaLinea({ operador: 'dbus', linea: 'L0' }), quitando.vl.favoritas.length];
const roto = montar(2, { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); } });
const sinEspacio = [roto.fav.alternarFavoritaLinea({ operador: 'dbus', linea: 'NUEVA' }), roto.vl.favoritas.map((x) => x.linea), roto.cambios(), toast.hijos[0].textContent,
  roto.fav.alternarFavoritaLinea({ operador: 'dbus', linea: 'L0' }), roto.vl.favoritas.map((x) => x.linea)];
// El aviso con botón de acción: abajo (clase), 8 s, y el botón ejecuta y lo cierra
const temporizadores = [];
globalThis.setTimeout = (fn, ms) => { temporizadores.push(ms); return temporizadores.length; };
globalThis.clearTimeout = () => {};
let deshecho = 0;
const t1 = montar(1, bien);
t1.fav.mostrarToast('Línea quitada', { texto: 'Deshacer', alPulsar: () => { deshecho++; } });
const conAccion = [toast.clases.has('toast-accion'), toast.hijos.length, toast.hijos[1].textContent, toast.hidden, temporizadores.at(-1)];
toast.hijos[1].listeners.click();
const trasPulsar = [deshecho, toast.hidden];
t1.fav.mostrarToast('Enlace copiado');
const sinAccion = [toast.clases.has('toast-accion'), toast.hijos.length, temporizadores.at(-1)];
const ab = ['a', 'b', 'c'];
const unico = ['x'];
const quitadoB = f.quitarElemento(ab, 1);
console.log(JSON.stringify({
  sembradas: [vistas14, escrituras, quince, aviso15, lleno.vl.favoritas.length, sinEscribir],
  treceava, quitada, sinEspacio, conAccion, trasPulsar, sinAccion,
  mover: [f.moverElemento(ab, 1, -1), f.moverElemento(ab, 1, 1), f.moverElemento(ab, 0, -1) === ab, f.moverElemento(ab, 2, 1) === ab, f.moverElemento(unico, 0, 1) === unico,
    f.moverElemento(unico, 0, -1) === unico, f.moverElemento(ab, 9, -1) === ab, f.moverElemento(ab, -1, 1) === ab, ab],
  quitar: [quitadoB.lista, quitadoB.quitado, f.quitarElemento(ab, 5).quitado, f.quitarElemento(unico, 0).lista],
  restaurar: [f.restaurarElemento(quitadoB.lista, quitadoB.quitado), f.restaurarElemento(['a'], { elemento: 'z', indice: 5 }), f.restaurarElemento(f.quitarElemento(ab, 0).lista, f.quitarElemento(ab, 0).quitado),
    f.restaurarElemento(f.quitarElemento(ab, 2).lista, f.quitarElemento(ab, 2).quitado), f.restaurarElemento([], f.quitarElemento(unico, 0).quitado),
    f.restaurarElemento(ab, quitadoB.quitado), f.restaurarElemento(ab, null) === ab],
  conNueva: [f.conLineaNueva([1, 2], 3, 3), f.conLineaNueva([1, 2, 3], 4, 3).length, f.conLineaNueva(Array(14).fill(0), 1) .length, f.MAX_FAVORITAS],
  origen: [sg.vistaDeVuelta('favoritos'), sg.vistaDeVuelta('cerca'), sg.vistaDeVuelta(''), sg.vistaDeVuelta(undefined), sg.seguimientoDeFila({ viaje: 'v', parada: 'p', origen: 'favoritos' }).origen],
  unir: lm.unirLineas([linea(1), linea(2)], [linea(2), linea(3)]).map((x) => x.linea),
}));
"""


class TestFavoritasPreparacion(unittest.TestCase):
    """#158 (F1): tope de 12 al añadir (sin recortar lo guardado), guardado protegido, aviso con acción y orden/deshacer puros."""

    _salida = None

    @property
    def s(self):
        if TestFavoritasPreparacion._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar favoritas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'f1.mjs'
                guion.write_text(HARNES_F1, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFavoritasPreparacion._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFavoritasPreparacion._salida

    def test_catorce_guardadas_se_ven_todas_y_la_quince_no_se_guarda(self):
        vistas, escrituras, quince, aviso, total, igual = self.s['sembradas']
        self.assertEqual(vistas, 14, 'al leer nunca se recorta')
        self.assertEqual(escrituras, 0, 'leer no reescribe la clave')
        self.assertFalse(quince)
        self.assertEqual(aviso, 'Máximo 12 líneas guardadas')
        self.assertEqual(total, 14)
        self.assertTrue(igual, 'y el intento tampoco escribe')

    def test_el_tope_es_de_doce_al_añadir_y_quitar_siempre_se_puede(self):
        self.assertEqual(self.s['treceava'], [True, 12, False, 12])
        self.assertEqual(self.s['quitada'], [True, 13])

    def test_si_el_movil_no_guarda_la_lista_queda_como_estaba_y_avisa(self):
        añadir, lista, cambios, aviso, quitar, lista2 = self.s['sinEspacio']
        self.assertEqual((añadir, lista, cambios), (False, ['L0', 'L1'], 0), 'no cambia el mapa ni lo que dicen las estrellas')
        self.assertEqual(aviso, 'No se pudo guardar la línea en este dispositivo')
        self.assertEqual((quitar, lista2), (False, ['L0', 'L1']), 'tampoco quita si no puede guardar')

    def test_el_aviso_con_accion_va_abajo_dura_8_s_y_su_boton_actua(self):
        self.assertEqual(self.s['conAccion'], [True, 2, 'Deshacer', False, 8000])
        self.assertEqual(self.s['trasPulsar'], [1, True])
        self.assertEqual(self.s['sinAccion'], [False, 1, 6000], 'el aviso sin acción es el de siempre')

    def test_mover_y_quitar_y_restaurar_en_su_posicion(self):
        m = self.s['mover']
        self.assertEqual(m[:2], [['b', 'a', 'c'], ['a', 'c', 'b']])
        self.assertTrue(all(m[2:8]), 'extremos, lista de 1 e índices fuera: la misma lista')
        self.assertEqual(m[8], ['a', 'b', 'c'], 'no toca la original')
        lista, quitado, nada, vacia = self.s['quitar']
        self.assertEqual((lista, quitado, nada, vacia), (['a', 'c'], {'elemento': 'b', 'indice': 1}, None, []))
        r = self.s['restaurar']
        self.assertEqual(r[0], ['a', 'b', 'c'])
        self.assertEqual(r[1], ['a', 'z'], 'si la lista es ahora más corta, al final')
        self.assertEqual((r[2], r[3], r[4]), (['a', 'b', 'c'], ['a', 'b', 'c'], ['x']), 'primero, último y lista de 1')
        self.assertEqual(r[5], ['a', 'b', 'c'], 'sin duplicar')
        self.assertTrue(r[6])

    def test_tope_solo_al_añadir(self):
        self.assertEqual(self.s['conNueva'], [[1, 2, 3], 3, 14, 12])

    def test_seguir_acepta_una_vista_de_origen(self):
        self.assertEqual(self.s['origen'], ['favoritos', None, None, None, 'favoritos'])

    def test_unir_lineas_sin_repetir_y_sin_tope(self):
        self.assertEqual(self.s['unir'], ['L1', 'L2', 'L3'])

    def test_textos_nuevos_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('Máximo {n} líneas guardadas', 'No se pudo guardar la línea en este dispositivo'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera e inglés')


# #158 (revisión): la API admite 12 líneas por petición y el enlace de importar solo añade; nunca quita lo guardado.
HARNES_F1_API = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, uno, varios, datos) => t(n === 1 ? uno : varios, { n, ...datos });
const f = await import(process.argv[2] + '/favoritas.js');
const nodo = () => ({ hidden: true, innerHTML: '', textContent: '', hijos: [], classList: { toggle() {} }, append() {}, addEventListener() {}, querySelector: () => nodo(), querySelectorAll: () => [] });
const toasts = [];
const toast = { ...nodo(), append(x) { toasts.push(x.textContent); } };
const nodos = { '#toast': toast, '#chip-lineas': nodo(), '#favoritas-mapa': nodo() };
globalThis.document = { querySelector: (s) => nodos[s] || null, createElement: () => nodo(), body: { dataset: { vista: 'mapa' } } };
const peticiones = [];
globalThis.fetch = async (url) => {
  const ls = new URL(url, 'http://x').searchParams.getAll('l');
  peticiones.push(ls.length);
  if (ls.length > 12) return { ok: false, status: 422, json: async () => ({}) };
  return { ok: true, status: 200, json: async () => ({ favoritas: ls.map((x) => { const [operador, linea] = x.split(':'); return { clave: `${operador}|${linea}`, operador, linea, sentidos: [] }; }) }) };
};
const linea = (i) => ({ clave: `dbus|L${i}`, operador: 'dbus', linea: `L${i}`, grupo: 'dbus' });
const montar = (n, vistas, almacen) => {
  globalThis.localStorage = almacen;
  const vl = { favoritas: Array.from({ length: n }, (_, i) => linea(i)) };
  const estado = { enMapa: new Set(), fav: [], viajesCerca: new Set(), yo: null };
  const todas = () => [...vl.favoritas, ...vistas];
  const lm = { lineasEnMapa: todas, lineasMostradas: () => [], lineaFoco: () => null, favEnMapa: () => [], modoDe: () => 'cerca', esVista: () => false,
    esFavorita: () => false, cambiaronLineasMapa() {}, quitarVista() {}, pintarMias() {} };
  const fav = f.crearFavoritas({ estado, L: {}, mapa: {}, vl, lm, fuera: { pintar() {}, pintarTrenes() {} } });
  return { fav, vl, estado };
};
const escrituras = [];
const bien = { setItem: (k, v) => { escrituras.push(v); } };
const rota = { setItem: () => { throw new Error('QuotaExceededError'); } };
const trece = montar(12, [linea(99)], bien);
await trece.fav.cargarFavoritas();
const conTiempos = [peticiones.slice(), trece.estado.fav.length];
const enlace = (n) => { globalThis.location = new URL('https://x.eus/mapa?favoritas=' + Array.from({ length: n }, (_, i) => `dbus:N${i}`).join(',')); globalThis.history = { state: null, replaceState() {} }; };
const importar = async (guardadas, pedidas, almacen) => {
  toasts.length = 0; escrituras.length = 0; enlace(pedidas);
  const m = montar(guardadas, [], almacen);
  await m.fav.importarFavoritas();
  return [m.vl.favoritas.length, m.vl.favoritas.slice(0, guardadas).every((x, i) => x.linea === `L${i}`), toasts.at(-1), escrituras.length];
};
console.log(JSON.stringify({
  conTiempos,
  tandas: [f.tandas(Array(13).fill(0)).map((x) => x.length), f.tandas([]), f.tandas(Array(24).fill(0)).map((x) => x.length)],
  catorce: await importar(14, 3, bien),
  hueco: await importar(10, 5, bien),
  lleno: await importar(12, 2, bien),
  roto: await importar(5, 2, rota),
  importadas: [f.favoritasConImportadas(Array.from({ length: 14 }, (_, i) => linea(i)), ['a:1'], []).length, f.favoritasConImportadas(Array.from({ length: 10 }, (_, i) => linea(i)), ['a:1', 'a:2', 'a:3'], []).length],
}));
"""


class TestFavoritasApiEImportar(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFavoritasApiEImportar._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar favoritas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'f1api.mjs'
                guion.write_text(HARNES_F1_API, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFavoritasApiEImportar._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFavoritasApiEImportar._salida

    def test_con_mas_de_doce_lineas_se_piden_en_tandas_y_hay_tiempos_de_todas(self):
        peticiones, total = self.s['conTiempos']
        self.assertEqual(peticiones, [12, 1], 'la API rechaza (422) más de 12 por petición')
        self.assertEqual(total, 13, 'las respuestas se unen: ninguna línea se queda sin tiempos')
        self.assertEqual(self.s['tandas'], [[12, 1], [], [12, 12]])

    def test_importar_un_enlace_solo_anade_y_nunca_quita_lo_guardado(self):
        total, intactas, aviso, escrituras = self.s['catorce']
        self.assertEqual((total, intactas, escrituras), (14, True, 0), 'con 14 guardadas no se recorta ni se reescribe')
        self.assertEqual(aviso, 'Máximo 12 líneas guardadas')
        self.assertEqual(self.s['lleno'][2:], ['Máximo 12 líneas guardadas', 0])
        self.assertEqual(self.s['importadas'], [14, 12])

    def test_importar_avisa_de_las_que_se_añaden_de_verdad(self):
        total, intactas, aviso, escrituras = self.s['hueco']
        self.assertEqual((total, intactas, escrituras), (12, True, 1))
        self.assertEqual(aviso, 'Añadidas 2 favoritas. No caben 3 más. Máximo 12 líneas.', 'con 10 guardadas y 5 pedidas, caben 2 y se avisa de las otras 3')

    def test_si_el_movil_no_guarda_al_importar_no_cambia_nada(self):
        total, intactas, aviso, _ = self.s['roto']
        self.assertEqual((total, intactas), (5, True))
        self.assertEqual(aviso, 'No se pudo guardar la línea en este dispositivo')


# F2 (#159): pestaña Favoritos. Lo guardado en el formato de v0.70.1 se lee tal cual y no se reescribe hasta editar; las salidas de las
# paradas guardadas solo se piden con Favoritos abierto; la ★ de Favoritos quita con «Deshacer»; el aviso de una vez; el aviso con
# acción se pausa con el puntero o el foco encima.
HARNES_F2 = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, uno, varios, p) => t(n === 1 ? uno : varios, { n, ...p });
const tp = await import(process.argv[2] + '/tusparadas.js');
const fa = await import(process.argv[2] + '/favoritas.js');
const fv = await import(process.argv[2] + '/favoritos.js');
const lm = await import(process.argv[2] + '/lineasmapa.js');
const par = (id, extra) => ({ id, nombre: 'Parada ' + id, grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98, ...extra });
const linea = (i, extra) => ({ clave: `dbus|L${i}`, operador: 'dbus', linea: `L${i}`, grupo: 'dbus', color: '#123456', destinos: ['A', 'B'], ...extra });
// 1) Formato de v0.70.1 (3 paradas, una con `ids`; 4 líneas, una sin destinos; una entrada rota en cada lista)
const paradasCrudas = [par('dbus:1'), { id: 'roto' }, par('euskotren:1', { tipo: 'tren', grupo: 'euskotren', ids: ['euskotren:1', 'euskotren:2'] }), par('renfe:1', { grupo: 'renfe', tipo: 'tren' })];
const lineasCrudas = [linea(1), null, linea(2, { destinos: undefined }), { clave: 'x' }, linea(3), linea(4), linea(1)];
const crudoP = JSON.stringify(paradasCrudas), crudoL = JSON.stringify(lineasCrudas);
const escrituras = [];
const almacen = { getItem: (k) => (k === tp.CLAVE_PARADAS ? crudoP : k === 'plataforma.favoritas' ? crudoL : null), setItem: (k, v) => { escrituras.push([k, v]); } };
let intervalos = [];
globalThis.setInterval = (f) => { intervalos.push(f); return intervalos.length; };
const cajas = {};
const caja = (sel) => (cajas[sel] ||= { innerHTML: '', hidden: false, escuchas: 0, querySelectorAll: () => [], focus() {} });
globalThis.document = { querySelector: (s) => (['#fav-paradas', '#vista-favoritos'].includes(s) ? caja(s) : null), querySelectorAll: () => [], body: { dataset: { vista: 'mapa' } } };
const pedidas = [];
const paradas = { salidasDe: async (p) => { pedidas.push(p.id); return { lineas: [] }; }, abrirParadaDe() {} };
const avisos = [];
const cambios = [];
const montarTus = (alm, opciones = {}) => {
  const estado = { yo: null, seguido: null };
  const tus = tp.crearTusParadas({ estado, paradas, avisoBreve: (x) => avisos.push(x), etiquetaSalida: () => '', refrescoMs: 1, almacen: alm,
    abrirVista() {}, avisar: (txt, acc) => avisos.push([txt, acc?.texto, acc]), alCambiar: () => cambios.push(1), hayLineas: () => true, ...opciones });
  return { tus, estado, tick: intervalos.at(-1) };
};
const { tus, estado, tick } = montarTus(almacen);
const leidas = tus.lista().map((p) => p.id);
document.body.dataset.vista = 'favoritos'; tus.pintar();
const pintadas = [(caja('#fav-paradas').innerHTML.match(/tus-parada" data-id="[^"]+"/g) || []).map((x) => x.split('"')[2]), pedidas.length];
const sinEscribir = escrituras.length;
const lasLineas = fa.lineasValidas(JSON.parse(crudoL));
const unaVacia = (() => { const m = montarTus({ getItem: () => '[]', setItem() {} }, { hayLineas: () => true }); m.tus.pintar(); return caja('#fav-paradas').innerHTML; })();
const ninguna = (() => { const m = montarTus({ getItem: () => '[]', setItem() {} }, { hayLineas: () => false }); m.tus.pintar(); return caja('#fav-paradas').innerHTML; })();
// 2) Peticiones de salidas: solo con Favoritos abierto (o siguiendo un viaje que empezó ahí, y solo esa parada)
const peticiones = async (vista, seguido = null) => { document.body.dataset.vista = vista; estado.seguido = seguido; pedidas.length = 0; tick(); await new Promise((r) => setImmediate(r)); return pedidas.slice(); };
document.body.dataset.vista = 'mapa'; pedidas.length = 0; tus.pintar();
const pintarFuera = pedidas.slice();
const refresco = {
  mapa: await peticiones('mapa'), cerca: await peticiones('cerca'), lineas: await peticiones('lineas'), info: await peticiones('info'),
  favoritos: await peticiones('favoritos'),
  siguiendo: await peticiones('mapa', { origen: 'favoritos', parada: 'euskotren:2' }),
  siguiendoDeCerca: await peticiones('mapa', { origen: '', parada: 'dbus:1' }),
  siguiendoOtra: await peticiones('mapa', { origen: 'favoritos', parada: 'dbus:9' }),
};
// 3) La ★ de Favoritos quita y deja deshacer en su posición; si el móvil no guarda, no cambia nada
const memoria = { [tp.CLAVE_PARADAS]: JSON.stringify([par('a'), par('b'), par('c')]) };
const mem = { getItem: (k) => memoria[k] ?? null, setItem: (k, v) => { memoria[k] = v; } };
const q = montarTus(mem);
avisos.length = 0; cambios.length = 0;
const quito = q.tus.quitarConDeshacer(par('b'));
const trasQuitar = [quito, q.tus.lista().map((p) => p.id), JSON.parse(memoria[tp.CLAVE_PARADAS]).map((p) => p.id), cambios.length, avisos[0].slice(0, 2)];
avisos[0][2].alPulsar();
const trasDeshacer = [q.tus.lista().map((p) => p.id), JSON.parse(memoria[tp.CLAVE_PARADAS]).map((p) => p.id), cambios.length];
avisos[0][2].alPulsar();
const dobleDeshacer = q.tus.lista().map((p) => p.id);
const rota = montarTus({ getItem: () => JSON.stringify([par('a'), par('b')]), setItem: () => { throw new Error('QuotaExceededError'); } });
avisos.length = 0;
const sinEspacio = [rota.tus.quitarConDeshacer(par('a')), rota.tus.lista().map((p) => p.id), avisos.map((a) => (Array.isArray(a) ? a[0] : a))];
const desconocida = q.tus.quitarConDeshacer(par('zzz'));
// 4) Lo mismo con las líneas (y vuelve al mapa)
const toast = (() => { const n = { hijos: [], clases: new Set(), _texto: '', hidden: true, listeners: {}, get textContent() { return this._texto; }, set textContent(v) { this._texto = v; this.hijos = []; },
  append(...x) { this.hijos.push(...x); }, addEventListener(e, fn) { this.listeners[e] = fn; }, classList: { toggle: (c, v) => (v ? n.clases.add(c) : n.clases.delete(c)) } }; return n; })();
const hijo = () => ({ listeners: {}, addEventListener(e, fn) { this.listeners[e] = fn; }, set textContent(v) { this._t = v; }, get textContent() { return this._t; } });
const activos = new Set(); let id = 0;
globalThis.setTimeout = (fn, ms) => { activos.add(++id); return id; };
globalThis.clearTimeout = (h) => { activos.delete(h); };
const memL = {}; globalThis.localStorage = { getItem: (k) => memL[k] ?? null, setItem: (k, v) => { memL[k] = v; } };
globalThis.document = { querySelector: (s) => (s === '#toast' ? toast : null), createElement: () => hijo(), querySelectorAll: () => [], body: { dataset: { vista: 'favoritos' } } };
const montarLineas = (n, almacen) => {
  globalThis.localStorage = almacen;
  const vl = { favoritas: Array.from({ length: n }, (_, i) => linea(i)) };
  const estado2 = { enMapa: new Set(), fav: [], vistas: [] };
  const log = { mapa: 0, favoritos: 0 };
  const lmx = { lineasEnMapa: () => lm.unirLineas(vl.favoritas, []), lineasMostradas: () => [], lineaFoco: () => null, favEnMapa: () => [], modoDe: () => 'cerca',
    esVista: () => false, esFavorita: (l) => vl.favoritas.some((x) => x.clave === `${l.operador}|${l.linea}`), cambiaronLineasMapa: () => { log.mapa++; }, quitarVista() {}, pintarMias() {} };
  const fav = fa.crearFavoritas({ estado: estado2, L: {}, mapa: {}, vl, lm: lmx, fuera: { repintarFavoritos: () => { log.favoritos++; } } });
  return { fav, vl, log };
};
const ml = montarLineas(4, localStorage);
const quitoL = ml.fav.quitarFavoritaConDeshacer(linea(1));
const textoToast = [toast.hijos[0].textContent, toast.hijos[1].textContent, toast.clases.has('toast-accion')];
const trasQuitarL = [quitoL, ml.vl.favoritas.map((x) => x.linea), JSON.parse(memL['plataforma.favoritas']).map((x) => x.linea), ml.log.mapa, ml.log.favoritos, textoToast];
toast.hijos[1].listeners.click();
const trasDeshacerL = [ml.vl.favoritas.map((x) => x.linea), JSON.parse(memL['plataforma.favoritas']).map((x) => x.linea), ml.log.mapa, ml.log.favoritos];
const rotoL = montarLineas(2, { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); } });
const sinEspacioL = [rotoL.fav.quitarFavoritaConDeshacer(linea(0)), rotoL.vl.favoritas.map((x) => x.linea), toast.hijos[0].textContent];
// 5) El aviso con acción no se cierra con el puntero encima ni con el foco dentro
const pausa = montarLineas(1, localStorage);
activos.clear();
pausa.fav.mostrarToast('Línea quitada', { texto: 'Deshacer', alPulsar() {} });
const corriendo = activos.size;
toast.listeners.pointerenter();
const trasEntrar = activos.size;
toast.listeners.pointerleave();
const trasSalir = activos.size;
toast.listeners.focusin();
const trasFoco = activos.size;
toast.listeners.focusout();
const trasSoltar = activos.size;
// 6) El aviso de una sola vez
const vistaAlmacen = {}; const alm = { getItem: (k) => vistaAlmacen[k] ?? null, setItem: (k, v) => { vistaAlmacen[k] = v; } };
const mostrados = []; const vistas = [];
const favStub = { mostrarToast: (txt, acc) => mostrados.push([txt, acc.texto, acc]), pintarTusLineas() {} };
const crearFv = (nParadas, nLineas, almacenFv) => fv.crearFavoritos({ vl: { favoritas: Array(nLineas).fill(0) }, tus: { lista: () => Array(nParadas).fill(0), pintar() {} }, favoritas: favStub, almacen: almacenFv, abrirVista: (v) => vistas.push(v) });
const unaVez = [crearFv(2, 1, alm).avisoUnico(), crearFv(2, 1, alm).avisoUnico(), vistaAlmacen[fv.CLAVE_VISTO]];
mostrados[0][2].alPulsar();
const sinNada = {}; const almNada = { getItem: (k) => sinNada[k] ?? null, setItem: (k, v) => { sinNada[k] = v; } };
const nuevoUsuario = [crearFv(0, 0, almNada).avisoUnico(), sinNada[fv.CLAVE_VISTO], crearFv(1, 0, almNada).avisoUnico()];
const almRoto = { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); } };
const sinAlmacen = crearFv(2, 2, almRoto).avisoUnico();
const almLecturaRota = { getItem: () => { throw new Error('SecurityError'); }, setItem() {} };
const sinLectura = crearFv(2, 2, almLecturaRota).avisoUnico();
const alAbrir = {}; const almAbrir = { getItem: (k) => alAbrir[k] ?? null, setItem: (k, v) => { alAbrir[k] = v; } };
globalThis.document = { querySelector: () => ({ hidden: false, innerHTML: '' }), body: { dataset: { vista: 'favoritos' } } };
crearFv(1, 1, almAbrir).alAbrir();
const trasAbrir = [alAbrir[fv.CLAVE_VISTO], crearFv(1, 1, almAbrir).avisoUnico()];
console.log(JSON.stringify({
  leidas: { paradas: leidas, lineas: lasLineas.map((l) => l.linea), destinos: lasLineas.map((l) => l.destinos?.length ?? null), pintadas, sinEscribir, alFinal: escrituras.length, unaVacia, ninguna },
  refresco, pintarFuera,
  paradas: { trasQuitar, trasDeshacer, dobleDeshacer, sinEspacio, desconocida },
  lineas: { trasQuitarL, trasDeshacerL, sinEspacioL },
  pausa: [corriendo, trasEntrar, trasSalir, trasFoco, trasSoltar],
  aviso: { unaVez, mostrados: mostrados.map((m) => m.slice(0, 2)), vistas, nuevoUsuario, sinAlmacen, sinLectura, trasAbrir },
  casos: [fv.casoVacio(0, 0), fv.casoVacio(0, 2), fv.casoVacio(3, 0), fv.casoVacio(1, 1)],
  notaVacia: fv.htmlNotaVacia('Tus líneas', 'Toca <b>'),
}));
"""


class TestFavoritosJs(unittest.TestCase):
    """#159 (F2): la pestaña Favoritos, sus vacíos, el aviso de una vez y lo que ya no pide ni pinta fuera de ella."""

    _salida = None

    @property
    def s(self):
        if TestFavoritosJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar favoritos.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'f2.mjs'
                guion.write_text(HARNES_F2, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFavoritosJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFavoritosJs._salida

    def test_lo_guardado_en_el_formato_de_v0_70_1_se_ve_en_su_orden_y_no_se_reescribe(self):
        x = self.s['leidas']
        self.assertEqual(x['paradas'], ['dbus:1', 'euskotren:1', 'renfe:1'], 'la rota fuera; el resto, en el mismo orden')
        self.assertEqual(x['lineas'], ['L1', 'L2', 'L3', 'L4'], 'sin las rotas ni la repetida')
        self.assertEqual(x['destinos'], [2, None, 2, 2], 'una línea sin destinos se conserva tal cual')
        self.assertEqual(x['pintadas'][0], ['dbus:1', 'euskotren:1', 'renfe:1'], 'Favoritos las pinta en el orden guardado, no por cercanía')
        self.assertEqual(x['pintadas'][1], 3, 'y pide las salidas de las tres')
        self.assertEqual((x['sinEscribir'], x['alFinal']), (0, 0), 'leer y pintar no escriben: el JSON no cambia hasta editar')

    def test_un_vacio_parcial_dice_que_tocar_y_sin_nada_en_la_otra_lista_no_pinta_nota(self):
        self.assertIn('Tus paradas', self.s['leidas']['unaVacia'])
        self.assertIn('Pulsa la ★ en una parada para tenerla aquí.', self.s['leidas']['unaVacia'])
        self.assertEqual(self.s['leidas']['ninguna'], '', 'con las dos vacías, el estado vacío es de toda la pestaña')
        c = self.s['casos']
        self.assertEqual(c, ['todo', 'paradas', 'lineas', None])
        self.assertIn('&lt;b&gt;', self.s['notaVacia'], 'el texto se escapa')

    def test_las_salidas_de_tus_paradas_solo_se_piden_con_favoritos_abierto(self):
        r = self.s['refresco']
        for vista in ('mapa', 'cerca', 'lineas', 'info'):
            self.assertEqual(r[vista], [], f'en {vista} no se piden las salidas de las paradas guardadas')
        self.assertEqual(self.s['pintarFuera'], [], 'repintar con otra pestaña abierta tampoco pide nada')
        self.assertEqual(sorted(r['favoritos']), ['dbus:1', 'euskotren:1', 'renfe:1'])

    def test_siguiendo_un_viaje_de_favoritos_solo_se_refresca_la_parada_que_sigues(self):
        r = self.s['refresco']
        self.assertEqual(r['siguiendo'], ['euskotren:1'], 'el andén euskotren:2 es de la estación guardada euskotren:1: «ya ha pasado» y los minutos siguen vivos')
        self.assertEqual(r['siguiendoDeCerca'], [], 'un viaje seguido desde Cerca lo refresca Cerca')
        self.assertEqual(r['siguiendoOtra'], [], 'una parada que no es de tus favoritas no se pide')

    def test_la_estrella_de_favoritos_quita_y_deshacer_la_devuelve_a_su_sitio(self):
        quito, tras, guardado, cambios, aviso = self.s['paradas']['trasQuitar']
        self.assertTrue(quito)
        self.assertEqual((tras, guardado), (['a', 'c'], ['a', 'c']), 'se guarda al momento')
        self.assertEqual(cambios, 1, 'Favoritos se repinta')
        self.assertEqual(aviso, ['Parada quitada', 'Deshacer'])
        lista, guardado, cambios = self.s['paradas']['trasDeshacer']
        self.assertEqual((lista, guardado), (['a', 'b', 'c'], ['a', 'b', 'c']), 'vuelve a su posición, no al final')
        self.assertEqual(cambios, 2)
        self.assertEqual(self.s['paradas']['dobleDeshacer'], ['a', 'b', 'c'], 'pulsar dos veces no la duplica')
        self.assertFalse(self.s['paradas']['desconocida'])

    def test_si_el_movil_no_guarda_la_parada_sigue_y_se_avisa(self):
        quito, lista, avisos = self.s['paradas']['sinEspacio']
        self.assertEqual((quito, lista), (False, ['a', 'b']))
        self.assertEqual(avisos, ['No se pudo guardar la parada en este dispositivo'], 'y sin «Deshacer» de algo que no ocurrió')

    def test_la_estrella_de_una_linea_en_favoritos_quita_y_deshacer_la_devuelve_al_mapa(self):
        quito, lista, guardado, mapa, favoritos, toast = self.s['lineas']['trasQuitarL']
        self.assertTrue(quito)
        self.assertEqual((lista, guardado), (['L0', 'L2', 'L3'], ['L0', 'L2', 'L3']))
        self.assertEqual((mapa, favoritos), (1, 1), 'el mapa y Favoritos se repintan')
        self.assertEqual(toast, ['Línea quitada', 'Deshacer', True])
        lista, guardado, mapa, favoritos = self.s['lineas']['trasDeshacerL']
        self.assertEqual((lista, guardado), (['L0', 'L1', 'L2', 'L3'], ['L0', 'L1', 'L2', 'L3']), 'en su posición, con su objeto')
        self.assertEqual((mapa, favoritos), (2, 2), 'la línea vuelve al mapa')
        quito, lista, aviso = self.s['lineas']['sinEspacioL']
        self.assertEqual((quito, lista, aviso), (False, ['L0', 'L1'], 'No se pudo guardar la línea en este dispositivo'))

    def test_el_aviso_con_accion_se_pausa_con_el_puntero_o_el_foco(self):
        corriendo, entrar, salir, foco, soltar = self.s['pausa']
        self.assertEqual((corriendo, entrar, salir, foco, soltar), (1, 0, 1, 0, 1), 'WCAG 2.2.1: no se cierra mientras lo estás usando; al soltarlo vuelve a contar')

    def test_el_aviso_de_una_vez_solo_sale_a_quien_ya_tenia_guardados_y_una_sola_vez(self):
        a = self.s['aviso']
        self.assertEqual(a['unaVez'], [True, False, 'si'])
        self.assertEqual(a['mostrados'], [['Tus paradas y líneas guardadas están ahora en Favoritos', 'Ver']])
        self.assertEqual(a['vistas'], ['favoritos'], '«Ver» abre Favoritos')
        self.assertEqual(a['nuevoUsuario'], [False, 'si', False], 'sin nada guardado no hay aviso, y más tarde tampoco: lo que guarde ya nace en Favoritos')
        self.assertFalse(a['sinAlmacen'], 'si no puede anotar que lo viste, no se repite en cada arranque')
        self.assertFalse(a['sinLectura'])
        self.assertEqual(a['trasAbrir'], ['si', False], 'abrir Favoritos por tu cuenta también lo da por visto')

    def test_la_pagina_tiene_cinco_pestanas_y_la_vista_de_favoritos(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        barra = html.split('<nav class="barra-pestanas"')[1].split('</nav>')[0]
        self.assertEqual(re.findall(r'data-vista="(\w+)"', barra), ['mapa', 'lineas', 'cerca', 'favoritos', 'info'])
        self.assertIn('<span>Favoritos</span>', barra)
        self.assertIn('est-contorno', barra, 'estrella de contorno si está inactiva')
        self.assertIn('est-llena', barra, 'y maciza si es la activa')
        for ident in ('vista-favoritos', 'fav-vacio', 'fav-paradas', 'fav-lineas', 'cerca-ver-fav'):
            self.assertIn(f'id="{ident}"', html)
        self.assertNotIn('cerca-tus', html)
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('.pestana-app[aria-current="page"] .est-llena { display: inline; }', css)
        self.assertRegex(css, r'\.pestana-app \.est-llena, \.pestana-app\[aria-current="page"\] \.est-contorno \{ display: none; \}')

    def test_lineas_ya_no_pinta_las_favoritas_y_hoja_y_cerca_conocen_favoritos(self):
        # Que «Tus líneas ›» abra Favoritos, que «Viendo en el mapa» sea solo la no favorita y que Cerca ofrezca «Ver tus favoritos» sin
        # ubicación lo cubren TestFavoritosRevision y el humo; aquí, lo que no se puede ejecutar sin navegador: dónde viven las vistas
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('vl-tus', html + frontend_js(), 'Tus líneas se movió, no se duplica')
        self.assertIn('id="vl-viendo"', frontend_js() + html)
        vistas = re.findall(r'<section[^>]*id="(vista-\w+)"', html)
        self.assertIn('vista-favoritos', vistas)
        self.assertNotIn('cerca-tus', html, 'Cerca ya no trae «Tus paradas» arriba')

    def test_textos_nuevos_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('Favoritos', 'Pulsa la ★ en una parada para tenerla aquí.', 'Pulsa la ★ en la ficha de una línea para tenerla aquí.', 'Viendo en el mapa',
                      'Ver tus favoritos', 'Tus paradas y líneas guardadas están ahora en Favoritos', 'Ver', 'Deshacer', 'Parada quitada', 'Línea quitada',
                      'No caben {n} más. Máximo {max} líneas.'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera e inglés')


# F2 (#159, revisión del PR #174): el foco al vaciar una lista, lo que se repinta y se pide al quitar o deshacer, el aviso que espera
# al de importar, el singular y el plural de «no caben», el chip «Tus líneas ›», «Viendo en el mapa» y que Cerca refresque sin repetir filas
HARNES_F2_REVISION = r"""
const fs = await import('fs'), vm = await import('vm');
const raiz = process.argv[2];
const poner = (lengua) => {
  const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? lengua : null) }, navigator: { languages: [lengua] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
  vm.createContext(ctx);
  vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(raiz + '/' + f, 'utf8')).join('') + '\nthis.__tn = tn;', ctx);
  globalThis.t = (k, p) => ctx.t(k, p);
  globalThis.tn = (n, a, b, p) => ctx.__tn(n, a, b, p);
};
poner('es');
const tp = await import(raiz + '/tusparadas.js');
const fa = await import(raiz + '/favoritas.js');
const fv = await import(raiz + '/favoritos.js');
const ce = await import(raiz + '/cerca.js');
const lm = await import(raiz + '/lineasmapa.js');
const par = (id) => ({ id, nombre: 'Parada ' + id, grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98 });
const linea = (i) => ({ clave: `dbus|L${i}`, operador: 'dbus', linea: `L${i}`, grupo: 'dbus', color: '#123456', destinos: ['A', 'B'] });
const mem = (inicial) => { const m = { ...inicial }; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; }, m }; };
const esperar = () => new Promise((r) => setImmediate(r));
let intervalos = [];
globalThis.setInterval = (f) => { intervalos.push(f); return intervalos.length; };
globalThis.setTimeout = () => 1;
globalThis.clearTimeout = () => {};

// 1) El foco tras quitar con la ★: a la fila que ocupa su sitio; si la lista se vació, a un título que sí acepta el foco (nunca al body)
let enfocados = [], estrellas = [], titulos = {};
const nodo = (nombre) => ({ focus() { enfocados.push(nombre); } });
globalThis.document = { querySelectorAll: (q) => (q.startsWith('#fav') ? estrellas : []), querySelector: (s) => titulos[s] || null, body: { dataset: { vista: 'favoritos' } } };
const montarTus = (guardadas) => {
  const almacen = mem({ [tp.CLAVE_PARADAS]: JSON.stringify(guardadas) });
  const tus = tp.crearTusParadas({ estado: { yo: null, seguido: null }, paradas: { salidasDe: async () => ({ lineas: [] }), abrirParadaDe() {} }, avisoBreve() {},
    etiquetaSalida: () => '', refrescoMs: 1, almacen, abrirVista() {}, avisar() {}, alCambiar() {}, hayLineas: () => true });
  return tus;
};
const trasQuitar = (guardadas, quitada, tras, tit) => { enfocados = []; estrellas = tras.map((n) => nodo(n)); titulos = tit; montarTus(guardadas).quitarConDeshacer(quitada); return enfocados.slice(); };
const focoParadas = {
  medio: trasQuitar([par('a'), par('b'), par('c')], par('b'), ['a', 'c'], {}),
  ultima: trasQuitar([par('a'), par('b'), par('c')], par('c'), ['a', 'b'], {}),
  unica: trasQuitar([par('a')], par('a'), [], { '#fav-paradas h2[tabindex]': nodo('titulo-de-paradas') }),
  todoVacio: trasQuitar([par('a')], par('a'), [], { '#fav-vacio h2[tabindex]': nodo('titulo-del-vacio') }),
};
const toast = (() => { const n = { hijos: [], clases: new Set(), _t: '', hidden: true, listeners: {}, get textContent() { return this._t; }, set textContent(v) { this._t = v; this.hijos = []; },
  append(...x) { this.hijos.push(...x); }, addEventListener(e, fn) { this.listeners[e] = fn; }, classList: { toggle: (c, v) => (v ? n.clases.add(c) : n.clases.delete(c)) } }; return n; })();
const hijo = () => ({ listeners: {}, addEventListener(e, fn) { this.listeners[e] = fn; }, set textContent(v) { this._t = v; }, get textContent() { return this._t; } });
const cajas = {};
const caja = (sel) => (cajas[sel] ||= { innerHTML: '', hidden: false, querySelectorAll: () => [], querySelector: () => null, addEventListener() {}, contains: () => false });
const montarLineas = (lineas, extra = {}) => {
  const almacen = mem({});
  globalThis.localStorage = almacen;
  const vl = { favoritas: lineas.slice() };
  const estado = { enMapa: new Set(), fav: [], avisos: [], modos: {}, vistas: [], viajesCerca: new Set(), yo: null, ...extra.estado };
  const log = { favoritos: [], vistas: [] };
  const lmx = { lineasEnMapa: () => lm.unirLineas(vl.favoritas, []), lineasMostradas: () => extra.mostradas || [], lineaFoco: () => null, favEnMapa: () => [], modoDe: () => 'cerca',
    esFavorita: (l) => vl.favoritas.some((x) => x.clave === l.clave), esVista: (l) => !vl.favoritas.some((x) => x.clave === l.clave) && estado.vistas.some((x) => x.clave === l.clave), cambiaronLineasMapa() {}, quitarVista() {}, pintarMias() {} };
  const fav = fa.crearFavoritas({ estado, L: {}, mapa: {}, vl, lm: lmx, fuera: { repintarFavoritos: (o) => log.favoritos.push(o), pintar() {}, pintarTrenes() {}, abrirVista: (v) => log.vistas.push(v), abrirLinea() {}, abrirParadaDe() {}, hayParadas: () => true } });
  return { fav, vl, log, estado, almacen };
};
const docLineas = (sobre = {}) => {
  globalThis.document = { querySelectorAll: (q) => (q.startsWith('#fav') ? estrellas : []), querySelector: (s) => (s === '#toast' ? toast : s in sobre ? sobre[s] : s.includes('h2[') ? titulos[s] || null : caja(s)), createElement: () => hijo(), body: { dataset: { vista: 'favoritos' } } };
};
const focoLineas = {};
for (const [nombre, tras, tit, quitar] of [['medio', ['L0', 'L2'], {}, [0, 1, 2]], ['ultima', ['L0', 'L1'], {}, [0, 1, 2]], ['unica', [], { '#fav-lineas h2[tabindex]': nodo('titulo-de-lineas') }, [0]],
  ['todoVacio', [], { '#fav-vacio h2[tabindex]': nodo('titulo-del-vacio') }, [0]]]) {
  const n = quitar.length, i = nombre === 'ultima' ? 2 : nombre === 'medio' ? 1 : 0;
  const m = montarLineas(quitar.map(linea));
  enfocados = []; estrellas = tras.map((x) => nodo(x)); titulos = tit; docLineas();
  m.fav.quitarFavoritaConDeshacer(linea(i));
  focoLineas[nombre] = enfocados.slice();
}
// El título que recibe el foco lo es de verdad: un h2 con tabindex (una sección o un h2 sin él no lo aceptan)
const titulosConFoco = [fv.htmlNotaVacia('Tus líneas', 'x'), fv.htmlVacioTodo()].map((h) => /<h2[^>]*tabindex="-1"/.test(h));

// 2) Quitar y deshacer no repintan la otra lista ni vuelven a pedir las salidas de las demás paradas
const pedidas = [], pintados = { lineas: 0, paradas: [] };
const ulDe = (s) => { const m = s.match(/^#tus-salidas-(\d+)$/); return m ? { innerHTML: '', contains: () => false, closest: () => ({ dataset: { id: tusR.lista()[+m[1]]?.id } }) } : caja(s); };
globalThis.document = { querySelectorAll: () => [], querySelector: ulDe, body: { dataset: { vista: 'favoritos' } } };
const almP = mem({ [tp.CLAVE_PARADAS]: JSON.stringify([par('a'), par('b'), par('c')]) });
let fvx = null;
const tusR = tp.crearTusParadas({ estado: { yo: null, seguido: null }, paradas: { salidasDe: async (p) => { pedidas.push(p.id); return { lineas: [] }; }, abrirParadaDe() {} }, avisoBreve() {},
  etiquetaSalida: () => '', refrescoMs: 1, almacen: almP, abrirVista() {}, avisar: (txt, acc) => { tusR.deshacer = acc.alPulsar; }, alCambiar: (o) => fvx.pintar(o), hayLineas: () => true });
const tusEspia = { lista: () => tusR.lista(), pintar: (pedir) => { pintados.paradas.push(pedir); tusR.pintar(pedir); } };
fvx = fv.crearFavoritos({ vl: { favoritas: [linea(1)] }, tus: tusEspia, favoritas: { pintarTusLineas() { pintados.lineas++; }, mostrarToast() {} }, almacen: mem({}), abrirVista() {} });
fvx.alAbrir(); await esperar();
const alAbrir = { pedidas: pedidas.slice(), lineas: pintados.lineas, paradas: pintados.paradas.slice() };
pedidas.length = 0; pintados.lineas = 0; pintados.paradas = [];
tusR.quitarConDeshacer(par('b')); await esperar();
const trasQuitarP = { pedidas: pedidas.slice(), lineas: pintados.lineas, paradas: pintados.paradas.slice(), quedan: tusR.lista().map((p) => p.id) };
tusR.deshacer(); await esperar();
const trasDeshacerP = { pedidas: pedidas.slice(), lineas: pintados.lineas, quedan: tusR.lista().map((p) => p.id) };
pintados.lineas = 0; pintados.paradas = [];
fvx.pintar({ solo: 'lineas', pedir: false });
const soloLineas = { lineas: pintados.lineas, paradas: pintados.paradas.length };
const ml = montarLineas([linea(1), linea(2)]); docLineas();
ml.fav.quitarFavoritaConDeshacer(linea(1));
const lineaAvisa = ml.log.favoritos.slice();

// 3) El aviso de importar no se come el aviso único: este espera (sin marcarse) y sale en el siguiente arranque
const almV = mem({}); const mostrados = [];
globalThis.document = { querySelector: () => ({ hidden: false, innerHTML: '' }), body: { dataset: { vista: 'mapa' } } };
const crearFv = () => fv.crearFavoritos({ vl: { favoritas: [linea(1)] }, tus: { lista: () => [par('a')], pintar() {} }, favoritas: { mostrarToast: (x) => mostrados.push(x), pintarTusLineas() {} }, almacen: almV, abrirVista() {} });
const aplazado = [crearFv().avisoUnico(true), mostrados.length, almV.getItem(fv.CLAVE_VISTO)];
const luego = [crearFv().avisoUnico(), mostrados.length, almV.getItem(fv.CLAVE_VISTO)];

// 4) «No cabe 1 más» / «No caben {n} más» al importar un enlace, en las tres lenguas
const avisoImportar = async (lengua, n) => {
  poner(lengua);
  const llenas = Array.from({ length: 12 - n }, (_, i) => linea(i)), pedidasUrl = Array.from({ length: 2 * n }, (_, i) => `dbus:N${i}`);
  const m = montarLineas(llenas, { mostradas: [] });
  globalThis.location = new URL('http://x/?favoritas=' + pedidasUrl.join(','));
  globalThis.history = { state: null, replaceState() {} };
  globalThis.fetch = async () => ({ ok: false });
  globalThis.document = { querySelectorAll: () => [], querySelector: (s) => (s === '#toast' ? toast : caja(s)), createElement: () => hijo(), body: { dataset: { vista: 'mapa' } } };
  await m.fav.importarFavoritas();
  return toast.hijos[0].textContent;
};
const sobran = {};
for (const lengua of ['es', 'eu', 'en']) sobran[lengua] = [await avisoImportar(lengua, 1), await avisoImportar(lengua, 2)];
poner('es');

// 5) El chip «Tus líneas ›» abre Favoritos con el título de las líneas arriba y con el foco; «Viendo en el mapa» solo la línea que no es favorita
let log5 = [];
const chip = { hidden: true, innerHTML: '', cuerpo: { onclick: null }, quitar: { addEventListener(e, f) { this.alPulsar = f; } }, querySelector(s) { return s === '.chip-cuerpo' ? this.cuerpo : s === '.chip-quitar' ? this.quitar : null; } };
const tituloLineas = { scrollIntoView: (o) => log5.push(['scroll', o.block]), focus: (o) => log5.push(['foco', !!o?.preventScroll]) };
const sobre5 = { '#chip-lineas': chip, '#fav-lineas h2': tituloLineas, '#favoritas-mapa': { hidden: false } };
const mc = montarLineas([linea(1)], { mostradas: [linea(1)] });
globalThis.document = { querySelectorAll: () => [], querySelector: (s) => (s in sobre5 ? sobre5[s] : s === '#toast' ? toast : caja(s)), createElement: () => hijo(), body: { dataset: { vista: 'mapa' } } };
mc.fav.pintarFavoritas();
chip.cuerpo.onclick();
const chipAbre = { vistas: mc.log.vistas.slice(), orden: log5, visible: !chip.hidden };
const vista5 = montarLineas([linea(1)], { estado: { vistas: [linea(1), linea(2)] } });
document.body.dataset.vista = 'lineas';
const cajaViendo = caja('#vl-viendo');
vista5.fav.pintarViendo();
const viendo = cajaViendo.innerHTML;
document.body.dataset.vista = 'favoritos';
vista5.fav.pintarTusLineas();
const tusLineasHtml = caja('#fav-lineas').innerHTML;

// 6) Cerca refresca sus salidas con ella abierta sin añadir filas ni repetir viajes, y ofrece «Ver tus favoritos» solo sin ubicación
const verFav = { hidden: true, addEventListener() {} };
const ul = { innerHTML: '', contains: () => false, closest: () => ({ classList: { add() {}, remove() {} } }), querySelectorAll() { return []; } };
globalThis.document = { querySelector: (s) => (s === '#cerca-ver-fav' ? verFav : s === '#cerca-salidas-0' ? ul : caja(s)), body: { dataset: { vista: 'cerca' } } };
const estadoC = { yo: null, cerca: { paradas: [{ id: 'euskotren:1', ids: ['euskotren:1', 'euskotren:2'] }] }, cercaTimer: null };
let hayFav = true; const salidasPedidas = [];
const dos = { grupo: 'euskotren', linea: 'E1', destino: 'Hendaia', pasos: [{ minutos: 9, tiempo_real: true, viaje: 'v1' }] };
const cerca = ce.crearCerca({ estado: estadoC, tus: {}, L: {}, mapa: {}, paradas: { salidasDe: async (p) => { salidasPedidas.push(p.id); return { lineas: [{ ...dos, parada: 'euskotren:1' }, { ...dos, linea: 'E7', parada: 'euskotren:2', pasos: [{ minutos: 12, tiempo_real: false, viaje: 'v7' }] }] }; }, abrirParadaDe() {} },
  verGrupo: () => true, avisoBreve() {}, cargarFavoritas() {}, pintarLista() {}, visible: () => true, etiquetaSalida: () => '', refrescoMs: 1, alSalidas() {}, abrirVista() {}, hayFavoritos: () => hayFav });
const tickC = intervalos.at(-1);
const filasCerca = [];
for (let i = 0; i < 3; i++) { tickC(); await esperar(); filasCerca.push([(ul.innerHTML.match(/<li class="salida"/g) || []).length, (ul.innerHTML.match(/data-viaje="v1"/g) || []).length]); }
const sinUbicacion = (yo, hay) => { estadoC.yo = yo; hayFav = hay; cerca.pintarVerFavoritos(); return !verFav.hidden; };
const verFavoritos = [sinUbicacion(null, true), sinUbicacion({ lat: 43.3, lon: -1.98 }, true), sinUbicacion(null, false)];
estadoC.cercaTimer = 5; salidasPedidas.length = 0; tickC(); await esperar();
const conOtroTemporizador = salidasPedidas.length;
console.log(JSON.stringify({ focoParadas, focoLineas, titulosConFoco, alAbrir, trasQuitarP, trasDeshacerP, soloLineas, lineaAvisa, aplazado, luego, sobran, chipAbre, viendo, tusLineasHtml, filasCerca, verFavoritos, conOtroTemporizador, vacioTotal: fv.htmlVacioTodo() }));
"""


class TestFavoritosRevision(unittest.TestCase):
    """#159 (F2), revisión del PR #174: comportamientos, no fragmentos del código."""

    _salida = None

    @property
    def s(self):
        if TestFavoritosRevision._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar favoritos.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'f2r.mjs'
                guion.write_text(HARNES_F2_REVISION, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFavoritosRevision._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFavoritosRevision._salida

    def test_al_quitar_con_la_estrella_el_foco_va_a_la_fila_que_ocupa_su_sitio_o_a_un_titulo(self):
        p, l = self.s['focoParadas'], self.s['focoLineas']
        self.assertEqual(p['medio'], ['c'], 'la fila que ocupa su lugar')
        self.assertEqual(p['ultima'], ['b'], 'la anterior')
        self.assertEqual(p['unica'], ['titulo-de-paradas'], 'la única parada: al título que queda, no al body')
        self.assertEqual(p['todoVacio'], ['titulo-del-vacio'], 'al vaciar todo: al título del vacío')
        self.assertEqual((l['medio'], l['ultima']), (['L2'], ['L1']))
        self.assertEqual(l['unica'], ['titulo-de-lineas'])
        self.assertEqual(l['todoVacio'], ['titulo-del-vacio'])
        self.assertEqual(self.s['titulosConFoco'], [True, True], 'esos títulos aceptan el foco (tabindex -1): una sección no lo acepta')

    def test_quitar_o_deshacer_no_repinta_la_otra_lista_ni_pide_las_salidas_de_las_demas(self):
        a = self.s['alAbrir']
        self.assertEqual((sorted(a['pedidas']), a['lineas']), (['a', 'b', 'c'], 1), 'al abrir Favoritos se pide todo y se pinta todo')
        q = self.s['trasQuitarP']
        self.assertEqual((q['pedidas'], q['lineas'], q['quedan']), ([], 0, ['a', 'c']), 'quitar una parada no pide salidas ni repinta las líneas')
        self.assertEqual(q['paradas'], [False], 'repinta solo con lo que ya tiene')
        d = self.s['trasDeshacerP']
        self.assertEqual((d['pedidas'], d['lineas'], d['quedan']), ([], 0, ['a', 'b', 'c']), 'deshacer devuelve la parada con las salidas que ya tenía')
        self.assertEqual(self.s['soloLineas'], {'lineas': 1, 'paradas': 0}, 'quitar una línea no repinta las paradas')
        self.assertEqual(self.s['lineaAvisa'], [{'solo': 'lineas', 'pedir': False}])

    def test_el_aviso_de_importar_no_deja_el_aviso_unico_marcado_como_visto(self):
        self.assertEqual(self.s['aplazado'], [False, 0, None], 'con un enlace de importación en curso, ni se enseña ni se marca')
        self.assertEqual(self.s['luego'], [True, 1, 'si'], 'y sale en el siguiente arranque')

    def test_no_caben_dice_uno_o_varios_en_las_tres_lenguas(self):
        s = self.s['sobran']
        for lengua, (uno, varios) in {'es': ('No cabe 1 más. Máximo 12 líneas.', 'No caben 2 más. Máximo 12 líneas.'),
                                      'en': ('1 more does not fit. The limit is 12 lines.', '2 more do not fit. The limit is 12 lines.'),
                                      'eu': ('Ez da 1 gehiago sartzen. Gehienez 12 linea.', 'Ez dira 2 gehiago sartzen. Gehienez 12 linea.')}.items():
            self.assertTrue(s[lengua][0].endswith(uno), f'{lengua} n=1: {s[lengua][0]}')
            self.assertTrue(s[lengua][1].endswith(varios), f'{lengua} n=2: {s[lengua][1]}')

    def test_el_chip_tus_lineas_abre_favoritos_con_el_titulo_de_las_lineas_arriba_y_con_el_foco(self):
        c = self.s['chipAbre']
        self.assertTrue(c['visible'])
        self.assertEqual(c['vistas'], ['favoritos'])
        self.assertEqual(c['orden'], [['scroll', 'start'], ['foco', True]], 'arriba y con el foco (sin que el foco lo vuelva a mover)')

    def test_viendo_en_el_mapa_solo_enseña_la_linea_no_favorita_y_su_x_no_es_ambar(self):
        v, tus = self.s['viendo'], self.s['tusLineasHtml']
        self.assertIn('L2', v)
        self.assertNotIn('>L1<', v, 'la favorita ya está en Favoritos')
        self.assertIn('tl-quitar tl-vista', v)
        self.assertIn('>×<', v)
        self.assertIn('class="tl-quitar"', tus, 'la ★ de una favorita sigue siendo la del ámbar')
        self.assertIn('>★<', tus)
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.tl-quitar\.tl-vista \{ color: var\(--tinta\); \}')
        self.assertRegex(css, r'\.tl-quitar \{ color: #c99a00; \}')

    def test_cerca_refresca_sin_anadir_filas_ni_repetir_viajes_y_ofrece_favoritos_sin_ubicacion(self):
        self.assertEqual(self.s['filasCerca'], [[2, 1]] * 3, 'dos filas (una por andén) y el viaje v1 una sola vez, tras cada refresco')
        self.assertEqual(self.s['verFavoritos'], [True, False, False], '«Ver tus favoritos»: solo sin ubicación y con algo guardado')
        self.assertEqual(self.s['conOtroTemporizador'], 0, 'con el temporizador de ⌖ no hay un segundo refresco')

    def test_el_vacio_total_lleva_titulo_frase_y_dos_botones(self):
        vacio = self.s['vacioTotal']
        i18n = texto_i18n()
        self.assertEqual(re.findall(r'<button class="([\w-]+)" data-ir="(\w+)">([^<]+)</button>', vacio),
                         [('boton-verde', 'cerca', 'Ver paradas cerca'), ('boton-borde', 'lineas', 'Ver líneas')], 'el primario abre Cerca; el secundario, Líneas')
        self.assertIn('<h2 tabindex="-1">Aquí estarán tus paradas y tus líneas</h2>', vacio)
        self.assertIn('Se guardan solo en este dispositivo.', vacio)
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('.fav-vacio-botones button { min-height: 48px; }', css, 'botones de 44 px o más')
        for clave in ('Aquí estarán tus paradas y tus líneas', 'Pulsa la ★ de una parada o de una línea para tenerlas siempre a mano. Se guardan solo en este dispositivo.',
                      'Ver paradas cerca', 'Ver líneas', 'No cabe 1 más. Máximo {max} líneas.'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, f'«{clave}» en euskera e inglés')

    def test_las_etiquetas_de_las_pestanas_crecen_con_la_letra_hasta_donde_caben(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('font-size: max(min(.74rem, 3.3vw), .62rem);', css, 'no más anchas que su quinto de pantalla, pero con un suelo que crece con la letra del sistema')

    def test_los_iconos_de_tamano_fijo_no_encogen_dentro_de_un_contenedor_flex(self):
        # a 900 px la barra pasa a fila y «Favoritos» (con min-width: 0) encogía su icono a 0 px: sin flex: none un svg flex cede ancho al texto
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        for selector in ('.pestana-app svg', '.boton-circulo svg', '.control svg', '.estrella svg', '.icono-parada svg', '.vl-estrella svg',
                         '.bici-chip .seg svg', '.bici-punto svg', '.bici-mini .seg svg', '#btn-ubicacion svg', '.fav-vacio-estrella'):
            regla = re.search(r'(?m)^' + re.escape(selector) + r' \{([^}]*)\}', css)
            self.assertIsNotNone(regla, selector)
            self.assertRegex(regla.group(1), r'flex:\s*none', f'«{selector}» no debe encogerse en un contenedor flex')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_iconos_pestanas(pag, a.lengua, a.capturas)', humo, 'el humo mide el icono de cada pestaña a 360, 390, 900 y 1280 px')

    def test_la_barra_de_pestanas_de_escritorio_no_tapa_la_cabecera_y_el_humo_lo_mide(self):
        # Q30 (#184): centrada con 548 px fijos tapaba «ES ▾» entre 900 y 1019 px; ahora ocupa el hueco entre la marca y los controles
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('@media (min-width: 900px) {\n  .app { --hueco-izq', css, 'la cabecera de escritorio define los huecos de la barra')
        regla = re.search(r'(?m)^  \.barra-pestanas \{([^}]*)\}', css[css.index('@media (min-width: 900px) {\n  .app { --hueco-izq'):])
        self.assertIsNotNone(regla, 'la barra de escritorio sigue la regla con huecos laterales')
        self.assertNotIn('translateX(-50%)', regla.group(1), 'sin centrarla en la pantalla: se centra en el hueco libre')
        self.assertIn('var(--hueco-der)', regla.group(1), 'deja libre el sitio de los controles de la derecha')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_cabecera_ancha(pag, a.lengua, a.capturas)', humo, 'el humo comprueba la cabecera ancha en las tres lenguas')
        self.assertIn('document.elementFromPoint', humo, 'un control tapado se detecta por el elemento que recibe el toque, no solo por rectángulos')
        self.assertIn('min(t[\'izq\'], t[\'der\']) < 8', humo, 'cada pestaña deja 8 px de aire a su contenido')



HARNES_Q30_BARRA = r"""
const { ajustarBarra } = await import(process.argv[2] + '/barra.js');
const el = (rect = {}) => { const atr = {}, cls = new Set(); return { atr, cls, style: { setProperty: (k, v) => { atr[k] = v; }, removeProperty: (k) => { delete atr[k]; } },
  classList: { remove: (c) => cls.delete(c), toggle: (c, on) => { if (on) cls.add(c); else cls.delete(c); }, contains: (c) => cls.has(c) },
  getBoundingClientRect: () => rect, getAttribute: (k) => atr[k] ?? null, setAttribute: (k, v) => { atr[k] = v; }, removeAttribute: (k) => { delete atr[k]; } }; };
function montar(textos, scrollWidth) {
  const barra = el(); barra.scrollWidth = scrollWidth;
  const pest = textos.map((t, i) => { const b = el(); b.span = { textContent: t }; b.querySelector = () => b.span; if (i === 0) b.atr['aria-current'] = 'page'; return b; });
  barra.querySelectorAll = () => pest;
  const marca = el({ right: 150 }), idioma = el(); idioma.getBoundingClientRect = () => ({ left: globalThis.anchoVentana - 200 });
  const doc = { querySelector: (s) => ({ '.barra-pestanas': barra, '.marca': marca, '#btn-idioma': idioma })[s] };
  return { barra, pest, doc };
}
const win = (ancho) => ({ get innerWidth() { globalThis.anchoVentana = ancho; return ancho; }, matchMedia: () => ({ matches: ancho >= 900 }) });
const salida = {};
let m = montar(['Mapa', 'Líneas'], 548);                      // hueco = 1280 - 166 - (1280 - 700 + 16)
ajustarBarra(m.doc, win(1280));
salida.ancha = { compacta: m.barra.cls.has('compacta'), titulos: m.pest.map((b) => b.atr.title ?? null), izq: m.barra.atr['--hueco-izq'], der: m.barra.atr['--hueco-der'] };
m = montar(['Mapa', 'Líneas'], 548);
ajustarBarra(m.doc, win(900));                                  // 900 - 166 - 216 = 518 < 548
salida.estrecha = { compacta: m.barra.cls.has('compacta'), titulos: m.pest.map((b) => b.atr.title ?? null) };
m.pest[1].span.textContent = 'Lines';                           // cambio de idioma
ajustarBarra(m.doc, win(900));
salida.idioma = m.pest.map((b) => b.atr.title ?? null);
ajustarBarra(m.doc, win(390));                                  // móvil: no se toca
salida.movil = { compacta: m.barra.cls.has('compacta'), titulos: m.pest.map((b) => b.atr.title ?? null), izq: m.barra.atr['--hueco-izq'] ?? null };
console.log(JSON.stringify(salida));
"""


class TestBarraEscritorioQ30(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestBarraEscritorioQ30._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar barra.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'q30barra.mjs'
                guion.write_text(HARNES_Q30_BARRA, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestBarraEscritorioQ30._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestBarraEscritorioQ30._salida

    def test_con_sitio_la_barra_lleva_todas_las_etiquetas_y_sin_sitio_pasa_a_iconos_con_title(self):
        self.assertEqual(self.s['ancha'], {'compacta': False, 'titulos': [None, None], 'izq': '166px', 'der': '216px'}, 'los huecos se miden: marca y botón de idioma')
        self.assertEqual(self.s['estrecha'], {'compacta': True, 'titulos': [None, 'Líneas']}, 'solo las pestañas no activas llevan title, con su texto')

    def test_el_title_sigue_al_idioma_y_en_el_movil_no_se_toca_nada(self):
        self.assertEqual(self.s['idioma'], [None, 'Lines'])
        self.assertEqual(self.s['movil'], {'compacta': False, 'titulos': [None, None], 'izq': None})

    def test_el_humo_mide_1100_y_la_letra_grande_y_el_recorte_solo_se_admite_en_las_no_activas_del_modo_iconos(self):
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('for ancho in (900, 960, 1024, 1100, 1280):', humo)
        self.assertIn('for letra in (100, 130, 150):', humo)
        exencion = re.search(r"cortada: !\((.*?clipPath !== 'none')\)", humo)
        self.assertIsNotNone(exencion, 'el recorte de una etiqueta solo exime con condiciones')
        for condicion in ("aria-current') !== 'page'", "closest('.barra-pestanas.compacta')", 'innerWidth >= 900'):
            self.assertIn(condicion, exencion.group(1), 'una etiqueta recortada con la barra completa (p. ej. a 1280 px) o en la pestaña activa debe fallar')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertNotIn('max-width: 1099px', css, 'el paso a «solo iconos» lo decide lo que cabe (barra.js), no un ancho fijo')


# F2 (#159, nota de #163): las tandas de /api/plan/favoritas van cada una por su lado; si una falla, sus líneas conservan lo último y las demás se actualizan
HARNES_F2_TANDAS = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const f = await import(process.argv[2] + '/favoritas.js');
const nodo = () => ({ hidden: true, innerHTML: '', textContent: '', classList: { toggle() {} }, append() {}, addEventListener() {}, querySelector: () => nodo(), querySelectorAll: () => [] });
const nodos = { '#toast': nodo(), '#chip-lineas': nodo(), '#favoritas-mapa': nodo(), '#fav-lineas': nodo() };
globalThis.document = { querySelector: (s) => nodos[s] || null, createElement: () => nodo(), querySelectorAll: () => [], body: { dataset: { vista: 'mapa' } } };
let fallar = new Set();
globalThis.fetch = async (url) => {
  const ls = new URL(url, 'http://x').searchParams.getAll('l');
  if (ls.some((x) => fallar.has(x))) return { ok: false, status: 503, json: async () => ({}) };
  return { ok: true, status: 200, json: async () => ({ favoritas: ls.map((x) => { const [operador, linea] = x.split(':'); return { operador, linea, version: globalThis.version, sentidos: [] }; }) }) };
};
const linea = (i) => ({ clave: `dbus|L${i}`, operador: 'dbus', linea: `L${i}`, grupo: 'dbus' });
const vl = { favoritas: Array.from({ length: 14 }, (_, i) => linea(i)) };
const estado = { enMapa: new Set(), fav: [], viajesCerca: new Set(), yo: null, vistas: [] };
const lm = { lineasEnMapa: () => vl.favoritas, lineasMostradas: () => [], lineaFoco: () => null, favEnMapa: () => [], modoDe: () => 'cerca', esVista: () => false,
  esFavorita: () => false, cambiaronLineasMapa() {}, quitarVista() {}, pintarMias() {} };
const fav = f.crearFavoritas({ estado, L: {}, mapa: {}, vl, lm, fuera: { pintar() {}, pintarTrenes() {} } });
globalThis.version = 1;
await fav.cargarFavoritas();
const primera = [estado.fav.length, [...new Set(estado.fav.map((x) => x.version))]];
globalThis.version = 2; fallar = new Set(['dbus:L12']);                   // la 2.ª tanda (L12 y L13) falla
await fav.cargarFavoritas();
const trasFallo = estado.fav.map((x) => `${x.linea}:${x.version}`);
fallar = new Set(['dbus:L0', 'dbus:L12']);                                // fallan las dos: se queda lo último
globalThis.version = 3;
await fav.cargarFavoritas();
console.log(JSON.stringify({ primera, trasFallo, iguales: JSON.stringify(estado.fav.map((x) => `${x.linea}:${x.version}`)) === JSON.stringify(trasFallo) }));
"""


class TestFavoritasTandasParciales(unittest.TestCase):
    _salida = None

    @property
    def s(self):
        if TestFavoritasTandasParciales._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar favoritas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'f2tandas.mjs'
                guion.write_text(HARNES_F2_TANDAS, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFavoritasTandasParciales._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFavoritasTandasParciales._salida

    def test_si_falla_una_tanda_las_demas_se_actualizan_y_la_que_fallo_conserva_lo_ultimo(self):
        self.assertEqual(self.s['primera'], [14, [1]])
        t = self.s['trasFallo']
        self.assertEqual(len(t), 14, 'ninguna línea desaparece')
        self.assertEqual(t[:12], [f'L{i}:2' for i in range(12)], 'la 1.ª tanda sí se actualiza')
        self.assertEqual(t[12:], ['L12:1', 'L13:1'], 'la que falló, con lo de antes (no «Cargando…»)')
        self.assertTrue(self.s['iguales'], 'si fallan todas, se queda lo último')


HARNES_TOQUES = r"""
globalThis.t = (s) => s;
globalThis.window = { matchMedia: () => ({ matches: true }) };      // móvil: la ficha es la hoja de abajo
const el = () => ({ hidden: true, innerHTML: '', offsetHeight: 200, onclick: null, dataset: {}, querySelectorAll: () => [], querySelector: () => null });
const els = {};
globalThis.document = { querySelector: (s) => (els[s] ||= el()), addEventListener() {}, body: { dataset: {} } };
const L = { markerClusterGroup: () => ({ addTo() { return this; }, remove() {}, on() { return this; } }), layerGroup: () => ({ addTo() { return this; }, remove() {} }),
  divIcon: (o) => o, latLng: (a, b) => [a, b] };
const registro = [];
const clicks = [];
const mapa = { on: (ev, f) => { if (ev === 'click') clicks.push(f); }, getZoom: () => 16,
  setView: () => registro.push('setView'), panBy: () => registro.push('panBy') };
let ahora = 1000;
const { crearParadas } = await import(process.argv[2] + '/paradas.js');
const par = crearParadas({ estado: { seleccion: new Set(), todas: [] }, L, mapa, params: new URLSearchParams(), verGrupo: () => true, lineaFoco: () => null,
  lineasActivas: () => [], avisosParada: () => [], htmlAvisosTarjeta: () => '', etiquetaSalida: () => '', enfocarBus: () => {}, tus: { ponerEstrella() {} },
  alAbrir: () => registro.push('alAbrir'), reloj: () => ahora });
const hoja = document.querySelector('#hoja-parada');
await par.abrirTarjeta([43.3, -1.98], async () => '<p>x</p>', { id: 'dbus:1', nombre: 'X' });
const trasAbrir = { hidden: hoja.hidden, registro: registro.slice() };
const tocarMapa = (ms) => { ahora = 1000 + ms; clicks.forEach((f) => f()); return hoja.hidden; };
const a100 = tocarMapa(100), a599 = tocarMapa(599);
const a600 = tocarMapa(600);
// y una vez cerrada, se vuelve a abrir y vale otro plazo
ahora = 5000; await par.abrirTarjeta([43.3, -1.98], async () => '<p>x</p>', { id: 'dbus:1', nombre: 'X' });
const reabierta = hoja.hidden; ahora = 5300; clicks.forEach((f) => f());
console.log(JSON.stringify({ trasAbrir, a100, a599, a600, reabierta, aTiempo: hoja.hidden }));
"""


class TestToquesParadasJs(unittest.TestCase):
    """P1 (#164): la ficha de parada siempre visible, sin segundos toques que la cierren y sin buses que tapen la parada."""

    _salida = None

    @property
    def s(self):
        if TestToquesParadasJs._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar paradas.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'toques.mjs'
                guion.write_text(HARNES_TOQUES, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestToquesParadasJs._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestToquesParadasJs._salida

    def test_abrir_una_parada_cierra_el_seguimiento_antes_de_mover_el_mapa(self):
        # la píldora de «seguir este bus» (z-index 700, más abajo en el DOM) tapaba la ficha entera, «Cargando…» incluido
        tras = self.s['trasAbrir']
        self.assertFalse(tras['hidden'], 'la ficha se abre')
        self.assertEqual(tras['registro'][:1], ['alAbrir'], 'primero se cierra el seguimiento (que no devuelva el mapa a su sitio después)')
        self.assertEqual(tras['registro'].count('alAbrir'), 1)

    def test_app_cierra_el_seguimiento_al_abrir_una_parada(self):
        js = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertRegex(js, r'alAbrir: \(\) => seguir\.cerrar\(\{ hoja: false, vista: false \}\)',
                         'sin vista:false el seguimiento devolvería el mapa a donde estaba y la parada saldría de la pantalla')

    def test_un_segundo_toque_no_cierra_la_ficha_recien_abierta(self):
        self.assertFalse(self.s['a100'], 'el toque de repetición cae en el mapa porque la parada salta al recentrar')
        self.assertFalse(self.s['a599'])

    def test_un_toque_en_el_mapa_pasados_600_ms_la_cierra(self):
        self.assertTrue(self.s['a600'])
        self.assertFalse(self.s['reabierta'])
        self.assertFalse(self.s['aTiempo'], 'cada apertura tiene su propio plazo')

    def test_las_esquinas_transparentes_del_icono_de_bus_dejan_pasar_el_toque(self):
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)

        def ultimo(selector):
            valor = None
            for sel, cuerpo in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
                if selector in [x.strip() for x in sel.split(',')]:
                    m = re.search(r'pointer-events:\s*([a-z]+)', cuerpo)
                    valor = m.group(1) if m else valor
            return valor
        self.assertEqual(ultimo('.leaflet-marker-icon.bus-animado'), 'none', 'la caja de 46×46 no recibe toques')
        for visible in ('.bus2 img.vehiculo', '.bus2 .cuadro', '.bus2 .num'):
            self.assertEqual(ultimo(visible), 'auto', f'{visible}: lo que se ve del bus sigue abriendo el bus')


if __name__ == '__main__':
    unittest.main()


HARNES_A9 = r"""
const fs = await import('fs'), vm = await import('vm');
const raiz = process.argv[2];
const poner = (lengua) => {
  const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? lengua : null) }, navigator: { languages: [lengua] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
  vm.createContext(ctx);
  vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(raiz + '/' + f, 'utf8')).join(''), ctx);
  globalThis.t = (k, p) => ctx.t(k, p);
};
poner('es');
const ce = await import(raiz + '/cerca.js'), og = await import(raiz + '/origen.js');
const CLAVE = og.CLAVE_PUNTO;
const MADRID = { lat: 40.4168, lon: -3.7038 }, DONOSTIA = { lat: 43.3, lon: -1.98 };

// 1) Lo puro
const lugar = { lat: 43.3, lon: -1.98, nombre: 'Centro del mapa', origen: 'centro' };
const origenes = {
  lugarYUbicacion: og.origenActual({ punto: lugar, modo: 'lugar', yo: DONOSTIA }).tipo,
  ubicacion: og.origenActual({ punto: null, yo: DONOSTIA }).tipo,
  madrid: og.origenActual({ punto: null, yo: MADRID }).tipo,
  soloYoDelEnlace: og.origenActual({ punto: null, yo: { lat: 1, lon: 1, simulada: true } }).tipo,
  nada: og.origenActual({ punto: null, yo: null }).tipo,
  lugarSinUbicacion: og.origenActual({ punto: lugar, modo: 'lugar', yo: null }).tipo,
};
const panel = (ubicacion, fuera = false) => ce.textoPanel({ ubicacion, fuera });
const textos = { pendiente: panel('pendiente'), ok: panel('ok'), denegada: panel('denegada'), fallo: panel('fallo'), noDisponible: panel('no-disponible'), fuera: panel('ok', true) };
const valido = (o) => og.lugarValido(o) !== null;
const validacion = {
  bueno: valido(lugar), nulo: valido(null), cadena: valido({ ...lugar, lat: '43.3' }), nan: valido({ ...lugar, lat: NaN }), infinito: valido({ ...lugar, lon: Infinity }),
  madrid: valido({ ...lugar, ...MADRID }), nombre80: valido({ ...lugar, nombre: 'x'.repeat(80) }), nombre81: valido({ ...lugar, nombre: 'x'.repeat(81) }),
  vacio: valido({ ...lugar, nombre: '  ' }), numero: valido({ ...lugar, nombre: 5 }), origen: valido({ ...lugar, origen: 'otro' }), busqueda: valido({ ...lugar, origen: 'busqueda' }),
  limpia: Object.keys(og.lugarValido({ ...lugar, extra: 1 })).sort(),
};
const centrar = { normal: og.centrarAlPrimerFix({ dentro: true }), conLugar: og.centrarAlPrimerFix({ dentro: true, punto: true }), fuera: og.centrarAlPrimerFix({ dentro: false }), tramo: og.centrarAlPrimerFix({ dentro: true, tramoEncuadrado: true }) };
const LUGAR = { tipo: 'lugar' }, GPS = { tipo: 'gps' }, NINGUNO = { tipo: 'ninguno' }, FUERA = { tipo: 'ninguno', fuera: true };
const titulos = { fuera: ce.tituloCerca(FUERA, 0, 'ok').resumen, uno: ce.tituloCerca(LUGAR, 1, 'ok').resumen, tres: ce.tituloCerca(LUGAR, 3, 'ok').resumen, tuyo: ce.tituloCerca(GPS, 3, 'ok').resumen,
  panelPendiente: ce.tituloCerca(NINGUNO, 0, 'pendiente').resumen, panelSin: ce.tituloCerca(NINGUNO, 0, 'denegada').resumen };
const par = { id: 'dbus:1', nombre: 'Boulevard', grupo: 'dbus', tipo: 'bus', lat: 43.3, lon: -1.98 };
const tarjeta = (m, deLugar) => ce.htmlTarjetaCerca({ ...par, distancia_m: m }, 0, deLugar).replace(/<[^>]+>/g, ' ').replace(/Cargando…/, '').replace(/\s+/g, ' ').trim();
const tarjetas = { lugar240: tarjeta(240, true), lugar10: tarjeta(10, true), lugar29: tarjeta(29, true), lugar30: tarjeta(30, true), tuya240: tarjeta(240, false) };

// 2) El recorrido de Cerca con un DOM de mentira: el lugar nunca pasa a ser `estado.yo`
const mem = (inicial = {}) => { const m = { ...inicial }; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; }, removeItem: (k) => { delete m[k]; } }; };
let enfocados = [];
const els = {}, rects = {};
const el = (s) => (els[s] ||= { hidden: false, textContent: '', innerHTML: '', classes: new Set(), listeners: {}, dataset: {},
  classList: { toggle(c, v) { v ? els[s].classes.add(c) : els[s].classes.delete(c); }, remove(c) { els[s].classes.delete(c); }, add(c) { els[s].classes.add(c); } },
  addEventListener(e, f) { els[s].listeners[e] = f; }, getBoundingClientRect: () => rects[s] || { top: 0, bottom: 0, height: 0, width: 0 }, focus() { enfocados.push(s); }, querySelectorAll: () => [], closest: () => null, contains: () => false });
globalThis.document = { querySelector: el, querySelectorAll: () => [], body: { dataset: { vista: 'cerca' } }, activeElement: null };
globalThis.window = { isSecureContext: true };
// Eventos de `window` (EVENTO_DONDE): cada montaje empieza sin oyentes
let oyentes = {};
globalThis.addEventListener = (e, f) => (oyentes[e] ||= []).push(f);
globalThis.dispatchEvent = (ev) => (oyentes[ev.type] || []).forEach((f) => f(ev));
globalThis.CustomEvent = class { constructor(type, o) { this.type = type; this.detail = o?.detail; } };
Object.defineProperty(globalThis, 'navigator', { value: { geolocation: {} }, configurable: true });
globalThis.setInterval = () => 1; globalThis.clearInterval = () => {};
const L = { latLng: (a, b) => ({ lat: a, lng: b }), latLngBounds: () => ({ extend() { return this; }, pad() { return this; } }), divIcon: (o) => o,
  marker: (ll, o) => { const m = { ll, o, removed: false, on() { return m; }, addTo(c) { c.layers?.push(m); return m; }, setLatLng() { return m; }, bindTooltip(x) { m.tip = x; return m; }, remove() { m.removed = true; } }; return m; } };
const botas = [['a', 43.3003], ['b', 43.3006], ['c', 43.3009], ['d', 43.3012]].map(([id, lat]) => ({ id, nombre: 'Parada ' + id, grupo: 'dbus', tipo: 'bus', lat, lon: -1.98 }));
const MAPA = { getCenter: () => ({ lat: 43.3, lng: -1.98 }), fitBounds() {}, setView() {}, getZoom: () => 15 };
const montar = (almacen, extra = {}, mapa = MAPA) => {
  globalThis.localStorage = almacen;
  oyentes = {};
  const estado = { yo: null, yoMarker: null, capaCerca: { layers: [], clearLayers() { this.layers.length = 0; } }, cerca: null, cercaTimer: null, puntoCerca: null, ubicacion: 'pendiente', cercaTitulo: null,
    todas: botas, datos: null, ...extra };
  const log = { favoritas: 0, vistas: [] };
  const cerca = ce.crearCerca({ estado, tus: { ponerEstrella() {} }, L, mapa,
    paradas: { salidasDe: async () => ({ lineas: [] }), abrirParadaDe() {} }, verGrupo: () => true, avisoBreve() {}, cargarFavoritas: () => { log.favoritas++; },
    pintarLista() {}, visible: () => true, etiquetaSalida: () => '', refrescoMs: 1, alSalidas() {}, abrirVista: (v) => log.vistas.push(v), hayFavoritos: () => true });
  return { estado, cerca, log };
};
const vista = (v) => { document.body.dataset.vista = v; };
const nota = () => el('#cerca-nota').textContent;
const marcas = (estado) => ({ elegido: estado.capaCerca.layers.filter((m) => m.o.icon.html.includes('punto-elegido')).length,
  numeradas: estado.capaCerca.layers.filter((m) => m.o.icon.className === 'cerca-marca').length, yo: estado.capaCerca.layers.filter((m) => /class="yo"/.test(m.o.icon.html)).length });
// Desde #322 el centro del mapa no se elige con ningún control: estas pruebas eligen un lugar como lo hará el selector (#296)
const elegirCentro = (cerca) => cerca.elegirLugar({ lat: 43.3, lon: -1.98, nombre: 'Centro del mapa', origen: 'centro' });
const flujo = {};

// Arranque: panel utilizable, «Buscando…», con el botón del centro y sin reintento
{
  const { estado, cerca } = montar(mem());
  cerca.cargarCercanas(true);
  flujo.arranque = { nota: nota(), panelOculto: el('#cerca-panel').hidden, titulo: estado.cercaTitulo.resumen };
  cerca.errorUbicacion({ code: 1 });
  flujo.denegada = { u: estado.ubicacion, nota: nota() };
  cerca.errorUbicacion({ code: 3 });
  flujo.falloSinPosicion = { u: estado.ubicacion, nota: nota() };
  // Elegir un lugar
  enfocados = [];
  elegirCentro(cerca);
  const guardado = JSON.parse(globalThis.localStorage.getItem(CLAVE));
  flujo.elegido = { yo: estado.yo, punto: estado.puntoCerca, guardado, origen: estado.cerca.origen, n: estado.cerca.paradas.length, nota: nota(), foco: [...enfocados],
    marcas: marcas(estado), lista: el('#cerca-lista').innerHTML, resumen: estado.cercaTitulo.resumen, panelOculto: el('#cerca-panel').hidden };
  flujo.elegido.modo = globalThis.localStorage.getItem(og.CLAVE_MODO);
  // Llega la ubicación con la lista del lugar en pantalla: el lugar manda (#295) y la lista no cambia; tu posición, con el botón de ubicación
  // del mapa o la fila «Ubicación actual» de «Desde dónde» (#386), que acaban en usarGps
  const lista = estado.cerca;
  cerca.marcarYo(DONOSTIA.lat, DONOSTIA.lon, false);
  flujo.llegaUbicacionConLista = { misma: estado.cerca === lista, origen: estado.cerca.origen, clave: !!globalThis.localStorage.getItem(CLAVE), punto: !!estado.puntoCerca, u: estado.ubicacion };
  enfocados = [];
  cerca.usarGps();
  flujo.usarMiUbicacion = { punto: !!estado.puntoCerca, clave: !!globalThis.localStorage.getItem(CLAVE), modo: globalThis.localStorage.getItem(og.CLAVE_MODO), origen: estado.cerca.origen, nota: nota() };
}
// #391: sin origen ya no hay «Dinos dónde estás para ver paradas» (la caja y la píldora lo piden): cerca.js no le pone oyente
{
  const { cerca } = montar(mem());
  cerca.cargarCercanas(true);
  flujo.dinos = { oyente: typeof el('#cerca-dinos').listeners.click === 'function' };
  el('#cerca-acerca').listeners.click?.();
}
// Llega la ubicación fuera de la vista Cerca: el lugar elegido sigue mandando (#295: hasta tocar ⌖)
{
  const { estado, cerca } = montar(mem());
  cerca.cargarCercanas(true);
  elegirCentro(cerca);
  vista('mapa');
  cerca.marcarYo(DONOSTIA.lat, DONOSTIA.lon, false);
  flujo.fueraDeCerca = { punto: !!estado.puntoCerca, clave: !!globalThis.localStorage.getItem(CLAVE), origen: estado.cerca?.origen };
  vista('cerca');
  cerca.cargarCercanas(true);
  flujo.alVolver = { origen: estado.cerca.origen, nota: nota() };
}
// Llega ubicación útil con el panel sin lugar: pasa a «Cerca de ti» sin mover el foco
{
  const { estado, cerca } = montar(mem());
  cerca.cargarCercanas(true);
  enfocados = [];
  cerca.marcarYo(DONOSTIA.lat, DONOSTIA.lon, false);
  flujo.panelAUbicacion = { origen: estado.cerca.origen, nota: nota(), foco: [...enfocados], panelOculto: el('#cerca-panel').hidden };
  // Con el foco en un botón del panel que se oculta, va a la nota (no al body); con el foco fuera del panel, no se toca
  const foco = (dentro) => {
    const m = montar(mem()), a = { closest: (q) => (q === '[hidden]' && el('#cerca-panel').hidden ? {} : null) };
    m.cerca.cargarCercanas(true);
    el('#panel-cerca').contains = (x) => dentro && x === a;
    document.activeElement = a;
    enfocados = [];
    m.cerca.marcarYo(DONOSTIA.lat, DONOSTIA.lon, false);
    document.activeElement = null;
    el('#panel-cerca').contains = () => false;
    return { foco: [...enfocados], oculto: el('#cerca-panel').hidden };
  };
  flujo.focoDelPanel = { dentro: foco(true), fuera: foco(false) };
  // El permiso se retira con posición previa: se borran la posición y su marca, queda «denegada» y Cerca vuelve al panel
  const marca = estado.yoMarker, antes = estado.yo;
  const favoritasAntes = 0;
  cerca.errorUbicacion({ code: 3 });
  flujo.falloConPosicion = { yo: estado.yo === antes, u: estado.ubicacion };
  cerca.errorUbicacion({ code: 1 });
  flujo.codigo1ConPosicion = { yo: estado.yo, marcaQuitada: marca.removed, u: estado.ubicacion, cerca: estado.cerca, nota: nota(), panelOculto: el('#cerca-panel').hidden };
}
// Ubicación real fuera de Gipuzkoa: el panel lo dice y no hay paradas
{
  const { estado, cerca, log } = montar(mem());
  cerca.cargarCercanas(true);
  cerca.marcarYo(MADRID.lat, MADRID.lon, false);
  flujo.madrid = { titulo: estado.cercaTitulo.resumen, nota: nota(), cerca: estado.cerca, lista: el('#cerca-lista').innerHTML, marcas: estado.capaCerca.layers.length, panelOculto: el('#cerca-panel').hidden, favoritas: log.favoritas };
}
// Ubicación real fuera de Gipuzkoa con un lugar en pantalla: no es «útil», así que el lugar sigue mandando y la clave se conserva
{
  const { estado, cerca } = montar(mem());
  cerca.cargarCercanas(true);
  elegirCentro(cerca);
  const lista = estado.cerca;
  cerca.marcarYo(MADRID.lat, MADRID.lon, false);
  flujo.madridConLugar = { misma: estado.cerca === lista, clave: !!globalThis.localStorage.getItem(CLAVE), punto: !!estado.puntoCerca, origen: estado.cerca.origen };
}
// La marca no queda bajo la hoja: el centro es el de la parte visible y, tras pintar, el mapa sube hasta que la marca queda sobre ella (sin cambiar el zoom)
{
  window.innerWidth = 390;
  rects['.cabecera'] = { top: 0, bottom: 56, height: 56 }; rects['#hoja-buses'] = { top: 362, bottom: 800, height: 438 };
  const prueba = (yMarca) => {
    const pedidos = [], pans = [], zooms = [];
    const mapa = { ...MAPA, getContainer: () => ({ getBoundingClientRect: () => ({ top: 0, width: 390, height: 800 }) }), containerPointToLatLng: ([x, y]) => { pedidos.push([x, y]); return { lat: 43.3, lng: -1.98 }; },
      latLngToContainerPoint: () => ({ x: 195, y: yMarca }), panBy: (d, o) => pans.push([d, o]), setZoom: () => zooms.push(1), fitBounds: (b, o) => zooms.push(o.animate) };
    const { cerca } = montar(mem(), {}, mapa);
    cerca.cargarCercanas(true);
    elegirCentro(cerca);
    return { pedidos, pans, animarFit: zooms };
  };
  flujo.sobreLaHoja = { tapada: prueba(395), libre: prueba(200) };
  window.innerWidth = undefined;
}
// Lo guardado: se restaura al arrancar solo si es válido
{
  const bueno = montar(mem({ [CLAVE]: JSON.stringify(lugar) }));
  const malo = montar(mem({ [CLAVE]: JSON.stringify({ ...lugar, ...MADRID }) }));
  const roto = montar(mem({ [CLAVE]: '{no es json' }));
  flujo.restaurar = { bueno: bueno.estado.puntoCerca, malo: malo.estado.puntoCerca, roto: roto.estado.puntoCerca };
  vista('cerca');
  bueno.cerca.cargarCercanas(true);
  flujo.restaurado = { origen: bueno.estado.cerca.origen, nota: nota(), yo: bueno.estado.yo };
}
// Sin API de ubicación: «no-disponible»
{
  Object.defineProperty(globalThis, 'navigator', { value: {}, configurable: true });
  const { estado, cerca } = montar(mem());
  cerca.cargarCercanas(true);
  flujo.noDisponible = { u: estado.ubicacion, nota: nota() };
}
// Textos en euskera e inglés
const lenguas = {};
for (const l of ['eu', 'en']) {
  poner(l);
  lenguas[l] = { fuera: t(ce.textoPanel({ ubicacion: 'ok', fuera: true }).clave), denegada: t(textos.denegada.clave), fallo: t(textos.fallo.clave), noDisp: t(textos.noDisponible.clave),
    cambiar: t('Cerca de {sitio}', { sitio: 'Gros' }), nombre: t('Centro del mapa'),
    uno: ce.tituloCerca(LUGAR, 1, 'ok').resumen, varios: ce.tituloCerca(LUGAR, 4, 'ok').resumen, lugarElegido: t('Lugar elegido'), aqui: t('Estás aquí'), ubicacionElegida: t('Ubicación elegida'),
    sin: t('Sin tu ubicación, elige un lugar'), tituloFuera: ce.tituloCerca(FUERA, 0, 'ok').resumen };
}
// #349 C (revisor de #361): la fila «Cerca de …» con lo que nombra la chincheta, en las tres lenguas: la parada sin «Junto a» y el punto del mapa
const cercaDe = {};
for (const l of ['es', 'eu', 'en']) {
  poner(l);
  const { estado, cerca } = montar(mem());
  cerca.cargarCercanas(true);
  cerca.elegirLugar({ lat: 43.3216, lon: -1.9851, nombre: 'Par Uno', origen: 'parada' });
  const parada = { fila: ce.textoCercaDe(estado.puntoCerca), nota: nota() };
  cerca.elegirLugar({ lat: 43.31, lon: -1.96, nombre: 'Punto del mapa', origen: 'mapa' });
  cercaDe[l] = { parada, mapa: { fila: ce.textoCercaDe(estado.puntoCerca), nota: nota() }, origen: estado.puntoCerca.origen,
    cab: ce.htmlTarjetaCerca({ id: 'dbus:1', nombre: 'Boulevard 19', grupo: 'dbus', tipo: 'bus', distancia_m: 100 }, 0, false) };
}
console.log(JSON.stringify({ centrar, origenes, textos, validacion, titulos, tarjetas, flujo, lenguas, cercaDe }));
"""


# #386: lo que se retiró de Cerca con la caja «Desde dónde / A dónde» (y sus textos)
RETIRADOS_386 = ('cerca-donde', 'cerca-usar-yo', 'cerca-reintentar', 'cerca-acciones', 'adv-usar-yo')


def sin_retirados_386(prueba, motivo):
    html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
    prueba.assertEqual([x for x in RETIRADOS_386 if f'id="{x}"' in html], [], motivo)
    i18n = texto_i18n()
    prueba.assertEqual([x for x in ('Usar mi ubicación', 'Volver a buscar mi ubicación') if f"'{x}':" in i18n], [], motivo)


class TestCercaDesdeUnLugar(unittest.TestCase):
    """A9-1 (#176): Cerca desde un lugar elegido, sin ubicación. El lugar nunca es `estado.yo`."""

    _salida = None

    @property
    def s(self):
        if TestCercaDesdeUnLugar._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar cerca.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'a9.mjs'
                guion.write_text(HARNES_A9, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCercaDesdeUnLugar._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCercaDesdeUnLugar._salida

    def test_origen_de_cerca_lugar_antes_que_ubicacion_antes_que_panel(self):
        o = self.s['origenes']
        self.assertEqual(o, {'lugarYUbicacion': 'lugar', 'ubicacion': 'gps', 'madrid': 'ninguno', 'soloYoDelEnlace': 'gps', 'nada': 'ninguno', 'lugarSinUbicacion': 'lugar'},
                         'fuera de Gipuzkoa cuenta como sin ubicación; ?yo= (simulada) sí es una ubicación útil')

    def test_el_panel_dice_cada_estado_y_solo_ofrece_reintento_tras_un_fallo_temporal(self):
        t = self.s['textos']
        self.assertEqual(t['pendiente'], {'clave': 'Buscando tu ubicación…', 'reintento': False, 'sr': True}, '#391: buscando, solo para el lector')
        self.assertEqual(t['ok']['clave'], 'Buscando tu ubicación…')
        self.assertIn('No tenemos permiso', t['denegada']['clave'])
        self.assertFalse(t['denegada']['reintento'], 'sin permiso el navegador no vuelve a preguntar: sin reintento')
        self.assertIn('No hemos podido obtener tu ubicación', t['fallo']['clave'])
        self.assertTrue(t['fallo']['reintento'])
        self.assertIn('Aquí no se puede obtener la ubicación', t['noDisponible']['clave'])
        self.assertFalse(t['noDisponible']['reintento'])
        self.assertEqual(t['fuera'], {'clave': 'Estás fuera de Gipuzkoa. Elige un lugar para ver sus paradas.', 'reintento': False})

    def test_solo_vale_un_lugar_guardado_con_coordenadas_dentro_de_gipuzkoa_y_nombre_corto(self):
        v = self.s['validacion']
        self.assertTrue(v['bueno'] and v['nombre80'] and v['busqueda'])
        for malo in ('nulo', 'cadena', 'nan', 'infinito', 'madrid', 'nombre81', 'vacio', 'numero', 'origen'):
            self.assertFalse(v[malo], malo)
        self.assertEqual(v['limpia'], ['lat', 'lon', 'nombre', 'origen'], 'solo se queda con lo suyo')

    def test_el_titulo_del_lugar_no_dice_de_ti(self):
        t = self.s['titulos']
        self.assertEqual((t['uno'], t['tres']), ('1 parada cerca del lugar elegido', '3 paradas cerca del lugar elegido'))
        self.assertEqual(t['tuyo'], '3 paradas cerca de ti')
        self.assertEqual((t['panelPendiente'], t['panelSin']), ('Paradas cerca de ti', 'Sin tu ubicación, elige un lugar'))

    def test_las_tarjetas_de_un_lugar_no_dicen_min_a_pie_y_a_menos_de_30_m_solo_el_operador(self):
        t = self.s['tarjetas']
        # #349: el operador y el «a» van para el lector (en .sr); se ve «240 m» en la línea del nombre
        self.assertTrue(t['lugar240'].endswith('Dbus , a 240 m'), t['lugar240'])
        self.assertNotIn('min a pie', t['lugar240'])
        for corto in ('lugar10', 'lugar29'):
            self.assertTrue(t[corto].endswith('Dbus'), t[corto])
        self.assertTrue(t['lugar30'].endswith('Dbus , a 30 m'), t['lugar30'])
        self.assertIn('min a pie', t['tuya240'], 'la lista de tu ubicación sigue como siempre')

    def test_elegir_el_centro_nunca_toca_estado_yo_y_pinta_la_lista_con_sus_marcas(self):
        e = self.s['flujo']['elegido']
        self.assertIsNone(e['yo'], 'el lugar no es tu ubicación')
        self.assertEqual(e['punto'], {'lat': 43.3, 'lon': -1.98, 'nombre': 'Centro del mapa', 'origen': 'centro'})
        self.assertEqual(e['guardado'], e['punto'], 'se guarda en el móvil')
        self.assertEqual(e['modo'], 'lugar', 'lo elegido a mano manda (#295), también guardado en el móvil')
        self.assertEqual((e['origen'], e['n']), ('lugar', 4))
        self.assertEqual(e['nota'], 'Cerca de Centro del mapa', '#349: «Cerca de …», sin «a menos de 1 km»')
        self.assertEqual(e['marcas'], {'elegido': 1, 'numeradas': 4, 'yo': 0})
        self.assertNotIn('min a pie', e['lista'])
        self.assertEqual(e['resumen'], '4 paradas cerca del lugar elegido')
        self.assertEqual(e['foco'], ['#cerca-nota'], 'tras la acción, el foco va a la nota')
        # #386: el lugar lo dice la línea «Desde dónde» de la caja: ni «Cerca de …» ni «Usar mi ubicación» bajo la lista
        self.assertTrue(e['panelOculto'])
        self.assertNotIn('cerca-dinos', (FRONTAL / 'index.html').read_text(encoding='utf-8'), '#391: tampoco «Dinos dónde estás»')
        sin_retirados_386(self, 'con un lugar elegido no queda ningún botón para cambiarlo fuera de la caja')

    def test_el_arranque_es_un_panel_utilizable_y_cada_error_dice_lo_suyo(self):
        f = self.s['flujo']
        self.assertEqual(f['arranque'], {'nota': 'Buscando tu ubicación…', 'panelOculto': False, 'titulo': 'Paradas cerca de ti'})
        self.assertEqual(f['denegada']['u'], 'denegada')
        self.assertIn('No tenemos permiso', f['denegada']['nota'])
        self.assertEqual(f['falloSinPosicion']['u'], 'fallo')
        self.assertIn('No hemos podido obtener', f['falloSinPosicion']['nota'])
        self.assertEqual(self.s['flujo']['noDisponible']['u'], 'no-disponible')
        self.assertIn('Aquí no se puede', self.s['flujo']['noDisponible']['nota'])
        sin_retirados_386(self, 'sin «Volver a buscar mi ubicación»: tras un error, el botón de ubicación del mapa (#386)')

    def test_si_llega_la_ubicacion_con_la_lista_del_lugar_no_cambia_y_se_ofrece_usarla(self):
        f = self.s['flujo']
        a = f['llegaUbicacionConLista']
        self.assertTrue(a['misma'], 'la lista no cambia sola')
        self.assertEqual(a['origen'], 'lugar')
        self.assertTrue(a['clave'] and a['punto'], '#295: el lugar elegido manda sobre el GPS y se queda guardado')
        u = f['usarMiUbicacion']
        self.assertEqual((u['origen'], u['modo']), ('gps', 'gps'))
        self.assertTrue(u['punto'] and u['clave'], 'el lugar queda como «último lugar»')
        self.assertEqual(u['nota'], 'Cerca de ti', '#349: sin «· a menos de 1 km»; la nota solo la oye el lector')
        sin_retirados_386(self, 'con la ubicación llegada, la lista no ofrece «Usar mi ubicación»: es el botón del mapa (#386)')

    def test_sin_origen_no_hay_enlace_dinos_donde_estas(self):
        self.assertEqual(self.s['flujo']['dinos'], {'oyente': False}, '#391: sin «Dinos dónde estás»; la caja y la píldora ya lo piden')
        sin_retirados_386(self, 'sin origen, «Dinos dónde estás» es el único botón de Cerca')

    def test_si_la_ubicacion_llega_fuera_de_cerca_el_lugar_sigue_mandando(self):
        f = self.s['flujo']
        self.assertEqual((f['fueraDeCerca']['punto'], f['fueraDeCerca']['clave'], f['fueraDeCerca']['origen']), (True, True, 'lugar'))
        self.assertEqual(f['alVolver']['origen'], 'lugar', '#295: lo elegido manda sobre el GPS hasta tocar ⌖')
        self.assertEqual(f['alVolver']['nota'], 'Cerca de Centro del mapa')

    def test_si_el_panel_se_oculta_con_el_foco_en_uno_de_sus_botones_el_foco_va_a_la_nota(self):
        f = self.s['flujo']['focoDelPanel']
        self.assertEqual(f['dentro'], {'foco': ['#cerca-nota'], 'oculto': True}, 'el foco no se pierde en el body')
        self.assertEqual(f['fuera']['foco'], [], 'con el foco fuera del panel, no se mueve')

    def test_la_primera_posicion_no_mueve_el_mapa_si_hay_un_lugar_elegido(self):
        c = self.s['centrar']
        self.assertEqual(c, {'normal': True, 'conLugar': False, 'fuera': False, 'tramo': False})
        self.assertIn('centrarAlPrimerFix({ dentro: enGipuzkoa(p.lat, p.lon), tramoEncuadrado: estado.tramoEncuadrado, punto: manda() })',
                      (FRONTAL / 'origen.js').read_text(encoding='utf-8'), 'seguirUbicacion decide con la función probada')

    def test_la_marca_del_lugar_va_en_el_panel_de_arriba_sobre_las_demas(self):
        js = (FRONTAL / 'cerca.js').read_text(encoding='utf-8')
        self.assertRegex(js, r"L\.marker\(desde, \{ pane: 'lineaSel', zIndexOffset: 2000")
        self.assertIn('lineaSel: 640', (FRONTAL / 'mapa.js').read_text(encoding='utf-8'), 'por encima de las estaciones de bici (paradas: 450)')

    def test_ubicacion_util_en_el_panel_pasa_a_cerca_de_ti_sin_mover_el_foco(self):
        p = self.s['flujo']['panelAUbicacion']
        self.assertEqual((p['origen'], p['foco'], p['panelOculto']), ('gps', [], True))
        self.assertTrue(p['nota'].startswith('Cerca de ti'))

    def test_codigo_1_con_posicion_la_borra_y_codigos_2_y_3_la_conservan(self):
        f = self.s['flujo']
        self.assertEqual(f['falloConPosicion'], {'yo': True, 'u': 'ok'}, 'un fallo temporal con posición previa la conserva')
        c = f['codigo1ConPosicion']
        self.assertEqual((c['yo'], c['marcaQuitada'], c['u'], c['cerca'], c['panelOculto']), (None, True, 'denegada', None, False))
        self.assertIn('No tenemos permiso', c['nota'])

    def test_fuera_de_gipuzkoa_tiene_su_propio_titulo_porque_si_hay_ubicacion(self):
        self.assertEqual(self.s['titulos']['fuera'], 'Fuera de Gipuzkoa, elige un lugar')
        self.assertEqual(self.s['flujo']['madrid']['titulo'], 'Fuera de Gipuzkoa, elige un lugar')
        self.assertNotIn('Sin tu ubicación', self.s['flujo']['madrid']['titulo'])
        self.assertEqual(self.s['lenguas']['eu']['tituloFuera'], 'Gipuzkoatik kanpo, aukeratu leku bat')
        self.assertEqual(self.s['lenguas']['en']['tituloFuera'], 'Outside Gipuzkoa, choose a place')

    def test_con_ubicacion_real_fuera_de_gipuzkoa_y_un_lugar_se_ve_cambiar_de_lugar_y_se_conserva_la_clave(self):
        m = self.s['flujo']['madridConLugar']
        self.assertEqual(m, {'misma': True, 'clave': True, 'punto': True, 'origen': 'lugar'},
                         'la condición es «ubicación útil» (dentro de Gipuzkoa), no que exista estado.yo')
        sin_retirados_386(self, 'el lugar se cambia en la caja, no con «Cerca de …» bajo la lista')

    def test_la_marca_del_lugar_queda_sobre_la_hoja_sin_cambiar_el_zoom(self):
        s = self.s['flujo']['sobreLaHoja']
        self.assertEqual(s['tapada']['pans'], [[[0, 73], {'animate': False}]], 'la marca a y=395 sube hasta 40 px sobre la hoja (322)')
        self.assertEqual(s['libre']['pans'], [], 'si ya está sobre la hoja, el mapa no se mueve')
        self.assertIn(False, s['tapada']['animarFit'], 'sin animar el encuadre, para que el desplazamiento mida lo que ve')

    def test_los_botones_no_van_dentro_de_la_nota_de_estado(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'<p class="nota" id="cerca-nota" role="status" tabindex="-1"></p>', 'la nota es solo el estado: sin botones dentro')
        self.assertNotRegex((FRONTAL / 'cerca.js').read_text(encoding='utf-8'), r"#cerca-nota'\)\.innerHTML", 'cerca.js solo escribe texto en la nota')

    def test_ubicacion_real_en_madrid_es_un_panel_sin_paradas(self):
        m = self.s['flujo']['madrid']
        self.assertEqual(m['nota'], 'Estás fuera de Gipuzkoa. Elige un lugar para ver sus paradas.')
        self.assertEqual((m['cerca'], m['lista'], m['marcas'], m['panelOculto'], m['favoritas']), (None, '', 0, False, 0))

    def test_el_lugar_guardado_se_restaura_solo_si_es_valido(self):
        f = self.s['flujo']
        self.assertEqual(f['restaurar']['bueno']['origen'], 'centro')
        self.assertIsNone(f['restaurar']['malo'], 'una clave con coordenadas de Madrid se ignora')
        self.assertIsNone(f['restaurar']['roto'])
        self.assertEqual((f['restaurado']['origen'], f['restaurado']['yo']), ('lugar', None))
        self.assertEqual(f['restaurado']['nota'], 'Cerca de Centro del mapa')

    def test_cerca_de_una_parada_o_un_punto_de_la_chincheta_no_repite_junto_a(self):
        # Revisor de #361: salía «Cerca de Junto a Par Uno», «Par Uno ondoan inguruan» y «Near Next to Par Uno»
        esperado = {'es': ('Cerca de Par Uno', 'Cerca del punto del mapa'), 'eu': ('Par Uno inguruan', 'Mapako puntuaren inguruan'),
                    'en': ('Near Par Uno', 'Near the point on the map')}
        for lengua, (parada, mapa) in esperado.items():
            c = self.s['cercaDe'][lengua]
            self.assertEqual((c['parada']['fila'], c['mapa']['fila']), (parada, mapa), f'{lengua}: «Cerca de …» de la nota del lugar')
            sin_retirados_386(self, '«Cerca de …» ya no es un botón (#cerca-donde): lo dice la nota')
            for texto in (c['parada']['nota'], c['mapa']['nota']):
                self.assertNotIn({'es': 'Junto a', 'eu': 'ondoan', 'en': 'Next to'}[lengua], texto, f'{lengua}: la nota tampoco lo repite')

    def test_el_lector_oye_la_parada_en_una_frase_sin_la_letra_del_icono(self):
        # Probador de #361: oía «D Boulevard 19 , Dbus , a 100 m1 min a pie»
        esperado = {'es': 'Boulevard 19, Dbus, a 100 m, 1 min a pie', 'eu': 'Boulevard 19, Dbus, 100 m urrun, 1 min oinez',
                    'en': 'Boulevard 19, Dbus, 100 m away, 1 min walk'}
        for lengua, frase in esperado.items():
            cab = self.s['cercaDe'][lengua]['cab']
            m = re.search(r'<button class="cerca-cab"[^>]*aria-label="([^"]*)"', cab)
            self.assertIsNotNone(m, f'{lengua}: la cabecera lleva su frase')
            self.assertEqual(m.group(1), frase, lengua)
            self.assertRegex(cab, r'<span class="muestra icono-parada[^>]*data-letra="D" aria-hidden="true">', f'{lengua}: la letra no se lee')

    def test_los_textos_nuevos_estan_en_euskera_e_ingles(self):
        eu, en = self.s['lenguas']['eu'], self.s['lenguas']['en']
        self.assertEqual(eu['fuera'], 'Gipuzkoatik kanpo zaude. Aukeratu leku bat bertako geltokiak ikusteko.')
        self.assertEqual(en['fuera'], 'You are outside Gipuzkoa. Choose a place to see its stops.')
        self.assertEqual((eu['cambiar'], en['cambiar']), ('Gros inguruan', 'Near Gros'), '#349: la nota del lugar es «Cerca de …»')
        sin_retirados_386(self, 'los textos de los botones retirados se fueron con ellos')
        self.assertEqual((eu['nombre'], en['nombre']), ('Maparen erdigunea', 'Centre of the map'))
        self.assertEqual((eu['uno'], eu['varios']), ('Geltoki 1 aukeratutako lekuaren inguruan', '4 geltoki aukeratutako lekuaren inguruan'))
        self.assertEqual((en['uno'], en['varios']), ('1 stop near the chosen place', '4 stops near the chosen place'))
        self.assertEqual((eu['lugarElegido'], en['lugarElegido']), ('Aukeratutako lekua', 'Chosen place'))
        self.assertEqual((eu['aqui'], en['aqui'], eu['ubicacionElegida'], en['ubicacionElegida']), ('Hemen zaude', 'You are here', 'Aukeratutako kokapena', 'Chosen location'))
        self.assertEqual((eu['sin'], en['sin']), ('Kokapenik gabe, aukeratu leku bat', 'No location, choose a place'))
        self.assertIn('baimenik', eu['denegada'])
        self.assertIn('permission', en['denegada'])
        self.assertIn('Saiatu berriro', eu['fallo'])
        self.assertIn('Try again', en['fallo'])
        self.assertIn('ezin da kokapena', eu['noDisp'])
        self.assertIn('not available', en['noDisp'])

    def test_la_pagina_del_panel_y_la_marca_del_lugar(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        cerca = html.split('<div id="panel-cerca"')[1].split('<ul class="lista" id="lista">')[0]
        self.assertRegex(cerca, r'<p class="nota" id="cerca-nota" role="status" tabindex="-1">')
        ids = re.findall(r'id="(cerca-[\w-]+)"', cerca)
        self.assertEqual(ids, ['cerca-nota', 'cerca-fallo', 'cerca-fallo-texto', 'cerca-fallo-boton', 'cerca-panel', 'cerca-ver-fav', 'cerca-lista', 'cerca-acerca'],
                         'la nota, la nota de fallo (#140), el panel (favoritos), la lista y, al final, «Acerca de los datos» (#386); sin «Dinos dónde estás» (#391)')
        self.assertRegex(css, r'\.punto-elegido \{[^}]*width: 18px;[^}]*height: 18px;[^}]*background: #fff;[^}]*border: 3px solid #1b1d1f')
        self.assertRegex(css, r'\.cerca-boton \{[^}]*min-height: 44px')

    def test_el_lugar_no_se_asigna_a_estado_yo_en_ningun_modulo(self):
        # La regla de honestidad: `estado.yo` solo lo escriben marcarYo (posición precisa o ?yo=) y quitarYo (permiso retirado o posición vieja)
        asignaciones = [(f.name, m.group(0)) for f in FRONTAL.glob('*.js') for m in re.finditer(r'estado\.yo = [^;]+;', f.read_text(encoding='utf-8'))]
        self.assertEqual(sorted(asignaciones), [('origen.js', 'estado.yo = null;'), ('origen.js', 'estado.yo = { lat, lon, simulada, precision, t: cuando };')])


HARNES_ORIGEN_295 = r"""
const fs = await import('fs'), vm = await import('vm');
const raiz = process.argv[2];
const poner = (lengua) => {
  const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? lengua : null) }, navigator: { languages: [lengua] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
  vm.createContext(ctx);
  vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(raiz + '/' + f, 'utf8')).join(''), ctx);
  globalThis.t = (k, p) => ctx.t(k, p);
};
poner('es');
const og = await import(raiz + '/origen.js');
const ce = await import(raiz + '/cerca.js');
const DONOSTIA = { lat: 43.3, lon: -1.98 }, MADRID = { lat: 40.4168, lon: -3.7038 };
const lugar = { lat: 43.301, lon: -1.98, nombre: 'Gros', origen: 'busqueda' };
const tipo = (x) => { const o = og.origenActual(x); return o.aproximada ? 'aprox' : o.fuera ? 'fuera' : o.tipo; };

// 1) Lo puro: el umbral, las lecturas y quién gana
const puro = {
  umbral: og.PRECISION_MAX_M,
  espera: og.ESPERA_GPS_MS,
  precisa: [250, 251, 0, 5000, NaN, undefined, null, '100'].map((x) => og.esPrecisa(x)),
  origenes: {
    gps: tipo({ yo: { ...DONOSTIA, precision: 20 } }),
    impreciso: tipo({ yo: null, aprox: { ...DONOSTIA, precision: 5000 } }),
    lugar: tipo({ yo: { ...DONOSTIA }, punto: lugar, modo: 'lugar' }),
    lugarTrasGps: tipo({ yo: { ...DONOSTIA }, punto: lugar, modo: 'gps' }),
    lugarYAprox: tipo({ aprox: { ...DONOSTIA, precision: 5000 }, punto: lugar, modo: 'lugar' }),
    nada: tipo({}),
    fuera: tipo({ yo: MADRID }),
    aproxFuera: tipo({ aprox: { ...MADRID, precision: 900 } }),
  },
  zona: og.origenActual({ aprox: { ...DONOSTIA, precision: 5000 } }),
  modo: { viejo: og.leerModo({ getItem: () => null }, lugar), nada: og.leerModo({ getItem: () => null }, null), gps: og.leerModo({ getItem: () => 'gps' }, lugar), raro: og.leerModo({ getItem: () => 'x' }, null) },
  textos: [300, 1240, 5000, 249.6, NaN].map(og.textoPrecision),
};
const T = 1_000_000;
const yoViejo = { ...DONOSTIA, simulada: false, t: T - og.PRECISA_VIGENTE_MS - 1 }, yoReciente = { ...DONOSTIA, simulada: false, t: T - 1000 };
puro.lecturas = {
  precisa: og.leerPosicion({ yo: null }, { ...DONOSTIA, precision: 100 }, T),
  imprecisaSinYo: og.leerPosicion({ yo: null }, { ...DONOSTIA, precision: 5000 }, T),
  imprecisaConReciente: og.leerPosicion({ yo: yoReciente }, { ...DONOSTIA, precision: 5000 }, T).yo === yoReciente,
  imprecisaConViejo: og.leerPosicion({ yo: yoViejo }, { ...DONOSTIA, precision: 5000 }, T),
  // Una imprecisa que no contiene a la precisa reciente (±500 m a 3 km de ella) la contradice: ya no es «tú»
  imprecisaLejos: og.leerPosicion({ yo: yoReciente }, { lat: DONOSTIA.lat + 0.027, lon: DONOSTIA.lon, precision: 500 }, T),
  imprecisaConEnlace: og.leerPosicion({ yo: { ...DONOSTIA, simulada: true, t: 0 } }, { ...DONOSTIA, precision: 5000 }, T).yo?.simulada,
};

// 2) Cerca con un DOM de mentira y un GPS de mentira
const mem = (inicial = {}) => { const m = { ...inicial }; return { m, getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; }, removeItem: (k) => { delete m[k]; } }; };
let els = {}, enfocados = [], avisos = [], vistas = [];
const el = (s) => (els[s] ||= { hidden: false, textContent: '', innerHTML: '', classes: new Set(), listeners: {}, dataset: {},
  classList: { toggle(c, v) { v ? els[s].classes.add(c) : els[s].classes.delete(c); }, remove(c) { els[s].classes.delete(c); }, add(c) { els[s].classes.add(c); } },
  addEventListener(e, f) { els[s].listeners[e] = f; }, getBoundingClientRect: () => ({ top: 0, bottom: 0, height: 0, width: 0 }), focus() { enfocados.push(s); },
  querySelectorAll: () => [], closest: () => null, contains: () => false });
let oyentes = {};
globalThis.addEventListener = (e, f) => (oyentes[e] ||= []).push(f);
globalThis.dispatchEvent = (ev) => (oyentes[ev.type] || []).forEach((f) => f(ev));
globalThis.CustomEvent = class { constructor(type, o) { this.type = type; this.detail = o?.detail; } };
const docOyentes = {};
globalThis.document = { querySelector: el, querySelectorAll: () => [], body: { dataset: { vista: 'cerca' } }, activeElement: null, visibilityState: 'visible',
  addEventListener: (e, f) => (docOyentes[e] ||= []).push(f) };
globalThis.window = { isSecureContext: true };
globalThis.setInterval = () => 1; globalThis.clearInterval = () => {}; globalThis.setTimeout = () => 1; globalThis.clearTimeout = () => {};
// El GPS: `vigilancias` guarda las escuchas activas; `actual` decide qué da getCurrentPosition; el permiso avisa con `change`
const gps = { actual: null, vigilancias: [], borradas: [], pedidas: 0, permiso: { state: 'prompt', oyentes: [], addEventListener(e, f) { this.oyentes.push(f); } } };
const geolocation = {
  watchPosition: (ok, err) => { gps.vigilancias.push({ ok, err }); return gps.vigilancias.length; },
  clearWatch: (id) => gps.borradas.push(id),
  getCurrentPosition: (ok, err) => { gps.pedidas++; const a = gps.actual; if (!a) return; if (a.code) err(a); else ok({ coords: a }); },   // null: aún no contesta
};
Object.defineProperty(globalThis, 'navigator', { value: { geolocation, permissions: { query: async () => gps.permiso } }, configurable: true });
const L = { latLng: (a, b) => ({ lat: a, lng: b, distanceTo: () => 0 }), latLngBounds: () => ({ extend() { return this; }, pad() { return this; } }), divIcon: (o) => o,
  circle: (ll, o) => { const c = { ll, o, circulo: true, addTo(x) { c.en = x; x.layers?.push(c); return c; }, remove() { c.quitado = true; } }; return c; },
  marker: (ll, o) => { const m = { ll, o, on() { return m; }, addTo(c) { c.layers?.push(m); return m; }, setLatLng() { return m; }, bindTooltip() { return m; }, remove() {}, getElement: () => null }; return m; } };
let vistasMapa = [];
let centroVista = { lat: 43.3, lng: -1.98 }, mapaOyentes = {}, contOyentes = {};
const MAPA = { on: (ev, f) => (mapaOyentes[ev] ||= []).push(f), getCenter: () => ({ ...centroVista }), fitBounds() {}, getZoom: () => 15,
  getContainer: () => ({ getBoundingClientRect: () => ({ top: 0, left: 0, width: 390, height: 800 }), addEventListener: (ev, f) => (contOyentes[ev] ||= []).push(f) }),
  project: (ll) => ({ x: Array.isArray(ll) ? ll[1] : ll.lng, y: Array.isArray(ll) ? ll[0] : ll.lat }), unproject: (p) => ({ lat: p.y, lng: p.x }),
  setView: (c, z) => vistasMapa.push({ lat: c.lat, lon: c.lng, z }) };
const paradas = [['a', 43.3003], ['b', 43.3006], ['c', 43.3009], ['d', 43.3012]].map(([id, lat]) => ({ id, nombre: 'Parada ' + id, grupo: 'dbus', tipo: 'bus', lat, lon: -1.98 }));
const montar = (almacen) => {
  globalThis.localStorage = almacen;
  els = {}; oyentes = {}; enfocados = []; mapaOyentes = {}; contOyentes = {}; avisos = []; vistas = []; vistasMapa = [];
  gps.vigilancias = []; gps.borradas = []; gps.pedidas = 0; gps.permiso.oyentes = []; gps.permiso.state = 'prompt';
  document.body.dataset.vista = 'cerca';
  const estado = { yo: null, yoMarker: null, capaCerca: { layers: [], clearLayers() { this.layers.length = 0; } }, cerca: null, cercaTimer: null, ubicacion: 'pendiente', cercaTitulo: null,
    todas: paradas, datos: null };
  const cerca = ce.crearCerca({ estado, tus: { ponerEstrella() {} }, L, mapa: MAPA, paradas: { salidasDe: async () => ({ lineas: [] }), abrirParadaDe() {} }, verGrupo: () => true,
    avisoBreve: (x) => avisos.push(x), cargarFavoritas() {}, pintarLista() {}, visible: () => true, etiquetaSalida: () => '', refrescoMs: 1, alSalidas() {},
    abrirVista: (v) => vistas.push(v), hayFavoritos: () => false });
  cerca.cargarCercanas(true);
  return { estado, cerca };
};
const foto = (estado) => ({ yo: !!estado.yo, aprox: estado.aprox, origen: estado.cerca?.origen ?? null, nota: el('#cerca-nota').textContent, titulo: estado.cercaTitulo?.resumen,
  lista: el('#cerca-lista').innerHTML.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' '), afinar: !el('#cerca-afinar').hidden, panel: !el('#cerca-panel').hidden,
  circulos: estado.capaCerca.layers.filter((m) => m.circulo).length + (estado.zonaAprox && !estado.zonaAprox.quitado ? 1 : 0),
  zonaEnMapa: estado.zonaAprox?.en === MAPA ? estado.zonaAprox.o.radius : null, puntos: estado.capaCerca.layers.filter((m) => m.o?.icon?.html?.includes('punto-elegido')).length });
const espera = () => new Promise((r) => setTimeout === globalThis.setTimeout ? setImmediate(r) : setImmediate(r));
const flujo = {};

// Imprecisa (5000 m): zona aproximada con su aviso y «Afinar»; llega una de 100 m y pasa a «tú» sin tocar nada
{
  const { estado, cerca } = montar(mem());
  const r1 = cerca.recibirPosicion(DONOSTIA.lat, DONOSTIA.lon, 5000);
  flujo.imprecisa = { ...foto(estado), r: r1 };
  enfocados = [];
  const pedidos = [];
  globalThis.addEventListener(og.EVENTO_DONDE, (e) => pedidos.push(e.detail.motivo));
  el('#cerca-afinar').listeners.click();
  flujo.afinar = { pedidos, ayuda: el('#cerca-afinar-ayuda').hidden ? null : el('#cerca-afinar-ayuda').textContent, foco: [...enfocados], punto: estado.puntoCerca || null };
  const r2 = cerca.recibirPosicion(DONOSTIA.lat, DONOSTIA.lon, 100);
  flujo.mejora = { ...foto(estado), r: r2 };
  // Y si después vuelve a llegar imprecisa (interior), «tú» se mantiene mientras la buena sea reciente
  cerca.recibirPosicion(DONOSTIA.lat, DONOSTIA.lon, 3000);
  flujo.vuelveImprecisa = foto(estado);
}
// Imprecisa fuera de Gipuzkoa: ni zona ni «tú»; el panel dice que está fuera
{
  const { estado, cerca } = montar(mem());
  cerca.recibirPosicion(MADRID.lat, MADRID.lon, 900);
  flujo.imprecisaFuera = foto(estado);
}
// Lugar elegido y llega un GPS preciso: sigue mandando el lugar (también con otra lectura) hasta tocar ⌖
{
  const almacen = mem();
  const { estado, cerca } = montar(almacen);
  cerca.elegirLugar(lugar);
  cerca.recibirPosicion(DONOSTIA.lat, DONOSTIA.lon, 20);
  const a = foto(estado);
  cerca.recibirPosicion(DONOSTIA.lat + 0.001, DONOSTIA.lon, 15);
  flujo.lugarConGps = { antes: a, despues: foto(estado), modo: almacen.m[og.CLAVE_MODO] };
  avisos = [];
  cerca.tocarUbicacion();
  flujo.trasBoton = { ...foto(estado), avisos: [...avisos], modo: almacen.m[og.CLAVE_MODO], lugarGuardado: JSON.parse(almacen.m[og.CLAVE_PUNTO]).nombre, vista: vistasMapa.at(-1) };
  // Al volver a abrir la app: el lugar es «último lugar» y no manda
  const otra = montar(almacen);
  flujo.alVolver = { punto: otra.estado.puntoCerca?.nombre, modo: otra.estado.modoOrigen, origen: og.origenDe(otra.estado).tipo };
}
// Un lugar guardado por una versión anterior (sin modo) manda: se eligió a mano
{
  const { estado } = montar(mem({ [og.CLAVE_PUNTO]: JSON.stringify(lugar) }));
  flujo.lugarViejo = { origen: estado.cerca?.origen, nota: el('#cerca-nota').textContent };
}
// #391: ⌖ sin posición no dice «Buscando tu ubicación…»: el botón queda ocupado (aria-busy) hasta que llega una posición o un error
{
  const { cerca } = montar(mem());
  cerca.seguirUbicacion();
  await espera();
  avisos = [];
  el('#btn-ubicacion').ariaBusy = null;
  cerca.tocarUbicacion();
  const buscando = { ocupado: el('#btn-ubicacion').ariaBusy, avisos: [...avisos] };
  gps.vigilancias.at(-1).ok({ coords: { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 20 }, timestamp: Date.now() });
  const llega = el('#btn-ubicacion').ariaBusy;
  cerca.tocarUbicacion();             // con posición: va a ella, sin buscar
  const conPosicion = el('#btn-ubicacion').ariaBusy;
  flujo.ocupado = { buscando, llega, conPosicion };
}
{
  const { cerca } = montar(mem());
  cerca.seguirUbicacion();
  await espera();
  cerca.tocarUbicacion();
  gps.vigilancias.at(-1).err({ code: 1 });
  flujo.ocupadoError = el('#btn-ubicacion').ariaBusy;
}
// #391 (revisor): cualquier respuesta del navegador suelta ⌖ al momento, también la de getCurrentPosition con la escucha ya activa (la
// posición no cambia y watchPosition no vuelve a llamar) y sin geolocalización; mientras busca, el lector oye «Buscando tu ubicación…»
{
  const estadoBoton = () => ({ ocupado: el('#btn-ubicacion').ariaBusy ?? null, oido: el('#ubicacion-oido').textContent });
  const { cerca } = montar(mem());
  cerca.seguirUbicacion();
  await espera();
  gps.vigilancias.at(-1).ok({ coords: { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 3000 }, timestamp: Date.now() });
  gps.actual = null;                  // el navegador aún no contesta
  cerca.tocarUbicacion();
  const buscando = estadoBoton();
  gps.actual = { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 3000 };
  cerca.tocarUbicacion();             // aproximada, con la escucha activa: solo contesta getCurrentPosition
  const aproximada = estadoBoton();
  gps.actual = { code: 2 };
  cerca.tocarUbicacion();
  const error = estadoBoton();
  globalThis.window.isSecureContext = false;
  cerca.tocarUbicacion();
  const sinGeo = estadoBoton();
  globalThis.window.isSecureContext = true;
  gps.actual = null;
  flujo.respuestas = { buscando, aproximada, error, sinGeo };
}
// Denegar y conceder sin recargar: ⌖ vuelve a pedir; al conceder, la escucha vuelve a empezar y la posición precisa centra y avisa
{
  const { estado, cerca } = montar(mem());
  cerca.seguirUbicacion();
  await espera();
  gps.vigilancias[0].err({ code: 1 });
  const denegada = { u: estado.ubicacion, nota: el('#cerca-nota').textContent };
  gps.actual = { code: 1 };
  avisos = [];
  cerca.tocarUbicacion();
  const tocarDenegada = { pedidas: gps.pedidas, avisos: [...avisos], vigilancias: gps.vigilancias.length };
  // La persona da el permiso en los ajustes: llega `change` y la app vuelve a escuchar (sin recargar)
  gps.permiso.state = 'granted';
  gps.permiso.oyentes.forEach((f) => f());
  const trasConceder = { u: estado.ubicacion, vigilancias: gps.vigilancias.length, borradas: gps.borradas.length };
  avisos = [];
  gps.vigilancias.at(-1).ok({ coords: { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 30 } });
  const llega = { ...foto(estado), avisos: [...avisos] };
  // Y ⌖ ya centra
  vistasMapa = [];
  cerca.tocarUbicacion();
  flujo.conceder = { denegada, tocarDenegada, trasConceder, llega, centra: vistasMapa.at(-1) };
}
// Sin evento `change` (algunos navegadores): ⌖ tras conceder pide otra vez y centra
{
  const { estado, cerca } = montar(mem());
  cerca.seguirUbicacion();
  await espera();
  gps.vigilancias[0].err({ code: 1 });
  gps.actual = { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 40 };
  vistasMapa = [];
  cerca.tocarUbicacion();
  flujo.botonTrasConceder = { yo: !!estado.yo, u: estado.ubicacion, vista: vistasMapa.at(-1), origen: estado.cerca?.origen };
}
// ⌖ con una posición imprecisa: el mapa va a la zona a zoom 13 y lo dice; sin punto de «tú»
{
  const { estado, cerca } = montar(mem());
  document.body.dataset.vista = 'mapa';
  gps.actual = { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 4000 };
  avisos = [];
  cerca.tocarUbicacion();
  flujo.botonImpreciso = { yo: !!estado.yo, marca: !!estado.yoMarker, vista: vistasMapa.at(-1), avisos: [...avisos], zonaEnMapa: foto(estado).zonaEnMapa };
}
// Tres vueltas de revisión (#322, #329): el centro del mapa no es una elección. Con ±5 km, tras «Afinar», arrastrar, acercar, flechas, cambiar de
// pestaña o un setView de la app, en cualquier orden y con cualquier tiempo, no aparece ningún control que acepte el centro ni un lugar elegido;
// y si alguien atiende «¿Dónde estás?» (el selector de #296), «Afinar» no enseña la ayuda. Una posición precisa después sustituye a la zona
{
  const relojAntes = Date.now;
  let ahora = 1e6;
  Date.now = () => ahora;
  const { estado, cerca } = montar(mem());
  cerca.recibirPosicion(DONOSTIA.lat, DONOSTIA.lon, 5000);
  const disparar = (ev, e) => (contOyentes[ev] || []).forEach((f) => f(e));
  const mapaEv = (ev) => (mapaOyentes[ev] || []).forEach((f) => f());
  const gestos = {
    arrastrar: () => { disparar('pointerdown', {}); mapaEv('movestart'); mapaEv('dragstart'); centroVista = { lat: 43.31, lng: -1.98 }; mapaEv('moveend'); },
    flechas: () => { disparar('keydown', { key: 'ArrowUp' }); mapaEv('movestart'); centroVista = { lat: 43.305, lng: -1.98 }; mapaEv('moveend'); },
    acercar: () => { disparar('wheel', { deltaY: -100 }); mapaEv('zoomstart'); mapaEv('moveend'); },
    pestana: () => { document.body.dataset.vista = 'mapa'; document.body.dataset.vista = 'cerca'; cerca.cargarCercanas(true); },
    app: () => { MAPA.setView({ lat: 43.3184, lng: -1.98 }, 13); mapaEv('movestart'); centroVista = { lat: 43.3184, lng: -1.98 }; mapaEv('moveend'); },
    esperar: () => { ahora += 5000; },
  };
  const ordenes = [['arrastrar', 'app', 'pestana'], ['app', 'arrastrar'], ['pestana', 'esperar', 'flechas', 'arrastrar'], ['acercar', 'arrastrar', 'esperar', 'app']];
  const caja = { '#cerca-afinar': '#cerca-panel', '#cerca-ver-fav': '#cerca-panel' };
  const visibles = () => Object.keys(caja).filter((id) => !el(id).hidden && !el(caja[id]).hidden);
  const tras = [];
  for (const orden of ordenes) {
    el('#cerca-afinar').listeners.click();
    for (const g of orden) {
      gestos[g]();
      tras.push({ orden: orden.join('>'), tras: g, punto: estado.puntoCerca || null, aproximada: !!og.origenDe(estado).aproximada, visibles: visibles() });
    }
  }
  const atendido = [];
  const atender = (e) => { e.detail.atendido = true; atendido.push(e.detail.motivo); };
  globalThis.addEventListener(og.EVENTO_DONDE, atender);
  el('#cerca-afinar-ayuda').hidden = true;
  el('#cerca-afinar').listeners.click();
  const conSelector = { atendido: [...atendido], ayuda: !el('#cerca-afinar-ayuda').hidden };
  oyentes[og.EVENTO_DONDE] = (oyentes[og.EVENTO_DONDE] || []).filter((f) => f !== atender);
  cerca.recibirPosicion(DONOSTIA.lat, DONOSTIA.lon, 40);
  flujo.centroNuncaElige = { tras, conSelector, despues: foto(estado) };
  Date.now = relojAntes;
  centroVista = { lat: 43.3, lng: -1.98 };
}
// #322: con «Gros» elegido, ⌖ sin permiso deja el lugar (y su lista) y avisa; también al volver a abrir la app
{
  const almacen = mem();
  const { estado, cerca } = montar(almacen);
  cerca.elegirLugar(lugar);
  const antes = foto(estado);
  gps.actual = { code: 1 };
  avisos = [];
  cerca.tocarUbicacion();
  const despues = { ...foto(estado), avisos: [...avisos], modo: almacen.m[og.CLAVE_MODO] };
  const otra = montar(almacen);
  flujo.lugarYBotonDenegado = { antes, despues, alVolver: { origen: og.origenDe(otra.estado).tipo, nota: el('#cerca-nota').textContent } };
}
// #322: con «Gros» elegido, ⌖ con una de ±5 km deja el lugar (no la zona aproximada); al llegar una precisa por la escucha, manda el GPS y lo dice
{
  const almacen = mem();
  const { estado, cerca } = montar(almacen);
  cerca.seguirUbicacion();
  await espera();
  cerca.elegirLugar(lugar);
  gps.actual = { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 5000 };
  vistasMapa = [];
  avisos = [];
  cerca.tocarUbicacion();
  const imprecisa = { ...foto(estado), modo: almacen.m[og.CLAVE_MODO], aproximada: !!og.origenDe(estado).aproximada, mueve: vistasMapa.length, avisos: [...avisos] };
  avisos = [];
  gps.vigilancias.at(-1).ok({ coords: { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 30 } });
  flujo.lugarYBotonImpreciso = { imprecisa, precisa: { ...foto(estado), avisos: [...avisos], modo: almacen.m[og.CLAVE_MODO] } };
}
// Un «no» cancela el ⌖: una precisa que llegue después no quita el lugar elegido
{
  const almacen = mem();
  const { estado, cerca } = montar(almacen);
  cerca.seguirUbicacion();
  await espera();
  cerca.elegirLugar(lugar);
  gps.actual = { code: 1 };
  cerca.tocarUbicacion();
  gps.vigilancias.at(-1).ok({ coords: { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 30 } });
  flujo.denegarYLuegoPrecisa = { origen: estado.cerca?.origen, modo: almacen.m[og.CLAVE_MODO] };
}
// La regla de ⌖ frente al lugar (estratega, vuelta 3 de #322): un reloj falso de recepción y 13 casos. Cada uno da el modo, el origen,
// la pregunta pendiente, los avisos y las claves guardadas
const relojReal = Date.now;
let reloj = 0;
Date.now = () => reloj;
const EGIA = { lat: 43.315, lon: -1.97, nombre: 'Egia', origen: 'busqueda' };
const lee = (m, lat, lon, accuracy) => gps.vigilancias.at(-1).ok({ coords: { latitude: lat, longitude: lon, accuracy } });
const regla = {};
async function caso(nombre, pasos, { conLugar = true } = {}) {
  reloj = 1_000_000_000_000;
  const almacen = mem();
  const m = montar(almacen);
  m.almacen = almacen;
  m.cerca.seguirUbicacion();
  await espera();
  if (conLugar) m.cerca.elegirLugar(lugar);
  avisos = [];
  gps.actual = null;
  const pasar = (ms) => { reloj += ms; };
  await pasos({ ...m, pasar, precisa: () => lee(m, DONOSTIA.lat, DONOSTIA.lon, 100), imprecisa: () => lee(m, DONOSTIA.lat, DONOSTIA.lon, 5000) });
  const o = og.origenDe(m.estado);
  regla[nombre] = { modo: m.estado.modoOrigen, origen: o.tipo, aproximada: !!o.aproximada, nombre: o.tipo === 'lugar' ? o.nombre : null,
    pendiente: m.estado.gpsPendienteHasta ?? null, ahora: avisos.filter((x) => x === 'Ahora usamos tu ubicación').length, avisos: [...avisos],
    claves: Object.keys(almacen.m).sort() };
}
// 1) La del revisor: lugar A → ⌖ → ±5 km → elegir B → ±100 m ⇒ manda B
await caso('elegirOtro', async ({ cerca, imprecisa, precisa, pasar }) => {
  cerca.tocarUbicacion(); imprecisa(); pasar(2000); cerca.elegirLugar(EGIA); pasar(2000); precisa(); });
// 2) Igual, pero solo abriendo «¿Dónde estás?» ⇒ sigue A
await caso('abrirSelector', async ({ cerca, imprecisa, precisa, pasar }) => {
  cerca.tocarUbicacion(); imprecisa(); pasar(2000);
  globalThis.dispatchEvent(new CustomEvent(og.EVENTO_DONDE, { detail: { motivo: 'afinar' } })); pasar(2000); precisa(); });
// 3) ±5 km y a los 5 s ±100 m ⇒ GPS, con «Ahora usamos tu ubicación» una sola vez
await caso('cumple', async ({ cerca, imprecisa, precisa, pasar }) => { cerca.tocarUbicacion(); imprecisa(); pasar(5000); precisa(); pasar(1000); precisa(); });
// 4) ±100 m a los 31 s ⇒ sigue el lugar
await caso('vencido', async ({ cerca, precisa, pasar }) => { cerca.tocarUbicacion(); pasar(31000); precisa(); });
// 5) Error 3 de la petición de ⌖ y ±100 m a los 12 s ⇒ sigue el lugar
await caso('errorPeticion', async ({ cerca, precisa, pasar }) => { gps.actual = { code: 3 }; cerca.tocarUbicacion(); pasar(12000); precisa(); });
// 6) Error 2 de la escucha de fondo y ±100 m a los 5 s ⇒ GPS
await caso('errorEscucha', async ({ cerca, precisa, pasar }) => { cerca.tocarUbicacion(); gps.vigilancias.at(-1).err({ code: 2 }); pasar(5000); precisa(); });
// 7) «No» del navegador, después se concede el permiso y llega ±100 m ⇒ sigue el lugar
await caso('denegarConceder', async ({ cerca, precisa, pasar }) => {
  gps.actual = { code: 1 }; cerca.tocarUbicacion(); gps.permiso.state = 'granted'; gps.permiso.oyentes.forEach((f) => f()); pasar(3000); precisa(); });
// 8) ⌖ a 0 s y otra vez a 25 s; ±100 m a 40 s ⇒ GPS (el plazo se reinicia)
await caso('reinicia', async ({ cerca, precisa, pasar }) => { cerca.tocarUbicacion(); pasar(25000); cerca.tocarUbicacion(); pasar(15000); precisa(); });
// 9) Precisa fuera de Gipuzkoa ⇒ sigue el lugar (nunca «ninguno») y la pregunta muere
await caso('fuera', async ({ cerca, pasar }) => { cerca.tocarUbicacion(); pasar(3000); lee(null, MADRID.lat, MADRID.lon, 20); });
// 10) Con una precisa ya conocida, ⌖ ⇒ GPS al momento, sin pregunta
await caso('yaPrecisa', async ({ cerca, precisa }) => { precisa(); avisos = []; cerca.tocarUbicacion(); });
// 11) Sin lugar: ⌖ con ±5 km ⇒ zona aproximada, modo gps, sin pregunta; al elegir un lugar ⇒ modo lugar
await caso('sinLugar', async ({ cerca, estado }) => {
  gps.actual = { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 5000 }; cerca.tocarUbicacion();
  regla.sinLugarAntes = { modo: estado.modoOrigen, aproximada: !!og.origenDe(estado).aproximada, pendiente: estado.gpsPendienteHasta ?? null };
  cerca.elegirLugar(EGIA); }, { conLugar: false });
// 12) ⌖ y se vuelve a abrir la app con el mismo almacén: ±100 m ⇒ sigue el lugar; nada de la pregunta se guarda
{
  reloj = 1_000_000_000_000;
  const almacen = mem();
  const m = montar(almacen);
  m.cerca.elegirLugar(lugar);
  gps.actual = null;
  m.cerca.tocarUbicacion();
  const claves = Object.keys(almacen.m).sort();
  const otra = montar(almacen);
  otra.cerca.seguirUbicacion();
  await espera();
  reloj += 2000;
  lee(null, DONOSTIA.lat, DONOSTIA.lon, 100);
  regla.recarga = { claves, modo: otra.estado.modoOrigen, origen: og.origenDe(otra.estado).tipo, pendiente: otra.estado.gpsPendienteHasta ?? null };
}
// 13) Lugar sin tocar ⌖ y llega ±100 m ⇒ sigue el lugar (condición del director)
await caso('sinBoton', async ({ precisa }) => { precisa(); });
Date.now = relojReal;
flujo.regla = regla;
// #422: «activada una vez, activada siempre». Cerrar y abrir la app (montar otra vez con el mismo almacén) con el permiso en `prompt` (Safari
// de iOS en cada visita) o sin API de permisos: se escucha el GPS sin tocar nada y llega tu posición. Sin haberla activado, nadie pregunta;
// con `denied` o un «no», no se insiste y se olvida
{
  const MARCA = 'plataforma.ubicacion.activada';
  const permisos = globalThis.navigator.permissions;
  const abrir = async (almacen, permiso) => {
    const { estado, cerca } = montar(almacen);
    gps.permiso.state = permiso;
    globalThis.navigator.permissions = permiso === null ? undefined : permisos;
    await cerca.arrancar();
    await espera();
    globalThis.navigator.permissions = permisos;
    return { estado, escucha: gps.vigilancias.length, u: estado.ubicacion };
  };
  const llegar = (estado) => { gps.vigilancias.at(-1)?.ok({ coords: { latitude: DONOSTIA.lat, longitude: DONOSTIA.lon, accuracy: 20 } }); return !!estado.yo; };
  const almacen = mem();
  const primera = await abrir(almacen, 'granted');
  const r = { primera: { escucha: primera.escucha, yo: llegar(primera.estado), marca: almacen.m[MARCA] === JSON.stringify('si') } };
  for (const permiso of ['prompt', null]) {
    const otra = await abrir(almacen, permiso);
    r[String(permiso)] = { escucha: otra.escucha, u: otra.u, yo: llegar(otra.estado) };
  }
  const nueva = await abrir(mem(), 'prompt');
  r.sinActivar = { escucha: nueva.escucha, u: nueva.u };
  const denegada = await abrir(almacen, 'denied');
  r.denegada = { escucha: denegada.escucha, u: denegada.u, marca: almacen.m[MARCA] === JSON.stringify('si') };
  const otro = mem();
  await abrir(otro, 'granted').then(({ estado }) => llegar(estado));
  const no = await abrir(otro, 'prompt');
  gps.vigilancias.at(-1)?.err({ code: 1 });
  const trasNo = await abrir(otro, 'prompt');
  r.trasNo = { u: no.estado.ubicacion, marca: otro.m[MARCA] === JSON.stringify('si'), escucha: trasNo.escucha, uDespues: trasNo.u };
  // Quien la activó antes de #422 (modo «gps» guardado por ⌖ o «Usar mi ubicación»): cuenta como activada, sin volver a tocar nada. Un lugar
  // elegido (modo «lugar») no; y tras un «no» del sistema, tampoco vuelve a contar el modo de antes
  const deAntes = mem({ 'plataforma.origen.modo': 'gps' });
  const sembrada = await abrir(deAntes, 'prompt');
  r.deAntes = { escucha: sembrada.escucha, u: sembrada.u, yo: llegar(sembrada.estado), marca: deAntes.m[MARCA] === JSON.stringify('si') };
  const elegido = await abrir(mem({ 'plataforma.origen.modo': 'lugar', 'plataforma.cerca.punto': JSON.stringify({ lat: 43.31, lon: -1.98, nombre: 'Gros', origen: 'mapa' }) }), 'prompt');
  r.lugarElegido = { escucha: elegido.escucha };
  const deAntesNo = mem({ 'plataforma.origen.modo': 'gps' });
  await abrir(deAntesNo, 'prompt');
  gps.vigilancias.at(-1)?.err({ code: 1 });
  r.deAntesTrasNo = { escucha: (await abrir(deAntesNo, 'prompt')).escucha };
  r.puro = { simulada: og.activadaAntes?.(mem({ 'plataforma.origen.modo': 'gps' }), { yo: { simulada: true } }) ?? null,
    nada: og.activadaAntes?.(mem(), {}) ?? null };
  flujo.recordada = r;
}
const lenguas = {};
for (const l of ['eu', 'en']) {
  poner(l);
  lenguas[l] = { aviso: t('Ubicación aproximada, paradas de tu zona'), aprox: t('Ubicación aproximada'), avisoViaje: t('Salida aproximada'), corto: t('≈ Tu zona'), afinar: t('Afinar'), ayuda: t('Para afinar, activa la ubicación precisa del móvil.'), ahora: t('Ahora usamos tu ubicación'),
    titulo: ce.tituloCerca(og.origenActual({ aprox: { ...DONOSTIA, precision: 5000 } }), 3, 'ok').resumen, zona: ce.nombreLugar({ origen: 'aprox', nombre: 'Zona aproximada' }) };
}
console.log(JSON.stringify({ puro, flujo, lenguas }));
"""


class TestReglaBotonFrenteAlLugar322(unittest.TestCase):
    """Vuelta 3 de #322 (regla del estratega, regla de las dos vueltas): ⌖ con un lugar que manda es una pregunta con plazo
    (`ESPERA_GPS_MS`, 30 s, reloj de recepción). Se cumple con una posición precisa en Gipuzkoa a tiempo; muere con cualquier elección,
    al abrir el selector, con un «no», con un error de la propia petición, al vencer o al recargar. Nunca se guarda."""

    @property
    def r(self):
        return TestOrigenUnico295().s['flujo']['regla']

    def sigue(self, nombre, lugar='Gros'):
        x = self.r[nombre]
        self.assertEqual((x['modo'], x['origen'], x['nombre'], x['pendiente']), ('lugar', 'lugar', lugar, None), f'{nombre}: {x}')
        self.assertEqual(x['ahora'], 0, f'{nombre}: sin «Ahora usamos tu ubicación»')

    def gps(self, nombre):
        x = self.r[nombre]
        self.assertEqual((x['modo'], x['origen'], x['pendiente']), ('gps', 'gps', None), f'{nombre}: {x}')
        self.assertEqual(x['ahora'], 1, f'{nombre}: «Ahora usamos tu ubicación» una sola vez ({x["avisos"]})')

    def test_el_plazo_es_una_constante_de_30_s(self):
        self.assertEqual(TestOrigenUnico295().s['puro']['espera'], 30000)

    def test_01_elegir_otro_lugar_cancela_la_pregunta(self):
        self.sigue('elegirOtro', 'Egia')

    def test_02_abrir_el_selector_cancela_la_pregunta(self):
        self.sigue('abrirSelector')

    def test_03_una_precisa_a_tiempo_la_cumple_y_avisa_una_vez(self):
        self.gps('cumple')

    def test_04_una_precisa_a_los_31_s_ya_no_cambia_el_lugar(self):
        self.sigue('vencido')

    def test_05_un_error_de_la_peticion_cancela_la_pregunta(self):
        self.sigue('errorPeticion')
        self.assertIn('No se pudo obtener la ubicación. Vuelve a intentarlo en unos segundos.', self.r['errorPeticion']['avisos'])

    def test_06_un_error_de_la_escucha_de_fondo_no_la_cancela(self):
        self.gps('errorEscucha')

    def test_07_un_no_la_cancela_aunque_despues_se_conceda(self):
        self.sigue('denegarConceder')
        # #368 (2): el «no» lo explica la nota con los pasos (centrar.js), no un aviso breve aparte
        self.assertNotIn('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.', self.r['denegarConceder']['avisos'])

    def test_08_otro_toque_reinicia_el_plazo(self):
        self.gps('reinicia')

    def test_09_una_precisa_fuera_de_gipuzkoa_no_quita_el_lugar(self):
        self.sigue('fuera')

    def test_10_con_una_precisa_conocida_el_cambio_es_inmediato(self):
        self.gps('yaPrecisa')

    def test_11_sin_lugar_no_hay_pregunta(self):
        self.assertEqual(self.r['sinLugarAntes'], {'modo': 'gps', 'aproximada': True, 'pendiente': None})
        x = self.r['sinLugar']
        self.assertEqual((x['modo'], x['origen'], x['nombre']), ('lugar', 'lugar', 'Egia'))

    def test_12_al_volver_a_abrir_la_pregunta_no_sigue_ni_se_guarda(self):
        x = self.r['recarga']
        self.assertEqual(x['claves'], ['plataforma.cerca.punto', 'plataforma.origen.modo'], 'solo el lugar y el modo se guardan')
        self.assertEqual((x['modo'], x['origen'], x['pendiente']), ('lugar', 'lugar', None))

    def test_13_sin_tocar_el_boton_una_precisa_no_quita_el_lugar(self):
        self.sigue('sinBoton')


class TestOrigenUnico295(unittest.TestCase):
    """#295 (A1): un solo origen para toda la app. Una posición con más de 250 m de error no es «tú»: es la zona aproximada, con aviso
    y «Afinar», y se sigue escuchando; lo elegido a mano manda sobre el GPS hasta tocar ⌖; ⌖ siempre vuelve a pedir y la app reacciona
    al permiso concedido sin recargar."""

    _salida = None

    @property
    def s(self):
        if TestOrigenUnico295._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar origen.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'origen.mjs'
                guion.write_text(HARNES_ORIGEN_295, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestOrigenUnico295._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestOrigenUnico295._salida

    def test_el_boton_de_ubicacion_queda_ocupado_mientras_busca_sin_aviso_de_texto(self):
        o = self.s['flujo']['ocupado']
        self.assertEqual(o['buscando'], {'ocupado': 'true', 'avisos': []}, '#391: sin «Buscando tu ubicación…»; el botón, ocupado')
        self.assertIsNone(o['llega'], 'al llegar la posición deja de estar ocupado')
        self.assertIsNone(o['conPosicion'], 'con posición, ⌖ va a ella sin buscar')
        self.assertIsNone(self.s['flujo']['ocupadoError'], 'un error también lo suelta')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('#btn-ubicacion[aria-busy="true"] svg { animation:', css, 'un pulso mientras busca')
        self.assertRegex(css, r'prefers-reduced-motion: reduce\) \{ #btn-ubicacion\[aria-busy="true"\] svg \{ animation: none')

    def test_cualquier_respuesta_del_navegador_suelta_el_boton_al_momento(self):
        r = self.s['flujo']['respuestas']
        self.assertEqual(r['buscando']['ocupado'], 'true')
        self.assertIsNone(r['aproximada']['ocupado'], 'la respuesta de getCurrentPosition (aproximada, escucha activa) lo suelta sin esperar 20 s')
        self.assertIsNone(r['error']['ocupado'], 'un error de getCurrentPosition lo suelta')
        self.assertIsNone(r['sinGeo']['ocupado'], 'sin geolocalización (página no segura) lo suelta al decirlo')

    def test_mientras_busca_el_lector_oye_buscando_tu_ubicacion(self):
        r = self.s['flujo']['respuestas']
        self.assertEqual(r['buscando']['oido'], 'Buscando tu ubicación…', 'aria-busy en un botón no se anuncia: región viva, solo para el lector')
        self.assertEqual([r[k]['oido'] for k in ('aproximada', 'error', 'sinGeo')], ['', '', ''], 'con la respuesta, se calla')
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<p class="sr" id="ubicacion-oido" role="status" aria-live="polite"></p>', html, 'la región viva está siempre en el documento')

    def test_el_umbral_es_una_sola_constante_de_250_m(self):
        self.assertEqual(self.s['puro']['umbral'], 250)
        self.assertEqual(self.s['puro']['precisa'], [True, False, True, False, False, False, False, False],
                         '250 vale, 251 no; sin precisión conocida no se afirma que eres tú')
        js = '\n'.join(f.read_text(encoding='utf-8') for f in FRONTAL.glob('*.js'))
        self.assertEqual(len(re.findall(r'\b250\b', (FRONTAL / 'origen.js').read_text(encoding='utf-8'))), 1, 'el umbral se escribe una sola vez')
        self.assertNotRegex(js.replace((FRONTAL / 'origen.js').read_text(encoding='utf-8'), ''), r'accuracy\s*[<>]=?\s*\d', 'nadie compara la precisión por su cuenta')

    def test_origen_actual_en_cada_caso(self):
        self.assertEqual(self.s['puro']['origenes'], {'gps': 'gps', 'impreciso': 'aprox', 'lugar': 'lugar', 'lugarTrasGps': 'gps', 'lugarYAprox': 'lugar',
                                                      'nada': 'ninguno', 'fuera': 'fuera', 'aproxFuera': 'fuera'})
        z = self.s['puro']['zona']
        self.assertEqual((z['tipo'], z['aproximada'], z['precision'], z['origen']), ('lugar', True, 5000, 'aprox'), 'la zona aproximada es un lugar: nunca «tú»')
        self.assertEqual(self.s['puro']['modo'], {'viejo': 'lugar', 'nada': None, 'gps': 'gps', 'raro': None}, 'un lugar guardado sin modo se eligió a mano: manda')
        self.assertEqual(self.s['puro']['textos'], ['300 m', '1 km', '5 km', '250 m', '?'])

    def test_una_lectura_imprecisa_no_es_tu_ni_borra_una_precisa_reciente(self):
        lx = self.s['puro']['lecturas']
        self.assertEqual((lx['precisa']['yo']['precision'], lx['precisa']['aprox']), (100, None))
        self.assertEqual((lx['imprecisaSinYo']['yo'], lx['imprecisaSinYo']['aprox']['precision']), (None, 5000))
        self.assertTrue(lx['imprecisaConReciente'], 'el GPS va y viene en interior: la buena de hace 1 s se queda')
        self.assertIsNone(lx['imprecisaConViejo']['yo'], 'una buena de hace más de 2 min ya no es «tú»')
        self.assertTrue(lx['imprecisaConEnlace'], 'el punto de ?yo= manda')

    def test_una_imprecisa_que_no_contiene_a_la_precisa_la_sustituye(self):
        lx = self.s['puro']['lecturas']['imprecisaLejos']
        self.assertIsNone(lx['yo'], 'a 3 km con ±500 m, la precisa de antes ya no vale')
        self.assertEqual(lx['aprox']['precision'], 500)

    def test_boton_sin_permiso_con_un_lugar_lo_conserva_y_avisa(self):
        f = self.s['flujo']['lugarYBotonDenegado']
        self.assertEqual(f['antes']['origen'], 'lugar')
        d = f['despues']
        self.assertEqual((d['origen'], d['modo'], d['nota']), ('lugar', 'lugar', f['antes']['nota']), '⌖ denegado no deja Cerca vacía (#322)')
        self.assertEqual(d['puntos'], 1)
        self.assertNotIn('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.', d['avisos'], '#368 (2): el «no» lo explica la nota con los pasos')
        self.assertEqual(f['alVolver']['origen'], 'lugar', 'y al volver a abrir la app sigue el lugar')
        self.assertEqual(f['alVolver']['nota'], f['antes']['nota'])

    def test_boton_impreciso_con_un_lugar_lo_conserva_hasta_una_precisa(self):
        f = self.s['flujo']['lugarYBotonImpreciso']
        i = f['imprecisa']
        self.assertEqual((i['origen'], i['aproximada'], i['modo'], i['circulos'], i['puntos']), ('lugar', False, 'lugar', 0, 1),
                         'con ±5 km manda «Gros», no la zona aproximada (#322)')
        p = f['precisa']
        self.assertEqual((p['origen'], p['modo'], p['yo']), ('gps', 'gps', True))
        self.assertIn('Ahora usamos tu ubicación', p['avisos'])
        self.assertEqual(self.s['flujo']['denegarYLuegoPrecisa'], {'origen': 'lugar', 'modo': 'lugar'},
                         'un «no» cancela el ⌖: una precisa posterior no cambia el lugar sin pedirlo')

    def test_con_5000_m_cerca_ensena_la_zona_aproximada_con_aviso_y_afinar(self):
        f = self.s['flujo']['imprecisa']
        self.assertFalse(f['yo'], 'una posición de ±5 km nunca pasa a estado.yo')
        self.assertEqual(f['origen'], 'lugar')
        self.assertEqual(f['nota'], 'Ubicación aproximada, paradas de tu zona', '#368: sin «±5 km» ni metros en Cerca; «Afinar» va debajo')
        self.assertEqual(f['titulo'], '4 paradas cerca de tu zona aproximada')
        for texto in (f['nota'], f['titulo'], f['lista']):
            self.assertNotIn('de ti', texto)
            self.assertNotIn('min a pie', texto)
        self.assertTrue(f['afinar'] and f['panel'])
        self.assertEqual((f['circulos'], f['puntos']), (1, 0), 'la zona es un círculo del tamaño del error, no un punto')
        sin_retirados_386(self, 'con la zona aproximada, «Afinar» y la píldora «Seleccionar en el mapa»; ningún botón de cambiar de lugar')
        a = self.s['flujo']['afinar']
        self.assertEqual(a['pedidos'], ['afinar'], '«Afinar» abre «¿Dónde estás?» (garaiz:donde)')
        self.assertEqual(a['ayuda'], 'Para afinar, activa la ubicación precisa del móvil.', 'sin selector que lo atienda, dice cómo afinar')
        self.assertEqual(a['foco'], ['#cerca-afinar-ayuda'], 'el foco va a la explicación de cómo afinar')

    def test_al_llegar_una_de_100_m_pasa_a_tu_sin_tocar_nada(self):
        f = self.s['flujo']['mejora']
        self.assertTrue(f['yo'])
        self.assertIsNone(f['aprox'])
        self.assertEqual(f['origen'], 'gps')
        self.assertTrue(f['nota'].startswith('Cerca de ti'), f['nota'])
        self.assertIn('min a pie', f['lista'])
        self.assertFalse(f['afinar'] or f['panel'])
        self.assertEqual(f['circulos'], 0)
        self.assertTrue(f['r']['primeraPrecisa'])
        self.assertEqual(self.s['flujo']['vuelveImprecisa']['origen'], 'gps')

    def test_imprecisa_fuera_de_gipuzkoa_es_fuera(self):
        f = self.s['flujo']['imprecisaFuera']
        self.assertFalse(f['yo'])
        self.assertIsNone(f['origen'])
        self.assertTrue(f['nota'].startswith('Estás fuera de Gipuzkoa'), f['nota'])

    def test_con_lugar_elegido_y_gps_preciso_manda_el_lugar_hasta_tocar_el_boton(self):
        f = self.s['flujo']['lugarConGps']
        for x in (f['antes'], f['despues']):
            self.assertTrue(x['yo'], 'el GPS preciso sí se guarda (y se ve en el mapa)')
            self.assertEqual(x['origen'], 'lugar')
            self.assertEqual(x['nota'], 'Cerca de Gros', '#349: sin «· a menos de 1 km»; la nota solo la oye el lector')
        self.assertEqual(f['modo'], 'lugar')
        sin_retirados_386(self, 'con el lugar mandando, volver a tu posición es el botón de ubicación del mapa, no «Usar mi ubicación» (#386)')
        b = self.s['flujo']['trasBoton']
        self.assertEqual(b['origen'], 'gps')
        self.assertTrue(b['nota'].startswith('Cerca de ti'))
        self.assertIn('Ahora usamos tu ubicación', b['avisos'])
        self.assertEqual((b['modo'], b['lugarGuardado']), ('gps', 'Gros'), 'el lugar queda como «último lugar», solo en el móvil')
        self.assertEqual(b['vista']['z'], 17, '⌖ te centra a zoom de calle')
        self.assertEqual(self.s['flujo']['alVolver'], {'punto': 'Gros', 'modo': 'gps', 'origen': 'ninguno'})

    def test_un_lugar_guardado_por_una_version_anterior_manda(self):
        self.assertEqual(self.s['flujo']['lugarViejo']['origen'], 'lugar')

    def test_tras_denegar_y_conceder_el_boton_centra_sin_recargar(self):
        c = self.s['flujo']['conceder']
        self.assertEqual(c['denegada']['u'], 'denegada')
        self.assertIn('No tenemos permiso', c['denegada']['nota'])
        self.assertEqual(c['tocarDenegada']['pedidas'], 1, '⌖ vuelve a pedir la ubicación aunque se denegara')
        self.assertNotIn('Ubicación desactivada: actívala en el navegador para centrar el mapa en ti.', c['tocarDenegada']['avisos'], '#368 (2): el «no» lo explica la nota con los pasos')
        self.assertEqual(c['trasConceder']['u'], 'pendiente')
        self.assertGreater(c['trasConceder']['vigilancias'], c['tocarDenegada']['vigilancias'], 'al conceder, la escucha vuelve a empezar')
        self.assertTrue(c['llega']['yo'])
        self.assertEqual(c['llega']['origen'], 'gps')
        self.assertIn('Ahora usamos tu ubicación', c['llega']['avisos'])
        self.assertEqual((round(c['centra']['lat'], 2), c['centra']['z']), (43.3, 17))
        b = self.s['flujo']['botonTrasConceder']
        self.assertEqual((b['yo'], b['u'], b['origen'], b['vista']['z']), (True, 'ok', 'gps', 17), 'sin evento change, ⌖ basta')

    def test_el_boton_con_posicion_imprecisa_va_a_la_zona_sin_tu_punto(self):
        b = self.s['flujo']['botonImpreciso']
        self.assertFalse(b['yo'] or b['marca'])
        self.assertEqual(b['vista']['z'], 13)

    def test_boton_impreciso_en_mapa_dibuja_la_zona_y_el_aviso_no_pide_sin_dar_la_forma(self):
        b = self.s['flujo']['botonImpreciso']
        self.assertEqual(b['zonaEnMapa'], 4000, 'en Mapa, el círculo de ±4 km está en el mapa, no solo en la capa de Cerca (B1 del probador)')
        self.assertIn('Tu ubicación es aproximada (±4 km).', b['avisos'])
        self.assertFalse([x for x in b['avisos'] if 'Dinos' in x], 'un aviso sin botón no pide «dinos dónde estás»')

    def test_boton_impreciso_con_un_lugar_no_mueve_el_mapa(self):
        i = self.s['flujo']['lugarYBotonImpreciso']['imprecisa']
        self.assertEqual(i['mueve'], 0, 'con un lugar que manda, ⌖ con ±5 km no lleva el mapa a la zona vacía (B1 del probador)')
        self.assertIn('Tu ubicación es aproximada (±5 km).', i['avisos'])

    def test_con_la_zona_aproximada_ningun_control_acepta_el_centro_del_mapa(self):
        f = self.s['flujo']['centroNuncaElige']
        self.assertGreaterEqual(len(f['tras']), 10)
        for paso in f['tras']:
            with self.subTest(orden=paso['orden'], tras=paso['tras']):
                self.assertIsNone(paso['punto'], 'mover el mapa (la persona o la app, en cualquier orden) nunca elige un lugar')
                self.assertTrue(paso['aproximada'], 'sigue la zona aproximada')
                self.assertEqual(paso['visibles'], ['#cerca-afinar'], 'el único control es «Afinar»: nada acepta el centro')

    def test_afinar_con_5000_m_nunca_crea_un_lugar_elegido(self):
        self.assertIsNone(self.s['flujo']['afinar']['punto'], '«Afinar» con la zona aproximada no crea un lugar')
        self.assertTrue(all(p['punto'] is None for p in self.s['flujo']['centroNuncaElige']['tras']))

    def test_si_alguien_atiende_donde_estas_afinar_no_ensena_la_ayuda(self):
        c = self.s['flujo']['centroNuncaElige']['conSelector']
        self.assertEqual(c, {'atendido': ['afinar'], 'ayuda': False}, 'con el selector (#296), «Afinar» lo abre a él')

    def test_tras_afinar_una_posicion_precisa_sustituye_a_la_zona(self):
        d = self.s['flujo']['centroNuncaElige']['despues']
        self.assertEqual(d['origen'], 'gps')
        self.assertTrue(d['nota'].startswith('Cerca de ti'), d['nota'])

    def test_no_queda_la_eleccion_del_centro_del_mapa_en_el_repositorio(self):
        # Historia (CHANGELOG y diario) aparte: ni el botón ni la marca que intentaba distinguir a la persona de la app (tres vueltas, #322 y #329)
        prohibidas = ['Usar el centro ' + 'del mapa', 'crearMarca' + 'AMano', 'GESTO_' + 'RECIENTE_MS', 'centroEs' + 'LaZona', 'id="cerca-' + 'centro"']
        raiz = Path(__file__).resolve().parents[3]
        historia = {raiz / 'CHANGELOG.md', raiz / 'docs' / 'diario.md'}
        encontradas = []
        for p in [*raiz.glob('operadores/**/*'), *raiz.glob('app/**/*'), *raiz.glob('tests/**/*'), *raiz.glob('docs/**/*')]:
            if not p.is_file() or p in historia or p.suffix not in {'.js', '.html', '.css', '.py', '.md', '.json'} or 'node_modules' in p.parts:
                continue
            texto = p.read_text(encoding='utf-8', errors='ignore')
            encontradas += [(str(p.relative_to(raiz)), x) for x in prohibidas if x in texto]
        self.assertEqual(encontradas, [])

    def test_textos_en_euskera_e_ingles(self):
        eu, en = self.s['lenguas']['eu'], self.s['lenguas']['en']
        # #368 (plan del estratega): las cadenas exactas; euskera B6, pendiente de revisión
        self.assertEqual(eu['aviso'], 'Gutxi gorabeherako kokapena, zure inguruko geltokiak')
        self.assertEqual(en['aviso'], 'Approximate location, stops in your area')
        self.assertEqual((eu['aprox'], en['aprox']), ('Gutxi gorabeherako kokapena', 'Approximate location'))
        # Probador de #447: el aviso del viaje, en una línea con «Afinar» a su derecha; plegada, el origen aproximado, corto
        self.assertEqual((eu['avisoViaje'], en['avisoViaje']), ('Gutxi gorabeherako irteera', 'Approximate start'))
        self.assertEqual((eu['corto'], en['corto']), ('≈ Zure ingurua', '≈ Your area'))
        self.assertEqual((eu['afinar'], en['afinar']), ('Zehaztu', 'Refine'))
        self.assertEqual((eu['ayuda'], en['ayuda']), ('Zehazteko, aktibatu mugikorraren kokapen zehatza.', 'To refine, turn on precise location on your phone.'))
        self.assertEqual((eu['ahora'], en['ahora']), ('Orain zure kokapena erabiltzen dugu', 'Now using your location'))
        self.assertEqual(en['titulo'], '3 stops near your approximate area')
        self.assertEqual(eu['titulo'], '3 geltoki zure gutxi gorabeherako eremuaren inguruan')
        self.assertEqual((eu['zona'], en['zona']), ('Gutxi gorabeherako eremua', 'Approximate area'))

    def test_activada_una_vez_activada_siempre_422(self):
        r = self.s['flujo']['recordada']
        self.assertEqual(r['primera'], {'escucha': 1, 'yo': True, 'marca': True}, 'la primera vez, con permiso: tu posición y se recuerda')
        self.assertEqual(r['prompt'], {'escucha': 1, 'u': 'pendiente', 'yo': True},
                         'al volver a abrir con «preguntar» (Safari de iOS), se pide sola y llega tu posición, sin el botón')
        self.assertEqual(r['null'], {'escucha': 1, 'u': 'pendiente', 'yo': True}, 'y sin API de permisos (iOS antiguos, WebView), igual')

    def test_quien_ya_la_tenia_activada_antes_no_tiene_que_volver_a_activarla_422(self):
        r = self.s['flujo']['recordada']
        self.assertEqual(r['deAntes'], {'escucha': 1, 'u': 'pendiente', 'yo': True, 'marca': True},
                         'con el modo «gps» de antes (tocó ⌖), tras el despliegue la ubicación sale sola y desde entonces se recuerda')
        self.assertEqual(r['lugarElegido'], {'escucha': 0}, 'un lugar elegido en el mapa no cuenta como ubicación activada')
        self.assertEqual(r['deAntesTrasNo'], {'escucha': 0}, 'tras un «no» del sistema, el modo de antes no vuelve a contar')
        self.assertEqual(r['puro'], {'simulada': False, 'nada': False}, 'con ?yo= (punto de prueba) no se siembra')

    def test_sin_activar_o_denegada_no_se_insiste_422(self):
        r = self.s['flujo']['recordada']
        self.assertEqual(r['sinActivar'], {'escucha': 0, 'u': 'sin-pedir'}, 'quien nunca la activó: nadie pregunta (#349)')
        self.assertEqual(r['denegada'], {'escucha': 0, 'u': 'denegada', 'marca': False}, 'con el permiso denegado no se insiste y se olvida')
        self.assertEqual(r['trasNo'], {'u': 'denegada', 'marca': False, 'escucha': 0, 'uDespues': 'sin-pedir'},
                         'un «no» del navegador (error 1) la olvida: la siguiente vez, el botón')

    def test_los_textos_de_la_pila_294_estan_en_las_tres_lenguas(self):
        i18n = texto_i18n()
        # #349 C: el selector viejo se fue (sus textos, también); quedan los de la chincheta y la zona aproximada
        for clave in ('Salgo de aquí', 'Voy aquí', 'Junto a {parada}', 'Punto del mapa', 'Garaiz solo cubre Gipuzkoa. Elige un punto dentro.', 'Afinar'):
            for nombre in ('EU', 'EN'):
                cuerpo = i18n.split(f'const {nombre} = {{')[1].split('\n};')[0]
                self.assertIn(f"'{clave}':", cuerpo, f'{clave} en {nombre}')


HARNES_F5 = r"""
const fs = await import('fs'), vm = await import('vm');
const raiz = process.argv[2];
const poner = (lengua) => {
  const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? lengua : null) }, navigator: { languages: [lengua] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
  vm.createContext(ctx);
  vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(raiz + '/' + f, 'utf8')).join('') + '\nthis.__tn = tn;', ctx);
  globalThis.t = (k, p) => ctx.t(k, p);
  globalThis.tn = (n, a, b, p) => ctx.__tn(n, a, b, p);
};
poner('es');
const lm = await import(raiz + '/lineasmapa.js');
const fa = await import(raiz + '/favoritas.js');
const H = 3600 * 1000, AHORA = Date.now();
const CLAVE = lm.EN_MAPA_CLAVE;

// 1) enMapaValido: ausente, roto, caducado a las 3 h y vigente
const validos = {
  ausente: lm.enMapaValido(null, AHORA), indefinido: lm.enMapaValido(undefined, AHORA), cadena: lm.enMapaValido('dbus|29', AHORA), lista: lm.enMapaValido(['dbus|29'], AHORA),
  sinT: lm.enMapaValido({ claves: ['dbus|29'] }, AHORA), tCadena: lm.enMapaValido({ t: 'ahora', claves: ['dbus|29'] }, AHORA), tNaN: lm.enMapaValido({ t: NaN, claves: ['dbus|29'] }, AHORA),
  clavesCadena: lm.enMapaValido({ t: AHORA, claves: 'dbus|29' }, AHORA), clavesMezcla: lm.enMapaValido({ t: AHORA, claves: ['dbus|29', 7] }, AHORA),
  tresHoras: lm.enMapaValido({ t: AHORA - 3 * H, claves: ['dbus|29'] }, AHORA), casiTresHoras: lm.enMapaValido({ t: AHORA - 3 * H + 1000, claves: ['dbus|29'] }, AHORA), futuro: lm.enMapaValido({ t: AHORA + H, claves: ['dbus|29'] }, AHORA),
  vigente: lm.enMapaValido({ t: AHORA - H, claves: ['dbus|29', 'dbus|9'] }, AHORA), caduca: lm.EN_MAPA_CADUCA_MS,
};

// 2) El modelo: lineasMostradas, ponerEnMapa, quitarDelMapa, arranque y escritura
const mem = (inicial = {}) => { const m = { ...inicial }; const reg = []; return { m, reg, getItem: (k) => { reg.push(['get', k]); return m[k] ?? null; }, setItem: (k, v) => { reg.push(['set', k]); m[k] = v; }, removeItem: (k) => { reg.push(['rem', k]); delete m[k]; } }; };
globalThis.document = { body: { classList: { toggle() {} }, dataset: { vista: 'mapa' } }, querySelector: () => null, querySelectorAll: () => [], createElement: () => ({}) };
const capa = () => ({ addTo() { return this; }, clearLayers() {}, addLayer() {} });
const L = { layerGroup: capa, latLngBounds: () => ({ extend() {}, isValid: () => false }), latLng: (a, b) => ({ lat: a, lng: b, distanceTo: () => 0 }), marker: () => ({ on() { return this; }, addTo() {} }), divIcon: (o) => o, polyline: () => ({ addTo() {} }), circleMarker: () => ({ bindTooltip() { return this; }, on() { return this; }, addTo() {} }) };
const lin = (linea, extra = {}) => ({ clave: `dbus|${linea}`, operador: 'dbus', linea, grupo: 'dbus', color: '#123456', ...extra });
const sentidos = (n) => [0, 1].map((k) => ({ destino: 'Destino ' + n + k, parada: { id: `dbus:${n}${k}`, nombre: 'Parada ' + n + k, lat: 43.3, lon: -1.98, distancia_m: 50 }, proximas: [{ minutos: 3, viaje: 'v' + n + k, tiempo_real: true }] }));
const montar = (almacen, { favoritas = [lin('29'), lin('9'), lin('33')], yo = null } = {}) => {
  globalThis.localStorage = almacen;
  const vl = { favoritas };
  const estado = { yo, todas: [], avisos: [] };
  const cuenta = { cambios: 0, paradas: [], vistas: [] };
  const mapa = { on() {}, getZoom: () => 15, flyTo() {}, getContainer: () => ({ focus() { cuenta.foco = (cuenta.foco || 0) + 1; } }), getCenter: () => ({}), fitBounds() {} };
  const fuera = { actualizarParadasPorZoom() {}, pintarBici() {}, pintar() {}, pintarTrenes() {}, cargarFavoritas() { cuenta.cambios++; }, abrirParadaDe: (p) => cuenta.paradas.push(p.id), abrirVista: (v) => cuenta.vistas.push(v), alPintarSeguido() {} };
  const m = lm.crearLineasMapa({ estado, L, mapa, vl, zoomDetalleParadas: 16, fuera });
  estado.fav = favoritas.map((l) => ({ ...l, sentidos: sentidos(l.linea) }));       // crearLineasMapa la deja vacía
  return { m, estado, vl, cuenta, mapa };
};
const claves = (m) => m.lineasMostradas().map((l) => l.linea);
const modelo = {};
{
  const { m, estado } = montar(mem());
  modelo.vacio = { mostradas: claves(m), fav: m.favEnMapa().length, enMapa: [...estado.enMapa], foco: m.lineaFoco() };
  m.ponerEnMapa(lin('29'));
  modelo.una = claves(m);
  m.ponerEnMapa(lin('9'));
  modelo.dos = claves(m);
  m.ponerEnMapa(lin('33'), { solo: true });
  modelo.solo = claves(m);
  m.ponerEnMapa(lin('9'));
  m.ponerEnMapa(lin('9'), { solo: true });
  modelo.soloYaEstaba = claves(m);
  m.quitarDelMapa(lin('9'));
  modelo.quitada = claves(m);
  m.quitarTodoDelMapa();
  modelo.todoFuera = claves(m);
}
{
  // Guardar con la ★ no la pone en el mapa; con una línea en foco, favEnMapa solo deja la del foco
  const { m, estado } = montar(mem());
  m.verLineaEnMapa({ operador: 'dbus', linea: '33', grupo: 'dbus', color: '#1', sentidos: [] });
  modelo.foco = { mostradas: claves(m), fav: m.favEnMapa().map((f) => f.linea), enMapa: [...estado.enMapa] };
  m.ponerEnMapa(lin('29'));
  modelo.focoSustituido = { mostradas: claves(m), vistas: estado.vistas.length };
  m.verLineaEnMapa({ operador: 'dbus', linea: '9', grupo: 'dbus', color: '#1', sentidos: [] });
  modelo.verVaciaEnMapa = { enMapa: [...estado.enMapa], vistas: estado.vistas.map((v) => v.linea) };
}
{
  // Arranque: vigente, caducado, ausente; lo viejo (`plataforma.ocultas`) ni se lee ni se escribe ni se borra
  const viejo = JSON.stringify({ t: AHORA, claves: ['dbus|29'] });
  const vistas = JSON.stringify([{ clave: 'dbus|77', operador: 'dbus', linea: '77', grupo: 'dbus' }]);
  const vigente = mem({ [CLAVE]: JSON.stringify({ t: AHORA - H, claves: ['dbus|9'] }), 'plataforma.vistas': vistas, 'plataforma.ocultas': viejo });
  const a = montar(vigente);
  const caducado = mem({ [CLAVE]: JSON.stringify({ t: AHORA - 4 * H, claves: ['dbus|9'] }), 'plataforma.vistas': vistas, 'plataforma.ocultas': viejo });
  const b = montar(caducado);
  const escriturasAlArrancar = [vigente, caducado].map((x) => x.reg.filter((r) => r[0] === 'set').length);
  const caducadoMostradas = claves(b.m);
  b.m.ponerEnMapa(lin('29'));       // escribe en `caducado`: el almacén global es el de la última `montar`
  const esc = JSON.parse(caducado.m[CLAVE]);
  const ausente = mem({ 'plataforma.vistas': vistas, 'plataforma.ocultas': viejo });
  const c = montar(ausente);
  const roto = mem({ [CLAVE]: '{no es json', 'plataforma.ocultas': viejo });
  const d = montar(roto);
  modelo.arranque = {
    vigente: { mostradas: claves(a.m), vistas: a.estado.vistas.length }, caducado: { mostradas: caducadoMostradas },
    ausente: { mostradas: claves(c.m), vistas: c.estado.vistas.length }, roto: claves(d.m), escriturasAlArrancar,
    ocultasTocadas: [vigente, caducado, ausente, roto].map((x) => x.reg.filter((r) => r[1] === 'plataforma.ocultas').length),
    ocultasIntactas: [vigente, caducado, ausente, roto].map((x) => x.m['plataforma.ocultas'] === viejo),
  };
  modelo.escrito = { t: typeof esc.t === 'number' && Math.abs(esc.t - Date.now()) < 5000, claves: esc.claves };
}
{
  const reg = [];
  const rota = { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError'); }, removeItem() {} };
  const { m } = montar(rota);
  let lanzo = false;
  try { m.ponerEnMapa(lin('29')); } catch { lanzo = true; }
  modelo.movilQueNoGuarda = { lanzo, mostradas: claves(m) };
}
// Arranque en frío: ni siquiera con la clave nueva ausente se escribe nada
{
  const a = mem({ 'plataforma.vistas': JSON.stringify([{ clave: 'dbus|77', operador: 'dbus', linea: '77', grupo: 'dbus' }]) });
  const { estado } = montar(a);
  modelo.fríoSinEscribir = { vistasEnMemoria: estado.vistas.length, vistasEnAlmacen: JSON.parse(a.m['plataforma.vistas']).length, sets: a.reg.filter((r) => r[0] === 'set').length };
}

// 3) Favoritas: la ★ no pone en el mapa, quitar la saca, deshacer la devuelve solo si estaba; las tarjetas; el chip; los botones
const botones = { '.chip-cuerpo': { onclick: null }, '.chip-quitar': { addEventListener() {} } };
const nodo = (id) => ({ id, hidden: true, innerHTML: '', textContent: '', hijos: [], classList: { toggle() {} }, append(b) { this.hijos.push(b); }, addEventListener(e, f) { this.alPulsar = f; },
  contains: () => false, querySelector(s) { return botones[s] || null; }, querySelectorAll(s) { return botones[s + '[]'] || []; } });
const nodos = {};
const dom = (extra = {}) => {
  for (const k of Object.keys(nodos)) delete nodos[k];
  Object.assign(nodos, { '#toast': nodo('toast'), '#chip-lineas': nodo('chip'), '#favoritas-mapa': nodo('fm'), '#fav-lineas': nodo('fav-lineas'), '#vl-compartir': null, '#fav-lineas h2': { focus() {}, scrollIntoView() {} } }, extra);
  globalThis.document = { querySelector: (s) => nodos[s] || null, querySelectorAll: () => [], createElement: () => ({ addEventListener(e, f) { this.alPulsar = f; } }), body: { classList: { toggle() {} }, dataset: { vista: 'mapa' } }, activeElement: null };
};
const favoritas = (almacen, opciones) => {
  dom();
  const x = montar(almacen, opciones);
  const fuera = { pintar() {}, pintarTrenes() {}, abrirVista: (v) => { x.cuenta.vistas.push(v); }, abrirLinea() {}, abrirParadaDe: (p) => x.cuenta.paradas.push(p.id), repintarFavoritos() {}, hayParadas: () => false };
  const fav = fa.crearFavoritas({ estado: x.estado, L, mapa: x.mapa, vl: x.vl, lm: x.m, fuera });
  return { ...x, fav };
};
const fvs = {};
{
  const x = favoritas(mem(), { favoritas: [lin('29')] });
  const nueva = lin('9');
  x.fav.alternarFavoritaLinea(nueva);
  fvs.guardarConEstrella = { guardadas: x.vl.favoritas.map((l) => l.linea), enMapa: [...x.estado.enMapa], mostradas: claves(x.m) };
  x.m.ponerEnMapa(nueva);
  x.fav.alternarFavoritaLinea(nueva);
  fvs.quitarConEstrella = { guardadas: x.vl.favoritas.map((l) => l.linea), enMapa: [...x.estado.enMapa] };
}
{
  const deshacer = (estabaEnMapa) => {
    const x = favoritas(mem(), { favoritas: [lin('29'), lin('9'), lin('33')] });
    if (estabaEnMapa) x.m.ponerEnMapa(lin('9'));
    x.fav.quitarFavoritaConDeshacer(lin('9'));
    const quitada = { guardadas: x.vl.favoritas.map((l) => l.linea), enMapa: [...x.estado.enMapa] };
    nodos['#toast'].hijos.at(-1).alPulsar();
    return { quitada, tras: { guardadas: x.vl.favoritas.map((l) => l.linea), enMapa: [...x.estado.enMapa], mostradas: claves(x.m) } };
  };
  fvs.deshacerEstaba = deshacer(true);
  fvs.deshacerNoEstaba = deshacer(false);
}
{
  // Tarjetas en Favoritos: ninguna `fuera`, todas sin pulsar; tras poner la 29, solo ella, con «✓ » y su aria-label
  const x = favoritas(mem());
  document.body.dataset.vista = 'favoritos';
  x.fav.pintarTusLineas();
  const antes = nodos['#fav-lineas'].innerHTML;
  x.m.ponerEnMapa(lin('29'));
  x.fav.pintarTusLineas();
  const despues = nodos['#fav-lineas'].innerHTML;
  const mapas = (h) => [...h.matchAll(/<button class="tl-mapa" data-clave="dbus\|(\d+)" aria-pressed="(\w+)" aria-label="([^"]*)">(.*?)<\/button>/g)].map((r) => [r[1], r[2], r[3], r[4]]);
  fvs.tarjetas = { antes: mapas(antes), despues: mapas(despues), fueraAntes: antes.includes(' fuera'), nota: antes.includes('<p class="vl-nota">Marca «En el mapa» para ver solo esas líneas; sin ninguna, el mapa lo enseña todo. «Recorrido completo» añade todas sus paradas y autobuses.</p>'), oculta: antes.includes('Oculta') };
}
{
  // El chip: oculto sin líneas; con favoritas, placas, +n y ✕ (sin «Tus líneas ›»); la ✕ quita todo, lleva el foco al mapa y avisa
  const x = favoritas(mem(), { favoritas: ['1', '2', '3', '4', '5', '6'].map((n) => lin(n)) });
  const chip = nodos['#chip-lineas'];
  const cuerpo = { onclick: null }, quitar = { alPulsar: null, addEventListener(e, f) { this.alPulsar = f; } };
  botones['.chip-cuerpo'] = cuerpo; botones['.chip-quitar'] = quitar;
  x.fav.pintarFavoritas();
  const oculto = chip.hidden;
  ['1', '2', '3', '4', '5'].forEach((n) => x.m.ponerEnMapa(lin(n)));
  x.fav.pintarFavoritas();
  const html = chip.innerHTML, visibleCon5 = !chip.hidden;
  quitar.alPulsar();
  fvs.chip = { oculto, visibleCon5, placas: (html.match(/class="placa-linea"/g) || []).length, mas: /chip-mas">\+1</.test(html), ir: html.includes('chip-ir') || html.includes('Tus líneas ›'),
    aria: html.match(/class="chip-quitar" aria-label="([^"]*)"/)?.[1], enMapaTras: [...x.estado.enMapa], oculto2: chip.hidden, foco: x.cuenta.foco || 0, toast: nodos['#toast'].hijos.map((h) => h.textContent), favoritasGuardadas: x.vl.favoritas.length };
}
{
  // Botones de la tarjeta: «En el mapa» pone y quita; «Recorrido completo» pone y al desactivar la deja; un sentido deja solo esa línea (con 29 puesta) y abre la parada
  const x = favoritas(mem());
  document.body.dataset.vista = 'favoritos';
  botones['.chip-cuerpo'] = { onclick: null }; botones['.chip-quitar'] = { addEventListener() {} };
  const clic = (sel, clave, k) => {
    botones[sel + '[]'] = [{ dataset: { clave, ...(k != null ? { k: String(k) } : {}) }, addEventListener(e, f) { this.f = f; } }];
    x.fav.pintarTusLineas();
    botones[sel + '[]'][0].f();
    delete botones[sel + '[]'];
  };
  const vistas = (n) => x.cuenta.vistas.slice(n);
  clic('.tl-mapa', 'dbus|29'); const a = claves(x.m);
  clic('.tl-mapa', 'dbus|29'); const b = claves(x.m);
  clic('.tl-completo', 'dbus|9'); const c = { mostradas: claves(x.m), modo: x.estado.modos['dbus|9'] };
  clic('.tl-completo', 'dbus|9'); const d = { mostradas: claves(x.m), modo: x.estado.modos['dbus|9'] || null };
  x.m.ponerEnMapa(lin('29'));
  const antesSentido = claves(x.m);
  clic('.tl-sentido', 'dbus|33', 1); const e = { antes: antesSentido, mostradas: claves(x.m), paradas: x.cuenta.paradas.slice(), vistas: x.cuenta.vistas.slice(), };
  fvs.botones = { a, b, c, d, e };
  // El chip cambia al tocar el sentido, sin esperar al servidor; y un segundo toque con la línea ya sola no repinta ni vuelve a pedir
  const placas = () => (nodos['#chip-lineas'].innerHTML.match(/class="placa-linea"[^>]*>([^<]*)</g) || []).length;
  fvs.sentidoChip = { placas: placas(), oculto: nodos['#chip-lineas'].hidden };
  const pedidos = x.cuenta.cambios;
  clic('.tl-sentido', 'dbus|33', 0);
  fvs.sentidoRepetido = { pedidos: x.cuenta.cambios - pedidos, mostradas: claves(x.m) };
}
{
  // Quitar una favorita con la ★ (ficha de Líneas) repinta el chip en el acto
  const x = favoritas(mem(), { favoritas: [lin('29'), lin('9')] });
  botones['.chip-cuerpo'] = { onclick: null }; botones['.chip-quitar'] = { addEventListener() {} };
  x.m.ponerEnMapa(lin('29')); x.m.ponerEnMapa(lin('9'));
  x.fav.pintarFavoritas();
  const placas = () => (nodos['#chip-lineas'].innerHTML.match(/class="placa-linea"/g) || []).length;
  const antes = placas();
  x.fav.alternarFavoritaLinea(lin('9'));
  fvs.estrellaChip = { antes, despues: placas(), oculto: nodos['#chip-lineas'].hidden };
  x.fav.alternarFavoritaLinea(lin('29'));
  fvs.estrellaChip.sinLineas = nodos['#chip-lineas'].hidden;
}
// 4) Textos y CSS
const lenguas = {};
for (const l of ['eu', 'en']) {
  poner(l);
  lenguas[l] = { aria: t('Línea {l} en el mapa', { l: '29' }), nota: t('Marca «En el mapa» para ver solo esas líneas; sin ninguna, el mapa lo enseña todo. «Recorrido completo» añade todas sus paradas y autobuses.'), quitar: t('Quitar del mapa, {lista}', { lista: '29, 9' }), toast: t('El mapa vuelve a enseñarlo todo') };
}
console.log(JSON.stringify({ validos, modelo, fvs, lenguas }));
"""


class TestEnElMapaF5(unittest.TestCase):
    """F5 (#180): guardar una línea no la pone en el mapa; lo que se ve en el mapa se elige en Favoritos y caduca a las 3 h."""

    _salida = None

    @property
    def s(self):
        if TestEnElMapaF5._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar lineasmapa.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'f5.mjs'
                guion.write_text(HARNES_F5, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestEnElMapaF5._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestEnElMapaF5._salida

    def test_en_mapa_valido_ausente_roto_caducado_y_vigente(self):
        v = self.s['validos']
        for malo in ('ausente', 'indefinido', 'cadena', 'lista', 'sinT', 'tCadena', 'tNaN', 'clavesCadena', 'clavesMezcla'):
            self.assertEqual(v[malo], [], malo)
        self.assertEqual(v['caduca'], 3 * 3600 * 1000)
        self.assertEqual(v['tresHoras'], [], 'a las 3 h exactas ya caducó')
        self.assertEqual(v['casiTresHoras'], ['dbus|29'])
        self.assertEqual(v['vigente'], ['dbus|29', 'dbus|9'])

    def test_con_tres_favoritas_y_nada_elegido_el_mapa_no_filtra_nada(self):
        m = self.s['modelo']['vacio']
        self.assertEqual(m, {'mostradas': [], 'fav': 0, 'enMapa': [], 'foco': None})

    def test_poner_en_el_mapa_varias_solo_sustituye_y_quitar(self):
        m = self.s['modelo']
        self.assertEqual((m['una'], m['dos']), (['29'], ['29', '9']))
        self.assertEqual(m['solo'], ['33'], 'con solo, si la línea no estaba, sustituye el conjunto')
        self.assertEqual(m['soloYaEstaba'], ['9', '33'], 'con solo, si ya estaba, el conjunto no cambia')
        self.assertEqual(m['quitada'], ['33'])
        self.assertEqual(m['todoFuera'], [])

    def test_las_dos_formas_de_poner_lineas_en_el_mapa_no_conviven(self):
        m = self.s['modelo']
        self.assertEqual(m['foco'], {'mostradas': ['33'], 'fav': ['33'], 'enMapa': []}, 'con una línea en foco, las cajitas son solo de ella (no de las otras favoritas)')
        self.assertEqual(m['focoSustituido'], {'mostradas': ['29'], 'vistas': 0}, 'poner desde Favoritos vacía la línea de Líneas')
        self.assertEqual(m['verVaciaEnMapa'], {'enMapa': [], 'vistas': ['9']}, '«Ver en el mapa» vacía las elegidas en Favoritos')

    def test_al_arrancar_lo_vigente_se_conserva_y_lo_caducado_no_y_lo_viejo_no_se_toca(self):
        a = self.s['modelo']['arranque']
        self.assertEqual(a['vigente'], {'mostradas': ['77'], 'vistas': 1}, 'vigente: la línea de Líneas se conserva (y manda)')
        self.assertEqual(a['ausente'], {'mostradas': [], 'vistas': 0}, 'sin la clave, el mapa lo enseña todo y la línea de Líneas tampoco se ve')
        self.assertEqual(a['roto'], [])
        self.assertEqual(a['caducado']['mostradas'], [], 'caducado a las 4 h: el mapa lo enseña todo')
        self.assertEqual(a['escriturasAlArrancar'], [0, 0], 'arrancar no escribe nada')
        self.assertEqual(a['ocultasTocadas'], [0, 0, 0, 0], 'plataforma.ocultas ni se lee, ni se escribe, ni se borra')
        self.assertEqual(a['ocultasIntactas'], [True] * 4)
        f = self.s['modelo']['fríoSinEscribir']
        self.assertEqual(f, {'vistasEnMemoria': 0, 'vistasEnAlmacen': 1, 'sets': 0}, 'la línea de Líneas caducada se olvida solo en memoria')
        e = self.s['modelo']['escrito']
        self.assertEqual(e, {'t': True, 'claves': ['dbus|29']}, 'cada cambio escribe t y las claves')

    def test_si_el_movil_no_deja_guardar_vale_la_eleccion_en_memoria(self):
        self.assertEqual(self.s['modelo']['movilQueNoGuarda'], {'lanzo': False, 'mostradas': ['29']})

    def test_guardar_con_la_estrella_no_pone_la_linea_en_el_mapa_y_quitarla_la_saca(self):
        f = self.s['fvs']
        self.assertEqual(f['guardarConEstrella'], {'guardadas': ['29', '9'], 'enMapa': [], 'mostradas': []})
        self.assertEqual(f['quitarConEstrella'], {'guardadas': ['29'], 'enMapa': []})

    def test_el_deshacer_devuelve_la_linea_al_mapa_solo_si_estaba(self):
        f = self.s['fvs']
        self.assertEqual(f['deshacerEstaba']['quitada'], {'guardadas': ['29', '33'], 'enMapa': []})
        self.assertEqual(f['deshacerEstaba']['tras'], {'guardadas': ['29', '9', '33'], 'enMapa': ['dbus|9'], 'mostradas': ['9']})
        self.assertEqual(f['deshacerNoEstaba']['tras'], {'guardadas': ['29', '9', '33'], 'enMapa': [], 'mostradas': []})

    def test_las_tarjetas_de_favoritos_dicen_en_el_mapa_con_aria_pressed_y_sin_oculta(self):
        t = self.s['fvs']['tarjetas']
        self.assertEqual([x[:2] for x in t['antes']], [['29', 'false'], ['9', 'false'], ['33', 'false']])
        self.assertEqual([x[2] for x in t['antes']], ['Línea 29 en el mapa', 'Línea 9 en el mapa', 'Línea 33 en el mapa'])
        casilla = '<span class="tl-casilla" aria-hidden="true"></span>'
        self.assertEqual([x[3] for x in t['antes']], [casilla + 'En el mapa'] * 3, 'el texto es fijo: «En el mapa», con su casilla (#415)')
        self.assertEqual([x[:2] for x in t['despues']], [['29', 'true'], ['9', 'false'], ['33', 'false']])
        self.assertEqual(t['despues'][0][3], casilla + 'En el mapa', 'pulsado, el mismo texto: la casilla marcada la pinta el CSS con aria-pressed')
        self.assertFalse(t['fueraAntes'] or t['oculta'], 'ninguna tarjeta `fuera` ni «Oculta»')
        self.assertTrue(t['nota'], 'bajo «Tus líneas», la nota de qué hace elegir')

    def test_el_chip_enseña_las_placas_y_una_x_que_quita_todo_con_foco_al_mapa_y_aviso(self):
        c = self.s['fvs']['chip']
        self.assertTrue(c['oculto'], 'sin líneas a la vista, el chip está oculto')
        self.assertTrue(c['visibleCon5'])
        self.assertEqual((c['placas'], c['mas']), (4, True), 'hasta 4 placas y +n')
        self.assertFalse(c['ir'], 'se retira «Tus líneas ›»')
        self.assertEqual(c['aria'], 'Quitar del mapa, 1, 2, 3, 4, 5')
        self.assertEqual((c['enMapaTras'], c['oculto2'], c['foco']), ([], True, 1), 'la ✕ lo quita todo y el foco va al mapa')
        self.assertEqual(c['toast'], ['El mapa vuelve a enseñarlo todo'])
        self.assertEqual(c['favoritasGuardadas'], 6, 'las favoritas siguen guardadas')

    def test_los_botones_de_la_tarjeta_ponen_y_quitan_del_mapa(self):
        b = self.s['fvs']['botones']
        self.assertEqual((b['a'], b['b']), (['29'], []))
        self.assertEqual(b['c'], {'mostradas': ['9'], 'modo': 'completo'}, '⤢ al activarlo pone la línea en el mapa')
        self.assertEqual(b['d'], {'mostradas': ['9'], 'modo': None}, 'al desactivarlo, la línea sigue en el mapa')
        self.assertEqual(b['e']['antes'], ['29', '9'])
        self.assertEqual(b['e']['mostradas'], ['33'], 'tocar un sentido con otra línea puesta: solo esa línea')
        self.assertEqual(b['e']['paradas'], ['dbus:331'], 'y abre la parada de ese sentido')

    def test_una_eleccion_con_la_hora_en_el_futuro_no_vale(self):
        self.assertEqual(self.s['validos']['futuro'], [], 'con t en el futuro no caducaría nunca')

    def test_el_chip_cambia_en_el_acto_al_tocar_un_sentido_o_quitar_la_estrella(self):
        f = self.s['fvs']
        self.assertEqual(f['sentidoChip'], {'placas': 1, 'oculto': False}, 'solo la 33, sin esperar al servidor')
        self.assertEqual(f['estrellaChip'], {'antes': 2, 'despues': 1, 'oculto': False, 'sinLineas': True})

    def test_tocar_un_sentido_de_la_unica_linea_en_el_mapa_no_vuelve_a_pedir(self):
        self.assertEqual(self.s['fvs']['sentidoRepetido'], {'pedidos': 0, 'mostradas': ['33']})

    def test_los_textos_nuevos_en_euskera_e_ingles_y_se_retiran_los_viejos(self):
        eu, en = self.s['lenguas']['eu'], self.s['lenguas']['en']
        self.assertEqual((eu['aria'], en['aria']), ('29 linea mapan', 'Line 29 on the map'))
        self.assertEqual(eu['nota'], 'Markatu «Mapan» linea horiek bakarrik ikusteko; bat ere ez badago, mapak dena erakusten du. «Ibilbide osoa» aukerak bere geltoki eta autobus guztiak gehitzen ditu.')
        self.assertEqual(en['nota'], 'Tick “On the map” to see only those lines; with none, the map shows everything. “Full route” adds all their stops and buses.')
        self.assertEqual((eu['quitar'], en['quitar']), ('Kendu mapatik, 29, 9', 'Remove from the map, 29, 9'))
        self.assertEqual((eu['toast'], en['toast']), ('Mapak dena erakusten du berriro', 'The map shows everything again'))
        i18n = texto_i18n()
        self.assertNotIn("'Oculta':", i18n)
        self.assertNotIn("'Tus líneas ›':", i18n)

    def test_se_retiran_ocultas_y_su_caducidad_y_la_x_del_chip_mide_44(self):
        js = frontend_js()
        self.assertNotIn('estado.ocultas', js)
        self.assertNotIn('OCULTAS_CADUCAN_MS', js)
        self.assertNotIn('estado.verMis', js)
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertRegex(css, r'\.chip-lineas \.chip-quitar::after \{[^}]*inset: -6px', 'área tocable de 44×44 sobre un dibujo de 32 px')
        self.assertNotIn('.tl.fuera', css)


HARNES_199 = r"""
const fs = await import('fs'), vm = await import('vm');
const raiz = process.argv[2];
const poner = (lengua) => {
  const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? lengua : null) }, navigator: { languages: [lengua] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
  vm.createContext(ctx);
  vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(raiz + '/' + f, 'utf8')).join('') + '\nthis.__tn = tn;', ctx);
  globalThis.t = (k, p) => ctx.t(k, p);
  globalThis.tn = (n, a, b, p) => ctx.__tn(n, a, b, p);
};
poner('es');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.document = { body: { classList: { toggle() {} }, dataset: { vista: 'mapa' } }, querySelector: () => null, querySelectorAll: () => [], createElement: () => ({}) };
globalThis.fetch = () => new Promise(() => {});          // nada llega del servidor: los recorridos se siembran a mano
const lm = await import(raiz + '/lineasmapa.js');
const sa = await import(raiz + '/salidas.js');
const li = await import(raiz + '/lineas.js');

// Leaflet de mentira: cada capa guarda lo que se le añade (marcas con su título y su HTML, halos, recorridos)
const capa = () => ({ items: [], addTo() { return this; }, clearLayers() { this.items = []; }, addLayer(x) { this.items.push(x); } });
const objeto = (tipo, pos, opts = {}) => ({ tipo, pos, opts, on() { return this; }, bindTooltip() { return this; }, addTo(c) { c.items?.push(this); return this; } });
const capas = [];
const L = { layerGroup: () => { const c = capa(); capas.push(c); return c; }, latLngBounds: () => ({ extend() {}, isValid: () => false }),
  latLng: (a, b) => ({ lat: a, lng: b, distanceTo: () => 999 }), marker: (p, o) => objeto('marker', p, o), divIcon: (o) => o,
  polyline: (p, o) => objeto('polyline', p, o), circleMarker: (p, o) => objeto('halo', p, o) };
const LAS = { id: 'euskotren:LAS', nombre: 'Lasarte-Oria', lat: 43.267, lon: -2.019, distancia_m: 150 };
const ANO = { id: 'euskotren:ANO', nombre: 'Añorga', lat: 43.296, lon: -2.003, distancia_m: 300 };
const t1 = { operador: 'euskotren', linea: 'T1', grupo: 'euskotren', color: '#bfcf3a', modo: 'tren', clave: 'euskotren|T1' };
// Lasarte: un solo sentido (destino principal Hendaia), pero el próximo tren va a Irun
const lasarte = { ...t1, sentidos: [{ destino: 'Hendaia', parada: LAS, proximas: [
  { minutos: 7, tiempo_real: true, viaje: 'vIrun', destino: 'Irun' }, { minutos: 22, tiempo_real: true, viaje: 'vHend', destino: 'Hendaia' }] }] };
// A mitad de línea (Añorga): dos sentidos con sus paradas a más de 80 m
const mitad = { ...t1, sentidos: [
  { destino: 'Hendaia', parada: ANO, proximas: [{ minutos: 4, tiempo_real: true, viaje: 'vH', destino: 'Hendaia' }] },
  { destino: 'Lasarte-Oria', parada: { ...ANO, id: 'euskotren:ANO2', lat: 43.297 }, proximas: [{ minutos: 6, tiempo_real: true, viaje: 'vL', destino: 'Lasarte-Oria' }] }] };

const montar = (f, trenes) => {
  capas.length = 0;
  const vl = { favoritas: [t1] };
  const estado = { yo: { lat: 43.268, lon: -2.02 }, todas: [], avisos: [], trenes, datos: { vehiculos: [] }, marcadores: new Map() };
  const mapa = { on() {}, getZoom: () => 15, fitBounds() {}, getContainer: () => ({}) };
  const fuera = { actualizarParadasPorZoom() {}, pintarBici() {}, pintar() {}, pintarTrenes() {}, cargarFavoritas() {}, abrirParadaDe() {}, abrirVista() {}, alPintarSeguido() {} };
  const m = lm.crearLineasMapa({ estado, L, mapa, vl, zoomDetalleParadas: 16, fuera });
  estado.enMapa.add('euskotren|T1');
  estado.fav = [f];
  // El recorrido de cada tren hasta su parada ya está pedido (no se pide de verdad en la prueba)
  for (const s of f.sentidos) for (const x of s.proximas) estado.tramos[`${x.viaje}|${s.parada.id}|`] = { r: { puntos: [[43.28, -2.01], [s.parada.lat, s.parada.lon]] }, lat: 43.28, lon: -2.01, t: Date.now() };
  return { m, estado };
};
const [capaMias, capaTramos] = [0, 1];
const burbujas = () => capas[capaMias].items.filter((x) => x.opts.icon?.className === 'parada-mia-icono').map((x) => ({ html: x.opts.icon.html, title: x.opts.title }));
const etiquetas = () => capas[capaTramos].items.filter((x) => x.opts.icon?.className === 'destino-bus').map((x) => x.opts.icon.html.replace(/<[^>]+>/g, '').trim());
const halos = () => capas[capaTramos].items.filter((x) => x.tipo === 'halo').length;
const tren = (viaje, destino) => ({ grupo: 'euskotren', linea: 'T1', viaje, destino, lat: 43.28, lon: -2.01 });

const salida = {};
{
  const { m, estado } = montar(lasarte, [tren('vIrun', 'Irun'), tren('vHend', 'Hendaia')]);
  m.pintarMias();
  salida.lasarte = { burbujas: burbujas(), etiquetas: etiquetas(), halos: halos() };
  estado.paradaAbierta = { ids: ['euskotren:LAS'] };
  m.pintarMias();
  salida.lasarteAbierta = { burbujas: burbujas().length, etiquetas: etiquetas(), halos: halos() };
  estado.paradaAbierta = null;
  m.pintarMias();
  salida.lasarteCerrada = { burbujas: burbujas().length };
  // Sin próxima salida: el destino del sentido
  estado.fav = [{ ...lasarte, sentidos: [{ ...lasarte.sentidos[0], proximas: [] }] }];
  m.pintarMias();
  salida.sinProximas = burbujas().map((b) => b.html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim());
}
{
  const { m, estado } = montar(mitad, [tren('vH', 'Hendaia'), tren('vL', 'Lasarte-Oria')]);
  m.pintarMias();
  salida.mitad = { burbujas: burbujas().length, etiquetas: etiquetas(), halos: halos() };
  estado.paradaAbierta = { ids: ['euskotren:ANO'] };
  m.pintarMias();
  salida.mitadAbierta = { burbujas: burbujas().length, etiquetas: etiquetas(), halos: halos() };
  estado.paradaAbierta = { ids: ['dbus:135'] };          // otra parada (de Dbus): nada de la T1
  m.pintarMias();
  salida.otraAbierta = { burbujas: burbujas().length, etiquetas: etiquetas(), halos: halos() };
}
// Lo que aún no exista (antes del arreglo) no tumba el resto: cada prueba falla por su aserción
const sentidosEnMapa = lm.sentidosEnMapa || (() => null), destinoDelSentido = lm.destinoDelSentido || (() => null), apodoLinea = sa.apodoLinea || (() => null);
const ks = (lista) => (lista ? lista.map(({ s, k }) => `${k}:${s.parada.id}`) : null);
salida.sentidos = {
  sinAbierta: ks(sentidosEnMapa(mitad, null)),
  andenUno: ks(sentidosEnMapa(mitad, { ids: ['euskotren:ANO'] })),
  andenDos: ks(sentidosEnMapa(mitad, { ids: ['euskotren:ANO2'] })),
  estacion: ks(sentidosEnMapa(mitad, { ids: ['euskotren:ANO', 'euskotren:ANO2'] })),
  otra: ks(sentidosEnMapa(mitad, { ids: ['dbus:1'] })),
  sinSentidos: ks(sentidosEnMapa({ sinServicio: true }, null)),
};
salida.destino = [destinoDelSentido(lasarte.sentidos[0]), destinoDelSentido({ destino: 'Hendaia', proximas: [] }), destinoDelSentido({ destino: 'Hendaia', proximas: [{ minutos: 3 }] })];

// Apodo y búsqueda en Líneas, en los tres idiomas
const LISTA = [{ operador: 'euskotren', linea: 'E1', grupo: 'euskotren', nombre: 'Matiko (Bilbao)-Pasaia', destinos: ['Pasaia', 'Ermua'] },
  { operador: 'euskotren', linea: 'T0', grupo: 'euskotren', nombre: 'Añorga-Pasaia', destinos: ['Pasaia', 'Añorga-Donostia'] },
  { operador: 'euskotren', linea: 'T1', grupo: 'euskotren', nombre: 'Lasarte/Oria-Hendaia', destinos: ['Lasarte-Oria', 'Hendaia', 'Irun'] },
  { operador: 'dbus', linea: '5', grupo: 'dbus', nombre: 'Benta Berri', destinos: ['Benta Berri'] }];
const buscar = (lengua) => {
  poner(lengua);
  const nodos = { '#vl-cuerpo': { innerHTML: '', querySelectorAll: () => [] }, '#vl-cabeza': { innerHTML: '' }, '#vl-buscador': { addEventListener() {} } };
  globalThis.document = { ...globalThis.document, querySelector: (s) => nodos[s] || null, querySelectorAll: () => [] };
  const vl = { listas: { euskotren: LISTA.slice(0, 3), dbus: LISTA.slice(3) }, favoritas: [], filtro: '' };
  const lin = li.crearLineas({ estado: { avisos: [] }, L, vl, lm: { esFavorita: () => false, verLineaEnMapa() {} }, favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} },
    horarios: { htmlHorario() {}, pintarHorario() {}, activarHorario() {} }, verGrupo: (g) => g === 'dbus' || g === 'euskotren', fuera: { htmlEstacionesBici: () => '', hayEstacionesBici: () => true } });
  const res = {};
  for (const q of ['topo', 'el topo', 'Topoa', 'TÓPO', 't1', 'pasaia', '']) {
    vl.filtro = q;
    lin.pintarListaLineas();
    const html = nodos['#vl-cuerpo'].innerHTML;
    res[q] = { lineas: [...html.matchAll(/data-linea="([^"]+)"/g)].map((x) => x[1]),
      pequeno: [...html.matchAll(/data-linea="T1">[\s\S]*?<small>([^<]*)<\/small>/g)].map((x) => x[1]) };
  }
  return { res, apodos: [apodoLinea(LISTA[2]), apodoLinea(LISTA[1]), apodoLinea(LISTA[0]), apodoLinea({ grupo: 'euskotren', operador: 'Euskotren', operador_id: 'euskotren', linea: 'T1' }), apodoLinea(null)] };
};
salida.lineas = { es: buscar('es'), eu: buscar('eu'), en: buscar('en') };

// Favoritos y «Cerca de ti» en Líneas dicen lo mismo que la burbuja: los minutos del primer tren, con su destino (la T1 en Lasarte:
// «→ Irun 7 min», nunca «→ Hendaia 7 min»); en Líneas, una salida que va a otro sitio lo dice a su lado
poner('es');
const fa = await import(raiz + '/favoritas.js');
const llano = (h) => h.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const tres = { ...lasarte, sentidos: [{ ...lasarte.sentidos[0], proximas: [...lasarte.sentidos[0].proximas, { minutos: 37, tiempo_real: false, viaje: 'vIrun2', destino: 'Irun' }] }] };
{
  const { m, estado } = montar(tres, []);
  const caja = { innerHTML: '', querySelectorAll: () => [], querySelector: () => null, contains: () => false };
  globalThis.document = { querySelector: (q) => (q === '#fav-lineas' ? caja : null), querySelectorAll: () => [], createElement: () => ({ addEventListener() {} }),
    body: { classList: { toggle() {} }, dataset: { vista: 'favoritos' } }, activeElement: null };
  const fav = fa.crearFavoritas({ estado, L, mapa: { getContainer: () => ({}) }, vl: { favoritas: [t1] }, lm: m, fuera: { pintar() {}, pintarTrenes() {}, abrirVista() {}, abrirLinea() {}, abrirParadaDe() {}, hayParadas: () => true } });
  fav.pintarTusLineas();
  salida.favoritos = [...caja.innerHTML.matchAll(/<button class="tl-sentido"[\s\S]*?<\/button>/g)].map((x) => llano(x[0]));
}
{
  const nodos = {};
  globalThis.document = { querySelector: (q) => (nodos[q] ||= { innerHTML: '', scrollTop: 0, onclick: null, addEventListener() {} }), querySelectorAll: () => [],
    body: { classList: { toggle() {} }, dataset: { vista: 'lineas' } } };
  const ficha = { ...t1, nombre: 'Lasarte/Oria-Hendaia', sentidos: [{ destino: 'Hendaia', paradas: [{ nombre: 'Lasarte-Oria', proximas: [] }, { nombre: 'Hendaia', proximas: [] }] }] };
  globalThis.fetch = async (u) => ({ ok: true, status: 200, json: async () => (String(u).includes('/api/plan/linea') ? ficha : { favoritas: [tres] }) });
  const vl = { listas: {}, favoritas: [], filtro: '' };
  const lin = li.crearLineas({ estado: { avisos: [], yo: { lat: 43.268, lon: -2.02 } }, L, vl, lm: { esFavorita: () => true, verLineaEnMapa() {} }, favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} },
    horarios: { htmlHorario: () => '', pintarHorario() {}, activarHorario() {} }, verGrupo: () => true, fuera: { htmlEstacionesBici: () => '', hayEstacionesBici: () => false } });
  const filas = () => [...nodos['#vl-cuerpo'].innerHTML.matchAll(/<div class="vl-cerca">[\s\S]*?<\/ul><\/div>/g)].map((x) => [...x[0].matchAll(/<li>[\s\S]*?<\/li>/g)].map((y) => llano(y[0])));
  await lin.abrirLinea('euskotren', 'T1');
  salida.cercaDeTi = filas();
  // Cada salida con su propio texto: [minutos, destino propio] de las salidas de la fila
  const salidasDe = () => [...nodos['#vl-cuerpo'].innerHTML.matchAll(/<span class="(?:real|prog)[^"]*">([\s\S]*?)<\/span>(?=<span class="(?:real|prog)|<\/span>)/g)]
    .map((x) => llano(x[1].replace(/<small class="etq[\s\S]*?<\/small>/g, '')));
  salida.cercaDeTiSalidas = salidasDe();
  // La Dbus 28 hacia «Amara - Ospitaleak» (sus destinos en producción, 12/12/2026): la segunda va a «Amara - Ospitaleak - Miramon», que en
  // corto es lo mismo (el revisor), y la tercera a «Errondo Illunbe», que sí es otro sitio
  const p28 = { operador: 'dbus', grupo: 'dbus', linea: '28', nombre: 'Amara-Benta Berri', color: null, modo: 'bus', sentidos: [{ destino: 'Amara - Ospitaleak',
    parada: { id: 'dbus:9', nombre: 'Easo 19', lat: 43.31, lon: -1.99, distancia_m: 153 },
    proximas: [{ minutos: 4, tiempo_real: true, viaje: 'a', destino: 'Amara - Ospitaleak' }, { minutos: 15, tiempo_real: true, viaje: 'b', destino: 'Amara - Ospitaleak - Miramon' },
      { minutos: 27, tiempo_real: false, viaje: 'c', destino: 'Errondo Illunbe' }] }] };
  const f28 = { ...p28, sentidos: [{ destino: 'Amara - Ospitaleak', paradas: [{ nombre: 'Easo 19', proximas: [] }, { nombre: 'Amara', proximas: [] }] }] };
  globalThis.fetch = async (u) => ({ ok: true, status: 200, json: async () => (String(u).includes('/api/plan/linea') ? f28 : { favoritas: [p28] }) });
  await lin.abrirLinea('dbus', '28');
  salida.cercaDeTi28 = filas();
  salida.cercaDeTi28Salidas = salidasDe();
}
console.log(JSON.stringify(salida));
"""


class TestMapaCoincideHoja199(unittest.TestCase):
    """#199: la burbuja y el halo dicen el destino del viaje que llega; con una parada abierta, la hoja es la única que da
    minutos (sin burbujas, y de tus líneas solo lo que llega a esa parada); «Topo» como apodo de la T1."""

    _salida = None

    @property
    def s(self):
        if TestMapaCoincideHoja199._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar lineasmapa.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h199.mjs'
                guion.write_text(HARNES_199, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestMapaCoincideHoja199._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestMapaCoincideHoja199._salida

    def test_la_burbuja_dice_el_destino_del_tren_que_llega(self):
        b = self.s['lasarte']['burbujas']
        self.assertEqual(len(b), 1, 'Lasarte: una sola burbuja')
        texto = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', b[0]['html'])).strip()
        self.assertIn('7 min', texto)
        self.assertIn('→ Irun', texto, 'los 7 min son del tren a Irun')
        self.assertNotIn('Hendaia', texto, 'nunca «7 min → Hendaia»: ese tren sale a los 22 min')
        self.assertTrue(b[0]['title'].startswith('T1 (Topo) → Irun: 7 min'), b[0]['title'])
        self.assertNotIn('Hendaia', b[0]['title'])

    def test_el_halo_dice_el_destino_de_su_viaje(self):
        self.assertEqual(self.s['lasarte']['etiquetas'], ['→ Irun'])
        self.assertEqual(self.s['lasarte']['halos'], 1)

    def test_sin_proxima_salida_el_destino_del_sentido(self):
        self.assertEqual(self.s['destino'], ['Irun', 'Hendaia', 'Hendaia'])
        self.assertIn('→ Hendaia', self.s['sinProximas'][0])

    def test_sentidos_en_mapa_con_y_sin_parada_abierta(self):
        s = self.s['sentidos']
        self.assertEqual(s['sinAbierta'], ['0:euskotren:ANO', '1:euskotren:ANO2'], 'sin parada abierta, todos')
        self.assertEqual(s['andenUno'], ['0:euskotren:ANO'])
        self.assertEqual(s['andenDos'], ['1:euskotren:ANO2'], 'conserva el índice del sentido (su tono)')
        self.assertEqual(s['estacion'], ['0:euskotren:ANO', '1:euskotren:ANO2'], 'una estación con sus dos andenes: los dos sentidos')
        self.assertEqual(s['otra'], [])
        self.assertEqual(s['sinSentidos'], [])

    def test_con_la_parada_abierta_no_hay_burbujas_y_solo_se_sigue_lo_que_llega_a_ella(self):
        self.assertEqual(self.s['lasarteAbierta'], {'burbujas': 0, 'etiquetas': ['→ Irun'], 'halos': 1})
        self.assertEqual(self.s['lasarteCerrada'], {'burbujas': 1}, 'al cerrar, la burbuja vuelve')
        self.assertEqual(self.s['mitad'], {'burbujas': 2, 'etiquetas': ['→ Hendaia', '→ Lasarte'], 'halos': 2})
        self.assertEqual(self.s['mitadAbierta'], {'burbujas': 0, 'etiquetas': ['→ Hendaia'], 'halos': 1},
                         'abierta la parada de un sentido, el halo del otro se va')
        self.assertEqual(self.s['otraAbierta'], {'burbujas': 0, 'etiquetas': [], 'halos': 0})

    def test_topo_el_topo_y_topoa_encuentran_la_t1_en_los_tres_idiomas(self):
        for lengua, grupo in (('es', 'Euskotren'), ('eu', 'Euskotren'), ('en', 'Euskotren')):
            r = self.s['lineas'][lengua]['res']
            for q in ('topo', 'el topo', 'Topoa', 'TÓPO'):
                self.assertEqual(r[q]['lineas'], ['T1'], f'{lengua}: «{q}» da solo la T1')
            self.assertEqual(r['t1']['lineas'], ['T1'], f'{lengua}: «t1» sigue funcionando')
            self.assertNotIn('T1', r['pasaia']['lineas'])
            apodo = 'Topoa' if lengua == 'eu' else 'Topo'
            self.assertEqual(r['topo']['pequeno'], [f'{grupo} · {apodo}'], f'{lengua}: al buscar, «Euskotren · {apodo}»')
            self.assertEqual(r['']['pequeno'], [apodo], f'{lengua}: en la lista, el texto pequeño es el apodo')

    def test_favoritos_dice_el_destino_del_tren_de_sus_minutos(self):
        filas = self.s['favoritos']
        self.assertEqual(len(filas), 1, filas)
        self.assertIn('→ Irun', filas[0], 'los 7 min son del tren a Irun, como en la burbuja')
        self.assertIn('7 min', filas[0])
        self.assertNotIn('Hendaia', filas[0], 'nunca «→ Hendaia 7 min»: ese tren sale a los 22 min')

    def test_cerca_de_ti_en_lineas_dice_el_destino_de_cada_salida(self):
        bloques = self.s['cercaDeTi']
        self.assertEqual(len(bloques), 1, 'la ficha de la T1 lleva «Cerca de ti»')
        self.assertEqual(len(bloques[0]), 1, bloques)
        fila = bloques[0][0]
        self.assertTrue(fila.startswith('→ Irun '), f'el título es el destino del primer tren (7 min): {fila}')
        self.assertEqual(self.s['cercaDeTiSalidas'], ['7 min', '22 min → Hendaia', '37 min'],
                         'cada salida con su texto: el tren de 22 min dice que va a Hendaia; el de 37 min va a Irun, como el título')
        self.assertEqual(fila.count('Hendaia'), 1, fila)

    def test_cerca_de_ti_no_avisa_de_otro_destino_si_en_corto_es_el_mismo(self):
        fila = self.s['cercaDeTi28'][0][0]
        self.assertTrue(fila.startswith('→ Amara - Ospitaleak '), fila)
        self.assertEqual(self.s['cercaDeTi28Salidas'], ['4 min', '15 min', '27 min → Errondo Illunbe'],
                         f'«Amara - Ospitaleak - Miramon» se pinta «Amara»: no es otro destino; «Errondo Illunbe» sí ({fila})')

    def test_apodo_en_los_tres_idiomas_y_solo_para_la_t1(self):
        self.assertEqual(self.s['lineas']['es']['apodos'], ['Topo', '', '', 'Topo', ''])
        self.assertEqual(self.s['lineas']['eu']['apodos'], ['Topoa', '', '', 'Topoa', ''])
        self.assertEqual(self.s['lineas']['en']['apodos'], ['Topo', '', '', 'Topo', ''])


# #203: «¿A dónde vas?» en Cerca. Lo puro (momento pedido, madrugada, filas, nota honesta y buscador de lugares) se prueba en Node.
HARNES_203 = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const v = await import(process.argv[2] + '/viaje.js');
const b = await import(process.argv[2] + '/buscalugar.js');
const pie = (salida, llegada) => ({ tipo: 'pie', salida, llegada, minutos: 5, metros: 400, desde: { nombre: 'origen' }, hasta: { nombre: 'Okendo' }, trazo: [] });
const bus = (salida, llegada, tr = null, linea = '29', desde = 'Okendo') => ({ tipo: 'viaje', salida, llegada, linea, color: null, operador: 'Dbus', destino_linea: 'Intxaurrondo',
  paradas: 4, desde: { nombre: desde }, hasta: { nombre: 'Gros' }, tiempo_real: tr, trazo: [] });
const it = (tramos, salida, llegada) => ({ salida, llegada, duracion_min: 20, vehiculos: tramos.filter((x) => x.tipo !== 'pie').length, tramos });
const texto = (h) => h.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const etq = (h) => [...h.matchAll(/class="etq (etq-\w+)"[^>]*>([^<]*)</g)].map((m) => [m[1], m[2]]);
const hoy = { fecha: '2026-12-12', hora: '18:00' };
const buho = it([pie('23:40', '23:45'), bus('23:50', '24:15'), pie('24:15', '24:21')], '23:40', '24:21');
const madrugada = it([pie('24:01', '24:05'), bus('24:10', '24:40')], '24:01', '24:40');
const sinTr = it([pie('18:00', '18:05'), bus('18:06', '18:30')], '18:00', '18:30');
const conTr = it([bus('18:06', '18:30', 'Dbus')], '18:06', '18:30');
const mixto = it([bus('18:06', '18:30', 'Dbus'), bus('18:35', '18:50', null, 'E1', 'Gros')], '18:06', '18:50');
const andando = it([pie('18:00', '18:12')], '18:00', '18:12');
console.log(JSON.stringify({
  zona: [v.ahoraEn(new Date('2026-12-12T23:30:00Z')), v.ahoraEn(new Date('2026-07-01T10:00:00Z'))],
  momento: [v.momentoPedido('ahora', hoy, null), v.momentoPedido('30', { fecha: '2026-12-12', hora: '23:45' }, null), v.momentoPedido('60', hoy, null),
    v.momentoPedido('elegir', hoy, { fecha: '2026-12-12', hora: '08:00' }), v.momentoPedido('elegir', hoy, { fecha: '2026-12-12', hora: '18:00' }),
    v.momentoPedido('elegir', hoy, { fecha: '2026-12-13', hora: '07:00' }), v.momentoPedido('elegir', hoy, { fecha: '2026-12-11', hora: '20:00' }),
    v.momentoPedido('elegir', { fecha: '2026-12-31', hora: '23:59' }, { fecha: '2026-12-31', hora: '00:10' })],
  dias: v.diasElegibles('2026-12-29'),
  siguiente: [v.primeroDelDiaSiguiente({ fecha: '2026-12-12' }, '2026-12-12'), v.primeroDelDiaSiguiente({ fecha: '2026-12-17' }, '2026-12-12'),
    v.primeroDelDiaSiguiente({ fecha: '2026-12-18' }, '2026-12-12')],
  momentoTexto: [v.textoMomento({ fecha: '2026-12-12', hora: '18:30' }, '2026-12-12'), v.textoMomento({ fecha: '2026-12-13', hora: '08:00' }, '2026-12-12'),
    v.textoMomento({ fecha: '2026-12-14', hora: '08:00' }, '2026-12-12')],
  consulta: Object.fromEntries(new URLSearchParams(v.consultaPlan('43.3,-1.9', 'L97', { fecha: '2026-12-13', hora: '00:30' }))),
  espera: [v.esperaReintento('3'), v.esperaReintento('1'), v.esperaReintento('120'), v.esperaReintento(null), v.esperaReintento('abc')],
  hora: [v.horaReal('24:21'), v.horaReal('23:59'), v.horaReal('00:05'), v.horaReal('25:03')],
  filas: { buho: texto(v.htmlFila(buho, 0)), madrugada: texto(v.htmlFila(madrugada, 1)), sinTr: etq(v.htmlFila(sinTr, 0)), conTr: etq(v.htmlFila(conTr, 0)),
    mixto: etq(v.htmlFila(mixto, 0)), andando: texto(v.htmlFila(andando, 0)), aria: v.htmlFila(sinTr, 3).match(/aria-expanded="false" aria-controls="adv-det-3"/) !== null,
    esc: v.htmlFila(it([bus('18:00', '18:20', null, '<b>', '<img src=x>')], '18:00', '18:20'), 0).includes('<img') },
  detalle: { buho: texto(v.htmlDetalle(buho, 'Gros · Donostia')), mixto: etq(v.htmlDetalle(mixto, 'Gros')) },
  nota: [v.notaHonesta([sinTr, buho]), v.notaHonesta([conTr]), v.notaHonesta([conTr, sinTr]), v.notaHonesta([andando]), v.notaHonesta([])],
  lugar: [b.nombreDeLugar({ nombre: 'Okendo', municipio: 'Donostia', tipo: 'parada' }), b.nombreDeLugar({ nombre: 'Tolosa', municipio: 'Tolosa', tipo: 'estación' }),
    b.nombreDeLugar({ nombre: 'Hernani', municipio: 'Hernani', tipo: 'municipio' }), b.nombreDeLugar({ nombre: 'Jaizkibel', tipo: 'lugar' }),
    b.nombreDeLugar({ nombre: 'Aiete', municipio: 'Donostia', tipo: 'municipio' })],
  tipo: [b.tipoLugar({ tipo: 'parada' }), b.tipoLugar({ tipo: 'estación' }), b.tipoLugar({ tipo: 'biblioteca' }), b.tipoLugar({})],
  valor: [b.valorDeLugar({ valor: 'L97', id: 'L97' }), b.valorDeLugar({ id: 'X' }), b.valorDeLugar({ lat: 43.1, lon: -2 })],
  sug: [b.htmlSugerencia({ nombre: 'Okendo', municipio: 'Donostia', tipo: 'parada' }, 0), b.htmlSugerencia({ nombre: 'Tolosa', municipio: 'Tolosa', tipo: 'estación' }, 1),
    b.htmlSugerencia({ nombre: 'Okendo kultur etxea', municipio: 'Donostia', tipo: 'biblioteca' }, 2), b.htmlSugerencia({ nombre: '<i>', tipo: 'calle' }, 3)],
  recuento: [b.textoRecuento(0), b.textoRecuento(1), b.textoRecuento(4)],
  constantes: [b.ESPERA_BUSQUEDA_MS, b.MIN_LETRAS, b.MAX_LUGARES, v.DIAS_ELEGIBLES],
}));
"""


class TestADondeVas203(unittest.TestCase):
    """#203: «¿A dónde vas?» en Cerca con «Cuándo» (programar una salida). Lo puro, en Node; la página, en el humo."""

    _salida = None

    @property
    def s(self):
        if TestADondeVas203._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar viaje.js y buscalugar.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h203.mjs'
                guion.write_text(HARNES_203, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestADondeVas203._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestADondeVas203._salida

    def test_la_hora_es_la_de_gipuzkoa_aunque_el_movil_este_en_otra_zona(self):
        self.assertEqual(self.s['zona'], [{'fecha': '2026-12-13', 'hora': '00:30'}, {'fecha': '2026-07-01', 'hora': '12:00'}],
                         'UTC+1 en invierno (la medianoche cambia el día) y UTC+2 en verano')

    def test_ahora_mas_30_y_mas_1_h_cruzan_la_medianoche(self):
        ahora, mas30, mas60 = self.s['momento'][:3]
        self.assertEqual(ahora, {'fecha': '2026-12-12', 'hora': '18:00', 'salto': False})
        self.assertEqual(mas30, {'fecha': '2026-12-13', 'hora': '00:15', 'salto': False}, 'a las 23:45, «+30 min» es mañana a las 00:15')
        self.assertEqual(mas60, {'fecha': '2026-12-12', 'hora': '19:00', 'salto': False})

    def test_una_hora_ya_pasada_hoy_salta_a_manana_y_lo_dice(self):
        pasada, ahora_mismo, manana, ayer, fin_de_ano = self.s['momento'][3:]
        self.assertEqual(pasada, {'fecha': '2026-12-13', 'hora': '08:00', 'salto': True})
        self.assertEqual(ahora_mismo, {'fecha': '2026-12-12', 'hora': '18:00', 'salto': False}, 'la hora de ahora no ha pasado')
        self.assertEqual(manana, {'fecha': '2026-12-13', 'hora': '07:00', 'salto': False}, 'mañana a las 07:00 no salta')
        self.assertEqual(ayer, {'fecha': '2026-12-12', 'hora': '20:00', 'salto': False}, 'un día ya pasado (la app abierta desde ayer) cuenta como hoy')
        self.assertEqual(fin_de_ano, {'fecha': '2027-01-01', 'hora': '00:10', 'salto': True})

    def test_siete_dias_y_el_primero_del_dia_siguiente_sin_salirse(self):
        self.assertEqual(self.s['dias'], ['2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03', '2027-01-04'])
        self.assertEqual(self.s['siguiente'], [{'fecha': '2026-12-13', 'hora': '00:00'}, {'fecha': '2026-12-18', 'hora': '00:00'}, None],
                         'el día siguiente desde las 00:00 (sus búhos cuentan); fuera de los 7 días, no se ofrece')
        self.assertEqual(self.s['momentoTexto'], ['Hoy · 18:30', 'Mañana · 08:00', 'lun 14 · 08:00'])

    def test_la_peticion_lleva_fecha_y_hora(self):
        self.assertEqual(self.s['consulta'], {'desde': '43.3,-1.9', 'hasta': 'L97', 'fecha': '2026-12-13', 'hora': '00:30'})

    def test_espera_de_reintento_acotada(self):
        self.assertEqual(self.s['espera'], [3, 3, 30, 10, 10])

    def test_la_madrugada_sale_como_hora_de_reloj_con_mas_un_dia_una_vez(self):
        self.assertEqual(self.s['hora'], [{'hora': '00:21', 'dias': 1}, {'hora': '23:59', 'dias': 0}, {'hora': '00:05', 'dias': 0}, {'hora': '01:03', 'dias': 1}])
        buho = self.s['filas']['buho']
        self.assertEqual(buho, 'Sal a las 23:40 – llegas 00:21 20 min 29 23:50 · desde Okendo 10 min a pie horario ›',
                         'sale de casa a las 23:40 y llega pasada la medianoche, 41 min después: sin «(+1 día)» (#480)')
        self.assertNotIn('24:', buho)
        madrugada = self.s['filas']['madrugada']
        self.assertEqual(madrugada.count('(+1 día)'), 0, f'#480: la madrugada de dentro de unos minutos no es «otro día»: {madrugada}')
        self.assertTrue(madrugada.startswith('Sal a las 00:01 – '), madrugada)
        detalle = self.s['detalle']['buho']
        self.assertEqual(detalle.count('(+1 día)'), 0, detalle)
        self.assertNotIn('24:', detalle)
        self.assertIn('00:15', detalle)
        self.assertTrue(detalle.endswith('Gros · Donostia 00:21 Ver en el mapa'), detalle)     # #553: la hora, a la derecha

    def test_horario_salvo_que_todos_los_vehiculos_lleven_tiempo_real(self):
        f = self.s['filas']
        self.assertEqual(f['sinTr'], [['etq-horario', 'horario']])
        self.assertEqual(f['conTr'], [['etq-directo', 'en directo']])
        self.assertEqual(f['mixto'], [['etq-horario', 'horario']], 'con un vehículo sin tiempo real, la opción no se vende «en directo»')
        self.assertEqual(self.s['detalle']['mixto'], [['etq-directo', 'en directo'], ['etq-horario', 'horario']], 'en el detalle, cada tramo con lo suyo')
        self.assertEqual(f['andando'], 'A pie 20 min 400 m · llegas 18:12 ›', 'andando: sin rango ni etiqueta de horario (#234)')
        self.assertTrue(f['aria'])
        self.assertFalse(f['esc'], 'los nombres se escapan')

    def test_la_nota_honesta_sale_de_las_opciones_que_se_ensenan(self):
        solo, todo, parte, andando, nada = self.s['nota']
        self.assertEqual(solo, 'Horas según horario. El tiempo real aparece cuando el bus está en marcha.')
        self.assertEqual(todo, '', 'si todas llevan tiempo real, no hay nada que aclarar')
        self.assertEqual(parte, 'Las horas «en directo» llevan tiempo real; el resto, según horario.')
        self.assertEqual((andando, nada), ('', ''))

    def test_nombre_tipo_y_valor_de_cada_lugar(self):
        self.assertEqual(self.s['lugar'], ['Okendo · Donostia', 'Tolosa', 'Hernani', 'Jaizkibel', 'Aiete'])
        self.assertEqual(self.s['tipo'], ['parada', 'estación', '', ''], 'el tipo solo si está en la tabla de textos')
        self.assertEqual(self.s['valor'], ['L97', 'X', '43.1,-2'])

    def test_sugerencias_con_glifo_neutro_solo_en_paradas_y_estaciones_y_sin_emojis(self):
        parada, estacion, biblioteca, calle = self.s['sug']
        self.assertIn('<svg', parada)
        self.assertIn('<svg', estacion)
        self.assertNotIn('<svg', biblioteca)
        self.assertNotIn('<svg', calle)
        self.assertIn('<small>estación · Tolosa</small>', estacion)
        self.assertIn('<small>Donostia</small>', biblioteca, 'sin tipo conocido, solo el municipio')
        self.assertIn('&lt;i&gt;', calle)
        for h in self.s['sug']:
            self.assertNotRegex(h, '[\U0001F300-\U0001FAFF☀-➿]', 'sin emojis como iconos')
        self.assertEqual(self.s['recuento'], ['No lo encontramos', '1 resultado', '4 resultados'], '#410: sin resultados, «No lo encontramos»')
        self.assertEqual(self.s['constantes'], [250, 2, 6, 7])

    def test_a_donde_vas_esta_arriba_en_cerca_y_planifica_ya_no_engancha_la_pestana(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        cerca = html.split('<div id="panel-cerca" hidden>')[1].split('<p class="nota" id="cerca-nota"')[0]
        for pieza in ('<form class="adv" id="adv"', '<label class="sr" for="adv-hasta">A dónde</label>', 'placeholder="A dónde"', 'id="adv-desde"',
                      'data-cuando="ahora"', 'data-cuando="30"', 'data-cuando="60"', 'data-cuando="elegir"', 'id="adv-hora" type="time"', 'id="adv-siguiente"',
                      '<details class="adv-hora-menu" id="adv-hora-menu">', 'id="adv-hora-listo"'):
            self.assertIn(pieza, cerca, f'«¿A dónde vas?» arriba en Cerca: {pieza}')
        self.assertNotIn('id="form-plan"', html, 'el panel viejo de Planifica se retira')
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertNotIn("'Planifica'", js, 'sin el código muerto que enganchaba la pestaña')
        for nombre in ('planifica.js', 'viaje.js', 'buscalugar.js'):
            self.assertNotRegex((FRONTAL / nombre).read_text(encoding='utf-8'), '[\U0001F300-\U0001FAFF☀-➿]', f'{nombre}: sin emojis como iconos')

    def test_la_hora_es_un_desplegable_nativo_y_sin_titulo_viaje_a(self):
        # #387: un <details> (teclado y lector sin menú hecho a mano) con las cuatro opciones y «Listo»; sin el título «Viaje a…» ni ↻ junto al asa
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<details class="adv-hora-menu" id="adv-hora-menu">', html, 'la hora, en un desplegable nativo')
        menu = html.split('<details class="adv-hora-menu" id="adv-hora-menu">')[1].split('</details>')[0]
        for pieza in ('<summary class="adv-hora-chip">', 'id="adv-hora-texto">Salir ahora<', 'data-cuando="ahora"', 'data-cuando="30"',
                      'data-cuando="60"', 'data-cuando="elegir"', 'id="adv-hora-listo"'):
            self.assertIn(pieza, menu, f'el desplegable de la hora: {pieza}')
        self.assertNotIn('role="menu', html)
        self.assertIn('id="adv-actualizar"', html.split('<div class="adv-fila-viaje">')[1].split('id="adv-lista"')[0], '↻ va en la fila de la hora, no junto al asa')
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertNotIn("'Viaje a {p}'", js)
        self.assertIn("t('Salir ahora')", js)

    def test_los_textos_fijos_de_a_donde_vas_estan_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        eu, en = (i18n.split(f'const {d} = {{')[1].split('\n};')[0] for d in ('EU', 'EN'))
        for texto in ('¿A dónde vas?', 'Borrar el destino', 'Cuándo', 'Salir ahora', 'Listo', 'Dentro de 30 minutos',
                      'Dentro de 1 hora', 'Salir a las…', 'Hora de salida', 'Ver el primero del día siguiente', 'Desde', 'Día'):
            self.assertIn(f"'{texto}':", eu, f'euskera: {texto}')
            self.assertIn(f"'{texto}':", en, f'inglés: {texto}')
        # #387: sin título «Viaje a…» (lo dice la caja) ni el «Ahora» suelto (la hora es «Salir ahora ▾»)
        for muerta in ("'Viaje a {p}':", "'Ahora':"):
            self.assertNotIn(muerta, eu + en)
        # #349 C: el campo «Desde» se fue y, con él, su texto de ayuda (i18n.js está en su tope de líneas)
        self.assertNotIn("'Parada, calle, barrio o municipio':", eu + en)


# #250: el buscador de lugares manda `cerca=lat,lon` (redondeado a 3 decimales) para que los nombres repetidos salgan primero
# los más cercanos: el origen, cerca de tu ubicación; el destino, cerca de donde sales. Lo puro y los dos campos, en Node.
HARNES_250 = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
const b = await import(process.argv[2] + '/buscalugar.js');
const consulta = (q, c) => Object.fromEntries(new URLSearchParams(b.consultaLugares(q, c)));
const gros = { lat: 43.32456, lon: -1.97349 }, fuera = { lat: 43.263, lon: -2.935 }, okendo = { lat: 43.3201, lon: -1.9812 }, punto = { lat: 43.31, lon: -1.99 };
// Dos campos como en «¿A dónde vas?» (destino y «Desde») con un fetch falso que apunta lo que se pide
const pedidas = [];
globalThis.fetch = async (url) => { pedidas.push(Object.fromEntries(new URLSearchParams(url.split('?')[1])));
  return { ok: true, json: async () => ({ lugares: [{ id: 'L1', nombre: 'Gros', municipio: 'Donostia', tipo: 'barrio', ...gros }] }) }; };
const campo = (id) => {
  const oyentes = {}, input = { id, value: '', addEventListener: (e, f) => { oyentes[e] = f; } };
  const lista = { hidden: true, innerHTML: '', querySelectorAll: () => [] };
  const c = b.crearBuscaLugar({ input, lista, recuento: { textContent: '' }, alElegir: () => {} });
  return { ...c, escribir: (texto) => { input.value = texto; oyentes.input(); },
    // Intro con lo escrito: busca ya y elige la primera sugerencia
    elegir: async (texto) => { input.value = texto; oyentes.keydown({ key: 'Enter', preventDefault() {} }); await new Promise((r) => setTimeout(r, 20)); } };
};
const espera = () => new Promise((r) => setTimeout(r, b.ESPERA_BUSQUEDA_MS + 50));
const hasta = campo('adv-hasta'), desde = campo('adv-desde');
const ultima = () => pedidas[pedidas.length - 1];
globalThis.estado = { yo: null, puntoCerca: null };
const recorrido = {};
hasta.escribir('Anoeta'); await espera(); recorrido.nada = ultima();
desde.escribir('Gros'); await espera(); recorrido.desdeSinUbicacion = ultima();
await desde.elegir('Gros');
hasta.escribir('Anoeta'); await espera(); recorrido.trasElegirDesde = ultima();
desde.escribir('Gr'); await espera();
hasta.escribir('Anoeta'); await espera(); recorrido.desdeReescrito = ultima();
estado.puntoCerca = punto;
hasta.escribir('Anoeta'); await espera(); recorrido.lugarDeCerca = ultima();
estado.yo = { ...okendo };
hasta.escribir('Anoeta'); await espera(); recorrido.conUbicacion = ultima();
desde.escribir('Gros'); await espera(); recorrido.desdeConUbicacion = ultima();
estado.yo = { ...fuera }; estado.puntoCerca = null;
hasta.escribir('Anoeta'); await espera(); recorrido.fueraDeGipuzkoa = ultima();
console.log(JSON.stringify({
  consulta: [consulta('Anoeta', gros), consulta('Anoeta', null), consulta('Anoeta', { lat: NaN, lon: 1 }), consulta('Anoeta', { lat: 43.0005, lon: -2 })],
  punto: {
    destinoConUbicacion: b.puntoCerca(false, { yo: okendo, desde: gros, punto }),
    destinoConDesde: b.puntoCerca(false, { yo: null, desde: gros, punto }),
    destinoFueraConDesde: b.puntoCerca(false, { yo: fuera, desde: gros }),
    destinoConLugar: b.puntoCerca(false, { yo: null, desde: null, punto }),
    destinoSinNada: b.puntoCerca(false, { yo: null, desde: null, punto: null }),
    origenConUbicacion: b.puntoCerca(true, { yo: okendo, desde: gros, punto }),
    origenSinUbicacion: b.puntoCerca(true, { yo: null, desde: gros, punto }),
    origenFuera: b.puntoCerca(true, { yo: fuera }),
  },
  recorrido,
}));
"""


class TestBuscaLugarCerca250(unittest.TestCase):
    """#250: «Anoeta» desde Gros propone primero la estación de Donostia: el buscador manda `cerca` (3 decimales) según el campo."""

    _salida = None

    @property
    def s(self):
        if TestBuscaLugarCerca250._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar buscalugar.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h250.mjs'
                guion.write_text(HARNES_250, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestBuscaLugarCerca250._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestBuscaLugarCerca250._salida

    def test_cerca_va_con_tres_decimales_y_solo_si_hay_punto(self):
        con, sin, roto, redondo = self.s['consulta']
        self.assertEqual(con, {'q': 'Anoeta', 'n': '6', 'cerca': '43.325,-1.973'}, '3 decimales (~100 m), no la posición exacta')
        self.assertEqual(sin, {'q': 'Anoeta', 'n': '6'}, 'sin punto no se manda `cerca`')
        self.assertEqual(roto, {'q': 'Anoeta', 'n': '6'}, 'una coordenada que no es un número no se manda')
        self.assertEqual(redondo['cerca'], '43.001,-2.000')

    def test_el_destino_se_busca_cerca_de_donde_sales(self):
        p = self.s['punto']
        self.assertEqual(p['destinoConUbicacion'], {'lat': 43.3201, 'lon': -1.9812}, 'con ubicación útil sales de ahí (no hay «Desde»)')
        self.assertEqual(p['destinoConDesde'], {'lat': 43.32456, 'lon': -1.97349}, 'sin ubicación, lo elegido en «Desde»')
        self.assertEqual(p['destinoFueraConDesde'], {'lat': 43.32456, 'lon': -1.97349}, 'fuera de Gipuzkoa la ubicación no sirve: «Desde»')
        self.assertEqual(p['destinoConLugar'], {'lat': 43.31, 'lon': -1.99}, 'sin «Desde», el lugar elegido en Cerca (es la salida)')
        self.assertIsNone(p['destinoSinNada'])

    def test_el_origen_se_busca_cerca_de_tu_ubicacion(self):
        p = self.s['punto']
        self.assertEqual(p['origenConUbicacion'], {'lat': 43.3201, 'lon': -1.9812})
        self.assertIsNone(p['origenSinUbicacion'], 'el origen no se busca cerca de sí mismo')
        self.assertIsNone(p['origenFuera'], 'una ubicación fuera de Gipuzkoa no ordena nada')

    def test_los_campos_mandan_cerca_segun_lo_elegido(self):
        r = self.s['recorrido']
        self.assertNotIn('cerca', r['nada'], 'sin ubicación ni origen, no se manda')
        self.assertNotIn('cerca', r['desdeSinUbicacion'])
        self.assertEqual(r['trasElegirDesde']['cerca'], '43.325,-1.973', 'el destino, cerca del origen elegido (Gros)')
        self.assertNotIn('cerca', r['desdeReescrito'], 'al reescribir «Desde», lo elegido se olvida')
        self.assertEqual(r['lugarDeCerca']['cerca'], '43.310,-1.990')
        self.assertEqual(r['conUbicacion']['cerca'], '43.320,-1.981', 'con ubicación, el destino se busca cerca de ti')
        self.assertEqual(r['desdeConUbicacion']['cerca'], '43.320,-1.981', 'el origen, cerca de tu ubicación')
        self.assertNotIn('cerca', r['fueraDeGipuzkoa'])


# #234: la fila de cada opción de «¿A dónde vas?» (salida de casa – llegada, duración, minutos a pie y etiqueta) y el orden
# de la lista por llegada. Lo puro de viaje.js, en Node, con los diccionarios reales de i18n.js.
HARNES_234 = r"""
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
const dir = process.argv[2];
// i18n.js es un script clásico: se evalúa con lo mínimo del navegador y se sacan sus diccionarios
const caja = { localStorage: { getItem: () => null }, navigator: { languages: ['es'] },
  document: { documentElement: { classList: { add() {} }, dataset: {} } } };
vm.createContext(caja);
vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => readFileSync(dir + '/' + f, 'utf8')).join('') + '\n;globalThis.__dic = { eu: EU, en: EN };', caja);
const DIC = { es: {}, ...caja.__dic };
globalThis.idioma = 'es';
globalThis.t = (k, p) => { let s = DIC[globalThis.idioma][k] || k; if (p) s = s.replace(/\{(\w+)\}/g, (_, a) => p[a] ?? ''); return s; };
const v = await import(dir + '/viaje.js');

const min = (h) => { const [a, b] = h.split(':').map(Number); return a * 60 + b; };
const lugar = (nombre) => ({ id: nombre, nombre, lat: 43.3, lon: -1.98 });
const pie = (salida, llegada, minutos, metros = minutos * 70) => ({ tipo: 'pie', salida, llegada, minutos, metros, desde: lugar('a'), hasta: lugar('b'), trazo: [] });
const veh = (salida, llegada, linea, desde, tr = null) => ({ tipo: 'viaje', salida, llegada, linea, color: '#7a2a8a', operador: 'Euskotren', destino_linea: 'Hendaia',
  paradas: 2, desde: lugar(desde), hasta: lugar('Anoeta'), tiempo_real: tr, trazo: [] });
const it = (tramos, salida, llegada, extra = {}) => ({ salida, llegada, duracion_min: min(llegada) - min(salida), tramos,
  transbordos: Math.max(0, tramos.filter((x) => x.tipo !== 'pie').length - 1), etiqueta: null, ...extra });
const visible = (h) => h.replace(/<span class="sr">[^<]*<\/span>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const oido = (h) => h.replace(/<span[^>]*aria-hidden="true"[^>]*>[^<]*<\/span>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
// Las tres líneas de la fila (null si no está)
const lineas = (h) => ['adv-hora', 'adv-que', 'adv-llega'].map((c) => {
  const m = h.match(new RegExp(`<span class="${c}">([\\s\\S]*?)</span>\\s*(?=<span class="(adv-que|adv-llega|chev)")`));
  return m ? visible(m[1]) : null; });

// Gros → Anoeta, domingo 11:00: 15 min a pie hasta Kontxa-Zentroa y el Topo de 11:18
const gros = it([pie('11:03', '11:18', 15, 1050), veh('11:18', '11:22', 'T1', 'Kontxa-Zentroa')], '11:03', '11:22', { etiqueta: 'la más rápida' });
const directa = it([pie('11:00', '11:05', 5), veh('11:05', '11:26', '28', 'Gros')], '11:00', '11:26', { etiqueta: 'la más directa' });
const dos = it([pie('10:55', '10:58', 3), veh('10:58', '11:10', '5', 'Gros'), veh('11:14', '11:26', '17', 'Amara')], '10:55', '11:26', { etiqueta: 'la más directa' });
const larga = it([veh('09:00', '10:05', 'A1', 'Donostia')], '09:00', '10:05');
const andando = { ...it([pie('08:00', '08:25', 25, 650)], '08:00', '08:25'), caminando_m: 650, etiqueta: 'la más rápida' };
const buho = it([pie('23:40', '23:45', 5), veh('23:50', '24:15', 'B4', 'Bulebar')], '23:40', '24:15');

const fila = (x, l = 'es') => { globalThis.idioma = l; const h = v.htmlFila(x, 0); globalThis.idioma = 'es'; return h; };
const etqs = (x) => Object.fromEntries(['es', 'eu', 'en'].map((l) => { globalThis.idioma = l; const e = v.etiquetaOpcion(x); globalThis.idioma = 'es'; return [l, e]; }));
const orden = (lista) => v.ordenarOpciones(lista).map((x) => x.id);
const o = (id, salida, llegada, pieMin = 0, soloPie = false) => ({ id, salida, llegada, duracion_min: min(llegada) - min(salida),
  tramos: soloPie ? [pie(salida, llegada, pieMin)] : [...(pieMin ? [pie(salida, salida, pieMin)] : []), veh(salida, llegada, '5', 'x')] });

// #236: la lista envejece. Gros (sal 11:03) pedido hoy a las 11:00
const hoy = '2026-12-13', ayer = '2026-12-12', manana = '2026-12-14';
const pasada = (x, fecha, ahora, ahoraFecha = hoy) => v.salidaPasada(x, { fecha, hora: '11:00' }, { fecha: ahoraFecha, hora: ahora });
console.log(JSON.stringify({
  caduca: {
    antes: pasada(gros, hoy, '11:02'), justo: pasada(gros, hoy, '11:03'), despues: pasada(gros, hoy, '11:04'), cinco: pasada(gros, hoy, '11:05'),
    andando: pasada(andando, hoy, '23:59'), manana: pasada(gros, manana, '11:30'), deAyer: pasada(gros, ayer, '00:05'),
    buhoAntes: pasada(buho, hoy, '23:39'), buhoDespuesDeMedianoche: pasada(buho, hoy, '00:10', manana),
    madrugadaNoPasada: v.salidaPasada({ ...buho, salida: '24:20' }, { fecha: hoy, hora: '23:00' }, { fecha: manana, hora: '00:10' }),
    sinDatos: [v.salidaPasada(null, { fecha: hoy }, { fecha: hoy, hora: '11:00' }), v.salidaPasada(gros, null, { fecha: hoy, hora: '12:00' })],
    revisar: [v.hayQueRevisar({ fecha: hoy }, { fecha: hoy, hora: '11:00' }), v.hayQueRevisar({ fecha: ayer }, { fecha: hoy, hora: '00:10' }),
      v.hayQueRevisar({ fecha: manana }, { fecha: hoy, hora: '23:50' }), v.hayQueRevisar({ fecha: '2026-12-15' }, { fecha: hoy, hora: '23:50' }),
      v.hayQueRevisar(null, { fecha: hoy, hora: '11:00' })],
    // Medianoche hacia delante: a las 23:50 se pide «+30 min» (mañana 00:20); la de las 00:30 caduca a las 00:31 de mañana
    mananaCaduca: [v.salidaPasada({ ...gros, salida: '00:30' }, { fecha: manana, hora: '00:20' }, { fecha: hoy, hora: '23:55' }),
      v.salidaPasada({ ...gros, salida: '00:30' }, { fecha: manana, hora: '00:20' }, { fecha: manana, hora: '00:31' })],
    cada: v.REVISION_MS,
    alActualizar: [v.cuandoAlActualizar('elegir', { fecha: hoy, hora: '11:05' }, { fecha: hoy, hora: '11:00' }),
      v.cuandoAlActualizar('elegir', { fecha: hoy, hora: '11:05' }, { fecha: hoy, hora: '12:00' }),
      v.cuandoAlActualizar('elegir', { fecha: hoy, hora: '11:05' }, { fecha: manana, hora: '08:00' }),
      v.cuandoAlActualizar('ahora', { fecha: hoy, hora: '11:05' }, null), v.cuandoAlActualizar('30', { fecha: hoy, hora: '11:05' }, null),
      // Medianoche hacia atrás: elegido ayer a las 23:30 y actualizado hoy a las 00:05 (pediría esta noche a las 23:30)
      v.cuandoAlActualizar('elegir', { fecha: hoy, hora: '00:05' }, { fecha: ayer, hora: '23:30' }),
      v.cuandoAlActualizar('elegir', { fecha: ayer, hora: '23:50' }, { fecha: hoy, hora: '00:30' })],
    // La revisión con un reloj falso: nunca dos intervalos; parar y arrancar(false) no dejan ninguno
    revision: (() => { const vivos = new Map(); let n = 0, llamadas = 0;
      const reloj = { setInterval: (f, ms) => { vivos.set(++n, { f, ms }); return n; }, clearInterval: (id) => { vivos.delete(id); } };
      const r = v.crearRevision(() => { llamadas++; }, undefined, reloj), paso = [];
      r.arrancar(true); paso.push([vivos.size, r.activa, [...vivos.values()][0].ms]);
      r.arrancar(true); paso.push([vivos.size, r.activa]);
      [...vivos.values()][0].f(); paso.push(llamadas);
      r.parar(); paso.push([vivos.size, r.activa]);
      r.arrancar(true); r.arrancar(false); paso.push([vivos.size, r.activa]);
      r.parar(); paso.push(vivos.size);
      return paso; })(),
  },
  gros: { lineas: lineas(fila(gros)), oido: oido(fila(gros)), eu: visible(fila(gros, 'eu')), en: visible(fila(gros, 'en')),
    euOido: oido(fila(gros, 'eu')), enOido: oido(fila(gros, 'en')) },
  directa: lineas(fila(directa)), dos: { lineas: lineas(fila(dos)), html: fila(dos) }, larga: lineas(fila(larga)),
  andando: { visible: visible(fila(andando)), lineas: lineas(fila(andando)), eu: visible(fila(andando, 'eu')), en: visible(fila(andando, 'en')) },
  buho: visible(fila(buho)),
  etiquetas: { rapida: etqs(gros), directa: etqs(directa), menos: etqs(dos), rara: etqs({ ...gros, etiqueta: 'la más bonita' }),
    nula: etqs({ ...gros, etiqueta: null }), andando: etqs(andando) },
  duracion: [5, 59, 60, 65, 125].map((n) => v.textoDuracion(n)),
  aPie: [v.minutosAPie(gros), v.minutosAPie(dos), v.minutosAPie(larga)],
  orden: {
    llegada: orden([o('a', '11:00', '11:26'), o('b', '11:03', '11:22'), o('c', '11:05', '11:29')]),
    empateSalida: orden([o('pronto', '10:50', '11:22'), o('tarde', '11:03', '11:22')]),
    empatePie: orden([o('mucho', '11:03', '11:22', 12), o('poco', '11:03', '11:22', 4)]),
    empateTotal: orden([o('primera', '11:03', '11:22'), o('segunda', '11:03', '11:22')]),
    medianoche: orden([o('pasada', '23:55', '24:05'), o('antes', '23:30', '23:50')]),
    andandoEmpata: orden([o('bus', '11:10', '11:22'), o('pie', '11:00', '11:22', 22, true)]),
    // #236: con la misma llegada, antes la de menos transbordos aunque deje salir antes o se ande más
    transbordo: orden([{ ...o('cambia', '11:10', '11:22'), transbordos: 1 }, o('directa', '10:58', '11:22', 9)]),
    transbordoSinDato: orden([{ id: 'dos', salida: '11:10', llegada: '11:22', tramos: [veh('11:10', '11:15', '5', 'x'), veh('11:16', '11:22', '17', 'y')] },
      o('una', '11:00', '11:22')]),
    noMuta: (() => { const l = [o('x', '11:00', '11:30'), o('y', '11:00', '11:10')]; v.ordenarOpciones(l); return l.map((x) => x.id); })(),
    vacia: [v.ordenarOpciones(undefined), v.ordenarOpciones([])],
  },
  // Cada caso: cuánto se desplaza y dónde quedan, después, la primera fila y el borde de arriba de la nota (px de pantalla)
  desplazar: [{ nota: 300, notaFin: 316, fila: 320 }, { nota: null, fila: 324 }, { nota: 300, notaFin: 318, fila: 322, zoom: 1.2 },
    { nota: 300, notaFin: 352, fila: 358 }, { nota: 300, notaFin: 324, fila: 331, zoom: 1.25 }].map((c) => {
    const d = v.desplazarALista({ cuerpo: 100, ...c }), z = c.zoom || 1;
    return { d: Math.round(d * 100) / 100, fila: Math.round(c.fila - 100 - d * z), nota: c.nota == null ? null : Math.round(c.nota - 100 - d * z),
      notaFin: c.notaFin == null ? null : Math.round(c.notaFin - 100 - d * z) }; }),
  empate: (() => { const otra = it([veh('11:10', '11:22', '28', 'Gros')], '11:10', '11:22');
    return { conEmpate: v.etiquetaOpcion(gros, [gros, otra]), sinEmpate: v.etiquetaOpcion(gros, [gros, directa]), fila: lineas(v.htmlFila(gros, 0, [otra, gros]))[2],
      directaConEmpate: v.etiquetaOpcion(directa, [directa, { ...otra, llegada: '11:26' }]) }; })(),
}));
"""


class TestFilasViaje234(unittest.TestCase):
    """#234: cada opción dice cuándo salir de casa, cuándo llegas, cuánto dura, cuánto se anda y qué la distingue."""

    _salida = None

    @property
    def s(self):
        if TestFilasViaje234._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar viaje.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h234.mjs'
                guion.write_text(HARNES_234, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestFilasViaje234._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestFilasViaje234._salida

    def test_gros_anoeta_dice_cuando_salir_de_casa_y_cuanto_se_anda(self):
        l1, l2, l3 = self.s['gros']['lineas']
        self.assertEqual(l1, '11:03 – 11:22 19 min', 'salida de casa – llegada y la duración, no la hora del Topo')
        self.assertEqual(l2, 'T1 11:18 · Kontxa-Zentroa', 'la placa, la hora de subir y la parada')
        self.assertEqual(l3, 'Llega antes 15 min a pie horario', 'etiqueta, minutos a pie y horario')

    def test_la_fila_en_euskera_e_ingles(self):
        g = self.s['gros']
        self.assertEqual(g['eu'], '11:03 – 11:22 19 min T1 11:18 · Kontxa-Zentroa Lehenago iristen da 15 min oinez ordutegia ›')
        self.assertEqual(g['en'], '11:03 – 11:22 19 min T1 11:18 · Kontxa-Zentroa Arrives first 15 min walk scheduled ›')

    def test_el_lector_de_pantalla_oye_sal_a_las_llegas_y_desde(self):
        g = self.s['gros']
        self.assertTrue(g['oido'].startswith('Sal a las 11:03 llegas 11:22 19 min T1 11:18 desde Kontxa-Zentroa'), g['oido'])
        self.assertNotIn('–', g['oido'], 'el guion entre horas no se lee')
        self.assertNotIn('·', g['oido'], 'los separadores no se leen')
        self.assertTrue(g['euOido'].startswith('Irteera 11:03 iritsiera 11:22'), g['euOido'])
        self.assertTrue(g['enOido'].startswith('Leave at 11:03 arrive 11:22'), g['enOido'])

    def test_la_hora_del_vehiculo_se_omite_si_es_la_de_salir(self):
        self.assertEqual(self.s['larga'][1], 'A1 Donostia', 'sin andar al principio, la hora de subir es la de salir: no se repite')
        self.assertEqual(self.s['larga'][2], 'horario', 'sin minutos a pie ni etiqueta, solo «horario»')

    def test_placas_en_orden_con_separador_que_no_se_lee(self):
        self.assertEqual(self.s['dos']['lineas'][1], '5 › 17 10:58 · Gros')
        self.assertIn('<span class="adv-tras" aria-hidden="true">›</span>', self.s['dos']['html'])

    def test_duracion_desde_una_hora_con_horas_y_minutos(self):
        self.assertEqual(self.s['duracion'], ['5 min', '59 min', '1 h', '1 h 5 min', '2 h 5 min'], 'como Google Maps: «1 h» y «1 h 5 min»')
        self.assertEqual(self.s['larga'][0], '09:00 – 10:05 1 h 5 min')

    def test_minutos_a_pie_suman_todos_los_tramos_a_pie(self):
        self.assertEqual(self.s['aPie'], [15, 3, 0])

    def test_etiquetas_en_tres_idiomas_y_una_desconocida_no_se_pinta(self):
        e = self.s['etiquetas']
        self.assertEqual(e['rapida'], {'es': 'Llega antes', 'eu': 'Lehenago iristen da', 'en': 'Arrives first'})
        self.assertEqual(e['directa'], {'es': 'Sin transbordo', 'eu': 'Aldaketarik gabe', 'en': 'No changes'})
        self.assertEqual(e['menos'], {'es': 'Menos transbordos', 'eu': 'Aldaketa gutxiago', 'en': 'Fewer changes'},
                         '«la más directa» con un transbordo no es «sin transbordo»')
        self.assertEqual(e['rara'], {'es': '', 'eu': '', 'en': ''}, 'un valor que no conocemos no se pinta')
        self.assertEqual(e['nula'], {'es': '', 'eu': '', 'en': ''})
        self.assertEqual(self.s['directa'][2], 'Sin transbordo 5 min a pie horario')

    def test_andando_dice_a_pie_sin_rango_ni_etiqueta(self):
        a = self.s['andando']
        self.assertEqual(a['lineas'], ['A pie 25 min', '650 m · llegas 08:25', None], 'sin L3: ni etiqueta (aunque la API la mande) ni «horario»')
        self.assertNotIn('–', a['visible'], 'andando no lleva rango')
        self.assertEqual(self.s['etiquetas']['andando'], {'es': '', 'eu': '', 'en': ''})
        self.assertEqual(a['eu'], 'Oinez 25 min 650 m · iritsiera 08:25 ›')
        self.assertEqual(a['en'], 'On foot 25 min 650 m · arrive 08:25 ›')

    def test_mas_un_dia_una_sola_vez_en_orden_de_lectura(self):
        b = self.s['buho']
        self.assertEqual(b, '23:40 – 00:15 35 min B4 23:50 · Bulebar 5 min a pie horario ›', '#480: 35 min después no es «otro día»')
        self.assertNotIn('24:', b)

    def test_la_lista_se_ordena_por_llegada(self):
        o = self.s['orden']
        self.assertEqual(o['llegada'], ['b', 'a', 'c'], 'llegadas 11:22, 11:26, 11:29')
        self.assertEqual(o['empateSalida'], ['tarde', 'pronto'], 'si llegan a la vez, primero la que deja salir más tarde')
        self.assertEqual(o['empatePie'], ['poco', 'mucho'], 'y después la que menos se anda')
        self.assertEqual(o['empateTotal'], ['primera', 'segunda'], 'empate total: el orden de la API')
        self.assertEqual(o['medianoche'], ['antes', 'pasada'], '24:05 va después de 23:50')
        self.assertEqual(o['andandoEmpata'], ['pie', 'bus'], 'andando, si empata en la llegada, va primero')
        self.assertEqual(o['transbordo'], ['directa', 'cambia'],
                         '#236: con la misma llegada, antes la de menos transbordos (Google Maps, Citymapper), aunque salga antes y se ande más')
        self.assertEqual(o['transbordoSinDato'], ['una', 'dos'], 'sin `transbordos` en la respuesta, se cuentan los vehículos')
        self.assertEqual(o['noMuta'], ['x', 'y'], 'no cambia la lista de la respuesta')
        self.assertEqual(o['vacia'], [[], []])

    def test_la_hoja_llega_a_la_primera_opcion_sin_un_trozo_suelto_de_la_nota(self):
        # El punto suelto bajo «Hoy · hh:mm» era el final de «3 opciones», cortado al desplazar hasta la primera fila. Y la
        # primera opción sigue a 30 px o menos del borde (el humo lo exige: en eu con letra grande la nota no cabe)
        corta, sin_nota, grande_cabe, aviso, grande_no_cabe = self.s['desplazar']
        self.assertEqual(corta, {'d': 196, 'fila': 24, 'nota': 4, 'notaFin': 20}, 'una línea: la nota entera a la vista, 4 px de aire')
        self.assertEqual(sin_nota, {'d': 216, 'fila': 8, 'nota': None, 'notaFin': None}, 'sin nota, la fila con 8 px de aire')
        self.assertEqual(grande_cabe['nota'], 5, f'con zoom 1,2, si cabe, también la nota entera: {grande_cabe}')
        self.assertEqual(aviso, {'d': 252, 'fila': 6, 'nota': -52, 'notaFin': 0},
                         'con un aviso de varias líneas manda la fila: la nota sale entera por arriba, nada suelto')
        self.assertEqual(grande_no_cabe['notaFin'], 0, grande_no_cabe)
        self.assertLessEqual(grande_no_cabe['fila'], 30, grande_no_cabe)
        for caso in self.s['desplazar']:
            self.assertTrue(0 <= caso['fila'] <= 30, f'la primera opción a 30 px o menos del borde: {caso}')
            self.assertTrue(caso['nota'] is None or caso['nota'] >= 0 or caso['notaFin'] <= 0, f'la nota, entera o fuera, nunca partida: {caso}')

    def test_llega_antes_no_se_pinta_si_otra_llega_en_el_mismo_minuto(self):
        e = self.s['empate']
        self.assertEqual(e['conEmpate'], '', 'con otra opción que llega a las 11:22 también, «Llega antes» no es verdad')
        self.assertEqual(e['sinEmpate'], 'Llega antes')
        self.assertEqual(e['fila'], '15 min a pie horario', 'la fila tampoco la pinta')
        self.assertEqual(e['directaConEmpate'], 'Sin transbordo', 'el empate solo afecta a «Llega antes»')

    def test_236_una_opcion_caduca_cuando_pasa_su_hora_de_salir_de_casa(self):
        c = self.s['caduca']
        self.assertEqual([c['antes'], c['justo'], c['despues'], c['cinco']], [False, False, True, True],
                         'sal 11:03: a las 11:03 aún vale; a las 11:04 ya no')
        self.assertFalse(c['andando'], '«A pie» no caduca: se sale cuando se quiere')
        self.assertFalse(c['manana'], 'un viaje de mañana no caduca hoy')
        self.assertTrue(c['deAyer'], 'la lista pedida ayer (app abierta desde anoche) ya pasó')
        self.assertFalse(c['buhoAntes'])
        self.assertTrue(c['buhoDespuesDeMedianoche'], 'sal 23:40 de hoy: pasada la medianoche, ya pasó')
        self.assertFalse(c['madrugadaNoPasada'], 'sal 24:20 del día pedido: a las 00:10 del día siguiente aún vale')
        self.assertEqual(c['sinDatos'], [False, False])

    def test_236_se_revisa_cada_30_s_un_viaje_de_hoy_y_actualizar_no_salta_a_manana(self):
        c = self.s['caduca']
        self.assertEqual(c['cada'], 30000)
        self.assertEqual(c['revisar'], [True, True, True, False, False],
                         'hoy, ayer (app abierta desde anoche) y mañana (a las 23:50, «+30 min»); pasado mañana aún no puede caducar')
        self.assertEqual(c['mananaCaduca'], [False, True], 'pedido a las 23:50 para las 00:20: la de las 00:30 caduca a las 00:31')
        self.assertEqual(c['alActualizar'], ['ahora', 'elegir', 'elegir', 'ahora', '30', 'ahora', 'elegir'],
                         '«Salir a las 11:00» a las 11:05 pide desde ahora (si no, saltaría a mañana); lo elegido ayer a las 23:30, '
                         'a las 00:05, también (si no, pediría esta noche); lo de las 00:30 de hoy, a las 23:50 de ayer, aún no')

    def test_236_la_revision_nunca_deja_dos_intervalos_y_se_para_del_todo(self):
        # Al cerrar el viaje, al pedir otro y con la app oculta se llama a parar; el humo comprueba en la página que tras ✕ no queda ninguno
        self.assertEqual(self.s['caduca']['revision'], [[1, True, 30000], [1, True], 1, [0, False], [0, False], 0])

    def test_la_lista_ordenada_es_la_que_usan_la_fila_el_detalle_y_el_mapa(self):
        # Tras reordenar, al tocar una fila se abre esa opción: pintar guarda la lista ordenada y alternar(i) la usa
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        m = re.search(r'function pintar\(d, aviso, criterio\) \{(.*?)\n  \}', js, re.S)
        self.assertIsNotNone(m, '#503: pintar recibe el criterio con el que se pidió')
        cuerpo = m.group(1)
        self.assertIn('const its = hecho.llegada ? ordenarOpciones(d.itinerarios) : [];', cuerpo, '#503: sin `modo: "llegada"`, nada')
        self.assertIn('v.datos = { ...d, itinerarios: its };', cuerpo)
        self.assertIn('pintarFilas();', cuerpo, '#400: las filas, en una función que también usa el cambio de idioma')
        filas = re.search(r'function pintarFilas\(\) \{(.*?)\n  \}', js, re.S).group(1)
        self.assertIn('const its = v.datos.itinerarios;', filas, 'las filas salen de la lista ordenada que guarda pintar')
        self.assertIn('its.map((it, i) => `<li>${htmlFila(it, i, its, v.aprox, v.momento, ya, v.criterio)}</li>`)', filas)
        self.assertIn('htmlDetalle(v.datos.itinerarios[i]', js)
        self.assertIn('dibujar(v.datos.itinerarios[i])', js)


# #255: los tramos a pie, por la calle si el planificador manda `trazado`; si no, o si viene mal, la recta de siempre. Lo puro
# de viaje.js en Node; que la página dibuja esos puntos y los encuadra lo comprueba el humo (comprobar_pie_trazado)
HARNES_PIE_255 = r"""
globalThis.idioma = 'es';
globalThis.t = (k, p) => (p ? k.replace(/\{(\w+)\}/g, (_, a) => p[a] ?? '') : k);
const v = await import(process.argv[2] + '/viaje.js');
const recta = [[43.30, -1.98], [43.31, -1.97]];
const calle = [[43.30, -1.98], [43.305, -1.985], [43.31, -1.97]];
const pie = (trazado) => ({ tipo: 'pie', trazo: recta, ...(trazado === undefined ? {} : { trazado }) });
const r = (x) => v.trazoPie(x);
const largo = (n) => Array.from({ length: n }, (_, i) => [43.3 + i / 1e5, -1.98]);
// Uno largo cuyos extremos son los del tramo (si no, se descartaría por eso y no por el tamaño)
const pieLargo = (n) => ({ tipo: 'pie', trazo: [[43.3, -1.98], [43.3 + (n - 1) / 1e5, -1.98]], trazado: largo(n) });
const muchos = r(pieLargo(3000));
const girado = calle.map(([a, b]) => [b, a]);
console.log(JSON.stringify({
  conTrazado: r(pie(calle)), sinTrazado: r(pie()), nulo: r(pie(null)),
  malos: [r(pie('43.3,-1.98')), r(pie({ 0: [43.3, -1.98] })), r(pie([[43.3, -1.98]])), r(pie([])),
    r(pie([[43.3, -1.98], ['43.31', '-1.97']])), r(pie([[43.3, -1.98], [NaN, -1.97]])), r(pie([[43.3, -1.98], [null, null]])),
    r(pie([[43.3, -1.98], [91, -1.97]])), r(pie([[43.3, -1.98], [43.31, 181]])), r(pie([[43.3, -1.98], [43.31]])),
    r(pie([[43.3, -1.98], 'x'])), r(pie([[43.3, -1.98], [43.31, Infinity]]))],
  enorme: (() => { const x = pieLargo(v.MAX_TRAZADO_PIE + 1); return { d: r(x), recta: v.trazoPie(x) === x.trazo }; })(),
  muchos: { n: muchos.length, primero: muchos[0], ultimo: muchos[muchos.length - 1], tope: v.PUNTOS_PIE,
    enOrden: muchos.every((p, i) => i === 0 || p[0] > muchos[i - 1][0]) },
  copia: (() => { const c = [[43.3, -1.98, 12], [43.31, -1.97, 13]], d = r(pie(c)); return { d, otro: d !== c && d[0] !== c[0] }; })(),
  sinTramo: [r(null), r(undefined)],
  // Extremos lejos de los del tramo: [lon, lat] (dentro de rango, pero en otro sitio), o que acaba a ~550 m del destino
  extremos: { girado: r(pie(girado)), lejosFin: r(pie([[43.30, -1.98], [43.305, -1.985], [43.315, -1.97]])),
    cerca: r(pie([[43.3009, -1.98], [43.31, -1.9712]])), tope: v.EXTREMO_PIE_M,
    sinRecta: r({ tipo: 'pie', desde: { lat: 43.30, lon: -1.98 }, hasta: { lat: 43.31, lon: -1.97 }, trazado: calle }),
    sinRectaGirado: r({ tipo: 'pie', desde: { lat: 43.30, lon: -1.98 }, hasta: { lat: 43.31, lon: -1.97 }, trazado: girado }) ?? null,
    sinNada: r({ tipo: 'pie', trazado: calle }) ?? null },
}));
"""


class TestPieTrazado255(unittest.TestCase):
    """#255: «Ver en el mapa» dibuja los tramos a pie por la calle con el `trazado` del planificador; sin él o malo, la recta."""

    _salida = None

    @property
    def s(self):
        if TestPieTrazado255._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar viaje.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h255.mjs'
                guion.write_text(HARNES_PIE_255, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestPieTrazado255._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestPieTrazado255._salida

    RECTA = [[43.30, -1.98], [43.31, -1.97]]

    def test_con_trazado_sigue_la_calle(self):
        self.assertEqual(self.s['conTrazado'], [[43.30, -1.98], [43.305, -1.985], [43.31, -1.97]])

    def test_sin_trazado_la_recta_de_siempre(self):
        self.assertEqual(self.s['sinTrazado'], self.RECTA, 'un planificador antiguo no manda trazado: la recta')
        self.assertEqual(self.s['nulo'], self.RECTA)
        self.assertEqual(self.s['sinTramo'], [None, None], 'sin tramo, nada (y sin excepción)')

    def test_un_trazado_malo_se_ignora_entero_y_vuelve_la_recta(self):
        # No es una lista, menos de 2 puntos, texto, NaN, null, fuera de rango, un punto cojo o no finito: nunca un trozo
        for i, x in enumerate(self.s['malos']):
            self.assertEqual(x, self.RECTA, f'caso malo {i}')

    def test_un_trazado_enorme_no_cuelga_el_movil(self):
        self.assertTrue(self.s['enorme']['recta'], 'por encima del tope ni se recorre: la recta')
        m = self.s['muchos']
        self.assertEqual(m['n'], m['tope'], 'uno largo se aclara hasta el tope de puntos')
        self.assertEqual(m['primero'], [43.3, -1.98], 'sin perder el principio')
        self.assertEqual(m['ultimo'], [43.3 + 2999 / 1e5, -1.98], 'ni el final del tramo')
        self.assertTrue(m['enOrden'])

    def test_un_trazado_que_no_empieza_y_acaba_en_el_tramo_se_descarta(self):
        e = self.s['extremos']
        self.assertEqual(e['tope'], 300)
        self.assertEqual(e['girado'], self.RECTA, 'en orden [lon, lat] (en rango, pero en otro sitio): la recta')
        self.assertEqual(e['lejosFin'], self.RECTA, 'acaba a unos 550 m del final del tramo: la recta')
        self.assertEqual(e['cerca'], [[43.3009, -1.98], [43.31, -1.9712]], 'a unos 100 m de los extremos vale')
        self.assertEqual(e['sinRecta'], [[43.30, -1.98], [43.305, -1.985], [43.31, -1.97]], 'sin recta, los extremos salen de desde y hasta')
        self.assertIsNone(e['sinRectaGirado'], 'sin recta y girado: nada que dibujar, sin excepción')
        self.assertIsNone(e['sinNada'], 'sin extremos con los que comparar, no se dibuja un trazado sin comprobar')

    def test_se_dibuja_una_copia_con_lat_y_lon(self):
        self.assertEqual(self.s['copia']['d'], self.RECTA[:1] + [[43.31, -1.97]], 'solo lat y lon (Leaflet leería un tercer valor como altura)')
        self.assertTrue(self.s['copia']['otro'], 'no se toca la respuesta de la API')

    def test_el_mapa_usa_el_trazado_en_el_dibujo_y_en_el_encuadre(self):
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        cuerpo = re.search(r'function dibujar\(it\) \{(.*?)\n  \}', js, re.S).group(1)
        self.assertIn("x.tipo === 'pie' ? trazoPie(x) : x.trazo]", cuerpo)
        self.assertIn('puntos.push(...trazo)', cuerpo, 'el encuadre del viaje incluye los puntos del trazado')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_pie_trazado(nav, base, cache, a.lengua, a.ancho, a.con_ubicacion, a.capturas)', humo)


HARNES_CENTRAR_UBICACION = r"""
// #205: ⌖ deja tu punto en el centro de lo que se ve (sin cabecera, barra ni hoja) y con zoom 17. Mapa con proyección de
// Mercator de verdad: dónde cae el punto se calcula desde la vista final, no desde la implementación.
const ce = await import(process.argv[2] + '/cerca.js');
const rects = {}, els = {}, temporizadores = [];
const caja = (top, left, bottom, right) => ({ top, left, bottom, right, width: right - left, height: bottom - top });
globalThis.t = (x) => x;
const el = (s) => (els[s] ||= { hidden: false, textContent: '', innerHTML: '', dataset: {}, listeners: {}, addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} },
  getBoundingClientRect: () => rects[s] || caja(0, 0, 0, 0), focus() {}, querySelectorAll: () => [], closest: () => null, contains: () => false });
globalThis.document = { querySelector: el, querySelectorAll: () => [], body: { dataset: { vista: 'cerca' } }, activeElement: null };
globalThis.window = { isSecureContext: true };
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
let fix = null;
Object.defineProperty(globalThis, 'navigator', { value: { geolocation: { getCurrentPosition: (ok) => ok({ coords: fix }) } }, configurable: true });
globalThis.setInterval = () => 1; globalThis.clearInterval = () => {};
globalThis.setTimeout = (f, ms) => { temporizadores.push(ms); return 1; }; globalThis.clearTimeout = () => {};
const proj = (ll, z) => { const [lat, lon] = Array.isArray(ll) ? ll : [ll.lat, ll.lng ?? ll.lon]; const s = 256 * 2 ** z, r = lat * Math.PI / 180;
  return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s }; };
const unproj = (p, z) => { const s = 256 * 2 ** z; return { lat: 180 / Math.PI * Math.atan(Math.sinh(Math.PI - 2 * Math.PI * p.y / s)), lng: p.x / s * 360 - 180 }; };
// `tam` es el tamaño que Leaflet cree que tiene el mapa: centra con él y solo cambia con invalidateSize, como el de verdad
let cajaMapa, tam, vista = null;
const mapa = { getContainer: () => ({ getBoundingClientRect: () => cajaMapa }), project: proj, unproject: unproj, getZoom: () => 18,
  getSize: () => ({ x: tam.x, y: tam.y }), invalidateSize: () => { tam = { x: cajaMapa.width, y: cajaMapa.height }; },
  setView: (c, z, o) => { vista = { c, z, o }; }, fitBounds() {}, getCenter: () => ({ lat: 43.3, lng: -1.98 }) };
const punto = { classList: { s: new Set(), add(c) { this.s.add(c); }, remove(c) { this.s.delete(c); } }, offsetWidth: 22 };
const L = { latLng: (a, b) => ({ lat: a, lng: b }), latLngBounds: () => ({ extend() { return this; }, pad() { return this; } }), divIcon: (o) => o,
  marker: (ll, o) => { const m = { ll, o, on() { return m; }, addTo() { return m; }, setLatLng() { return m; }, bindTooltip() { return m; }, remove() {},
    getElement: () => ({ querySelector: (q) => (q === '.yo' ? punto : null) }) }; return m; } };
const estado = { yo: null, yoMarker: null, capaCerca: { layers: [], clearLayers() {} }, cerca: null, cercaTimer: null, puntoCerca: null,
  ubicacion: 'pendiente', todas: [], datos: null };
const cerca = ce.crearCerca({ estado, tus: { ponerEstrella() {} }, L, mapa, paradas: { salidasDe: async () => ({ lineas: [] }), abrirParadaDe() {} },
  verGrupo: () => true, avisoBreve() {}, cargarFavoritas() {}, pintarLista() {}, visible: () => true, etiquetaSalida: () => '', refrescoMs: 1,
  alSalidas() {}, abrirVista() {}, hayFavoritos: () => false });
const YO = { latitude: 43.3183, longitude: -1.9812, accuracy: 20 };   // Donostia centro, posición precisa (#295)
// Dónde queda tu punto en la pantalla con la vista final del mapa: Leaflet pone el centro en la mitad de `tam`
const dondeQueda = () => { if (!vista) return null; const a = proj([YO.latitude, YO.longitude], vista.z), b = proj(vista.c, vista.z);
  return { x: Math.round(cajaMapa.left + a.x - b.x + tam.x / 2), y: Math.round(cajaMapa.top + a.y - b.y + tam.y / 2), zoom: vista.z, animar: vista.o?.animate !== false }; };
const pantalla = (ancho, alto, tapan) => { globalThis.innerWidth = ancho; globalThis.innerHeight = alto; cajaMapa = caja(0, 0, alto, ancho);
  tam = { x: ancho, y: alto };
  for (const k of Object.keys(rects)) delete rects[k]; Object.assign(rects, tapan); vista = null; };
const tocar = () => { vista = null; punto.classList.s.clear(); cerca.irAMi?.(); const d = dondeQueda(); return d && { ...d, pulso: punto.classList.s.has('yo-pulso') }; };
const llegar = () => { vista = null; estado.yo = null; fix = YO; cerca.pedirUbicacion(true); return dondeQueda(); };
const MOVIL = { '.cabecera': caja(0, 0, 56, 390), '#hoja-buses': caja(360, 0, 780, 390), '.barra-pestanas': caja(780, 0, 844, 390) };
const r = {};
pantalla(390, 844, MOVIL);
r.movilLlega = llegar();                       // tras «Buscando tu ubicación…»
r.movilHoja = tocar();                         // ⌖ con la hoja de Cerca abierta (la ubicación ya se conoce)
pantalla(390, 844, { '.cabecera': caja(0, 0, 56, 390), '.barra-pestanas': caja(780, 0, 844, 390) });
r.movilSinHoja = tocar();                      // pestaña Mapa: sin hoja
pantalla(360, 640, { '.cabecera': caja(0, 0, 56, 360), '#hoja-buses': caja(300, 0, 576, 360), '.barra-pestanas': caja(576, 0, 640, 360),
  '#btn-ubicacion': caja(70, 300, 110, 340) });
r.movilPequeno = tocar();                      // un botón suelto no cuenta como algo que tape
pantalla(1280, 800, { '.cabecera': caja(0, 0, 64, 1280), '#hoja-buses': caja(64, 0, 800, 400), '.barra-pestanas': caja(0, 420, 64, 900) });
r.ordenador = tocar();                         // panel lateral a la izquierda
r.ordenadorLlega = llegar();
// Ordenador por el recorrido normal: en Mapa, #mapa ocupa todo el ancho (y sube 64 px bajo la cabecera); al pasar a Cerca, el
// panel lateral lo empuja a la derecha y Leaflet no se entera de que ahora es más estrecho
for (const [ancho, panel] of [[900, 380], [1280, 380]]) {
  pantalla(ancho, 770, { '.cabecera': caja(0, 0, 64, ancho), '#hoja-buses': caja(0, 0, 770, panel) });
  cajaMapa = caja(-64, 0, 770, ancho); tam = { x: ancho, y: 834 };
  cajaMapa = caja(-64, panel, 770, ancho);
  r['deMapaACerca' + ancho] = tocar();
}
globalThis.matchMedia = (q) => ({ matches: q.includes('reduce') });
r.sinMovimiento = tocar();
r.temporizadores = temporizadores;
console.log(JSON.stringify(r));
"""


class TestCentrarUbicacion(unittest.TestCase):
    """#205: al tocar ⌖ tu punto queda en el centro de la parte visible del mapa (±20 px), con zoom de calle 17 y un pulso."""

    _salida = None

    @property
    def s(self):
        if TestCentrarUbicacion._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar cerca.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'centrar.mjs'
                guion.write_text(HARNES_CENTRAR_UBICACION, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCentrarUbicacion._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCentrarUbicacion._salida

    def cerca_de(self, caso, x, y, zoom=17):
        v = self.s[caso]
        self.assertIsNotNone(v, f'{caso}: el mapa no se movió')
        self.assertEqual(v['zoom'], zoom, f'{caso}: zoom de calle, aunque antes hubiera más')
        self.assertLessEqual(abs(v['x'] - x), 20, f'{caso}: el punto no queda centrado en horizontal ({v})')
        self.assertLessEqual(abs(v['y'] - y), 20, f'{caso}: el punto no queda en el centro de lo visible ({v})')

    def test_movil_con_la_hoja_abierta_queda_en_el_centro_de_lo_visible(self):
        self.cerca_de('movilHoja', 195, (56 + 360) / 2)

    def test_movil_cuando_llega_la_ubicacion_tras_buscarla(self):
        self.cerca_de('movilLlega', 195, (56 + 360) / 2)

    def test_movil_sin_hoja_descuenta_cabecera_y_barra(self):
        self.cerca_de('movilSinHoja', 195, (56 + 780) / 2)

    def test_movil_pequeno_y_los_botones_sueltos_no_cuentan(self):
        self.cerca_de('movilPequeno', 180, (56 + 300) / 2)

    def test_ordenador_descuenta_el_panel_lateral(self):
        self.cerca_de('ordenador', (400 + 1280) / 2, (64 + 800) / 2)
        self.cerca_de('ordenadorLlega', (400 + 1280) / 2, (64 + 800) / 2)

    def test_ordenador_de_mapa_a_cerca_aunque_leaflet_no_sepa_que_el_mapa_encogio(self):
        # Antes, a 900 px, el punto quedaba en x = 830 (media anchura de panel a la derecha): Leaflet centraba con 900 px de ancho
        self.cerca_de('deMapaACerca900', (380 + 900) / 2, (64 + 770) / 2)
        self.cerca_de('deMapaACerca1280', (380 + 1280) / 2, (64 + 770) / 2)

    def test_pulso_breve_y_sin_animacion_si_se_pide_menos_movimiento(self):
        self.assertIsNotNone(self.s['movilHoja'], 'el mapa no se movió al tocar ⌖')
        self.assertTrue(self.s['movilHoja']['pulso'], 'al centrar, el punto late para encontrarlo')
        self.assertTrue(self.s['movilHoja']['animar'], 'con movimiento normal, el mapa se desliza')
        self.assertFalse(self.s['sinMovimiento']['animar'], 'con «reducir movimiento», el mapa salta sin animación')
        self.assertTrue(all(ms <= 2000 for ms in self.s['temporizadores']) and self.s['temporizadores'], 'el pulso dura como mucho 2 s')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertRegex(css, r'prefers-reduced-motion: reduce\)\s*\{[^}]*\.yo\.yo-pulso::after\s*\{[^}]*animation: none',
                         'con «reducir movimiento» el anillo no se anima')


HARNES_CHINCHETA = r"""
// #349 y #386: la chincheta fija en el centro de lo visible. Un mapa de mentira con proyección de Mercator (contenedor de 390×700 en
// (0, 0)), la cabecera (56 px) y la barra de la chincheta (de 580 a 692) que tapan. getCenter lanza: el centro del mapa no es el de lo visible
const dir = process.argv[2];
globalThis.t = (x, d) => (d ? x.replace(/\{(\w+)\}/g, (_, k) => d[k] ?? '') : x);
const CERO = { top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0 };
const caja = (left, top, right, bottom) => ({ left, top, right, bottom, width: right - left, height: bottom - top });
function nuevo(id = null) {
  return { id, hidden: id !== null, textContent: '', ariaDisabled: null, onclick: null, style: {}, hijos: [], atributos: {}, rect: null, quitado: false,
    classList: { toggle() {}, add() {}, remove() {} }, setAttribute(k, v) { this.atributos[k] = v; }, append(...h) { this.hijos.push(...h); },
    get lastChild() { return this.hijos[this.hijos.length - 1]; }, remove() { this.quitado = true; }, getBoundingClientRect() { return this.hidden || !this.rect ? CERO : this.rect; },
    focus() { doc.activeElement = this; }, addEventListener(tipo, fn) { (this.l ||= {})[tipo] = fn; }, removeEventListener() {}, closest: () => null };
}
const els = {};
const el = (id) => (els[id] ||= nuevo(id));
el('chincheta-barra').rect = caja(8, 580, 382, 692);
let escriturasOido = 0, oido = '';
Object.defineProperty(el('chincheta-oido'), 'textContent', { get: () => oido, set(v) { oido = v; if (v) escriturasOido++; } });
const cabecera = { getBoundingClientRect: () => caja(0, 0, 390, 56) };
const observadores = [];
let vista = 'cerca';
const doc = { activeElement: null, getElementById: el, l: {}, addEventListener(tipo, fn, cap) { (this.l[tipo] ||= []).push(fn); },
  removeEventListener(tipo, fn) { this.l[tipo] = (this.l[tipo] || []).filter((f) => f !== fn); }, createElement: () => nuevo(),
  querySelector: (q) => (q === '.cabecera' ? cabecera : q === '#chincheta-barra' ? el('chincheta-barra') : null),
  body: { classList: { add(c) { doc.clases.add(c); }, remove(c) { doc.clases.delete(c); } }, dataset: {
    get vista() { return vista; }, set vista(v) { vista = v; observadores.forEach((f) => f()); } } }, clases: new Set() };
globalThis.MutationObserver = class { constructor(fn) { this.fn = fn; } observe() { observadores.push(this.fn); } disconnect() { observadores.splice(observadores.indexOf(this.fn), 1); } };
// El historial como el de Chromium: una lista con su posición; pushState corta lo que había delante; back()/forward() son asíncronos y se
// aplican sobre la posición de ESE momento; avisan con popstate, con los oyentes en captura antes. La entrada 0 es la página de antes de
// la app: llegar a ella es «salir de la app» (`salio`)
const pops = [];
globalThis.addEventListener = (tipo, fn, cap) => { if (tipo === 'popstate') pops.push({ fn, cap: !!cap }); };
globalThis.removeEventListener = (tipo, fn) => { const i = pops.findIndex((x) => x.fn === fn); if (i >= 0) pops.splice(i, 1); };
const hist = { entradas: [{ pagina: 'previa' }, {}], i: 1 };
let seguirCerrado = 0, salio = 0;
globalThis.addEventListener('popstate', () => { seguirCerrado++; });     // como seguir.js: cualquier popstate cerraría el seguimiento
function popstate() {
  const e = { parado: false, stopImmediatePropagation() { this.parado = true; }, stopPropagation() { this.parado = true; } };
  for (const l of [...pops.filter((x) => x.cap), ...pops.filter((x) => !x.cap)]) { if (e.parado) break; l.fn(e); }
}
globalThis.history = { get state() { return hist.entradas[hist.i]; }, get length() { return hist.entradas.length; },
  pushState(x) { hist.entradas.splice(hist.i + 1); hist.entradas.push(x); hist.i++; }, replaceState(x) { hist.entradas[hist.i] = x; },
  back() { setTimeout(() => { if (hist.i > 0) { hist.i--; if (hist.i === 0) salio++; else popstate(); } }, 0); },
  forward() { setTimeout(() => { if (hist.i < hist.entradas.length - 1) { hist.i++; popstate(); } }, 0); } };
const guardados = [];
globalThis.localStorage = { getItem: () => null, setItem: (k) => guardados.push(k), removeItem: (k) => guardados.push(k) };
const { Chincheta, puntoDelMapa, textoChincheta } = await import(dir + '/chincheta.js');

const TAM = { x: 390, y: 700 };
const proj = (lat, lon, z) => { const s = 256 * 2 ** z, r = lat * Math.PI / 180; return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s }; };
const unproj = (x, y, z) => { const s = 256 * 2 ** z; return { lat: 180 / Math.PI * Math.atan(Math.sinh(Math.PI - 2 * Math.PI * y / s)), lng: x / s * 360 - 180 }; };
const ev = {};
let centro = { lat: 43.3183, lng: -1.9812 }, zoom = 16, movido = false, ahora = 1e6;
const vistas = [];                                    // cada setView: [zoom, animar]
const escuchas = [];
const contenedor = { addEventListener: (tipo, fn, cap) => escuchas.push({ tipo, fn, cap }), getBoundingClientRect: () => caja(0, 0, TAM.x, TAM.y),
  removeEventListener: (tipo, fn) => { const i = escuchas.findIndex((x) => x.tipo === tipo && x.fn === fn); if (i >= 0) escuchas.splice(i, 1); },
  hijos: [], appendChild(h) { this.hijos.push(h); } };
const mover = (c, z) => { mapa.fire('movestart'); centro = c; if (z) zoom = z; mapa.fire('move'); mapa.fire('moveend'); };
const mapa = {
  getContainer: () => contenedor, getCenter() { throw new Error('la chincheta ha leído el centro del mapa'); }, getZoom: () => zoom,
  project: (ll, z) => proj(ll.lat ?? ll[0], ll.lng ?? ll[1], z), unproject: (p, z) => unproj(p.x, p.y, z),
  latLngToContainerPoint(ll) { const lat = ll.lat ?? ll[0], lon = ll.lng ?? ll[1], c = proj(centro.lat, centro.lng, zoom), p = proj(lat, lon, zoom);
    return { x: p.x - c.x + TAM.x / 2, y: p.y - c.y + TAM.y / 2 }; },
  containerPointToLatLng(p) { const c = proj(centro.lat, centro.lng, zoom); return unproj(c.x + p.x - TAM.x / 2, c.y + p.y - TAM.y / 2, zoom); },
  mouseEventToContainerPoint: (e) => ({ x: e.clientX, y: e.clientY }),       // el contenedor empieza en (0, 0)
  setView(c, z, o = {}) { vistas.push([z ?? zoom, o.animate !== false]); mover({ lat: c[0] ?? c.lat, lng: c[1] ?? c.lng }, z); return this; },
  panBy(d) { const c = proj(centro.lat, centro.lng, zoom); mover(unproj(c.x + (d[0] ?? d.x), c.y + (d[1] ?? d.y), zoom)); return this; },
  setZoom(z) { return this.setView([centro.lat, centro.lng], z); },
  fitBounds() { return this.setView([43.2, -2.1], 12); },
  invalidateSize() { return this; },
  on(n, f) { (ev[n] ||= []).push(f); }, off(n, f) { ev[n] = (ev[n] || []).filter((x) => x !== f); }, fire(n) { (ev[n] || []).forEach((f) => f({})); },
  dragging: { moved: () => movido },
};
const setViewOriginal = mapa.setView;
const enMapa = { closest: (s) => (s.includes('leaflet-pane') ? {} : null) }, enControl = { closest: () => null };
function lanzar(tipo, x, y, target = enMapa, extra = {}) {
  const e = { type: tipo, clientX: x, clientY: y, target, isPrimary: true, parado: false, stopPropagation() { this.parado = true; }, preventDefault() {}, ...extra };
  for (const l of [...escuchas]) if (l.tipo === tipo) l.fn(e);
  (doc.l[tipo] || []).forEach((f) => f(e));
  return e;
}
const tocar = (x, y, target) => { movido = false; lanzar('pointerdown', x, y, target); lanzar('pointerup', x, y, target); return lanzar('click', x, y, target); };
// Arrastrar el mapa con el dedo (dx, dy) en `pasos` movimientos; `soltar` deja el dedo arriba y acaba con moveend
function arrastrar(dx, dy, pasos = 8, soltar = true) {
  lanzar('pointerdown', 200, 300); movido = true; mapa.fire('movestart');
  const c0 = proj(centro.lat, centro.lng, zoom);
  for (let i = 1; i <= pasos; i++) { centro = unproj(c0.x - dx * i / pasos, c0.y - dy * i / pasos, zoom); mapa.fire('move'); }
  if (soltar) { lanzar('pointerup', 200 + dx, 300 + dy); mapa.fire('moveend'); }
}
const pinEl = () => contenedor.hijos.filter((h) => !h.quitado).pop() || null;
const PUNTA = { x: 195, y: 56 + (580 - 56) / 2 };        // el centro de lo que se ve: entre la cabecera y la barra
const llDe = (x, y) => { const ll = mapa.containerPointToLatLng({ x, y }); return { lat: +ll.lat.toFixed(5), lon: +ll.lng.toFixed(5) }; };
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
let candidatos = [];
const estado = { todas: [{ nombre: 'Boulevard', lat: 43.3215, lon: -1.9848 }, { nombre: 'Lejana', lat: 43.25, lon: -1.9 }], yo: null, aprox: null };
// Marcadores de mentira por si el módulo aún los usara (la chincheta arrastrable de #349): la prueba cae por lo que comprueba, no por el arnés
const L = { divIcon: (o) => o, marker: (ll) => ({ setLatLng() { return this; }, getLatLng: () => ({ lat: ll[0], lng: ll[1] }), on() { return this; },
  addTo() { return this; }, getElement: () => null, remove() {} }) };
Chincheta.iniciar({ estado, L, mapa, candidatos: () => candidatos, doc, reloj: () => ahora });
const abridor = nuevo('adv-mapa');
function abrir(inicial = null, z = 16, para = undefined) {
  const r = { confirmado: null, cancelado: 0, ubicacion: 0 };
  centro = { lat: 43.3183, lng: -1.9812 }; zoom = z; movido = false; candidatos = []; guardados.length = 0; vista = 'cerca'; vistas.length = 0;
  doc.activeElement = abridor;
  const t0 = performance.now();
  r.control = Chincheta.elegir({ inicial, ...(para ? { para } : {}), alConfirmar: (p) => { r.confirmado = { p, n: p.nombre }; }, alCancelar: () => { r.cancelado++; }, alUsarUbicacion: () => { r.ubicacion++; } });
  r.ms = performance.now() - t0;
  return r;
}
const leer = (r) => { const p = pinEl(); return { abierta: Chincheta.abierta(), barra: !el('chincheta-barra').hidden, texto: el('chincheta-texto').textContent,
  desactivado: el('chincheta-confirmar').ariaDisabled === 'true', pin: !!p, punta: p ? { x: parseFloat(p.style.left), y: parseFloat(p.style.top) } : null,
  confirmado: r.confirmado, cancelado: r.cancelado, ubicacion: r.ubicacion, guardados: guardados.length, clase: doc.clases.has('con-chincheta'), zoom,
  para: el('chincheta-para').textContent, boton: el('chincheta-confirmar').textContent, forma: p ? `${p.className}|${p.lastChild?.innerHTML}` : null }; };
const confirmar = () => el('chincheta-confirmar').onclick();
const out = {};

// 1. Abrir: la chincheta, al momento, en el centro de lo visible; el nombre del sitio y «Confirmar» activo; el foco en la barra; la región
// viva calla (el lector lee la barra al enfocarla)
let r = abrir();
out.abrir = { ...leer(r), ms: r.ms, foco: doc.activeElement?.id, oido: oido, esperado: llDe(PUNTA.x, PUNTA.y), vistas: [...vistas] };
await espera(150);
out.abrir.oidoTras = oido;
confirmar();
out.abrirConfirmado = { ...leer(r), esperado: out.abrir.esperado };
// 2. Desde Boulevard, arrastrar el mapa 200 px (unos 350 m): la barra cambia en el fotograma, sin esperar al final; la región viva, solo
// al parar y si cambió
r = abrir({ lat: 43.3215, lon: -1.9848 });
escriturasOido = 0;
const textoAntes = el('chincheta-texto').textContent;
arrastrar(-200, 0, 8, false);
const textoInstante = el('chincheta-texto').textContent;
await espera(40);
out.arrastre = { antes: textoAntes, instante: textoInstante, fotograma: el('chincheta-texto').textContent, oidoDurante: escriturasOido };
lanzar('pointerup', 0, 300); mapa.fire('moveend');
out.arrastre.oidoAlParar = escriturasOido; out.arrastre.oido = oido;
mapa.fire('movestart'); mapa.fire('move'); mapa.fire('moveend');
out.arrastre.oidoMismoTexto = escriturasOido;
const t2 = llDe(PUNTA.x, PUNTA.y);
confirmar();
out.arrastreConfirmado = { ...leer(r), esperado: t2 };
// 3. Zoom de barrio (12): pasa a 16 sin animar y sin mover el punto de la punta; con `inicial`, la punta en `inicial`
centro = { lat: 43.3183, lng: -1.9812 }; zoom = 12;
const t3 = llDe(PUNTA.x, PUNTA.y);
r = abrir(null, 12);
out.zoomBajo = { ...leer(r), vistas: [...vistas], punto: llDe(PUNTA.x, PUNTA.y), esperado: t3 };
Chincheta.cerrar();
r = abrir({ lat: 43.3215, lon: -1.9848 }, 17);
out.inicial = { ...leer(r), punto: llDe(PUNTA.x, PUNTA.y), vistas: [...vistas] };
Chincheta.cerrar();
// 4. Mientras dura, la app no mueve el mapa: ni setView, ni fitBounds, ni panBy, ni setZoom. Con el dedo puesto, y hasta 1 s después de
// soltarlo (inercia), sí. Al cerrar, los de siempre
r = abrir();
const c4 = { ...centro };
mapa.setView([43.30, -1.99], 14); mapa.fitBounds(); mapa.panBy([50, 0]); mapa.setZoom(12);
out.appQuieta = { movido: centro.lat !== c4.lat || centro.lng !== c4.lng || zoom !== 16 };
arrastrar(30, 0);                                     // suelta el dedo: la inercia llega enseguida
const c4b = { ...centro };
mapa.panBy([40, 0]);
out.inercia = { movido: centro.lng !== c4b.lng };
ahora += 1500;
const c4c = { ...centro };
mapa.panBy([40, 0]);
out.trasGesto = { movido: centro.lng !== c4c.lng };
Chincheta.cerrar();
mapa.setView([43.30, -1.99], 14);
out.cerrada = { movido: centro.lat === 43.30, original: mapa.setView === setViewOriginal, propio: Object.prototype.hasOwnProperty.call(mapa, 'setView') };
// 5. Un toque en el mapa lleva ese punto a la punta (sin llegar a las marcas); en una parada, la parada exacta y su nombre
r = abrir();
const t5 = llDe(120, 200);
const e5 = tocar(120, 200);
out.toque = { parado: e5.parado, punto: llDe(PUNTA.x, PUNTA.y), esperado: t5 };
const pb = mapa.latLngToContainerPoint([43.3215, -1.9848]);
candidatos = [{ x: pb.x, y: pb.y, id: 'dbus:1', parada: estado.todas[0] }];
tocar(pb.x + 5, pb.y + 4);
out.control = tocar(30, 30, enControl).parado;
confirmar();
out.parada = { ...leer(r), esperado: { lat: 43.3215, lon: -1.9848 } };
// Un arrastre con ratón (acaba en click lejos de donde se apoyó) no es un toque
r = abrir();
const c5 = { ...centro };
lanzar('pointerdown', 100, 300); movido = true; lanzar('pointerup', 160, 340); lanzar('click', 160, 340);
out.arrastreRaton = { movido: centro.lng !== c5.lng };
Chincheta.cerrar();
// 6. Fuera de Gipuzkoa: «Fuera de Gipuzkoa» y «Confirmar» desactivado (no entrega nada)
r = abrir({ lat: 43.6, lon: -1.5 });
confirmar();
out.fuera = leer(r);
Chincheta.cerrar();
// 7. ⌖: aproximada, el modo sigue y ⌖ puede centrar el mapa (hasta que la persona lo coja); precisa, se cierra y se usa la ubicación
r = abrir();
lanzar('click', 0, 0, { closest: (q) => (q.includes('btn-ubicacion') ? {} : null) });
estado.aprox = { lat: 43.31, lon: -1.98, precision: 3000 };
mapa.setView([43.31, -1.98], 13);
out.ubicacionCentra = centro.lat === 43.31;
lanzar('pointerdown', 100, 100); lanzar('pointerup', 100, 100); ahora += 1500;
const c7 = { ...centro };
mapa.setView([43.32, -1.97], 13);
out.ubicacionCogida = centro.lat !== c7.lat;
await espera(600);
out.ubicacionAprox = leer(r);
estado.aprox = null;
estado.yo = { lat: 43.318, lon: -1.981, precision: 12, simulada: false, t: Date.now() };
await espera(600);
out.ubicacionPrecisa = leer(r);
estado.yo = null;
// 7b. #410: eligiendo el destino, ⌖ no lo cierra ni usa la ubicación (sería tomar «aquí» como destino)
r = abrir(null, 16, 'destino');
lanzar('click', 0, 0, { closest: (q) => (q.includes('btn-ubicacion') ? {} : null) });
estado.yo = { lat: 43.318, lon: -1.981, precision: 12, simulada: false, t: Date.now() };
await espera(600);
out.ubicacionDestino = leer(r);
estado.yo = null;
Chincheta.cerrar();
// 7c. #410: elegir la salida y elegir el destino se distinguen en la barra, el botón y la forma de la chincheta
r = abrir();
out.paraOrigen = leer(r);
Chincheta.cerrar();
r = abrir(null, 16, 'destino');
out.paraDestino = leer(r);
Chincheta.cerrar();
// 8. Cambiar de pestaña cierra como «Cancelar», sin guardar nada
r = abrir();
doc.body.dataset.vista = 'mapa';
out.pestana = leer(r);
// 9. Escape solo desde la barra o el mapa
r = abrir();
doc.activeElement = { closest: () => null };
(doc.l.keydown || []).forEach((f) => f({ key: 'Escape' }));
out.escapeFuera = leer(r);
doc.activeElement = el('chincheta-barra'); el('chincheta-barra').closest = (q) => (q.includes('chincheta-barra') ? el('chincheta-barra') : null);
(doc.l.keydown || []).forEach((f) => f({ key: 'Escape' }));
out.escapeBarra = { ...leer(r), foco: doc.activeElement?.id };
// Historial (decisión del director tras #355): abrir pone o reutiliza una entrada con el id de la sesión; cerrar sin Atrás la deja «libre»
await espera(20);
const len0 = history.length;
r = abrir();
out.abrirHist = { len: history.length - len0, marca: history.state.chincheta };
r.control.cancelar();
await espera(30);
out.cancelarFuera = { ...leer(r), len: history.length - len0, marca: history.state.chincheta };
for (let k = 0; k < 20; k++) { abrir(); Chincheta.cerrar(); }
await espera(30);
out.ciclos = history.length - len0;
// Atrás con la chincheta abierta: «Cancelar», sin llegar a seguir.js, y el foco vuelve a quien la abrió
r = abrir(); seguirCerrado = 0;
doc.activeElement = el('chincheta-barra');
history.back(); await espera(30);
out.atras = { ...leer(r), seguir: seguirCerrado, salio, foco: doc.activeElement?.id };
// a) elegir(); elegir(); cerrar(): no sale de la app, ni con un Atrás posterior
let r1 = abrir(), r2 = abrir();
Chincheta.cerrar(); await espera(30);
out.a = { abierta: Chincheta.abierta(), salio, c1: r1.cancelado, c2: r2.cancelado, pines: contenedor.hijos.filter((h) => !h.quitado).length };
history.back(); await espera(30);
out.aAtras = { abierta: Chincheta.abierta(), salio };
// b) elegir(); elegir() + Atrás: cancela la segunda una vez, la primera nunca
r1 = abrir(); r2 = abrir(); seguirCerrado = 0;
history.back(); await espera(30);
out.b = { abierta: Chincheta.abierta(), salio, c1: r1.cancelado, c2: r2.cancelado, seguir: seguirCerrado };
// c) cancelar() + elegir() en el mismo manejador: la segunda sigue abierta y Atrás la cancela
r1 = abrir(); r1.control.cancelar(); r2 = abrir();
await espera(30);
out.c = { abierta: Chincheta.abierta(), c1: r1.cancelado, c2: r2.cancelado };
history.back(); await espera(30);
out.cAtras = { abierta: Chincheta.abierta(), c2: r2.cancelado, salio };
// e) cerrar con Atrás y luego Adelante: no reabre; un elegir() posterior funciona y Atrás lo cancela
r1 = abrir(); history.back(); await espera(30);
history.forward(); await espera(30);
out.e = { abierta: Chincheta.abierta(), c1: r1.cancelado };
r2 = abrir();
out.eAbre = Chincheta.abierta();
history.back(); await espera(30);
out.eAtras = { abierta: Chincheta.abierta(), c2: r2.cancelado, salio };

// #366: el seguimiento con su propia capa (la de seguir.js) y la chincheta encima
const capaMod = await import(dir + '/capa.js').catch(() => null);
let seguirCapa = 0;
if (capaMod) {
  const seguir = capaMod.crearCapaAtras('seguir', () => { seguirCapa++; });
  await espera(30);
  seguir.abrir(); await espera(30);
  seguirCapa = 0; salio = 0;
  seguir.cerrar(); r1 = abrir(); await espera(30);
  out.capas1 = { abierta: Chincheta.abierta(), c1: r1.cancelado };
  history.back(); await espera(30);
  out.capas1Atras = { abierta: Chincheta.abierta(), c1: r1.cancelado, seguir: seguirCapa, salio };
  seguir.abrir(); r1 = abrir(); el('chincheta-cancelar').onclick(); await espera(30);
  out.capas2 = { abierta: Chincheta.abierta(), c1: r1.cancelado, siguiendo: seguir.abierta() };
  history.back(); await espera(30);
  out.capas2Atras1 = { siguiendo: seguir.abierta(), seguir: seguirCapa, salio };
  history.back(); await espera(30);
  out.capas2Atras2 = { siguiendo: seguir.abierta(), seguir: seguirCapa, salio };
  seguirCapa = 0; seguir.abrir(); r1 = abrir();
  history.back(); await espera(30);
  out.capas3 = { abierta: Chincheta.abierta(), c1: r1.cancelado, siguiendo: seguir.abierta(), seguir: seguirCapa, salio };
  history.back(); await espera(30);
  out.capas3Atras = { siguiendo: seguir.abierta(), seguir: seguirCapa, salio };
  const largo = history.length;
  for (let k = 0; k < 20; k++) { seguir.abrir(); seguir.cerrar(); }
  out.capasCiclos = history.length - largo;
  seguir.cerrar();
  // #387: una capa encima de otra abierta (editar la caja con el panel abierto). Cerrarla con un botón y reabrirla 20 veces deja una sola
  // entrada de más; pero si sobre su entrada «libre» se abrió otra capa que sigue abierta, se apila: un Atrás no cierra las dos
  let arribaAtras = 0, otraAtras = 0;
  const fondo = capaMod.crearCapaAtras('fondo', () => {}), arriba = capaMod.crearCapaAtras('arriba', () => { arribaAtras++; }),
    otra = capaMod.crearCapaAtras('otra', () => { otraAtras++; });
  fondo.abrir(); await espera(30);
  const l0 = history.length;
  for (let k = 0; k < 20; k++) { arriba.abrir(); arriba.cerrar(); }
  out.capasEncima = history.length - l0;
  arriba.abrir(); otra.abrir(); arriba.cerrar(); arriba.abrir();
  history.back(); await espera(30);
  out.capasOtra = { arriba: arribaAtras, otra: otraAtras, otraAbierta: otra.abierta(), fondo: fondo.abierta(), salio };
}
// Lo puro: nombre con la parada más cercana (< 300 m) y fuera
out.puro = { cerca: puntoDelMapa(43.3214, -1.9846, estado.todas), lejos: puntoDelMapa(43.34, -1.95, estado.todas), fuera: textoChincheta(puntoDelMapa(43.6, -1.5, [])),
  pilaLejana: puntoDelMapa(43.34, -1.95, estado.todas, estado.todas[1]) };
console.log(JSON.stringify(out));
process.exit(0);
"""


HARNES_BOTON_UBICACION = r"""
// #349: ⌖ sin ubicación. Un documento de mentira con el botón, su texto y la nota
const dir = process.argv[2];
globalThis.t = (x) => x;
const { formaBoton, crearBotonUbicacion, pasosAjustes } = await import(dir + '/centrar.js');
function montar({ permiso, estado, plataforma = null }) {
  const els = {}, almacen = {};
  const el = (id) => (els[id] ||= { id, hidden: id === 'nota-ubicacion', textContent: '', ariaLabel: '', clases: new Set(), onclick: null, l: {},
    classList: { toggle(c, si) { si ? els[id].clases.add(c) : els[id].clases.delete(c); } }, addEventListener(tp, fn) { this.l[tp] = fn; },
    querySelector: () => el('texto'), focus() { doc.activeElement = this; } });
  const doc = { getElementById: el, activeElement: null, visibilityState: 'visible', l: {}, addEventListener(tp, fn) { this.l[tp] = fn; } };
  globalThis.Capacitor = plataforma ? { isNativePlatform: () => true, getPlatform: () => plataforma } : undefined;
  const tocados = [];
  const b = crearBotonUbicacion({ estado, tocar: () => tocados.push(1), permiso: { estado: () => permiso.v }, doc,
    almacen: { getItem: (k) => almacen[k] ?? null, setItem: (k, v) => { almacen[k] = v; } } });
  const leer = () => ({ forma: b.forma(), texto: el('texto').textContent, etiqueta: el('btn-ubicacion').ariaLabel, nota: !el('nota-ubicacion').hidden,
    pasos: el('nota-ubicacion-pasos').textContent, tocados: tocados.length, pildora: el('btn-ubicacion').clases.has('pildora'), tachada: el('btn-ubicacion').clases.has('tachada') });
  return { b, el, leer, estado, permiso, doc };
}
const out = {};
// Por preguntar: píldora; tocarla pide la ubicación (no abre la nota)
let m = montar({ permiso: { v: 'prompt' }, estado: { yo: null, aprox: null, ubicacion: 'pendiente' } });
out.preguntar = m.leer();
m.el('btn-ubicacion').onclick();
out.preguntarTocado = m.leer();
// …y el navegador contesta que no (PERMISSION_DENIED): la petición pasa por «pendiente» y acaba en «denegada»: la nota
m.estado.ubicacion = 'denegada'; m.permiso.v = 'denied';
m.b.pintar();
out.denegadoTrasTocar = m.leer();
m.el('nota-ubicacion-cerrar').onclick();
m.b.pintar();
out.trasNota = m.leer();
m.el('btn-ubicacion').onclick();
out.tachadaTocada = m.leer();
// Ya denegado al abrir: tocar abre la nota sin volver a pedir
m = montar({ permiso: { v: 'denied' }, estado: { yo: null, aprox: null, ubicacion: 'denegada' } });
out.denegado = m.leer();
m.el('btn-ubicacion').onclick();
out.denegadoTocado = m.leer();
// Con la zona aproximada o con ubicación: ⌖ de siempre
m = montar({ permiso: { v: 'granted' }, estado: { yo: null, aprox: { lat: 43.3, lon: -1.98, precision: 3000 }, ubicacion: 'ok' } });
out.aprox = m.leer();
m.el('btn-ubicacion').onclick();
out.aproxTocado = m.leer();
// En la app de Android y de iOS, sus pasos
m = montar({ permiso: { v: 'denied' }, estado: { yo: null, aprox: null, ubicacion: 'denegada' }, plataforma: 'android' });
m.el('btn-ubicacion').onclick();
out.android = m.leer().pasos;
out.ios = pasosAjustes('ios');
// #368 (6): sin API de permisos (WebView), un «no» del navegador (error 1 → «denegada») cuenta como denegado: el segundo toque abre los pasos
m = montar({ permiso: { v: null }, estado: { yo: null, aprox: null, ubicacion: 'sin-pedir' } });
m.el('btn-ubicacion').onclick();
const sinApiPrimero = m.leer();
m.estado.ubicacion = 'denegada'; m.b.pintar();
const sinApiNo = m.leer();
m.el('nota-ubicacion-cerrar').onclick();
m.el('btn-ubicacion').onclick();
out.sinApi = { primero: sinApiPrimero, no: sinApiNo, otraVez: m.leer() };
// …quien sigue los pasos, da el permiso en los ajustes y vuelve a la app: ese «no» se olvida y ⌖ vuelve a preguntar (revisor de #379)
m.el('nota-ubicacion-cerrar').onclick();
m.doc.l.visibilitychange?.();
m.el('btn-ubicacion').onclick();
out.sinApiAlVolver = m.leer();
// …y si el navegador vuelve a decir que no (pasa por «pendiente»), otra vez la nota
m.estado.ubicacion = 'pendiente'; m.b.pintar(); m.estado.ubicacion = 'denegada'; m.b.pintar();
out.sinApiOtroNo = m.leer();
// #368 (2): «Usar mi ubicación» pide igual que ⌖: con el permiso denegado, la misma nota; al cerrarla, el foco vuelve a «Usar mi ubicación»
m = montar({ permiso: { v: 'denied' }, estado: { yo: null, aprox: null, ubicacion: 'denegada' } });
m.b.pedir?.(m.el('adv-usar-yo'));            // en WebKit tocar no da el foco: quien pide se pasa explícitamente
const usarYo = m.leer();
m.el('nota-ubicacion-cerrar').onclick();
out.usarYo = { ...usarYo, focoAlCerrar: m.doc.activeElement?.id };
out.tabla = {
  yo: formaBoton({ yo: {}, aprox: null, ubicacion: 'ok', permiso: 'granted', notaVista: false }),
  arrancando: formaBoton({ yo: null, aprox: null, ubicacion: 'pendiente', permiso: 'granted', notaVista: false }),
  sinApiFallo: formaBoton({ yo: null, aprox: null, ubicacion: 'fallo', permiso: null, notaVista: false }),
  sinApiDenegada: formaBoton({ yo: null, aprox: null, ubicacion: 'denegada', permiso: null, notaVista: true }),
  http: formaBoton({ yo: null, aprox: null, ubicacion: 'no-disponible', permiso: null, notaVista: false }),
};
// #422: con la ubicación recordada, al abrir con «preguntar» la app ya la está pidiendo: ⌖, no «Activar ubicación»; sin recordar, la píldora
out.recordada = [true, false].map((r) => formaBoton({ yo: null, aprox: null, ubicacion: 'pendiente', permiso: 'prompt', notaVista: false, ubicacionRecordada: r }));
console.log(JSON.stringify(out));
process.exit(0);         // el botón repinta cada medio segundo: sin esto Node no acaba
"""


def _ejecutar_node(harnes, nombre):
    node = shutil.which('node')
    assert node, 'hace falta Node (la CI de GitHub lo trae)'
    with tempfile.TemporaryDirectory() as d:
        guion = Path(d) / nombre
        guion.write_text(harnes, encoding='utf-8')
        r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout.strip().splitlines()[-1])


class TestChinchetaCentrada386(unittest.TestCase):
    """#349 y #386: la chincheta como en Uber. Aparece al momento fija en el centro de lo visible; la persona mueve el mapa por debajo, el
    nombre cambia en cada fotograma y se confirma con un botón. Mientras dura, la app no mueve el mapa. Atrás cancela (capa.js)."""

    _salida = None

    @property
    def s(self):
        if TestChinchetaCentrada386._salida is None:
            TestChinchetaCentrada386._salida = _ejecutar_node(HARNES_CHINCHETA, 'chincheta.mjs')
        return TestChinchetaCentrada386._salida

    def cerca(self, a, b, msg):
        self.assertAlmostEqual(a['lat'], b['lat'], delta=1.1e-5, msg=msg)
        self.assertAlmostEqual(a['lon'], b['lon'], delta=1.1e-5, msg=msg)

    def test_codigo_sin_arrastre_del_pin_ni_toca_y_cae_ni_centro_del_mapa(self):
        js = re.sub(r'/\*.*?\*/|//[^\n]*', '', (FRONTAL / 'chincheta.js').read_text(encoding='utf-8'), flags=re.S)
        for viejo in ('draggable', 'teclaPin', 'esToque', 'puesta', 'L.marker', 'getCenter', 'getBounds', '.back('):
            self.assertNotIn(viejo, js, f'#386: fuera {viejo}')
        self.assertIn('centroVisible(', js, 'la punta va al centro de lo visible (centrar.js)')
        self.assertIn('crearCapaAtras(', js, 'Atrás con la capa común (capa.js)')

    def test_al_abrir_la_chincheta_esta_ya_en_el_centro_visible(self):
        v = self.s['abrir']
        self.assertTrue(v['pin'] and v['barra'] and v['abierta'] and v['clase'], v)
        self.assertLess(v['ms'], 100, 'aparece al momento')
        self.assertAlmostEqual(v['punta']['x'], 195, delta=2, msg=f'centro de lo visible en x ({v})')
        self.assertAlmostEqual(v['punta']['y'], 318, delta=2, msg=f'entre la cabecera (56) y la barra (580) ({v})')

    def test_al_abrir_nombra_el_sitio_y_confirmar_vale_sin_mover_el_mapa(self):
        v = self.s['abrir']
        self.assertEqual(v['texto'], 'Punto del mapa')
        self.assertFalse(v['desactivado'], 'dentro de Gipuzkoa, «Confirmar» vale desde el principio')
        self.assertEqual(v['vistas'], [], 'a zoom 16 y sin `inicial`, el mapa no se mueve')

    def test_al_abrir_el_foco_va_a_la_barra_y_la_region_viva_calla(self):
        v = self.s['abrir']
        self.assertEqual(v['foco'], 'chincheta-barra', 'el foco va a la barra')
        self.assertEqual((v['oido'], v['oidoTras']), ('', ''), 'la región viva no habla al abrir: el lector lee la barra al enfocarla')

    def test_confirmar_sin_mover_entrega_la_punta_y_cierra(self):
        c = self.s['abrirConfirmado']
        self.assertIsNotNone(c['confirmado'], f'«Confirmar» entrega el punto sin tener que tocar antes ({c})')
        self.assertEqual((c['confirmado']['p']['lat'], c['confirmado']['p']['lon']), (c['esperado']['lat'], c['esperado']['lon']), 'se entrega el punto de la punta')
        self.assertFalse(c['abierta'] or c['barra'] or c['pin'] or c['clase'], f'al confirmar se cierra y se quita la chincheta ({c})')

    def test_arrastrar_200_px_cambia_el_nombre_en_el_fotograma(self):
        a = self.s['arrastre']
        self.assertEqual(a['antes'], 'Junto a Boulevard')
        self.assertEqual(a['fotograma'], 'Punto del mapa', f'el nombre cambia mientras se mueve, sin esperar a soltar ({a})')

    def test_la_region_viva_habla_solo_al_parar_y_si_cambio_el_nombre(self):
        a = self.s['arrastre']
        self.assertEqual(a['oidoDurante'], 0, 'la región viva no habla durante el movimiento')
        self.assertEqual((a['oidoAlParar'], a['oido']), (1, 'Punto del mapa'), 'al parar, una vez, con el nombre nuevo')
        self.assertEqual(a['oidoMismoTexto'], 1, 'si el nombre no cambia, no repite')

    def test_tras_arrastrar_lo_confirmado_es_el_centro_a_5_decimales(self):
        v = self.s['arrastreConfirmado']
        self.assertIsNotNone(v['confirmado'], f'«Confirmar» entrega el punto ({v})')
        p = v['confirmado']['p']
        self.assertEqual((p['lat'], p['lon']), (v['esperado']['lat'], v['esperado']['lon']), 'lo confirmado es el centro, a 5 decimales')
        self.assertEqual((p['origen'], p['parada'], v['confirmado']['n']), ('mapa', None, 'Punto del mapa'))

    def test_zoom_menor_de_15_pasa_a_16_sin_animar(self):
        z = self.s['zoomBajo']
        self.assertEqual((z['zoom'], z['vistas']), (16, [[16, False]]), z)
        self.cerca(z['punto'], z['esperado'], 'al acercar, el sitio de la punta no cambia')

    def test_con_inicial_queda_en_la_punta_sin_cambiar_el_zoom(self):
        i = self.s['inicial']
        self.assertEqual((i['zoom'], i['vistas']), (17, [[17, False]]), 'a 15 o más se queda el zoom; centra en `inicial` sin animar')
        self.cerca(i['punto'], {'lat': 43.3215, 'lon': -1.9848}, '`inicial` queda bajo la punta')
        self.assertEqual(i['texto'], 'Junto a Boulevard')

    def test_mientras_dura_la_app_no_mueve_el_mapa(self):
        self.assertFalse(self.s['appQuieta']['movido'], 'ni setView, ni fitBounds, ni panBy, ni setZoom de la app')

    def test_la_inercia_tras_soltar_si_mueve_el_mapa_y_despues_no(self):
        self.assertTrue(self.s['inercia']['movido'], 'la inercia justo después de soltar el dedo sí mueve el mapa')
        self.assertFalse(self.s['trasGesto']['movido'], 'pasado el gesto, la app vuelve a no poder moverlo')

    def test_al_cerrar_el_mapa_vuelve_a_sus_metodos(self):
        self.assertEqual(self.s['cerrada'], {'movido': True, 'original': True, 'propio': True}, 'al cerrar, el mapa vuelve a sus métodos de siempre')

    def test_un_toque_lleva_ese_punto_a_la_punta(self):
        v = self.s['toque']
        self.assertTrue(v['parado'], 'el toque no llega a Leaflet ni a las marcas (no abre fichas)')
        self.cerca(v['punto'], v['esperado'], 'el punto tocado acaba bajo la punta')
        self.assertFalse(self.s['control'], 'un toque a un control del mapa sigue su camino')

    def test_un_toque_en_una_parada_la_lleva_a_la_punta_con_su_nombre(self):
        p = self.s['parada']
        self.cerca(p['confirmado']['p'], p['esperado'], 'tocar una parada la lleva entera a la punta')
        self.assertEqual((p['confirmado']['n'], p['confirmado']['p']['parada'], p['confirmado']['p']['origen']), ('Junto a Boulevard', 'Boulevard', 'parada'))

    def test_un_arrastre_con_raton_no_es_un_toque(self):
        self.assertFalse(self.s['arrastreRaton']['movido'], 'un arrastre con ratón (acaba en click) no es un toque')

    def test_fuera_de_gipuzkoa_confirmar_desactivado(self):
        v = self.s['fuera']
        self.assertEqual(v['texto'], 'Fuera de Gipuzkoa')
        self.assertTrue(v['desactivado'] and v['abierta'], v)
        self.assertIsNone(v['confirmado'])
        self.assertEqual(self.s['puro']['fuera'], 'Fuera de Gipuzkoa')

    def test_ubicacion_aproximada_sigue_y_puede_centrar_precisa_cierra(self):
        self.assertTrue(self.s['ubicacionCentra'], 'tras ⌖, la app puede llevar el mapa a la zona aproximada')
        self.assertFalse(self.s['ubicacionCogida'], 'cuando la persona coge el mapa, ⌖ ya no lo mueve')
        a = self.s['ubicacionAprox']
        self.assertTrue(a['abierta'] and a['pin'], f'con una aproximada el modo sigue ({a})')
        p = self.s['ubicacionPrecisa']
        self.assertFalse(p['abierta'] or p['barra'] or p['pin'], f'con una precisa se cierra ({p})')
        self.assertEqual((p['ubicacion'], p['cancelado']), (1, 0), 'y se usa la ubicación (alUsarUbicacion)')
        self.assertIsNone(p['confirmado'])

    def test_eligiendo_el_destino_la_ubicacion_no_cierra_la_chincheta(self):
        d = self.s['ubicacionDestino']
        self.assertTrue(d['abierta'] and d['pin'], f'eligiendo el destino, ⌖ con ubicación precisa no cierra la chincheta ({d})')
        self.assertEqual((d['ubicacion'], d['confirmado']), (0, None), 'ni usa la ubicación como destino')

    def test_origen_y_destino_se_distinguen_en_barra_boton_y_forma(self):
        o, d = self.s['paraOrigen'], self.s['paraDestino']
        self.assertEqual((o['para'], o['boton']), ('Desde dónde', 'Salgo de aquí'), f'eligiendo la salida ({o})')
        self.assertEqual((d['para'], d['boton']), ('A dónde', 'Voy aquí'), f'eligiendo el destino ({d})')
        self.assertTrue(o['forma'] and d['forma'], 'las dos chinchetas se dibujan')
        self.assertIn('chincheta-origen', o['forma'])
        self.assertIn('chincheta-destino', d['forma'])
        # forma, no solo color: la marca blanca es un círculo en la salida y un cuadrado en el destino
        self.assertIn('<circle', o['forma'])
        self.assertNotIn('<rect', o['forma'])
        self.assertIn('<rect', d['forma'])
        self.assertNotIn('<circle', d['forma'])

    def test_cambiar_de_pestana_cierra_como_cancelar_sin_guardar(self):
        v = self.s['pestana']
        self.assertFalse(v['abierta'] or v['barra'] or v['pin'] or v['clase'], v)
        self.assertEqual((v['cancelado'], v['guardados']), (1, 0))
        self.assertIsNone(v['confirmado'])

    def test_escape_solo_desde_la_barra_o_el_mapa(self):
        self.assertTrue(self.s['escapeFuera']['abierta'], 'Escape con el foco en otra parte no cancela')
        v = self.s['escapeBarra']
        self.assertEqual((v['abierta'], v['cancelado'], v['foco']), (False, 1, 'adv-mapa'), 'Escape en la barra cancela y el foco vuelve a quien la abrió')

    def test_historial_una_entrada_que_se_reutiliza_y_nunca_vuelve_atras(self):
        self.assertLessEqual(self.s['abrirHist']['len'], 1, 'abrir pone una entrada o reutiliza la libre de antes')
        self.assertNotIn(self.s['abrirHist']['marca'], (None, 'libre'), 'con el id de la sesión')
        v = self.s['cancelarFuera']
        self.assertFalse(v['abierta'] or v['barra'] or v['pin'], v)
        self.assertEqual(v['cancelado'], 0, 'cancelar() lo llama quien abrió: no vuelve a avisar')
        self.assertEqual((v['len'], v['marca']), (self.s['abrirHist']['len'], 'libre'), 'cerrar deja la entrada libre, sin volver atrás')
        self.assertLessEqual(self.s['ciclos'], 1, '20 ciclos de abrir y cerrar: como mucho una entrada de más')

    def test_atras_cancela_y_el_foco_vuelve_sin_salir_de_la_app(self):
        v = self.s['atras']
        self.assertFalse(v['abierta'] or v['barra'] or v['pin'], v)
        self.assertEqual((v['cancelado'], v['seguir'], v['salio'], v['foco']), (1, 0, 0, 'adv-mapa'),
                         f'Atrás es «Cancelar», no llega a seguir.js y el foco vuelve a quien la abrió ({v})')
        self.assertEqual(self.s['a'], {'abierta': False, 'salio': 0, 'c1': 0, 'c2': 0, 'pines': 0}, 'a) elegir; elegir; cerrar: sin chinchetas sueltas')
        self.assertEqual(self.s['aAtras']['salio'], 0, 'a) un Atrás posterior gasta la entrada libre y no sale')
        self.assertEqual(self.s['b'], {'abierta': False, 'salio': 0, 'c1': 0, 'c2': 1, 'seguir': 0}, 'b) elegir; elegir; Atrás')
        self.assertEqual(self.s['c'], {'abierta': True, 'c1': 0, 'c2': 0}, 'c) cancelar() y elegir() seguidos: la segunda sigue')
        self.assertEqual(self.s['cAtras'], {'abierta': False, 'c2': 1, 'salio': 0}, 'c) y Atrás la cancela')
        self.assertEqual(self.s['e'], {'abierta': False, 'c1': 1}, 'e) Atrás y Adelante no reabre')
        self.assertTrue(self.s['eAbre'])
        self.assertEqual(self.s['eAtras'], {'abierta': False, 'c2': 1, 'salio': 0}, 'e) un elegir() posterior se cancela con Atrás')

    def test_capa_atras_366_seguimiento_y_chincheta_con_su_propia_marca(self):
        js = re.sub(r'/\*.*?\*/|//[^\n]*', '', (FRONTAL / 'seguir.js').read_text(encoding='utf-8'), flags=re.S)
        self.assertNotIn('history.back(', js)
        self.assertEqual(self.s.get('capas1'), {'abierta': True, 'c1': 0}, '1) dejar de seguir y abrir la chincheta a la vez: sigue abierta')
        self.assertEqual(self.s.get('capas1Atras'), {'abierta': False, 'c1': 1, 'seguir': 0, 'salio': 0}, '1) y Atrás la cancela')
        self.assertEqual(self.s.get('capas2'), {'abierta': False, 'c1': 1, 'siguiendo': True})
        self.assertEqual(self.s.get('capas2Atras1'), {'siguiendo': True, 'seguir': 0, 'salio': 0},
                         '2) cerrada la chincheta con su botón, el primer Atrás no cierra el seguimiento')
        self.assertEqual(self.s.get('capas2Atras2'), {'siguiendo': False, 'seguir': 1, 'salio': 0}, '2) el segundo Atrás sí, sin salir de la app')
        self.assertEqual(self.s.get('capas3'), {'abierta': False, 'c1': 1, 'siguiendo': True, 'seguir': 0, 'salio': 0},
                         '3) Atrás con la chincheta abierta encima del seguimiento: cancela solo la chincheta')
        self.assertEqual(self.s.get('capas3Atras'), {'siguiendo': False, 'seguir': 1, 'salio': 0})
        self.assertLessEqual(self.s.get('capasCiclos', 99), 1, '20 ciclos de seguir y dejar de seguir: como mucho una entrada de más')
        self.assertEqual(self.s.get('capasEncima'), 1, '#387: 20 ciclos de una capa encima de otra abierta, cerrada con un botón: una sola entrada de más')
        self.assertEqual(self.s.get('capasOtra'), {'arriba': 1, 'otra': 0, 'otraAbierta': True, 'fondo': True, 'salio': 0},
                         '#387: con otra capa abierta después sobre su entrada libre, se apila y Atrás cierra solo la de arriba')

    def test_la_barra_va_antes_que_el_mapa_al_tabular(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="chincheta-barra"', html, 'falta la barra de la chincheta')
        self.assertLess(html.index('id="chincheta-barra"'), html.index('id="mapa"'), 'la barra, antes del mapa en el orden del tabulador')

    def test_nombre_por_la_parada_mas_cercana_a_menos_de_300_m(self):
        self.assertEqual(self.s['puro']['cerca']['parada'], 'Boulevard')
        self.assertEqual((self.s['puro']['lejos']['parada'], self.s['puro']['lejos']['origen']), (None, 'mapa'))
        self.assertIsNone(self.s['puro']['pilaLejana']['parada'], 'una pila tocada de lejos no da nombre')

    def test_barra_y_region_viva_en_la_pagina(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'id="chincheta-oido" role="status" aria-live="polite"', 'la región viva está siempre en la página')
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.chincheta-barra button \{[^}]*min-height: 48px', 'botones de la barra de 48 px')


class TestBotonUbicacion349(unittest.TestCase):
    """#349: ⌖ sin ubicación es «Activar ubicación»; por preguntar lo pide; denegado, abre los pasos de los ajustes; tras verlos, ⌖ tachado."""

    _salida = None

    @property
    def s(self):
        if TestBotonUbicacion349._salida is None:
            TestBotonUbicacion349._salida = _ejecutar_node(HARNES_BOTON_UBICACION, 'boton.mjs')
        return TestBotonUbicacion349._salida

    def test_por_preguntar_es_pildora_y_el_toque_lo_pide(self):
        self.assertEqual((self.s['preguntar']['forma'], self.s['preguntar']['texto']), ('pildora', 'Activar ubicación'))
        self.assertTrue(self.s['preguntar']['pildora'])
        self.assertEqual(self.s['preguntar']['etiqueta'], 'Activar ubicación', 'el nombre accesible es el texto visible')
        self.assertEqual((self.s['preguntarTocado']['tocados'], self.s['preguntarTocado']['nota']), (1, False))

    def test_un_no_del_navegador_tras_tocar_abre_la_nota_con_los_pasos(self):
        v = self.s['denegadoTrasTocar']
        self.assertTrue(v['nota'], v)
        # #425: sin saber el navegador (aquí no hay navigator), el icono junto a la dirección; nunca el candado, que Safari de iOS no tiene
        self.assertEqual(v['pasos'], 'Icono a la izquierda de la dirección › Ubicación › Permitir')

    def test_denegado_abre_la_nota_sin_volver_a_pedir(self):
        self.assertEqual(self.s['denegado']['forma'], 'pildora')
        v = self.s['denegadoTocado']
        self.assertEqual((v['nota'], v['tocados']), (True, 0), v)

    def test_tras_ver_la_nota_queda_tachado_con_forma_no_solo_color(self):
        v = self.s['trasNota']
        self.assertEqual((v['forma'], v['texto'], v['tachada'], v['pildora']), ('tachada', '', True, False), v)
        self.assertEqual(v['etiqueta'], 'Ubicación desactivada')
        self.assertTrue(self.s['tachadaTocada']['nota'], 'el ⌖ tachado vuelve a enseñar los pasos')
        svg = re.search(r'id="btn-ubicacion".*?</button>', (FRONTAL / 'index.html').read_text(encoding='utf-8'), re.S).group(0)
        self.assertIn('class="tacha"', svg, 'la raya del ⌖ tachado es un trazo del dibujo')

    def test_con_zona_aproximada_es_el_boton_de_siempre(self):
        self.assertEqual((self.s['aprox']['forma'], self.s['aprox']['texto']), ('normal', ''))
        self.assertEqual(self.s['aprox']['etiqueta'], 'Mi ubicación')
        self.assertEqual((self.s['aproxTocado']['tocados'], self.s['aproxTocado']['nota']), (1, False))

    def test_pasos_en_android_e_ios(self):
        self.assertEqual(self.s['android'], 'Ajustes › Aplicaciones › Garaiz › Permisos › Ubicación')
        self.assertEqual(self.s['ios'], 'Ajustes › Privacidad y seguridad › Localización › Garaiz')

    def test_tabla_de_formas(self):
        self.assertEqual(self.s['tabla'], {'yo': 'normal', 'arrancando': 'normal', 'sinApiFallo': 'pildora', 'sinApiDenegada': 'tachada', 'http': 'normal'})

    def test_con_la_ubicacion_recordada_no_sale_activar_al_abrir_422(self):
        self.assertEqual(self.s['recordada'], ['normal', 'pildora'])

    def test_pildora_de_44_px(self):
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'#btn-ubicacion\.pildora \{[^}]*min-height: 44px')

    def test_sin_api_de_permisos_un_no_del_navegador_cuenta_como_denegado(self):
        # #368 (6): en una WebView sin `navigator.permissions`, el segundo toque volvía a pedir en vez de dar los pasos
        a = self.s['sinApi']
        self.assertEqual((a['primero']['tocados'], a['primero']['nota']), (1, False), 'sin saber nada, se pregunta')
        self.assertTrue(a['no']['nota'], 'el «no» abre los pasos')
        self.assertEqual((a['otraVez']['tocados'], a['otraVez']['nota']), (1, True), 'otro toque: los pasos, sin volver a pedir')

    def test_sin_api_de_permisos_el_no_se_olvida_al_volver_a_la_app(self):
        # Revisor de #379: sin API, el «no» quedaba atascado toda la sesión: quien daba el permiso en los ajustes seguía viendo la nota
        v, otro = self.s['sinApiAlVolver'], self.s['sinApiOtroNo']
        self.assertEqual((v['tocados'], v['nota']), (2, False), 'al volver, ⌖ vuelve a preguntar en vez de dar los pasos')
        self.assertTrue(otro['nota'], 'un «no» nuevo vuelve a abrir los pasos')

    def test_usar_mi_ubicacion_con_el_permiso_denegado_abre_la_misma_nota(self):
        # #368 (2): «Usar mi ubicación» enseñaba el aviso breve viejo («… centrar el mapa en ti») en vez de la nota de ⌖
        u = self.s['usarYo']
        self.assertEqual((u['nota'], u['tocados'], u['focoAlCerrar']), (True, 0, 'adv-usar-yo'))

HARNES_BIENVENIDA_CENTRA = r"""
// #205: al cerrar la bienvenida con tu ubicación, el mapa te centra en lo que se ve (como el arranque), no en todo el contenedor
const w = await import(process.argv[2] + '/bienvenida.js');
const caja = (top, left, bottom, right) => ({ top, left, bottom, right, width: right - left, height: bottom - top });
globalThis.t = (x) => x;
const rects = {}, els = {};
const el = (s) => (els[s] ||= { hidden: true, disabled: false, innerHTML: '', onclick: null, querySelectorAll: () => [], querySelector: () => null,
  getBoundingClientRect: () => rects[s] || caja(0, 0, 0, 0), focus() {} });
globalThis.document = { querySelector: el, querySelectorAll: () => [] };
const proj = (ll, z) => { const [lat, lon] = Array.isArray(ll) ? ll : [ll.lat, ll.lng]; const s = 256 * 2 ** z, r = lat * Math.PI / 180;
  return { x: (lon + 180) / 360 * s, y: (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * s }; };
const unproj = (p, z) => { const s = 256 * 2 ** z; return { lat: 180 / Math.PI * Math.atan(Math.sinh(Math.PI - 2 * Math.PI * p.y / s)), lng: p.x / s * 360 - 180 }; };
let cajaMapa, tam, vista = null;
const mapa = { getContainer: () => ({ getBoundingClientRect: () => cajaMapa }), project: proj, unproject: unproj, getZoom: () => 12,
  getSize: () => ({ x: tam.x, y: tam.y }), invalidateSize: () => { tam = { x: cajaMapa.width, y: cajaMapa.height }; },
  setView: (c, z, o) => { vista = { c, z, o }; }, fitBounds() {} };
const YO = { lat: 43.3183, lon: -1.9812 };
const estado = { yo: YO, todas: [] };
const b = w.crearBienvenida({ estado, L: {}, mapa, zona: { contains: () => true }, verGrupo: () => true, ajustarVista() {}, cambiarOperadores() {} });
const r = {};
// Ordenador, vista Mapa: #mapa sube 64 px bajo la cabecera (top: -64px) y ocupa todo el ancho
for (const ancho of [900, 1280]) {
  globalThis.innerWidth = ancho; globalThis.innerHeight = 770;
  cajaMapa = caja(-64, 0, 770, ancho); tam = { x: ancho, y: 834 }; vista = null;
  rects['.cabecera'] = caja(0, 0, 64, ancho);
  b.abrirBienvenida();
  els['#bienvenida-todo'].onclick();
  if (!vista) { r[ancho] = null; continue; }
  const a = proj([YO.lat, YO.lon], vista.z), c = proj(vista.c, vista.z);
  r[ancho] = { x: Math.round(cajaMapa.left + a.x - c.x + tam.x / 2), y: Math.round(cajaMapa.top + a.y - c.y + tam.y / 2), zoom: vista.z };
}
console.log(JSON.stringify(r));
"""




class TestBienvenidaCentraEnLoVisible(unittest.TestCase):
    """#205: la bienvenida no deshace el centrado del arranque: tu punto queda en el centro de lo que se ve, con zoom 15."""

    def test_al_cerrar_la_bienvenida_tu_punto_queda_bajo_la_cabecera_y_centrado(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar bienvenida.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'bienvenida.mjs'
            guion.write_text(HARNES_BIENVENIDA_CENTRA, encoding='utf-8')
            r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        for ancho in ('900', '1280'):
            v = s[ancho]
            self.assertIsNotNone(v, f'{ancho} px: el mapa no se movió al cerrar la bienvenida')
            self.assertEqual(v['zoom'], 15)
            self.assertLessEqual(abs(v['x'] - int(ancho) / 2), 20, f'{ancho} px: no queda centrado en horizontal ({v})')
            # antes, y = 385: el centro de todo el contenedor, 32 px por encima del centro de lo visible (417)
            self.assertLessEqual(abs(v['y'] - (64 + 770) / 2), 20, f'{ancho} px: no queda en el centro de lo visible ({v})')


# #193: el predicado «mapa quieto» del humo, ejecutado en Node contra estados del mapa simulados (sin navegador). Lee la cadena JS de humo.py
HARNES_MAPA_QUIETO = r"""
const fuente = process.argv[2];
const quieto = eval('(' + fuente + ')');
const anim = (estado) => ({ playState: estado });
const marca = (...animaciones) => ({ getAnimations: () => animaciones });
function caso({ zoom = false, pan = false, cluster = false, paradas = [marca()] } = {}) {
  globalThis.window = { __mapa: { _animatingZoom: zoom, _panAnim: pan ? { _inProgress: true } : { _inProgress: false } } };
  globalThis.document = { querySelector: (s) => (s === '.leaflet-cluster-anim' && cluster ? {} : null),
    querySelectorAll: (s) => (s === '.icono-parada.leaflet-marker-icon' ? paradas : []) };
  return quieto();
}
console.log(JSON.stringify({
  quieto: caso(),
  terminada: caso({ paradas: [marca(anim('finished')), marca()] }),
  zoom: caso({ zoom: true }),
  desplazamiento: caso({ pan: true }),
  burbujas: caso({ cluster: true }),
  deslizandose: caso({ paradas: [marca(), marca(anim('running'))] }),
}));
"""


class TestHumoEstable193(unittest.TestCase):
    """#193: el humo fallaba de vez en cuando en la CI. (1) El toque a 26 px medía la parada mientras su marca aún se deslizaba tras el zoom animado de
    comprobar_mapa (la ficha de la bici se abre en mitad de la animación) y la app, que decide con la posición final, la abría. (2) Cerca repinta
    sus filas cada 20 s y `tocar` sujetaba un nodo que ya no estaba en el documento."""

    HUMO = FRONTAL / 'humo' / 'humo.py'

    def _funcion(self, nombre):
        humo = self.HUMO.read_text(encoding='utf-8')
        m = re.search(rf'(?ms)^def {nombre}\(.*?(?=^\S)', humo)
        self.assertIsNotNone(m, f'humo.py debe tener {nombre}')
        return m.group(0)

    def test_el_mapa_solo_cuenta_como_quieto_sin_animaciones_ni_marcas_deslizandose(self):
        humo = self.HUMO.read_text(encoding='utf-8')
        m = re.search(r'(?s)^JS_MAPA_QUIETO = """(.*?)"""', humo, re.M)
        self.assertIsNotNone(m, 'humo.py debe definir JS_MAPA_QUIETO: medir marcas solo con el mapa quieto')
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            guion = Path(d) / 'quieto.mjs'
            guion.write_text(HARNES_MAPA_QUIETO, encoding='utf-8')
            r = subprocess.run([node, str(guion), m.group(1)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(s['quieto'], 'sin animaciones el mapa está quieto')
        self.assertTrue(s['terminada'], 'una transición ya terminada no cuenta')
        for caso in ('zoom', 'desplazamiento', 'burbujas', 'deslizandose'):
            self.assertFalse(s[caso], f'con {caso} en curso las marcas no están en su sitio: no se puede medir')

    def test_el_toque_a_26_px_mide_las_paradas_con_el_mapa_quieto(self):
        cuerpo = self._funcion('comprobar_toque_parada')
        medidas = [m.start() for m in re.finditer(r'= ev\((?:buscar|libre)\)', cuerpo)]
        self.assertGreaterEqual(len(medidas), 3, 'mide la parada al empezar, tras cerrar la ficha anterior y con la ficha abierta')
        for i in medidas:
            antes = cuerpo[:i].rsplit('\n', 2)[-2]
            self.assertIn('esperar_mapa_quieto(pag)', antes, f'cada medida va justo después de esperar al mapa quieto: «{cuerpo[i - 80:i + 20]}»')
        self.assertIn('pag.wait_for_function(JS_MAPA_QUIETO', self._funcion('esperar_mapa_quieto'), 'espera al estado, no un tiempo fijo')

    def test_tocar_no_sujeta_un_nodo_que_la_pagina_puede_repintar(self):
        cuerpo = self._funcion('tocar')
        for paso in ('scroll_into_view_if_needed', 'bounding_box', 'touchscreen.tap'):
            self.assertNotIn(paso, cuerpo, f'«{paso}» en un paso aparte: si Cerca repinta en medio, el nodo ya no está en el documento')
        self.assertRegex(cuerpo, r'pag\.locator\(selector\)\.first\.tap\(timeout=\d+\)',
                         'un solo toque del localizador: vuelve a buscar el nodo y espera a que esté quieto y sin nada encima')


class TestViajeSinLineasDeCerca217(unittest.TestCase):
    """#217: con «¿A dónde vas?» abierto, el mapa enseñaba las vías de tren y los tramos de cada tren hasta su próxima estación
    (pane `tramos`, opacos: no los cubría la atenuación de #203) como si fueran parte del viaje. Ninguna capa de líneas de la app,
    salvo la del viaje, puede verse con `#mapa.planificando`. El recuento real de polilíneas en cada estado lo hace el humo."""

    def setUp(self):
        self.css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)

    def panes_con_lineas(self):
        """Los panes donde algún módulo dibuja líneas (L.polyline o L.geoJSON); sin `pane`, el de Leaflet por defecto."""
        panes = set()
        for f in FRONTAL.glob('*.js'):
            if f.name == 'planifica.js':
                continue                      # el propio viaje (panes plan y planPuntos)
            texto = f.read_text(encoding='utf-8')
            for m in re.finditer(r'L\.(?:polyline|geoJSON)\(', texto):
                cola = texto[m.end():m.end() + 400].split('\n')[0]
                p = re.search(r"pane: '(\w+)'", cola)
                panes.add(p.group(1) if p else 'overlay')
        return panes

    def ocultos_con_viaje(self):
        ocultos = set()
        for selectores, cuerpo in re.findall(r'([^{}]+)\{([^{}]*)\}', self.css):
            if re.search(r'display:\s*none', cuerpo) and '#mapa.planificando' in selectores:
                ocultos |= set(re.findall(r'\.leaflet-(\w+)-pane', selectores))
        return ocultos

    def test_con_un_viaje_no_se_ve_ningun_pane_con_lineas_que_no_sean_del_viaje(self):
        panes = self.panes_con_lineas()
        self.assertTrue({'overlay', 'tramos', 'bidegorris'} <= panes, panes)    # las vías de tren, sus tramos y los bidegorris
        self.assertEqual(panes - self.ocultos_con_viaje(), set(), 'panes con líneas que siguen a la vista bajo el viaje')

    def test_las_marcas_de_tus_paradas_tampoco_y_el_humo_cuenta_las_lineas_en_cada_estado(self):
        self.assertIn('lineaSel', self.ocultos_con_viaje(), 'las marcas de tus paradas (minutos de otras líneas) no son del viaje')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_viaje_sin_lineas(nav, base, cache, a.lengua, 1280, a.con_ubicacion, a.capturas)', humo)


# #208: «Cerca de ti» de la ficha de una línea se refresca. Con la línea entre las favoritas que pintan las burbujas, usa esa misma
# respuesta (la ficha y la burbuja dicen lo mismo); si no, pide la suya. Cambia solo su bloque y solo si cambia (sin parpadeo ni
# pérdida de foco), y con la pestaña Líneas en otra vista no pide nada
HARNES_208 = r"""
const fs = await import('fs'), vm = await import('vm');
const raiz = process.argv[2];
const ctx = { localStorage: { getItem: (k) => (k === 'plataforma.idioma' ? 'es' : null) }, navigator: { languages: ['es'] }, document: { documentElement: { classList: { add() {} }, dataset: {} } } };
vm.createContext(ctx);
vm.runInContext(['i18n-eu.js', 'i18n-en.js', 'i18n.js'].map((f) => fs.readFileSync(raiz + '/' + f, 'utf8')).join('') + '\nthis.__tn = tn;', ctx);
globalThis.t = (k, p) => ctx.t(k, p);
globalThis.tn = (n, a, b, p) => ctx.__tn(n, a, b, p);
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
// #vl-cuerpo cuenta sus repintados enteros; el bloque de «Cerca de ti» guarda cada cambio suyo
const cuerpo = { _h: '', enteros: 0, scrollTop: 0, get innerHTML() { return this._h; }, set innerHTML(v) { this._h = v; this.enteros += 1; } };
const bloque = { cambios: [], set outerHTML(v) { this.cambios.push(v); } };
const nodos = { '#vl-cuerpo': cuerpo, '#vl-cuerpo .vl-cerca': bloque };
globalThis.document = { hidden: false, body: { classList: { toggle() {} }, dataset: { vista: 'lineas' } },
  querySelector: (q) => (nodos[q] ||= { innerHTML: '', onclick: null, addEventListener() {} }), querySelectorAll: () => [] };
const li = await import(raiz + '/lineas.js');
const T1 = { operador: 'euskotren', grupo: 'euskotren', linea: 'T1', nombre: 'Lasarte/Oria-Hendaia', color: '#bfcf3a', modo: 'tren' };
const fav = (m1, m2) => ({ ...T1, sentidos: [{ destino: 'Hendaia', parada: { id: 'euskotren:LAS1', nombre: 'Lasarte-Oria', lat: 43.2685, lon: -2.019, distancia_m: 130 },
  proximas: [{ minutos: m1, tiempo_real: true, viaje: 'a', destino: 'Hendaia' }, { minutos: m2, tiempo_real: false, viaje: 'b', destino: 'Hendaia' }] }] });
const ficha = { ...T1, sentidos: [{ destino: 'Hendaia', paradas: [{ nombre: 'Lasarte-Oria', proximas: [] }, { nombre: 'Hendaia', proximas: [] }] }] };
let servidor = fav(6, 13), pedidas = 0;
globalThis.fetch = async (u) => {
  if (String(u).includes('/api/plan/favoritas')) pedidas += 1;
  return { ok: true, status: 200, json: async () => (String(u).includes('/api/plan/linea') ? ficha : { favoritas: [servidor] }) };
};
const estado = { avisos: [], yo: { lat: 43.269, lon: -2.02 }, fav: [] };
const vl = { listas: {}, favoritas: [], filtro: '' };
const lin = li.crearLineas({ estado, L: {}, vl, lm: { esFavorita: () => false, verLineaEnMapa() {} }, favoritas: { alternarFavoritaLinea() {}, pintarViendo() {} },
  horarios: { htmlHorario: () => '', pintarHorario() {}, activarHorario() {} }, verGrupo: () => true, fuera: { htmlEstacionesBici: () => '', hayEstacionesBici: () => false } });
const llano = (h) => (h || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const ultimo = () => llano(bloque.cambios.at(-1));
const s = {};
await lin.abrirLinea('euskotren', 'T1');
s.alAbrir = llano(cuerpo.innerHTML.match(/<div class="vl-cerca">[\s\S]*?<\/ul><\/div>/)?.[0]);
const enteros = cuerpo.enteros;
// 1) La línea está en las burbujas: su misma respuesta, sin pedir otra (el servidor ya diría otra cosa)
estado.fav = [fav(2, 9)]; servidor = fav(4, 11); pedidas = 0;
await lin.refrescarCerca();
s.burbujas = { texto: ultimo(), pedidas };
// 2) No está: pide la suya
estado.fav = []; servidor = fav(3, 10); pedidas = 0;
await lin.refrescarCerca();
s.propia = { texto: ultimo(), pedidas };
// 3) Nada cambia: no se toca el bloque
const cambios = bloque.cambios.length;
await lin.refrescarCerca();
s.igual = bloque.cambios.length - cambios;
s.enteros = cuerpo.enteros - enteros;
// 4) Con la pestaña en el mapa o la app en segundo plano, nada
document.body.dataset.vista = 'mapa'; pedidas = 0;
await lin.refrescarCerca();
document.body.dataset.vista = 'lineas'; document.hidden = true;
await lin.refrescarCerca();
s.fuera = pedidas;
// 5) Un fallo del servidor deja lo último que llegó
document.hidden = false; const antes = bloque.cambios.length;
globalThis.fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });
await lin.refrescarCerca();
s.fallo = bloque.cambios.length - antes;
// 6) Carrera (el revisor): abres la ficha antes del GPS y su petición, sin ubicación, va lenta; llega la ubicación y sale otra, rápida.
// La vieja llega la última: se descarta (ni pisa el bloque con la parada de cabecera ni repinta la ficha entera)
const lentas = [];
const cabecera = { ...fav(40, 50), sentidos: [{ ...fav(40, 50).sentidos[0], parada: { id: 'x', nombre: 'CABECERA', lat: 0, lon: 0, distancia_m: null } }] };
const responde = (cuerpoR) => ({ ok: true, status: 200, json: async () => cuerpoR });
globalThis.fetch = async (u) => {
  u = String(u);
  if (u.includes('/api/plan/linea')) return responde(ficha);
  if (!u.includes('lat=')) return new Promise((res) => lentas.push(() => res(responde({ favoritas: [cabecera] }))));
  return responde({ favoritas: [fav(2, 9)] });
};
estado.yo = null; estado.fav = [];
const abrir = lin.abrirLinea('euskotren', 'T1');
await new Promise((r) => setTimeout(r, 10));
estado.yo = { lat: 43.269, lon: -2.02 };
await lin.refrescarCerca();
const enterosAntes = cuerpo.enteros, cambiosAntes = bloque.cambios.length, scroll = (cuerpo.scrollTop = 120);
lentas.splice(0).forEach((f) => f()); await abrir;
s.carrera = { texto: ultimo(), enteros: cuerpo.enteros - enterosAntes, cambios: bloque.cambios.length - cambiosAntes, scroll: cuerpo.scrollTop === scroll,
  cuerpo: cuerpo.innerHTML.includes('CABECERA') };
// 7) Las favoritas guardadas sin ubicación (antes del primer fix) no valen para «Cerca de ti» si ya la hay: se pide la suya
estado.fav = [cabecera]; pedidas = 0;
globalThis.fetch = async (u) => { if (String(u).includes('/api/plan/favoritas')) pedidas += 1; return responde({ favoritas: [fav(5, 12)] }); };
await lin.refrescarCerca();
s.favSinUbicacion = { texto: ultimo(), pedidas };
// 8) Otra línea: con la T1 abierta sale un refresco suyo, lento; abres la 28, cuya petición también tarda. La de la T1 llega antes:
// no se pinta en la ficha de la 28 (aunque sea la más nueva que ha llegado). Luego llega la de la 28 y sí
const p28 = { operador: 'dbus', grupo: 'dbus', linea: '28', nombre: 'Amara-Benta Berri', color: null, modo: 'bus', sentidos: [{ destino: 'Amara',
  parada: { id: 'dbus:9', nombre: 'Easo 19', lat: 43.31, lon: -1.99, distancia_m: 153 }, proximas: [{ minutos: 4, tiempo_real: true, viaje: 'c', destino: 'Amara' }] }] };
const f28 = { ...p28, sentidos: [{ destino: 'Amara', paradas: [{ nombre: 'Easo 19', proximas: [] }, { nombre: 'Amara', proximas: [] }] }] };
estado.fav = [];
let lento = false;
const enCola = (cuerpoR) => new Promise((res) => lentas.push(() => res(responde(cuerpoR))));
globalThis.fetch = async (u) => {
  u = String(u);
  if (u.includes('/api/plan/linea')) return responde(u.includes('linea=28') ? f28 : ficha);
  const r = { favoritas: [u.includes('euskotren') ? fav(1, 8) : p28] };
  return lento ? enCola(r) : responde(r);
};
await lin.abrirLinea('euskotren', 'T1');
lento = true;
const refrescoT1 = lin.refrescarCerca();
const abrir28 = lin.abrirLinea('dbus', '28');
await new Promise((r) => setTimeout(r, 10));
const [llegaT1, llega28] = lentas.splice(0);
const cambios28 = bloque.cambios.length, enteros28 = cuerpo.enteros;
llegaT1(); await refrescoT1;
s.otraLinea = { trasT1: { cerca: vl.cerca?.linea ?? null, cambios: bloque.cambios.length - cambios28, enteros: cuerpo.enteros - enteros28 } };
llega28(); await abrir28;
s.otraLinea.tras28 = { linea: vl.detalle.linea, cerca: vl.cerca?.linea, cuerpo: llano(cuerpo.innerHTML.match(/<div class="vl-cerca">[\s\S]*?<\/ul><\/div>/)?.[0]) };
// 9) El caso de cada día (el revisor): la línea no está en las burbujas y tu ubicación no cambia. Un refresco sale y tarda (6 min); otro
// posterior llega antes (2 min). Cuando por fin llega el primero, se descarta: gana la última que salió, no la última que llegó
lento = false;
await lin.abrirLinea('euskotren', 'T1');
lento = true;
globalThis.fetch = async (u) => {
  u = String(u);
  if (u.includes('/api/plan/linea')) return responde(ficha);
  return lento ? enCola({ favoritas: [fav(6, 13)] }) : responde({ favoritas: [fav(2, 9)] });
};
const refrescoLento = lin.refrescarCerca();
await new Promise((r) => setTimeout(r, 10));
lento = false;
await lin.refrescarCerca();
const trasRapido = ultimo(), cambiosRapido = bloque.cambios.length;
lentas.splice(0).forEach((f) => f()); await refrescoLento;
s.turno = { trasRapido, final: ultimo(), cambios: bloque.cambios.length - cambiosRapido, cerca: vl.cerca.sentidos[0].proximas[0].minutos };
console.log(JSON.stringify(s));
"""


class TestCercaDeTiViva208(unittest.TestCase):
    """#208: con la ficha de una línea abierta, «Cerca de ti» se refresca al ritmo de las burbujas y dice lo mismo que ellas."""

    _salida = None

    @property
    def s(self):
        if TestCercaDeTiViva208._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h208.mjs'
                guion.write_text(HARNES_208, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCercaDeTiViva208._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCercaDeTiViva208._salida

    def test_con_la_linea_en_las_burbujas_dice_lo_mismo_que_ellas(self):
        self.assertIn('6 min', self.s['alAbrir'])
        b = self.s['burbujas']
        self.assertIn('→ Hendaia', b['texto'])
        self.assertIn('2 min', b['texto'], 'los minutos de la burbuja, no los de una petición aparte')
        self.assertIn('9 min', b['texto'])
        self.assertEqual(b['pedidas'], 0, 'con la respuesta de las burbujas no hace falta pedir otra')

    def test_sin_la_linea_en_las_burbujas_pide_la_suya(self):
        p = self.s['propia']
        self.assertEqual(p['pedidas'], 1)
        self.assertIn('3 min', p['texto'])
        self.assertIn('10 min', p['texto'])

    def test_solo_cambia_su_bloque_y_solo_si_cambia(self):
        self.assertEqual(self.s['enteros'], 0, 'el refresco no repinta la ficha entera (perdería el foco y parpadearía)')
        self.assertEqual(self.s['igual'], 0, 'con los mismos datos no se toca el bloque')

    def test_fuera_de_lineas_o_en_segundo_plano_no_pide_nada_y_un_fallo_no_borra(self):
        self.assertEqual(self.s['fuera'], 0)
        self.assertEqual(self.s['fallo'], 0, 'un 503 deja lo último que llegó')

    def test_una_respuesta_vieja_sin_ubicacion_que_llega_tarde_se_descarta(self):
        c = self.s['carrera']
        self.assertIn('Lasarte-Oria', c['texto'], c)
        self.assertIn('2 min', c['texto'], c)
        self.assertEqual(c['cambios'], 0, f'la respuesta vieja no pisa el bloque con la parada de cabecera: {c}')
        self.assertEqual(c['enteros'], 0, 'ni repinta la ficha entera')
        self.assertFalse(c['cuerpo'], 'la parada de cabecera no sale bajo «Cerca de ti»')
        self.assertTrue(c['scroll'], 'ni sube la ficha arriba')

    def test_favoritas_sin_ubicacion_no_valen_si_ya_la_hay(self):
        f = self.s['favSinUbicacion']
        self.assertEqual(f['pedidas'], 1, 'con la respuesta de las burbujas sin distancias, pide la suya')
        self.assertIn('5 min', f['texto'])
        self.assertNotIn('CABECERA', f['texto'])

    def test_la_respuesta_de_otra_linea_no_se_pinta_en_la_ficha_abierta(self):
        o = self.s['otraLinea']
        self.assertEqual(o['trasT1'], {'cerca': None, 'cambios': 0, 'enteros': 0}, f'la respuesta de la T1 no entra en la ficha de la 28: {o}')
        self.assertEqual((o['tras28']['linea'], o['tras28']['cerca']), ('28', '28'), o)
        self.assertIn('Easo 19', o['tras28']['cuerpo'])

    def test_un_refresco_lento_que_llega_despues_de_otro_mas_nuevo_se_descarta(self):
        t = self.s['turno']
        self.assertIn('2 min', t['trasRapido'], t)
        self.assertEqual(t['cambios'], 0, f'el refresco viejo (6 min) no pisa al nuevo (2 min): {t}')
        self.assertEqual(t['cerca'], 2, t)


HARNES_TREN_EN_VIA = r"""
const v = await import(process.argv[2] + '/vias.js');
const u = await import(process.argv[2] + '/util.js');
// Vía recta de oeste a este (un punto cada ~24 m, como la capa fundida) y la distancia de un punto a ella
const recta = (lat0, lon0, n, dlon = 0.0003) => Array.from({ length: n }, (_, i) => [lat0, lon0 + i * dlon]);
const via = recta(43, -2, 60);
const grafo = v.grafoVias([via]);
const aVia = (p) => Math.abs(p[0] - 43) * 111320;
const M = 1 / 111320;                                   // un metro de latitud en grados
// Antes de #219 el tren se dibujaba en su posición estimada (sobre el trazado GTFS, no sobre la vía que se ve)
const colocar = v.trenEnVia || ((g, t) => ({ punto: [t.lat, t.lon], tramo: null }));
const estacion = via[40];
const cerca = { lat: 43 + 80 * M, lon: -2 + 10 * 0.0003, hacia_siguiente: [[43 + 80 * M, -2 + 10 * 0.0003], [43 + 60 * M, -2 + 25 * 0.0003], estacion] };
const lejos = { lat: 43 + 400 * M, lon: -2 + 10 * 0.0003, hacia_siguiente: [[43 + 400 * M, -2 + 10 * 0.0003], estacion] };
const r1 = colocar(grafo, cerca), r2 = colocar(grafo, lejos);
// Dos vías en L con un hueco de ~70 m que salva el enganche (no se dibuja): en medio del hueco no hay vía
const a = recta(43.01, -2, 10), b = recta(43.01, -2 + 9 * 0.0003 + 0.0009, 10);
const gL = v.grafoVias([a, b]);
const medio = [43.01, -2 + 9 * 0.0003 + 0.00045];
const pegadoMedio = v.pegarAVia ? v.pegarAVia(gL, medio) : null;
console.log(JSON.stringify({
  cerca: { antes: Math.round(aVia([cerca.lat, cerca.lon])), punto: aVia(r1.punto),
    tramo: r1.tramo && { n: r1.tramo.length, empieza: r1.tramo[0], maxVia: Math.max(...r1.tramo.map(aVia)), fin: u.distM(r1.tramo[r1.tramo.length - 1], estacion) } },
  puntoCerca: r1.punto,
  lejos: { punto: r2.punto, tramo: r2.tramo, propio: [lejos.lat, lejos.lon] },
  medio: pegadoMedio && Math.round(u.distM(pegadoMedio, medio)),
}));
"""


class TestTrenEnLaViaQueSeVe(unittest.TestCase):
    """#219: el tren estimado va sobre el trazado GTFS y la vía que se dibuja es la de OSM (hasta ~200 m de diferencia).
    Se dibuja sobre la vía visible y su tramo hasta la próxima estación sale de él; lejos de toda vía, sin inventar."""

    _salida = None

    @property
    def s(self):
        if TestTrenEnLaViaQueSeVe._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar vias.js (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'tren_via.mjs'
                guion.write_text(HARNES_TREN_EN_VIA, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestTrenEnLaViaQueSeVe._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestTrenEnLaViaQueSeVe._salida

    def test_un_tren_a_mas_de_50_m_de_la_via_se_dibuja_sobre_ella_con_su_tramo(self):
        c = self.s['cerca']
        self.assertGreater(c['antes'], 50, 'el caso de prueba: el tren estimado está a 80 m de la vía')
        self.assertLess(c['punto'], 15, f'el tren se dibuja a {c["punto"]:.0f} m de la vía que se ve')
        self.assertIsNotNone(c['tramo'], 'con vía y camino hasta la estación, hay tramo')
        self.assertEqual(c['tramo']['empieza'], self.s['puntoCerca'], 'el tramo sale del tren, no de otro sitio')
        self.assertLess(c['tramo']['maxVia'], 15, 'el tramo va entero por la vía')
        self.assertLess(c['tramo']['fin'], 15, 'y llega a la próxima estación')

    def test_lejos_de_la_via_no_se_mueve_ni_se_inventa_tramo_ni_vale_un_enganche(self):
        lejos = self.s['lejos']
        self.assertEqual(lejos['punto'], lejos['propio'], 'a 400 m de toda vía, el tren va en su posición')
        self.assertIsNone(lejos['tramo'], 'y sin tramo: no se inventa una vía que no está')
        self.assertIsNotNone(self.s['medio'], 'hay una vía a menos de 250 m: se pega a ella')
        self.assertGreater(self.s['medio'], 25, 'el enganche entre dos vías no se dibuja: el tren no se pega a él')


HARNES_SEGUIR_TREN = r"""
const v = await import(process.argv[2] + '/vias.js');
const tr = await import(process.argv[2] + '/trenes.js');
const sg = await import(process.argv[2] + '/seguimiento.js');
const u = await import(process.argv[2] + '/util.js');
const M = 1 / 111320;
const recta = (lat0, lon0, n, dlon = 0.0003) => Array.from({ length: n }, (_, i) => [lat0, lon0 + i * dlon]);
const grafo = v.grafoVias([recta(43, -2, 60)]);
const tren = { viaje: 'v1', grupo: 'euskotren', linea: 'T1', lat: 43 + 80 * M, lon: -2 + 10 * 0.0003,
  hacia_siguiente: [[43 + 80 * M, -2 + 10 * 0.0003], [43, -2 + 40 * 0.0003]] };
const estado = { grafosVias: { euskotren: grafo }, vias: {}, trenes: [tren], marcadores: new Map() };
// Antes de #219 (segunda vuelta) el seguimiento de un tren salía de su posición en los datos
if (tr.trenesEnVia) estado.trenesEnVia = tr.trenesEnVia(estado);
const pos = sg.posicionDibujada ? sg.posicionDibujada(estado, 'euskotren', tren) : [tren.lat, tren.lon];
const icono = estado.trenesEnVia?.get('v1')?.punto || null;
// Vía de norte a sur y un punto a ~245 m al este: con celdas de 0,0005° (~40 m de longitud a 43° N) quedan 7 celdas
const ns = Array.from({ length: 40 }, (_, i) => [43 + i * 0.000225, -1.99951]);
const gNS = v.grafoVias([ns]);
const este = [43 + 20 * 0.000225, -1.99951 + 0.003014];
const pegadoEste = v.pegarAVia ? v.pegarAVia(gNS, este) : null;
console.log(JSON.stringify({
  seguir: { antes: Math.round(Math.abs(tren.lat - 43) * 111320), pos: Math.abs(pos[0] - 43) * 111320, igualIcono: !!icono && pos[0] === icono[0] && pos[1] === icono[1] },
  este: { d: Math.round(u.distM(este, [este[0], -1.99951])), pegado: pegadoEste && Math.round(u.distM(este, pegadoEste)) },
}));
"""


class TestSeguirUnTrenDesdeLaVia(unittest.TestCase):
    """#219, segunda vuelta: el halo, el destino y el recorrido de un tren seguido salen del punto donde se dibuja su
    icono (sobre la vía), no de su posición en los datos; y la búsqueda de vía cercana cubre el radio en los dos ejes."""

    _salida = None

    @property
    def s(self):
        if TestSeguirUnTrenDesdeLaVia._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node para ejecutar los módulos (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'seguir_tren.mjs'
                guion.write_text(HARNES_SEGUIR_TREN, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestSeguirUnTrenDesdeLaVia._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestSeguirUnTrenDesdeLaVia._salida

    def test_seguir_un_tren_a_80_m_de_la_via_sale_del_punto_pegado(self):
        s = self.s['seguir']
        self.assertGreater(s['antes'], 50, 'el caso: el tren de los datos está a 80 m de la vía')
        self.assertLess(s['pos'], 15, f'el halo y el recorrido seguido salen a {s["pos"]:.0f} m de la vía')
        self.assertTrue(s['igualIcono'], 'del mismo punto que el icono del tren')

    def test_la_via_cercana_se_encuentra_tambien_al_este_y_al_oeste(self):
        e = self.s['este']
        self.assertTrue(240 <= e['d'] <= 250, e)
        self.assertIsNotNone(e['pegado'], f'una vía a {e["d"]} m al este (dentro de 250 m) se tiene que encontrar')
        self.assertLessEqual(e['pegado'], 250)


# #139: el texto de cada placa de línea, a 4,5:1 sobre su fondo (la 29 de Dbus, #2b8a3e, llevaba blanco a 4,4:1)
HARNES_139 = r"""
globalThis.t = (k) => k;
const s = await import(process.argv[2] + '/salidas.js');
const u = await import(process.argv[2] + '/util.js');
const colores = [...u.PALETA, ...Object.values(u.HEX), '#2b8a3e', '#ffcc00', '#f2c500', '#7fb98c', '#0a67b5', '#3aa935', '#e30613', '#808080', '#ffffff', '#000000',
  s.tonoSentido('#2b8a3e', 1), s.tonoSentido('#00838f', 1)];
console.log(JSON.stringify({ placas: colores.map((c) => [c, s.estiloPlaca(c)]), noHex: [s.estiloPlaca('#abc'), s.estiloPlaca(undefined)], igual: s.fondoLegible('#1864ab'),
  vars: colores.map((c) => [c, u.varsPlaca(c)]),
  regla: ['#558b2f', '#2b8a3e', '#3f8a2b', '#d9480f', '#ef6c00', '#0e9f8e', '#e07b12'].map((c) => [c, u.estiloPlaca(c)]) }));
"""


def _razon(a, b):
    def lum(h):
        h = h.lstrip('#')
        v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = lum(a), lum(b)
    return (max(x, y) + .05) / (min(x, y) + .05)


class TestAccesibilidad139(unittest.TestCase):
    """#139 (lo justo para las tiendas): placas legibles, el asa de la hoja con nombre, «Ocultar lista» en vez de «Ver mapa» y
    ningún botón dentro de otro. axe, 44 px y contraste en pantalla: `comprobar_accesibilidad` del humo."""

    _salida = None

    @property
    def s(self):
        if TestAccesibilidad139._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h139.mjs'
                guion.write_text(HARNES_139, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestAccesibilidad139._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestAccesibilidad139._salida

    def test_el_texto_de_cada_placa_llega_a_4_5(self):
        for color, estilo in self.s['placas']:
            m = re.fullmatch(r'--c:(#[0-9a-f]{6});color:(#[0-9a-f]{6}|#fff)', estilo)
            self.assertIsNotNone(m, estilo)
            fondo, tinta = m.group(1), m.group(2).replace('#fff', '#ffffff')
            self.assertGreaterEqual(_razon(fondo, tinta), 4.5, f'{color} → {estilo}')

    def test_un_color_que_ya_se_lee_no_cambia(self):
        self.assertEqual(self.s['igual'], '#1864ab')
        self.assertEqual(dict(self.s['placas'])['#000000'], '--c:#000000;color:#fff')

    def test_un_color_raro_no_rompe(self):
        self.assertEqual(self.s['noHex'], ['--c:#abc;color:#fff', '--c:undefined;color:#fff'])

    def test_el_asa_de_la_hoja_tiene_nombre_y_su_texto_se_entiende(self):
        # #349: sin pastilla («Ver lista»/«Ocultar lista»): el asa se llama por lo que se ve más lo que hará (#hoja-accion, para el lector);
        # un aria-label taparía el resumen que se ve (WCAG 2.5.3). Su comportamiento, en TestCercaReposo349
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        asa = re.search(r'<button[^>]*id="hoja-asa"[^>]*>(.*?)</button>', html, flags=re.S)
        self.assertNotIn('aria-label', asa.group(0).split('>')[0])
        self.assertIn('<span class="sr" id="hoja-accion">', asa.group(1))
        self.assertIn('id="resumen"', asa.group(1), 'el resumen («3 buses…») forma parte del nombre')
        hoja = (FRONTAL / 'hoja.js').read_text(encoding='utf-8')
        self.assertNotIn('Ver mapa', hoja, '«Ver mapa ▾» con la lista abierta no decía qué hace: baja la lista')

    def test_ningun_boton_dentro_de_otro_control(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        for summary in re.findall(r'<summary>(.*?)</summary>', html, flags=re.S):
            self.assertNotIn('<button', summary, 'un botón dentro de <summary> (la «i» de «Acerca de los datos»)')
        mapa = (FRONTAL / 'mapa.js').read_text(encoding='utf-8')
        self.assertNotIn("creditos.setAttribute('role', 'button')", mapa, 'los créditos abiertos, con enlaces dentro, no son un botón')

    def test_axe_solo_en_la_prueba(self):
        for f in [FRONTAL / 'index.html', *FRONTAL.glob('*.js')]:
            self.assertNotRegex(f.read_text(encoding='utf-8'), r'axe-core|axe\.min\.js', f'{f.name}: axe-core no va en la app')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertRegex(humo, r'for ancho in \(a\.ancho, 1280\):.*\n.*comprobar_accesibilidad\(', 'el humo mide en el móvil y en el ordenador')

    def test_los_numeros_de_cerca_parada_y_buses_tambien_llegan_a_4_5(self):
        # Vuelta 1 del revisor: Cerca, la ficha de parada y la lista de buses pintaban `.num` en blanco fijo sobre --c en bruto
        for color, estilo in self.s['vars']:
            m = re.fullmatch(r'--c:(#[0-9a-f]{6});--tc:(#[0-9a-f]{6}|#fff)', estilo)
            self.assertIsNotNone(m, estilo)
            self.assertGreaterEqual(_razon(m.group(1), m.group(2).replace('#fff', '#ffffff')), 4.5, f'{color} → {estilo}')
        for f in ('cerca.js', 'paradas.js', 'buses.js'):
            js = (FRONTAL / f).read_text(encoding='utf-8')
            self.assertNotRegex(js, r'<li[^>]*style="--c:\$\{', f'{f}: una fila con número y el color de la línea en bruto')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        for sel in (r'\.lista \.num', r'\.llegada \.num', r'\.llegadas \.num'):
            regla = re.search(sel + r'\s*\{([^}]*)\}', css).group(1)
            self.assertIn('var(--tc', regla, f'{sel}: tinta fija sobre el color de la línea')

    def test_axe_con_otra_huella_no_se_usa(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('humo139', FRONTAL / 'humo' / 'humo.py')
        humo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(humo)
        self.assertTrue(hasattr(humo, 'axe_verificado'), 'el humo comprueba la huella de axe-core')
        self.assertRegex(humo.AXE, r'axe-core@\d+\.\d+\.\d+/', 'versión fija')
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / re.sub(r'\W', '_', humo.AXE)).write_text('window.axe = { run: async () => ({ violations: [] }) };', encoding='utf-8')
            with self.assertRaises(RuntimeError):
                humo.axe_verificado(Path(d))

    def test_el_humo_mide_placas_problematicas_en_cerca_y_en_la_parada(self):
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('def comprobar_accesibilidad', humo)
        cuerpo = humo[humo.index('def comprobar_accesibilidad'):humo.index('def main(')]
        self.assertIn("'linea': '29'", cuerpo, 'la 29 de Dbus (#2b8a3e) en Cerca y en la ficha de parada')
        self.assertIn("'#ef6c00'", cuerpo)

    def test_si_basta_oscurecer_un_10_por_ciento_se_queda_el_blanco(self):
        # Decisión del equipo con el probador (PR #270): el verde oliva con tinta oscura se veía apagado junto a la 29 y Lurraldebus
        for color, estilo in self.s['regla']:
            fondo, tinta = re.fullmatch(r'--c:(#[0-9a-f]{6});color:(#[0-9a-f]{6}|#fff)', estilo).groups()
            oscuro = color in ('#ef6c00', '#0e9f8e', '#e07b12')
            self.assertEqual(tinta, '#111418' if oscuro else '#fff', f'{color} → {estilo}')
            if oscuro:
                self.assertEqual(fondo, color, 'con tinta oscura, el color de la línea tal cual')
            else:
                cambio = max(1 - int(fondo[i:i + 2], 16) / int(color[i:i + 2], 16) for i in (1, 3, 5))
                self.assertLessEqual(cambio, .11, f'{color} → {fondo}: más de un 10 % más oscuro')

    def test_el_numero_del_bus_y_su_destino_en_el_mapa_con_la_tinta_de_su_placa(self):
        # Probador del PR #270: la 21 con placa oscura en la barra y número blanco en el mapa
        buses = (FRONTAL / 'buses.js').read_text(encoding='utf-8')
        self.assertNotRegex(buses, r'class="bus2[^"]*"[^>]*style="--c:\$\{color', 'el número del bus, con el color en bruto')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        for sel in (r'\.bus2 \.num', r'\.chip \.num', r'\.rejilla \.num'):
            self.assertIn('var(--tc', re.search(sel + r'\s*\{([^}]*)\}', css).group(1), sel)
        seg = (FRONTAL / 'seguimiento.js').read_text(encoding='utf-8')
        self.assertNotIn('<span style="--c:${c};color:${tintaSobre(c)}">', seg, 'el destino del bus seguido, sobre el color en bruto')

    def test_en_el_ordenador_el_asa_no_anuncia_un_estado_que_no_existe(self):
        # Probador del PR #270: a 1280 px se llamaba «Ocultar lista» y pasaba a aria-expanded=false sin ocultar nada.
        # El comportamiento lo mide el humo (comprobar_accesibilidad a 1280 px); aquí, que el humo lo mira
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('en el ordenador la cabecera de la lista no se oculta', humo)
        hoja = (FRONTAL / 'hoja.js').read_text(encoding='utf-8')
        self.assertRegex(hoja, r"matchMedia\('\(min-width: 900px\)'\)")


HARNES_349 = r"""
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, uno, varios, datos) => t(n === 1 ? uno : varios, { n, ...datos });
const dir = process.argv[2];
// Un DOM de mentira con lo que usa la hoja: atributos, clases, estilo, oyentes y medidas
const els = {}, rects = {};
let fila = false, ancho = false, historial = 0;
const clases = () => { const c = new Set(); return { add: (...x) => x.forEach((y) => c.add(y)), remove: (...x) => x.forEach((y) => c.delete(y)), contains: (x) => c.has(x),
  toggle: (x, si) => (si ? c.add(x) : c.delete(x)) }; };
// #386: las filas del historial bajo la caja (la segunda, si hay dos; si no, la primera)
const delHistorial = (s) => (s.includes('nth-child(2)') ? (historial >= 2 ? nodo('hist2') : null) : (historial >= 1 ? nodo('hist1') : null));
const nodo = (id) => (els[id] ||= { id, dataset: {}, attrs: {}, oyentes: {}, hidden: false, textContent: '', tabIndex: 0, offsetHeight: 0, scrollTop: 0, classList: clases(),
  style: { props: {}, setProperty(k, v) { this.props[k] = v; } },
  setAttribute(k, v) { this.attrs[k] = String(v); }, removeAttribute(k) { delete this.attrs[k]; }, getAttribute(k) { return this.attrs[k] ?? null; },
  addEventListener(e, f) { (this.oyentes[e] ||= []).push(f); }, getBoundingClientRect: () => rects[id] || { top: 0, bottom: 0 } });
const docOy = {}, vigias = [];
globalThis.document = { body: { dataset: {} }, querySelectorAll: () => [], activeElement: null, addEventListener: (e, f) => (docOy[e] ||= []).push(f),
  querySelector: (s) => (s === '#cerca-lista .cerca-tarjeta .llegadas > li' ? (fila ? nodo('fila') : null) : s.startsWith('#adv-recientes:') ? delHistorial(s)
    : nodo(s.replace('#', ''))) };
globalThis.matchMedia = () => ({ get matches() { return ancho; }, addEventListener() {} });
globalThis.visualViewport = { height: 640, addEventListener() {} };
globalThis.innerHeight = 640;
globalThis.requestAnimationFrame = (f) => f();
globalThis.ResizeObserver = class { constructor(f) { this.f = f; this.vistos = []; vigias.push(this); } observe(e) { this.vistos.push(e.id); } };
const mapaOy = {};
const mapa = { on: (ev, f) => ev.split(' ').forEach((e) => (mapaOy[e] ||= []).push(f)), invalidateSize() {} };
const h = await import(dir + '/hoja.js');
const ce = await import(dir + '/cerca.js');
let subidas = 0;
nodo('hoja-cuerpo').children = [nodo('panel-cerca')];
const hoja = h.crearHoja({ estado: { capaCerca: { addTo() {}, remove() {} } }, mapa, vl: {}, visible: () => true, pintarLista() {}, cerrarTarjeta() {}, fuera: { alSubirHoja: () => { subidas++; } } });
nodo('hoja-cuerpo').offsetHeight = 300;
nodo('hoja-asa').offsetHeight = 44;
const hb = nodo('hoja-buses'), asa = nodo('hoja-asa');
const foto = () => [hb.dataset.pos, hb.dataset.abierta, asa.attrs['aria-expanded'] ?? null, nodo('hoja-accion').textContent.trim()];
const tocar = () => asa.oyentes.click.forEach((f) => f());
const arrastrar = (dy) => { asa.oyentes.pointerdown[0]({ clientY: 500 }); asa.oyentes.pointermove[0]({ clientY: 500 + dy }); asa.oyentes.pointerup[0]({ clientY: 500 + dy }); tocar(); };
const r = {};
r.inicio = foto();
r.ciclo = [1, 2, 3].map(() => { tocar(); return foto(); });
r.altoSinFila = hb.style.props['--alto-reposo'];
hoja.alternarHoja(true); r.abrirDesdeBarra = foto()[0];
hoja.alternarHoja(true); r.abrirEnReposo = foto()[0];
tocar(); hoja.alternarHoja(true); r.abrirEntera = foto()[0];
hoja.alternarHoja(false); r.cerrar = foto()[0];
// Letra grande: la primera salida acaba a 330 px y luego a 600 (el cuerpo empieza en 100, el asa mide 44)
fila = true; rects['hoja-cuerpo'] = { top: 100, bottom: 400 };
rects.fila = { top: 280, bottom: 330 }; hoja.alternarHoja(true); r.altoGrande = hb.style.props['--alto-reposo'];
rects.fila = { top: 540, bottom: 600 }; hoja.alternarHoja(false); hoja.alternarHoja(true); r.altoTope = hb.style.props['--alto-reposo'];
nodo('panel-cerca').hidden = true; hoja.alternarHoja(false); hoja.alternarHoja(true); r.altoFueraDeCerca = hb.style.props['--alto-reposo'];
nodo('panel-cerca').hidden = false;
// #386: con historial manda la caja más dos filas (la segunda acaba a 300 px), aunque la primera parada quede más abajo; con una sola fila, esa
historial = 2; rects.hist2 = { top: 256, bottom: 300 }; hoja.alternarHoja(false); hoja.alternarHoja(true); r.altoHistorial = hb.style.props['--alto-reposo'];
historial = 1; rects.hist1 = { top: 230, bottom: 274 }; hoja.alternarHoja(false); hoja.alternarHoja(true); r.altoUnaFila = hb.style.props['--alto-reposo'];
historial = 0; fila = false;
// Arrastre: un paso cada vez, y no cuenta como toque
hoja.alternarHoja(false);
r.arrastre = [arrastrar(-60), foto()[0], arrastrar(-60), foto()[0], arrastrar(-60), foto()[0], arrastrar(60), foto()[0], arrastrar(-10), foto()[0]].filter(Boolean);
// Con un viaje, la hoja tiene sus alturas: de la barra a entera y vuelta
hoja.alternarHoja(false); hb.classList.add('viajando');
r.viaje = [1, 2].map(() => { tocar(); return foto(); });
hoja.alternarHoja(true); r.viajeAbrir = foto()[0];
hb.classList.remove('viajando');
// Un toque en el mapa la recoge del todo
hoja.alternarHoja(true); mapaOy.click.forEach((f) => f()); await new Promise((ok) => setTimeout(ok, 320)); r.toqueMapa = foto()[0];
// #389 (probador): con el teclado abierto, lo de encima del campo cambia de alto después de desplazar la hoja (Texto grande al elegir el
// origen) y el campo queda por encima del cuerpo: la hoja vuelve a ponerlo a la vista sin esperar a otro resize ni focusin
const campo = nodo('campo'); campo.matches = () => true; hb.contains = (e) => e === campo;
document.activeElement = campo; globalThis.visualViewport = { offsetTop: 0, height: 340, addEventListener() {} };
rects['.zona-mapa'] = { top: 76, bottom: 640 }; rects.campo = { top: 150, bottom: 200 }; nodo('hoja-cuerpo').scrollTop = 200;
(docOy.focusin || []).forEach((f) => f());
r.tecladoAbierto = [hb.classList.contains('teclado'), nodo('hoja-cuerpo').scrollTop];
rects.campo = { top: 52, bottom: 102 };
vigias.forEach((v) => v.f([]));
r.tecladoReajuste = { vigila: vigias.flatMap((v) => v.vistos), scrollTop: nodo('hoja-cuerpo').scrollTop };
document.activeElement = null; (docOy.focusout || []).forEach((f) => f()); nodo('hoja-cuerpo').scrollTop = 200;
vigias.forEach((v) => v.f([])); r.sinTeclado = [hb.classList.contains('teclado'), nodo('hoja-cuerpo').scrollTop];
globalThis.visualViewport = { height: 640, addEventListener() {} };
// En el ordenador la cabecera no anuncia estado ni acción y no se tabula
ancho = true; hoja.alternarHoja(true);
r.ordenador = [asa.attrs['aria-expanded'] ?? null, asa.attrs['aria-controls'] ?? null, nodo('hoja-accion').textContent, asa.tabIndex];
r.subidas = subidas;
r.puras = { sig: [h.siguientePos('barra'), h.siguientePos('reposo'), h.siguientePos('entera'), h.siguientePos('barra', true), h.siguientePos('entera', true)],
  arrastre: [h.pasoArrastre('barra', false), h.pasoArrastre('entera', true), h.pasoArrastre('reposo', true, true)],
  alto: [h.altoReposo(640), h.altoReposo(800), h.altoReposo(500), h.altoReposo(500, 300), h.altoReposo(640, 290), h.altoReposo(640, 400), h.altoReposo(900, 100)],
  viaje: [640, 800].flatMap((a) => [0, 300, 330, 600].map((n) => h.altoViaje?.(a, n) ?? null)),
  viajeAviso: [h.altoViaje(640, 410, 52), h.altoViaje(640, 600, 52), h.altoViaje(640, 300, 52)] };
// La tarjeta de cada parada
const par = (grupo, tipo, m) => ({ id: `${grupo}:1`, nombre: 'Amara', grupo, tipo, lat: 43.3, lon: -1.98, distancia_m: m });
const visible = (html) => html.replace(/<span class="sr">[^<]*<\/span>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const oido = (html) => html.replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
const nombreDe = (html) => html.match(/<span class="cerca-nombre">([\s\S]*?)<\/button>/)[1];
const tarjetas = { tuya: ce.htmlTarjetaCerca(par('dbus', 'bus', 240), 0), lugar: ce.htmlTarjetaCerca(par('lurraldebus', 'bus', 240), 1, true),
  euskotren: ce.htmlTarjetaCerca(par('euskotren', 'tren', 100), 2), renfe: ce.htmlTarjetaCerca(par('renfe', 'tren', 100), 3), urbano: ce.htmlTarjetaCerca(par('urbano', 'bus', 100), 4) };
r.tarjetas = Object.fromEntries(Object.entries(tarjetas).map(([k, v]) => [k, { visible: visible(nombreDe(v)), oido: oido(nombreDe(v)), letra: (v.match(/data-letra="(\w)"/) || [])[1] || null,
  operadorOculto: /<span class="sr">, (Dbus|Lurraldebus|Euskotren|Renfe|Urbanos)<\/span>/.test(v), distEnElNombre: /class="cerca-dist"/.test(nombreDe(v)),
  small: /<small/.test(v), emoji: /[\u{1F300}-\u{1FAFF}]/u.test(v) }]));
r.sub = [ce.tituloCerca({ tipo: 'gps' }, 3, 'ok'), ce.tituloCerca({ tipo: 'lugar' }, 1, 'ok')];
console.log(JSON.stringify(r));
"""


class TestCercaReposo349(unittest.TestCase):
    """#349: Cerca en reposo, limpio y bajo. Tres posiciones de la hoja en el móvil, con el asa como botón que da el paso siguiente (y lo
    dice al lector) en vez de «Ver lista»/«Ocultar lista»; el reposo deja ver la primera parada entera también con la letra grande, sin pasar
    de media pantalla; cada parada en una línea, con el operador para el lector y una letra en el icono. En pantalla: comprobar_cerca_reposo del humo."""

    _salida = None

    @property
    def s(self):
        if TestCercaReposo349._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h349.mjs'
                guion.write_text(HARNES_349, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestCercaReposo349._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestCercaReposo349._salida


    def test_con_el_teclado_si_lo_de_encima_cambia_de_alto_el_campo_vuelve_a_la_vista(self):
        # Probador de #389: con «Texto grande» a 390 px, Destino quedaba por encima del cuerpo (68–125 con el cuerpo en 108) tras elegir el origen
        self.assertEqual(self.s['tecladoAbierto'], [True, 200], 'con el campo a la vista, la hoja sube sobre el teclado sin desplazar nada')
        self.assertIn('panel-cerca', self.s['tecladoReajuste']['vigila'])
        self.assertEqual(self.s['tecladoReajuste']['scrollTop'], 200 - (100 - 52 + 8), 'el campo, otra vez entero bajo el borde del cuerpo')
        self.assertEqual(self.s['sinTeclado'], [False, 200], 'sin teclado, un cambio de alto no mueve la hoja')
    def test_el_asa_da_tres_pasos_y_dice_al_lector_lo_que_hara(self):
        s = self.s
        self.assertEqual(s['inicio'], [None, None, 'false', 'Mostrar la lista'], 'recogida al arrancar, y el lector oye qué hará el asa')
        self.assertEqual(s['ciclo'], [['reposo', 'true', 'true', 'Ampliar la lista'], ['entera', 'true', 'true', 'Recoger la lista'],
                                      ['barra', 'false', 'false', 'Mostrar la lista']])

    def test_abrir_desde_fuera_lleva_al_reposo_y_no_baja_una_hoja_entera(self):
        s = self.s
        self.assertEqual((s['abrirDesdeBarra'], s['abrirEnReposo'], s['abrirEntera'], s['cerrar']), ('reposo', 'reposo', 'entera', 'barra'))
        self.assertEqual(s['toqueMapa'], 'barra', 'un toque en el mapa la recoge del todo')

    def test_arrastrar_sube_o_baja_un_paso_y_no_cuenta_como_toque(self):
        # tres arrastres hacia arriba (el tercero ya no sube más), uno hacia abajo y un movimiento de 10 px, que es un toque: paso siguiente
        self.assertEqual(self.s['arrastre'], ['reposo', 'entera', 'entera', 'reposo', 'entera'])

    def test_con_un_viaje_mandan_sus_alturas(self):
        self.assertEqual([x[0] for x in self.s['viaje']], ['entera', 'barra'])
        self.assertEqual(self.s['viajeAbrir'], 'entera')

    def test_el_reposo_es_el_40_por_ciento_y_crece_hasta_la_mitad_si_la_primera_parada_no_cabe(self):
        s = self.s
        self.assertEqual(s['altoSinFila'], '256px', '40 % de 640')
        self.assertEqual(s['altoGrande'], '290px', 'la primera salida acaba a 230 px del cuerpo, más el asa y un margen')
        self.assertEqual(s['altoTope'], '320px', 'nunca más de media pantalla')
        self.assertEqual(s['altoFueraDeCerca'], '256px', 'fuera de Cerca no hay primera parada que medir')
        self.assertEqual((s['altoHistorial'], s['altoUnaFila']), ('260px', '256px'), '#386: la caja y dos filas del historial enteras, no la primera parada')
        self.assertEqual(s['puras']['alto'], [256, 320, 256, 256, 290, 320, 360])
        # #387: con opciones, la hoja llega a la tercera (lo que mide hoja.js), entre el 35 % y el 55 % de lo visible
        self.assertEqual(s['puras']['viaje'], [224, 300, 330, 352, 280, 300, 330, 440])
        # Probador de #447: el aviso de la salida aproximada sube el tope en lo que mide; el sitio sale del mapa, no de la tercera opción
        self.assertEqual(s['puras']['viajeAviso'], [404, 404, 300])
        self.assertEqual(s['puras']['sig'], ['reposo', 'entera', 'barra', 'entera', 'barra'])
        self.assertEqual(s['puras']['arrastre'], ['barra', 'entera', 'entera'])

    def test_en_el_ordenador_la_cabecera_no_anuncia_estado_ni_accion(self):
        self.assertEqual(self.s['ordenador'], [None, None, '', -1])

    def test_cada_parada_en_una_linea_con_el_operador_para_el_lector(self):
        t = self.s['tarjetas']
        self.assertEqual(t['tuya']['visible'], 'Amara 240 m · 3 min')
        self.assertEqual(t['tuya']['oido'], 'Amara, Dbus, a 240 m · 3 min a pie')
        self.assertEqual(t['lugar']['visible'], 'Amara 240 m', 'desde un lugar no hay «a pie»')
        for k, v in t.items():
            self.assertTrue(v['operadorOculto'], f'{k}: el nombre del operador va en .sr')
            self.assertFalse(v['small'], f'{k}: sin segunda línea bajo el nombre')
            self.assertFalse(v['emoji'], f'{k}: el icono de ir a pie es un SVG, no un emoji')
        self.assertTrue(t['tuya']['distEnElNombre'], 'la distancia, en la línea del nombre')

    def test_los_iconos_se_distinguen_por_una_letra_y_no_solo_por_el_color(self):
        letras = {k: v['letra'] for k, v in self.s['tarjetas'].items()}
        self.assertEqual(letras, {'tuya': 'D', 'lugar': 'L', 'euskotren': 'E', 'renfe': 'R', 'urbano': 'U'})
        css = (FRONTAL / 'estilo.css').read_text(encoding='utf-8')
        self.assertIn('content: attr(data-letra)', css)

    def test_el_titulo_ya_no_lleva_subtitulo(self):
        self.assertEqual(self.s['sub'], [{'resumen': '3 paradas cerca de ti', 'sub': ''}, {'resumen': '1 parada cerca del lugar elegido', 'sub': ''}])

    def test_los_textos_retirados_no_existen(self):
        textos = {f.name: f.read_text(encoding='utf-8') for f in [FRONTAL / 'index.html', *FRONTAL.glob('*.js')]}
        for retirado in ('Ocultar lista', 'Ver lista', 'Toca para ver lo que falta', 'hoja-boton', '--ancho-ver'):
            for nombre, texto in textos.items():
                self.assertNotIn(retirado, texto, f'{nombre}: «{retirado}»')
        self.assertNotIn('--ancho-ver', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))
        html = textos['index.html']
        self.assertIn('<label class="sr" for="adv-hasta">A dónde</label>', html, 'sin etiqueta a la vista sobre el campo (#386: «A dónde»)')
        self.assertIn('placeholder="A dónde"', html)
        self.assertIn('<div id="cerca-lista" role="group">', html, 'la lista se llama por el título de la hoja')
        cerca = textos['cerca.js']
        self.assertIn("nota.classList.toggle('sr', callada)", cerca, 'desde tu ubicación la nota («Cerca de ti») solo la oye el lector')

    def test_los_textos_nuevos_estan_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('Mostrar la lista', 'Ampliar la lista', 'Recoger la lista', 'a {h}', '{h} a pie'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, clave)

    def test_en_el_movil_el_reposo_y_entera_tienen_su_alto_y_sin_animacion_si_se_pide(self):
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertIn('.hoja-buses[data-pos="reposo"]:not(.viajando) { max-height: var(--alto-reposo, 40%); }', css)
        self.assertIn('.hoja-buses[data-pos="entera"]:not(.viajando)', css)
        self.assertRegex(css, r'prefers-reduced-motion: reduce\) \{ \.hoja-buses, \.icono-parada \.ip \{ transition: none; \} \}')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('fallos += comprobar_cerca_reposo(nav, base, cache, a.lengua, a.capturas)', humo, 'el humo lo mide en pantalla')


HARNES_349C = r"""
globalThis.t = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.replaceAll(`{${a}}`, b), k) : k);
globalThis.tn = (n, uno, varios, datos) => t(n === 1 ? uno : varios, { n, ...datos });
const dir = process.argv[2];
const mem = (inicial = {}) => { const m = { ...inicial }; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = String(v); }, removeItem: (k) => { delete m[k]; }, m }; };
globalThis.localStorage = mem();
const els = {}, enfocados = [];
const clases = () => { const c = new Set(); return { add: (...x) => x.forEach((y) => c.add(y)), remove: (...x) => x.forEach((y) => c.delete(y)), contains: (x) => c.has(x), toggle: (x, f) => (f ? c.add(x) : c.delete(x)) }; };
const OCULTOS = ['adv-cerrar', 'adv-fijas', 'adv-fijas-hasta', 'adv-yo', 'od-mapa', 'adv-sug-desde', 'adv-sug-hasta'];
// Los botones del historial salen de su HTML (data-i), con sus oyentes
const botonesDe = (n) => (n.botones = [...n.innerHTML.matchAll(/data-i="(\d+)"/g)].map((m) => ({ dataset: { i: m[1] }, oyentes: {}, addEventListener(e, f) { this.oyentes[e] = f; } })));
const nodo = (id) => (els[id] ||= { id, dataset: {}, oyentes: {}, hidden: OCULTOS.includes(id), inert: false, value: '', textContent: '', innerHTML: '', scrollTop: 0, classList: clases(),
  addEventListener(e, f) { (this.oyentes[e] ||= []).push(f); }, querySelectorAll() { return id === 'adv-recientes' ? botonesDe(this) : []; },
  focus() { if (this.hidden) return; document.activeElement = this; enfocados.push(id); (this.oyentes.focus || []).forEach((f) => f()); },     // oculto, no recibe el foco
  select() {}, getBoundingClientRect: () => ({ top: 0, bottom: 0 }), closest: () => null });
const disparar = (id, ev, e = {}) => (nodo(id).oyentes[ev] || []).forEach((f) => f({ preventDefault() {}, ...e }));
// Las listas del panel (Escape las mira): las fijas de Origen también llevan la clase `lugar-lista`
const LISTAS = { 'adv-fijas': 'lugar-lista adv-fijas', 'adv-fijas-hasta': 'lugar-lista adv-fijas', 'adv-sug-desde': 'lugar-lista', 'adv-sug-hasta': 'lugar-lista' };
const conClase = (sel) => { const [, cls, no] = sel.match(/^#adv \.([\w-]+)(?::not\(\.([\w-]+)\))?$/) || [];
  return cls ? Object.entries(LISTAS).filter(([, c]) => c.split(' ').includes(cls) && !(no && c.split(' ').includes(no))).map(([id]) => nodo(id)) : []; };
globalThis.document = { body: { dataset: { vista: 'cerca' } }, activeElement: null, querySelector: (s) => nodo(s.replace('#', '')), querySelectorAll: conClase };
const oyentes = {};
globalThis.addEventListener = (e, f) => { (oyentes[e] ||= []).push(f); };
globalThis.dispatchEvent = (ev) => { (oyentes[ev.type] || []).forEach((f) => f(ev)); return true; };
// El historial del navegador, para la capa con Atrás (capa.js): cada entrada es su estado
const pila = [null];
globalThis.history = { get state() { return pila.at(-1); }, pushState(st) { pila.push(st); }, replaceState(st) { pila[pila.length - 1] = st; } };
const atras = () => { pila.pop(); globalThis.dispatchEvent({ type: 'popstate', stopImmediatePropagation() {} }); };
const od = await import(dir + '/origendestino.js');
const og = await import(dir + '/origen.js');
const ce = await import(dir + '/cerca.js');
const r = {};
// Lo puro
const d = (n, i) => ({ valor: `v${i}`, nombre: n, lat: 43.3, lon: -1.98 });
let lista = [];
['Amara', 'Gros', 'Egia', 'Antiguo', 'Loiola', 'Intxaurrondo'].forEach((n, i) => { lista = od.anadirDestino(lista, d(n, i)); });
r.seis = lista.map((x) => x.nombre);
r.repetido = od.anadirDestino(lista, d('Egia', 2)).map((x) => x.nombre);
r.malos = od.destinosValidos([null, 'x', { nombre: 'Sin coords', valor: 'v' }, { ...d('Bien', 9), extra: 1 }, d('Bien', 9)]);
const almacen = mem();
od.recordarDestino(d('Amara', 1), almacen); od.recordarDestino(d('Gros', 2), almacen); od.recordarDestino({ nombre: 'roto' }, almacen);
r.guardados = od.leerDestinos(almacen).map((x) => x.nombre);
r.rotoEnAlmacen = od.leerDestinos(mem({ [od.CLAVE_DESTINOS]: '{no es json' }));
const nombreLugar = ce.nombreLugar;
r.textos = [od.textoOrigen({ tipo: 'gps' }, nombreLugar), od.textoOrigen({ tipo: 'lugar', aproximada: true, precision: 5000 }, nombreLugar),
  od.textoOrigen({ tipo: 'lugar', nombre: 'Gros', origen: 'busqueda' }, nombreLugar), od.textoOrigen({ tipo: 'lugar', nombre: 'Boulevard', origen: 'parada' }, nombreLugar),
  od.textoOrigen({ tipo: 'lugar', nombre: 'Punto del mapa', origen: 'mapa' }, nombreLugar), od.textoOrigen({ tipo: 'ninguno' }, nombreLugar)];
r.foco = [od.focoAlAbrir({ tipo: 'gps' }), od.focoAlAbrir({ tipo: 'ninguno' }), od.focoAlAbrir({ tipo: 'gps' }, 'afinar')];
r.sinRed = od.sitiosSinConexion([d('Gros', 1), { ...d('Madrid', 2), lat: 40.4, lon: -3.7 }], [{ nombre: 'Gros', lat: 43.32, lon: -1.97 }, { nombre: 'Boulevard', lat: 43.32, lon: -1.98 }]).map((x) => x.nombre);
const paradas = [{ nombre: 'Boulevard', lat: 43.3215, lon: -1.9850 }];
r.validos = ['mapa', 'parada', 'busqueda', 'otro'].map((origen) => !!og.lugarValido({ lat: 43.3, lon: -1.98, nombre: 'X', origen }));
r.arrancar = ['granted', 'prompt', 'denied', null, undefined].map((p) => og.pedirAlArrancar(p));
r.arrancarActivada = ['granted', 'prompt', 'denied', null, undefined].map((p) => og.pedirAlArrancar(p, true));
r.panel = [ce.textoPanel({ ubicacion: 'sin-pedir' }), ce.textoPanel({ ubicacion: 'denegada' }).clave.slice(0, 18)];
// El panel con un DOM de mentira
const estado = { yo: null, aprox: null, puntoCerca: null, modoOrigen: null, todas: paradas, capaCerca: { quitada: 0, puesta: 0, remove() { this.quitada++; }, addTo() { this.puesta++; } } };
const elegidos = [], viajes = [], hojas = [];
let viaje = false;
// Pedir la ubicación con una posición precisa ya presente la usa (usarGps) y avisa del origen nuevo, como cerca.js; sin ella, nada cambia aún
const cerca = { elegirLugar: (l, o) => { elegidos.push([l, o]); estado.puntoCerca = l; estado.modoOrigen = 'lugar'; },
  tocarUbicacion: () => { hojas.push('gps'); if (estado.yo) { estado.modoOrigen = 'gps'; globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN }); } } };
let sugDestinoCerradas = 0, guardadasFav = [];
const panel = od.crearOrigenDestino({ estado, mapa: {}, cerca, nombreLugar, ponerHoja: (p) => hojas.push(p), cerrarSugDestino: () => { sugDestinoCerradas++; }, paradasGuardadas: () => guardadasFav,
  hayViaje: () => viaje, irADestino: (x) => viajes.push(x.nombre), replanificar: () => viajes.push('otra vez'), cerrarViaje: () => { viaje = false; viajes.push('cerrado'); } });
const APART = ['cerca-nota', 'cerca-fallo', 'cerca-panel', 'cerca-lista', 'cerca-acerca'];
const foto = () => ({ abierto: panel.abierto(), clase: nodo('panel-cerca').classList.contains('od-abierto'), inert: APART.map((x) => nodo(x).inert),
  cerrarVisible: !nodo('adv-cerrar').hidden, foco: document.activeElement?.id, origen: nodo('adv-desde').value, fijas: !nodo('adv-fijas').hidden, usarYo: !nodo('adv-yo').hidden,
  mapa: !nodo('adv-mapa').hidden, pildora: !nodo('od-mapa').hidden });
r.reposo = { ...foto(), recientes: nodo('adv-recientes').hidden };
// 1) Sin origen: tocar el campo abre el panel con el foco en Origen, la lista apartada y sin marcas
nodo('hoja-cuerpo').scrollTop = 120;
nodo('adv-hasta').focus();
r.sinOrigen = { ...foto(), marcasQuitadas: estado.capaCerca.quitada, hoja: hojas.slice() };
// 2) Escape: se cierra, el foco vuelve al campo sin reabrirlo y la lista vuelve donde estaba
disparar('adv', 'keydown', { key: 'Escape' });
r.trasEscape = { ...foto(), scroll: nodo('hoja-cuerpo').scrollTop, marcasPuestas: estado.capaCerca.puesta };
// 3) Con GPS: el foco a Destino y Origen dice «Ubicación actual», sin «Usar mi ubicación»
estado.yo = { lat: 43.3183, lon: -1.9812, simulada: false };
nodo('adv-hasta').oyentes.click.forEach((f) => f());
r.conGps = foto();
disparar('adv-cerrar', 'click');
// 4) «Afinar» (garaiz:donde): atendido y en Origen; fuera de Cerca nadie lo atiende
estado.yo = null; estado.aprox = { lat: 43.3, lon: -1.98, precision: 5000 };
r.afinar = { atendido: og.pedirDonde('afinar'), ...foto() };
disparar('adv-cerrar', 'click');
document.body.dataset.vista = 'mapa';
r.afinarFuera = { atendido: og.pedirDonde('afinar'), abierto: panel.abierto() };
document.body.dataset.vista = 'cerca';
// 5) «Toca el mapa» con una chincheta de mentira: solo lo que confirma la persona; fuera de Gipuzkoa, nada
let llamada = null;
globalThis.Chincheta = { elegir: (o) => { llamada = o; return { cancelar() { llamada = 'cancelada'; } }; } };
og.pedirDonde('cambiar');
r.conChincheta = foto().mapa;
disparar('adv-mapa', 'click');
r.firma = Object.keys(llamada).sort();
r.inicial = llamada.inicial;
llamada.alConfirmar({ lat: 40.4, lon: -3.7, nombre: 'Fuera de Gipuzkoa', parada: null, origen: 'mapa' });
r.fueraDeGipuzkoa = { elegidos: elegidos.length, aviso: nodo('adv-n-desde').textContent };
disparar('adv-mapa', 'click');
llamada.alConfirmar({ lat: 43.3216, lon: -1.9851, nombre: 'Junto a Boulevard', parada: 'Boulevard', origen: 'parada' });
r.elegidoEnMapa = { lugar: elegidos.at(-1), foco: document.activeElement?.id, origen: nodo('adv-desde').value, scroll: null };
disparar('adv-mapa', 'click');
llamada.alConfirmar({ lat: 43.31, lon: -1.96, nombre: 'Punto del mapa', parada: null, origen: 'mapa' });
r.punto = { lugar: elegidos.at(-1)[0], origen: nodo('adv-desde').value };
disparar('adv-mapa', 'click');
llamada.alCancelar();
r.cancelado = { elegidos: elegidos.length, foco: document.activeElement?.id };
// 6) Con un viaje abierto, cambiar el origen lo repite; cerrar el panel cierra el viaje; el origen cambió: la lista arriba
viaje = true;
disparar('adv-mapa', 'click');
llamada.alConfirmar({ lat: 43.30, lon: -1.95, nombre: 'Punto del mapa', parada: null, origen: 'mapa' });
nodo('hoja-cuerpo').scrollTop = 300;
disparar('adv-cerrar', 'click');
r.conViaje = { viajes: viajes.slice(), scroll: nodo('hoja-cuerpo').scrollTop, abierto: panel.abierto() };
r.peticiones = typeof globalThis.fetch;
// 7) Probador de #361: una sola lista (la del campo activo) y lo escrito en Origen no se borra al pasar a Destino ni al volver al panel
estado.puntoCerca = null; estado.modoOrigen = null; viaje = false;
panel.abrir({ motivo: 'origen' });
nodo('adv-desde').value = 'Amara';
disparar('adv-desde', 'input');
nodo('adv-sug-desde').hidden = false;                 // sus sugerencias, a la vista
nodo('adv-hasta').focus();
r.unaLista = { origenCerrada: nodo('adv-sug-desde').hidden, destinoAntes: sugDestinoCerradas };
nodo('adv-desde').focus();
r.unaLista.destinoCerrada = sugDestinoCerradas > r.unaLista.destinoAntes;
panel.abrir({ motivo: 'origen' });                    // lo que hace planifica.js al elegir destino sin origen
globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
r.escrito = { valor: nodo('adv-desde').value, foco: document.activeElement?.id };
// 8) Tras ✕ (sin viaje y Destino vacío), al volver a Destino salen ya los recientes, también el recién guardado
globalThis.localStorage.setItem(od.CLAVE_DESTINOS, JSON.stringify([d('Anoeta', 7)]));
viaje = true; nodo('adv-hasta').value = 'Anoeta'; disparar('adv-hasta', 'input');
const ocultosConViaje = nodo('adv-recientes').hidden;
viaje = false; nodo('adv-hasta').value = '';
nodo('adv-borrar').focus(); nodo('adv-hasta').focus();
r.trasBorrar = { conViaje: ocultosConViaje, visibles: !nodo('adv-recientes').hidden, html: nodo('adv-recientes').innerHTML.includes('Anoeta') };
// 9) Vuelta 4 de #361: con un origen válido (Boulevard, de la chincheta), escribir «Amara» sin elegir lo anula (el viaje se rehace sin él);
// borrar lo escrito no lo recupera; escribir su mismo nombre o «Usar mi ubicación», sí
estado.puntoCerca = { lat: 43.3215, lon: -1.985, nombre: 'Boulevard', origen: 'parada' }; estado.modoOrigen = 'lugar';
globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
panel.abrir({}); viaje = true; viajes.length = 0;
const nombreValido = nodo('adv-desde').value, anulado = () => panel.origenAnulado?.() ?? null;
const escribir = (x) => { nodo('adv-desde').value = x; disparar('adv-desde', 'input'); };
const inicio = anulado();
escribir('Amara');
const conEscrito = anulado(), rehecho = viajes.slice();
escribir('');
const vacio = anulado();
escribir(nombreValido);
const mismoNombre = anulado();
escribir('Amara');
disparar('adv-yo', 'click');
r.anulado = { nombreValido, inicio, conEscrito, rehecho, vacio, mismoNombre, trasUsarYo: anulado() };
// 10) Vuelta 5 de #361 (revisor): ⌖ sin permiso (no llega ninguna ubicación) no suelta lo escrito; y la guarda misma, justo antes de pedir
const pedir = () => { const o = panel.origenParaPedir?.(); return o === undefined ? 'sin guarda' : o && o.nombre; };
estado.puntoCerca = { lat: 43.3245, lon: -1.9735, nombre: 'Gros', origen: 'busqueda' }; estado.modoOrigen = 'lugar';
globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
escribir('Amara');
disparar('btn-ubicacion', 'click');
globalThis.dispatchEvent({ type: od.EVENTO_PIDE_UBICACION });       // lo que avisa app.js al pedir la ubicación (#386)
r.gpsSinPermiso = { anulado: anulado(), pide: pedir(), campo: nodo('adv-desde').value };
// La guarda: el estado dice Boulevard pero el campo dice Gros (sin escrito ni evento): no sale; con el campo pintado, sí
llamada = null; disparar('adv-mapa', 'click');
llamada.alConfirmar({ lat: 43.3245, lon: -1.9735, nombre: 'Gros', parada: null, origen: 'mapa' });
const campoAntes = nodo('adv-desde').value, conCampo = pedir();
estado.puntoCerca = { lat: 43.3215, lon: -1.985, nombre: 'Boulevard', origen: 'parada' };
r.guarda = { campoAntes, conCampo, distinto: pedir(), anuladoTras: anulado() };
const pideTipo = () => panel.origenParaPedir()?.tipo ?? null;
// 11) #386: sin «Usar mi ubicación» entre los campos, el botón de ubicación del mapa suelta lo escrito, pero solo si ya manda tu posición precisa
estado.puntoCerca = null; estado.modoOrigen = 'gps'; estado.yo = { lat: 43.3183, lon: -1.9812, simulada: false };
globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
escribir('Amara');
const conEscritoGps = anulado();
globalThis.dispatchEvent({ type: od.EVENTO_PIDE_UBICACION });
r.botonConGps = { antes: conEscritoGps, despues: anulado(), campo: nodo('adv-desde').value, pide: pideTipo() };
// 12) Las filas fijas de Origen, solo con su foco: «Ubicación actual» si hay posición precisa y el campo dice otra cosa; «Seleccionar en el mapa»
disparar('adv-cerrar', 'click');
const fijas = () => ({ fijas: !nodo('adv-fijas').hidden, yo: !nodo('adv-yo').hidden, mapa: !nodo('adv-mapa').hidden, recientes: !nodo('adv-recientes').hidden });
nodo('adv-desde').focus();                       // tocar «Desde dónde» en reposo abre el panel con el foco ahí
r.fijas = { abierto: panel.abierto(), foco: document.activeElement?.id, diceUbicacion: fijas() };
disparar('adv', 'keydown', { key: 'Escape' });      // las filas fijas no son sugerencias: Escape cierra el panel igual (humo de #386)
r.fijas.escape = { abierto: panel.abierto(), foco: document.activeElement?.id };
nodo('adv-desde').focus();
escribir('Amara');
r.fijas.conEscrito = fijas();
disparar('adv-yo', 'click');
r.fijas.trasFila = { campo: nodo('adv-desde').value, foco: document.activeElement?.id, pide: pideTipo(), ...fijas() };
nodo('adv-hasta').focus();
r.fijas.enDestino = fijas();
r.fijas.mapaDestino = !nodo('adv-fijas-hasta').hidden;
// 13) El historial en reposo: hasta 3, los recientes y luego las paradas guardadas (★), sin repetir y sin «Borrar recientes»; tocar uno abre el viaje
globalThis.localStorage.setItem(od.CLAVE_DESTINOS, JSON.stringify([d('Anoeta', 7)]));
guardadasFav = [{ nombre: 'Boulevard', lat: 43.3215, lon: -1.985 }, { nombre: 'Anoeta', lat: 43.3, lon: -1.97 }, { nombre: 'Gros', lat: 43.32, lon: -1.97 }, { nombre: 'Egia', lat: 43.31, lon: -1.97 }];
disparar('adv-cerrar', 'click');
const textosHistorial = () => nodo('adv-recientes').innerHTML.replace(/<[^>]+>/g, '|').split('|').filter(Boolean);
r.historial = { abierto: panel.abierto(), visible: !nodo('adv-recientes').hidden, filas: textosHistorial(), borrar: !nodo('adv-borrar-recientes').hidden };
nodo('adv-hasta').focus();
r.historial.escribiendo = { filas: textosHistorial().length, borrar: !nodo('adv-borrar-recientes').hidden };
disparar('adv-cerrar', 'click');
viajes.length = 0;
nodo('adv-recientes').botones[1].oyentes.click();
r.historial.tocado = { viajes: viajes.slice(), abierto: panel.abierto(), destino: nodo('adv-hasta').value };
r.historialPuro = od.historial([d('A', 1)], [{ nombre: 'A', lat: 43.3, lon: -1.98 }, { nombre: 'B', lat: 43.31234567, lon: -1.98 }, { nombre: 'Sin', lat: NaN, lon: 1 }], 3)
  .map((x) => [x.nombre, !!x.fav, x.valor]);
// 14) La píldora «Seleccionar en el mapa» sobre el mapa: en Cerca, sin origen o con la zona aproximada, sin viaje, sin chincheta y sin escribir
const O = { ninguno: { tipo: 'ninguno' }, aprox: { tipo: 'lugar', aproximada: true }, lugar: { tipo: 'lugar' }, gps: { tipo: 'gps' } };
const base = { vista: 'cerca', viaje: false, chincheta: false, abierto: false };
r.pildoraPura = [od.pildoraMapa({ ...base, o: O.ninguno }), od.pildoraMapa({ ...base, o: O.aprox }), od.pildoraMapa({ ...base, o: O.lugar }), od.pildoraMapa({ ...base, o: O.gps }),
  od.pildoraMapa({ ...base, o: O.ninguno, vista: 'mapa' }), od.pildoraMapa({ ...base, o: O.ninguno, viaje: true }), od.pildoraMapa({ ...base, o: O.ninguno, chincheta: true }),
  od.pildoraMapa({ ...base, o: O.ninguno, abierto: true })];
disparar('adv-cerrar', 'click'); viaje = false;
estado.yo = null; estado.puntoCerca = null; estado.modoOrigen = null; estado.aprox = null;
globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
const sinOrigen = !nodo('od-mapa').hidden;
llamada = null; disparar('od-mapa', 'click');
const abreChincheta = !!llamada;
nodo('od-mapa').hidden = true;     // mientras se elige, la chincheta oculta la hoja y la píldora con ella
llamada.alCancelar();
const focoAlCancelar = document.activeElement?.id;
estado.yo = { lat: 43.3183, lon: -1.9812, simulada: false }; estado.modoOrigen = 'gps';
globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
r.pildora = { sinOrigen, abreChincheta, focoAlCancelar, conGps: !nodo('od-mapa').hidden };
// 15) Atrás (capa `od`): hace lo mismo que «‹»; abrir y cerrar con «‹» no deja más de una entrada de más
const antesPila = pila.length;
nodo('adv-hasta').focus();
const conPanel = { abierto: panel.abierto(), entradas: pila.length - antesPila, marca: !!globalThis.history.state?.od };
atras();
r.atras = { conPanel, abierto: panel.abierto(), foco: document.activeElement?.id, clase: nodo('panel-cerca').classList.contains('od-abierto'), cerrarVisible: !nodo('adv-cerrar').hidden };
nodo('adv-hasta').focus(); disparar('adv-cerrar', 'click');
const libre = globalThis.history.state?.od;
nodo('adv-hasta').focus();
r.atras.reabrir = { libre, entradas: pila.length - antesPila, abierto: panel.abierto() };
disparar('adv-cerrar', 'click');
// 16) LA GUARDA por todos los caminos (#386): tras cualquier pareja de gestos, lo que se pediría solo sale si el campo dice su nombre
globalThis.fetch = async () => ({ ok: true, json: async () => ({ lugares: [{ valor: 'B1', nombre: 'Gros', municipio: 'Donostia', tipo: 'barrio', lat: 43.32456, lon: -1.97349 }] }) });
const GROS = { lat: 43.3245, lon: -1.9735, nombre: 'Gros', origen: 'busqueda' }, PRECISA = { lat: 43.3183, lon: -1.9812, simulada: false };
const chincheta = async (punto) => { llamada = null; disparar('adv-mapa', 'click'); if (punto) llamada.alConfirmar(punto); else llamada.alCancelar(); };
const caminos = {
  escribir: () => escribir('Amara'), borrar: () => escribir(''), mismoNombre: () => escribir(od.textoOrigen(og.origenDe(estado), nombreLugar)),
  sugerencia: async () => { escribir('Gros'); disparar('adv-desde', 'keydown', { key: 'Enter' }); await new Promise((f) => setTimeout(f, 5)); },
  filaUbicacion: () => disparar('adv-yo', 'click'),
  botonUbicacion: () => { cerca.tocarUbicacion(); globalThis.dispatchEvent({ type: od.EVENTO_PIDE_UBICACION }); },
  chinchetaParada: () => chincheta({ lat: 43.3216, lon: -1.9851, nombre: 'Junto a Boulevard', parada: 'Boulevard', origen: 'parada' }),
  chinchetaFuera: () => chincheta({ lat: 40.4, lon: -3.7, nombre: 'Fuera de Gipuzkoa', parada: null, origen: 'mapa' }),
  chinchetaCancelar: () => chincheta(null),
  llegaPosicion: () => { estado.yo = PRECISA; globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN }); },
  pierdePosicion: () => { estado.yo = null; globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN }); },
  cerrarYAbrir: () => { disparar('adv-cerrar', 'click'); nodo('adv-desde').focus(); },
  atras: () => { atras(); nodo('adv-desde').focus(); },
  estadoSinAviso: () => { estado.puntoCerca = { lat: 43.3215, lon: -1.985, nombre: 'Boulevard', origen: 'parada' }; estado.modoOrigen = 'lugar'; },
};
const violaciones = [];
let salen = 0, anulados = 0;
for (const [yo, modo] of [[PRECISA, 'lugar'], [null, 'lugar'], [PRECISA, 'gps']]) {
  for (const a of Object.keys(caminos)) {
    for (const b of Object.keys(caminos)) {
      estado.yo = yo; estado.puntoCerca = GROS; estado.modoOrigen = modo; estado.aprox = null;
      globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
      if (!panel.abierto()) nodo('adv-desde').focus();
      escribir(od.textoOrigen(og.origenDe(estado), nombreLugar));
      for (const g of [a, b]) {
        await caminos[g]();
        const o = panel.origenParaPedir(), campo = nodo('adv-desde').value;
        if (!o) { anulados++; continue; }
        salen++;
        if (od.textoOrigen(o, nombreLugar) !== campo) violaciones.push(`${yo ? 'con' : 'sin'} posición, ${modo}: ${a} > ${b} (tras ${g}): sale «${od.textoOrigen(o, nombreLugar)}» con «${campo}» en el campo`);
      }
    }
  }
}
r.guardaTodos = { violaciones: violaciones.slice(0, 5), n: violaciones.length, salen, anulados, caminos: Object.keys(caminos).length };
// 17) Con un viaje (#387) la caja va plegada en una línea; tocar un campo la abre (`editando`, capa `od-editar` encima de `od`). Atrás,
// Escape y «‹» la pliegan otra vez sin pedir de nuevo y sin cerrar el viaje; con lo escrito en Origen sin elegir, se vuelve a pedir (la guarda
// dirá que falta el origen: el viaje de antes ya no es el del campo). Sin editar, «‹» cierra el panel como siempre.
for (let i = 0; i < 3 && panel.abierto(); i++) disparar('adv-cerrar', 'click');
viaje = false; estado.yo = PRECISA; estado.modoOrigen = 'gps'; estado.puntoCerca = null; globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
nodo('adv-hasta').focus();
viaje = true; panel.dejarDeEditar();                                      // como planifica.entrar al pintar las opciones
const ed = () => ({ editando: panel.editando(), clase: nodo('panel-cerca').classList.contains('editando'), abierto: panel.abierto(), viaje,
  entradas: pila.length, pedidas: viajes.length, editar: !!globalThis.history.state?.['od-editar'] });
r.editar = { plegado: ed() };
const base17 = pila.length;
nodo('adv-hasta').focus(); r.editar.tocar = ed();
atras(); r.editar.atras = ed();
nodo('adv-desde').focus(); disparar('adv', 'keydown', { key: 'Escape' }); r.editar.escape = ed();
nodo('adv-hasta').focus(); disparar('adv-cerrar', 'click'); r.editar.flecha = ed();
for (let k = 0; k < 10; k++) { nodo(k % 2 ? 'adv-desde' : 'adv-hasta').focus(); if (k % 2) disparar('adv', 'keydown', { key: 'Escape' }); else disparar('adv-cerrar', 'click'); }
r.editar.ciclos = ed();
nodo('adv-desde').focus(); escribir('Amara'); const antes17 = viajes.length; atras();
r.editar.escrito = { ...ed(), repide: viajes.slice(antes17) };
escribir(od.textoOrigen(og.origenDe(estado), nombreLugar));
r.editar.base = base17;
disparar('adv-cerrar', 'click'); r.editar.cerrar = ed();
viaje = false;
// 18) Con ubicación, vaciar Origen y cerrar el panel devuelve «Ubicación actual» (probador de #393); lo escrito sin elegir se queda (#361)
const vaciar = (texto) => { nodo('adv-desde').focus(); escribir(texto); disparar('adv-cerrar', 'click');
  return { campo: nodo('adv-desde').value, vale: !!panel.origenParaPedir(), abierto: panel.abierto() }; };
r.vaciar = { vacio: vaciar(''), espacios: vaciar('  '), escrito: vaciar('Amara') };
escribir(od.textoOrigen(og.origenDe(estado), nombreLugar));
// 20) #410: «Elegir en el mapa» también en «A dónde» (como Uber): tocar el campo (1) y la fila (2) abre la chincheta para el destino, sin
// origen inicial; lo confirmado es el destino (el origen no cambia) y abre el viaje; fuera de Gipuzkoa, el aviso va a Destino y nada cambia
{
  disparar('adv-cerrar', 'click');
  estado.puntoCerca = null; estado.modoOrigen = null; estado.yo = null; estado.aprox = null; viaje = false;
  for (const conYo of [false, true]) {
    if (conYo) { estado.modoOrigen = 'gps'; estado.yo = { lat: 43.3183, lon: -1.9812, simulada: false }; globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN }); }
    nodo('adv-hasta').focus();                                     // toque 1
    const fila = !nodo('adv-fijas-hasta').hidden;
    llamada = null; disparar('adv-mapa-hasta', 'click');           // toque 2
    const abre = llamada && { para: llamada.para, inicial: llamada.inicial, usarUbicacion: llamada.alUsarUbicacion };
    const antesOrigen = nodo('adv-desde').value, n = viajes.length, nElegidos = elegidos.length;
    llamada?.alConfirmar?.({ lat: 40.4, lon: -3.7, nombre: 'Fuera de Gipuzkoa', parada: null, origen: 'mapa' });
    const fuera = { aviso: nodo('adv-n-hasta').textContent, viajes: viajes.length - n };
    nodo('adv-n-hasta').textContent = '';
    llamada = null; disparar('adv-mapa-hasta', 'click');
    llamada?.alConfirmar?.({ lat: 43.3216, lon: -1.9851, nombre: 'Junto a Boulevard', parada: 'Boulevard', origen: 'parada' });
    viaje = true; panel.dejarDeEditar();                           // planifica.js abre el viaje: la caja se pliega
    r[conYo ? 'destinoMapaConYo' : 'destinoMapa'] = { fila, abre, fuera, viajes: viajes.slice(n), hasta: nodo('adv-hasta').value,
      origen: [antesOrigen, nodo('adv-desde').value], elegidosOrigen: elegidos.length - nElegidos, filaConViaje: !nodo('adv-fijas-hasta').hidden };
    viaje = false; disparar('adv-cerrar', 'click');
  }
  // Escribir otro destino con un viaje abierto lo cierra (y su edición, que suelta el campo): la fila del mapa sigue con Destino
  viaje = true; nodo('adv-hasta').focus(); panel.dejarDeEditar({ foco: false });
  viaje = false;                                                   // planifica.js cierra el viaje al escribir (salir)
  nodo('adv-hasta').value = 'zzqx'; disparar('adv-hasta', 'input');
  r.destinoMapaEscribiendo = !nodo('adv-fijas-hasta').hidden;
  viaje = false; nodo('adv-hasta').value = ''; disparar('adv-cerrar', 'click');
  estado.modoOrigen = null; estado.yo = null; globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
}
// 19) #400: el idioma cambia sin recargar (`garaiz:idioma`). Con tu ubicación, Origen pasa a decir «Uneko kokapena» y el origen sigue
// valiendo (la guarda de #361 no lo toma por algo escrito); lo escrito sin elegir se queda tal cual, y sigue anulando el origen
{
  const tES = globalThis.t, EU = { 'Ubicación actual': 'Uneko kokapena' };
  const enEuskera = () => { globalThis.t = (k, p) => (EU[k] ?? tES(k, p)); globalThis.dispatchEvent({ type: 'garaiz:idioma', detail: 'eu' }); };
  estado.puntoCerca = null; estado.modoOrigen = 'gps'; estado.yo = { lat: 43.3183, lon: -1.9812, simulada: false };
  globalThis.dispatchEvent({ type: od.EVENTO_ORIGEN });
  const antes = nodo('adv-desde').value;
  enEuskera();
  r.idioma = { antes, campo: nodo('adv-desde').value, pide: pideTipo() };
  globalThis.t = tES; globalThis.dispatchEvent({ type: 'garaiz:idioma', detail: 'es' });
  nodo('adv-desde').focus(); escribir('Amar');
  enEuskera();
  r.idioma.escrito = { campo: nodo('adv-desde').value, pide: pideTipo() };
  globalThis.t = tES; escribir(od.textoOrigen(og.origenDe(estado), nombreLugar)); disparar('adv-cerrar', 'click');
}
console.log(JSON.stringify(r));
"""


class TestDeDondeADonde349(unittest.TestCase):
    """#349 C: «de dónde a dónde». El campo abre Origen y Destino; la lista y las marcas se apartan (`inert`); el foco va a Destino o, si falta
    el origen, a Origen; Escape y «Cerrar» lo devuelven al campo. Origen dice «Ubicación actual», «Zona aproximada (±N km)» o el sitio, y
    lo escrito o tocado en el mapa (chincheta) es el lugar de Cerca. Los 5 últimos destinos, solo en el móvil. Al arrancar no se pregunta
    por la ubicación salvo con el permiso concedido. En pantalla y de principio a fin: comprobar_de_donde_a_donde del humo."""

    _salida = None

    @property
    def s(self):
        if TestDeDondeADonde349._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                guion = Path(d) / 'h349c.mjs'
                guion.write_text(HARNES_349C, encoding='utf-8')
                r = subprocess.run([node, str(guion), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            TestDeDondeADonde349._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestDeDondeADonde349._salida

    def test_los_destinos_recientes_son_los_5_ultimos_distintos_y_solo_lo_valido(self):
        s = self.s
        self.assertEqual(s['seis'], ['Intxaurrondo', 'Loiola', 'Antiguo', 'Egia', 'Gros'])
        self.assertEqual(s['repetido'], ['Egia', 'Intxaurrondo', 'Loiola', 'Antiguo', 'Gros'], 'uno repetido sube arriba sin duplicarse')
        self.assertEqual(s['malos'], [{'valor': 'v9', 'nombre': 'Bien', 'lat': 43.3, 'lon': -1.98}])
        self.assertEqual(s['guardados'], ['Gros', 'Amara'])
        self.assertEqual(s['rotoEnAlmacen'], [])

    def test_lo_que_dice_origen_en_cada_caso(self):
        self.assertEqual(self.s['textos'], ['Ubicación actual', 'Ubicación aproximada', 'Gros', 'Junto a Boulevard', 'Punto del mapa', ''])
        self.assertEqual(self.s['foco'], ['adv-hasta', 'adv-desde', 'adv-desde'])

    def test_sin_conexion_origen_ofrece_lo_que_hay_en_el_movil(self):
        self.assertEqual(self.s['sinRed'], ['Gros', 'Boulevard'], 'recientes y paradas guardadas, en Gipuzkoa y sin repetir')

    def test_un_punto_del_mapa_se_llama_como_la_parada_de_al_lado_y_fuera_no_vale(self):
        p = self.s['punto']      # lo nombra la chincheta (#355): aquí se guarda la parada sin «Junto a» (se traduce al pintarla) o «Punto del mapa»
        self.assertEqual((p['lugar']['nombre'], p['lugar']['origen'], p['origen']), ('Punto del mapa', 'mapa', 'Punto del mapa'))
        self.assertEqual(self.s['elegidoEnMapa']['lugar'][0]['nombre'], 'Boulevard')
        self.assertEqual(self.s['validos'], [True, True, True, False], 'un punto de la chincheta se guarda como lugar')

    def test_al_arrancar_solo_se_pregunta_con_el_permiso_concedido(self):
        self.assertEqual(self.s['arrancar'], [True, False, False, False, False])
        # #422: o si la persona ya la activó, salvo `denied` (el recorrido entero, en TestOrigenUnico295.test_activada_una_vez_activada_siempre_422)
        self.assertEqual(self.s['arrancarActivada'], [True, True, False, True, True])
        self.assertEqual(self.s['panel'], [{'clave': '', 'reintento': False}, 'No tenemos permiso'])
        app = (FRONTAL / 'app.js').read_text(encoding='utf-8')
        self.assertIn('cerca.arrancar();', app)
        self.assertNotIn('cerca.seguirUbicacion();', app, 'nadie escucha el GPS al arrancar sin mirar el permiso')

    def test_tocar_una_linea_abre_el_panel_con_el_foco_en_ella_y_aparta_la_lista(self):
        r = self.s['reposo']
        self.assertEqual((r['abierto'], r['cerrarVisible'], r['fijas'], r['inert']), (False, False, False, [False] * 5), 'en reposo, la caja sola: sin «‹» ni filas fijas')
        x = self.s['sinOrigen']
        self.assertEqual((x['abierto'], x['clase'], x['cerrarVisible']), (True, True, True))
        self.assertEqual(x['inert'], [True] * 5, 'la lista y lo que cuelga de ella, inert')
        self.assertNotIn("'#cerca-dinos'", (FRONTAL / 'origendestino.js').read_text(encoding='utf-8'), '#391: cinco apartados, sin «Dinos dónde estás»')
        self.assertEqual(x['foco'], 'adv-hasta', '#386: el foco se queda en la línea tocada (focoAlAbrir solo manda al pedir «¿Dónde estás?»)')
        self.assertEqual(x['marcasQuitadas'], 1)
        self.assertEqual(x['origen'], '')
        self.assertFalse(x['fijas'], 'con el foco en Destino, sin las filas de Origen')
        self.assertEqual((self.s['fijas']['abierto'], self.s['fijas']['foco']), (True, 'adv-desde'), 'tocar «Desde dónde» en reposo también abre, con el foco ahí')
        self.assertEqual(self.s['fijas']['escape'], {'abierto': False, 'foco': 'adv-hasta'}, 'con las filas fijas a la vista, Escape cierra el panel')

    def test_escape_devuelve_el_foco_al_campo_y_la_lista_donde_estaba(self):
        x = self.s['trasEscape']
        self.assertEqual((x['abierto'], x['clase'], x['cerrarVisible'], x['inert']), (False, False, False, [False] * 5))
        self.assertNotIn("'#cerca-dinos'", (FRONTAL / 'origendestino.js').read_text(encoding='utf-8'), '#391: Escape devuelve los cinco apartados')
        self.assertEqual(x['foco'], 'adv-hasta', 'el foco vuelve al campo, que no se reabre')
        self.assertEqual(x['scroll'], 120, 'el origen no cambió: la lista en el mismo sitio')
        self.assertEqual(x['marcasPuestas'], 1)

    def test_con_gps_el_foco_va_a_destino_y_origen_dice_ubicacion_actual(self):
        x = self.s['conGps']
        self.assertEqual((x['foco'], x['origen'], x['usarYo']), ('adv-hasta', 'Ubicación actual', False))

    def test_afinar_abre_origen_y_queda_atendido_solo_en_cerca(self):
        a = self.s['afinar']
        self.assertEqual((a['atendido'], a['abierto'], a['foco'], a['origen']), (True, True, 'adv-desde', 'Ubicación aproximada'))
        self.assertEqual(self.s['afinarFuera'], {'atendido': False, 'abierto': False})

    def test_toca_el_mapa_usa_la_chincheta_y_solo_vale_lo_que_confirma_la_persona(self):
        s = self.s
        self.assertTrue(s['conChincheta'], 'con la chincheta, «Toca el mapa»')
        self.assertEqual(s['firma'], ['alCancelar', 'alConfirmar', 'alUsarUbicacion', 'inicial', 'para'], 'Chincheta.elegir({ inicial, para, alConfirmar, alCancelar, alUsarUbicacion }) (#355, #410)')
        # #386/#390: la chincheta sale ya en el centro y empieza en el origen actual (aquí, la zona aproximada de «Afinar»)
        self.assertEqual(s['inicial'], {'lat': 43.3, 'lon': -1.98}, 'el origen actual, de inicial')
        self.assertEqual(s['fueraDeGipuzkoa']['elegidos'], 0)
        self.assertEqual(s['fueraDeGipuzkoa']['aviso'], 'Garaiz solo cubre Gipuzkoa. Elige un punto dentro.')
        lugar, opciones = s['elegidoEnMapa']['lugar']
        self.assertEqual((lugar['nombre'], lugar['origen'], opciones), ('Boulevard', 'parada', {'foco': False}))
        self.assertEqual((s['elegidoEnMapa']['foco'], s['elegidoEnMapa']['origen']), ('adv-hasta', 'Junto a Boulevard'), 'el paso siguiente es Destino')
        self.assertEqual(s['cancelado'], {'elegidos': 2, 'foco': 'adv-mapa'})

    def test_solo_se_ve_la_lista_del_campo_activo_y_lo_escrito_en_origen_se_queda(self):
        u = self.s['unaLista']
        self.assertTrue(u['origenCerrada'], 'al pasar a Destino se cierran las sugerencias de Origen')
        self.assertTrue(u['destinoCerrada'], 'al pasar a Origen se cierran las de Destino')
        self.assertEqual(self.s['escrito'], {'valor': 'Amara', 'foco': 'adv-desde'}, 'lo escrito sin elegir no se borra sin avisar')

    def test_lo_escrito_en_origen_sin_elegir_anula_el_origen_anterior(self):
        # Probador de #361 (vuelta 4): con «Amara» escrito, el viaje salía de Boulevard en silencio
        self.assertEqual(self.s['anulado'], {'nombreValido': 'Junto a Boulevard', 'inicio': False, 'conEscrito': True, 'rehecho': ['otra vez'],
                                             'vacio': True, 'mismoNombre': False, 'trasUsarYo': False})

    def test_el_boton_de_ubicacion_sin_permiso_no_suelta_lo_escrito(self):
        # Revisor de #361 (vuelta 5): ⌖ tachado, sin ubicación, y el viaje salía de Gros con «Amara» en el campo
        self.assertEqual(self.s['gpsSinPermiso'], {'anulado': True, 'pide': None, 'campo': 'Amara'})

    def test_la_guarda_no_deja_pedir_un_origen_que_el_campo_no_dice(self):
        g = self.s['guarda']
        self.assertEqual((g['campoAntes'], g['conCampo']), ('Punto del mapa', 'Punto del mapa'), 'con el campo y el origen iguales, sale')
        self.assertIsNone(g['distinto'], 'el estado dice Boulevard y el campo «Punto del mapa»: no se pide nada')
        self.assertTrue(g['anuladoTras'], 'y el origen queda anulado, como lo escrito sin elegir')

    def test_tras_borrar_el_destino_salen_ya_los_recientes(self):
        self.assertEqual(self.s['trasBorrar'], {'conViaje': True, 'visibles': True, 'html': True})

    def test_con_viaje_otro_origen_lo_repite_y_al_cerrar_la_lista_vuelve_arriba(self):
        c = self.s['conViaje']
        self.assertEqual(c['viajes'], ['otra vez', 'cerrado'])
        self.assertEqual((c['scroll'], c['abierto']), (0, False), 'el origen cambió: la lista rehecha, desde arriba')

    def test_los_recientes_no_salen_del_movil_y_desde_ya_no_existe(self):
        ruta = FRONTAL / 'origendestino.js'
        self.assertTrue(ruta.exists(), 'el panel de Origen y Destino vive en origendestino.js')
        js = ruta.read_text(encoding='utf-8')
        self.assertNotIn('fetch(', js, 'el panel no hace peticiones: el historial no viaja')
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('>Desde</label>', html)
        self.assertIn('<ul class="adv-recientes" id="adv-recientes" aria-label="Destinos recientes" hidden></ul>', html)
        self.assertIn('placeholder="Desde dónde"', html)
        self.assertNotIn('cerca-dinos', html, '#391: sin «Dinos dónde estás»: la caja y la píldora ya lo piden')
        self.assertNotIn('cerca-cambiar', html)
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertRegex(css, r'\.adv-reciente \{[^}]*min-height: 44px')

    def test_los_textos_nuevos_estan_en_euskera_e_ingles(self):
        i18n = texto_i18n()
        for clave in ('Ubicación actual', 'Ubicación aproximada', 'Desde dónde', 'A dónde', 'Elegir en el mapa', 'Salgo de aquí', 'Voy aquí', 'Destinos recientes',
                      'Borrar recientes', 'Cerca de {sitio}', 'Sin conexión no se puede buscar. Elige uno de estos.',
                      'Mueve el mapa para elegir el punto'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, clave)
        self.assertNotIn("'Dinos dónde estás para ver paradas':", i18n, '#391: el enlace se fue y su texto con él')

    def test_el_destino_se_elige_en_el_mapa_en_dos_toques_con_y_sin_ubicacion(self):
        for clave in ('destinoMapa', 'destinoMapaConYo'):
            x = self.s[clave]
            self.assertTrue(x['fila'], f'{clave}: #410, tocar «A dónde» enseña ya «Elegir en el mapa» (toque 1)')
            self.assertEqual(x['abre'], {'para': 'destino', 'inicial': None, 'usarUbicacion': None},
                             f'{clave}: la fila (toque 2) abre la chincheta para el destino; ⌖ no la cierra como si fuera tu origen')
            self.assertEqual(x['fuera'], {'aviso': 'Garaiz solo cubre Gipuzkoa. Elige un punto dentro.', 'viajes': 0}, clave)
            self.assertEqual((x['viajes'], x['hasta']), (['Junto a Boulevard'], 'Junto a Boulevard'), f'{clave}: lo confirmado es el destino y abre el viaje')
            self.assertEqual((x['origen'][0], x['elegidosOrigen']), (x['origen'][1], 0), f'{clave}: el origen no cambia')
            self.assertFalse(x['filaConViaje'], f'{clave}: con el viaje abierto y la caja plegada, la fila del mapa no se queda encima de las opciones')
        self.assertTrue(self.s['destinoMapaEscribiendo'], 'escribir otro destino con un viaje abierto no esconde «Elegir en el mapa» (humo de #410)')

    def test_sin_resultados_no_lo_encontramos_y_la_salida_al_mapa(self):
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        fila = '<li><button type="button" class="lugar-sug" id="adv-mapa-hasta"><span class="lugar-glifo" aria-hidden="true">⌖</span><span class="lugar-texto"><b>Elegir en el mapa</b></span></button></li>'
        self.assertIn(fila, html, '#410: la fila de Destino, con el mismo aspecto que una sugerencia')
        sug, fijas, recientes = html.index('id="adv-sug-hasta"'), html.index('id="adv-fijas-hasta"'), html.index('id="adv-recientes"')
        self.assertLess(sug, fijas, 'debajo de las sugerencias: la última fila')
        self.assertLess(fijas, recientes, 'sin nada escrito, antes de los recientes: a la vista sin desplazar')
        self.assertNotIn('Seleccionar en el mapa', html, 'un solo nombre: «Elegir en el mapa»')
        js = (FRONTAL / 'buscalugar.js').read_text(encoding='utf-8')
        self.assertIn("`<li class=\"lugar-vacio\">${t('No lo encontramos')}</li>`", js, 'sin resultados, «No lo encontramos» (y debajo la fila del mapa)')
        i18n = texto_i18n()
        for clave in ('Elegir en el mapa', 'No lo encontramos'):
            self.assertEqual(i18n.count(f"'{clave}':"), 2, clave)
        for viejo in ('Seleccionar en el mapa', 'Sin resultados. Prueba con otro nombre.'):
            self.assertNotIn(f"'{viejo}':", i18n, viejo)

    def test_otro_idioma_sin_recargar_origen_dice_su_nombre_nuevo_y_sigue_valiendo(self):
        x = self.s['idioma']
        self.assertEqual((x['antes'], x['campo'], x['pide']), ('Ubicación actual', 'Uneko kokapena', 'gps'),
                         '#400: con «Ubicación actual» en castellano la guarda de #361 anulaba tu origen al cambiar de idioma')
        self.assertEqual(x['escrito'], {'campo': 'Amar', 'pide': None}, 'lo escrito sin elegir no se borra ni se convierte en origen')

    def test_los_resultados_del_viaje_se_repintan_en_el_idioma_nuevo(self):
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        self.assertIn("globalThis.addEventListener?.('garaiz:idioma'", js, '#400: «Salir ahora», la nota y las opciones, en la lengua nueva')
        oyente = js[js.index("globalThis.addEventListener?.('garaiz:idioma'"):]
        for pieza in ('titulo()', 'pintarCuando()', 'nota(v.nota, v.cuenta)', 'pintarFilas()', 'pintarDetalle(v.abierta)', 'marcarPasadas()'):
            self.assertIn(pieza, oyente, pieza)
        self.assertNotIn('buscar(', oyente.split('});')[0], 'sin volver a pedir el plan')
        self.assertNotRegex(js, r"nota\(t\(", 'cada nota se da como función, para poder reescribirla')
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_idioma_viaje(', humo, 'el humo cambia de idioma con resultados a la vista')

    def test_la_barra_de_la_chincheta_explica_al_lector_que_se_mueve_el_mapa(self):
        # #390: la chincheta se queda en el centro y se mueve el mapa; quien no ve la pantalla lo oye al llegar a la barra
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        barra = re.search(r'<div class="chincheta-barra"[^>]*>(.*?)</div>', html, re.S)
        self.assertIn('aria-describedby="chincheta-ayuda"', barra.group(0))
        self.assertIn('<p class="sr" id="chincheta-ayuda">Mueve el mapa para elegir el punto</p>', barra.group(1))
        # Lo de la chincheta que se arrastraba se fue con #390: ni sus textos ni su estilo
        i18n = texto_i18n()
        for muerta in ('Toca el mapa donde estás', 'Haz clic en el mapa donde estás', 'Chincheta: muévela con las flechas', 'Estoy aquí'):
            self.assertNotIn(f"'{muerta}'", i18n, muerta)
        self.assertNotIn('.chincheta-marca', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'))

    def test_la_guarda_no_deja_salir_un_origen_distinto_del_campo_por_ningun_camino(self):
        # #386 (plan del estratega): sin «Usar mi ubicación» cambian los caminos que sueltan lo escrito; la guarda de #361 no se toca. Tras cada
        # pareja de gestos (14 caminos, con y sin posición precisa y con el lugar o tu posición mandando), lo que se pediría lleva el nombre del campo
        g = self.s['guardaTodos']
        self.assertEqual((g['n'], g['violaciones']), (0, []))
        self.assertEqual(g['caminos'], 14)
        self.assertGreater(g['salen'], 100, 'la prueba no es vacía: muchos caminos acaban en un origen que sale')
        self.assertGreater(g['anulados'], 100, 'y muchos en un origen anulado (lo escrito sin elegir, el estado cambiado sin aviso)')

    def test_el_boton_de_ubicacion_suelta_lo_escrito_solo_con_tu_posicion_mandando(self):
        self.assertEqual(self.s['botonConGps'], {'antes': True, 'despues': False, 'campo': 'Ubicación actual', 'pide': 'gps'})

    def test_las_filas_fijas_de_origen_solo_con_su_foco(self):
        f = self.s['fijas']
        self.assertEqual(f['diceUbicacion'], {'fijas': True, 'yo': False, 'mapa': True, 'recientes': False}, 'el campo ya dice «Ubicación actual»: esa fila sobra')
        self.assertEqual(f['conEscrito'], {'fijas': True, 'yo': True, 'mapa': True, 'recientes': False}, 'con otra cosa escrita, «Ubicación actual» vuelve a tu posición')
        self.assertEqual(f['trasFila'], {'campo': 'Ubicación actual', 'foco': 'adv-hasta', 'pide': 'gps', 'fijas': False, 'yo': False, 'mapa': True, 'recientes': True},
                         'la fila suelta lo escrito y el paso siguiente es Destino')
        self.assertEqual(f['enDestino'], {'fijas': False, 'yo': False, 'mapa': True, 'recientes': True}, 'una sola lista: la del campo activo')
        self.assertTrue(f['mapaDestino'], '#410: con el foco en Destino, su fila «Elegir en el mapa»')

    def test_el_historial_en_reposo_son_tres_filas_con_recientes_y_paradas_guardadas(self):
        h = self.s['historial']
        self.assertEqual((h['abierto'], h['visible'], h['borrar']), (False, True, False), 'en reposo, sin «Borrar recientes»')
        self.assertEqual(h['filas'], ['Anoeta', '★', 'Boulevard', '★', 'Gros'], 'el reciente primero; luego las paradas guardadas sin repetir nombre; tres como mucho')
        self.assertEqual(h['escribiendo'], {'filas': 7, 'borrar': True}, 'escribiendo en Destino, más filas y «Borrar recientes»')
        self.assertEqual(h['tocado'], {'viajes': ['Boulevard'], 'abierto': True, 'destino': 'Boulevard'}, 'tocar una abre el viaje a ese sitio')
        self.assertEqual(self.s['historialPuro'], [['A', False, 'v1'], ['B', True, '43.31235,-1.98000']], 'las paradas van a coordenadas de 5 decimales')

    def test_seleccionar_en_el_mapa_arriba_solo_sin_ubicacion_precisa_ni_lugar(self):
        self.assertEqual(self.s['pildoraPura'], [True, True, False, False, False, False, False, False])
        self.assertEqual(self.s['pildora'], {'sinOrigen': True, 'abreChincheta': True, 'focoAlCancelar': 'od-mapa', 'conGps': False})

    def test_con_viaje_la_caja_se_pliega_y_atras_escape_y_la_flecha_la_vuelven_a_plegar_sin_pedir(self):
        e = self.s['editar']
        self.assertEqual({k: e['plegado'][k] for k in ('editando', 'clase', 'abierto', 'viaje', 'editar')},
                         {'editando': False, 'clase': False, 'abierto': True, 'viaje': True, 'editar': False}, 'con opciones, la caja plegada')
        b, n = e['base'], e['plegado']['pedidas']
        self.assertEqual((e['tocar']['editando'], e['tocar']['clase'], e['tocar']['editar'], e['tocar']['entradas']), (True, True, True, b + 1),
                         'tocar un campo la abre con su propia entrada de Atrás')
        # Atrás gasta la entrada; Escape y «‹» la dejan «libre» (capa.js) y la siguiente edición la reutiliza: editar no apila historial
        for gesto, entradas in (('atras', b), ('escape', b + 1), ('flecha', b + 1), ('ciclos', b + 1)):
            self.assertEqual((e[gesto]['editando'], e[gesto]['clase'], e[gesto]['abierto'], e[gesto]['viaje'], e[gesto]['entradas'], e[gesto]['pedidas']),
                             (False, False, True, True, entradas, n), f'{gesto}: vuelve a las opciones sin cerrarlas, sin pedir otra vez ni apilar historial')
        self.assertEqual((e['escrito']['editando'], e['escrito']['repide']), (False, ['otra vez']),
                         'con lo escrito en Origen sin elegir, Atrás pliega y vuelve a pedir (la guarda dirá que falta elegirlo)')
        self.assertEqual((e['cerrar']['abierto'], e['cerrar']['editando'], e['cerrar']['entradas']), (False, False, b),
                         'sin editar, «‹» cierra el panel y su entrada')

    def test_con_ubicacion_vaciar_origen_y_cerrar_devuelve_ubicacion_actual(self):
        v = self.s['vaciar']
        for caso in ('vacio', 'espacios'):
            self.assertEqual(v[caso], {'campo': 'Ubicación actual', 'vale': True, 'abierto': False}, f'{caso}: al cerrar vuelve tu origen')
        self.assertEqual(v['escrito'], {'campo': 'Amara', 'vale': False, 'abierto': False}, 'lo escrito sin elegir no se borra (#361)')

    def test_atras_cierra_el_panel_como_el_boton_y_no_apila_entradas(self):
        a = self.s['atras']
        self.assertEqual(a['conPanel'], {'abierto': True, 'entradas': 0, 'marca': True}, 'la marca de la capa va en la entrada (reutilizada si ya era de la capa)')
        self.assertEqual((a['abierto'], a['clase'], a['cerrarVisible'], a['foco']), (False, False, False, 'adv-hasta'), 'Atrás hace lo mismo que «‹»')
        self.assertEqual(a['reabrir'], {'libre': 'libre', 'entradas': 0, 'abierto': True}, 'cerrar con «‹» deja la entrada libre y reabrir la reutiliza')

    def test_al_cerrar_el_seguimiento_la_hoja_vuelve_a_su_altura(self):
        # Revisor de #356 (nota 3): volvía al reposo aunque estuviera entera. En pantalla, comprobar_cerca_reposo
        seg = (FRONTAL / 'seguir.js').read_text(encoding='utf-8')
        self.assertIn("pos: document.querySelector('#hoja-buses')?.dataset.pos", seg)
        self.assertIn('globalThis.ponerHoja(antes.pos)', seg)


def leer_png(ruta):
    """(ancho, alto, filas de píxeles RGB) de un PNG de 8 bits RGB o RGBA sin entrelazar, sin dependencias."""
    import struct
    import zlib
    datos = Path(ruta).read_bytes()
    assert datos[:8] == b'\x89PNG\r\n\x1a\n', ruta
    pos, idat, cab = 8, b'', None
    while pos < len(datos):
        largo, tipo = struct.unpack('>I4s', datos[pos:pos + 8])
        cuerpo = datos[pos + 8:pos + 8 + largo]
        if tipo == b'IHDR':
            cab = struct.unpack('>IIBBBBB', cuerpo)
        elif tipo == b'IDAT':
            idat += cuerpo
        pos += 12 + largo
    ancho, alto, bits, color, _, _, entrelazado = cab
    assert bits == 8 and color in (2, 6) and not entrelazado, (ruta, cab)
    bpp = 3 if color == 2 else 4
    crudo, paso, filas, previa = zlib.decompress(idat), ancho * bpp, [], bytearray(ancho * bpp)
    for y in range(alto):
        filtro, linea = crudo[y * (paso + 1)], bytearray(crudo[y * (paso + 1) + 1:(y + 1) * (paso + 1)])
        for i in range(paso):
            a = linea[i - bpp] if i >= bpp else 0
            b, c = previa[i], previa[i - bpp] if i >= bpp else 0
            if filtro == 1:
                linea[i] = (linea[i] + a) & 255
            elif filtro == 2:
                linea[i] = (linea[i] + b) & 255
            elif filtro == 3:
                linea[i] = (linea[i] + (a + b) // 2) & 255
            elif filtro == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                linea[i] = (linea[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        filas.append([tuple(linea[x * bpp:x * bpp + 3]) for x in range(ancho)])
        previa = linea
    return ancho, alto, filas


class TestMarcaGaraiz(unittest.TestCase):
    """#268 y lo visible de #265 (orden #272): nombre, lema, logo e iconos de Garaiz en todos los sitios que se ven."""
    VERDE, BLANCO = (0x00, 0x3F, 0x40), (0xFF, 0xFF, 0xFF)

    def setUp(self):
        self.html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.manifiesto = json.loads((FRONTAL / 'manifest.webmanifest').read_text(encoding='utf-8'))
        # Sin marca.js (antes del cambio), cada prueba falla por lo suyo y no por no poder leerlo
        js = (FRONTAL / 'marca.js').read_text(encoding='utf-8') if (FRONTAL / 'marca.js').is_file() else ''
        self.marca = dict(re.findall(r"^\s+(\w+): '([^']*)',$", js, re.M))

    def meta(self, atributo, nombre):
        m = re.search(rf'<meta {atributo}="{re.escape(nombre)}" content="([^"]*)">', self.html)
        self.assertIsNotNone(m, nombre)
        return m.group(1)

    def test_no_queda_el_nombre_antiguo_en_nada_de_lo_que_se_sirve(self):
        for f in sorted(FRONTAL.rglob('*')):
            if f.is_file() and 'humo' not in f.parts and f.suffix in ('.html', '.js', '.css', '.webmanifest', '.svg', '.json', '.md'):
                self.assertFalse('mugituz' in f.read_text(encoding='utf-8').lower(), f'{f.relative_to(FRONTAL)} aún dice «Mugituz»')

    def test_nombre_y_lema_salen_de_marca_js_y_dicen_lo_mismo_en_la_pagina_y_el_manifiesto(self):
        nombre, lema = self.marca.get('nombre'), self.marca.get('lema')
        self.assertEqual((nombre, self.marca.get('territorio')), ('Garaiz', 'Gipuzkoa'), 'nombre y territorio, en marca.js')
        self.assertEqual(lema, 'Bus, tren y bici de Gipuzkoa, en tiempo real', 'lema A del director (14/12)')
        self.assertIn(f'<title>{nombre} · {lema}</title>', self.html)
        self.assertEqual((self.manifiesto['name'], self.manifiesto['short_name'], self.manifiesto['description']), (nombre, nombre, lema))
        for atributo, clave, valor in (('name', 'description', lema), ('name', 'application-name', nombre),
                                       ('name', 'apple-mobile-web-app-title', nombre), ('property', 'og:title', nombre),
                                       ('property', 'og:site_name', nombre), ('property', 'og:description', lema)):
            self.assertEqual(self.meta(atributo, clave), valor, clave)
        i18n = texto_i18n()
        self.assertEqual(i18n.count(f"'{lema}': "), 2, 'el lema, traducido al euskera y al inglés')

    def test_logos_e_iconos_existen_con_su_tamano(self):
        for clave in ('logo', 'logoOscuro', 'simbolo', 'icono', 'compartir'):
            self.assertTrue((FRONTAL / self.marca.get(clave, '-')).is_file(), f'{clave} en marca.js y en marca/')
        cabecera = self.html.split('<header class="cabecera">')[1].split('</header>')[0]
        info = self.html.split('id="vista-info"')[1].split('</section>')[0]
        self.assertIn(f'src="{self.marca.get("logoCabecera", "-")}" alt=""', cabecera)
        self.assertIn(f'src="{self.marca["simbolo"]}" alt=""', cabecera)
        self.assertIn(f'src="{self.marca["logo"]}" alt="Garaiz – Gipuzkoa"', info)
        tamanos = {f'marca/icono-{n}.png': n for n in (16, 32, 192, 512)} | {'marca/apple-touch-icon.png': 180, 'marca/icono-maskable-512.png': 512}
        for icono in self.manifiesto['icons']:
            self.assertEqual(icono['sizes'], f"{tamanos[icono['src']]}x{tamanos[icono['src']]}", icono['src'])
        self.assertEqual({i['purpose'] for i in self.manifiesto['icons']}, {'any', 'maskable'})
        enlazados = re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+\.png)"', self.html) + [i['src'] for i in self.manifiesto['icons']]
        self.assertEqual(sorted(enlazados), sorted(tamanos), 'cada icono generado se usa en la página o en el manifiesto')
        for ruta, lado in tamanos.items():
            ancho, alto, filas = leer_png(FRONTAL / ruta)
            self.assertEqual((ancho, alto), (lado, lado), ruta)
            self.assertEqual(filas[0][0], self.VERDE, f'{ruta}: icono opaco sobre el verde del logo')
        # Criterio 6: los colores del logo no obligan a cambiar los de la app (barra del navegador y botones, con su verde)
        verde = self.manifiesto['theme_color']
        self.assertIn(f'--primario: {verde};', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), 'el mismo verde')
        self.assertIn(f'<meta name="theme-color" content="{verde}">', self.html)

    def test_la_imagen_al_compartir_es_el_logo_para_fondo_oscuro_sobre_el_verde(self):
        imagen = self.meta('property', 'og:image')
        self.assertRegex(imagen, r'^https://[^/]+/' + re.escape(self.marca.get('compartir', '-')) + '$', 'dirección absoluta (WhatsApp, Telegram)')
        self.assertEqual((self.meta('property', 'og:image:width'), self.meta('property', 'og:image:height')), ('1200', '630'))
        self.assertEqual(self.meta('name', 'twitter:card'), 'summary_large_image')
        ancho, alto, filas = leer_png(FRONTAL / self.marca['compartir'])
        self.assertEqual((ancho, alto), (1200, 630))
        self.assertEqual(filas[0][0], self.VERDE)
        blancos = sum(1 for f in filas[::5] for p in f[::5] if p == self.BLANCO)
        self.assertGreater(blancos, 500, 'el rótulo va en blanco: la versión para fondo oscuro')

    def test_cada_fondo_lleva_su_version_del_logo(self):
        # La cabecera y la Información son blancas siempre (la app no tiene modo oscuro): versión clara. Si un día la app
        # cambia de fondo con el modo oscuro del sistema, el logo tiene que cambiar con él a la versión -oscuro.
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        self.assertIn('-oscuro', self.marca.get('logoOscuro', ''))
        self.assertNotIn('-oscuro', self.marca['logo'])
        if 'prefers-color-scheme: dark' in css or 'prefers-color-scheme:dark' in css:
            self.assertIn(self.marca['logoOscuro'], self.html + css, 'modo oscuro sin el logo para fondo oscuro')
        claro = (FRONTAL / self.marca['logo']).read_text(encoding='utf-8')
        oscuro = (FRONTAL / self.marca['logoOscuro']).read_text(encoding='utf-8')
        self.assertEqual(claro.replace('#003F40', '#FFFFFF'), oscuro, 'la oscura es la clara con el verde en blanco')

    def test_retoque_a_aguja_y_punto_son_una_sola_forma_y_lo_demas_queda_igual(self):
        trazos = lambda s: re.findall(r"<path fill='(#[0-9A-F]{6})'[^>]*d='([^']*)'/>", s)
        for nombre in ('simbolo.svg', 'app.svg', 'garaiz-gipuzkoa.svg', 'garaiz-gipuzkoa-oscuro.svg'):
            for carpeta in ('marca/originales', 'marca'):
                self.assertTrue((FRONTAL / carpeta / nombre).is_file(), f'{carpeta}/{nombre}')
            original = trazos((FRONTAL / 'marca' / 'originales' / nombre).read_text(encoding='utf-8'))
            retocado = trazos((FRONTAL / 'marca' / nombre).read_text(encoding='utf-8'))
            azules = [d for c, d in retocado if c == '#009DFF']
            self.assertEqual(len(azules), 1, f'{nombre}: la aguja y el punto, un solo trazado')
            self.assertEqual(azules[0].count('M'), 1, f'{nombre}: y un solo contorno (sin el círculo encima, que dejaba la línea fina)')
            self.assertEqual([x for x in retocado if x[0] != '#009DFF'], [x for x in original if x[0] != '#009DFF'],
                             f'{nombre}: nada más cambia (ni forma ni color)')

    def test_el_titulo_y_el_lema_de_informacion_en_el_idioma_elegido(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        guion = ("const m = await import(process.argv[2] + '/marca.js');\n"
                 "const lema = { textContent: '' }, doc = { title: '', querySelector: (s) => (s === '#info-lema' ? lema : null) };\n"
                 "m.aplicarMarca(doc, (s) => ({ 'Bus, tren y bici de Gipuzkoa, en tiempo real': 'EU' })[s] || s);\n"
                 "console.log(JSON.stringify([doc.title, lema.textContent]));\n")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'marca.mjs').write_text(guion, encoding='utf-8')
            r = subprocess.run([node, str(Path(d) / 'marca.mjs'), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(json.loads(r.stdout), ['Garaiz · EU', 'EU'])
        self.assertIn('aplicarMarca(document, t)', (FRONTAL / 'informacion.js').read_text(encoding='utf-8'))

    def trazos(self, ruta):
        return re.findall(r"<path [^>]*/>", (FRONTAL / ruta).read_text(encoding='utf-8'))

    def test_la_cabecera_lleva_el_simbolo_y_garaiz_del_dibujo_sin_el_rotulo_gipuzkoa(self):
        # Director (14/12): escalar el logo entero dejaba «gipuzkoa» en 5 px de letra. En la cabecera, un SVG derivado sin
        # los trazados del rótulo «gipuzkoa»; los que quedan, idénticos al logo
        self.assertTrue((FRONTAL / self.marca.get('logoCabecera', '-')).is_file(), 'logoCabecera en marca.js y en marca/')
        cabecera = self.html.split('<header class="cabecera">')[1].split('</header>')[0]
        self.assertIn(f'class="marca-logo" src="{self.marca["logoCabecera"]}"', cabecera)
        logo, derivado = self.trazos(self.marca['logo']), self.trazos(self.marca['logoCabecera'])
        rotulo = [t for t in logo if "translate(125 76)" in t]
        self.assertEqual(len(rotulo), 1, 'el rótulo «gipuzkoa» del dibujo, un trazado')
        self.assertEqual(derivado, [t for t in logo if t not in rotulo], 'el símbolo y «garaiz», idénticos y sin «gipuzkoa»')

    def test_el_territorio_es_texto_de_marca_js_legible_y_el_logo_se_anuncia_una_vez(self):
        cabecera = self.html.split('<header class="cabecera">')[1].split('</header>')[0]
        nombre = f"{self.marca.get('nombre')} – {self.marca.get('territorio')}"   # sin marca.js, falla por aserción
        self.assertEqual(re.findall(r'aria-label="([^"]*)"', cabecera.split('</div>')[0]), [nombre], 'un solo nombre accesible')
        self.assertIn(f'<div class="marca" role="img" aria-label="{nombre}"', cabecera)
        self.assertEqual(re.findall(r'<img [^>]*alt="([^"]*)"', cabecera.split('</div>')[0]), ['', ''], 'las imágenes, sin leerse otra vez')
        self.assertIn('<span class="marca-territorio" aria-hidden="true"></span>', cabecera, 'el territorio no va escrito en index.html')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        letras = [float(x) for r in re.findall(r'\.marca-territorio\s*\{([^}]*)\}', css) for x in re.findall(r'font-size:\s*([\d.]+)px', r)]
        self.assertTrue(letras and min(letras) >= 11, f'«gipuzkoa» en texto de 11 px o más ({letras})')
        # «garaiz» (261 unidades del dibujo) mide al menos lo que medía «gipuzkoa» en el logo anterior: 312 de 96 px de alto,
        # a 34 px en el móvil desde 360 px (110,5 px) y a 40 px desde 900 px (130 px)
        movil = re.search(r'(?<![{ ])\.cabecera \.marca\s*\{\s*--u:\s*([\d.]+)px', css)
        ancha = re.search(r'@media \(min-width: 900px\)\s*\{\s*\.cabecera \.marca\s*\{\s*--u:\s*([\d.]+)px', css)
        self.assertTrue(movil and ancha, 'la unidad del dibujo, en el móvil y desde 900 px')
        self.assertGreaterEqual(261 * float(movil.group(1)), 312 * 34 / 96)
        self.assertGreaterEqual(261 * float(ancha.group(1)), 312 * 40 / 96)
        self.assertNotRegex(css, r'@media \(max-width: 3[6-9]\dpx\)\s*\{\s*\.cabecera \.marca\s*\{\s*--u', 'desde 360 px, sin encoger')
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        guion = ("const m = await import(process.argv[2] + '/marca.js');\n"
                 "const t = { textContent: '' }, logo = { a: {}, setAttribute(k, v) { this.a[k] = v; } };\n"
                 "const doc = { title: '', querySelector: (s) => ({ '.marca-territorio': t, '.cabecera .marca': logo })[s] || null };\n"
                 "m.aplicarMarca(doc, (s) => s);\n"
                 "console.log(JSON.stringify([t.textContent, logo.a['aria-label']]));\n")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'marca.mjs').write_text(guion, encoding='utf-8')
            r = subprocess.run([node, str(Path(d) / 'marca.mjs'), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(json.loads(r.stdout), [self.marca.get('territorio'), nombre])

    def test_el_icono_adaptable_deja_holgura_dentro_de_la_zona_segura(self):
        # Director (14/12): la «g» tocaba el círculo seguro (radio 40 % del lado) abajo a la izquierda. Se mide el PNG: el
        # píxel del dibujo más lejano del centro, como mucho al 92 % de ese radio
        lado, _, filas = leer_png(FRONTAL / 'marca' / 'icono-maskable-512.png')
        radio = max(math.hypot(x + .5 - lado / 2, y + .5 - lado / 2) for y, f in enumerate(filas) for x, p in enumerate(f)
                    if max(abs(a - b) for a, b in zip(p, self.VERDE)) > 24)
        self.assertLessEqual(radio / (0.4 * lado), 0.92, f'el dibujo llega al {radio / (0.4 * lado):.1%} del radio seguro')

    def test_el_favicon_de_16_px_es_la_g_con_un_punto_de_3_px_o_mas_sin_aguja(self):
        self.assertTrue((FRONTAL / self.marca.get('icono16', '-')).is_file(), 'icono16 en marca.js y en marca/')
        app, a16 = self.trazos(self.marca['icono']), self.trazos(self.marca['icono16'])
        self.assertEqual([t for t in a16 if '#009DFF' not in t], [t for t in app if '#009DFF' not in t], 'la «g», la misma')
        azul = [t for t in a16 if '#009DFF' in t]
        self.assertEqual(len(azul), 1)
        self.assertRegex(azul[0], r"d='M(\S+) 47A(\S+) \2 0 1 1 (\S+) 47A\2 \2 0 1 1 \1 47Z'", 'solo un punto (círculo), sin aguja')
        radio = float(re.search(r"A(\S+) ", azul[0]).group(1)) * 16 / 120
        # En el PNG, el azul se queda en el punto (centro 8; 6,27 px): la aguja lo llevaba arriba a la derecha
        azules = self.azules_16()
        self.assertTrue(azules)
        self.assertLessEqual(max(math.hypot(x + .5 - 8, y + .5 - 47 * 16 / 120) for x, y in azules), radio + 1, azules)
        # Director (14/12, #275): con el punto del dibujo (radio 7,5 de 120) eran 2×2 píxeles; solo a 16 px se agranda a 3 px o más
        self.assertGreaterEqual(radio * 2, 3, f'diámetro del punto a 16 px: {radio * 2:.2f} px')
        ancho = max(x for x, _ in azules) - min(x for x, _ in azules) + 1
        alto = max(y for _, y in azules) - min(y for _, y in azules) + 1
        self.assertGreaterEqual(min(ancho, alto), 3, f'el punto azul del PNG mide {ancho}×{alto} px')
        self.assertLessEqual(max(ancho, alto), 5, 'y no más: sigue habiendo verde entre el punto y la «g»')
        # Sin favicon SVG: el navegador lo usaría a todos los tamaños (con la aguja también a 16 px)
        self.assertNotRegex(self.html, r'<link rel="icon"[^>]*svg')

    def azules_16(self):
        _, _, filas = leer_png(FRONTAL / 'marca' / 'icono-16.png')
        return [(x, y) for y, f in enumerate(filas) for x, p in enumerate(f) if p[2] - p[0] > 90 and p[2] > p[1] + 20]


class TestLemaDeInformacion(unittest.TestCase):
    def test_el_lema_deja_hueco_antes_de_la_fila_de_idiomas(self):
        # Probador del PR #273: el lema quedaba pegado (3–4 px) a «Euskara / Castellano / English». `.vista-info p` pone
        # margin 0, así que la regla del lema necesita al menos esa especificidad (clase + clase) y 12 px abajo
        html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'<p class="info-lema" id="info-lema">[^<]*</p>\s*<div class="idioma-fila"', 'el lema, justo encima de los idiomas')
        css = re.sub(r'/\*.*?\*/', '', (FRONTAL / 'estilo.css').read_text(encoding='utf-8'), flags=re.S)
        abajo = []
        for cuerpo in re.findall(r'(?:^|\})\s*\.vista-info \.info-lema\s*\{([^}]*)\}', css):
            m = re.search(r'margin:\s*\S+\s+\S+\s+(\d+)px', cuerpo) or re.search(r'margin-bottom:\s*(\d+)px', cuerpo)
            if m:
                abajo.append(int(m.group(1)))
        self.assertTrue(abajo and abajo[-1] >= 12, f'margen bajo el lema: {abajo}')


class TestDireccionOficial(unittest.TestCase):
    """#275: la app dice de sí misma que está en https://gipuzkoa.garaiz.eus; la dirección anterior sigue sirviéndola igual."""

    def setUp(self):
        self.html = (FRONTAL / 'index.html').read_text(encoding='utf-8')
        js = (FRONTAL / 'marca.js').read_text(encoding='utf-8') if (FRONTAL / 'marca.js').is_file() else ''
        self.marca = dict(re.findall(r"^\s+(\w+): '([^']*)',$", js, re.M))

    def test_el_frontal_solo_da_la_direccion_oficial(self):
        self.assertIn('https://gipuzkoa.garaiz.eus/', self.html, 'la dirección oficial, en lo que se lee antes del JS')
        for f in sorted(FRONTAL.rglob('*')):
            if f.is_file() and f.suffix in ('.html', '.js', '.css', '.webmanifest', '.svg', '.json', '.md', '.py'):
                self.assertNotIn('andersein', f.read_text(encoding='utf-8'), f'{f.relative_to(FRONTAL)} aún da la dirección anterior')

    def test_og_y_canonical_salen_de_la_direccion_del_territorio_en_marca_js(self):
        direccion = self.marca.get(self.marca.get('territorio', '-'))
        self.assertEqual(direccion, 'https://gipuzkoa.garaiz.eus/', 'DIRECCIONES de marca.js, por territorio')
        self.assertIn(f'<link rel="canonical" href="{direccion}">', self.html)
        self.assertIn(f'<meta property="og:url" content="{direccion}">', self.html)
        self.assertIn(f'<meta property="og:image" content="{direccion}{self.marca["compartir"]}">', self.html)
        # El manifiesto, con rutas relativas: se instala igual en la dirección oficial y en la anterior
        manifiesto = (FRONTAL / 'manifest.webmanifest').read_text(encoding='utf-8')
        self.assertNotIn('://', manifiesto)

    def test_el_enlace_de_tus_lineas_lleva_la_direccion_oficial(self):
        self.assertIn('enlaceDeFavoritas(baseCompartir(location), vl.favoritas)', (FRONTAL / 'favoritas.js').read_text(encoding='utf-8'))
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
        guion = ("const m = await import(process.argv[2] + '/marca.js');\n"
                 "const l = (protocol, origin, pathname) => ({ protocol, origin, pathname });\n"
                 "console.log(JSON.stringify([m.baseCompartir(l('https:', 'https://transporte.andersein.com', '/')),\n"
                 "  m.baseCompartir(l('https:', 'https://localhost', '/')), m.baseCompartir(l('capacitor:', 'capacitor://localhost', '/')),\n"
                 "  m.baseCompartir(l('http:', 'http://127.0.0.1:8080', '/index.html'))]));\n")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'base.mjs').write_text(guion, encoding='utf-8')
            r = subprocess.run([node, str(Path(d) / 'base.mjs'), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        oficial = 'https://gipuzkoa.garaiz.eus/'
        self.assertEqual(json.loads(r.stdout), [oficial, oficial, oficial, 'http://127.0.0.1:8080/index.html'])


# #413: con un viaje calculado, salir de Cerca lo aparta y volver lo retoma tal cual. El encuadre (encuadreviaje.js), en Node: apartado no
# mueve el mapa de otra pestaña (una respuesta tardía tampoco) y al volver se encuadra otra vez. El recorrido entero lo hace el humo
HARNES_ENCUADRE_413 = r"""
const dir = process.argv[2];
const CERO = { top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 };
const nodo = () => ({ classList: { contains: () => false, add() {} }, getBoundingClientRect: () => CERO, addEventListener() {} });
globalThis.document = { querySelector: () => nodo(), querySelectorAll: () => [] };
Object.assign(globalThis, { innerWidth: 360, innerHeight: 640, window: globalThis, ResizeObserver: class { observe() {} } });
const hechas = [];
const mapa = { getZoom: () => 14, getMinZoom: () => 10, project: (ll) => ({ x: ll.lng * 1e4, y: -ll.lat * 1e4 }),
  getSize: () => ({ subtract: (m) => ({ x: 360 - m.x, y: 640 - m.y }) }), getScaleZoom: (e, z) => z + Math.log2(e), invalidateSize() {},
  fitBounds: () => hechas.push('encuadra'), setView: () => hechas.push('vuelve'), setZoom() {}, setMaxBounds: (b) => hechas.push(b ? 'con límites' : 'sin límites'),
  options: { maxBounds: 'gipuzkoa' }, on() {} };
const limites = { getNorthWest: () => ({ lat: 43.33, lng: -2.0 }), getSouthEast: () => ({ lat: 43.3, lng: -1.95 }) };
const estado = { minZoomFondo: 10 };
let apartado = false;
const { crearEncuadreViaje } = await import(dir + '/encuadreviaje.js');
const e = crearEncuadreViaje({ mapa, L: { point: (x, y) => ({ x, y }) }, estado, limites: () => limites, apartado: () => apartado,
  contenedor: { getBoundingClientRect: () => ({ top: 0, left: 0, right: 360, bottom: 640, width: 360, height: 640 }) } });
const r = {};
e.encuadrarTrasHoja();
r.enCerca = { hechas: hechas.splice(0), enMapa: estado.viajeEnMapa };
apartado = true;
e.soltarMapa({ centro: [43.31, -1.98], zoom: 15 });
r.alSalir = { hechas: hechas.splice(0), enMapa: estado.viajeEnMapa };
e.encuadrarTrasHoja(); e.encuadrar();
r.tardia = { hechas: hechas.splice(0), enMapa: estado.viajeEnMapa };
apartado = false;
e.encuadrarTrasHoja();
r.alVolver = { hechas: hechas.splice(0), enMapa: estado.viajeEnMapa };
console.log(JSON.stringify(r));
"""


class TestViajeAlVolver413(unittest.TestCase):
    """#413: ir a Info, Líneas o el Mapa y volver a Cerca conserva el viaje calculado (antes se cerraba)."""

    _salida = None

    @property
    def s(self):
        if TestViajeAlVolver413._salida is None:
            node = shutil.which('node')
            self.assertIsNotNone(node, 'hace falta Node (la CI de GitHub lo trae)')
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / 'encuadre.mjs').write_text(HARNES_ENCUADRE_413, encoding='utf-8')
                r = subprocess.run([node, str(Path(d) / 'encuadre.mjs'), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(r.returncode, 0, f'el encuadre del viaje, en su módulo (encuadreviaje.js): {r.stderr[-1500:]}')
            TestViajeAlVolver413._salida = json.loads(r.stdout.strip().splitlines()[-1])
        return TestViajeAlVolver413._salida

    def test_apartado_el_viaje_no_mueve_el_mapa_y_al_volver_se_encuadra(self):
        s = self.s
        self.assertEqual(s['enCerca'], {'hechas': ['sin límites', 'encuadra'], 'enMapa': True}, 'en Cerca, el viaje se encuadra')
        self.assertEqual(s['alSalir'], {'hechas': ['vuelve', 'con límites'], 'enMapa': False},
                         'al salir de Cerca, el mapa vuelve a donde estaba y con los límites de Gipuzkoa')
        self.assertEqual(s['tardia'], {'hechas': [], 'enMapa': False}, 'apartado, una respuesta tardía no mueve el mapa de otra pestaña')
        self.assertEqual(s['alVolver'], {'hechas': ['sin límites', 'encuadra'], 'enMapa': True}, 'al volver, el viaje se encuadra otra vez')

    def test_salir_de_cerca_aparta_el_viaje_en_vez_de_cerrarlo(self):
        js = (FRONTAL / 'planifica.js').read_text(encoding='utf-8')
        observador = re.search(r"new MutationObserver\(\(\) => \{(.*?)\}\)\.observe\(document\.body, \{ attributes: true, attributeFilter: \['data-vista'\] \}\)", js, re.S)
        self.assertIsNotNone(observador, 'planifica.js vigila el cambio de vista')
        self.assertNotIn('salir(', observador.group(1), 'cambiar de vista no cierra el viaje (se perdía el destino y las opciones)')
        self.assertIn('aparcar()', observador.group(1), 'fuera de Cerca, el viaje se aparta')
        self.assertIn('retomar()', observador.group(1), 'y al volver se retoma')
        limpiar = re.search(r'window\.limpiarPlan = (.*?);\n', js).group(1)
        self.assertNotIn('salir(', limpiar, 'la pestaña de la hoja tampoco lo cierra (hoja.js la cambia al entrar en Cerca y en el mapa)')
        retomar = re.search(r'function retomar\(\) \{(.*?)\n  \}', js, re.S).group(1)
        self.assertNotIn('buscar(', retomar, 'al volver no se pide el plan otra vez')
        self.assertIn('marcarPasadas()', retomar, 'lo que ya no da tiempo se marca, como al volver a la app')
        self.assertIn("window.limpiarPlan?.(tab)", (FRONTAL / 'hoja.js').read_text(encoding='utf-8'))
        humo = (FRONTAL / 'humo' / 'humo.py').read_text(encoding='utf-8')
        self.assertIn('comprobar_viaje_al_volver(', humo, 'el humo calcula, va a Info, cambia el idioma y vuelve')


HARNES_RECORRIDOS_528 = r"""
globalThis.document = { addEventListener() {}, body: { classList: { add() {}, remove() {} } } };
globalThis.requestAnimationFrame = () => 0;
const respuestas = [];
globalThis.fetch = () => new Promise((ok) => respuestas.push(() => ok({ ok: true, json: async () => ({ puntos: [[43, -2], [43.1, -2]], acum: [0, 100] }) })));
const m = await import(process.argv[2] + '/movimiento.js');
const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));
let repintados = 0;
const mov = m.crearMovimiento({ estado: { datos: { vehiculos: [] }, marcadores: new Map() }, alCargarRecorrido: () => { repintados++; }, alVolver() {} });
for (let i = 0; i < 90; i++) mov.recorridoDe('S' + i);           // al abrir: un recorrido por bus visible
respuestas.forEach((r) => r());                                   // llegan todos seguidos
await espera(400);
const alAbrir = repintados;
const cargados = Array.from({ length: 90 }, (_, i) => mov.recorridoDe('S' + i)).filter(Boolean).length;
mov.recorridoDe('T');                                             // más tarde, otro bus con un viaje nuevo
respuestas[90]();
await espera(400);
console.log(JSON.stringify({ alAbrir, cargados, solo: repintados - alAbrir, pedidos: respuestas.length }));
"""


class TestRecorridosJuntos528(unittest.TestCase):
    """#528: al abrir llegan casi cien recorridos seguidos; cada uno repintaba todos los buses y el hilo de la página
    quedaba 4–5 s ocupado (los buses, a 5–8 s del directo en la Raspberry). Los que llegan juntos, un solo repintado."""

    def test_los_recorridos_que_llegan_juntos_se_dibujan_con_un_solo_repintado(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar movimiento.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'recorridos.mjs').write_text(HARNES_RECORRIDOS_528, encoding='utf-8')
            r = subprocess.run([node, str(Path(d) / 'recorridos.mjs'), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(s['pedidos'], 91, 'cada recorrido se pide una sola vez')
        self.assertEqual(s['cargados'], 90, 'todos quedan guardados para dibujar el bus por su calle')
        self.assertEqual(s['alAbrir'], 1, f'90 recorridos seguidos, {s["alAbrir"]} repintados de todos los buses')
        self.assertEqual(s['solo'], 1, 'uno que llega solo, más tarde, también se dibuja')


HARNES_AGE_531 = r"""
globalThis.t = (x) => x;
const { crearDatos } = await import(process.argv[2] + '/datos.js');
const estado = { datos: null, recibido: 0 };
let age;
globalThis.fetch = async () => ({ ok: true, headers: { get: (k) => (k.toLowerCase() === 'age' ? age : null) },
  json: async () => ({ reloj_utc: '2026-12-22T10:00:00Z', ritmo: 1 }) });
const datos = crearDatos({ estado, alRefrescar() {} });
const vida = {};
for (const [caso, valor] of [['sin', null], ['cuatro', '4'], ['espacios', ' 5 '], ['texto', 'abc'], ['negativo', '-3'], ['decimal', '2.5'], ['vacio', '']]) {
  age = valor;
  await datos.refrescar();
  vida[caso] = Math.round((performance.now() - estado.recibido) / 100) / 10;   // segundos que la app da a la respuesta al recibirla
}
vida.edadGps = Math.round(datos.edadS('2026-12-22T09:59:50Z'));                 // con la última (sin Age válida)
age = '4'; await datos.refrescar();
vida.edadGpsConAge = Math.round(datos.edadS('2026-12-22T09:59:50Z'));
console.log(JSON.stringify(vida));
"""


class TestEdadDeLaCache531(unittest.TestCase):
    """#531: con el directo guardado en Cloudflare, la respuesta llega con `Age` segundos de vida; la hora de la app, la edad
    de las posiciones y el movimiento de los buses los cuentan (si no, irían hasta 5 s atrasados)."""

    def test_la_hora_de_la_app_suma_la_cabecera_age_si_es_valida(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'hace falta Node para ejecutar datos.js (la CI de GitHub lo trae)')
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'age.mjs').write_text(HARNES_AGE_531, encoding='utf-8')
            r = subprocess.run([node, str(Path(d) / 'age.mjs'), str(FRONTAL)], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        v = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(v['cuatro'], 4, 'Age: 4 → la respuesta ya tenía 4 s al llegar')
        self.assertEqual(v['espacios'], 5)
        for caso in ('sin', 'texto', 'negativo', 'decimal', 'vacio'):
            self.assertEqual(v[caso], 0, f'Age {caso}: se ignora, como sin caché')
        self.assertEqual(v['edadGps'], 10, 'sin Age, la edad del GPS es la de reloj_utc')
        self.assertEqual(v['edadGpsConAge'], 14, 'con Age, la posición es 4 s más vieja de lo que diría reloj_utc')
