# 2. Previsión de llegada

La pregunta: **¿a qué hora llegará este bus a esta parada?** Comparamos cuatro formas de responderla con la misma
información disponible en cada momento.

## Los cuatro métodos

### A. Solo horario
`llegada = hora programada de la parada`

Ignora el tiempo real. Es la referencia mínima: cualquier método que no la supere no aporta.

### B. Dbus (lo que enseña hoy su app)
`llegada = hora programada + último retraso publicado por Dbus`

Problemas medidos: el retraso va en **minutos enteros**, llega con el mismo retraso de publicación que el GPS y en
**cabecera** publica retrasos de varios minutos que no se cumplen. Resultado: **acierta menos que el horario solo**.

### C. Horario + retraso medido por GPS (el método principal)

```
retraso_ahora = hora del GPS − hora programada en ese punto del recorrido
llegada       = hora programada de la parada + retraso_ahora
```

La **hora programada en ese punto** se interpola entre las dos paradas que rodean al bus. Ejemplo: el horario dice
Parada 7 a las 08:10 y Parada 8 a las 08:12; el bus está al 25 % del camino entre ellas a las 08:11:30. Su hora
programada allí sería 08:10:30, así que lleva **+60 s**. La previsión para la Parada 12 (programada 08:20) es
08:21.

**Regla de cabecera.** Si el bus está a menos de **40 m** de la primera parada, está esperando para salir y no
saldrá antes de su hora: el retraso nunca se toma negativo (`retraso = max(0, retraso)`). Sin esta regla, un bus
que llega 4 min antes a cabecera «parece» ir 4 min adelantado y la previsión se adelanta.

Por qué funciona: aprovecha que el retraso se arrastra (correlación 0,95 a una parada, 0,85 a cinco) y lo mide en
segundos y en el sitio exacto, no en minutos redondeados.

### D. Tiempos de tramo (histórico)
`llegada = hora del GPS + suma de lo que suele tardarse en cada tramo hasta la parada`

Usa el modelo de [04](04-tiempos-de-tramo.md): cuánto se tarda en cada tramo según el día y la hora. Es el que
debe capturar los atascos habituales; necesita semanas de datos para madurar.

## Resultados (validación cruzada por día, 592.005 llegadas)

| Método | Error medio | Mediana | p90 | ≤ 1 min | ≤ 2 min | Sesgo |
| --- | --- | --- | --- | --- | --- | --- |
| A. Solo horario | 2:10 | 1:28 | 4:39 | 37 % | 62 % | −0:43 |
| B. Dbus | 2:40 | 1:48 | 5:43 | 30 % | 54 % | −0:12 |
| **C. Retraso por GPS** | **1:14** | **0:50** | **2:45** | **57 %** | **82 %** | −0:05 |
| D. Tramos (3 días) | 1:20 | 0:54 | 2:58 | 54 % | 79 % | −0:16 |

Según cuánto falta para la llegada (error medio):

| Antelación | Horario | Dbus | **GPS** | Tramos |
| --- | --- | --- | --- | --- |
| 0–3 min | 2:07 | 2:23 | 0:39 | **0:36** |
| 3–6 min | 2:01 | 2:26 | 0:55 | **0:53** |
| 6–10 min | 2:02 | 2:29 | **1:09** | 1:10 |
| 10–20 min | 2:11 | 2:43 | **1:30** | 1:39 |
| 20–40 min | 2:35 | 3:31 | **2:06** | 2:40 |

Lectura: **C gana en conjunto** y es lo que usa el mapa. **D ya empata o gana a menos de 10 min**, y debería
pasar delante también a más distancia cuando tenga semanas de datos: ahí está la mejora futura.

## Cómo se usa en vivo (`servidor.py`)

1. Llega un GPS → se sitúa en el recorrido → se calcula `retraso_ahora` (con regla de cabecera).
2. Para cada parada por delante: `llegada = programada + retraso_ahora`, y los minutos que faltan desde ahora.
3. Se añade el margen de confianza ([03](03-margen-de-confianza.md)) → «4–7 min».
4. Si el horario del viaje no encaja con su trazado (12 % de viajes), se usa D (tramos) como respaldo.
5. Si el viaje aún no ha empezado, hereda el retraso del viaje anterior del mismo coche (método E, abajo) si
   sale en la próxima hora; si no, se muestra la hora programada como «programado».
6. Al lado se enseña «Dbus diría X min» cuando difiere en 1 minuto o más: la comparación visible.

## E. Viajes que aún no han salido: retraso del viaje anterior del mismo coche (v0.14.0)

Un viaje sin empezar no tiene GPS propio, pero el autobús que lo hará suele estar terminando el anterior. Si va
tarde, el siguiente saldrá tarde salvo que la espera en cabecera lo absorba:

```
retraso_salida = max(0, retraso_del_anterior − (colchón − 60 s))
llegada        = hora programada de la parada + retraso_salida
```

`colchón` es lo que el horario deja entre la llegada del anterior y la salida del siguiente; 60 s es la vuelta
mínima en cabecera (elegida en la evaluación: 0, 60, 120, 180 y 300 s probados).

**Qué viaje hace después cada coche.** El GTFS de Dbus no trae `block_id`, pero el `trip_id` lo codifica:
`SSSS RRRR CCCC HHMM SS VV` = servicio, ruta, **coche**, hora, sentido y variante. Se encadenan los viajes
consecutivos de un mismo servicio, ruta y coche que empiezan donde terminó el anterior, con ≤ 60 min de espera
(31.924 pares). En los datos reales, **el mismo autobús hizo los dos viajes en el 98,6 %** de los casos (7.758 de
7.869 pares). Si Dbus cambiara el formato del `trip_id`, la cadena quedaría vacía: el resumen diario lo avisa.

**Resultados** (27/11–1/12, 1,56 millones de previsiones de paradas de viajes sin salir, ≤ 60 min):

| Antelación | Solo horario | **Viaje anterior** |
| --- | --- | --- |
| 0–3 min | 1:47 | **0:50** |
| 3–6 min | 1:44 | **0:52** |
| 6–10 min | 1:39 | **1:00** |
| 10–20 min | 1:42 | **1:15** |
| 20–40 min | 1:51 | **1:36** |
| 40–60 min | 2:08 | **2:01** |
| **Total** | 1:52 (sesgo −0:33) | **1:35** (sesgo −0:11) |

Gana todos los días (12–21 s de media) y sobre todo cuando el anterior va muy tarde: con ≥ 6 min de retraso, el
horario falla 5:02 y el método 3:11. Dónde no ayuda o empeora:

- **Algunas líneas recuperan más de lo que prevé la regla** (46, 31, 36, 37: sesgo positivo, previsión tardía).
  Siguiente paso: vuelta mínima o recuperación aprendida por línea.
- **Cuando el siguiente lo hace otro bus** (1,4 %) el error sube a ~4 min.
- **Donde Dbus publica retraso para un viaje aún sin salir** (0,1 % de los casos, 1.594 previsiones) nuestra
  previsión es peor que la suya: son casos raros (probablemente cambios de bus) que conviene estudiar.

Su margen de confianza se calibra aparte (situación «viaje siguiente», más ancho que en ruta) y se comprobó en un
día no usado para calibrar: **79,7 %** de cobertura (objetivo 80 %). Lo publica el feed GTFS-RT (sin vehículo,
porque aún no lo hace ningún bus), lo muestra la parada del mapa («lo hará el bus X, que termina su viaje
anterior») y lo usa el planificador. Solo un salto: el viaje posterior a ese aún no se prevé.

## Espera en cabecera aprendida (v0.18.0)

La regla fija (vuelta mínima de 60 s para todas las líneas) se sustituye para los viajes heredados por dos
parámetros por línea y cabecera, ajustados con los pasos reales de cada par de viajes del mismo coche:

```
retraso_salida = max(base, retraso_llegada − (colchón − vuelta))
```

`vuelta`: lo mínimo que espera aunque llegue tarde; `base`: lo que sale tarde aunque llegue bien. Desde
v0.19.0 la `base` se aplica también al bus que ya espera en cabecera (`max(base, retraso medido)`; 1:19 → 1:17). Con menos de 40
pares en la cabecera se usa la línea (60) y, si no, el ajuste global. 8.607 pares (7 días), validación dejando
fuera cada día: salida de cabecera prevista con 0:39 de error (regla fija 0:43, horario 1:19). Ejemplos: línea 19,
vuelta 2 min y base 1 min; 26 y 33 salen en cuanto llegan; 9, base 45 s. El análisis diario la reajusta y la
evalúa en las paradas del viaje siguiente (sección 6b del informe).

## El error «en cabecera»: diagnóstico y lo que no funciona (1/12/2026)

Con el bus en cabecera la previsión falla 1:19 de media frente a 1:11 en ruta. Diagnóstico con 7 días:

- **La hora de salida se acierta bien**: 34 s de error medio, sin sesgo (16.534 salidas). Solo el bus que ya pasó
  su hora y sigue parado (10 %) sale de media 33 s más tarde de lo previsto.
- **El error viene del trayecto que queda por delante**: desde la cabecera casi todas las paradas están lejos, y el
  error crece con la antelación (0:38 a < 3 min, 2:05 a 20–40 min).

Ideas medidas sobre 1,1 millones de previsiones, ajustando sin el día evaluado:

| Idea | Total | En cabecera | Veredicto |
| --- | --- | --- | --- |
| Base (retraso medido por GPS, se mantiene) | 1:14 | 1:19 | — |
| Deriva fija por minuto (por trazado y franja) | 1:21 | 1:28 | Empeora |
| Regresión a la media por antelación | 1:14 | 1:18 | Coeficientes ≈ 1: el retraso **no** se recupera ni se acumula de forma predecible |
| Extra del bus que ya pasó su hora (+24 s) | 1:14 | 1:19 | Despreciable |
| Bus de delante, peso 1 (lo que ganó o perdió en esas paradas) | 1:28 | 1:41 | Empeora mucho |
| Bus de delante, peso 0,15 | 1:13 | 1:18 | Mejora ≈ 2 %; correlación solo 0,19 |

Conclusión: con un GPS cada ~2 min que llega con 1:45 de retraso, «el retraso se mantiene» está cerca de lo mejor
posible; lo que queda es variación del tráfico que todavía no se ve. Las palancas grandes son **datos más
frecuentes** (pedir a Dbus el GPS cada 15–30 s) y **aprendizaje automático con meses de datos** (calendario, tiempo,
eventos). El bus de delante con peso aprendido se implementará cuando haya más semanas para fijar ese peso.

## Paradas de cada viaje (v0.17.0)

Un trazado (`shape`) lo comparten viajes con paradas distintas. Hasta v0.16.0 se usaban las paradas de un solo
viaje por trazado, y el horario del 14 % de los viajes no encajaba: quedaban sin previsión (por ejemplo, la línea 8
saliendo de Boulevard, aunque el bus anterior llegara tarde). Ahora cada viaje proyecta sobre el trazado las
paradas de su propio horario; el modelo de tramos se guarda por par de paradas (`P1>P2`), igual para todas las
variantes. Con los mismos 2 días: 683 → 3 viajes fuera y error de la previsión por GPS 1:14 → 1:13.

## Limitaciones honestas

- Con un GPS cada 2 min y 1:46 de retraso, la información siempre tiene entre 1:46 y ~4 min de antigüedad.
- El método C supone que el retraso se mantiene; si el bus entra en un atasco tras el último GPS, no lo sabe hasta
  el siguiente. Ahí es donde aportarán los buses de delante ([07](07-hoja-de-ruta.md)).
- La «verdad» tiene un error de decenas de segundos ([01](01-datos-de-entrada.md)).
