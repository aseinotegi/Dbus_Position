# 4. Tiempos de tramo: el modelo que aprende del histórico

Un **tramo** es el trayecto entre dos paradas consecutivas de un trazado. El modelo responde: **¿cuánto se tarda
normalmente en este tramo, este tipo de día, a esta hora?** Incluye el tiempo en la parada (subidas y bajadas) y el
tráfico habitual, porque se mide de paso a paso.

Es el ingrediente de dos cosas: la previsión de llegada por tramos ([02](02-prevision-de-llegada.md), método D) y
el avance del bus en el mapa ([05](05-posicion-en-el-mapa.md)).

## Cómo se construye (`pasos_por_parada.py`)

1. Se reconstruyen los pasos por parada de cada viaje ([01](01-datos-de-entrada.md)).
2. Para cada par de paradas consecutivas: `duración = paso por la siguiente − paso por la anterior`. Se descartan
   duraciones absurdas (≤ 0 o más de 30 min).
3. Cada duración se guarda con su **clave de franja**: tipo de día (**L** laborable, **S** sábado, **D** domingo) +
   hora local. Ejemplo: `L|08`.
4. Por trazado, tramo y franja se calculan la **mediana**, el p25, el p75 y el número de observaciones. La mediana
   se usa en vez de la media porque un atasco puntual no la desplaza.

El resultado es una tabla: `trazado → tramo → franja → [mediana, p25, p75, n]`, más una fila `*` con todas las
franjas juntas.

## Cómo se consulta (`tiempos_de_tramo.py`)

Para un tramo y un momento se elige el dato más específico que sea fiable:

| Orden | Fuente | Condición |
| --- | --- | --- |
| 1 | Mediana de esa franja (`L|08`) | ≥ 3 observaciones |
| 2 | Media de las horas vecinas (`L|07` y `L|09`) | ≥ 3 observaciones cada una |
| 3 | Mediana de todas las franjas (`*`) | ≥ 5 observaciones |
| 4 | Horario programado del trazado | si existe |
| 5 | Velocidad media de 4 m/s (~14 km/h) | último recurso |

Para recorrer varios tramos se encadenan: al terminar uno, se consulta el siguiente con la hora a la que se llegará
(un viaje que empieza a las 08:55 puede pasar a la franja de las 09).

## El ritmo del bus: tráfico de hoy

Las medianas son el comportamiento **habitual**. Para el de **hoy**, el mapa mide el ritmo de cada bus: compara lo
que tardó realmente entre dos GPS con lo que esperaba el modelo, y lo suaviza (media móvil: 50 % el valor anterior,
50 % el nuevo). Se acota entre 0,6 y 2,5; un bus parado en ruta 90 s o más cuenta como 2,5 (atasco o incidencia).
Ese factor multiplica los tiempos de tramo al estimar su posición. Nota: la evaluación de posición se ha hecho sin
este factor; medir su aportación está pendiente.

## Cuántos datos necesita

Cada día aporta ~**2 observaciones** a cada combinación de tramo, tipo de día y hora. Con 3,5 días, solo un
24–34 % de las combinaciones tenía 3 o más.

| Objetivo | Datos | Fecha aproximada |
| --- | --- | --- |
| Laborables hora a hora (≈10 observaciones) | 1 semana | 5–7/12/2026 |
| Fines de semana (agrupando horas) | 2 fines de semana | mediados de diciembre |
| Fines de semana hora a hora y variabilidad fiable | 4–6 fines de semana | enero |

**Festivos** (desde la v0.9.0): el tipo de día no sale del calendario, sino del propio horario de Dbus
(`plataforma/red_de_transporte/calendario.py`). Se cuentan los viajes programados de cada fecha y se compara con un
laborable (3.118), un sábado (2.676) y un domingo (1.955): el martes 8/12 tiene 1.881 → festivo, se trata como
domingo; el 24 y el 31/12 tienen 2.785 → servicio reducido, como sábado. Así entran también los festivos locales
sin listas a mano. Un día solo puede «bajar» de tipo (laborable → sábado/festivo), nunca subir.

## Cómo se entrena y se usa

- **El mapa en vivo** reentrena el modelo desde PostgreSQL al arrancar y cada 6 h, con los últimos 28 días.
- **La simulación** lo entrena sin el día que simula (para no hacer trampa).
- **La evaluación** entrena un modelo por día con los demás días (validación cruzada, [06](06-evaluacion-e-iteracion.md)).

## Estado actual

Con 3 días ya gana a todos a menos de 6 min (0:36 frente a 0:39 del GPS) y se queda por detrás a más de 20 min
(2:40 frente a 2:06), donde le falta histórico. Es el modelo que más debe mejorar con el tiempo.
