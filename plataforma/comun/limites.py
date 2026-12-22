"""Límites de peticiones para lo que se publica en internet (el mapa detrás de Cloudflare Tunnel).

Un **cubo de fichas** por cliente: admite una ráfaga (abrir el mapa pide de golpe el fondo, los datos y las paradas)
y después ``por_minuto`` sostenidas. La memoria está acotada: pasado ``max_clientes`` se olvida al más antiguo.
"""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

# Por IP, y tras una IP puede haber varias personas (un jurado en una oficina, #318). Medido el 15/12/2026: abrir la
# app son 52 peticiones en 10 s (más ~30 del fondo) y después 15–26/min, más hasta 30/min de recorridos (#303) y el
# fondo al mover el mapa. Cinco personas que abren a la vez son ~410 en 10 s: la ráfaga las cubre con margen. El
# ritmo sostenido no sube (5 personas en el peor caso, ~550/min), así que quien abusa sigue en 10 por segundo.
GENERAL_POR_MINUTO, GENERAL_RAFAGA = 600, 600
# El planificador (aparcado) es lo único caro: una búsqueda de viaje puede costar segundos
CARAS_POR_MINUTO, CARAS_RAFAGA = 20, 10
SIMULTANEAS = 48            # hilos atendiendo a la vez; más allá, 503 en vez de agotar la memoria
# Prueba de carga (#519, #529): con ~100 personas en «Ir» el planificador se saturaba y cada búsqueda esperando tenía
# uno de los 48 huecos; el directo daba 503. Las búsquedas de viaje tienen su propio tope y todo lo que va al
# planificador, otro: así quedan siempre huecos para el mapa.
BUSQUEDAS = 8               # búsquedas de viaje (/api/plan/planificar) a la vez; más, «ocupado» (503)
HACIA_PLANIFICADOR = 24     # peticiones esperando al planificador a la vez (cualquier ruta); más, 503


class Limitador:
    def __init__(self, por_minuto, rafaga, max_clientes=10000, reloj=time.monotonic):
        self.ritmo = por_minuto / 60.0
        self.rafaga = float(rafaga)
        self.max_clientes = max_clientes
        self.reloj = reloj
        self.cubos = OrderedDict()          # clave -> (fichas, instante)
        self.lock = threading.Lock()

    def __len__(self):
        return len(self.cubos)

    def permitir(self, clave):
        """(True, 0) si se atiende; (False, segundos hasta la próxima ficha) si no."""
        with self.lock:
            ahora = self.reloj()
            fichas, antes = self.cubos.pop(clave, (self.rafaga, ahora))
            fichas = min(self.rafaga, fichas + (ahora - antes) * self.ritmo)
            permitido = fichas >= 1
            if permitido:
                fichas -= 1
            self.cubos[clave] = (fichas, ahora)
            while len(self.cubos) > self.max_clientes:
                self.cubos.popitem(last=False)
            return permitido, 0.0 if permitido else (1 - fichas) / self.ritmo


@dataclass
class Limites:
    """Lo que aplica el servidor del mapa. ``cabecera_ip``: de dónde sale la IP real (``CF-Connecting-IP`` detrás
    del túnel); sin ella, la del socket. Solo debe configurarse si el servidor está detrás de un proxy de confianza."""
    general: Limitador = field(default_factory=lambda: Limitador(GENERAL_POR_MINUTO, GENERAL_RAFAGA))
    caras: Limitador = field(default_factory=lambda: Limitador(CARAS_POR_MINUTO, CARAS_RAFAGA))
    simultaneas: threading.BoundedSemaphore | int = SIMULTANEAS
    cabecera_ip: str | None = None
    busquedas: threading.BoundedSemaphore | int = BUSQUEDAS
    planificador: threading.BoundedSemaphore | int = HACIA_PLANIFICADOR

    def __post_init__(self):
        for nombre in ('simultaneas', 'busquedas', 'planificador'):
            if isinstance(getattr(self, nombre), int):
                setattr(self, nombre, threading.BoundedSemaphore(getattr(self, nombre)))

    @classmethod
    def desde_entorno(cls):
        return cls(cabecera_ip=os.environ.get('MAPA_CABECERA_IP') or None)

    def cliente(self, cabeceras, direccion):
        if self.cabecera_ip:
            valor = (cabeceras.get(self.cabecera_ip) or '').strip()
            if valor and len(valor) <= 45:
                return valor
        return direccion
