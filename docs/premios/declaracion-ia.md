# Declaración sobre el uso de inteligencia artificial (base cuarta.6)

Borrador del equipo para el director. La firma, el tono y la forma final son suyos. Todo lo que afirma se apoya en el repositorio; lo que el equipo no puede afirmar está al final como preguntas.

## Versión corta (para dentro de las 1.000 palabras)

Es la sección «Uso de inteligencia artificial» de la memoria (unas 170 palabras en castellano). No se repite aquí para que haya una sola redacción: si se cambia, se cambia en `memoria-es.md` y `memoria-eu.md`.

## Versión completa (anexo o enlace, si la organización lo admite: duda 3)

### 1. Resumen

Garaiz se ha desarrollado con inteligencia artificial, y todo el desarrollo ha estado dirigido y controlado por una sola persona, su autor, Ander Sein Otegui: él lo concibió, fija los objetivos, las reglas y los límites, da las órdenes, decide el producto y el diseño y valida el resultado en la calle. La mayor parte del código, las pruebas, la documentación y las traducciones las ha escrito una herramienta de IA.

Ese control ha tenido dos formas. Hasta el 9/12/2026, cada cambio nacía de una petición del autor o de una propuesta que él aceptaba. Desde el 9/12/2026, la IA trabaja como un equipo de agentes que, dentro de las reglas del autor, elige las tareas, revisa, fusiona y despliega sin que él apruebe cada cambio. El autor controla los objetivos, las reglas, lo que el equipo tiene prohibido sin su permiso y el resultado, y puede revocar cualquier decisión.

### 2. Herramientas y fases

| Herramienta | Fase | Qué hizo la IA | Qué hizo el autor |
| --- | --- | --- | --- |
| Codex (OpenAI) [DIRECTOR: confirmar] | Fase inicial, hasta el 27/11/2026 | Sin confirmar. El encargo inicial se redactó pensando en Codex y el lanzador del capturador de Windows usa su entorno de Python; los dos commits del 27/11 sobre PostgreSQL, API y Raspberry no llevan marca de IA | Capturador propio de Dbus (GTFS-RT y SIRI cada 20 s), separación de recolectores, PostgreSQL y API, validación en su Raspberry Pi |
| Claude Code (Anthropic) | Primer prototipo, 27/11/2026 | Piloto de localización y predicción de Dbus (commit `35ba2f3`, con la marca «Co-Authored-By: Claude») | Eligió el problema, las líneas piloto y las fuentes; redactó el encargo (`docs/encargo-y-glosario.md`) |
| Claude Code (Anthropic) | Desarrollo, del 27/11 al 9/12/2026 | La mayor parte del código, las pruebas, los guiones de medición, la documentación y las traducciones a euskera e inglés, petición a petición | Decidió qué hacer y en qué orden, fijó las reglas de calidad, revisó cada resultado en el móvil y en la calle, y aceptó, cambió o descartó cada propuesta |
| Claude Code (Anthropic), como equipo de agentes | Desde el 9/12/2026 | Once funciones definidas en `.claude/agents/` (coordinación, backend, frontend, dos de modelos, operación, revisión, prueba, estrategia de producto, lanzamiento y medición de uso), con los modelos Opus, Fable, Sonnet y Haiku. El equipo decide las tareas, escribe el código y las pruebas, revisa cada cambio, prueba la interfaz, mide los modelos, fusiona y documenta. También propone decisiones de producto y redacta documentos, incluidos esta declaración y la memoria | Fijó el objetivo y los límites (`CLAUDE.md`), el reparto de funciones y modelos, lo que sigue necesitando su permiso (dinero, cuentas, exposición pública, comunicación con terceros, textos legales, borrado de datos); da órdenes por escrito y valida en la calle |
| ChatGPT (OpenAI), generación de imágenes | Marca e imágenes | Generó los logotipos y las imágenes de los vehículos | Decidió qué debían mostrar, eligió entre las versiones y las aprobó. [DIRECTOR: confirmar si el logotipo y el icono de Garaiz del 14/12 también se hicieron con ChatGPT.] Claude Code solo recortó y redujo las imágenes |

**Fases en las que no intervino la IA**, según el registro: la idea, la elección del problema, la investigación previa de fuentes de datos, el capturador original, el alta del dominio y del túnel de Cloudflare, los avisos al móvil y las pruebas en la calle. [DIRECTOR: confirmar cada una.]

**Dentro de la aplicación no hay IA generativa.** Las previsiones de llegada y la posición estimada salen de modelos estadísticos sobre el histórico. Ninguna decisión que afecte a la persona usuaria la toma un modelo de lenguaje.

### 3. Proporción comprobable

- Hasta el 9/12/2026: de 190 commits, 107 llevan la marca «Co-Authored-By: Claude». Los demás son del autor o de la fase inicial.
- Desde el 9/12/2026 hasta el 15/12/2026 (main, sin contar fusiones): 378 commits; 376 llevan marca de IA (375 «Co-Authored-By: Claude» y uno solo `Agente:`; 104 llevan `Agente:`), y 2 no llevan ninguna marca. [PENDIENTE: recontar el día de presentar.] Todos los commits aparecen con el usuario de git del autor, porque los agentes trabajan con su sesión; la autoría real se distingue por las marcas del mensaje, no por el autor de git.
- Desde el 13/12/2026 cada commit de un agente lleva las líneas `Agente:` y `Tarea:`.
- El despliegue a producción lo hace cada noche un guion fijo, sin IA.

### 4. Intervención del autor, con su evidencia

| Tipo | Qué consta | Dónde |
| --- | --- | --- |
| Origen | El problema (saber si salir ya hacia la parada), el capturador original y la visión de una sola plataforma | `docs/captura-original-LEEME.md`, `docs/encargo-y-glosario.md` |
| Órdenes escritas | Issues con la etiqueta `direccion`, firmados «— dirección general»: entre otros #264 (predicción y margen), #265 y #268 (nombre y logotipo), #266 (orden de tareas), #272, #275, #276, #279 (marca y dirección) y #305 (esta candidatura). 17 issues `direccion` a 15/12/2026. [PENDIENTE: recontar el día de presentar.] | GitHub |
| Producto | No competir como planificador; Donostia como centro; euskera e Información imprescindibles; avisos aparcados; margen «prudente» de la llegada; cambio de nombre a Garaiz | `docs/decisiones-humanas-e-ia.md`, sección 2 |
| Diseño | Interfaz mínima, cuatro pestañas, un solo selector, letrero que nunca dice «ha pasado» sin saberlo, tamaño de los vehículos, forma de los resultados que caducan | Sección 3 |
| Análisis | «Medir antes de decidir»; estimar la posición (622 → 135 m); retirar dos reglas que empeoraban tras medirlas; no pedir nada a los operadores; conocimiento del terreno sobre las cabeceras | Sección 4 |
| Reglas técnicas | Estructura por operador, reglas de calidad obligatorias (`AGENTS.md`), CI obligatoria, organización del equipo, despliegue nocturno con vuelta atrás | Sección 5, `CLAUDE.md` |
| Pruebas en la calle | Fallos que ninguna prueba automática había visto, cada uno convertido en prueba de regresión: línea 8 (1/12), «29 · 4 min» (3/12), líneas 29, 9 y 33 (4/12), vías de tren (6–7/12), vídeo de la vuelta a la pestaña (7/12), buses parados en el mapa (9/12), rutas absurdas (13/12) | Sección 6 y `docs/diario.md` |
| Propuestas de la IA rechazadas o cambiadas | Nueve registradas, del 1/12 al 9/12 | Tabla «Propuestas de la IA que el autor cambió o descartó» |
| Infraestructura | Raspberry Pi propia, dominio, Cloudflare, avisos, instalación de las reglas de sudo | Sección 7 |

### 5. Cómo se ejerce el control y qué decide la IA dentro de él

El control del autor es por objetivos, reglas, límites y validación, no por aprobación de cada cambio. Lo fijó él mismo el 9/12/2026, y descartó expresamente aprobar cada fusión («el control está en las decisiones y la validación, no en un clic»; tabla de propuestas descartadas). Siguen necesitando su permiso: gastar dinero, crear cuentas, la exposición pública, la comunicación con terceros, los textos legales y cualquier borrado de datos (`CLAUDE.md`). Dentro de ese marco, el equipo de agentes toma decisiones de producto y de método sin consulta previa. Están anotadas una a una como «decisión del equipo (IA)», separadas de las del autor, en `docs/decisiones-humanas-e-ia.md` (catorce hasta el 14/12/2026: criterio para llevar un modelo a producción, agrupación de paradas, planificador propio, orden de las opciones de viaje, reglas de contraste, entre otras). El autor puede revocarlas. La revisión de código, la prueba de interfaz y el veredicto sobre los modelos también los hacen agentes de IA. Las traducciones a euskera e inglés son de la IA y están pendientes de revisión humana.

### 6. Verificación

El diario (`docs/diario.md`), los pull requests, el CHANGELOG y el documento de decisiones son públicos y distinguen en cada entrada lo que pidió o decidió el autor de lo que hizo la IA. El autor está a disposición de la organización para cualquier aclaración o comprobación técnica.

## Preguntas para el director

El equipo no puede afirmar lo siguiente por sí mismo. Sin respuesta, cada punto se quita del texto o se deja como «no consta».

1. ¿Usaste Codex (OpenAI) en la fase inicial? ¿Para qué y hasta cuándo?
2. ¿Qué escribiste a mano, sin IA? En concreto: el capturador original de Windows, el encargo, los dos commits del 27/11 sin marca, y cualquier commit posterior sin marca de IA.
3. ¿Lees o revisas el código o los diffs, o tu validación es solo sobre el resultado (móvil, calle, capturas, cifras)? Hay que decirlo tal cual.
4. Las órdenes `direccion` y los textos que firmas, ¿los redactas tú o con ayuda de alguna IA? Si es con ayuda, ¿cuál?
5. ¿Qué versión de ChatGPT usaste para las imágenes? ¿El logotipo y el icono de Garaiz (14/12) también son de ChatGPT? ¿Los retocaste a mano o con otra herramienta?
6. ¿Has usado alguna otra herramienta de IA (Copilot, Gemini, traductores automáticos, otros asistentes) para ideas, textos, investigación o diseño?
7. La investigación previa de fuentes consta como hecha por ti sin ChatGPT. ¿Sin ninguna IA?
8. Pruebas en la calle: ¿puedes dar un orden de magnitud (días, trayectos, líneas)? ¿Sigues probando cada versión desde que el despliegue es nocturno y automático, o pruebas cuando puedes?
9. Pruebas con otras personas: el registro dice que hoy la app la usa una sola persona. ¿La ha probado alguien más? Si no, la declaración no lo menciona.
10. Infraestructura: ¿configuraste tú a mano la Raspberry, Cloudflare, el dominio y los avisos, o con ayuda de la IA?
11. ¿Quién va a revisar el euskera y cuándo? ¿Lo revisas tú también?
12. Tu formación y experiencia (para sostener «intervención técnica»): ¿quieres que conste algo?
13. ¿Aceptas esta redacción, que dice "dirigido y controlado" y a la vez que desde el 9/12 no apruebas cada cambio? Es lo que consta en `CLAUDE.md` y en la tabla de propuestas descartadas.
