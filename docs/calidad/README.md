# Calidad, continuidad e industrialización

La captura y conservación del histórico son la función principal del sistema. El criterio de entrega
incluye datos recuperables, permisos limitados, pruebas automáticas y evidencias de operación. Un
contenedor «healthy» o una demostración que funciona no son suficientes.

## Revisión inicial: 1 de diciembre de 2026

Revisión de `93d0bfeebc292952e8de32210f4da4df3016fe19` (v0.13.0), antes de las correcciones de esta rama.
Las cifras siguientes son la línea de partida, no el resultado de versiones posteriores.
El [resultado estructurado original](auditoria-inicial.json) conserva las comprobaciones y sus límites.

| Comprobación | Evidencia inicial |
| --- | --- |
| Suite Linux amd64, Python 3.12.16 y PostgreSQL 17 desechable | 99 pruebas correctas, ninguna omitida |
| Suite Windows sin base configurada | 94 correctas, 5 omitidas; resultado global correcto |
| Cobertura de plataforma/ y operadores/ | 50,24 % de líneas; 45,53 % de ramas |
| Docker y Compose | Construcción amd64 y validación correctas; ARM64 no reconstruida en esa revisión |
| PostgreSQL | Se probó copia/restauración local; había transacciones, deduplicación y bloqueo por recolector |
| GitHub | Sin workflows, `main` sin protección, sin checks obligatorios ni rulesets |
| Dependencias Python | pip-audit: 22 dependencias resueltas, sin vulnerabilidades conocidas detectadas |
| Análisis estático | Ruff E9/F63/F7/F82: sin hallazgos; Bandit: 24 avisos medios y 8 bajos, no vulnerabilidades confirmadas |
| Raspberry | 21 contenedores del proyecto saludables; posiciones/previsiones recientes |
| Copia del 01/12, 03:30 Madrid | Restauración declarada correcta, 754.927 filas contadas en tablas seleccionadas |
| Host | `MemoryLimit=false`: los límites de memoria del Compose no se aplicaban |
| Permisos | El usuario `transporte`, compartido por los servicios, era superusuario |

No se ejecutaron pentest, carga sostenida, escaneo completo del historial de secretos, análisis de CVE de
la imagen base ni recuperación de la Raspberry en otro equipo. La revisión no constituye certificación.

### Fallos reproducidos

- La API del planificador respondía 500 a `fecha=2026-02-31` y a coordenadas `nan,0`.
- Aceptaba `hora=99:99`, coordenadas `1000,1000` y fechas sin horizonte máximo.
- El lector genérico aceptaba bytes vacíos o cabecera vacía como un feed sin entidades; el esquema
  oficial los considera mensajes sin los campos obligatorios.
- Las pruebas de análisis escribían las muestras versionadas y podían usar GTFS del caché local.
- No había reprocesamiento automático de capturas archivadas cuyo guardado en PostgreSQL fallara.

Las pruebas HTTP de límites se hicieron con TestClient y un servicio sustituido, nunca enviando datos
malformados a producción. El chequeo del protocolo usó el lector real y los bindings oficiales.

## Registro de requisitos y pendientes

«Implementado» describe código; «verificado en producción» requiere evidencia adicional de despliegue.

| ID | Requisito | Estado / criterio de cierre |
| --- | --- | --- |
| Q01 | CI en push/PR, integración obligatoria y main protegida | Verificado el 01/12/2026: checks correctos y protección activa, también para administradores |
| Q02 | Límites HTTP y validación GTFS-RT | Corregido, probado en CI y desplegado el 01/12/2026; muestras recientes de 25 feeds RT compatibles. Feed **publicado**: validación continua de sus bytes y vigilancia (v0.15.0); el 01/12 detectó un viaje repetido en vivo, corregido con regresión. Pendiente: pasar el validador de MobilityData |
| Q03 | Credenciales por operador y API de lectura | Pruebas negativas en CI; desplegado y verificado: usuarios separados, lector sin INSERT/CREATE y copia sin superusuario |
| Q04 | Recuperación de capturas recibidas | Fallo de BD/reinicio/repetición probados; desplegado, sin capturas pendientes ni cuarentena en la comprobación inicial. 02/12/2026: cuarentena con origen (`fuente`/`revisar`) y procedimiento de revisión sin borrar (v0.21.0), tras 7 ficheros inválidos publicados por Euskotren la noche del 1/12 |
| Q05 | Copias externas de base y archivos | Pipeline preparado; **pendiente de destino externo**, confirmado por el propietario el 01/12/2026 |
| Q06 | Límites de memoria efectivos | Resuelto el 6/12/2026: ver Q15 |
| Q07 | Migraciones evolutivas y reversión | Pendiente de incorporar antes del próximo cambio de tablas; la versión 1 solo inicializa el esquema |
| Q08 | Imágenes reproducibles y trazables | Pendientes lock transitivo, publicación por digest, SBOM y revisión de CVE de la imagen |
| Q09 | Recuperación completa y objetivos de continuidad | Pendientes RPO/RTO acordados y restauración en otro equipo, incluidos originales y configuración |
| Q10 | Rendimiento y frontend | Pendientes carga con volumen representativo, prueba de navegador, accesibilidad y límites de consumo |
| Q11 | Seguridad operacional | Exposición del mapa revisada para publicarlo por Cloudflare Tunnel (v0.31.0): túnel propio sin puertos, límites por IP real y de concurrencia con pruebas (`tests/plataforma/test_limites.py`), imagen fijada por digest. Pendientes revisión de avisos estáticos, acceso administrativo, rotación de credenciales SSH, regla de límite en Cloudflare y cabeceras de seguridad (CSP) |
| Q12 | Métricas/modelos reproducibles | Registrar versiones de datos, parser y modelo; validar temporalmente frente a horario y operador; medir deriva |
| Q14 | Dependencia del formato del `trip_id` de Dbus | El retraso heredado (v0.14.0) deduce el coche de las cifras 9–12 del `trip_id`, que no es un contrato publicado. Detección: el resumen diario avisa si no hay viajes encadenados. Pendiente: alerta del vigilante y pedir a Dbus `block_id` |
| Q15 | Límites de memoria en la Raspberry | **Activos desde el 6/12/2026**: `cgroup_enable=memory cgroup_memory=1` en `/boot/firmware/cmdline.txt` (copia previa en `cmdline.txt.antes-cgroup-20261206`), reinicio y contenedores del proyecto recreados. Comprobado con `docker stats`: recolectores 384 MiB, mapa y planificador 1 GiB, análisis 2 GiB, túnel 128 MiB, fondo de mapa 3 GiB (pico medido 1,56 GiB) y copias externas 1 GiB. `tests.compose` exige `mem_limit` en todos los servicios. **Análisis a 4 GiB (PR #108, issue #106, revisión del 10/12/2026)**: con 2 GiB el kernel mató `dbus-analisis` por memoria en `evaluacion_posicion` el 9/12 (04:51, 2.080.704 kB de RSS) y el 10/12 (04:53, 2.087.760 kB); desde el 8/12 no hay fila en `metricas_diarias.jsonl` y el latido seguía sano. `mem_limit` sube a 4g (`tests.compose` exige ≥ 4 GiB) y el vigilante avisa (crítico, `analisis:dbus`) si no hay fila válida de menos de 26 h o el fichero falta; lee la carpeta montada en solo lectura (`tests.compose` lo comprueba). Prueba `TestAnalisisDiario`: 4 casos que fallan sobre main (CI 48508795862, `FAILED (errors=4)`). **Sin verificar en producción** (pico real con 4 GiB pendiente de la pasada manual). **Riesgos residuales.** (a) Es un alivio, no la solución: la ventana de 14 días sigue creciendo; **pendiente del evaluador** que `evaluacion_posicion` procese día a día (#106 punto 2, tras #91). (b) La suma de los límites de los servicios activos (~17,5 GiB, 18,6 con túnel y copias externas) supera la RAM física (15,8 GiB, 0,5 GiB de swap) más la porción de 4 GiB del usuario `equipo`: los límites no son reservas y el uso real es de unos 4,8 GB, pero un pico simultáneo de análisis, fondo de mapa y copias no está acotado por el host |
| Q16 | Fuentes externas de la bici (v0.45.0) | dBizi por su GBFS público de PBSC (`sansebastian.publicbikesystem.net`), que no declara licencia: confirmar con el Ayuntamiento/Dbus antes de abrir la app. Solo se sirve el estado en vivo (caché de 30 s; último bueno hasta 10 min); **no se guarda histórico** de dBizi. Bidegorris y, desde la v0.51.0, **vías de tren** de OpenStreetMap por Overpass (ODbL, acreditado), servidores públicos que fallan a ratos (502): se regeneran cada 7 días y se conserva la capa anterior si falla; en el despliegue se deja una capa inicial. Pruebas en `tests/plataforma/test_bici.py` y `test_vias.py` |
| Q17 | Auditoría de seguridad previa al lanzamiento (7/12/2026, agente, solo lectura) | Resuelto en la v0.54.0: **S05** (ubicación en el registro del planificador: `--no-access-log`, redondeo a ~10 m y aviso de privacidad). Pendientes que **bloquean** el lanzamiento: **S01** HTTP sin redirigir a HTTPS y sin HSTS (Cloudflare: «Always Use HTTPS» y HSTS); **S02** cabeceras (`nosniff`, `Referrer-Policy`, `Permissions-Policy`, `frame-ancestors`; CSP primero en modo informe); **S03** coste y caché de la API (límite intermedio para `directos`, `favoritas`, `tramo`, `linea`; respetar el `Cache-Control` del planificador para capas estáticas; regla de límite en Cloudflare; `cpus:` en mapa y planificador; IPv6 por /64). No bloquean: S04 (trozos de 16 MB del fondo en memoria), S06 (listado de directorios), S07 (errores internos públicos), S08 (`planifica.js` sin escapar en tooltips), S09 (red de Compose compartida con el túnel), S10 (`cap_drop`/`no-new-privileges` y contraseña de superusuario por variable) |
| Q18 | Panel de métricas público sin autenticar (v0.60.0) | `/analitica` y `/api/analitica` solo publican agregados de calidad de las previsiones (sin datos de viajeros ni rutas internas: prueba `tests/operadores/dbus/test_panel.py`), sin enlace desde la app y con `noindex`. **Pendiente**: ponerlos tras Cloudflare Access antes del lanzamiento |
| Q19 | Avisos de los operadores (v0.62.0) | Nueva fuente externa: RSS de la web de Dbus (`dbus.eus`, castellano y euskera), con límite de 1 MB, 10 s de espera, consulta como mucho cada 10 min, reintento tras 2 min y última copia buena hasta 6 h. Cada RSS distinto se guarda tal como llegó en `avisos/originales/dbus/` (instante UTC y huella en el nombre). Renfe sale de `renfe.alertas` (lectura, sin cambios de esquema), filtrado a Gipuzkoa. Texto del operador siempre escapado y solo enlaces `https`. Pruebas: `tests/plataforma/test_avisos.py`, `test_postgres.py::test_avisos_de_renfe_desde_la_base` y `test_frontal.py`. **Pendientes**: el RSS no es un contrato publicado (si cambia su formato, los avisos de Dbus desaparecen sin alerta: falta vigilarlo) y los avisos de Dbus no tienen fecha de fin (se muestran 120 días) |
| Q20 | Horarios de otro día (v0.64.0) | Hilo propio del planificador que construye una red por día (≈19 s y memoria pico de una red en la Raspberry) para hoy y seis días más; solo conserva un horario compacto y un resumen por día en `red_multimodal/../horarios/` (escritura atómica, borrado de días pasados, se rehacen si llega un GTFS más nuevo o cambia la versión). La API solo lee esos archivos (dos horarios en memoria como mucho), valida la fecha (hoy a 6 días; 422 fuera) y responde 503 con `Retry-After` si el día aún no está preparado. Pruebas: `tests/plataforma/test_horarios.py` y `test_frontal.py`. **Medido tras desplegar (9/12/2026)**: los siete días, en 95 s (1 s hoy y mañana, que ya tenían red; 17–19 s los demás); memoria del planificador como mucho 381 MiB de 1 GiB en muestras cada 8 s (un pico más corto podría no verse) |
| Q21 | Posición del bus entre dos GPS (v0.65.0) | El tope de 2 paradas dejaba el bus parado en el mapa la mitad del tiempo: el último GPS llega a tener ~3:45 (publicado ~1:45 después de tomarse, uno cada 2 min; edad mediana en el mapa 183 s). **Corrección del 9/12/2026**: en la v0.65.0 se atribuyó a que el retraso de publicación había subido a ~3 min; no es así, sigue en 100–112 s de mediana diaria desde el 27/11 (`dbus.posiciones`, recepción − hora GPS). Tope subido a 5 con `evaluar-posicion --dias 7` en la Raspberry (18.638 viajes, 2,76 M instantes; tabla en `docs/modelos/05-posicion-en-el-mapa.md`): parado 52 % → 13 %, saltos > 300 m 36 % → 6 %, error mediano 139 → 112 m. Pruebas: `tests/operadores/dbus/test_posicion_mapa.py` (fallan con el tope de 2) y `test_frontal.py` (velocidad máxima del dibujo). **Vigilado desde la v0.66.0**: el vigilante avisa si la mediana de recepción − hora GPS de los últimos 15 min supera en más de 45 s la de las 24 h anteriores (`tests/plataforma/test_vigilancia.py` y `test_postgres.py::test_retraso_del_gps_y_ultimo_lote`). **Pendiente**: desglosar el 13 % restante |
| Q22 | Consultas al ritmo de la fuente (v0.66.0) | El recolector programa las lecturas de posiciones y previsiones con la hora de escritura (Last-Modified) de los ficheros cuando sus intervalos son regulares (≥ 40 s, variación ≤ 20 s): espera hasta 10 s antes de la escritura prevista y mira cada 3 s, hasta 30 s después. Si la fuente adelanta su hora de escritura, ese ciclo se recoge tarde (hasta un periodo) y el ritmo se reaprende; si se retrasa más de 30 s o se vuelve irregular, vuelve a la cadencia normal. No aumenta las peticiones (≈5 por ciclo de Dbus frente a 6). Pruebas: `tests/plataforma/test_ritmo_publicacion.py`. **Medido tras desplegar (9/12/2026, 10:20–10:27)**: cuatro ficheros de posiciones de Dbus guardados 2, 8, 1 y 2 s después de su Last-Modified (antes, 0–20 s según cuándo tocara la lectura cada 20 s). Muestra corta: repetir con un día completo |
| Q23 | Equipo de agentes: control de zonas y autonomía (PR #88, 9/12/2026) | Cada ruta tiene un dueño en `.claude/equipo/zonas.json`. El hook `PreToolUse` (`.claude/equipo/zonas.py`, desde `.claude/settings.json`) bloquea con código 2 un Edit/Write/MultiEdit/NotebookEdit de un subagente fuera de su zona, midiendo la ruta desde el árbol que la contiene (repositorio o worktree); si el control falla, bloquea al subagente. Pruebas: `tests/test_zonas.py` (7 fallan con el `zonas.py` de 7fe480c) y simulación del JSON del hook para el revisor (código 2 en `plataforma/api/`, 0 en `docs/calidad/README.md`). **No se ha probado el hook nativo** con un subagente real. **Límites**: el hook no ve Bash, así que el control efectivo es `zonas.py comprobar <dueño>` en la revisión (cuenta renombrados por los dos lados); la sesión principal (sin `agent_type`) y los tipos de agente que no están en el mapa (p. ej. `general-purpose`) no están limitados; un worktree sin `zonas.json` (rama anterior a este PR) y las rutas `/c/...` no se comprueban; el hook usa el `zonas.py` del árbol principal y no hace nada si falta. Trabajar en worktree propio y no en el árbol principal es solo instrucción. `isolation: worktree` no se usa: Claude Code en Windows rechazó su propio worktree (compara `c:` con `C:`). **Riesgo**: la fusión y el despliegue autónomos dependen de una revisión hecha por otra IA; sin revisión humana por PR, la CI, las pruebas de regresión y la copia verificada antes de desplegar son las salvaguardas. **En la Raspberry (PR #90)**: el equipo trabaja como usuario `equipo` (uid 1002, grupos `equipo` y `users`, sin sudo ni `docker`), con `user-1002.slice` limitado a MemoryMax 4 GiB, MemoryHigh 3,5 GiB y 2 núcleos (comprobado por SSH en solo lectura el 9/12/2026); `/home/as` es 700 y `.env` de producción 600, así que no lee la copia de producción ni sus secretos. Sin Docker, `pruebas.sh` no corre allí: la comprobación «falla antes» pasa a una rama temporal en CI. **Automatizada en el PR #110 (issue #109, revisión del 10/12/2026)**: ver «Procedimiento «falla antes»» en el criterio de aceptación. Desplegar y leer la base de producción siguen sin camino desde la Raspberry hasta que operacion entregue la regla de sudo limitada. El servicio `claude-remoto` no aparece como unidad del sistema; no se ha verificado. **Instrucciones adaptadas (PR #113, issue #92, revisión del 10/12/2026)**: `CLAUDE.md`, `revisor.md`, `backend.md` y `frontend.md` piden enlazar una ejecución en verde de «Falla antes del arreglo» desde el main actual; `/estado` toma la versión de producción de la app y los endpoints públicos; `operacion.md` admite experimentos en la Raspberry con el usuario `equipo`, sus topes y solo lectura |
| Q24 | Diagnóstico de calidad del código (issue #93, 9/12/2026, revisor, solo lectura sobre main `36978cf`) | Informe y comandos para reproducir cada cifra en [diagnostico-codigo.md](diagnostico-codigo.md). ruff no encuentra ningún fallo real (0 nombres sin definir; los avisos de SQL, cierres y `zip` revisados son falsos positivos); 29 de 88 módulos sin prueba directa; `servidor.py` 1.565 líneas con 21 funciones de CC > 10 y `app.js` 2.369 líneas sin pruebas ejecutables. **Tres riesgos mayores, abiertos**: (1) en el mapa en producción, una excepción fuera de la lectura de la base mata el hilo `bucle` (`servidor.py:268-297, 912-926`): buses congelados sin aviso en la app; `/salud` falla, pero ni Compose reinicia ni el vigilante lo mira; (2) si `/api/lineas` falla al abrir la app, `cargarTrazados` (`app.js:268-293`) corta también las paradas de los demás operadores, los trenes, el enlace `?parada=` y la bienvenida, sin mensaje; (3) una última línea cortada en `metricas_diarias.jsonl` hace fallar cada día el análisis diario (`analisis_diario.py:87-89`): panel, serie y resumen parados mientras el latido sigue sano. Se cierra cuando las acciones 1–3 del informe estén fusionadas, cada una con una prueba que falle antes; las demás (avisos de Dbus y Q19, vigilante, Renfe y Euskotren sin prueba, S08, zona horaria, ruff en la CI, tamaño de `servidor.py` y `app.js`) siguen en el informe. **Acción 1 hecha (PR #98, issue #94, revisión del 9/12/2026)**: **Qué cambia.** En `--origen=postgres` cada ronda va en `_ronda_protegida`: el hilo no muere y la traza completa sale solo al empezar una racha o al cambiar el tipo; después, una línea cada 60. **Lotes y evaluación.** `ultimo_lote` avanza lote a lote. Un lote que falla en `fusion.aplicar` se salta en memoria tras 3 rondas, con registro y contador `lotes_descartados`; la base no se toca. `_evaluar_y_predecir` aísla el fallo por vehículo (`fallos_vehiculo`) y siempre limpia `bases` y `ritmos`. **`/salud`.** `ultima_ronda_ok` se fija al terminar la ronda. `/salud` da 503 con 3 rondas fallidas seguidas y añade campos sin mensajes internos (cambio aditivo). **Pruebas.** `tests/plataforma/test_bucle_mapa.py`: 10 pruebas que fallan las 10 sobre main (CI 48365457430: 3 FAIL y 7 ERROR). `MINIMO_PRUEBAS` sube a 360. **Sin verificar.** No se ha probado en producción. **Riesgos residuales.** (a) Si `fusion.aplicar` falla con todos los lotes, el mapa procesa uno cada 3 rondas: el retraso y la consulta de `origen_postgres.lotes` (desde `ultimo_lote`) crecen sin tope, y cada salto imprime una traza completa (unas 2.000 al día, dentro de la rotación de 30 MB). `/salud` da 503, pero (b) **la alerta del vigilante sobre `fallos_bucle_seguidos` y `lotes_descartados` sigue pendiente (operacion)** y Compose no reinicia contenedores unhealthy. (c) `_recordar_fechas` y el filtro de líneas (`servidor.py:297-298`) quedan fuera de la protección del lote. (d) Un lote que falla a mitad puede quedar aplicado en parte. (e) Fuga mínima en `intentos_lote`. **Acción 3 hecha (PR #99, issue #96, revisión del 9/12/2026)**: **Qué cambia.** `leer_metricas` salta las líneas de `metricas_diarias.jsonl` que no son JSON o no son un objeto, sin tocar el fichero, y lo avisa en el log con el número de línea. `anadir_metrica` copia el original byte a byte (línea rota incluida) a un temporal único (`mkstemp`) en la misma carpeta, añade la fila en una línea propia, le da el modo y, si puede, el propietario del original, y hace `fsync`, `os.replace` y `fsync` del directorio. Todo va bajo un `flock` sobre la carpeta (solo lectura, sin fichero `.lock`), para que el servicio y un `--ahora` manual no pierdan filas; los temporales huérfanos de más de 1 h se borran dentro del cerrojo. El resumen compara con la última fila válida de un día anterior y solo dice «frente a ayer» si de verdad lo es; si no, da la fecha. **Pruebas.** `tests/operadores/dbus/test_evaluacion_analisis_diario.py` (13 casos) falló sobre main (CI 48364093159, `JSONDecodeError` en `ejecutar`) y pasa en la CI del PR (48366285136); la de concurrencia falla sin el cerrojo y la del cerrojo ajeno de root falla con la versión anterior del PR. **Sin verificar.** No se ha probado en producción. **Riesgos residuales.** (f) `/analitica` (`servidor.py`, backend) lee el JSONL en UTF-8 estricto fuera del `try`: un corte a mitad de un carácter multibyte lo haría fallar. (g) `panel.leer_serie` (`panel/lineas.jsonl`) no tolera líneas rotas. (h) La pasada manual documentada (`docker compose exec ... --ahora`) corre como root y los demás ficheros que crea quedan de root hasta el siguiente reinicio: documentar `-u 1000:1000`. **Acción 2 hecha (PR #100, issue #95, revisión del 9/12/2026)**: **Qué cambia.** Los recorridos de Dbus se cargan aparte (`cargarTrazados`/`pintarTrazados`, `app.js`): si `/api/lineas` falla, siguen las paradas de los demás operadores, los trenes y su refresco, `?parada=` y la bienvenida. Sale un aviso ES/EU/EN («No se pudieron cargar los recorridos. Reintentando…», z-index 1200, por encima de la bienvenida) y se reintenta a los 5, 15, 45 y 120 s y después cada 120 s. Las capas y las paradas de línea se construyen aparte y solo pasan al mapa si el procesado termina entero, así que un 200 con datos rotos no deja líneas a medias ni las duplica. Un reintento que acierta solo reencuadra si nadie ha tocado el mapa. Todos los `fetch` de `app.js` y `planifica.js` comprueban `r.ok`. **Pruebas.** `TestCargaResistente` (`tests/operadores/dbus/test_frontal.py`) ejecuta `app.js` con Node y dobles de Leaflet y del DOM en estos casos: 503, 429, sin red, euskera, 200 con un elemento sin geometría y mapa tocado. Una comprobación estática revisa cada `fetch(`: sobre main detecta los 8 casos y, en la rama, detecta que falta cualquier `if (!r.ok)` que se quite. Falla antes (CI 48364356003: 5 fallos; 48367122586: 3 fallos de las pruebas añadidas en la revisión) y pasa en la CI del PR (48367144952: 357 pruebas, sin omisiones). En un móvil simulado con Chromium (390x844, ES y EU, con y sin ubicación) el aviso es legible, se ve unos 4 s por intento y, con el caso roto, no hay líneas duplicadas (antes 1, 2 y 3 en 23 s; ahora ninguna, y 2 al recuperarse). **Sin verificar.** No se ha probado en producción ni en un móvil real; la prueba usa dobles, no un navegador, y el euskera está pendiente de revisión humana (B6). **Riesgos residuales.** (i) La prueba necesita Node: `calidad.yml` no lo declara (lo trae el runner) y la imagen de `pruebas.sh` no lo tiene, así que en Docker falla con un mensaje claro. **Pendiente de operacion**: `actions/setup-node` fijado por SHA y Node en `pruebas.sh`. (j) Mientras se ve, el aviso tapa el botón «Ver el mapa» de la bienvenida y se queda con sus toques unos 4 s por intento (falta `pointer-events: none` en `.aviso-breve`, frontend). (k) Con `/api/lineas` caída, el aviso se repite cada 2 min sin fin. **Con las acciones 1–3 fusionadas, Q24 queda cerrado en sus tres riesgos mayores**. Siguen abiertos los riesgos residuales (a)–(k) y las demás acciones del informe. **(i) cerrado en la CI (PR #110, issue #109, revisión del 10/12/2026)**: `calidad.yml` instala Node 26.15.0 con `actions/setup-node` fijado por SHA (`8fccf15…`, v7.2.0) antes de las pruebas; CI 48512470935 en verde. La mitad de Docker se resuelve en el PR #113, **solo por lectura**: `pruebas.sh` copia `node` de `node:26.15.0-bookworm-slim` fijada por el digest de su índice multiarquitectura (`4a58077…`, comprobado en el registro) a un volumen y lo pone en el `PATH` de la imagen de pruebas. **Sin ejecutar**: la Raspberry no tiene Docker; queda pendiente pasarlo una vez en el PC del director **Tamaño de `app.js` cerrado (R1, issue #117, PRs #121, #133, #134, #135 y #136, revisión del 10/12/2026)**: `app.js` pasa de 2.369 a 265 líneas y solo arranca y enlaza 19 módulos ES (`operadores/dbus/frontend/LEEME.md`). `test_modulos_sin_ciclos_de_imports_y_cortos` prohíbe los ciclos de imports y limita `app.js` a 300 líneas y cada módulo a 400. La lógica pura tiene pruebas en Node, y el humo de Chromium recorre directo y simulación, Cerca, Líneas (ficha, horarios y favoritas), bici y selector en es, eu y en. **Sin probar** en Safari ni en un móvil real. Residual: el selector de líneas de Dbus (oculto en la interfaz) toma `mapa-buses.favoritas` sin comprobar que sea una lista. Sigue abierto el tamaño de `servidor.py` |
| Q25 | Caché de los módulos del frontend (cerrado en el PR #129; reabierto por el #128; PR #121, issue #117, revisión del 10/12/2026) | `app.js` y `planifica.js` pasan a módulos ES y `app.js` importa `./util.js` (ruta relativa, sin importmap, para no dejar en blanco Safari/iOS < 16.4; lo fija `test_sin_importmap_ni_especificadores_desnudos`). `util.js` y `planifica.js` no están en `VERSIONADOS` (`servidor.py`): tras un despliegue, Cloudflare puede servir hasta 4 h un `planifica.js` antiguo (clásico, sin `esc`/`color` globales: ReferenceError en las sugerencias de Planifica) o, en un cambio posterior de `util.js`, una copia antigua que no enlaza con el `app.js` nuevo (app en blanco). **Cerrado en el PR #123 (revisión del 10/12/2026)**: `VERSIONADOS` incluye `util.js` y `planifica.js`; el servidor sirve `/app.js` y `/planifica.js` con `'./util.js'` reescrito a `'./util.js?v=<huella>'` (también en HEAD) y la huella de cada módulo en `index.html` es la del contenido servido, así que cambiar solo `util.js` cambia la dirección de `app.js`. Con `?v=`, `immutable`; sin él, `no-cache`. Pruebas: `tests/plataforma/test_versionados.py` (2, fallan sobre main por ImportError, CI 48533156806) y `test_limites.py::test_pagina_enlaza_estilo_y_js_con_su_huella` (PR #125). **Sin verificar tras desplegar** a través de Cloudflare. Probado solo en Chromium (prueba de humo de la CI); sin probar en Safari ni en un móvil real **Reabierto (PR #128, revisión del 10/12/2026)**: `app.js` importa además `./estado.js` y `./informacion.js`, que no se versionan (solo se reescribe `./util.js`). En su primer despliegue no hay copia antigua en caché. Pero un cambio posterior de uno de ellos no cambia la dirección de `app.js`, y Cloudflare puede mezclar versiones durante 4 h. **No se despliega main con #128 hasta que backend versione todos los módulos importados** (PR de versionado genérico, con su prueba) **Cerrado de nuevo (PR #129, revisión del 10/12/2026)**: el servidor reescribe todos los `import`/`export … from './X.js'` estáticos de los `.js` del frontend a `./X.js?v=<huella>`. La huella es recursiva y se calcula sobre el contenido reescrito, y solo admite los `.js` que existen en el directorio (sin `..`, subcarpetas ni URL). `index.html` versiona todos los `.js`. Hay caché en memoria por nombre, mtime y tamaño. Pruebas: `TestVersionadoGenerico` (cadena de tres módulos y ciclo; fallan sobre main, CI 48538386284). **Riesgos residuales.** (a) En un ciclo A↔B, el contenido servido de B (con A versionado) no es el que mide la huella de su URL (con A sin versionar): si cambia solo A, el B en caché `immutable` puede cargar una copia antigua de A. Hoy no hay ciclos (`util`, `estado` e `informacion` no importan nada), y desde el PR #130 `test_modulos_sin_ciclos_de_imports_y_cortos` los prohíbe en el frontend real (también falla si se importa un módulo inexistente). (b) Los `import()` dinámicos no se versionan. (c) Cada GET recorre el directorio con `glob` para decidir si es un módulo (barato, unos 10 ficheros). **Sin verificar tras desplegar** a través de Cloudflare |
| Q13 | Contratación pública | Pendientes alcance/pliego, clasificación ENS, responsabilidades, licencias y análisis de datos personales |

Los IDs abiertos se revisan en cada cambio relacionado; no se cierran por antigüedad ni por tener CI verde.
Las instrucciones de pruebas, permisos, recuperación y futura activación del respaldo externo están en
[operación de los controles](operacion.md).

## Verificación de la primera implementación

El 01/12/2026 se ejecutaron 115 pruebas en Linux con Python 3.12 y PostgreSQL 17 desechable, sin
omisiones. Incluyen recuperación de capturas distintas tras fallo y reinicio, repetición sin duplicar
posiciones, aislamiento entre roles y rechazo de escrituras desde el lector. Cobertura local:
52,29 % de líneas y 47,09 % de ramas. Ruff y pip-audit correctos; no hay hallazgos altos de Bandit,
pero sus avisos medios siguen pendientes de revisión. Gitleaks no encontró secretos en los 29 commits
del historial inicial inspeccionado.

Se verificaron copia/restauración PostgreSQL con el rol de copia no superusuario y copia/restauración
cifrada restic en un repositorio **local desechable**, incluyendo el fallo sin destino. Esto último
valida la automatización y no activa ni acredita una copia fuera de la Raspberry.

La evidencia de ejecución en GitHub queda vinculada al [PR de industrialización](https://github.com/aseinotegi/Dbus_Position/pull/1)
y sus checks. La configuración que debe aplicarse a main está versionada en
[proteccion-main.json](../../.github/proteccion-main.json); añadir ese fichero no activa por sí solo la regla.
El [workflow 46646830470](https://github.com/aseinotegi/Dbus_Position/actions/runs/46646830470) completó
pruebas, seguridad e imagen amd64/arm64 correctamente. La regla de main se aplicó y se volvió a leer
mediante la API de GitHub: exige `Calidad obligatoria`, PR y rama actualizada; bloquea force-push/borrado
y también obliga a administradores. No se requieren aprobaciones de una segunda persona mientras solo
haya un mantenedor.

## Despliegue verificado en la Raspberry

Aplicación desplegada: `fc8917a4fa19b47911597c8e74f1f06a71701dc6`.
[CI de main correcta](https://github.com/aseinotegi/Dbus_Position/actions/runs/46647650434).
[Instantánea de verificación](despliegue-2026-12-01.json).

El 01/12/2026 se generó una copia previa restaurada correctamente (856.559 filas contadas), se
conservaron las referencias a las imágenes anteriores y se corrigieron objetos Git propiedad de root
que impedían actualizar con el usuario de despliegue. Usar Git como ese usuario, no con sudo.

Se generaron secretos por rol, se aplicaron permisos en una transacción y se actualizaron primero
backend/Dbus y después los demás consumidores. No se reinició PostgreSQL ni se borró el histórico.
Resultado: 21 contenedores saludables, 13 recolectores, 93 fuentes, sin reinicios inesperados y sin
pendientes/cuarentena. Las rutas de salud y datos de los puertos 8001–8004 respondieron correctamente.

Se comprobaron inserciones posteriores al cambio: 97 posiciones Dbus y 72 Renfe en la ventana revisada.
Euskotren no había publicado cambios normalizados nuevos en esa ventana; su recolector estaba sano.
Esto no implica que todos los operadores publiquen vehículos o novedades en cada consulta.
El lector no tiene INSERT sobre posiciones ni CREATE sobre el esquema; el recolector de Dbus no tiene
USAGE sobre el esquema de Renfe. La copia posterior, ejecutada con el rol `copias`, se restauró y contó
857.544 filas a las 13:40 de Madrid.

La copia externa permanece inactiva por falta de destino. El host sigue sin aplicar límites de memoria.
Una comprobación inicial correcta no cierra los pendientes de carga, continuidad, seguridad o ENS.

### v0.14.0 (01/12/2026, 15:15 Madrid)

Revisión `e22c2ab` (PR #5, CI correcta). Copia previa verificada de las 13:40 (857.544 filas); imagen anterior
conservada como `transporte-reversion:v0.13.1` para revertir con `docker compose up -d --no-deps` tras
reetiquetarla. Git actualizado con el usuario de despliegue, sin sudo (0 objetos de otro propietario). Solo se
recrearon `dbus-mapa`, `dbus-simulacion`, `dbus-analisis` y `planificador`; sin cambios de esquema. Resultado: 21
contenedores saludables; feed en vivo con 169 viajes (79 sin salir); `/api/parada` devuelve el origen «viaje
anterior». Análisis diario relanzado a mano para calibrar el margen nuevo (cobertura 80 % en el día de prueba).

### v0.15.0 y v0.16.0 (01/12/2026, 16:25 Madrid)

Revisión `354bc44` (PR #6, CI de main correcta en pruebas, seguridad e imagen). Copia verificada vigente (13:40);
imagen anterior del mapa conservada como `transporte-reversion:v0.14.0`. Recreados `dbus-mapa`, `dbus-simulacion`,
`vigilante` y `backend`; sin cambios de esquema; 21 contenedores saludables. Feed en vivo: 95 buses en ruta, 86
publicados (91,5 %), 76 viajes sin salir, validación sin errores ni avisos y ningún viaje repetido. El vigilante lee
el estado del feed y lo incluye en el resumen; sin alertas.

## Criterio de aceptación de cambios

1. Tests unitarios e integración reales, sin omisiones en CI; regresión para cada defecto corregido.
2. Cobertura publicada y sin rebajar la referencia acordada para eludir un fallo; priorizar ingesta,
   recuperación, permisos y contratos antes de aumentar porcentajes con pruebas triviales.
3. Compose válido, imagen construida y dependencias revisadas. Las excepciones tienen motivo, alcance
   y seguimiento; no se silencian categorías completas para pasar el pipeline.
4. Sin secretos, datos de ejecución ni modificaciones accidentales de fixtures en el commit.
5. Migración, recuperación, impacto en históricos y evidencia de validación descritos en el PR.
6. Despliegue de una revisión identificable. La disponibilidad, la frescura de fuentes y la persistencia
   se comprueban por separado. Una fuente válidamente vacía no equivale a un fallo de descarga.

### Procedimiento «falla antes» (PR #110, 10/12/2026)

La regresión de un arreglo se demuestra con una rama temporal `<agente>/prueba-<tema>`, sacada del `origin/main`
actual y con solo las pruebas nuevas. La sube el dueño y la borra después. Esas ramas no lanzan `calidad.yml`, que
solo corre con push a main, con `pull_request` y a mano. Lanzan `falla-antes.yml`, que ejecuta
`.github/falla_antes.py` con PostgreSQL 17 y Node 26.15.0. **El verde significa que las pruebas fallan**:

- La rama solo puede añadir o cambiar `tests/**/test_*.py`. Cualquier otro fichero, un borrado, un renombrado o una
  base de fusión distinta de `origin/main` da rojo.
- Se comparan con main, por AST, los métodos `test*` de las clases de nivel de módulo. **Cada** método nuevo o
  cambiado debe fallar por una aserción, o por un `ImportError`/`AttributeError` de un nombre de `plataforma` u
  `operadores` que todavía no existe. Cualquier otro error (base, entorno, dependencia de terceros, errata) da rojo,
  igual que una prueba que pasa o no se ejecuta, una omisión, un `expectedFailure`, un `unexpectedSuccess` o un
  fallo en un fixture de clase o de módulo.
- El resumen del job enumera cada prueba con su resultado y su traza. El revisor cita la ejecución en la revisión.

Pruebas: `TestFallaAntes` (`tests/plataforma/test_vigilancia.py`, 5 casos, incluidos los verdes falsos que encontró
la primera revisión del PR #110). `MINIMO_PRUEBAS` sube a 408. **Pendiente**: la única ejecución real
(48511547017) es de la primera versión del script. La versión revisada no se ha ejecutado en GitHub y solo puede
probarse después de fusionar, con una rama `*/prueba-*` real que dé verde y otra que dé rojo. **Límites**: no se
detectan las pruebas que la rama borra dentro de un fichero cambiado (la rama no se fusiona) ni las funciones `test_*`
de nivel de módulo o de clases anidadas. Un `AssertionError` que lance el propio código de producto cuenta como fallo.

## Aplicabilidad a administraciones públicas

El ENS puede extenderse al proveedor privado según el servicio contratado. Hay que definir alcance,
categoría, análisis de riesgos, responsables y medidas. La categoría básica contempla autoevaluación
para declaración; media y alta requieren auditoría de certificación. Los tests no acreditan por sí solos
conformidad. [RD 311/2022, artículos 2 y 38](https://www.boe.es/buscar/act.php?id=BOE-A-2022-7191).

La accesibilidad depende del ámbito del servicio web o móvil y exige seguimiento, no solo un escáner.
[RD 1112/2018](https://www.boe.es/buscar/act.php?id=BOE-A-2018-12699). Revisar licencias de cada fuente y
posibles datos personales, incluida ubicación vinculable a personas.
[RGPD, artículo 4](https://www.boe.es/doue/2016/119/L00001-00088.pdf).

Estos puntos deberán contrastarse con el pliego concreto. No se asigna categoría ENS ni se promete una
certificación todavía. Referencia técnica del formato: [GTFS-RT](https://gtfs.org/documentation/realtime/reference/).
