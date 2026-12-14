# E-2026-12-14-H1 · Mezcla de retraso por GPS y tramos según situación y antelación (#260)

## Hipótesis

`previsión = C + w · (D − C)`, con `w` en {0; 0,05; …; 1} por celda situación (cabecera / en ruta) × antelación
prevista por C (0–3, 3–6, 6–10, 10–20, 20–40, 40–60 min) × tipo de día (L / S / D), ajustado minimizando el error
medio en los días de entrenamiento. Como los errores de C y D no son iguales, la mezcla debe bajar la cola.

## Métrica y umbral (del investigador)

- Métrica principal: p90 y mediana del error absoluto global frente a C.
- Umbral: p90 −10 s o más y mediana −2 s o más; gana a C en p90 en ≥ 70 % de los días; ninguna línea (≥ 300
  llegadas) empeora más de +10 s de mediana ni +30 s de p90; ningún tramo de antelación empeora más de 2 s de error
  medio.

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

