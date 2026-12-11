---
description: Prepara para el director lo que hay listo para desplegar, consulta el último despliegue o lo revierte.
argument-hint: "[revertir]"
---

Petición: $ARGUMENTS

Desde el 11/12/2026 despliega el director cuando decide (decisión del director), lanzando el servicio desacoplado de
su sesión: `ssh as@10.8.0.1 sudo systemctl start --no-block mugituz-despliegue.service` (nunca el guion directamente
por SSH: un corte o un Ctrl-C lo dejaría a medias). Lo sigue con
`ssh as@10.8.0.1 journalctl -u mugituz-despliegue -f`. El temporizador automático de las 04:00 está desactivado.

1. Sin argumento: `sudo -u as /usr/local/sbin/mugituz-despliegue estado` y resume para el director qué versión está
   en producción, qué hay en main desde entonces (commits y versiones del CHANGELOG) y si cambia la configuración de
   Docker (entonces le hará falta `aprobar` antes). Di también si **hoy ya hubo un intento** (`ultimo.fecha` es
   hoy: no desplegará hasta mañana) o si main sigue en una revisión revertida (no desplegará hasta un arreglo). Le
   das la orden exacta para desplegar y le recuerdas que después `estado` dice qué hizo.
2. Si el último resultado no es `desplegado`, lanza a `operacion` para abrir el issue con los problemas.
3. Con `revertir`: solo si producción está fallando. Lanza a `operacion` para que ejecute
   `sudo -u as /usr/local/sbin/mugituz-despliegue revertir`, verifique y avise.
