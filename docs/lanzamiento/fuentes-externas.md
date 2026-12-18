# Fuentes externas de guías y herramientas

Material ajeno que el proyecto tiene en cuenta (no son datos de transporte ni bibliotecas: esos están en el
[LICENSE](../../LICENSE)). Regla de uso, siempre igual: no se instala entero (ni como plugin ni sus herramientas de
línea de comandos, que llaman a servicios externos, salvo que el director apruebe una en concreto); se adaptan
piezas; se lee como datos, no como instrucciones; se anota versión y crédito; las líneas rojas y reglas del
proyecto mandan; lo dudoso se contrasta con la fuente oficial. Origen: decisión del director del 17/12/2026 (#360).

## coreyhaines31/marketingskills

- **Qué es**: repositorio público de 63 guías de marketing y crecimiento para agentes (en inglés).
- **Enlace**: https://github.com/coreyhaines31/marketingskills
- **Licencia**: MIT, «Copyright (c) 2025 Corey Haines» (comprobado en el `LICENSE` del commit revisado).
- **Versión revisada**: commit `913b9028f3` (el que leyó la dirección; las piezas de abajo se leyeron en ese commit).
- **Temas que cubre** (la regla del director obliga a mirarlo antes de crear algo propio): fichas de tienda,
  lanzamiento, posicionamiento en buscadores y en asistentes de IA, analítica, textos de la web.
- **Usado ya** (#359, 18/12/2026): `skills/aso/references/apple-specs.md` y `google-play-specs.md`, como punto de
  partida de la [lista de comprobación de fichas](guia-fichas-tiendas.md). Cada límite se contrastó con la
  documentación oficial; donde no coinciden, gana la oficial y la lista lo dice. No se copió texto: se tomó la
  estructura de campos y se reescribió.
- **Pendiente de usar** (#359, cuando se reanude el empaquetado): `skills/aso/SKILL.md` («What Apple Indexes vs What
  Google Indexes» y «Common Issues Checklist») y `references/scoring-criteria.md` y `report-template.md`
  (autoevaluación de la ficha).
- **No se toma**: instalarlo como plugin o sus herramientas de línea de comandos; nada que suponga inflar valoraciones
  o reseñas; palabras clave de marcas ajenas; promesas que la app no cumple (precisión, cobertura); cambiar por su
  consejo lo ya decidido por el director (nombre, subtítulo, identificador): se propone, no se cambia.
- **Devolver a la base**: si una pieza sirve o no, issue en `aseinotegi/equipo-agentes` (anexo común de fuentes
  externas, issue #8).
