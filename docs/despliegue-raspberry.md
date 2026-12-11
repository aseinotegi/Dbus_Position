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

**Estado actual (decisión del director, 11/12/2026): el temporizador `mugituz-despliegue.timer` está instalado pero
desactivado.** Por ahora despliega el director a mano, cuando toca, lanzando el mismo servicio que usaría el
temporizador, desacoplado de la sesión:
`ssh -t as@10.8.0.1 sudo systemctl start --no-block mugituz-despliegue.service` (`-t` solo para que `sudo` pueda
pedir la contraseña; `--no-block` vuelve enseguida y el despliegue sigue en systemd). Se sigue con
`ssh as@10.8.0.1 journalctl -u mugituz-despliegue -f` o, al terminar, con
`ssh as@10.8.0.1 /usr/local/sbin/mugituz-despliegue estado`. Es el mismo guion, con los mismos controles y la misma
vuelta atrás automática que se describen abajo. **No se ejecuta el guion directamente por SSH**
(`ssh as@10.8.0.1 /usr/local/sbin/mugituz-despliegue nocturno`): si se corta la conexión o se pulsa Ctrl-C, el
proceso muere por SIGHUP o SIGINT y solo SIGTERM se convierte en vuelta atrás, así que el despliegue quedaría a
medias. Si algo lo dejara «en curso», `/usr/local/sbin/mugituz-despliegue revertir` (como `as`) o el siguiente
`nocturno` vuelven primero a lo de antes. Si cambia la configuración de Docker, antes hay que aprobarla como `as`
con `/usr/local/sbin/mugituz-despliegue aprobar`. El guion admite un intento por día natural (aunque ese intento se
haya revertido) y no repite una revisión revertida hasta que llegue a main un arreglo; si no hace nada, lo deja dicho
en el registro (`journalctl`), y lo que hizo se ve con `estado`. Para pasar al despliegue automático:
`sudo systemctl enable --now mugituz-despliegue.timer`. La recuperación al arrancar
(`mugituz-despliegue-arranque.service`) sigue activa: solo actúa si un despliegue quedó a medias.

Con el temporizador activo, producción se actualiza **sola cada noche a las 04:00**, después de la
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
   (los de salud lenta, como `fondo-mapa`, basta con que estén arrancando); `preparar-bd` terminado con código 0; 8001 `/salud`, 8002 `/salud`, 8003 `/` y 8004 `/api/v1/estado` con 2xx;
   y, 2 minutos después, sin reinicios.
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
