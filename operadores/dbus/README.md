# Dbus (Donostia)

| | |
| --- | --- |
| Servicio Docker | `dbus` (`docker compose logs -f dbus`) |
| Esquema PostgreSQL | `dbus` |
| Datos en disco | `${DATOS}/operadores/dbus/` (originales comprimidos, GTFS, estado) |
| Carpetas de Moveuskadi | `dbus` |

## Qué publica

Posiciones GTFS-RT y SIRI cada ~2 min (≈100 buses), retraso de la próxima parada (TripUpdates), alertas, SIRI EstimatedTimetable/SituationExchange y GTFS.

Detalles comprobados con el histórico:

- El retraso de TripUpdates llega como **retraso de salida** (`salida_retraso`), en minutos enteros.
- Los `trip_id` se repiten cada día del mismo tipo: un viaje real es (trip_id, fecha de servicio).
- En cabecera (bus esperando para salir) Dbus publica retrasos de varios minutos que no se cumplen.

## Estructura

- `backend/fuentes.py`: qué fuentes le pertenecen (lo usa el registro de `operadores/__init__.py`).
- `despliegue/compose.yml`: su contenedor (hereda la base común de `plataforma/despliegue/recolector.yml`).
- `backend/`: seguimiento de flota, histórico, predicción, auditoría de datos y servidor del mapa.
- `frontend/`: mapa web y móvil con el estilo de la app.
- `muestras/`: muestra **sintética** para probar sin red.

Órdenes: `python -m operadores.dbus <mapa|capturar|analizar|inventario|historico|evaluar>`.

## Mapa en vivo y simulación

| Servicio | Dirección | Qué hace |
| --- | --- | --- |
| `dbus-mapa` | `http://<API_HOST>:8002` (`MAPA_PUERTO`) | Todas las líneas en vivo, leyendo de PostgreSQL lo que guarda el recolector |
| `dbus-simulacion` | `http://<API_HOST>:8003` (`SIMULACION_PUERTO`) | Reproduce una mañana real a ×10 y puntúa las previsiones contra el paso real |

- **Llegada a una parada**: horario + retraso del bus medido con su GPS; en cabecera no sale antes de su hora.
  Al lado, «Dbus diría X min» cuando la app actual daría otra cosa.
- **Bus en el mapa**: icono orientado con su línea y «hace X min»; la posición estimada avanza con los tiempos de
  tramo del histórico y vuelve a la real con cada GPS.
- **Simulación**: `SIMULACION_INICIO` (`auto` = la última mañana completa 07:30–10:30, o `AAAA-MM-DD HH:MM`),
  `SIMULACION_MINUTOS` y `SIMULACION_RITMO`. El modelo de tramos se entrena sin el día simulado. El marcador
  compara cada previsión hecha al recibir un GPS con la hora a la que el bus pasó de verdad.
- `/movil.html` muestra la vista de teléfono; `?yo=43.3215,-1.9785` fija una ubicación de ejemplo.

### Caché y compresión de las respuestas JSON (#529)

Todas las respuestas JSON salen con gzip si el navegador lo acepta (`Accept-Encoding`, desde 1.400 bytes) y con
`Vary: Accept-Encoding`. Lo que no cambia se serializa y comprime una vez; el directo, una vez por respuesta
guardada (paso de `plan.edad_s`), no por petición. `Cache-Control` por ruta:

| Ruta | `Cache-Control` | Huella |
| --- | --- | --- |
| `/api/datos` (con o sin `linea`) | `public, max-age=0, s-maxage=5` (igual para todos; Cloudflare puede guardarlo 5 s) | no |
| `/api/lineas`, `/api/rutas`, `/api/recorrido?shape=` (si existe) | `public, max-age=60, s-maxage=3600` | `ETag` débil, 304 |
| `/api/plan/vias`, `/api/plan/bidegorris` | `public, max-age=60, s-maxage=` lo que le queda a la copia del mapa (≤ 3600) | `ETag` débil, 304 |
| `/api/plan/paradas`, `/api/plan/lineas?grupo=&dias=`, `/api/plan/estaciones?grupo=` | `public, max-age=60, s-maxage=` lo que le queda, sin pasar de la medianoche de Madrid (≤ 3600) | `ETag` débil, 304 |
| Todo lo demás (`/api/cercanas`, `/api/parada`, `/api/plan/planificar`, `lugares`, `directos`, `parada`, `linea`, `horario`, `tramo`, `favoritas`, `avisos`, `bici`, `vehiculos`, errores, otras variantes de consulta) | `no-store` | no |

Lo fijo lo guarda el navegador como mucho un minuto (`max-age`, nunca más que lo que queda) y Cloudflare lo que le
queda de verdad (`s-maxage`): una purga de Cloudflare llega a todos en un minuto. Las copias del planificador
guardadas en el mapa salen con el tiempo que les queda, no con el que tenían al pedirlas (#548), así que mapa y
Cloudflare juntos no pasan de una hora, y lo «de hoy» caduca a medianoche en todos los sitios a la vez. En el último
segundo del día no se guarda.

Solo los 200 (y sus 304) son públicos: un 429, 503, 404 o 416 sale siempre con un único `no-store`, para que
Cloudflare no reparta un «ocupado» a todo un centro de datos. `/fondo/gipuzkoa.pmtiles` sigue con
`public, max-age=86400` y, sin `Range`, se sirve entero leído y enviado a trozos de 256 KB (Cloudflare lo pide así
para guardarlo; antes era 416). `/api/plan/linea` no es fija: lleva las próximas salidas.
Nada que lleve la ubicación o la consulta de una persona es público. Las cinco capas del planificador de la tabla se
guardan también en el mapa (`CacheFijas`, 64 claves como mucho, solo respuestas 200, una petición al planificador
por clave aunque lleguen cien a la vez). **Si el directo llega de una caché** (Cloudflare), la cabecera `Age` dice los
segundos que lleva guardado: el navegador debe sumarlos a `plan.edad_s` y a la edad de `reloj_utc`, o verá los buses
hasta 5 s por detrás.

**Tope de búsquedas (#529)**: como mucho `BUSQUEDAS` (8) búsquedas de viaje (`/api/plan/planificar`) y
`HACIA_PLANIFICADOR` (24) peticiones de cualquier ruta esperando al planificador a la vez
(`plataforma/comun/limites.py`). Por encima, 503 al momento con `Retry-After: 5` y
`{"detail": "…", "ocupado": true}`; el directo y lo demás del mapa siguen con sus 48 huecos.

### Posición sobre el trazado en `/api/datos` (`via`, y `via.plan` con `--plan-dibujo`)

Cada vehículo situado sobre su recorrido lleva `via = {"shape", "m_gps", "m"}`: metros a lo largo del trazado
`shape` (la escala de `/api/recorrido`) del último GPS y de donde se dibuja el bus en `reloj_utc`; `m` nunca baja
dentro del mismo viaje.

Con la opción `--plan-dibujo` (#326 y orden #334; apagada por defecto salvo con la variable de entorno
`MAPA_PLAN_DIBUJO` a `1`, `si` o `true`, orden #350; con `0`, sin ella o con otro valor, la respuesta es la de
siempre y el registro dice al arrancar «Plan de movimiento (--plan-dibujo): encendido/apagado»), `m` sale
del dibujo en marcha de cada GPS (`Predictor.dibujo(..., marcha=True)`: a velocidad de marcha entre paradas y
semáforos y esperas solo en ellos) y `via` añade `plan`, versión 1 (la respuesta lleva
`"plan": {"version": 1, "paso_s": 1, "horizonte_s": 30, "edad_s": 0.4}` en la raíz para que el navegador sepa qué
contrato sigue):

```json
"via": {"shape": "…", "m_gps": 1234.5, "m": 1300.0, "plan": {"paso_s": 1, "metros": [1300.0, 1309.0, …]}}
```

- `metros[i]`: metros donde estará el bus `i · paso_s` segundos de reloj después de `reloj_utc` (en una simulación
  con `ritmo` ×10, segundos de la simulación). Siempre 31 valores con un decimal (unos 300 bytes por vehículo);
  entre dos, interpolación lineal; iguales seguidos = espera.
- `metros[0] = m` y la lista nunca baja.
- `edad_s`: segundos de reloj entre `reloj_utc` (cuando se calculó la respuesta) y su envío. La respuesta se
  reutiliza durante `GUARDAR_RESPUESTA_S` (1 s de la máquina, misma ronda), así que el navegador pone el segundo
  `edad_s` del plan (interpolado) en el instante en que la recibe. Ignorarlo cuesta como mucho 1 s de retraso.
  Va en pasos de 0,2 s (`PASO_EDAD_S`, #529): así cada cuerpo se serializa y se comprime una vez por paso.
- Con el mismo GPS, el plan de cada petición continúa el de la anterior (el dibujo se hace una vez por GPS y se
  guarda).
- **GPS nuevo del mismo viaje**: arranca en `visto`, la primera petición que lo encuentra (hasta `--intervalo` s
  después de recibirlo; entre medias el navegador ha seguido el plan anterior). `base` = máx(dibujo anterior en
  `visto`, `m` ya servido); el dibujo nuevo se hace como si el GPS se hubiera recibido en `visto`, con la retención
  contada desde la recepción real (`RETENER_TRAS_S − (visto − recibido)`). El plan nuevo empieza en
  máx(estimación, `base`): nunca por detrás de lo que el navegador ya ha avanzado, y si el GPS lo deja detrás sigue
  en marcha hasta la parada o semáforo siguiente y espera allí (regla del candidato M).
- Coste acotado: un dibujo por vehículo y GPS y, como mucho una vez por segundo, 31 posiciones por vehículo (unos
  25 ms más con 150 buses en la Raspberry). Con 150 buses y 8 hilos, ~106 peticiones/s guardando la respuesta
  frente a ~20/s sin guardarla (sin la opción, ~40/s). Como mucho `MAX_DIBUJOS` dibujos guardados; se borran los de
  vehículos que la fusión olvida, los de GPS de más de `MAX_ESTIMACION_S` y todos (con las respuestas guardadas) al
  reiniciar una simulación o reproducción.
- Sin la opción la respuesta es exactamente la de antes (ni `plan`, ni dibujos, ni respuesta guardada). Un navegador sin soporte ignora
  `plan`; uno con soporte, ante una respuesta sin `plan`, se comporta como antes.
- **Retoques del plan (#358)**: con el plan encendido, `MAPA_PLAN_V2` (`abc`, `V1`, `V2` o `V3`; también
  `--plan-v2`) dibuja con esa variante de `perfil_movimiento.VARIANTES_P3`: semáforos agrupados, tope de espera en
  semáforo contando desde que el bus ya estaba quieto (`espera_desde`) y, en el primer GPS de otro viaje del mismo
  vehículo dibujado hace ≤ 900 s, salida desde donde se dibujaba si está a ≤ 150 m del trazado nuevo. El contrato
  no cambia (`plan.version` 1). Vacía, `0` u otro valor: apagada, respuesta idéntica. El registro dice al arrancar
  «Plan v2: apagado» o la variante.

En local, contra cualquier PostgreSQL con el esquema `dbus`:

```bash
python -m operadores.dbus mapa --origen postgres --lineas todas
python -m operadores.dbus mapa --origen postgres --lineas todas --simular "2026-11-30 07:30" --ritmo 10
```

### Edad del dato de los trenes en `/api/plan/parada` y `/api/plan/vehiculos` (#537 D)

Campos añadidos al contrato `v1` (los clientes que no los lean siguen igual):

- `/api/plan/parada`: cada paso lleva `edad_s`, en segundos al responder, desde el último dato del operador sobre ese
  viaje. Renfe y Euskotren: la última lectura de su feed en que salió el viaje (`viajes_vistos`). Dbus: su último
  GPS. `null` en los pasos de horario (`tiempo_real` false).
- `/api/plan/vehiculos`: cada tren lleva `edad_prevision_s`, la misma edad para la hora prevista, en el instante de
  `instante_utc`. `edad_s` sigue siendo la del GPS. `null` sin tiempo real.

Si el feed del operador no cambia (304 o el mismo contenido), la edad sigue creciendo: el operador no ha generado
un fichero nuevo. Un tren de Renfe que deja de salir en su feed pasa a horario a los 2 min (#538).

## Análisis diario y margen de confianza (`dbus-analisis`)

Cada día a las 04:30 (`ANALISIS_HORA`), con los últimos 14 días (`ANALISIS_DIAS`):

- Evalúa las llegadas y la posición del bus (`evaluar`, `evaluar-posicion`) con validación cruzada por día.
- Recalcula el **margen de confianza** de cada llegada: percentiles 10–90 del error por antelación, cabecera/en
  ruta y línea. Se comprueba en un día no usado para calibrar (objetivo: la llegada real dentro del margen el 80 %
  de las veces; 1/12: 79 %). El mapa lo relee solo y muestra «4–7 min».
- Añade una línea a `metricas_diarias.jsonl` (nuestra previsión frente a Dbus, día a día) y deja el resumen que el
  vigilante incluye en el aviso de las 09:00.

Todo queda en `${DATOS}/operadores/dbus-analisis/` (`informes/`, `calibracion_llegadas.json`,
`metricas_diarias.jsonl`). Una pasada inmediata: `docker compose exec dbus-analisis python -m operadores.dbus analisis-diario --ahora`.

## Evaluación de previsiones (`evaluar`)

Reproduce el pasado con el histórico de PostgreSQL: en cada posición GPS recibida se prevé la llegada a las
próximas paradas con la información de ese momento y se compara con la hora real de paso (interpolada entre GPS).
Compara: solo horario, Dbus (horario + su retraso), horario + retraso medido por GPS y modelo de tramos
(entrenado con los demás días). Resultados por antelación, cabecera/en ruta, franja, tipo de día, fecha y línea.

```bash
docker compose run --rm --no-deps dbus python -m operadores.dbus evaluar --dias 7
docker compose run --rm --no-deps dbus python -m operadores.dbus evaluar --lineas 8,9,29 --guardar-modelo
```

El informe queda en `${DATOS}/operadores/dbus/informes/evaluacion-<fecha>/` (`evaluacion.md`, `resumen.csv`,
`evaluacion.json`). `--guardar-modelo` guarda además `modelo_tramos.json` con todos los días, el que usa el mapa.

Primera evaluación (27–30/11, 592.005 previsiones, todas las líneas): error medio de Dbus 2:40 y 54 % a ≤ 2 min;
solo horario 2:10; **horario + retraso medido por GPS 1:14 y 82 % a ≤ 2 min**; modelo de tramos con 3 días 1:20.
