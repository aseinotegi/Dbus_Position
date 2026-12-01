"""Salud de ingestión: latido, persistencia y cadencia propia de cada fuente."""

from datetime import datetime, timezone


def evaluar(estado, instante=None):
    instante = instante or datetime.now(timezone.utc)

    def edad(valor):
        return (instante - datetime.fromisoformat(valor.replace('Z', '+00:00'))).total_seconds()

    motivos = []
    try:
        if not -30 <= edad(estado['actualizado_utc']) < 180:
            motivos.append('latido caducado')
        if not estado.get('almacen_ok', True):
            motivos.append('almacenamiento no disponible')
        cola = estado.get('cola', {})
        if cola.get('mas_antigua_utc') and edad(cola['mas_antigua_utc']) > 180:
            motivos.append('capturas pendientes de persistir durante más de 180 segundos')
        if cola.get('cuarentena'):
            motivos.append('capturas en cuarentena pendientes de revisión')
        if not estado.get('cobertura', {}).get('ok', True):
            motivos.append('catálogo sin cobertura completa')
        feeds = estado['feeds']
        if not feeds:
            motivos.append('sin fuentes asignadas')
        for feed in feeds:
            margen = max(600, feed['cadencia_s'] * 2 + 180)
            if not feed.get('ultimo_ok_utc') or not -30 <= edad(feed['ultimo_ok_utc']) <= margen:
                motivos.append(f"{feed['operador']}/{feed['tipo']}: sin consulta correcta dentro de su cadencia")
    except (KeyError, TypeError, ValueError):
        motivos.append('estado inválido')
    return {'ok': not motivos, 'motivos': motivos}
