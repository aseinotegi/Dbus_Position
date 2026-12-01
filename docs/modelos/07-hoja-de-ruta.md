# 7. Hoja de ruta de los modelos

Orden pensado para que cada paso se apoye en el anterior y en los datos que se van acumulando.

## Ahora – mediados de diciembre: acumular y vigilar

- Dejar que el análisis diario construya la serie de métricas (`metricas_diarias.jsonl`).
- **Festivos**: tratar el 6 y el 8 de diciembre como domingo (calendario del GTFS) y separar el periodo navideño
  para que no contamine el modelo de tramos.
- **Recuperar el 12 % de viajes** cuyo horario no encaja con su trazado (construir el recorrido de cada variante con
  sus propias paradas).

## Con 2–3 semanas: el modelo combinado

- **Combinar según la antelación**: retraso por GPS para lo inmediato y tiempos de tramo para lo lejano, o una
  mezcla ponderada aprendida (el peso de cada método según los minutos que faltan, la línea y la franja).
- **Pérdida gradual del retraso**: en vez de suponer que el retraso actual se mantiene, aprender cuánto se conserva
  a k paradas (`retraso futuro ≈ a(k) × retraso actual + b(tramo, franja)`). Los datos ya muestran que se diluye
  (correlación 0,95 → 0,53 a 20 paradas).
- **Informe para Dbus** con la serie diaria, desglose por línea, hora y antelación, ejemplos reales y el problema de
  cabecera.

## Con 1–2 meses: tráfico en vivo y modelos más potentes

- **Los buses de delante como sensores**: lo que tardó el bus anterior de la misma línea (o de otra que comparta la
  calle, en el mismo sentido) en los mismos tramos hace pocos minutos. Es la forma de saber que **hoy** hay atasco
  donde normalmente no lo hay.
- **Aprendizaje automático** (gradient boosting, por ejemplo LightGBM): predice el tiempo hasta la parada con
  variables como línea, tramo, hora, tipo de día, retraso actual, distancia, ritmo del bus, tiempos recientes de
  los buses de delante. Se entrena fuera de horas en la Raspberry y se evalúa con el mismo protocolo
  (validación cruzada por **semanas**). Con pocos datos sobreajusta: no antes de ~1 mes.
- **Margen por franja** y margen para el modelo combinado.

## Publicación: nuestras previsiones como feed estándar (1/12/2026, v0.13.0)

El mapa de Dbus publica `/gtfs-rt/trip-updates.pb` (y `.json`): GTFS-Realtime TripUpdates, el formato que ya publica
Dbus y que consumen Google Maps, Moveuskadi o cualquier app. Para cada bus con GPS de los últimos 10 min: la hora
prevista en cada parada que le queda (programada + retraso medido por GPS, regla de cabecera), su retraso y la
**incertidumbre** (`uncertainty`, en segundos: la mitad del intervalo p10–p90 del margen calibrado para esa
antelación, situación y línea). Codificado sin dependencias en `plataforma/tiempo_real/gtfs_rt_salida.py` y
validado con la librería oficial `gtfs-realtime-bindings`. Si Dbus lo adopta, sus canales —y Google Maps a través de
ellos— mostrarían nuestras horas.

Desde v0.14.0 el feed incluye también los viajes que aún no han salido, con el retraso heredado del viaje
anterior del mismo coche y sin vehículo (todavía no lo hace ninguno).

**Calidad (v0.15.0).** `/gtfs-rt/estado.json` dice cuántos buses en ruta publica el feed (cobertura), por qué faltan
los demás (sobre todo viajes cuyo horario no encaja con su trazado) y el resultado de validar los bytes publicados
con las reglas del validador de MobilityData. El vigilante avisa al móvil si el feed se cae, se para, no cumple
GTFS-RT o pierde cobertura. Un viaje solo aparece una vez: si dos buses anuncian el mismo, manda el GPS más reciente.

## Más allá de Dbus: red multimodal y planificador (congelado)

El siguiente gran paso de producto: **origen → destino con transbordos y horas reales**.

- **Datos que ya recogemos**: horarios de todos los operadores de Gipuzkoa (Lurraldebus, urbanos), Renfe
  Cercanías y Media Distancia, Euskotren. Tiempo real de Renfe C1 (posición cada 20 s) y previsiones por estación de
  Euskotren.
- **Conexiones**: 8 estaciones de Renfe y 22 paradas de Euskotren a menos de 250 m de una parada de Dbus; unas 240
  paradas de Lurraldebus cerca de Dbus.
- **Paso 1 hecho (1/12/2026)**: `python -m plataforma red-multimodal` une los GTFS de los 21 operadores en la red de
  un día (`plataforma/red_multimodal/`). Para el 2/12: 2.546 paradas, 632 patrones, 8.264 viajes y 28.248
  transbordos a pie (13.958 entre operadores); el 99,9 % de las paradas forma una única red conectada. Los viajes
  se agrupan en patrones sin adelantamientos (lo que exige RAPTOR); los nocturnos de la víspera se incluyen; Renfe
  y Euskotren se recortan a Gipuzkoa.
- **Paso 2 hecho (1/12/2026)**: RAPTOR en `plataforma/planificador/raptor.py`
  (`python -m plataforma planificar --desde … --hasta … --hora 08:00`). Por rondas: la ronda k da la mejor llegada
  con k vehículos, así salen a la vez la opción más rápida y la de menos transbordos (frente de Pareto). Andando
  hasta 800 m al principio y al final, 1 min mínimo para cambiar de vehículo en la misma parada, respeta paradas
  solo de subida o bajada, ajusta la salida de casa al primer vehículo, descarta transbordos que ahorran menos de
  3 min y busca alternativas en salidas posteriores. Cada consulta tarda ~0,03 s en la Raspberry.
- **Paradas y alternativas (1/12/2026)**: cada parada tiene nombre limpio y municipio; las paradas del mismo sitio
  forman **lugares** (aceras, andenes, estación compartida); buscador sin tildes en euskera y castellano que prioriza
  estaciones, municipios y lugares con más líneas (`plataforma/red_multimodal/paradas.py`). El planificador empieza
  y termina en las paradas del lugar buscado, nunca encadena dos tramos andando y solo propone alternativas
  razonables (sin más transbordos que la más rápida, ≤ 30 min más tarde, ≤ 1,3× su duración, ≤ 800 m más andando).
- **Paso 3 hecho (1/12/2026, v0.9.0)**: RAPTOR planifica con **horas previstas**
  (`planificar --tiempo-real`). Cada operador con tiempo real aporta `operadores/<operador>/backend/tiempo_real.py`
  (Dbus: retraso medido por GPS con regla de cabecera; Renfe: retraso por tren y hora por estación; Euskotren:
  hora prevista por estación) y `plataforma/tiempo_real/previsto.py` la aplica a la red del día, separando en
  patrones distintos los viajes que un retraso hace adelantar. Una previsión guardada solo como cambio sigue
  vigente mientras el operador publica y el viaje no ha terminado (Euskotren publica de madrugada todo el día).
  Pendiente: viajes de Dbus aún sin salir (arrastrar el retraso del viaje anterior del bus) y la probabilidad de
  llegar a cada transbordo con los márgenes.
- **Modelos para los trenes**: el mismo enfoque (retraso actual, tramos entre estaciones, margen) aplicado a Renfe
  y Euskotren con su histórico.
- **Fiabilidad del transbordo**: con los márgenes de cada tramo se puede estimar la probabilidad de no perder la
  conexión («llegas al tren de las 08:12 con un 90 % de probabilidad»).

## Lo que pediríamos a Dbus (si colaboran)

| Dato | Qué desbloquea |
| --- | --- |
| GPS cada 15–30 s | Bus en el mapa casi exacto; llegada a corto plazo mucho más precisa |
| Rumbo y velocidad | Detección inmediata de atascos |
| Ocupación (contadores de pasajeros) | «Va lleno», planificación de capacidad |
| Asignación de viajes a cada bus (bloques) | Prever el siguiente viaje de cada bus y la salida de cabecera |
| Eventos de puertas | Tiempo real en cada parada; separar tiempo de parada y de circulación |
