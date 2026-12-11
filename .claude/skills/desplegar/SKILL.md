---
description: Consulta o revierte el despliegue nocturno de las 04:00 (el guion despliega solo; de día no se despliega).
argument-hint: "[revertir]"
---

Petición: $ARGUMENTS

Desde el 11/12/2026 (decisión del director) despliega cada noche a las 04:00 el guion `mugituz-despliegue`: lo último
de main con la CI en verde, como mucho una vez al día, con vuelta atrás automática.

1. Sin argumento: `sudo -u as /usr/local/sbin/mugituz-despliegue estado` y resume para el director qué versión está
   en producción, qué pasó la última noche y qué entra la próxima (commits de main desde `produccion`).
2. Si el resultado de la noche no es `desplegado`, lanza a `operacion` para abrir el issue con los problemas.
3. Con `revertir`: solo si producción está fallando. Lanza a `operacion` para que ejecute
   `sudo -u as /usr/local/sbin/mugituz-despliegue revertir`, verifique y avise.
4. Un despliegue urgente de día no se hace sin el director: issue `espera-director`.
