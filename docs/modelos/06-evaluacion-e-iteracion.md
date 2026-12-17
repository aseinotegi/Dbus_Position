# 6. Evaluación e iteración: cómo sabemos que es mejor

Un modelo predictivo vale lo que vale su evaluación. Esta es la parte que más credibilidad da frente a Dbus: no
decimos que somos mejores, **lo medimos con sus propios datos y contra lo que pasó**.

## Backtesting: reproducir el pasado

Se recorre el histórico como si estuviéramos en directo (`python -m operadores.dbus evaluar`):

1. En cada posición GPS recibida, se prevé la llegada a todas las paradas por delante (hasta 60 min) con cada
   método, **usando solo lo que se sabía en ese momento**.
2. La previsión se fecha cuando **llegó** el dato (no cuando se tomó el GPS): es lo que vería un usuario.
3. Se compara con la hora real de paso.
4. Solo se comparan los casos en que Dbus tenía un retraso publicado vigente: **comparación en igualdad**.

## Las métricas

| Métrica | Qué significa | Por qué importa |
| --- | --- | --- |
| **Error medio** (MAE) | Media del error absoluto | La cifra principal; penaliza los fallos grandes |
| **Mediana** | La mitad de las previsiones fallan menos que esto | Lo que vive el usuario típico |
| **p90** | El 10 % peor falla más que esto | Los casos que generan desconfianza |
| **≤ 1 min / ≤ 2 min** | % de previsiones con error pequeño | Fácil de comunicar |
| **Sesgo** | Mediana del error con signo | Negativo: el bus llega más tarde de lo previsto (sistemáticamente) |
| **Cobertura del margen** | % de llegadas dentro de «4–7 min» | Debe rondar el 80 % |
| **Error de posición** | Metros entre bus dibujado y real | Calidad del mapa |
| **Retrocesos** | % de veces que el bus vuelve atrás | Calidad percibida del mapa |
| **LL-ANTES** | Con 2–10 min restantes según la previsión de producción (C), % de veces que el bus pasa más de 60 s antes de lo previsto | El fallo que más duele: el bus se va antes de lo dicho (orden #264) |
| **MAPA-DETRÁS** | % de instantes con el bus dibujado más de 150 m por detrás de donde está | El usuario cree que tiene más margen del que tiene (orden #264) |
| **Parado en el mapa** | % de pasos de 10 s con el bus real avanzando > 30 m en que el dibujado se mueve < 5 m, por causa (cabecera, sin GPS nuevo en 4 min, no retroceder, tope de paradas, final del recorrido, tiempos de tramo casi quietos), línea y hora | Lo que el usuario ve como «el bus se ha quedado clavado» |

Todo se desglosa por **antelación**, **cabecera / en ruta**, **franja horaria**, **tipo de día**, **fecha** y
**línea**: una media global esconde dónde falla el modelo.

## Trampas que evitamos

| Trampa | Cómo se evita |
| --- | --- |
| Entrenar y evaluar con los mismos datos | **Validación cruzada por día**: el modelo de cada día se entrena con los demás |
| Usar información del futuro | Cada previsión solo usa datos recibidos antes de su hora de emisión |
| Margen que «acierta» porque se calibró con lo mismo | Se calibra sin el día de prueba y se comprueba en él |
| Comparar con ventaja | Solo se comparan llegadas en las que todos los métodos tenían dato |
| Confundir trip_id de días distintos | Viaje = (trip_id, fecha) |
| Creerse precisiones de segundos | La verdad interpolada tiene decenas de segundos de error |
| Días atípicos | Festivos y Navidad deben marcarse y separarse (pendiente) |

## Tres formas de verlo

1. **Informe** (`evaluar`, `evaluar-posicion`): tablas completas en markdown y CSV.
2. **Simulación** (http://…:8003): reproduce una mañana real a ×10 y **puntúa en directo** nuestra previsión frente
   a la de Dbus y el horario, llegada a llegada. Es la mejor herramienta para enseñar y para detectar casos raros.
3. **Análisis diario** (04:30): evaluaciones con los últimos 14 días, nueva calibración del margen y una línea en
   `metricas_diarias.jsonl`. El resumen llega al móvil a las 09:00.

## La tabla diaria (`metricas_diarias.jsonl`)

Una línea por día con: error medio y % a ≤ 2 min de nuestra previsión, el de los tramos, el de Dbus y el del
horario; cobertura y anchura del margen; error, retrocesos y parado en el mapa de cada estrategia de posición, y el
desglose del parado por causa (`parado_mapa`; por línea y hora, en el panel); y las carpetas de los informes.
LL-ANTES (`ll_antes`, por método) y MAPA-DETRÁS (`mapa_detras`, por estrategia) van también en la fila; su desglose por línea, franja y parada, en el panel, que además dice cuál es el método de producción (`metodo_produccion`: C; D es el respaldo) y no da el desglose por fecha de los días reservados. Definiciones exactas en [el registro de experimentos](experimentos/README.md).
`fecha` es el día local de la pasada y `generado_utc` su inicio (03:30:00 UTC exactas en invierno, porque el bucle
arranca a las 04:30 en punto); `terminado_utc` y `duracion_s` dicen cuándo acabó. Es la serie que demostrará la evolución del modelo y la que irá en el informe a Dbus.

## Protocolo para mejorar un modelo

1. **Hipótesis** concreta y medible. Ejemplo: «usar lo que tardó el bus de delante mejora la llegada a 10–20 min».
2. **Implementarla como un método nuevo** en la evaluación, sin tocar el que está en producción.
3. **Evaluar** con validación cruzada por día: debe mejorar el error medio en el tramo que pretende **sin empeorar
   los demás** (mirar antelación, línea y franja).
4. **Verlo en la simulación**: los números pueden esconder comportamientos raros.
5. **Pasarlo a producción** (mapa) y seguirlo varios días en `metricas_diarias.jsonl`.
6. **Documentarlo** aquí: qué se cambió, por qué y cuánto mejoró.

Criterio de aceptación orientativo: mejora del error medio ≥ 5 s en el tramo objetivo, sin empeorar más de 2 s
ningún otro tramo, y estable en al menos 3 días distintos.

## Comandos

```bash
docker compose run --rm --no-deps dbus python -m operadores.dbus evaluar --dias 14
docker compose run --rm --no-deps dbus python -m operadores.dbus evaluar-posicion --dias 14
docker compose exec dbus-analisis python -m operadores.dbus analisis-diario --ahora
tail -n 5 datos/operadores/dbus-analisis/metricas_diarias.jsonl
```

### En la base de experimentos (Raspberry, usuario `equipo`)

- **La cadena de conexión no va nunca en la línea de órdenes.** Con `--dsn`, la clave se ve en `/proc/<pid>/cmdline`,
  y desde #364 `conexion-*` ya no la muestra. Se lee del fichero que deja el guion,
  `/var/lib/mugituz-experimentos-conexion/<rol>.url` (`lector_investigacion` o `lector_evaluacion`; 0640, grupo
  `equipo`). Se pasa en `DATABASE_URL`, que la medida usa cuando no hay `--dsn`:

  ```bash
  DATABASE_URL="$(cat /var/lib/mugituz-experimentos-conexion/lector_investigacion.url)" DBUS_DATOS=<datos> \
    nice -n 15 python -m operadores.dbus evaluar-posicion --pausas <semáforos de P1> --candidato plan \
    --navegador plan --cambios ~/.local/state/gipuzkoa-equipo/evaluador/<tarea>/cambios.jsonl
  ```

  Mientras ese fichero no esté instalado, no se lanza nada que lleve la clave en la línea de órdenes.
- **`--cambios` va al estado privado del evaluador** (`~/.local/state/gipuzkoa-equipo/evaluador/`), nunca al
  scratchpad compartido: lleva claves de viaje y fechas. El fichero se escribe con permisos 0600.
- `nice`, una medida cada vez y esperando a que la carga baje de 4.
