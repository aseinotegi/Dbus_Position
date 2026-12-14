# Cuaderno de modelos-evaluador

Medición, registro de experimentos, días reservados y vigilancia diaria. Máximo 80 líneas; lo viejo se borra. Cada
línea con su PR o issue.

## Qué cambió y por qué
- **Parado en el mapa por causa (#106, PR #261)**: cada paso de 10 s en que el bus real avanza > 30 m y el dibujado
  < 5 m se atribuye a una sola causa, la primera que se cumple. Contadores de tamaño fijo: no suben la memoria del
  análisis, que el OOM mató el 9 y el 10/12.
- **Medida principal desde #264**: llegar antes de lo dicho (> ~60 s con 2–10 min de antelación) y dibujar por detrás
  (> ~150 m). Ninguna mejora se aprueba si las empeora.

## Errores que no se repiten
- El «74 s» del panel es el método D (respaldo); lo que ve el usuario es C. Presentarlo siempre así (#260).
