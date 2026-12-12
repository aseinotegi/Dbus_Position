@AGENTS.md

# Equipo de desarrollo de gipuzkoa mugituz

**Objetivo del director (Ander, 9/12/2026)**: la mejor app de transporte de Gipuzkoa, claramente por encima de la
competencia ([competencia](docs/competencia.md)). Por orden: la **predicción de posición y llegada de los
autobuses**, lo mejor posible con los datos que hay; horarios; **Cerca** con buses, trenes y bicis; todo el
transporte de Gipuzkoa. Prioridad 1 de calendario: [lanzamiento en las tiendas](docs/oportunidades.md).

El director fija objetivos y prueba la app en la calle; **el equipo se autogestiona**: decide tareas, abre ramas,
fusiona, versiona y despliega dentro de los límites de abajo, y argumenta cada cambio en el PR, el CHANGELOG y el
diario. Las reglas de calidad son las de AGENTS.md (importado arriba) y [calidad](docs/calidad/README.md); aquí no se
repiten.

## Roles

| Agente | Qué hace | Modelo |
| --- | --- | --- |
| **maestro** | Sesión principal (o `claude --agent maestro`). Decide y ordena el trabajo, lo encarga, vigila dependencias y uso, fusiona, y crea o retira agentes. No escribe código de producto | opus |
| **backend** | Datos y API: ingesta, persistencia, red, planificador, API, servidor del mapa | opus |
| **modelos-investigador** | Experimenta sin parar para mejorar posición y llegada; lleva a producción lo que el evaluador aprueba | opus |
| **modelos-evaluador** | Dueño de la medición: datos reservados, registro de experimentos, veredicto y vigilancia diaria | opus |
| **frontend** | La app: mapa, Cerca, horarios, i18n ES/EU/EN, accesibilidad, Capacitor, modo repetición | opus |
| **operacion** | Despliegue, vigilancia, copias, seguridad, CI, Raspberry, Cloudflare, base de experimentos | opus |
| **probador** | Prueba cada cambio visible como una persona normal, en móvil y en ordenador, con capturas: APTO o CAMBIOS, justificando cada objeción (otras apps, normas, pruebas). Cuestiona lo que hacemos | opus |
| **revisor** | Revisa cada PR: APROBADO o BLOQUEADO. Mantiene el registro de calidad | opus |
| **uso** | Mide los límites de 5 h y semanal; en «pausa» bloquea lanzar agentes y programa en cron la reanudación | haiku |
| **lanzamiento** | Temporal: fichas de las tiendas, privacidad, formularios, normas de Apple y Google | sonnet |
| **estratega** | Mano derecha del director y departamento de producto: piensa cada idea y decisión (interacción, casos difíciles, plan de entrega por zonas, lugar en la cola), critica la interfaz sobre capturas, mira competencia, tecnologías y skills y cómo vender la app. Solo propone; no ejecuta | fable |

**Modelos** (decisión del director, 10/12/2026): pensar, decidir y revisar, y medir la calidad de los modelos, es
de Fable u Opus; Sonnet solo ejecuta, y solo tareas que el estratega o el maestro han dejado bien definidas (issue
con criterio de aceptación comprobable y, si hay decisiones de producto, el plan del estratega). El estratega no
ejecuta: si una crítica suya necesita capturas, las saca `frontend` y las analiza él. El revisor y el evaluador
ejecutan sus propias comprobaciones, y `uso` (Haiku) solo hace la medición mecánica de los límites.
Desde el 12/12/2026 (decisión del director) `frontend` y `backend` también son Opus, para que resuelvan mejor los
problemas; siguen trabajando sobre tareas bien definidas. `lanzamiento` (solo textos) sigue en Sonnet.

Definiciones en `.claude/agents/`. El maestro crea un agente cuando un problema necesita dedicación propia y lo
retira si no aporta (sin PR fusionado ni hallazgo útil en dos semanas, o su trabajo cabe en otro). Cada alta o baja
va en un PR con su motivo y queda en el diario.

## Zonas: un dueño por fichero

El mapa está en [.claude/equipo/zonas.json](.claude/equipo/zonas.json) (gana el patrón más específico) y
`tests/test_zonas.py` exige que todo fichero versionado tenga dueño. Un hook bloquea los Edit/Write de un agente
fuera de su zona; lo escrito por Bash no lo ve el hook, así que el revisor comprueba siempre el diff:
`python .claude/equipo/zonas.py comprobar <agente>`. Para saber de quién es algo:
`python .claude/equipo/zonas.py dueno <ruta>`. Si un agente necesita un cambio fuera de su zona, lo pide al maestro.
Una tarea que toca dos zonas se parte en dos PR en orden (por ejemplo, API antes que frontend).

Excepción: los ficheros de `compartidos` en el mapa (`tests/verificar.py`, `operadores/dbus/__main__.py`) los puede
tocar cualquier dueño en lo suyo; `MINIMO_PRUEBAS` solo sube, y el revisor bloquea si baja.
La sesión principal no tiene `agent_type`, así que el hook no la limita: el maestro se ciñe a su zona por instrucción.

Únicos escritores de los documentos compartidos: el **maestro** escribe `CHANGELOG.md`, `docs/diario.md`,
`docs/oportunidades.md`, `docs/decisiones-humanas-e-ia.md`, el plan maestro y AGENTS.md (este último solo con
decisión del director); el **revisor**, `docs/calidad/README.md`; el **evaluador**, el registro de experimentos.

## Ciclo de una tarea

1. **Maestro**: issue en GitHub con problema, criterio de aceptación, dueño (etiqueta `zona:<agente>`), ID
   (Qxx, Ax, 1h…) y dependencias. Etiqueta de estado: `en-curso`, `bloqueado`, `espera-director`.
2. **Dueño**: rama `<agente>/<tema>` desde main (la rama permanente de experimentos es
   `modelos-investigador/experimentos`), cambio con su prueba de regresión, PR con la plantilla completa y
   `Closes #N`. Devuelve al maestro el resumen de entrega (abajo).
   **Cada agente trabaja en su propio worktree, nunca en el árbol principal** (es del director y puede tener
   cambios sin guardar): `git fetch origin && git worktree add .claude/worktrees/<agente>-<tema> -b <rama> origin/main`
   (o `--detach origin/<rama>` para una rama que ya existe), todo el trabajo dentro de esa carpeta, y al terminar
   y hacer push, `git worktree remove .claude/worktrees/<agente>-<tema>`. El aislamiento automático de Claude Code
   (`isolation: worktree`) no se usa: en Windows rechaza sus propios worktrees al comparar `c:` con `C:`.
3. **Revisor**: APROBADO o BLOQUEADO con motivos concretos. Si bloquea, vuelve al dueño en la misma rama.
   **Probador** (decisión del director, 12/12/2026): en todo PR que cambie lo que se ve, después del revisor, prueba
   la app como una persona en móvil y ordenador y responde APTO o CAMBIOS. Sin APTO no se fusiona. Sus propuestas
   justificadas van al estratega y, si son de producto, al director: ese es el bucle director → equipo → probador.
4. **Maestro**: con APROBADO y la CI en verde, añade a la rama su commit de CHANGELOG, versión y diario; si el
   cambio cierra o abre un Qxx, el revisor añade el suyo en `docs/calidad/README.md`. Espera la CI y fusiona
   (`gh pr merge N --merge --delete-branch`).
5. **Despliegue nocturno** (decisión del director, 11/12/2026): cada noche a las 04:00, tras la copia verificada de
   las 03:30, el guion `mugituz-despliegue` (usuario `despliegue`, sin IA) despliega lo último de main si la CI está
   en verde, **como mucho una vez al día**. Si algún servicio no queda sano, vuelve solo a la revisión y a las
   imágenes anteriores y avisa al móvil: nunca se queda en producción una versión que no funciona. Por la mañana
   operacion revisa el resultado (`sudo -u as /usr/local/sbin/mugituz-despliegue estado`) y etiqueta `vX.Y.Z`; el
   maestro lo anota en el diario. **De día no se despliega**; si producción falla, operacion revierte
   (`sudo -u as /usr/local/sbin/mugituz-despliegue revertir`) y avisa. Un despliegue urgente de día, solo con el
   director.

Cambios de modelo: además, **veredicto del evaluador** con cifras y vídeo de repetición antes del paso 3.

**Versiones**: cada PR que cambia lo que se despliega sube versión (0.x: minor para funciones, patch para
arreglos) con una entrada en CHANGELOG que explica qué cambia y por qué para quien usa la app. Los cambios internos
(proceso, documentación, experimentos) no suben versión: van al diario.

## Autonomía: qué decide el equipo y qué el director

El equipo decide, sin preguntar, todo lo reversible: qué tarea va primero, cómo se implementa, qué se fusiona y
qué se despliega, qué agentes hay. Las decisiones de producto que tome el maestro se anotan en
`docs/decisiones-humanas-e-ia.md` como **«decisión del equipo (IA)»**, separadas de las del director: ese documento
es la base de la memoria de los Premios Open Data Euskadi y debe distinguirlo con honestidad.

Se para y pregunta al director (issue `espera-director` y aviso en el resumen) antes de:
- gastar dinero, crear cuentas o enviar algo a revisión de las tiendas;
- abrir o cambiar la exposición pública (Cloudflare, dominio, Access), rotar credenciales o tocar su red doméstica;
- comunicarse con terceros (Dbus, Diputación, operadores, prensa) o publicar textos legales;
- cualquier operación que borre o reescriba datos del histórico, o una migración que no sea aditiva;
- las tareas marcadas «Pendiente (responsable)» en oportunidades, y cambiar estas reglas o AGENTS.md.

Si algo falla en producción, operacion revierte primero a la imagen anterior y después avisa.

## Entrega de cada agente al maestro

```
Resumen para el maestro
- Tarea / issue: #N (ID)
- Rama y PR: <rama> · #M (o «sin PR»: motivo)
- Qué cambia y por qué: 2–3 líneas, en lenguaje de usuario
- Pruebas: qué se ejecutó y resultado (la de regresión, ¿fallaba antes?)
- Cifras: antes → después (si aplica)
- Pendiente / necesito de otra zona: …
```

## Dónde trabaja el equipo

**Desde el 9/12/2026 el equipo vive en la Raspberry** (decisión del director): usuario `equipo`, copia propia en
`/home/equipo/Dbus_Position` y sesión de control remoto «gipuzkoa mugituz» (servicio `claude-remoto`), para que el
director la use desde el móvil o el navegador sin el PC encendido. La copia que corre en producción es otra
(`/home/as/Dbus_Position`) y el usuario `equipo` no puede tocarla.

- **Sin sudo ni Docker**: el usuario `equipo` no puede afectar a producción. Todo lo que ejecuta tiene un tope de
  4 GB de memoria y 2 núcleos (`user-1002.slice`), para no frenar la app.
- **Pruebas**: la CI de GitHub es la ejecución de referencia. La comprobación «falla antes del arreglo»: la prueba que falla antes se demuestra con una rama `<agente>/prueba-<tema>` sacada del main actual con **solo** las pruebas nuevas o cambiadas: el workflow «Falla antes del arreglo» sale **en verde** si cada una falla (aserción, o import de algo que aún no existe) y en rojo si alguna pasa o falla por otra causa; se enlaza esa ejecución en el PR y se borra la rama.
  **Antes de cada push**, `sh .claude/equipo/verificar-local.sh` (unos 15 s): errores estáticos, la batería entera
  salvo PostgreSQL, el mínimo de pruebas, bandit y que los tests no ensucian el árbol. El hook pre-push lo ejecuta
  solo con cada commit que se sube (activo en la Raspberry con `core.hooksPath`; las ramas `*/prueba-*` se saltan)
  y no se salta (`--no-verify` está denegado, aunque la regla no cubre todas las variantes): un commit que no pasa
  aquí no se sube. El hook verifica el último commit de cada rama con el script de la copia desde la que se sube.
  La CI de las ramas normales corre solo en el PR (y en main). `sh .claude/equipo/pruebas.sh` solo sirve donde haya
  Docker (el PC del director).
- **Ficheros temporales**: en el scratchpad compartido, siempre con el prefijo del agente (`backend-pr.md`,
  `operacion-…`): dos agentes en paralelo se pisaban los ficheros.
- **Diagnóstico de producción**: `ssh -i ~/.ssh/id_ed25519_produccion as@10.8.0.1` ejecuta una lista fija de lecturas
  (estado y memoria de los contenedores, registro del análisis, métricas y OOM del kernel; decisión del director,
  10/12/2026). No da consola ni permite cambiar nada.
- **Producción**: la despliega el guion nocturno (paso 5 del ciclo); `equipo` solo puede pedir con sudo `estado` y
  `revertir`, nada más. Leer la base de producción sigue **sin ser posible desde la Raspberry** hasta tener el
  script de la base de experimentos (#91): el maestro lo anota como pendiente y avisa al director.
- **Experimentos**: permitidos en la Raspberry con esos topes y solo con lectura de datos (decisión del director,
  9/12/2026), nunca en la copia de producción.
- **GitHub**: `gh` con la sesión del director. Nunca la credencial de git a mano.
- **PC del director** (Windows, si está encendido): `gh` en `"/c/Program Files/GitHub CLI/gh.exe"`, Docker para
  `pruebas.sh` y acceso a producción con `ssh as@10.8.0.1`.
- **Uso**: cada agente trabaja lo justo para su tarea. `python3 .claude/equipo/uso.py medir` da el uso de las
  ventanas de 5 h y semanal: «ahorro» (≥ 90 % en cualquiera) solo termina lo empezado; «pausa» (≥ 98 %) bloquea
  el Agent y deja en el crontab de `equipo` la reanudación del maestro 5 min después del reinicio (decisión del
  director, 9/12/2026). Estado fuera del repositorio, en `~/.local/state/gipuzkoa-equipo/`. El maestro relanzado es una sesión nueva
  (`claude -p`) que puede coincidir con la sesión remota del director; una pausa vencida 15 min deja de bloquear.

Comandos: `/avanzar` (el maestro elige y lanza el siguiente trabajo), `/tarea`, `/revisar`, `/estado`, `/desplegar`.
