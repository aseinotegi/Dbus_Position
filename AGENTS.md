# Reglas de desarrollo de Transporte Gipuzkoa

Este repositorio conserva históricos que no se pueden volver a descargar. Tratar cada cambio como
candidato a producción. Leer [la revisión y el plan de calidad](docs/calidad/README.md) antes de modificar
ingesta, persistencia, API o despliegue. Los pendientes documentados siguen siendo pendientes: no
presentar un ensayo o una comprobación local como certificación o garantía de producción.

- Corregir fallos con una prueba de regresión que falle antes del arreglo. Probar comportamientos,
  recuperación y límites, no reproducir la implementación en el test.
- Usar Python 3.12 y PostgreSQL 17 como entorno de referencia. CI ejecuta `python -m tests.verificar`:
  ninguna prueba omitida, base desechable `test_*`. Nunca ejecutar la batería sobre producción.
- No escribir fixtures en el árbol versionado ni depender del caché, red o fecha local del desarrollador.
- Conservar originales, instante de recepción, procedencia e idempotencia. Confirmar capturas solo después
  de persistir. No borrar históricos para resolver errores; mantener cuarentena y documentar recuperación.
- Mantener usuarios de mínimo privilegio y secretos fuera de Git y de las imágenes. Probar permisos
  negativos: la API no escribe y un recolector no accede al esquema de otro.
- Los cambios de esquema requieren migración versionada y prueba desde la versión anterior; repetir
  `CREATE TABLE IF NOT EXISTS` no demuestra compatibilidad. Documentar recuperación sin destruir datos.
- Mantener contratos versionados, límites de entrada, fechas con zona, costes acotados y errores HTTP
  definidos. Para GTFS-RT comprobar interoperabilidad con el esquema oficial.
- Cada PR explica el problema, el comportamiento resultante, las pruebas ejecutadas y las limitaciones.
  No rebajar controles, omitir tests ni añadir excepciones globales para obtener un resultado verde.
- Cada cambio que cierre un hallazgo actualiza su estado y evidencia en `docs/calidad/README.md`.
  Añadir allí los nuevos riesgos que no se resuelvan en el mismo cambio.
- Desplegar una revisión identificable y comprobada, con copia verificada y procedimiento de reversión.
  No afirmar que las copias externas, los límites del host o la recuperación están activos sin verificarlos.

Estas reglas no añaden solicitudes de autorización a acciones ya autorizadas por el usuario.
