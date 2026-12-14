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

| Ficha | Experimento | Registrada | Estado |
| --- | --- | --- | --- |
| [E-2026-12-14-H1](E-2026-12-14-H1-mezcla-gps-tramos.md) | Cola de llegada: mezcla de C y D por celda (#260) | 14/12/2026 | Registrada, sin datos (#91) |
| [E-2026-12-14-H2](E-2026-12-14-H2-sesgo-por-parada.md) | Cola de llegada: sesgo por parada sobre H1 (#260) | 14/12/2026 | Registrada, sin datos (#91) |
| [E-2026-12-14-H3](E-2026-12-14-H3-factor-tramos.md) | Cola de llegada: factor sobre el tiempo restante de D (#260) | 14/12/2026 | Registrada, sin datos (#91) |
