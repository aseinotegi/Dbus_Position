# Cuaderno de frontend-mapa

Zona: marcas y pilas de paradas, markercluster, burbujas de vehículos, trenes y vías, encuadre y zoom, ⌖.
Ficheros principales: `paradas.js`, `pilas.js`, `mapa.js` (rejillas), `buses.js`, `movimiento.js` (regla en
`docs/modelos/09-dibujo-del-movimiento.md`), `trenes.js`,
`vias.js`, `centrar.js`, `chincheta.js`, `capa.js` y, en lo que toca al mapa, `planifica.js` y `app.js` (zoom mínimo y límites).
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **El bus sigue por tiempo el plan del servidor** (#326, orden #334): con `via.plan`, el punto del plan de cada instante a
  50 km/h como mucho desde `estado.recibido`; sin plan, la persecución. Es la regla que simula el evaluador (ficha P2): cambiarla
  aquí obliga a cambiarla allí. Probada con una «película» a 60 fps en `TestPlanPorTiempo`.
- **Chincheta como en Uber** (#386): un `div` fijo en el centro de lo visible (`centroVisible`); nombre por fotograma en `move`, región viva
  en `moveend`; un click lleva ese punto (o la parada de `candidatosToque`) a la punta. Mientras dura, `setView`/`panBy`/`fitBounds` solo pasan
  con el dedo puesto, 1 s después o tras ⌖ (`panInsideBounds` siempre). ⌖ lee `estado` cada 500 ms: píldora «Activar ubicación» y ⌖ tachado.
- **Tren con GPS o estimado** (#331, pieza 6): por `fuente` de /api/plan/vehiculos; el estimado con «≈», placa discontinua e imagen tenue.
  Leyenda abajo a la izquierda, solo con trenes a la vista y «GPS» solo si alguno lo trae; muestras en placas grises (lisa y discontinua).
- **Cabecera fija en la ventana de una parada** (probador de #412): `h3` `sticky` con `scroll-padding-top` (revisor, #426: con Shift+Tab la fila
  enfocada quedaba bajo ella, WCAG 2.4.11). Todo lo fijo dentro de algo que desplaza lleva su hueco; el humo lo recorre con el teclado.
- **Capa con Atrás** (#366): `capa.js` (`crearCapaAtras(clave, alAtras)`) lleva el historial de seguir un bus y de la chincheta con la
  regla del director (marca con id, «libre» al cerrar, nunca `back()`, un oyente en captura). Encima de otra capa abierta siempre apila:
  cerrar la chincheta con su botón deja un Atrás sin efecto y el siguiente cierra el seguimiento. Humo: `comprobar_capas_atras`.
- **Fila de la ficha de parada = un bus en el mapa** (#391 C2): `li.salida[data-ficha]` (`htmlFilaFicha`, paradas.js) y `seguir.js`
  en modo `origen:'parada'`: reutiliza `estado.seguido` (lineasmapa y seguimiento lo dibujan), sin píldora ni hoja, una sola capa
  `'ficha'` (reabierta dentro de su Atrás: cambiar de fila no crece el historial). Encuadre propio con `rectVisible`/`encuadrarEnVisible`
  (único sitio que mide lo visible, centrar.js). Estado en `seg.tramoInfo` (seguimiento.js); texto con `estadoFicha`. paradas.js avisa
  de ficha cerrada o cambiada con el evento `garaiz:ficha` (no puede importar seguir.js: ciclo con salidas.js). En Cerca (C1), la píldora
  «4 min · a K paradas» (`paradasQueFaltan`, solo en directo) y el mismo `encuadrarSeguido`: lineasmapa ya no encuadra un seguimiento.
- **Halo de la parada de la ficha abierta** (probador de #399): `marcarElegida` (seguir.js, `garaiz:ficha`, pane «tramos»); `dejarVisible` siempre.

## Trampas
- **`recordVideo` graba en píxeles CSS** e ignora `deviceScaleFactor`: para un vídeo nítido, viewport al doble con `zoom: 2` en el
  documento y lienzos medidos con `clientWidth` (#326).
- **markercluster 1.5.3 y saltos de zoom** (#225, Q35): con `setView(..., { animate: false })` a otra zona, `_animationZoomIn` no mete las
  marcas sueltas de fuera y el `moveend` se ignora. Las paradas van sin animar; las burbujas de vehículos, animadas (Q35 abierto).
- **Zoom mínimo animado** (#209): `setMinZoom` bajo el zoom actual acerca animando y deshace la vista puesta después. Al cerrar un
  viaje: primero el zoom mínimo (y las rejillas), luego la vista y por último los límites.
- **`maxBounds` corto** (#209): con la hoja encima, un viaje junto al borde no subía a lo visible; durante el viaje, sin límite.
- **Rejillas de markercluster y zoom mínimo** (#209): se crean desde el mínimo de cuando el grupo entra; si cambia, se rehacen
  (`rehacerRejillas`) fuera del mapa y de una vez. El fin de `chunkProgress` llega antes del último paso: sacar el grupo con `setTimeout`.
- **Trenes sobre la vía** (#219): `trenEnVia` a ≤ 250 m de lo dibujado; GTFS y vía OSM difieren hasta 325 m (Hendaia).
- **Dos capas en una entrada** (#366): la entrada «libre» solo se reutiliza si ninguna otra capa abierta la ocupa.
- **Un toque no es un click cualquiera** (#349): tras arrastrar llega un click (`dragging.moved()`); apoyar quieto, < 8 px.
- **`maxBounds` = caja de `enGipuzkoa`** (#386): con el límite la punta casi nunca sale de Gipuzkoa. Para probar «Fuera de
  Gipuzkoa», `setMaxBounds(null)` (como en un viaje). Y Playwright no pulsa lo que tiene `aria-disabled="true"` (espera 30 s):
  para ver que no hace nada, `click()` desde `evaluate`.
- **Navegador de uno en uno**: antes de lanzarlo, `pgrep -fc "[c]hrome-headless-shell --disable-field"` debe dar 0 (con carga alta, #394).
- Tope de 400 líneas por módulo (`paradas.js` va justo). Arneses viejos de seguir.js sin `getContainer`: encuadrar solo con `tramoInfo`.
- **El mapa cambia de ancho con los paneles** (Q42): `invalidateSize({pan:false})` avisa con `resize`; la ventana abierta no se movía
  y se salía por la derecha a 900 px: `ventana.update()` (autoPan) en `resize`.

## Errores que no se repiten
- Mover en cada fotograma sin mirar quién consume `colocar()`: con plan, markercluster rehacía las burbujas 60 veces por segundo
  y recreaba los buses con el rumbo viejo (revisor, #341). Como mucho una colocación por respuesta; la prueba las cuenta.
- Mover el icono de un vehículo y olvidar lo que se dibuja a su alrededor: al seguir un tren, el halo, «→ destino» y
  `/api/plan/tramo` salían de la posición de los datos, a 80–200 m del icono (revisor, #237). Todo lo que acompaña a
  un vehículo sale de su posición dibujada; buscar con `grep` quién usa `veh.lat`/`t.lat` antes de entregar.
- Medir en el humo «el centro visible» suponiendo las bandas abajo: en el ordenador la barra va arriba (#386); como `centrar.js`.
- `history.back()` para cerrar un modo (#355, dos vueltas; seguir.js igual hasta #366): en Chromium se aplica tarde, después del
  `pushState` siguiente, y sacaba de la app. Toda capa nueva con Atrás usa `capa.js`; el arnés de Node modela el historial de Chromium y
  la prueba de verdad es el humo entrando desde otra página (`comprobar_historial_chincheta`, `comprobar_capas_atras`).
- Probar una función del humo con un guion propio: estaba tras `if __name__` y la CI cayó (#355). El bloque nuevo, antes del `if __name__`.
- Pilas solo con casos inventados: #198 (`carasPila`) solo salía con las paradas reales (`_topClusterLevel`); el humo compara z-index.
- Reencuadrar tras un gesto de la persona (#209): lo que mueve la app no es gesto; cualquier otro movimiento cancela lo pendiente.
- Encuadrar «en lo visible» olvidando lo que no es banda (revisor y pase visual, #398): en el ordenador la ventana de la parada va encima
  de ella y tapaba al bus que llega desde arriba (se aparta al lado, `apartarVentana`); la píldora «Activar ubicación» tapaba la parada
  (`bajoPildora`); y con 4 filas y el tope del 45 % la línea de estado quedaba bajo el pliegue (`sticky`). Pase visual a 360, 900 y 1280.
- **Medir antes de escribir el texto que hace crecer** (revisor, #398 vuelta 2): la línea de estado (~44 px) se escribía después de encuadrar
  y de apartar la ventana; la hoja tapaba la parada a 390 px y la ventana, anclada por abajo, se metía bajo la cabecera. Primero
  `marcarFicha`, luego `update()` y medir; y la ventana de Leaflet lleva 20 px de `margin-bottom` (leaflet.css). La DOM falsa debe crecer.
- **Un texto que nombra el vehículo, sin mirar el modo** (probador, #398): «ningún bus» en las estaciones de Euskotren y Renfe. El modo
  sale del `tipo` de la parada (`tren` → «tren» y «estación») en **cada** llamada a `estadoFicha` (Cerca lo olvidó, #391 C1); probar con tren. Tampoco decir «ninguno» si
  el operador da minutos en directo sin posición («Sin posición en directo»): la fila y el estado no pueden contradecirse.
- **Recolocar lo que la persona mueve en cada dato nuevo** (revisor, #398 vuelta 4): `filaEntera` en cada `marcarFicha` devolvía la lista a la
  fila elegida mientras la persona bajaba. Se coloca al elegir o si cambia el estado, y nunca tras un desplazamiento suyo (`colocar`).
- **Un arreglo de la ficha que no llega a Cerca** (revisor, #407): «Sin posición en directo» colgaba de `data-directo`, solo de la ficha. Un
  solo `seguimientoDeLi` para las dos filas; cada arreglo de la ficha se comprueba también en la píldora de Cerca, y al revés.
- **Caminos de entrada sin probar** (probador de #409 y #405): con `?parada=`, el zoom animado acababa tras `dejarVisible` y el autoPan
  y recentraba (parada bajo la ficha a 360, ventana fuera de pantalla): va sin animar. Y solo la pila tenía `maxHeight`: ahora toda ventana
  de parada, 60 %. Cada arreglo de la ficha, también por el enlace (humos `comprobar_enlace_parada_visible` y `comprobar_ficha_suelta_cabe`).
