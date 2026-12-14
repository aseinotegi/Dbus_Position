# 3. Margen de confianza

Decir «llega en 5 min» promete una precisión que no existe. Decir **«llega en 4–7 min»** es honesto y útil,
siempre que ese margen esté **calibrado**: que la llegada real caiga dentro el 85 % de las veces, ni más ni menos.

Los dos extremos no pesan igual. Si el bus llega **antes** del extremo temprano, quien sale para estar justo a esa
hora lo pierde; si llega después del tardío, solo espera. Por eso el extremo temprano es más prudente: desde el
14/12/2026 (nivel «prudente», decisión del director en #264) el bus llega antes de él **como mucho 1 de cada 20
veces** en cada línea; antes era 1 de cada 10. La hora central y el extremo tardío no cambiaron.

## La idea: aprender de los errores pasados

Cada día se guardan millones de errores de la previsión por GPS: `error = hora prevista − hora real`.

- Error positivo: el bus llegó **antes** de lo previsto.
- Error negativo: el bus llegó **más tarde**.

Si reunimos todos los errores de situaciones parecidas y los ordenamos, el **percentil 95** marca el extremo
temprano (deja fuera el 5 % que llega antes) y el **percentil 10**, el tardío (deja fuera el 10 % que llega más
tarde). Entre ambos queda el 85 % de los casos: ese es el margen.

```
llegada real = prevista − error
extremo temprano = prevista − p95(error)
extremo tardío   = prevista − p10(error)
```

Ejemplo real con el p90 de antes (en ruta, previsto a 4–6 min): p10 = −98 s, p90 = +75 s. Para un bus previsto
en 5 min, el margen iba de 5:00 − 1:15 = **3:45** a 5:00 + 1:38 = **6:38** → «4–7 min». Con el p95 el extremo
temprano se adelanta unos 30 s de media (estimación del evaluador en #264: +25 s en la 5 y la 19, +55 s en la 46),
así que a menudo se verá «3–7 min».

## ¿Situaciones parecidas? Los grupos

El error no es igual siempre. Se agrupa por:

1. **Lo que falta según la previsión**: 0–2, 2–4, 4–6, 6–8, 8–10, 10–15, 15–20, 20–30, 30–45, 45–60 min. Se usa
   el tiempo *previsto* (no el real) porque es lo único que el mapa sabe en ese momento.
2. **Situación**: en cabecera o en ruta.
3. **Línea**, cuando tiene al menos 150 llegadas en ese grupo; si no, se usa el de la situación (mínimo 200). Así
   el extremo temprano se calibra por línea (cada una tiene su sesgo) y una línea con pocos datos no fija el suyo
   con un puñado de llegadas raras.

Margen típico en ruta según la antelación (1/12/2026, con el p90 de antes en «puede llegar antes»):

| Faltan | Puede llegar antes | Puede llegar después |
| --- | --- | --- |
| 0–2 min | 0:37 | 1:05 |
| 4–6 min | 1:15 | 1:38 |
| 8–10 min | 1:50 | 2:04 |
| 15–20 min | 2:53 | 2:39 |
| 20–30 min | 3:18 | 3:08 |

El margen crece con la distancia, como debe: cuanto más lejos, más puede pasar.

## La prueba: ¿de verdad acierta el 85 %?

Un margen calibrado con los mismos datos con los que se comprueba siempre parece perfecto. Por eso:

1. Se calibra con **todos los días menos uno**.
2. Se comprueba en **ese día**, que el cálculo no ha visto.

Resultado del 1/12/2026, con el margen p10–p90 de entonces: calibrado con 3 días y comprobado en el domingo 29/11, **la llegada cayó dentro del margen
el 79 %** de 149.530 veces (objetivo 80 %), y entre el 76 % y el 80 % en todos los tramos de antelación. Anchura
mediana del margen: 3:17.

- Si la cobertura bajara de forma sostenida (por ejemplo, al 75 %), el margen sería demasiado estrecho: prometería
  más precisión de la que tiene.
- Si subiera al 95 %, sería demasiado ancho: poco útil.
- La comprobación da también `antes_del_temprano` (total y por línea): la proporción de llegadas antes del extremo
  temprano, con objetivo ≤ 5 %. Con `referencia` (la tabla anterior) da por línea `espera_de_mas_s`: cuánto se
  adelanta de media el extremo temprano, es decir, cuánto espera de más quien sale para llegar justo.

## Cómo se mantiene al día

El análisis diario (04:30) recalcula la calibración con los últimos 14 días, la comprueba y la guarda en
`calibracion_llegadas.json`. El mapa la relee sola cada minuto si ha cambiado. En `metricas_diarias.jsonl` queda
la cobertura de cada día: es la primera métrica a vigilar.

## Cómo se muestra

- En la llegada principal: «4–7 min». Si faltan menos de 2 min se muestra sin margen («ahora» o «1 min»); si el
  margen empieza por debajo de 1 min: «ahora–3 min».
- La promesa al usuario es la del extremo temprano: el bus llega antes como mucho 1 de cada 20 veces.
- Para viajes sin GPS todavía («programado») no hay margen: no hay medición en la que apoyarse.

## Mejoras previstas

- Margen por **franja horaria** (la hora punta es más incierta) cuando haya datos suficientes por franja.
- Margen para el método de tramos cuando sustituya al de GPS en largas distancias.
- Mostrar el margen de forma asimétrica cuando lo sea mucho (ahora se redondea a minutos enteros).
