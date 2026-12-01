# Glosario

| Término | Significado |
| --- | --- |
| **GTFS** | Formato estándar de horarios de transporte público: paradas, líneas, viajes, horarios, calendario, trazados |
| **GTFS-RT** | Tiempo real de GTFS: posiciones de vehículos (VehiclePositions), retrasos (TripUpdates) y alertas |
| **SIRI** | Estándar europeo equivalente para tiempo real; Dbus lo publica pero sin información adicional útil |
| **trip_id** | Identificador de un viaje en el GTFS. En Dbus se repite cada día del mismo tipo |
| **Viaje** | (trip_id, fecha de servicio): un recorrido concreto de un bus un día concreto |
| **Trazado** (shape) | La línea por las calles que sigue una variante de una línea |
| **Recorrido en metros** | Posición a lo largo del trazado medida desde su inicio |
| **Situar un GPS** | Proyectarlo sobre el trazado para obtener sus metros |
| **Paso por parada** | Hora a la que el bus pasó por una parada, interpolada entre dos GPS: la «verdad» |
| **Tramo** | Trayecto entre dos paradas consecutivas de un trazado |
| **Franja** | Tipo de día (L, S, D) + hora local, p. ej. `L|08` |
| **Retraso por GPS** | Hora del GPS − hora programada en ese punto del recorrido |
| **Regla de cabecera** | En la primera parada el bus no sale antes de su hora: el retraso no se toma negativo |
| **Retraso de publicación** | Tiempo entre que se toma un GPS y llega a nosotros (~1:46 en Dbus) |
| **Antelación** | Cuánto falta para la llegada cuando se hace la previsión |
| **Error** | Hora prevista − hora real. Positivo: llegó antes; negativo: llegó más tarde |
| **MAE** | Error medio absoluto |
| **Percentil (p10, p90)** | Valor que deja por debajo el 10 % / 90 % de los casos |
| **Margen de confianza** | Intervalo entre p10 y p90 del error: la llegada real cae dentro el 80 % de las veces |
| **Cobertura** | % real de llegadas dentro del margen, medido en un día no usado para calibrar |
| **Backtesting** | Reproducir el pasado haciendo previsiones como si fuera en directo |
| **Validación cruzada por día** | Evaluar cada día con un modelo entrenado con los demás días |
| **Ritmo del bus** | Tiempo real entre dos GPS ÷ tiempo esperado por el modelo (tráfico de hoy) |
| **Persecución** | Cómo el navegador acerca el bus a su posición objetivo sin saltar |
| **RAPTOR** | Algoritmo de planificación de viajes en transporte público con transbordos |
