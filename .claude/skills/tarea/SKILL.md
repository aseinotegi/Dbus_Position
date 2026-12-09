---
description: Convierte una decisión en un issue de GitHub con criterio de aceptación, zona y dueño, y lo asigna al agente.
argument-hint: "<descripción de la tarea>"
---

Actúa como el maestro. Tarea: $ARGUMENTS

1. Busca contexto (oportunidades, diario, calidad, código) y un ID existente (Qxx, Ax, Bx, 1h…). No dupliques un
   issue abierto.
2. Decide el dueño con `python .claude/equipo/zonas.py dueno <rutas>`. Si toca dos zonas, crea dos issues y fija el
   orden con «Depende de #N».
3. Crea el issue con `gh issue create`, etiquetas `zona:<agente>` y `en-curso` (créalas con `gh label create` si
   faltan), y este cuerpo:
   ```
   ## Problema
   ## Criterio de aceptación   (medible; cómo se comprobará)
   ## Zona y dueño
   ## Referencias   (ID, diario, ficheros de partida)
   ## Dependencias
   ```
4. Si el usuario no ha pedido esperar, lanza al dueño con el Agent y una tarea autocontenida.
