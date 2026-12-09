# Hoja de ruta

## Plataforma de datos · actualización 27/11/2026

- [x] 13 recolectores por servicio, archivos y salud independientes; cobertura de 93 fuentes comprobada.
- [x] PostgreSQL con un esquema por servicio y migración repetible de ambos históricos SQLite.
- [x] Backend FastAPI de lectura con rutas v1 y documentación OpenAPI.
- [x] Respaldo multimodal opcional y mapa antiguo como muestra de pruebas.
- [ ] Frontend independiente conectado a la API (producto y tecnología pendientes de definir).
- [ ] Procesos de análisis separados, resultados versionados y cruces multimodales.

La arquitectura vigente está en [arquitectura.md](arquitectura.md). Las fases siguientes documentan
el trabajo y las mediciones del prototipo original de Dbus; sus decisiones de despliegue se han sustituido.

Objetivo: un servicio de buses que sorprenda a los usuarios, combinando la posición GPS con predicciones
basadas en el histórico, y una propuesta concreta para integrarlo en la app de Dbus.

## Fase 0 · Viabilidad de los datos ✅ (27/11/2026)

- [x] Lectores GTFS-RT, SIRI y TripUpdates; inventario de campos.
- [x] Captura y análisis de calidad: fuentes redundantes, 100 % de descargas correctas, GPS cada ~2 min,
      ~1 min 43 s de antigüedad al publicarse, 100 % de cruce con el GTFS estático.
- [x] Veredicto: **hay base** para mostrar la «última posición conocida» indicando su antigüedad.

## Fase 1 · Maqueta con el estilo de la app ✅

- [x] Mapa web y móvil; filtro de líneas en una fila (favoritas, «+ Líneas», buscador).
- [x] Autobús orientado según el sentido de marcha (calculado sobre el recorrido) y «hace x min» discreto.
- [x] Paradas cercanas con ubicación, próximos pasos (horario + retraso de Dbus) y bus de referencia.
- [x] Docker multiplataforma (amd64 / arm64) listo para la Raspberry.

## Fase 2 · Recogida de histórico (en curso: mínimo 1 semana)

- [x] Histórico SQLite de toda la flota, retrasos publicados, predicciones y evaluaciones.
- [x] Modelo de tiempos por tramo que se reentrena solo.
- [ ] Desplegar en la Raspberry y dejarla **7 días o más** recogiendo datos (ver `despliegue-raspberry.md`).
- [ ] Revisar a diario `/api/historico` y `/salud`; copia de seguridad semanal de `historico.sqlite`.

## Fase 2b · Base de datos multimodal (en curso)

- [x] Recolector de Gipuzkoa desde el índice oficial de Moveuskadi (22 operadores, 93 feeds) y Renfe Cercanías
      San Sebastián (tiempo real estatal filtrado por el núcleo 61).
- [x] Alertas de todos los operadores, con historial de versiones (inicio, cambios y última vez vista).
- [x] Archivo de todos los ficheros originales y de cada versión de GTFS.
- [ ] Revisar tras unos días qué operadores publican de verdad (hoy Lurraldebus y los urbanos envían feeds vacíos).
- [ ] Interpretar SIRI EstimatedTimetable y SituationExchange (de momento solo se archivan).
- [ ] Cruces multimodales: transbordos bus–tren, «¿llego al tren?», impacto de las alertas en los tiempos.
- [ ] Otras fuentes: dbizi, parkings de Donostia, incidencias de tráfico, meteorología.

### Qué publica cada fuente (comprobado el 27/11/2026)

| Fuente | Posiciones | Previsiones | Alertas | Notas |
| --- | --- | --- | --- | --- |
| Dbus | ✅ cada 2 min, 96 buses | ✅ retraso de la próxima parada | ✅ (vacío hoy) | También SIRI ET con previsiones |
| Euskotren | ❌ vacío (sin actualizar desde el 25/11) | ✅ parada a parada (≈4.500) | ✅ (vacío hoy) | |
| Renfe Cercanías (estatal) | ✅ cada ~20 s, estación y estado | ✅ retraso por tren | ✅ 89 (accesibilidad, incidencias) | Núcleo San Sebastián = prefijo 61 |
| Lurraldebus (7 empresas) | ❌ vacío | ❌ vacío | ❌ vacío | Se sigue vigilando por si empiezan a publicar |
| Urbanos (Hernani, Tolosa, Zarautz, Eibar, Errenteria, Oñati, Oiartzun, Arrasate) | ❌ vacío | — | ❌ vacío | |
| Irunbus, Lasarte, Renfe Media Distancia | — | — | — | Solo horarios (GTFS) |

## Fase 3 · Patrones y predicción

- [x] La posición estimada vuelve al bus real con cada GPS, avanza desde que se recibe, no se adelanta más de
      5 paradas (2 hasta la v0.64.0) y se detiene si no llega otro GPS en 4 min.
- [x] Tráfico actual: ritmo de cada bus (real frente a esperado) aplicado a su estimación y a su llegada.
- [x] Espera en cabecera hasta la hora de salida programada.
- [x] Indicador de madurez del modelo (porcentaje de tramos con datos suficientes).
- [ ] Informe tras la primera semana: tramos más lentos y más variables por franja horaria.
- [x] Comparar el acierto del modelo propio con Dbus y con el horario: `python -m operadores.dbus evaluar`
      (backtesting sobre PostgreSQL, validación cruzada por día). 30/11: GPS + horario 1:14 de error medio frente
      a 2:40 de Dbus.
- [ ] Repetir la evaluación con la semana completa y decidir el método por línea y antelación (combinar
      retraso por GPS a corto plazo con tramos a más de 15 min).
- [ ] Festivos: tratarlos como domingo usando el calendario del GTFS.
- [ ] Mejorar la llegada combinando el retraso publicado con la posición real (casos «llega ahora» con el bus a 3 paradas).
- [x] Regla de cabecera en la evaluación: un bus parado en el inicio no sale antes de su hora.
- [ ] Permanencia en cabecera y regulación: detectar buses parados en el inicio del recorrido.
- [ ] Explorar variables externas (lluvia, eventos, obras) para los tramos variables.

## Fase 4 · Propuesta a Dbus

- [ ] Documento con las métricas: frescura, puntualidad, acierto de previsiones, mejora de la posición estimada.
- [ ] Demo en vivo (vista móvil) con el estilo de su app.
- [ ] Plan de integración: qué aportaría su sistema interno (GPS más frecuente, rumbo, ocupación real).
- [ ] Revisar licencias y condiciones de uso de los datos antes de publicar nada.

## Backlog técnico

- [ ] Planificador de viajes (pestaña «Planifica»): Dijkstra / RAPTOR sobre el GTFS.
- [ ] Filtro de Kalman para el estado del bus (posición y velocidad) entre GPS.
- [ ] Limpieza o agregación del histórico pasados N meses.
- [ ] Panel web de calidad del histórico (gráficas de evolución).
- [ ] Exportar los tramos en GeoJSON para visualizarlos coloreados por velocidad.

## Cuántos datos hacen falta

El modelo usa, para cada tramo entre paradas, la **mediana por tipo de día (laborable, sábado o domingo) y por hora**,
y exige al menos 3 muestras por franja (5 en total). Las líneas 8, 9 y 29 pasan unas 4 veces por hora y sentido:

| Tiempo recogido | Qué se puede predecir con fiabilidad |
| --- | --- |
| 1 día laborable | Tiempos medios de cada tramo, sin distinguir horas |
| 1 semana | Laborables por hora (unas 20 muestras por tramo y hora); sábados y domingos, solo con la media total |
| 3–4 semanas | Sábados y domingos por hora; empieza a notarse la variabilidad (p75/p90) para dar rangos |
| Varios meses | Estacionalidad, festivos y eventos; validar el modelo frente a Dbus con miles de llegadas |

Hasta entonces el sistema recurre al horario programado y lo corrige con el ritmo actual de cada bus.

## Decisiones tomadas

| Decisión | Motivo |
| --- | --- |
| FastAPI y Psycopg en imagen común | Dependencias fijadas; recolectores y API separados |
| Contenedores independientes por servicio | Reinicio, archivos y salud propios |
| PostgreSQL para captura nueva | Esquemas por servicio; SQLite original conservado e importado |
| La posición estimada es un «fantasma» aparte | El bus GPS real nunca se mueve con datos inventados ni retrocede |
| El fantasma parte del GPS al recibirlo | Con cada GPS nuevo vuelve a la posición real; `--estimacion-desde gps` lo adelanta según la hora GPS |
| Tráfico = ritmo del propio bus | Sin datos externos, el bus es el mejor sensor del tráfico que encuentra ahora |
| Rumbo calculado sobre el recorrido | Dbus no publica rumbo ni `direction_id` |
| Posición antigua a partir de 5 min | Lo normal es 1 min 40 s – 4 min; 5 min indica una actualización perdida |
| Histórico de toda la flota y mapa solo de las líneas piloto | Los patrones salen de todas; la RAM se mantiene baja (~60 MB) |
