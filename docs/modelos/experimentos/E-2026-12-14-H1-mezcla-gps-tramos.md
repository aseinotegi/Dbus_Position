# E-2026-12-14-H1 · Mezcla de retraso por GPS y tramos según situación y antelación (#260)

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
> ## H1. Mezcla de retraso por GPS y tramos según situación y antelación
>
> - Hipótesis: `previsión = C + w · (D − C)`, con `w` en {0; 0,05; …; 1} por celda situación (cabecera / en ruta) ×
>   antelación prevista (0–3, 3–6, 6–10, 10–20, 20–40, 40–60 min) × tipo de día (L / S / D), ajustado minimizando el
>   error medio en los días de entrenamiento. Como los errores de C y D no son iguales, la mezcla debe bajar la cola.
> - Métrica principal: p90 y mediana del error absoluto global frente a C.
> - Umbral para darla por buena: p90 −10 s o más y mediana −2 s o más; gana a C en p90 en ≥ 70 % de los días; criterio
>   por línea y por antelación de arriba.
> - Coste: bajo. El mapa ya calcula las dos previsiones; el margen se recalibraría con los errores de la mezcla.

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
