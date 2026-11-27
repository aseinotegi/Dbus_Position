# Dbus en el mapa · Glosario y encargo para Codex en VS Code

## Encargo listo para pegar

> Lee este documento completo y crea en el espacio de trabajo de VS Code un prototipo local para **ver los autobuses de Dbus de las líneas 8, 9 y 29 en un mapa de Donostia**. El caso de uso es abrir la web, elegir una línea y ver por dónde iba cada autobús y de cuándo es esa posición. Implementa también una forma de analizar las capturas de dos horas para decidir cuánto valor aporta el mapa.
>
> Inspecciona primero los archivos del proyecto. Si está el ZIP `Captura-DBus-Windows.zip` o está descomprimido, reutiliza sus lectores de SIRI y GTFS‑RT y conserva la posibilidad de lanzar la captura por separado en Windows. Si hay logs, analiza los que encuentres. Si faltan, valida con muestras controladas identificadas como tales. Usa las fuentes, el contrato de datos y los criterios de este documento. Implementa y verifica el prototipo. Deja en el README los comandos reales para arrancarlo, captar datos y analizar los resultados.

## Qué queremos construir

- Una web móvil sencilla con un mapa, un filtro por línea y marcadores para los vehículos observados. Cada marcador debe mostrar línea, última hora GPS y antigüedad. El destino, sentido y parada de referencia pueden mostrarse cuando el dato exista y esté interpretado correctamente.
- Trazados por sentido y paradas mediante **GTFS estático**. Para dibujar los recorridos, usar `shapes.txt` enlazado a `trips.txt` mediante `shape_id`. Si falta la geometría, mantener el mapa de posiciones y explicar el estado en la interfaz.
- Una pantalla de diagnóstico o un informe de consola para responder cuál de las fuentes se adelanta, cuánto se gana combinándolas y cuántas veces los puntos llegan viejos, se repiten o discrepan.

La app oficial de Dbus ya cubre bien las llegadas por parada. La diferencia que queremos comprobar es si **ver el autobús en un mapa** ayuda a decidir si salir hacia la parada. En la revisión de Bide+ vimos mapas de recorridos y previsiones de llegada. El objetivo de este piloto es mostrar claramente la **última posición GPS observada**, con su edad. [App oficial Dbus](https://dbus.eus/es/usuarios/aplicaciones-dbus/) · [Línea 29 en Bide+](https://www.bideplus.eus/lines/29?red=dbus)

## Fuentes y archivos de referencia

| Recurso | Qué aporta |
| --- | --- |
| [Catálogo oficial de Moveuskadi](https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-horarios-paradas-calendario-tarifas-etc/) | Índices y descargas por operador y formato. |
| [Dbus en el NAP de Transportes](https://nap.transportes.gob.es/ConjuntoDato/Detail/995) | Ficha oficial con GTFS estático, posiciones, actualizaciones de viaje y alertas. |
| [Posiciones Dbus en GTFS‑RT](https://opendata.euskadi.eus/transport/moveuskadi/dbus/gtfsrt_dbus_vehicle_positions.pb) | Fichero binario Protocol Buffers con posiciones por vehículo. |
| [Posiciones Dbus en SIRI](https://opendata.euskadi.eus/transport/moveuskadi/dbus/siri_dbus_vehicle_monitoring.xml) | Fichero XML `VehicleMonitoring` con posiciones por vehículo. |
| [GTFS estático de Dbus](https://opendata.euskadi.eus/transport/moveuskadi/dbus/gtfs_dbus.zip) | Rutas, viajes, paradas, geometrías y calendario. Validar el acceso y la disponibilidad de cada fichero al usarlo. |
| [Actualizaciones de viaje GTFS‑RT de Dbus](https://opendata.euskadi.eus/transport/moveuskadi/dbus/gtfsrt_dbus_trip_updates.pb) | Fuente opcional para previsiones de llegada. Puede incorporarse después del piloto del mapa. |
| [Captura-DBus-Windows.zip](https://chatgpt.com/library?file_id=libfile_5db61bc618d8819197915b2364e60f65&account_id=personal) | Capturador existente. Copiar o descomprimir en el espacio de trabajo de VS Code para reutilizarlo. |
| [Mapa de datos públicos de España y Euskadi](https://chatgpt.com/library?file_id=libfile_e6d8cdf28c288191a64f4e8ac2a75f0d&account_id=personal) | Investigación previa de 51 fuentes y 10 ideas. El piloto se centra en Dbus. |

Los enlaces de posiciones redirigen al almacenamiento de Euskadi. El capturador existente usa las URL finales. Atribuir [Dbus / Open Data Euskadi, vía Moveuskadi](https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-horarios-paradas-calendario-tarifas-etc/) y consultar las condiciones de la fuente antes de publicar el prototipo. [Licencia de datos del NAP](https://nap.transportes.gob.es/licencia-datos)

## Glosario y correspondencia de campos

| Término | GTFS‑RT | SIRI | Cómo se usa |
| --- | --- | --- | --- |
| **Línea** | `VehiclePosition.trip.route_id` | `RouteRef` o `LineRef` si falta | Filtrar las líneas `8`, `9` y `29`. En las pruebas el valor publicado coincidía con el número visible. |
| **Vehículo** | `VehiclePosition.vehicle.id` | `VehicleRef` | Identificador publicado por Dbus. Sirve para seguir y emparejar un bus entre fuentes. El `821` es un ejemplo observado. |
| **Viaje** | `VehiclePosition.trip.trip_id` | `DatedVehicleJourneyRef` o `VehicleJourneyRef` | Una salida concreta. El mismo vehículo puede cambiar de viaje y sentido. Separar el historial por viaje para medir desplazamientos. |
| **Entidad** | `FeedEntity.id` | `VehicleMonitoringRef` en el registro actual | Referencia del registro de cada fuente. Conservarla para diagnóstico. Para el cruce principal usar el identificador del vehículo. |
| **Hora GPS** | `VehiclePosition.timestamp` | `LocationRecordedAtTime` | Momento de la medición de la posición. Priorizar el mayor valor válido del mismo vehículo y viaje. |
| **Hora del fichero** | `FeedHeader.timestamp` | `ResponseTimestamp` si está presente | Momento declarado por el productor. Puede ser distinto del momento de medición del GPS. |
| **Hora de publicación HTTP** | `Last-Modified` si existe | `Last-Modified` si existe | Ayuda a identificar cambios del fichero. Una publicación nueva puede repetir una posición antigua. |
| **Hora de recepción** | Capturada por el lector | Capturada por el lector | UTC al completar la descarga. Sirve para medir cuándo vimos el dato. |
| **Antigüedad** | Recepción menos hora GPS | Recepción menos hora GPS | En el mapa se calcula con la hora actual, así aumenta entre consultas aunque el fichero no cambie. |
| **Latitud y longitud** | `position.latitude` y `position.longitude` | `VehicleLocation/Latitude` y `Longitude` | Coordenadas geográficas. GeoJSON usa `[longitud, latitud]`. |
| **Sentido** | `trip.direction_id` si existe | `DirectionRef` si existe | El destino visible se obtiene del viaje y de su patrón de paradas o de GTFS estático. Evitar asignar un significado universal a `0` y `1`. |
| **Parada de referencia** | `stop_id`, `current_stop_sequence` y `current_status` donde existan | `MonitoredCall/StopPointRef` | Puede cambiar al avanzar el bus. El significado depende del estado y de la fuente. En caso de duda, mostrar «parada de referencia». |
| **Velocidad publicada** | `position.speed`, en m/s | `Velocity` | Conservar el valor bruto. Los ceros observados en SIRI aportaron poca información. |
| **Ocupación publicada** | `occupancy_status` y `occupancy_percentage`, opcionales | `Occupancy` | Conservar código o texto y porcentaje, cuando exista. Una celda vacía significa que no vino informado. Mantener separados el campo ausente, el `0` y `empty`. |
| **Avance entre puntos** | Distancia en línea recta entre mediciones del mismo viaje | Igual | Diagnóstico de saltos y coherencia. La media entre muestras no equivale a velocidad instantánea. |

[Especificación de referencia GTFS‑RT](https://gtfs.org/documentation/realtime/reference/) · [Posiciones de vehículos en GTFS‑RT](https://gtfs.org/documentation/realtime/feed-entities/vehicle-positions/) · [Referencia del GTFS estático](https://gtfs.org/documentation/schedule/reference/)

## Resultados que ya medimos

Pruebas del **27 de noviembre de 2026**, hora local de Donostia. Usar los resultados como referencia de una muestra corta y comprobar si se repiten en capturas más largas.

| Prueba | Resultado observado |
| --- | --- |
| SIRI, línea 29, 08:52–08:58 | 19 consultas, 3 vehículos y 4 lotes distintos. Entre posiciones nuevas del mismo bus pasaron **1 min 54 s a 2 min 04 s**. Edad mediana **2 min 38 s**. Saltos medidos de **311 m y 586 m** entre pares del mismo viaje. |
| GTFS‑RT y SIRI en paralelo, línea 29, 09:06–09:11 | 22 rondas y 3 vehículos. Las **66 comparaciones** coincidieron en coordenadas y hora GPS, con **0 m** de diferencia. Los puntos nuevos llegaron ya con **1 min 36 s a 1 min 52 s** de antigüedad. Mayor salto medido en la muestra **533 m** en **1 min 56 s**. |
| Comparación adicional de toda la flota en esa misma prueba | **2.252 comparaciones** coincidieron en hora GPS y coordenadas. `Last-Modified` difirió hasta **1 s** entre formatos, con las mismas lecturas. Apunta a que ambas publicaciones derivan del mismo dato operativo, sin confirmar en qué parte de la cadena se acumula el retraso. |
| Velocidad y ocupación en SIRI, lotes de alrededor de las 09:37 y 09:39 | Los **188 registros de vehículo** mostraron velocidad `0` y ocupación `empty`. El bus **824 de la línea 8** se desplazó **736 m en 2 min 03 s** entre dos posiciones del mismo viaje y seguía mostrando `0` en ambos puntos. Varias referencias de parada sí cambiaron. Queda por verificar empíricamente qué recibe GTFS‑RT en velocidad y ocupación. |

En la muestra, alternar fuentes dio **0 s de ventaja para la posición GPS**. La interfaz debe anunciar la edad del punto y tratar ambos formatos como vías de acceso potencialmente redundantes. El fallo de conexión observado al probar el capturador desde la sesión de Windows fue de validación de certificado. El lanzador y la lectura de los dos formatos se probaron con muestras controladas. La captura local de dos horas aún no se ha analizado.

## Implementación del piloto

1. **Reutilizar el capturador.** El ZIP trae `monitor_dbus.py`, `Iniciar-DBus.cmd` y `LEEME.md`. Funciona con Python 3.8 o posterior y biblioteca estándar. Consulta ambas fuentes cada **20 s** durante **120 min** por defecto. `Iniciar-DBus.cmd --minutos 1` permite una prueba corta. Cada sesión crea su carpeta en `logs` y conserva las consultas repetidas y fallidas. Los logs quedan disponibles al detener con `Ctrl+C`.
2. **Leer ambas fuentes en el servidor local.** Usar una sola rutina de consulta compartida por toda la interfaz. No repetir una descarga de Moveuskadi por cada navegador. Aplicar tiempos de espera y registrar errores por fuente. Si el repositorio está vacío, usar Python para el servidor y HTML, CSS y JavaScript para la interfaz, con una biblioteca de mapas como Leaflet. Considerar estas tecnologías un punto de partida.
3. **Normalizar y deduplicar.** Usar identificadores de línea, vehículo y viaje como cadenas. Validar coordenadas y fechas. Conservar cada lectura bruta en el registro. Para la vista, mantener un solo marcador por vehículo. Si llegan dos puntos iguales con la misma hora GPS, conservar uno. Si los puntos son distintos con la misma hora, registrar la distancia y mantener el punto ya mostrado para evitar que el marcador oscile. Si cambia el viaje, iniciar un tramo nuevo y evitar que una lectura antigua del viaje anterior lo sustituya.
4. **Elegir por hora GPS.** Actualizar un marcador solo con una medición GPS válida más reciente. Usar SIRI como respaldo cuando GTFS‑RT falle, o viceversa si SIRI trae una posición más reciente. Una posición sin hora GPS se conserva para diagnóstico. No usar la hora de recepción ni la hora del fichero para convertirla en una posición actual. `Date`, `Last-Modified`, `ETag` y SHA‑256 sirven para analizar entregas y repeticiones.
5. **Mostrar la última posición con su edad.** Etiquetas posibles «Última posición hace 2 min» y «Posición antigua». Usar **180 s** como umbral inicial configurable para marcar un punto antiguo. Mantener visible el estado cuando falten datos y dejar el marcador en su última coordenada observada mientras no llegue una nueva. Para este piloto, no mover los iconos con posiciones inventadas ni mostrar velocidad y ocupación al público mientras su calidad siga pendiente.
6. **Analizar la captura.** Comparar las fuentes por línea, vehículo, viaje y hora GPS. Medir las métricas de la tabla inferior. Identificar las observaciones repetidas y separar los fallos HTTP de las respuestas válidas que traen cero vehículos para una línea. El intervalo de consulta limita cuánto podemos precisar el instante de publicación.

### Archivos de sesión

| Archivo | Qué leer |
| --- | --- |
| `sesion.json` | Líneas, fuentes, intervalo, inicio, duración y `version_formato`. Admitir la versión anterior, que puede carecer de columnas de velocidad y ocupación. |
| `posiciones.csv` | `ciclo`, `fuente`, `linea`, `vehiculo_id`, `viaje_id`, `sentido`, `parada_ref`, `entidad_ref`, `gps_utc`, `recepcion_utc`, `latitud`, `longitud`, `coordenada_valida`, `antiguedad_s`, `velocidad_publicada`, `ocupacion_publicada` y `ocupacion_porcentaje`. |
| `consultas.csv` | Una fila por ciclo y fuente. Estado, código HTTP, hora de solicitud y recepción, `hora_feed_utc`, `fecha_http`, `last_modified`, `etag`, bytes, `sha256`, recuentos por línea y error. |

| Medida | Qué calcular |
| --- | --- |
| **Cobertura** | Vehículos distintos por línea, posiciones con hora válida, consultas correctas, con error y vacías. |
| **Actualización** | Mediana, p95 y máximo de los intervalos entre mediciones nuevas por vehículo y viaje. Cuántas consultas devuelven la misma posición y hora. |
| **Frescura** | Mediana, p95 y máximo de la edad al recibir cada punto, por fuente. |
| **Concordancia** | Distancia entre coordenadas del mismo vehículo y viaje con la misma hora GPS. Registrar desacuerdos con ambos valores. |
| **Ventaja al combinar** | Por ronda y vehículo, comparar la mejor hora GPS de ambos con la que habría mostrado usando solo GTFS‑RT o solo SIRI. Medir segundos ganados y posiciones recuperadas cuando una fuente falte. |
| **Saltos y campos opcionales** | Distancias y velocidades medias entre puntos sucesivos del mismo viaje. Resumir velocidad y ocupación por fuente, distinguiendo campos ausentes, valores constantes y variaciones observadas. |

## Criterios de aceptación

- Puedo iniciar el proyecto en Windows siguiendo el README. El mapa permite seleccionar las líneas **8, 9 y 29**, muestra al menos las posiciones disponibles y enseña cuándo se midieron. La UI indica si usa una captura de prueba o datos actuales.
- Dos fuentes con la misma lectura muestran **un marcador**. Una lectura más vieja nunca hace retroceder el marcador. Si un fichero se interrumpe, el otro sigue aportando posiciones válidas y las antiguas conservan su etiqueta de antigüedad.
- Una captura de dos horas y una sesión corta se pueden ejecutar por separado. El análisis acepta los CSV existentes y distingue estado de descarga, hora GPS y hora del fichero. Si el servidor público no es accesible, la app comunica ese fallo y se puede verificar con muestras locales identificadas.
- La documentación etiqueta la atribución de datos y del mapa y deja constancia de las pruebas realizadas y de las que queden pendientes. Si falta geometría o solo hay registros antiguos, la interfaz lo muestra.
