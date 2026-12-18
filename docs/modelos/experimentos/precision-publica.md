# Precisión pública de la llegada: «cómo de bien acertamos» (#316, 18/12/2026)

Cifras vigentes de la llegada que enseña la app, para la página pública de #316. Las da el evaluador. Los datos
para la página están en [precision-publica.json](precision-publica.json), y la prueba
`tests/operadores/dbus/test_evaluacion_precision.py` comprueba que coinciden con la tabla de abajo.

**No es un experimento ni un veredicto**: no compara modelos. Mide el modelo de producción tal como está.

## Qué se mide

- **Modelo**: la llegada de producción, C (horario + retraso medido por GPS, `retraso_actual`), con las posiciones
  de parada de producción (sin el PR #343).
- **Población**: la de `evaluacion.evaluar` para C. Se toma cada GPS recibido y cada parada por delante del bus
  cuyo paso real ocurre entre 0 y 60 min después de recibirlo. Solo cuentan los GPS con retraso de Dbus vigente y
  con previsión de tramos, que es la población con la que se comparan los métodos (06).
- **Error**: hora prevista − hora real de paso. Si es negativo, el bus llega más tarde de lo dicho. La previsión se
  calcula al recibir el GPS, sin el retraso de consulta de la app.
- **Cuantiles**: como `evaluacion.Resultados.metricas`, con el índice redondeado.
- **«Llega antes»**: es LL-ANTES de #264, el porcentaje de previsiones con 2–10 min restantes según C en que el bus
  pasa más de 60 s antes de la hora dicha.

## Datos

- **`exp_investigacion`, sin días reservados.** Es la misma ventana de investigación que la
  [guarda de llegada de #343](E-2026-12-18-guarda-llegada-343-investigacion.md), con mediciones de diciembre de
  2026. Se usa el fichero de las posiciones **antiguas**, que son las de producción, exportado en main `7f4d031`
  (`recorrido.py`, sha256 `5a25557e7a5d…`).
- **Sin fechas ni recuentos exactos.** Los recuentos se redondean a una cifra significativa para no revelar el
  calendario de los días reservados.
  - Unos 2 000 000 previsiones.
  - Unas 300 000 llegadas: pares (viaje, parada) distintos con paso real.

## Cómo se ha medido

- `python -m operadores.dbus.backend.prediccion.evaluacion_precision <antiguas.csv.gz>`, con `nice -n 15`.
  - `evaluacion_precision.py`: sha256 `79b3bc2fef46…`;
  - `evaluacion_llegada_paradas.py`: sha256 `2fe267fbbd0f…`;
  - fichero exportado: sha256 `b8c4d6650ad3…`, en el estado privado del evaluador porque lleva claves y fechas.
- **Coste**: 16 s y un pico de memoria de 244 MB.
- **Repetible**: una pasada anterior, con un código que solo redondeaba los recuentos de otra forma, dio las mismas
  cifras.

## Cifras vigentes

| Cifra (id) | Valor |
| --- | --- |
| `error_mediano_s` | 49,5 |
| `error_p90_s` | 165,0 |
| `dentro_1min_pc` | 57,3 |
| `dentro_2min_pc` | 82,0 |
| `llega_antes_pc` | 13,5 |
| `sesgo_mediano_s` | -8,4 |

- El error mediano es de 49,5 s. La mitad de las previsiones falla menos que eso.
- El p90 es de 165,0 s (2 min 45 s). El 10 % peor falla más que eso.
- El 57,3 % de las previsiones acierta con un margen de ±1 min y el 82,0 % con ±2 min.
- En el 13,5 % de las previsiones a 2–10 min, el bus pasa más de 1 min antes de lo dicho.
- El sesgo mediano es de −8,4 s: en la previsión típica, el bus llega unos segundos más tarde de lo dicho.

### Según cuánto falta para que llegue

| Antelación | Mediana (s) | p90 (s) | ±1 min (%) | ±2 min (%) | Sesgo mediano (s) |
| --- | --- | --- | --- | --- | --- |
| 0–3 min | 27,5 | 74,5 | 83,4 | 97,3 | 0,3 |
| 3–6 min | 38,2 | 105,0 | 69,6 | 92,9 | -2,0 |
| 6–10 min | 50,0 | 137,7 | 57,6 | 86,1 | -7,1 |
| 10–20 min | 69,0 | 183,2 | 44,5 | 74,4 | -17,8 |
| 20–40 min | 99,3 | 266,0 | 31,8 | 58,3 | -47,0 |
| 40–60 min | 178,4 | 446,7 | 17,7 | 35,3 | -154,5 |

## Para leerlas

- **Cuadran con lo publicado.** La guarda de #343 dio 49,7 / 165,0 s en la población común con las dos posiciones.
  La validación cruzada de [02](../02-prevision-de-llegada.md) dio 0:50 / 2:45, 57 % y 82 %.
- **El LL-ANTES de aquí (13,5 %) no es el de la guarda (12,97 %).** La guarda usa como verdad el paso detectado con
  las posiciones corregidas y su población común. Aquí la verdad es la de producción.
- **Lejos, se falla mucho más.** A 40–60 min, el error mediano pasa de 3 min y el bus suele llegar más tarde de lo
  dicho, porque el retraso crece por el camino. Una sola cifra global mezcla todas las antelaciones.
- La cifra global pesa más las antelaciones con más previsiones, porque cada GPS genera una previsión por parada
  por delante.

## Limitaciones

- **No cubre toda la app.**
  - No entran los viajes cuyo horario no encaja con su trazado, en torno al 12 % según
    [02](../02-prevision-de-llegada.md). En ellos la app usa los tiempos de tramo (D).
  - Tampoco entran los viajes que aún no han salido (E).
- La app muestra minutos y un margen («4–7 min»), no la hora exacta. Aquí se mide la hora prevista, sin el margen.
- La app tarda unos segundos en consultar, y aquí no se cuentan.
- Es una ventana de investigación de diciembre de 2026, antes de las fiestas. Navidad se medirá aparte, como atípica.
- **Se actualiza con cada cambio de la llegada en producción**: el evaluador la vuelve a medir y cambia la tabla,
  el JSON y la fecha a la vez.
