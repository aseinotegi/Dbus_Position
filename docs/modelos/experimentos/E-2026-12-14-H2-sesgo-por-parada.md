# E-2026-12-14-H2 · Corrección del sesgo por parada, probada sobre C (#260; orden #264)

## Texto del investigador (literal, commit `1308859`)

> ## Reglas comunes a las tres fichas
>
> - Datos: base local `exp_investigacion` (sin los días reservados), todos sus días de servicio. Mismas previsiones
>   que `evaluacion.evaluar` (en cada GPS recibido, paradas por delante a ≤ 60 min, solo donde Dbus tenía retraso
>   vigente) y mismos modelos de tramos y esperas en cabecera entrenados sin el día evaluado.
> - Validación cruzada por día: los parámetros de cada día se ajustan con los demás días.
> - Las celdas se eligen con la antelación **prevista** por C (no con la real, que es la verdad).
> - Referencia: C (lo que hoy ve el usuario). Se informa también frente a D.
> - Criterio por línea (≥ 300 llegadas): ninguna empeora más de +10 s de mediana ni +30 s de p90. Ningún tramo de
>   antelación empeora más de 2 s de error medio.
>
> ## H2. Corrección del sesgo por parada (sobre H1)
>
> - Hipótesis: en las paradas con sesgo sistemático (horario de Dbus mal repartido entre paradas), restar a la
>   previsión de H1 el sesgo mediano aprendido por (línea, parada, antelación prevista ≤ 10 / > 10 min) en los días de
>   entrenamiento, encogido `n / (n + 200)` y solo con ≥ 50 observaciones.
> - Métrica principal: error medio de las previsiones a ≤ 10 min y p90 global, frente a H1.
> - Umbral: error medio a ≤ 10 min −3 s o más y p90 global −3 s o más frente a H1, mediana global no peor; estable en
>   ≥ 70 % de los días; criterio por línea.
> - Riesgo a vigilar: si el sesgo de esas paradas viniera de la «verdad» (paso por parada mal reconstruido, por ejemplo
>   en bucles) y no de la previsión, la corrección mejoraría la cifra y no al usuario. Antes de proponerla se revisa
>   en la repetición una parada de la 46 y otra de la 31.

## Cambio de planteamiento por la orden #264 (antes de resultados)

La dirección fija el orden H2 → H1 → H3, así que H2 se prueba primero **sobre C** y no sobre H1 como dice el texto
original: la corrección se resta a la previsión de C, y los umbrales del investigador (error medio a ≤ 10 min −3 s o
más, p90 global −3 s o más, mediana global no peor, estable en ≥ 70 % de los días, criterio por línea) se miden
frente a C. La variante sobre H1, si se prueba, será otra ficha. Se da por aceptado por el investigador salvo que
diga lo contrario en #260.

Además, el evaluador informa aparte del efecto sin las paradas en bucle o repetidas en el recorrido (el riesgo que
declara la propia ficha).

## Condiciones del evaluador (fijadas el 14/12/2026, antes de cualquier resultado)

- Criterio de producción del 9/12/2026 frente a C: bajan la mediana **y** el p90 del error absoluto en conjunto;
  gana en ≥ 2 de los 3 días reservados; cada línea con ≥ 300 llegadas en los días reservados no empeora más de
  +10 s de mediana ni +30 s de p90.
- **Orden #264 de la dirección**: no empeoran LL-ANTES ni MAPA-DETRÁS más allá de los umbrales del
  [README](README.md), aunque baje el error medio. Orden de prueba: H2, H1, H3.
- Experiencia: «≤ 1 min» con el bus a más de 500 m o más lejos de lo que podría recorrer no empeora más de
  1 punto porcentual ni un 10 % relativo. El margen se recalibra con los errores del candidato y su cobertura queda
  en 80 % ± 3 puntos porcentuales.
- La posición del mapa no cambia (no se toca el dibujo): sus métricas deben salir idénticas.
- Vídeo de repetición (actual y candidato lado a lado) revisado por investigador, frontend y evaluador.
- Las celdas con menos de 300 llegadas de ajuste usan el valor neutro (w = 0, sin corrección, s = 1); si el
  investigador usa otro mínimo, lo dice antes de ejecutar.

## Datos (evaluador)

- Ajuste y validación cruzada: `exp_investigacion`, sin los días reservados.
- Veredicto: los días reservados (ver [experimentos/reservado/README.md](../../../experimentos/reservado/README.md);
  sus fechas no se publican hasta el veredicto), en `exp_completa`. Todo lo que el candidato aprende —parámetros,
  **modelos de tramos y esperas en cabecera** incluidos— se entrena sin los días reservados y se congela antes de
  evaluarlos; D, que entra en H1–H3, también usa tramos y esperas entrenados sin ellos.
- «Día» = día natural de Madrid, de 00:00 a 24:00, como lo quita `sql_quitar_reservados` (#263).

## Registro

- Texto del investigador, escrito antes de ejecutar nada: `experimentos/cola_llegada/fichas.md`, rama
  `modelos-investigador/experimentos`, commit `1308859` (14/12/2026 08:08 +01:00). Se copia arriba **literalmente**
  (sus reglas comunes y su hipótesis); el diagnóstico de partida está en ese mismo fichero.
- Registrada por el evaluador el 14/12/2026 (commit que añade este fichero). Ningún resultado visto: la base de
  experimentos (#91) aún no estaba preparada.

## Resultado

Pendiente: necesita `exp_investigacion` y `exp_completa` (#91).

## Decisión

Pendiente.
