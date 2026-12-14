# E-2026-12-14-H2 · Corrección del sesgo por parada, sobre H1 (#260)

## Hipótesis

En las paradas con sesgo sistemático, restar a la previsión de H1 el sesgo mediano aprendido por (línea, parada,
antelación prevista ≤ 10 / > 10 min) en los días de entrenamiento, encogido `n / (n + 200)` y solo con ≥ 50
observaciones.

## Métrica y umbral (del investigador)

- Métrica principal: error medio de las previsiones a ≤ 10 min y p90 global, frente a H1.
- Umbral: error medio a ≤ 10 min −3 s o más y p90 global −3 s o más frente a H1; mediana global no peor; estable en
  ≥ 70 % de los días; criterio por línea.
- Riesgo declarado: si el sesgo viene de la «verdad» (paso por parada mal reconstruido, p. ej. en bucles), la
  corrección mejoraría la cifra y no al usuario. Antes de proponerla, revisión en la repetición de una parada de la
  46 y otra de la 31.

## Cambio de planteamiento por el orden H2 → H1 → H3 (#264, antes de resultados)

H2 se prueba primero **sobre C**: la corrección se resta a la previsión de C y los umbrales del investigador
(error medio a ≤ 10 min −3 s o más, p90 global −3 s o más, mediana global no peor) se miden frente a C. La variante
sobre H1 se evalúa después de H1, con los mismos umbrales frente a H1.

## Condición añadida para esta ficha

- Además de las dos paradas de la repetición, el evaluador comprueba en los días reservados que la corrección no
  depende de paradas en bucle o repetidas en el recorrido (se informa aparte el efecto sin ellas).

## Registro

- Escrita por el investigador antes de ejecutar nada: `experimentos/cola_llegada/fichas.md`, rama
  `modelos-investigador/experimentos`, commit `1308859`, 14/12/2026 08:08 (+01:00). Copiada aquí sin cambios de
  contenido; la redacción original manda.
- Registrada por el evaluador el 14/12/2026 (commit que añade este fichero).
- Diagnóstico de partida: panel `/api/analitica` del 14/12 (servicio 30/11–13/12, 3.617.230 llegadas), ver la ficha
  original. Referencia: **C** (horario + retraso por GPS, lo que ve el usuario: 76,5 s de error medio, p90 168,1 s);
  D (tramos) es el respaldo del mapa (74,1 s, p90 160,0 s).

## Datos

- Ajuste y validación cruzada por día: `exp_investigacion`, todos sus días de servicio salvo los reservados.
- Veredicto: días reservados de `experimentos/reservado/dias.json` (lunes 14, sábado 19 y domingo 20/12/2026), en
  `exp_completa`, con los parámetros ajustados en todos los días no reservados y congelados antes de evaluarlos.
  Mismas previsiones que `evaluacion.evaluar` (en cada GPS, paradas a ≤ 60 min, solo con retraso de Dbus vigente).

## Condiciones del evaluador (fijadas antes del resultado)

- Criterio de producción del 9/12/2026 frente a C: bajan la mediana **y** el p90 del error en conjunto; gana en
  ≥ 2 de 3 días reservados; por línea con ≥ 300 llegadas en los días reservados, ninguna empeora más de +10 s de
  mediana ni +30 s de p90.
- Experiencia: «≤ 1 min» con el bus a más de 500 m o más lejos de lo que podría recorrer no empeora más de 1 punto ni
  un 10 % relativo. El margen se recalibra con los errores del candidato y su cobertura sigue en 80 % ± 3 puntos.
- La posición no cambia (no se toca el dibujo): se comprueba que sus métricas son idénticas.
- Vídeo de repetición (actual y candidato lado a lado) revisado por investigador, frontend y evaluador.
- Las celdas con menos de 300 llegadas de ajuste usan el valor neutro (w = 0, sin corrección, s = 1), para no
  ajustar ruido; si el investigador usa otro mínimo, lo dice antes de ejecutar.

## Condición de la dirección (#264), añadida el 14/12/2026 sin resultados vistos

No se aprueba si empeora LL-ANTES o MAPA-DETRÁS más allá de los umbrales del [README](README.md), aunque baje el
error medio. Orden de prueba: H2, H1, H3.

## Resultado

Pendiente: necesita `exp_investigacion` y `exp_completa` (#91).

## Decisión

Pendiente.

