# Operación con Docker y Raspberry Pi

Usar un sistema de 64 bits, Docker Compose y almacenamiento persistente.
La arquitectura ahora incluye PostgreSQL, API y 13 recolectores; las antiguas estimaciones de memoria
del mapa aislado ya no representan este despliegue. Medir el consumo real con `docker stats`.
Las imágenes están preparadas para amd64/arm64. El 27/11/2026 se verificó el despliegue en una Raspberry
ARM64 con Debian 12 y Docker Compose 5.0.2: PostgreSQL, backend y los 13 recolectores saludables,
93 fuentes cubiertas, rutas HTTP accesibles y nuevas posiciones persistidas tras el arranque.
También se verificó la restauración de 57.491 registros y la presencia de sus 21 versiones GTFS.
El respaldo multimodal y el mapa sintético se probaron y quedaron desactivados normalmente.

En esa máquina el kernel no tenía habilitado el controlador de memoria de cgroups: Docker ignoraba
`mem_limit` y mostraba `0B / 0B` en sus estadísticas de memoria. Esto no impedía la captura, pero los
límites no estaban siendo aplicados. Corregirlo requiere revisar la configuración de arranque del
sistema y planificar un reinicio; no se hizo durante el despliegue para no interrumpir otras aplicaciones.

## Descargar el código sin desplegar

En una Raspberry que todavía no tenga el repositorio:

```bash
git clone https://github.com/aseinotegi/Dbus_Position.git
cd Dbus_Position
```

Si ya existe, desde su carpeta: `git pull --ff-only origin main`.
Estos pasos solo actualizan el código; los contenedores se arrancan en el paso siguiente.
La configuración `.env` y los datos no viajan en Git: se conservan o preparan en la propia Raspberry.

## Arranque nuevo

```bash
python3 plataforma/despliegue/configurar.py
docker compose up -d --build
docker compose ps
```

Si se actualiza una instalación anterior, seguir primero la
[migración](arquitectura.md#migración-del-despliegue-anterior).
En Linux se pueden ajustar `APP_UID` y `APP_GID` al usuario del disco.
La imagen PostgreSQL gestiona su propio usuario y volumen.

`API_HOST=127.0.0.1` limita la API al equipo. Para una red local, definir expresamente
la dirección de escucha requerida. `CORS_ORIGINS` permitirá los orígenes del futuro frontend.
PostgreSQL no publica su puerto al anfitrión.

## Seguimiento

```bash
docker compose ps
docker compose logs -f renfe
docker compose exec renfe python -m plataforma recopilar --estado
docker compose exec dbus python -m plataforma cobertura --indice datos/red/data-index.json
curl http://localhost:8000/salud
curl http://localhost:8000/api/v1/servicios
```

`preparar-bd` debe aparecer terminado con código 0. Los servidores y recolectores deben estar saludables.
La comprobación de cobertura usa el índice descargado por el contenedor. Para revisar el índice actual
de internet, omitir `--indice`.

## Despliegue nocturno

Desde el 11/12/2026 (decisión del director), producción se actualiza **sola cada noche a las 04:00**, después de la
copia verificada de las 03:30, y **como mucho una vez al día**. Lo hace el guion
[`plataforma/despliegue/nocturno/mugituz_despliegue.py`](../plataforma/despliegue/nocturno/mugituz_despliegue.py),
instalado como `/usr/local/sbin/mugituz-despliegue` y lanzado por `mugituz-despliegue.timer` con el usuario de sistema
`despliegue`, que solo puede ejecutarlo como `as` con órdenes fijas (`/etc/sudoers.d/020_mugituz-despliegue`).

Cada noche, el guion:
1. Si el intento anterior quedó «en curso» (se cortó la luz, systemd lo mató), vuelve primero a lo de antes y avisa.
   No hace nada si producción ya está en lo último de main, si ya hubo un intento ese día o si main sigue en una
   revisión que se revirtió.
2. Se niega (y avisa) si la copia de producción tiene cambios sin guardar, si producción no es un antecesor de main,
   si «Calidad obligatoria» no está en verde en GitHub, si producción ya no estaba sana o si no hay una copia
   verificada de menos de 20 h (antes intenta `copias ahora`). **Si cambia la configuración de Docker** (Compose,
   `recolector.yml`, Dockerfile, `.dockerignore` o el propio guion), que se ejecuta con los privilegios de `as`,
   no despliega hasta que el director lo revise y lo apruebe como `as`:
   `/usr/local/sbin/mugituz-despliegue aprobar` (vale solo para la revisión de main de ese momento).
3. Guarda la revisión actual y la imagen exacta de cada servicio en marcha (`transporte-reversion:noche-<commit>-
   <servicio>`, se conservan las de los 5 últimos despliegues) en `/var/lib/mugituz-despliegue/previo.json`.
4. `git merge --ff-only`, `docker compose build` (si falla, vuelve git atrás y no toca los contenedores) y
   `docker compose up -d`.
5. Verifica durante hasta 10 minutos: todos los servicios que estaban en marcha y los nuevos, en marcha y sanos;
   (los de salud lenta, como `fondo-mapa`, basta con que estén arrancando); `preparar-bd` terminado con código 0; 8001 `/salud`, 8002 `/salud`, 8003 `/` y 8004 `/api/v1/estado` con 2xx
   (se reintenta cada 15 s durante hasta otros 10 minutos: la simulación, sana para Docker, tarda en contestar a `/`
   recién arrancada; el motivo de cada fallo, rechazada o tiempo agotado, queda en `registro.log`);
   y ningún reinicio desde que quedan sanos hasta 2 minutos después de contestar (también durante esa espera).
6. Si algo falla, **vuelve solo** a la revisión y a las imágenes guardadas, comprueba que queda sano y avisa al
   móvil (`AVISOS_NTFY`). Si la vuelta atrás tampoco queda sana, aviso urgente y se reintenta cada noche hasta
   conseguirlo. Un SIGTERM a mitad del despliegue (apagado, `systemctl stop`) también provoca la vuelta atrás, y
   una vez empezada, ni SIGTERM ni Ctrl-C la cortan.
7. Tras un corte de luz, `mugituz-despliegue-arranque.service` (2 min después de arrancar) recupera lo que quedara
   a medias; si no hay nada, no hace nada.

Suele terminar antes de las 04:30, cuando empieza el análisis diario de Dbus (`dbus-analisis`); un despliegue
largo que lo recree a esa hora puede cortar ese análisis (Q29 e).

Las migraciones son aditivas (Q07): una reversión deja el esquema nuevo, que el código anterior ignora.

```bash
sudo -u as /usr/local/sbin/mugituz-despliegue estado     # último resultado y reversión guardada (as, equipo, direccion)
sudo -u as /usr/local/sbin/mugituz-despliegue revertir   # volver a antes del último despliegue (as, equipo)
journalctl -u mugituz-despliegue --since today           # registro; también /var/lib/mugituz-despliegue/registro.log
systemctl list-timers mugituz-despliegue.timer
```

Tras una **«reversión fallida»** (aviso URGENTE), el guion reintenta volver a lo de antes en cada arranque y cada
noche. Para arreglarlo a mano, poner como `as` una revisión que funcione (por ejemplo, `git checkout` de una buena y
`docker compose up -d --build`): en cuanto producción esté en otra revisión y sana, el guion lo da por «resuelto a
mano» y no deshace la reparación; si sigue enferma, avisa y no la toca.

Instalar o actualizar el guion (como root, **desde la copia de producción de `as`** con main revisada, nunca desde la
del usuario `equipo`): `cd /home/as/Dbus_Position && sudo sh plataforma/despliegue/nocturno/instalar.sh`. Copia el guion en lugar de enlazarlo: ni `as` ni el equipo
pueden cambiar lo que se ejecuta con sudo sin reinstalar. Para pararlo: `sudo systemctl disable --now
mugituz-despliegue.timer`.

### Despliegue manual de día (solo con el director)

De día no se despliega; un despliegue urgente lo decide el director y lo hace él como `as` (#350, diario de la
0.76.0). El guion no sirve para eso: `nocturno` se niega si ya hubo un intento ese día, y `revertir` solo vuelve a
lo de antes del **último despliegue nocturno**, no de uno manual. Por eso se guarda antes una imagen de reversión
propia. Con `<antes>` = la revisión en producción (`git rev-parse HEAD`):

```bash
cd /home/as/Dbus_Position
git status --porcelain --untracked-files=no        # debe salir vacío; si no, parar
git fetch origin main && git log --oneline HEAD..origin/main | head   # lo que entra
docker tag transporte-app:local transporte-reversion:manual-<antes>    # reversión propia
git merge --ff-only origin/main
docker compose build
docker compose up -d
docker compose ps                                   # todos «healthy» (dbus-mapa tarda hasta 2-3 min)
for u in 8001/salud 8002/salud 8003/ 8004/api/v1/estado; do curl -s -o /dev/null -w "$u %{http_code}\n" http://192.168.1.144:$u; done
```

No hace falta `docker compose run --rm copias ahora` si la copia de las 03:30 está verificada
(`cat datos/copias/ultima.json`: `"ok": true`) y el despliegue no trae migraciones (`git diff --stat
<antes> origin/main -- plataforma/persistencia`); si trae, hacerla antes.

Esa noche el guion ve producción en la revisión puesta a mano: si main no ha avanzado, «Sin novedades»; si ha
avanzado, despliega lo nuevo desde ahí (y solo pide `aprobar` si lo nuevo vuelve a cambiar Compose o Dockerfile).
Tras un despliegue manual, `revertir` contesta «Revertir a mano» y no toca nada.

Volver entero a `<antes>` (lo mismo que haría `revertir_a` del guion):

```bash
cd /home/as/Dbus_Position
git reset --keep <antes>
docker tag transporte-reversion:manual-<antes> transporte-app:local
docker compose up -d --no-build --no-deps --force-recreate \
  $(docker compose config --format json | python3 -c 'import json,sys; print(" ".join(n for n,s in json.load(sys.stdin)["services"].items() if s.get("image")=="transporte-app:local" and s.get("restart") not in (None,"no")))')
```

Después de volver así, si `<antes>` era la revisión del último despliegue nocturno, **no usar `revertir`**: volvería a
la de la noche anterior. Si main cambió Compose desde `<antes>`, el guion no desplegará hasta `aprobar`.

### Plan de movimiento del bus (#350)

`dbus-mapa` sirve el plan de movimiento (el bus avanza seguido y solo para en paradas y semáforos) con
`MAPA_PLAN_DIBUJO=1`, el valor por defecto de Compose; la simulación (8003) va siempre sin plan. Necesita una vez
la lista de semáforos de OpenStreetMap en el volumen del mapa (sin ella, el bus solo espera en paradas):

```bash
docker compose run --rm --no-deps dbus-mapa python -m operadores.dbus.backend.prediccion.semaforos --descargar
```

Tope de memoria (#354): `dbus-mapa` tiene 1,5 GiB (`1536m`) y `dbus-simulacion`, que hereda de él, se queda en
1 GiB. Comprobarlo con `docker stats --no-stream dbus_position-dbus-mapa-1` (columna `LIMIT`: `1.5GiB`). Margen
medido el 17/12 a las 13:28: unos 3,5 GiB en uso entre todos los contenedores de Garaiz y 8,9 GiB disponibles de
15,8. Si a la vez llegaran a su pico el análisis diario (4 GiB), el fondo de mapa (1,56 GiB medido), el
planificador (1 GiB) y el mapa (1,5 GiB), harían falta unos 6,1 GiB más.
Vigilancia: se apaga el plan si `dbus-mapa` pasa del 85 % del tope (unos 1,3 GiB) y sigue subiendo, o en cuanto se
reinicie solo o el kernel lo mate por memoria.

**Apagarlo en un minuto** (el bus vuelve a verse como antes del plan; el mapa se reinicia, 1-2 min sin datos):

```bash
cd /home/as/Dbus_Position
grep -q '^MAPA_PLAN_DIBUJO=' .env && sed -i 's/^MAPA_PLAN_DIBUJO=.*/MAPA_PLAN_DIBUJO=0/' .env || echo 'MAPA_PLAN_DIBUJO=0' >> .env
docker compose up -d --no-deps dbus-mapa
curl -s http://192.168.1.144:8002/api/datos | python3 -c 'import json,sys; print("plan" in json.load(sys.stdin))'   # False
```

`.env` no está en Git: el guion nocturno no lo ve como cambio sin guardar y lo respeta en los siguientes
despliegues. Para encenderlo otra vez, `MAPA_PLAN_DIBUJO=1` y la misma orden.

**Variante W del dibujo (#358).** Con el plan encendido, `dbus-mapa` dibuja con la variante W
(`MAPA_PLAN_V2=W`, el valor por defecto de Compose): casi sin saltos al empezar otro viaje, a cambio de unos 5 m más
de error mediano (decisión del director del 18/12, opción a, con su coste medido con la flota real: unos 73 ms por
`datos()` con 114 buses, como el plan sin W). La simulación (8003) la lleva siempre apagada (`"0"`). Al arrancar,
el registro del mapa dice «Plan v2: W» o «Plan v2: apagado». Es un cambio de Compose: el guion nocturno no lo
despliega sin `aprobar` (paso 2 de arriba).

Qué mirar la mañana siguiente: `docker stats --no-stream dbus_position-dbus-mapa-1` (CPU y memoria, frente a la
medida del día anterior a la misma hora; vigilancia como la del plan: 85 % del tope y subiendo, reinicio u OOM) y
que no haya reinicios (`docker ps`, columna `STATUS`).

**Apagar solo W** (queda el plan de #337; el mapa se reinicia, 1-2 min sin datos):

```bash
cd /home/as/Dbus_Position
grep -q '^MAPA_PLAN_V2=' .env && sed -i 's/^MAPA_PLAN_V2=.*/MAPA_PLAN_V2=0/' .env || echo 'MAPA_PLAN_V2=0' >> .env
docker compose up -d --no-deps dbus-mapa
docker compose logs --since 5m dbus-mapa | grep 'Plan v2'   # «Plan v2: apagado»
```

Para volver a encenderla, `MAPA_PLAN_V2=W` (o quitar la línea de `.env`) y la misma orden. Si lo que falla es el
despliegue entero de esa noche, `sudo -u as /usr/local/sbin/mugituz-despliegue revertir` vuelve a la revisión y a las
imágenes anteriores.

## Planificador

Servicio `planificador` (puerto `PLANIFICADOR_PUERTO`, 8004): construye solo la red multimodal de hoy y de mañana en
`${DATOS}/planificador/red_multimodal/` (y la rehace si algún operador publica un horario nuevo), refresca las horas
previstas cada 30 s y ofrece `/api/v1/lugares` y `/api/v1/planificar` (documentación en `/docs`). El mapa de Dbus lo
usa a través de `/api/plan/…` en su pestaña «Planifica»; un enlace como `http://localhost:8002/?desde=Gros&hasta=Tolosa`
abre el viaje calculado.

```bash
curl "http://localhost:8004/api/v1/estado"                     # redes cargadas y último refresco del tiempo real
curl "http://localhost:8004/api/v1/planificar?desde=Gros&hasta=Tolosa"
```

## Panel y avisos

- **Panel**: `http://localhost:8000/panel` (o el puerto `API_PUERTO`). Estado de cada recolector, último dato,
  posiciones y previsiones por hora en las últimas 48 h, errores, tamaño, copias, disco y alertas activas.
  Desde fuera de casa, por WireGuard y un túnel SSH: `ssh -N -L 8001:localhost:8001 as@10.8.0.1`.
- **Vigilante** (servicio `vigilante`): cada 5 minutos revisa lo mismo que el panel. Considera que un operador
  se ha quedado sin datos cuando lleva 20 minutos sin recibir nada y los días anteriores a esa misma hora sí
  llegaban (de noche no avisa). Avisa si el problema dura dos revisiones seguidas, lo recuerda cada 6 horas y
  avisa al resolverse. También avisa si la última copia falló o tiene más de 26 h y si el disco pasa del 85 %.
  Y si el análisis diario de Dbus lleva más de 26 h sin escribir su fila en `metricas_diarias.jsonl` (o el
  fichero falta o no se lee): el 9 y el 10/12/2026 el kernel lo mató por memoria sin que nada avisara (#106).
  Lo lee de `${DATOS}/operadores/dbus-analisis`, montado en solo lectura; `ANALISIS_DIARIOS` lo configura.
- **Avisos al móvil** con [ntfy](https://ntfy.sh): instalar la app, suscribirse a un tema con un nombre largo e
  imposible de adivinar y ponerlo en `.env` como `AVISOS_NTFY=https://ntfy.sh/<tema>`. Después
  `docker compose up -d vigilante` y `docker compose exec vigilante python -m plataforma vigilar --probar-aviso`.
  Sin `AVISOS_NTFY` las alertas solo quedan en el panel y en `docker compose logs vigilante`.
  Cada día a `AVISOS_RESUMEN_HORA` llega un resumen; si un día no llega, el vigilante no está funcionando.

```bash
docker compose exec vigilante python -m plataforma vigilar --una-vez   # revisión completa en JSON
docker compose logs --tail 50 vigilante
```

## Vigía de contenedores y aviso por correo (#547)

El vigilante de Docker revisa los datos (recolectores, copias, disco) desde dentro de Docker: si Docker, un
contenedor o la web pública se caen, puede no darse cuenta o no poder avisar. El **vigía** corre fuera de Docker, en la
propia Raspberry: `mugituz-vigia.timer` lanza cada 5 minutos, con el usuario `as` (el que ya maneja Docker; no hace
falta root), el guion [`plataforma/despliegue/vigia/mugituz_vigia.py`](../plataforma/despliegue/vigia/mugituz_vigia.py),
instalado como `/usr/local/sbin/mugituz-vigia`. No cambia nada de Docker ni de Compose: solo lee
`docker compose config` y `docker compose ps`.

Comprueba:
- que cada servicio **permanente** de Compose (los que tienen `restart` distinto de «no»; no `preparar-bd` ni
  `migrar`) existe, está en marcha y no está `unhealthy`. «Arrancando» (`starting`) cuenta como fallo si dura dos
  revisiones, salvo en los de salud lenta (comprobación cada 5 min o más: `fondo-mapa`, `copias`);
- que `https://gipuzkoa.garaiz.eus/salud` responde 2xx con `"ok": true` y que la portada responde 2xx con «Garaiz»
  (una página de error de Cloudflare no cuenta como viva).

Reglas, las del vigilante: avisa cuando el fallo sigue en **dos revisiones seguidas** (unos 10 min; un fallo puntual
no avisa), lo **recuerda cada 6 horas** y avisa **al resolverse**. Varios fallos a la vez van en un solo correo. Si el
correo no sale, lo reintenta en la revisión siguiente. Mientras el despliegue nocturno está en marcha
(`ultimo.json` «en curso», de menos de 4 h) no revisa: los contenedores se recrean y el guion ya avisa al móvil.
El estado está en `/var/lib/mugituz-vigia/estado.json`.

**Canal: correo por SMTP** con una contraseña de aplicación, y además al móvil si `.env` tiene `AVISOS_NTFY` (el mismo
tema que el vigilante y el despliegue).

| | SMTP con contraseña de aplicación (elegido) | Reenvío por correo de ntfy (`X-Email`) |
| --- | --- | --- |
| Configuración | Servidor, usuario, contraseña de aplicación y destinatario en un fichero de root | Solo la dirección; sin secreto |
| Independencia | Camino distinto de ntfy: si ntfy.sh cae o limita, el correo llega igual | Si ntfy.sh cae, no llegan ni el móvil ni el correo |
| Límites | Los del proveedor (Gmail, unos 500 correos al día; aquí, pocos al mes) | Los del servicio público: por defecto, unos pocos correos seguidos y uno más por hora para usuarios anónimos, y ntfy.sh puede cambiarlos |
| Entrega | Desde una cuenta propia: llega a la bandeja de entrada | Remitente de ntfy, con más riesgo de acabar en spam; el texto pasa por un tercero |
| Riesgo | La contraseña de aplicación da acceso a todo el correo de esa cuenta: mejor una cuenta solo para avisos (la crea el director) y revocable en cualquier momento | Quien conozca el tema puede leer y enviar avisos |

Se elige SMTP porque es independiente de ntfy y sin límites de terceros que no controlamos; es un poco más de
configuración, una vez. Sus límites: exige la verificación en dos pasos para crear la contraseña de aplicación
(Gmail), el proveedor puede revocarla (cambio de contraseña de la cuenta) y entonces el correo falla
(`estado` lo muestra en `ultimo_envio`, y el móvil sigue avisando); siempre con TLS (465, o STARTTLS en cualquier otro
puerto: sin TLS no manda la contraseña).

**Lo que el vigía no puede ver**: si se apagan la Raspberry, el wifi o la conexión de casa, tampoco puede mandar el
correo. Para eso sigue haciendo falta el vigía externo (más abajo, #313).

**Instalar** (director, una vez; desde la copia de producción con main al día):

```bash
cd /home/as/Dbus_Position && sudo sh plataforma/despliegue/vigia/instalar.sh
sudo nano /etc/mugituz-vigia/vigia.env          # servidor, usuario, contraseña de aplicación y destinatario
sudo /usr/local/sbin/mugituz-vigia probar       # correo de prueba (y aviso al móvil si hay AVISOS_NTFY)
```

`instalar.sh` crea `/etc/mugituz-vigia/vigia.env` desde `vigia.env.ejemplo` si no existe (root, 0600: solo root lo
lee y systemd se lo entrega al servicio con `LoadCredential`, sin que `as` pueda leer el fichero), copia el guion,
instala la regla de sudo `040_mugituz-vigia` (solo `estado`, para `equipo` y `direccion`) y activa el temporizador.
Si la configuración ya está rellena, manda el correo de prueba al terminar. Reinstalar no pisa la configuración.

```bash
sudo -u as /usr/local/sbin/mugituz-vigia estado      # fallos en curso, última revisión y último envío (as, equipo, direccion)
journalctl -u mugituz-vigia --since today            # cada revisión y cada aviso
systemctl list-timers mugituz-vigia.timer
sudo systemctl disable --now mugituz-vigia.timer     # pararlo
```

## Disponibilidad pública y reinicios (#313)

La app debe seguir pública y en marcha durante la valoración de los Premios de Datos Abiertos (hasta mayo de 2027),
alojada en esta Raspberry (Pi 5, `as`, 192.168.1.144).

**Pública, sin Cloudflare Access** (comprobado el 15/12/2026 desde la propia Raspberry, sin credenciales):
`curl -sI https://gipuzkoa.garaiz.eus/` da `HTTP/2 200`, `server: cloudflare`, `cf-cache-status: DYNAMIC`, sin
redirección a `*.cloudflareaccess.com` ni cookie `CF_Authorization`; la página es la app (`<title>Garaiz · …`) y
`/salud` da 200 JSON. Access, el dominio y el túnel solo los cambia el director; si algún día se pusiera Access,
el jurado no podría entrar.

**Qué está configurado para volver solo al encender la Raspberry** (repositorio y `systemctl` el 15/12/2026;
diagnóstico de `as@10.8.0.1`). Es la configuración, no una vuelta comprobada: eso lo dará la prueba de reinicio de
abajo.

| Pieza | Cómo debería volver | Configuración comprobada |
| --- | --- | --- |
| Docker y containerd | `docker.service` y `docker.socket` habilitados (`multi-user.target`) | `systemctl is-enabled`: enabled |
| Postgres, API, recolectores, mapa, simulación, planificador, análisis, vigilante, copias, fondo, túnel | `restart: unless-stopped` (los de la imagen de la app lo heredan de `recolector.yml`) | `docker compose config`; `tests/compose.py` lo exige a todo servicio permanente |
| `preparar-bd`, `migrar` | `restart: "no"`: tareas de una vez; el esquema ya está en el volumen | ídem |
| Despliegue nocturno | `mugituz-despliegue.timer` habilitado (`timers.target`), `Persistent=false`: si estaba apagada a las 04:00 no despliega de día | enabled, próxima 04:00 |
| Despliegue a medias | `mugituz-despliegue-arranque.service` (`multi-user.target`, tras Docker, espera 2 min) recupera solo lo que un apagado dejó a medias | enabled; probado en `test_despliegue_nocturno.py` |
| Acceso del equipo | `wg-quick@wg0` habilitado; la sesión remota es un servicio de usuario de `equipo` con `Linger=yes` | enabled / active |

Último reinicio real: 6/12/2026 (`uptime -s`), para los límites de memoria. Volvieron los 38 contenedores, también
los de otros proyectos (diario de la v0.39.0). El servicio de arranque se instaló después, así que aún no ha pasado
por un reinicio real. La recreación que se hizo entonces solo hacía falta para aplicar los `mem_limit` recién
activados; en un reinicio normal no debería hacer falta tocar nada, pero está **sin comprobar** hasta la prueba
de reinicio.

Lo que puede impedir que vuelva sola:
- `unless-stopped` no levanta un contenedor **parado a mano** (`docker compose stop`) antes del reinicio. Antes de
  apagar, `docker compose ps` debe mostrar todo `Up`. El guion nocturno solo para lo que antes no estaba en marcha.
- Al arrancar, Docker levanta los contenedores a la vez, sin respetar `depends_on`. Los que no encuentran PostgreSQL
  todavía fallan y se espera que Docker los reintente hasta que queden sanos; **sin comprobar** hasta la prueba de
  reinicio, que dará también el tiempo real.
  `dbus-analisis` tarda hasta 30 min en darse por sano (`start_period`), y `fondo-mapa` también es lento.
- Los puertos 8001–8004 se publican en la IP del wifi (`API_HOST`). Si al arrancar el wifi aún no tiene esa IP, o
  tiene otra, Docker no puede crear los contenedores con puertos publicados (también `dbus-mapa`, del que vive la app
  pública) ni el despliegue nocturno recrearlos: **sin comprobar**. Ver «Red: cable y wifi».
- Si se apaga con el botón o con `shutdown -h`, se queda apagada hasta pulsar el botón. Tras un corte de luz debería arrancar
  sola al volver la corriente: es lo que hace la Pi 5 por defecto, pero en esta está **sin comprobar** hasta que el
  director lo mire con `sudo rpi-eeprom-config` o en una prueba real. La conexión a internet de casa no depende de nosotros.

**Prueba de reinicio (la hace el director, con sudo, en una hora tranquila; fuera de 03:15–05:30: copia, despliegue
y análisis)**. La captura se corta unos minutos y ese hueco queda en el histórico.
1. Antes: `cd /home/as/Dbus_Position && docker compose ps` (todo `Up`; `preparar-bd` en `Exited (0)`),
   `systemctl is-enabled docker mugituz-despliegue.timer mugituz-despliegue-arranque.service wg-quick@wg0` y
   `sudo -u as /usr/local/sbin/mugituz-despliegue estado` (sin un despliegue en curso). Apuntar la hora.
2. `sudo reboot`.
3. A los 5 minutos: abrir `https://gipuzkoa.garaiz.eus` con los datos del móvil (desde fuera de casa) y ver buses
   en el mapa; `docker compose ps` (todo `Up`, `healthy` salvo `dbus-analisis` y `fondo-mapa`, que pueden seguir
   en `starting`); `systemctl status mugituz-despliegue-arranque` (terminado con 0, «nada a medias») y
   `systemctl list-timers mugituz-despliegue.timer` (próxima 04:00); en el panel (8001), datos nuevos de todos los
   operadores.
4. Apuntar en #313 o en el diario cuánto tardó la página en volver y la salida de esos comandos: es la evidencia.

**Vigía externo y cifra de disponibilidad.** El vigilante corre dentro de la Raspberry, así que si se cae la
Raspberry, la conexión de casa o el túnel, no avisa. Hace falta alguien que mire la página desde fuera:

| Opción (gratis) | Avisa al móvil | Cifra para la memoria | Qué necesita |
| --- | --- | --- | --- |
| **UptimeRobot** (recomendada) | App propia (push) y correo; comprueba cada 5 min | % de disponibilidad por periodo y página de estado pública | Una cuenta (director). Monitor de palabra clave sobre `https://gipuzkoa.garaiz.eus/` buscando `Garaiz`; comprobar la retención de registros del plan gratuito y exportar cada mes |
| Better Stack (Uptime) | App y correo; cada 3 min | % y página de estado | Una cuenta (director); plan gratuito con pocos monitores |
| GitHub Actions + ntfy | ntfy, al mismo tema que ya usa el vigilante | Un CSV propio con cada comprobación (en una rama aparte) | Sin cuenta nueva: el repositorio es público y sus minutos son gratis. El director pone el tema de ntfy como secreto del repositorio. El cron de GitHub no es puntual (a veces se retrasa o se salta una ejecución), así que da una muestra, no una medición fina |
| Upptime (plantilla sobre GitHub Actions) | Issues y notificaciones de GitHub; ntfy por webhook | % por día, semana y mes y página de estado en GitHub Pages | Un repositorio público nuevo (director); mismas limitaciones del cron |

Propuesta: UptimeRobot para avisar (5 min, app en el móvil del director), y su porcentaje como cifra oficial. La
regla: comprobaciones con 200 y la palabra `Garaiz`, divididas entre todas las del periodo (por ejemplo, del 1/1 al
30/4/2027), con la fecha de inicio y los cortes conocidos (reinicios planificados, cortes de luz) explicados en la
memoria. Si el director no quiere cuentas nuevas, la alternativa es GitHub Actions + ntfy: operacion lo prepara en
un PR (workflow en `.github/`) cuando el director dé de alta el secreto.

## Caché de Cloudflare (#519, propuesta 4)

Las reglas las pone y las quita **el director** en el panel (zona `garaiz.eus` → Caching → Cache Rules). El equipo
no toca Cloudflare. Estado el 22/12/2026: sin reglas propias. Lo que sí guarda Cloudflare (`HIT`) son los módulos y el estilo
con `?v=`, por su extensión; todo lo demás sale `DYNAMIC`, también el fondo, aunque lleva `public, max-age=86400`
(Cloudflare no guarda `.pmtiles` ni JSON sin una regla).

**Principio: el servidor decide cuánto se guarda y la regla solo dice dónde se puede guardar.** Cada regla tiene
una lista cerrada de rutas exactas de `gipuzkoa.garaiz.eus` (nunca `/api/*` ni `grabacion`), «Eligible for cache» y
Edge TTL «Use cache-control header if present, bypass cache if not». Así, con el `no-store` de hoy, la regla no
guarda nada (`cf-cache-status: BYPASS`). Empieza a guardar cuando el servidor manda `Cache-Control` público (#529, PR #533).
En el plan gratuito el TTL fijo del panel no baja de un mínimo de horas, según la documentación de Cloudflare.
Por eso los 5 s del directo los pone el servidor.

| Regla | Expresión | Cuándo ponerla |
| --- | --- | --- |
| Directo | `(http.host eq "gipuzkoa.garaiz.eus" and http.request.uri.path eq "/api/datos")` | Cuando esté en producción #533 (`public, max-age=0, s-maxage=5`) y la app corrija su reloj con la cabecera `Age` (abajo) |
| Fijo | `(http.host eq "gipuzkoa.garaiz.eus" and http.request.uri.path in {"/api/lineas" "/api/rutas" "/api/recorrido" "/api/plan/paradas" "/api/plan/lineas" "/api/plan/estaciones" "/api/plan/vias" "/api/plan/bidegorris"})`, la lista de backend en #533: una hora (las tres primeras con `ETag`, y vías y bidegorris) o hasta la medianoche de Madrid (paradas, líneas y estaciones) | Cuando esté en producción #533 |
| Fondo | `(http.host eq "gipuzkoa.garaiz.eus" and http.request.uri.path eq "/fondo/gipuzkoa.pmtiles")` | Cuando esté en producción #533, que sirve el fichero entero sin `Range` (abajo) |

**Nunca en una regla**: `/api/cercanas`, `/api/plan/planificar`, `/api/plan/lugares` (llevan la ubicación o lo que
busca la persona), `/api/plan/favoritas` (sus favoritos), ni lo que cambia en cada consulta (`/api/parada`,
`/api/plan/parada`, `/api/plan/linea` (lleva las próximas salidas), `/api/plan/tramo`, `/api/plan/bici`, `/api/plan/vehiculos`, `/salud`, `/api/analitica`,
`/gtfs-rt/*`). Añadir un parámetro de ubicación a una ruta de la lista obliga a sacarla antes de la regla.

**Comprobar** (dos veces seguidas; el `HIT` es por centro de datos de Cloudflare). Las cabeceras `no-cache` imitan
lo que manda la app (`fetch` con `cache: 'no-store'`), para ver que Cloudflare las ignora:

```bash
for i in 1 2; do curl -s -o /dev/null -D - -H 'Cache-Control: no-cache' -H 'Pragma: no-cache' \
  https://gipuzkoa.garaiz.eus/api/datos | grep -iE '^HTTP|cf-cache-status|cache-control|^age'; done
for i in 1 2; do curl -s -o /dev/null -D - -H 'Range: bytes=0-16383' \
  https://gipuzkoa.garaiz.eus/fondo/gipuzkoa.pmtiles | grep -iE '^HTTP|cf-cache-status|content-range'; done
curl -s -o /dev/null -D - 'https://gipuzkoa.garaiz.eus/api/cercanas?lat=43.32&lon=-1.98' | grep -i cf-cache-status
```

Lo esperado es la segunda respuesta en `HIT` (directo con `age` ≤ 5; fondo `206`) y `/api/cercanas` en `DYNAMIC`.
Antes de #533, `BYPASS` en lo de la lista: quiere decir que la regla se aplica y que el servidor aún no deja guardar.
Después, abrir la app con los datos del móvil: buses, fondo del mapa y Cerca.

**Deshacer**: desactivar la regla con su interruptor en Cache Rules (o borrarla) y después Caching → Configuration
→ Purge Cache → Custom Purge con la URL (o Purge Everything, que solo cuesta unos segundos de peticiones extra a la
Raspberry). Sin purgar, lo guardado caduca solo: 5 s el directo, como mucho una hora lo fijo y un día el fondo.

**Riesgos y condiciones**
- **Reloj de la app**: el directo guardado llega hasta 5 s viejo y la app pone su hora con `reloj_utc` más lo que ha
  pasado desde que llegó. Sin corregirlo, la edad de las posiciones y el movimiento de los buses irían hasta 5 s
  atrasados. La corrección es sumar la cabecera `Age`, que Cloudflare manda en cada `HIT` (frontend). 5 s, no 10.
- **Errores guardados**: si un 503 «ocupado» o un 429 saliera con `Cache-Control` público, todos los que usan ese
  centro de datos lo verían 5 s. El servidor marca público solo los 200 y los 304 (#533).
- **Fondo sin `Range`**: cuando Cloudflare no tiene el fondo, pide el fichero entero al origen (según su
  documentación; sin comprobar aquí). Hasta #533 el mapa contesta 416 sin `Range` y la regla rompería el fondo; #533 sirve el fichero entero (200,
  unos 22 MB), así que la regla va después de que #533 esté en producción. Tras la
  regeneración semanal, el borde sirve el viejo hasta un día. La biblioteca PMTiles lo nota por la `ETag` y recarga.
  Se puede purgar esa URL.
- **Límites por IP**: un `HIT` no llega a la Raspberry ni gasta el cupo de nadie, así que hay menos 429 para quien
  comparte IP (un colegio, una red móvil). Un `MISS` cuenta para quien lo provocó (`CF-Connecting-IP`). Los límites
  no cambian: siguen protegiendo lo que no se guarda (viajes, Cerca, búsquedas).
- Opcional y gratis: Caching → Tiered Cache → *Smart Tiered Caching*. Así los centros de datos piden primero a uno
  superior y menos peticiones llegan a casa. Se quita con el mismo interruptor.

## Red: cable y wifi (#519, propuesta 5)

Desde el 22/12/2026 la Raspberry tiene **cable** (tarjeta PCIe, 1 Gb/s) y **wifi** a la vez. El cable es la ruta por
defecto (métrica 100) y el wifi queda de reserva (600). La placa de serie (`eth0`) no se usa. Comprobado ese día desde
`equipo`:
- **Salida a internet, también la del túnel**: por el cable. `ip route get` desde la red de Docker sale por el
  cable, y en 20 s de contadores (`/sys/class/net/<interfaz>/statistics/{tx,rx}_bytes`) todo el tráfico iba por el
  cable y el wifi estaba parado, aunque el contenedor del túnel llevaba dos semanas en marcha. Linux elige la salida
  en cada paquete y la Raspberry contesta por cualquier interfaz a la IP de la otra (`rp_filter` y `arp_ignore` a 0).
  Una conexión antigua del túnel no se queda atada al wifi.
- **Acceso local y VPN**: siguen en la IP del wifi. Los puertos 8001–8004 se publican ahí (`API_HOST` en `.env`) y el
  router reenvía WireGuard (UDP 51820) a esa IP. Funcionan mientras el wifi conserve esa IP, aunque los paquetes
  pasen físicamente por el cable.
- **No apagar el wifi** mientras los puertos sigan en su IP. Sin ella, Docker no puede crear `backend`, `dbus-mapa`,
  `dbus-simulacion` ni `planificador`. La app pública se caería y el despliegue nocturno acabaría en «reversión
  fallida».
- **La tarjeta del cable no tiene una MAC propia**: el controlador le pone una al azar en cada arranque
  (`/sys/class/net/<interfaz>/addr_assign_type` = 1). Con DHCP, su IP puede cambiar en cada reinicio y el router
  no puede reservarla hasta fijar la MAC.

Comprobar por dónde va el tráfico (el director, o `equipo` sin sudo): leer `tx_bytes` de las dos interfaces, esperar
10 s y volver a leer. El túnel solo se reinicia si el tráfico siguiera en el wifi, fuera de 03:20–04:40:
`docker compose restart tunel`, después `docker compose ps tunel` (*healthy*) y `curl -sI
https://gipuzkoa.garaiz.eus/salud`. Corta la app pública unos segundos.

**Pasar del todo al cable** (el director, con sudo, en una hora tranquila fuera de 03:15–05:30):
1. Fijar la MAC del cable en NetworkManager: `nmcli con mod "<conexión del cable>" 802-3-ethernet.cloned-mac-address
   <la MAC de ahora>` y `nmcli con up "<conexión del cable>"`. Comprobar tras el próximo reinicio que no cambia.
2. En el router, reservar una IP para esa MAC. **Opción A (recomendada)**: el cable hereda la IP que hoy tiene el
   wifi, y el wifi recibe otra reservada. Así no cambian `.env`, Compose, la regla de WireGuard, los documentos ni
   los marcadores. Se aplica renovando primero el wifi (`nmcli con up "<conexión wifi>"`) y después el cable. **Opción B**:
   IP nueva para el cable. Hace falta cambiar `API_HOST` en `.env` (aprueba el director) y recrear esos cuatro
   servicios (un minuto sin app pública), apuntar el reenvío UDP 51820 a la IP nueva y actualizar los documentos y
   las definiciones de agentes que citan la IP.
3. Justo después: `ip -br addr`, 8001–8004 en la IP nueva, `https://gipuzkoa.garaiz.eus/salud`, la VPN desde fuera y
   `mugituz-despliegue estado`. Si los puertos no responden, `docker compose up -d --force-recreate --no-build
   backend dbus-mapa dbus-simulacion planificador`.
4. Dejar el wifi encendido como reserva: si el cable cae, la salida (y el túnel) pasa sola al wifi.

**Medir si mejora**: repetir el workflow «Prueba de carga» (#526) con los mismos escalones que el 22/12 (20
máquinas, escalones `2,5,10`, 120 s) y, a la vez, `--solo-vigilar` en la Raspberry y la subida por el cable con los
contadores. Hacerlo **antes** de que se desplieguen #533 o las reglas de caché, o no se sabrá qué mejoró. El wifi no
llegó a ser el cuello de botella (40 Mbit/s de media y picos de 77 con 190 personas, sin errores). El límite de unas
200–250 personas es el núcleo del mapa, así que lo esperable es menos variación (peor 5 %) y más margen de subida,
no más personas.
## Prueba de carga (#519)

`plataforma/vigilancia/carga.py` simula personas con la app abierta: la abren como un navegador (página, módulos,
datos de arranque, un recorrido por bus visible y 14 trozos del fondo; unas 140 peticiones y 2,6 MB), piden el
directo cada 15 s y los trenes y bicis cada 30 s y, según su perfil (mezcla por defecto: mapa 25, parada 20, seguir
15, «Ir» 20, Cerca 20), miran una parada, siguen un bus, buscan viajes con orígenes y destinos al azar entre paradas
a más de 1 km o consultan las paradas cercanas. Solo biblioteca estándar; los navegadores reales (`--navegadores`)
necesitan Playwright en un venv aparte y miden cuánto tarda una persona en ver los buses.

**Se para solo** con reglas fijadas antes de empezar: `/salud` mal dos veces seguidas (se mira cada 5 s), más del 5 %
de errores (5xx, tiempo agotado de 30 s o conexión cortada; los 429 aparte) en los últimos 30 s con al menos 50
peticiones, un escalón con el peor 5 % por encima de 10 s, o la ventana 03:20–04:40 (copia y despliegue). No arranca
si la duración prevista la pisa, ni pasa de `--tope` (300). Al terminar, un minuto con un usuario dice si se recupera.

**Límites por IP sin quitarlos.** El mapa cuenta por `CF-Connecting-IP` (`MAPA_CABECERA_IP`). En la red de casa,
`--ip-simulada` pone a cada usuario virtual su dirección de pruebas (198.18.0.0/15, RFC 2544): cada uno tiene su cubo
como una persona real y los 429 que salgan serían los que vería la gente. Desde fuera, Cloudflare escribe la IP de la
máquina, así que el workflow «Prueba de carga» reparte los usuarios en varias máquinas de GitHub (10 por máquina con
la llegada repartida en 60 s quedan por debajo de 600/min y 20 viajes/min por IP).

```bash
# Raspberry sola, desde el usuario equipo (2 núcleos y 4 GB: el generador compite con la app y se mide aparte)
python3 -m plataforma.vigilancia.carga --base http://<raspberry>:8002 --ip-simulada --vigilar-local \
    --escalones 5,10,20,40 --duracion 120 --salida carga.json
# más escalones solo si los anteriores salen sin errores; --sin-apertura aísla el uso continuo, --mezcla ir=1 «Ir»
# Desde fuera: Actions → «Prueba de carga» → Run workflow (máquinas × escalones ≤ 300), o empujar la rama
# operacion/carga-externa; a la vez, en la Raspberry, solo medir recursos:
python3 -m plataforma.vigilancia.carga --solo-vigilar 900 --salida recursos.json
```

`--vigilar-local` lee sin sudo el cgroup de cada contenedor (mapa, simulación, planificador, PostgreSQL, túnel),
localizado por su proceso, y el del usuario que lanza la prueba (`*_frenado` > 0: el tope de 2 núcleos frenó al
generador). Con navegadores, solo si no hay otra tanda de navegador en marcha (lo comprueba). Resultados del 22/12/2026
en #519. Repetirla tras cada mejora con los mismos escalones y comparar la tabla.

## Copias y restauración

La base está en el volumen Docker `postgres-datos`, independiente de `DATOS`.
No ejecutar `docker compose down -v` para una actualización: borraría ese volumen.

El servicio `copias` hace cada día a `COPIAS_HORA` (03:30) un `pg_dump` en `${DATOS}/copias/` y lo
**restaura en una base temporal** para contar sus filas: una copia solo cuenta como buena si se puede
restaurar y no tiene menos filas que la anterior (la recogida nunca borra). El resultado queda en
`copias/ultima.json`, que leen el panel y el vigilante. Se conservan las `COPIAS_CONSERVAR` (7) más recientes,
y las antiguas solo se borran después de una copia verificada. Al arrancar, si no hay ninguna copia de menos de 20 h, hace una.

```bash
docker compose run --rm copias ahora   # copia inmediata, verificada
cat datos/copias/ultima.json
```

Estas copias están en el mismo disco que la base: protegen de un borrado o de una base dañada, no de que
falle el disco. Para eso, copiar de vez en cuando `datos/copias/` a otro equipo (por ejemplo con `rsync` o `scp`).

Restaurar una copia en una base nueva, sin tocar la operativa:

```bash
docker compose exec postgres createdb -U transporte transporte_restauracion
docker compose exec -T postgres pg_restore -U transporte -d transporte_restauracion --no-owner < datos/copias/transporte-AAAAMMDD-HHMM.dump
```

Una copia manual fuera del calendario, sin el servicio:

```bash
docker compose exec postgres pg_dump -U transporte -d transporte -Fc -f /tmp/transporte.dump
docker compose cp postgres:/tmp/transporte.dump ./transporte.dump
```

Guardar también `datos/operadores/`, `datos/respaldo/`, los originales antiguos `datos/red/`,
`datos/historico.sqlite`, las copias de `datos/administracion/` y la configuración local.
Para automatizar copias, usar nombres con fecha y probar la restauración en una base vacía.
Una restauración de prueba, sin tocar la base operativa:

```bash
docker compose cp ./transporte.dump postgres:/tmp/restaurar.dump
docker compose exec postgres createdb -U transporte transporte_restauracion
docker compose exec postgres pg_restore -U transporte -d transporte_restauracion --no-owner /tmp/restaurar.dump
```

## Base de experimentos (#91)

El equipo (usuario `equipo`, sin Docker ni sudo general) experimenta con el histórico en un **PostgreSQL 17 aparte**,
nunca en el de producción: contenedor `mugituz-experimentos`, volumen propio `mugituz-experimentos`, publicado solo en
`127.0.0.1:55432` y fuera del proyecto de Compose. Lo prepara el guion
`plataforma/despliegue/experimentos/mugituz_experimentos.py`, instalado como `/usr/local/sbin/mugituz-experimentos`
y ejecutado como `as` con una regla de sudo de órdenes fijas (`plataforma/despliegue/experimentos/sudoers`).

- **De dónde salen los datos**: solo de la copia verificada de las 03:30 (`copias/ultima.json` con `ok: true`, de
  menos de 26 h y del tamaño anotado). El guion la lee por la entrada de `pg_restore` dentro del contenedor de
  experimentos, anota su huella sha256 y exige que las filas restauradas coincidan con las que contó la verificación.
  No abre ninguna conexión con la base de producción ni lee sus credenciales (del `.env` solo toma `DATOS`).
- **Dos bases**: `exp_completa` (la copia entera; solo el evaluador, rol `lector_evaluacion`) y `exp_investigacion`
  (la misma copia sin los días reservados, en hora de Madrid; roles `lector_investigacion` y `lector_evaluacion`).
  En `exp_investigacion` se quita toda fila de `posiciones`, `previsiones`, `consultas` y `alertas` con cualquiera
  de sus fechas en un día reservado (también una previsión hecha la víspera para llegar ese día), y toda fila de
  cualquier tabla con una columna de **texto** `*_utc` en un día reservado (así guarda `legado_dbus` sus fechas ISO en
  UTC; un texto que no se puede leer como fecha no cuenta). También se vacía el estado operativo
  (`previsiones_actuales`, `estado_recolector`). Si después quedara alguna fila de esos días, la preparación
  falla y se queda la base anterior. `estado` lista las columnas de fecha de otras tablas, que no se filtran.
- **Solo lectura**: los roles solo tienen `SELECT` sobre las tablas, `default_transaction_read_only = on`, 30 min por
  consulta, 2 GB de ficheros temporales y 6 conexiones; nadie más puede conectarse a esas bases ni a `postgres`.
  Aunque un lector quite el modo de solo lectura, no puede borrar, actualizar, crear tablas (tampoco temporales) ni
  objetos grandes: a `PUBLIC` se le quita `EXECUTE` sobre `lo_create`, `lo_from_bytea`, `lowrite` y las demás `lo_*`.
  Eso es lo que comprueban las pruebas; no es una garantía frente a cualquier función de PostgreSQL que escriba fuera
  de las tablas (por ejemplo `NOTIFY` o los bloqueos consultivos, que no dejan nada en disco).
- **Decisiones del director** (14/12/2026): la base va dentro del slice de `equipo`, siempre encendida
  (`--restart unless-stopped`) y se renueva a demanda (`preparar`), sin temporizador. No hace falta fichero de ajustes.
- **Topes**: el contenedor corre dentro de `user-1002.slice` (el slice de `equipo`: 4 GB y 2 núcleos en total, que
  comparte con los agentes) y además con su propio tope de 1 GB y sin swap. La restauración también corre dentro.
  Solo si algún día hiciera falta (por ejemplo, si Docker rechazara el slice), `/etc/mugituz-experimentos.json` de root
  admite únicamente `memoria`, `cpus`, `cgroup` (`null` lo saca del slice) y `puerto`.
- **Coste**: unos 2–3 GB de disco hoy para las dos bases (producción ocupa 1,6 GB con índices y su copia 75 MB), el
  doble durante una renovación, y crece con el histórico (la copia sube unos 4 MB al día). Memoria: hasta 1 GB, unos
  100–150 MB en reposo. `preparar` se niega si con la renovación el disco (el mismo que el de producción) pasaría del
  85 %, el umbral del vigilante; calcula 25 veces la copia por base, o el tamaño de la anterior si es mayor.
- **Cambio de copia**: se construyen `exp_*_nueva` y solo si todo cuadra sustituyen a las anteriores (son copias
  derivadas que se rehacen siempre de la copia verificada; las sesiones abiertas en ellas se cortan). Si algo falla,
  se borran las `_nueva` y se queda la base de antes.

Órdenes (como `equipo`; `direccion` solo puede `estado`):

```bash
printf '2026-12-10\n2026-12-12\n2026-12-13\n' | sudo -u as /usr/local/sbin/mugituz-experimentos reservar  # evaluador
sudo -u as /usr/local/sbin/mugituz-experimentos preparar                 # restaura la última copia verificada
sudo -u as /usr/local/sbin/mugituz-experimentos estado                   # copia, huella, tamaños, contenedor
sudo -u as /usr/local/sbin/mugituz-experimentos conexion-investigacion   # postgresql://lector_investigacion:***@…/exp_investigacion
sudo -u as /usr/local/sbin/mugituz-experimentos conexion-evaluacion      # solo el evaluador: …/exp_completa
sudo -u as /usr/local/sbin/mugituz-experimentos parar                    # libera la memoria; los datos se quedan
sudo -u as /usr/local/sbin/mugituz-experimentos arrancar
```

Los días reservados llegan por la entrada estándar (fechas `AAAA-MM-DD`, no futuras, como mucho 31) y se guardan en
`/var/lib/mugituz-experimentos/reservados.json` (0600, de `as`): ni `estado` ni el registro los muestran. Las claves
de los lectores las crea la primera `preparar`; antes, `conexion-*` responde que la base aún no está preparada. Son los
mismos permisos de Unix para el evaluador y el investigador (los dos son `equipo`): la separación entre
`exp_completa` y `exp_investigacion` la dan los roles de PostgreSQL y las instrucciones de cada agente, no el sistema.
`conexion-*` muestra la cadena con la clave tapada (`postgresql://lector_investigacion:***@127.0.0.1:55432/…`) y
deja la completa, sin mostrarla, en `/var/lib/mugituz-experimentos-conexion/<rol>.url` (de `as`, grupo `equipo`,
0640; la carpeta la crea `instalar.sh`). La clave no se copia en la terminal, en un PR ni en un registro: se lee desde el
programa. El entorno de `verificar-local.sh` ya tiene psycopg:

```bash
sudo -u as /usr/local/sbin/mugituz-experimentos conexion-investigacion     # renueva el fichero; muestra :***@
~/.local/share/gipuzkoa-equipo/venv/bin/python -c "import psycopg; psycopg.connect(open('/var/lib/mugituz-experimentos-conexion/lector_investigacion.url').read().strip())"
```

Instalar o actualizar (como root, **desde la copia de producción de `as`** con main revisada):
`cd /home/as/Dbus_Position && sudo sh plataforma/despliegue/experimentos/instalar.sh`. Copia el guion y valida la
regla con `visudo` antes de activarla; no crea el contenedor (lo crea la primera `preparar`). Para retirarlo:
`sudo rm /etc/sudoers.d/030_mugituz-experimentos`, y como `as`, `docker rm -f mugituz-experimentos` y, solo si se
quiere liberar el disco, `docker volume rm mugituz-experimentos` (no contiene nada que no esté en las copias).

La CI ensaya todo con Docker y PostgreSQL de verdad (`ensayo_ci.py`): restauración desde una copia de `copias.sh`,
días quitados con sus bordes de medianoche, lectores que no pueden borrar, crear tablas ni objetos grandes, el puerto solo en
`127.0.0.1`, y la regla de sudo instalada con usuarios `as`, `equipo` y `direccion`: lo permitido llega al guion y
otra orden, otro argumento, otro usuario de destino o una variable de entorno se deniegan.

## Respaldo y mapa de pruebas

```bash
docker compose --profile respaldo up -d recolector
docker compose stop recolector
docker compose --profile pruebas up -d mapa-test
```

El respaldo guarda aparte; no se fusiona automáticamente con los recolectores normales.
`mapa-test` reproduce una muestra sintética, no escribe en el histórico real ni consulta fuentes de transporte.

## Actualizaciones

```bash
docker compose build backend
docker compose up -d
```

Se reutiliza la misma imagen en todos los servicios. Las migraciones del esquema se aplican antes de
arrancar sus consumidores. Cambiar una contraseña en `.env` no cambia la de una base ya inicializada:
la rotación se debe hacer en PostgreSQL y en los clientes coordinadamente.
