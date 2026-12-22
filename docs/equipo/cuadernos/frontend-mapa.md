# Cuaderno de frontend-mapa

Zona: marcas y pilas de paradas, markercluster, burbujas de vehículos, trenes y vías, encuadre y zoom, ⌖.
Ficheros principales: `paradas.js`, `pilas.js`, `mapa.js` (rejillas), `buses.js`, `movimiento.js` (regla en
`docs/modelos/09-dibujo-del-movimiento.md`), `trenes.js`, `vias.js`, `centrar.js`, `chincheta.js`, `capa.js` y, en lo que toca al mapa, `planifica.js` y `app.js` (zoom mínimo y límites).
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **El bus sigue por tiempo el plan del servidor** (#326, orden #334): con `via.plan`, el punto del plan de cada instante a
  50 km/h como mucho desde `estado.recibido`; sin plan, la persecución. Es la regla que simula el evaluador (ficha P2): cambiarla
  aquí obliga a cambiarla allí. Probada con una «película» a 60 fps en `TestPlanPorTiempo`.
- **Chincheta como en Uber** (#386): un `div` fijo en el centro de lo visible (`centroVisible`); nombre por fotograma en `move`, región viva
  en `moveend`; un click lleva ese punto (o la parada de `candidatosToque`) a la punta. Mientras dura, `setView`/`panBy`/`fitBounds` solo pasan
  con el dedo puesto, 1 s después o tras ⌖ (`panInsideBounds` siempre). ⌖ lee `estado` cada 500 ms: píldora «Activar ubicación» y ⌖ tachado.
- **Tren con GPS o estimado** (#331): por `fuente`; el estimado con «≈» y placa discontinua, sin leyenda (#444): lo dicen `title` y ficha.
- **Cabecera fija en la ventana de una parada** (#412, #426): `h3` `sticky` con `scroll-padding-top` (con Shift+Tab la fila quedaba debajo) y
  solo con `leaflet-popup-scrolled` (en una ficha corta el nombre bajaba). Probar lo fijo con el caso largo **y** el corto
  (`comprobar_ficha_corta_arriba`), y que no tape lo que ya flotaba (la ✕ va con `z-index` mayor; el humo la exige entera y tocable).
- **Teclado en el mapa** (#306, #440, #466, #471): la ayuda se va con la primera flecha/+/− o a los 5 s (`data-sin-ayuda` hasta otro foco) y en el móvil es la frase corta (`.ayuda-corta`; el lector lee la larga, `#mapa-ayuda-texto`); esquiva tu posición y el recorrido seguido (trazos de `tramos` muestreados cada 24 px). `focomapa.js` saca del Tab lo que no se ve; con el foco en el mapa, `#mapa-ayuda` (`:focus-visible`,
  no tras un toque: `data-puntero`), en el primer hueco libre de lo visible (`colocarAyuda`).
- **Capa con Atrás** (#366): `crearCapaAtras(clave, alAtras)` (capa.js), regla del director: marca con id, «libre» al cerrar, nunca `back()`,
  un oyente en captura; encima de otra capa siempre apila (Atrás sin efecto y el siguiente cierra). Humo: `comprobar_capas_atras`.
- **Fila de la ficha de parada = un bus en el mapa** (#391 C2): `li.salida[data-ficha]` (`htmlFilaFicha`, paradas.js) y `seguir.js`
  en modo `origen:'parada'`: reutiliza `estado.seguido` (lineasmapa y seguimiento lo dibujan), sin píldora ni hoja, una sola capa
  `'ficha'` (reabierta dentro de su Atrás: cambiar de fila no crece el historial). Encuadre propio con `rectVisible`/`encuadrarEnVisible`
  (único sitio que mide lo visible, centrar.js). Estado en `seg.tramoInfo` (seguimiento.js); texto con `estadoFicha`. paradas.js avisa
  de ficha cerrada o cambiada con el evento `garaiz:ficha` (no puede importar seguir.js: ciclo con salidas.js). En Cerca (C1), la píldora
  «4 min · a K paradas» (`paradasQueFaltan`, solo en directo) y el mismo `encuadrarSeguido`: lineasmapa ya no encuadra un seguimiento.

## Trampas
- **markercluster 1.5.3 y saltos de zoom** (#225, Q35): con `setView(..., { animate: false })` a otra zona, `_animationZoomIn` no mete las
  marcas sueltas de fuera y el `moveend` se ignora. Las paradas van sin animar; las burbujas de vehículos, animadas (Q35 abierto).
- **Zoom mínimo animado** (#209): al cerrar un viaje, zoom mínimo, vista y límites; las rejillas, con `rehacerRejillas` (`setTimeout`).
- **`estado.recibido` es cuándo el servidor hizo la respuesta** (#531): ahora menos la cabecera `Age` (caché de Cloudflare); reloj y plan cuelgan de ahí.
- **Un toque no es un click cualquiera** (#349): tras arrastrar llega un click (`dragging.moved()`); apoyar quieto, < 8 px. Y
  **`maxBounds` = `enGipuzkoa`** (#386): para «Fuera de Gipuzkoa», `setMaxBounds(null)`; lo `aria-disabled`, `click()` desde `evaluate`.
- **El mapa cambia de ancho con los paneles** (Q42): `invalidateSize` avisa con `resize`; ahí `ventana.update()` (autoPan) o se sale.
- **La banda del modo va bajo la cabecera** (#317): el mapa sigue debajo sin cambiar de tamaño (`--alto-modo`); cuenta en `TAPAN_MAPA` y el `fitBounds` inicial.
- **Navegador de uno en uno**: antes de lanzarlo, `pgrep -fc "[c]hrome-headless-shell --disable-field"` debe dar 0 (#394). Nunca `pkill -f`/`pgrep -f` con un patrón que
  sale en la propia orden: se encuentra a sí mismo (la shell muere con 144 o la espera no acaba; dos veces en #440). **¿Inestable?** «viaje largo
  a Oñati (390×844)»: un `tap` agota sus 5 s (CI de #426; en local falla 1 de 3 también en main, #440). Si vuelve, tarea.

## Errores que no se repiten
- Mover en cada fotograma sin mirar quién consume `colocar()`: con plan, markercluster rehacía las burbujas 60 veces por segundo
  y recreaba los buses con el rumbo viejo (revisor, #341). Como mucho una colocación por respuesta; la prueba las cuenta.
- Mover el icono de un vehículo y olvidar lo que se dibuja a su alrededor: al seguir un tren, el halo, «→ destino» y
  `/api/plan/tramo` salían de la posición de los datos, a 80–200 m del icono (revisor, #237). Todo lo que acompaña a
  un vehículo sale de su posición dibujada; buscar con `grep` quién usa `veh.lat`/`t.lat` antes de entregar.
- `history.back()` para cerrar un modo (#355, dos vueltas; seguir.js igual hasta #366): en Chromium se aplica tarde, después del
  `pushState` siguiente, y sacaba de la app. Toda capa nueva con Atrás usa `capa.js`; el arnés de Node modela el historial de Chromium y
  la prueba de verdad es el humo entrando desde otra página (`comprobar_historial_chincheta`, `comprobar_capas_atras`).
- Reencuadrar tras un gesto (#209: lo que mueve la app no es gesto) o en cada fotograma de la hoja (#431: 23 `fitBounds` con tirones). Uno con
  la hoja 120 ms quieta y `margenesVerticales` (nunca bajo la hoja); bajarla por falta de sitio escondía las opciones (#387, CI de #435).
  **Probar con la ventana de Safari del iPhone** (#444: 393×659, 390×664, 375×553), no solo 360×640 y 390×844: `comprobar_viaje_costa`.
- **Clasificar un botón por su borde y no por su centro** (PR4 de #391): la píldora «Aktibatu kokapena» empieza en la mitad izquierda a 360 y el
  encuadre del viaje le dio un margen izquierdo de 362 px; el viaje quedó bajo la hoja. Solo en eu sin ubicación: lo que mide textos, en las
  tres lenguas y con la píldora (`apartarBotones`; el humo de eu pasa también sin ubicación a 360).
- Encuadrar «en lo visible» olvidando lo que no es banda (#398): la ventana de la parada tapaba al bus (`apartarVentana`), la píldora «Activar
  ubicación» a la parada (`bajoPildora`). Y lo que solo existe en un modo (#464): el marcador de la repetición plegado ocupa el 75 % del ancho
  en el móvil y no estaba en `TAPAN_MAPA` (bus seguido, chincheta y ⌖ debajo). Todo lo que flota, en la lista: `comprobar_marcador_no_tapa` (también a 768: entre 601 y 899 px medía < 60 % y no contaba; plegado, 75 %, #471).
- **Medir antes de escribir el texto que hace crecer** (revisor, #398 vuelta 2): la línea de estado (~44 px) se escribía después de encuadrar
  y de apartar la ventana; la hoja tapaba la parada a 390 px y la ventana, anclada por abajo, se metía bajo la cabecera. Primero
  `marcarFicha`, luego `update()` y medir; y la ventana de Leaflet lleva 20 px de `margin-bottom` (leaflet.css). La DOM falsa debe crecer.
- **Un texto que nombra el vehículo, sin mirar el modo** (probador, #398): «ningún bus» en las estaciones de Euskotren y Renfe. El modo
  sale del `tipo` de la parada (`tren` → «tren» y «estación») en **cada** llamada a `estadoFicha` (Cerca lo olvidó, #391 C1); probar con tren. Tampoco decir «ninguno» si
  el operador da minutos en directo sin posición («Sin posición en directo»): la fila y el estado no pueden contradecirse.
- **Mover la lista que la persona colocó**: `filaEntera` en cada dato la devolvía a la fila elegida (#398 v4: solo al elegir o si cambia el estado,
  `colocar`); y `focus()` al cerrar Seguir subía la fila cortada con el texto grande (#458: `preventScroll`).
- **Algo nuevo que flota sobre el mapa, en un sitio fijo** (revisor, #466): la ayuda en `bottom: 24px` tapaba la píldora de Seguir y, centrada en la
  zona, el panel de Cerca a 900; luego, el vehículo seguido (contaba su destino, no él ni la parada). Se coloca midiendo lo que flota y lo que
  se sigue (`SEGUIDO`, con margen); el humo `comprobar_ayuda_teclado` pone el vehículo donde iría la ayuda. Un caso de prueba que no dependa del azar.
- **Probar lo flotante solo en la pestaña Mapa** (revisor, #419): la franja la tapaban «Seleccionar en el mapa», «Activar ubicación» a 900 px y
  los paneles. Se mide en las cinco pestañas a 360, 900 y 1280 con `elementFromPoint` (`comprobar_franja_grabacion`), no con una lista.
- **Un arreglo de la ficha que no llega a Cerca** (revisor, #407): «Sin posición en directo» colgaba de `data-directo`, solo de la ficha. Un
  solo `seguimientoDeLi` para las dos filas; cada arreglo de la ficha se comprueba también en la píldora de Cerca, y al revés.
- **Caminos de entrada sin probar** (#409, #405): con `?parada=` el zoom animado y el autoPan recentraban (va sin animar) y toda ventana de parada
  lleva `maxHeight` 60 %. Cada arreglo, también por el enlace (`comprobar_enlace_parada_visible`, `comprobar_ficha_suelta_cabe`).
- **`elementFromPoint` en bucle, en algo que corre con cada tecla** (probador de #440, dos vueltas): 0,1–1,5 ms por llamada en la Raspberry, cinco
  por marca: 225 ms por Tab. Lo tapado sale de las cajas (`marcasTapadas`) y se escribe después de leer; el humo mide el Tab con 600 marcas.
  Y en el límite, del lado de «tapada» (revisor 2, #440): con el borde de la otra a 0,3 px del centro el navegador ya lo ve tapado; centro ±2 px.
