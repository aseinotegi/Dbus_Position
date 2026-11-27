# Captura de Dbus · líneas 8, 9 y 29

> **Documento histórico** (capturador original). Hoy la captura se lanza con `python -m operadores.dbus capturar`
> o con `operadores/dbus/despliegue/windows/Iniciar-Captura.cmd`, y las sesiones se guardan en `datos/capturas/`. Ver el README.

Descomprime el ZIP en una carpeta donde puedas escribir y haz doble clic en **Iniciar-DBus.cmd**. Déjalo abierto durante dos horas, con el equipo despierto y conectado a internet. `Ctrl+C` termina la captura y conserva los datos ya escritos. El lanzador busca Python 3.8 o posterior, incluida la instalación que trae Codex en este PC. El script usa la biblioteca estándar de Python.

Para comprobar la conexión durante un minuto, abre PowerShell en la carpeta descomprimida y ejecuta:

```powershell
.\Iniciar-DBus.cmd --minutos 1
```

La configuración por defecto consulta en paralelo GTFS-RT y SIRI cada 20 segundos. Ambos ficheros contienen la flota de Dbus. La captura filtra las líneas 8, 9 y 29 y guarda los datos publicados de cada vehículo que encuentre en ellas. En pantalla verás los recuentos por línea o los errores de conexión. Los fallos se registran y la siguiente ronda se intenta igualmente.

Al acabar, comprime la carpeta de la sesión que se muestra en pantalla, dentro de **logs**, y adjúntala al chat. Cada ejecución crea su propia carpeta.

| Archivo | Contenido |
| --- | --- |
| `posiciones.csv` | Una fila por vehículo, fuente y consulta, con línea, identificador de vehículo, identificador de viaje, coordenadas, hora GPS, hora de recepción y antigüedad calculada. Sentido, parada y referencia de entidad se incluyen donde estén disponibles. |
| `consultas.csv` | Una fila por consulta y fuente, incluso si falla. Incluye horas, código HTTP, tamaño, huella del fichero, `Last-Modified` y recuentos por línea. |
| `sesion.json` | Inicio local, duración, intervalo y direcciones de las fuentes. |

## Cómo se identifica cada autobús

| Campo | GTFS-RT | SIRI | Uso |
| --- | --- | --- | --- |
| Línea | `trip.route_id` | `RouteRef`, con `LineRef` como alternativa si falta | Seleccionar las líneas 8, 9 y 29. |
| Vehículo | `vehicle.id` | `VehicleRef` | Seguir el mismo vehículo y emparejarlo entre fuentes. Es el identificador publicado por Dbus. |
| Viaje | `trip.trip_id` | `DatedVehicleJourneyRef` o `VehicleJourneyRef` | Distinguir recorridos y salidas del mismo vehículo. |
| Hora de la posición | `VehiclePosition.timestamp` | `LocationRecordedAtTime` | Comparar las lecturas y calcular su antigüedad. Se deja vacía si falta. |

Las horas de los CSV se guardan en UTC. Se conservan las lecturas repetidas para medir cuántas consultas devuelven la misma posición. Al analizar los dos ficheros se puede medir la cadencia real por vehículo, qué fuente se actualiza primero, cuánto se gana al escoger la lectura más reciente y la distancia entre posiciones con la misma hora GPS. El intervalo de 20 segundos limita la resolución con la que se puede observar una ventaja de publicación.

Fuente de datos: [Moveuskadi · Open Data Euskadi](https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-horarios-paradas-calendario-tarifas-etc/), datos de Dbus.
