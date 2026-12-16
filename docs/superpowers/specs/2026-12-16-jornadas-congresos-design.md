# Jornadas y Congresos: diseño

Versión corta (cambio pequeño). Es la segunda sección de la cabecera tras Estancias y sigue su mismo patrón; el diseño de Estancias (`2026-12-16-estancias-design.md`) manda en todo lo que aquí no se contradice.

## Intención

Registrar a qué jornadas y congresos ha asistido cada empleado, con fechas. Se consulta por persona (ficha del empleado) y en un listado general.

## Objetivos

- Pestaña «Jornadas y Congresos» en la cabecera, a la derecha de «Estancias» (ruta `/jornadas`).
- Listado paginado con Empleado, Evento, Fecha inicio y Fecha fin, con búsqueda como en Empleados/Estancias.
- Formulario modal: Empleado (buscar o crear con el formulario «Nuevo empleado»), Evento (buscar o crear, se crea al guardar), Fecha inicio y Fecha fin.
- Apartado «Jornadas y Congresos» en la ficha del empleado, debajo de «Estancias», sin la columna Empleado.
- Editar y quitar desde el listado y desde la ficha.

## No objetivos

Campo «tipo» (jornada/congreso), fichas de evento, pantallas para renombrar o borrar eventos, exportar/importar Excel, filtros avanzados. (Se pidió «más simple».)

## Enfoque

Una sola forma sensata: replicar el patrón de Estancias con un único catálogo (`Evento`, como `Servicio`) reutilizando `_resolver_catalogo`, `Autocompletar` con `permitirNuevo` y `normalizar`. Se descarta extraer una abstracción genérica compartida con Estancias: son dos usos y el coste de refactorizar lo ya entregado no compensa (YAGNI).

## Diseño

- **Datos:** `Evento(nombre)` con restricción única `Lower("nombre")`, máx. 100 caracteres. `Asistencia(empleado, evento, fecha_inicio, fecha_fin)`, FK `PROTECT` con `related_name="asistencias"`; `fecha_inicio` obligatoria, `fecha_fin` opcional y, si existe, `>= fecha_inicio`; fechas futuras admitidas; único `(empleado, evento, fecha_inicio)`. Los nombres `Asistencia` y `Evento` son decisión mía.
- **API:** `/api/asistencias/` (CRUD; `create`/`update` en `transaction.atomic`; el serializer acepta `evento` (id) o `evento_nueva` (nombre), reutiliza coincidencias ignorando mayúsculas, acentos y espacios; un `evento_nueva` vacío junto a un id se ignora). `/api/eventos/` solo lectura, buscable y paginado. `EmpleadoSerializer` incluye `asistencias`. El borrado de un empleado con asistencias da 409 y su mensaje las menciona.
- **Roles y admin:** nueva migración de roles para `evento` y `asistencia`; admin con búsqueda `__unaccent`.
- **Interfaz:** `paginas/Jornadas.jsx`, `formularios/AsistenciaForm.jsx`, sección en `EmpleadoDetalle.jsx`, pestaña en `Estructura.jsx`, ruta en `App.jsx`.
- **Documentación:** una línea en `CLAUDE.md`.

## Se deja al implementador

Textos exactos de mensajes y etiquetas.
