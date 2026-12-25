# Cuaderno de frontend-fichas

Zona: fichas de parada y de línea, horarios, «Cerca de ti» de la ficha de línea, Favoritos (Tus paradas, Tus líneas)
e Info. Ficheros principales: `lineas.js`, `horarios.js`, `buhos.js`, `favoritas.js`, `favoritos.js`,
`tusparadas.js`, `salidas.js` (textos de minutos y destinos), `seguir.js` e `informacion.js`.
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **Días y medianoche** (#480): una regla, `textoDia(fecha, hoy)` con `hoy = relojMadrid().fecha` (horarios.js): Hoy/Mañana por la
  fecha, nunca por el puesto en `dias` (el servidor la empezaba por el día de servicio a las 00:03). Horarios pide siempre `fecha` y la
  clave lleva la fecha (a medianoche recarga); un día pasado no sale. «(+1 día)» solo a más de `HORAS_SIN_MARCA` (6 h) del momento pedido.
- **Ficha viva** (#535, dirección): `fichaviva.js`. La ficha de parada se vuelve a pedir cada 30 s con la pestaña visible (y al volver o con
  `online`); entre medias, las filas en directo cuentan contra el reloj cada 5 s con `data-en` (las de horario, quietas). Lo nuevo se funde
  fila a fila (`fundirFicha`): nunca `innerHTML` sobre la hoja (foco, scroll y `aria-pressed`). Más de `VIEJO_MS` (carga.js, el de Cerca):
  hora de reloj, fuera lo pasado y nota de `textosFallo`. La ficha de un tren (`vivo`) se rehace con `estado.trenes`, sin pedir nada.
- **Edad del dato de los trenes** (#537 D, API #542): con 60 s o más (`EDAD_VIEJA_S`) «hace N min» en gris (`htmlEdad`), nunca «en directo» ni
  «con retraso»; cuenta sola (`data-dato`, `htmlTren(t, pasados)`). Renfe caduca a los 2 min en el servidor; Euskotren no.
- **«aprox.»** (#537, director 22/12): Renfe en directo a ≥ 10 min. Regla en `APROX`/`esAprox`/`htmlAprox` (carga.js: no crea ciclos); ficha,
  Cerca/Tus paradas, el tic la quita al bajar de 10 (`.aprox[hidden]`) e «Ir» (`horaAprox`: grupo por `desde.id` «renfe…», el tramo no trae
  `grupo`; la llegada, si algún tren llega lejos). El lector oye «aproximadamente» (`.sr`), la vista «aprox.»; en «Ir» el `aprox` es otra cosa (zona).
- **Entrada de la G** (#545): `#arranque` en index.html (antes de todo script, `aria-hidden`) y `arranque.js`: se va con `avisarListo('fondo')`
  (mapa.js, `load` de MapLibre u OSM) y `('datos')` (app.js), 700 ms a 4,5 s; el CSS, a los 6 s. Al cargar, solo `transform`/`opacity` (máscara
  y repintado frenaban el fondo en la Raspberry); medir main y rama alternando el orden.
- **Sin servidor** (#546): `sw.js` solo responde a navegaciones; con 5xx/52x o sin red, `sin-servidor.html` (todo dentro, textos en su `TEXTOS`).
  No guarda nada más. `VERSION` = huella de la página (prueba). Solo fuera de localhost (`globalThis.isSecureContext`: el arnés vm no lo tiene).
- **Idioma sin recarga** (#400): `cambiarIdioma` retraduce lo fijo (`fijos`) y lanza `garaiz:idioma`; cada vista repinta lo suyo. Textos
  en `i18n-eu.js`/`i18n-en.js` (misma clave en los dos; arneses: `vm` con `EU`/`EN`). Festivo estimado (#500): `htmlFestivoEstimado`.
- **Líneas, #391**: cada parada de «Todas las paradas» → `verLineaEnMapa(d, 'completo', { parada })`; atrás repone scroll y foco.
- **Avisos de parada** (#520): se buscan con `lineasDeParada(d)` (salidas.js) entre **todas** las líneas que pasan (`lineas_parada`), no
  solo las que salen, y por operador (el grupo `urbano` es de varios). El de vigencia (`fuente: 'garaiz'`), abierto; también en Tus paradas.
- **Información** (#444, #331, #312): solo lo que sirve y lo que el repo demuestra (`TestParaQueSirve331`: 11.2, 16.10, 2.1 o 44); sin
  «Cuánto acertamos» (dirección, 20/12; vive en `docs/premios/`). Privacidad y aviso legal, solo con orden del director. «Datos y fuentes»
  (`#info-datos`) con licencia y enlace de cada fuente; el pie del mapa lleva ahí. El ≈ del mapa, en «Cómo leer los datos».
- **Sin dos puntos** (#444, dirección, 20/12): ningún texto visible lleva «:» salvo horas, URL y {marcadores}, en las tres lenguas
  (`test_frontal_sin_dos_puntos.py`: catálogo, literales de t()/tr()/tn() e index.html). «Título: valor» pasa a coma, punto o « · ».
- **`.app`, `overflow: clip`** (#461, `comprobar_app_quieta`). **Foco tapado** (#306, #430): Tab desde el principio; `ponerDetras` → `DETRAS_*`.
- **Repetición** (#317): solo `/api/datos` y `/api/parada` son grabación; `/api/plan/*` es «en directo» (#445). Un bloque por aviso.
- **Accesibilidad** (#139): axe-core, 44×44 y contraste en el humo (390 y 1280 px); placas con `estiloPlaca`/`varsPlaca`. **Cómo instalarla** (#331): sin prometer sin conexión ni tiendas.

## Trampas
- **Horas y fechas, en Europe/Madrid** (#480): nada de `getHours`, `getDay`, `toLocale…` sin `timeZone` ni `toISOString().slice(0, 10)` de un
  instante; «24:21» del servidor pasa por `horaReloj` (util.js). Las pruebas fijan `Date` y corren con `TZ` de Madrid y de Nueva York.
- **Pruebas en fichero propio**: `tests/operadores/dbus/test_frontal_*.py` (#391). El hook de zonas lee el `zonas.json` del árbol principal
  (puede ir atrasado): si bloquea lo que `zonas.py dueno` da a frontend, por Bash y dicho en el PR. Los arneses de `test_frontal.py` tienen un
  DOM mínimo: `document.querySelectorAll`, no `$('#vl-cuerpo').querySelectorAll` (rompía 18 pruebas). Un DOM que analiza HTML, en #535.
- **Cambiar un texto es cambiar su clave** (#444): la clave es el castellano; cambian el JS que la pide, EU, EN, el humo y las pruebas que
  fijan la salida entera («2 paradas aquí, A, B»), también el humo (CI en rojo en #490). Con `oido()`, el texto oído va antes del hueco:
  detrás, el `.sr` absoluto ensancha una fila `nowrap` («{p} geltokitik» desbordó «¿A dónde vas?» en euskera, #490).
- **Licencias: solo lo comprobado** (#312): Moveuskadi y Renfe CC BY 4.0, OSM ODbL, dBizi «sin confirmar»; si cambia, `TestDatosYFuentes312`.
- **Información no usa el catálogo de i18n**: un `<div lang>` por lengua, sin div ni `<section>` dentro (las pruebas cortan por ahí); en
  informacion.js solo `document.querySelector` y `globalThis.location?.`. Chromium no trae Intl para «eu»: fechas y números a mano.
- **axe no ve todo** (#139): sobre fondos translúcidos (barra de pestañas, cabecera) deja el contraste «incompleto» y no
  mide bordes ni iconos; por eso `JS_CONTRASTE` aparte. Una placa nueva usa `estiloPlaca`, nunca `--c` con blanco fijo.
- **Nada pulsable dentro de otro pulsable**: la «i» de «Acerca de los datos», fuera del `<summary>`; créditos del mapa: botón plegados
  y grupo abiertos (`visibility: hidden` en sus enlaces plegados). En el ordenador la ficha es un popup de Leaflet (la ★, a la izquierda de su ×).
- **Destino largo** (#201): `destinoCorto`; a 360 px, en su línea. **Avisos que flotan** (#429): se cierran al tocar fuera o perder el foco. **Favoritas**, tandas de 12. **Foco al quitar**, nunca a `body`. **Topes**: `app.js` 300, el resto 400.
- **`paradas.js` en su tope (400)**: lo nuevo, inyectado por `crearParadas({...})` (como `htmlAvisosTarjeta`, #500; importar salidas.js
  sería circular). **Probar un día** (#500): planificador con reloj falso (`probador-486-srv.py`, `ws='none'`) y `pag.clock.set_fixed_time`;
  Líneas solo lista lo que circula hoy: una línea sin servicio el 25 se abre con el reloj en el 24.
- **El humo con reloj**: `pag.clock.install` + `fast_forward(31_000)`; `page.route` llama con `(route, request)` (#316). **Medir lo quieto** (#416, #438: CI en rojo al azar): lo que llega por la red, `wait_for_function`; lo que se desplaza al enfocar, dos fotogramas iguales.

## Errores que no se repiten
- Un módulo nuevo rompió 10 pruebas de `test_frontal.py` (#535): su arnés ejecuta los módulos en un `vm` común, en una lista (~l. 602).
  El nuevo va en la lista, sin nombres de nivel superior repetidos; `setInterval` con `unref?.()`. «Falla antes», por método y por aserción
  (un `KeyError` no cuenta: `.get()`). Humo de «Ir» contra 192.168.1.144: sin geolocalización (no es contexto seguro), el origen se escribe.
- Contar las líneas de la franja dividiendo entre `line-height` (#465, revisor): con «normal» sale NaN, `NaN > 2` es falso y el humo
  pasa con tres líneas. Medir lo pintado (los textos, con `Range.getClientRects()`) y dar por fallo lo que no sea un número del rango.
- Dar por buena una franja de «dos líneas» que se parte donde cae el ancho (#465, probador): «(×10)» abría la línea de «de ahora». Lo que
  son dos frases va en dos bloques y el humo mira cada uno (320, 360, 390). Y medir en el navegador del humo, no con una fuente supuesta.
  Ocultar el «·» al lector (`aria-hidden`) sin dejarle una pausa (#465, revisor): oía «(×10)Horas». `.sr` con «. » y `aria_snapshot()` en el humo.
- `min-height` en enlaces (#312) o `li` (#382) deja huecos: relleno con margen negativo; el humo mide el hueco entre textos, no cajas.
- Un `summary` con `padding: 11px 0` mide 40 px (#404): todo desplegable, `min-height: 44px` y flex (el ▸, a mano con `::before`); toda
  tabla, en caja con `overflow-x: auto`, medida con y sin Texto grande a 360 y 390 (#404, probador: en eu movía de lado toda Info).
- El pie del mapa seguía en castellano tras cambiar de idioma (#403): lo que pinta Leaflet (o un innerHTML que se rehace) escucha
  `garaiz:idioma` (`removeAttribution`/`addAttribution`); el castellano se vigila **después** del cambio (`castellano_tras_cambio`).
- «Todas las placas» con cinco en blanco fijo (#270): las filas con `.num` usan `varsPlaca` (buscar `style="--c:`); el humo, con colores
  difíciles (la 29, `#ef6c00`), o axe no los ve.
- Pensar solo en el móvil: a ≥ 900 px el asa sin foco (#270); «Toca» en el ordenador (#446). Un icono solo (⤢) no se entiende (#415).
- Lo probado se contrasta con `docs/diario.md` antes de afirmarlo (#388). Lo que se ve a la vez sale del mismo cálculo (#201: `destinoDelSentido`; #480: un solo `textoDia` para Horarios, Ir y búhos). Al quitar una prueba, mover lo que protegía (#449). Pasos de un sistema, de fuentes actuales (#417: iOS 26 esconde Compartir en «⋯»).
- Avisos de parada solo por sus salidas (#520, probador): sin salidas faltaba el que más falta hacía. En «Falla antes», nada que ya pase en main.
