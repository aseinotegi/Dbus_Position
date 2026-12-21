# Garaiz: todo el transporte público de Gipuzkoa, en una sola aplicación

**Enlace:** https://gipuzkoa.garaiz.eus · **Categoría:** General · **Autor:** Ander Sein Otegui

*Borrador. Lo que va entre [corchetes] lo decide o confirma el autor.*

## 1. El problema y la solución

Moverse en transporte público por Gipuzkoa obliga a saltar entre aplicaciones y webs. Una sirve para Dbus, otra para Lurraldebus, otra para el tren y otra para la bici. Y ninguna responde bien a la pregunta de quien está en casa: ¿salgo ya hacia la parada, y por dónde voy?

Garaiz reúne en un solo mapa los autobuses urbanos e interurbanos, Euskotren, Renfe Cercanías y la bici pública dBizi. Enseña dónde está cada vehículo, cuándo llega a cada parada y sus horarios. Y planifica viajes de puerta a puerta que combinan operadores. Es gratuita, sin cuentas ni anuncios. **No es una aplicación oficial.** Es un proyecto independiente, hecho por una persona.

## 2. Datos abiertos que utiliza

- **Moveuskadi (Open Data Euskadi, CC BY 4.0).** Horarios, paradas y trazados de los 21 conjuntos de horarios de Gipuzkoa. Tiempo real de los autobuses de Dbus (posición y retraso, con unos dos minutos de demora) y de Euskotren.
- **Renfe Data (CC BY 4.0).** Posición, retrasos y avisos de Cercanías.
- **OpenStreetMap (ODbL).** Calles, vías y bidegorris, para medir los paseos y dibujar el mapa.
- **dBizi.** Estado público de sus estaciones. [DIRECTOR: la fuente no declara licencia; confirmarla antes de presentar.]

Lurraldebus y los autobuses urbanos solo publican horarios. La aplicación lo dice en cada hora con «en directo», «con retraso», «adelantado» u «horario».

## 3. Qué aporta sobre los datos

**La posición estimada de cada autobús.** El último GPS de Dbus llega con dos minutos de retraso. Dibujarlo tal cual daba 622 metros de error mediano. La posición estimada da 135 metros (3,9 millones de instantes medidos).

**La hora de llegada prevista**, aprendida del histórico de cada línea. En 8 de cada 10 llegadas de Dbus acierta con dos minutos o menos de error. Es el 82 % de la medición del 18/12/2026, sobre unas 300.000 llegadas. La mitad de las veces el error es de menos de 50 segundos.

**El planificador «Ir».** Calcula viajes que combinan autobús, tren y paseo entre todos los operadores, con el tiempo real donde existe. Ofrece hasta tres opciones distintas: la mejor ruta, una que llega antes, una que sale ya o una desde más cerca. Quien quiere otra cosa elige con un toque menos transbordos, menos distancia a pie o llegada más temprano. Se puede salir ahora, a una hora o llegar antes de una hora. Cuenta el tiempo real de bajar y subir a las estaciones del Topo. Y evita mandar a nadie lejos a coger un autobús cuando hay otro cerca.

Las reglas se ajustaron con viajes reales del autor comparados con Google Maps. En 29 de 30, la opción principal de Maps aparece entre las de Garaiz. Además, se contrasta con un segundo planificador de código abierto (MOTIS) sobre 404 viajes de las nueve comarcas, para encontrar fallos propios.

**Los festivos.** Varios operadores no marcan en sus horarios los días de fiesta. Garaiz aplica entonces el horario de domingo y lo avisa en pantalla como estimación, para no enseñar en Navidad autobuses que no van a pasar.

Cada noche se mide el error contra las llegadas reales, y lo que no mejora se descarta. Euskotren no publica la posición de sus trenes. Se calcula con su horario y se marca como estimación.

## 4. Valor público

- **Transparencia.** Cada dato dice de dónde viene, su licencia y si es directo, estimado u horario.
- **Idiomas y accesibilidad.** Euskera, castellano e inglés con las mismas funciones. Texto grande y uso con teclado. El análisis automático de accesibilidad no da fallos. Faltan las pruebas con lectores de pantalla.
- **Privacidad.** Sin cuentas ni seguimiento. Dar la ubicación es opcional (se puede escribir un lugar o elegirlo en el mapa) y no se guarda en el servidor.
- **Objetivos de Desarrollo Sostenible.** Metas 11.2 (transporte público accesible) y 16.10 (acceso público a la información).

## 5. Valor económico y escalabilidad

Hoy no tiene ingresos ni anuncios. [DIRECTOR: modelo de negocio y estimación de impacto con cifras públicas citadas.]

Es una plataforma común con una pieza por operador. Como el catálogo de Moveuskadi cubre todo Euskadi, añadir un territorio es añadir sus fuentes.

## 6. Calidad técnica

Cerca de 1.800 pruebas automáticas se ejecutan en cada cambio. El histórico no se borra. Hay una copia diaria verificada. El despliegue nocturno vuelve solo a la versión anterior si algo falla. Funciona en una Raspberry Pi propia y usa estándares abiertos (GTFS, GTFS-RT, SIRI y GBFS).

## 7. Situación actual y límites

Es un prototipo público que usa, de momento, su autor, y se prepara su publicación en App Store y Google Play. Lurraldebus no tiene predicción propia porque no publica tiempo real. Las versiones en euskera e inglés están pendientes de revisión por una persona.

## 8. Uso de inteligencia artificial

**Uso de inteligencia artificial.** Garaiz es un proyecto de autor. La idea, el diseño, las decisiones sobre qué se construye y la validación de cada versión, probada en la calle, son del autor. Como herramienta de apoyo se ha utilizado un asistente de programación con IA (Claude Code, de Anthropic) en la escritura de código, siempre bajo la dirección y supervisión del autor, que revisa y aprueba lo que se publica. La aplicación no incorpora IA generativa; sus previsiones son modelos estadísticos sobre datos abiertos.
