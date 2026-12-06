# Operación de los controles de calidad

## CI y protección de main

`.github/workflows/calidad.yml` se ejecuta en cada push y pull request. El trabajo final
**Calidad obligatoria** solo pasa si pasan pruebas/PostgreSQL, seguridad e imagen amd64/arm64. No usar
`pull_request_target` para ejecutar código de contribuciones. Los permisos del workflow son de lectura.

La protección de la rama se configura en GitHub, no por el mero hecho de añadir YAML: requerir pull
request, el check **Calidad obligatoria**, rama actualizada y resolución de conversaciones; impedir
force-push y borrado. No exigir un segundo revisor mientras solo haya un mantenedor, pero añadir
revisión independiente cuando exista equipo. Verificar la regla después de activarla.

Ejecutar la misma batería local en Python 3.12:

```bash
python -m pip install -r requirements-dev.txt
# TEST_DATABASE_URL identifica una BD aislada cuyo nombre empieza por test_. Nunca la de la Raspberry.
python -m coverage run --branch --source=plataforma,operadores -m tests.verificar
python -m coverage json
python -m tests.cobertura
```

Se publican las coberturas en los artefactos de Actions. El umbral inicial procede de la revisión:
50,24 % de líneas y 45,53 % de ramas. No es un requisito legal ni una demostración suficiente de calidad.

## Cambio de permisos sin perder históricos

1. Conservar la imagen anterior, revisión del código y una copia verificada. No borrar el volumen.
2. Ejecutar `python plataforma/despliegue/configurar.py` en la nueva revisión: mantiene `.env` y genera
   `.secretos/postgres/` con un secreto por rol. No necesita instalar las dependencias de la aplicación.
3. Construir la imagen validada. Ejecutar `docker compose run --rm preparar-bd` antes de recrear servicios.
   Los permisos se aplican transaccionalmente. Un fallo no deja una configuración parcial.
4. Recrear consumidores con el Compose de esa revisión. El rol `lector` solo consulta; cada
   `ingesta_<operador>` tiene SELECT/INSERT/UPDATE en su esquema, sin DELETE, DDL ni acceso a otros.
   Solo preparación/migración conservan la credencial administrativa.
5. `copias` puede leer y crear una BD temporal para verificar restauraciones, pero no es superusuario.
   Las copias omiten ACL: después de restaurar, `preparar-bd` reconstruye los permisos declarados.
6. Verificar lecturas, nuevas inserciones, permisos negativos y una copia con el nuevo rol. Mantener
   registrado qué revisión e imagen corre realmente en cada servicio.

`.secretos` debe pertenecer al usuario de despliegue (habitualmente UID 1000). Si cambia APP_UID, ajustar
la propiedad para que ese UID pueda leer sus secretos montados. No rotar automáticamente las contraseñas
ya existentes; una rotación implica actualizar roles y recrear los consumidores de forma coordinada.

No se han modificado columnas ni eliminado datos. Volver a código anterior requiere conservar los
secretos y el Compose correspondiente; no deshacer permisos ni restaurar una copia sobre el histórico
actual por rutina. Para cambios futuros de tablas, Q07 exige migraciones evolutivas antes de desplegar.

## Buzón de capturas

`datos/operadores/<servicio>/red/pendientes/` conserva respuestas recibidas con feed, instante UTC,
checksum y cuerpo original. Se escribe a fichero temporal, se sincroniza y se publica mediante rename.
Solo se borra la captura pendiente después de guardar los datos y registrar la consulta.

El recolector recupera pendientes al arrancar, al consultar su fuente y periódicamente, incluidas
fuentes retiradas del catálogo. La recepción original se mantiene para deduplicar reintentos. Una
captura corrupta o un formato inválido pasa a `pendientes/cuarentena/` con su motivo: no se descarta.
El estado y la salud indican cola atrasada y cuarentena. Revisar y corregir el parser antes de mover
manualmente una captura validada desde cuarentena a su carpeta original para reintentarla.

Cada captura en cuarentena lleva su **origen**:

- `fuente`: lo publicado ni siquiera es un protobuf decodificable (Euskotren, 1/12/2026 a medianoche: cabecera
  válida seguida de ceros). No hay nada que corregir en el lector. Se conserva y se informa en el resumen diario
  («N ficheros inválidos publicados por la fuente»), pero **no** pone el recolector en rojo.
- `revisar`: todo lo demás (checksum roto, un protobuf válido que el lector no entiende…). Pone la salud en rojo
  hasta que alguien lo revise.

Revisar, dentro del contenedor del recolector afectado:

```
docker compose exec euskotren python -m plataforma buzon                     # lista cuarentena con su origen
docker compose exec euskotren python -m plataforma buzon --revisar <captura>... --nota "qué se comprobó"
```

La captura y su nota pasan a `pendientes/revisadas/`; nunca se borran. Las capturas anteriores a guardar el origen
se clasifican al leerlas.

Garantía acotada: protege **respuestas recibidas y escritas al buzón**. No recupera lo que la fuente
publicó mientras el equipo estaba apagado o sin conectividad. El recolector sigue necesitando conectar
a PostgreSQL y adquirir su exclusión al arrancar; no es un sistema de ingestión completamente autónomo
durante una caída prolongada de la base. No se hace replay automático del archivo bruto anterior a esta
versión: requeriría reconstruir metadatos de recepción y comprobar su orden e idempotencia.

## Copias externas: preparadas, todavía inactivas

El propietario confirmó el 01/12/2026 que todavía no existe destino. El perfil **copias-externas** está
desactivado por defecto. No afirmar que hay respaldo externo hasta verificar una copia y restaurarla.

Cuando exista un destino S3 compatible u otro servidor:

1. Crear `.secretos/copias-externas.env` a partir de `plataforma/despliegue/copias/externas.env.example`.
2. Guardar una contraseña robusta de cifrado en `.secretos/restic_password`, permisos 600. Guardar una
   copia de esa clave fuera de la Raspberry: sin ella los snapshots cifrados no se pueden recuperar.
3. Inicializar explícitamente el destino correcto:
   `docker compose --profile copias-externas run --rm --no-deps --entrypoint restic copias-externas init`.
4. Tras una copia PostgreSQL verificada, ejecutar
   `docker compose --profile copias-externas run --rm --no-deps copias-externas ahora`.
5. Verificar snapshot y restauración en otra carpeta/equipo antes de activar
   `docker compose --profile copias-externas up -d copias-externas`.

Restic cifra y copia el árbol de datos —dumps, originales, GTFS y pendientes— y la configuración/secretos
PostgreSQL montados en `/config`. No copia físicamente el volumen activo de PostgreSQL: la recuperación
usa el dump verificado. El servicio requiere una copia local válida de menos de 26 h y comprueba la
integridad estructural del repositorio. `restic check` no sustituye a leer todos los datos ni a restaurar.

El resultado queda separado en `datos/copias/externa.json`; el vigilante avisa de fallo o caducidad si
está configurado. No hay borrado automático de snapshots. Definir retención, presupuesto y verificaciones
completas antes de añadir `forget/prune`. SFTP requiere montar clave SSH y known_hosts verificado mediante
un override privado; no desactivar la comprobación de host ni guardar claves en el repositorio.

## Vigilancia del feed GTFS-RT publicado

`FEEDS_PUBLICADOS` (servicio `vigilante`) lista `nombre=URL` de cada `estado.json`; por defecto, el del mapa de
Dbus. Alertas: `feed:<nombre>:caido` (no responde), `:parado` (más de 3 min sin avanzar), `:invalido` (algún
error de validación, con su código) y `:cobertura` (aviso: menos de `FEED_COBERTURA_MIN`, 75 %, de los buses en
ruta, solo con 10 o más). Como el resto, se avisa al persistir dos revisiones y se recuerda cada 6 h.

Para revisarlo a mano: `curl http://<IP>:8002/gtfs-rt/estado.json`. La validación no sustituye al validador de
MobilityData, que sigue pendiente (Q02).

## Fondo de mapa propio

El servicio `fondo-mapa` (imagen de Planetiler fijada por digest) regenera cada semana
`${DATOS}/fondo/gipuzkoa.pmtiles` desde el extracto de Geofabrik del País Vasco, recortado a Gipuzkoa. Descarga solo
datos públicos (Geofabrik, Natural Earth, polígonos de agua de OSM) a `${DATOS}/fondo/fuentes`; no usa la base de
datos. Escribe a un temporal y lo sustituye de golpe; si falla, se conserva el anterior. Salud: el fichero tiene menos
de 9 días.

Regenerar a mano: `docker compose run --rm fondo-mapa ahora`. El mapa lo sirve por trozos en `/fondo/gipuzkoa.pmtiles`
(montado de solo lectura en `dbus-mapa`); sin fichero, el frontal usa OpenFreeMap.

## Acceso público por https (Cloudflare Tunnel)

El mapa se publica con un **túnel propio del proyecto** (servicio `tunel`, perfil `tunel`), no con los de otros
proyectos de la Raspberry: así no depende de que estos sigan en marcha. El túnel solo sale hacia Cloudflare (no abre
puertos) y solo llega a `dbus-mapa`. Sin https el navegador no da la ubicación, y la app se basa en ella.

Alta (una vez, en el panel de Cloudflare con la cuenta del dominio):

1. Zero Trust → Networks → Tunnels → *Create a tunnel* → Cloudflared → nombre `gipuzkoa-tiempo-real`.
2. Copiar el token del comando que propone (lo que va tras `--token`). No instalar el conector que sugiere.
3. *Public hostname*: el subdominio elegido → servicio `HTTP` → `dbus-mapa:8080` (puerto interno del contenedor).
4. En la Raspberry, sin que el token pase por la terminal ni por el historial:

   ```sh
   cd ~/Dbus_Position
   install -m 600 /dev/null .secretos/cloudflared_token
   nano .secretos/cloudflared_token          # pegar el token, guardar
   grep -q '^COMPOSE_PROFILES=' .env || echo 'COMPOSE_PROFILES=tunel' >> .env
   docker compose up -d tunel && docker compose ps tunel
   ```

En marcha desde el 3/12/2026 en `https://transporte.andersein.com` (subdominio de prueba), **sin Cloudflare
Access**: cualquiera con la dirección ve el mapa. Para restringirlo: Zero Trust → Access → Applications → Self-hosted
con ese dominio y una política *Allow* por correo.

Comprobación: `curl -sI https://<subdominio>/salud` da 200 y `docker compose ps tunel` sale *healthy* (la sonda es
`cloudflared tunnel ready`). Retirada: `docker compose stop tunel` y quitar `tunel` de `COMPOSE_PROFILES`; el mapa
sigue en la red local. Cambio de token: sustituir el fichero y `docker compose restart tunel`.

Límites (detrás del túnel, por IP real de `CF-Connecting-IP`): 600 peticiones/min con ráfaga de 300 (abrir el mapa
son ~30–60 con el fondo), 20/min para `/api/plan/planificar` y 48 a la vez en total. Al pasarse, 429 con
`Retry-After`; con todo ocupado, 503. Limitación: en la red local un cliente podría falsear `CF-Connecting-IP` y
eludir su límite; el mapa no publica nada que no sea de datos abiertos.

## Límites de memoria (cgroups) en la Raspberry

Raspberry Pi OS arranca con `cgroup_disable=memory` y Docker descartaba todos los `mem_limit`. Desde el 6/12/2026
`/boot/firmware/cmdline.txt` termina en `cgroup_enable=memory cgroup_memory=1` (una sola línea; copia previa en
`/boot/firmware/cmdline.txt.antes-cgroup-20261206`). Tras el reinicio hay que **recrear** los contenedores
(`docker compose up -d --force-recreate --no-build`): los límites solo se aplican al crearlos. Comprobación:
`cat /sys/fs/cgroup/cgroup.controllers` incluye `memory`, `docker info` sin avisos y `docker stats` muestra el límite
de cada servicio. Reversión: restaurar la copia de `cmdline.txt` y reiniciar.

## Pendientes de infraestructura

Los límites de memoria requieren corregir el soporte del host y comprobar `docker info` después del
cambio. No basta el YAML ni se debe reiniciar la Raspberry sin planificar la interrupción de captura.
RPO/RTO, pérdida del disco/equipo y restauración completa siguen abiertos en Q06/Q09.
