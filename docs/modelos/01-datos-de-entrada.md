# 1. Datos de entrada: los ingredientes

Un modelo no puede ser mejor que sus datos. Antes de cualquier algoritmo conviene saber exactamente qué tenemos,
cada cuánto llega y qué le falta.

## Lo que entra al modelo

| Ingrediente           | Fuente                          | Qué aporta                                                 | Limitación                                                                                   |
| --------------------- | ------------------------------- | ---------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| **Posición GPS**      | Dbus, GTFS-RT VehiclePositions  | Vehículo, viaje (`trip_id`), lat/lon, parada de referencia | Una cada **2 min**, publicada **1:46** después de tomarse. Sin rumbo, velocidad ni ocupación |
| **Horario**           | GTFS estático de Dbus           | Hora programada de cada viaje en cada parada, calendario   | Algunas variantes no encajan con su trazado (12 % de viajes)                                 |
| **Trazado**           | GTFS (`shapes.txt`)             | La calle por la que va cada variante de línea              | —                                                                                            |
| **Retraso publicado** | Dbus, GTFS-RT TripUpdates       | Lo que Dbus cree que lleva de retraso el viaje             | Minutos enteros, solo la próxima parada, falla en cabecera                                   |
| **El pasado**         | Nuestro histórico en PostgreSQL | Cómo se comportó cada tramo otros días                     | Crece cada día: es lo que madura los modelos                                                 |

Calidad medida: se ve el **98,9 %** de los viajes programados y el GPS cae a **32 m** de su recorrido (mediana).
Los datos son fiables; lo que limita es la frecuencia.

## Tres conceptos que lo sostienen todo

### 1. Un viaje es (trip_id, fecha)

Dbus repite los `trip_id` cada día del mismo tipo (todos los laborables comparten identificadores). Un viaje real
es la pareja **trip_id + fecha de servicio** (la fecha va en el campo `inicio` de cada posición). Sin esto se
mezclarían viajes de días distintos.

### 2. El recorrido en metros

Cada GPS se **sitúa sobre el trazado** de su viaje: se proyecta sobre la polilínea y se convierte en «metros desde
el inicio del recorrido». Cada parada también tiene sus metros. Así, el problema pasa de dos dimensiones (lat/lon)
a una: el bus está en el metro 2.340 y la parada en el 2.900. Todo lo demás (avance, tramos, llegada) se calcula
en esa línea.

Reglas de limpieza (`pasos_por_parada.py`):

- Un GPS a más de **120 m** del trazado no se usa (desvío o error).
- Un GPS que «retrocede» más de 50 m respecto al anterior se descarta: un bus no va marcha atrás; es ruido o un
  tramo del recorrido que pasa dos veces cerca.

### 3. La verdad: el paso por cada parada

Para medir si una previsión acierta necesitamos saber **a qué hora pasó realmente el bus por la parada**. Dbus no
lo publica: lo calculamos. Si el bus estaba en el metro 2.800 a las 08:10:00 y en el 3.400 a las 08:12:00, y la
parada está en el 3.000, pasó por ella hacia las 08:10:40 (interpolación lineal).

- Solo se interpola si los dos GPS están a menos de **330 s** (si hay un hueco mayor, no sabemos qué pasó entre
  medias).
- El error típico de esta «verdad» es de **decenas de segundos**. Por eso no presumimos de precisiones por debajo
  de ~30 s.

De ahí salen los **tiempos de tramo** (de una parada a la siguiente) y los **retrasos reales** (paso real − hora
programada). Con 3,5 días: 7.635 viajes reconstruidos y 92.000 pasos por parada.

## Lo que ya nos dicen los datos (y por qué importa para los modelos)

- **El retraso se arrastra.** El retraso del bus ahora explica casi todo el de la siguiente parada (correlación
  0,95), mucho el de 5 paradas después (0,85) y cada vez menos a 20 (0,53). → El retraso actual es oro para
  prever lo inmediato y pierde valor con la distancia.
- **El tráfico se nota.** De día los buses van a ~16 km/h y de madrugada a 22–23 km/h. → Los tiempos de tramo
  dependen de la hora: el modelo de tramos lo aprende.
- **Hay tramos muy variables** (Zuatzu, Hospital, eje Libertad–Easo). → Ahí la incertidumbre es mayor y el margen
  debe ser más ancho.
- **En cabecera, Dbus publica retrasos de 5–17 min que no se cumplen** (el bus espera su hora de salida). → Regla
  de cabecera ([02](02-prevision-de-llegada.md)).

## Qué no tenemos (y no podemos inventar)

Ocupación, tiempo detenido en cada parada (con 2 min entre GPS no se ve), velocidad real, puertas, qué viaje
hará después cada bus. Son las peticiones a Dbus si colaboran ([07](07-hoja-de-ruta.md)).
