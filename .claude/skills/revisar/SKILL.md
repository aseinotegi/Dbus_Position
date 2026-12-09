---
description: Lanza al revisor sobre un PR y aplica su resultado (APROBADO o BLOQUEADO).
argument-hint: "<número de PR>"
---

PR: $ARGUMENTS

1. Lee el PR (`gh pr view $ARGUMENTS --json title,body,headRefName,labels,files`) y averigua su agente dueño por la
   etiqueta `zona:*` o el prefijo de la rama (`<agente>/<tema>`).
2. Lanza el agente `revisor` con: número de PR, rama, agente dueño, issue que cierra y, en modelos, el veredicto
   del evaluador.
3. Si responde BLOQUEADO: etiqueta `bloqueado` y devuelve los motivos al dueño (mismo agente, misma rama).
   Si responde APROBADO: sigue el paso 4 del ciclo de CLAUDE.md.
