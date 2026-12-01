# 3. Margen de confianza

Decir «llega en 5 min» promete una precisión que no existe. Decir **«llega en 4–7 min»** es honesto y útil,
siempre que ese margen esté **calibrado**: que la llegada real caiga dentro el 80 % de las veces, ni más ni menos.

## La idea: aprender de los errores pasados

Cada día se guardan millones de errores de la previsión por GPS: `error = hora prevista − hora real`.

- Error positivo: el bus llegó **antes** de lo previsto.
- Error negativo: el bus llegó **más tarde**.

Si reunimos todos los errores de situaciones parecidas y los ordenamos, el **percentil 10** y el **percentil 90**
marcan los extremos que dejan fuera el 10 % por cada lado. Entre ambos queda el 80 % de los casos: ese es el margen.

```
llegada real = prevista − error
extremo temprano = prevista − p90(error)
extremo tardío   = prevista − p10(error)
```

Ejemplo real (en ruta, previsto a 4–6 min): p10 = −98 s, p90 = +75 s. Para un bus previsto en 5 min, el margen
va de 5:00 − 1:15 = **3:45** a 5:00 + 1:38 = **6:38** → se muestra «4–7 min».

## ¿Situaciones parecidas? Los grupos

El error no es igual siempre. Se agrupa por:

1. **Lo que falta según la previsión**: 0–2, 2–4, 4–6, 6–8, 8–10, 10–15, 15–20, 20–30, 30–45, 45–60 min. Se usa
   el tiempo *previsto* (no el real) porque es lo único que el mapa sabe en ese momento.
2. **Situación**: en cabecera o en ruta.
3. **Línea**, cuando tiene al menos 150 llegadas en ese grupo; si no, se usa el de la situación (mínimo 200).

Margen típico en ruta según la antelación (1/12/2026):

| Faltan | Puede llegar antes | Puede llegar después |
| --- | --- | --- |
| 0–2 min | 0:37 | 1:05 |
| 4–6 min | 1:15 | 1:38 |
| 8–10 min | 1:50 | 2:04 |
| 15–20 min | 2:53 | 2:39 |
| 20–30 min | 3:18 | 3:08 |

El margen crece con la distancia, como debe: cuanto más lejos, más puede pasar.

## La prueba: ¿de verdad acierta el 80 %?

Un margen calibrado con los mismos datos con los que se comprueba siempre parece perfecto. Por eso:

1. Se calibra con **todos los días menos uno**.
2. Se comprueba en **ese día**, que el cálculo no ha visto.

Resultado del 1/12/2026: calibrado con 3 días y comprobado en el domingo 29/11, **la llegada cayó dentro del margen
el 79 %** de 149.530 veces (objetivo 80 %), y entre el 76 % y el 80 % en todos los tramos de antelación. Anchura
mediana del margen: 3:17.

- Si la cobertura bajara de forma sostenida (por ejemplo, al 70 %), el margen sería demasiado estrecho: prometería
  más precisión de la que tiene.
- Si subiera al 90 %, sería demasiado ancho: poco útil.

## Cómo se mantiene al día

El análisis diario (04:30) recalcula la calibración con los últimos 14 días, la comprueba y la guarda en
`calibracion_llegadas.json`. El mapa la relee sola cada minuto si ha cambiado. En `metricas_diarias.jsonl` queda
la cobertura de cada día: es la primera métrica a vigilar.

## Cómo se muestra

- En la llegada principal: «4–7 min». Si faltan menos de 2 min se muestra sin margen («ahora» o «1 min»); si el
  margen empieza por debajo de 1 min: «ahora–3 min».
- Al pasar el ratón: «8 de cada 10 veces el bus llega dentro de este margen».
- Para viajes sin GPS todavía («programado») no hay margen: no hay medición en la que apoyarse.

## Mejoras previstas

- Margen por **franja horaria** (la hora punta es más incierta) cuando haya datos suficientes por franja.
- Margen para el método de tramos cuando sustituya al de GPS en largas distancias.
- Mostrar el margen de forma asimétrica cuando lo sea mucho (ahora se redondea a minutos enteros).
