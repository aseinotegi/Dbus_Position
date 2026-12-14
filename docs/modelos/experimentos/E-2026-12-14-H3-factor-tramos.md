# E-2026-12-14-H3 · Factor sobre el tiempo restante de los tramos, sobre H1 (#260)

## Hipótesis

La suma de medianas de tramo se queda corta a más distancia. Multiplicar el tiempo restante de D por un factor
`s` en {0,90; 0,92; …; 1,20} por celda antelación prevista × tipo de día × franja, ajustado en los días de
entrenamiento, y volver a ajustar los pesos de H1.

## Métrica y umbral (del investigador)

- Métrica principal: error medio a 20–40 min y p90 global, frente a H1.
- Umbral: error medio a 20–40 min −5 s o más y p90 global −3 s o más frente a H1; ningún tramo de antelación peor de
  2 s; criterio por línea.

## Condición añadida para esta ficha

- El veredicto se da frente a H1 **y** frente a C.
- Celdas antelación × tipo de día × franja: con 14–18 días de ajuste, muchas quedan por debajo de 300 llegadas en
  sábado y domingo; se aplica el valor neutro de arriba.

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

