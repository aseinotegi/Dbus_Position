# Garaiz: todo el transporte público de Gipuzkoa, en una sola aplicación

**Enlace:** https://gipuzkoa.garaiz.eus · **Categoría:** General · **Autor:** Ander Sein Otegui

*Borrador de partida. Lo que va entre [corchetes] lo decide o confirma el autor.*

## 1. El problema y la solución

Moverse en transporte público por Gipuzkoa obliga a saltar entre aplicaciones y webs: una para Dbus, otra para Lurraldebus, otra para el tren, otra para la bici. Y falta responder a la pregunta del que está en casa: ¿merece la pena salir ya hacia la parada?

Garaiz reúne en un solo mapa autobuses urbanos e interurbanos, Euskotren, Renfe Cercanías y la bici pública dBizi. Muestra dónde está cada vehículo, cuándo llega a cada parada, los horarios y viajes que combinan operadores. Es gratuita, sin cuentas ni anuncios, y **no es una aplicación oficial**: es un proyecto independiente, hecho por una persona.

## 2. Datos abiertos que utiliza

- **Moveuskadi (Open Data Euskadi, CC BY 4.0):** horarios, paradas y trazados de trece servicios, y tiempo real de los autobuses de Dbus (posición y retraso, que llegan con unos dos minutos de demora) y de Euskotren.
- **Renfe Data (CC BY 4.0):** posición, retrasos y avisos de Cercanías.
- **OpenStreetMap (ODbL):** calles, vías y bidegorris, para medir los paseos y dibujar el mapa.
- **dBizi:** estado público de sus estaciones. [DIRECTOR: la fuente no declara licencia; confirmarla antes de presentar.]

Lurraldebus y los autobuses urbanos solo publican horarios, y la aplicación lo dice en cada hora: «en directo», «con retraso», «adelantado» u «horario».

## 3. Qué aporta sobre los datos

Garaiz calcula dos cosas que ninguna fuente publica:

- **La posición estimada de cada autobús.** El último GPS de Dbus tiene dos minutos de antigüedad; dibujarlo tal cual daba 622 metros de error mediano y la posición estimada da 135 (3,9 millones de instantes medidos).
- **La hora de llegada prevista**, a partir del histórico de cada línea. En 8 de cada 10 llegadas de Dbus acierta con dos minutos o menos de error (82 %, sobre 592.005 llegadas evaluadas el 30/11/2026). [DIRECTOR: confirmar que la cifra sigue vigente.]

Cada noche se mide el error contra las llegadas reales. Lo que no mejora se descarta: el ritmo propio del autobús se quitó de la posición porque la empeoraba. Euskotren no publica la posición de sus trenes: se calcula con su horario y se marca como estimación.

## 4. Valor público

- **Transparencia.** Cada dato dice de dónde viene, su licencia y si es directo, estimado u horario; la aplicación explica cuánto acierta.
- **Idiomas y accesibilidad.** Euskera, castellano e inglés con las mismas funciones; texto grande; análisis automático de accesibilidad sin fallos. Faltan las pruebas con lectores de pantalla.
- **Privacidad.** Sin cuentas ni seguimiento. Dar la ubicación es opcional (se puede escribir un lugar o elegirlo en el mapa) y no se guarda en el servidor.
- **Objetivos de Desarrollo Sostenible:** metas 11.2 (transporte público accesible) y 16.10 (acceso público a la información).

## 5. Valor económico y escalabilidad

Hoy no tiene ingresos ni anuncios. [DIRECTOR: modelo de negocio y estimación de impacto con cifras públicas citadas.] Una plataforma común y una pieza por operador: como el catálogo de Moveuskadi cubre todo Euskadi, añadir un territorio es añadir sus fuentes.

## 6. Calidad técnica

Más de 1.500 pruebas automáticas en cada cambio; el histórico no se borra; copia diaria verificada y despliegue nocturno que vuelve solo a la versión anterior si algo falla. Corre en una Raspberry Pi propia y usa estándares abiertos (GTFS, GTFS-RT, SIRI, GBFS).

## 7. Situación actual y límites

Es un prototipo público que usa, de momento, su autor; se prepara su publicación en App Store y Google Play. Lurraldebus no tiene predicción propia porque no publica tiempo real. Las traducciones al euskera y al inglés las hizo una IA [y faltan por revisar por una persona].

## 8. Uso de inteligencia artificial

**Dentro de la aplicación no hay IA generativa.** Las previsiones salen de modelos estadísticos sobre el histórico; ninguna decisión que afecte a una persona la toma un modelo de lenguaje.

**Herramientas y fases.**
- *Claude Code (Anthropic)*, desde el 27/11/2026: la mayor parte del código, las pruebas, la documentación y las traducciones. Desde el 9/12/2026 trabaja como un equipo de agentes con funciones fijas.
- *ChatGPT (OpenAI)*: las imágenes de los vehículos y los logotipos, que el autor encargó, eligió y aprobó.
- [DIRECTOR: confirmar si se usó Codex (OpenAI) en la fase inicial.]
- Esta memoria la redactó una IA a partir de los registros del proyecto y la revisó el autor.

**Qué decidió el autor.** El problema, que viene de usar él mismo el transporte de Donostia, y el punto de partida: su propio capturador de datos de Dbus. Qué se construye, en qué orden y qué se aparca; cómo se ve y se usa; qué datos y con qué licencias; las reglas de calidad (cada error lleva su prueba, no se borra el histórico, medir antes de decidir). Descartó pedir a Dbus un GPS más frecuente: las mejoras salen de los datos tal como son. Cambió el nombre a «Garaiz» porque el anterior sonaba a iniciativa oficial. Prueba cada versión en el móvil y en la calle y su observación manda sobre cualquier métrica: así se detectaron los buses parados, un letrero confuso o el tamaño de los vehículos.

**Qué decidió el equipo de IA, dentro de esos límites.** Desde el 9/12/2026 el autor fija objetivos y límites; los agentes eligen tareas, las implementan, se revisan, fusionan y despliegan, y cada decisión queda escrita con su motivo. Por ejemplo, aplazar una mejora hasta tener una guarda de llegada; o proponer los lemas y el identificador de las tiendas, entre los que el autor eligió. Siempre son del autor: gastar dinero, crear cuentas, la exposición pública, hablar con terceros, publicar textos legales y borrar datos.

**Control.** Medición diaria, revisión independiente, prueba como usuario antes de cada cambio visible y un registro fechado de quién decidió qué.
