# Deficiencias y oportunidades

Revisión continua de lo que falta, falla o podría marcar la diferencia, ordenada según el enfoque del plan
(**motor de predicción de buses**, no otra app planificadora; ver [plan-maestro.md](plan-maestro.md)).
**Impacto**: cuánto acerca al objetivo. **Esfuerzo**: orientativo. Última revisión: 2/12/2026 (v0.24.0).

## Prioridad ahora

| # | Qué | Por qué importa | Impacto | Esfuerzo |
| --- | --- | --- | --- | --- |
| 1p | **Posición del bus: más allá de 135 m.** Medir en la evaluación el ritmo del bus (producción lo usa y la evaluación no), y probar el bus de delante de la misma línea como sensor de tráfico. **Descartado** pedir a Dbus un GPS más frecuente: es su infraestructura y no va a cambiar (decisión del 7/12/2026); se trabaja con el GPS cada 120 s y 107 s de retraso | La estimación ya está por defecto (v0.43.0); toda mejora tiene que salir de cómo usamos los datos que hay | Alto | Medio |
| 1r | ✅ v0.46.0 **Quitar el ritmo del bus de la posición del mapa**: en el experimento del 7/12 (22.134 viajes) la posición empeora con él (153 m frente a 135 m de mediana); el bus de delante y los semáforos no aportan | Mejora medida de 18 m sin coste | Medio | Bajo |
| 1s | **Bici, siguientes pasos**: estaciones de dBizi en Cerca, histórico de su estado (cuándo se vacía cada estación) y confirmar la licencia del GBFS | La bici como un transporte más también al buscar cerca | Medio | Medio |
| 1t | **«¿A dónde vas?» (Google Maps) oculto** desde la v0.57.1: en Líneas, junto al buscador de líneas, confundía. El código sigue (`MOSTRAR_ADONDE` en `app.js`); decidir si vuelve y dónde (por ejemplo, en Cerca o en la ficha de una parada) | Ir a una calle concreta; hoy se hace en Google Maps | Bajo | Bajo |
| 1q | **Cerca sin ubicación** (ronda 6 del tester): solo una nota; decidir si vuelve «Elegir un punto en el mapa» únicamente cuando no hay ubicación | Quien no comparte ubicación no puede usar Cerca | Medio | Bajo |
| 1b | ✅ v0.36.0 **Agrupar andenes de una misma estación** (Euskotren publica cada andén como parada) y paradas compartidas | Un icono por estación, una tarjeta con todo | Medio | Bajo |
| 1c | **Llegadas de Lurraldebus y urbanos según horario** en el mapa (posición teórica, marcada como tal) | Sin tiempo real publicado, es lo único posible | Medio | Medio |
| 1d | **Recorrido de una línea** al tocarla en la tarjeta de la parada (desde la pestaña Líneas ya está, v0.27.0) | Ver a dónde va sin salir del mapa | Alto | Bajo |
| 1g | Avisos «tu bus llega en 5 min» (probados en la v0.29.0 y retirados en la v0.30.0 por sencillez); retomar con https y Web Push si se piden | El aviso sirve con el móvil en el bolsillo | Medio | Medio |
| 1e | **«¿A dónde quieres ir?»** con paradas útiles resaltadas (las preferencias al entrar ya están, v0.24.0) | Ayuda real al que no conoce la red (ver el plan) | Alto | Medio |
| 1k | ✅ v0.40.0 Mapa legible a zoom 13. Pendiente: textos técnicos fuera de la hoja | Primera impresión | Medio | Bajo |
| 1h | **Hora imposible según la posición**: si el autobús no puede llegar en el tiempo previsto (p. ej. 1,7 km en 0 min, saliendo tarde de cocheras), marcar «retrasado» o estimar desde su posición. Medir antes cuántas veces pasa | Un «ahora» con el bus a 1 km quita confianza | Alto | Medio |
| 2 | **Pasar el validador de MobilityData** (Java, fuera de la Raspberry) sobre capturas del feed | Es lo que hará Google al recibirlo | Alto | Bajo |
| 3 | **Evaluar el feed tal cual se publica** (sus horas frente al paso real), no solo el método | Es la cifra que irá al informe y al contrato con Dbus | Alto | Bajo |
| 4 | **Informe de resultados para Dbus** con 2–3 semanas de datos | Abre la puerta al piloto del feed | Alto | Medio |
| 5 | **API de llegadas por parada** (la base de «¿cuándo llega mi bus?», de pantallas y de terceros) | Producto propio aunque Dbus tarde en adoptar el feed | Alto | Bajo |


## Siguiente

| # | Qué | Por qué importa | Impacto | Esfuerzo |
| --- | --- | --- | --- | --- |
| 6 | **Tráfico en vivo** con lo que tardan los buses de delante: medido el 1/12, solo ≈ 2 % (correlación 0,19); retomarlo con peso aprendido cuando haya más semanas | Mejora pequeña pero consistente | Medio | Medio |
| 7 | **Modelo combinado** (GPS cerca, tramos lejos) cuando haya 2–3 semanas | Mejora a más de 10–15 min, donde aún fallamos | Alto | Medio |
| 8 | **Panel para operadores**: puntualidad, tramos lentos, agrupamientos, salidas adelantadas | Valor que Google no da; argumento para la Diputación | Alto | Medio |
| 9 | **Restringir o abrir `transporte.andersein.com`** (acceso estable ya en marcha por Cloudflare Tunnel, v0.32.1): Cloudflare Access mientras sea de prueba; regla de límite y CSP antes de anunciarlo | Hoy cualquiera con la dirección lo ve | Alto | Bajo |
| 10 | **Probabilidad de llegar al transbordo** con los márgenes | Lo único del planificador que Google no ofrece | Medio | Medio |
| 12 | **Copias fuera de la Raspberry** | Un fallo del SSD perdería todo el histórico | Medio | Bajo |

## Más adelante

| # | Qué | Impacto | Esfuerzo |
| --- | --- | --- | --- |
| 13 | Aprendizaje automático con 3 meses de datos (validación cruzada por semanas) | Alto | Medio |
| 14 | Detección de incidencias (bus parado, desvío, tramo colapsado) | Medio | Medio |
| 15 | Lurraldebus: tiempo real a través de la Diputación; mientras, fiabilidad histórica de su horario | Alto | Alto |
| 16 | Evaluar el tiempo real de Renfe y Euskotren (aportamos poco, pero hay que confirmarlo) | Bajo | Medio |

## Congelado (planificador)

Funciona y se mantiene, pero no se invierte más mientras el foco sea el motor de predicción: caminos a pie por
calles reales, precio del billete, portales exactos, comparaciones sistemáticas con Google Maps, posición estimada de
los trenes de Euskotren, filtro de alertas de Renfe.

## Hecho

- 1/12: paradas unificadas y buscador · alternativas del planificador · festivos · horas previstas en el planificador.
- 1/12 (v0.10.0): red multimodal automática cada día · API del planificador · planificador en el mapa.
- 1/12 (v0.11.0–0.12.0): callejero · tramos por la calle · planificador en el móvil · orden humano de opciones.
- 1/12 (v0.13.0): **feed GTFS-RT con nuestras previsiones**, validado con la librería oficial.
- 1/12 (v0.14.0): **retraso del viaje anterior del mismo coche** para los viajes sin salir (1:35 frente a 1:52).
- 1/12 (v0.15.0): **validación y vigilancia del feed** (cobertura, reglas GTFS-RT, avisos al móvil).
- 1/12 (v0.16.0): parada sencilla (icono de parada, solo lo que falta) y enlace `?parada=ID`.
- 1/12 (v0.17.0): **cada viaje con sus paradas**: recuperado el 14 % de viajes sin previsión.
- 1/12 (v0.18.0): **espera en cabecera aprendida** por línea y cabecera; **todas las paradas** en el mapa.
- 2/12 (v0.20.0–v0.23.0): plataforma unificada: todas las paradas, tarjeta para cualquier operador, cuarentena con
  origen, mapa sencillo con iconos de marca y **trenes en el mapa** (Renfe GPS, Euskotren estimado).
