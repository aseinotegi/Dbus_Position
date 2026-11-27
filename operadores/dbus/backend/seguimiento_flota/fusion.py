"""Fusión de lecturas GTFS-RT y SIRI en un único marcador por vehículo.

Reglas (glosario, apartado «Normalizar y deduplicar» y «Elegir por hora GPS»):

* El marcador solo avanza con una medición GPS válida **más reciente**. Nunca retrocede.
* Misma hora GPS y mismas coordenadas (≤ ``TOLERANCIA_M``): se funden; se anota la fuente.
* Misma hora GPS y coordenadas distintas: se registra la distancia y se mantiene el punto mostrado.
* Si cambia el viaje se inicia un tramo nuevo (se reinicia el rastro).
* Lecturas sin hora GPS o sin coordenada válida se cuentan para diagnóstico, nunca se muestran.
"""

from __future__ import annotations

from collections import Counter, deque

from plataforma.comun.geo import coordenada_valida, haversine_m

TOLERANCIA_M = 1.0


class Fusion:
    def __init__(self, max_rastro=12, max_discrepancias=50):
        self.vehiculos = {}
        self.max_rastro = max_rastro
        self.contadores = Counter()
        self.discrepancias = deque(maxlen=max_discrepancias)
        self.ultimo_por_fuente = {}     # fuente -> {vehiculo: gps}

    def aplicar(self, fuente, registros, recepcion):
        """Aplica las lecturas de una consulta. Devuelve un Counter con lo ocurrido."""
        resultado = Counter()
        ultimos = self.ultimo_por_fuente.setdefault(fuente, {})
        for r in registros:
            vid, gps, lat, lon = r.get('vehiculo_id'), r.get('gps'), r.get('latitud'), r.get('longitud')
            if not vid:
                resultado['sin_vehiculo'] += 1
                continue
            if gps is None:
                resultado['sin_hora_gps'] += 1
                continue
            if not coordenada_valida(lat, lon):
                resultado['coordenada_invalida'] += 1
                continue
            previo_fuente = ultimos.get(vid)
            if previo_fuente is None or gps > previo_fuente:
                ultimos[vid] = gps
            actual = self.vehiculos.get(vid)
            if actual is None:
                self.vehiculos[vid] = self._nuevo(fuente, r, recepcion)
                resultado['nuevo_vehiculo'] += 1
                continue
            actual['vista'][fuente] = recepcion
            if gps > actual['gps']:
                cambio_viaje = (r.get('viaje_id') or '') != (actual['viaje_id'] or '') or \
                    (r.get('linea') or '') != (actual['linea'] or '')
                avance = haversine_m(actual['lat'], actual['lon'], lat, lon)
                self._actualizar(actual, fuente, r, recepcion, cambio_viaje)
                resultado['cambio_viaje' if cambio_viaje else 'posicion_nueva'] += 1
                if not cambio_viaje:
                    actual['ultimo_avance_m'] = round(avance, 1)
            elif gps == actual['gps']:
                d = haversine_m(actual['lat'], actual['lon'], lat, lon)
                if d <= TOLERANCIA_M:
                    resultado['repetida' if fuente in actual['fuentes'] else 'coincide_otra_fuente'] += 1
                    actual['fuentes'].add(fuente)
                else:
                    resultado['discrepancia'] += 1
                    self.discrepancias.append({
                        'vehiculo_id': vid, 'gps': gps, 'distancia_m': round(d, 1),
                        'mostrado': {'fuente': sorted(actual['fuentes']), 'lat': actual['lat'], 'lon': actual['lon']},
                        'descartado': {'fuente': fuente, 'lat': lat, 'lon': lon}})
            else:
                resultado['antigua_ignorada'] += 1
        self.contadores.update(resultado)
        return resultado

    def _nuevo(self, fuente, r, recepcion):
        estado = {'vehiculo_id': r['vehiculo_id'], 'vista': {fuente: recepcion}, 'rastro': deque(maxlen=self.max_rastro),
                  'tramos': 0}
        self._actualizar(estado, fuente, r, recepcion, True)
        return estado

    def _actualizar(self, estado, fuente, r, recepcion, nuevo_tramo):
        if nuevo_tramo:
            estado['rastro'].clear()
            estado['tramos'] += 1
            estado['ultimo_avance_m'] = None
        estado.update(linea=r.get('linea'), viaje_id=r.get('viaje_id'), gps=r['gps'], lat=r['latitud'],
                      lon=r['longitud'], parada_ref=r.get('parada_ref'), sentido_rt=r.get('sentido'),
                      fuentes={fuente}, fuente_primera=fuente,
                      recepcion=recepcion)
        estado['rastro'].append((r['gps'], r['latitud'], r['longitud']))

    def olvidar(self, ahora, max_edad_s):
        """Quita vehículos cuya última hora GPS supera ``max_edad_s``. Devuelve cuántos."""
        viejos = [v for v, e in self.vehiculos.items() if (ahora - e['gps']).total_seconds() > max_edad_s]
        for v in viejos:
            del self.vehiculos[v]
        return len(viejos)
