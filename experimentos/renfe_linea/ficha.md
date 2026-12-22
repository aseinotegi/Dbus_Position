# Ficha E-2026-12-22-B1 · Cómo cambia el retraso de Renfe C1 a lo largo de la línea (#537, punto B)

Escrita por el investigador el 22/12/2026 **antes de calcular ningún resultado**, para que el evaluador la registre.
No se reescribe: el resultado y la decisión se añaden al final.

## Pregunta

Cuando vemos el retraso de un tren en un punto de la C1, ¿cuánto cambia hasta las estaciones que alcanzará 5–15,
15–30 y más de 30 min después? ¿Se recupera, se pierde, y depende del tramo, el sentido o la hora? Y, para el añadido
del director: a partir de qué distancia (minutos hasta la estación) el error típico pasa de 2 min y qué ancho tiene
una franja que acierte 8 de cada 10 veces.

## Hipótesis

Hay un patrón por tramo (estación de partida → estación de llegada) en el cambio del retraso, porque el horario tiene
holguras fijas (paradas largas, tiempo de reserva antes de Donostia e Irun) y un tren con retraso recupera parte en
ellas, mientras uno adelantado espera. Aplicar ese cambio típico al retraso observado baja el error en las estaciones
lejanas frente a copiar el retraso igual (lo que hace hoy #525).

## Datos

`exp_investigacion` (sin días reservados), del 27/11 al 16/12/2026 (días naturales de Madrid): `renfe.posiciones`,
`renfe.previsiones`, `renfe.consultas` y el horario GTFS de la C1 (`stop_times61.txt`). Nada posterior al 16/12.

- Paso real por cada estación: primer GPS `STOPPED_AT` a ≤ 600 m de la estación o GPS a ≤ 150 m, crecientes a lo largo
  del viaje (la misma regla que E-2026-12-22-R1). Retraso real = paso real − llegada programada.
- Instantes de previsión: cada 60 s de cada viaje con GPS de ≤ 5 min de edad, una vez alcanzada la primera estación;
  se prevé cada estación por delante con paso real entre 0 y 60 min después. Distancia = paso real − instante, en
  bandas 0–5, 5–15, 15–30 y > 30 min.
- Retraso observado en el instante, dos maneras:
  - **Renfe**: hora que publicaba Renfe para la siguiente estación que va a tocar el tren menos su hora programada
    (lo que da hoy el feed, una sola estación por tren, y lo que usa #525).
  - **GPS**: retraso con que el tren salió de la última estación en que el GPS lo vio (si sigue parado en ella, el
    que llevará si sale ahora).

## Métodos

- **(a) Copiar igual** (#525): prevista = programada + retraso observado.
- **(b) Patrón**: prevista = programada + retraso observado + cambio típico (mediana) del retraso entre la estación de
  la observación y la estación prevista. Se prueban, de más simple a más fino: (b1) por sentido y minutos de horario
  entre ambas; (b2) por par de estaciones; (b3) por par de estaciones y tamaño del retraso observado (≤ 1, 1–3, 3–6,
  > 6 min). Se elige el más simple que cumpla el umbral. Se describe además por sentido y franja horaria.
- Ajuste y medida con **validación cruzada dejando un día fuera** (el patrón nunca se mide en el día con que se
  ajusta) y, para la estabilidad, **por mitades**: ajustar con 27/11–6/12 y medir en 7/12–16/12, y al revés.

## Métricas (por banda de distancia; la principal es 15–30 min)

Mediana y p90 de |real − prevista|, % a ≤ 2 min y % de trenes que llegan antes de lo anunciado
(`real < prevista − 60 s`, como TREN-ANTES de R1). Comparación pareada: mismas llegadas e instantes para (a) y (b).

## Umbral para dar el patrón por bueno («claro y estable»)

En 15–30 min, con la observación de Renfe (la que tiene producción hoy) y también con la de GPS, (b) frente a (a):

1. baja la mediana de |err| al menos 10 s **y** sube el % a ≤ 2 min al menos 2 pp, en validación cruzada por día;
2. no sube el p90 ni sube el % de trenes que llegan antes más de 0,5 pp;
3. se cumple 1 en **las dos mitades** (ajuste en una, medida en la otra);
4. gana en mediana en al menos 2 de cada 3 días.

Si no se cumple, se sigue copiando igual y se dice.

## Franja (añadido del director)

Con el método que quede (a o b), por banda de distancia de 5 en 5 min: mediana de |err| (el «error típico») y el
p80 de |err|; la distancia a partir de la cual la mediana pasa de 120 s; y la franja de los cuantiles 10 y 90 del
error ajustada con los otros días, con su ancho y su acierto medido en el día dejado fuera (objetivo 80 %).

## Resultado (22/12/2026, añadido tras medir; detalle en `docs/modelos/10-renfe-retraso-por-la-linea.md`)

15–30 min, validación por día, observación de Renfe: copiar igual 63 s de mediana, p90 207 s, 74,3 % ≤ 2 min,
14,2 % llega antes; b3 41 s, 145 s, 86,9 %, 14,3 %. Con GPS: 82 s, 238 s, 67,1 %, 32,9 % → 49 s, 174 s, 82,8 %,
17,5 %. b3 gana los 20 días y en las dos mitades (63 → 43 s en ambas). b1 no cumple; b2 sube «llega antes» 1,2 pp.
**b3 cumple el umbral.** Fuera de lo que pedía la ficha: a más de 25 min b3 sube «llega antes» (> 30 min: 10,4 →
15,9 %). Franja de 8 de cada 10: acierto medido 80,0–80,9 % en cada banda de 5 min.

## Decisión

Patrón claro y estable, pero no va a producción con esta medida: necesita veredicto en días no vistos y corregir
«llega antes» lejos. Si A (#527) sale favorable el 24/12, B queda dentro de A; si no, ficha nueva de B sobre #525.
