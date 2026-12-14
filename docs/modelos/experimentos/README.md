# Registro de experimentos (dueño: modelos-evaluador)

Una ficha por experimento, también los fallidos. La ficha se registra **antes** de ver el resultado, con la
hipótesis, la métrica y el umbral, y no se reescribe después: el resultado y la decisión se **añaden** al final
(sección «Resultado» y «Decisión»), con su fecha y su commit. Un cambio de planteamiento es una ficha nueva.

- Fecha de registro: la del commit que añade la ficha aquí; si el investigador la escribió antes en su rama, se cita
  también ese commit (es la prueba de que no había resultados).
- Datos: el investigador ajusta y explora en `exp_investigacion`, sin los días de
  [experimentos/reservado/dias.json](../../../experimentos/reservado/dias.json). El evaluador da el veredicto sobre
  los días reservados en `exp_completa`, con los parámetros congelados.
- Veredicto: criterio para pasar a producción fijado el 9/12/2026 (llegada, por línea, posición, experiencia y vídeo
  de repetición), FAVORABLE o DESFAVORABLE con la tabla de cifras. Los umbrales propios de cada ficha se comprueban
  además en los días de entrenamiento.

## Medidas de lo que duele (orden #264 de la dirección, fijadas el 14/12/2026 antes de ver resultados)

Ninguna mejora de modelo se aprueba si empeora cualquiera de estas dos medidas, aunque baje el error medio.

**LL-ANTES: el bus llega antes de lo dicho.** Población: las previsiones de llegada tal como las genera
`evaluacion.evaluar` (en cada GPS recibido, a cada parada por delante, solo con retraso de Dbus vigente) cuyo tiempo
restante según la previsión de **referencia** (C, la que ve hoy el usuario) está entre 120 y 600 s, ambos incluidos.
Medida: porcentaje de esas previsiones en que el paso real por la parada ocurre **más de 60 s antes** de la hora
prevista (`real < prevista − 60 s`). Se calcula para la referencia y para el candidato sobre la misma población
(comparación pareada); como dato secundario, también con la población elegida por la previsión del candidato.

**MAPA-DETRÁS: el bus se dibuja por detrás de donde está.** Población: los instantes de `evaluar-posicion` (cada
10 s entre dos GPS, con el GPS siguiente a ≤ 330 s) de la estrategia del mapa. Medida: porcentaje en que la posición
dibujada queda **más de 150 m por detrás** de la real a lo largo del recorrido (`dibujada < real − 150 m`).

Umbrales de «no empeora» (candidato menos referencia, en los días reservados):

| Ámbito | LL-ANTES | MAPA-DETRÁS |
| --- | --- | --- |
| Conjunto de los días reservados | ≤ +0,2 puntos | ≤ +0,2 puntos |
| Cada día reservado | ≤ +0,5 puntos | ≤ +0,5 puntos |
| Cada línea con ≥ 300 previsiones (o instantes) en la población | ≤ +2 puntos | ≤ +2 puntos |
| Franja 16–20 h y líneas 33, 13, 31, 24, 36 y 46 (prioridad de #264) | ≤ +1 punto | ≤ +1 punto |

Se publican también por franja y por parada (paradas con ≥ 100 previsiones), sin umbral propio: sirven para
explicar el veredicto. Un candidato que solo cambia la llegada debe dejar MAPA-DETRÁS idéntico.

## Orden de las hipótesis de #260 (dirección, #264)

H2 → H1 → H3. Como H2 va primero, se prueba **sobre C** (no sobre H1): ver su ficha.

| Ficha | Experimento | Registrada | Estado |
| --- | --- | --- | --- |
| [E-2026-12-14-H1](E-2026-12-14-H1-mezcla-gps-tramos.md) | Cola de llegada: mezcla de C y D por celda (#260) | 14/12/2026 | Registrada, sin datos (#91) |
| [E-2026-12-14-H2](E-2026-12-14-H2-sesgo-por-parada.md) | Cola de llegada: sesgo por parada, primero sobre C (#260, orden #264) | 14/12/2026 | Registrada, sin datos (#91); se prueba la primera |
| [E-2026-12-14-H3](E-2026-12-14-H3-factor-tramos.md) | Cola de llegada: factor sobre el tiempo restante de D (#260) | 14/12/2026 | Registrada, sin datos (#91) |
