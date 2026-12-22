# Bus, tren y bici de Gipuzkoa, en tiempo real

**Descripción del proyecto** · Premios a las mejores reutilizaciones de datos abiertos de Euskadi de 2026

**Ander Sein Otegui** · gipuzkoa.garaiz.eus · Diciembre de 2026

*Texto final del director (22/12/2026), copiado tal cual del documento que se presenta.*

## El problema

Gipuzkoa tiene mucho transporte público, y muy bueno. Pero Dbus, Lurraldebus, Euskotren, Renfe, los autobuses urbanos y la bici pública tienen cada uno su propia aplicación o su propia web. Quien se mueve tiene que saltar de una a otra, y a menudo no sabe si le conviene el autobús, el tren o una combinación de los dos.

## La propuesta

Garaiz reúne toda esa red en una sola aplicación y en un solo mapa, y permite combinar todos los operadores en un mismo viaje.

En el mapa se ve cada autobús en movimiento, cuántas paradas le faltan y cómo se acerca a la tuya. En Líneas se consultan el recorrido, las paradas, los vehículos en circulación y los horarios de cualquier día de cualquier línea, y se guardan las favoritas.

La pestaña Ir es la que más aporta. Se indica el origen y el destino y se elige entre salir ahora, salir a una hora o llegar antes de una hora, cualquier día. Garaiz busca las mejores rutas de puerta a puerta y combina autobús, tren y tramos a pie.

El mapa muestra también los bidegorris de Gipuzkoa y las estaciones de dBizi con sus bicis libres.

## Datos abiertos

Todo esto es posible gracias a los datos abiertos. Los horarios, las paradas y el tiempo real de los autobuses salen de Moveuskadi, en Open Data Euskadi. Los trenes de Cercanías, de Renfe Data. El mapa y los bidegorris, de OpenStreetMap. Las bicis, de dBizi.

No todos los operadores publican lo mismo, y Garaiz indica siempre si una hora es en directo o de horario. Euskotren publica sus propias previsiones en tiempo real y las integramos tal cual. Lurraldebus solo publica sus horarios, y eso es lo que mostramos.

## Dónde está el autobús y cuándo llega

Donde más hemos trabajado es en Dbus. Hemos creado un algoritmo que estima la posición de cada autobús en cada momento. Aprende de las posiciones reales que publica Dbus, unas 38.000 al día. A finales de diciembre de 2026 serán cerca de 1,2 millones, y a este ritmo unos 15 millones al terminar 2027.

Del 9 al 21 de diciembre de 2026 hemos comparado 3,6 millones de previsiones con la hora a la que el autobús pasó de verdad por la parada. La hora que da Garaiz se equivoca de media 1 minuto y 15 segundos, menos de la mitad que la estimación que publican los datos en tiempo real (2 minutos y 49 segundos). Y acierta con dos minutos o menos 8 de cada 10 veces, frente a 5 de cada 10. Cada noche se vuelve a medir.

Más datos no llevarán el error a cero. Pero un año entero enseñará al modelo lo que hoy apenas ha visto, como el verano, las fiestas o las obras.

Con los trenes de Renfe Cercanías hacemos lo mismo, a partir de su GPS. En una primera medición, con 33.891 llegadas a estaciones de Gipuzkoa entre el 27 de noviembre y el 16 de diciembre de 2026, una previsión propia hecha diez minutos antes acierta con dos minutos o menos el 82 % de las veces. La hora programada, el 54 %. Lo mismo podremos hacer con Lurraldebus el día que publique su tiempo real.

## Idiomas, accesibilidad y privacidad

La aplicación está entera en euskera, en castellano y en inglés, con las mismas funciones. Se puede usar con texto grande y con el teclado.

No hace falta registrarse y no se sigue a nadie. Dar la ubicación es opcional. Se usa solo para responder a cada consulta y nunca se guarda en el servidor. Las preferencias y los favoritos se quedan en el propio teléfono.

## Estado actual y futuro

Garaiz es un proyecto personal, sin empresa ni entidad detrás, y sin ingresos ni anuncios. Hoy funciona en la web como prototipo público, y se prepara su publicación en App Store y Google Play.

Hemos empezado por Gipuzkoa para acotar el proyecto. Los datos de Moveuskadi cubren todo Euskadi, así que llevarlo a otros territorios es un paso natural.

Euskadi ya tiene uno de los mejores sistemas de transporte público del Estado. Con herramientas así puede ser también un referente en Europa. Presentamos Garaiz para que se valore si encaja en lo que Euskadi quiere para su transporte público. Con el apoyo del Gobierno Vasco y de los operadores podría llegar mucho más lejos.

## Uso de inteligencia artificial

Garaiz es un proyecto de autor. La idea, el diseño, las decisiones y la validación de cada versión, probada en la calle, son del autor. Como herramienta de apoyo se ha utilizado un asistente de programación con IA, siempre bajo su dirección y supervisión.
