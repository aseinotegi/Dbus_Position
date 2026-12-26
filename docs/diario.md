# Diario del proyecto

Hasta el 14/12/2026 el proyecto se llamaba «gipuzkoa mugituz»; desde entonces, **Garaiz**
([gipuzkoa.garaiz.eus](https://gipuzkoa.garaiz.eus)).

Lo que hacemos cada día, con sus cifras y decisiones. Lo más reciente, arriba. Versiones en
[CHANGELOG.md](../CHANGELOG.md); pendientes y oportunidades en [oportunidades.md](oportunidades.md); calendario en
[plan-maestro.md](plan-maestro.md).

## 26/12/2026 — Las paradas siguen en el mapa aunque su operador no tenga servicio (0.105.4, #555)

- **#520 / #555 (0.105.4).** backend-planificador.
  - `/api/v1/parada` añade `lineas_parada` (contrato v1, solo se añade). Las paradas sin viajes en el día quedan en `red['paradas_sin_servicio']`, fuera de RAPTOR y del buscador, así que el plan no cambia. Red `VERSION` 9: al desplegar se rehacen las redes, con 503 y Retry-After unos minutos.
  - 5 pruebas con GTFS sintéticos, con un urbano que caduca el 31/12. «Falla antes» en verde (ejecución 51764193001).
  - Sin revisor ni probador, por la regla del director del 26/12: revisor y probador solo para rutas, horarios y lo urgente. Es un cambio de API que no se ve hasta el PR de frontend de #520.

## 25/12/2026 — Ir: el detalle del viaje, como una cronología limpia (0.105.3, #554)

- **#553 / #554 (0.105.3).** frontend-cerca.
  - `viaje.js` (`htmlDetalle` reescrito), `planifica.js`, `estilo.css` e i18n EU/EN. 12 pruebas nuevas en `test_frontal_detalle_553.py`, más las adaptadas de #203, #368, #480 y #486. «Falla antes» en verde (ejecución 51762131102).
  - Probador. Primera vuelta CAMBIOS: un bus medía 559 px de fila más detalle frente a los 328 visibles con la media hoja (#439). Segunda vuelta APTO: un bus 380 px, con la llegada a la vista; bus + bus 565; tren 379.
  - Se mantienen la media hoja (#439) y «Menos a pie» (#486). Sin «+N min» en el retraso: la app no da cifras de retraso desde el 9/12.
  - Propuestas aparcadas por la congelación: reservar la línea de «Hora de salir pasada» solo cuando haga falta, y el hueco en ordenador.
  - El humo «viaje largo a Oñati» falla de vez en cuando en la batería entera bajo carga. Ejecutado solo, 0 fallos en 8, igual en la rama que en main.

## 23/12/2026 — Vigía de contenedores que avisa por correo (0.105.2, #549)

- **#547 / #549 (0.105.2).** operacion.
  - `plataforma/despliegue/vigia/`: temporizador de systemd cada 5 min, que corre como `as` y está fuera de Docker. Comprueba los servicios permanentes de Compose (en marcha y no `unhealthy`) y que responden `/salud` y la portada.
  - Correo por SMTP, elegido frente al reenvío de ntfy por ser un camino independiente. Las credenciales van en `/etc/mugituz-vigia/vigia.env` (root, 0600) y le llegan con `LoadCredential`. Si hay `AVISOS_NTFY`, avisa también al móvil.
  - 22 pruebas con Docker, web, correo y reloj simulados; «Falla antes del arreglo» en verde (ejecución 51290112891).
  - Sin comprobar hasta que el director lo instale: la unidad real y el envío SMTP.
  - La parte 2 (repositorio privado) se quitó por la decisión del director (#444); queda anotada allí.

## 23/12/2026 — Pantalla propia de Garaiz cuando el servidor no responde (0.105.1, #552)

- **#546 / #552 (0.105.1).** frontend-fichas.
  - `sw.js` mínimo: solo actúa en las navegaciones ante un 5xx, un 52x o la falta de red, y solo guarda `sin-servidor.html`. La versión lleva la huella de la página. No se registra en localhost, así que no afecta a la CI ni a Capacitor.
  - Tres pruebas con un service worker falso; «Falla antes del arreglo» en verde (ejecución 51292749513). Humo con el origen caído simulado (502, 521 y conexión cortada) en tres lenguas.
  - Queda:
    - la primera visita con el servidor caído (Cloudflare, lo decide el director);
    - la pantalla dentro del paquete de Capacitor cuando exista;
    - la propuesta de `"id": "/"` en el manifiesto.

## 23/12/2026 — Al abrir la app, la G de Garaiz mientras carga el mapa (0.105.0, #550)

- **#545 / #550 (0.105.0).** frontend-fichas.
  - SVG en `index.html` antes de cualquier script y sin bibliotecas. Se quita con el fondo pintado y la primera lectura de vehículos; mínimo 700 ms, máximo 4,5 s, y el CSS la quita a los 6 s si el JavaScript no llega. `aria-hidden`.
  - Tiempo hasta ver el mapa, mediana de 8 vueltas en la Raspberry: main 6,32 s, rama 6,30 s. Una primera versión retrasaba 0,6 s y se corrigió animando solo `transform` y `opacity`.
  - Dos pruebas con reloj falso; «Falla antes del arreglo» en verde (ejecución 51290539683). Sin probar en un móvil real.

## 23/12/2026 — Los datos fijos ya no pasan de medianoche ni se guardan dos horas (0.104.5, #551)

- **#548 / #551 (0.104.5).** backend-datos.
  - Fallo encontrado por operacion al revisar las reglas de caché de Cloudflare (#519): `CacheFijas` servía la copia guardada con el `max-age` que tenía al pedirla. Eso alargaba lo «de hoy» hasta casi la 01:00 y lo fijo hasta 2 h (1 h en el mapa más 1 h en Cloudflare).
  - Ahora cada copia sale con el tiempo que le queda, `public, max-age=60, s-maxage=<restante>`. En el último segundo del día no se guarda nada. Los errores siguen con `no-store`.
  - Seis pruebas con reloj simulado; «Falla antes del arreglo» en verde (ejecución 51290808127).
- **Revisión de la caché de Cloudflare (#519), sin PR.**
  - Desde fuera, todo como lo vio el director. Nada de lo guardado depende de la persona.
  - Propuestas al director: purgar tras un despliegue de día, un token solo de purga si quiere que lo haga el guion, guardar unos segundos vehículos, bici y avisos (pendiente de que lo decida) y pasar a 301 la redirección del dominio antiguo.
  - Prueba de carga desde fuera preparada, sin lanzar.
- **Repositorio privado aparcado** por decisión del director (#444, 23/12). Lo que faltaría queda anotado en el issue; #444 cerrado.
- **Nuevas tareas del director (23/12):** #545 (animación de la G al abrir), #546 (pantalla propia de servidor no disponible) y #547 (vigilante de contenedores con aviso por correo).

## 22/12/2026 — Las horas lejanas de Renfe llevan «aprox.» (0.104.4, #544)

- **#537 aprox. / #544 (0.104.4).** frontend-fichas.
  - **Decisión del director** (22/12, por el chat): «aprox.» en vez de franja. La franja promete un intervalo y algún día el tren se saldrá; «aprox.» avisa sin prometer límites.
  - **Decisión del equipo (IA):** umbral de 10 min, solo Renfe, según las cifras de B (#540). Queda en una constante, `APROX` en `carga.js`, para moverla si #527 se aprueba.
  - En euskera, «inguru» detrás de la cifra; pendiente de revisión humana (B6).
  - Tres pruebas; «Falla antes del arreglo» en verde (ejecución 51177621330). Humo a 360×640 en tres lenguas, con datos simulados.
  - Quedan dos cosas:
    - la lista de «Ir» conserva la marca hasta pulsar Actualizar;
    - Media Distancia también la lleva, aunque las cifras de B son de Cercanías.
- **#537 B / #540, sin versión.** El informe del retraso a lo largo de la línea, fusionado.
- **Base de experimentos:** el director reinstaló `mugituz-experimentos` el 22/12 por la noche. Lo comprobé: la copia instalada es igual a la de main y ya filtra `viajes_vistos`.

## 22/12/2026 — Los trenes dicen de cuándo es su dato y dejan de decir «en directo» si es viejo (0.104.3, #543)

- **#537 D / #543 (0.104.3).** frontend-fichas.
  - Usa `edad_s` y `edad_prevision_s` de #542. Por debajo de 60 s, como hasta ahora; desde 60 s, «hace N min» en gris y sin «directo». Renfe pasa a horario a los 2 min en el servidor (#538). Euskotren no caduca: sigue con la edad a la vista.
  - Sin textos nuevos.
  - Tres pruebas en Node; «Falla antes del arreglo» en verde (ejecución 51139047934).
  - El humo se hizo con respuestas reales de producción y las edades añadidas a mano, porque producción aún no daba los campos. Hay que comprobar con datos reales tras el despliegue si Renfe ronda a menudo los 60 s.

## 22/12/2026 — La API dice cuánto hace que llegó el dato de cada tren (0.104.2, #542)

- **#537 D API / #542 (0.104.2).** backend-datos.
  - `edad_s` en los pasos con tiempo real de `/api/plan/parada` (`null` en los de horario) y `edad_prevision_s` en `/api/plan/vehiculos`.
  - Renfe y Euskotren cuentan desde la última lectura en que salió el tren (`viajes_vistos`), no desde el último cambio de la previsión. Euskotren entra en los vistos solo para la edad: no caduca trenes.
  - La trampa de las lecturas sin cambios se descarta con datos. Un contenido idéntico byte a byte quiere decir que el operador no ha generado un fichero nuevo, así que esa edad es real. En 47 lecturas de Renfe hubo 48 versiones distintas.
  - Contrato v1 con campos añadidos y sin migración. El filtro de la base de experimentos (#541) ya cubre la tabla en cualquier esquema.
  - Seis pruebas; «Falla antes del arreglo» en verde (ejecución 51130516189).

## 22/12/2026 — Un tren de Renfe que deja de aparecer ya no sigue «en directo» (0.104.1, #538)

- **#537 C / #538 (0.104.1), orden de la dirección.** backend-datos.
  - Tabla nueva y aditiva `renfe.viajes_vistos` (esquema v2). La v1 no cambia ni un byte y hay prueba de migración desde la v1 con datos.
  - El recolector anota en cada lectura cuándo empieza y cuándo deja de verse cada tren, en la misma transacción que las previsiones.
  - Un tren que lleva más de 2 min sin aparecer, contando desde la última consulta correcta, pasa a horario. El GPS no cuenta como «visto».
  - Tres pruebas sobre PostgreSQL; «Falla antes del arreglo» en verde (ejecución 51110326866).
  - Feed real: 47 lecturas, 12 trenes, 2 desaparecen.
  - Va en el despliegue de las 04:00, justo detrás de la copia verificada, porque cambia la base.
  - Fallo del agente, anotado en su cuaderno: durante unos 6 min leyó los feeds públicos de Renfe dos veces por segundo.
- **#537 C / #541, sin versión.** operacion añade `viajes_vistos` a `COLUMNAS_RESERVADAS` de la base de experimentos, con prueba sobre PostgreSQL. No se aplica hasta que el director reinstale `mugituz-experimentos`.
- **#537 D:** necesita la edad del dato en la API. Primero un PR de backend (`edad_s` desde el último «visto», con cuidado de que una lectura sin cambios también cuente) y después uno de frontend. Umbral propuesto: 60 s.
- **#537 E:** borrador del mensaje a Renfe en el issue; lo envía el director.
- **Lección del maestro:** `pgrep -f "esperar-fusionar.sh N"` dentro de un bucle de espera se encuentra a sí mismo y no termina nunca. Hay que esperar por el log o por el PID.

## 22/12/2026 — Las fichas de parada y estación se actualizan solas (0.104.0, #539)

- **#535 / #539 (0.104.0), orden de la dirección.** frontend-fichas.
  - Diagnóstico: la ficha de parada o estación se pedía una sola vez al abrirla y nada recalculaba la cuenta atrás. La ficha del tren era una foto fija. El bus de Dbus seleccionado sí se actualizaba, con `/api/datos` cada 15 s, el popup rehecho y la petición al volver. «Ir» no se vuelve a pedir solo a propósito.
  - Arreglo: `fichaviva.js`. Vuelve a pedir cada 30 s con la ficha abierta y a la vista, la cuenta atrás de lo que va en directo baja cada 5 s, se pide al momento con `visibilitychange` y `online`, y por encima de 45 s el dato se marca como viejo (el mismo criterio que Cerca). Se actualiza fila a fila, sin parpadeo.
  - Cinco pruebas con reloj simulado; «Falla antes del arreglo» en verde (ejecución 51109065199).
  - Humo con la API real: Dbus, Euskotren, bus seleccionado y pestaña oculta 1 min. Las cuatro comprobaciones del criterio cumplen.
  - Coste para #519: 2 peticiones por minuto por ficha de Dbus (0,7–1,5 KB comprimidas) y 2 por andén en las estaciones.
  - Queda: la lista de una pila de paradas no se refresca sola, y en ordenador el popup no se reencaja si cambian las filas. Tanda sin revisor (#473).
- **#537 B / #540, sin versión.** modelos-investigador. Con 20 días de GPS de la C1, el retraso de Renfe crece por el camino en vez de recuperarse. Copiar el retraso publicado se queda corto lejos de la estación. Un patrón por tramo baja la mediana a 15–30 min de 63 a 41 s y sube el porcentaje a 2 min o menos del 74 al 87 %. No va a producción sin el veredicto del evaluador: el candidato de #527 ya aplica la idea. Franja 8 de 10 por distancia; la propuesta del estratega (franja «15–18 min» desde 10 min) espera la decisión del director en #537.

## 22/12/2026 — El mapa aguanta más gente: datos comprimidos, guardados y un tope propio para «Ir» (0.103.4, #533)

- **#529 / #533 (0.103.4), carga 1–3.** backend-datos:
  - gzip en el JSON del mapa, con el directo serializado como mucho 5 veces por segundo y lo fijo una vez;
  - `Cache-Control` público con ETag en lo fijo y `s-maxage=5` en el directo (solo los 200 y los 304);
  - el fondo sin `Range` se sirve entero;
  - tope de 8 búsquedas simultáneas hacia el planificador.

  Antes de fusionar, operacion midió la referencia con el cable (workflow 51048071495): con unas 200 personas da los mismos tiempos y la misma subida que el wifi, y el límite sigue siendo el núcleo del mapa. Tanda sin revisor (#473). «Falla antes» en verde. Siguiente: el director pone las reglas de Cloudflare tras cargar y repetimos la prueba de carga.

## 22/12/2026 — La app tiene en cuenta los datos guardados por Cloudflare (0.103.3, #534)

- **#531 / #534 (0.103.3), hora del directo con caché.** frontend-mapa resta la cabecera `Age` al instante de llegada de `/api/datos`, para que la regla de Cloudflare de 5 s (propuesta 4 de #519) no atrase los buses. Va sin probador porque no se ve (#473). «Falla antes» en verde. Hasta que esto esté en producción, el director no pone la regla del directo.

## 22/12/2026 — Los autobuses aparecen antes al abrir la app (0.103.2, #532)

- **#528 / #532 (0.103.2), los buses tardaban en dibujarse.** Hallazgo de la prueba de carga. frontend-mapa vio que unos 90 recorridos llegaban al abrir y cada uno repintaba todos los buses. Ahora se agrupan en 100 ms. Midió 10 aperturas sin carga: antes 1,6–6,1 s entre los datos y los buses, después 0,5–1,2 s. Sin cambio visible, así que va sin probador (tanda sin revisor, #473). «Falla antes» en verde. Lección para comun.md: `pgrep -c -f "[c]hrome-headless"` cuenta también las órdenes de otros agentes que llevan ese texto; mejor `pgrep -c chrome`.

## 22/12/2026 — Prueba de carga (#519, PR #526)

- operacion midió cuánta gente aguanta Garaiz. Aguanta bien hasta unas 200 personas a la vez, si no llegan más de unas 40 cada medio minuto. Falla desde unas 250, o con unas 80 de golpe. Cede primero el proceso del mapa (un núcleo, 48 peticiones a la vez); con mucho «Ir», el planificador. Cloudflare sirve 1 de cada 4 peticiones y menos del 10 % de los datos. Se recupera sola. Con llegada en masa, ver los buses pasa de 1,4–8,4 s a 9–19 s. Hallazgo aparte: sin carga, los buses tardan a veces 8 s en dibujarse con los datos ya recibidos. Hubo lentitud breve para usuarios reales en los escalones altos, entre las 09:52 y las 11:05. El guion queda en `plataforma/vigilancia/carga.py` y en el workflow «Prueba de carga». La tarea se paró por error a mitad y la retomó otro agente de operacion con la nota de relevo. Propuestas 0–3 del equipo; 4–8 del director (Cloudflare, cable, Compose, servidor).

## 22/12/2026 — Los trenes de Renfe vuelven a mostrar su retraso (0.103.1, #525)

- **#524 / #525 (0.103.1), Renfe «En hora» en falso.** El director preguntó si Renfe informa de sus retrasos. El evaluador lo midió (ficha E-2026-12-22-R1, PR #523): hasta el 16/12 Renfe informaba bien (58 s de error mediano a 10 min, 80 % a 2 min o menos), pero después dejó de publicar `delay` y nosotros lo leíamos como 0. backend-datos calcula el retraso con la hora publicada menos la programada, y sin dato da `null` («Sin dato de puntualidad»), también en Euskotren. Con el feed del 22/12, 4 de 11 trenes C1 iban con retraso (24, 9, 9 y 4 min) y salían «En hora». Tanda sin revisor (#473). «Falla antes» en verde. Siguiente: previsión propia de Renfe con su GPS (investigador), que según la medición pasaría del 54 % al 82 % a 2 min o menos.

## 22/12/2026 — La app avisa cuando un operador aún no ha publicado sus horarios (0.103.0, #522)

- **#520 fase 1 / #522 (0.103.0), aviso de horarios sin publicar.** backend-datos calcula el último día publicado de cada GTFS por tipo de día y lo convierte en un aviso de `/api/v1/avisos` (`fuente: "garaiz"`, aditivo) desde 7 días antes. Hallazgo de la comprobación: además de los siete urbanos que acaban el 31/12 (#498), Euskotren no trae trenes laborables del 4 al 29/1. Tanda sin revisor (#473). «Falla antes» en verde. El probador lo verá en producción el 25/12, porque con los datos de hoy no sale ningún aviso antes. Pendiente: fase 2 (texto «aún no publicado» en lugar de «Sin servicio»), euskera revisado por una persona y los mensajes a Lurraldebus y Euskotren, que decide el director.

## 22/12/2026 — Fin de la reserva nocturna del evaluador

- La reserva nocturna automática del evaluador (permiso puntual del director del 14/12) terminó su periodo. El guion se desactivó solo y quitó su línea del crontab, y se ha comprobado que la marca ya no está. También se ha retirado la revisión matinal del maestro. Desde ahora el evaluador reserva a mano, como antes.

## 21/12/2026 — Los autobuses aparcados ya no salen en el mapa como si hicieran una línea (0.102.2, #516)

- **#515 / #516 (0.102.2), bus aparcado en el mapa.** El director vio una B1 parada durante días. Era el vehículo 491: Dbus lo seguía emitiendo con la B1 de la madrugada del domingo, más de 32 h de «retraso». backend-datos filtra lo que va a más de 2 h del horario del viaje en el mapa, las fichas y el planificador, con un límite por operador (Renfe y Euskotren sin límite). No se toca el histórico. Tanda sin revisor (#473). «Falla antes» en verde. Pendiente para el evaluador: sus predicciones guardadas siguen viendo los aparcados (`Motor.aparcado`).

## 21/12/2026 — Al elegir la hora o las opciones de ruta, la hoja sube y se ve la lista entera (0.102.1, #512)

frontend-cerca, #511, unos 20 minutos desde la orden hasta el PR con la CI en verde.
- La altura se resuelve solo en CSS, con `:has(...[open])`, sin tocar el estado de la hoja.
- Queda pendiente de validar el redondeo al cuarto de la hora de «Llegada».
- No probado: el selector nativo de hora del iPhone.
- Solo cambia el frontend; ni Compose ni Dockerfile.

## 20/12/2026 — Opciones de ruta y «Llegar a las…» en «Ir» (0.102.0, #505)

frontend-cerca, #503. Decisiones de detalle pendientes de validar por el director:
- se mantienen «+30 min» y «+1 h», y «Llegar a las…» se añade en el mismo desplegable;
- «3 opciones» queda solo para el lector de pantalla;
- el filtro va en su propia línea;
- con llegada, el botón dice «Llegada · Hoy · 12:00»;
- la app no afirma nada que la respuesta no confirme;
- «Mejor ruta» no manda `criterio`;
- las flechas piden un plan por pulsación;
- antes de las 04:00, el corte se hace sin preguntar al servidor.

El euskera nuevo queda pendiente de revisión humana (B6).

Propuestas para el siguiente lote:
- con «Menos distancia a pie», los metros en todas las filas;
- «esa hora ya ha pasado» cuando se pide llegar a una hora pasada;
- ↻ relleno con «Llegar a las…».

## 21/12/2026 — API de opciones de ruta y «llegar a» (#503, PR #504; la versión va con #505)

backend-planificador, por la orden de la dirección #503.
- `/planificar` acepta `criterio=mejor|transbordos|a_pie|llegada`. Cada criterio es un juego de pesos en `criterio.CRITERIOS`, y los filtros de sentido común siguen con los pesos de «mejor».
- `llegada=HH:MM` sirve para «llegar a»: busca la salida más tardía que llega a tiempo, con el corte por minutos y sin salidas anteriores a ahora si la fecha es hoy.
- Antes de las 04:00, `llegada` responde 422; la madrugada con el día anterior queda pendiente.
- «mejor» da exactamente lo de 0.101.0, comprobado viaje a viaje.

Tres vueltas:
- el revisor bloqueó la primera, porque «llegar a» no daba la salida más tardía y había salidas negativas cerca de medianoche;
- el probador pidió cambios en la tercera: segundos frente a minutos, y salidas ya pasadas.

Pendiente de validar por el director: los pesos (transbordo 60 min, andar ×6) y el tope de 3 h hacia atrás.

## 20/12/2026 — El correo de contacto pasa a ser kaixo@garaiz.eus (0.101.2, #509)

Orden #506, en tres PR por zonas:
- frontend-fichas, #509: Información y prueba de regresión;
- lanzamiento, #507: el correo de soporte de las fichas de tienda;
- operacion: `LICENSE` y la revisión de avisos y despliegue.

La historia de Git no se reescribe. En `docs/premios/` no aparecía. Para el director: la URL de soporte de las tiendas, y si las cuentas de Apple y Google usan el correo personal (son cuentas, no se tocan).

## 20/12/2026 — El aviso de festivo también en la ficha de parada y en «Ir» (0.101.1, #502)

backend-datos, #494, Q45 punto 2. Solo cambia `plataforma/planificador/api.py`. El frontal ya leía el campo desde #501, así que no hizo falta PR de frontend.

Queda abierto en Q45:
- los búhos de madrugada llevan el aviso del día de la red y no del suyo (caso menor);
- la vigilancia de la caducidad de los GTFS (#498);
- el aviso de que falta el año siguiente en `FESTIVOS`.

Propuestas del probador para frontend, que no bloquean:
- en «Ir», el aviso en caja amarilla encima de las opciones;
- el color de la placa del BU08, que no coincide entre «Ir» y las fichas;
- la fila del 9 sin hora de paso en casa → Parte Vieja del 25.

## 20/12/2026 — «Ir» elige como una persona: llegar pronto, andar poco y pocos transbordos (0.101.0, #499)

backend-planificador, #491 fase 2. La fase 1 tuvo una propuesta con objeciones del revisor; la v2 la aprobó y el director aceptó sus cuatro preguntas.

En la fase 2:
- primera vuelta BLOQUEADA, por los rodeos de cerca y lejos juntos;
- segunda vuelta APROBADA.

Decisión del equipo (IA): quitar los rodeos solo por grupos y no aplicar además «nunca quitar lo más barato», porque esto último empeoraba el viaje 6 frente a Maps.

Nuevo en la API (aditivo): `siguientes` (salidas siguientes del mismo recorrido). Frontend lo pintará en otro PR.

Propuestas del probador, para el siguiente lote:
- un margen mínimo de transbordo, mayor de noche y entre operadores (casa → Zurriola 22:40 con enlaces de 1–2 min; Alegia → Ordizia con 1 min en Tolosa);
- etiquetas: «Equilibrada» que no es verdad y «Sin transbordo».

Siguen #497 (los fallos vistos con MOTIS) y el parche de `servicio_estimado` en `api.py` de backend-datos.

## 20/12/2026 — Aviso de que el horario de festivo es una estimación (0.100.3, #501)

frontend-fichas, #500. El aviso reutiliza la caja amarilla del día y no toca `estilo.css`. El código ya lee el campo en `/parada` y `/planificar`, pero no se verá hasta que backend añada el campo en `api.py` después de #491 (parche de backend-datos preparado). Una vuelta de revisor y una de probador. Propuestas del probador para el estratega, que no bloquean:
- «Hoy es festivo…» en la ficha, porque con otro día elegido en Horarios confunde;
- una frase más llana, como «Usamos el horario de domingo».

Euskera pendiente de revisión humana (B6).

## 20/12/2026 — En Navidad, Año Nuevo y Reyes, horario de festivo y no de laborable (0.100.2, #495)

backend-datos, issue #494, aviso grave del probador en #489.

- La regla de qué servicios valen cada día está ahora en un solo sitio (`plataforma/red_de_transporte/festivos.py`), que usan la red de «Ir» y `GtfsEstatico`.
- Los datos abiertos de Euskadi de 2027 no traen el 1/11, y el revisor lo vio contrastando con el RD 2001/1983. Ahora una prueba fija 13 fiestas por año.
- El revisor registra los riesgos abiertos en Q45:
  - siete GTFS caducan el 31/12 (#498);
  - el calendario se mantiene a mano;
  - el campo todavía no sale en `/parada` ni en `/planificar`, porque `api.py` lo tiene #491 (parche preparado).
- El probador propone avisar en la pantalla antes del 25/12. Se encarga a frontend.
- Dato del operador que hay que vigilar: la E1 de Euskotren no tiene viajes del 4 al 7/1 en el GTFS del 19/12.
- Dos vueltas de revisor y una de probador.

## 20/12/2026 — MOTIS como segunda opinión de «Ir» (interno, #492, PR #496)

operacion, por orden de la dirección #492. MOTIS v2.11.4 (MIT) queda instalado en la Raspberry como herramienta de pruebas:
- huella sha256 fija;
- solo escucha en 127.0.0.1;
- tope de 2 GB, sin swap y con la prioridad más baja;
- se enciende solo durante las pruebas;
- usa los mismos datos que «Ir».

`plataforma/despliegue/experimentos/motis/comparar.py` compara viajes leídos de un fichero.

Primera pasada, con 404 viajes:
- 72 con alguna discrepancia, y solo una en los 30 de Maps;
- la mejor llegada coincide en 235 de 365;
- nuestra primera opción anda menos en 190.

Los fallos nuestros quedan en #497. Dos vueltas de revisor: la primera bloqueó, entre otras cosas, por un punto privado en una prueba. Se rehízo la rama sin él y se anotó en el cuaderno de operacion. No sube versión porque no cambia lo que se despliega.

## 20/12/2026 — Información sin «Cuánto acertamos» y textos sin dos puntos (0.100.1, #490)

frontend-fichas, orden #444 (dato del 20/12). Cambian 74 frases en castellano, 67 en euskera y 68 en inglés, y la tabla está en el PR #490. La cifra que se quita («8 de cada 10», el 82 % de la evaluación del 30/11/2026 con 592.005 llegadas) queda guardada en `docs/premios/precision-informacion.md` para la memoria. Para el director: las fichas de tienda (`docs/lanzamiento/fichas-borrador.md`) usan esa frase en ES, EU y EN, y la captura 8 enseña el bloque quitado. Lo decide él. El euskera nuevo queda pendiente de revisión humana (B6).

## 20/12/2026 — «Ir» manda andar lo menos posible (0.100.0, #487)

Orden #486, hecha el mismo domingo por backend-planificador (#488) y frontend-cerca (#487). El revisor bloqueó cuatro veces el #488 y tres el #487, y el probador pidió cambios una vez. Por qué:
- la primera regla elegía por «andar equivalente» y la distancia «cerca» no influía;
- una cifra de la muestra medía la regla con la propia regla y salía 0 por construcción;
- el filtro de dominadas, al usar equivalencias, deshacía los niveles. Ahora dominar es «peor en todo».
Todo queda en los cuadernos, y se aplicó la regla de las dos vueltas: la regla exacta la fijó el maestro.
El revisor aceptó dos desviaciones de la regla literal del director: el directo y el transbordo desde cerca se comparan contando el transbordo como 9 min a pie, y la cercana solo con un transbordo como mucho y hasta 30 min después.
Decisiones del equipo (IA), pendientes de que las valide el director:
- AHORRO_POR_MIN_ANDADO = 0,75: con él salen el 8 alcanzado de Zurriola y el 31 de Aiete, y no sale el 14 desde Ulia;
- «Sale ya» solo si sale en 2 min o menos; si no, «Sale antes»;
- la etiqueta «Llega antes» o «Equilibrada» cuando la primera no es la que menos anda.
Queda:
- la muestra se hizo sin tiempo real y sin el grafo de calles;
- unas dos de cada tres búsquedas dan una sola opción;
- «sale_ya» casi igual no vuelve a comprobar los 5 min (tarea aparte).

## 19/12/2026 — Una sola regla para «Hoy», «Mañana» y «(+1 día)» (0.99.3, #483)

frontend-fichas, orden #480. Causa de la fila de días: «Hoy» y «Mañana» se ponían a los dos primeros de la lista del servidor, y la caché de hoy no llevaba fecha, así que la respuesta de antes de medianoche seguía después. Decisión del equipo (IA): el umbral de 6 h para «(+1 día)». Queda: con Horarios abierto al cruzar la medianoche no se repinta hasta la siguiente interacción.

## 19/12/2026 — Los horarios de línea van por el día del reloj (0.99.2, #482)

backend-planificador, orden #480. Lo de la T1 (los trenes de 03:04 a 06:34 que desaparecían al pasar de las 00:02 a las 00:03) era sobre todo del navegador, que guardaba «hoy» sin fecha: lo arregla #483. Aquí se añade la regla de día del reloj, el campo `hoy` en /api/v1/horario y `horarios.VERSION` 2. Hallazgo para el director: Lurraldebus y los urbanos publican el 25/12, el 1/1 y el 6/1 como laborables, y siete de ellos acaban su calendario el 31/12. Corrección a la entrada de 0.99.1: el riesgo de una previsión con 24 h de error en los viajes de las 00:00 de Dbus (Q44, punto b) sigue **sin comprobar**; no se ha medido si salen en `posiciones` y `previsiones`.

## 19/12/2026 — A medianoche, la ficha de parada enseña los búhos y el último bus (0.99.1, #481)

backend-datos, orden #480 (noche con revisor y probador). Pasaba desde el primer commit (27/11, 35ba2f3). Revisor 1 abrió Q44: la regla «arranque antes de las 00:01 = 24:00» sale de leer los datos de Dbus del 19/12; el riesgo de previsión con 24 h de error no se da (Dbus no publica en tiempo real los viajes de las 00:00). Al mirarlo salió otro fallo, anterior y de la zona de modelos: los viajes de las 23:30–23:55 reciben la fecha del día siguiente tras medianoche y su retraso sale con −24 h (#484, para que lo marque el director).

## 19/12/2026 — Tanda 1: subir y bajar en la parada más cercana, pestaña «Ir» y pantallas (0.99.0, #472)

Primera tanda del régimen sin revisor (#472, #473), con tres carriles y un agente cada uno. Servidor, backend-planificador: #474 (PR #476). Pantallas, frontend: #468, #439, #471, #444, «Ir» y el redondeo (PR #477). Tiendas y premios, lanzamiento: fichas y formularios en borrador (PR #475) y la memoria nueva en `docs/premios/memoria-borrador-tanda1.md`. Cada PR entró en `maestro/tanda-1` con la CI en verde y la tanda pasa a main para el despliegue de las 04:00. Decisión del director: «Cerca» pasa a «Ir». No entran #462 (parado: pide la valoración del estratega y cambia lo que se ve) ni el empaquetado de Android (no hay proyecto Capacitor ni SDK, y la Raspberry es ARM). Hallazgo de lanzamiento: Privacidad decía «unos 10 m» y el viaje mandaba ~1 m; arreglado en esta tanda.

## 19/12/2026 — En la repetición, el marcador ya no tapa el bus que sigues (0.98.28, #469)

frontend-mapa, una vuelta más el ajuste del humo de ⌖ al juntar #467. Decisión del equipo (IA): el marcador desplegado no cuenta como algo que tapa (a 360 px llega a y=533 de 640). Queda un hueco que no bloquea: entre 601 y 899 px (tableta en vertical) el marcador ocupa menos del 60 % del ancho y aún puede tapar un bus en la mitad izquierda; el probador propone que cuente siempre o que ocupe el 75 % en ese rango.

## 19/12/2026 — En Cerca sin permiso de ubicación, un solo aviso que responde al toque (0.98.27, #467)

frontend-cerca-2, tres vueltas. Revisor 2 bloqueó la 1 porque la CI estaba en rojo: dos humos (`comprobar_mensajes_391` y `comprobar_chincheta`) esperaban el texto o la nota viejos. Lección en el cuaderno: al cambiar una clave, buscarla en humo.py y tests/. El probador pidió CAMBIOS en la 2: llevar el foco al aviso no es una respuesta visible, porque con el dedo no hay anillo; ahora se resalta 1,2 s. Fuera de este PR, en #468: la píldora sigue diciendo «Activar ubicación» con el permiso denegado y el asa no recoge la hoja de Cerca. Con esto queda todo lo de #446 en main.

## 19/12/2026 — La franja de la repetición separa lo grabado de lo de ahora (0.98.26, #465)

frontend-fichas, cuatro vueltas, propuesta del probador de #445. Revisor 3: la 1 la bloqueó porque la medida de líneas dividía entre `line-height` y con «normal» daba NaN, que pasaba en verde; la 3, porque el lector oía «(×10)Horas» pegado. El probador pidió en la 2 cortar siempre en el «·». Lecciones en el cuaderno de fichas: medir lo pintado con `Range.getClientRects()`, toda medida no numérica es fallo, y comprobar con `aria_snapshot()` lo que oye el lector. El euskera («lr.») queda pendiente de revisión humana (B6). Propuesta ajena: a 320 px la cabecera solo muestra la «g» del logo.

## 19/12/2026 — Con el teclado, el mapa explica cómo moverse (0.98.25, #466)

frontend-mapa, tres vueltas, propuesta del probador de #440. El revisor 1 bloqueó la 1 (en el ordenador tapaba la píldora de Seguir y, a 900 px, el panel de Cerca) y la 2 (a 900 px tapaba el vehículo seguido): eran problemas distintos, así que no se aplicó la regla de las dos vueltas. Ahora la ayuda busca un hueco libre en el mapa visible. Propuestas del probador para otra tarea: que se vaya con la primera tecla o a los pocos segundos, que en el móvil no tape tu posición ni el recorrido, un texto más corto en el móvil y que lo tapado no salga del orden del Tab.

## 19/12/2026 — Con la ubicación aproximada, ya no damos tiempos inventados (0.98.24, #447)

frontend-cerca-1, tres vueltas. La 2 la bloqueó el revisor: `salidaPasada` comparaba con la salida de casa inventada y tachaba opciones que sí daban tiempo. En la 3, el probador vio que con la ubicación aproximada la tercera opción quedaba bajo la barra; el aviso pasa a una fila con «Afinar» y el sitio sale del mapa (133 px a 360×640, aceptable según el probador, parecido a otras apps). Decisiones del equipo (IA): «Afinar» abre Origen con el foco, como en Cerca; el origen plegado dice «≈ Tu zona». Propuestas que quedan: con letra grande en euskera el origen plegado se corta («≈ Inguruan» cabría) y con letra grande no caben las tres opciones a 360×640, con o sin este PR. Pendiente: borrar las dos claves viejas de i18n.

## 19/12/2026 — La repetición dice qué es grabación y qué es de ahora (0.98.23, #445)

frontend-fichas, cuatro vueltas. La 1 la bloqueó el revisor (`globalThis.idioma` no existe en el navegador). Tras la 2, el autor descubrió que en la repetición todo `/api/plan/*` viene del planificador de ahora, y rotular esas horas como «grabación» era falso. Decisión del equipo (IA), opción (a): «grabación» solo en lo grabado y una aclaración en la franja (vuelta 3); la píldora pierde la hora, que era de ahora (vuelta 4). Pendiente: mejorar el texto de la franja (empezar por la separación y no llamar «ahora» al reloj de la grabación), #462 (que el planificador sirva la grabación, para el estratega) y #464 (el marcador tapa el bus seguido). Se cierra #459 con esta opción. Lección para comun.md: editar un guion de cola mientras corre no lo para; hay que cortar el proceso.

## 19/12/2026 — Con el teclado, el foco ya no cae en marcas escondidas del mapa (0.98.22, #440)

frontend-mapa-1, cuatro vueltas. La 2 acotó cuándo se repasa, pero el probador midió 225 ms por Tab dentro del mapa: cinco `elementFromPoint` por marca. La 3 decide qué está tapado con cuentas (`marcasTapadas`, rejilla), de 859 a 6 ms. La 4 añade un margen de ±2 px en el centro, porque el navegador ya ve tapado un punto a menos de 0,5 px de un borde. Propuesta abierta: un texto «usa las flechas y + para acercarte» (a zoom 14 en el móvil no se llega a ninguna marca con Tab).

## 19/12/2026 — El destino ya no se corta en los resultados (0.98.21, #453)

frontend-cerca-1. El revisor bloqueó la vuelta 1: `nombreCorto` quitaba el municipio y confundía la estación de Anoeta con el pueblo, o dejaba «Geltokia» a secas. La vuelta 2 solo quita el municipio repetido al principio. Probado en conjunto con #447.

## 19/12/2026 — La pantalla ya no se queda subida (0.98.20, #463)

frontend-fichas. La causa no era la página sino `.app`: las capas del mapa sobresalen y, con `overflow: hidden`, un foco podía desplazarlo según el momento. `overflow: clip` lo impide. Queda acotar `comprobar_app_quieta` a menos de 900 px y el trabajo de humo con texto grande en la CI (operacion, #461).

## 19/12/2026 — Seguir ya no mueve la lista al cerrar con texto grande (0.98.19, #460)

frontend-mapa-1. El fallo era de la app (`focus()` sin `preventScroll` en la rama de Cerca de `cerrar()`), no del redondeo de la comprobación. La CI no lo veía porque no tiene humo con texto grande: va a #461 junto con otro fallo de texto grande que ya estaba en main.

## 19/12/2026 — Escape o Atrás cierran la bienvenida como «ahora no» (0.98.18, #457)

Decisión del equipo (IA) tras el APTO de #452, hecha por frontend-cerca-2. Falta probar el botón Atrás en la app de Android real.

## 19/12/2026 — Información explica el ≈ de los trenes (0.98.17, #456)

Propuestas del probador en #448 y #449, hechas por frontend-fichas. El párrafo de los ODS sigue esperando al director.

## 19/12/2026 — Favoritos que se entienden (0.98.16, #454)

frontend-fichas. Lleva dentro #331 (favoritos del dispositivo). El fallo del humo de Seguir con texto grande ya existía en main: va a #458.

## 19/12/2026 — El humo del viaje junto a la costa mira que nada tape salida y destino (#455)

Idea del revisor de #451: `comprobar_viaje_costa` exige además que ni la píldora, ni la «i», ni la hoja tapen ● y ■
(`elementFromPoint` en cinco puntos). El revisor lo repitió contra un frontal que no aparta los botones (falla en las
cuatro ventanas de iPhone) y con el del PR (32 de 32 bien). No cambia la app ni la versión.

## 19/12/2026 — Bienvenida clara (0.98.15, #452, #446)

frontend-cerca-2. El revisor bloqueó la vuelta 1: el `inert` de la bienvenida chocaba con el de `hoja.js` (#430) al
cruzar los 900 px y el diálogo dejaba de ser modal. La vuelta 2 usa `<dialog>.showModal()`, e `inert` vuelve a tener
un solo dueño. El probador da APTO, pero ve que Escape la cierra a la primera si no se ha tocado nada (protección de
Chromium) y entonces no se guarda nada. Decisión del equipo (IA): Escape y atrás la cierran siempre como «ahora no»
(se ve todo, no se guarda, se vuelve a preguntar) y el foco va al mapa; va en un PR pequeño de frontend-cerca-2.

## 19/12/2026 — Información útil (0.98.14, #449, #444 punto 3)

El revisor bloqueó la primera vuelta: al borrar la declaración se perdía la única prueba que obligaba al humo a pasar
axe, y la cifra quedaba escrita a mano. En la segunda, el control pasa a `TestHumoAccesibilidad` y la frase se ata al
JSON del evaluador (con 76 % falla). La frase pasa a «como mucho», que es lo que se mide. Probador APTO; propone dar
sitio propio a la frase y explicar el «≈». El párrafo de los ODS (habla al jurado) queda para el director.

## 19/12/2026 — Fuera «Posición estimada» (0.98.13, #448, #444 punto 2)

frontend-mapa-2 quita la leyenda de trenes que el director leyó como aviso de su ubicación. Revisor APROBADO a la
primera, probador APTO. El probador propone explicar el «≈» en la frase de la ficha y en Información: va a
frontend-fichas detrás de Favoritos.

## 19/12/2026 — Prueba del viaje del director junto a la costa (#451, #444 punto 1)

El fallo de Txara II → Pasai San Pedro (la franja visible solo enseñaba el mar) tenía la misma causa que #431 y quedó
arreglado en 0.98.12 (#435). #451 añade el humo con un viaje equivalente, sin ubicación, a 393×659, 390×664, 375×553 y
360×640 en es, eu y en: con el código anterior a #435 falla en 24 de 24 comprobaciones (repetido por el revisor) y con
main pasa. Por debajo de 600 px de alto basta con que salida y destino se vean enteros. No sube versión: no cambia la
app. Sin WebKit en la Raspberry, «iPhone» es su ventana en Chromium. #439 (viaje largo a Oñati) sigue abierto.

## 19/12/2026 — El detalle que sale de Información se guarda para los premios (#444)

La orden #444 deja Información con lo útil. El método de accesibilidad, la lista de lo que falta y el bloque de
precisión pasan tal cual a `docs/premios/informacion-quitado-444.md`, porque la memoria los cita (axe y precisión
publicada, #316). La app conserva una frase de precisión (82 % con menos de 2 min, #404) y el contacto de accesibilidad.

## 19/12/2026 — El viaje se reencuadra cuando la hoja crece (0.98.12, #435)

- **Qué:** frontend-mapa, #431. `margenesVerticales` y un encuadre cuando la hoja se queda quieta: de 23 encuadres a 2–4.
- **Vuelta 2 por la CI:** bajar la hoja escondía las opciones (#387).
- **Revisor:** APROBADO.
- **Probador:** APTO. Avisa de que el viaje largo a 360 corta la primera opción, algo que ya pasaba en main desde #421 (issue aparte).

## 19/12/2026 — Pasos de ubicación según el navegador (0.98.11, #442)

- **Qué:** frontend-cerca, #425. Módulo nuevo `pasosubicacion.js`; el iPad que se presenta como Mac se reconoce por el número de toques.
- **Revisor:**
  - Vuelta 1, APROBADO con propuestas: el «aA» oculto en iOS 26, Mac Safari y Android incompleto.
  - Vuelta 2, APROBADO con las tres recogidas.
- **Para el director:** el iPhone no tiene interfaz en euskera, así que los pasos en eu nombran menús que se verán en castellano o en inglés.

## 19/12/2026 — `inert` detrás de lo abierto (0.98.10, #430)

- **Qué:** frontend-fichas, punto 1 de lo que falta para cerrar #306. Focos tapados a 360: de 13 a 0 en Líneas y de 26 a 0 en Favoritos.
- **Revisor:** APROBADO. **Probador:** APTO.
- **Falta:** el punto 2 (marcas del mapa, frontend-mapa) y el 3 (humo desde el principio del documento).

## 19/12/2026 — El aviso de ubicación se cierra al tocar fuera (0.98.9, #432)

- **Qué:** frontend-fichas. Era el punto 1 del repaso como usuario nuevo (#415, punto 7).
- **Origen:** no era una regresión de #423. El revisor lo comprobó en el merge de #418, y la nota venía de #349.
- **Revisor:** APROBADO.
- **Probador:** APTO.

## 19/12/2026 — `filaEntera` contra la cabecera fija (0.98.8, #428)

- **Qué:** frontend-mapa, una línea en `seguir.js`. Va detrás de #426.
- **Revisor:** APROBADO. El probador le dio APTO en el conjunto con #426.

## 19/12/2026 — Cabecera de la ficha y foco (0.98.7, #426)

- **Qué:** frontend-mapa. Cuatro vueltas:
  - vuelta 1, revisor: filas tapadas al subir con Shift+Tab;
  - vuelta 2, probador: la ficha corta con la cabecera abajo;
  - vuelta 3, probador: media ✕ tapada;
  - vuelta 4: APTO, probado en conjunto con #428.
- **Lección (cuaderno):** lo fijo solo cuando la ventana desplaza, y no puede tapar lo que ya flotaba encima. Probar el caso largo y el corto.

## 19/12/2026 — Catálogo i18n partido (0.98.6, #433)

- **Qué:** frontend-fichas, #424. `i18n.js` queda con el motor, e `i18n-eu.js` e `i18n-en.js` llevan los diccionarios.
- **Comparación:** 388 claves por lengua, sin diferencias, comprobado por el autor y por el revisor con guiones distintos.
- **Revisor:** APROBADO.
- **Desbloquea:** #317 (etiqueta «Grabación»), Favoritos del dispositivo (#331) y los textos de #368 y #425.

## 19/12/2026 — Zona aproximada sin cifras falsas (0.98.5, #434)

- **Qué:** frontend-cerca, #368 punto 1 sin los textos nuevos (esperan a #424); el punto 8 ya estaba bien.
- **Revisor:**
  - Vuelta 1, BLOQUEADO: ir andando seguía diciendo «llegas {h}», y restando se recuperaba la duración escondida.
  - Vuelta 2, APROBADO. Abre el Q43: «Sal a las» y la duración con zona aproximada, para el estratega.
- **Probador:** APTO. Propuesta: con zona aproximada, «6 min a pie» es solo el último tramo y se lee como el total.

## 19/12/2026 — El humo de la CI, en 9 trabajos paralelos (#437, sin versión)

- **Problema:** el humo del frontend tardaba unos 24 min y su tope era de 25. En #434 lo superó dos veces seguidas y «Calidad obligatoria» salió en rojo sin ningún fallo real (#436).
- **Qué:** operacion lo reparte en una matriz de 3 lenguas por 3 pasadas, con un tope de 20 min por trabajo. Se ejecutan las mismas 152 comprobaciones, contadas línea a línea.
- **Resultado:** el humo baja de 23 min 47 s a unos 8 min. Una prueba nueva obliga a que la matriz coincida con `--modo todos`.
- **Lección del maestro:** vigilar la duración de los trabajos de la CI antes de que choquen con su tope. Cada PR de frontend añadía comprobaciones al humo y nadie miraba el total.

## 19/12/2026 — Foco no tapado: medido y declarado (0.98.4, #416)

- **Qué:** frontend-fichas, sobre #306 (WCAG 2.4.11). El PR ya no cierra #306.
- **Probador:**
  - Vuelta 2, CAMBIOS: el foco sí acababa detrás de las pantallas abiertas y de los paneles.
  - Vuelta 3, APTO: la salida elegida es declarar el «(pendiente)» y medir solo dentro de cada pantalla.
- **Siguiente:** #430 (`inert` detrás de lo abierto) es el punto 1 de lo que falta. Los puntos 2 (marcas del mapa, frontend-mapa) y 3 (humo desde el principio del documento) siguen abiertos.

## 19/12/2026 — Encuadre del viaje con los botones flotantes (0.98.3, #427)

- **Qué:** frontend-mapa, #391 PR4. `apartarBotones` clasifica cada botón por su centro y no por su borde.
- **Antes:** en eu a 360 sin ubicación, la píldora recibía un margen de 362 px en un mapa de 360.
- **Revisor:** APROBADO. Midió también Texto grande.
- **Probador:** APTO. Deja una propuesta que no bloquea: a 360, al desplegar una opción, el mapa no vuelve a encuadrar cuando la hoja crece. Ya pasaba en main.

## 19/12/2026 — Salida y destino distintos (0.98.2, #421)

- **Qué:** frontend-cerca, #410 punto 3. Va después de #420.
- **Revisor:**
  - Vuelta 1, BLOQUEADO: axe `serious color-contrast` en los vehículos atenuados. Al pasar los extremos a `divIcon` desapareció el SVG que los tapaba.
  - Vuelta 2, APROBADO: CSS sin rebajar axe.
- **Probador:** APTO. Deja tres propuestas: el ● de la salida se confunde con el punto azul de la ubicación, el destino queda bajo la hoja a 360 (#431) y «Hemendik irtengo naiz» ocupa dos líneas.

## 19/12/2026 — «Cómo instalarla» (0.98.1, #417; entró numerada 0.97.1 por error y se corrige aquí)

- **Qué:** frontend-fichas, parte de #331 (premios).
- **Probador:**
  - Vuelta 2, CAMBIOS: en iOS 26, Safari esconde Compartir dentro del menú «⋯».
  - Vuelta 3, APTO.
- **Pendiente:** confirmarlo en un iPhone real, que no se ha visto en uno.
- **Revisor:** APROBADO.

## 19/12/2026 — «Elegir en el mapa» en origen y destino (0.98.0, #420, orden #410)

- **Qué:** frontend-cerca, puntos 1 y 2 de la orden #410. Es la forma Uber que eligió el director.
- **Revisor (segunda instancia):** APROBADO.
- **Probador:** APTO. Dos toques desde «A dónde» en los seis casos.
- **Propuestas al estratega:**
  - «No lo encontramos» sin borde de campo;
  - el foco a «Desde dónde» al confirmar el destino sin ubicación.
- **Pendiente:** el punto 3 (chinchetas distintas) va en #421; el punto 4 (buscador) es una propuesta para el director.

## 19/12/2026 — Rótulo de grabación en la repetición (0.97.0, #419)

- **Qué:** frontend-mapa, parte del frontal de #317 (premios c2).
- **Pendiente:** el enlace público a la repetición espera al director, porque es exposición pública (#317, `espera-director`).
- **Revisor:**
  - Vuelta 1, BLOQUEADO: la franja quedaba tapada en Cerca y a 900 px.
  - Vuelta 2, APROBADO: la franja pasa a ser una banda entre la cabecera y el mapa.
- **Probador:** APTO.
- **Proceso:** el probador avisa de que `pgrep -fc` puede contar la orden de otra terminal. Es más fiable `ps -eo comm | grep -c '^chrome-headless'`.

## 19/12/2026 — Ubicación recordada al abrir (0.96.1, #423, orden #422)

- **Causa:** desde #361 (17/12), al abrir solo se pedía la posición si `navigator.permissions` decía `granted`, y Safari de iOS contesta `prompt` en cada visita. No era lo guardado (#327).
- **Arreglo:** frontend-cerca guarda una marca con la primera posición real y siembra la marca a quien ya tenía el modo «gps». Con `denied` o el error 1 se olvida.
- **Revisor (segunda instancia):**
  - Vuelta 1, BLOQUEADO: choques con main.
  - Siembra añadida por decisión del maestro, porque era el caso del director.
  - Vuelta 2, APROBADO.
- **Probador:** APTO, simulando Safari de iOS.
- **Siguiente:** los pasos para la ubicación denegada dicen «candado», que Safari de iOS no tiene. Va en un issue aparte.
- **Pendiente:** lo valida el director en su iPhone.

## 18/12/2026 — Tren con GPS o estimado, a la vista (0.96.0, #418)

- **Qué:** frontend-mapa, pieza 6 del plan de premios (#331): sostiene a1 (transparencia) y d3 (adecuación de los datos). Se decide solo por `fuente === 'gps'`.
- **Revisor (segunda instancia):** APROBADO.
- **Probador:** APTO.
- **Propuestas:**
  - muestras de la leyenda como placas pequeñas en gris;
  - explicar «estimada» al tocarla.

## 18/12/2026 — El viaje se conserva al volver a Cerca (0.95.0, #414)

- **Qué:** frontend-cerca cierra #413, encontrado por el probador en #411. Al salir de Cerca, el viaje se aparta y se retoma al volver. El encuadre pasa a `encuadreviaje.js`, porque `planifica.js` estaba en su tope de líneas.
- **Revisor:**
  - Vuelta 1, BLOQUEADO: la comprobación nueva exigía la hoja arriba.
  - Decisión del maestro: al volver se conserva también el desplazamiento.
  - Vuelta 2, APROBADO.
- **Probador:** APTO.
- **Propuestas al estratega:**
  - una píldora «Viaje a … ›» en el Mapa;
  - volver a «Salir ahora» después del ✕.

## 18/12/2026 — Ficha de parada suelta con tope de alto (0.94.4, #412)

- **Qué:** frontend-mapa cierra #405, que encontró el revisor de #398 en main. Tope del 60 % del mapa y `?parada=` sin zoom animado.
- **Revisor (segunda instancia):** APROBADO.
- **Probador:** APTO, dentro del conjunto #409 + #412. Propone, sin bloquear, que la cabecera de la ventana (nombre, ★ y ✕) se quede fija al desplazar.

## 18/12/2026 — Halo de la parada y fuera el aviso de zoom (0.94.3, #409)

- **Qué:** frontend-mapa (#391). El aviso «Acerca el mapa» se quita por decisión del director.
  - Se retira `TestAvisoZoomNoTapaActivar368`, porque solo medía el CSS del aviso; la sustituye `comprobar_sin_aviso_zoom`.
- **Revisor (segunda instancia):** APROBADO en las vueltas 1 y 2.
- **Probador:**
  - CAMBIOS: con `?parada=` a 360, el zoom animado deshacía `dejarVisible`.
  - APTO en la vuelta 2.
- **Proceso:** al fusionar #407 con el borrado de rama, GitHub cerró #408, que estaba apilado encima. Lo reabrió frontend-mapa. Regla: antes de fusionar, la base del PR de encima pasa a main.

## 18/12/2026 — Idioma en Cerca con el viaje a la vista (0.94.2, #411, orden #400)

- **Qué:** frontend-cerca repinta en `garaiz:idioma` lo que pintan `origendestino.js` y `planifica.js`.
  - Arregla un fallo real: la guarda de #361 tomaba el «Ubicación actual» viejo como texto escrito y anulaba el origen.
- **Revisor:** APROBADO.
- **Probador:** APTO.
  - Encontró que volver a Cerca desde otra pestaña pierde el viaje, también en main.
  - Se abre #413, que va antes de los PR de #410 porque el director cambia el idioma desde Info.

## 18/12/2026 — Ficha a 900 px con el panel abierto (0.94.1, #408)

- **Qué:** frontend-mapa (Q42). El humo nuevo es `comprobar_ficha_con_panel`.
- **Revisor:** APROBADO; la junta con #407 la revisó la segunda instancia.
- **Probador:** APTO, dentro del conjunto 407→409.

## 18/12/2026 — «Cómo de bien acertamos» en Información (0.94.0, #404)

- **Qué:** frontend-fichas publica `precision-publica.json`, copia exacta de la medición del evaluador, en una sección de Info.
- **Revisor (segunda instancia):** APROBADO en la vuelta 2; sigue APROBADO en la vuelta 3.
- **Probador:**
  - Vuelta 2, CAMBIOS: en eu con Texto grande a 360, la tabla desplazaba de lado la vista.
  - Vuelta 3, APTO: la tabla va en una caja con `overflow-x: auto` y las cabeceras parten línea.
  - Se añade el humo `comprobar_precision_ancho`.
- **Propuestas al estratega:**
  - decir las cifras como «X de cada 10»;
  - «unos 2 millones»;
  - una cabecera común «Asmatzeak».
- **Pendiente:** revisión humana del euskera (B6).

## 18/12/2026 — Cerca enseña el bus de la línea (0.93.0, #407)

- **Qué:** frontend-mapa (#391 C1).
- **Revisor:**
  - Vuelta 1, BLOQUEADO: con minutos en directo y sin posición, la píldora decía «horario», el mismo caso que ya se había arreglado en la ficha en #398.
  - Vuelta 2, APROBADO: `seguimientoDeLi` es común a la ficha y a Cerca.
- **Probador:** APTO, dentro del conjunto 407→409. #409 vuelve con CAMBIOS por `?parada=` a 360.
- **Tarea aparte:** que `cerca.js` ponga `data-directo` y se quite la deducción por `.min.prog`.

## 18/12/2026 — Mapa y Cerca sin mensajes secundarios (0.92.2, #406)

- **Qué:** frontend-cerca, #391 parte B. El PR lleva la tabla de lo que se quita y lo que queda.
- **Revisor:**
  - Vuelta 1, BLOQUEADO: ⌖ seguía ocupado unos 20 s después de que el navegador contestara, y `aria-busy` no se anuncia.
  - Vuelta 2, APROBADO: hay una región viva solo para el lector.
  - Mismo agente de principio a fin.
- **Probador:** APTO. Propone, sin bloquear, que la píldora diga «Buscando…» mientras busca y quitar la franja de 45 px del ordenador; las dos van al estratega.

## 18/12/2026 — Cambio de idioma sin recarga (0.92.1, #403, orden #400)

- **Qué:** frontend-fichas sustituye el `location.reload()` de `cambiarIdioma` por un cambio en caliente con el evento `garaiz:idioma`.
- **Revisor (segunda instancia):** BLOQUEADO en la vuelta 1, porque quedaban en castellano los créditos de Leaflet y «Sin resultados». APROBADO en la vuelta 2. Mismo agente de principio a fin.
- **Probador:** APTO, con 40 cambios de idioma a 360 y a 1280 sin ninguna recarga.
- **Pendiente:**
  - frontend-cerca hará que escuchen el evento «Ubicación actual» y los resultados del planificador;
  - el crédito del fondo propio aún no se traduce;
  - el director lo validará en Safari de iOS.

## 18/12/2026 — La ficha de parada enseña el bus de cada línea (0.92.0, #398)

- **Qué:** frontend-mapa (#391 C2). Tocar una línea de la ficha encuadra su bus y añade una línea de estado.
- **Revisor:** cinco vueltas, el mismo agente de principio a fin.
  - Vuelta 3: APROBADO.
  - Vuelta 4: BLOQUEADO, por los choques con main y porque la lista volvía sola a la fila elegida con cada dato. Era un fallo nuevo, así que no entró la regla de las dos vueltas.
  - Vuelta 5: APROBADO.
- **Probador:** APTO. Queda como propuesta que, al tocar filas seguidas a 360, la última se tapa 11 px.
- **Fallo encontrado en main:** en el ordenador, la ventana de una parada con 12 líneas no cabe en la pantalla. Va en #405.

## 18/12/2026 — Cerca: resultados primero (0.91.0, #397)

- **Qué:** frontend-cerca pone la caja de origen y destino en una línea, la hora en un desplegable y «Atrás» al editar (#387).
- **Revisor:** BLOQUEADO en la vuelta 1, por el aviso largo y por «Listo» con la hoja baja. APROBADO en la vuelta 2 (79441a0). Mismo agente de principio a fin.
- **Probador:** APTO.
  - Deja tres propuestas que no bloquean: «Listo» del desplegable de la hora tapado por las pestañas a 360×640, quitar la franja del asa en el ordenador, y un espacio duro en «4 opciones».
  - Van al PR4 los `a_la_vista` de eu 360 y el toque en Destino mientras la hoja se mueve: el humo esperará a que la hoja se quede quieta.

## 18/12/2026 — «›» en las paradas de una línea (0.90.1, #402)

- **Qué:** frontend-fichas añade, por la propuesta 1 del probador de #399, un «›» con `aria-hidden` y la fila entera como botón (`::after`). El nombre accesible sigue siendo «Ver {p} en el mapa».
- **Revisor (segunda instancia):** APROBADO.
- **Probador:** APTO. Propone, sin bloquear, que el contorno de foco rodee la fila entera, como pasa en `li:has(:focus-visible)`.

## 18/12/2026 — Cifra pública de precisión (#401; #316) y orden urgente #400

- **#401 (modelos-evaluador):**
  - **Qué publica:** `docs/modelos/experimentos/precision-publica.json` y su documento, con la llegada de producción (método C) sobre unas 300 000 llegadas de diciembre.
  - **Cifras:** error mediano 49,5 s, p90 165 s, ±1 min 57,3 %, ±2 min 82,0 %, LL-ANTES 13,5 %.
  - **Días reservados:** no se pueden deducir. No hay fechas de datos y los recuentos van redondeados a una cifra; una prueba lo fija.
  - **Cobertura:** quedan fuera alrededor de 1 de cada 8 viajes, porque su horario no encaja con el trazado.
  - **Revisión:** el revisor (segunda instancia) lo APRUEBA y acepta que no haya «falla antes», porque es una función nueva. La página la hace frontend-fichas (#316).
- **Orden urgente #400** (dirección): al cambiar de idioma, la app vuelve a pedir la ubicación.
  - **Causa:** `cambiarIdioma` hace `location.reload()`, la única recarga de la app. Con ella se pierden la ubicación en uso, la pestaña, la ficha, el origen y destino y el seguimiento.
  - **Arreglo:** frontend-fichas cambia el idioma en caliente. Tiene preferencia sobre todo lo demás y permiso para 2–3 líneas en `centrar.js`.

## 18/12/2026 — Paradas de una línea al mapa (0.90.0, #399; orden #391, punto 3)

- **Qué:** frontend-fichas convierte cada parada de «Todas las paradas y recorrido» en un botón de 48 px que abre el mapa con la parada centrada (zoom 17) y su ficha. Atrás, con la capa `parada-linea` de `crearCapaAtras`, vuelve con el desplegable, el sentido, el scroll y el foco. «Cerca de ti» va debajo de Horarios por la propuesta del probador de #392.
- **Revisor (segunda instancia):** APROBADO tras el humo eu 360 y el pase visual.
  - Los 3 fallos del humo eu a 360 sin ubicación ya estaban en main; van a frontend-cerca. La CI solo pasa eu a 390 y 1280.
  - Abre Q42: a 900 px, la ficha de parada se sale por la derecha al volver a un panel. Va a frontend-mapa.
- **Probador:** APTO. Q42 se nota con este camino. Propone un «›» que indique que la parada se toca y un halo en la parada elegida.

## 18/12/2026 — Variante W: Herrera APTO y PR de encendido (0.89.0, #395; #358)

- **Grabación de Herrera** (probador, adelantada por la orden #394):
  - **Montaje:** backend-datos levanta dos servidores de repetición sobre `exp_investigacion`, M (lo de hoy) en 8091 y W en 8092, con la línea 13 hacia Altza (miércoles 16/12, 10:52–11:12) y el bus 806.
  - **Medición:** dos vueltas, con M y W a la vez en dos pestañas, la posición dibujada cada ~200 ms y unas 2000–2500 muestras por variante.
  - **Resultado de W:** salto máximo de 5,7 m (umbral 300); ninguna parada fuera de paradas o semáforos; de media 10–12 m por delante de M y 8 s antes en Herrera 20.
  - **Comparación:** M para 12 veces, 6 en semáforos en 70 s; W para 5 veces y una sola antes del grupo de semáforos.
  - **Veredicto: APTO.** Detalle anotado: la espera de Herrera Euskotren se dibuja 26 m antes del poste, anclada en el semáforo de delante.
- **#395 (operacion):** `MAPA_PLAN_V2: "${MAPA_PLAN_V2:-W}"` en `dbus-mapa` y `"0"` fijo en `dbus-simulacion`. Revisor: APROBADO.
  - **Para desplegarlo:** como cambia Compose, el guion nocturno necesita `aprobar` del director tras la última fusión, o un despliegue manual.
  - **Para darla por encendida:** el `.env` de producción sin `MAPA_PLAN_V2` y el registro diciendo «Plan v2: W».
  - **Para apagarla:** `.env` con 0, PR o `revertir`.
- **Coste** (medido antes): ~73 ms por segundo de `datos()` con la flota real, igual que el plan de hoy. El director lo dio por bueno (opción a).
## 18/12/2026 — Orden #394 (máxima potencia) y guía de fichas de tienda (#396; #360, #359)

- **Orden #394** (dirección, 14:10): sin tope de tres; trabajo en paralelo por pantallas, revisión y prueba optimizadas sin saltarse nada, #358 adelantado a hoy y aviso de cada versión para desplegar a mano. Plan publicado en el issue:
  - se arranca con 6 agentes de desarrollo y hasta 2 navegadores;
  - se baja a 4 agentes y 1 navegador si el equipo pasa de 3,3 GB, si la carga pasa de 3 durante 10 min, o si producción sube más de un 20 %;
  - hay dos revisores a la vez;
  - el probador hace una pasada por lote de pantalla;
  - `i18n.js` y `estilo.css` se tratan como catálogos: cada cambio añade su bloque.
  Con los dos servidores de repetición de Herrera la carga llegó a 5,5, así que de 14:35 a 16:15 solo el probador usa el navegador.
- **#396 (lanzamiento):**
  - `docs/lanzamiento/fuentes-externas.md` anota `coreyhaines31/marketingskills` (MIT, commit 913b9028f3);
  - `docs/lanzamiento/guia-fichas-tiendas.md` es la lista de comprobación de App Store y Google Play contrastada con 9 páginas oficiales (por ejemplo, las palabras clave de Apple son 100 bytes y las capturas no llevan alfa);
  - el maestro añade a sus instrucciones la regla de #360.
  El revisor (segunda instancia) lo APRUEBA comprobando las cifras oficiales. Nada se envía a las tiendas.
- **Copia principal** puesta al día con main (fast-forward, estaba limpia): el hook de zonas leía un `zonas.json` viejo y bloqueaba las pruebas `test_frontal_*.py`.

## 18/12/2026 — Caja única de Cerca (0.88.0, #393; orden #386, puntos 2 y 4)

- **Qué:** frontend-cerca hace una sola caja «Desde dónde / A dónde» de líneas de 44 px, sin botones entre los campos. Debajo van el historial y luego las paradas. «Seleccionar en el mapa» es una píldora sobre el mapa solo sin ubicación; con ubicación, una fila bajo las sugerencias del origen, como en Uber y Google Maps, para que la primera sugerencia quepa sobre el teclado con Texto grande. Se retiran las claves, «Estoy aquí» y el CSS muertos de la chincheta vieja; una prueba exige que no vuelvan. Al cancelar la chincheta, el foco vuelve a quien la abrió.
- **Revisor:** BLOQUEADO en la vuelta 1:
  - a 360 px en es, sin permiso de ubicación, la píldora pisaba 13 px a «Activar ubicación»;
  - `comprobar_seguir` del humo casi había dejado de comprobar (2 px frente a 30).
  Arreglado en la vuelta 2: en el móvil la píldora baja a la fila de debajo, `comprobar_caja_386` mide que las dos píldoras no se cruzan y `comprobar_seguir` vuelve a exigir 30 px con `focus({preventScroll:true})`. APROBADO.
- **Probador:** APTO a 360×640 y en ordenador, en es y eu, con y sin ubicación, con el permiso denegado y con Texto grande. Con el teclado, la primera sugerencia del origen queda en 226–284 px de 340 visibles. Propuestas que no bloquean, para el PR B de #391 y el PR3:
  - sobra el enlace «Dinos dónde estás para ver paradas ›» sin ubicación;
  - al borrar el origen y cerrar el panel, que vuelva solo a «Ubicación actual», como Uber;
  - el hueco de 40 px y el título «Viaje a…», que ya son del PR3.
- **Proceso:** frontend-cerca y el probador lanzaron cada uno una tanda con otro navegador abierto (el `pgrep` iba encadenado sin cortar la orden). Ahora la comprobación corta; va a `comun.md`.

## 18/12/2026 — Orden #391 en marcha y ficha de línea sin mensajes secundarios (0.87.2, #392)

- **Orden #391** (dirección, 18/12): de la parada a «dónde está mi bus», de la lista de paradas al mapa y sin mensajes secundarios; va detrás de #386/#387. El estratega comprueba que el servidor ya da el tramo del bus hasta la parada (`/api/plan/tramo`) y la próxima llegada con su viaje, así que todo es de la app. Reparto: A (Líneas, ya), B (Mapa y Cerca, tras #387), C1 (Cerca: «a K paradas» y encuadre), C2 (filas tocables en la ficha de parada), E (Líneas → mapa). El plan está en el issue.
- **#392 (frontend-fichas):** quita «Activa la ubicación…» y «Buscando tus paradas…» y pone un esqueleto mientras carga. Arregla de paso que «Cerca de ti» no saliera si la ubicación llegaba tarde (`cercaPintado`). El subtítulo de la pila pasa al PR B, porque sus aserciones están en ficheros ocupados por #386.
- **Zonas:** las pruebas propias del frontend `tests/operadores/dbus/test_frontal_*.py` pasan a ser de frontend, para no pisar `test_frontal.py` mientras otro agente lo toca.
- **Revisor:** APROBADO a la primera. **Probador:** APTO. Propone, sin bloquear, que «Cerca de ti» no baje los botones de golpe (~103 px) cuando la ubicación llega tarde; va al PR C/E de esta zona.
- **#358, coste de W** (backend-datos): con unos 150 buses (flota sintética, porque el máximo real en 30 días son 114), la media de `datos()` da 102 ms frente a 100 ms del umbral fijado antes de medir. El plan de hoy da 100 ms. Con la flota real, W da unos 73 ms y cumple. No se enciende y se pregunta al director en #358.
- **Proceso:**
  - Se borraron del scratchpad tres ficheros temporales con la URL de la base de lectura con clave; nunca estuvieron en Git.
  - El probador lanzó una tanda con otro navegador abierto (su comprobación no paraba la orden); repitió el caso y apunta el fallo.

## 18/12/2026 — El teclado del iPhone ya no tapa el campo (0.87.1, #389; orden #386, punto 1)

- **Qué:** frontend-cerca-1 coloca la hoja sobre el borde de `visualViewport` mientras un campo tiene el foco y limita su alto a lo visible. Mientras se escribe se ocultan ⌖ y la «i». Un `ResizeObserver` vuelve a ajustar la hoja cuando lo de encima cambia de alto.
- **Vueltas:**
  - revisor 1: el humo nuevo estaba escrito después de `if __name__` y en la CI daba NameError, porque en local se había probado importándolo;
  - probador: CAMBIOS, porque con «Texto grande» Destino se salía por arriba, una regresión frente a main;
  - revisor 3: la relajación del humo para Texto grande también se aplicaba a Destino, que era justo el fallo.

  En la última, APTO y APROBADO.
- **Límite:** en la Raspberry solo hay Chromium y el teclado se simula reduciendo `visualViewport`. La prueba en Safari de iOS la hace el director en su móvil.

## 18/12/2026 — Chincheta centrada (0.87.0, #390; orden #386, punto 3)

- **Qué:** frontend-mapa-1 cambia el «toca y cae» de #349 por una chincheta DOM fija en el centro visible. El nombre se calcula una vez por fotograma al mover el mapa. `Chincheta.elegir` no cambia de firma. Para que la app no mueva el mapa durante la elección, envuelve en la instancia del mapa sus métodos de movimiento y los restaura al cerrar.
- **Decisión del equipo (IA):** sustituye a la chincheta de #349 («el centro no se usa nunca», «no vale hasta el primer gesto») por orden del director en #386. Lo que se conserva: nada se elige sin pulsar el botón, y la app no mueve el mapa.
- **Revisor:** APROBADO a la primera. Todas las salidas restauran el mapa, también con mutantes. Límite que no bloquea: el filtro distingue por tiempo y no por quién llama.
- **Probador:** APTO. El límite se nota si un encuadre de la app cae justo durante el gesto. Propone que los encuadres de `cerca.js` pregunten `Chincheta.abierta()`; va al PR de su dueño.

## 18/12/2026 — Declaración de accesibilidad en Información (0.86.1, #388, #315; premios #331, punto 3 de la lista B)

- **Qué:** frontend-fichas-1 añade «Accesibilidad». Cuenta las comprobaciones del humo (axe con las reglas 2.1 A y AA, 44 px, contraste) y el probador, nombrado como agente de IA, y siete limitaciones con su estado real. No afirma ninguna conformidad ni cita normas.
- **Revisor:** APROBADO en las dos vueltas.
- **Probador:** CAMBIOS en la vuelta 1, por una frase falsa: decía que la app no se había probado en Safari ni en un móvil real, cuando el diario recoge que el director la probó en su iPhone. Se corrigió contrastándola con el diario y se quitó la jerga. En la vuelta 2, APTO.
- **#306 (foco tapado):** el agente tabuló por toda la app en main y no encontró ningún caso. Su humo, `comprobar_foco_tapado`, queda en la rama `frontend/foco-tapado` hasta que termine el rediseño de Cerca (#386).

## 18/12/2026 — Único intento de W: no cumple; P3 pasa al director (#385, #358)

- **Qué:** el evaluador mide W en la ventana de investigación, con el mismo método que V1–V3 y con las huellas de semáforos iguales. W falla en:
  - A: 8,37 paradas por km, frente a un tope de 8;
  - esperas de más de 46 s: 0,50 %;
  - error mediano: +5,4 m; p90: +19,6 m;
  - MAPA-DETRÁS en la peor línea: +4,03 pp.

  Cumple en la espera en parada (75 s, frente a un tope de 77) y en SALTO-CAMBIO (0,26 %, frente al 30,36 % de M). Según la adenda no se miden más variantes. Las opciones 2 y 3 de #358 quedan para el director.
- **Revisor:** APROBADO. Las cifras coinciden con las salidas privadas, la medida repetida de M da lo mismo byte a byte y no hay datos por día ni fechas.
- **Lectura para más adelante:** el 89 % de las esperas de más de 45 s empiezan con el GPS por detrás, justo en la parte de la guía cuyo redondeo no tiene prueba propia (nota del revisor en #383).

## 18/12/2026 — «Para qué sirve» en Información (0.86.0, #382; premios #331, punto 2 de la lista B)

- **Qué:** frontend-fichas-1 añade la sección con hechos comprobables en el repositorio y enlaza las metas 11.2 y 16.10 de los ODS. Entran también las dos propuestas del probador en #380: Open Data Euskadi arriba y el interlineado de la lista de fuentes. «Privacidad» queda fuera hasta que decida el director, porque puede leerse como un texto legal.
- **Revisor:** tres vueltas. La segunda la paró una coma en euskera. En la tercera la rama chocaba con main y la CI no había corrido.
- **Probador:** CAMBIOS en la primera vuelta: en el ordenador quedaba una línea en blanco tras las fuentes de una sola línea, por un `min-height` en `li`. Pidió cambiar «responde a» por «contribuye a», porque las metas son compromisos de los Estados. En la segunda vuelta, APTO en 24 combinaciones.
- **Propuestas abiertas:** «texto grande y botones grandes» repite «grande». Y el «Escríbenos» del aviso legal no casa con «lo desarrollo yo»; es un texto legal, así que lo decide el director.

## 18/12/2026 — La medida de P3 comprueba que B y el candidato usan los mismos semáforos (#384, #358)

- **Qué:** el evaluador guarda en la salida las huellas de las dos listas de semáforos: la del fichero y la de los puntos normalizados. Si los puntos no coinciden, las variantes de P3 no se miden. Lo pedía la adenda 2 antes del único intento de W.
- **Revisor:** APROBADO. Redondear a 7 decimales es alrededor de 1 cm, así que no esconde ninguna diferencia real. Una nota que no bloquea: un `semaforos.json` corrupto también pararía la medida de M.
- **Siguiente:** con #383 y #384 en main, el evaluador mide W una sola vez, con la misma ventana y el mismo método que V1–V3.

## 18/12/2026 — W programada y apagada (#383, #358)

- **Qué:** el investigador programa W, la variante única de la adenda 2: a+b+c, más el cambio 1, más 3′ (absorción en cadena), más 5 (continuidad de la espera), más 6 (arranque en mín(e, p + 200 m)). Va en `VARIANTES_P3['W']`, sin argumentos nuevos en `dibujo`, así que `MAPA_PLAN_V2=W` y `--candidato plan:W` funcionan sin tocar ni el servidor ni la medida. No sube versión: no cambia nada si no se pide.
- **Revisor:** APROBADO a la primera. Comparó el código con la adenda regla a regla (70 m estrictos, el ejemplo 0/20/80, la herencia de `espera_desde`, la prueba obligatoria de 50 s → 43 s) y repitió dos mutantes. Una nota que no bloquea: al redondeo dentro de `_guia` le falta una prueba propia.
- **Riesgo conocido, escrito sin cambiar la regla:** en una vuelta o en un tramo de ida y vuelta, el salto en el plano puede llegar a 350 m. Lo medirá SALTO-CAMBIO.

## 18/12/2026 — La prueba del cambio de viaje toma la cota de cada variante (#381, #358)

- **Qué:** backend-datos hace que `TestEncadenado` lea `arranque_salto_max_m` de la variante. Sin ese campo sigue exigiendo menos de 2 m. W salta a propósito hasta 200 m, como manda la adenda 2, y sin este cambio no se podía subir. No sube versión.
- **Revisor:** APROBADO. Para abc y V1–V3 la prueba no se debilita. Con W, la cota es 200 + 2 m.
- **Proceso:** la rama no se llamó `*/prueba-*`, como se pidió, porque ese prefijo se salta la verificación local y lanza el «falla antes», que aquí no tiene sentido.

## 18/12/2026 — Ubicación denegada: un mismo gesto, un mismo camino (0.85.1, #379, #368 pasos 2 y 6)

- **Qué:** frontend-cerca-1 hace que «Usar mi ubicación» pida la ubicación igual que ⌖ (`pedirUbicacion(quien)`). Con el permiso denegado abre la misma nota. Sin `navigator.permissions`, el «no» deducido caduca al volver a la app.
- **Revisor:** dos vueltas. El «no» deducido se quedaba atascado toda la sesión, y en WebKit el foco no volvía al botón que había abierto la nota. Las dos cosas están arregladas y, con el mutante, la prueba falla.
- **Probador:** APTO en el conjunto con #377. Propone que, en el ordenador, la nota salga junto al botón del panel, porque a 1280 px queda a unos 800 px. Va al estratega.
- **Choque evitado:** el PR quitaba una clave de `i18n.js` mientras #380 tocaba ese fichero. Se dejó la clave sin uso, para borrarla más adelante.
- **Pendiente:** comprobar en un aparato real con Capacitor que llega `visibilitychange` al volver de Ajustes. Y el paso 1 de #368 (zona aproximada) espera al director.

## 18/12/2026 — «Datos y fuentes» a la vista (0.85.0, #380, #312; premios #331, punto 1 de la lista B)

- **Qué:** frontend-fichas-1 añade la sección en Información y cambia el pie del mapa. El revisor comprobó cada licencia en su fuente: Moveuskadi y Renfe son CC BY 4.0 (Renfe, en la API de data.renfe.com; en la parte A de #305 figuraba «sin verificar», así que hay que corregirlo en la memoria). dBizi no declara licencia y figura «sin confirmar». Los 8 enlaces responden.
- **Revisor:** APROBADO tras el pase visual, sacado después del despliegue de las 04:00 para no coincidir con él.
- **Probador:** APTO en 16 casos. Sus propuestas, para otro PR:
  - el interlineado irregular de la lista, que viene de la regla de 44 px;
  - el pie del ordenador a 9 px;
  - nombrar Open Data Euskadi arriba, en «Sobre el proyecto»;
  - enlazar las licencias.
- **Proceso:** dos esperas de fusión encadenadas se bloquearon entre sí, porque `pgrep -f` encontraba la línea de órdenes de la otra. Desde ahora, una sola cadena por tanda.

## 18/12/2026 — El aviso de zoom deja libre «Activar ubicación» (0.84.2, #377, #368 paso 3)

- **Qué:** frontend-cerca-1 baja en el móvil `#aviso-zoom` bajo la fila de ⌖, a 68 px. Humo nuevo `comprobar_aviso_no_tapa_activar`.
- **Revisor:** dos vueltas. El humo solo medía contra los controles, pero el aviso pasaba a quedar a 13 px de la «i» de créditos. Ahora mide contra todo lo que flota sobre el mapa, y con el mutante falla.
- **Probador:** APTO sobre el conjunto `maestro/conjunto-20261218` (main + #377 + #379), con 36 casos en móvil y ordenador.
- **Fusión:** después de la franja de las 03:30–04:30, como pide la orden #371.

## 18/12/2026 — Adenda 2 de P3: una sola variante, W, con un único intento (#376, #358)

- **Qué:** el evaluador registra W = a+b+c + cambio 1 + 3′ + 5 + 6, sin los cambios 2 y 4, antes de que exista su código. Se mide una sola vez en la ventana de investigación con los mismos umbrales. Si cumple, pasa al veredicto en días reservados; si no, decide el director entre las opciones 2 y 3 de #358.
- **Tres vueltas, todas antes de que hubiera código o medida de W:**
  - el cambio 6 estaba mal escrito en el diagnóstico y pasa a mín(e, p + 200 m), para que el salto que se ve quede acotado;
  - el revisor pidió precisar 3′: ningún semáforo suelto une dos paradas;
  - la medida comprobará con una huella que B y W usan la misma lista de semáforos.
- **Siguiente:** el investigador programa W apagada; después el evaluador añade la huella y mide.

## 18/12/2026 — El servidor del mapa ya sabe dibujar las variantes de P3, apagadas (#378, #358)

- **Qué:** backend-datos añade `MAPA_PLAN_V2` a `servidor.py` (abc, V1, V2, V3 y, cuando exista, W, porque lee `VARIANTES_P3`). Solo actúa con `MAPA_PLAN_DIBUJO` encendido. Vacía, `0` o cualquier otro valor la dejan apagada, con las respuestas iguales byte a byte: 1.800 respuestas reales dan el mismo hash que main. No sube versión: en producción no cambia nada y Compose no se toca.
- **Coste:** con V3, un 13 % más de CPU por `datos()` (61 ms de media frente a 54). La memoria no cambia. Antes de encenderlo hay que medirlo con el modelo entrenado y unos 150 buses.
- **Revisor:** dos vueltas. Faltaba una prueba de `espera_desde` en el mismo viaje: sin ella, quitar el argumento dejaba la CI en verde y la espera subía a 63 s. Ya está, y falla con el mutante.
- **Para encenderlo** (#371, solo con el veredicto de P3 y el director): operacion añade `MAPA_PLAN_V2` a Compose en `dbus-mapa` y `"0"` en `dbus-simulacion`.

## 18/12/2026 — La guarda de llegada de #343 no pasa en investigación (#375)

- **Qué:** el evaluador aplica la guarda registrada (punto 4 de la adenda 2 de P2). LL-ANTES empeora +0,83 pp, frente a un límite de 0,2. Por día, de +0,70 a +1,09 pp, frente a 0,5. En la peor línea, +2,95 pp, frente a 2. El error medio no cambia. #343 no se fusiona tal cual. Una posible compensación es el margen prudente de #271, que queda para cuando se cierre la reserva actual.
- **Revisor:** APROBADO. Las cifras coinciden con las salidas privadas, y estas no están en el repositorio.

## 18/12/2026 — Elección de P3 en investigación: ninguna variante cumple (#374, #358)

- **Qué:** queda registrada la medida de V1–V3 en la ventana de investigación. V1 falla B y E; V2 y V3 fallan A, B y E. Por eso no se elige ninguna, y el plan sigue apagado.
- **Revisor:** APROBADO. Un retoque aclaró de qué población es cada cifra de SALTO-CAMBIO.
- **Después:** el investigador encontró las causas. El cambio 2 provoca saltos, la espera se reiniciaba con movimientos de menos de 5 m y el cambio 3 sube las paradas por km. Con eso propuso una sola variante, W, que va a la adenda 2 (#376) con un único intento. Si W no cumple, decide el director con las opciones de #358.

## 18/12/2026 — Las variantes de P3 entran en la medida del evaluador (#373, #358)

- **Qué:** el evaluador añade `--candidato plan:V1|V2|V3` a su medida. Reproduce la interfaz de #365 y deja M sin tocar. No cambia nada de la app ni sube versión.
- **Revisor:** APROBADO, con «falla antes» en verde.

## 18/12/2026 — Seguir un bus con la misma regla de Atrás que la chincheta (0.84.1, #372)

- **Qué:** frontend-mapa-1 crea la utilidad `capa.js` (`crearCapaAtras`), con la regla que el director aprobó para la chincheta: marca con id, «libre» al cerrar y nunca `back()`. La usan `seguir.js` y `chincheta.js`. Cierra #366 y añade el «Haz clic» del ordenador de #368.
- **Revisor:** APROBADO a la primera. Repitió sus guiones del historial de #355 sobre la rama y aceptó una entrada sin efecto por cada vuelta de «seguir, abrir la chincheta, cancelar».
- **Probador:** APTO. A ese caso no se llega con la interfaz, porque subir la hoja cierra el seguimiento. Lo dejó anotado por si algún día se puede.
- **Orden #371:** es el primer PR fusionado de la cola nocturna. La #368 sigue con frontend-cerca, que esperaba a este PR por compartir ficheros de pruebas.

## 17/12/2026 — Cerca en dos estados con chincheta (0.84.0, orden #349)

- **Qué entra:** las cuatro piezas de la orden #349, fusionadas en orden: A #322 (origen único), B #356 (reposo) y, juntas, D #355 (chincheta) y C #361 (de dónde a dónde). D y C entran juntas porque D sola deja `i18n.js` en 402 líneas, por encima de su tope de 400, y C lo recorta. Sube a 0.84.0 y se entrega en un solo despliegue (#354).
- **Vueltas de revisión:**
  - **D, 3 vueltas:** `history.back()` asíncrono. A la segunda se aplicó la regla de las dos vueltas: replanteo del estratega y decisión del director por el arreglo de raíz (`replaceState`, sin ningún `back()` propio). Coste aceptado: tras cerrar con un botón, el primer Atrás no hace nada visible.
  - **C, 5 vueltas:**
    1. «Cerca de Junto a…»;
    2. la chincheta sin instrucción y dos listas a la vez, del probador;
    3. lo escrito en Origen sin elegir hacía salir el viaje del origen anterior, del probador;
    4. lo mismo por ⌖, del revisor. Por la regla de las dos vueltas se sustituyó la serie de arreglos camino a camino por una sola guarda antes de pedir el viaje: el nombre del origen tiene que ser el texto del campo.
- **Probador:** APTO en la vuelta 3 del conjunto (`maestro/conjunto-20261217`). Comprobó en cada viaje que las coordenadas enviadas coinciden con lo que dice el campo.
- **Choques de máquina:** hubo varios solapes de navegadores. Una tanda del probador estuvo colgada 77 minutos con la carga en 15, que además cortó la medida del investigador. Desde entonces cada tanda lleva tope de tiempo y empieza con `pgrep` a 0 y carga por debajo de 4.
- **Queda fuera:** #366 (seguir un bus con el mismo patrón de historial) y #368 (zona aproximada sin distancias falsas, «Haz clic» en el ordenador y otros pulidos).

## 17/12/2026 — Código del candidato P3 con V1–V3, apagado (#365, #358)

- **Qué:** el investigador añade a `perfil_movimiento` y `tiempos_de_tramo` el plan v2 (a+b+c) y las variantes V1–V3 de la adenda 1, todo detrás de `AjustesMarcha` apagados.
- **Efecto:** sin ajustes no cambia nada. El revisor lo comprobó con 640 respuestas reales de `Motor.datos()` (mismo hash que main, con y sin plan) y 864 dibujos de `PLAN_V2` iguales a la versión medida.
- **Revisión:** la vuelta 1 se bloqueó solo por el mínimo de pruebas al ponerse al día con main. Se aprobó en 57e86a2 con `MINIMO_PRUEBAS` 1221.
- **Siguiente:** medir V1–V3 en `exp_investigacion` con el código del evaluador (#369, #370). Antes hace falta que el director instale #364 y que la máquina esté libre.
- **Para el PR 2 de backend:** con V3, `_llega_estimacion` hace hasta 901 llamadas por ancla. Hay que medir su coste en el servidor antes de encenderlo.
- **Versión:** no sube, porque no cambia nada visible.

## 17/12/2026 — Notas del revisor a la medida de P3 (#370, #358)

- **Conexión:** el evaluador deja de pasar la cadena de conexión por `--dsn`, donde se veía en `/proc`. La lee del fichero de #364 y la pasa en `DATABASE_URL`, que ya admitía el código.
- **Permisos:** el fichero `--cambios` del veredicto se escribe con 0600 y va a su estado privado.
- **ESPERA-SEM-45:** si no se mide ninguna espera, «ninguna de más de 46 s» sale desconocido y no verdadero.
- **Ficha:** las aclaraciones van en una sección aparte y no cambian umbrales, guardas ni poblaciones.
- **Enlaces:** la referencia M queda enlazada desde el índice y la ficha.
- **Revisión:** APROBADO a la primera. No sube versión.

## 17/12/2026 — Medida de P3 y referencia M (#369, #358)

- **Qué:** el evaluador incorpora al código todas las medidas de la ficha P3 y su adenda: PARADAS-RACHA, ESPERA-SEM-45 sin trocear, espera en parada, espera total por km (sin umbral), y SALTO-CAMBIO y SALTO-CAMBIO-TODOS con los viajes encadenados por vehículo.
- **Guarda nueva:** la medida no arranca si un candidato con plan no tiene semáforos. La primera tanda de la referencia no valía porque faltaba `semaforos.json`.
- **Referencia M:** publicada antes de medir ninguna variante, sobre 7 días de `exp_investigacion`. Dos tandas dieron lo mismo.
  - error 111,0 / 334,7 m;
  - 15,7 paradas por km en rachas;
  - 6,2 % de esperas en semáforo de más de 46 s;
  - espera en parada p90 de 57 s;
  - SALTO-CAMBIO del 30,4 %.
  - M ya incumple dos de las condiciones que P3 quiere arreglar.
- **Revisión:** APROBADO a la primera. El revisor comprobó que la referencia se midió en `exp_investigacion` y no en días reservados. Las notas que no bloquean van en un PR pequeño del evaluador:
  - la cadena de conexión iba por `--dsn` y se veía en `/proc`; pasa a leerse del fichero de #364;
  - el fichero de cambios del veredicto va a su estado privado;
  - `None` cuando no se mide ninguna espera;
  - aclaraciones en la ficha.
- **Pendiente antes del veredicto:** comparar el fichero de semáforos de producción con los 840 de la medida. Desde la Raspberry no se puede leer.
- **Versión:** es código de medida, sin efecto en la app, así que no sube versión.

## 17/12/2026 — P3 no pasa en investigación: adenda con tres variantes (#367, #358)

- **Qué pasó:** con un día de `exp_investigacion`, el candidato de P3 (a+b+c, PR #365) arregla lo que vio el probador. Las paradas en rachas de semáforos bajan de 16,6 a 7,2 por km y los saltos al cambiar de viaje, del 37 % al 0,3 %. Pero no cumple cuatro condiciones de la ficha: el error (+12/+38 m), la espera en parada p90 (+27 s), PARADO-FUERA (+0,23 pp) y 22 esperas de más de 46 s.
- **Decisión del equipo:** no se lleva al veredicto así. El investigador propone tres variantes que se acumulan (V1 a V3) y el evaluador las registra en la adenda 1 antes de medir ninguna.
- **Reglas de la adenda:**
  - Orden fijo: va al veredicto la primera que lo cumpla todo, y no hay V4.
  - Hay un único intento en días reservados, que son la defensa frente a la comparación múltiple.
  - No se relaja ningún umbral, aunque el investigador veía discutibles justo dos de los que fallan.
- **Revisión:** el revisor bloqueó la vuelta 1 por cuatro puntos: los semáforos de la medida, la puerta abierta a cambiar el error, reglas ambiguas y la ventana. Lo aprobó en bb4d163.
- **Pregunta abierta al director:** ¿los límites de error van frente a M o son un presupuesto total frente al mapa anterior al plan? Mientras no conteste, rigen los actuales frente a M.
- **Choque de máquina:** la tanda de 7 días del investigador se cortó con la carga en 15, que coincidió con una tanda colgada del probador (77 min). Desde entonces el probador pone tope de tiempo a cada tanda.

## 17/12/2026 — La conexión a la base de experimentos ya no muestra la clave (#364)

- **Qué pasaba:** `mugituz-experimentos conexion-investigacion` y `conexion-evaluacion` mostraban la cadena de conexión con la clave en claro. El filtro solo tapaba la forma `password=` y la orden la escribe como URL. Se vio en el borrador del investigador para #358.
- **Qué cambia:** las dos órdenes la muestran tapada (`usuario:***@`) y dejan la completa en `/var/lib/mugituz-experimentos-conexion/<rol>.url` (0640, `as:equipo`, carpeta 2750). Esa ruta no da más acceso del que ya había. La definición del investigador lo recoge.
- **Revisión:** el revisor bloqueó la primera versión (#363) porque GitGuardian marcaba la clave inventada de una prueba. operacion la sustituyó por #364, de un solo commit: el empuje forzado para limpiar el historial lo denegaron los permisos. #363 se cerró sin fusionar y #364 se aprobó a la primera.
- **Pendiente del director:** instalarlo como root con `sudo sh plataforma/despliegue/experimentos/instalar.sh` y decidir si cambia la clave de `lector_investigacion` (solo lectura, solo desde 127.0.0.1). Mientras no la cambie, queda como riesgo abierto.
- **Versión:** es interno y no sube versión.

## 17/12/2026 — Ficha P3 registrada antes de medir (#362, #358)

- **Qué:** el evaluador registra la ficha de P3 (semáforos seguidos, tope de espera por semáforo y arranque encadenado al cambiar de viaje) antes de que exista ninguna cifra del candidato. Es solo texto y no sube versión.
- **Vueltas:** el revisor bloqueó la primera por dos motivos. Una espera de semáforo se podía trocear, y la población de SALTO-CAMBIO dependía del candidato. Las dos cosas se corrigieron en 1ff3f55.
- **Largo máximo de grupo:** en cff6fea entró el largo máximo de un grupo de semáforos, 150 m, que fija el investigador con este motivo: un cruce doble, unos 17 s a 9 m/s. Una racha de 700 m deja así cuatro esperas posibles, no una.
- **Aprobación:** APROBADO en la vuelta 2. El revisor comprobó que ninguna rama tenía commits del candidato y que las dos salidas de medida eran de M.
- **Siguiente:** el investigador hace commit de PR1 y mide solo en `exp_investigacion`. El evaluador publica su PR de métricas y la referencia M antes de cualquier medida reservada.
- **Seguridad:** el borrador del investigador reveló que `mugituz-experimentos conexion-investigacion` muestra la clave en la URL. operacion lo corrige en #363 (`espera-director`), y cambiar la clave lo decide el director.

## 17/12/2026 — Repaso de los issues abiertos y alta del archivero

- A petición del director, repaso de los 62 issues abiertos. **Cerrados por hechos o superados**: #91 (despliegue y base de experimentos), #231 (cuadernos), #106 (análisis diario; lo de los buses parados pasó a #326/#334), #265, #267, #272 y #276 (nombre y logo de Garaiz) y #280 (el historial se construye en la #349). **Cerrados por sustituidos por la #349**: #296 (y su PR #329), #177, #299, #297 y #300; sus criterios útiles se suman a la #349. **Recortados**: #203 (solo queda «Cuándo»), #207 (solo ⌖ en ordenador) y #282 (quedan tres fallos); en #257 queda el empaquetado. Quedan 49 abiertos; #221, #229 y #266 se cierran con la decisión del viernes 18/12.
- **Alta del agente `archivero`** (decisión del director, 17/12/2026): revisa cada issue nuevo (forma, repetidos, enlaces, etiquetas) y repasa los abiertos al empezar la jornada (hechos sin cerrar, sustituidos, parcialmente obsoletos, parados, mal etiquetados). Cierra y retoca lo del equipo con evidencia; las órdenes del director y los `espera-director` solo los propone. Opus, porque decide si algo está hecho o sustituido. No cuenta en el límite de agentes de desarrollo. Guía en `docs/equipo/issues.md` (zona del maestro; el archivero no escribe ficheros, solo trabaja en GitHub).

## 17/12/2026 — Adenda 3 de P2: fronteras de velocidad del navegador y recolocaciones (#348)

- El revisor encontró en la vuelta 1 que `anotar` contaba como VEL-ALTA un segundo justo a 50 km/h por el redondeo de una resta de metros de miles (en una prueba sintética a 50 km/h, 55,63 % «altos»): justo el candidato, limitado a 50 km/h, habría salido perjudicado. El evaluador redondea la velocidad a la millonésima antes de clasificarla (fronteras de 30 y 50 e histograma), con prueba que falla antes; la referencia de #347 sale idéntica. La adenda registra además cómo cuentan las recolocaciones del navegador (acotadas por su guarda) y que el veredicto publicará aparte recolocaciones y segundos de más de 80 km/h.
- Todo registrado antes de cualquier medida reservada. Revisor: APROBADO en cce8b91. MINIMO_PRUEBAS 1180 al juntarse con #352. Sin versión.

## 17/12/2026 — Plan de movimiento encendido por defecto, tope del mapa a 1,5 GB (#353, órdenes #350 y #354) · 0.83.0

- operacion: `MAPA_PLAN_DIBUJO` a 1 en `dbus-mapa` (0 fijo en `dbus-simulacion`), `mem_limit` del mapa a 1536m con la simulación en 1g explícito, instrucciones del despliegue manual con imagen de reversión propia (`transporte-reversion:manual-4fecd2c`), apagado por `.env` y vuelta entera a 4fecd2c. Margen medido: topes 17 664 → 18 176 MiB, 8,9 GiB disponibles, peor caso a la vez unos 6,1 GiB; swap lleno, vigilado. Umbral: apagar si el mapa pasa del 85 % del tope subiendo, se reinicia solo o hay OOM.
- Revisor: APROBADO en 332ffab (y lo habría aprobado en aa87b68). Recomendaciones que pasan a las instrucciones: confirmar que `transporte-app:local` es la imagen en marcha antes de etiquetarla; si el despliegue manual no se hiciera hoy, el nocturno pediría `aprobar` y el plan se encendería sin semáforos (#351).
- Encender antes del veredicto es **decisión del director** (#350); el veredicto sigue con sus reglas y, si no cumple, se apaga. #343 (paradas en su sitio) no entra: el plan no depende de él (efecto estético, unos 18 m antes de la marca) y cambia `situar()`, pendiente de la guarda de llegada.
- Sube a 0.83.0 con lo que ya estaba en main sin desplegar (#337, #338, #341, #352). La 0.83.0 prevista para #322 pasa a la siguiente.
## 17/12/2026 — Interruptor del plan de movimiento (#352, orden #350)

- backend-datos: `--plan-dibujo` toma su valor de `MAPA_PLAN_DIBUJO` (1/si/sí/true encienden; sin ella o con cualquier otro valor, apagado e idéntico a hoy). Así el director lo apaga en un minuto desde `.env`. Solo no cambia nada en producción: la variable llega al contenedor con el compose de #353.
- Revisor: APROBADO en e1d9ee2 a la primera (parser idéntico en las otras 20 opciones; valores raros, apagado). Sin versión: la versión va con #353, que es el que enciende.

## 17/12/2026 — Referencia de P2 remedida (#347)

- El evaluador remide la referencia de P2 (#334) con el método de la adenda 2 (retraso de consulta 0–20 s y las dos posiciones de parada) y la publica antes de cualquier medida reservada. Error mediana/p90: 106,1/320,6 m con las paradas antiguas y 107,3/321,7 m con las corregidas (103,0/311,8 m sin retraso). La experiencia visible apenas cambia: PARADO-FUERA 5,3–5,5 %, VEL-30-50 14,8–14,9 %.
- Revisor: BLOQUEADO en la vuelta 1, porque los JSON no se subieron (la regla `datos/` de `.gitignore` también cubre `docs/modelos/experimentos/datos/`). APROBADO en la vuelta 2 (3162167): los JSON solo llevan porcentajes y metros y no dejan deducir días reservados. Pico de memoria de cada medida: unos 605 MB.
- Queda por mirar antes del veredicto: en el navegador simulado aparecen tramos sueltos de velocidad imposible (unos 0,0 %) que cuentan en VEL-ALTA. Sin versión: solo documentación y datos.

## 17/12/2026 (jueves) · sin versión · El servidor sabe servir el plan del bus, apagado (#326, PR #337)
- backend-datos, de principio a fin. Con `--plan-dibujo`, cada bus lleva `via.plan`: dónde estará en los próximos
  30 s, generado con el dibujo en marcha de #338. Sin la opción, la respuesta es idéntica byte a byte.
- Revisor: vuelta 1 APROBADO, con dos condiciones para encender la opción.
  - Un GPS que el servidor ve hasta 20 s tarde podía dejar el plan detrás del navegador. Ahora se ancla en «visto»: un
    segundo revisor lo simuló con dos navegadores y pasó de 483 casos a 0.
  - El coste por petición: la respuesta se guarda 1 s, con `plan.edad_s`, y pasa de unas 20 peticiones/s a más de 100.

  Vuelta 2 APROBADO.
- Entra con squash: la rama arrastraba los commits de #338 con `semaforos.json`, y el árbol final ya no lo trae.
- Para encenderla en producción falta el veredicto, que el director genere `semaforos.json` en el volumen del mapa y
  que operacion confirme el coste con tráfico real.

## 17/12/2026 (jueves) · sin versión · Medida final de P2 y adenda 2 (#326, PR #342 y #345)
- **Adenda 2 de P2 (PR #342)**, aprobada en la vuelta 2. Registra antes de cualquier medida reservada:
  - el retraso de consulta simulado (0–20 s, por GPS y sin desordenarlos);
  - el anclaje del servidor (#337);
  - las posiciones de parada corregidas (#343), con la referencia vuelta a medir;
  - una guarda de llegada: mediana +2 s, p90 +5 s, por línea +10/+30 s. La llegada se compara contra los mismos pasos (los de las posiciones corregidas) y sobre la misma población.

  Decisión del maestro: P2 se mide con las dos posiciones de parada. Si la guarda falla, las corregidas no se despliegan y vale la medida con las antiguas.
- **Código de la medida (PR #345)**, aprobado en la vuelta 2. El revisor bloqueó la vuelta 1 porque la población de la
  guarda dejaba fuera los casos en que peor funcionan las posiciones antiguas. El análisis diario no cambia.
- **#338 entró con squash** (ver la entrada anterior). Al borrar después su rama, el permiso automático lo denegó. La rama
  queda en GitHub sin uso.
- Para el veredicto falta que terminen los días reservados y fusionar #337 y #343. Antes de medir, el evaluador vuelve a
  medir la referencia con datos de investigación.

## 17/12/2026 (jueves) · sin versión · El dibujo en marcha entra apagado (#326, PR #338)
- El investigador, de principio a fin. Candidato M de la ficha P2: en marcha a 32,4 km/h, para solo en paradas y
  semáforos, sigue hasta la siguiente parada aunque esté lejos y genera el plan de 30 s para el navegador. Solo actúa
  cuando el servidor lo pide (`--plan-dibujo`, #337). Por defecto, `Predictor.avanzar` da los mismos valores que antes;
  hay una prueba con valores fijos de main.
- Revisor: vuelta 1 BLOQUEADO (`semaforos.json` de OpenStreetMap versionado sin atribución en un repositorio con todos
  los derechos reservados; la doc 05 no recogía la decisión de #334); vuelta 2 APROBADO con condición. Los semáforos se
  generan ahora fuera del árbol, en `<DBUS_DATOS>`, con atribución y licencia ODbL. Si falta el fichero, el bus espera
  solo en paradas.
- **Excepción: fusión con squash.** El fichero quedaba en commits intermedios del PR, y con `--merge` habría entrado en
  el historial de main. El #337, construido sobre esta rama, también entrará con squash. Los commits del PR siguen
  existiendo en GitHub; purgarlos solo lo puede pedir el director.
- Pendiente para producción: generar una vez `semaforos.json` en el volumen del mapa. Lo tiene que hacer el director,
  porque ni equipo ni operacion pueden ejecutar órdenes en el contenedor. Sin él, encender el plan no da el candidato
  medido.

## 17/12/2026 (jueves) · sin versión · El navegador sabe seguir el plan del servidor (#326, PR #341)
- frontend-mapa, de principio a fin. Si llega `via.plan`, el bus va en cada fotograma al punto del plan de ese
  instante: como mucho 50 km/h, nunca hacia atrás, recolocándose a 150 m atrás o 3 km adelante, y empalmando sin salto.
  Usa `plan.edad_s`. Sin plan, la app hace exactamente lo de hoy, así que no cambia nada hasta que el servidor encienda
  `--plan-dibujo`, después del veredicto.
- Revisor: vuelta 1 BLOQUEADO (los buses en burbuja se colocaban en cada fotograma y markercluster rehacía las
  burbujas), vuelta 2 APROBADO, con pase visual local a 390 y 1280 px. El maestro juntó main (MINIMO 1120).
- Humo local con un recorrido inventado: parado fuera de paradas y semáforos 38 s → 0 s en 150 s; velocidad mediana en
  marcha 15 → 32 km/h. No es la medida oficial.
- Lección (cuaderno de frontend-mapa): antes de mover algo en cada fotograma, mirar quién consume `colocar()`.

## 17/12/2026 (jueves) · sin versión · Decisión del director sobre el error (#334) y adenda 1 de P2 (PR #340)
- El candidato M (dibujo en marcha) cumple lo que se ve con datos de investigación, pero sube el error frente a la recta
  entre GPS (+4,6 m de mediana, +14 m de p90). El maestro llevó las opciones a #334 y el director eligió aceptar el
  coste. La adenda 1 fija los límites +5 m, +15 m y +25 m por línea antes de medir con los días reservados. También
  registra el retraso de consulta del servidor (0–20 s) en la simulación del navegador. Revisor: APROBADO en la vuelta 1.
- Abierto #339 (posición «real» con paradas y líneas B8 y 41), para después.
- En curso para #326: código del candidato (#338), servidor con plan (#337, con las condiciones del revisor) y navegador
  que sigue el plan (#341, bloqueado por la burbuja y en arreglo).
- Hallazgo de frontend-mapa: `Recorrido` puede situar una parada hasta 40 m antes de donde está. Backend lo mide.
- Semana de prueba: un rato con cuatro agentes de desarrollo a la vez (el investigador, un encargo corto), por encima del
  tope de tres. Queda anotado.

## 17/12/2026 (jueves) · sin versión · Órdenes #333 y #334; ficha P2 y medida del navegador (#326, PR #335 y #336)
- **#333:** el director pide terminar lo que está en marcha y parar hasta nuevo aviso. La Raspberry pasa al otro equipo
  (Flow). Aplicamos ya las reglas de máquina de #330: carga ≤ 4 antes de lo pesado, `nice`, un navegador cada vez y
  ningún proceso al parar.
- **#334:** el director precisa cómo debe verse el bus: siempre en marcha a 30–50 km/h y parado solo en paradas y
  semáforos. #326 se termina del todo antes de parar.
- **Ficha E-2026-12-17-P2 (PR #335)**, aprobada en la vuelta 1:
  - umbrales: PARADO-FUERA ≤ 0,5 %; QUIETO-FUERA-NAV ≤ 1 %; VEL-30-50 ≥ 80 % de la marcha en ciudad; VEL-ALTA ≤ 5 %;
  - las guardas de error, saltos y arrastre siguen; se quita la de cobertura, que contradecía el punto 4 de la orden.
- **Medida del navegador (PR #336)**, aprobada, con una pasada corta tras la fusión de main. Simula `movimiento.js` y
  el navegador que sigue el plan. Hoy en pantalla el bus está quieto a media calle el 20,9 % del tiempo, y solo el
  14,9 % de la marcha va entre 30 y 50 km/h.
- **Candidato M del investigador**, con datos de investigación:
  - cumple todo lo que se ve: quieto en pantalla del 20,9 al 1,0 %; 30–50 km/h el 85,6 % del tiempo;
  - rompe las guardas de error: mediana +4,6 m (límite +1) y p90 +14,1 m (límite +3).

  La decisión está en manos del director en #334; el maestro recomienda aceptar el coste. Lo previó la ficha.
- Lección: el error se mide contra una recta entre GPS sin paradas, así que cualquier bus que pare donde para uno de
  verdad sale penalizado. La medida de la posición real queda como mejora pendiente.

## 17/12/2026 (jueves) · sin versión · La medida de pausas, en `evaluacion_posicion.py` (#326, PR #332)
- El evaluador integra en `evaluar-posicion --pausas` la medida del registro E-2026-12-17-P1: PARADO-FUERA,
  LENTO-FUERA, cobertura de zonas y guardas. Así el veredicto de #326 se da con código revisado.
- Con la misma copia y la misma ventana da cifras idénticas a las del guion del registro. Sin `--pausas`, nada cambia
  (tampoco el análisis diario). 11 pruebas nuevas; «Falla antes del arreglo» en verde. Revisor: APROBADO, y otra vuelta corta para un commit subido tras la aprobación (desgloses por día, línea y franja; sin cambio de cifras).
- El candidato del investigador (cdb1930) cumple todas las guardas con los datos de investigación: PARADO-FUERA de
  5,33 % a 2,34 %, error mediano de 103,0 a 103,2 m, saltos de más de 300 m de 5,2 a 5,6 % (límite +0,5). El
  veredicto con los días reservados es del evaluador.

## 17/12/2026 (jueves) · sin versión · Registro del experimento de pausas en paradas y semáforos (#326, PR #328)
- Reanudamos el trabajo (#324 levantada). Dos carriles: #326 (investigador y evaluador) y la app sin ubicación (#295 →
  #296, frontend-cerca-1).
- El evaluador registra E-2026-12-17-P1 con la referencia del modelo actual:
  - error mediano 103 m y p90 312 m; saltos de más de 300 m, 5,2 %;
  - parado en el mapa, 13,12 %, del que el 85 % es la espera de «nunca hacia atrás»;
  - parado lejos de paradas y semáforos (PARADO-FUERA), 5,33 %.
- Revisor: BLOQUEADO en la vuelta 1, APROBADO en la 2. Bloqueó por tres motivos:
  - la ficha llegó 2,5 min después del primer commit del candidato;
  - la métrica se podía ganar con un bus que se arrastra despacio en vez de esperar en paradas, y el investigador ya
    tenía ese cambio (fe628fb);
  - el sha del guion no era el que midió.
- Arreglo:
  - el orden real, con horas;
  - guardas LENTO-FUERA y quieto-o-lento-fuera, fijadas sin ver cifras del candidato;
  - la referencia, medida de nuevo con el guion publicado: mismas cifras;
  - el investigador revirtió fe628fb.

  Su medida exploratoria sobre datos de investigación no cuenta. La reserva no se ha tocado.
- Lección (en los cuadernos del evaluador): el registro va antes de la primera línea del candidato, y una métrica
  tiene que ser difícil de ganar sin el comportamiento buscado.
- Pendiente para el veredicto: candidato congelado, vídeo de repetición e integrar el guion en
  `evaluacion_posicion.py`. Hallazgo aparte, sin medir: el navegador podría dejar el bus quieto unos 6 s de cada 15 a
  media calle por el ritmo de peticiones. Tarea después del veredicto.

## 16/12/2026 (miércoles) · v0.82.2 · Límite por IP con varias personas tras la misma red (#318, PR #323)
- backend-datos de principio a fin (firmado «Agente: backend»). Revisor: APROBADO en la vuelta 1. Sin probador: no
  cambia lo que se ve.
- Medido en local: una apertura hace 52 peticiones en 10 s; cinco a la vez, 410, y con la ráfaga de 300 se
  rechazaban 11. Ráfaga a 600; ritmo de 600/min por IP, cubo del planificador y tope de 48 simultáneas, igual.
- Pendiente (revisor): el margen sostenido estimado es fino (550 frente a 600/min); medir en producción antes de las
  fechas del jurado. #303 (menos peticiones de recorridos) lo ampliará.

## 16/12/2026 (miércoles) · v0.82.1 · Moveuskadi por la URL pública si falla la directa (#314, PR #321)
- backend-datos de principio a fin. Revisor: APROBADO en la vuelta 1 con tres retoques no bloqueantes, hechos en la
  vuelta 2 (403 reintentable, comprobado con una petición real; `geturl()` en el registro; descripción). Sin probador:
  no cambia lo que se ve.
- Un solo reintento, solo con 403/404 o error de red; la clave del feed sigue siendo la URL directa (idempotencia).
- Pendiente (revisor): contar los reintentos en el estado o avisar con el vigilante si la directa cae para siempre.

## 15–16/12/2026 · sin versión · Órdenes #285, #294, #305 y #324; prioridades nuevas (#326)
- #285: análisis de modern-web-guidance por frontend; el director eligió la opción (a), adoptarlo tras el
  lanzamiento como consulta voluntaria, versión fijada y telemetría apagada (#311). Arreglos a la lista: #306
  (imprescindible) y #307–#310.
- #294: el probador recorrió la app sin ubicación (tres modos, cambio de idea, sin conexión) y el estratega diseñó
  «¿Dónde estás?»; pila #295–#303. El director aprobó con condiciones tres cambios (permiso no al abrir, umbral de
  250 m como zona aproximada, lo elegido a mano manda hasta ⌖); van en decisiones.
- #295 (PR #322): BLOQUEADO dos veces por el mismo asunto (⌖ frente al lugar elegido). Regla de las dos vueltas:
  el estratega escribió la regla completa (copiada en el PR) para la vuelta 3. #296 y #303, a medias en sus ramas.
- #305 (Premios de Datos Abiertos de Euskadi): Parte A («cumplimos si…», categoría General, ≈ 9,75/20 hoy), Parte C
  (#312–#318) y Parte B (borradores en `docs/premios/`, PR #320), con la memoria reescrita según el enfoque del
  director y la declaración de IA con su control humano y sin ocultar que los agentes fusionan sin aprobar cada cambio.
- Aprobados: #319 (disponibilidad, «sin comprobar» hasta la prueba de reinicio del director), #321 (Moveuskadi por la
  URL pública si la directa da 403/404), #323 (ráfaga por IP de 300 a 600).
- #324: desarrollos parados el 15/12 por la tarde con el uso semanal en el 79 %; todo en punto limpio. Solo
  incidencias y peticiones del director hasta el viernes 18/12 a las 18:00.
- 16/12: despliegue nocturno de la v0.82.0 correcto (tras el `aprobar` del director); etiqueta v0.82.0. Reserva
  nocturna del evaluador: ok.
- Incidencias de proceso: dos tandas de navegador coincidieron una vez (frontend-cerca-1 y frontend-mapa-1); anotado
  en sus cuadernos.

## 14/12/2026 (lunes) · v0.82.0 · Estados de carga y error, y bienvenida sin esperas (#140, #282; PR #286)
- frontend-cerca-1 de principio a fin. Revisor: BLOQUEADO en la vuelta 1 (una fila vieja decía «en directo», contra
  la regla C1), APROBADO en las vueltas 2 y 3. Probador APTO, con una propuesta que el equipo hizo obligatoria antes
  de fusionar: una fila vieja daba «4 min» una hora después.
- Decisión del equipo (IA): los datos conservados tras un fallo pasan de minutos a hora de reloj y se quitan los
  pasos ya pasados; si no queda ninguno, «Sin datos ahora». Responde a la pregunta al director de si ocultar la lista
  pasado un tope.
- La bienvenida esperaba a cuatro peticiones en cadena; ahora sale entre 0,5 y 1,2 s. Las paradas se reintentan 3
  veces (10, 30, 90 s) y paran; con 429 no se pide hasta pasado Retry-After.
- Pendiente (propuestas del probador): cuenta atrás de «prueba en N s», aviso en el mapa mientras cargan las paradas,
  repetición de «No se pudieron cargar» en Líneas. Euskera «Duela N min-ko datuak» a B6.

## 14/12/2026 (lunes) · sin versión · Tope del humo de la CI de 15 a 25 min (Q40, PR #288)
- El humo del frontend tardaba 14,5 min con un tope de 15 y se canceló en #287; un trabajo cancelado deja «Calidad
  obligatoria» en rojo y la noche sin despliegue. operacion sube el tope con su prueba; el revisor abre Q40 (sigue
  abierto hasta la matriz por idioma o un aviso automático). Solo CI: no sube versión.

## 14/12/2026 (lunes) · v0.81.3 · Parte de operacion de la orden #276 (PR #287)
- LICENSE con «Garaiz (antes «gipuzkoa mugituz»)» (paréntesis pendiente de confirmar por el director), textos de los
  guiones y unidades sin renombrar nada interno, y User-Agent común en vigilancia y despliegue (copiado en el guion,
  que no importa el paquete, con prueba de igualdad). Para que producción lo use, el director reinstala el guion
  nocturno cuando quiera. Revisor APROBADO a la primera.
- Riesgo visto por el revisor: el humo del frontend tarda ~14,5 min con un tope de 15 y se canceló una vez; va a
  operacion antes de fusionar #286, que añade comprobaciones al humo.

## 14/12/2026 (lunes) · v0.81.2 · Un solo User-Agent «Garaiz» y títulos de la API (#276, PR #284)
- backend-datos-1: `plataforma/comun/identidad.py` con el User-Agent común para las siete peticiones a terceros y
  títulos «Garaiz · API» y «Garaiz · Planificador». Revisor APROBADO a la primera; sin probador (no cambia nada visible
  en la app). Quedan dos User-Agent de operacion (despliegue nocturno y vigilante), en su PR. PR #283 del maestro
  (README y documentación) fusionado sin versión.

## 14/12/2026 (lunes) · sin versión · Nombre antiguo fuera de lo público (orden #276, parte del maestro)
- Inventario publicado en #276: casi todo «mugituz» es historia (CHANGELOG, diario, plan) o interno (órdenes
  `mugituz-despliegue`/`mugituz-experimentos`, túnel, repositorio), que se queda. Se cambia el README (presenta
  Garaiz y su dirección), el título de CLAUDE.md, tres agentes, competencia y una nota al principio del diario y de
  decisiones. Backend (títulos de la API y un solo User-Agent «Garaiz») y operacion (LICENSE) van en sus PR.
- Redirección temporal de transporte.andersein.com a gipuzkoa.garaiz.eus puesta por el director y comprobada; órdenes
  #279 y #275 cerradas (PR #281). Fallos menores de la prueba completa en #282.
- En marcha: frontend-cerca-1 con #140 y la bienvenida tardía (#282), backend-datos-1 con lo suyo de #276. La
  propuesta de destinos recientes (#280, solo diseño) va cuando haya hueco, antes del 18/12.

## 14/12/2026 (lunes) · Una sola dirección: transporte.andersein.com redirige a gipuzkoa.garaiz.eus (#279)
- Orden #279: sin traspaso de favoritos (#274 cerrada con la decisión del director). Prueba completa del probador en
  la dirección nueva con v0.81.1: APTO, sin fallos serios; los cuatro menores van a una tarea de frontend.
- Redirección puesta por el director en Cloudflare (regla «transporte → garaiz» en andersein.com): 302, conserva ruta
  y parámetros; se comprobó con `/?favoritas=dbus%3A5` y `/salud?prueba=1`. Pasará a 301 cuando lo diga el director.
- Nada propio depende ya de la dirección antigua: sin service worker, sin Capacitor todavía, andersein.com no la
  enlaza y `/estado` pasa a mirar `https://gipuzkoa.garaiz.eus/salud`. La app instalada desde la antigua se abre
  como pestaña del navegador: hay que reinstalarla desde la nueva.

## 14/12/2026 (lunes) · v0.81.1 · La app habla de sí misma con gipuzkoa.garaiz.eus (#275, PR #278)
- frontend-marca-2: dirección por territorio en `marca.js` (canonical, og:url, og:image y el enlace de compartir de
  Tus líneas; en http de desarrollo, el propio sitio). Sin redirección ni cambios en datos guardados (#274). Punto del
  favicon de 16 px a 4×4 (decisión del director) y margen del lema en Información (propuesta del probador en #273).
- Revisor APROBADO y probador APTO a la primera. Pendiente: prueba completa en la dirección nueva tras el despliegue
  (criterio 1 de #275) y el esquema https de Android al empaquetar con Capacitor (observación del revisor).
- Orden #277 (repositorio privado) retirada por el director; cerrada sin hacer nada.

## 14/12/2026 (lunes) · v0.81.0 · Garaiz visible y logo (#268, #272; PR #273)
- Orden de la dirección #272: el nombre y el logo nuevos van por delante de #140; el director pidió desplegarlo hoy a
  mano. frontend-marca hizo el PR; tras ver las capturas, el director pidió cuatro cambios (cabecera con «gipuzkoa»
  como texto ≥ 11 px, logo más grande, maskable un 9 % menor, favicon de 16 px sin aguja), que hizo frontend-marca-2.
  Aceptó tres desviaciones: sin modo oscuro en la app, pantalla de carga del manifiesto, lema en Información.
- Hacia las 12:47–12:50 (14/12) se pararon solos el revisor del PR #273 y frontend-marca (ya entregado); nadie los paró y el uso estaba en normal (62 % semanal). Coincide con el reinicio de la ventana de 5 h (12:40). Se relanza frontend-marca-2 con la nota de relevo.
- Orden #275: gipuzkoa.garaiz.eus responde desde hoy (Cloudflare, del director); la dirección antigua sigue sin
  redirigir. La app hablará de sí misma con la dirección nueva en un PR aparte, con el punto del favicon de 16 px.
  Favoritos al cambiar de dominio: #274 (espera-director).
- Permiso puntual del director (no regla general): tarea nocturna de `equipo` a las 00:05, sin modelo, que reserva
  los días del evaluador para la base de experimentos (instalada hoy) y se apaga sola a partir del 22/12; registro de
  una línea por noche sin fechas. Margen «prudente» elegido por el director (#264): PR #271, espera al veredicto.

## 14/12/2026 (lunes) · v0.80.4 · Accesibilidad para las tiendas (#139, PR #270)
- frontend-fichas-1 de principio a fin: revisor tres vueltas (bloqueo por placas sin `estiloPlaca` y axe sin huella;
  luego APROBADO dos veces) y probador dos vueltas (CAMBIOS: número del bus del mapa en blanco junto a la placa oscura,
  y asa que anunciaba un estado en el ordenador). Fallos nuevos cada vez: no aplica la regla de las dos vueltas.
- Decisión del equipo (IA): regla de tinta del 10 % propuesta por el probador; el verde oliva conserva el blanco.
- axe-core da 0 fallos a 360, 390, 900 y 1280 px en es, eu y en con los datos del humo. Q27 sigue abierto: Safari,
  móvil real, VoiceOver y TalkBack; número del bus «fantasma», borde de campos y créditos del mapa. Euskera nuevo a B6.
- Propuesta de margen de #264 C publicada (espera-director): recomendación «prudente», 1 de cada 20 buses perdidos por
  unos 30 s de espera; las peores líneas por acierto son 46, 36, 37, 24, 31 y 33, no 5, 19 y 16.

## 14/12/2026 (lunes) · v0.80.3 · Medida A de la orden #264 (PR #269) y registro de experimentos (PR #262)
- **Qué**: modelos-evaluador. LL-ANTES y MAPA-DETRÁS a diario (informe, panel, fila), el método de producción (C)
  declarado en el panel y la ocultación de días reservados por regla. 13 pruebas (1014). #262: registro de
  experimentos con H1–H3 literales y las condiciones de #264, H2 primero y sobre C. Días reservados nuevos, solo
  fuera del repositorio; la base no se podrá preparar hasta que pase el primero.
- **Revisión**: #262 bloqueado una vez (fichas no literales, fechas a la vista); #269 dos (la ocultación revelaba las
  fechas; faltaba el cuaderno). Abre Q39. Los cuadernos de modelos y operacion pasan a la zona de su agente.
- **Accesibilidad (#270)**: bloqueada una vez (placas sin `estiloPlaca` en Cerca y parada, axe-core sin hash, CI sin
  correr); en arreglo. **Garaiz**: nombre «Garaiz – Gipuzkoa» y subtítulo «Bus, tren y bici, en directo».

## 14/12/2026 (lunes) · v0.80.2 · Parado en el mapa por causa (#106, PR #261)
- **Qué**: modelos-evaluador. Desglose del «parado en el mapa» (13 % del tiempo el 9/12) por causa, línea y hora, en
  el informe, el panel y la fila diaria (`parado_mapa`, `terminado_utc`, `duracion_s`). Aditivo en `/api/analitica`;
  memoria del análisis sin cambios. 13 pruebas (1001). Revisor aprobado a la primera; Q21 al día. Las primeras cifras
  reales saldrán en la pasada de las 04:30 tras desplegar.
- **Orden #266**: acuse de #257, #264, #265, #266, #267 y #268. Decisiones del director para Garaiz: lema A (con
  «tiempo real» verificado para bus, tren y bici, y subtítulo de ≤ 30 caracteres por hacer) e identificador
  `eus.garaiz.app`; logo e iconos de #268. Base de experimentos (#263) fusionada: la instala el director el 15/12.
- **Uso**: 14/12 a las 09:10, semanal al 56 %.

## 14/12/2026 (lunes) · Base de experimentos (#91, PR #263) y vuelta a la predicción
- **Contexto**: el director levanta la pausa para la predicción de los autobuses, antes que la cola de «¿A dónde vas?».
  El investigador (#260) diagnostica la cola de errores (lo que ve el usuario: 76,5 s, p90 168 s; D, el respaldo,
  gana en ruta) y deja tres hipótesis registradas antes de cualquier resultado. Para probarlas falta el histórico.
- **Qué**: operacion (PR #263). `mugituz-experimentos` restaura la copia verificada de las 03:30 en un PostgreSQL 17
  aparte (127.0.0.1:55432): `exp_completa` (evaluador) y `exp_investigacion` (sin los días reservados), de solo
  lectura, con regla de sudo de órdenes exactas. Lo instala el director con `instalar.sh` tras el despliegue nocturno.
  Decisiones del director: dentro del slice de `equipo`, siempre encendida, renovación a demanda. 31 pruebas (988).
- **Revisión**: revisor bloqueó una vez (falla antes sin hacer; los lectores podían escribir con `lo_*`; `legado_dbus`
  sin filtrar los días reservados); aprobado en la 2.ª. Q38 abierto hasta la primera `preparar`. Cuadernos nuevos de
  operacion y modelos-investigador. Sin versión: no cambia lo que se despliega en la app.

## 14/12/2026 (lunes) · v0.80.1 · El paseo se dibuja por la calle (#255, PR #258)
- **Qué**: frontend-cerca-3. `trazoPie` en `viaje.js`: dibuja `trazado` si es válido (todo o nada; tope 5000, reducido
  a 400; extremos a ≤ 300 m del tramo, que caza `[lon, lat]`); si no, la recta. 7 pruebas (955). Hecho en paralelo
  con #259 sobre un contrato fijado por el maestro de antemano.
- **Revisión y prueba**: revisor aprobado a la primera, con dos observaciones arregladas en una tanda corta. Probador
  sobre el conjunto `maestro/conjunto-14-12`. `planifica.js` está en su tope de 400 líneas.
- **Vuelta a la pausa**: con #255 cerrado, el equipo para hasta nuevo permiso del director.

## 14/12/2026 (lunes) · v0.80.0 · A pie, por la calle (#255, PR #259)
- **Qué**: backend-planificador-1. Grafo peatonal propio desde el extracto OSM (`planificador/pie.py`): 148.501
  vértices, ~80 s y ~200 MB al construirlo una vez por semana, 49 MB en `datos/calles/`, +85 MB en el planificador
  (pico ~800 de 1 GiB). «Solo a pie», accesos, bajadas y transbordos por la calle; `trazado` en los tramos a pie.
  Batería igual (10/10, 0 rodeos, 0 gemelas; 14 primeras opciones idénticas). 23 pruebas (948).
- **Revisión**: revisor bloqueó una vez (fichero corrupto no se rehacía en 7 días; grafo incoherente daba 500); el
  mismo agente lo arregló en 20 min y aprobó en la 2.ª. Cierra Q37 b. Probador sobre el conjunto con #258.
- Autorizado por el director el 13/12 a las 22:50 como única tarea durante la pausa.

## 13/12/2026 (domingo) · v0.79.2 · Buscador con cercanía (#250) y pausa
- **Qué**: frontend-cerca-2 (PR #256). `buscalugar.js` manda `cerca` (3 decimales): ubicación útil, lo elegido en
  «Desde» o el lugar de Cerca. 4 pruebas Node y humo con API simulada (925). Solo frontend.
- **Revisión y prueba**: revisor bloqueó una vez (rama atrás de main: el mínimo bajaba); aprobado en la 2.ª. Probador
  APTO sobre el conjunto `maestro/conjunto-13-12b` (main + #254 + #256): Egia → Lasarte sin la cadena, Donostizarra →
  Kursaal con el 18, barrido de 360 viajes frente a main sin ninguno vacío nuevo; Anoeta desde Gros, en es/eu/en.
- **Propuestas del probador para cuando se reanude**: con «Egia, barrio» la cadena 9 › 40 › T1 sigue (sale 1 min
  después que el T1 y van en el mismo tren: misma llegada y mismo vehículo final → quedarse con menos transbordos);
  «Lasarte» propone antes Lasarte (Lazkao) que Lasarte-Oria; la etiqueta del lector repite el municipio.
- **Corrección**: en la entrada de 0.78.1, el probador sí dio APTO (decía «pendiente»).
- **Pausa** (orden del director, 13/12 por la noche): terminadas #254 y #256, el equipo para para guardar uso semanal
  y no empieza nada nuevo (#255 en cola) hasta que el director dé permiso. Despliegue a las 04:00 con 0.79.2.

## 13/12/2026 (domingo) · v0.79.1 · Opciones peores en todo (#252)
- **Qué**: backend-planificador-2 (PR #254). Filtro antes del recorte a N, con horas comparadas en minutos (la cadena
  salía 12 s después del T1 y se salvaba). Se salva si ahorra 5 min a pie por transbordo de más (decisión del equipo:
  encaja con el coste de transbordo del planificador; con 5 min fijos, el caso del issue seguía saliendo). Las de
  «andar poco» se juzgan ya retrasadas para no perder el 18 de Donostizarra → Kursaal. Batería igual (10/10, 0 rodeos,
  0 gemelas); 1.600 consultas: ninguna primera opción llega más tarde. 4 pruebas (921). Afecta a `planificador`.
- **Revisión**: revisor bloqueó una vez (el retraso no tenía prueba; ahora la tiene y falla con dos mutaciones);
  aprobado en la 2.ª. Pendiente: viaje de noche en la batería (Q37 d), espera la captura de Maps del director.

## 13/12/2026 (domingo) · v0.79.0 · Resultados que caducan (#247)
- **Qué**: frontend-cerca-1 (PR #247). Hora de salir tachada y aviso en la fila cuando caduca; ↻ de 44×44 en la
  cabecera de la hoja (decisión del director tras replantear el estratega: el botón flotante tapaba una fila). Solo
  frontend. 3 pruebas (917).
- **Revisión y prueba**: revisor, una vuelta bloqueada (medianoche, salto de 50 px). Probador: CAMBIOS en la 1.ª y la 2.ª
  vuelta (el botón tapaba la opción buena; salto con letra grande). Se aplicó la regla de las dos vueltas: replanteó el
  estratega, eligió el director y salió APTO en la 3.ª (ninguna fila se mueve al décimo de píxel, en es/eu/en, de 360 a
  1280 px). Mismo agente de principio a fin.
- **Pendiente** (propuestas del probador): dibujar el ↻ en SVG y subirlo a 48×48; la búsqueda se pide dos veces al
  elegir «Salir a las…».

## 13/12/2026 (domingo) · v0.78.5 · De noche, sin esperas de horas (#251)
- **Qué**: backend-planificador-2 (PR #253). Fuera las esperas de transbordo de más de 60 min (con salto de búsqueda
  para no quedarse sin opciones) y «solo a pie» siempre calculado hasta 90 min, ofrecido si dura ≤ 30 min o llega
  antes. Batería: los 14 viajes con las mismas opciones que main. 8 pruebas (914). Afecta a `planificador`.
- **Revisión y prueba**: revisor APROBADO a la primera (abre Q37: paseo en línea recta ×1,3, espera de 61–65 min sin
  opción, salto de búsqueda, batería sin viaje de noche). Probador APTO, pero encontró paseos imposibles cruzando la
  bahía de Pasaia (ya pasaba en main en paseos cortos): #255.
- **Pendiente**: #255 (a pie por la calle); #252 (opciones peores en todo), en curso sobre esta rama.

## 13/12/2026 (domingo) · v0.78.4 · El buscador encuentra la catedral y los santuarios (#235)
- **Qué**: backend-planificador-1 (PR #249). El callejero guarda templos (catedral, basílicas y santuarios por nombre,
  también dibujados como relación; iglesias corrientes con menos peso) y `/api/v1/lugares` acepta `cerca=lat,lon`
  (umbral de 5 km y 3 veces más cerca). El callejero sube de versión y se rehace solo la primera noche (~65 s, 247 MB).
  13 pruebas (906). Afecta a `planificador`.
- **Revisión y prueba**: un bloqueo del revisor (cercanía sin umbral: «Hondarribia» desde Zumaia daba una parada de
  Arrasate). Probador APTO: «Buen Pastor» y «Catedral» dan la catedral en es/eu/en; el plan hasta ella se calcula.
- **Decisiones**: del director, el botón ↻ en la cabecera para #247 (anotado en decisiones); del equipo, el umbral de
  cercanía y los criterios de #234/#236/#251.
- **Pendiente**: #250 (el frontal manda `cerca`); propuestas del probador: tipo del lugar en la sugerencia, nombre que
  coincidió en castellano, sinónimos («Loinaz», «Cathedral»).

## 13/12/2026 (domingo) · v0.78.3 · Los trenes ya no retroceden en Amara (#240)
- **Qué**: backend-datos-2 (PR #248). El túnel viejo de Lugaritz ya lo quitaba #222; lo que fallaba era Amara
  (espuelas de 130–160 m a la playa de vías vieja) y dos quiebros en Herrera. El saneado quita espuelas y quiebros
  solo en trazados de tren o metro, sin alejar ninguna estación; `red.VERSION` 6 (las redes se rehacen al arrancar).
  18 de 554 trazados cambian, todos de Euskotren. 8 pruebas (893). Afecta a `planificador`.
- **Revisión y prueba**: revisor APROBADO a la primera (Q36 sigue abierto: la cascada de quiebros no tiene tope).
  Probador APTO: con main el E1 aparecía 100 m al norte de Amara 10 s después de salir; con la rama, siempre adelante.
- **Pendiente**: #245 (tramo enganchado a un lazo, caso general en `tramos.py`); propuestas al estratega: al seguir
  un tren desde tu parada, encuadrar tren y parada; «Ver en el mapa» de la E1 abre en Ermua.

## 13/12/2026 (domingo) · v0.78.2 · Un solo extracto de OSM para todo (#241)
- **Qué**: backend-datos-1 (PR #246). El callejero usa `osm.Extracto` (una descarga semanal con md5 y cerrojo común
  con vías y bidegorris); pico del callejero 382 → 231 MB; `/api/v1/estado` añade `osm` con fecha y último error de
  las tres capas; límites municipales con todos sus anillos (Zaldibia, Ataun). 6 pruebas (885). Afecta a `planificador`.
- **Revisión**: revisor APROBADO a la primera, con medición propia (381 → 229 MB; 14.327 entradas iguales salvo 2 del
  enclave de Zarautz). Q36: memoria y vigilancia cerradas. Sin probador: no cambia lo que se ve.
- **Producción (0.78.1, desplegada por el director a media tarde)**: la capa de vías ya es la del extracto del 12/12
  (1.099 vías); los bidegorris se renuevan cuando cumplan 7 días (14/12). El probador dio APTO a #244 (0.78.1).

## 13/12/2026 (domingo) · v0.78.1 · Cada operador, a la vista en las paradas juntas (#198)
- **Qué**: frontend-mapa-2 (PR #244). `carasPila` pinta primero una parada por operador y rellena hasta 3. El humo
  recorre las 383 pilas reales de Donostia de z15 a z19: con main 16 escondían un operador, con la rama ninguna.
  3 pruebas (879).
- **Revisión y prueba**: revisor APROBADO a la primera; probador (pendiente al escribir esto).
- **Pendiente**: una marca suelta medio encima de la pila de Loiola parece una cuarta cara (ya en main); qué hacer con
  4 operadores distintos lo decide el estratega si llega a pasar (no hay casos en Donostia).

## 13/12/2026 (domingo) · sin versión · Pruebas del planificador a cualquier hora (#214)
- **Qué**: backend-planificador-1 (PR #243). Las pruebas del planificador fijan el reloj con zona; la de madrugada
  fallaba entre 22:00 y 00:00 UTC porque pedía el día de la máquina (UTC) y la API usa el de Madrid. Se repiten a las
  23:37 UTC y en las vísperas de los cambios de hora de 2027. Solo pruebas: 11 nuevas (876).
- **Revisión**: un bloqueo del revisor con pruebas de mutación: 30 de las 36 repeticiones no detectaban nada (instantes
  que no cambian el día de Madrid). En la segunda vuelta cada repetición detecta al menos una de seis mutaciones.
- **Pendiente**: un solo `hoy()` de Madrid en servicio y API (#171).

## 13/12/2026 (domingo) · v0.78.0 · Cada opción dice a qué hora salir y cuánto andas (#234)
- **Qué**: frontend-cerca-1 (PR #239), con el plan del estratega. Fila de tres líneas (salida de casa – llegada y
  duración; placas, hora de subir y parada; etiqueta, minutos a pie y directo/horario), orden por llegada, fila «A
  pie», «1 h 5 min» como Google Maps, «Llega antes» solo sin empate y la nota «N opciones» ya no queda partida.
  `humo.py` mide ahora la fila «A pie» y el orden. 14 pruebas (865 en total con #237 y #238).
- **Revisión y prueba**: un bloqueo del revisor (CI roja: la hoja no llegaba a la primera opción en eu con letra
  grande; el autor se fiaba de un humo propio). Probador APTO en el conjunto. Primer conjunto de tres PR de la
  semana de prueba: un solo pase del probador para #237, #238 y #239, sin fallos de integración.
- **Propuestas abiertas**: con la misma llegada, primero la de menos transbordos (estratega); #235 (buscador:
  «Anoeta»); el Intercity a Tolosa se dibuja recto; #236 (hora de salir ya pasada). Euskera nuevo, a revisión (B6).

## 13/12/2026 (domingo) · v0.77.7 · Los Euskotren, sobre la vía que ves (#219)
- **Qué**: frontend-mapa-1 (PR #237). El tren y su tramo se proyectan sobre la vía dibujada (≤250 m; si no, sin
  tramo); el seguimiento usa el mismo punto; `cercanos` corrige el radio en longitud con cos(lat). 4 pruebas (851).
  Simulación: 371 posiciones de Euskotren a >50 m de la vía quedan encima; coste ~0,1 ms por tren.
- **Revisión y prueba**: tres vueltas del revisor (regresión del halo al seguir un tren; CI y pase visual pendientes).
  Probador APTO en el conjunto: Añorga–Errekalde es lo que más se nota.
- **Pendiente**: el recorrido seguido (`/api/plan/tramo`) a veces corta por el parque en Amara porque engancha un
  trazado con el túnel viejo (issue nuevo, backend-datos); T0 suelto en Aiete hasta ver #222 en producción; #240.

## 13/12/2026 (domingo) · v0.77.6 · Vías y bidegorris desde Geofabrik (#226)
- **Qué**: backend-datos-1 (PR #238). Extracto semanal del País Vasco de Geofabrik (md5, ≤300 MB, reintentos, solo
  download.geofabrik.de), leído en local con pyosmium (ya en la imagen): 1.099 vías y 2.159 bidegorris, ~33 s y
  100–160 MB por capa. Si falla, la capa anterior y otro intento en 6 h. Fuera Overpass. Cuaderno backend-datos.md (#231).
  12 pruebas (847). Afecta al servicio `planificador`; la primera visita tras desplegar descarga ~70 MB en segundo plano.
- **Revisión y prueba**: revisor APROBADO a la primera (Q36: la fuente queda resuelta, falta verlo en producción;
  el saneado de trazados sigue abierto). Probador APTO en el conjunto con #237 y #239.
- **Pendiente**: #241 (el callejero descarga su propia copia: riesgo de memoria) y #240 (E1/FCC por el túnel viejo).
  Operacion comprueba por la mañana `datos_osm_utc` en `/api/v1/vias`.

## 13/12/2026 (domingo) · sin versión · Plantilla del PR con firma y nota de relevo (#232)
- **Qué**: operacion (PR #242). La plantilla del PR empieza con `Agente:` y `Tarea:` y termina con `## Nota de relevo`,
  como piden las órdenes #221 y #229. Revisor APROBADO a la primera; sin probador (no se ve en la app).
- **Cuaderno común**: tres errores de hoy que no repetimos (pgrep que se encuentra a sí mismo, «0 fallos» de un
  humo propio en vez del de la CI, fichero de pruebas sin dueño).

## 13/12/2026 (domingo) · v0.77.5 · Rutas más sensatas (#216)
- **Qué**: backend-planificador-1 (PR #224). Acceso a pie hasta 900 m en línea recta al destino, coste por andar más de
  400 m, una segunda búsqueda «andar poco», dominancia solo entre las opciones que se quedan y poda de rodeos y gemelas.
  6 pruebas (835 en total). Afecta al servicio `planificador`.
- **Revisión y prueba**: dos bloqueos del revisor (empates en la dominancia; conflicto y comentarios desfasados).
  Probador APTO, a solas: Intxaurrondo → Boulevard da T1 hasta Kontxa-Zentroa + 580 m a pie (lunes 08:15) y ya no
  da Altza + 13 (domingo 08:21). Los 14 viajes de referencia del director cumplen (batería #227).
- **Abierto a partir de la prueba**: #234 (hora de salida, minutos a pie y etiqueta en cada fila; con 900 m de acceso
  la hora del vehículo ya no basta) y #235 (buscador de lugares: Buen Pastor, Catedral, Anoeta).

## 13/12/2026 (domingo) · v0.77.4 · Los trenes, sobre su vía (#220)
- **Qué**: backend-datos-1 (PR #222). Trazados de tren sin saltos atrás y capa de vías ampliada a Hendaia, Ermua y
  Traña. Estaciones a más de 150 m de su vía: de 31 a 4. 13 pruebas nuevas (829 en total). Afecta al servicio
  `planificador`, que hay que desplegar con este cambio.
- **Revisión y prueba**: el revisor pidió quitar maps.mail.ru (un servidor de terceros nuevo es decisión del director)
  y registró Q36 (capa de vías sin renovar mientras Overpass no responda; saneado por heurística). Probador APTO en el
  conjunto con #223.
- **Pendiente**: el túnel nuevo Lugaritz–Kontxa no estará en la capa hasta el extracto semanal de Geofabrik (#226);
  #219 (iconos de tren pegados a la vía visible) va después.

## 13/12/2026 (domingo) · v0.77.3 · «Cerca de ti» al día en la ficha de una línea (#208)
- **Qué**: frontend-fichas-1 (PR #223). La ficha pedía «Cerca de ti» una vez; ahora se refresca con las burbujas (misma
  respuesta si la línea está en el mapa o en favoritas), con contador por llamada para descartar respuestas viejas o
  sin ubicación. 8 pruebas (816 en total).
- **Revisión y prueba**: tres bloqueos del revisor (carrera de respuestas; faltaba la prueba del contador; conflicto
  con main tras #218). Probador APTO en el conjunto con #222 (primera prueba de conjunto de la semana, #221).
- **Pendiente**: la lista «Todas las paradas» de la ficha tampoco se refresca (issue nuevo); posible salto de 113 px
  en iPhone cuando llega el GPS con la lista desplazada (confirmar en un iPhone real); la burbuja se corta a 900 px
  (también en main).

## 13/12/2026 (domingo) · sin versión · Semana de prueba: paralelo con límites, firma y cuadernos (#221, #229)
- **Qué**: dos órdenes de la dirección general, decididas por el director, a prueba del 13 al 18/12: como mucho tres
  agentes de desarrollo a la vez sin compartir ficheros, el mismo agente hasta el final de su tarea, pruebas con
  navegador de una en una, el probador sobre el conjunto, regla de las dos vueltas, firma `Agente:`/`Tarea:` en cada
  commit, nota de relevo en el PR, cuadernos por especialista (`docs/equipo/cuadernos/`) y medición
  (`docs/equipo/semana-prueba.md`). Nuevo apartado «Órdenes de la dirección general» en CLAUDE.md.
- **Fallo del maestro**: la #221 estuvo una hora sin acuse y, mientras, hubo cuatro ramas de desarrollo abiertas a la
  vez y tres probadores con navegador en paralelo (carga 7–8 sobre 4 núcleos). El maestro no miraba los issues
  `direccion` fuera de `/avanzar`, y cuando el director dijo «atiende a dirección» no lo entendió. Corregido: se
  pararon dos probadores y la regla queda en CLAUDE.md y en el cuaderno común.
- **Se revisa el viernes 18/12**; resumen con cifras el jueves 17/12 por la noche.
## 13/12/2026 (domingo) · sin versión · Batería de viajes de referencia frente a Google Maps (#227)
- **Qué**: backend-planificador-2 (PR #228). `python -m plataforma referencia` planifica los 14 viajes que el director
  consultó en Google Maps para el lunes 14/12 sobre una red fijada por fecha y huella SHA-256 de 21 GTFS, y mide la
  llegada frente a Maps, rodeos y opciones gemelas. `--raptor` compara otra versión del planificador sin tocarlo.
- **Resultado**: el planificador de main cumple (10 de 10 principales a ≤ 5 min de Maps, 0 rodeos, 0 gemelas; Lasarte →
  Ibaeta 22 min antes, Hernani → Boulevard 6 min antes). #224 aún no: una gemela en Eibar → Garaia y otros dos ajustes.
  Todas las líneas de Lurraldebus y Renfe de Maps están en nuestra red ese día.
- **Revisión**: un bloqueo serio y bien visto: `--descargar` podía dejar un ZIP en el archivo de los recolectores que
  `ultimo_por_carpeta` tomaría para siempre como el más reciente, congelando la red de producción. Arreglado con otra
  estructura y destinos rechazados; APROBADO en la segunda vuelta. Pendiente: paso de CI propio (operacion).

## 13/12/2026 (domingo) · v0.77.2 · Todas las paradas al volver al mapa (#215)
- **Qué**: frontend-mapa-1 (PR #225). No era Cerca, era el salto de zoom sin animar a otra zona: markercluster 1.5.3
  con la animación activa solo abría las pilas del zoom anterior y no metía las paradas sueltas de fuera del encuadre
  de antes. Una línea: `animate: false` en el grupo de paradas. Humo `comprobar_paradas_tras_cerca` (9/16 → 16/16).
- **Revisión y prueba**: revisor APROBADO a la primera (abre Q35: las burbujas de buses podrían tener el mismo riesgo,
  menor); probador APTO con datos reales (producción 45/46 → rama 46/46; 168 pasos de zoom sin parpadeos).
- **Pendiente** (al estratega): resaltar en el mapa la parada cuya hoja está abierta. El probador vio producción
  rechazar conexiones unos instantes durante la prueba; lo mira operacion por la mañana.

## 13/12/2026 (domingo) · v0.77.1 · El viaje, solo en el mapa (#217)
- **Qué**: el director vio, con la 0.77.0 recién desplegada, líneas roja y azul sobre el viaje. Frontend (PR #218):
  eran los tramos de Renfe y Euskotren hasta su próxima estación, en el pane `tramos`, que la atenuación de #203 no
  cubría; con `#mapa.planificando` se ocultan `overlay`, `tramos`, `bidegorris` y `lineaSel`. Humo
  `comprobar_viaje_sin_lineas` y 2 pruebas en test_frontal (793). Revisor APROBADO, probador APTO con datos reales.
- **Decisiones del director** (13/12): vías y bidegorris del extracto semanal de OpenStreetMap, sin Overpass (#226);
  planificador descongelado, con capturas de Google como referencia; «Llegar a las…» tras la siguiente entrega;
  paradas y vehículos atenuados con un viaje. Pidió doblar agentes: hoy trabajan tres frontend y dos backend en
  paralelo (#216, #220/#222, #215/#225, #208/#223).
- **Pendiente** (al estratega, del probador): resaltar el vehículo del propio viaje en directo; conservar el viaje al
  cambiar de pestaña; trazado del 13 recto sobre el río entre Gros y Boulevard; «Va 1:15 tarde» junto a «Según Dbus:
  a su hora» en la ficha de un bus.

## 13/12/2026 (domingo) · v0.77.0 · «¿A dónde vas?» en Cerca (#203, PR 2 de 3)
- **Qué**: el director reabrió el planificador como «programar una salida» (12/12). PR #209 (frontend): campo en
  Cerca, «Cuándo» con «Salir a las…», lista de opciones y viaje en el mapa; sustituye a Planifica. Se apoya en
  0.75.3 (#204, madrugada y 503) y 0.76.2 (#211, ids de lugar estables).
- **Revisión y prueba**: nueve vueltas. El revisor bloqueó por CI sin ejecutar, reintentos sin prueba y privacidad;
  por un encuadre con temporizador fijo (falla 3/10 con carga); por el zoom mínimo animado y `maxBounds` corto
  (Oñati a 390); por paradas perdidas al rehacer las rejillas por trozos (2180 → 385); por un `getMinZoom` en
  `chunkProgress`; por un reencuadre que deshacía los gestos; y por «Ver en el mapa» con un `setMinZoom` animado.
  El probador dio CAMBIOS cuatro veces (ids de lugar según el día —llevaba a otro sitio en silencio—, ruta bajo la
  hoja, viajes largos, markercluster roto por debajo de zoom 11, salida bajo ⌖/«i») y APTO en las dos últimas.
  Cada fallo tiene su paso de humo. Pruebas 760 → 791. Probador: «Salir a las…» para dejar claro que la hora es de
  salida; «Llegar a las…» queda a decisión del director.
- **Pendiente** (al estratega): llegar a una hora; orden del buscador (Lasarte da Lazkao primero); duración y
  transbordos en la fila; conservar el viaje al cambiar de pestaña; orden sin ubicación; «·» suelto de la nota.
  Issues: #213 (Q34), #214 (prueba por hora), #215 (Urbieta 6/13 paradas tras Cerca, también en producción).
- **Despliegue nocturno 13/12**: a las 04:00 salió la 0.76.2 (con la 0.76.1) desde 3ec7952, «desplegado» en 4 min.

## 12/12/2026 (sábado) · sin versión · Humo estable: las dos intermitencias eran del humo (#193)
- **Qué**: en los últimos 100 runs de Calidad, 12 fallos intermitentes (9 «toque a 26 px», 3 «not attached») que
  obligaban a relanzar; hoy, cuatro relanzamientos. PR #212 (frontend): (1) se medía la parada con el mapa aún
  animando (zoom 19→16 y deslizamiento de markercluster) y el toque caía a ≤22 px del centro final → `esperar_mapa_quieto`
  antes de medir, con tope de 5 s y fallo explícito; (2) Cerca repinta cada 20 s y `tocar` medía y tocaba por pasos →
  un solo `tap` de Playwright, que además falla si algo tapa el control. La app no cambia.
- **Pruebas**: ambas causas reproducidas en main (12/12 y 2/3) y 20 pasadas seguidas sin fallo con el arreglo;
  «falla antes» 49017114011; 775 → 778. Revisor: APROBADO; registra **Q34** (real, de usuario): una ficha abierta
  durante un zoom animado pierde el recentrado de `abrirTarjeta` y la parada puede quedar bajo la hoja.

## 12/12/2026 (sábado) · v0.76.2 · Ids de lugar estables en el planificador (#210)
- **Qué**: al hacer «¿A dónde vas?» (#203), frontend vio que `planificar` daba 404 a ids de `/api/plan/lugares`
  según la fecha (Tolosa: 200 el 12, 404 el 13, 200 el 14). Causa (backend, PR #211): el id era el orden del lugar
  en la red de cada día; con paradas distintas se desplazaba y a veces llevaba a otro lugar en silencio. Ahora
  `L` + 10 hex (SHA-1 de municipio, nombre, tipo), válido de hoy a hoy+7; el proxy del mapa reenvía `Retry-After`.
- **Revisión**: el revisor bloqueó dos veces. La primera, con razón de fondo: subir `red.VERSION` 3 → 4 no rehacía
  las redes guardadas de mañana a +6, y tras el despliegue se habrían perdido los búhos de madrugada y las fichas de
  otros días habrían quedado en 503 durante días. Ahora `version_guardada` lee la versión de los primeros 64 bytes y
  esas redes se rehacen solas. La segunda, por la ejecución «falla antes» (49010336732). Q26 (d) cerrado; Q33 (#209)
  se cierra al fusionar #209. Pruebas 760 → 775.
- **Revisión de la mañana**: la primera vuelta tras el despliegue rehace unas 8 redes (~15 s cada una); comprobar
  «Red del <mañana>» y los «Horario del …» en el registro del planificador.

## 12/12/2026 (sábado) · v0.76.1 · ⌖ centra tu punto en lo visible (#205)
- **Qué**: queja del director y de varios usuarios: tras ⌖ el punto quedaba bajo la hoja y no lo encontraban.
  `setView` centraba en todo el mapa. PR #206 (frontend): `centrarEnVisible` descuenta cabecera, barra y hoja o
  panel; zoom 17; punto de 22 px con halo y pulso de 1,8 s (sin él con reducir movimiento).
- **Revisión y prueba**: el revisor bloqueó una vez: en ordenador, Cerca → ⌖ dejaba el punto 190 px a la derecha
  porque Leaflet no se enteraba de que el panel lo estrechaba (ahora `invalidateSize` al cambiar de vista), y la
  bienvenida deshacía el centrado. Probador: APTO (±1 px del centro libre a 360/390/960/1280; producción lo dejaba
  bajo la hoja). Pruebas 752 → 760 (fusión con 0.76.0 resuelta por el maestro: solo añadidos).
- **Despliegue**: 0.76.0 la desplegó el director a mano (el guion ya se había usado hoy para la 0.75.3); etiqueta
  v0.76.0. La 0.76.1 sale en el despliegue nocturno de las 04:00.
- **Pendiente** (al estratega): al entrar en Cerca sin tocar ⌖ el punto queda en el borde bajo las marcas
  numeradas; el aviso «Buscando tu ubicación…» tapa «Usar el centro del mapa»; círculo de precisión; #207 (⌖ en
  Líneas, Favoritos e Info en ordenador, letra grande en «Cerca de ti») y #208 («Cerca de ti» congelada).

## 12/12/2026 (sábado) · v0.76.0 · Lasarte: el mapa y la ficha cuentan lo mismo (#199)
- **Qué**: captura del director en Lasarte: burbuja «T1 7 min → Lasarte» en Errekalde, otra de la Recalde a 9 min y
  sin topo en la estación. El estratega planteó qué debe enseñar el mapa; **decisión del equipo (IA)**: destino real
  del próximo viaje, nada de burbujas con la ficha abierta, la T1 se llama «Topo» y no se ofrece la parada de cabecera.
  PR #200 (backend, `favoritas()`) y #201 (frontend), juntos.
- **Revisión y prueba**: el probador dio CAMBIOS una vez (la 27 «sin más hoy → Antiguo» a 1,2 km; Favoritos y Líneas
  decían «→ Hendaia» del tren a Irun) y el revisor bloqueó dos veces el #201 (etiqueta de destino sobrante en la 28,
  solapes a 360 px con destinos largos; luego, CI sin ejecutar por conflicto). La regla quita ahora el sentido entero
  con sus variantes cortas: sentidos nuevos sin salidas 18 → 0 en 3720 consultas de Dbus y Euskotren. Segunda vuelta
  del probador: APTO en 45 combinaciones (es/eu/en, 360/390/1280). Pruebas 735 → 752.
- **Pendiente** (propuestas del probador, al estratega): «Cerca de ti» de la ficha de línea no se refresca mientras
  el mapa sí; con letra grande «→» queda solo al final de línea y una línea empieza por «·»; la burbuja doble abre un
  solo andén; «· Topo» en estaciones con varias líneas. Lurraldebus sin recorrer (su GTFS no está en local).
- **Despliegue**: el director desplegó la 0.75.3 a las 17:08 (`nocturno` a mano, «desplegado» en 3 min); etiquetas
  v0.73.1 a v0.75.3 subidas.

## 12/12/2026 (sábado) · v0.75.3 · Planificador: búhos de madrugada, 503 mientras se prepara (#202)
- **Qué**: el director reabre el planificador como «programar una salida» (versión mínima), en la cola detrás de
  Lasarte (#199). PR 1 de 3 (backend, #204): desde las 20:00 se añade la madrugada siguiente; red sin preparar → 503
  con `Retry-After` y preparación aparte; como mucho 3 redes en memoria; sin tiempo real para otra fecha.
- **Revisión**: el revisor bloqueó una vez con una sonda: cachés que retenían redes fuera de `redes`, 4 Planificadores
  con 4 peticiones simultáneas y un gzip dañado que daba 500 para siempre. Arreglado: cachés vaciadas, `_lock_plan`,
  cuarentena sin borrar (`red_multimodal/cuarentena/`) y reconstrucción, espera de 30 s a 15 min tras un fallo.
  Q31 (503 sin fin si la preparación falla siempre) mitigado y abierto; Q32 nuevo (nadie limpia la cuarentena).
  Pruebas 718 → 735; «falla antes» 48980326074 y 48984453759.
- **Pendiente**: medir de noche la memoria del planificador (`docker stats`); «mañana a las 23:30» solo da el búho si
  la red de hoy+2 está preparada. Sin probador: no cambia nada visible.
- **Corrección del maestro**: unas marcas de conflicto que dejé en `docs/calidad/README.md` al fusionar (Q29/Q30) las
  quitó el revisor en esta rama. Desde ahora compruebo que no quedan marcas antes de cada fusión.

## 12/12/2026 (sábado) · v0.75.2 · Pilas de paradas con la cara de cada operador (#195)
- **Qué**: queja del director sobre la 0.75.1 (Urbieta 38: la cara de Lurraldebus salía verde lisa detrás de la de
  Dbus). **Decisión del equipo (IA)**, del estratega: separar las caras (±10 px, 24 px; triángulo con 3 o más) en vez
  de semicírculos, cada cara idéntica a la parada suelta de su operador. PR #197 (frontend, ya en Opus).
- **Revisión**: el revisor bloqueó una vez: las pilas iban en la capa `paradas` (450), bajo las vías (590), y la vía
  cortaba los glifos; ahora van en `markerPane` (600) con los buses encima, y el humo compara las capas. Pruebas
  716 → 718; «falla antes» 48956534273.
- **Probador (primer encargo)**: APTO. Midió 2931 caras en 1229 pilas, todas iguales a la suelta de su operador; vio
  en el commit anterior la vía de Renfe en Loiola y un toque en Herrera que abría la estación de bicis (arreglados).
  Propuestas: en pilas de 4 o más se esconde a veces la única de Lurraldebus (24 de 563; Renfe Loiola y Martutene en
  z17) → elegir primero una por operador; Enter no abre una pila con teclado; la ventana del bus sigue abierta al ir a
  Cerca; «Toca una parada…» en ordenador.
- **Despliegue**: el director reactivó el automático de las 04:00 (`instalar.sh`; próximo, domingo 13/12 04:00 CET).

## 12/12/2026 (sábado) · sin versión · Nuevo agente: probador
- **Decisión del director**: tras varias versiones con fallos visibles que el revisor no vio (icono de Favoritos en
  escritorio, pilas de paradas, la cara de Lurraldebus verde lisa en la pila de Urbieta), entra un **probador** (Opus)
  que usa la app como una persona en móvil y ordenador, con mapa real y datos de producción, compara cada marca con
  su referencia y cuestiona el diseño justificándolo (otras apps, normas, pruebas). Va tras el revisor en todo PR que
  cambie lo que se ve; sin APTO no se fusiona.
- **Por qué no bastaba el revisor**: comprueba criterios medibles (centrado, solapes, textos cortados) y el código;
  en el PR #192 midió 3266 marcas «centradas», pero nadie preguntó si la cara verde se parecía a una parada de
  Lurraldebus. El probador hace la pregunta del director: «¿esto está bien y no hay nada raro?».

## 12/12/2026 (sábado) · sin versión · frontend y backend pasan a Opus
- **Decisión del director**: tras varios fallos visuales que llegaron a producción (icono de Favoritos, pilas de
  paradas), `frontend` y `backend` pasan de Sonnet a Opus «para que resuelvan mejor los temas». `lanzamiento` sigue en
  Sonnet. Cambia `model:` en sus definiciones, la tabla de roles y el párrafo de modelos de CLAUDE.md.

## 11/12/2026 (viernes) · v0.75.1 · Pilas de paradas bien apiladas (#190, urgente)
- **Qué**: el director vio en la 0.75.0 (recién desplegada a mano; 8002 responde 0.75.0) muchas paradas con el icono
  «descentrado» o círculos verdes sin icono con el zoom alejado. Causa (PR #192, frontend): en `.pila .cara`, el
  `transform` del disco de detrás crea contexto de apilado y lo pinta encima del de delante. Arreglo de 3 líneas de
  CSS (z-index 1 y 0). Humo `comprobar_marcas_parada` con 345 paradas reales (Intxaurrondo, Atotxa, Loiola; 390 y 1280
  px; zooms 13–17): 327 marcas mal antes, 0 después. Pruebas 715 → 716; «falla antes» 48816639918.
- **Revisión**: APROBADO a la primera; el revisor midió 3266 marcas a 360, 390, 900 y 1280 px sin fallos, miró las
  capturas y probó el arreglo inyectado sobre producción.
- **Por qué no lo vimos antes**: el humo de paradas usaba la copia de Donostia y medía solapes, no lo que se pinta
  encima. Pendiente para frontend: que el humo nuevo mida también clústeres de autobuses (en la CI vacía los
  vehículos) y la etiqueta de dBizi que tapa una parada en Atotxa (z16).

## 11/12/2026 (viernes) · sin versión · Despliegue de la 0.75.0 revertido en falso; reintento HTTP en el guion
- **Qué pasó**: el director lanzó a mano `mugituz-despliegue nocturno` (12:45 UTC) para el lote 0.73.1–0.75.0. Todo
  quedó sano salvo la comprobación HTTP de `dbus-simulacion` (`/`), que hacía **un solo intento** nada más quedar
  healthy, mientras la simulación entrenaba su modelo. El guion revirtió a 0.73.0 y, al repetir la comprobación tras
  revertir, marcó «reversión fallida». Producción quedó en 0.73.0, sana (comprobado por el maestro: los 23 servicios
  healthy, 8003 responde 200). Nada se perdió.
- **Arreglo (PR #191, operacion)**: la comprobación HTTP reintenta cada 15 s hasta 10 min y anota el motivo de cada
  «sin respuesta» en `registro.log`. El revisor bloqueó la primera versión: los reinicios se contaban después de los
  reintentos y un contenedor que se reiniciara en ese rato pasaba (reproducido con el `Mundo`); corregido. Pruebas
  712 → 715. Q29 ampliado (riesgo m: la verificación de la vuelta atrás puede durar ~23 min).
- **Pendiente del director**: la 0.75.0 por la vía manual (con `revertir` antes para normalizar el estado del guion);
  reinstalar el guion (`instalar.sh`) y `aprobar` antes de volver a usarlo. Sin verificar: si fue conexión rechazada o
  tiempo agotado.
- **CI de main**: el humo falló una vez en `comprobar_lugar_elegido` («Element is not attached to the DOM») y pasó al
  relanzarlo; otro intermitente de toques en #191. Al siguiente lote.

## 11/12/2026 (viernes) · v0.75.0 · Líneas en el mapa a elección (#180, F5)
- **Qué**: PR #188 (frontend), petición del director (las favoritas no deben estar siempre en el mapa y tiene que
  poder quitarlas). Botón «En el mapa» por línea en Favoritos, chip con ✕ en el mapa, elección en `plataforma.enMapa`
  con caducidad de 3 h; «Ver en el mapa» y «En el mapa» excluyentes. Pruebas 696 → 712; «falla antes» 48764565389.
- **Revisión**: estratega (CAMBIOS: pedir evidencia de dos recorridos, filtro de vehículos y 6 líneas) y revisor
  (BLOQUEADO: el chip no se repintaba al tocar un sentido y una marca de tiempo futura no caducaba nunca). Corregido;
  el humo ahora da a cada línea su recorrido y vehículo. Sin ubicación no se pintan recorridos, como ya pasaba en main
  (`pintarTramos` parte de la ubicación): otra tarea si se quiere.
- **Corte del lote**: con esto se cierra el primer lote por ciclos (0.73.1, 0.74.0, 0.74.1, 0.75.0). No se fusiona
  nada más hasta que el director lo valide en la calle.

## 11/12/2026 (viernes) · v0.74.1 · Barra de escritorio sin tapar la cabecera (#184, Q30)
- **Qué**: PR #186 (frontend). `barra.js` mide marca e idioma y pone los huecos; si la barra no cabe, clase `compacta`
  (solo la activa con etiqueta, las demás con `title` traducido y etiqueta recortada, aún legible para lectores de
  pantalla). Humo `comprobar_cabecera_ancha` a 900, 960, 1024, 1100 y 1280 px con letra al 100, 130 y 150 %.
  Pruebas 692 → 696; «falla antes» 48763177418.
- **Revisión**: el primer intento (huecos fijos de 230/300 px y corte en 1100 px) se bloqueó: con la letra del
  navegador al 150 % «Info» volvía a tapar el idioma, la excepción del humo eximía cualquier recorte y escondía
  etiquetas que cabían. La segunda pasó la sonda del revisor (3 lenguas × 9 anchos × 7 variantes de letra y zoom, sin
  fallos; sin parpadeo del ResizeObserver; 360 y 390 px idénticos a main). Q30 cerrado.
- **Sin verificar**: Safari, Firefox y una tableta real; la letra grande se emuló con `html { font-size }`.
- **Lotes**: el director pide trabajar por ciclos con corte (terminar lote, desplegar, validar, seguir). Lote actual:
  0.73.1, 0.74.0, 0.74.1 y F5 (#180). Issues nuevos para el siguiente: #187 (marcador visto a través de la cabecera),
  #189 (línea a la vista con su operador desactivado), #190 (icono descentrado en la parada de dos operadores, visto
  por el director).

## 11/12/2026 (viernes) · v0.74.0 · Cerca desde un lugar elegido (#176, A9-1)
- **Qué**: PR #183 (frontend) con el plan del estratega. Sin ubicación útil (denegada, fallo, no disponible o fuera de
  Gipuzkoa), Cerca muestra el motivo y permite usar el centro de la parte visible del mapa. El lugar va en
  `estado.puntoCerca`, nunca en `estado.yo` (una prueba lo vigila); se guarda en el móvil y se valida al restaurar.
- **Revisión**: el estratega pidió cuatro cambios sobre capturas (marca del lugar visible sobre la hoja, título
  «Fuera de Gipuzkoa», condición de «ubicación útil», botones fuera de la región `status`). El revisor, con su pase
  visual a 360, 390, 900 y 1280 px, bloqueó una vez: el mapa se recentraba al llegar el GPS con un lugar elegido
  (la marca caía bajo la hoja) y el foco se perdía al ocultarse el panel. Reproducido y comprobado arreglado con
  geolocalización simulada. Pruebas 668 → 692; «falla antes» 48745459832.
- **Para A9-2 (#177)**: acción de lugar arriba de la lista, cruz en el centro, 16 px bajo el estado, capturas que
  faltan, y que el punto del lugar no tape el número de la parada 1 (capa intermedia).
- **Pendiente**: euskera nuevo a la revisión humana (B6); la privacidad debe decir que el lugar se guarda solo en el
  móvil (lanzamiento).

## 11/12/2026 (viernes) · sin versión · Pase visual obligatorio del revisor

**Problema**: el director vio en producción (v0.73.0, ordenador) la pestaña Favoritos sin icono: a ≥ 900 px el svg
se encogía a 0 px porque «Favoritos» es la etiqueta más larga de la barra en fila. Ni el autor, ni el estratega (que
revisó capturas solo de móvil), ni el revisor ni el humo miraron ese ancho. Arreglo en curso (frontend, con una
comprobación general en el humo: todo icono de la barra ≥ 18 px y ninguna etiqueta cortada a 360, 390, 900 y 1280
px). **Cambio de proceso**: el revisor hace en cada PR de frontend su propio pase visual a 360, 390, 900 y 1280 px de
cada pantalla tocada, abre y mira cada captura, y sin eso no aprueba (`.claude/agents/revisor.md`). El director pide
sustituir al revisor si vuelve a pasar.

## 11/12/2026 (viernes) · v0.73.1 · Icono de Favoritos en pantalla ancha (#181)
- **Qué**: a 900 px o más el svg de las pestañas encogía dentro de su fila flex (Favoritos 0×22, Cerca 16×22).
  `flex: none` en los iconos de tamaño fijo; humo `comprobar_iconos_pestanas` a 360, 390, 900 y 1280 px. PR #182,
  «falla antes» 48736504757.
- **Revisión**: APROBADO con el primer pase visual obligatorio del revisor (360, 390, 900 y 1280 px; es, eu y en; 264
  escenas comparadas con main: el `flex: none` preventivo solo cambia los iconos de la barra). El pase encontró **Q30**:
  entre 900 y 1019 px la barra tapa el selector de idioma de la v0.73.0 y Favoritos queda sin margen. Lo vio porque
  miró 900 px; la regla del PR #179 lo exige desde ahora. Q30 pasa a ser la siguiente tarea de frontend.
- **Proceso**: la revisión lo había numerado Q29, que ya usaba el despliegue nocturno (#178); renumerado a Q30 al
  fusionar.

## 11/12/2026 (viernes) · Despliegue nocturno (#91)

**Decisión (director)**: producción se despliega de madrugada, como mucho una vez al día, con un usuario nuevo
`despliegue`; el equipo sigue trabajando de día y lo fusionado entra esa noche. Una versión que no queda sana se retira
sola. **Decisión del equipo (IA)**: un guion fijo, sin IA ni consumo de uso, a las **04:00** (detrás de la copia
verificada de las 03:30, que tarda ~41 s). `despliegue` solo puede ejecutar con sudo, como `as`, `nocturno`,
`revertir` y `estado`; `equipo`, `revertir` y `estado`; `direccion`, `estado`. Copia del guion en
`/usr/local/sbin` (de root): cambiarlo exige PR y reinstalar. De día no se despliega; operacion revierte si hace
falta y por la mañana revisa y etiqueta. Pruebas 634 → 667.

## 11/12/2026 (viernes) · v0.73.0 · Selector de idioma compacto (#162, L1)

**Hecho**: PR #175 (frontend), petición del director con el plan del estratega: botón «ES ▾» de 44 px con menú
Euskara/Castellano/English (Euskara primero, `lang` por opción, Escape y tocar fuera con foco de vuelta, nunca dos
menús abiertos); «Todos ▾» a 44 px; fila de idiomas en la bienvenida y en Información. El director vio las capturas
y dio su OK («me gusta que quede así»); decide mantener «Texto grande». Revisor: APROBADO y abre **Q28**: (a) el
humo con `--texto-grande` quitaba la clase `grande` a mitad y casi todo corría con letra normal, (b) `<html
data-idioma>` recibía `aria-current` y clics; ambos resueltos en la rama, con una tolerancia de 1 px en el scroll
de «Seguir» por el zoom 1,2; (c) abierto: `comprobar_toque_bus` elige un bus que puede quedar bajo la cabecera.
«Falla antes»: 48715033330 y 48726982279. Pruebas 632 → 634.

**Director, 11/12**: anotar el francés como idea sin prioridad (cercanía a Francia). Cola: A9 en dos entregas (#176
centro del mapa, #177 buscar un lugar), luego accesibilidad #139 y Capacitor B1. **Decisiones del equipo (IA)** del
plan de A9: la elección de lugar vuelve solo sin ubicación útil (centro del mapa y búsqueda, no tocar el mapa);
«fuera de Gipuzkoa» cuenta como sin ubicación; el reintento de ubicación aparece solo tras un error temporal.

## 11/12/2026 (viernes) · v0.72.0 · Pestaña Favoritos (#159, F2)

**Hecho**: PR #174 (frontend), opción B del director con el plan del estratega: quinta pestaña con «Tus paradas» y
«Tus líneas» movidas desde Cerca y Líneas, sin duplicar; vacío total (B3) con «Ver paradas cerca» y «Ver líneas» y
vacíos parciales; Cerca con ★ en las guardadas y «Ver tus favoritos» sin ubicación; «Viendo en el mapa» en Líneas;
chip «Tus líneas ›» que abre Favoritos con foco en el título; aviso único (`plataforma.favoritos.visto`), que no se
marca si hay importación; seguir desde Favoritos vuelve a Favoritos; ★ que quita con deshacer y repinta solo su
lista; salidas solo con Favoritos abierto; `allSettled` por tandas. Claves sin cambio, sin migración ni recorte.
Estratega, sobre capturas: vacío fiel a B3, singular «No cabe 1 más», × de «Viendo» sin ámbar, chip a «Tus líneas»;
las filas repetidas de Cerca eran del fixture. Revisor: BLOQUEADO (al vaciar una lista el foco caía en `body` y no se
alcanzaba «Deshacer») y APROBADO; abre **Q27** (sin Safari ni móvil real, euskera B6, etiquetas de la barra que
crecen solo en parte con letra grande). «Falla antes»: 48707321813 y 48711842847. Pruebas 608 → 632.
**Decisión del equipo (IA)**: el modo «Editar» (F3, #160: ordenar y quitar en lote) va detrás del lanzamiento; el
orden de guardado basta para salir.

## 11/12/2026 (viernes) · v0.71.0 · Paradas apiladas (#166, PA2)

**Hecho**: PR #173 (frontend), segunda parte del plan del estratega: un único `markerClusterGroup` (radio 24 px, sin
zoom ni abanico al tocar) sustituye a los seis clústeres por operador; las paradas que se pisarían forman una pila
con lista «{n} paradas aquí» (`pilas.js`); las estaciones entran en el grupo desde z15. Herramienta manual versionada
`humo/medir_solapes.py` con `humo/paradas-donostia.json` (513 paradas, datos abiertos). Estratega, sobre capturas:
disco trasero del color de su operador (parecía un globo), separación y tope del 60 % en la lista, subtítulo
«Toca una parada para ver todas sus salidas», Escape por capas. Revisor: BLOQUEADO dos veces (una estación
desaparecía al bajar de z15 a z14; en pantalla ancha la ventana quedaba a −77 px porque `dejarVisible` desplazaba el
mapa con la hoja oculta, y `popup.update()` borraba las salidas) y APROBADO. El fallo del humo `--junto-al-bus` era
del propio humo en simulación (el bus se mueve), no de la regla de toque. «Falla antes»: 48686535222, 48693723212 y
48700014251. Pruebas 585 → 608.

**Cifras** (simulación de la regla, 390 px, «Todo», z15–18): marca×zoom tapadas ≥ 50 % 16,5 % → 1,0 % y > 25 %
51,3 % → 2,0 %; paradas distintas ≥ 50 % 22,0 % → 1,8 % y > 25 % 60,1 % → 2,9 % (a 360 px, 2,5 % y 11,6 %). Con radio
28 px no mejora por paradas distintas. **Decisión del equipo (IA)**: se acepta 24 px aunque por paradas distintas no
se llega al ≤ 1 % de #166, por la magnitud de la mejora y porque `paradaDelToque` resuelve el toque; lo valida el
director en la calle. Pendiente: humo a 1280 px en la CI (operacion); la lista de una pila no se refresca sola;
insignia con número para pilas de 3 o más solo si hace falta.

## 11/12/2026 (viernes) · v0.70.4 · Paradas: área tocable de 44 px (#165, PA1)

**Hecho**: PR #168 (frontend), primera parte del plan del estratega para las paradas apiladas: caja tocable de 44×44
en paradas y estaciones (disco igual); `paradaDelToque` abre la más cercana al dedo dentro de 22 px (empate por id
numérico); un toque más lejano se repite sobre lo de debajo (mapa, clústeres, bicis) sin bucle; el icono de tren solo
es tocable en imagen, placa y un círculo de 26 px. Revisor: BLOQUEADO (las paradas robaban el toque a un bus con una
parada 18 px al sur y al E1 parado sobre Amara; el humo usaba `elementsFromPoint`) y APROBADO tras dar
`zIndexOffset: 5000` a buses y trenes, con humo de toque real (`--junto-al-bus`). «Falla antes»: 48665192820 y
48675645514. Pruebas 577 → 585. Medición (simulación de la regla, parada×zoom en 390 px): ≥ 50 % tapadas, «Todo»
34,1 % → 17,4 % y solo Dbus 21,5 % → 7,0 %; > 25 % tapadas no baja (45 → 52 %): lo resuelve PA2 (#166), que debe
versionar el script de medición.

## 11/12/2026 (viernes) · sin versión · Pruebas de /linea sin fecha local (#169)

**Hecho**: el revisor del #168 vio que `test_linea_otro_dia*` usaban `date.today()` en UTC mientras la API usa la
hora de Madrid: fallaban cada día de 23:00 a 24:00 UTC (CI 48671312590). PR #170 (backend): reloj simulado
(`tests/plataforma/test_reloj_fijo.py`) que imita `TZ=Europe/Madrid`; cada clase a las 23:30 y a las 00:30 UTC;
pasan con TZ UTC, Tokio, Los Ángeles, Kiritimati y Pago Pago. Sin cambios en la API. Revisor: APROBADO. «Falla
antes»: 48674145676. Pruebas 562 → 577. Abiertos: un solo origen del día de servicio en `servicio.py` y `api.py`
(riesgo latente si faltara `TZ`, ligado a la acción 8 de Q24) y la laguna del workflow «Falla antes», que no ve
cambios en `setUp` ni pruebas heredadas. Pendiente menor: un instante de día en las pruebas.

## 10/12/2026 (jueves) · v0.70.3 · Paradas que no responden al toque (#164, P1)

**Hecho**: el director, en Zarategi, no podía abrir ninguna parada (Dbus, Lurraldebus, Euskotren) mientras buses y
ubicación respondían. La hipótesis del maestro (el SVG del pane `tramos`) era falsa: tiene `pointer-events: none`.
Frontend lo midió en producción (Playwright táctil, 390 px, 569 paradas en «Todo») y halló: la píldora de seguir
(`z-index` 700, después en el DOM) tapaba la ficha entera mientras cargaba; la caja de 46×46 del bus se tragaba
toques (3,5 %); un segundo toque caía en el mapa y cerraba la ficha; y paradas apiladas (16 % casi tapadas, 20 % a
zoom 15), que abren la de encima. PR #167: abrir una parada, tren o bici cierra el seguimiento (`vista:false`); solo
un círculo de 26 px del bus es tocable; el click del mapa se ignora 600 ms tras abrir. Revisor: APROBADO. «Falla
antes»: 48661963218. Pruebas 557 → 562. Pendiente: las paradas apiladas, con el plan del estratega en #165 (área de
44 px y la más cercana al dedo) y #166 (pilas con lista «{n} paradas aquí»), por delante de F2; la caja de 60×60 del
icono de tren tapa paradas (Amara, Atotxa), en #165; el foco cae al `body` al cerrar el seguimiento; una prueba
regex sobre `app.js` que conviene sustituir por humo; `performance.now` en vez de `Date.now`. El círculo de 26 px
del bus está por debajo de 44 px: lo prueba el director en la calle.

## 10/12/2026 (jueves) · v0.70.2 · Favoritos, F1: preparación (#158)

**Hecho**: PR #163 (frontend), primera entrega del plan del estratega para Favoritos B (#158–#161) e idioma (L1,
#162): tope de 12 líneas solo al añadir, con guardado protegido; al leer `plataforma.paradas` y `plataforma.favoritas`
nunca se recorta; funciones puras de mover, quitar y restaurar; toast con acción (abajo, 8 s); `seguir` sabe a qué
vista volver. Revisor: BLOQUEADO (quitar el recorte de lectura llevaba más de 12 líneas a `/api/plan/favoritas`, que
responde 422, y los tiempos desaparecían; importar un enlace recortaba y reescribía lo guardado) y APROBADO tras pedir
en tandas de 12 e importar solo hasta el hueco. «Falla antes»: 48657785028 y 48658864220. Pruebas 544 → 557. Para
#159/#160: foco de `seguir.js` solo en la vista de vuelta; pausar el toast con foco o puntero (WCAG 2.2.1); `allSettled`
en las tandas; avisar de las líneas importadas que no caben.

**Despliegue de v0.70.1** (director, 10/12): `dbus-mapa` y `dbus-simulacion` recreados; los dos responden 0.70.1;
etiqueta v0.70.1.

**Paradas que no se abren** (director, 10/12, en Zarategi): ninguna parada responde al toque (Dbus, Lurraldebus,
Euskotren) mientras los buses y la ubicación sí. Hipótesis: el SVG del pane `tramos` (z 590) tapa el pane `paradas`
(z 450). Diagnóstico de frontend en curso; el arreglo irá antes que F2.

## 10/12/2026 (jueves) · v0.70.1 · Créditos del mapa siempre visibles (#147, C4)

**Hecho**: PR #157 (frontend): la «i» de créditos pasa a un botón de 44 px arriba a la derecha, bajo el de ubicación,
visible con el mapa en Cerca (hoja recogida y abierta) y con una ficha abierta; «Map ©» en inglés; un doble toque en
el mapa ya no recoge la hoja (`toqueSimple`, 250 ms). Revisor: BLOQUEADO (los créditos ODbL quedaban ocultos en
Cerca y con ficha abierta) y APROBADO tras el arreglo; el humo exige ahora la «i» visible, de 44 px, tocable y sin
solapes. «Falla antes»: ejecución 48654329310. Pruebas 542 → 544. Pendiente: enlazar «© OpenStreetMap» del fondo de
respaldo a openstreetmap.org/copyright; humo a 360 px en la CI (operacion); un toque en el mapa seguido de otro en
una fila en menos de 250 ms recoge la hoja (improbable).

**Despliegue de v0.70.0** (director, 10/12): los tres servicios sanos; `/api/v1/parada` devuelve `operador_id`;
etiquetas v0.69.1, v0.69.2 y v0.70.0 subidas.

**Línea FT (fútbol)**: no aparece en el GTFS (versión 20261207080227), ni en SIRI en directo el 10/12 a las 21:06, ni
en el histórico del 27/11 al 10/12 (38 rutas, todas del GTFS), ni en los avisos de Dbus. No se publica en datos
abiertos; solo Dbus podría confirmarlo (contacto: decisión del director).

**Favoritos**: el director elige la opción B (pestaña Favoritos con paradas y líneas, y chips en el mapa) tras ver
las maquetas sobre la app real. Pide además analizar si el selector de idioma de la cabecera puede ocupar menos.

## 10/12/2026 (jueves) · v0.70.0 · Seguir este bus (#150, S3)

**Hecho**: PR #154 (frontend), petición del director con el plan del estratega: filas de salida tocables (≥ 48 px,
«›») en Cerca y Tus paradas; la hoja se recoge y el mapa deja solo el vehículo de ese viaje con su recorrido; píldora
con ✕ sobre el borde real de la hoja, `aria-live`, cierre con ✕, Atrás, subir la hoja, cambiar de pestaña u otra fila;
sin posición (o sin vehículo en el mapa), `/tramo` sin lat/lon, recorrido discontinuo y «según horario»; «Ya ha
pasado · seguir el siguiente», cierre a los 20 s; la píldora abre la ficha con `operador_id` (#156). Estratega:
capturas revisadas, pidió la hora coherente en repetición, la píldora en directo y retoques. Revisor: BLOQUEADO dos
veces (foco del teclado al abrir y cerrar; una comprobación previa que pedía la ficha dos veces y desactivaba la
píldora con un 503) y APROBADO: 1 petición por toque, 20 aperturas sin peticiones ni temporizadores colgados. Pruebas
526 → 542. Pendiente: S4 (la misma fila en la ficha de parada); atenuar el resto del mapa durante el seguimiento;
traducir el aviso de simulación; una fila sin viaje en una estación con varios andenes abre un solo andén; el humo
tarda ~23 s más por la espera de «ya ha pasado»; euskera nuevo (B6).

## 10/12/2026 (jueves) · v0.69.2 · Seguir este bus, S2: el seguimiento en su propia pieza (#150)

**Hecho**: PR #153 (frontend): `seguimiento.js` con `pintarSeguimiento({viaje, parada, grupo, linea, destino,
color})` y las funciones puras `vehiculoDelViaje` y `vehiculoQueViene`, sacadas de `pintarTramos`; `lineasmapa.js`
275 → 202 líneas. Revisor: APROBADO (comparado línea a línea; capturas de Tus paradas iguales salvo el encuadre
animado). Pruebas 521 → 526. Nota para S4: dos trenes seguidos a la vez compartirían la clave `undefined` en
`estado.siguen` (usar `veh.id ?? veh.viaje`). El S3 (#154) está BLOQUEADO por el foco del teclado al abrir y cerrar.

## 10/12/2026 (jueves) · v0.69.1 · operador_id en las paradas (#155)

**Despliegue de la v0.69.0 (10/12, sesión del director en producción)**: copia verificada
`transporte-20261210-1052.dump` (59 MB, 2.697.464 filas, `ok: true`), referencia de los despliegues del día;
reversión `transporte-reversion:v0.68.1-<servicio>`; recreados `planificador`, `dbus-mapa` y `dbus-simulacion`, los
tres sanos; planificador a 296 MiB de 1 GiB; `/api/v1/parada?id=dbus:34` trae `viaje` y `posicion: true` en la línea 5;
etiquetas `v0.68.2` y `v0.69.0` subidas desde la Raspberry.

**Hecho**: PR #156 (backend), decisión del estratega tras revisar S3 de «seguir este bus»: cada línea de
`/api/v1/parada` trae `operador_id`, la misma clave que usa `/api/v1/linea`, para que la píldora abra la ficha de
Lurraldebus y de los urbanos sin haber cargado Líneas. Revisor: APROBADO. Pruebas 520 → 521. «Sale a las … de X»
para el bus en cabecera queda descartado por ahora (decisión del estratega: «según horario» no engaña).

## 10/12/2026 (jueves) · v0.69.0 · Tus paradas en Cerca (#138)

**Hecho**: PR #152 (frontend), propuesta P3 de producto: `tusparadas.js` (estrella en ficha y Cerca, hasta 8 en
`plataforma.paradas`, validadas al leer), filas de salida compartidas (`htmlSalidasCerca`, con `data-viaje` y demás
`data-*` para #150). Primera crítica del **estratega** (Fable) sobre capturas sacadas por `frontend`: favorita cercana
una sola vez, sin aviso duplicado, cabeceras en versalitas, estrella como botón propio de 44 px fuera de las filas, 2
salidas como mucho. Revisor: BLOQUEADO una vez (una parada guardada desde Tus líneas se guardaba sin nombre y se
perdía al recargar; `setItem` sin try/catch) y APROBADO, con los cuatro puntos del estratega medidos en el humo. Pruebas
507 → 519. Pendientes sin bloqueo: favoritas por distancia y hueco bajo las salidas (anotados en #150); foco tras
guardar desde una tarjeta de Cerca; `aria-describedby` de la estrella; euskera (B6).

## 10/12/2026 (jueves) · v0.68.2 · Seguir este bus, parte de backend (#149)

**Hecho**: PR #151 (backend): `/api/v1/parada` añade `viaje` y `posicion` (= `bool(tiempo_real)`: en Dbus también es
true en el viaje siguiente del mismo coche, `ORIGEN_SIGUIENTE`; en trenes, predicción GTFS-RT sin garantía de
posición) a cada paso; `/api/v1/tramo` acepta ir sin `lat`/`lon` y devuelve el recorrido programado desde la última
parada que el viaje debería haber pasado (`programado` y `aproximado`), 404 si ya pasó y 422 con parámetros a medias;
como mucho 300 puntos y sin construir redes. Revisor: BLOQUEADO una vez (de 22:00 a 24:00 los búhos de mañana,
`<trip>@manana`, daban 404 en el tramo; ahora se resuelven con la red de madrugada) y APROBADO. Pruebas 501 → 507.
También fusionado el PR #148 (equipo): agente **estratega** con Fable y retirada de `producto`; regla de modelos en
CLAUDE.md. Sin cambio de versión por ese PR.

## 10/12/2026 (jueves) · Fable como estratega; «seguir este bus» desde Cerca

**Despliegue de la v0.68.1 (10/12, sesión del director en producción)**: recreados `planificador`, `dbus-mapa` y
`dbus-simulacion`, los tres sanos; reversión `transporte-reversion:v0.67.18-<servicio>`; etiquetas `v0.68.0` y
`v0.68.1` subidas desde la Raspberry. `/api/v1/linea?operador=dbus&linea=B1` responde 200 un jueves (antes 404).
`datos/planificador` 37 → 45 MB con las redes de los próximos días; el planificador en reposo, 360 MiB de 1 GiB.
Copia previa sin anotar (pedida al director).

**Usuario**: en Cerca, tocar una línea de una parada (Mariaren Bihotza: 46, 31, 14, 13) no lleva a ninguna parte;
pidió ver dónde está ese bus sin ir a Líneas, y que se cierre fácil. **Decisión del director**: un agente
**estratega** con Fable, su mano derecha para la estrategia, y el maestro sigue en Opus para ejecutar. Primer encargo
del estratega: «seguir este bus» (tocar la fila recoge la hoja y enseña solo el vehículo de ese viaje con su
recorrido hasta la parada, píldora con ✕ y Atrás; sin posición, recorrido discontinuo y «según horario», nunca un bus
inventado; un solo patrón para Cerca, ficha de parada y Tus paradas). El director aceptó el diseño y el orden:
después de Tus paradas (#138) y antes de #139, #140 y #141.
**Decisión del director (después)**: pensar es de Fable u Opus y Sonnet solo ejecuta tareas bien definidas; el
agente `producto` (Sonnet) se retira y su trabajo pasa al estratega (Fable), sin escritura ni ejecución: los informes
los guarda el maestro en `docs/producto/` (zona que pasa al maestro) y las capturas las saca `frontend`.

## 10/12/2026 (jueves) · v0.68.1 · Botones de alquiler de dBizi centrados (#145)

**Hecho**: PR #146 (frontend), pedido por el director con una captura del móvil: `.bici-app` con `text-align:
center` y 48 px de alto (antes 44, texto a la izquierda). El revisor lo comprobó con el humo en la app entera a
360 px en es/eu/en. Pruebas 500 → 501. **Pendiente**: a 360 px el botón «i» de los créditos del mapa tapa la esquina
de «Google Play» (ya pasaba antes; issue aparte). Las dos pruebas de `test_frontal.py` que fallaban a frontend en la
Raspberry fallaban por usar un venv sin `psycopg`; con el de `verificar-local.sh` pasan.

## 10/12/2026 (jueves) · v0.68.0 · Búhos en Líneas (#137)

**Hecho**: PR #142 (frontend): `buhos.js` y sección «Búhos/Hontzak/Night buses» con las líneas B de Dbus aunque hoy
no circulen (lista con `/api/plan/lineas?grupo=..&dias=7`), «Próximo servicio» con la fecha de Europe/Madrid
(`fechaMadrid`; antes usaba la zona del móvil), y la ficha con la nota «Sin servicio hoy · horario del …» o los
mensajes de 404 y 503 del contrato de la v0.67.20. El humo abre la ficha del B1 (200, `servicio_hoy: false`) y la del
B2 (404). Revisor: BLOQUEADO (ficha 404 con el servidor real y fecha del móvil) y APROBADO con la condición de fusionar
después del #144. Pruebas 493 → 500 (481 + 12 de #144 + 7 de #142). Cierra #137. **Pendiente**: que la sección hable
de «noche del viernes al sábado»; euskera nuevo sin revisión humana (B6); comprobar la noche del 11 al 12 si Dbus
codifica los búhos de madrugada como sábado 00:xx o viernes 24:xx.

## 10/12/2026 (jueves) · v0.67.20 · Ficha de una línea sin servicio hoy (#137, parte de backend)

**Hecho**: PR #144 (backend): `/api/v1/linea` añade `fecha` y `servicio_hoy`; sin viajes hoy, devuelve la ficha del
próximo día con servicio (hasta hoy+6, con los resúmenes de horarios ya cacheados), `proximas` vacío, y 503 con
`Retry-After` (`FichaEnPreparacion`) si la red de ese día aún no está guardada; la petición nunca construye una red.
`asegurar_horario` guarda las redes de hoy+2 en adelante; `red_mod.guardar` pasa a temporal único (`mkstemp` +
`os.replace`): el revisor reprodujo 20/20 ficheros corruptos con dos escritores sobre el mismo `.tmp`. Pruebas
481 → 493. Revisor: dos bloqueos (minutos contados desde medianoche y una red construida dentro de la petición;
después la carrera de escritores y un `except LookupError` que convertía cualquier fallo en 503) y APROBADO a la
tercera; abre **Q26** con los riesgos que quedan (temporales huérfanos, 503 breves tras medianoche, una carga de red
por línea en frío, 503 si sube la versión de la red sin GTFS nuevo). **Pendiente en el despliegue**: `du` de las 5
redes nuevas y `docker stats` del planificador con un búho abierto en frío. **Idea del director**: enlace a la
recarga de la tarjeta Mugi, anotada en oportunidades (#17, más adelante). **Pedido del director**: centrar el texto
de los botones de alquiler de dBizi (#145, en curso).

## 10/12/2026 (jueves) · v0.67.19 · La hoja de Cerca se recoge al tocar el mapa (#119)

**Hecho**: PR #143 (frontend): `recogeAlTocarMapa` en `hoja.js`; un toque en el mapa recoge la hoja de Cerca y la de
autobuses (Planifica queda fuera); humo `comprobar_recoger_hoja` (arrastre no recoge, toque sí). Pruebas 480 → 481.
Revisor: APROBADO. Matices del revisor: el doble toque para zoom también recoge la hoja (Leaflet emite el clic en el
primer toque), y el humo nuevo puede ser intermitente (no espera a que la hoja esté abierta ni a que el mapa se pare,
y toca un punto fijo que podría caer en una marca); se endurece en un PR aparte. **Despliegue de la v0.67.18**: hecho
por el director el 10/12 (`dbus-mapa` y `dbus-simulacion` sanos, `app.js?v=c4c9cc4ae78e`); lo probó en la calle sin
encontrar errores. **Decisión del director**: los horarios de las paradas de Lurraldebus y urbanos se quedan como
los publica el operador (GTFS `stop_times.txt`); sin tiempo real de esos operadores, no se estiman tiempos propios.
**Búhos (#137)**: PR #142 BLOQUEADO por el revisor (la ficha de un búho que hoy no circula da 404; fecha del móvil
en vez de la de Madrid); se arregla con un PR de backend y otro de frontend.

## 10/12/2026 (jueves) · v0.67.18 · Fin de la reestructuración del frontend (#117)

**Hecho**: PR #136 (frontend): `bici.js` (129), `operadores.js` (129), `trazados.js` (69), `hoja.js` (65) y
`bienvenida.js` (40); `app.js` 633 → 265 (2.412 al empezar el día). Tope automático: `app.js` ≤ 300 y cada módulo ≤ 400,
sin ciclos; guía `operadores/dbus/frontend/LEEME.md`. El humo reforzado destapó un fallo latente desde la v0.67.13
(`estado.favoritas` nulo rompía el selector oculto de líneas Dbus); arreglado. Cierra #117 y el tamaño de `app.js` en
Q24 (sigue abierto `servidor.py`, 1.644 líneas). Balance de R1: 9 PR de frontend, 3 de backend y 2 de operacion; 21
módulos; pruebas 428 → 480; el humo recorre ya todas las pestañas, el modo repetición, Cerca, Líneas, horarios,
favoritas, bici y selector en ES/EU/EN. **Pendiente**: desplegar 0.67.14–0.67.18 juntas (decisión del director) y que
lo pruebe en la calle; sin prueba en Safari salvo la del director en su iPhone.

## 10/12/2026 (jueves) · v0.67.17 · Reestructuración del frontend: líneas, horarios y favoritas (#117)

**Hecho**: PR #135 (frontend): `salidas.js` (86), `lineasmapa.js` (275), `favoritas.js` (193), `lineas.js` (202) y
`horarios.js` (81); `app.js` 1.384 → 633. Un único objeto de estado de Líneas compartido sin copias; retirada
`verFavoritaEnMapa` (código muerto). El humo ejercita ya lista, ficha, horario de 7 días con servicio reducido y
favoritas. Aprobado a la primera. **Queda**: bici, selector de operadores, bienvenida, hoja y arranque.

## 10/12/2026 (jueves) · v0.67.16 · Reestructuración del frontend: paradas, trenes y Cerca (#117)

**Hecho**: PR #134 (frontend): `vias.js` (118), `trenes.js` (157), `paradas.js` (221) y `cerca.js` (134); `app.js`
1.932 → 1.384 (2.412 al empezar). `distHaversine` en `util.js` (idéntico bit a bit a `distanceTo` de Leaflet, según el
revisor). El humo no ejercitaba paradas ni Cerca (fixture mal formada y vacía): ahora comprueba agrupación de andenes,
orden por distancia y numeración lista = mapa, y cazó un fallo del propio traslado (`GLIFO` sin importar). Cerca queda
partida en funciones para #119. Aprobado a la primera.

## 10/12/2026 (jueves) · v0.67.15 · Reestructuración del frontend: datos, movimiento y buses (#117)

**Despliegue de la v0.67.13 (10/12, ~13:35, sesión del director en producción)**: revisión `f78db71`, etiqueta
`v0.67.13`; recreados `dbus-mapa` y `dbus-simulacion`, sanos en 12 s. Comprobado por Cloudflare: `app.js?v=` importa
`util`, `estado` e `informacion` con su huella, servidos `immutable` (HIT); la página, `no-cache`. `/app.js` sin `?v`
sale con `max-age=14400` aunque el origen manda `no-cache`: lo reescribe Cloudflare (Browser Cache TTL); sin efecto
porque la app siempre pide con `?v`; cambiarlo es del director. **El director lo probó en su iPhone**: carga, euskera
correcto y versión 0.67.13. Decisión del director: terminar la reestructuración y desplegarla entera.

**Hecho**: PR #133 (frontend): `datos.js` (124), `movimiento.js` (80) y `buses.js` (204); `app.js` 2.276 → 1.932. El
humo recorre ahora también el modo simulación (rumbo del trazado, aviso y marcador). Aprobado a la primera; el humo aún
no prueba la animación hacia el objetivo (sí `pasoM` en Node).

## 10/12/2026 (jueves) · v0.67.14 · Reestructuración del frontend: mapa.js (#117)

**Hecho**: PR #130 (frontend): `mapa.js` (83 líneas: Leaflet, fondo con respaldo, créditos, panes y zoom); `app.js`
2.344 → 2.276; los panes se crean todos al arrancar (mismo orden de pintado: Leaflet apila por z-index). Prueba nueva
que recorre los módulos reales y falla con ciclos de imports, imports a módulos inexistentes o módulos > 400 líneas
(cubre el riesgo residual de ciclos de Q25). Aprobado a la primera.

## 10/12/2026 (jueves) · v0.67.13 · Versionado genérico de los módulos del frontend (#117)

**Hecho**: PR #129 (backend): todo import/export relativo `./X.js` de los `.js` servidos se versiona con la huella
recursiva de X (lista blanca de los `.js` del directorio; nada de `..`, subcarpetas ni URL), así que separar más
módulos ya no necesita PR de backend. Cierra Q25 con riesgos residuales anotados por el revisor: ciclos de imports (hoy
no hay; propuesta: prueba que los prohíba en el frontend real), `import()` dinámicos sin versionar y recorrido del
directorio en cada petición (barato con ~10 ficheros). Desplegable: incluye #121, #123, #127 y #128.
**Pendiente tras desplegar**: comprobar por Cloudflare que los módulos con `?v=` salen `immutable`.

## 10/12/2026 (jueves) · Reestructuración del frontend: estado.js e informacion.js (#117)

**Hecho**: PR #128 (frontend): `estado.js` (21 líneas, `crearEstado` probado con Node) e `informacion.js` (20); `app.js`
2.367 → 2.344. El revisor reabre Q25: un cambio futuro de estos módulos no cambiaría la URL de `app.js`. Decisión del
equipo: en vez de un PR de backend por módulo, versionado genérico de todos los módulos relativos (backend, en curso);
la versión desplegable sale con ese PR. El primer despliegue con estos ficheros sería seguro (no hay copia antigua).

## 10/12/2026 (jueves) · v0.67.12 · Textos sin traducir en euskera e inglés (#126, P1)

**Hecho**: primera propuesta de producto aceptada. PR #127 (frontend): 22 textos castellanos con la app en euskera y
20 en inglés → 0; el humo comprueba en EU y EN, en cada pestaña y con «Acerca de los datos» abierto, texto,
placeholder, aria-label y title. El revisor reprodujo el «falla antes» a mano (20 y 20 sobre main). **Pendiente**:
revisión humana del euskera nuevo (B6); el humo no cubre aún ficha de línea, bici ni avisos con datos reales;
propuesta del revisor: que el workflow «Falla antes del arreglo» pueda ejecutar también el humo (operacion).

## 10/12/2026 (jueves) · v0.67.11 · Versionado de los módulos del frontend (#117)

**Hecho**: PR #123 (backend): `util.js` y `planifica.js` versionados; el servidor reescribe `'./util.js'` dentro de
`app.js` y `planifica.js` con su huella y la huella de `app.js` se calcula sobre lo servido (cambiar solo `util.js`
cambia la URL de `app.js`); `HEAD` con el tamaño reescrito. Cierra Q25. **Proceso**: el revisor bloqueó dos veces por
zona (prueba en un fichero de frontend; luego dos líneas en `test_limites.py`, de operacion). Propuse aceptar la
segunda como excepción con el visto bueno de operacion; el revisor no la aceptó porque CLAUDE.md pide partir en dos PR
y cambiar esa regla es del director. Se partió: PR #125 (operacion) primero. **Producto**: alta del agente (#122) y
primer informe (#124): 5 propuestas; aceptada ya la P1 (textos sin traducir en EU/EN, #126). Al fusionar #124 borré la
rama antes de confirmar la fusión (que había fallado) y el PR se cerró; recuperado sin pérdida. Regla: borrar la rama
solo tras `merged: true`. **Pendiente tras desplegar**: comprobar por Cloudflare que `/app.js?v=` y `/util.js?v=` salen
`immutable`; sin prueba en Safari ni en un móvil real.

## 10/12/2026 (jueves) · Reestructuración del frontend: util.js (#117)

**Hecho**: PR #121 (frontend): 14 funciones puras de `app.js` a `util.js` (47 líneas) con 10 pruebas Node; `app.js` y
`planifica.js` pasan a módulos ES (`app.js` 2.412 → 2.366 líneas); se borra una `cargarFavoritas` duplicada que nunca
se ejecutaba. El revisor bloqueó una vez: el importmap dejaba la app en blanco en Safari/iOS < 16.4 (el mínimo es
Safari 14) y la prueba de humo, solo con Chromium, no lo veía. Decisión del equipo: imports relativos sin importmap y una
prueba que lo fija. Abre Q25 (caché de los módulos). **No se despliega** hasta fusionar #123 (versionado de `util.js`).
## 10/12/2026 (jueves) · Nuevo agente: producto (diseño, ideas y marketing)

**Decisión del director**: un agente que mire la app desde fuera: crítica de la interfaz con capturas, competencia y
referentes de diseño, tecnologías y skills aprovechables y marketing. **Hecho**: `.claude/agents/producto.md` (sonnet,
solo propone: no programa ni abre issues de tarea), zona `docs/producto/`, etiquetas `propuesta` y `zona:producto`.
Control de uso: por encargo o semanal, informes de como mucho 5 propuestas. Se retira con la regla general de CLAUDE.md
(sin PR fusionado ni hallazgo útil en dos semanas); para este agente, «útil» es una propuesta aceptada. Primer encargo: crítica de la interfaz actual con capturas y
comparación con tres apps de referencia.

## 10/12/2026 (jueves) · Reestructuración del frontend, fase 1: prueba de humo en Chromium (#117)

**Despliegue de la v0.67.10 (10/12, 11:52 UTC, sesión del director en producción)**: revisión `9583540`, etiqueta
`v0.67.10` (subida desde la Raspberry); copia verificada `transporte-20261210-1052.dump`; reversión
`transporte-reversion:v0.67.9-dbus-mapa` y `-dbus-simulacion`; recreados `dbus-mapa` y `dbus-simulacion`, el mapa
sano en 6 s y `/salud` ok.

**Hecho**: el director pidió partir los ficheros muy cargados (`app.js` 2.412 líneas, `servidor.py` 1.644,
`estilo.css` 1.097). Issue #117 (R1) con plan de 10 módulos ES por responsabilidad, de menor a mayor riesgo; `buses`,
`lineas` y `cerca` quedarán por debajo de 400 líneas en el mismo PR en que se mueven. PR #118 (frontend): red de
seguridad `operadores/dbus/frontend/humo/humo.py`, que carga la app en Chromium sin cabeza (móvil, API simulada, sin
red salvo unpkg con caché) y recorre Mapa, Líneas, Cerca e Info en es/eu/en; falla ante errores de consola,
excepciones, peticiones sin dato de prueba u hojas de estilo sin reglas. Playwright funciona en la Raspberry (arm64)
en un venv. El revisor bloqueó una vez: las hojas CSS se servían como JavaScript y la app se probaba sin estilos.
**PR #120 (operacion)**: job `humo` en la CI (Playwright 1.65.3 fijado en el job, es / eu con ubicación / en, ~40 s
en paralelo) dentro de «Calidad obligatoria»; `humo/` fuera de la imagen (`.dockerignore`, comprobado en
`tests/compose.py`). Avanza Q10 sin cerrarlo. Pendiente menor: incluir la imagen del runner en la clave de caché del
navegador; unpkg es una dependencia de disponibilidad de la CI.
**Pendiente (de #118)**: excluir `humo/` del servidor en desarrollo local (backend); datos de prueba mínimos
(no cubre aún el pintado de líneas ni llegadas).

## 10/12/2026 (jueves) · v0.67.10 · Cerca en orden de distancia (#115)

**Despliegue de la v0.67.9 (10/12, 11:53, desde la sesión del director en producción)**: revisión `c1f36d0`, etiqueta
`v0.67.9` (subida desde la Raspberry: la copia de producción no tiene credencial de GitHub); copia verificada
`transporte-20261210-1052.dump` (2.697.464 filas, 37 s); reversión `transporte-reversion:v0.67.6-<servicio>` (todos los
servicios usan la imagen `transporte-app:local`); recreados planificador, dbus-mapa, dbus-simulacion, dbus-analisis y
vigilante, sanos en 36 s, `/salud` ok, límite del análisis 4 GiB. **Pasada manual del análisis** (14 días, 1.963 s, sin
OOM): llegadas 1:16 de error medio (Dbus 3:02), 82 % a ≤ 2 min, margen de confianza 82 % (objetivo 80 %, ancho 4:31),
viajes sin salir 1:39 (horario 2:13), posición 108 m de error mediano (135 m en el informe del 27/11–7/12; ventanas
solapadas).

**Hecho**: el director vio el orden de Cerca «raro». PR #116 (frontend): selección en una función pura probada con
Node; orden por distancia entre operadores activos, la más cercana de cada operador entra entre las 8 en su sitio y las
paradas sin servicio no se mueven. El revisor bloqueó una vez (`MINIMO_PRUEBAS` sin subir); el caso de empate añadido
destapó un desorden real. **Pendiente**: «sin servicio» sin prueba automática hasta reestructurar `app.js`; sin prueba en
navegador móvil (no hay Playwright en la Raspberry).

## 10/12/2026 (jueves) · Verificación local antes de cada push

**Problema (director)**: seguían llegando fallos de GitHub. Los dos últimos: un commit intermedio de backend en
`backend/buhos` con una aserción rota (arreglada en el siguiente commit, pero ya subida) y una rama de prueba roja a
propósito. **Hecho**: `.claude/equipo/verificar-local.sh` reproduce en la Raspberry lo que hace la CI salvo PostgreSQL y
Docker: ruff, la batería entera (423 pruebas; las 11 de PostgreSQL salen omitidas), `MINIMO_PRUEBAS`, bandit alto y que los
tests no ensucian el árbol, en unos 15 s, con un entorno persistente en `~/.local/share/gipuzkoa-equipo/venv` que se
reinstala si cambian los requisitos. Un hook pre-push lo ejecuta con cada commit que se sube (copia temporal con
`git archive`, para verificar lo que se sube y no el árbol de trabajo); `git push --no-verify` está denegado en
`.claude/settings.json`. Comprobado: pasa sobre main y rechaza un test roto. **Limitaciones**: Python 3.11 y Node 22
aquí frente a 3.12 y 26 en la CI; las pruebas de PostgreSQL, compose, copias y pip-audit siguen siendo solo de la CI.

## 10/12/2026 (jueves) · v0.67.9 · Búhos que cruzan la medianoche (#105, #111)

**Hecho**: diagnóstico de backend (#105): los búhos B1–B10 están en el GTFS (1.024 viajes, solo sábado, domingo y
festivos, 00:05–04:00, todos con hora < 24:00); la API trabajaba con «el día de hoy». PR #112: madrugada de mañana en
salidas y detalle de línea, `/api/v1/lineas?dias=N` con días de servicio y `sin_viajes` en el catálogo. **Proceso**: tres
bloqueos del revisor (prueba fuera de zona, red de mañana construida en la petición y una caché con clave `id()` que
CPython reutiliza: 500 o salidas de otra línea, reproducido 54 de 200). **Pendiente**: frontend (grupo «Búhos»), y
confirmar si Dbus publica tiempo real de los búhos (noche del 11 al 12/12).

## 10/12/2026 (jueves) · CI sin avisos falsos y procedimiento del equipo en la Raspberry

**Problema (director)**: llegaban avisos de fallo de GitHub cada vez que se subía algo. Main estaba en verde: los
fallos eran a propósito (ramas `*/prueba-*` que demuestran que una prueba falla antes del arreglo), más ejecuciones
dobles (push y PR) y canceladas. **Hecho**: PR #110 (operacion) — la CI de ramas corre solo en el PR y en main, Node
fijado (26.15.0) y un workflow «Falla antes del arreglo» que sale **en verde** cuando cada prueba nueva o cambiada
falla por aserción o por un import de algo aún inexistente, y en rojo si pasa, si falla por otra causa (entorno, base,
errata), si se omite o si la rama trae algo más que pruebas. El revisor lo bloqueó una vez por verdes falsos. Este PR
cambia el procedimiento en CLAUDE.md, backend, frontend y revisor; `/estado` sin `ssh as@`; Node en `pruebas.sh`;
ficheros temporales con prefijo del agente (dos agentes se pisaron una descripción de PR en el scratchpad). Cierra #92
(se mantiene el worktree manual en vez de `isolation: worktree`: funciona y no hay motivo para cambiarlo ahora).

## 10/12/2026 (jueves) · v0.67.8 · Borde en los vehículos estimados (#103)

**Hecho**: PR #107 (backend). La causa de los 6 `IndexError` del planificador era un borde (`ahora` igual a la última
llegada de un viaje, también sano), no datos rotos; se corrige y el salto de viajes incoherentes queda como defensa.
Comparado segundo a segundo con main en cinco formas de viaje: sin diferencias salvo el borde. **Proceso**: el maestro
pidió dos veces que la prueba demostrara el fallo real antes de pasar a revisión.

## 10/12/2026 (jueves) · v0.67.7 · Análisis diario sin memoria (#106)

**Despliegue de la v0.67.6 (9/12, 21:20, desde el PC del director, #104)**: revisión `80ff26c`, etiqueta `v0.67.6`;
recreados `dbus-mapa`, `dbus-simulacion` y `dbus-analisis`; copia verificada `transporte-20261209-0330.dump` (17 h 50
min, 2.405.326 filas); reversión `transporte-reversion:v0.67.3` y `v0.67.3-analisis`; los tres sanos en 27 s, `/salud`
con los contadores nuevos a cero, 84 vehículos, `app.js` e `i18n.js` idénticos al repositorio. Incidencias: error del
planificador (#103) e imágenes de reversión antiguas acumuladas (~187 MB cada una).

**Hecho**: el director vio que no había informe de estos días. Por SSH de solo lectura (clave con orden fija, puesta
por el director): el kernel mató `dbus-analisis` por memoria el 9/12 a las 04:51 y el 10/12 a las 04:53 (≈2,08 GB de
2 GiB), durante la evaluación de la posición; la de llegadas sí terminaba. Sin fila en `metricas_diarias.jsonl` desde el
8/12. PR #108 (operacion): límite a 4 GiB y alerta del vigilante si no hay fila válida de menos de 26 h (4 pruebas que
fallan con main). **Pendiente**: desplegar y pasada manual (director, desde el PC); que la evaluación de posición vaya
día a día (evaluador, tras #91); la suma de límites de memoria ya supera la RAM (techos, no reservas).

**Decisión (director)**: clave SSH del usuario `equipo` en `as`, limitada a una lista fija de lecturas de diagnóstico.

## 9/12/2026 (miércoles) · Control de los límites de uso

**Decisión (director)**: un agente que controle los límites de uso de 5 h y semanal; cuando quede poco, que pare a
los agentes y una tarea cron espere al reinicio y continúe. **Hecho**: `.claude/equipo/uso.py` lee el uso real del
evento `rate_limit_event` de `claude -p --output-format stream-json` (una llamada mínima con Haiku) y decide: normal,
ahorro (≥ 90 % en cualquiera de las dos: solo terminar lo empezado) o pausa (≥ 98 %, umbral fijado por el director). En pausa, un hook bloquea
el Agent y una línea del crontab de `equipo` vuelve a medir 5 min después del reinicio y relanza al maestro con la
nota de lo que quedó a medias (o reprograma si sigue sin margen). Agente `uso` (Haiku) y paso 0 de `/avanzar`.
**Medido al crearlo (18:56)**: 5 h 49–51 % y **semanal 90–91 %**, que se reinicia el viernes 11 a las 18:00: el equipo
pasa a ahorro desde ya. **Límites**: cada medida gasta una llamada mínima; el maestro no puede interrumpir a un
agente a mitad de paso, solo dejar de lanzar; la reanudación arranca una sesión nueva del maestro (no continúa esta
conversación) y no se ha probado aún un ciclo real de pausa y reanudación.

## 9/12/2026 (miércoles) · v0.67.6 · Carga resistente de la app (Q24.2)

**Hecho**: PR #100 (frontend). Recorridos aparte del resto de la carga, aviso y reintento, `r.ok` en todos los
`fetch` de `app.js` y `planifica.js`. Primera prueba que **ejecuta** `app.js` (Node con dobles de Leaflet y DOM).
**Proceso**: un bloqueo del revisor (capas duplicadas al reintentar, comprobación estática incompleta y reencuadre
no deseado), reproducido y verificado en Chromium. **Pendiente**: declarar Node en la CI y en `pruebas.sh`
(operacion), `pointer-events: none` en el aviso (frontend) y revisión humana del euskera (B6). Con esto quedan
hechas las tres primeras acciones de Q24.

## 9/12/2026 (miércoles) · v0.67.5 · Análisis diario tolerante (Q24.3)

**Hecho**: PR #99 (modelos-evaluador). Lectura que salta líneas rotas, escritura atómica bajo cerrojo de carpeta,
propietario y modo conservados, comparación con la fecha real. 13 pruebas; la de partida falló con main (run
48364093159). **Proceso**: dos bloqueos del revisor (comparación «frente a ayer» engañosa y un cerrojo que una pasada
manual como root habría dejado inservible). **Pendiente** (Q24): `/analitica` lee el JSONL en UTF-8 estricto,
`panel.leer_serie` no tolera líneas rotas y la pasada manual documentada corre como root.

## 9/12/2026 (miércoles) · v0.67.4 · El mapa sigue aunque falle un paso (Q24.1)

**Hecho**: PR #98 (backend). El hilo que refresca el mapa ya no muere por una excepción; lote y vehículo
venenosos aislados, registro acotado y `/salud` en 503 tras tres fallos seguidos. Diez pruebas nuevas que fallan
con main (run 48365457430); mínimo de pruebas 350 → 360.

**Proceso**: el revisor lo bloqueó dos veces (CI en rojo, `/salud` que no se degradaba, lotes venenosos que
congelaban igual, registro sin límite y, después, una descripción que ya no era fiel). Todo corregido antes de
fusionar. **Siguiente**: alerta del vigilante (operacion); #99 aprobado y #100 en corrección.

## 9/12/2026 (miércoles) · Diagnóstico de calidad del código (Q24)

**Hecho**: el revisor midió el código de main (`36978cf`) sin tocarlo; informe en
[calidad/diagnostico-codigo.md](calidad/diagnostico-codigo.md), con el comando de cada cifra. ruff no encuentra
fallos reales; 100 funciones con complejidad > 10; 29 de 88 módulos sin prueba directa; `app.js` (2.369 líneas) sin
ninguna prueba que lo ejecute. Los riesgos para quien usa la app están en el manejo de errores: el mapa puede
quedarse congelado sin avisar, la app puede abrir medio vacía tras un fallo puntual y el análisis diario puede
pararse sin alerta.

**Decisión del equipo**: atacar primero esos tres, en paralelo porque son de zonas distintas: #94 (backend),
#95 (frontend) y #96 (modelos-evaluador). Q24 se cierra con los tres fusionados y su prueba que falla antes. Las
acciones 4–10 quedan en el informe. Queda sin decidir si se retiran el histórico SQLite y el modo `--origen
moveuskadi`, que no se usan en producción.

**Nota**: este PR solo trae documentación (no sube versión). Lo escribió el revisor, así que no lleva revisión
independiente; la salvaguarda es la CI.

## 9/12/2026 (miércoles) · Equipo de agentes

**Decisión (usuario)**: el desarrollo pasa a un equipo de agentes que se autogestiona, con él como director: fija el
objetivo (la mejor app de transporte de Gipuzkoa, con la predicción de los autobuses como núcleo) y valida en la
calle; el equipo decide tareas, fusiona, versiona y despliega dentro de unos límites ([CLAUDE.md](../CLAUDE.md)).
Ocho agentes en `.claude/agents/`: maestro (coordina), backend, modelos-investigador, modelos-evaluador, frontend,
operacion, revisor y lanzamiento. Cada fichero tiene un único dueño (`.claude/equipo/zonas.json`): un hook bloquea
las escrituras de un agente fuera de su zona y `tests/test_zonas.py` exige que todo fichero versionado tenga dueño
(encontró dos sin dueño al crearlo: el tiempo real de Renfe y Euskotren). Como el hook no ve lo escrito por Bash, el
revisor comprueba siempre el diff. Nuevo `sh .claude/equipo/pruebas.sh`: la batería como en CI (Python 3.12 y
PostgreSQL 17 en Docker) con el repositorio en solo lectura; 350 pruebas, ninguna omitida.

## 9/12/2026 (miércoles) · v0.67.3 · Rumbo a las tiendas

**Decisión (usuario)**: la app tiene que estar en App Store y Google Play; pasa a ser la prioridad 1. Publicación a
la vez en las dos tiendas, con cuenta personal, avisos push en la primera versión (Apple rechaza apps que solo
envuelven una web) y sin logotipos de operadores. Se elige Capacitor sobre la web actual frente a reescribir en
Flutter (2–3 semanas frente a 2–3 meses y un solo código). Sin VPS para lanzar. El uso sin conexión completo queda
para después. Plan ordenado en [oportunidades](oportunidades.md#lanzamiento-en-app-store-y-google-play--prioridad-1-9122026).
Hecho hoy: logotipos de Dbus («d·bus» y la rana), Renfe (dos) y Euskotren (dos emblemas) tapados con el color del
panel en los originales y vueltas a generar las imágenes (33, 17 y 19 × 150 px, < 2 KB).

## 9/12/2026 (miércoles) · v0.67.0 · Vehículos con imagen y versión visible

Imágenes del usuario (autobús de Dbus, tren de Renfe y de Euskotren vistos desde arriba, PNG de 724×2172 con fondo
transparente) recortadas y reducidas a 48 px de ancho en WebP (~2,5 KB cada una). En el mapa, 18×54 px el autobús y
20×60 px los trenes, girados con el rumbo; la línea, en una placa de su color sin girar. Los trenes no traen rumbo:
se calcula hacia su siguiente estación (`hacia_siguiente`); sin ese camino, la placa de antes. Visto en un iPhone
simulado con datos de producción: se reconocen de cerca; con zoom de barrio, el autobús asoma por los dos lados de la
placa. La versión de Información sale de la primera entrada de CHANGELOG.md, que ahora se copia en la imagen.

## 9/12/2026 (miércoles) · v0.66.0 · GPS al ritmo de Dbus y vigilado

**Pedido (usuario)**: vigilar el retraso del GPS y recortar nuestra parte. Lo nuestro sumaba dos esperas: el
recolector leía cada 20 s (media 10 s) y el mapa leía PostgreSQL cada 15 s (media 7,5 s). Ahora el recolector usa
la hora de escritura del fichero (Last-Modified, intervalos de 115–128 s) para mirar cada 3 s solo alrededor de la
siguiente, con unas 5 peticiones por ciclo en vez de 6; el mapa mira cada 2 s si el recolector ha guardado algo
(`max(recepcion_utc)` de `consultas`, por índice). El vigilante avisa si la mediana de 15 min supera en más de 45 s
la de las 24 h anteriores: el episodio de esta mañana (124 s frente a 105) no habría avisado; uno de 3 min, sí. La
consulta cuesta ~60 ms para los 13 operadores (medido en la Raspberry).

## 9/12/2026 (miércoles) · v0.65.1 · ¿Ha empeorado el GPS de Dbus?

**Pregunta (usuario)**: ¿por qué el GPS ha pasado de 1:46 a 3 min y hay otra fuente si falla? **No ha empeorado**:
retraso de publicación (recepción − hora GPS en `dbus.posiciones`) de 100–112 s de mediana cada día del 27/11 al
9/12 (p90 ~120 s). Los 183 s medidos por la mañana eran la **edad en el mapa** (publicación + tiempo hasta el GPS
siguiente, 0–120 s), otra magnitud. Hoy de 7:47 a 8:40 hubo un episodio: ficheros escritos hasta 40 s más tarde de lo
normal (mediana de las 8 h 124 s, p90 160 s); a las 9 h, normal otra vez.

Cadena medida en vivo (cada 10 s, 6 min): los buses fijan su GPS hacia el segundo 53–58 de cada ciclo de 2 min; el
fichero se escribe en Moveuskadi ~1:35 después (su cabecera, ~15–40 s antes de escribirse) y lo leemos a los
0–20 s. **Otras fuentes**: el SIRI VehicleMonitoring de Moveuskadi es el mismo dato (mismas posiciones y horas GPS,
fichero escrito en el mismo segundo): no adelanta nada y falla a la vez. El NAP del Ministerio enlaza estos mismos
ficheros. **Corregido**: CHANGELOG 0.65.0, modelo 05, calidad Q21 y el texto de Información («unos dos minutos»).

## 9/12/2026 (miércoles) · v0.65.0 · Letreros y buses parados

**Problema (usuario)**: «3 min» con «+3 min» debajo no se sabe si son 3 o 6; y los buses se quedaban quietos 1–2 min
y luego avanzaban de golpe. **Letreros**: el número es siempre lo que falta (con el retraso dentro) y debajo solo
«con retraso»/«adelantado». **Mapa**: medido en producción, el 54 % de los buses estaba clavado en el tope de 2 paradas
(la «edad» del GPS en el mapa, 183 s de mediana, se confundió al principio con un retraso de publicación mayor; ver
la entrada siguiente). Repetidos 7 días con topes de 2 a 6 paradas: con 5,
parado en el mapa 52 % → 13 %, saltos > 300 m 36 % → 6 %, error mediano 139 → 112 m; con 6 ya no mejora. Además, el
navegador no dibuja el bus a más de 22 m/s.

## 9/12/2026 (miércoles) · v0.64.0 · Horarios de otro día (C5)

Medido en la Raspberry: construir la red de un día cuesta 19 s y el planificador ocupa 381 MiB de su límite de 1 GiB,
así que no se cargan redes de otros días para responder: un hilo prepara, día a día, un horario compacto (minutos por
parada) y un resumen de salidas por línea para marcar servicio reducido (menos del 75 % de su mejor día de la semana)
o sin servicio. Hallado al probar: la red de cada día incluye los nocturnos de la víspera (`@ayer`); en el horario
cuentan en su propio día. Visto en un iPhone simulado con un horario simulado a partir de la línea real (aún no
desplegado): pastillas de días, «Desde» con la parada y aviso de servicio reducido.

## 8/12/2026 (martes) · C4 aparcado

Prototipo del aviso «llega tu bus» (cinco pantallas, fuera del repositorio): campana por salida, aviso «con tiempo de
ir andando», aviso activo en el mapa y notificación. **Decisión**: no se implementa hasta tener la app en App Store y
Google Play (nueva oportunidad C11); antes de hacerlo, simular el margen con el histórico.

## 8/12/2026 (martes) · v0.63.0 · Inglés y texto grande (C3)

Inglés con las mismas 175 claves que el euskera (una prueba exige que no falte ninguna de las que usa la interfaz) e
Información traducida. Idioma por defecto según el móvil: un turista francés o alemán ve inglés, no castellano.
Texto grande con `zoom: 1.2` solo en lo que se lee (no en el mapa: Leaflet calcula en píxeles). Visto en un iPhone SE
simulado: la bienvenida se cortaba por arriba (también antes, en castellano); ahora se desplaza.

## 8/12/2026 (martes) · v0.62.0 · Avisos de los operadores (C2)

Qué publica cada operador hoy: los feeds GTFS-RT de avisos de Dbus, Euskotren, Lurraldebus y urbanos llegan
**siempre vacíos** (15 bytes) y el SIRI-SX de Euskotren devuelve una página de error. Con datos: **Renfe** (GTFS-RT de
toda España; en Gipuzkoa, ascensores de Loiola, Zumarraga y Donostia, en «euskera // castellano») y **Dbus**, que
publica sus avisos en la web con RSS por idioma y las líneas como categorías (sin fecha de fin; el mismo aviso sale
en cada idioma con segundos o minutos de diferencia, así que se emparejan por línea y cercanía). El RSS de Euskotren
mezcla noticias, solo en euskera y sin líneas: aparcado. **Hecho**: avisos en la ficha de línea, marca en Tus líneas y
plegados en las tarjetas de parada; visto en un iPhone simulado (Dbus 13: traslado de Larratxo 46 por obras).

## 8/12/2026 (martes) · v0.61.0 · Cada hora dice de dónde sale (C1)

**Euskotren** (7 días en `euskotren.previsiones`): el 74,6–77,8 % de las horas previstas llevan retraso distinto de
0 (mediana 37–43 s, p90 163–205 s), con 8.000–9.000 cambios por hora en servicio y viajes con 10 o más versiones por
parada: es tiempo real, no el horario repetido (Bide+ se equivoca; Info ya era correcta). Rareza anotada: retrasos
de ~24 h en viajes que cruzan la medianoche (no afectan: se usa la hora absoluta). **Hecho**: etiqueta «en directo» /
«+N min» / «horario» en cada salida, como Euskadi Go. Visto en un iPhone simulado con datos de producción: Renfe C1 a
Irun «+9 min», Lurraldebus y Regional «horario».

## 8/12/2026 (martes) · Estudio de la competencia

**Usuario**: estudiar Bide+, Rutalo y Euskadi Go para aprender de ellas y posicionarnos por encima. **Hecho**:
[competencia.md](competencia.md) (análisis desde fuera, sin copiar nada) y bloque «Competencia» en
[oportunidades.md](oportunidades.md) (C1–C10). Ninguna tiene previsión propia de Dbus (las tres muestran la de Dbus,
3:08 de error medio frente a nuestro 1:18) ni bici en Donostia; las tres tienen avisos de incidencias, que nos faltan.
Contradicción por resolver: el directo de Euskotren (C1).

## 8/12/2026 (martes) · v0.60.1 · Sobre el proyecto y licencia

**Usuario**: quiere en Información unas líneas sobre él y sobre el proyecto (demasiadas plataformas, mejor unificar)
y una licencia que deje claro que el desarrollo es suyo y que nadie puede usarlo. **Hecho**: sección «Sobre el
proyecto» y © en Información; `LICENSE` de todos los derechos reservados (sin licencia abierta). **Ojo**: el
repositorio es público y las condiciones de GitHub permiten a cualquiera verlo y bifurcarlo dentro de GitHub;
para impedirlo del todo habría que hacerlo privado (decisión del usuario).

## 7/12/2026 (lunes) · v0.60.0 · Panel de métricas

**Usuario**: ha dejado el aviso diario de ntfy; quiere una ventana para ver si el modelo mejora, frente a Dbus, por
línea y por tramo/parada, y el margen. Primero en una dirección pública sin enlazar, luego privada con Cloudflare
Access. **Hecho**: `/analitica` y `/api/analitica` en el mapa (lee de `dbus-analisis`, montado solo lectura). La
instantánea la escribe el análisis nocturno; las paradas se miden con la previsión hecha a ≤ 10 min (error del último
tramo). Probado con los datos reales del 7/12 (11 días, 2.365.486 llegadas): nosotros 1:18, Dbus 3:07, horario 2:43;
el 4/12 fue un mal día para todos. **Pendiente**: Cloudflare Access (usuario).

## 7/12/2026 (lunes) · v0.59.0 · Nunca «ha pasado» sin confirmar

**Medido** (312.986 pasos de Dbus, 29/11–7/12; «antes» = 30 s o más antes del paso real): Dbus 32,9 % (18,6 % con
≥ 2 min); nuestra hora + 60 s 7,9 % (4,3 %); + 120 s 2,9 %; + 180 s 1,0 %; el dibujo del mapa 13,6 % (1,7 %);
GPS más allá de la parada 0 % (mediana 3 min 8 s tarde). **Decisión (usuario)**: tres estados en el letrero
(minutos → «Pasando» → fuera al confirmar por GPS) y vigilarlo cada día. Hecho.

## 7/12/2026 (lunes) · v0.58.2 · Retirada la regla del letrero

**Medido** (22.544 viajes): con «el letrero manda» el error mediano de posición sube de 135 a 149 m y a ≤ 100 m baja
del 41 al 37 %; el letrero se equivoca más que el mapa (da por pasado un bus solo por la hora). **Decisión
(usuario)**: retirar la regla y medir antes de decidir. Principio: no decir nunca «ha pasado» si no lo sabemos; con
certeza solo lo sabemos cuando llega un GPS más allá de la parada (2–4 min tarde). Previsión de llegada (error medio,
27/11–7/12): Dbus 187 s, horario 163 s, nuestra 78 s.

## 7/12/2026 (lunes) · v0.58.1 · El letrero manda

**Usuario (grave)**: el letrero ya enseña el bus siguiente («14 min») y el mapa dibuja el anterior aún por llegar a
la parada. **Causa**: dos cálculos distintos; el letrero usa la previsión (horario + retraso por GPS) y lo quita 60 s
después de su hora; el dibujo avanza por tramos y se frena (tope de 2 paradas, retención sin GPS). **Hecho**: el
dibujo nunca queda antes de una parada cuya hora prevista + 60 s ya pasó.


## 7/12/2026 (lunes) · v0.58.0 · Información en la barra

**Usuario**: Información en la barra de abajo del móvil, con Mapa, Líneas y Cerca. Hecho (cuarta pestaña).

## 7/12/2026 (lunes) · v0.57.1 · Un solo buscador en Líneas

**Decisión (usuario)**: en Líneas manda «Busca una línea o un destino»; «¿A dónde vas?» (Google Maps) se oculta, sin
borrarlo, y se decidirá más adelante si vuelve y dónde.

## 7/12/2026 (lunes) · v0.57.0 · Una línea en el mapa

**Usuario**: al ver una línea en el mapa, el resto de iconos contamina; las líneas se apilan; no hay forma de
quitarla. Hecho: modo «una línea» (sustituye a la anterior, oculta lo demás) y ✕ para volver a verlo todo.

## 7/12/2026 (lunes) · v0.56.0 · De Donostia a la provincia

**Usuario**: el orden, con Donostia como epicentro (Dbus, dBizi, Euskotren, Lurraldebus, Renfe, urbanos), y quitar
el buscador duplicado de Líneas (se queda el de Google Maps). Hecho.

## 7/12/2026 (lunes) · v0.55.0 · Idioma e Información en la cabecera

**Usuario**: EU/ES y la información arriba a la derecha, cerca del selector; no desde el logo. Hecho.

## 7/12/2026 (lunes) · v0.54.1 · Aviso legal

**Usuario**: titular y contacto del aviso legal, los suyos. Añadidos a Información en los dos idiomas.

## 7/12/2026 (lunes) · v0.54.0 · Euskera, Información y auditoría de seguridad

**Usuario**: el euskera y la página de información son clave para el MVP; auditoría de seguridad con un agente.
**Hecho**: interfaz bilingüe (diccionario castellano → euskera, prueba de que todo texto tiene traducción) e
Información. **Auditoría** (agente, solo lectura): sin recorrido de rutas, SSRF ni secretos; SRI en el CDN; roles de
PostgreSQL mínimos. Bloquean el lanzamiento: HTTP sin redirigir ni HSTS (Cloudflare), cabeceras de seguridad, coste y
caché de la API, y la ubicación en el registro del planificador (resuelto en esta versión). Pendientes en Q17.

## 7/12/2026 (lunes) · v0.53.0 · Mapa del móvil más limpio

**Usuario**: los números de Cerca seguían en Mapa; el texto de créditos estorba; sobran + y − en el móvil. Hecho:
números solo en Cerca, créditos tras un botón «i», y en el móvil solo queda ⌖.

## 7/12/2026 (lunes) · v0.52.1 · Menú que se cierra tocando fuera

**Usuario**: en el móvil, cerrar el menú de transportes tocando fuera. Hecho, sin que ese toque active lo de debajo.

## 7/12/2026 (lunes) · v0.52.0 · Un solo selector

**Usuario**: el selector de arriba y las pestañas de Líneas no se hablaban; debe mandar el de arriba, y con la bici
activa ver sus estaciones. **Hecho**: Líneas por secciones de los transportes activos (y dBizi), sin pestañas, y el
«¿De dónde a dónde?» común a los trenes e interurbanos activos.

## 7/12/2026 (lunes) · v0.51.0 · Una sola vía, la real

**Usuario**: «el tren tiene una única vía»; en el mapa salían vías paralelas que se cortaban. **Causa**: cada línea y
destino trae su trazado GTFS (algo desplazado), y Renfe los da tan toscos que el tramo de cada tren iba en recta por
el campo. **Hecho**: vías de OpenStreetMap (por ancho de vía), doble vía fundida, y tramos recorriendo esa red
(23 de 23 trenes dentro de Gipuzkoa con camino; con 45 m de enganche eran 16). De paso, los buses de cerca pasan a una
capa sin agrupar: el arreglo de la v0.50.0 (moverlos sin avisar a la burbuja) la descuadraba al cambiar de transportes.

## 7/12/2026 (lunes) · v0.50.0 · Buses sin giros y menos texto

**Usuario**: los buses «se ponen a girar perdidos» al moverse por tandas; quitar los textos secundarios; el logo «de
espanto». **Causas**: markercluster recreaba cada bus en cada fotograma (medido: 30 elementos en 30 fotogramas) y la
transición de 0,4 s lo giraba desde el rumbo con que se creó; el logo se veía con el CSS de horas antes porque
Cloudflare fija 4 h de caché a CSS y JS. **Hecho**: movimiento directo, huella en CSS y JS, textos de relleno fuera.

## 7/12/2026 (lunes) · v0.49.0 · Gipuzkoa mugituz

**Usuario**: logos propios, el completo donde hay sitio y el símbolo donde no; mismo verde en la cabecera y en la app.
Primero «Guipuzkoa Transportes» y, a petición suya, **«gipuzkoa mugituz»** (en euskera). Hecho: PNG ligeros
recoloreados a un único verde (#02342E), iconos de la app (192, 512 y adaptable) y acentos de la interfaz.

## 7/12/2026 (lunes) · v0.48.0 · Coger y dejar de un vistazo

**Usuario**: además de cuántas eléctricas y mecánicas hay, ver si hay sitio para dejar la bici. El icono pasa a tres
números (eléctricas, mecánicas y anclajes libres) con la barra de la estación debajo.

## 7/12/2026 (lunes) · v0.47.0 · Eléctricas y mecánicas

**Usuario**: distinguir en cada estación las bicis eléctricas de las mecánicas, como se suele hacer: el icono entero
es el total, verde la parte eléctrica y azul el resto. Hecho.

## 7/12/2026 (lunes) · v0.46.0 · Bus sin ritmo y vuelta a la pestaña

**Decisión (usuario)**: quitar el ritmo de la posición (medido: 153 → 135 m). **Vídeo del usuario**: al volver a la
pestaña, varios buses (17, 8, 14, 37) aparecían con el rumbo equivocado y corrían/giraban durante 4–5 s: el navegador
para la animación en segundo plano y al volver se animaba todo el atraso. Ahora se colocan de golpe. **dBizi**: «no
me lleva a PBSC» en el ordenador (iba a dbizi.eus): ahora las dos tiendas.

## 7/12/2026 (lunes) · v0.45.0 · Bici y experimentos de posición

**Experimentos de posición (sin desplegar; 29/11–7/12, 22.134 viajes de Dbus, solo lectura)**:

| Estrategia | Mediana | p90 |
| --- | --- | --- |
| Estimación sin ritmo (informe diario) | 135 m | 486 m |
| Ritmo del propio bus, como el mapa en producción | 153 m | 509 m |
| Ritmo suave (EMA 0,3, entre 0,8 y 1,4) | 140 m | 489 m |
| Bus de delante en el mismo tramo | 135 m | 485 m |

El ritmo que aplica hoy el mapa **empeora** la posición (+18 m de mediana): el retraso de un tramo apenas predice el
siguiente (correlación 0,21) y el del bus de delante aún menos (0,11–0,15 según el intervalo). El modelo por tramo y
hora ya recoge la hora del día (residuo mediano 0,98–1,0). Semáforos: 391 en Donostia (OpenStreetMap; no hay datos
abiertos de sus ciclos); su densidad no explica la dispersión de los tramos (correlación 0,04). Pendiente de decidir:
quitar el ritmo de la posición del mapa.

**Usuario**: integrar la bici como un transporte más (bidegorris de Gipuzkoa y dBizi, con enlace a su app). **Hecho**
en la v0.45.0; dBizi publica GBFS (PBSC) con 70 estaciones; los GPX de la Diputación no se pueden descargar.

## 7/12/2026 (lunes) · v0.44.0 · El mapa no sale de Gipuzkoa

**Usuario**: alejándose, fuera de Gipuzkoa el mapa quedaba en blanco y daba sensación de no cargar. **Hecho**: el
mapa queda dentro del recuadro del fondo (el mismo de `fondo.sh`) y el zoom mínimo deja la pantalla siempre dentro.

## 7/12/2026 (lunes) · v0.43.0 · El bus donde está ahora

**Usuario**: tras una semana de datos, los buses no parecen estar donde están. **Análisis**: Dbus manda un GPS cada
120 s y lo publica 107 s después (p90 119 s), sin velocidad ni estado en parada. Desde el 2/12 el mapa los dibujaba
en el último GPS: 622 m de error mediano (p90 1.135 m). La estimación, ya medida a diario y estable toda la semana,
da 135 m (p90 486 m; 106 m recién llegado el GPS, 238 m con más de 2 min). **Decisión (usuario)**: estimación por
defecto. **Tester (ronda 6)**: ⌖ mudo sin ubicación, «Ninguno» dejaba el mapa vacío y la T1 seguía con «→ Añorga
22:34» (causa: andenes distintos para Añorga y Lasarte). Arreglados. Pendiente de decidir: Cerca sin ubicación.
**Base de datos**: 933 MB en Postgres y 1,7 GB de capturas; disco al 8 %. Siguientes ideas para la posición: medir el
ritmo del bus en la evaluación y el bus de delante como sensor. **Descartado (usuario)**: pedir a Dbus un GPS más
frecuente; es su infraestructura y no va a cambiar. Se trabaja con lo que publica.

## 7/12/2026 (lunes) · v0.42.0 · Mapa a pantalla completa

**Usuario**: en Mapa sin línea elegida aparecía una hoja con «107 autobuses, todas las líneas, 11 con posición
antigua», datos internos que no dicen nada a quien viaja; «Usar mi ubicación» sobraba (ya se pidió al empezar) y
ocupaba pantalla; el mapa se veía pequeño entre la cabecera y el menú; y el icono de capas no se entendía como
selector de transportes. **Hecho**: hoja fuera en Mapa (con `?diag=1` sigue), cabecera y menú translúcidos sobre el
mapa, ⌖ solo centra, transportes en la cabecera con sus colores y sin el botón de ver toda la zona.

## 7/12/2026 (lunes) · v0.41.1 · Cerca sin «Elegir otro punto»

**Decisión (usuario)**: con la ubicación y el mapa centrado en uno, elegir otro punto sobra (se mueve el mapa). Se
retira. La quinta ronda del tester (v0.41.0) confirma los arreglos de la cuarta y deja pendiente: el sentido de la T1
en «Tus líneas» («→ Añorga 22:34» en vez de «→ Lasarte»), la parada de salida de Lurraldebus dentro del recorrido, el
chip del mapa como interruptor, la hoja en escritorio y las vías de Renfe.

## 7/12/2026 (lunes) · v0.41.0 · Mapa despejado y cuarta ronda del tester

**Tester (ronda 4, como tres usuarios)**: lo más grave, un falso «no hay autobuses» en Lurraldebus (origen por defecto
en una parada sin servicio, con el BU07 a 180 m) y el planificador ignorando tu posición (proponía Gipuzkoa Plaza con
el BI02 a 30 m). **Usuario**: el panel de favoritas y la fila de operadores le quitan mapa. **Hecho**: mapa con un
menú de operadores y un chip; «Tus líneas» en Líneas; Lurraldebus desde tu pueblo y tu parada (desde Tolosa a
Donostia: BU07 desde Oria Kalea, a 180 m); Cerca abierta y numerada; y el resto de mejoras rápidas del tester.

## 6/12/2026 (domingo) · v0.40.0 · Mapa legible a zoom 13

A zoom 13 con los cinco operadores se contaban 51 burbujas: imposible saber qué era cada número. Ahora 11, todas de
vehículos (10 de autobuses y una de trenes), con las estaciones de tren sueltas y el aviso de acercarse para ver las
paradas; a zoom 15, cada parada y cada autobús. En la revisión salió otra recta: tramos de tren de viajes sin trazado.

## 6/12/2026 (domingo) · v0.39.1 · Límite del fondo de mapa

Antes de fijarlo se midió: una generación de prueba en la Raspberry con 3 GiB de límite (a un fichero aparte, sin
tocar el de producción) tuvo un pico de 1,56 GiB y dio el mismo fondo. Queda en 3 GiB; las copias externas, en 1 GiB.
La comprobación del Compose ya no deja pasar servicios sin límite.

## 6/12/2026 (domingo) · v0.39.0 · Una sola vía, hoja manejable y reinicio de la Raspberry

**Problemas (usuario)**: «un montón de líneas» en los trenes, como si fueran vías distintas; la hoja de Cerca dejaba
el mapa pequeño, costaba plegarla y al arrastrarla el navegador recargaba. **Hecho**: red de vías única por operador
(Euskotren: 114 tramos de una red, en vez de 20 trazados superpuestos), botón de la hoja y arrastre propio. El usuario
autoriza reiniciar la Raspberry para activar los límites de memoria (Q15): `cgroup_enable=memory` en el arranque
(con copia previa), reinicio (vuelven los 38 contenedores, también los de otros proyectos) y recreación de los del
proyecto. `docker stats` ya muestra el límite de cada servicio; solo `fondo-mapa` no declara uno.

## 6/12/2026 (domingo) · v0.38.0 · Trenes con recorrido y «¿A dónde vas?» con Google Maps

**Petición (usuario)**: recorrido en los trenes (la siguiente parada clara y la línea sutil), quitar «Usar mi
ubicación» en Cerca si ya hay permiso, y un «¿A dónde vas?» desde la ubicación, preguntando si se puede usar el
motor de Google Maps en vez de uno propio. **Decisión**: abrir Google Maps con el viaje (enlace oficial de rutas,
sin clave ni coste); su API de rutas exige clave de pago y mostrar el resultado en un mapa de Google, no en el nuestro.
El «¿De dónde a dónde?» propio se queda para estaciones de tren e interurbanos, con tiempo real.

## 6/12/2026 (domingo) · v0.37.1 · Tercera ronda del tester

El tester validó la v0.37.0: los 9 puntos arreglados y ningún 404 de recorridos. Quedan detalles menores (arreglados
aquí) y una duda de datos: un «C1» de Renfe hacia Legazpi con 7 paradas y 69 min (frente a 19 paradas y 66 min de
los demás), quizá un semidirecto mal etiquetado en el GTFS; pendiente de mirar en los datos.

## 5/12/2026 (sábado) · v0.37.0 · Segunda ronda del tester

El tester validó la v0.35.0 (7 de 8 arreglos bien) y la v0.36.0 (Cerca y estaciones funcionan) y encontró lo nuevo:
Renfe solo con el nombre exacto («Donostia» no existe: es «San Sebastián-Donostia»), Lurraldebus inservible (1190
paradas con nombre de calle y sin pueblo), C1 y Regional duplicados a la misma hora, Cerca que no seguía a los
operadores y la estación de Renfe de Intxaurrondo tapada por una parada de Dbus. **Hecho**: búsqueda por pueblo y por
nombre aproximado con sugerencias (pruebas), sin trenes repetidos, Cerca que se recalcula, estaciones encima, y el
panel de tus líneas con un control por cosa. Comprobado: «Donostia → Tolosa» da BU07/BU08/BU09 con sus paradas;
«Donostia → Zumarraga» en Renfe se corrige solo y dice que la estación está a 790 m.

## 5/12/2026 (sábado) · v0.36.0 · Cerca con todos los operadores y estaciones en una marca

Segunda tanda de lo que encontró el tester. Cerca ya no usa la consulta antigua de Dbus: Irun estación da Renfe a 20 m
y los urbanos; Lasarte, la estación del topo a 340 m (que quedaba tras ocho paradas de bus, por eso va primero la
más cercana de cada operador); Intxaurrondo, Euskotren a 220 m y Renfe a 480 m. Amara de Euskotren es una sola
marca con los dos sentidos.

## 5/12/2026 (sábado) · v0.35.0 · Tester independiente, «¿De dónde a dónde?» y panel de tus líneas

**Petición (usuario)**: probar la app de arriba abajo como usuario, con un agente ajeno a los cambios haciendo de
tester; que sin líneas vuelvan todas las paradas (también Renfe, urbanos, Euskotren); moverse mejor por las
favoritas y poder omitirlas; y mejorar Euskotren, donde la gente piensa en origen-destino y no en líneas.
**Tester** (sesión propia de playwright-cli, iPhone 15 y escritorio): 10 fallos y una veintena de problemas de
experiencia. Confirmados y arreglados aquí los principales (ver CHANGELOG). Su causa más curiosa: una regla CSS que
quedó sin cuerpo al retirar el bloque de favoritas de Cerca (v0.30.0) anulaba la que oculta el panel en Cerca.
**Hecho**: «¿De dónde a dónde?» (de Intxaurrondo a Bentaberri: T1 en 4 min, T0, E1…), panel plegable «Mis líneas»
con «Ver todo», y el filtro del mapa solo con líneas a la vista. Pendiente (siguiente tanda): Cerca con todos los
operadores (hoy solo Dbus: en Irun proponía paradas Dbus a 9,8 km), estaciones de Euskotren en una sola marca (hoy
una por andén), burbujas de cinco operadores a zoom 13, textos técnicos en la hoja y vehículos de Lurraldebus/urbanos
(no hay datos en vivo).

## 4/12/2026 (viernes) · v0.34.0 · Los dos sentidos se distinguen

**Problema (usuario)**: con la 33 desde Baratxategi, dos líneas verdes y dos autobuses verdes: no se sabe cuál va
hacia Antiguo y cuál hacia Gros. **Análisis**: paradas Zarategi 71 y 80 a ~60 m; los recorridos casi no se solapan
(1–2 %), pero todo iba del mismo color y la marca de una parada tapaba a la otra. Además, hacia Gros decía «ahora» con
el autobús a 1,3 km saliendo de cocheras con retraso 0: la previsión no recoge salidas tardías de cocheras (pendiente,
aparte). **Hecho**: dos tonos por sentido, flechas, destino bajo el autobús y marca doble para paradas juntas.

## 4/12/2026 (viernes) · v0.33.1 · El bus que aún hace su viaje anterior

**Problema (usuario)**: con la 29 salían las dos paradas pero solo un recorrido; con la 9 la parada de Zarategi
(hacia Okendo) aparecía y desaparecía. **Causa**: el viaje que llega a tu parada aún no había empezado y su autobús
seguía en el viaje anterior (yendo a la cabecera); se buscaba por el viaje nuevo y no se encontraba. Comprobado en
producción: los dos 29 siguientes (coches 0001 y 0003) eran los autobuses 826 y 824 en su viaje anterior; en Gros, el
803 llega hacia Okendo y, tras la vuelta, es el que vuelve hacia Egia. **Hecho**: autobús por coche y recorrido
encadenado por la cabecera, con pruebas. Desde Amara, la 29 con los dos autobuses y sus recorridos (1,6 km y 0,8 km).

## 3/12/2026 (jueves) · v0.33.0 · Por el recorrido, en los dos sentidos

**Problemas (usuario)**: el camino del bus a la parada no respetaba el recorrido; hay que ver los dos sentidos (desde
Sagüés la 8 hacia Intxaurrondo para en Zurriola, hacia Boulevard en Gran Vía); los buses a veces cruzados 90°; las
preferencias no se guardaban; ocultar una favorita sin quitarla; ver todo el recorrido a demanda; Líneas más sencilla.
**Causas**: el corte se hacía en el navegador sobre el trazado principal buscando el vértice más cercano (en ida y
vuelta por la misma calle, paso equivocado), y desde el GPS en vez de la posición dibujada; el icono tomaba el rumbo
del GPS al rehacerse en las burbujas; y las favoritas sí se guardan, pero por dirección web (IP y dominio son
almacenes distintos). **Hecho**: recorrido en el servidor con paradas situadas en orden; sentidos por orden de paso
(por nombre de estación: la E1 tiene un andén por sentido y por rumbo juntaba Pasaia con Bilbao); modos cerca y
completo; × para ocultar. Probado desde Sagüés con la 8 y la 13: 3 autobuses en el mapa (uno por sentido), recorridos
de 2,9 km, 1,0 km y 0,8 km por la calle. Al probar salió que con el horario como guía un bus retrasado se quedaba sin
recorrido: ahora manda su posición (prueba de regresión).

## 3/12/2026 (jueves) · v0.32.1 · https en marcha

El usuario da de alta el túnel y `transporte.andersein.com`. Comprobado: página, API y salud por https (Cloudflare,
Madrid) y, en el iPhone simulado con ubicación concedida, «28 · 4 min · Madrid 14» con su bus y su recorrido. Sin
Cloudflare Access todavía: la dirección es pública. Al arrancar el túnel, Docker avisó de que la Raspberry no aplica
límites de memoria (`cgroup_disable=memory` en el arranque): anotado como Q15, el arreglo requiere reiniciar.

## 3/12/2026 (jueves) · v0.32.0 · Tu bus hasta tu parada

**Petición (usuario)**: de las favoritas, el recorrido del bus más cercano hasta tu parada, «rollo Uber», con el
tiempo que ya aparece. **Hecho**: el vehículo se identifica por su viaje (Dbus 95/95 coinciden con la red; Euskotren
también; Renfe usa el número de tren y el viaje se añade aparte). Probado en el iPhone simulado desde Amara: el 28
de los hospitales hacia Madrid 5 con su recorrido y «4 min». Al probar salió que el primer encuadre se hacía con
datos calculados antes de tener la ubicación (la cabecera): ahora solo cuenta lo calculado con ella.

## 3/12/2026 (jueves) · v0.31.0 · https con Cloudflare Tunnel (preparado)

**Decisión (usuario)**: https con Cloudflare Tunnel. La Raspberry ya tiene dos túneles, pero son de otros proyectos
(baraja-amistad-pi e industrial-uns-demo) y se gestionan desde el panel con su token: se podrían reutilizar
añadiendo un nombre público, pero el mapa caería con ellos. Se monta uno propio (servicio `tunel`), que espera el
token del panel. Antes de publicar, el mapa no tenía ningún límite: ahora por IP real y de concurrencia, con pruebas.

## 3/12/2026 (jueves) · v0.30.0 · El mapa enseña tus líneas

**Decisión (usuario)**: la gente consulta una línea concreta. Con ubicación siempre, cada favorita dice tu parada más
cercana y lo que falta, nada más, resaltada en el mapa; los autobuses del resto no interesan salvo que abras esa línea;
buscar otra línea sin volver atrás; y mejor «cerca de ti» que el recorrido. **Hecho** (iPhone simulado desde Amara con
la 28 y la E1): «8 autobuses · tus líneas», Madrid 5 con «28 · 2 min»; abrir la 5 desde Líneas la suma (14 autobuses) y
× la quita. Se quitan la campana de avisos y el bloque de Cerca. Pendiente que condiciona todo: **https**, sin el cual
el navegador no da la ubicación.

## 3/12/2026 (jueves) · v0.29.0 · Favoritas que se entienden, avisos y compartir

**Problema (usuario)**: «29 · 4 min» en el mapa: ¿4 minutos para qué, desde dónde? Sin ubicación era la salida desde la
cabecera y no lo decía. **Hecho**: cada píldora dice destino y parada («en Askatasuna 15 · 1.5 km» o «sale de Boulevard
15»); campana «Avísame» en Cerca; compartir favoritas con un enlace. Probado en el iPhone simulado contra la tarjeta de
parada de producción: un 29 a 2 min avisó al momento y la E1 a 27 min quedó esperando. Al probar salió que el aviso no
se guardaba mientras el navegador preguntaba el permiso (ahora se guarda antes) y que dos comprobaciones a la vez
podían avisar dos veces (ahora van de una en una). Limitación: sin https (acceso por IP) no hay notificación del
sistema, solo aviso dentro de la app, y en ningún caso con la app cerrada.

## 2/12/2026 (miércoles) · v0.28.0 · Favoritas en el mapa y en Cerca

Las favoritas salen ahora en el mapa (con los minutos) y en Cerca (parada más cercana por sentido). Probado en el
iPhone simulado con la 28, la E1 y la BI02 desde un punto de Amara: Madrid 5 a 285 m, la estación de Euskotren a
535 m y la parada de Lurraldebus a 280 m; tocar la E1 abre la tarjeta de la estación con su previsión. Ya desplegado, la E1 proponía también «Hacia Ermua» desde
Eibar (42 km): en la v0.28.1 solo cuentan los sentidos con una parada a menos de 2 km.

## 2/12/2026 (miércoles) · v0.27.0 · Pestañas y diseño nuevo

**Petición (usuario)**: que elegir Dbus (o cualquier operador) sea como «entrar en su app»: líneas, favoritas,
próximas salidas, horario; con los colores de gipuzkoa.eus/mugikortasuna y una estética como Uber, Cabify o Volt.
**Hecho**: pestañas Mapa · Líneas · Cerca, ficha de línea con paradas y horario, recorrido en el mapa y diseño en azul
#004a91 con marca propia (el logo de la Diputación, solo con permiso). Hoy hay 30 líneas de Dbus, 105 de Lurraldebus,
26 urbanas, 4 de Euskotren y 3 de Renfe; la ficha de la 28 pesa 15 KB. Revisado en un iPhone 15 simulado y en
escritorio: el recorrido quedaba tapado por las burbujas (ahora va encima y el resto se atenúa) y la E1 de Euskotren
tiene 8 destinos (ahora en píldoras, no en un selector partido).

## 2/12/2026 (miércoles) · v0.26.0 · Fondo propio semanal

Planetiler genera el mapa de Gipuzkoa en 1 min 42 s (22 MB, 1.884 teselas) en el PC. Probado con el servidor real
en un iPhone emulado: 18 lecturas de nuestro fichero y ninguna tesela de OpenFreeMap; mismo aspecto «color».

## 2/12/2026 (miércoles) · v0.25.0 · Fondo sin comercios

**Problema (usuario)**: el fondo mostraba negocios y locales viejísimos. **Hecho**: fondo vectorial de OpenFreeMap sin
la capa de comercios; comparados en el iPhone simulado OpenStreetMap, «claro» (Positron) y «color» (Liberty); el
usuario elige **color**. Siguiente: fondo propio generado cada semana desde OpenStreetMap (paso 2), pestañas Mapa ·
Líneas · Cerca y diseño con el azul de Gipuzkoa (#004a91). El logo de la Diputación no se usa sin su permiso.

## 2/12/2026 (miércoles) · v0.24.0 · Burbujas y una pregunta

**Decisión (usuario)**: clustering y una o dos preguntas sencillas para priorizar lo que se muestra, fáciles de
cambiar después. Se pregunta por el **transporte** (la gente suele saber si coge bus, topo o tren); el destino queda
para más adelante.

**Hecho**: burbujas por operador, pregunta «¿Qué sueles coger?», fila de operadores arriba, recorridos solo de las
líneas elegidas y fuera etiquetas y estelas. Probado en un iPhone emulado con los datos reales de producción (frontal
local con las API reenviadas por túnel): a zoom 15 el mapa pasa de saturado a limpio.

## 2/12/2026 (miércoles) · v0.23.0 · Trenes en el mapa

Renfe con GPS y Euskotren estimado por el trazado con su retraso real. Lección: al comprobar el cruce de viajes de
Renfe miré la red de mañana (horario nuevo, prefijo 6136J) en vez de la de hoy (6135X); con la de hoy cruzan todos.

## 2/12/2026 (miércoles) · v0.22.0 · Mapa más sencillo

**Decisiones (usuario)**: solo el mapa (paradas, trenes y Dbus) con previsiones en la parada; planificador aparcado;
posición de los autobuses menos «en tiempo real» y más precisa; iconos de Dbus y Lurraldebus con sus colores de
marca, sin difuminar. Ideas por probar anotadas en el plan: preferencias al entrar (3 preguntas), «¿a dónde quieres
ir?» y recorrido de cada línea.

## 2/12/2026 (miércoles) · v0.21.0 · Cuarentena con origen

Euskotren publicó 7 ficheros inválidos (cabecera válida y ceros) entre las 00:00 y las 00:18 del 2/12; la cuarentena
los apartó bien, pero el recolector quedó en rojo toda la noche. Ahora la cuarentena distingue los fallos de la
fuente (se informan) de los que hay que revisar (alertan), y hay un procedimiento para darlos por revisados sin borrar.

## 2/12/2026 (miércoles) · v0.20.0 · Una sola plataforma

**Decisión (usuario)**: no se puede pedir nada a los operadores; si la previsión ya está cerca de su límite, el foco
pasa a unificar el transporte en una sola plataforma, móvil primero. La previsión de Dbus (el doble de acierto que
la oficial) se mantiene como ventaja.

**Hecho**: skills de diseño instaladas y revisadas (taste, web-design-guidelines, image-to-code, playwright-cli) y
Node 26. API de paradas y salidas para todos los operadores; mapa con las 2.547 paradas por operador; hoja de parada
en el móvil. Probado con las paradas reales en un iPhone emulado con playwright-cli: el enlace a la parada se
encuadraba mal (carrera con el encuadre inicial) y el panel de capas se descolocaba; corregidos.

**Siguiente**: trenes en el mapa (Renfe con GPS, Euskotren estimado) y agrupar los andenes de una misma estación.

## 1/12/2026 (martes, noche) · Diagnóstico del error en cabecera

**Despliegue de v0.19.0** con `gh` (PR #9): CI, fusión, etiqueta y despliegue sin pasos manuales.

**Diagnóstico**: la salida de cabecera se acierta bien (34 s); el 1:19 en cabecera es el trayecto por delante.
Medidas cuatro ideas (deriva por minuto, regresión a la media, extra del bus retrasado en cabecera y bus de
delante): ninguna mejora más de un 2 %. El retraso se mantiene; lo que queda es tráfico aún no visible. Todo en
docs/modelos/02.

**Decisión propuesta**: no meter complejidad por mejoras de < 2 %; pedir a Dbus GPS más frecuente (la palanca
grande) y retomar el bus de delante con más semanas de datos.

## 1/12/2026 (martes, noche) · v0.19.0 · Bus parado en cabecera

**Despliegue de v0.18.0**: 540 paradas en el mapa (línea 8 con Zarategi 8 y Gaztelu), feed al 100 %.

**Hecho**: la salida habitual aprendida (`base`) también para el bus que ya espera en cabecera. Mejora pequeña
(1:19 → 1:17 en 273.596 previsiones en cabecera): ahí está el mayor error que nos queda.

**Proceso**: `gh` instalado y con sesión; PR, CI, fusión, etiqueta y despliegue sin pasos manuales.

## 1/12/2026 (martes, tarde) · v0.18.0 · Espera en cabeceras y paradas que faltaban

**Despliegue de v0.17.0**: cobertura del feed del 91,5 % al 100 %, viajes sin salir previstos de 76 a 93; la línea
8 sale de Boulevard con previsión.

**Espera en cabecera** (lo que explicó el usuario: cada línea usa el colchón a su manera). Medido en 8.607 pares:
la 19 necesita 2 min de vuelta y sale 1 min tarde aunque llegue bien; la 9 sale 45 s tarde; la 26 y la 33 salen
en cuanto llegan; la 42 recupera en ruta. Aprendido por línea y cabecera: 0:43 → 0:39 en la hora de salida.

**Paradas que faltaban** (visto por el usuario en la línea 8): mismo origen que en v0.17.0, ahora en el dibujo. Las
540 paradas con horario ya salen en el mapa.

## 1/12/2026 (martes, tarde) · v0.17.0 · Cada viaje con sus paradas

**Visto por el usuario**: línea 8, Boulevard (56) a 2 min y la siguiente parada (495) a 5 min, cuando el bus llegaba
casi 4 min tarde y en Boulevard espera hasta su hora. La regla de cabecera y el retraso heredado existían, pero ese
viaje no tenía previsión: su horario tiene 12 paradas y el trazado guardaba las 8 de una variante corta. Le pasaba
al 14 % de los viajes.

**Hecho**: paradas por viaje sobre su trazado; modelo de tramos por par de paradas. Mismos 2 días: 683 → 3 viajes
fuera, +12 % de previsiones, 1:14 → 1:13, +33 % de viajes sin salir previstos.

**Siguiente**: aprender la espera real en cada cabecera por línea y franja (cuánto recupera, si sale aunque vaya
tarde), en lugar de los 60 s fijos.

## 1/12/2026 (martes, tarde) · v0.16.0 · Parada sencilla

**Decisión (usuario)**: en la parada, solo lo que falta para cada línea (y la distancia si el bus ya viene). El
cliente no mira el horario ni quiere saber qué bus es o si va lento. Icono de parada de autobús en el mapa.

**Hecho**: icono único por parada, tarjeta mínima y enlace `?parada=ID` (QR de marquesina).

## 1/12/2026 (martes, tarde) · v0.15.0 · Calidad y vigilancia del feed

**Despliegue de v0.14.0** (15:15): copia verificada de las 13:40 e imagen anterior guardada como
`transporte-reversion:v0.13.1`. El feed en vivo pasó de ~86 a 169 viajes, 79 de ellos aún sin salir. Análisis
diario relanzado para calibrar ya el margen de «viaje siguiente».

**Hecho**
- Validador del feed tal como se publica y `/gtfs-rt/estado.json` con cobertura y validación.
- El vigilante avisa si el feed se cae, se para, no cumple GTFS-RT o pierde cobertura.

**Encontrado al estrenarlo**: en el feed real, el viaje 18070018000115300101 salía dos veces: el bus 740 (GPS
de hace 8 min, parado en cabecera) seguía anunciándolo después de que lo hiciera el 829. Prueba de regresión que
fallaba antes del arreglo; ahora manda el GPS más reciente.

**Siguiente**: evaluar el feed tal como se publica (sus horas frente al paso real) para el informe de Dbus.

## 1/12/2026 (martes, tarde) · v0.14.0 · Viajes que aún no han salido

**Industrialización** (PR #1 y #4): CI obligatoria, `main` protegida, usuarios de base de datos por servicio,
capturas protegidas hasta persistirlas y registro de pendientes en `docs/calidad/`. Desde ahora todo cambio va por
rama y PR, con pruebas que fallen antes del arreglo.

**Hecho**
- El GTFS de Dbus no dice qué viaje hace después cada autobús, pero el `trip_id` lo codifica (cifras 9–12 = coche).
  Comprobado con los datos: el mismo bus hace el viaje siguiente en el 98,6 % de los casos.
- Retraso heredado para los viajes sin salir: 1:35 frente a 1:52 del horario; a menos de 3 min, 0:50 frente a 1:47.
  Gana los cinco días. Vuelta mínima en cabecera: 60 s.
- En el feed, la parada del mapa y el planificador, con su propio margen (79,7 % de cobertura).

**Aprendido**: las líneas 46, 31, 36 y 37 recuperan en cabecera más de lo que prevé la regla; cuando Dbus sí
publica retraso para un viaje sin salir (0,1 %), acierta más que nosotros.

**Siguiente**: calidad y vigilancia del feed; vuelta mínima por línea.

## 1/12/2026 (martes, tarde) · v0.13.0 · Cambio de enfoque

**Decisión**: no competir con Google Maps como planificador. Lo que nos diferencia es la hora real de los buses
(1:14 frente a 2:40 de Dbus); si Google muestra tiempo real de Dbus, muestra la previsión de Dbus. El producto pasa a
ser el **motor de predicción**: feed GTFS-RT, mejor modelo de buses, información para operadores y «¿cuándo llega mi
bus?». El planificador se congela.

**Hecho**
- Feed GTFS-RT TripUpdates con nuestras previsiones e incertidumbre (mitad del intervalo p10–p90 del margen).
  En la simulación: 60 viajes, 852 paradas previstas, 728 con incertidumbre. La librería oficial de Google lo lee
  sin errores, incluidos los retrasos negativos (codificación de 10 bytes).
- Plan maestro, Gantt y oportunidades reorganizados con el nuevo enfoque.

**Siguiente**: retraso del viaje anterior del mismo bus (que el feed cubra también los viajes aún sin salir) y
calidad/vigilancia del feed.

## 1/12/2026 (martes, mediodía) · v0.12.0

**Comparación con Google Maps** (Gros → Bentaberri, misma ubicación): nuestro algoritmo encontraba su misma opción
(bus 33) pero la ordenaba detrás de una con dos transbordos y topo de una parada. Cambiado a coste humano; ahora la
primera opción coincide con la de Google (12:10 → 12:36 frente a 12:08 → 12:35). Lo que Google muestra y nosotros aún
no: **precio del billete** y caminos a pie reales (800 m por calle frente a nuestra estimación en línea recta × 1,3).
Lo que nosotros damos y Google no siempre: hora prevista por GPS en cada tramo (p. ej. «24: 7 min tarde»), margen
de confianza y qué es previsto y qué programado.

## 1/12/2026 (martes, mediodía) · v0.11.0

**Hecho**
- Callejero de Gipuzkoa desde OpenStreetMap en la Raspberry (14.336 lugares, renovado cada semana); búsquedas sin
  espacios y con número de portal. En vivo: Gros → «benta berri» con el Dbus 33 en hora prevista.
- Tramos dibujados por la calle; Planifica revisado en el móvil.

**Aprendido**
- Los servidores públicos de Overpass están saturados y piden no automatizar: el extracto diario de Geofabrik es la
  vía sólida.
- El municipio por el núcleo más cercano falla (Martutene salía en Astigarraga): hacen falta los límites municipales.
- Chrome sin pantalla no baja de ~500 px: para probar el móvil hay que usar `movil.html`.

**Decisiones**
- Callejero propio (OpenStreetMap) en vez de un servicio de pago: sin coste por búsqueda, sin enviar las búsquedas
  de los usuarios fuera y sin restricciones de almacenamiento. Pendiente valorar el callejero oficial de Euskadi
  con portales.

## 1/12/2026 (martes, tarde) · v0.10.0

**Hecho**
- Servicio planificador en la Raspberry: red diaria automática (hoy y mañana, 16 s cada una), horas previstas cada
  30 s (83 viajes de Dbus, 106 de Euskotren, 10 de Renfe a las 11:15) y API.
- Pestaña «Planifica» en el mapa (http://localhost:8002) y enlaces que abren un viaje.

**Aprendido**
- Dbus publica el color de todas sus líneas como blanco: se usa la paleta propia del mapa.
- El primer refresco tras reiniciar tarda ~40 s (descarga el horario de Dbus para el modelo): hasta entonces el
  planificador responde con horas programadas y lo dice.
- En trayectos interurbanos domina Lurraldebus, sin tiempo real: es la mayor laguna para el objetivo.

**Siguiente**: arrastrar el retraso del viaje anterior del bus (Dbus en cabecera), medir los transbordos con días
reales y dibujar los tramos por la calle (hoy, recta entre paradas).

## 1/12/2026 (martes) · v0.7.0 → v0.9.0

**Hecho**
- Margen de confianza calibrado (cobertura 79 % en un día no usado; objetivo 80 %) y análisis diario automático.
- Biblia de los modelos en `docs/modelos/`. Plan maestro con Gantt y página para presentar.
- Red multimodal con los 21 operadores y planificador RAPTOR (0,03 s por consulta).
- Paradas con nombre limpio, municipio y lugares (1.577 lugares); buscador euskera/castellano.
- Corregido en RAPTOR: dos tramos andando seguidos. Alternativas filtradas.
- Festivos deducidos del horario de Dbus: 8/12, 25/12, 1/1 festivos; 24 y 31/12 reducidos.
- **Paso 3: planificador con horas previstas**, adelantado al plan (previsto del 14/12 al 29/1). En vivo a las
  11:03: C1 Gros → Tolosa +1 min; 207 viajes con hora prevista.

**Aprendido**
- Euskotren publica de madrugada la previsión de todos sus viajes del día y luego solo los cambios: hay que mirar
  todo el día, no las últimas horas.
- Los viajes de Dbus que aún no han salido no tienen GPS: hoy se planifican con el horario (oportunidad: arrastrar
  el retraso del viaje anterior del mismo bus).

**Decisiones**
- El planificador marca siempre qué es previsto y qué programado: nunca presentar un horario como tiempo real.
- Trabajo proactivo: diario, versiones con etiquetas y lista de oportunidades revisada en cada bloque.

**Siguiente**: red multimodal automática cada día, API del planificador y planificador en el mapa.

## 30/11/2026 (lunes) · v0.4.0 → v0.6.0

**Hecho**
- Copias diarias verificadas, panel de estado y vigilante con avisos ntfy.
- Evaluación de previsiones: GPS 1:14 frente a Dbus 2:40; regla de cabecera (Dbus publica retrasos falsos en
  cabecera).
- Diagnóstico de los datos. Corrección de la deduplicación de previsiones (trip_id repetidos cada día).
- Mapa en vivo y simulación con marcador; medición de 7 formas de dibujar el bus: la ganadora recupera el retraso
  de publicación y no retrocede (144 m frente a 630 m). El bus avanza por su recorrido.

## 28/11/2026 (sábado) · v0.3.0
- Proyecto reorganizado por operador. Despliegue en la Raspberry sin perder datos (6 s de corte).

## 27/11/2026 (viernes) · v0.1.0 → v0.2.0
- Piloto Dbus, recogida multimodal de 13 operadores, PostgreSQL, API y Raspberry Pi.
