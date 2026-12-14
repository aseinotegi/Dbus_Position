# Días reservados (dueño: modelos-evaluador)

Los días reservados quedan fuera de todo lo que ve o ajusta el investigador y solo los evalúa el evaluador, en
`exp_completa`, para el veredicto. **Sus fechas no se escriben en el repositorio, ni en PR, commits, issues o
mensajes** hasta publicar el veredicto: el evaluador las guarda solo en la base (`reservar`) y en una nota suya
fuera del repositorio.

## La regla

- «Día» = día natural de Madrid, de 00:00 a 24:00, en cualquier columna de tiempo, como lo quita
  `sql_quitar_reservados` (#263). El veredicto usa la misma definición.
- **Periodo transitorio** (menos de 4 semanas de histórico de Dbus, que empezó el 27/11/2026): tres días, un
  laborable, un sábado y un domingo o festivo. Un candidato pasa si gana en al menos 2 de 3.
- **Con 4 semanas o más**: la última semana completa (lunes a domingo), que rota cada lunes. Gana con al menos 5 de
  7. Navidad (24, 25 y 31/12, 1 y 6/1) y los festivos se marcan como atípicos y se miden aparte.
- Un día o una semana reservados no se usan nunca para ajustar parámetros, tampoco después del veredicto.

## Reserva para las fichas de #260 (14/12/2026)

- Tres días (L, S, D) **posteriores al 14/12/2026**. Los tres días que se publicaron por error en el PR #262 ya no
  valen como reservados y no se usan.
- El veredicto se da cuando los tres días han terminado y están reservados en la base.
- **El investigador no usa para #260 ninguna instantánea del panel `/api/analitica` posterior a la del 14/12/2026**
  (generada el 14/12 a las 03:30 UTC), ni su desglose por fecha.
- Comprobado: esa instantánea evalúa los días de servicio del 30/11 al 13/12. Como `evaluacion.ejecutar` usa
  `hasta = ahora`, su ventana acaba el 14/12 a las 04:30 de Madrid, y puede incluir viajes nocturnos del servicio
  del 13/12 que pasan de la medianoche, ya en el día natural 14/12. No afecta a los días reservados, que son
  posteriores al 14/12.

## Procedimiento con la base de experimentos (#263)

`reservar` rechaza fechas futuras y **sustituye** la lista entera cada vez; `preparar` no hace nada sin reservas.

1. Cada día reservado, desde las 00:00 de Madrid de ese día y **antes de cualquier `preparar`** que pueda incluirlo
   (la copia de las 03:30 ya trae sus primeras horas), el evaluador ejecuta `reservar` con la **lista completa** de
   los días reservados ya alcanzados:
   `printf "AAAA-MM-DD\n…" | sudo -u as /usr/local/sbin/mugituz-experimentos reservar`.
2. Después comprueba con `sudo -u as /usr/local/sbin/mugituz-experimentos estado` que `dias_reservados_guardados`
   es el número de días ya alcanzados y, tras la siguiente `preparar`, que `reservas_pendientes_de_aplicar` es
   `false`.
3. Mientras no se haya alcanzado el primer día reservado no hay reservas y `preparar` no se ejecuta (el propio guion
   lo impide).
4. Si `reservar` falla o `estado` no cuadra, no se ejecuta `preparar` y se avisa al maestro.
