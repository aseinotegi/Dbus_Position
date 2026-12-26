# Registro de versiones

Versiones 0.x mientras el producto no esté lanzado (la 1.0.0 será el lanzamiento público en Gipuzkoa). Cada versión
tiene su etiqueta en Git (`git checkout v0.9.0`). Lo que cambia cada día, con más detalle, está en
[docs/diario.md](docs/diario.md); lo pendiente, en [docs/oportunidades.md](docs/oportunidades.md).

## [0.105.4] · 26/12/2026 · Las paradas siguen en el mapa aunque su operador no tenga servicio

**Qué cambia:**
- Las paradas de un operador sin ningún servicio en el día siguen en el mapa y en su ficha, sin salidas. Antes desaparecían y la ficha daba error, como en algunos festivos con los urbanos que no tienen horario de domingo.
- La ficha de parada recibe todas las líneas que pasan por ella, circulen o no hoy. Así se podrán mostrar los avisos del operador, como el de horarios a partir del 1 de enero, también en paradas sin salidas (la parte de la pantalla va en la siguiente versión).

**Por qué:** desde el 1 de enero siete urbanos se quedan sin horarios publicados y sus paradas habrían desaparecido de la app (#520).

## [0.105.3] · 25/12/2026 · Ir: el detalle del viaje, como una cronología limpia

**Qué cambia:**
- Al abrir una opción en «Ir», el detalle se lee como una cronología de arriba abajo: una idea por fila, con la hora a la derecha y una barra del color de la línea.
- La cabecera queda en dos líneas: «23 min · Llegada 11:27» y, debajo, las fichas del viaje (andar › línea › andar).
- Las paradas intermedias se pliegan en «N paradas (M min)» y se despliegan con un toque.
- Fuera repeticiones y filas de relleno. «Ubicación elegida» ya se traduce en euskera e inglés.
- Se conservan los avisos: festivo, en directo, con retraso u horario, bajar al andén y «Hora de salir pasada».

**Por qué:** el detalle se amontonaba y repetía datos (#553, petición del director). Ahora, con la hoja a media altura, un viaje de un bus se lee entero sin desplazarse.

## [0.105.2] · 23/12/2026 · Vigía de contenedores que avisa por correo

**Qué cambia (para el mantenimiento, no se ve en la app):**
- Cada 5 minutos, un vigía en la Raspberry comprueba que todos los servicios están en marcha y sanos y que la web pública responde.
- Si algo falla dos revisiones seguidas, manda un correo, lo recuerda cada 6 horas mientras siga y avisa cuando se resuelve.

**Por qué:** enterarse de una caída sin tener que mirar (#547, petición del director). No puede avisar si se cae la Raspberry entera o la conexión de casa; para eso hace falta un vigía externo (#313).

## [0.105.1] · 23/12/2026 · Pantalla propia de Garaiz cuando el servidor no responde

**Qué cambia:**
- Si el servidor no responde (la Raspberry caída, sin red hasta ella o un error de Cloudflare), quien ya abrió la app alguna vez ve una pantalla de Garaiz con «El servidor no está disponible ahora mismo», en lugar de la de Cloudflare o la del navegador.
- La pantalla tiene un botón «Reintentar», vuelve a intentarlo sola cada 30 s y está en castellano, euskera e inglés.
- La app y sus datos no se guardan en el móvil: una versión nueva se ve a la primera.

**Por qué:** una caída no debe parecer una página rota de otra empresa (#546, idea del director). Quien entra por primera vez con el servidor caído sigue viendo la página de Cloudflare: eso solo se cambia allí.

## [0.105.0] · 23/12/2026 · Al abrir la app, la G de Garaiz mientras carga el mapa

**Qué cambia:**
- Al abrir la app, la G de Garaiz sube desde abajo y su aguja gira como la de un reloj mientras el mapa se carga detrás.
- Cuando el mapa está listo, el ojo de la G se abre en un círculo que crece y deja ver todo ya cargado.
- No añade espera: dura como mínimo 0,7 s, para que no parpadee, y como mucho 4,5 s, aunque el mapa no haya terminado.
- Con «reducir movimiento» activado en el móvil, la G queda quieta y desaparece con un fundido.

**Por qué:** una entrada propia y cuidada en lugar de una pantalla a medio cargar (#545, idea del director).

## [0.104.5] · 23/12/2026 · Los datos fijos ya no pasan de medianoche ni se guardan dos horas

**Qué cambia:**
- Las paradas y líneas «de hoy» (por ejemplo los búhos) caducan a medianoche. Antes, por la caché de Cloudflare, podían seguir siendo las del día anterior hasta casi la una.
- Lo fijo se guarda como mucho una hora en total, sumando el servidor y Cloudflare, y no dos.
- El navegador vuelve a preguntar cada minuto como mucho, así que una purga de Cloudflare le llega enseguida.

**Por qué:** lo encontró operacion al revisar las reglas de caché que el director activó el 23/12 (#519, #548).

## [0.104.4] · 22/12/2026 · Las horas lejanas de Renfe llevan «aprox.»

**Qué cambia:**
- Un tren de Renfe en directo al que le faltan 10 minutos o más muestra su minuto o su hora con «aprox.» («inguru» en euskera, «approx.» en inglés).
- Con la ficha abierta, la marca desaparece sola al bajar de 10 minutos.
- En «Ir» la llevan la hora de subir al tren, la de bajar y la de llegada.
- A menos de 10 minutos, lo que es solo horario, Dbus y Euskotren siguen como antes.

**Por qué:** con 20 días de datos, el retraso de los trenes crece por el camino. A partir de 10–15 minutos el error pasa de 2 minutos en 1 de cada 5 trenes, así que un minuto exacto prometería más de lo que sabemos (orden #537, decisión del director: «aprox.» en vez de una franja).

## [0.104.3] · 22/12/2026 · Los trenes dicen de cuándo es su dato y dejan de decir «en directo» si es viejo

**Qué cambia:**
- En las fichas de parada y estación, en Cerca y en Tus paradas, un tren de Renfe o Euskotren cuyo dato tiene 60 s o más ya no pone «en directo» ni «con retraso». Pone «hace 1 min», «hace 2 min»…, en gris.
- Con la ficha abierta, esa edad sigue contando aunque no llegue nada nuevo.
- En la ficha del tren, la puntualidad dice de cuándo es si es vieja, y «Posición GPS de hace N min» avanza con el reloj.
- Lo que es solo horario sigue poniendo «horario».

**Por qué:** un dato que ya no se renueva no debe presentarse como de ahora (orden #537, punto D).

## [0.104.2] · 22/12/2026 · La API dice cuánto hace que llegó el dato de cada tren

**Qué cambia:** por ahora nada visible.
- Cada paso en directo de una parada lleva su edad, `edad_s`: cuánto hace que Renfe o Euskotren dieron ese tren por última vez.
- Cada tren del mapa lleva además la edad de su previsión, `edad_prevision_s`.

**Por qué:** es el dato que necesita la app para dejar de llamar «directo» a un dato viejo (orden #537, punto D). La parte visible llega en la siguiente versión.

## [0.104.1] · 22/12/2026 · Un tren de Renfe que deja de aparecer ya no sigue «en directo»

**Qué cambia:**
- Si Renfe deja de dar un tren en su feed, a los 2 minutos la app pasa a mostrar su horario con «Sin dato de puntualidad», en vez de seguir anunciándolo en directo con un retraso que ya nadie confirma. Si el tren vuelve a aparecer, recupera el directo.
- Si se cae el feed entero de Renfe, la app hace lo mismo que hasta ahora.

**Por qué:** el 22/12, un tren que iba con 42 minutos de retraso desapareció del feed de Renfe y la app lo seguía dando en directo (orden #537, punto C). En 16 minutos de feed real se vieron 2 casos así, los dos al llegar a su final con retraso.

## [0.104.0] · 22/12/2026 · Las fichas de parada y estación se actualizan solas

**Qué cambia:**
- Con la ficha de una parada o estación abierta, los tiempos se ponen al día solos cada 30 s y los minutos de lo que va en directo bajan con el reloj. Ya no hace falta cerrarla y volver a abrirla.
- Lo que es solo horario no hace cuenta atrás ni aparenta ir en directo.
- Al volver a la app (por ejemplo, al desbloquear el móvil) o al recuperar la conexión, la ficha se pone al día al momento. Si el dato tiene más de 45 s, cada fila enseña su hora de reloj y una línea dice de cuándo es el dato.
- La ficha de un tren también se actualiza con cada dato nuevo.

**Por qué:** quien espera en la parada deja la ficha abierta y la mira cada poco. Si no cambia, la app parece parada o da un tiempo viejo (orden #535).

**Coste:** con la ficha abierta y a la vista, unos 3 KB por minuto, cuando la app ya descarga unos 125 KB por minuto del directo. Con la ficha cerrada o la app en segundo plano no pide nada.

## [0.103.4] · 22/12/2026 · El mapa aguanta más gente: datos comprimidos, guardados y un tope propio para «Ir»

**Qué cambia:**
- La app descarga mucho menos al abrirse y en cada actualización. El directo pasa de 155 a 32 KB y las líneas de 899 a 152 KB, porque todo va comprimido.
- Lo que no cambia en el día (líneas, paradas, recorridos, vías y bidegorris) se guarda en el navegador y no se vuelve a descargar.
- Si mucha gente busca viajes a la vez, «Ir» puede decir que está ocupado y reintentar solo, pero el mapa en directo sigue funcionando.

**Por qué:** la prueba de carga (#519) mostró que con unas 250 personas a la vez el mapa se saturaba. Esto quita trabajo al servidor y prepara las reglas de caché de Cloudflare.

## [0.103.3] · 22/12/2026 · La app tiene en cuenta los datos guardados por Cloudflare

**Qué cambia:**
- La app tiene en cuenta cuánto tiempo lleva guardado el directo cuando viene de la caché de Cloudflare, así que los buses no se ven atrasados. Hoy no cambia nada de lo que se ve. Es lo que hace falta antes de poner esa caché.

**Por qué:** la prueba de carga (#519) recomienda que Cloudflare guarde el directo unos segundos para aguantar a mucha más gente a la vez.

## [0.103.2] · 22/12/2026 · Los autobuses aparecen antes al abrir la app

**Qué cambia:**
- Al abrir la app, los autobuses aparecen en el mapa en menos de 2 segundos desde que llegan los datos. Antes tardaban a veces hasta 6 segundos más, porque el teléfono repintaba todos los buses cada vez que llegaba el recorrido de uno.

**Por qué:** lo descubrió la prueba de carga (#519). No cambia nada de lo que se ve, solo llega antes.

## [0.103.1] · 22/12/2026 · Los trenes de Renfe vuelven a mostrar su retraso

**Qué cambia:**
- Los trenes de Renfe vuelven a mostrar su retraso en el mapa, en «Ir», en las fichas y en los horarios. Desde hace unos días todos salían «En hora», aunque fueran 20 minutos tarde.
- Cuando no hay dato de puntualidad, la app dice «Sin dato de puntualidad» en lugar de «En hora». También en Euskotren.

**Por qué:** Renfe ha cambiado cómo publica su tiempo real. Ya no da el retraso de cada tren, solo la hora prevista en una estación. Ahora calculamos el retraso con esa hora y el horario, y no damos por puntual un tren del que no sabemos nada.

## [0.103.0] · 22/12/2026 · La app avisa cuando un operador aún no ha publicado sus horarios

**Qué cambia:**
- Cuando un operador aún no ha publicado los horarios de los próximos días, la ficha de la línea, las favoritas y las paradas lo avisan una semana antes. Por ejemplo, «Aún no hay horarios publicados a partir del 1 de enero. Puede que la línea circule igualmente».
- Si solo faltan algunos días, el aviso lo dice, por ejemplo «de lunes a viernes».
- Con los datos de hoy saldrá desde el 25/12 en siete urbanos (Arrasate, Errenteria, Eibar, Zarautz, Hernani, Oiartzun y Tolosa) y desde el 28/12 en los trenes de Euskotren.

**Por qué:** hasta ahora un día sin horario publicado se veía como «Sin servicio», aunque el autobús circule. No inventamos horarios; decimos que faltan.

## [0.102.2] · 21/12/2026 · Los autobuses aparcados ya no salen en el mapa como si hicieran una línea

**Qué cambia:**
- Un autobús aparcado que Dbus sigue publicando con el último viaje que hizo ya no sale en el mapa como si estuviera haciendo esa línea. Se reconoce porque va más de dos horas por detrás o por delante de su horario. Pasaba con un bus de la B1, un búho que no circula entre semana, que salía parado desde el domingo.
- Ese autobús tampoco cuenta para las horas de llegada, las fichas de parada ni los viajes de «Ir».

**Por qué:** un bus urbano real no va dos horas tarde. Lo que se veía era un vehículo que había terminado su servicio.

## [0.102.1] · 21/12/2026 · Al elegir la hora o las opciones de ruta, la hoja sube y se ve la lista entera

**Qué cambia:**
- En «Ir», al abrir «Salir ahora» o «Opciones», la hoja sube arriba del todo y se ve la lista entera, sin que la tape la barra de pestañas, también en móvil pequeño y con letra grande.
- Al elegir, al tocar «Listo» o al cerrar, la hoja vuelve a su altura y se ve el mapa con el viaje.
- «Llegar a las…» propone ahora dentro de una hora, redondeada al cuarto.
- Los campos de origen y destino ya no subrayan los nombres como faltas de ortografía.

**Por qué:** orden de la dirección #511. En el iPhone, con la hoja baja, solo se veía la primera opción y era muy difícil elegir.

**Pruebas:** 3 pruebas nuevas, y el humo comprueba que con el desplegable abierto se ve la última opción, a 360 con letra grande, 390 y 1280. Tanda sin revisor ni probador, con la CI en verde.

## [0.102.0] · 20/12/2026 · Opciones de ruta y «Llegar a las…» en «Ir»

**Qué cambia:**
- En «Ir», el botón «Opciones», junto a la hora, deja elegir entre Mejor ruta (por defecto), Menos transbordos, Menos distancia a pie y Llegada más temprano. La opción elegida lleva un check.
- Con un filtro puesto se ve «✓ Menos transbordos ✕», que se quita con un toque. La elección se recuerda en el dispositivo.
- En la hora, además de «Ahora» y «Salir a las…», está «Llegar a las…», con día y hora. La app propone los viajes que salen lo más tarde posible y llegan a tiempo, y la lista dice «Llegar antes de las 10:30».
- Las etiquetas de cada opción nunca contradicen el filtro elegido, y «Equilibrada» solo sale cuando es verdad.

**Por qué:** orden de la dirección #503. Un solo criterio no vale para todo el mundo, así que «Mejor ruta» queda como criterio por defecto y quien quiera otra cosa la elige con un toque.

**Límites:** para llegar antes de las 04:00 hay que buscar por hora de salida, y la app lo dice.

**Pruebas:**
- Cada criterio cumple lo que promete en tus 30 viajes de Maps y en 15 de la verificación amplia de #489.
- «Mejor ruta» da lo mismo que 0.101.0.
- Con «Llegar a», nada llega tarde.
- Revisión de los dos PR (#504 y #505) y prueba del probador sobre el conjunto, en móvil pequeño con letra grande y en ordenador.

## [0.101.2] · 20/12/2026 · El correo de contacto pasa a ser kaixo@garaiz.eus

**Qué cambia:** el contacto de Información (Accesibilidad y Aviso legal y contacto, en castellano, euskera e inglés) es ahora `kaixo@garaiz.eus`. Al tocarlo se abre el correo. El correo personal del director deja de verse en la app.

**Por qué:** orden de la dirección #506. Así hay un correo de soporte del proyecto para las tiendas y los premios.

**Pruebas:** una prueba falla si cualquier fichero que se sirve al navegador lleva un correo que no sea de `garaiz.eus`. Fallaba antes del cambio (50690437788). Tanda sin revisor, con la CI en verde.

## [0.101.1] · 20/12/2026 · El aviso de festivo también en la ficha de parada y en «Ir»

**Qué cambia:** el aviso «Festivo. Horario estimado con el de domingo; el operador puede cambiarlo.» sale ahora también en la ficha de parada de Lurraldebus y de los urbanos, y en «Ir» cuando el viaje usa una de esas líneas, los días 25/12, 1/1 y 6/1. Dbus, Euskotren y Renfe no lo llevan, porque marcan el festivo en sus propios horarios.

**Por qué:** cierra lo que faltaba de #494. Hasta ahora, el aviso solo salía en la ficha de línea y en el horario.

**Pruebas:** 3 nuevas. Las dos que comprueban que el aviso sale fallaban antes del cambio (50668669321). Aprobado por el revisor. El probador dio APTO con reloj falso el 25/12.

## [0.101.0] · 20/12/2026 · «Ir» elige como una persona: llegar pronto, andar poco y pocos transbordos

**Qué cambia:**
- La primera opción de «Ir» es la que mejor equilibra llegar pronto, andar poco y hacer pocos transbordos. Ir andando lejos hasta el primer autobús pesa mucho, como pidió el director en #486.
- Debajo salen hasta dos opciones más, solo si de verdad son distintas: una que llega bastante antes, una que sale ya o una desde más cerca.
- Ya no se repiten la misma línea ni la misma parada.

**Por qué:** orden de la dirección #491. Comparamos «Ir» con 30 viajes de Google Maps del director y lo afinamos con la verificación amplia de #489.
- En 29 de los 30 viajes, la opción principal de Maps sale entre las nuestras (con 5 minutos de margen); antes, en 26.
- El criterio del director se cumple en 27 de 28; antes, en 23.
- Ninguna primera opción manda lejos a coger el autobús.
- Hay más búsquedas con dos o tres opciones: en los 30 de Maps, la opción única baja de 25 a 13.

**Pruebas:**
- Batería fija versionada con los 30 viajes de Maps y los 14 de #227 y #228.
- Pruebas de regresión que fallaban antes del cambio (50655420222, 50656939191, 50660130740 y 50663113215).
- Dos vueltas de revisor. La primera encontró que un tren lejano podía quitar el autobús de la puerta.
- El probador dio APTO en móvil y ordenador, con sus casos de #489 resueltos.

## [0.100.3] · 20/12/2026 · Aviso de que el horario de festivo es una estimación

**Qué cambia:**
- El 25/12, el 1/1 y el 6/1, en las líneas cuyo operador no marca el festivo, la ficha de línea y el horario avisan «Festivo. Horario estimado con el de domingo; el operador puede cambiarlo.» (también en euskera e inglés).
- Las líneas que no circulan en domingo dicen «Sin servicio este día» con el mismo aviso, así que se entiende el motivo.
- Dbus, Euskotren y Renfe no lo llevan, porque marcan el día en sus horarios.

**Por qué:** desde 0.100.2 usamos el horario de domingo en esos días. Es una suposición nuestra y quien mira el horario tiene que saberlo (#500).

**Pruebas:** 8 pruebas nuevas, con el reloj en el 25/12 y en los tres idiomas. Las de «hay aviso» fallaban antes del cambio (50661032922). Lo aprobaron el revisor y el probador, con capturas a 360, 390 y 1280.

## [0.100.2] · 20/12/2026 · En Navidad, Año Nuevo y Reyes, horario de festivo y no de laborable

**Qué cambia:**
- Lurraldebus y casi todos los urbanos (Irunbus, Errenteria, Eibar, Arrasate, Hernani, Zarautz, Oñati, Oiartzun y Lasarte) no marcan los festivos en sus horarios. Hasta ahora, el 25/12, el 1/1 y el 6/1 la app daba el horario de un laborable. Por ejemplo, el Donostia–Tolosa salía con 61 salidas en lugar de 28.
- Ahora esos días se usa su horario de domingo en «Ir», en los horarios de línea, en las fichas de parada y en las llegadas.
- Los operadores que sí marcan el día (Dbus, Euskotren y Renfe) siguen con el suyo.
- Las líneas sin servicio en domingo salen como «sin servicio».

**Por qué:** la verificación amplia de la orden #489 encontró el fallo (#494). Con él, la app enseñaba en Navidad autobuses que casi seguro no salen.

**Límites:**
- Es una estimación. La mañana especial del 25/12 y del 1/1 no se reproduce.
- El aviso «horario de festivo estimado» en la pantalla llega en un PR aparte.
- El calendario de festivos incluye 2026 y 2027.

**Pruebas:** 19 nuevas. Las del 25/12 fallaban antes del arreglo (50651665769). El revisor lo aprobó en la segunda vuelta, después de encontrar que faltaba el 1/11/2027. El probador dio APTO con los GTFS reales.

## [0.100.1] · 20/12/2026 · Información sin «Cuánto acertamos» y textos sin dos puntos

- **Qué cambia:** Información ya no tiene el bloque «Cuánto acertamos» y vuelve a empezar por «Sobre el proyecto». Ningún texto de la app usa dos puntos, en castellano, euskera e inglés: las frases van con punto o con coma. Las horas no cambian. En Privacidad y Aviso legal solo cambia la puntuación, salvo el titular, que ahora dice «El titular es…».
- **Por qué:** decisión del director (#444, 20/12).
- **Pruebas:** una prueba impide que vuelvan los dos puntos en los textos visibles de los tres idiomas, y otra que vuelva el bloque. Las dos fallan antes del cambio (50642303724). Tanda sin revisor (#473), con la CI en verde.

## [0.100.0] · 20/12/2026 · «Ir» manda andar lo menos posible

- **Qué cambia:** la primera opción de «Ir» es la que menos se anda. Primero va lo que pasa cerca (parada a 400 m o menos), aunque llegue algo más tarde, y solo se amplía a paradas lejanas o transbordos si lo cercano llega más de 20 min después. Como mucho salen tres opciones, cada una con una etiqueta que dice por qué está ahí: «Menos a pie», «Desde cerca», «Más rápida», «Sale ya» o «Sale antes», «Equilibrada» y «Sin esperas». Junto a cada una se ve lo que se anda, en minutos y metros. Si un bus se coge más adelante porque en la parada cercana pasa antes de que llegues, se dice en una línea. Las estaciones de Euskotren cuentan 3 min para bajar al andén y 3 para salir, y se ven como pasos propios en el detalle. En Renfe no se suma nada.
- **Por qué:** orden de la dirección #486. «Ir» mandaba andar cerca de un kilómetro (el 8 en Zubiaurre 39, el 46 desde Ulia) teniendo el 33 en la puerta.
- **Pruebas:** casos reales de los viajes del director y del revisor (Zurriola, Sagüés, Intxaurrondo → Miramon, Egia → Miramon), los dos lados de cada umbral, el Topo con transbordo y la pantalla en tres idiomas. Todas fallaban antes del arreglo (50618924717, 50623616033). En 200 búsquedas reales, la primera opción ya nunca empieza a más de 800 m habiendo otra cerca (antes, 18). Revisor APROBADO en #488 y #487 tras varias vueltas; probador APTO en el conjunto.

## [0.99.3] · 19/12/2026 · Una sola regla para «Hoy», «Mañana» y «(+1 día)»

- **Qué cambia:** la fila de días de Horarios, el «Cuándo» de Ir y los búhos salen de la fecha de Gipuzkoa, no del orden de la lista: a las 00:03 del domingo ya no sale «Hoy · Mañana · lun 21» saltándose un día, ni cambia de un minuto a otro. «(+1 día)» solo aparece si el viaje es para dentro de más de 6 horas: el búho de las 00:01 pedido a las 23:55 va sin marca. Ninguna hora sale como «24:21». Todas las horas son de Gipuzkoa aunque el móvil esté en otra zona.
- **Pruebas:** en Node, con el reloj a las 23:55, 00:02, 00:03 y 03:00 en cuatro noches y con el móvil en Madrid y en Nueva York (falla antes: 50552863873). Revisor APROBADO (#483), probador en el conjunto de la noche (#480).

## [0.99.2] · 19/12/2026 · Los horarios de línea van por el día del reloj

- **Qué cambia:** cada salida va en el día del reloj en que pasa, y «Hoy» es el día de Madrid. El domingo trae el tren de las 00:04 y toda la madrugada al principio (T1 desde Intxaurrondo, de 00:04 a 06:34), y el sábado ya no acaba con un «00:04». Así «Hoy» da lo mismo que «Ir» y que la ficha de parada a la misma hora. La lista de salidas de una parada en «Ir» escribe «00:21» y no «24:21».
- **Pruebas:** a las 23:55, 00:03 y 03:00 de sábado a domingo, de domingo a lunes y de víspera de festivo a festivo, la próxima salida del horario es la misma que la de «Ir» (falla antes: 50552923807 y 50554364044). Revisor APROBADO (#482), probador en el conjunto de la noche (#480).

## [0.99.1] · 19/12/2026 · A medianoche, la ficha de parada enseña los búhos y el último bus

- **Qué cambia:** de noche, la ficha de parada del mapa decía «No hay buses en las próximas 2 horas» aunque pasaran búhos o el último bus (Txara II el sábado a las 23:51, con el 9 de las 00:01 y el B3 de las 00:21). Ahora los enseña. Había dos causas: la ficha no miraba el horario del día siguiente, donde Dbus pone los búhos, y Dbus escribe «00:00» en vez de «24:00» en el último viaje de la noche de las líneas 9, 13, 16, 19, 23, 25, 26 y 29, que se leía 24 h antes (tampoco salía en «Ir»).
- **Pruebas:** Txara II a las 23:51 y a las 00:30, y la matriz de #480 (23:55, 00:03 y 03:00 en cinco noches, festivos incluidos), comparando la ficha del mapa con «Ir» (falla antes: 50552021212). Revisor APROBADO (#481), probador en el conjunto de la noche (#480).

## [0.99.0] · 19/12/2026 · Tanda 1: subir y bajar en la parada más cercana, pestaña «Ir» y pantallas

Primera tanda sin revisor ni probador (órdenes de la dirección #472 y #473): la CI automática ha pasado en cada cambio y la prueba el director en su iPhone.

- **Parada más cercana del mismo bus (#474):** el planificador mandaba andar hasta una parada más lejana para coger el mismo autobús que pasaba al lado (el 33 en Otxoki en vez de Txara II). Ahora sube en la parada más cercana del mismo viaje y baja del último en la más cercana al destino, salvo que otra llegue al menos 5 min antes. Afectaba a una de cada tres búsquedas por Donostia.
- **La pestaña «Cerca» pasa a llamarse «Ir»** (Joan, Go): lo principal ya es llevarte a un sitio. Dentro no cambia nada.
- **Sin permiso de ubicación (#468):** la píldora dice «Sin permiso de ubicación» en vez de prometer «Activar», y el asa recoge la hoja de Ir al primer toque.
- **Viaje largo a 360 px (#439):** se ve entera al menos la primera opción.
- **Información (#444):** la precisión va arriba, en su bloque, con «8 de cada 10» en grande.
- **Privacidad (Q17):** el viaje manda tu ubicación redondeada a unos 10 m, como dice Información (mandaba ~1 m).
- **Repetición y teclado (#471):** el marcador no tapa el bus seguido en tableta vertical, y la ayuda del teclado ocupa una línea en el móvil y se va sola.
- **Pruebas:** cada cambio con su prueba, que falla antes (50512439991 y 50514121131). Sin cambios de Compose, Dockerfile, dependencias ni esquema.

## [0.98.28] · 19/12/2026 · En la repetición, el marcador ya no tapa el bus que sigues

- **Qué cambia:** en la repetición, en el móvil, el marcador de aciertos plegado tapaba el bus seguido, su destino, la chincheta y tu punto al pulsar ⌖. Ahora el mapa cuenta con él y deja esas cosas por debajo. El marcador desplegado no cuenta, porque no dejaría mapa. En el ordenador y en directo no cambia nada.
- **Pruebas:** prueba en Node del margen superior con el marcador (falla antes: 50504480152) y humo nuevo en la repetición a 360 y 390 px, que con main falla en 3 casos. Revisor APROBADO y probador APTO (#469).

## [0.98.27] · 19/12/2026 · En Cerca sin permiso de ubicación, un solo aviso que responde al toque

- **Qué cambia:** en Cerca, sin permiso de ubicación, ya no salen dos avisos con lo mismo: queda solo el de la hoja, que no tapa el mapa y dice cómo dar el permiso en tu navegador («Para darlo: … › Ubicación › Permitir»). Al tocar «Activar ubicación» o ⌖, ese aviso se resalta un momento y la hoja lo trae a la vista, así se nota que el botón responde. En Mapa, con un lugar elegido o con la hoja recogida, la nota flotante sale como siempre. Es el último punto de la orden de la dirección #446.
- **Pruebas:** pruebas en Node de cuándo sale cada aviso y de los pasos en es, eu y en (falla antes: 50492701864). Humo nuevo del aviso único y del resalte, con y sin «reducir movimiento», que falla con main. Revisor APROBADO y probador APTO en la tercera vuelta (#467).

## [0.98.26] · 19/12/2026 · La franja de la repetición separa lo grabado de lo de ahora

- **Qué cambia:** en la repetición de una hora punta grabada (#317), la franja empieza por lo que separa: «Buses del mapa: grabación del sáb. 19/12, 08:12 (×10)» y «Horas y viajes: de ahora». En el móvil va cada mitad en su línea, así que el «(×10)» nunca queda junto a las horas de ahora, y el lector de pantalla hace una pausa entre las dos. Sin el tramo 07:30–10:30, que no cabía.
- **Pruebas:** pruebas en Node del texto en es, eu y en, del HTML partido y de la medida de líneas (falla antes: 50488731175, 50491872696, 50496007139 y 50499017598). El humo mide cada mitad a 320, 360, 390, 900 y 1280 px y lo que oye el lector. Revisor APROBADO en la cuarta vuelta, probador APTO (#465).

## [0.98.25] · 19/12/2026 · Con el teclado, el mapa explica cómo moverse

- **Qué cambia:** quien usa la app con el teclado ve, al llegar al mapa con Tab, «Flechas para moverte por el mapa; + y − para acercar o alejar» (en es, eu y en). El lector de pantalla lo lee como descripción del mapa. Se coloca en un hueco del mapa visible, sin tapar la píldora de Seguir, el panel, el marcador ni el vehículo que sigues. Con el dedo o el ratón no sale.
- **Pruebas:** prueba en Node de la descripción, las traducciones y la regla CSS (falla antes: 50490373661). Una comprobación de humo nueva a 360, 900 y 1280 px, siguiendo un bus y en la repetición, falla con las vueltas 1 y 2. Revisor APROBADO en la tercera vuelta, probador APTO (#466).

## [0.98.24] · 19/12/2026 · Con la ubicación aproximada, ya no damos tiempos inventados

- **Qué cambia:** si el móvil solo sabe tu zona aproximada, el viaje deja de dar horas de salida, duración y minutos a pie, que salían de un paseo inventado. Cada opción dice «llegas 18:32» y la línea y hora del bus desde la parada. Encima, un aviso de una línea, «Salida aproximada», con «Afinar» para poner dónde estás. En los resultados plegados el origen se lee «≈ Tu zona» y el destino gana sitio; Cerca y Origen dicen «Ubicación aproximada». Las tres opciones siguen cabiendo en un móvil pequeño. Con la posición precisa no cambia nada. Cierra Q43 (orden de la dirección #446).
- **Pruebas:** pruebas en Node de la fila sin tiempos y de que una opción no sale tachada por una salida de casa inventada (falla antes: 50462467439, 50466688976 y 50486383558). Humo nuevo de que todo cabe a 360×640 y 393×659 en es, eu y en. Revisor APROBADO y probador APTO en la tercera vuelta (#447).

## [0.98.23] · 19/12/2026 · La repetición dice qué es grabación y qué es de ahora

- **Qué cambia:** en la repetición de una hora punta grabada (#317), la franja aclara «Los buses del mapa son una grabación; las horas y los viajes, de ahora». Dice «grabación» lo que viene de la grabación (la ficha de parada que se abre desde el mapa, la píldora de Seguir, ya sin hora, y el marcador, ahora traducido y con los números en el formato de cada idioma). Las horas de Cerca y los viajes siguen diciendo «en directo», porque lo son.
- **Pruebas:** pruebas en Node del marcador, de la píldora y de que Cerca en la repetición no dice «grabación» (falla antes: 50459871979, 50471826295, 50475973672 y 50479170559). Revisor APROBADO en la cuarta vuelta, probador APTO (#445).

## [0.98.22] · 19/12/2026 · Con el teclado, el foco ya no cae en marcas escondidas del mapa

- **Qué cambia:** al recorrer el mapa con el tabulador, el foco ya no cae en marcas escondidas bajo la cabecera, la barra, la hoja u otra marca, ni fuera de la vista; antes había de 4 a 37 según el caso (#306, punto 2). Cada Tab tarda unos 6 ms con 600 marcas, sin retraso que se note.
- **Pruebas:** `test_frontal_foco_marcas.py` (falla antes: 50458161719, 50478413782 y 50480590288), con un caso exacto en el límite (borde a 0,3 px del centro) y una prueba que impide medir con toques en bucle; humo que mide la mediana del Tab con 600 marcas. Revisor APROBADO en la cuarta vuelta, probador APTO (#440).

## [0.98.21] · 19/12/2026 · El destino ya no se corta en los resultados

- **Qué cambia:** con la caja plegada, el destino enseña un nombre corto que conserva lo que lo distingue («Amara Geltokia…», «Anoeta · Donostia», «Tolosa Geltokia») en vez de «Donostia-San Se…» (orden de la dirección #446, repaso de #415). El lector de pantalla sigue oyendo el nombre entero.
- **Pruebas:** `test_frontal_destino_corto.py` con nombres repetidos (falla antes: 50464080398 y 50467582928) y humo de resultados. Revisor APROBADO en la segunda vuelta, probador APTO.

## [0.98.20] · 19/12/2026 · La pantalla ya no se queda subida

- **Qué cambia:** a veces, sobre todo con el texto grande y tras abrir «Acerca de los datos» en Cerca, toda la pantalla se quedaba subida: la cabecera fuera y un hueco gris bajo la barra de pestañas (#461). Ahora el contenedor de la app no se puede desplazar. En Safari anterior a la 16 sigue como antes.
- **Pruebas:** humo `comprobar_app_quieta`, que fuerza el desplazamiento en cada pestaña (falla antes: 50477259528; con main se mueve 400 px). Revisor APROBADO, probador APTO (#463).

## [0.98.19] · 19/12/2026 · Seguir ya no mueve la lista al cerrar con texto grande

- **Qué cambia:** con el texto grande, al cerrar Seguir, la lista de Cerca se queda donde estaba; antes saltaba unos píxeles porque el foco volvía a una fila cortada por el borde (#458).
- **Pruebas:** `test_frontal_seguir_vuelta.py` (falla antes: 50472242291); el humo con texto grande pasa de fallar a OK. Revisor APROBADO, probador APTO (#460).

## [0.98.18] · 19/12/2026 · Escape o Atrás cierran la bienvenida como «ahora no»

- **Qué cambia:** Escape y el gesto o botón de atrás cierran la bienvenida siempre a la primera: se ve todo, no se guarda nada y se vuelve a preguntar la próxima vez; el foco va al selector de transportes. Antes hacían falta una o dos pulsaciones según si se había tocado algo, y la bienvenida quedaba a medio cerrar. Atrás ya no saca de la app con la bienvenida abierta.
- **Pruebas:** prueba en Node con Escape y Atrás en es y eu (falla antes: 50470447936) y humo `comprobar_bienvenida_ahora_no`. Revisor APROBADO, probador APTO.

## [0.98.17] · 19/12/2026 · Información explica el ≈ de los trenes

- **Qué cambia:** «Cómo leer los datos» explica el ≈ de los trenes (posición calculada con su horario y, si lo hay, su retraso real), ahora que el mapa no tiene leyenda. La frase de precisión pasa a su propio apartado, «Cuánto acertamos».
- **Pruebas:** `TestInformacionTrenesYPrecision444` (falla antes: 50468582538). Revisor APROBADO, probador APTO.

## [0.98.16] · 19/12/2026 · Favoritos que se entienden

- **Qué cambia:** en Favoritos, cada línea tiene dos opciones con texto y casilla, «En el mapa» y «Recorrido completo», en lugar del ⤢ sin explicar; miden 44 px. Dice «Pulsa la ★» y «en este dispositivo» (orden de la dirección #446, repaso de #415; #331).
- **Pruebas:** `test_frontal_favoritos_claros.py` (falla antes: 50465090588). Revisor APROBADO, probador APTO.

## [0.98.15] · 19/12/2026 · La bienvenida dice qué falta y no deja tocar lo de detrás

- **Qué cambia:** sin nada elegido, el botón de la bienvenida ya no sale gris y mudo: dice «Elige uno o más» y, al
  elegir, «Ver el mapa». Con la bienvenida abierta, la barra de pestañas y el mapa ya no responden (antes la barra
  cambiaba de pestaña pero la pantalla no). En el móvil pequeño, «Ver todo» se ve sin desplazar (orden de la
  dirección #446, repaso de #415).
- **Pruebas:** la bienvenida es un `<dialog>` modal; prueba en Node (falla antes: 50463865378 y 50465150200) y humo
  que también cruza los 900 px y gira la tableta con ella abierta. Revisor APROBADO en la segunda vuelta, probador
  APTO (#452).

## [0.98.14] · 19/12/2026 · Información, solo con lo útil

- **Qué cambia:** Información queda con lo que busca quien usa la app: para qué sirve, cómo leer los datos, cómo
  instalarla, privacidad, aviso legal, contacto y fuentes (orden de la dirección #444, punto 3). Salen el método de
  accesibilidad y el bloque de cifras; queda una frase («En 8 de cada 10 casos acertamos la llegada de los autobuses
  de Dbus con 2 minutos de diferencia como mucho») y una línea de contacto de accesibilidad. Privacidad dice «tu
  dispositivo». El detalle quitado se guarda en `docs/premios/informacion-quitado-444.md` (#450).
- **Pruebas:** `test_frontal_info.py` (falla antes: 50462173829 y 50463981812); la frase queda atada a
  `precision-publica.json` y el humo sigue obligado a pasar axe, 44 px, 1280 px y foco tapado. Revisor APROBADO en la
  segunda vuelta, probador APTO (#449).

## [0.98.13] · 19/12/2026 · Fuera la pastilla «Posición estimada» del mapa

- **Qué cambia:** desaparece la pastilla de abajo a la izquierda («Posición GPS / Posición estimada»). Era la leyenda
  de los trenes, pero se leía como un aviso sobre tu propia ubicación (orden de la dirección #444, punto 2). El tren
  estimado sigue con su «≈» y su placa discontinua, y al tocarlo su ficha explica de dónde sale la posición.
- **Pruebas:** una prueba en Node exige que nada flotante diga «Posición …» y que la ficha lo explique en es, eu y en
  (falla antes: 50462105796); el humo lo comprueba a 360 y 1280 px. Revisor APROBADO, probador APTO (#448).

## [0.98.12] · 19/12/2026 · El viaje sigue a la vista al abrir una opción
- En el móvil, al abrir una de las opciones de un viaje, la hoja crece y la salida y el destino siguen a la vista encima de ella, sin quedar debajo. El mapa ya no da tirones al moverse la hoja (#431).

## [0.98.11] · 19/12/2026 · Cómo volver a permitir la ubicación, en tu navegador
- Si negaste la ubicación, la nota explica los pasos del navegador que usas. En Safari de iPhone: «aA › Ajustes del sitio web › Ubicación › Permitir» (si no ves aA, abre antes el menú ⋯). También hay pasos para Safari de Mac, Chrome de Android y los demás. Ya no habla de un «candado» que Safari no tiene (#425).

## [0.98.10] · 19/12/2026 · El teclado no se pierde detrás de una pantalla abierta
- Con Líneas, Favoritos o Información abiertas, lo que queda detrás deja de recibir el foco del teclado y del lector de pantalla. En el móvil, el mapa y la hoja; en el ordenador, la hoja de Cerca tapada por el panel. Al volver a Mapa o Cerca, todo vuelve a estar disponible (#306, primer paso).

## [0.98.9] · 19/12/2026 · El aviso de ubicación ya no tapa la lista
- Con el permiso de ubicación denegado, el aviso «Ubicación desactivada» se cierra al tocar fuera de él o al pasar a otro sitio, y ese mismo toque llega a lo que tocaste. Antes se quedaba encima en todas las pestañas y tapaba la primera sugerencia de «¿A dónde vas?» y la primera línea de Líneas (#429).

## [0.98.8] · 19/12/2026 · La fila elegida de la ficha se ve entera
- Al elegir en la ficha de parada una fila que estaba por encima, queda entera justo bajo el nombre y la ★, y no escondida debajo (#405).

## [0.98.7] · 19/12/2026 · La ficha de parada no tapa filas al ir con el teclado
- En el ordenador, al recorrer con el teclado una ficha de parada larga, la fila con el foco ya no queda tapada bajo el nombre fijo. En una parada con pocas líneas, el nombre sigue arriba, y la ✕ de cerrar se ve y se toca entera (#405).

## [0.98.6] · 19/12/2026 · Textos en ficheros por idioma
- Cambio interno sin nada visible: los textos en euskera y en inglés pasan a sus propios ficheros. Así se pueden seguir añadiendo frases, porque el catálogo único había llegado a su tope de tamaño (#424).

## [0.98.5] · 19/12/2026 · Con la ubicación aproximada, sin cifras inventadas
- Cuando la app solo sabe tu zona (±5 km), Cerca enseña las paradas sin metros ni minutos a pie, y en el viaje el primer tramo dice «A pie → parada» sin cifras. Ir andando dice solo «A pie», sin hora de llegada. Con la posición precisa o un lugar elegido, todo sigue igual (#368).

## [0.98.4] · 19/12/2026 · La declaración de accesibilidad dice la verdad sobre el foco
- La declaración de accesibilidad dice qué se comprueba con el teclado: que el foco no queda tapado dentro de cada pantalla. También sigue diciendo como «(pendiente)» que el foco puede acabar detrás de una pantalla abierta o en marcas del mapa tapadas (#306).
- Las pruebas automáticas recorren cada pantalla con el teclado y fallan si el foco queda tapado.

## [0.98.3] · 19/12/2026 · El viaje se ve entero aunque falte la ubicación
- Al buscar un viaje sin la ubicación activada, el mapa encuadra la salida y el destino a lo ancho, en vez de dejarlos debajo de la hoja o de abrir un mapa vacío muy de cerca. Pasaba sobre todo en euskera en móviles estrechos, con el botón «Aktibatu kokapena» más ancho (#391).

## [0.98.2] · 19/12/2026 · La salida y el destino se distinguen
- Al elegir en el mapa, la salida dice «Desde dónde» y «Salgo de aquí», con chincheta verde y un círculo. El destino dice «A dónde» y «Voy aquí», con chincheta roja y un cuadrado. Los mismos símbolos marcan los extremos del viaje (#410, punto 3).
- Con un viaje abierto, los buses del fondo se quedan en puntos sin número. Atenuados no se leían, y así el viaje destaca. Sin viaje vuelven los números y la leyenda.

## [0.98.1] · 19/12/2026 · «Cómo instalarla» en Información
- Información explica cómo añadir la app a la pantalla de inicio en iPhone (Safari) y en Android (Chrome), en castellano, euskera e inglés. En iPhone avisa de que, si no ves «Compartir», abras antes el menú «⋯», como pasa desde iOS 26 (parte de #331).
- Repaso de Información a 1280 px.

## [0.98.0] · 19/12/2026 · Elegir en el mapa también el destino
- En «¿A dónde vas?», la última fila de las sugerencias es «Elegir en el mapa», tanto en «Desde dónde» como en «A dónde». Se fija el destino en el mapa en dos toques (#410).
- Si la búsqueda no encuentra nada, ya no se queda en blanco: dice «No lo encontramos» y ofrece elegir en el mapa.

## [0.97.0] · 19/12/2026 · La repetición dice claro que es una grabación
- En el modo de repetición, una banda bajo la cabecera dice «Grabación, no es en directo», con el día y la franja grabados y la velocidad, en castellano, euskera e inglés. Sale en todas las pestañas y no la tapa nada (#317).
- Los avisos de «Sin conexión» van en la misma banda.

## [0.96.1] · 19/12/2026 · La ubicación, activada una vez, activada siempre
- Si activaste la ubicación, la app lo recuerda y al abrirse la vuelve a usar sola, en el Mapa y en Cerca, sin enseñar otra vez «Activar ubicación». Pasaba en el iPhone, donde Safari responde «preguntar» en cada visita (#422).
- Si el iPhone la deniega, la app no insiste: sale el botón y, al tocarlo, los pasos para permitirla. A quien nunca la activó no se le pide nada al abrir.

## [0.96.0] · 18/12/2026 · En el mapa, qué tren va con GPS y cuál es estimado
- Los trenes cuya posición es una estimación llevan «≈» delante de la línea, borde discontinuo y van más tenues. Los que traen GPS se ven como siempre (#331).
- Una leyenda abajo a la izquierda lo explica cuando hay trenes a la vista, y solo dice «Posición GPS» si alguno la trae de verdad.

## [0.95.0] · 18/12/2026 · Volver a Cerca no pierde el viaje
- Si con un viaje calculado vas al Mapa, a Líneas o a Información, por ejemplo para cambiar el idioma, al volver a Cerca sigue igual: origen, destino, hora, opciones y la opción abierta, sin pedirlo otra vez (#413).
- Para quitar el viaje se toca ✕.

## [0.94.4] · 18/12/2026 · La ficha de una parada con muchas líneas cabe en el ordenador
- En el ordenador, la ventana de una parada con muchas líneas ya no se sale por arriba: tiene un tope de alto, enseña el nombre y se desplaza por dentro (#405).

## [0.94.3] · 18/12/2026 · La parada elegida, marcada; fuera «Acerca el mapa»
- La parada elegida se marca con un halo y queda por encima de su ficha, también al abrirla por su enlace o desde el QR de la marquesina (#391).
- Desaparece el aviso «Acerca el mapa para ver las paradas»: no aportaba y tapaba el mapa.

## [0.94.2] · 18/12/2026 · Cambiar de idioma con un viaje a la vista
- Si cambias de idioma con un viaje calculado en «¿A dónde vas?», el origen («Ubicación actual»), la hora, las opciones y la opción abierta pasan a la lengua nueva al momento. No se pierde el destino (#400).
- Arreglado: tras cambiar de idioma, ↻ ya vuelve a calcular el viaje desde tu ubicación.

## [0.94.1] · 18/12/2026 · La ficha de parada cabe con el panel de Líneas abierto
- En pantallas de unos 900 px, si se abre el panel de Líneas con la ficha de una parada a la vista, la ficha vuelve a caber entera y ya no se corta por la derecha (Q42, #391).

## [0.94.0] · 18/12/2026 · Cómo de bien acertamos, a la vista
- En Información hay una sección nueva, «Cómo de bien acertamos», con la medición del evaluador:
  - el error típico de nuestras previsiones de llegada;
  - cuántas aciertan con un margen de un minuto y de dos;
  - cómo cambia según la antelación (#316).
- Un desplegable explica qué significa cada cifra. La tabla cabe en el móvil también con Texto grande.

## [0.93.0] · 18/12/2026 · En Cerca, dónde está tu bus
- Al elegir una línea en Cerca, la píldora dice cuánto falta y a cuántas paradas está («3 min · a 2 paradas»), y el mapa encuadra el bus, el recorrido y tu parada (#391).
- Si los minutos llegan en directo pero no hay posición del bus, lo dice: «Sin posición en directo».
- En las estaciones de tren se habla de «tren» y «estación».

## [0.92.2] · 18/12/2026 · Mapa y Cerca más limpios
- El mapa y Cerca solo enseñan lo que hace falta: errores, resultados vacíos y acciones imprescindibles (#391).
- Los títulos y avisos de carga que no ayudaban siguen ahí solo para quien usa lector de pantalla.
- Mientras se busca tu ubicación, el botón ⌖ late en lugar de enseñar un aviso de texto.

## [0.92.1] · 18/12/2026 · Cambiar de idioma ya no recarga la app
- Al cambiar entre castellano, euskera e inglés, la app cambia los textos al momento, sin recargar. No vuelve a pedir la ubicación, y se conservan el mapa donde estaba, la pestaña, la ficha abierta y el destino escrito (#400).
- También cambian de idioma los créditos del mapa y el aviso «Sin resultados» de la búsqueda.

## [0.92.0] · 18/12/2026 · Desde la parada, dónde está tu bus
- Al tocar una línea en la ficha de una parada, el mapa enseña su bus más cercano y una línea de estado dice a cuántas paradas está y si es en directo («A 14 paradas · en directo»). Si no hay posición, dice «Sin posición en directo» (#391).
- Los trenes y las estaciones se llaman así, «tren» y «estación», no bus y parada.
- Puedes bajar por la lista de líneas tranquilamente: ya no vuelve sola a la línea elegida cuando llega un dato nuevo.

## [0.91.0] · 18/12/2026 · En Cerca, los resultados primero
- «¿A dónde vas?» ocupa una sola línea y deja ver las opciones de viaje sin tener que bajar (#387).
- La hora de salida se elige en un desplegable, «Salir a las…», en vez de ocupar la pantalla.
- Desde la edición del viaje, «Atrás» te devuelve a los resultados.
- Si hay un aviso largo, va en su propia línea y no tapa las opciones. Al tocar «Listo» con la hoja bajada, la primera opción siempre asoma.

## [0.90.1] · 18/12/2026 · Las paradas de una línea se ven tocables
- En «Todas las paradas y recorrido», cada parada lleva un «›» al final y responde en toda la fila (nombre, minutos o
  flecha): se ve que se puede tocar para abrirla en el mapa (#391).

## [0.90.0] · 18/12/2026 · De la lista de paradas de una línea, directo al mapa
- En «Líneas», dentro de una línea, «Todas las paradas y recorrido»: tocar cualquier parada abre el mapa con esa parada
  en el centro y su ficha abierta, sobre el recorrido de la línea. Atrás te devuelve a la lista tal como estaba (#391).
- «Cerca de ti» pasa debajo de Horarios: si la ubicación llega tarde, ya no mueve los botones mientras los tocas.

## [0.89.0] · 18/12/2026 · Los buses de Dbus se mueven más natural en el mapa
- En los tramos con muchos semáforos seguidos, como la bajada de Herrera, el bus ya no da tirones parando en cada uno:
  espera en la parada, sigue de un tirón y hace una sola espera antes del cruce grande. Tampoco salta de sitio cuando
  empieza otro viaje. A cambio, la posición dibujada puede ir unos metros más lejos de la real (unos 5 m de mediana).
- Se enciende en el mapa en vivo y no en la simulación. Si algo va mal, se apaga sin tocar el código (#358).

## [0.88.0] · 18/12/2026 · Cerca más sencilla: una sola caja «Desde dónde / A dónde»
- Cerca empieza con una sola caja de dos líneas, «Desde dónde» y «A dónde», sin botones entre los campos. Debajo están
  tus viajes recientes y, al bajar, las paradas cercanas. «Acerca de los datos» queda en una línea al final.
- Desaparecen «Usar mi ubicación», «Toca el mapa» y «Cerca de …». Para volver a tu posición está el botón de ubicación
  del mapa. Atrás cierra el panel sin salir de Cerca.
- «Seleccionar en el mapa» sale arriba, sobre el mapa, solo cuando la app no sabe dónde estás. Si lo sabe, aparece como
  una fila al escribir el origen, debajo de las sugerencias.
- Con el teclado abierto, la primera sugerencia se ve entera, también en pantallas pequeñas con «Texto grande» (#386).

## [0.87.2] · 18/12/2026 · La ficha de una línea, sin avisos que estorban
- Al abrir una línea en «Líneas» ya no salen «Activa la ubicación para ver tus paradas más cercanas…» ni «Buscando tus
  paradas…». Sin ubicación, la ficha va directa a lo útil: «Ver en el mapa», «Todas las paradas y recorrido» y
  «Horarios». Mientras carga se ve el hueco de la ficha en vez de un texto.
- Con ubicación, «Cerca de ti» sigue saliendo. Si la ubicación llega cuando ya estás mirando la ficha, ahora aparece;
  antes se quedaba oculta (#391).

## [0.87.1] · 18/12/2026 · En el iPhone, el teclado ya no tapa lo que escribes
- En «¿A dónde vas?», al escribir el origen o el destino en el iPhone, el teclado tapaba el campo y las sugerencias y se
  escribía a ciegas. Ahora el panel sube hasta el borde del teclado: ves lo que escribes y puedes tocar las sugerencias,
  también con «Texto grande». Al cerrar el teclado, todo vuelve a su sitio. En el ordenador no cambia nada (#386).

## [0.87.0] · 18/12/2026 · Elegir en el mapa como en Uber: la chincheta sale ya en el centro
- Al elegir tu sitio en el mapa, la chincheta aparece al instante, fija en el centro. Mueves el mapa por debajo, el
  nombre del sitio cambia mientras lo mueves y confirmas con el botón. Antes había que tocar el mapa para que cayera.
- Mientras eliges, la app no mueve el mapa por su cuenta. Atrás cancela y fuera de Gipuzkoa no deja confirmar (#386).

## [0.86.1] · 18/12/2026 · Accesibilidad: qué buscamos, qué comprobamos y qué falta
- En Información hay una sección nueva, «Accesibilidad», en castellano, euskera e inglés. Dice que buscamos el nivel
  WCAG 2.1 AA, que no es una certificación, qué se comprueba en cada cambio y qué limitaciones conocemos. Entre ellas:
  no se ha probado con lectores de pantalla reales y el alto contraste del sistema está pendiente (#315).

## [0.86.0] · 18/12/2026 · «Para qué sirve»: qué aporta la app, con dos metas de la ONU
- En Información hay una sección nueva, «Para qué sirve», en castellano, euskera e inglés. Cuenta qué transporte reúne,
  que es gratis y sin cuenta, que funciona sin ubicación, que está en tres lenguas y qué hace por la accesibilidad. También
  cómo contribuye a dos metas de los Objetivos de Desarrollo Sostenible (11.2 y 16.10), con enlace a la ONU (#331).
- «Sobre el proyecto» nombra Open Data Euskadi (Moveuskadi), de donde salen los datos de los autobuses.
- La lista «Datos y fuentes» se lee seguida: las líneas ya no quedan separadas ni con huecos, y los enlaces siguen siendo
  fáciles de tocar.

## [0.85.1] · 18/12/2026 · «Usar mi ubicación» con la ubicación denegada te dice cómo activarla
- En «¿A dónde vas?», si tenías la ubicación denegada, «Usar mi ubicación» solo mostraba un aviso breve. Ahora abre la
  misma nota que el botón ⌖, con los pasos para activarla en los ajustes, y al cerrarla vuelves al botón (#368).
- En los navegadores que no dicen si el permiso está denegado, después de un «no» el siguiente toque da los pasos sin
  volver a preguntar. Al volver a la app, ese «no» se olvida, por si lo has cambiado en los ajustes.

## [0.85.0] · 18/12/2026 · «Datos y fuentes»: de dónde salen los datos de la app, con su licencia
- En Información hay una sección nueva, «Datos y fuentes», en castellano, euskera e inglés. Dice qué aporta cada fuente
  (Moveuskadi en Open Data Euskadi, Renfe, dBizi, los avisos de dbus.eus, OpenStreetMap y OpenFreeMap), con su licencia y
  su enlace. Cuando una licencia no está confirmada, lo dice.
- El pie del mapa dice «Datos: Open Data Euskadi · Moveuskadi» y lleva a esa sección (#312).
- En el ordenador, el enlace «Información» del pie no hacía nada; ahora abre Información.

## [0.84.2] · 18/12/2026 · El aviso de acercar el mapa ya no tapa «Activar ubicación»
- En el móvil, el aviso «Acerca el mapa para ver las paradas» salía en la misma fila que el botón de ubicación y, sin
  ubicación, tapaba la píldora «Activar ubicación». Ahora baja justo debajo de esa fila, sin tocar tampoco la «i» de
  créditos. En el ordenador no cambia (#368).

## [0.84.1] · 18/12/2026 · Seguir un bus y la chincheta ya no te sacan de la app con Atrás
- Si dejabas de seguir un bus y abrías enseguida la chincheta, la chincheta podía cerrarse sola y el siguiente Atrás
  te sacaba de la app. Ahora seguir un bus y la chincheta usan la misma regla con el botón Atrás: nunca vuelven atrás
  en el historial por su cuenta, y Atrás cierra solo lo que está abierto encima (#366).
- En el ordenador, con ratón, la chincheta dice «Haz clic en el mapa donde estás» en vez de «Toca…» (#368).

## [0.84.0] · 17/12/2026 · Cerca en dos estados: tus paradas al abrir y «de dónde a dónde» con chincheta
- Al abrir Cerca, el panel ocupa unos dos quintos de la pantalla y enseña tus paradas más próximas con su primera
  salida, con menos textos. Arriba, una fila «Cerca de …» dice desde dónde se calcula; al tocarla se abre
  «de dónde a dónde», con Origen y Destino.
- Origen y Destino tienen sugerencias, recientes guardados solo en el móvil (con «Borrar recientes») y, sin
  conexión, lo guardado. Se ve una sola lista, la del campo en el que escribes.
- La chincheta: «Toca el mapa» deja elegir un sitio del mapa como origen o destino. Hasta el primer toque dice
  «Toca el mapa donde estás»; el centro del mapa nunca cuenta como tu posición sin que lo elijas. El botón Atrás del
  móvil cancela la chincheta sin salir de la app.
- Lo que dice el campo Origen es de donde sale el viaje: si lo cambias sin elegir, no se calcula nada y la app te
  pide que elijas, en vez de usar en silencio el origen anterior.
- Al arrancar no se pide permiso de ubicación salvo que ya lo hubieras dado; con el permiso denegado o una posición
  imprecisa, la app lo dice y ofrece alternativas (#297, #299, #300).

## [0.83.0] · 17/12/2026 · El bus avanza seguido y para solo en paradas y semáforos
- En el mapa, cada bus avanza a ritmo de ciudad (entre 30 y 50 km/h) y solo se detiene en las paradas y en los
  semáforos; el tiempo que le sobra lo pasa esperando allí, no parado a media calle. Antes, el bus dibujado se
  quedaba quieto fuera de una parada un 5 % del tiempo y solo iba a ritmo de ciudad un 15 %; con el cambio, en la
  medida con datos de investigación, quieto fuera un 0,01 % y a ritmo de ciudad un 86 %.
- El servidor manda a la app dónde estará cada bus los próximos 30 segundos y la app lo sigue por tiempo, sin
  adelantarse a lo que sabe ni ir hacia atrás. La posición sigue siendo honesta: el error medio frente al GPS sube
  unos 5 m (de 103 a 108 m), un coste que el director aceptó (#334, opción 1).
- Se enciende por decisión del director antes del veredicto con los días reservados (#350); si el veredicto no
  cumple los límites registrados, se apaga. Se puede apagar en un minuto y el bus vuelve a verse como antes.
- Por dentro: el servidor del mapa tiene 1,5 GB de memoria en lugar de 1 GB (#354) y los semáforos salen de
  OpenStreetMap (© colaboradores de OpenStreetMap, ODbL).

## [0.82.2] · 16/12/2026 · Varias personas desde la misma red ya no topan con el límite al abrir la app
- Cinco personas que abren la app a la vez desde la misma conexión (una oficina, una sala de reuniones) ya no
  reciben «servidor ocupado» en el primer momento. El margen de arranque por conexión pasa de 300 a 600 peticiones;
  el ritmo sostenido y los límites del planificador no cambian. No cambia nada de lo que ves.

## [0.82.1] · 16/12/2026 · Los datos de Moveuskadi siguen llegando aunque cambie su dirección interna
- Si la dirección directa del almacén de Open Data Euskadi deja de responder (no encontrado o prohibido) o hay un
  fallo de red, la app vuelve a pedir el mismo fichero por la dirección pública de Moveuskadi, una sola vez. Así no
  se queda sin horarios ni tiempo real si un día cambian esa dirección. No cambia nada de lo que ves.

## [0.82.0] · 14/12/2026 · La app dice qué pasa cuando no carga, y la bienvenida sale enseguida
- La bienvenida aparece en menos de un segundo; antes tardaba 7–8 s y salía encima del mapa ya en uso.
- Mientras cargan Cerca y Líneas se ven filas grises en lugar de «Cargando…». Si algo falla, un aviso dice si es
  «Sin conexión», «El servidor no responde» o «Servidor ocupado», con un botón «Reintentar».
- Si se pierde la conexión, Cerca no se vacía: deja lo último que sabía con su hora de reloj («10:04») y «Datos de
  hace N min», sin decir «en directo», y quita lo que ya ha pasado.

## [0.81.3] · 14/12/2026 · Licencia y avisos con el nombre Garaiz
- La licencia y los guiones de la Raspberry dicen «Garaiz», y los avisos de vigilancia se identifican con el nombre
  nuevo. No cambia nada de lo que ves en la app.

## [0.81.2] · 14/12/2026 · Garaiz también al pedir datos a los operadores
- La app se presenta como «Garaiz» (con su dirección) cuando pide datos a Moveuskadi, Dbus, dBizi y el resto de
  fuentes, y la documentación de su API lleva el nombre nuevo. No cambia nada de lo que ves.

## [0.81.1] · 14/12/2026 · Garaiz en su dirección: gipuzkoa.garaiz.eus
- La dirección oficial de la app es ahora **gipuzkoa.garaiz.eus**: el enlace que compartes desde «Tus líneas», la
  vista previa al compartir y la dirección principal apuntan a ella. La dirección de siempre sigue funcionando igual,
  con tus favoritos, sin redirigirte.
- El icono de la pestaña se entiende mejor en pequeño, y en Información el lema ya no va pegado a los idiomas.

## [0.81.0] · 14/12/2026 · La app pasa a llamarse Garaiz
- La app se llama ahora **Garaiz**: nombre, logo e icono nuevos en la cabecera, la pestaña del navegador, el icono al
  instalarla en el móvil, la vista previa al compartir el enlace e Información, con el lema «Bus, tren y bici de
  Gipuzkoa, en tiempo real». El nombre anterior coincidía con una iniciativa de la Diputación.
- Nada cambia en lo que ya tienes: tus favoritos, paradas y ajustes siguen ahí. La app se abre también en
  gipuzkoa.garaiz.eus, su dirección nueva, y la de siempre sigue funcionando igual.

## [0.80.4] · 14/12/2026 · Números de línea que se leen bien, y la app más clara para lectores de pantalla
- Los números de línea se leen mejor: cuando el color de una línea no deja leer el número en blanco, se oscurece un
  poco el fondo; si eso no basta, el número va en tinta oscura (las líneas naranjas como la 21, Bici y Urbanos). La
  misma línea sale ya igual en el mapa, Cerca, la ficha de parada, Favoritos, Líneas y la barra de «seguir este bus».
- La lista de abajo se anuncia por lo que pone («Ver lista» u «Ocultar lista») en el móvil; en el ordenador, donde no
  se oculta, ya no promete hacerlo. Es parte de lo que piden las tiendas para aprobar la app (#139).

## [0.80.3] · 14/12/2026 · Medimos lo que más molesta: el bus que llega antes de lo dicho
- El análisis diario mide ahora cuántas veces el autobús llega más de un minuto antes de lo que decíamos cuando
  faltaban entre 2 y 10 minutos, y cuántas veces lo dibujamos más de 150 m por detrás de donde está, por línea, franja
  y parada. Son los dos fallos que más molestan, y a partir de ahora ninguna mejora de la previsión se aprueba si los
  empeora. No cambia nada de lo que ves todavía.

## [0.80.2] · 14/12/2026 · Por qué se quedan quietos los buses en el mapa
- El análisis diario mide ahora por qué un autobús se queda quieto en el mapa mientras el de verdad avanza: espera en
  cabecera, falta de GPS reciente, tope de paradas u otras causas, por línea y por hora. No cambia nada de lo que ves
  todavía: es la medida que dirá qué hay que arreglar primero.

## [0.80.1] · 14/12/2026 · El paseo se dibuja por la calle
- En «Ver en el mapa», los tramos a pie siguen las calles y los puentes por los que vas a pasar, en vez de una línea
  recta. Si por lo que sea no llega ese recorrido, se dibuja la línea recta de siempre.

## [0.80.0] · 14/12/2026 · A pie, por la calle
- «¿A dónde vas?» mide los tramos a pie por las calles de verdad (OpenStreetMap), no en línea recta. Se acaban los
  paseos imposibles: de Pasai San Pedro a Pasai Donibane ya no dice «9 min a pie» cruzando la bahía (son 6 km), sino
  que propone el OR01. Las paradas a las que no se llega andando dejan de ofrecerse, y un paseo de más de media hora
  ya no sale primero si un autobús llega casi a la vez.
- Los metros a pie que ves ahora son los de la calle, así que suben respecto a antes y cuadran con los minutos.
- La primera vez tras actualizar, el mapa de calles tarda un par de minutos en prepararse; mientras, los paseos se
  calculan como antes.

## [0.79.2] · 13/12/2026 · El buscador propone primero lo que tienes cerca
- Al escribir un destino en «¿A dónde vas?», las sugerencias se ordenan por cercanía a tu ubicación o, si no la
  compartes, al punto de salida que hayas elegido. Desde Gros, «Anoeta» propone primero el barrio, la parada y la
  estación de Donostia. Tu ubicación solo se envía redondeada a unos 100 m y únicamente a nuestro servidor.

## [0.79.1] · 13/12/2026 · Fuera las opciones que son peores en todo
- «¿A dónde vas?» ya no ofrece una opción que sale a la misma hora o antes, llega a la misma hora o después y tiene
  más transbordos que otra (de Egia a Lasarte salía «9 › 40 › T1» al lado del T1 directo, que llega igual). Su
  hueco lo ocupa otra salida. Solo se mantiene si te ahorra bastante a pie: 5 minutos por cada transbordo de más.

## [0.79.0] · 13/12/2026 · Las opciones avisan cuando su hora ya ha pasado
- Si dejas abierto «¿A dónde vas?» y se pasa la hora de salir de una opción, esa hora aparece tachada y la fila dice
  que ya no llegas a cogerla. Las filas no se mueven ni se tapan. El botón ↻ de la cabecera se pone verde y, al
  pulsarlo, busca de nuevo desde la hora actual. También funciona al cruzar la medianoche y al volver a la app
  después de tenerla en segundo plano.

## [0.78.5] · 13/12/2026 · De noche, sin esperas de horas
- De madrugada «¿A dónde vas?» podía proponer un búho y después horas esperando al primer tren (a las 00:05, de
  Boulevard a Intxaurrondo, más de cuatro horas). Ya no se proponen esperas de más de una hora entre dos vehículos, y
  si ir andando es razonable o llega antes, aparece como opción: en ese caso, «A pie, 42 min».

## [0.78.4] · 13/12/2026 · El buscador encuentra la catedral y los santuarios
- Buscar «Buen Pastor» o «Catedral» no daba nada, y tampoco la basílica de Loiola. Ahora el buscador de lugares
  encuentra la catedral, las basílicas (Loiola, Arantzazu, Loinaz…) y santuarios como Dorleta, sin que las iglesias de
  cada pueblo llenen la lista.

## [0.78.3] · 13/12/2026 · Los trenes ya no retroceden en Amara
- Al salir de Amara hacia Anoeta (y al llegar), algunos Euskotren daban un paso atrás de unos 50 m entre una
  actualización y la siguiente, y al seguir un tren su recorrido se metía en la playa de vías vieja. Ahora los
  trenes avanzan siempre hacia delante y el recorrido va por la vía. Los autobuses no cambian.

## [0.78.2] · 13/12/2026 · Un solo mapa de OpenStreetMap para todo
- El buscador de calles descargaba por su cuenta otra copia del mismo mapa de OpenStreetMap que las vías y los
  bidegorris. Ahora los tres usan una sola descarga semanal, comprobada, y el servidor gasta bastante menos memoria al
  prepararla. Dos lugares de un enclave de Zarautz dentro de Aia (Elkano y Untzain) salen ya en Zarautz.

## [0.78.1] · 13/12/2026 · Cada operador, a la vista en las paradas juntas
- Donde se juntan cuatro paradas o más, el mapa solo pintaba tres, y dos de Dbus podían tapar la única de Lurraldebus
  (en Renfe Loiola se veía Renfe, Dbus y Dbus). Ahora se pinta primero una parada de cada operador: en Loiola, Renfe,
  Dbus y Lurraldebus.

## [0.78.0] · 13/12/2026 · Cada opción dice a qué hora salir y cuánto andas
- En «¿A dónde vas?» cada opción enseñaba solo la hora del bus o del tren, y a veces había que salir de casa mucho
  antes. Ahora cada opción dice a qué hora salir y a qué hora llegas («11:03 – 11:22»), cuánto dura, en qué paradas
  subes y cuántos minutos andas en total. Las opciones van por hora de llegada, con una etiqueta cuando ayuda («Llega
  antes», «Sin transbordo»), y si ir andando es lo mejor aparece como una opción más («A pie»).

## [0.77.7] · 13/12/2026 · Los Euskotren, sobre la vía que ves
- Algunos Euskotren se veían lejos de la vía dibujada, por ejemplo por la carretera en Añorga–Errekalde, y su tramo
  hasta la siguiente estación salía despegado o no salía. Ahora el tren y su tramo van sobre la vía que ves en el
  mapa; si no hay vía cerca, el tren se queda donde está, sin inventar un recorrido. Al seguir un tren, el halo y su
  destino quedan justo sobre el icono.

## [0.77.6] · 13/12/2026 · Vías de tren al día cada semana
- El mapa de vías dependía de un servidor de OpenStreetMap que nos dejó de responder, y se había quedado sin
  actualizar. Ahora se saca cada semana del fichero público de OpenStreetMap del País Vasco: las vías llegan ya hasta
  Ermua, Zaldibar, Berriz y Hendaia (antes la E1 parecía ir por la autopista) y los bidegorris siguen al día. Si un
  día no se puede descargar, el mapa sigue con las vías de la semana anterior.

## [0.77.5] · 13/12/2026 · Rutas más sensatas en «¿A dónde vas?»
- «¿A dónde vas?» proponía cosas absurdas: un bus para una sola parada cuando andando se llegaba igual, o rodeos como
  ir en Topo hasta Altza para coger allí la 13 por Pasaia. Ahora puede bajarte del tren o del bus y llevarte andando
  hasta unos 900 m, descarta los rodeos y no repite opciones gemelas (salir antes para llegar a la misma hora). Si
  andar es lo más rápido, como de Boulevard al Kursaal, te lo dice.

## [0.77.4] · 13/12/2026 · Los trenes, sobre su vía
- Algunos trazados de tren daban saltos hacia atrás o dibujaban la línea fuera de la vía, y los Euskotren y el
  Topo podían verse lejos de su recorrido. Ahora los trazados siguen la vía, que llega también hasta Hendaia, Ermua y
  Traña: las estaciones a más de 150 m de su vía han pasado de 31 a 4. Si un día no se puede renovar el mapa de vías,
  se sigue usando el último bueno en vez de quedarse sin él.

## [0.77.3] · 13/12/2026 · «Cerca de ti» al día en la ficha de una línea
- En la ficha de una línea, «Cerca de ti» se quedaba con los minutos del momento en que la abriste: la burbuja del mapa
  decía «2 min» y la ficha seguía en «6 min». Ahora se actualiza a la vez que el mapa, sin parpadear ni mover lo que
  tengas abierto, y deja de pedir datos cuando no la estás viendo.

## [0.77.2] · 13/12/2026 · Todas las paradas al volver al mapa
- En el móvil, al volver al mapa desde Cerca (o al saltar a otra zona con más zoom: ⌖, Favoritos, un enlace a una
  parada) faltaban paradas hasta mover el mapa: en Urbieta salían 6 de 13. Ahora salen todas a la primera. A cambio
  se pierde la pequeña animación de abrirse las pilas de paradas al acercar.

## [0.77.1] · 13/12/2026 · El viaje, solo en el mapa
- Con un viaje buscado en «¿A dónde vas?» ya no se cruzan por el mapa la línea roja de Renfe, los tramos azules de
  Euskotren ni los bidegorris: sin abrir ninguna opción se ven la salida y el destino, y con una abierta solo su
  viaje. Paradas y vehículos siguen atenuados de fondo. Al borrar el destino, el mapa vuelve como estaba.

## [0.77.0] · 13/12/2026 · «¿A dónde vas?»: programa una salida desde Cerca
- Arriba en Cerca hay un campo «¿A dónde vas?». Sales desde tu ubicación (o desde el lugar que elijas) y eliges
  cuándo: «Ahora», «+30 min», «+1 h» o «Salir a las…», hasta 7 días vista. Si la hora ya ha pasado hoy, busca
  mañana y te lo dice.
- Cada opción en una fila («18:34 · [29] desde Okendo · llegas 18:52 · horario»); al tocarla se despliega el viaje
  y se dibuja en el mapa, que lo encuadra entero aunque sea largo (Donostia → Oñati) y vuelve a donde estabas al
  cerrarlo. Los búhos de madrugada salen como «00:21 (+1 día)».
- Solo dice «en directo» si todos los vehículos del viaje llevan tiempo real; si no, «horario».
- Si el servidor aún prepara ese día, «Preparando ese día…» y lo vuelve a intentar solo; sin viajes, «Ver el
  primero del día siguiente». Sustituye a la antigua pestaña Planifica.

## [0.76.2] · 12/12/2026 · El planificador no confunde lugares según el día
- Al planificar un viaje para otro día, un lugar elegido en el buscador (por ejemplo, la estación de Tolosa) podía no
  encontrarse o, peor, llevarte desde otro sitio sin avisar, porque su identificador cambiaba si ese día había otras
  paradas. Ahora cada lugar tiene un identificador fijo que vale de hoy a 7 días; si ese día no tiene paradas, se
  sale desde sus coordenadas.
- Tras actualizar, el planificador rehace sus datos en segundo plano: unos minutos puede responder «preparando».

## [0.76.1] · 12/12/2026 · ⌖ te pone en el centro, y el punto se ve
- Al tocar ⌖ (o cuando llega tu ubicación), el mapa va a ti y deja tu punto en el centro de lo que se ve, sin
  contar la hoja de abajo en el móvil ni el panel lateral en el ordenador, con zoom de calle. Antes quedaba casi
  debajo de la hoja.
- El punto es más grande, con borde blanco y halo, y al centrarte late dos veces para que lo encuentres. Con
  «reducir movimiento» activado, sin animación. Queda por encima de paradas y bicis y debajo de los buses.
- En el ordenador el mapa ya sabe su tamaño real al cambiar de pestaña: «Ver en el mapa» encuadra bien.

## [0.76.0] · 12/12/2026 · El mapa y la ficha cuentan lo mismo
- Las burbujas de «tus paradas» dicen el destino real del próximo viaje: en Lasarte, «T1 7 min → Irun» (o
  «→ Hendaia»), nunca «→ Lasarte».
- Ya no se ofrece una parada donde la línea acaba o empieza a alejarse de ti (Errekalde para ir a Lasarte), ni una
  variante corta que «no tiene más hoy» cuando la línea sí pasa (la 27 en Amerika Plaza).
- Con una parada abierta, el mapa no pone burbujas encima: lo que cuenta la ficha es lo que vale. Al cerrarla vuelven.
- Favoritos y Líneas ponen junto a cada tiempo el destino de ese viaje, igual que el mapa. En «Cerca de ti» de la
  ficha de una línea, los destinos largos ya no tapan el nombre de la parada y «153 m» no se parte.
- El topo se encuentra como «Topo» (o «Topoa») y su cabecera lo dice: «Euskotren · Topo».

## [0.75.3] · 12/12/2026 · El planificador, de madrugada y sin atascos
- Si buscas un viaje a partir de las 20:00, ahora salen también los búhos de esa madrugada (por ejemplo, el sábado a
  las 23:30, el B1 de las 00:05).
- Si preguntas por un día que el servidor aún no tiene preparado, responde al momento «inténtalo en unos segundos»
  mientras lo prepara aparte, en vez de tardar unos 19 s o fallar. Gasta menos memoria en la Raspberry.
- Primer paso de «programar una salida»; lo que se ve en la app llega en las próximas versiones.

## [0.75.2] · 12/12/2026 · Paradas juntas, cada una con su icono
- Cuando coinciden dos paradas (por ejemplo, una de Dbus y otra de Lurraldebus), ahora se ven una al lado de la otra,
  cada una exactamente con su icono: la de Lurraldebus, blanca con el aro verde, nunca un círculo verde liso. Si son
  tres, en triángulo; el tren, cuadrado.
- Las vías del tren y las líneas dibujadas ya no pasan por encima de esos iconos.

## [0.75.1] · 11/12/2026 · Paradas juntas bien dibujadas en el mapa
- Con el mapa alejado, cuando dos paradas quedan juntas, muchas salían mal: el icono del bus asomando fuera del
  círculo, abajo a la izquierda, o un círculo verde liso sin icono. Era la parada de detrás pintándose encima de la de
  delante. Ahora se ve la de delante entera, con su icono centrado, y la de detrás asomando como media luna.

## [0.75.0] · 11/12/2026 · Tú eliges qué líneas ves en el mapa
- Tus líneas favoritas ya no se quedan siempre en el mapa: Favoritos es acceso rápido y el mapa lo enseña todo salvo
  que elijas. Cada línea de Favoritos tiene el botón **«En el mapa»** para ver solo esas.
- Con líneas elegidas, arriba en el mapa aparece una etiqueta con ellas y una **✕** que vuelve a enseñarlo todo. Si
  eliges muchas, se ven las primeras y «+N».
- La elección se olvida sola a las 3 horas, para que el mapa no se quede filtrado sin querer. Desaparecen «Oculta» y
  «Tus líneas ›».

## [0.74.1] · 11/12/2026 · La barra de pestañas ya no tapa el idioma en el ordenador
- En ventanas de 900 a 1019 px de ancho la barra de pestañas tapaba el botón de idioma «ES ▾» (desde la 0.73.0). Ahora
  la barra mide el sitio que hay y nunca tapa la marca, el idioma ni «Transportes», tampoco con la letra del
  navegador más grande.
- Las pestañas enseñan su nombre siempre que cabe (desde unos 960–1024 px). Si no cabe, las no activas quedan en icono
  con su nombre al pasar el ratón, en tu idioma. En el móvil no cambia nada.

## [0.74.0] · 11/12/2026 · Cerca sin ubicación: elige un lugar
- Si no das permiso de ubicación, el móvil no la encuentra o estás fuera de Gipuzkoa, Cerca ya no se queda vacía: te
  dice por qué y te ofrece **«Usar el centro del mapa»**, «Volver a buscar mi ubicación» (si fue un fallo pasajero) y
  «Ver tus favoritos».
- Con el centro del mapa ves las paradas, estaciones y bicis cercanas a ese punto, marcado en el mapa. La lista dice
  «cerca del lugar elegido», nunca «de ti», y no calcula minutos a pie: no es tu posición.
- El lugar se recuerda solo en tu móvil. Si luego llega tu ubicación, la lista no cambia sola: tienes «Usar mi
  ubicación» para volver a «Cerca de ti».

## [0.73.1] · 11/12/2026 · Icono de Favoritos visible en pantalla ancha
- En el ordenador y en pantallas anchas (900 px o más) la pestaña Favoritos salía sin icono y el de Cerca, recortado:
  ahora los cinco iconos de la barra se ven enteros en castellano, euskera e inglés.
- Pendiente (Q30): entre 900 y 1019 px de ancho la barra tapa el botón de idioma; es la siguiente tarea.

## [0.73.0] · 11/12/2026 · Selector de idioma compacto
- Los tres botones «EU ES EN» de la cabecera pasan a ser uno solo, «ES ▾», con tu idioma actual: abre un menú con
  Euskara, Castellano y English (en ese orden, con ✓ en el actual). Deja más sitio en la cabecera y es igual de
  grande y fácil de tocar que «Todos ▾», que también crece.
- En la bienvenida y en Información, arriba, la fila «Euskara · Castellano · English» con los nombres completos,
  para que el euskera se vea desde el primer momento.
- La app sigue usando el idioma del móvil la primera vez y recuerda el que elijas.

## [0.72.0] · 11/12/2026 · Pestaña Favoritos
- Nueva pestaña **Favoritos** en la barra de abajo (Mapa, Líneas, Cerca, Favoritos, Info): tus paradas, cada una con
  sus próximas salidas, y tus líneas, siempre en el mismo sitio y en el orden en que las guardaste.
- «Tus paradas» y «Tus líneas» se mudan a Favoritos: Cerca queda para lo que tienes cerca (con ★ en las que tienes
  guardadas) y Líneas para buscar. La línea que estás viendo sin guardar sigue en Líneas, en «Viendo en el mapa».
- No se pierde nada de lo guardado; la primera vez un aviso te dice dónde está ahora.
- Quitar con la ★ se puede deshacer. Sin favoritos, la pestaña te explica cómo añadirlos y te lleva a Cerca o a
  Líneas. Desde Favoritos también puedes seguir un bus, y al cerrar vuelves a Favoritos.
- El botón «Tus líneas ›» del mapa te lleva a tus líneas en Favoritos.

## [0.71.0] · 11/12/2026 · Paradas apiladas
- Cuando dos o más paradas quedarían una encima de otra en el mapa (Dbus y Lurraldebus en el mismo poste, las dos
  aceras de una calle), se pintan como una sola marca con un segundo círculo detrás, del color de su operador.
- Al tocarla sale «2 paradas aquí» con cada parada, su estrella y sus próximas salidas. Tocando una se abre su
  ficha de siempre. Si una parada no responde, solo esa dice «Sin datos ahora».
- Al acercar el mapa, las paradas se separan solas. Nada cambia en los datos: cada parada conserva su número, sus
  enlaces y tus favoritos.
- Escape cierra primero la lista y después la ventana, y en pantallas anchas la ventana ya no se sale por arriba.

## [0.70.4] · 11/12/2026 · Paradas más fáciles de acertar
- Cada parada y estación se puede tocar en un cuadrado de 44 px, aunque el dibujo siga igual de pequeño. Si hay
  varias cerca, se abre la más próxima a tu dedo, no la que está pintada encima.
- Los trenes ya no tapan las paradas de debajo con su caja transparente, como se hizo con los buses en la 0.70.3.
- Los buses y los trenes siguen respondiendo primero aunque tengan una parada justo al lado.
- Tocar cerca de una parada pero lejos de su centro funciona como tocar el mapa: cierra la ficha y llega a lo que
  haya debajo, como una estación de bici.

## [0.70.3] · 10/12/2026 · Las paradas responden al toque
- Si estabas siguiendo un autobús, tocar una parada (o un tren o una estación de bici) no hacía nada visible: la
  etiqueta del seguimiento tapaba la ficha. Ahora el seguimiento se cierra y la ficha se ve entera.
- Un autobús que pasa al lado de una parada ya no se queda con el toque: solo responde un círculo alrededor del bus.
- Tocar dos veces seguidas una parada ya no la abre y la cierra al momento.

## [0.70.2] · 10/12/2026 · Preparando Favoritos
- Puedes guardar hasta 12 líneas; al intentar añadir la 13.ª, la app lo dice y no la guarda. Si ya tenías más
  guardadas, se conservan todas y todas tienen sus tiempos.
- Abrir un enlace de líneas compartido ya solo añade las que caben: nunca borra las tuyas, y el aviso dice cuántas se
  han añadido de verdad.
- Si el móvil no deja guardar una línea, lo dice y no cambia nada.
- Por dentro, las piezas para la pestaña Favoritos que llega en la 0.71.0 (ordenar, quitar y deshacer).

## [0.70.1] · 10/12/2026 · Créditos del mapa siempre a mano
- Los créditos del mapa (OpenStreetMap, operadores, dBizi) están ahora en un botón «i» arriba a la derecha, bajo el
  de ubicación. Se ven siempre que se ve el mapa, también en Cerca con la lista abierta o con una ficha abierta, y ya
  no tapan nada. El botón y la fila «Acerca de los datos» son más fáciles de tocar (44 px).
- En inglés, los créditos dicen «Map ©».
- Tocar dos veces seguidas el mapa para acercarlo ya no recoge la lista de Cerca.

## [0.70.0] · 10/12/2026 · Seguir este bus
- En Cerca y en Tus paradas, cada línea de una parada se puede tocar («›»). Al tocarla, la lista se recoge y el mapa
  enseña solo ese autobús, el que llega a tu parada, con su recorrido hasta ella. Encima, una etiqueta como
  «46 → Morlans · 4 min · en directo» con una ✕ grande: se cierra con ella, con Atrás o subiendo la lista, y todo
  vuelve a como estaba. Tocar la etiqueta abre la ficha de la línea, también de Lurraldebus y de los urbanos.
- Si la línea no da su posición (Lurraldebus y otros), se ve su recorrido en discontinuo y «Sin posición en
  directo · según horario 14:32»: nunca un autobús inventado.
- Si el autobús ya ha pasado, lo dice y ofrece seguir el siguiente; si no tocas nada, se cierra sola.
- Tus paradas salen por distancia cuando hay ubicación. Funciona con teclado y lector de pantalla.

## [0.69.2] · 10/12/2026 · Preparando «seguir este bus» en la app
- El dibujo del autobús que llega a una parada (su recorrido con flechas hasta ella) pasa a una pieza propia que
  compartirán Tus paradas, Cerca y la ficha de parada. No cambia nada de lo que ves.

## [0.69.1] · 10/12/2026 · Cada línea de una parada dice de qué operador es
- El servidor indica el operador de cada línea que pasa por una parada. No cambia nada de lo que ves: servirá para
  que, al seguir un autobús de Lurraldebus o de un urbano, puedas abrir siempre la ficha de su línea.

## [0.69.0] · 10/12/2026 · Tus paradas, arriba en Cerca
- Cada parada lleva una estrella, en su ficha y en Cerca. Las que guardes (hasta 8) salen arriba en Cerca, en «Tus
  paradas», con la próxima salida de cada línea (como mucho dos), aunque no hayas dado tu ubicación, y se
  actualizan solas.
- Si una parada guardada también está cerca, sale una sola vez, con su número del mapa y la distancia. Cuando no
  tiene salidas próximas, lo dice.
- Se guardan solo en tu móvil. Si el móvil no deja guardar (por ejemplo, en la navegación privada de Safari), la app
  lo avisa en vez de aparentar que se ha guardado.

## [0.68.2] · 10/12/2026 · Preparando «seguir este bus»
- El servidor ya sabe, para cada salida de una parada, qué viaje es y si tiene datos en directo, y puede dibujar el
  recorrido de un autobús hasta tu parada también según horario (Lurraldebus y demás líneas sin posición), marcado
  como aproximado. Aún no cambia nada de lo que ves: lo usará la app en la próxima versión para que, al tocar una
  línea en Cerca, veas dónde está ese autobús.

## [0.68.1] · 10/12/2026 · Botones de alquiler de dBizi, centrados
- En la ficha de una estación dBizi, el texto de «Alquilar · App Store» y «Alquilar · Google Play» sale centrado
  aunque ocupe dos líneas, y los botones son algo más altos y fáciles de tocar.

## [0.68.0] · 10/12/2026 · Los búhos, a la vista
- Nueva sección «Búhos» (Hontzak, Night buses) en Líneas: los autobuses nocturnos de Dbus aparecen siempre, aunque
  hoy no circulen, con su próximo día de servicio («Próximo servicio: sáb 12»). Las líneas nocturnas sin servicio
  en la próxima semana no se muestran.
- Al abrir un búho que hoy no circula, su ficha avisa «Sin servicio hoy · horario del sáb 12» y enseña el horario
  de ese día. Si la línea no tiene servicio en los próximos días, o su horario aún se está preparando, lo dice con
  un mensaje claro en vez de un error.
- El día de hoy se calcula con la hora de Madrid, aunque el móvil tenga otra zona horaria.

## [0.67.20] · 10/12/2026 · La ficha de una línea que hoy no circula ya abre
- Una línea sin servicio hoy, como los búhos de lunes a viernes, abre su ficha con el recorrido y el horario de su
  próximo día de servicio (hasta 6 días adelante), en vez de dar error. Ese horario es el programado, sin minutos
  de espera, porque no es de hoy.
- Si el horario de ese día aún se está preparando (por ejemplo, justo después de un reinicio), la app pide volver a
  intentarlo en un momento en vez de decir que la línea no tiene servicio.

## [0.67.19] · 10/12/2026 · La hoja de Cerca se recoge al tocar el mapa
- Con la lista de Cerca o la de autobuses desplegada, un toque en el mapa la recoge, como se espera de una ventana
  emergente. Arrastrar el mapa o pellizcar para hacer zoom no la recoge, y tocar un número del mapa sigue abriendo
  su parada. La lista y tu ubicación se conservan al volver a subirla.

## [0.67.18] · 10/12/2026 · La app, ordenada por dentro
- Termina la reorganización: la bici, el selector de transportes, la bienvenida y la hoja inferior pasan a sus
  propias piezas, y el fichero principal queda en 265 líneas (tenía más de 2.400). No cambia nada de lo que ves.
- Arreglado un fallo escondido: el selector completo de líneas de Dbus (hoy oculto) fallaba al abrirse.

## [0.67.17] · 10/12/2026 · Líneas, horarios y favoritas, en sus propias piezas
- La pestaña Líneas, la ficha de cada línea, los horarios y tus favoritas pasan a sus propios ficheros. No cambia
  nada de lo que ves y tus favoritas guardadas se conservan.

## [0.67.16] · 10/12/2026 · Paradas, trenes y Cerca, en sus propias piezas
- Las paradas y estaciones, los trenes y la pestaña Cerca pasan a sus propios ficheros. No cambia nada de lo que ves:
  Cerca sigue ordenada por distancia y con los mismos números en la lista y en el mapa.

## [0.67.15] · 10/12/2026 · Los autobuses, en sus propias piezas
- La carga de datos, el movimiento de los autobuses por su recorrido y su dibujo en el mapa pasan a sus propios
  ficheros. No cambia nada de lo que ves: el autobús sigue sin adelantarse nunca a la posición que calcula el modelo.

## [0.67.14] · 10/12/2026 · El mapa, en su propia pieza
- La parte de la app que crea el mapa, su fondo y sus capas pasa a su propio fichero. No cambia nada de lo que ves;
  una comprobación automática impide ahora que las piezas dependan unas de otras en círculo o crezcan de más.

## [0.67.13] · 10/12/2026 · Más orden por dentro, sin mezclas tras actualizar
- El código de la app sigue partiéndose en piezas: el estado y la pestaña Información tienen ya su propio fichero.
  No cambia nada de lo que ves.
- Cada pieza lleva su propia marca de versión, también las que vengan después: tras una actualización el navegador
  nunca combina una pieza nueva con otra antigua guardada en Cloudflare.

## [0.67.12] · 10/12/2026 · Todo en euskera y en inglés
- Con la app en euskera o en inglés aparecían más de veinte textos en castellano: «Ver mapa», «Acerca de los datos»,
  el resumen de la hoja inferior, los avisos de compartir y de favoritas, los botones de zoom o el texto para lectores
  de pantalla de «Tus líneas». Ahora salen en la lengua elegida. El euskera nuevo queda pendiente de revisión humana.

## [0.67.11] · 10/12/2026 · La app empieza a ordenarse por dentro
- Primer paso para partir el código de la app en piezas más pequeñas: las utilidades comunes pasan a su propio
  fichero. No cambia nada de lo que ves; la app sigue funcionando desde iOS 14.
- Tras cada actualización el navegador descarga siempre las piezas de la misma versión, aunque Cloudflare guarde
  copias antiguas: así no puede quedarse con una mezcla de código viejo y nuevo.

## [0.67.10] · 10/12/2026 · Cerca, en orden de distancia
- En «Cerca» las paradas salen siempre de la más cercana a la más lejana, contando solo los operadores que tienes
  activos. Antes iba primero la más cercana de cada operador (una estación a 900 m delante de un bus a 100 m) y las
  paradas sin servicio saltaban al final con su número, que dejaba de coincidir con el del mapa. Ahora se quedan en su
  sitio, atenuadas, con el mismo número en la lista y en el mapa.

## [0.67.9] · 10/12/2026 · Los búhos del viernes por la noche
- Los búhos (líneas B nocturnas de Dbus) solo circulan las madrugadas de sábado, domingo y festivos, y sus salidas
  de las 00:05 cuentan como del día siguiente: el viernes a las 23:30 la app no las enseñaba. Ahora las salidas de una
  parada y el detalle de una línea incluyen las de la madrugada siguiente.
- La lista de líneas puede pedir los próximos 7 días e indica qué días tiene servicio cada una; las rutas B sin
  ningún viaje (B5, B7, B11–B14) quedan marcadas. La app las usará en una próxima versión.

## [0.67.8] · 10/12/2026 · El planificador no se cae con los vehículos estimados
- Cuando la hora coincidía justo con la llegada de un tren a su última estación, el cálculo de dónde va cada vehículo
  fallaba y se perdía ese refresco entero de horas previstas (6 veces el 9/12). Ahora ese vehículo sale en su última
  estación y el resto sigue. Un viaje con datos incoherentes se salta y se cuenta en `/salud`.

## [0.67.7] · 10/12/2026 · El análisis diario vuelve a funcionar
- Desde el 8/12 el análisis nocturno que mide nuestras previsiones no terminaba: se quedaba sin memoria (2 GB) al
  evaluar la posición de los buses con 14 días de datos, y el panel de calidad y el resumen se quedaron parados. Sube
  a 4 GB.
- El vigilante avisa si pasan más de 26 h sin una medición nueva, para no volver a enterarnos días después.

## [0.67.6] · 9/12/2026 · La app abre completa aunque fallen los recorridos
- Si al abrir la app fallaba la carga de los recorridos de las líneas (sin cobertura, servidor ocupado), se quedaba a
  medias: sin paradas de los demás operadores, sin trenes, sin abrir el enlace de una parada y sin la bienvenida.
  Ahora todo eso carga igual, sale el aviso «No se pudieron cargar los recorridos. Reintentando…» (ES/EU/EN) y se
  reintenta solo, sin duplicar líneas en el mapa ni moverlo si ya lo has movido tú.
- Todas las consultas de la app comprueban si el servidor respondió bien antes de leer la respuesta.

## [0.67.5] · 9/12/2026 · El análisis diario no se para por una línea dañada
- Si el fichero de métricas diarias acababa con una línea cortada (por un apagón, por ejemplo), el análisis nocturno
  fallaba cada día y el panel de calidad y el resumen dejaban de actualizarse sin avisar. Ahora salta la línea
  dañada (sin borrarla) y lo anota; cada fila nueva se escribe de golpe, sin poder quedar a medias, y dos pasadas a
  la vez ya no pierden filas.
- El resumen solo dice «frente a ayer» cuando compara de verdad con ayer; si no, da la fecha.

## [0.67.4] · 9/12/2026 · El mapa no se congela si falla un paso
- Antes, un error inesperado al procesar las posiciones o al calcular la llegada paraba el refresco del mapa: los
  autobuses se quedaban quietos sin ningún aviso hasta reiniciar el servicio. Ahora el error se registra y el mapa
  sigue en la siguiente vuelta; un lote de datos que falla tres veces se salta (solo en memoria, la base no se toca)
  y un autobús con datos raros ya no deja sin calcular a los demás.
- El estado del mapa (`/salud`) pasa a «no sano» tras tres vueltas fallidas seguidas y cuenta los fallos, para que
  se vea desde fuera. Falta la alerta del vigilante (Q24).

## [0.67.3] · 9/12/2026 · Vehículos sin logotipos de los operadores
- Las imágenes del autobús y de los trenes ya no llevan los logotipos de Dbus, Renfe ni Euskotren: son marcas ajenas
  y las tiendas de aplicaciones rechazan apps que las usan sin permiso. Mismo tamaño y aspecto.
- Plan del lanzamiento en App Store y Google Play en [oportunidades](docs/oportunidades.md).

## [0.67.2] · 9/12/2026 · Vehículos a escala del zoom
- Los autobuses ya no salen enormes con el mapa alejado: su largo crece con el zoom (22 px en zoom 15, 26 en 16,
  32 en 17 y 40 en 18; antes, 54 px siempre, unos 94 m en una vista de barrio) y los trenes, más largos que el bus
  (36–66 px). Imágenes recortadas a la carrocería (sin márgenes ni retrovisores), de menos de 2 KB.
- La línea va en una etiqueta pequeña al lado del vehículo en vez de encima: ya no lo tapa.

## [0.67.1] · 9/12/2026 · Imágenes de vehículos con su tipo
- Producción servía las imágenes de los vehículos como `application/octet-stream` (la imagen del servidor no trae la
  tabla de tipos del sistema): ahora salen como `image/webp`, que es lo que esperan los navegadores.

## [0.67.0] · 9/12/2026 · Vehículos con su imagen y versión en Información
- **Autobuses y trenes con su imagen** vista desde arriba: el autobús de Dbus, el tren de Renfe y el de Euskotren,
  girados hacia donde van, en lugar de los recuadros. La línea va encima en una placa de su color. Los trenes miran
  hacia su siguiente estación; si no se sabe, siguen con la placa de antes. Imágenes de ~2,5 KB cada una.
- **Versión en Información** (abajo a la derecha), la misma de este registro: sirve para comprobar qué hay desplegado.

## [0.66.0] · 9/12/2026 · El GPS, en cuanto se publica, y vigilado
- **Aviso si Dbus publica el GPS más tarde de lo normal**: el vigilante compara la mediana de los últimos 15 min
  (recepción − hora GPS) con la de las 24 h anteriores y avisa por ntfy si la supera en más de 45 s durante dos
  revisiones («Dbus: el GPS llega con 2:50 de retraso (lo normal en las 24 h anteriores, 1:45)»). Vale para todos los
  operadores con posiciones, cada uno frente a sí mismo. El resumen diario incluye el retraso normal.
- **Recogida al ritmo de la fuente**: el recolector aprende cada cuánto escribe Dbus sus ficheros (Last-Modified,
  ~120 s) y en vez de leer cada 20 s espera hasta poco antes de la siguiente escritura y mira cada 3 s hasta que sale;
  si no sale a su hora o el ritmo se vuelve irregular, vuelve a leer cada 20 s. El mapa comprueba cada 2 s si hay
  un fichero nuevo guardado en vez de leer cada 15 s. Entre las dos, el GPS se pinta de media ~15 s antes.

## [0.65.1] · 9/12/2026 · El GPS de Dbus no ha empeorado
- Información vuelve a decir que el GPS de Dbus llega con unos **dos** minutos de retraso. En la 0.65.0 se dijo tres:
  se había confundido la edad del GPS en el mapa con el retraso de publicación, que sigue en ~1:45 (medido del 27/11
  al 9/12). Corregidas también las notas de la 0.65.0, el modelo de posición y la tabla de calidad.

## [0.65.0] · 9/12/2026 · Letreros más claros y buses que no se paran
- **Letreros**: se acaba el «3 min» con «+3 min» debajo (¿3 o 6?). El tiempo que se ve es siempre lo que falta, con
  el retraso ya incluido; debajo, sin números, «con retraso» o «adelantado» (al tocarlo: «Va 3 min tarde respecto a
  su horario; el tiempo que falta ya lo tiene en cuenta»). Información lo explica en los tres idiomas.
- **Buses en el mapa**: ya no se quedan quietos 1–2 min para avanzar de golpe al llegar el GPS. Justo antes del GPS
  siguiente, el último tiene ya hasta ~3:45 (se publica ~1:45 después de tomarse y llega uno cada 2 min) y la
  estimación no podía pasar de la 2.ª parada por delante; ahora llega hasta la 5.ª. Medido
  con 7 días de histórico (18.638 viajes): tiempo parado en el mapa con el bus real en marcha, 52 % → 13 %; saltos
  de más de 300 m al llegar el GPS, 36 % → 6 %; error mediano, 139 → 112 m.
- En pantalla el bus no se dibuja a más de 22 m/s (~80 km/h): una corrección de 300 m se reparte en ~14 s.
- `evaluar-posicion` mide también «parado en el mapa» y compara con los topes de 2 y 3 paradas.

## [0.64.0] · 9/12/2026 · Horarios de otro día
- **Ficha de línea → Horarios**: de hoy a seis días vista (Hoy, Mañana, vie 11…), desde cualquier parada del sentido
  (por defecto, la tuya más cercana). Los días con menos salidas de lo normal llevan «reducido» y un aviso
  («Servicio reducido: 161 salidas, un día normal 322»); los días sin servicio lo dicen. En castellano, euskera e
  inglés.
- Nueva API `/api/v1/horario` (en el mapa, `/api/plan/horario`). El planificador prepara en un hilo aparte un horario
  compacto por día (solo horas programadas por parada) y lo rehace si llega un GTFS nuevo; no carga redes de otros
  días en memoria. Los nocturnos que pasan de medianoche cuentan en su día de servicio, como en los horarios oficiales.

## [0.63.0] · 8/12/2026 · English y texto grande
- **Inglés**: toda la interfaz e Información, con el botón EN junto a EU | ES. Sin elegir, se usa el idioma del móvil:
  euskera → euskera; castellano, catalán o gallego → castellano; cualquier otro → inglés. Los nombres de paradas y
  líneas, y el texto de los avisos, van como los publica cada operador.
- **Texto grande** (interruptor en Información, se guarda en el móvil): agranda un 20 % tarjetas de parada, listas,
  fichas de línea, Cerca e Información; el mapa queda igual.
- La bienvenida ya no se corta en pantallas bajas (iPhone SE): se desplaza.

## [0.62.1] · 8/12/2026 · Avisos vacíos de Renfe
- Renfe publica a veces avisos sin texto (en producción, uno en la estación 11405): ya no se enseñan; si falta la
  descripción se usa la cabecera.
- En las estaciones de Renfe, solo los avisos de esa estación: los de la línea (p. ej. «LOIOLA. Ascensores…») siguen en
  la ficha de la C1, pero ya no aparecen en todas sus estaciones.

## [0.62.0] · 8/12/2026 · Avisos de los operadores
- **Avisos de obras, desvíos, paradas trasladadas y ascensores** en la ficha de cada línea (a la vista, con fecha y
  enlace «Más información» a la web del operador), con una marca en Tus líneas y plegados en la tarjeta de parada o
  estación afectada. En castellano y euskera.
- Fuentes: **Dbus** (los avisos que publica en su web, por RSS, en los dos idiomas; se enseña el título y se enlaza
  el texto completo) y **Renfe** (su GTFS-RT de avisos, que ya guardábamos, filtrado a Gipuzkoa: líneas del núcleo de
  San Sebastián y estaciones de nuestra red). Euskotren, Lurraldebus y los urbanos no publican avisos aprovechables
  (sus feeds de avisos llegan vacíos).
- Nueva API `/api/v1/avisos` (en el mapa, `/api/plan/avisos`). Dbus se consulta como mucho cada 10 min; si falla, se
  sirve la última copia buena hasta 6 h. Cada RSS distinto se guarda tal como llegó.

## [0.61.0] · 8/12/2026 · Cada hora dice de dónde sale
- **Etiqueta en cada salida**: «en directo», «+N min» si va con retraso (o «−N min» si va adelantado) según el dato
  en directo, u «horario» cuando no hay datos en directo. En las tarjetas de parada (Dbus y resto de operadores),
  Cerca, Tus líneas y la ficha de línea; texto además del color. Información lo explica.
- La API de líneas y favoritas da también `retraso_s` de cada salida (solo con tiempo real).
- **Comprobado** que Euskotren publica tiempo real de verdad (7 días: el 75–78 % de sus horas lleva retraso, mediana
  41 s, actualizadas todo el día), en contra de lo que afirma Bide+.

## [0.60.1] · 8/12/2026 · Sobre el proyecto y licencia
- **Información**: nueva sección «Sobre el proyecto» (por qué existe y quién lo desarrolla) y © con todos los
  derechos reservados, en castellano y euskera.
- **Licencia del repositorio** (`LICENSE`): todos los derechos reservados, sin licencia de uso; los datos y las
  bibliotecas de terceros mantienen las suyas.

## [0.60.0] · 7/12/2026 · Panel de métricas
- **Panel en `/analitica`** (sin enlazar desde la aplicación y con `noindex`; protegerlo con Cloudflare Access está
  pendiente): nosotros frente a Dbus y el horario por día de servicio y noche a noche; dónde fallamos (antelación,
  hora, tipo de día, situación); cada línea (error, ≤ 2 min, mejora frente a Dbus, posición en el mapa) con su
  evolución y sus paradas peores y mejores; las paradas de toda la red; margen de confianza, letrero «ha pasado»
  antes de tiempo y volumen de datos. Modo oscuro y pensado para el móvil.
- **El análisis de las 04:30 escribe la instantánea** (`panel/panel.json`) y una serie diaria por línea
  (`panel/lineas.jsonl`, rellenada la primera vez con los informes existentes). Nuevo: error **por parada de cada
  línea** (previsión hecha a ≤ 10 min) y error de **posición por línea**.

## [0.59.0] · 7/12/2026 · Nunca «ha pasado» sin confirmar
- **El letrero tiene tres estados** para los buses con GPS: los minutos que faltan; **«Pasando»** cuando su hora
  pasó pero ningún GPS lo ha dejado atrás todavía (el bus siguiente, debajo); y solo cuando un GPS llega más allá
  de la parada, desaparece. Medido con 312.986 pasos de Dbus (29/11–7/12): el criterio anterior (hora prevista
  + 60 s) se adelantaba el 7,9 % de las veces y el de Dbus el 32,9 %; esperar al GPS, ninguna (cuesta ~3 min).
  En Tus líneas, Cerca, la ficha de línea y la tarjeta de parada de Dbus (que antes lo quitaba cuando el dibujo
  cruzaba la parada: 13,6 % antes de tiempo).
- **Vigilancia diaria**: el análisis de las 04:30 mide cuántas veces cada criterio diría «ha pasado» antes de
  tiempo (`evaluar-pasos`) y lo apunta en las métricas; si el letrero se adelantara alguna vez, el resumen avisa.

## [0.58.2] · 7/12/2026 · Retirada la regla «el letrero manda»
- Se retira la regla de la v0.58.1. Medida con el histórico (22.544 viajes, 29/11–7/12), empeoraba la posición
  (error mediano de 135 a 149 m; a ≤ 100 m, del 41 al 37 %): el letrero da por pasado un bus solo por la hora, y se
  adelanta cuando el bus va perdiendo tiempo. Siguiente paso: medir con el histórico cuándo se puede afirmar «ha
  pasado» sin equivocarse (ver diario).

## [0.58.1] · 7/12/2026 · El bus nunca antes de una parada que el letrero da por pasada
- El letrero de la parada (Tus líneas, Cerca, ficha de línea) quita un bus 60 s después de su hora prevista y enseña
  el siguiente; el mapa, con otro cálculo (avance por tramos, tope de 2 paradas, retención), podía seguir
  dibujándolo antes de esa parada. Ahora el letrero manda: si la hora prevista de una parada + 60 s ya pasó, el bus
  se dibuja pasada esa parada. Con prueba.


## [0.58.0] · 7/12/2026 · Información en la barra de pestañas
- Información pasa a ser la cuarta pestaña (Mapa · Líneas · Cerca · Info), abajo en el móvil y arriba en el
  escritorio. Fuera la «i» de la cabecera; allí queda EU | ES junto al selector de transportes.

## [0.57.1] · 7/12/2026 · Líneas con un solo buscador
- Oculto «¿A dónde vas?» (Google Maps) en Líneas: junto al buscador de líneas y destinos confundía. Se conserva el
  código (`MOSTRAR_ADONDE`) por si vuelve; anotado en oportunidades (1t).

## [0.57.0] · 7/12/2026 · Una línea en el mapa, y se quita con ✕
- «Ver en el mapa» desde Líneas enseña **solo esa línea**: su recorrido, tus paradas y lo que falta, y sus vehículos,
  sin el resto de paradas, estaciones, bici ni vías. **Una sola a la vez**: la nueva sustituye a la anterior (antes
  se apilaban). Abajo, «[29] ✕»: la placa abre su ficha y la ✕ la quita y vuelve todo lo elegido arriba.

## [0.56.0] · 7/12/2026 · De Donostia a la provincia
- **Orden de los transportes** en todas partes (menú, bienvenida, Líneas): de Donostia hacia la provincia — Dbus,
  bici (dBizi), Euskotren, Lurraldebus, Renfe y urbanos. En Líneas, dBizi va justo debajo de Dbus.
- **Fuera «¿De dónde a dónde?»** de Líneas: duplicaba «¿A dónde vas?» (Google Maps), que se queda.

## [0.55.0] · 7/12/2026 · Idioma e Información en la cabecera
- Arriba a la derecha, junto al selector de transportes: **EU | ES** para cambiar de idioma y **«i»** para abrir y
  cerrar Información (aviso legal, privacidad, fuentes). El logo ya no abre Información y el selector de idioma sale
  de esa página.

## [0.54.1] · 7/12/2026 · Aviso legal
- Información: aviso legal con el titular y un correo de contacto para avisar de fallos o proponer mejoras, en
  castellano y euskera.

## [0.54.0] · 7/12/2026 · Euskara eta castellano, e Información
- **Euskera**: toda la interfaz en euskera o castellano. Se toma el idioma del móvil y se cambia en Información
  (se guarda en el móvil). Los nombres de paradas, líneas y estaciones van como los publica cada operador.
  Traducción propia: conviene que la revise una persona euskaldun antes del lanzamiento.
- **Información** (tocando el logo, o desde «i»): qué es, que no es oficial, cómo leer los datos, privacidad,
  fuentes y licencias, e idioma.
- **Privacidad**: el planificador ya no registra las peticiones (el registro guardaba la ubicación de cada
  consulta); la ubicación se envía redondeada a ~10 m. Auditoría de seguridad: S05.
- Fuera el último texto de relleno de la ficha de línea («Salidas desde… · N salidas»).

## [0.53.0] · 7/12/2026 · Mapa del móvil más limpio
- Los números de las paradas de Cerca solo se ven en la pestaña Cerca (al volver a Mapa se quedaban).
- Móvil: los créditos del mapa (Leaflet, operadores, OpenStreetMap…) plegados en un botón «i» abajo a la derecha;
  se despliegan al tocarlo. Fuera los botones + y − (se hace zoom con los dedos); queda ⌖ para centrar.

## [0.52.1] · 7/12/2026 · El menú de transportes se cierra tocando fuera
- «Qué ver en el mapa» se cierra al tocar en cualquier sitio fuera del recuadro (antes, en el móvil, había que volver
  a pulsar el selector). Ese toque solo cierra: no abre la parada o la línea que hubiera debajo.

## [0.52.0] · 7/12/2026 · Un solo selector de transportes
- **Manda el selector de arriba**: Líneas ya no tiene sus propias pestañas de operador (no obedecían al de arriba:
  con solo Euskotren activo seguía enseñando Dbus). Ahora muestra, por secciones, los transportes que tengas activos
  y cambia al momento si cambias la selección. El buscador busca en todos ellos.
- **Bici en Líneas**: con la bici activa, sus 70 estaciones con lo básico (eléctricas, mecánicas y anclajes libres),
  las más cercanas primero; al tocar una, se abre en el mapa.
- **«¿De dónde a dónde?» común**: pregunta a la vez a Euskotren, Renfe y Lurraldebus (los activos) y junta los
  viajes por hora (de Intxaurrondo a Pasaia: T0, T1, E1 y C1). Si el sitio es de un transporte que no tienes activo,
  lo dice y ofrece activarlo.
- Nombres de estación de dBizi sin el número de delante («49- Altza Kiroldegia» → «Altza Kiroldegia»).

## [0.51.0] · 7/12/2026 · Una sola vía, la real
- **Red de tren de OpenStreetMap**: antes se dibujaba con los trazados GTFS de cada línea y destino (algo desplazados
  entre sí): salían vías paralelas que se cortaban y rectas por el campo donde el operador solo da estaciones. Ahora,
  las vías reales de Gipuzkoa (1.029 tramos: Euskotren por su ancho de 1.000 mm, Renfe por el de 1.668 mm), sin
  playas de vías, apartaderos ni el tren turístico; la doble vía fundida en **una sola línea** por operador y los
  túneles en discontinua. Se renueva cada semana; si OpenStreetMap falla, se conserva la anterior.
- **El tramo de cada tren hasta su próxima estación va por la vía**: se recorre la red como un navegador (camino más
  corto entre el punto de vía del tren y el de la estación). Sin camino (fuera de Gipuzkoa), no se dibuja.
- **Buses**: de cerca (zoom ≥ 15) en una capa sin agrupar, de modo que se mueven sin recrearse; de lejos, en la
  burbuja y recolocados una vez por refresco. Corrige el error al cambiar de transportes de la versión anterior.

## [0.50.0] · 7/12/2026 · Buses sin giros, menos texto y sin mezclas de versiones
- **Los buses ya no giran sin control al moverse**: la burbuja de agrupar (markercluster) quitaba y volvía a poner
  cada bus en cada fotograma; el icono renacía con el rumbo viejo y la transición lo hacía girar (30 elementos
  distintos en 30 fotogramas). Ahora el bus visible se mueve directamente y su etiqueta lo sigue; la burbuja se
  actualiza en cada refresco y antes de cambiar el zoom. Sin transición de giro: el rumbo ya cambia con la calle.
- **Minimalista**: fuera los textos de relleno (explicaciones de colores, «elige origen y destino…», «en transporte
  público, con Google Maps», «para dejar la bici», «actualizado a las…», ayuda de la bienvenida…). Se quedan los
  avisos y los estados (cargando, sin datos, estación llena, activa la ubicación).
- **Sin mezclas de versiones tras desplegar**: Cloudflare guarda CSS y JS 4 h en el navegador; con la página nueva
  y el estilo viejo el logo salía enorme. La página enlaza ahora `estilo.css?v=<huella>` y `app.js?v=<huella>`.

## [0.49.0] · 7/12/2026 · Gipuzkoa mugituz
- **Marca propia**: el logo «gipuzkoa mugituz» en la cabecera (móvil y web) y su símbolo («g») como icono de la app
  instalable, de la pestaña del navegador y de la pantalla de inicio del móvil (con versión adaptable de Android).
- **Un solo verde** (#02342E, el del logo) para la marca y los acentos de la app: pestaña activa, botones,
  selecciones y la barra del navegador. Los colores de cada operador no cambian.
- Estaciones de bici: completas desde el zoom 16; de 14 a 15, un punto pequeño con la barra del reparto (con todos
  los transportes se amontonaban con las paradas).

## [0.48.0] · 7/12/2026 · Estaciones: coger y dejar de un vistazo
- Cada estación de dBizi muestra tres números: **eléctricas** (verde, rayo), **mecánicas** (azul, bici) y **anclajes
  libres** (P, para dejar la bici). Debajo, una barra con la estación entera: verde, azul y gris para los huecos.
- La tarjeta dice si se puede dejar la bici («Llena: no se puede dejar») y avisa si la estación no admite devoluciones.

## [0.47.0] · 7/12/2026 · Eléctricas y mecánicas en cada estación
- El icono de cada estación de dBizi reparte sus bicis libres: la parte verde son las eléctricas y la azul las
  mecánicas (el icono entero, el total). La tarjeta lo explica con los mismos colores.

## [0.46.0] · 7/12/2026 · Bus sin ritmo, vuelta a la pestaña y enlace de dBizi
- **Posición del bus sin el ritmo**: en el experimento con 22.134 viajes el ritmo del bus empeoraba la posición
  (153 m de error mediano frente a 135 m). La posición ya no lo usa; las llegadas, sí. Con prueba.
- **Al volver a la pestaña** (vídeo del usuario), los buses corrían por la calle y giraban durante segundos para
  recuperar el tiempo en segundo plano. Ahora se colocan directamente en su sitio y con su rumbo, y se piden datos
  nuevos al instante.
- **dBizi**: en el ordenador (y en el iPad, que se presenta como Mac) el botón llevaba a dbizi.eus y no a la app de
  PBSC. Ahora el móvil va a su tienda y, si no se sabe, se ofrecen App Store y Google Play.
- Las ventanas del mapa (estación, parada, bus) ya no quedan cortadas bajo la cabecera translúcida.

## [0.45.0] · 7/12/2026 · Bici: dBizi y bidegorris
- **«Bici», un transporte más** en el selector. Al elegirlo se resaltan los **bidegorris de toda Gipuzkoa**
  (OpenStreetMap: 2.146 tramos, ~390 km; a cualquier zoom, el fondo solo los traía desde el 13) y, de cerca, las
  **70 estaciones de dBizi** con sus bicis libres. Al tocar una: bicis (eléctricas y mecánicas), anclajes libres, la
  hora del dato y **«Alquilar en la app de dBizi»** (la app oficial de PBSC según el sistema del móvil).
- Estado en tiempo real del GBFS de dBizi (cada 30 s, con caché en el servidor y el último dato bueno si PBSC falla).
  Quien ya veía todos los transportes ve también la bici. Bici no aparece en Líneas (no tiene).
- La red de la Diputación (Gipuzkoa Irekia) no se usa: 7 rutas interurbanas en GPX de 2021, sin descarga pública.

## [0.44.0] · 7/12/2026 · El mapa no sale de Gipuzkoa
- El fondo propio solo cubre Gipuzkoa: al alejarse o arrastrar fuera, el resto quedaba en blanco y parecía que el
  mapa no cargaba. Ahora no se puede salir del recuadro del fondo ni alejarse tanto que se vea su borde (zoom mínimo
  11 en móvil y escritorio). Con prueba de que el recuadro del mapa y el del fondo coinciden.

## [0.43.0] · 7/12/2026 · El bus donde está ahora
- **Posición estimada por defecto**: el GPS de Dbus llega cada 2 min y con 1:47 de retraso; en su último GPS el bus
  se dibujaba a 622 m (mediana) de donde estaba. Estimado desde la hora del GPS, sin retroceder: 135 m (evaluación
  diaria, 23/11–7/12). El punto pequeño sigue marcando el último GPS.
- **T1 en «Tus líneas»**: en Intxaurrondo decía «→ Añorga · 22:34» por la mañana. Los 2 viajes a Añorga figuran en
  otro andén unos metros más cerca; ahora manda el destino con más viajes de la estación y las salidas de todos sus
  andenes («→ Lasarte-Oria · 9 min»). Con prueba.
- **⌖ sin ubicación** avisa («Ubicación desactivada: actívala en el navegador») en vez de no hacer nada.
- **Siempre un transporte**: ya no se puede quitar el último y dejar el mapa vacío con «Ninguno».
- Informe de posición: la etiqueta «(mapa)» marca la estrategia que usa el mapa.

## [0.42.0] · 7/12/2026 · Mapa a pantalla completa
- **Mapa a pantalla completa**: en Mapa ya no hay hoja con «107 autobuses · todas las líneas · 11 con posición
  antigua» (es un dato interno; sigue con `?diag=1`). La cabecera y el menú de abajo son translúcidos y el mapa sigue
  por debajo, así que se gana alto en móvil y en escritorio (allí el mapa ocupa también el panel lateral).
- **Sin «Usar mi ubicación»**: la ubicación se pide al empezar; Cerca sin ella solo muestra una nota. El botón ⌖ ya
  no abre Cerca: te centra en el mapa (si no hay ubicación, la pide una vez). Más pequeño.
- **Transportes en la cabecera**: el icono de capas no se entendía; ahora, a la derecha de «Gipuzkoa en tiempo real»,
  un botón con un punto de color por transporte activo y qué se ve («Todos», «Dbus», «3 de 5»). Fuera el botón de
  ver toda la zona.

## [0.41.1] · 7/12/2026 · Cerca sin «Elegir otro punto»
- Fuera «Elegir otro punto en el mapa» de Cerca: con tu ubicación el mapa ya está centrado en ti y, para otra zona,
  basta moverlo. Cerca se queda con lo útil (paradas cercanas, distancia, líneas y lo que falta); «Usar mi ubicación»
  solo aparece si aún no la tenemos. Mensajes de error de ubicación sin referencias a esa opción.

## [0.41.0] · 7/12/2026 · Mapa despejado y la cuarta ronda del tester
- **Mapa despejado**: fuera la fila de operadores de arriba (se cortaba) y el panel de favoritas (comía mapa). Los
  operadores, en un menú del botón de capas; tus líneas, en **Líneas → «Tus líneas»**, con los dos sentidos, lo que
  falta y «En el mapa / Oculta» por línea, ⤢ recorrido completo y quitar. En el mapa, solo un chip con las líneas que
  se ven («33 T1 · Tus líneas ›»). Desaparece «Ver todo»: sin líneas a la vista, el mapa lo enseña todo.
- **«¿De dónde a dónde?»**: en Lurraldebus el origen por defecto es tu **pueblo** (la parada más cercana podía no tener
  servicio y daba un falso «no hay autobuses»); desde un pueblo, cada viaje sale de **tu parada más cercana**, dice a
  cuánto está y no propone lo que sale antes de que llegues andando. API `directos` con `lat`/`lon`. Con pruebas.
- **Cerca**: abierta con la lista si hay ubicación; paradas numeradas en la lista y en el mapa; las que no tienen
  servicio, al final.
- De noche, «sin más hoy» en vez de «—»; tras la bienvenida, el mapa en ti a nivel de calle; estaciones de tren más
  pequeñas y cuadradas (no se confunden con los trenes); la hoja avisa de que Lurraldebus y urbanos solo tienen horario;
  lo técnico de la hoja, en «Acerca de los datos»; app instalable (manifiesto e icono, que además quita el 404 del
  favicon); los tramos de varios trenes por la misma vía, en una sola línea.

## [0.40.0] · 6/12/2026 · Un mapa legible de lejos
- **Sin burbujas de paradas**: a zoom 13 había 51 burbujas con número (paradas de cinco operadores, autobuses y
  trenes). Ahora las paradas de autobús aparecen de cerca (zoom 15), una a una; de lejos, un aviso discreto («Acerca el
  mapa para ver las paradas»). Las **estaciones de tren**, pocas y útiles para orientarse, se ven siempre, sueltas.
  Las únicas burbujas con número son de vehículos, y desde zoom 15 se ve cada autobús.
- Los trenes de viajes sin trazado ya no traen tramo hasta la siguiente estación (lo unían en línea recta: zigzag
  rojo). Con prueba de regresión.

## [0.39.1] · 6/12/2026 · Límite de memoria del fondo de mapa
- `fondo-mapa` con `mem_limit: 3g`: generando Gipuzkoa con ese límite en la Raspberry el pico fue de 1,56 GiB y el
  fondo salió igual (22 MB, 1884 teselas). `copias-externas` (inactiva) con 1 GiB.
- `tests.compose` exige `mem_limit` en todos los servicios: ninguno puede quedarse sin límite y tumbar la máquina.

## [0.39.0] · 6/12/2026 · Una sola vía y una hoja que se maneja bien
- **Una sola vía por tramo**: cada línea y destino traía su trazado (la E1, ocho) y varias líneas comparten vía;
  pintados todos parecían muchas vías paralelas. Ahora se unen en una red por operador (recorrido cada 25 m, el más
  largo primero, sin repetir lo ya pintado a ~60 m, ramales enganchados sin huecos). Fuera los trazados que el
  planificador inventa uniendo estaciones en línea recta (viajes sin trazado). El tramo de cada tren a su próxima
  estación, más fino, para que no parezca otra vía.
- **Hoja inferior**: botón claro «Ver mapa ▾ / Ver lista ▴»; arrastrar la cabecera la abre o cierra sin que el
  navegador lo tome por «tirar para recargar» (antes recargaba la página); abierta ocupa como mucho el 55 % y el mapa
  sigue a la vista.

## [0.38.1] · 6/12/2026 · Sin rectas en los trenes
- El tramo hasta la siguiente estación no se pinta si el viaje no tiene trazado (2 puntos: una recta que cruzaba el
  mapa en rojo, en algunos Renfe).

## [0.38.0] · 6/12/2026 · Recorrido de los trenes, «¿A dónde vas?» con Google Maps y Cerca sin botón
- **Trenes con su recorrido**: las líneas de Euskotren y Renfe, sutiles (finas y translúcidas), y de cada tren a su
  próxima estación, claro, por el trazado de su viaje (lo calcula el planificador: `proxima_id` y `hacia_siguiente`
  en `/api/v1/vehiculos`). En los autobuses no, sería un caos.
- **«¿A dónde vas?»** en Líneas, discreto: escribe una calle o un lugar y se abre Google Maps (la app en el móvil) con
  el viaje en transporte público desde tu ubicación. No competimos con su planificador puerta a puerta; sin clave ni
  coste, y solo se envía al pulsar.
- **Cerca** sin «Usar mi ubicación» cuando ya la tenemos (queda «Elegir otro punto en el mapa»).

## [0.37.1] · 6/12/2026 · Detalles de la tercera ronda del tester
- «¿De dónde a dónde?»: si la estación es de otro operador lo dice («Amara es una estación de Euskotren») con un botón
  que pasa a ese operador con el mismo origen y destino; placas con el color del operador (las de Lurraldebus e
  Intercity salían grises); nombres de parada largos en tres líneas como mucho.
- Cerca: la cabecera dice «N paradas cerca de ti» (antes «· todas las líneas» aunque hubiera operadores apagados).
- Mis líneas: con todas ocultas, un solo control para mostrarlas.

## [0.37.0] · 5/12/2026 · Lo que encontró el tester en la segunda ronda
- **«¿De dónde a dónde?»**: Lurraldebus **por pueblo** («Donostia → Tolosa», desde su primera parada del pueblo hasta
  la última del destino, y se dice cuáles); **nombres aproximados** («Donostia» → «San Sebastián-Donostia»; si hay
  varios, se proponen; si ninguno, se dice en vez de «no hay trenes»); sin el **mismo tren repetido** (Renfe publica
  algunos como C1 y como Regional); distancia a pie a la estación de origen y marca «en vivo».
- **Cerca**: se recalcula al activar o desactivar operadores; primero la más cercana de cada operador; texto sin
  «buses». Las estaciones de tren se dibujan por encima de las paradas de autobús (en Intxaurrondo una de Dbus tapaba
  la de Renfe).
- **Mis líneas**: un control por cosa (con todas ocultas, tocar el panel las muestra; «Ver todo» solo si hay alguna a
  la vista); se pliega al tocar el mapa; en escritorio no ocupa todo el ancho; destino menos cortado. Con ubicación,
  los vehículos de tus líneas esperan a saber cuáles vienen a ti (antes se veían todos un momento).
- Créditos ya no tapan la bienvenida; el contador cuenta los trenes nada más cargarlos; en escritorio la fila de
  operadores no queda bajo el panel de Líneas; los recorridos sin camino se reintentan al minuto (menos 404).

## [0.36.0] · 5/12/2026 · Cerca con todos los operadores y estaciones en una marca
- **Cerca con todos los operadores activos**: las paradas a menos de 1 km (si hay menos de 3, las 3 más cercanas),
  primero la más cercana de cada operador, cada una con lo que falta por línea. Antes solo Dbus: en Irun proponía
  paradas Dbus a 9,8 km; ahora la estación de Renfe a 20 m y los urbanos de Irun. Con tu ubicación, la lista sale
  al abrir la pestaña.
- **Estaciones en una sola marca**: los andenes de Euskotren y Renfe (y las paradas de Lurraldebus con el mismo
  nombre a menos de 120 m) son una marca cuya tarjeta da los dos sentidos. En Amara, la marca de encima escondía los
  trenes hacia Pasaia.

## [0.35.0] · 5/12/2026 · «¿De dónde a dónde?», panel de tus líneas y fallos del tester
- **«¿De dónde a dónde?»** en Líneas para Euskotren, Renfe y Lurraldebus: origen (la estación más cercana por
  defecto) y destino, y salen los próximos viajes **directos** con línea, salida → llegada, duración y cuánto falta.
  De Intxaurrondo a Bentaberri: T1, T0, E1… sin saber qué línea «va». API `/api/v1/estaciones` y `/api/v1/directos`.
- **Panel «Mis líneas»** en vez de píldoras en fila: plegado dice lo próximo de todas tus líneas; desplegado, la
  lista vertical. **«Ver todo»** aparta tus líneas (siguen guardadas) y el mapa lo enseña todo.
- **Sin líneas a la vista, el mapa vuelve a enseñarlo todo**: antes, con las favoritas ocultas o líneas abiertas
  recordadas, las paradas de todos los operadores y los vehículos del resto no volvían.
- Fallos del tester independiente: una favorita oculta volvía oculta al marcarla otra vez; el panel tapaba
  «Usar mi ubicación» en Cerca (una regla CSS quedó rota al retirar un bloque: prueba nueva que comprueba el CSS);
  el botón «Líneas Dbus» abría un selector vacío con error (retirado); los créditos del mapa tapaban la hoja (en el
  móvil, arriba); «autobúses», «1 LÍNEAS», «1.6 km»; el contador cuenta también los trenes; el botón «N» pasa a
  «Ver toda la zona»; la pestaña de operador sigue a la línea abierta; al buscar «28» salen antes las líneas que las
  calles con un 28; próximas como «3 min · 33 min».

## [0.34.0] · 4/12/2026 · Los dos sentidos se distinguen
- **Dos tonos de la misma línea**, uno por sentido (el color de la línea y el mismo aclarado), en el recorrido, el
  halo del autobús, la marca de la parada y la muestra de la píldora: se sigue reconociendo la línea.
- **Flechas** sobre el recorrido hacia tu parada y **destino bajo el autobús** («→ Antiguo»), que se mueve con él.
- Si tus dos paradas están a menos de 80 m (las dos aceras), **una sola marca con las dos filas**: antes una tapaba
  a la otra. Caso de partida: la 33 en Zarategi 71 y 80, desde Baratxategi.

## [0.33.1] · 4/12/2026 · El bus que aún hace su viaje anterior
- Si el viaje que llega a tu parada aún no ha empezado, el autobús es el que hace el **viaje anterior del mismo coche**
  (Dbus codifica el coche en el `trip_id`): se le muestra y su recorrido sigue hasta la cabecera y, tras la vuelta,
  hasta tu parada. Antes ese sentido se quedaba sin autobús ni recorrido (la 29 en los dos sentidos, la 9 hacia
  Okendo en Zarategi, que aparecía y desaparecía según el autobús empezaba el viaje). `/api/v1/tramo` admite `desde`.

## [0.33.0] · 3/12/2026 · Por el recorrido, en los dos sentidos
- **El recorrido del bus a tu parada sigue el trazado de su viaje**: lo calcula el servidor (`/api/v1/tramo`)
  situando las paradas en orden sobre el trazado, así que en las líneas que pasan dos veces por la misma calle ya no
  se engancha al paso equivocado. Manda la posición del vehículo (la dibujada, no el GPS de hace 2 min); la hora solo
  desempata. Sin recorrido fiable no se dibuja nada (nunca una línea recta).
- **Los dos sentidos** de cada línea: en cada uno, tu parada más cercana, el vehículo que llega a ella, su recorrido y
  lo que falta. El sentido se deduce del orden de paso por las estaciones (por nombre: Euskotren publica un andén por
  sentido), y los destinos del mismo sentido se juntan (la E1 en Anoeta: Bilbao y Zumaia por un lado, Pasaia por otro).
- En el mapa, de cada línea tuya **solo esos vehículos**; ⤢ muestra el recorrido completo en los dos sentidos, todas
  sus paradas y todos sus vehículos. × oculta una favorita del mapa sin quitarla de favoritas («Mostrar ocultas»).
- **Líneas, ficha más sencilla**: «Cerca de ti» en los dos sentidos, «Ver en el mapa» y, plegados, «Todas las paradas y
  recorrido» (con «Ver recorrido completo en el mapa») y «Horarios de hoy».
- **Autobuses que ya no se cruzan**: el icono gira con la calle donde se dibuja (posición estimada), también cuando
  las burbujas lo rehacen; antes podía quedarse con el rumbo del GPS tras una curva.
- **Se recuerda en el navegador**: líneas abiertas, modo de cada una, ocultas (12 h), operador de Líneas y la última
  vista del mapa; se pide almacenamiento persistente. Las favoritas ya se guardaban, pero cada dirección web es otro
  almacén: al pasar de la IP a `transporte.andersein.com` hay que volver a marcarlas.

## [0.32.1] · 3/12/2026 · https en marcha
- **https en marcha** en `https://transporte.andersein.com` (túnel propio): el navegador da la ubicación real.
  Comprobado en el iPhone simulado con ubicación concedida.
- El recorrido de tu bus a tu parada solo se dibuja si llega en 15 min o menos: la E1 a 22 min cruzaba media ciudad.
- Nuevo riesgo Q15: la Raspberry arranca sin límites de memoria (`cgroup_disable=memory`); todos los `mem_limit` se
  ignoran.

## [0.32.0] · 3/12/2026 · Tu bus hasta tu parada, al estilo Uber
- De cada línea tuya, el **autobús o tren que llega antes a tu parada** se dibuja destacado (con su icono aunque los
  demás vayan en burbujas) y, desde él hasta tu parada, **su recorrido**; el tiempo, el de la píldora y la parada.
- Se identifica por el viaje: la API de líneas da ahora el `viaje` de cada próxima salida y la de trenes el `viaje`
  de cada tren (Renfe da el número de tren como id). Dbus ya lo daba (`viaje_id`). Con pruebas.
- Al abrir, el mapa encuadra una vez tu ubicación, tu parada y tu bus (salvo que ya lo hayas movido).
- Corregido: al llegar la ubicación, una respuesta calculada sin ella podía dar por «tu parada» la cabecera.

## [0.31.0] · 3/12/2026 · Preparado para https con Cloudflare Tunnel
- Servicio **`tunel`** (cloudflared 2026.11.2 fijado por digest, perfil `tunel`): túnel propio del proyecto hacia
  `dbus-mapa`, sin puertos abiertos, solo lectura, sin capacidades, token como secreto. Arranca cuando existe el
  token; alta paso a paso en `docs/calidad/operacion.md`.
- **Límites del mapa** para publicarlo: por persona (IP real tras Cloudflare) 600 peticiones/min con ráfaga de 300,
  20/min para el planificador; 48 a la vez en total. 429 con `Retry-After` o 503, con pruebas.

## [0.30.0] · 3/12/2026 · El mapa enseña tus líneas
- **Con favoritas, el mapa solo enseña sus autobuses y trenes**; lo demás, si abres una línea desde «Líneas» («Ver sus
  autobuses en el mapa» la suma, con su recorrido; × la quita). Las burbujas de paradas se ocultan hasta acercarse
  (zoom 16), porque parecían autobuses.
- Cada línea en el mapa: **tu parada más cercana y lo que falta**, en la píldora («2 min · Madrid 5 → Boulevard · 285
  m») y resaltada sobre el mapa. Tocarla lleva a la parada y abre su tarjeta.
- **Ubicación desde el arranque** (se da por concedida). El navegador solo la da en https o localhost: hasta tener
  https, `?yo=lat,lon` hace de ubicación.
- **Líneas**: el buscador funciona con una línea abierta y busca en todos los operadores; la ficha empieza por
  «Cerca de ti» (tu parada en cada sentido y lo que falta).
- Fuera: el bloque de favoritas de «Cerca» y la campana de avisos de la v0.29.0.

## [0.29.0] · 3/12/2026 · Favoritas que se entienden, avisos y enlace para compartir
- **Píldoras de favoritas explicadas**: «3 min → Intxaurrondo Sur · en Askatasuna 15 · 1.5 km» (desde tu parada más
  cercana) o «sale de Boulevard 15» (desde la cabecera, sin ubicación). Antes solo decía «29 · 4 min» y no se sabía de
  dónde salía. Sin ubicación, una píldora «📍 Tu parada» la pide.
- **Avísame**: campana en cada favorita de Cerca. Avisa una vez cuando al bus o tren le faltan 5 min para esa parada
  (hora prevista con tiempo real), con notificación del sistema si el navegador la permite (https o localhost) y, si
  no, aviso dentro de la app y vibración. **Solo con la app abierta**; caduca a las 3 h.
- **Compartir favoritas** con un enlace (`?favoritas=dbus:28,euskotren:E1`, sin cuentas): al abrirlo en otro móvil se
  añaden (validadas, como mucho 12) y el enlace se limpia de la barra.

## [0.28.1] · 2/12/2026 · Favoritas: solo sentidos que pasan cerca
- Con ubicación, en las favoritas solo salen los sentidos con una parada a menos de 2 km (si ninguno, el más
  cercano). En producción la E1 proponía «Hacia Ermua» desde Eibar, a 42 km, a quien estaba en Amara. Con prueba de
  regresión.

## [0.28.0] · 2/12/2026 · Favoritas en el mapa y en Cerca
- **Mapa**: fila de favoritas flotando sobre el mapa con lo que falta para la próxima salida (negrita si es tiempo
  real); un toque dibuja su recorrido en el sentido que antes sale.
- **Cerca**: bloque «Tus líneas» con, en cada sentido (hasta 3), la **parada más cercana** a tu ubicación o al punto
  elegido, su distancia y las dos próximas salidas; sin ubicación, desde la cabecera. Un toque abre la tarjeta de esa
  parada. Las líneas sin servicio hoy siguen apareciendo, marcadas.
- API: `GET /api/v1/favoritas?l=operador:linea&lat=&lon=` (hasta 12 líneas, lat y lon juntas o ninguna; nunca
  propone la última parada, donde no se sube). Se refresca cada 30 s.

## [0.27.0] · 2/12/2026 · Pestañas Mapa · Líneas · Cerca y diseño nuevo
- **Barra de pestañas** abajo en el móvil (arriba en el escritorio): **Mapa**, **Líneas** y **Cerca**.
- **Líneas**: se «entra» en un operador (Dbus, Lurraldebus, Euskotren, Renfe, urbanos) y se ven sus líneas con sus
  destinos, un buscador, **favoritas** (en el propio móvil) y, al tocar una, su ficha: sentido, paradas en orden con las
  **dos próximas salidas** de cada una (prevista en tiempo real donde la hay), **horario de hoy** desde la cabecera y
  **«Ver el recorrido en el mapa»** (por encima del resto, que se atenúa; en Dbus, solo los autobuses de esa línea).
- API nueva del planificador: `GET /api/v1/lineas?grupo=` y `GET /api/v1/linea?operador=&linea=` (404 si no existe;
  recorrido aligerado a 400 puntos como máximo), servidas por el mapa en `/api/plan/lineas` y `/api/plan/linea`.
- **Diseño de app de movilidad**: azul de Gipuzkoa (#004a91), cabecera con marca propia «Gipuzkoa en tiempo real»
  (el logo de la Diputación no se usa sin su permiso), controles circulares blancos, píldoras y hojas redondeadas.

## [0.26.1] · 2/12/2026 · Corrección del fondo propio
- La primera generación falló en la Raspberry: el temporal `.gipuzkoa.pmtiles.tmp` no acaba en `.pmtiles` y Planetiler
  deduce el formato por la extensión. Ahora `.gipuzkoa.tmp.pmtiles`, con prueba de regresión. Si falla, se reintenta
  en una hora (antes, al día siguiente). Mientras tanto el mapa usó OpenFreeMap, como estaba previsto.

## [0.26.0] · 2/12/2026 · Fondo de mapa propio, actualizado cada semana
- Nuevo servicio **`fondo-mapa`**: cada semana genera con Planetiler el mapa de Gipuzkoa (esquema OpenMapTiles, el del
  estilo «color») desde el extracto de OpenStreetMap de Geofabrik, en un único fichero PMTiles (~22 MB, < 2 min).
- El mapa lo sirve en `/fondo/gipuzkoa.pmtiles` **por trozos** (HTTP Range, máximo 16 MB por trozo, solo ese
  fichero) y el frontal lo lee con la librería oficial de PMTiles. Si aún no existe, sigue con OpenFreeMap.
- Quedan en OpenFreeMap solo las tipografías y los iconos del estilo (ficheros fijos).

## [0.25.0] · 2/12/2026 · Fondo de mapa sin comercios
- Fondo **vectorial de OpenFreeMap** (OpenStreetMap actualizado, sin clave ni límites) con el estilo «color»
  (Liberty) y **sin la capa de comercios y locales**, que en OpenStreetMap se quedan viejos y despistan. Si no carga,
  vuelve el de OpenStreetMap. `?fondo=claro|color|osm` para comparar.
- Corregido: con un fondo que no declara zoom máximo, el agrupamiento en burbujas impedía arrancar la app; el mapa lo
  declara ahora (19).
- CARTO, que se probó primero, exige ahora clave de pago.

## [0.24.0] · 2/12/2026 · Burbujas y «¿qué sueles coger?»
- **Clustering**: paradas, autobuses y trenes se agrupan en burbujas por operador, con su color y su cuenta; al
  acercarse se abren (paradas y autobuses desde zoom 16, trenes desde 14). Fin de la saturación a media distancia.
- **Una pregunta al entrar** («¿Qué sueles coger?»: Dbus, Lurraldebus, Euskotren, Renfe, Urbanos; varios a la vez o
  «Ver todo»). Se recuerda en el navegador y encuadra el mapa en lo elegido.
- **Fila de operadores arriba**: un toque para ver u ocultar cada uno; con Dbus activo, «Líneas Dbus» abre su selector.
  Sustituye al panel de capas y a la fila de líneas.
- Menos ruido: recorridos solo de las líneas elegidas, sin etiquetas «hace X min» ni estelas punteadas.
- Leaflet y Leaflet.markercluster con su hash de integridad (SRI).

## [0.23.0] · 2/12/2026 · Trenes en el mapa
- **Renfe** con su GPS (última posición de cada tren en 10 min) y **Euskotren** con su posición estimada: horas de
  paso previstas (horario + retraso real) e interpolación por el trazado de la vía; parado en la estación, en ella.
- Nuevo `/api/v1/vehiculos` en el planificador (calculado en su refresco de 30 s) y capa de trenes en el mapa: placa
  con la línea en el color del operador; al tocarla, destino, puntualidad, próxima estación y de dónde sale la posición.
- Con datos reales del 2/12: 12 trenes de Renfe con GPS (todos cruzados con su viaje) y 13 de Euskotren estimados,
  todos con retraso real.

## [0.22.0] · 2/12/2026 · Mapa más sencillo
- Iconos de **Dbus** (verde y azul) y **Lurraldebus** (verde y blanco) con sus colores de marca, planos, sin degradado.
- Tarjeta de parada **solo con previsiones**: sin distancia del bus.
- **Planificador aparcado**: fuera la pestaña Planifica y la barra inferior de maqueta (Horario, Tickets…). El código
  se conserva.
- Autobuses en su **última posición GPS** sobre el recorrido (la estimación animada queda como opción) y refresco cada
  15 s en lugar de 5 s.
- Plan maestro: alcance actual e ideas de producto por probar (preferencias al entrar, destino, recorridos).

## [0.21.0] · 2/12/2026 · Cuarentena que distingue los fallos de la fuente
- Cada captura en cuarentena guarda su **origen**: `fuente` (lo publicado no es protobuf decodificable) o
  `revisar`. Solo lo segundo pone el recolector en rojo; lo primero se conserva y sale en el resumen diario.
- Nueva orden `python -m plataforma buzon` para listar la cuarentena y dar capturas por revisadas con una nota
  (pasan a `revisadas/`, nunca se borran).
- Origen del cambio: Euskotren publicó 7 ficheros inválidos la noche del 1/12 y el recolector quedó en rojo.

## [0.20.0] · 2/12/2026 · Mapa con las paradas de todos los operadores
- **Nuevo enfoque**: una sola plataforma de transporte de Gipuzkoa, pensada para el móvil (ver el plan maestro).
- **API del planificador**: `/api/v1/paradas` (las 2.547 paradas de hoy, 50 KB comprimidas) y `/api/v1/parada?id=`
  (lo que falta para cada línea en una parada de cualquier operador, con hora prevista si hay tiempo real).
- **Mapa**: paradas de Dbus (verde y azul), Lurraldebus (verde y blanco), Euskotren (azul), Renfe (rojo) y urbanos
  (naranja); autobús en círculo, tren en cuadrado. Puntos en canvas a media distancia e iconos solo en pantalla de
  cerca, para ir fluido en el móvil. Botón de capas para ocultar operadores.
- **Tarjeta de parada en el móvil** como hoja que sube desde abajo (no tapa los controles); en escritorio, ventana.
- El enlace `?parada=` acepta cualquier operador (`?parada=renfe-cercanias:11511`) y ya no lo pisa el encuadre inicial.

## [0.19.0] · 1/12/2026 · Bus parado en cabecera con la salida habitual de su línea
- Con el bus ya esperando en su cabecera, la previsión no solo impide que salga antes de su hora: tampoco antes de
  lo que esa línea suele salir tarde en esa cabecera (la `base` aprendida en v0.18.0). Mapa, feed y evaluación
  diaria usan la misma regla. Con 7 días (sin el día evaluado): 1:19 → 1:17 de error en cabecera, 52 % → 53 % a
  ≤ 1 min. Mejora pequeña; el error en cabecera sigue siendo el mayor y es el siguiente frente.
- Desde esta versión los cambios se fusionan y despliegan con `gh` (PR y CI obligatoria, sin cambios en la
  protección de `main`).

## [0.18.0] · 1/12/2026 · Espera real en cabeceras y todas las paradas en el mapa
- **Espera en cabecera aprendida por línea y cabecera** (`cabeceras.py`): `retraso de salida = max(base, retraso
  de llegada − (colchón − vuelta))`. Ajustada cada noche por el análisis diario (`cabeceras.json`) y usada por el
  mapa y el feed para los viajes que aún no han salido. Con 7 días y dejando fuera el día evaluado, la salida de
  cabecera se prevé con 0:39 de error frente a 0:43 de la regla fija (81 % frente a 77 % a ≤ 1 min).
- **Corregido: faltaban paradas en el mapa** (línea 8: Zarategi 8 y Gaztelu; también 24, B2, 33, 45 y B9). El
  trazado tomaba las paradas del primer viaje del fichero, a veces una variante corta, y solo se dibujaba el
  trazado principal. Ahora cada trazado usa su variante más común y el mapa dibuja las paradas de todas las
  variantes: las 540 paradas con horario de las 38 líneas.

## [0.17.0] · 1/12/2026 · Cada viaje con sus propias paradas
- **Corregido**: varios viajes comparten trazado con paradas distintas (variantes) y se usaban las paradas de uno
  solo. El horario de 4.861 de 34.308 viajes de Dbus (14 %) «no encajaba» y se quedaban sin previsión, también al
  salir de cabecera (detectado en la línea 8 desde Boulevard). Ahora cada viaje usa las paradas de su horario sobre
  su trazado; si alguna queda a más de 80 m del trazado, no se inventa su posición.
- Con los mismos 2 días: viajes fuera de 683 a 3, previsiones evaluadas +12 %, error de la previsión por GPS
  1:14 → 1:13 y viajes sin salir previstos +33 %.
- El modelo de tramos pasa a la versión 2 (tramos por par de paradas, comunes a todas las variantes); un modelo de
  la versión 1 se descarta y se usa el horario hasta que el análisis diario genera el nuevo.

## [0.16.0] · 1/12/2026 · Parada sencilla: solo lo que falta
- **Paradas con el símbolo de parada de autobús** (círculo negro con un bus), una sola vez aunque pasen varias
  líneas; con el mapa alejado, un punto.
- **Al tocar una parada**: «Parada 135 · Mariaren Bihotza» y, por línea y destino, **cuánto falta**, ordenado. Si el
  bus ya viene, también a qué distancia. Sin número de bus, ritmo, margen ni horario: el cliente solo quiere saber
  cuánto le falta. Lo que solo tiene horario se muestra igual, en gris.
- **Enlace directo a una parada** (`?parada=135`): abre el mapa en ella con la tarjeta desplegada. Sirve para un QR
  en la marquesina.

## [0.15.0] · 1/12/2026 · Calidad y vigilancia del feed GTFS-RT
- **Validador del feed publicado** (`plataforma/tiempo_real/calidad_feed.py`): valida los bytes tal cual salen,
  con un decodificador distinto del codificador, según las reglas del validador de MobilityData (E001–E025, W001,
  W008) y comprobaciones propias (viajes o entidades repetidos, incertidumbre negativa).
- **`/gtfs-rt/estado.json`** en el mapa: buses en ruta, cuántos publica el feed (cobertura), por qué faltan los
  demás, viajes sin salir y resultado de la validación.
- **El vigilante avisa al móvil** si el feed no responde, deja de actualizarse más de 3 min, no cumple GTFS-RT o
  publica menos del 75 % de los buses en ruta (con ≥ 10 buses); el resumen diario incluye el estado del feed.
- **Corregido**: un viaje podía salir dos veces en el feed cuando Dbus cambia de bus y el sustituido sigue
  anunciándolo (detectado por el validador en el feed real). Manda el GPS más reciente, también para heredar el
  retraso al viaje siguiente.

## [0.14.0] · 1/12/2026 · Viajes que aún no han salido: retraso del viaje anterior del mismo coche
- **Cadena de coches** deducida del `trip_id` de Dbus (no publica `block_id`): el mismo autobús hace el viaje
  siguiente en el 98,6 % de los casos reales.
- **Retraso heredado** para los viajes que salen en la próxima hora: `max(0, retraso del anterior − (colchón −
  60 s))`. Error medio en sus paradas 1:35 frente a 1:52 del horario (0:50 frente a 1:47 a menos de 3 min).
- Lo publican el **feed GTFS-RT**, la **parada del mapa** («lo hará el bus X») y las horas previstas del
  **planificador**. Margen de confianza propio («viaje siguiente»), con 79,7 % de cobertura comprobada.
- El **análisis diario** lo evalúa y calibra cada día, y avisa si la cadena deja de encajar.
- Calidad: pruebas del feed del mapa con el esquema oficial, mínimo de pruebas en CI subido a 132.
- Nueva orden `python -m operadores.dbus evaluar-viaje-anterior`.

## [0.13.1] · 1/12/2026 · Industrialización (PR #1 y #4)
- CI obligatoria y `main` protegida; usuarios de PostgreSQL por servicio sin superusuario; capturas guardadas en
  disco hasta persistirlas, con cuarentena; validación de entradas de la API y del GTFS-RT; preparación de copias
  externas cifradas. Detalle y pendientes en [docs/calidad/README.md](docs/calidad/README.md).

## [0.13.0] · 1/12/2026 · Feed GTFS-RT con nuestras previsiones (nuevo enfoque)
- **Nuevo enfoque**: ser el motor de predicción de los buses, no otra app planificadora (ver el plan maestro). El
  planificador queda congelado.
- **Feed GTFS-RT TripUpdates** con nuestra previsión (`/gtfs-rt/trip-updates.pb` y `.json` en el mapa de Dbus):
  hora prevista en cada parada que le queda a cada bus, retraso en segundos e **incertidumbre** sacada del margen
  calibrado. Codificador protobuf propio; validado con `gtfs-realtime-bindings`, la librería oficial de Google.

## [0.12.0] · 1/12/2026 · Opciones como las elegiría una persona
- Comparado con Google Maps (Gros → Bentaberri): encontrábamos su misma opción pero enseñábamos antes una con dos
  transbordos que llegaba 4 min antes. Ahora se ordena por **coste humano** (llegada + 5 min por transbordo + 3 min
  por tramo de una sola parada) y un transbordo extra solo se propone si ahorra 5 min. Resultado: misma primera
  opción que Google (bus 33, 12:10 → 12:36 frente a 12:08 → 12:35), con hora prevista.
- Etiquetas «la más directa» / «la más rápida» y **paradas intermedias** con su hora en cada tramo.

## [0.11.0] · 1/12/2026 · Buscar cualquier sitio de Gipuzkoa
- **Callejero propio desde OpenStreetMap** (extracto de Geofabrik, en la Raspberry, renovado cada semana): 6.734
  calles, 5.596 municipios/barrios/lugares y 2.006 lugares de interés, con municipio por límites reales. Se busca
  junto con paradas y estaciones: «benta berri», «Easo 20», «La Concha», «Garbera»…
- **Tramos dibujados por la calle** con los trazados de las líneas.
- **Planifica en el móvil** y sin versiones viejas del mapa en la caché del navegador.

## [0.10.0] · 1/12/2026 · Planificador como servicio y en el mapa
- **Servicio `planificador`** (puerto 8004): construye solo la red de hoy y mañana (y la rehace si llega un horario
  nuevo), refresca las horas previstas cada 30 s y ofrece `/api/v1/lugares` y `/api/v1/planificar`.
- **Pestaña «Planifica» en el mapa**: buscador de lugares, mi ubicación, hora, resultados que distinguen previsto de
  programado y el itinerario dibujado. Enlaces que abren un viaje: `?desde=Gros&hasta=Tolosa`.
- En vivo: Dbus 46 «11:23 (programado 11:24)», Dbus 29 en hora por GPS, C1 en hora por Renfe.

## [0.9.0] · 1/12/2026 · Horas previstas en el planificador
- **Planificador con horas previstas** (`planificar --tiempo-real`): Dbus con nuestro modelo por GPS, Renfe y
  Euskotren con su tiempo real; cada tramo indica si su hora es prevista o programada y la diferencia. Probado en
  vivo: C1 Gros → Tolosa +1 min (Renfe); 90 viajes de Dbus, 107 de Euskotren y 10 de Renfe con hora prevista.
- **Festivos y días especiales deducidos del horario**: 8/12, 25/12 y 1/1 festivos; 24 y 31/12 servicio reducido.
  Los usan el modelo de tramos y las evaluaciones.

## [0.8.0] · 1/12/2026 · Red multimodal y planificador
- Red de un día con los **21 operadores** de Gipuzkoa (2.546 paradas, 8.264 viajes, 28.248 transbordos a pie).
- **Planificador RAPTOR**: opción más rápida y de menos transbordos, ~0,03 s por consulta.
- **Paradas con nombre claro, municipio y lugares**; buscador sin tildes en euskera y castellano.
- Alternativas razonables; nunca dos tramos andando seguidos.
- **Plan maestro** con Gantt hasta el lanzamiento.

## [0.7.0] · 1/12/2026 · Margen de confianza y análisis diario
- **Margen de confianza** «4–7 min» calibrado con el histórico: la llegada cae dentro el 79 % (objetivo 80 %).
- **Análisis diario** a las 04:30: evaluaciones, nueva calibración, métricas día a día y resumen al móvil.
- Documentación de los modelos en `docs/modelos/`.

## [0.6.0] · 30/11/2026 · Mapa en vivo y simulación
- Mapa de Dbus en vivo desde PostgreSQL (todas las líneas) y **simulación** de una mañana real con marcador.
- El bus se dibuja **donde está ahora** (recupera 1:46 de retraso de publicación), nunca retrocede y **avanza por
  su recorrido**: 144 m de error mediano frente a 630 m dejándolo quieto.

## [0.5.0] · 30/11/2026 · Evaluación de previsiones
- Backtesting de la llegada: **retraso medido por GPS 1:14 de error medio frente a 2:40 de Dbus**.
- Diagnóstico completo de los datos (`docs/diagnostico-datos.md`).
- Corrección: las previsiones de un mismo viaje en días distintos ya no se pierden.

## [0.4.0] · 30/11/2026 · Operación segura
- **Copias diarias verificadas** (se restauran y se cuentan), panel `/panel` y **vigilante con avisos al móvil**.

## [0.3.0] · 28/11/2026 · Arquitectura por operador
- `plataforma/` común y una carpeta por operador en `operadores/` (screaming architecture).

## [0.2.0] · 27/11/2026 · Recogida multimodal en la Raspberry
- Recolectores de 13 operadores, PostgreSQL, API FastAPI y despliegue en Raspberry Pi.

## [0.1.0] · 27/11/2026 · Piloto Dbus
- Captura y análisis de los datos de Dbus, primer mapa con estimación de posición.
