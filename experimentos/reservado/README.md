# Días reservados (dueño: modelos-evaluador)

`dias.json` dice qué días de servicio quedan fuera de todo lo que ve o ajusta el investigador. Lo escribe solo el
evaluador; `exp_investigacion` (#91) debe excluirlos y `exp_completa` los contiene.

- **Periodo transitorio** (menos de 4 semanas de histórico de Dbus, que empezó el 27/11/2026): tres días recientes,
  un laborable, un sábado y un domingo o festivo. Un candidato pasa si gana en al menos 2 de 3.
- **Desde el 28/12/2026** (4 semanas completas): la última semana completa (lunes a domingo), que rota cada lunes.
  Gana con al menos 5 de 7. Navidad (24, 25 y 31/12, 1 y 6/1) y los festivos se marcan en `atipicos` y se miden
  aparte.
- Una semana o día reservado no se usa nunca para ajustar parámetros, tampoco después del veredicto.

## Reserva vigente (fijada el 14/12/2026)

| Día | Tipo | Por qué |
| --- | --- | --- |
| Lunes 14/12/2026 | Laborable | Primer día posterior al diagnóstico del #260 (panel del 14/12, servicio 30/11–13/12) |
| Sábado 19/12/2026 | Sábado | Primer sábado posterior |
| Domingo 20/12/2026 | Domingo | Primer domingo posterior |

Ninguno estaba en los datos del diagnóstico del investigador. El veredicto de las fichas que dependan de ellos no
puede darse antes del lunes 21/12.

## Cuidado con el panel

`/api/analitica` agrega los últimos 14 días y tiene un desglose por fecha: desde el 15/12 incluye días reservados.
El investigador diagnostica con instantáneas del panel que no los contengan (la del 14/12 cubre 30/11–13/12) y no
mira el desglose por fecha de los días de arriba.
