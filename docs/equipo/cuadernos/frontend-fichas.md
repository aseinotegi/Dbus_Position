# Cuaderno de frontend-fichas

Zona: fichas de parada y de línea, horarios, «Cerca de ti» de la ficha de línea, Favoritos (Tus paradas, Tus líneas)
e Info. Ficheros principales: `lineas.js`, `horarios.js`, `buhos.js`, `favoritas.js`, `favoritos.js`,
`tusparadas.js`, `salidas.js` (textos de minutos y destinos), `seguir.js` e `informacion.js`.
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **Días y medianoche** (#480): una regla, `textoDia(fecha, hoy)` con `hoy = relojMadrid().fecha` (horarios.js): Hoy/Mañana por la
  fecha, nunca por el puesto en `dias` (el servidor la empezaba por el día de servicio a las 00:03). Horarios pide siempre `fecha` y la
  clave lleva la fecha (a medianoche recarga); un día pasado no sale. «(+1 día)» solo a más de `HORAS_SIN_MARCA` (6 h) del momento pedido.
- **Idioma sin recarga** (#400): `cambiarIdioma` cambia `idioma`/`DICCIONARIO` (`let`), retraduce lo fijo (`fijos`) y lanza
  `garaiz:idioma`; cada vista repinta lo suyo. Texto puesto al arrancar: lo recoge `traducirPagina` o su módulo escucha el evento.
- **Catálogo partido**: motor en `i18n.js`, textos en `i18n-eu.js`/`i18n-en.js` (misma clave en los dos; arneses: `vm` con `EU`/`EN`).
- **Líneas, #391**: «Cerca de ti» bajo Horarios. Cada parada de «Todas las paradas» → `verLineaEnMapa(d, 'completo', { parada })`,
  a zoom 17. Atrás: capa `'parada-linea'`; el scroll de la vista oculta se guarda y se repone, y el foco vuelve al botón.
- **Información, solo lo que sirve** (#444): nada de cómo se prueba ni tablas, y desde el 20/12 (dato de la dirección) tampoco
  «Cuánto acertamos»: empieza por «Sobre el proyecto» (la cifra vive en `docs/premios/`). Las pruebas cortan Info por `<div lang>` y
  `</section>`: dentro de un `<div lang>` nada de div ni section. Accesibilidad: a quién escribir. El ≈ del mapa, en «Cómo leer los datos».
- **Sin dos puntos** (#444, dirección, 20/12): ningún texto visible lleva «:» salvo horas, URL y {marcadores}, en las tres lenguas
  (`test_frontal_sin_dos_puntos.py`: catálogo, literales de t()/tr()/tn() e index.html). «Título: valor» pasa a coma, punto o « · ».
- **`.app` no se desplaza** (#461): las capas de Leaflet sobresalen (scrollHeight 1142 de 800) y con `overflow: hidden` un foco
  lo desplazaba. `overflow: clip`; el humo lo fuerza con un bloque alto en cada pestaña (`comprobar_app_quieta`).
- **Foco tapado** (#306, #416, #430): el humo tabula desde dentro de cada panel y no ve lo de detrás (probador): medir con Tab desde el
  principio. `ponerDetras` (hoja.js) deja `inert` lo que tapa la vista (móvil: mapa, botones, hojas; ≥ 900 px: hojas); lo nuevo, a `DETRAS_*`.
- **Repetición** (#317): solo `/api/datos` y `/api/parada` son grabación (buses, marcador, píldora de Seguir, ficha: `x.grabada`);
  todo `/api/plan/*` es de ahora y dice «en directo»: seguir la petición hasta el servicio antes de rotular (vuelta 3 de #445). La franja
  empieza por lo que separa («Buses del mapa grabados el lun. 14/12 a las 08:12 (×10)» | «Horas y viajes de ahora»), un bloque por aviso
  (`htmlModo`: en el móvil, cada uno en su línea), y su reloj no se llama «ahora». Fechas, en-GB (es-ES: «1/12»); lengua, de `<html lang>`.
- **Información, #331 y #312**: solo hechos que el repo demuestra (`TestParaQueSirve331` rechaza cifras que no sean 11.2, 16.10,
  2.1 o 44); «Privacidad» y el aviso legal, solo con orden del director (#444 les quitó los dos puntos). «Datos y fuentes» (`#info-datos`) con licencia y enlace de cada
  fuente; el pie del mapa lleva ahí (`irAFuentes` en mapa.js).
- **Accesibilidad** (#139): axe-core, 44×44 y contraste en el humo (390 y 1280 px); placas con `estiloPlaca`/`varsPlaca`. **Cómo instalarla** (#331): sin prometer sin conexión ni tiendas.

## Trampas
- **Horas y fechas, en Europe/Madrid** (#480): nada de `getHours`, `getDay`, `toLocale…` sin `timeZone` ni `toISOString().slice(0, 10)` de un
  instante; «24:21» del servidor pasa por `horaReloj` (util.js). Las pruebas fijan `Date` y corren con `TZ` de Madrid y de Nueva York.
- **Pruebas en fichero propio**: `tests/operadores/dbus/test_frontal_*.py` (patrón de #391). El hook de zonas lee el `zonas.json`
  del árbol principal, que puede ir atrasado: si bloquea un fichero que `zonas.py dueno` (en el worktree) da a frontend, se
  escribe por Bash y se dice en el PR. Los arneses de `test_frontal.py` tienen un DOM mínimo: usar `document.querySelectorAll`
  (no `$('#vl-cuerpo').querySelectorAll`) o rompen 18 pruebas ajenas.
- **Cambiar un texto es cambiar su clave** (#444): la clave es el castellano; cambian el JS que la pide, EU, EN, el humo y las pruebas que
  fijan la salida entera («2 paradas aquí, A, B»), también el humo (CI en rojo en #490). Con `oido()`, el texto oído va antes del hueco:
  detrás, el `.sr` absoluto ensancha una fila `nowrap` («{p} geltokitik» desbordó «¿A dónde vas?» en euskera, #490).
- **Licencias: solo lo comprobado** (#312). Moveuskadi CC BY 4.0 (su ficha en Open Data Euskadi), Renfe tiempo real CC BY 4.0
  (API de data.renfe.com: `package_show?id=ubicacion-vehiculos`, `horarios-viaje-cercanias`, `incidencias-avisos`), OSM ODbL;
  dBizi «sin confirmar» (A8) y avisos de Dbus «no son datos abiertos». Si cambia una, cambia el texto y `TestDatosYFuentes312`.
- **Información no usa el catálogo de i18n** (HTML con `<span lang>`): un bloque `<div lang>` por lengua. Nada de
  `<section>` dentro de `#vista-info` (test_frontal corta Información en el primer `</section>`), y en informacion.js solo
  `document.querySelector` y `globalThis.location?.` (su arnés no tiene más). Chromium no trae Intl para «eu»: fechas y números a mano.
- **axe no ve todo** (#139): sobre fondos translúcidos (barra de pestañas, cabecera) deja el contraste «incompleto» y no
  mide bordes ni iconos; por eso `JS_CONTRASTE` aparte. Una placa nueva usa `estiloPlaca`, nunca `--c` con blanco fijo.
- **Nada pulsable dentro de otro pulsable**: la «i» de «Acerca de los datos», fuera del `<summary>`; créditos del mapa: botón plegados
  y grupo abiertos (`visibility: hidden` en sus enlaces plegados). En el ordenador la ficha es un popup de Leaflet (la ★, a la izquierda de su ×).
- **Destino largo** (#201): `destinoCorto`; a 360 px, en su línea. **Avisos que flotan** (#429): se cierran al tocar fuera o perder el foco. **Favoritas**, tandas de 12. **Foco al quitar**, nunca a `body`. **Topes**: `app.js` 300, el resto 400.
- **El humo con reloj**: `pag.clock.install` + `fast_forward(31_000)`; `page.route` llama con `(route, request)` (#316). **Medir lo quieto** (#416, #438: CI en rojo al azar): lo que llega por la red, `wait_for_function`; lo que se desplaza al enfocar, dos fotogramas iguales.

## Errores que no se repiten
- Contar las líneas de la franja dividiendo entre `line-height` (#465, revisor): con «normal» sale NaN, `NaN > 2` es falso y el humo
  pasa con tres líneas. Medir lo pintado (los textos, con `Range.getClientRects()`) y dar por fallo lo que no sea un número del rango.
- Dar por buena una franja de «dos líneas» que se parte donde cae el ancho (#465, probador): «(×10)» abría la línea de «de ahora». Lo que
  son dos frases va en dos bloques y el humo mira cada uno (320, 360, 390). Y medir en el navegador del humo, no con una fuente supuesta.
  Ocultar el «·» al lector (`aria-hidden`) sin dejarle una pausa (#465, revisor): oía «(×10)Horas». `.sr` con «. » y `aria_snapshot()` en el humo.
- Escribir «no probado en un móvil real» por lo que dicen Q24/Q27 (que hablan de las pruebas del equipo): el director la probó en su
  iPhone (diario, v0.67.13). Cada afirmación sobre lo que se ha probado se contrasta con `docs/diario.md` (#388, probador).
- `min-height` en enlaces del texto (#312) o en `li` (#382) separa líneas y deja huecos: relleno con margen negativo (`padding: 11px 6px;
  margin: -11px -6px`) y margen igual entre `li`; el humo mide el hueco entre el **texto** de cada `li`, no su caja.
- Un `summary` con `padding: 11px 0` mide 40 px (#404, CI en rojo): todo desplegable lleva `min-height: 44px` y flex; con flex el
  ▸ del navegador desaparece y se pone a mano (`::before`); y una tabla medida solo sin Texto grande (#404, probador): en eu con
  Texto grande movía de lado toda Info: toda tabla, en caja con `overflow-x: auto`, medida con y sin Texto grande a 360 y 390.
- Dar por traducido el pie del mapa con el idioma en caliente (#403, revisor): Leaflet rehace su atribución y no pasa por
  `data-i18n` ni por `fijos`; se quedaba en castellano. Lo que pinta Leaflet (o un innerHTML que se rehace) escucha `garaiz:idioma`
  (`removeAttribution`/`addAttribution`). El castellano se vigila también **después** del cambio: `castellano_tras_cambio` del humo.
- Decir «todas las placas» y dejar cinco con blanco fijo (#270, vuelta 1): las filas con `.num` (Cerca, ficha de parada,
  lista de buses, seguir) usan `varsPlaca` (--c y --tc). Para encontrarlas: `grep -n 'style="--c:' *.js` y `color: #fff`
  junto a `var(--c)` en el CSS. Los datos del humo deben traer colores difíciles (la 29, `#ef6c00`), o axe no los ve.
- Dejar en «Pendientes» lo que contradice el arreglo (#270): si cambia la tinta de una línea, cambian todas las pantallas que la pintan.
- Pensar solo en el móvil: a ≥ 900 px el asa sin `aria-expanded` ni foco (#270, `ponerAsa`); «en este móvil» y «Toca» en el
  ordenador (#331 «dispositivo», #446 «Pulsa»). Un icono solo (⤢) no se entiende: texto visible y casilla (#415, Favoritos).
- Lo que se ve a la vez sale del mismo cálculo (#201: `destinoDelSentido`; #480: un solo `textoDia` para Horarios, Ir y búhos). Al quitar una prueba, mover lo que protegía (#449). Pasos de un sistema, de fuentes actuales (#417: iOS 26 esconde Compartir en «⋯»).
