# Análisis de captura Dbus

> ⚠️ **MUESTRA CONTROLADA / SINTÉTICA.** Estos datos no son una captura real; sirven para verificar el análisis, no para sacar conclusiones sobre Dbus.

| Dato                      | Valor                           |
| ------------------------- | ------------------------------- |
| Carpeta                   | muestra-sintetica               |
| Formato                   | v2                              |
| Inicio / fin (hora local) | 27/11 09:00:00 → 27/11 09:09:40 |
| Duración real             | 9 min 41 s                      |
| Rondas                    | 30 (intervalo previsto 20 s)    |
| Líneas                    | 8, 9, 29                        |
| Fuentes                   | GTFS-RT, SIRI                   |
| Filas de posiciones       | 318                             |

La resolución temporal está limitada por el intervalo de consulta (20 s): no se puede precisar el instante de publicación por debajo de ese margen.


## 1. Descargas: ¿llegan los ficheros?

| Fuente  | Consultas | Correctas    | Errores | Descarga (mediana) | Ficheros distintos | Repiten fichero anterior | Cambio de fichero cada (mediana) | Recepción − hora del fichero |
| ------- | --------- | ------------ | ------- | ------------------ | ------------------ | ------------------------ | -------------------------------- | ---------------------------- |
| GTFS-RT | 30        | 30 (100.0 %) | 0       | 0.2 s              | 7                  | 22 (73.3 %)              | 1 min 20 s                       | 1 min 33 s                   |
| SIRI    | 30        | 27 (90.0 %)  | 3       | 0.7 s              | 6                  | 20 (74.1 %)              | 1 min 30 s                       | no publica                   |

- **SIRI** · 3 × `HTTPError: 503 Service Unavailable (simulado)`

Rondas sin ninguna fuente disponible: **0** de 30. Rondas salvadas por una sola fuente: GTFS-RT 3


## 2. Cobertura: ¿qué vehículos y posiciones vienen?

| Fuente  | Línea | Vehículos | Viajes | Posiciones | Por consulta | Con hora GPS | Coord. válidas | Consultas OK sin buses |
| ------- | ----- | --------- | ------ | ---------- | ------------ | ------------ | -------------- | ---------------------- |
| GTFS-RT | 8     | 2         | 2      | 60         | 2.0          | 100.0 %      | 100.0 %        | 0 / 30                 |
| GTFS-RT | 9     | 2         | 2      | 60         | 2.0          | 100.0 %      | 100.0 %        | 0 / 30                 |
| GTFS-RT | 29    | 2         | 2      | 48         | 1.6          | 100.0 %      | 100.0 %        | 6 / 30                 |
| SIRI    | 8     | 2         | 2      | 54         | 2.0          | 100.0 %      | 100.0 %        | 0 / 27                 |
| SIRI    | 9     | 2         | 2      | 54         | 2.0          | 100.0 %      | 100.0 %        | 0 / 27                 |
| SIRI    | 29    | 2         | 2      | 42         | 1.6          | 100.0 %      | 100.0 %        | 6 / 27                 |


## 3. Actualización: ¿cada cuánto cambia la posición de un bus?

| Fuente  | Lecturas | Posiciones nuevas | Repetidas (misma hora y punto) | Retrocesos | Intervalo GPS (mediana) | p95        | Máx.       | Congelados > 5 min |
| ------- | -------- | ----------------- | ------------------------------ | ---------- | ----------------------- | ---------- | ---------- | ------------------ |
| GTFS-RT | 168      | 22                | 139 (82.7 %)                   | 1          | 2 min 00 s              | 2 min 00 s | 2 min 00 s | 0                  |
| SIRI    | 150      | 24                | 120 (80.0 %)                   | 0          | 2 min 00 s              | 2 min 00 s | 2 min 00 s | 0                  |

«Intervalo GPS» es el tiempo entre dos horas GPS distintas del mismo vehículo y viaje. Un máximo alto suele indicar paradas en cabecera o huecos de publicación. «Congelados» cuenta las veces que un bus siguió en el fichero más de 5 min con la misma posición: el mapa debe marcarlo como antiguo.


## 4. Frescura: ¿qué antigüedad tiene el punto al recibirlo?

| Fuente  | Momento                    | n   | Edad mediana | p95        | Máx.       | > 180 s | GPS en el futuro (>5 s) |
| ------- | -------------------------- | --- | ------------ | ---------- | ---------- | ------- | ----------------------- |
| GTFS-RT | todas las lecturas         | 168 | 2 min 29 s   | 3 min 12 s | 3 min 52 s | 17.9 %  | 0                       |
| GTFS-RT | al aparecer un punto nuevo | 22  | 1 min 32 s   | 1 min 32 s | 1 min 49 s | 0.0 %   |                         |
| SIRI    | todas las lecturas         | 150 | 2 min 13 s   | 3 min 13 s | 3 min 13 s | 14.7 %  | 0                       |
| SIRI    | al aparecer un punto nuevo | 24  | 1 min 33 s   | 2 min 07 s | 2 min 33 s | 0.0 %   |                         |

La edad «al aparecer» es la latencia mínima de la cadena: con qué antigüedad llega un punto la primera vez que lo vemos. Es lo mejor que podría mostrar el mapa.

**¿Dónde se acumula el retraso?** Para cada punto nuevo, tramo a tramo (hora GPS → hora declarada en el fichero → `Last-Modified` del servidor → nuestra descarga):

| Fuente  | Tramo              | n  | Mediana    | p95        | Máx.       |
| ------- | ------------------ | -- | ---------- | ---------- | ---------- |
| GTFS-RT | gps→fichero        | 22 | 48 s       | 49 s       | 49 s       |
| GTFS-RT | fichero→publicado  | 22 | 38 s       | 38 s       | 38 s       |
| GTFS-RT | gps→publicado      | 22 | 1 min 26 s | 1 min 27 s | 1 min 27 s |
| GTFS-RT | publicado→recibido | 22 | 5.2 s      | 5.2 s      | 25 s       |
| SIRI    | gps→publicado      | 24 | 1 min 27 s | 1 min 27 s | 1 min 27 s |
| SIRI    | publicado→recibido | 24 | 5.7 s      | 40 s       | 1 min 06 s |

«publicado→recibido» depende de nuestro intervalo de consulta (hasta un intervalo de espera). `Last-Modified` tiene resolución de 1 s.


## 5. Concordancia entre fuentes

| Dato                                                         | Valor                          |
| ------------------------------------------------------------ | ------------------------------ |
| Puntos (vehículo, viaje, hora GPS) en ambas fuentes          | 28                             |
| Solo en GTFS-RT                                              | 0                              |
| Solo en SIRI                                                 | 0                              |
| Distancia entre fuentes (mediana / máx.)                     | 0 m / 35 m                     |
| Desacuerdos > 1 m                                            | 1                              |
| Mismo punto con coordenadas que cambian dentro de una fuente | GTFS-RT: 0, SIRI: 1            |
| Quién publica antes el mismo punto                           | misma ronda: 27, SIRI antes: 1 |
| Adelanto cuando lo hay (rondas)                              | mediana 1, máx. 1              |

- Vehículo 9001 viaje 18100009000209200101 27/11 09:02:28: 35 m · GTFS-RT 43.321132,-1.976938 · SIRI 43.321447,-1.976938


## 6. Ventaja al combinar las dos fuentes

| Comparado con | Vehículo×ronda | Rondas con punto más nuevo al combinar | %     | Ganancia media cuando la hay | Ganancia máx. | Vehículos que esa fuente no tenía |
| ------------- | -------------- | -------------------------------------- | ----- | ---------------------------- | ------------- | --------------------------------- |
| Solo GTFS-RT  | 180            | 1                                      | 0.6 % | 2 min 00 s                   | 2 min 00 s    | 0                                 |
| Solo SIRI     | 180            | 0                                      | 0.0 % | 0 s                          | 0 s           | 0                                 |

Se simula lo que mostraría el mapa en cada ronda: la mejor hora GPS conocida por vehículo usando una sola fuente frente a usar ambas.


## 7. Saltos entre puntos sucesivos del mismo viaje

| Medida                    | n  | Mediana    | p95        | Máx.       |
| ------------------------- | -- | ---------- | ---------- | ---------- |
| Distancia                 | 21 | 144 m      | 215 m      | 435 m      |
| Tiempo entre horas GPS    | 21 | 2 min 00 s | 2 min 00 s | 2 min 00 s |
| Velocidad media implícita | 21 | 4.3 km/h   | 6.4 km/h   | 13.0 km/h  |

Saltos sin desplazamiento (< 10 m): 0 (0.0 %). Saltos con velocidad media > 80 km/h (sospechosos): 0. La media entre muestras no equivale a velocidad instantánea.


## 8. Campos opcionales: ¿cuáles vienen y cuáles no?

| Fuente  | Campo                                  | Estado               | Relleno | Valores más frecuentes                                                                      |
| ------- | -------------------------------------- | -------------------- | ------- | ------------------------------------------------------------------------------------------- |
| GTFS-RT | Sentido (direction_id / DirectionRef)  | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Parada de referencia                   | ✅ viene y varía      | 100.0 % | 15 valores distintos                                                                        |
| GTFS-RT | Referencia de entidad                  | ✅ viene y varía      | 100.0 % | 8001 (30), 8002 (30), 9001 (30)                                                             |
| GTFS-RT | Velocidad publicada                    | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Ocupación publicada                    | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Ocupación en %                         | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Rumbo (bearing)                        | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Estado respecto a la parada            | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Secuencia de parada                    | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Inicio del viaje                       | ❌ nunca viene        | 0.0 %   |                                                                                             |
| GTFS-RT | Hora de registro SIRI (RecordedAtTime) | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Sentido (direction_id / DirectionRef)  | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Parada de referencia                   | ✅ viene y varía      | 100.0 % | 15 valores distintos                                                                        |
| SIRI    | Referencia de entidad                  | ✅ viene y varía      | 100.0 % | 8001 (27), 8002 (27), 9001 (27)                                                             |
| SIRI    | Velocidad publicada                    | ⚠️ constante «0»     | 100.0 % | 0 (150)                                                                                     |
| SIRI    | Ocupación publicada                    | ⚠️ constante «empty» | 100.0 % | empty (150)                                                                                 |
| SIRI    | Ocupación en %                         | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Rumbo (bearing)                        | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Estado respecto a la parada            | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Secuencia de parada                    | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Inicio del viaje                       | ❌ nunca viene        | 0.0 %   |                                                                                             |
| SIRI    | Hora de registro SIRI (RecordedAtTime) | ✅ viene y varía      | 100.0 % | 2026-11-27T07:58:28.000Z (18), 2026-11-27T07:58:31.000Z (18), 2026-11-27T08:02:28.000Z (18) |

- SIRI: en 17 de 17 saltos de más de 100 m la velocidad publicada era 0.


## 9. Cruce con el GTFS estático (destino, sentido, trazado)

GTFS: GTFS estático en caché (0.1 h). Versión 20261123071158, vigencia 20261123–20270119.

| Comprobación                                                        | Resultado           |
| ------------------------------------------------------------------- | ------------------- |
| Viajes en tiempo real que existen en trips.txt                      | 6 / 6 (100.0 %)     |
| … y cuya ruta coincide con la línea publicada                       | 6 / 6               |
| Paradas de referencia que existen en stops.txt                      | 15 / 15 (100.0 %)   |
| Parada de referencia dentro del patrón del viaje                    | 318 / 318 (100.0 %) |
| Distancia del punto GPS al trazado del viaje (mediana / p95 / máx.) | 0 m / 0 m / 0 m     |
| Puntos a más de 50 m / 150 m del trazado                            | 0 / 0 de 28         |
| Sentido informado en tiempo real (filas)                            | GTFS-RT: 0, SIRI: 0 |

Si los viajes cruzan con trips.txt, el destino (trip_headsign), el sentido (direction_id) y el trazado (shape_id) se obtienen del GTFS estático aunque el tiempo real no los publique.


## 10. Veredicto: ¿hay base para un proyecto de localización?

|    | Criterio                                       | Observado                                                 | Lectura                                |
| -- | ---------------------------------------------- | --------------------------------------------------------- | -------------------------------------- |
| ✅  | Disponibilidad GTFS-RT                         | 100.0 % correctas                                         | estable                                |
| ⚠️ | Disponibilidad SIRI                            | 90.0 % correctas                                          | conviene una fuente de respaldo        |
| ✅  | Posiciones utilizables (hora GPS y coordenada) | 100.0 % de 318                                            | casi todas usables                     |
| ✅  | Todas las líneas con vehículos                 | sí                                                        | cobertura completa                     |
| ⚠️ | Frescura del punto nuevo (mediana)             | 1 min 32 s                                                | útil si se muestra la edad             |
| ⚠️ | Cadencia de posiciones nuevas (mediana)        | 2 min 00 s                                                | a saltos: no animar el icono           |
| ℹ️ | Redundancia entre fuentes                      | 28 puntos comunes, 1 desacuerdos, mejoras al combinar 1/0 | combinar aporta algo: mantener ambas   |
| ✅  | Cruce de viajes con GTFS estático              | 100 %                                                     | destino, sentido y trazado disponibles |
| ✅  | Ajuste GPS al trazado (p95)                    | 0 m                                                       | GPS coherente con el recorrido         |
| ℹ️ | Velocidad en GTFS-RT                           | no viene                                                  | no utilizable                          |
| ℹ️ | Ocupación en GTFS-RT                           | no viene                                                  | no utilizable                          |
| ℹ️ | Velocidad en SIRI                              | constante '0'                                             | no informativa                         |
| ℹ️ | Ocupación en SIRI                              | constante 'empty'                                         | no informativa                         |

**Resultado: hay base, con 3 reservas a vigilar.** Muestra sintética: el veredicto solo valida que el análisis funciona.
