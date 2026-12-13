# Semana de prueba 13–18/12/2026: medición (#221, #229)

Una fila por tarea lanzada desde el 13/12 a las 10:00 (lo anterior termina como iba y se anota aparte).
Hora en Europe/Madrid. «Vueltas R/P» = bloqueos del revisor / CAMBIOS del probador. «A la vez» = agentes de
desarrollo activos cuando empezó. «Mismo agente» = sí, o «no:» y el motivo de la sustitución (contexto agotado, sesión caída, retirado).

| Tarea | PR | Especialista | Inicio | Fusión | Vueltas R/P | A la vez | Mismo agente | Choques o fallos de integración |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| #226 vías desde Geofabrik | #238 | backend-datos-1 | 13/12 ~11:50 | 13/12 (0.77.6) | 1/1 (conjunto) | 3 | sí | ninguno (solo `MINIMO_PRUEBAS`) |
| #219 trenes en la vía | #237 | frontend-mapa-1 | 13/12 ~11:55 | 13/12 (0.77.7) | 3/1 (conjunto) | 3 | sí | ninguno (solo `MINIMO_PRUEBAS`) |
| #234 filas de «¿A dónde vas?» | #239 | frontend-cerca-1 | 13/12 ~12:10 | 13/12 (0.78.0) | 2/1 (conjunto) | 3 | sí | CI roja en la 1.ª entrega (humo propio ≠ `humo.py`) |
| #232 plantilla del PR | #242 | operacion | 13/12 ~13:05 | 13/12 13:38 | 1/– | 3 | sí | ninguno |

## En curso al empezar la prueba (no cuentan para la comparación)

| Tarea | PR | Agente (firma a posteriori) | Inicio | Vueltas R/P hasta la orden |
| --- | --- | --- | --- | --- |
| #217 líneas sobre el viaje | #218 | frontend-cerca | 13/12 08:3x | 0/0 (fusionado 0.77.1) |
| #216 andar y rodeos | #224 | backend-planificador-1 | 13/12 08:3x | 1/0 |
| #220 trazados de tren | #222 | backend-datos-1 | 13/12 09:0x | 0/– |
| #215 paradas de Urbieta | #225 | frontend-mapa-1 | 13/12 09:0x | 0/– |
| #208 «Cerca de ti» vivo | #223 | frontend-fichas-1 | 13/12 09:0x | 3/– (2 de lógica + 1 por conflicto con main) |
| #227 batería de viajes | #228 | backend-planificador-2 | 13/12 09:5x | 1/– |

## Uso gastado (anotar al empezar cada día y en el resumen)

| Día | 5 h | Semanal |
| --- | --- | --- |
| 13/12 10:06 | 46 % | 33 % |
| 13/12 13:40 | 4 % (tras reinicio 13:10) | 40 % |

## Casos de cuaderno (para el resumen del 17/12)

- **Sirvió**: frontend-mapa-1 (#237) leyó en su cuaderno «comprobar quién usa `veh.lat`» después de la 1.ª vuelta y
  la 2.ª entrega ya cubría todo lo que dibuja un tren seguido. backend-datos-1 (#238) partió de la nota de relevo de
  #222 y no repitió el error de añadir un servidor de terceros.
- **No sirvió (aún)**: frontend-cerca-1 (#239) entregó «0 fallos» de un humo propio con la CI en rojo; el aprendizaje
  ya está en su cuaderno y en `comun.md`. También perdió ~20 min con un `pgrep` que se encontraba a sí mismo.
