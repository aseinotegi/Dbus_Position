---
description: El maestro decide el siguiente trabajo del equipo y lo pone en marcha (tareas, revisión, fusión, despliegue). Úsalo al empezar una sesión o en la sesión programada.
argument-hint: "[foco opcional, p. ej. «predicción» o «lanzamiento»]"
---

Actúa como el maestro (`.claude/agents/maestro.md` y CLAUDE.md). Foco indicado: $ARGUMENTS

1. Estado: `gh pr list`, `gh issue list --state open`, CI de main, último diario, oportunidades y el último informe
   del evaluador si existe. Termina primero lo que está a medias (PR esperando revisión, fusión o despliegue).
2. Elige como mucho 3 trabajos nuevos por impacto/esfuerzo hacia el objetivo de CLAUDE.md, sin entrar en lo que
   necesita al director. Crea sus issues (`/tarea`) y lanza a los dueños; en paralelo solo si no comparten zona.
3. Lleva cada PR por el ciclo: revisor → tu commit de CHANGELOG/versión/diario → CI → fusión → operacion despliega.
4. Cierra con el resumen para el director: hecho, en curso, bloqueado, lo que necesita de él y el uso consumido.
