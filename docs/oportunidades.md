# Deficiencias y oportunidades

Revisión continua de lo que falta, falla o podría marcar la diferencia, ordenada según el enfoque del plan
(**motor de predicción de buses**, no otra app planificadora; ver [plan-maestro.md](plan-maestro.md)).
**Impacto**: cuánto acerca al objetivo. **Esfuerzo**: orientativo. Última revisión: 2/12/2026 (v0.24.0).

## Lanzamiento en App Store y Google Play · prioridad 1 (9/12/2026)

**Decisión del responsable (9/12/2026)**: la app tiene que estar en el móvil; es lo primero. Se publica **a la vez**
en las dos tiendas (aprobada en ambas y lanzada el mismo día con la publicación gestionada de Google y la manual de
Apple), con **cuenta personal** de desarrollador, **avisos push en la primera versión** (C4) y **sin logotipos de
operadores** en las imágenes. Tecnología: la web actual empaquetada con Capacitor (no Flutter), con la interfaz
dentro de la app y funciones nativas. Sin VPS para lanzar: la Raspberry detrás de Cloudflare; un VPS pequeño solo si
llegan usuarios de verdad. Costes: Apple 99 €/año y Google 25 $ una vez.

Camino crítico: la **prueba cerrada de Google** (12 personas durante 14 días con cuenta personal nueva) y la revisión
de Apple, que rechaza apps que solo envuelven una web (norma 4.2) o que no funcionan sin ubicación (5.1.1).

| # | Qué | Estado |
| --- | --- | --- |
| A1 | Cuentas de desarrollador personales (Apple y Google) y verificación de identidad | Pendiente (responsable) |
| A2 | 12 personas para la prueba cerrada de Google | Pendiente (responsable) |
| A3 | Quitar los logotipos de Dbus, Renfe y Euskotren de las imágenes de los vehículos (marcas ajenas, norma 5.2 de Apple) | ✅ v0.67.3 |
| A4 | Seguridad S01–S03 (HTTPS y HSTS, cabeceras, coste y caché de la API) | Pendiente |
| A5 | Abrir `transporte.andersein.com` con límite en Cloudflare y `/analitica` protegido (nº 9) | Pendiente |
| A6 | Copias fuera de la Raspberry (nº 12) | Pendiente |
| A7 | Política de privacidad pública y formularios de datos de las dos tiendas | Pendiente |
| A8 | Licencia de dBizi confirmada con su titular | Pendiente (responsable) |
| A9 | Cerca sin ubicación (1q) | Pendiente |
| B1 | Capacitor: interfaz dentro de la app, icono, pantalla de inicio, zonas seguras del iPhone | Pendiente |
| B2 | Ubicación nativa, pantalla «sin conexión» con lo último visto, enlaces a Google Maps y dBizi, origen de la app en la API | Pendiente |
| B3 | Avisos «llega tu bus» (C4), tras simular el margen con el histórico | Pendiente |
| B4 | Compilación de Android e iOS en GitHub Actions | Pendiente |
| B5 | Fichas en castellano, euskera e inglés con capturas | Pendiente |
| B6 | Revisión humana del euskera | Pendiente (responsable) |
| C-a | Hora imposible según la posición (1h) | Recomendado antes |
| C-b | Accesibilidad (Q10) | Recomendado antes |
| C-c | Recorrido de la línea desde la tarjeta de la parada (1d) | Recomendado antes |
| C-d | Medición publicada y página de estado (C7, C6) | Recomendado antes |

El uso sin conexión completo (C8) queda para después del lanzamiento: la primera versión guarda lo último visto.

## Competencia (8/12/2026)

Salen del estudio de [competencia.md](competencia.md) (Euskadi Go, Rutalo, Bide+). Objetivo: quedar por encima en lo
que todos tienen y mantener lo que nadie más tiene (previsión propia de Dbus, buses en el mapa, letrero honesto, bici).

| # | Qué | Por qué importa | Impacto | Esfuerzo |
| --- | --- | --- | --- | --- |
| C1 | ✅ v0.61.0 (Euskotren sí es directo; etiqueta en cada salida) **Comprobar el directo de Euskotren** con nuestro histórico (Bide+ dice que repite el horario; Euskadi Go y Rutalo, que es directo) y corregir Información si hace falta. Después, **etiqueta en cada salida**: «En directo» / «Con retraso +3» / «Programado» | No afirmar tiempo real que no lo es; la etiqueta explícita es más clara que el gris | Alto | Bajo |
| C2 | ✅ v0.62.0 (Dbus por RSS y Renfe por GTFS-RT; el resto no publica) **Avisos de incidencias** de los operadores (GTFS-RT ServiceAlerts y avisos publicados) en líneas, paradas y Cerca | Los tres competidores lo tienen | Alto | Medio |
| C3 | ✅ v0.63.0 **Inglés** y **texto grande** | Turistas en Donostia; gente mayor en el autobús (Euskadi Go: seis idiomas y texto grande) | Alto | Bajo |
| C4 | ➡ **En la primera versión de la app (9/12/2026, B3 del lanzamiento)**; antes, aparcado (8/12/2026) hasta publicar en las tiendas. **Aparcado (8/12/2026)** hasta publicar en App Store y Google Play (C11): decisión del responsable, los avisos solo tienen sentido con la app en las tiendas. Prototipo del flujo hecho (campana por salida; aviso «con tiempo de ir andando» = minutos a pie + margen; aviso activo en el mapa; notificación). Antes de implementar: simular con el histórico qué margen hace que el aviso llegue a tiempo el 95 % de las veces. **Aviso «llega tu bus»** | Rutalo y Bide+ lo tienen; con nuestra previsión, el aviso es más fiable | Alto | Medio |
| C5 | ✅ v0.64.0 (sin aviso push: lo de servicio reducido se ve en la ficha) **Horarios de otro día** por línea y parada, y aviso de servicio reducido | Euskadi Go y Bide+ | Medio | Bajo |
| C6 | **Página de estado pública** por red: qué publica cada operador, qué hacemos y límites; buses en directo ahora | Transparencia (Bide+); sale casi gratis del vigilante | Medio | Bajo |
| C7 | **Publicar nuestra medición** (frente a Dbus y al horario) en Información y una página de método | Bide+ lo hace con DOI; nuestras cifras en Dbus son mejores que la previsión oficial | Medio | Bajo |
| C8 | **Sin conexión**: paradas y horarios en el móvil; cercanas calculadas en el teléfono (la ubicación no sale) | Rutalo y Bide+; argumento de privacidad | Medio | Alto |
| C9 | **Páginas por municipio** para buscadores (Donostia, Zarautz, Irun…) y página de prensa | Así llega la gente desde Google (Rutalo) | Medio | Bajo |
| C10 | **Planos oficiales** y accesos/ascensores de estaciones (Topo, Renfe) si hay datos abiertos | Euskadi Go | Bajo | Medio |
| C11 | ➡ **Prioridad 1, ver «Lanzamiento en App Store y Google Play».** **Publicar en App Store y Google Play** (envoltorio de la web, cuentas de desarrollador, revisión de Apple y Google, política de privacidad) | Requisito para los avisos (C4) y para que la gente la encuentre e instale | Alto | Alto |
| C12 | **Francés** (petición del director, 11/12/2026): muchos visitantes vienen de Francia, a pocos kilómetros | Turistas franceses en Donostia e Irun | Medio | Bajo |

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
| 17 | Enlace a la recarga de la tarjeta Mugi (vale para Dbus, Lurraldebus, Euskotren y Renfe de cercanías), desde Información y las fichas de pago; confirmar antes la dirección oficial de recarga y para qué operadores sirve (idea del director, 10/12/2026) | Medio | Bajo |

## Planificador (descongelado por el director, 13/12/2026)

Se vuelve a invertir en la calidad de las rutas: «¿A dónde vas?» es la entrada de Cerca. En curso: andar el último
tramo y podar rodeos (#216), batería de viajes de referencia comparada con capturas de Google Maps que aporta el
director, trenes de Euskotren sobre su vía (#220, #219) y vías desde el extracto semanal de OpenStreetMap (#226).
Sigue sin prioridad: precio del billete, portales exactos y filtro de alertas de Renfe.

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
