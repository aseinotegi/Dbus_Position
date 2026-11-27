# Arquitectura

El código sigue una **screaming architecture**: las carpetas dicen *qué hace* el sistema (seguir la flota,
predecir, guardar el histórico…), no *con qué* está hecho. Cada funcionalidad es un subpaquete de
`localizacion_buses/` con sus propios módulos. Solo se usa la biblioteca estándar de Python (3.8+).

```
localizacion_buses/
├── __main__.py               python -m localizacion_buses <mapa|capturar|analizar|inventario|historico>
├── fuentes_abiertas/
│   └── moveuskadi.py         descarga, lector protobuf mínimo, GTFS-RT VehiclePositions, SIRI VM, TripUpdates
├── red_de_transporte/
│   ├── gtfs_estatico.py      caché del GTFS, viajes, horarios, calendario de servicio, trazados por sentido
│   └── recorrido.py          un trazado en metros: situar un GPS, rumbo, paradas a lo largo, punto en metros
├── seguimiento_flota/
│   └── fusion.py             un marcador por bus; solo avanza con una hora GPS más reciente; registra discrepancias
├── historico/
│   ├── almacen.py            SQLite (WAL): posiciones sin duplicados, retrasos, consultas, predicciones, evaluaciones
│   ├── pasos_por_parada.py   viaje → pasos por parada interpolados → modelo de tiempos por tramo
│   └── informe.py            orden «historico»: tramos lentos/variables, puntualidad, acierto de previsiones
├── prediccion/
│   └── tiempos_de_tramo.py   histórico → horario → velocidad media; avanzar() y eta() sobre el recorrido
├── calidad_de_datos/
│   ├── captura.py            orden «capturar»: sesión CSV (posiciones.csv, consultas.csv, brutos/)
│   ├── analisis.py           orden «analizar»: cobertura, frescura, concordancia, veredicto
│   └── inventario.py         orden «inventario»: campos presentes y ausentes en cada formato
├── mapa_web/
│   ├── servidor.py           orden «mapa»: bucle de consulta, registro, predicción y API HTTP
│   └── estaticos/            index.html, app.js, estilo.css, movil.html (Leaflet + OpenStreetMap)
└── comun/
    ├── config.py             rutas (DBUS_DATOS cambia dónde se guardan los datos)
    ├── geo.py                distancias, proyección local
    └── informes.py           tablas Markdown, percentiles, formato de duraciones
```

## Flujo de datos

```
Moveuskadi ──► fuentes_abiertas ──► seguimiento_flota ──► mapa_web (/api/datos) ──► navegador
 (cada 20 s)        │                      │
                    │                      └─► prediccion (posición estimada, llegada) ◄── modelo_tramos.json
                    ▼                                                                        ▲
             historico/almacen (SQLite) ──► historico/pasos_por_parada (cada 1–6 h) ─────────┘
                    │
                    └─► historico/informe (orden «historico»): patrones y evaluación
red_de_transporte (GTFS estático, caché diaria): destino, sentido, recorrido, paradas y horarios
```

## Dependencias entre funcionalidades

- `comun` no depende de nada.
- `fuentes_abiertas` y `red_de_transporte` solo dependen de `comun`.
- `seguimiento_flota`, `prediccion` e `historico` dependen de las anteriores, nunca de `mapa_web`.
- `mapa_web` orquesta: es el único que conoce a todos.
- `calidad_de_datos` es independiente del mapa: sirve para auditar las fuentes por separado.

## Datos de ejecución (`datos/`, fuera de git)

| Ruta | Contenido |
| --- | --- |
| `historico.sqlite` | Histórico de toda la flota (con `-wal` y `-shm`) |
| `modelo_tramos.json` | Tiempos por tramo, tipo de día y hora; se regenera solo |
| `gtfs_dbus.zip`, `gtfs_resumen-*.json` | GTFS estático y su resumen en caché |
| `capturas/DBus-*/` | Sesiones de `capturar` |
| `informes/*/` | Salidas de `historico` |
| `cert-local.pem`, `clave-local.pem` | Certificado autofirmado de `--https` (**privado**) |
