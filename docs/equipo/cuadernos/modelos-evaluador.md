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
- **Nunca ocultar ni filtrar en público justo los días de una lista reservada**: la diferencia con lo visible la
  revela. Ocultar solo por una regla que dependa de la fecha de la pasada (PR #269, revisor).
- **Las fechas reservadas no se escriben en el repositorio, el PR, los commits ni los mensajes**: solo en la base
  (`reservar`) y en `~/.local/state/gipuzkoa-equipo/evaluador/`. Las de la 1.ª vuelta de #262 quedaron quemadas.
- **Las fichas del investigador se copian literalmente**, en un bloque citado, y las condiciones propias van aparte
  (#262, revisor).
