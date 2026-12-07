"""¿Se enseña un paso por una parada, y cómo? Un solo criterio para todos los letreros (7/12/2026).

Medido con 312.986 pasos reales de Dbus (29/11–7/12): quitar el bus del letrero 60 s después de su hora prevista lo
daba por pasado antes de tiempo el 7,9 % de las veces (el 4,3 % con 2 min o más); la previsión oficial de Dbus, el
32,9 %. Esperar a que llegue un GPS más allá de la parada no se equivocó ninguna vez (llega ~3 min después del paso
real). Por eso, en los viajes con GPS:

- antes de su hora prevista: los minutos que faltan;
- pasada su hora, sin GPS que lo confirme: **«Pasando»** (el bus siguiente, debajo);
- solo cuando un GPS lo deja atrás, desaparece.

Sin GPS (horario o previsión heredada), como siempre: se enseña hasta 60 s después de su hora.
"""

from __future__ import annotations

PASADAS_S = 60              # sin GPS: una salida de hace menos de un minuto todavía se enseña («ahora»)
PASANDO_DESDE_S = 30        # con GPS: «Pasando» cuando su hora quedó atrás hace más de esto y no hay confirmación
PASANDO_MAX_S = 15 * 60     # tope por si el bus deja de mandar GPS (su previsión caduca antes, a los 10 min)


def estado(v, pos, t, ahora_s):
    """None (no se enseña), 'pasando' o 'previsto' para el viaje ``v`` en su parada ``pos`` (hora ``t``).

    ``v['confirmado_hasta']``: posición de la última parada que un GPS ya ha dejado atrás (-1 si ninguna); no está
    en los viajes sin GPS."""
    conf = v.get('confirmado_hasta')
    if conf is None:
        return 'previsto' if t >= ahora_s - PASADAS_S else None
    if pos <= conf or t < ahora_s - PASANDO_MAX_S:
        return None
    return 'pasando' if t < ahora_s - PASANDO_DESDE_S else 'previsto'
