# Decisiones humanas y uso de inteligencia artificial

Este documento explica quién ha hecho qué en **Garaiz** (hasta el 14/12/2026 se llamaba «gipuzkoa mugituz»). Sirve de base para la sección de uso de IA de la
memoria de los Premios Open Data Euskadi. Las bases de la sexta edición (2026) piden indicar las herramientas de IA
utilizadas y las fases en las que intervinieron, y exigen una intervención creativa, técnica o analítica significativa
de las personas autoras.

Todo lo que se afirma aquí se puede comprobar en el repositorio:
- el [diario](diario.md), donde cada entrada marca lo que pidió, vio o decidió el autor (*Usuario*, *Decisión*);
- los pull requests y los commits;
- los comentarios de las pruebas, que citan la petición humana que las originó («Usuario (9/12/2026): …»).

## En resumen

El proyecto lo concibe, dirige y valida una persona: **Ander Sein Otegui**. La IA trabaja como un equipo de desarrollo
al que se le encarga el trabajo técnico, siempre bajo unas reglas fijadas por el autor y con su validación del
resultado.

| Decide y valida la persona autora | Ejecuta la IA, bajo esas decisiones |
| --- | --- |
| Qué problema se resuelve y para quién | Escribir el código que lo implementa |
| Qué se construye, en qué orden y qué se aparca | Proponer alternativas y medirlas con el histórico |
| Cómo se ve y se usa la aplicación | Traducir la decisión de diseño a HTML, CSS y JavaScript |
| Qué datos se usan y cuáles no, y con qué licencias | Leer, guardar y validar esos datos |
| Las reglas de calidad y de arquitectura | Escribir las pruebas que esas reglas exigen |
| Si una versión funciona: la prueba en la calle y en el móvil | Desplegar y verificar en el servidor |
| La infraestructura, el dominio y la operación | Documentar cada cambio en el diario |

## Herramientas de IA utilizadas y fases

| Herramienta | Fase | Qué hizo | Qué hizo el autor en esa fase |
| --- | --- | --- | --- |
| Claude Code (Anthropic) | Primer prototipo (27/11/2026) | Piloto de localización y predicción de los buses de Dbus (commit `35ba2f3`, ya con la marca «Co-Authored-By: Claude») | Aportó su capturador de Dbus (SIRI y GTFS-RT), eligió el problema, las líneas piloto y las fuentes, y redactó el encargo ([encargo-y-glosario.md](encargo-y-glosario.md)) |
| Codex (OpenAI) *[uso posible, a confirmar por el autor]* | Fase inicial (hasta el 27/11/2026) | El encargo se redactó pensando en Codex y el lanzador del capturador de Windows usa su entorno de Python. Los dos commits del 27/11 sobre PostgreSQL, API y validación en la Raspberry Pi no llevan marca de IA | Separación de recolectores, PostgreSQL y API propia, y validación en su Raspberry Pi |
| ChatGPT (OpenAI) | Imágenes | Generación de los logotipos y de las imágenes de los vehículos | Decidió qué debían mostrar, eligió entre las versiones y las aprobó |
| Claude Code (Anthropic) | Desarrollo desde el 27/11/2026 | La mayor parte del código, las pruebas, los scripts de medición, la documentación y las traducciones a euskera e inglés | Decidió qué hacer y en qué orden, fijó las reglas de calidad, revisó cada resultado en el móvil y en la calle, y aceptó, cambió o descartó cada propuesta |

**Proporción comprobable:** de los 190 commits hasta el 9/12/2026, 107 llevan la marca «Co-Authored-By: Claude». Los
demás son del autor o de la fase inicial.

**Imágenes:**
- El autor creó las imágenes de los vehículos y los logotipos con ChatGPT (OpenAI), generación de imágenes: decidió qué
  debía verse, eligió entre las versiones y las aprobó.
- Claude Code solo las recortó y redujo de tamaño para el mapa.
- La investigación previa de fuentes de datos públicos la hizo el autor, sin ChatGPT.

**Dentro de la aplicación no hay IA generativa.** Las previsiones de llegada y la posición estimada de los autobuses
salen de modelos estadísticos sobre el histórico (tiempos por tramo, retraso del viaje anterior), cuya precisión se mide
cada día y se publica. Ninguna decisión que afecte a la persona usuaria la toma un modelo de lenguaje.

## Lo que han aportado las personas

### 1. Origen e idea
- **El problema.** Saber si merece la pena salir ya hacia la parada viendo dónde va el autobús, algo que la app oficial
  de Dbus no enseña. Viene de la experiencia del autor como usuario del transporte de Donostia.
- **El punto de partida técnico.** Su propio capturador de Dbus para Windows, que consultaba GTFS-RT y SIRI cada 20
  segundos ([captura-original-LEEME.md](captura-original-LEEME.md)).
- **La visión.** Una sola plataforma para todo el transporte de Gipuzkoa, pensada primero para el móvil (2/12/2026).

### 2. Producto y prioridades
- **No competir con Google Maps como planificador** (1/12/2026). Lo que diferencia al proyecto es la hora real de los
  autobuses y verlos en el mapa.
- **Aparcar el planificador** y centrarse en el mapa con previsiones en cada parada (2/12/2026).
- **Donostia como epicentro**, con el orden de los transportes Dbus, dBizi, Euskotren, Lurraldebus, Renfe y urbanos
  (7/12/2026).
- **Integrar la bici** como un transporte más: bidegorris y dBizi, con enlace a su app oficial (7/12/2026).
- **El euskera y la página de Información, imprescindibles para la primera versión pública** (7/12/2026). Después,
  inglés y texto grande (8/12/2026).
- **Los avisos «llega tu bus», aparcados** (8/12/2026). El autor vio el prototipo y decidió no implementarlos hasta
  publicar la app en App Store y Google Play.
- **Estudio de la competencia** (Bide+, Rutalo, Euskadi Go) para posicionar el proyecto, sin copiar código, textos ni
  datos de otros ([competencia.md](competencia.md)).
- **Margen de la llegada (14/12/2026).** Nivel «prudente»: el extremo temprano del intervalo se calibra por línea para
  que el bus llegue antes de él como mucho 1 de cada 20 veces; centro y extremo tardío sin cambios. Se mide en la
  página semanal; el arreglo de fondo de las peores líneas es H2 (#264).
- **Reserva nocturna del evaluador (14/12/2026).** Permiso puntual, no regla general: una tarea programada sin modelo
  reserva cada noche los días ocultos del evaluador hasta el 21/12 y se apaga sola (#264).
- **Garaiz visible antes que #140, y gipuzkoa.garaiz.eus como dirección oficial en paralelo con la antigua (14/12/2026).**
  Cabecera con el símbolo y «garaiz» del dibujo y «gipuzkoa» como texto; favicon de 16 px simplificado. Sin redirigir
  la dirección antigua hasta decidir cómo pasan los favoritos (#272, #274, #275).
- **Sin traspaso de favoritos y una sola dirección (14/12/2026).** No se traspasan favoritos ni ajustes al cambiar de
  dominio, ni se avisa: hoy la app la usa una sola persona, de confianza, y perder lo guardado no importa. Tras la
  prueba completa en gipuzkoa.garaiz.eus (APTO), `transporte.andersein.com` redirige allí conservando ruta y
  parámetros, con una redirección temporal (302) en Cloudflare que pasará a permanente cuando lo diga el director.
  Motivo: una sola dirección antes de las fichas de las tiendas y la promoción (#274 cerrada, orden #279).
- **La app sin ubicación (15/12/2026, orden #294).** Sobre el diseño del equipo («¿Dónde estás?» una vez, recordado y
  cambiable con un toque), el director aprobó tres cambios con condiciones: 1) el permiso ya no se pide al abrir, pero
  si ya estaba concedido se usa sin pedir nada, y la primera pantalla ofrece «Usar mi ubicación» y «Elegir un sitio»
  igual de visibles; 2) una posición con más de 250 m de error no se pinta como «tú» pero no se descarta: se usa como
  zona aproximada, se dice que lo es, se ofrece afinar y se sigue intentando mejorar, y el umbral se ajusta con datos;
  3) cambia la regla de #176: lo elegido a mano manda sobre el GPS hasta que la persona toque ⌖, y se guarda solo en
  el móvil (#295, #296, #297).
- **Prioridades desde el 18/12/2026 (16/12/2026).** Primero la posición entre GPS con pausas en paradas y semáforos,
  nunca en mitad de una rotonda (#326, idea del director a partir de un audio de un usuario); en paralelo, cerrar el
  uso sin ubicación (#295 → #300); después lo imprescindible del premio (#312, #306) y el empaquetado detrás.
- **Cómo debe verse moverse el bus (17/12/2026, orden #334).** Mientras va en marcha, siempre se mueve, a un ritmo
  creíble de ciudad (30–50 km/h), y solo para en paradas y semáforos. El tiempo que sobra se gasta esperando allí, no
  yendo más despacio. Sin empeorar la honestidad de la posición. El arreglo cubre servidor y navegador.
- **Coste de error aceptado (17/12/2026, #334, opción 1).** El candidato cumple todo lo que se ve, pero el error frente
  a la recta entre GPS sube (+4,6 m de mediana, +14 m de p90, con datos de investigación). El director acepta el coste
  y los límites pasan a +5 m, +15 m y +25 m por línea, registrados antes del veredicto. Después, sin bloquear: medir
  contra una posición real que también pare en las paradas y revisar las líneas B8 y 41 (#339). La recomendación fue
  del maestro (IA); la decisión, del director.
- **Encender el plan antes del veredicto (17/12/2026, órdenes #350 y #354).** Decisión del director: el bus que
  para solo en paradas y semáforos se enciende hoy en producción sin esperar al veredicto con los días reservados,
  porque lo visible ya está medido con datos de investigación y el coste de error estaba aceptado. El veredicto sigue
  sus reglas; si no cumple, se apaga. También del director: el tope de memoria del mapa a 1,5 GB antes de encender y
  despliegues manuales para esto y para «Cerca» (#349). Decisiones del equipo (IA): no incluir #343 hasta la guarda
  de llegada y entregar #349 en un solo despliegue.
- **Chincheta y botón Atrás (17/12/2026, órdenes #296 y #349).** El director eligió la chincheta para elegir un sitio
  del mapa y, cuando falló dos veces el cierre con el botón Atrás, el arreglo de raíz que propuso el estratega (IA):
  la chincheta no vuelve atrás en el historial y, tras cerrarla con un botón, el primer Atrás no hace nada visible.
  Decisiones del equipo (IA): el centro del mapa no vale como origen hasta el primer gesto, y lo que dice el campo
  Origen es de donde sale el viaje (si se cambia sin elegir, no se calcula nada).
- **Pestaña «Ir» (19/12/2026, tanda 1, #472).** El director pidió renombrar «Cerca» porque lo principal ya es
  planificar; eligió «Ir» (Joan, Go) entre las propuestas del maestro (IA), que descartó «Planificador» por largo.
  El contenido no cambia.
- **Tandas sin revisor (19/12/2026, órdenes #472 y #473).** Para bajar el gasto, hasta el 25/12 el equipo trabaja
  sin agentes revisores ni probadores; la CI sigue obligatoria y el director prueba cada tanda con una tabla.
- **Terminar y parar (17/12/2026, orden #333).** Se acaba lo que está en marcha y el equipo para hasta nuevo aviso,
  para dejar la Raspberry al otro equipo del director (Flow).

### 3. Diseño e interfaz
- **Identidad propia.** Marca y logotipos «gipuzkoa mugituz» del autor, creados por él con ChatGPT. El completo donde
  hay sitio y el símbolo donde no, con el mismo verde en cabecera y app (7/12/2026).
- **Interfaz minimalista**, solo con los textos imprescindibles (7/12/2026).
- **Navegación.** Cuatro pestañas, con Información en la barra inferior (7/12/2026). Un solo selector de transportes
  que manda sobre el resto, y un solo buscador en Líneas (7/12/2026).
- **Qué enseña la parada.** Solo lo que falta para cada línea, y la distancia si el bus ya viene (1/12/2026).
- **Letreros.** El tiempo es siempre lo que falta, con el retraso dentro; debajo solo «con retraso» o «adelantado»
  (9/12/2026). El autor detectó que «3 min» con «+3 min» debajo confundía.
- **Nunca decir «ha pasado» si no se sabe.** Tres estados en el letrero (7/12/2026).
- **Bicis.** Eléctricas, mecánicas y huecos para dejar la bici, de un vistazo (7/12/2026).
- **Vehículos.** Autobús y trenes vistos desde arriba con imágenes creadas por el autor, y su tamaño proporcional al
  zoom (9/12/2026).
- **Mapa limpio.** Sin comercios en el fondo, a pantalla completa, sin botones sobrantes en el móvil y sin quedar en
  blanco fuera de Gipuzkoa (2–7/12/2026).
- **Resultados que caducan.** En «¿A dónde vas?», el botón para repetir la búsqueda va como icono ↻ en la cabecera
  de la hoja, y la opción cuya hora de salir ya pasó se marca sin mover ni tapar la lista (13/12/2026). El autor eligió
  esta forma entre las que propuso el estratega, tras dos intentos que movían o tapaban la lista.

### 4. Modelos y análisis de datos
- **Medir antes de decidir.** Principio del autor, aplicado en cada cambio de los modelos.
- **Decisiones tras las mediciones** (7/12/2026):
  - estimar la posición del bus en lugar de enseñar el último GPS (622 → 135 m de error);
  - quitar el «ritmo» del propio bus porque empeoraba la posición;
  - retirar la regla «el letrero manda» porque se equivocaba más.
- **No pedir nada a los operadores** (2/12 y 7/12/2026). El autor descartó pedir a Dbus un GPS más frecuente: las
  mejoras tienen que salir del modelo, con los datos públicos tal como son.
- **Conocimiento del terreno.** El autor explicó cómo usa cada línea el colchón en cabecera (1/12/2026), base de la
  regla de espera en cabecera.
- **Vigilar la calidad del dato.** Pidió analizar el retraso del GPS de Dbus, buscar fuentes alternativas, vigilarlo y
  recortar la parte que depende del proyecto (9/12/2026).
- **Buses parados en el mapa.** Detectó que se quedaban quietos y luego avanzaban de golpe, y pidió interpolar mejor.
  Tras repetir siete días de histórico, el bus pasó de estar parado en el mapa el 52 % del tiempo al 13 % (9/12/2026).

### 5. Arquitectura, calidad y forma de trabajar
- **Estructura del proyecto.** Una plataforma común y una carpeta por operador, siguiendo la experiencia del autor en
  otros proyectos (28/11/2026). También quiso separar los recolectores de datos y usar PostgreSQL con una API propia
  (27/11/2026).
- **Reglas de calidad de obligado cumplimiento** ([AGENTS.md](../AGENTS.md)). El autor encargó una revisión de calidad
  independiente y la adoptó como norma ([calidad](calidad/README.md)):
  - cada error se corrige con una prueba que falle antes del arreglo;
  - nunca se borran históricos;
  - permisos mínimos;
  - migraciones versionadas;
  - CI obligatoria con `main` protegida (1/12/2026).
- **Flujo de cada cambio.** Rama, pull request con descripción del problema, pruebas y limitaciones, CI en verde,
  versión etiquetada, despliegue con copia de reversión y verificación en producción. Todo queda en el diario, el
  CHANGELOG y la tabla de calidad.
- **Revisión independiente.** El autor pidió dos cosas (5/12 y 7/12/2026):
  - un *tester* ajeno a los cambios que probara la app como lo haría una persona usuaria;
  - una auditoría de seguridad antes del lanzamiento.
- **Organización como equipo de agentes** (9/12/2026). El autor decidió pasar de una IA que ejecuta peticiones a un
  equipo de agentes con roles fijos que se autogestiona, con él como director: fija el objetivo (la mejor app de
  transporte de Gipuzkoa, con la predicción de los autobuses como núcleo) y valida en la calle. Pidió que cada
  fichero tenga un único agente que escribe en él, que quien escribe código no revise su propio trabajo, dos roles
  para la predicción (uno investiga y otro mide con datos reservados) y métricas de experiencia además del error.
  Fijó qué sigue necesitando su permiso: dinero y cuentas, exposición pública, comunicación con terceros, textos
  legales y cualquier operación que borre datos ([CLAUDE.md](../CLAUDE.md)).
- **El equipo, en la Raspberry** (9/12/2026). Para dirigirlo desde el móvil sin el PC encendido, el autor decidió que
  el equipo trabaje en la Raspberry con un usuario propio sin permisos sobre producción (descartó la opción rápida
  con su usuario administrador) y cambió su regla anterior: los experimentos de predicción pueden correr allí, con
  tope de memoria y procesador y solo leyendo los datos.

- **Un estratega, aparte del coordinador** (10/12/2026). El autor decidió que las decisiones estratégicas de producto
  las piense un modelo distinto (Fable), como su mano derecha, y que el coordinador del equipo siga en Opus: ejecutar
  herramientas no necesita esa capacidad, pensar la estrategia sí. Primer encargo: cómo ver dónde está el autobús
  al tocar una línea en Cerca; el autor aceptó la propuesta y que vaya después de «Tus paradas». El mismo día
  fijó el reparto de modelos: todo lo que sea pensar, razonar o revisar, como mínimo Opus o Fable; Sonnet solo para
  ejecutar tareas ya bien definidas. Unió el agente de producto (crítica de interfaz, ideas, marketing) al estratega,
  porque el producto también es estrategia; si una crítica necesita capturas, las saca un ejecutor y la analiza Fable.

- **Un probador y más capacidad para los ejecutores** (12/12/2026). Tras varias versiones con fallos visibles que la
  revisión de código no vio, el autor decidió crear un agente probador (Opus) que use la app como una persona en
  móvil y ordenador, cuestione el diseño justificando cada objeción y sin cuyo visto bueno no se fusiona nada que se
  vea; pasó frontend y backend a Opus para que resuelvan mejor los problemas; reactivó el despliegue automático de
  las 04:00 con todo validado, avisándole antes por si quiere desplegar él; y reabrió el planificador como
  «programar una salida» en versión mínima, detrás del arreglo de Lasarte.

- **Rutas sensatas, con datos abiertos y sin motor externo** (13/12/2026). Tras ver en la calle rutas absurdas
  (un bus de una parada en vez de andar desde el Topo; un rodeo por Pasaia), el autor descongeló la mejora del
  planificador y se ofreció a aportar capturas de Google Maps como referencia; aceptó la recomendación del equipo de
  seguir con el motor propio. Decidió obtener las vías y bidegorris del extracto semanal público de OpenStreetMap
  (Geofabrik) en lugar de servidores Overpass de terceros, tras un veto a la IP; aprobó «Llegar a las…» para después
  de la siguiente entrega; mantuvo paradas y vehículos atenuados de fondo con un viaje buscado; y pidió doblar
  agentes de frontend si hacía falta para terminar antes.

### 6. Validación en la calle
El autor ha usado la aplicación en sus desplazamientos y ha encontrado errores que ninguna prueba automática había
detectado. Cada uno se convirtió en una prueba de regresión:
- **Línea 8** (1/12/2026): la parada siguiente salía a 5 min cuando el bus ya llegaba. A cada viaje le faltaban sus
  propias paradas.
- **Líneas 29 y 9** (4/12/2026): una parada solo enseñaba un recorrido, porque el bus aún hacía su viaje anterior.
- **Línea 33 desde Baratxategi** (4/12/2026): los dos sentidos no se distinguían.
- **Trenes** (6–7/12/2026): «el tren tiene una única vía». Salían vías paralelas.
- **Vuelta a la pestaña** (7/12/2026): vídeo del autor con los buses corriendo y girando al volver a la app.
- **«29 · 4 min»** (3/12/2026): no se entendía 4 minutos para qué ni desde dónde.

### 7. Infraestructura y operación
- **Servidor.** Raspberry Pi propia del autor, con sus límites de memoria y sus copias diarias verificadas.
- **Publicación.** Dominio `transporte.andersein.com` y túnel de Cloudflare, dados de alta por el autor (3/12/2026).
- **Avisos.** Avisos al móvil con ntfy y resumen diario, configurados por el autor.
- **Despliegue nocturno** (11/12/2026). El autor decide que producción se actualice como mucho una vez al día, de
  madrugada, con un usuario propio (`despliegue`) y no con el suyo, y que una versión que no quede sana se retire
  sola: «No podemos dejar una versión desplegada que no funciona». La IA propone que lo haga un guion fijo, sin IA,
  con una regla de sudo de órdenes exactas, y a las 04:00 en vez de a las 2–3 para ir detrás de la copia verificada.

- **Base de experimentos** (14/12/2026). Para volver a mejorar la predicción, el autor acepta que el equipo tenga
  en la Raspberry una copia de solo lectura del histórico, en un PostgreSQL aparte que solo escucha en la propia
  máquina. Elige que comparta los límites del equipo (4 GB y 2 núcleos), siempre encendida y renovada a demanda; la
  regla de sudo la instala él (#91, #263).

- **Garaiz** (14/12/2026). El autor cambia el nombre de la app a «Garaiz» (garaiz.eus) porque «Gipuzkoa Mugituz» es
  una iniciativa de la Diputación y la app parecería oficial (#265). Elige el lema «Bus, tren y bici de Gipuzkoa, en
  tiempo real» con la condición de que sea verdad para las tres cosas, el identificador `eus.garaiz.app` para las
  tiendas y entrega él mismo el logotipo y el icono (#268). La IA propuso los lemas, el identificador y el inventario.

- **Variante W del movimiento del bus** (18/12/2026). Viendo las cifras del intento único (#385), el autor elige
  aceptar su coste y encenderla, con dos condiciones previas: grabar la bajada de Herrera con el probador y medir el
  coste con unos 150 buses. Si alguna sale mal, no se enciende y se le avisa (#358).

### 8. Responsabilidad, datos y ética
- **Titular** de la aplicación, del aviso legal y del contacto.
- **Fuentes y licencias.** Solo datos abiertos de las administraciones vascas (Moveuskadi, Open Data Euskadi), Renfe
  Data, OpenStreetMap y dBizi. La licencia de dBizi está pendiente de confirmar con su titular antes del lanzamiento.
- **Privacidad.** Sin cuentas ni seguimiento; la ubicación no queda registrada en el servidor
  (7/12/2026).
- **Marcas.** No se usa el logotipo de la Diputación, y la aplicación se presenta como no oficial.

## Propuestas de la IA que el autor cambió o descartó

| Fecha | Propuesta | Decisión del autor |
| --- | --- | --- |
| 1/12/2026 | Pedir a Dbus un GPS más frecuente | Descartado: sin pedir nada a los operadores |
| 2/12/2026 | Seguir con el planificador de rutas | Aparcado: primero el mapa |
| 6/12/2026 | Motor de rutas propio | Abrir Google Maps con el viaje; después, ocultarlo sin borrarlo (7/12/2026) |
| 7/12/2026 | «El letrero manda» | Retirada tras medir que empeoraba |
| 7/12/2026 | Ritmo del bus en la posición | Retirado tras medir que empeoraba |
| 8/12/2026 | Avisos «llega tu bus» (prototipo de cinco pantallas) | Aparcados hasta estar en las tiendas |
| 9/12/2026 | Aprobación manual de cada fusión | Descartada: el control está en las decisiones y la validación, no en un clic |
| 9/12/2026 | Vehículos de 54 px a cualquier zoom | Rehecho: tamaño proporcional al zoom |
| 9/12/2026 | Que el director aprobara cada fusión y cada despliegue del equipo de agentes | Descartado: el equipo se autogestiona y él fija objetivos y límites |

## Decisiones del equipo de agentes (IA)

Decisiones de producto o de método tomadas por el equipo dentro de los objetivos del autor, sin consulta previa.
El autor puede revocarlas; si lo hace, pasan a la tabla anterior.

| Fecha | Decisión | Motivo |
| --- | --- | --- |
| 9/12/2026 | Criterio para llevar un modelo a producción: bajan mediana y p90 del error, gana en ≥ 5 de 7 días reservados, ninguna línea empeora más de +10 s de mediana o +30 s de p90, y las métricas de experiencia no empeoran más de 1 punto o un 10 % | El autor pidió que el equipo propusiera el umbral; exigir varios días evita confundir una mejora con el ruido de un día |
| 9/12/2026 | Mientras haya menos de 4 semanas de histórico, se reservan 3 días (laborable, sábado y festivo) en lugar de una semana | Con 13 días de datos, reservar una semana dejaba al investigador solo 6 |
| 11/12/2026 | Paradas apiladas: se agrupan a 24 px de pantalla y se acepta 1,8 % de paradas aún tapadas a 390 px frente al objetivo del 1 % | La mejora es de 22 % a 1,8 %; un radio de 28 px no la mejoraba, y el toque lo resuelve la regla de la parada más cercana. Lo valida el autor en la calle |
| 12/12/2026 | Paradas juntas de varios operadores: caras separadas (±10 px, triángulo con 3) en vez de semicírculos | Cada cara queda idéntica a la parada suelta de su operador; el semicírculo cambiaba el icono |
| 12/12/2026 | Burbujas de «tus paradas»: el destino es el del próximo viaje, no se pone burbuja con la parada abierta, la T1 se llama «Topo» y la parada de cabecera no se ofrece | Caso de Lasarte (#199): el mapa decía «→ Lasarte» en Errekalde mientras la hoja contaba otra cosa |
| 13/12/2026 | Planificador propio (RAPTOR) en vez de un motor externo; OpenTripPlanner o MOTIS solo como plan B para los tramos a pie | Los fallos eran de parámetros y filtros, no del algoritmo; las condiciones de Google prohíben mostrar sus rutas sobre un mapa que no sea suyo, no conocería nuestras previsiones y recibiría origen y destino de cada persona |
| 13/12/2026 | Con un viaje buscado se ocultan vías, tramos de tren, bidegorris y marcas de línea, y no solo se atenúan | La línea roja de Renfe se confundía con el viaje (#217) |
| 13/12/2026 | Cada opción de «¿A dónde vas?» enseña la hora de salir de casa y la de llegada, la duración y los minutos a pie; la lista va por llegada y, con la misma llegada, primero la de menos transbordos | Con el acceso a pie de hasta 900 m la hora del vehículo ya no servía (#234, #236); así lo hacen Google Maps y Citymapper |
| 13/12/2026 | Buscador: un nombre repetido en varios municipios solo sube por cercanía si está a ≤ 5 km y 3 veces más cerca que el primero; dentro de ese radio sube aunque sea una parada (Arrasate) | Sin umbral, «Hondarribia» desde Zumaia daba una parada de Arrasate a 30 km (#235) |
| 13/12/2026 | De noche se descartan esperas de transbordo de más de 60 min y se ofrece ir a pie si dura ≤ 30 min o llega antes | A las 00:05 se proponía búho y 4 h 30 min esperando al Topo (#251) |
| 13/12/2026 | No se ofrece una opción que sale igual o antes, llega igual o después y tiene los mismos transbordos o más que otra (horas comparadas en minutos), salvo que ahorre 5 min a pie por cada transbordo de más | Egia → Lasarte proponía «9 › 40 › T1» junto al T1 directo, con la misma salida y la misma llegada (#252) |
| 13/12/2026 | Los paseos se miden por la red de calles de OpenStreetMap con un cálculo propio en la Raspberry (sin servicios de terceros); un paseo de más de 30 min no va primero si un bus llega como mucho 10 min después; los metros mostrados cuadran con los minutos | «A pie 9 min» de San Pedro a Donibane cruzando la bahía, cuando son 6 km (#255) |
| 14/12/2026 | Número de línea: si oscurecer el color de la línea un 10 % o menos basta para leer el blanco a 4,5:1, se oscurece y queda blanco; si no, tinta oscura. La misma línea, igual en todas las pantallas | El verde oliva con tinta oscura se veía apagado junto a la 29 y Lurraldebus en blanco (probador, #139) |
| 14/12/2026 | Si Cerca conserva datos tras perder la conexión, cada paso da su hora de reloj y no minutos, sin «en directo», y se quitan los ya pasados; sin pasos, «Sin datos ahora» | Una fila vieja decía «Hendaia 4 min» una hora después, con el tren ya pasado (probador, #140) |
| 18/12/2026 | La chincheta de «Seleccionar en el mapa» queda fija en el centro y se mueve el mapa por debajo; sustituye al «toca y cae» de #349. Los pasos 1, 2 y 6 de #368 quedan sustituidos por el rediseño de Cerca | Orden del director #386 («como Uber»). Se conserva que nada se elige sin pulsar el botón y que la app no mueve el mapa (#390) |
| 19/12/2026 | Con el mismo autobús se sube en la parada más cercana al origen y se baja del último en la más cercana al destino, salvo que otra llegue al menos 5 min antes o ahorre más de lo que cuesta andar | El 33 se cogía en Otxoki pasando por Txara II (#474); una de cada tres búsquedas por Donostia mandaba andar de más |
| 18/12/2026 | #391: al elegir una línea en la ficha de parada del mapa, la ficha sigue abierta; en Cerca se mantiene la píldora; «Acerca el mapa para ver las paradas» se quita | Comparar dos líneas en una parada cuesta un toque y no tres; la hoja de Cerca es grande y debe recogerse |

## Cómo se ejerce el control humano
1. **Objetivos del autor, ejecución del equipo.** Hasta el 9/12/2026 cada cambio nacía de una petición del autor o de
   una propuesta que él aceptaba. Desde entonces el autor fija los objetivos y los límites, y el equipo de agentes
   decide las tareas dentro de ellos: cada decisión del equipo queda escrita, con su motivo, en el pull request, el
   diario y la tabla «Decisiones del equipo de agentes», separada de las del autor.
2. **Nada se da por bueno sin medir.** Las reglas que fijó el autor obligan a medir antes de decidir y a acompañar
   cada arreglo de una prueba. La IA no puede rebajar esos controles.
3. **Validación del autor.** El autor revisa cada versión en su móvil y en la calle, y su observación manda sobre
   cualquier métrica. Por ejemplo, los buses parados, el letrero confuso o el tamaño de los vehículos.
4. **Trazabilidad.** La versión desplegada se ve en Información y coincide con el CHANGELOG. Cada versión tiene su
   etiqueta y una copia de reversión.

## Pendiente de revisión humana
- Traducciones a euskera e inglés, hechas por la IA. El euskera puntúa en el baremo y debe revisarlo una persona.
- Confirmar si se usó Codex en la fase inicial (marcado *[a confirmar]*).
