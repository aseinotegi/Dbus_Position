# Diagnóstico de calidad del código (Q24, issue #93)

Revisor, 9/12/2026. Informe de solo lectura sobre **main en `36978cf`** (la rama `revisor/diagnostico-codigo` solo
añade cambios en `zonas.json` y en este informe; los números de línea valen para ese commit). No se ha cambiado
código ni ejecutado la batería contra ninguna base.

**Entorno de medida**: Raspberry, Python 3.11 del sistema (la referencia del proyecto es 3.12; ruff se ejecuta con
`--target-version py312`), herramientas en un venv temporal fuera del repositorio:

```sh
python3 -m venv /tmp/claude-1002/q24-venv
/tmp/claude-1002/q24-venv/bin/pip install ruff radon vulture   # ruff 0.17.6, radon 6.0.1, vulture 2.16
V=/tmp/claude-1002/q24-venv/bin
```

Todos los comandos se ejecutan desde la raíz del repositorio. Cada hallazgo de las secciones 3 a 6 se ha comprobado
leyendo el código; los avisos de herramienta que resultaron ser falsos positivos se dicen como tales y no pasan a la
lista de acciones.

## 1. Tamaño y complejidad

Ficheros más grandes fuera de `tests/` (`git ls-files '*.py' '*.js' | grep -v ^tests/ | xargs wc -l | sort -rn | head -16`;
funciones y complejidad ciclomática (CC) con `$V/python -m radon cc -s -j`):

| Fichero | Líneas | Funciones | CC máx. | Funciones con CC > 10 |
| --- | ---: | ---: | ---: | ---: |
| `operadores/dbus/frontend/app.js` | 2.369 | 130 | 38 (`pintar`, estimada) | — |
| `operadores/dbus/backend/mapa/servidor.py` | 1.565 | 123 | 46 | 21 |
| `operadores/dbus/backend/calidad_de_datos/analisis.py` | 679 | 8 | 283 | 3 |
| `operadores/dbus/backend/prediccion/evaluacion.py` | 468 | 29 | 24 | 3 |
| `plataforma/ingesta/recolector.py` | 417 | 24 | 19 | 8 |
| `plataforma/planificador/servicio.py` | 381 | 59 | 9 | 0 |
| `plataforma/planificador/api.py` | 354 | 26 | 16 | 3 |
| `plataforma/red_de_transporte/gtfs_estatico.py` | 342 | 33 | 50 | 6 |
| `plataforma/vigilancia/estado.py` | 340 | 17 | 30 | 4 |
| `plataforma/planificador/raptor.py` | 334 | 28 | 39 | 8 |

Funciones más complejas de Python (`$V/python -m radon cc -s -n D --order SCORE plataforma operadores`):

| # | Función | Fichero:línea | CC | Uso |
| ---: | --- | --- | ---: | --- |
| 1 | `analizar` (471 líneas) | `operadores/dbus/backend/calidad_de_datos/analisis.py:115` | 283 | informe fuera de línea |
| 2 | `main` | `operadores/dbus/backend/historico/informe.py:43` | 74 | informe del histórico SQLite |
| 3 | `veredicto` | `operadores/dbus/backend/calidad_de_datos/analisis.py:588` | 61 | informe fuera de línea |
| 4 | `validar` | `plataforma/tiempo_real/calidad_feed.py:55` | 52 | validación del feed publicado |
| 5 | `construir_resumen` | `plataforma/red_de_transporte/gtfs_estatico.py:74` | 50 | carga del GTFS del mapa |
| 6 | `Motor.detalle_parada` | `operadores/dbus/backend/mapa/servidor.py:1086` | 46 | tarjeta de parada (app) |
| 7 | `directos` | `plataforma/planificador/directos.py:99` | 42 | planificador |
| 8 | `leer` | `plataforma/red_multimodal/gtfs.py:84` | 42 | red multimodal |
| 9 | `Planificador._buscar` | `plataforma/planificador/raptor.py:118` | 39 | planificador (RAPTOR) |
| 10 | `main` | `operadores/dbus/backend/calidad_de_datos/inventario.py:138` | 39 | herramienta |
| 11 | `construir` | `plataforma/red_multimodal/callejero.py:106` | 37 | callejero |
| 12 | `_tramo` | `plataforma/planificador/tramos.py:124` | 33 | recorrido del bus en Cerca |
| 13 | `anotar` | `plataforma/red_multimodal/paradas.py:118` | 33 | paradas |
| 14 | `Motor.feed_previsiones` | `operadores/dbus/backend/mapa/servidor.py:357` | 30 | feed GTFS-RT |
| 15 | `resumen` | `plataforma/vigilancia/estado.py:299` | 30 | resumen diario |

Media de 649 bloques: CC 6,7 (`radon cc -s -a plataforma operadores | tail -1`); 100 funciones con CC > 10
(`radon cc -s -n C plataforma operadores | grep -cE '^\s+[FMC] '`). En `app.js` las funciones son cortas (la mayor,
`pintar`, 74 líneas, `app.js:1022`); su problema es el tamaño del fichero y el estado global (sección 6). La
complejidad alta se concentra en herramientas fuera de línea (1–3, 10); en lo que usa la app, `servidor.py` es el
punto que más pesa: 1.565 líneas, una clase `Motor` que mezcla lectura de datos, fusión, predicción, feed y caché, y
el enrutado HTTP en el mismo fichero.

## 2. Avisos de ruff

La CI ya ejecuta `ruff check plataforma operadores tests --select E9,F63,F7,F82` (`.github/workflows/calidad.yml:40`):
**pasa, 0 errores de sintaxis ni nombres sin definir** (comprobado también aquí).

`$V/ruff check --isolated --target-version py312 --select E,F,B,BLE,S --ignore E501 --statistics plataforma operadores`
(158 avisos; respeta los `noqa` existentes) y, aparte, `--select F ... plataforma operadores tests` (11):

| Regla | Avisos | Veredicto tras leer el código |
| --- | ---: | --- |
| F821/F811 nombre sin definir / redefinido | 0 | — |
| F401 import sin usar | 5 (+2 en tests) | limpieza: `captura.py:13`, `evaluacion.py:35`, `recolector.py:28`, `planificador/orden.py:19`, `callejero.py:17`. Ninguno esconde un fallo (`URLError` se captura como `OSError` en `recolector.py:137`) |
| F841 variable sin usar | 1 | `plataforma/planificador/api.py:127` `ids`: resto de código, sin efecto |
| F541 f-string sin variables | 2 (+1) | estilo |
| B023 variable de bucle en cierre | 3 | **falsos positivos**: `evaluacion.py:361` usa `m` dentro de la misma vuelta; `evaluacion_posicion.py:153-154` `tau` es el parámetro de la lambda |
| B007 variable de bucle sin usar | 10 | estilo (revisadas `analisis.py:353,363,386,533`, `paradas.py:141`, `raptor.py:187`, `viaje_anterior.py:120`, `informe.py:102`) |
| B905 `zip` sin `strict` | 23 | intencionados (pares consecutivos, filas CSV más cortas que la cabecera en `red_multimodal/gtfs.py:29`); ninguno trunca datos que deban tener igual longitud |
| B008 / B904 | 2 / 1 | idioma de FastAPI (`Query(...)`) y `HTTPException` 503 deliberado en `planificador/api.py:236` |
| BLE001, S110, S112 `except` amplio | 10 + 2 + 2 | ver sección 3 |
| S608 SQL por cadena | 12 | **falsos positivos**: solo se interpolan constantes de esquema (`ESQUEMA`, `pg.ESQUEMA`, tablas fijas); los valores van como parámetros y la API usa `sql.Identifier` |
| S310 / S314 | 14 / 3 | URLs fijas; XML externo con `ElementTree` sobre cuerpos limitados (1 MB en avisos, `max_bytes` en Moveuskadi) y expat 2.5 con protección contra expansión de entidades: riesgo bajo |
| S108, S104, S603, S606, S311 | 3, 1, 1, 1, 1 | ficheros de latido en `/tmp` del contenedor, `0.0.0.0` solo si se pide, `openssl` con lista de argumentos, `os.execvp` del entrypoint, azar para escalonar consultas: sin riesgo |
| E741 nombre `l` | 59 | estilo |

Con la configuración por defecto de ruff 0.17 (`ruff check --isolated --target-version py312 --statistics plataforma
operadores tests`: 255 avisos) dominan UP017 (71, `timezone.utc`), I001 (48, orden de imports) y RUF100 (19 `noqa`
que ya no hacen falta): todo estilo.

**Conclusión**: ruff no encuentra ningún fallo real. Los riesgos están en el manejo de errores, que la herramienta
solo señala de forma genérica.

## 3. `except` amplios o silenciosos

`git ls-files 'plataforma/*.py' 'operadores/*.py' | xargs grep -n "except Exception\|except:"`: 30 `except Exception`,
ningún `except:` desnudo. La mayoría registra el error y tiene un motivo escrito (`# noqa: BLE001 - …`). Los que
tienen riesgo:

| # | Fichero:línea | Qué pasa | Riesgo | Dueño | Esfuerzo |
| --- | --- | --- | --- | --- | --- |
| E1 | `operadores/dbus/backend/mapa/servidor.py:268-297` y `:912-926` | En producción (`--origen=postgres`) el hilo `bucle` solo protege la lectura de la base (`:271-280`). Una excepción en `_aplicar`, `fusion.olvidar` o `_evaluar_y_predecir` (`:285-297`) sale de `bucle`, que corre en un hilo *daemon* (`:1532`): el hilo muere y el servidor HTTP sigue sirviendo el último estado. `/salud` pasa a fallar a los 5 min (`:1424`), pero Compose no reinicia contenedores *unhealthy* y el vigilante no lee `/salud` del mapa; tampoco detecta el feed parado, porque `feed_timestamp` sale de `reloj_actual()` (`:943`), que sigue avanzando | **Persona usuaria**: buses congelados que envejecen y previsiones sin actualizar, sin el aviso «Sin datos nuevos» (que solo sale si las fuentes están en error, `app.js:1033`) hasta que alguien reinicie a mano | backend (servidor); operacion (alerta) | S + S |
| E2 | `operadores/dbus/backend/prediccion/analisis_diario.py:87-89` | Lee la última línea de `metricas_diarias.jsonl` con `json.loads` sin protegerla; el fichero se escribe con `open('a')` (`:107`), no de forma atómica. Si la última línea queda cortada (corte de luz, disco lleno), cada ejecución falla ahí; el bucle lo registra (`:165`) y sigue escribiendo el latido, así que el servicio parece sano | **Datos**: el panel `/analitica`, la serie diaria y el resumen del vigilante dejan de actualizarse sin alerta (`resumenes_operadores` omite el texto pasadas 30 h, `estado.py:285-296`). La calibración se guarda antes y sí se renueva. El servidor tolera líneas rotas en el mismo fichero (`servidor.py:541-545`); el análisis no | modelos-evaluador | S |
| E3 | `plataforma/planificador/avisos.py:218-223` | Cualquier fallo del RSS de Dbus se traga sin registro; pasadas 6 h devuelve `[]` | **Persona usuaria**: «sin avisos» y «no sabemos si hay avisos» se ven igual. Q19 ya lo deja pendiente («desaparecen sin alerta») | backend (registro y campo en la respuesta); frontend (mostrarlo); operacion (alerta) | S |
| E4 | `plataforma/vigilancia/vigilante.py:100-106` | Solo captura `psycopg.Error`. Cualquier otra excepción en `revisar` (fichero de copias ilegible, JSON inesperado) termina el proceso; Compose lo reinicia y vuelve a fallar | **Datos/operación**: sin vigilancia mientras dure; la única señal es el «vigilante en marcha» repetido en cada reinicio | operacion | S |
| E5 | `plataforma/planificador/bici.py:188` y `:118` | Si fallan todos los servidores de Overpass, o los tipos de vehículo de dBizi, se sigue sin registro | Bajo: se conserva la capa o los tipos anteriores. No queda rastro de por qué está vieja | backend | S |
| E6 | `plataforma/tiempo_real/previsto.py:24-26`, `operadores/dbus/backend/prediccion/evaluacion.py:49-51`, `plataforma/vigilancia/estado.py:42-44` | Si falta la base de zonas horarias, `LOCAL` pasa a UTC en silencio | **Persona usuaria/datos**: horas y días de servicio desplazados 1–2 h. Hoy la imagen trae tzdata (`Dockerfile:10`), así que es un riesgo latente: mejor fallar al arrancar que funcionar mal | backend, modelos-evaluador, operacion | S |

Revisados y **correctos** (no tocar): `recolector.py:194-203` (el fallo de persistencia no confirma la captura; el
`pass` solo cubre el registro del error, que queda en `estado.json`), `recolector.py:297, 311, 326, 358`,
`servidor.py:261, 274, 691, 732, 864, 901` (registran y reintentan), `planificador/servicio.py:179-275` (con
traza), `previsto.py:61` (registra, deshace la transacción y sigue con los otros operadores), `api/app.py:73-77`
(errores de base → 503 definido).

## 4. Código muerto y duplicación

`$V/vulture --min-confidence 80 plataforma operadores .claude/equipo` da un solo resultado; con confianza 60 se han
comprobado a mano con `grep -rn` los que no son rutas de FastAPI ni métodos sobrescritos:

| Fichero:línea | Qué | Dueño | Esfuerzo |
| --- | --- | --- | --- |
| `operadores/dbus/backend/mapa/servidor.py:811` | parámetro `info_viaje` de `salida_programada` sin usar (los dos llamantes lo pasan) | backend | S |
| `plataforma/comun/informes.py:84` | `fila_resumen` sin uso: solo se importa con `noqa: F401` en `calidad_de_datos/analisis.py:24` | backend | S |
| `plataforma/red_de_transporte/gtfs_estatico.py:278` | método `tiene_horario` sin llamantes | backend | S |
| `plataforma/planificador/api.py:127` | variable `ids` sin usar | backend | S |
| 5 imports sin usar (sección 2) | — | backend, modelos-evaluador | S |

Camino heredado, no muerto: el histórico SQLite (`operadores/dbus/backend/historico/almacen.py`, 154 líneas;
`servidor.py:_paso_vivo/_registrar`, `:650-733`; `historico/informe.py`, 228) solo se usa con `--origen moveuskadi`.
Producción usa `--origen=postgres` y anula `--historico` (`servidor.py:1514-1515`, `operadores/dbus/despliegue/compose.yml:53`).
Allí un fallo al guardar se registra y se pierde la ronda (`servidor.py:691`), sin buzón como el del recolector. Si
ese modo ya no se usa, conviene decidir retirarlo; si se mantiene, documentarlo como «solo local».

**Duplicación**: baja. Ventanas de 8 líneas normalizadas repetidas entre ficheros (script ad hoc con hash de
ventanas, `W=8` y `W=4`): solo `red_multimodal/callejero.py:149` ≈ `paradas.py:170` (búsqueda por texto),
`planificador/bici.py:135` ≈ `vias.py:35` (capa de Overpass) y `prediccion/cabeceras.py:150` ≈ `margen.py:123`
(carga JSON). `operadores/renfe/backend/tiempo_real.py` y `euskotren/backend/tiempo_real.py` comparten estructura,
pero no código literal. Repetido como patrón: el bloque `try: ZoneInfo(...) except: UTC` en tres módulos (E6) y
`datetime.fromisoformat(x.replace('Z', '+00:00'))` en 11 sitios (ruff FURB162; innecesario desde Python 3.11).
Nada de esto justifica una refactorización propia.

## 5. Módulos sin prueba directa

Un módulo cuenta como probado si algún fichero de `tests/` lo importa (`import`/`from`, AST) o lo nombra como
`-m módulo` o ruta. Script reproducible: recorre `git ls-files '*.py'`, extrae los imports de `tests/` con `ast` y los
cruza con los módulos de `plataforma/` y `operadores/` sin `__init__`. **29 de 88 módulos (1.345 líneas) sin prueba
directa**. Los que importan:

| Módulo | Líneas | Por qué importa | Dueño | Esfuerzo |
| --- | ---: | --- | --- | --- |
| `operadores/dbus/backend/prediccion/analisis_diario.py` | 172 | servicio diario de producción: panel, serie, resumen y limpieza de informes; incluye E2 | modelos-evaluador | M |
| `operadores/renfe/backend/tiempo_real.py`, `operadores/euskotren/backend/tiempo_real.py` | 47 + 47 | SQL directo sobre `renfe.previsiones` y `euskotren.previsiones` que alimenta las horas previstas del planificador; un cambio de esquema hace volver al horario solo con una línea en el registro (`previsto.py:61`) | backend | M |
| `plataforma/despliegue/docker/salud*.py`, `entrypoint.py` | 97 | healthchecks y arranque de los contenedores | operacion | S |
| `operadores/dbus/backend/historico/informe.py`, `calidad_de_datos/inventario.py`, `planificador/orden.py`, `red_multimodal/orden.py` | 676 | herramientas manuales | — | no prioritario |
| `operadores/*/backend/fuentes.py` (12 de 6 líneas) | 72 | declaraciones; el catálogo se prueba en `test_recopilacion.py` | — | no hace falta |

El frontend no tiene pruebas ejecutables: `tests/operadores/dbus/test_frontal.py` (403 líneas, 32 pruebas) comprueba
el código con expresiones regulares (llaves equilibradas, textos, presencia de funciones). Sirve contra regresiones
de texto; no detecta un error de ejecución ni de lógica.

## 6. Frontend

| Aspecto | Medida | Estado |
| --- | --- | --- |
| Tamaño | `app.js` 2.369 líneas (145 KB sin minificar), `planifica.js` 183, `i18n.js` 259, `estilo.css` 1.097 | un solo fichero para mapa, Cerca, favoritas, líneas, horarios, avisos y marcador |
| Globales | `grep -oE '^(async )?(function|const|let|var|class) \w+' app.js`: 245 nombres de nivel superior en el ámbito global compartido (scripts clásicos, `'use strict'`); sin choques con `i18n.js` ni `planifica.js` (que va en una IIFE) | funciona, pero cualquier nombre nuevo puede chocar y todo depende del orden de los `<script>` |
| Bibliotecas externas | 5 scripts de unpkg con `integrity` SRI (`index.html:233-242`) | bien |
| Escapado | `esc()` (`app.js:19`) en 76 sitios; textos externos en `innerHTML` siempre escapados en `app.js` y `analitica.html`; los `title` de marcadores van como atributo, no como HTML | **S08 sigue abierto**: `planifica.js:144` y `:146` pasan `t.linea` y `t.desde.nombre` (del GTFS) sin escapar a `bindTooltip` |
| Errores de `fetch` | 25 llamadas en `app.js`, todas dentro de `try/catch` o `.catch`; ninguna con tiempo máximo (`AbortController`: 0) | **F1** (abajo); además, `app.js:270, 416, 418, 660, 863` hacen `(await fetch(x)).json()` sin mirar `r.ok`: un 429 o 503 del límite del servidor (`servidor.py:1341-1352`) se lee como datos y falla después |

**F1** `operadores/dbus/frontend/app.js:268-293` y `:658-670`. `cargarTrazados` encadena dentro del mismo `try`
`await cargarTodasLasParadas()`, que es la única que arranca `cargarTrenes` y su `setInterval`, `abrirParadaDelEnlace` y
`abrirBienvenida`. Si `/api/lineas` falla al abrir la app (red móvil, 429 o 503), la persona se queda hasta recargar
**sin paradas de los demás operadores, sin trenes, sin abrir el enlace `?parada=` y sin bienvenida**, y no ve
ningún mensaje (solo `console.warn`). Dueño: frontend. Esfuerzo: S.

## 7. Lo que funciona bien (no tocar)

- **Ingesta**: cabeceras HTTP confirmadas solo después de persistir (`recolector.py:191-192`), buzón FIFO con
  cuarentena sin borrar (`recolector.py:216-240`, `buzon.py:120-127`), descargas con tamaño máximo y tiempo de espera,
  reintentos espaciados (`recolector.py:336-339`).
- **API pública**: solo lectura, SQL con `sql.Identifier` y parámetros, `limite ≤ 1000` y `offset ≤ 100000`, fechas
  con zona (`AwareDatetime`), errores de base → 503 sin detalles (`plataforma/api/app.py:73-77`).
- **Servidor del mapa**: límites por cliente (429) y globales (503) (`servidor.py:1341-1352`).
- **Errores amplios documentados**: 19 `noqa: BLE001` con su motivo, registro con tipo y mensaje, sin `except:` desnudo.
- **Servicios nocturnos**: la red del día incluye los viajes de la víspera que pasan de las 24:00
  (`red_multimodal/gtfs.py:110-114`).
- **Planificador**: el refresco de fondo registra con traza y conserva lo último bueno (`servicio.py:179-275`).
- **Duplicación baja** y **0 nombres sin definir**; la CI ya lo vigila.
- **Frontend**: SRI en todas las bibliotecas externas, `esc()` aplicado con disciplina, `try/catch` en cada `fetch`.

## Acciones priorizadas

| # | Acción | Fichero:línea | Riesgo que quita | Dueño | Esfuerzo |
| ---: | --- | --- | --- | --- | --- |
| 1 | Que una excepción en un paso del mapa se registre y no mate el hilo `bucle` (con prueba que inyecte un fallo en `_evaluar_y_predecir` y compruebe que el siguiente paso corre); y alerta del vigilante si `/salud` del mapa falla o `gps_mas_reciente_s` del feed supera un umbral con buses en servicio | `servidor.py:268-297, 912-926`; `vigilancia/estado.py:164-188` | mapa congelado sin aviso (E1) | backend; operacion | S + S |
| 2 | `cargarTrazados` no debe cortar la carga de paradas, trenes, enlace y bienvenida; mirar `r.ok` en los 5 `fetch` sin comprobar y avisar en pantalla si faltan recorridos | `app.js:268-293, 416-418, 660, 863` | app medio vacía tras un fallo puntual al abrir (F1) | frontend | S |
| 3 | Leer `metricas_diarias.jsonl` tolerando una última línea rota (como hace el servidor) y prueba directa de `analisis_diario.ejecutar` con ficheros en directorio temporal | `analisis_diario.py:87-89` | panel y resumen parados sin alerta (E2) | modelos-evaluador | S |
| 4 | Registrar el fallo del RSS de Dbus y devolver en `/api/v1/avisos` qué fuentes no responden; mostrar «avisos no disponibles» en la app; alerta en el vigilante | `avisos.py:218-223`; `app.js:1555-1560` | «sin avisos» falso (E3, Q19) | backend → frontend → operacion | S + S + S |
| 5 | Vigilante: capturar cualquier excepción de `revisar` como alerta crítica «vigilancia con error» y seguir | `vigilante.py:100-106` | vigilancia apagada en bucle (E4) | operacion | S |
| 6 | Pruebas de `previsiones()` de Renfe y Euskotren contra la base `test_*` (como `test_postgres.py`) | `operadores/renfe/backend/tiempo_real.py:23`, `operadores/euskotren/backend/tiempo_real.py` | horas previstas de tren perdidas sin aviso tras un cambio de esquema | backend | M |
| 7 | Cerrar S08: escapar `t.linea` y `t.desde.nombre` | `planifica.js:144, 146` | HTML inyectado desde un GTFS | frontend | S |
| 8 | Quitar el paso silencioso a UTC: fallar al arrancar si falta `Europe/Madrid` (o añadir `tzdata` a `requirements.txt`) | `previsto.py:24-26`, `evaluacion.py:49-51`, `estado.py:42-44` | horas desplazadas 1–2 h (E6) | backend, modelos-evaluador, operacion | S |
| 9 | Ampliar ruff en la CI a `--select E9,F` (imports y variables sin usar) tras limpiar los 11 avisos F; registrar el fallo de Overpass y dBizi | `.github/workflows/calidad.yml:40`; sección 4; `bici.py:118, 188` | código muerto que crece; capas viejas sin rastro (E5) | operacion; backend, modelos-evaluador | S |
| 10 | Al tocarlos por otro motivo, sacar de `servidor.py` el manejador HTTP y el feed GTFS-RT, y partir `app.js` por pestañas con una comprobación ejecutable en CI (`node --check` y una prueba de humo con Playwright) | `servidor.py` (1.565 líneas, 21 funciones con CC > 10); `app.js` (2.369) | cambios caros y regresiones que `test_frontal.py` no ve | backend; frontend; operacion (CI) | L |

No se proponen refactorizaciones de las herramientas fuera de línea (`analisis.py`, `informe.py`, `inventario.py`) pese a
su complejidad: no afectan a la app ni a los datos.

## Anexo: scripts de las medidas 4 y 5

Cobertura directa (sección 5), con `python3` desde la raíz:

```python
import ast, re, subprocess
fs = subprocess.check_output(['git', 'ls-files', '*.py']).decode().split()
mods = {f[:-3].replace('/', '.'): f for f in fs
        if f.startswith(('plataforma/', 'operadores/')) and not f.endswith('__init__.py')}
usados = set()
for f in (f for f in fs if f.startswith('tests/')):
    src = open(f, encoding='utf-8').read()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            usados |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            usados |= {n.module} | {f'{n.module}.{a.name}' for a in n.names}
    usados |= set(re.findall(r"['\"]((?:plataforma|operadores)\.[\w.]+)['\"]", src))
    usados |= {m.replace('/', '.') for m in re.findall(r"['\"]((?:plataforma|operadores)/[\w/]+)\.py", src)}
sin = sorted((sum(1 for _ in open(f, encoding='utf-8')), f) for m, f in mods.items() if m not in usados)
print(len(mods), len(sin), sum(n for n, _ in sin)); print(*sin[::-1], sep='\n')
```

Duplicación (sección 4): para cada fichero `.py`/`.js` fuera de `tests/`, se quitan líneas vacías, comentarios e
imports, se recortan los espacios y se calcula el MD5 de cada ventana de `W` líneas seguidas; se listan las ventanas
que aparecen en más de un sitio, agrupadas por pareja de ficheros (`W=8` y `W=4`).
