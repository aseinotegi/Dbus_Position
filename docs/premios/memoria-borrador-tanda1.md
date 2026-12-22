# Garaiz: todo el transporte público de Gipuzkoa, en una sola aplicación

**Enlace:** https://gipuzkoa.garaiz.eus · **Categoría:** General · **Autor:** Ander Sein Otegui

*Borrador. Lo que va entre [corchetes] lo confirma el autor antes de presentar.*

Moverse en transporte público por Gipuzkoa obliga a saltar entre aplicaciones y webs. Una sirve para Dbus, otra para Lurraldebus, otra para el tren y otra para la bici. Garaiz nace para resolver ese problema. Reúne toda esa información en una sola aplicación y en un solo mapa, y así conecta toda la red de transporte de Gipuzkoa. Autobuses urbanos e interurbanos, Euskotren, Renfe Cercanías y la bici pública aparecen juntos, y se pueden combinar en un mismo viaje.

Esto es posible gracias a los datos abiertos. Los horarios, las paradas y el tiempo real de los autobuses salen de Moveuskadi, en Open Data Euskadi. Los trenes de Cercanías, de Renfe Data. Con OpenStreetMap se dibuja el mapa con sus calles y sus bidegorris, que son importantes para quien se mueve en bici y para medir los paseos hasta la parada. También se muestran las estaciones de la bici pública dBizi y sus bicis libres. [Confirmar la licencia de los datos de dBizi.]

No todos los operadores publican lo mismo. Lurraldebus, por desgracia, solo publica sus horarios, así que no podemos seguir sus autobuses como hacemos con los de Dbus. Pero al menos sus horarios están integrados, y la aplicación indica siempre si una hora es en directo o de horario.

Lo que más aporta Garaiz es saber dónde está cada autobús y cuándo va a llegar. Hemos creado un algoritmo que estima la posición de cada autobús en cada momento. Aprende de las posiciones reales que publica Dbus. Recogemos unas 38.000 al día, y el 27 de diciembre de 2026 tendremos cerca de 1,2 millones. A este ritmo serán unos 2,5 millones a finales de enero, unos 8 millones a mitad de 2027 y unos 15 millones al terminar el año. En las dos semanas del 9 al 21 de diciembre de 2026 hemos comparado 3,6 millones de previsiones con la hora a la que el autobús pasó de verdad por la parada. La hora de llegada que da Garaiz se equivoca de media 1 minuto y 15 segundos, menos de la mitad que la estimación que publican los datos en tiempo real (2 minutos y 49 segundos). Y acierta con dos minutos o menos 8 de cada 10 veces, frente a 5 de cada 10. Cada noche se vuelve a medir, para que la previsión mejore con el tiempo.

Más datos no llevarán el error a cero. El GPS de los autobuses llega con unos dos minutos de retraso, y el tráfico y los semáforos siempre añaden variación. Pero un año entero de datos enseñará al modelo lo que hoy apenas ha visto, como el verano, las fiestas, el calendario escolar o las obras. Ahí esperamos seguir bajando el error, sobre todo cuando el autobús aún está lejos.

Garaiz también planifica viajes de puerta a puerta. Combina autobús, tren y paseo entre todos los operadores, ofrece varias opciones y permite elegir entre salir ahora, salir a una hora o llegar antes de una hora.

La aplicación está entera en euskera, en castellano y en inglés, con las mismas funciones en los tres idiomas. Se puede usar con texto grande y con el teclado.

Respeta la privacidad. No hace falta registrarse y no se sigue a nadie. Dar la ubicación es opcional, aunque recomendable, porque ayuda mucho a encontrar las paradas y los viajes más cercanos. Se usa solo para responder a cada consulta y nunca se guarda en el servidor. Las preferencias se quedan en el propio teléfono.

Hoy Garaiz no tiene ingresos ni anuncios. Es una plataforma creada con la intención de mejorar el transporte público en Euskadi, empezando por Gipuzkoa. Como los datos de Moveuskadi cubren todo Euskadi, es fácil llevarla a otros municipios y a otros territorios.

Es un prototipo público que de momento funciona en la web, y se está preparando su publicación en App Store y Google Play. Es un proyecto personal, pensado para mejorar el transporte público, y no hay ninguna empresa ni entidad detrás. Con el apoyo del Gobierno Vasco, si lo considera un proyecto interesante, se podría impulsar mucho más.

**Uso de inteligencia artificial.** Garaiz es un proyecto de autor. La idea, el diseño, las decisiones y la validación de cada versión, probada en la calle, son del autor. Como herramienta de apoyo se ha utilizado un asistente de programación con IA, siempre bajo su dirección y supervisión.
