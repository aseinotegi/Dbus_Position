# Cuaderno de frontend-fichas

Zona: fichas de parada y de línea, horarios, «Cerca de ti» de la ficha de línea, Favoritos (Tus paradas, Tus líneas)
e Info. Ficheros principales: `lineas.js`, `horarios.js`, `buhos.js`, `favoritas.js`, `favoritos.js`,
`tusparadas.js`, `salidas.js` (textos de minutos y destinos), `seguir.js` e `informacion.js`.
Máximo 80 líneas: lo viejo se borra y lo repetido se junta. Leer también `comun.md`.

## Cambios recientes y por qué
- **«Cerca de ti» viva** (#223, #208, en revisión): se refresca tras cada vuelta de las favoritas (30 s) y al volver a
  Líneas. Si la línea está en `estado.fav`, usa la misma respuesta que la burbuja; si no, pide la suya. Solo cambia el
  bloque `.vl-cerca`. Antes se pedía una vez al abrir y contradecía a la burbuja durante minutos.
- **El mapa y la ficha cuentan lo mismo** (#201, #199, v0.76.0): el destino que acompaña a unos minutos es el del
  viaje que llega (`destinoDelSentido`), no el principal del sentido. «→ Irun 7 min», nunca «→ Hendaia 7 min». Sin
  burbujas con una ficha de parada abierta; la T1 se llama «Topo» (`apodoLinea`, en los tres idiomas).
- **Pestaña Favoritos** (#174, #159, v0.72.0): «Tus paradas» y «Tus líneas» salen de Cerca y Líneas. La ★ quita con
  «Deshacer» y el foco pasa a la fila siguiente o al título (`h2 tabindex=-1`). Las salidas de paradas guardadas solo
  se piden con Favoritos abierto.
- **Favoritos F1** (#163, v0.70.2): tope de 12 líneas solo al añadir; lo guardado nunca se recorta al leer;
  `/api/plan/favoritas` se pide en tandas de 12 con `allSettled`.
- **Horarios de otro día y búhos** (C5 v0.64.0, #144, #111): la ficha de un búho que hoy no circula es la del próximo
  día con servicio (`servicio_hoy: false`, `fecha`); con 503 la ficha dice «Estamos preparando la línea» y no rompe.

## Trampas
- **Varias peticiones a la vez para la misma ficha** (#223): la de abrir, cada vuelta de favoritas, la llegada del
  GPS y la vuelta a Líneas. Sin orden, gana la que llega la última, no la última que salió. `refrescarCerca` lleva un
  turno por llamada (`turnoCerca`, `pintadoCerca`) y descarta lo más viejo que lo ya pintado. La de apertura solo
  repinta la ficha entera (y pone `scrollTop = 0`) si nadie se le ha adelantado.
- **Respuestas sin ubicación** (#223): una petición que salió antes del primer fix da la parada de **cabecera** (sin
  `distancia_m`). Si ya hay `estado.yo`, se descarta la pedida sin ubicación o a más de 50 m, igual que `otroSitio`
  en `cargarFavoritas`. `estado.fav` solo se reutiliza si `conUbicacion(f, estado.yo)` encaja.
- **Otra línea** (#223): con la petición de la T1 en camino puedes abrir la 28. Toda respuesta comprueba
  `vl.detalle === d` antes de pintar; el turno solo no basta si la de la 28 aún no ha llegado.
- **Repintar la ficha entera** (`pintarDetalle`, #223): quita el foco, sube el scroll y lo nota un lector de
  pantalla. Para datos que cambian, cambiar solo su bloque y solo si cambia su HTML. Los `<details>` sobreviven
  gracias a `vl.abierto`.
- **Lista de paradas de la ficha** (pendiente, #223): los minutos por parada vienen de `/api/plan/linea` y no se
  refrescan con la ficha abierta. Es la misma clase de fallo que #208.
- **Destino largo o corto** (#201): se compara `destinoCorto` (lo que se pinta). «Amara - Ospitaleak - Miramon» no es
  otro sitio que «Amara - Ospitaleak». A 360 px un destino largo dejaba el título en 0 px: cada salida con otro
  destino va en su línea (`apiladas`) y el título conserva al menos el 40 % de la fila (`comprobar_cerca_largos`).
- **Más de 12 líneas a `/api/plan/favoritas`** dan 422 y desaparecen todos los tiempos (#163): siempre en tandas.
- **Foco al quitar** (#174): al vaciar una lista el foco caía en `body` y «Deshacer» no se alcanzaba con teclado.
- **Topes de líneas** (test_frontal): `app.js` 300 (está lleno: cablear en las líneas que ya existen), el resto 400.
- **El humo con reloj**: `pag.clock.install` + `fast_forward(31_000)` para probar refrescos de 30 s sin esperar.
  El manejador de `page.route` recibe `(route, request)`: con parámetros por defecto, poner `*_` en medio.
- **Q27** abierto: sin Safari ni móvil real; con letra al 130 % las etiquetas de la barra no crecen enteras.
- **Q34** abierto: una ficha de parada abierta durante un zoom animado pierde el recentrado de `abrirTarjeta`.

## Errores que no se repiten
- Pedir un dato una sola vez al abrir una ficha cuando el mapa de al lado lo refresca: las dos pantallas se
  contradicen (#208, #223). Lo que se ve a la vez debe venir de la misma respuesta.
- Añadir un refresco sin turno ni guardas de ubicación y de línea: el revisor encontró la respuesta vieja que pisaba
  la nueva (#223, dos vueltas). Cada guarda con su prueba, que falle si se quita.
- Dar por cubierta una guarda porque «todas las pruebas pasan»: comprobar quitándola que alguna falla. El contador y
  `vl.detalle !== d` no tenían prueba propia (#223).
- Favoritos y Líneas con «→ Hendaia» del tren a Irun mientras la burbuja decía «→ Irun» (#201): un solo cálculo
  (`destinoDelSentido`) para las tres pantallas.
- Recortar al leer lo guardado (o al importar un enlace): se perdían líneas sin aviso (#163). Leer sin tocar;
  recortar solo al añadir.
