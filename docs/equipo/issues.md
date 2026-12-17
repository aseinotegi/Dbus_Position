# Cómo llevamos los issues

Los issues de GitHub son el libro de instrucciones del proyecto: ahí quedan las órdenes del director, las tareas del
equipo, las decisiones y cómo se cumplieron. Esta guía la mantiene el maestro; el **archivero** (`.claude/agents/archivero.md`) la aplica y propone cambios.

## Tipos
- **Orden de la dirección**: etiqueta `direccion`, cuerpo firmado «— dirección general». La escribe el director; el
  maestro acusa recibo, dice desde cuándo se aplica y contesta allí al cumplirla. Solo se cierra cuando está cumplida
  o el director la da por sustituida.
- **Tarea del equipo**: la abre el maestro (o un agente con su permiso) para un trabajo concreto.
- **Propuesta**: etiqueta `propuesta`. Una idea que aún no es tarea.
- **Fallo**: etiqueta `bug`, con cómo reproducirlo.

## Forma de una tarea
1. **Problema**, en lenguaje de usuario.
2. **Criterio de aceptación**, comprobable (una prueba, una cifra, una captura).
3. **Dueño**: etiqueta `zona:<agente>`.
4. **ID** si forma parte de un plan (A1, Qxx…) y **dependencias** con su número.
5. Si sustituye o amplía otro issue, lo enlaza y el otro se cierra o se recorta.

## Estados (etiquetas)
`en-curso` (alguien trabaja en ello), `bloqueado` (espera a otro issue), `espera-director` (espera una decisión del
director). Sin etiqueta de estado: en cola.

## Cerrar
Cada cierre lleva un comentario con el motivo y la evidencia:
- **hecho** (`completed`): el PR, el commit o la versión;
- **sustituido o repetido** (`not_planned`): el issue que lo cubre;
- **recortado**: si solo una parte sigue viva, se retoca el título y se explica qué queda.

Un PR que resuelve un issue lleva `Closes #N`; si solo es una parte, «Parte de #N».

## Repaso
El archivero repasa los abiertos al empezar la jornada del maestro o cuando él lo pide, y revisa cada issue nuevo.
Busca los hechos sin cerrar, los sustituidos, los parcialmente obsoletos, los parados (`en-curso` sin actividad en
3 días, cualquiera sin actividad en 14) y los mal etiquetados.
