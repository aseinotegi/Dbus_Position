"""Predicción de avance y llegada de un bus a lo largo de su recorrido.

El tiempo de cada tramo (de la parada i a la i+1 de un trazado) sale, por orden de preferencia, de:
1. **histórico**: mediana observada para ese tramo, tipo de día y franja horaria (``modelo_tramos.json``,
   generado por ``historico/pasos_por_parada.py`` a partir de las posiciones guardadas);
2. **horario**: diferencia programada en el GTFS estático para un viaje representativo de ese trazado;
3. **velocidad media**: longitud del tramo a ``VELOCIDAD_DEFECTO_MS``.

El tiempo de tramo incluye la parada (subida y bajada) y el tráfico habitual de esa franja, porque se mide de
paso a paso por parada. El tráfico **de ahora** entra con ``factor``: el ritmo reciente del propio bus frente
al modelo (1 = normal, 1,5 = un 50 % más lento). Lo calcula el servidor con cada GPS nuevo.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

VELOCIDAD_DEFECTO_MS = 4.0       # ~14 km/h: media urbana de bus con paradas
# Paradas por delante del último GPS que puede adelantarse el bus dibujado en el mapa. Con 2, el bus se quedaba en el
# tope el 52 % del tiempo en que el real se movía, para saltar después: el GPS se publica ~1:45 después de tomarse y
# el siguiente llega 2 min más tarde, así que cuando le toca el relevo el GPS tiene ya hasta ~3:45. Medido con evaluar-posicion (7 días, 2,76 millones de instantes): con 5, error mediano
# 112 m (antes 139), p90 347 m (498), saltos > 300 m 6 % (36 %), parado en el mapa 13 % (52 %); 6 ya no mejora.
MAX_PARADAS_ADELANTE = 5
MIN_MUESTRAS_FRANJA = 3
MIN_MUESTRAS_TOTAL = 5
MIN_PASOS_ESPERA = 30      # pasos por una parada para fiarse de su espera estimada (``pasos_por_parada.esperas``)
_SEMAFOROS = None          # semáforos de OpenStreetMap, leídos una vez y solo si se dibuja en marcha (``semaforos``)


def _semaforos():
    global _SEMAFOROS
    if _SEMAFOROS is None:
        from operadores.dbus.backend.prediccion import semaforos
        _SEMAFOROS = semaforos.cargar()
    return _SEMAFOROS


def tipo_dia(t_local):
    """'L' laborable, 'S' sábado o servicio reducido, 'D' domingo o festivo (ver ``calendario``)."""
    from plataforma.red_de_transporte.calendario import tipo_dia as segun_calendario
    return segun_calendario(t_local)


def clave_franja(t_local):
    return f'{tipo_dia(t_local)}|{t_local.hour:02d}'


class Predictor:
    def __init__(self, gtfs, modelo=None, semaforos=None):
        from operadores.dbus.backend.historico.pasos_por_parada import VERSION_MODELO
        self.gtfs = gtfs
        # Un modelo de otra versión (claves de tramo distintas) no se usa: mejor el horario que un dato mal leído
        self.modelo = modelo if modelo and modelo.get('version') == VERSION_MODELO else {}
        self.tramos = self.modelo.get('tramos', {})
        self.esperas = self.modelo.get('esperas', {})
        self._semaforos = semaforos         # None: se leen de <DBUS_DATOS>/semaforos.json la primera vez que hagan falta
        self._semaforos_por_shape = {}

    @property
    def semaforos(self):
        if self._semaforos is None:
            self._semaforos = _semaforos()
        return self._semaforos

    @classmethod
    def cargar(cls, gtfs, ruta_modelo):
        ruta = Path(ruta_modelo)
        modelo = None
        if ruta.exists():
            try:
                modelo = json.loads(ruta.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                modelo = None
        return cls(gtfs, modelo)

    def info(self):
        if not self.modelo:
            return {'estado': 'sin histórico: se usa el horario programado', 'tramos': 0}
        utiles = sum(1 for tr in self.tramos.values() for f in tr.values()
                     if f.get('*') and f['*'][3] >= MIN_MUESTRAS_TOTAL)
        estado = (f'histórico ({utiles} tramos con datos suficientes)' if utiles
                  else 'histórico aún escaso: se usa el horario programado')
        total = sum(len(tr) for tr in self.tramos.values())
        return {'estado': estado, 'tramos_utiles': utiles, 'madurez_pct': round(100 * utiles / total) if total else 0,
                'generado_utc': self.modelo.get('generado_utc'),
                'desde': self.modelo.get('desde'), 'hasta': self.modelo.get('hasta'),
                'pasos': self.modelo.get('pasos'), 'tramos': sum(len(v) for v in self.tramos.values())}

    # ------------------------------------------------------------------ tiempos de tramo
    def tiempo_tramo(self, shape, rec, i, t_local):
        """(segundos, fuente) para recorrer el tramo i (de la parada i a la i+1)."""
        n = len(rec.paradas)
        if i < 0 or i >= n - 1:
            a = 0.0 if i < 0 else rec.paradas[-1][1]
            b = rec.paradas[0][1] if i < 0 else rec.largo
            return max(1.0, (b - a) / VELOCIDAD_DEFECTO_MS), 'velocidad media'
        datos = self.tramos.get(shape, {}).get(f'{rec.paradas[i][0]}>{rec.paradas[i + 1][0]}')
        if datos:
            clave = clave_franja(t_local)
            fila = datos.get(clave)
            if fila and fila[3] >= MIN_MUESTRAS_FRANJA:
                return fila[0], 'histórico'
            tipo, hora = clave.split('|')
            vecinas = [datos.get(f'{tipo}|{(int(hora) + d) % 24:02d}') for d in (-1, 1)]
            vecinas = [v for v in vecinas if v and v[3] >= MIN_MUESTRAS_FRANJA]
            if vecinas:
                return sum(v[0] for v in vecinas) / len(vecinas), 'histórico'
            total = datos.get('*')
            if total and total[3] >= MIN_MUESTRAS_TOTAL:
                return total[0], 'histórico'
        tr = self.gtfs.trazado(shape)
        tiempos = (tr or {}).get('tiempos')
        if tiempos and len(tiempos) == len(tr['paradas']) and len(tr['paradas']) == n:
            dt = tiempos[i + 1] - tiempos[i]
            if dt > 0:
                return float(dt), 'horario'
        largo = rec.paradas[i + 1][1] - rec.paradas[i][1]
        return max(1.0, largo / VELOCIDAD_DEFECTO_MS), 'velocidad media'

    def _limites(self, rec, i):
        a = 0.0 if i < 0 else rec.paradas[i][1]
        b = rec.paradas[i + 1][1] if i + 1 < len(rec.paradas) else rec.largo
        return a, b

    # ------------------------------------------------------------------ avance y llegada
    def avanzar(self, shape, rec, metros, t_local, segundos, factor=1.0, limite_m=None):
        """Metros estimados tras ``segundos`` desde ``metros`` en el instante ``t_local``, sin pasar de ``limite_m``.
        Devuelve (metros, fuente_principal)."""
        tope = rec.largo if limite_m is None else min(rec.largo, limite_m)
        fuentes = []
        restante = segundos
        t = t_local
        while restante > 0 and metros < tope - 0.5:
            i = rec.tramo_de(metros)
            a, b = self._limites(rec, i)
            dur, fuente = self.tiempo_tramo(shape, rec, i, t)
            dur *= factor
            fuentes.append(fuente)
            v = (b - a) / dur if dur > 0 else VELOCIDAD_DEFECTO_MS
            if v <= 0:
                break
            hasta_fin = max(0.0, (b - metros) / v)
            if restante <= hasta_fin:
                metros += v * restante
                break
            restante -= hasta_fin
            t = t + timedelta(seconds=hasta_fin)
            metros = b + 0.01
        return min(metros, tope), (fuentes[0] if fuentes else None)

    # ------------------------------------------------------------------ pausas en paradas y semáforos (#326)
    def semaforos_de(self, shape, rec):
        """Metros de los semáforos en el camino de ese trazado (calculado una vez por trazado)."""
        if shape not in self._semaforos_por_shape:
            from .perfil_movimiento import semaforos_en_recorrido
            self._semaforos_por_shape[shape] = semaforos_en_recorrido(rec, self.semaforos, [d for _, d in rec.paradas])
        return self._semaforos_por_shape[shape]

    def espera_parada(self, rec, i, t_local):
        """Segundos que se dibuja el bus parado en la parada i: los de esa franja si hay pasos suficientes, si no los
        de todo el día, y si no ``ESPERA_PARADA_S``."""
        from .perfil_movimiento import ESPERA_PARADA_S
        datos = self.esperas.get(rec.paradas[i][0]) if 0 <= i < len(rec.paradas) else None
        if datos:
            for clave in (clave_franja(t_local), '*'):
                fila = datos.get(clave)
                if fila and fila[1] >= MIN_PASOS_ESPERA:
                    return float(fila[0])
        return ESPERA_PARADA_S

    def curva(self, shape, rec, metros, t_local, horizonte_s, factor=1.0, limite_m=None, marcha=False,
              semaforos_m=None, tope_semaforo_s=None, marcha_sobrante=False):
        """``Curva`` (segundo, metros) con las pausas, desde el inicio del tramo que contiene ``metros``.
        ``semaforos_m``: los del trazado si es None."""
        from .perfil_movimiento import construir_curva

        def tiempo(i, t):
            dur, fuente = self.tiempo_tramo(shape, rec, i, t)
            return dur * factor, fuente
        return construir_curva(rec, metros, tiempo, lambda i, t: self.espera_parada(rec, i, t),
                               self.semaforos_de(shape, rec) if semaforos_m is None else semaforos_m, t_local,
                               horizonte_s, limite_m, marcha, tope_semaforo_s, marcha_sobrante)

    def dibujo(self, shape, rec, metros, salida_utc, recibido_utc, retener_s, limite_m=None, base=None, factor=1.0,
               marcha=False, ajustes=None, espera_desde=None, arranque=None):
        """``Dibujo`` del bus desde un GPS en ``metros`` que puede avanzar desde ``salida_utc`` (hora del GPS, o de
        salida en cabecera) y se recibió en ``recibido_utc``.

        Plan v2 (#358), solo con ``marcha`` y ``ajustes`` (``perfil_movimiento.AjustesMarcha``; sin ellos, todo
        igual que antes y ``espera_desde`` y ``arranque`` no se usan): semáforos agrupados, tope de espera en
        semáforo, ``espera_desde`` (``Dibujo.quieto_desde`` del dibujo anterior del mismo viaje en el instante de
        este) y ``arranque`` = (metros, instante) al encadenar con el viaje anterior (``arranque_encadenado``)."""
        from .perfil_movimiento import Dibujo, agrupar_semaforos, anclas
        tope = rec.largo if limite_m is None else min(rec.largo, limite_m)
        horizonte = (recibido_utc - salida_utc).total_seconds() + retener_s + 60
        paradas = [d for _, d in rec.paradas]
        sems = self.semaforos_de(shape, rec)
        v2 = marcha and ajustes is not None
        if v2:
            sems = agrupar_semaforos(paradas, sems, ajustes.agrupar_m, ajustes.grupo_max_m, ajustes.absorber_parada_m,
                                     ajustes.absorcion_en_cadena)
        curva = self.curva(shape, rec, metros, salida_utc.astimezone(), max(60.0, horizonte), factor, tope, marcha,
                           sems if v2 else None, ajustes.tope_semaforo_s if v2 else None,
                           v2 and ajustes.marcha_sobrante)
        origen = salida_utc - timedelta(seconds=curva.tiempo_de(metros))
        lista = anclas(paradas, sems)
        if not v2:
            return Dibujo(curva, origen, metros, salida_utc, recibido_utc, retener_s, tope, lista, base, marcha=marcha)
        return Dibujo(curva, origen, metros, salida_utc, recibido_utc, retener_s, tope, lista, base, marcha=marcha,
                      paradas_m=tuple(paradas), tope_semaforo_s=ajustes.tope_semaforo_s, espera_desde=espera_desde,
                      arranque=arranque if base is None else None, v_alcance=ajustes.v_alcance,
                      arranque_solo_delante=ajustes.arranque_solo_delante,
                      retencion_en_parada=ajustes.retencion_en_parada, marcha_sobrante=ajustes.marcha_sobrante,
                      continuidad_espera=ajustes.continuidad_espera,
                      arranque_salto_max_m=ajustes.arranque_salto_max_m)

    def eta(self, shape, rec, metros, t_local, metros_destino, factor=1.0):
        """Segundos estimados para ir de ``metros`` a ``metros_destino``. Devuelve (segundos, fuente)."""
        if metros_destino <= metros:
            return 0.0, None
        total = 0.0
        fuentes = []
        t = t_local
        while metros < metros_destino - 0.5:
            i = rec.tramo_de(metros)
            a, b = self._limites(rec, i)
            dur, fuente = self.tiempo_tramo(shape, rec, i, t)
            dur *= factor
            fuentes.append(fuente)
            fin = min(b, metros_destino)
            parte = dur * (fin - metros) / (b - a) if b > a else 0.0
            total += parte
            t = t + timedelta(seconds=parte)
            if fin >= b - 1e-6 and b < metros_destino:
                metros = b + 0.01
            else:
                metros = fin
            if b >= rec.largo:
                break
        principal = max(set(fuentes), key=fuentes.count) if fuentes else None
        return total, principal
