---
description: Despliega una versión ya fusionada en main con el agente operacion (copia verificada, imagen de reversión, verificación y etiqueta).
argument-hint: "<versión, p. ej. 0.68.0>"
---

Versión: $ARGUMENTS

1. Comprueba que esa versión es la primera entrada del CHANGELOG de main y que la CI de main está en verde.
2. Lanza el agente `operacion` con la versión, los PR incluidos desde la última etiqueta y los servicios afectados.
3. Si es un cambio de esquema no aditivo, de exposición pública o de credenciales, para y pregunta al director.
4. Con su resultado, anota la verificación para el diario del siguiente PR y cierra los issues desplegados.
