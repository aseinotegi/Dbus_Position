# Cuaderno de modelos-evaluador

Medición, registro de experimentos, días reservados y vigilancia diaria. Máximo 80 líneas; lo viejo se borra. Cada
línea con su PR o issue.

## Qué cambió y por qué
- **Parado en el mapa por causa (#106, PR #261)**: cada paso de 10 s en que el bus real avanza > 30 m y el dibujado
  < 5 m se atribuye a una sola causa, la primera que se cumple. Contadores de tamaño fijo: no suben la memoria del
  análisis, que el OOM mató el 9 y el 10/12.
- **Medida principal desde #264**: llegar antes de lo dicho (> ~60 s con 2–10 min de antelación) y dibujar por detrás
  (> ~150 m). Ninguna mejora se aprueba si las empeora.

- **Realismo del dibujo (#326, PR #328)**: PARADO-FUERA, quieto a > 30 m de parada o semáforo, sobre todo el
  tiempo (el «real» interpolado no sabe dónde para el bus), con guarda LENTO-FUERA contra el arrastre. Medida en
  `evaluar-posicion --pausas semaforos.json [--candidato c.py:fabrica]`; sin candidato reproduce la referencia
  del registro, y la prueba compara con `evaluar_viaje` (los dos bucles deben seguir iguales).

- **Lo que se ve (#334, ficha P2)**: umbrales absolutos (PARADO-FUERA ≤ 0,5 %, navegador quieto fuera ≤ 1 %,
  30–50 km/h ≥ 80 % en tramos ≤ 800 m). La medida del navegador simula `movimiento.js` o el plan; si frontend
  implementa otra regla, ajustar la simulación a su commit antes del veredicto.
- **Navegador (#334, PR de `evaluacion_navegador.py`)**: `--navegador actual|plan`; la prueba lee las constantes de
  `movimiento.js` y `estado.js`: si frontend las cambia, falla y hay que alinear la simulación antes del veredicto.
- **Cifra pública (#316)**: `precision-publica.json` sale de `evaluacion_precision.py` sobre la exportación de C
  con las posiciones de producción, en `exp_investigacion`. Sin fechas de días y con los recuentos a una cifra
  significativa. Al cambiar la llegada en producción, volver a medir y cambiar a la vez el JSON, la tabla y la fecha.

## Errores que no se repiten
- El «74 s» del panel es el método D (respaldo); lo que ve el usuario es C. Presentarlo siempre así (#260).
- **Nunca ocultar ni filtrar en público justo los días de una lista reservada**: la diferencia con lo visible la
  revela. Ocultar solo por una regla que dependa de la fecha de la pasada (PR #269, revisor).
- **Las fechas reservadas no se escriben en el repositorio, el PR, los commits ni los mensajes**: solo en la base
  (`reservar`) y en `~/.local/state/gipuzkoa-equipo/evaluador/`. Las de la 1.ª vuelta de #262 quedaron quemadas.
- **Las fichas del investigador se copian literalmente**, en un bloque citado, y las condiciones propias van aparte
  (#262, revisor).
- **No publicar número de viajes ni de días medidos en `exp_investigacion`**: con la regla de la reserva dejan
  deducir si un día reservado cae en la ventana (#326). Tampoco dar `por_dia` al investigador.
- Al investigador, un `ctx` sin nada del futuro (el GPS siguiente fuera), no una advertencia de no usarlo (#326).
- **La ficha va antes que la primera línea del candidato** (PR #328, BLOQUEADO): mirar el reflog y los commits de la
  rama del investigador antes de escribir «antes de que exista»; si ya hay código, contarlo con horas.
- **Una métrica tiene que ser difícil de ganar sin el comportamiento buscado** (PR #328): «quieto fuera» se ganaba
  avanzando despacio. Por cada métrica, preguntar qué dibujo absurdo la baja y poner una guarda con umbral.
- El sha256 publicado es el del guion que midió las cifras: tras cambiar el guion, volver a medir (PR #328).
- No subir nada a una rama ya APROBADA (PR #332, `85a9ff4`): lo nuevo, en otra rama y avisando (el force push está
  vetado).
- Un cambio de método que afecta a dos medidas se aplica en un solo sitio (el retraso de consulta, en los intervalos
  del servidor; el navegador lo hereda) y con un valor que reproduce las cifras de antes (`--retraso-consulta 0`).
- Antes de medir, comparar en número y huella las listas que usan medida y candidato (semáforos: 840 en la medida,
  653 en #337); la posición «real» sale de `situar`, con la pista de la parada de Dbus (#344).
- **Una frontera de umbral no se compara con `>` sobre una resta de coma flotante** (PR #348): a 50 km/h justos,
  `m1 − m0` con metros de miles daba 50,00000000x y lo contaba como alto. Redondear antes de clasificar y probar el
  valor exacto del tope, lejos del origen.

- **Sin `semaforos.json` en `DBUS_DATOS`, M (`dibujo_plan`) solo para en paradas y la medida sale «buena»** (P3,
  primera tanda tirada). La medida ya falla si un candidato con plan no tiene semáforos; aun así, mirar la huella del
  fichero antes de cada tanda, también la del veredicto de P2.
- **«Falla antes»: un `AttributeError` sobre una instancia no cuenta** (solo módulo o clase). En la prueba, llamar
  primero a la función nueva del módulo y después al método.
- En una adenda escrita después de ver cifras, nada se deja para decidir después: la regla por defecto mientras no
  conteste el director, reglas que se programen sin interpretar y la ventana nombrada (PR #367, revisor).
- **La clave de la base, nunca en la línea de órdenes** (`--dsn` sale en `/proc/<pid>/cmdline`): `DATABASE_URL` leída
  del `.url` del guion. Lo que lleva claves y fechas (`--cambios`), al estado privado, no al scratchpad (PR #369).
- Una condición «ninguna» sin nada medido es desconocida (`None`), no cumplida (PR #369, revisor).
