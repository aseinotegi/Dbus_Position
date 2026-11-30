# Diagnóstico de los datos: qué ingredientes tenemos

Primera evaluación de la materia prima, 30/11/2026. Base: histórico en PostgreSQL del 27/11 (13:00) al 30/11
(12:45), unos 3,5 días (viernes por la tarde, sábado, domingo y lunes por la mañana), más los GTFS de todos los
operadores. Todas las cifras están medidas; las que son estimaciones o expectativas se indican como tales.

## Resumen

1. **Dbus da una base sólida pero lenta.** Se ve el 98,9 % de los viajes programados, el GPS cae a 32 m del
   recorrido (mediana) y casi todo se puede reconstruir parada a parada. El límite está en el ritmo: una
   posición cada 2 minutos que llega 1:46 tarde, y ningún dato de rumbo, velocidad ni ocupación.
2. **Lo que publica Dbus como previsión es pobre.** Un único retraso por viaje, en minutos enteros, que en
   cabecera se equivoca de varios minutos. Acierta menos que el horario sin más.
3. **Con sus propios datos ya le ganamos por más del doble.** Horario + retraso medido con el GPS del bus
   da un error medio de 1:14, frente a 2:40 de Dbus, y acierta a ≤ 2 min el 82 % de las veces frente al 54 %.
4. **El retraso «arrastra»**: el que lleva un bus ahora explica casi todo el de las próximas 5 paradas, pero
   cada vez menos a 20 paradas vista. Por eso sirve el retraso medido para lo inmediato, y para más de
   10–15 minutos hace falta el histórico de tramos (más semanas de datos).
5. **El tráfico se nota y se puede medir**: de día los buses van a 16 km/h y de noche a 22–23 km/h. Ya están
   localizados los tramos más lentos y los más variables.
6. **Hay sinergias claras con el tren.** Renfe publica cada 20 s con solo 15 s de retraso y Euskotren da
   previsiones por estación. Hay 8 estaciones de Renfe y 22 paradas de Euskotren a menos de 250 m de una
   parada de Dbus.
7. **Lurraldebus y los urbanos no publican tiempo real** (los ficheros llegan vacíos): para ellos solo hay
   horarios.
8. **El límite principal ahora es la cantidad de datos**: apenas 1,5 días laborables. Además, el 8 de diciembre
   es festivo y se acercan las Navidades, que no son días representativos.

## 1. Inventario: qué trae cada fuente

| Fuente | Cada cuánto | Retraso de publicación | Qué trae de verdad | Qué viene vacío o inútil |
| --- | --- | --- | --- | --- |
| **Dbus posiciones** (GTFS-RT) | 120 s (93 % de los casos entre 100 y 140 s) | Mediana 1:46 (p10 1:37, p90 1:58) | Vehículo, viaje, línea, parada de referencia, lat/lon. Hasta 112 buses por fichero | Rumbo, velocidad, ocupación, secuencia, estado en parada, sentido: 0 % |
| Dbus posiciones (SIRI VM) | 120 s | Igual | Lo mismo que GTFS-RT | Velocidad siempre `0`, ocupación siempre `empty`: valores de relleno |
| **Dbus retrasos** (TripUpdates) | 120 s | Igual | Un retraso por viaje y la próxima parada, en **minutos enteros**, como retraso de salida | Hora de llegada absoluta, retraso por parada |
| Dbus SIRI EstimatedTimetable | 120 s | — | Nada útil | Todas las horas previstas son `1970-01-01` |
| Dbus alertas (GTFS-RT y SIRI SX) | ~2 min | — | — | Siempre vacías en estos días |
| **Dbus GTFS** | Diario | — | 540 paradas, todas las líneas, horarios, calendario y trazados | En el 12 % de los viajes el horario no coincide parada a parada con el trazado (variantes) |
| **Renfe Cercanías C1** (núcleo 61) | 20 s | Mediana 15 s | Posición, estado en parada, número de tren, retraso por viaje (mediana 1 min, p90 9 min) | Rumbo, velocidad, ocupación |
| Renfe alertas | ~2,5 min | 9 s | Texto, enlaces y rutas afectadas | Llegan las de toda España (Madrid, Murcia…): hay que filtrar las del núcleo 61 |
| **Euskotren previsiones** | ~2 min | ~45 s | Hora prevista de llegada y salida por estación en 13 líneas (~2.800 por fichero); retraso en el 70 % (mediana +70 s) | Posiciones de los trenes (vacías) |
| Lurraldebus (7 empresas) y 9 urbanos | 1–2 min | — | GTFS con horarios y paradas | Todo el tiempo real llega vacío |

**Conclusión:** para Dbus contamos con posición, viaje y horario. Rumbo, velocidad y ocupación habría que
pedírselos a la propia Dbus o deducirlos (el rumbo y la velocidad media sí se pueden calcular a partir del
recorrido).

## 2. Calidad medida de Dbus

| Aspecto | Resultado |
| --- | --- |
| Viajes programados que aparecen con GPS | Sábado 2.646 de 2.676 (98,9 %), domingo 1.940 de 1.955 (99,2 %) |
| Viajes que se pueden reconstruir parada a parada | 7.635 de 7.712 (99 %) |
| Distancia del GPS al recorrido | Mediana 32 m, p90 57 m, p99 98 m; solo el 0,7 % a más de 120 m |
| Viajes con horario compatible con su trazado | 88 % (925 de 7.635 no lo son: variantes del GTFS) |
| Viajes con GPS que no están en el horario | 3–10 al día (refuerzos o cambios) |
| Volumen | ~85 MB al día de base de datos (todos los operadores); la copia comprimida ocupa 14 MB |

Los datos son **fiables y completos**: lo que limita es la frecuencia, no la calidad.

## 3. Lo que ya nos cuentan los datos

### Puntualidad (paso real − horario, 92.156 pasos por parada)

- Mediana de **+39 s**. El 68 % pasa entre 1 min antes y 3 min después de su hora.
- **El 17 % pasa con más de 3 min de retraso y el 15 % con más de 1 min de adelanto.** El adelanto es
  lo que más molesta al usuario, porque es cuando pierde el bus.
- Al salir de la primera parada: mediana +28 s, p90 +3:11.
- Líneas con más pasos a más de 3 min de retraso: **19 (37 %)**, 24 (30 %), 23 (30 %), 35 (28 %), 31 (28 %),
  41 (27 %). Las más puntuales: 16, 21, 42, 46 y 8 (menos del 9 %).

### El retraso se arrastra, pero se diluye

| Distancia | Cambio típico del retraso | Correlación con el retraso actual |
| --- | --- | --- |
| Siguiente parada | 17 s | 0,95 |
| 5 paradas después | 41 s | 0,85 |
| 10 paradas después | 64 s | 0,75 |
| 20 paradas después | 97 s | 0,53 |

Esto explica los resultados de las previsiones: aplicar el retraso actual es casi perfecto a corto plazo y va
perdiendo valor con la distancia. A partir de unas 10 paradas manda el comportamiento habitual de cada tramo.

### Velocidad y tráfico

- Velocidad comercial (entre paradas, con la parada incluida): **15,8–16,8 km/h de 7 a 21 h**, 17–19 km/h al
  final del día y 22–23 km/h de madrugada. El tráfico y la demanda le restan un **~30 %**.
- Los momentos más lentos son las 12 h y las 18 h (15,8 km/h).
- **Tramos más lentos** (mediana): Hospital II → Donostia Ospitalea II (2,4 km/h), Colón → Askatasuna
  (3,7 km/h), Zuatzu → Zuatzu-Urola (3,8 km/h), y el eje Askatasuna / Easo / Gipuzkoa plaza (4–5,7 km/h).
- **Tramos más variables** (p10 frente a p90): Zuatzu (de 1,7 a 26 km/h), Hospital (de 1,6 a 15 km/h),
  Larratxo, Arriola, Errekalde y Otxoki → Garbera. Son los candidatos a explicar con tráfico, obras o eventos.
- Ya hay 986 tramos (de 1.468) con al menos 15 observaciones.

### Regularidad (líneas con buses cada ≤ 15 min)

- Agrupamientos (un bus llega a menos de un cuarto del intervalo del anterior): **4,3 % en la línea 13** y
  2,2 % en la 28; prácticamente nulos en el resto.
- Variabilidad del intervalo entre buses (coeficiente de variación): 0,49 en la 13 y 0,38 en la 28; las demás,
  entre 0,1 y 0,3.

### Encadenamiento de viajes de un mismo bus

- Pausa en cabecera entre dos viajes: mediana de 8 min (p10 2:25, p90 12 min).
- Solo se han podido medir 137 pares con seguridad, porque la llegada a la última parada y la salida de la
  primera se observan mal con un GPS cada 2 min. Con esa muestra, el retraso de llegada apenas se traslada a la
  salida siguiente (correlación 0,24): la pausa absorbe el retraso. Hay que confirmarlo con más datos.

### Acierto de las previsiones (detalle en `python -m operadores.dbus evaluar`)

| Método | Error medio | ≤ 2 min | A 0–3 min | A 10–20 min |
| --- | --- | --- | --- | --- |
| Dbus (horario + su retraso) | 2:40 | 54 % | 2:23 | 2:43 |
| Solo horario | 2:10 | 62 % | 2:07 | 2:11 |
| **Horario + retraso medido por GPS** | **1:14** | **82 %** | 0:39 | **1:30** |
| Modelo de tramos (3 días) | 1:20 | 79 % | **0:36** | 1:39 |

## 4. Modelos que podemos aplicar y qué esperar de ellos

| Modelo | Para qué | Datos que necesita | Qué esperar | Estado |
| --- | --- | --- | --- | --- |
| **Retraso por GPS + regla de cabecera** | Llegadas a menos de 10 min | Ya los hay | Error de 0:40 a 1:10 a menos de 10 min | Hecho y medido |
| **Tiempos de tramo por franja** (medianas por tramo, tipo de día y hora) | Llegadas a 10–40 min; avance del bus en el mapa | 3–4 semanas para laborables y 5–6 para sábados y domingos (≥ 3 observaciones por tramo, día y hora) | Debería superar al retraso por GPS a partir de 10–15 min; hoy aún no lo hace | Hecho; madura con los datos |
| **Combinación según la antelación** | La previsión que se muestra en la app | Las dos anteriores | Lo mejor de cada una en su rango; cuánto mejora se medirá | Siguiente paso |
| **Pérdida gradual del retraso** (retraso a k paradas = retraso actual × factor(k) + tendencia del tramo) | Corregir el sesgo a 10–40 min | 2 semanas | Simple, explicable y barato en la Raspberry | Propuesto |
| **Tráfico en vivo con los buses de delante**: lo que tardó el bus anterior en los mismos tramos hace pocos minutos | Atascos y eventos de hoy, no los habituales | Ya los hay (~100 buses a la vez) | Es la mayor mejora esperable en hora punta y con incidencias | Propuesto |
| **Aprendizaje automático** (gradient boosting con línea, tramo, hora, día, retraso actual, distancia y velocidad reciente) | Afinar todo lo anterior | 1–3 meses; antes, sobreajusta | Mejora incremental sobre el modelo combinado; se entrena fuera de la Raspberry y se ejecuta en ella | Más adelante |
| **Posición estimada del bus** (avance a lo largo del recorrido con la velocidad de tramo; filtro de Kalman) | Bus en movimiento en el mapa entre GPS | Tiempos de tramo | Compensar los 1:46 de retraso más los 2 min entre posiciones (hasta ~4 min «a ciegas»). Hay que medir el error en metros con PostgreSQL | El prototipo existe; falta medirlo |
| **Detección de incidencias** (bus parado fuera de parada, desvío de más de 120 m, varios buses lentos en el mismo tramo) | Alertas internas y aviso al usuario | Ya los hay | Detección con unos 2–4 min de retraso | Propuesto |
| **Encadenamiento de viajes** (el siguiente viaje del mismo bus) | Salida de cabecera, donde Dbus falla más | Deducir qué viajes hace cada bus; más datos | Confirmar si la pausa absorbe el retraso | Medir mejor |
| Ocupación, tiempo de parada en cada parada, rumbo y velocidad reales | Comodidad, capacidad, mapa fino | **No los tenemos** | No son posibles sin datos nuevos de Dbus | Pedírselos a Dbus |

Algoritmos de grafos (Dijkstra, RAPTOR) para el **planificador de viajes** son independientes de la precisión:
se pueden construir ya con los GTFS de todos los operadores y alimentarse con las previsiones en tiempo real.

## 5. Limitaciones y cómo tratarlas

| Limitación | Efecto | Qué hacer |
| --- | --- | --- |
| GPS cada 2 min y publicado con 1:46 de retraso | El bus del mapa va siempre por detrás; no se ven paradas cortas | Estimar el avance (sección 4) y decir en la app «hace X min». Pedir a Dbus 15–30 s |
| Sin rumbo, velocidad ni ocupación | Se deducen del recorrido; nada de ocupación | Calcularlos a partir del recorrido; pedir a Dbus los datos de ocupación |
| El retraso de Dbus va en minutos enteros y se equivoca en cabecera | No sirve como base | Medir el retraso con el GPS (ya hecho) |
| El 12 % de los viajes no encaja parada a parada con su trazado | Esos viajes quedan fuera de la evaluación | Construir el recorrido de cada variante a partir de sus propias paradas |
| La hora real de paso se calcula entre dos GPS | Error de decenas de segundos en la referencia | Las medianas lo absorben; no prometer precisiones por debajo de ~30 s |
| Solo 3,5 días de datos (1,5 laborables) | El modelo de tramos aún está verde | Esperar 4–6 semanas; agrupar horas en franjas mientras tanto |
| Festivos (6 y 8 de diciembre) y Navidades | Patrones atípicos que contaminan el modelo | Marcar festivos (como domingo) y excluir o separar el periodo navideño |
| Sin clima, eventos ni obras | Los tramos variables no se explican | Fuentes externas (Euskalmet, agenda de Anoeta y Kursaal, obras municipales): pendiente de verificar su disponibilidad |
| Lurraldebus y urbanos sin tiempo real | Solo horario | Mostrar solo el horario; no inventar posiciones |
| Alertas de Renfe de toda España | Ruido | Filtrar por las rutas del núcleo 61 |

## 6. Sinergias

- **Tren + bus en Donostia.** Hay 8 estaciones de Renfe (Donostia, Gros, Ategorrieta, Intxaurrondo, Loiola,
  Herrera, Martutene, Pasaia) y 22 paradas de Euskotren (Amara, Anoeta, Kontxa, Bentaberri, Lugaritz, Loiola,
  Herrera, Altza, Intxaurrondo, Errekalde…) a menos de 250 m de una parada de Dbus. Con el tiempo real de los
  dos trenes se puede responder a **«¿llego al tren?»** y **«¿cuál es el siguiente bus al bajar del tren?»**.
- **Lurraldebus**: unas 240 paradas a menos de 250 m de Dbus (sobre todo Ekialdebus y TBH). Sin tiempo real,
  pero sus horarios ya permiten un planificador multimodal.
- **Renfe como referencia frente a Dbus.** Publica cada 20 s con 15 s de retraso. Es el argumento para pedir
  a Dbus que publique con más frecuencia.
- **Integración con el sistema interno de Dbus.** Su sistema de seguimiento de flota seguramente tiene GPS más
  frecuente, puertas, ocupación y la asignación de viajes a cada bus. Cada uno de esos datos desbloquea un
  modelo de la sección 4.
- **Para Dbus como empresa**: puntualidad por línea y franja, tramos lentos y variables, agrupamientos,
  servicio realizado frente al programado, y calidad de su propia previsión frente a la nuestra.

## 7. Análisis posibles según los datos acumulados

| Cuándo | Análisis |
| --- | --- |
| **Ya** | Puntualidad por línea y hora; adelantos; servicio realizado; tramos lentos; agrupamientos en las líneas 13 y 28; comparación de previsiones; error de la posición estimada; paradas de transbordo con el tren |
| **1 semana** (7/12) | Patrón laborable completo; primer mapa de velocidades por tramo y hora; evaluación con la semana completa y elección del método por antelación |
| **1 mes** | Tiempos de tramo fiables en laborables; fines de semana razonables; variabilidad por tramo; primer modelo de aprendizaje automático; detección de incidencias con datos de referencia |
| **3 meses o más** | Estacionalidad (Navidad, rebajas, eventos); efecto de la lluvia; comparación antes y después de cambios de servicio; informes mensuales para Dbus |

## 8. Plan propuesto

1. **Ahora, mientras se completa la semana**
   - Combinar el retraso por GPS y los tramos según la antelación, y medirlo con `evaluar`.
   - Medir con PostgreSQL el error de la posición estimada del bus en metros.
   - Reconstruir los recorridos de las variantes (recuperar el 12 % de viajes).
   - Marcar festivos.
   - Filtrar las alertas de Renfe.
2. **Con la primera semana completa**
   - Repetir la evaluación completa y fijar el método por línea y antelación.
   - Primer informe de puntualidad y tramos para Dbus.
3. **Mapa**
   - Conectar el mapa a la API de la Raspberry.
   - Mover el bus con la posición estimada y mostrar «llega en X min» con el método ganador.
   - Añadir los trenes de Renfe y las previsiones de Euskotren.
4. **De 1 a 2 meses**
   - Tráfico en vivo con los buses de delante.
   - Pérdida gradual del retraso con la distancia.
   - Detección de incidencias.
   - Primer modelo de aprendizaje automático evaluado con validación cruzada por semanas.
5. **Propuesta a Dbus**
   - Métricas de mejora frente a su previsión actual y demo del mapa.
   - Lista de datos que pedirles: GPS cada 15–30 s, rumbo, ocupación, asignación de viajes a buses y eventos
     de puertas.

## Anexo: cómo se ha medido

- Histórico: copia del 30/11 a las 12:47 restaurada en local (`dbus.posiciones`, `dbus.previsiones`, consultas de
  todos los operadores).
- Pasos por parada: interpolación entre posiciones GPS situadas sobre el recorrido
  (`operadores/dbus/backend/historico/pasos_por_parada.py`).
- Previsiones: `python -m operadores.dbus evaluar --dias 7`, con validación cruzada por día.
- Conexiones entre operadores: distancia en línea recta entre paradas de los GTFS (≤ 250 m), sin tener en cuenta
  el recorrido a pie real.
