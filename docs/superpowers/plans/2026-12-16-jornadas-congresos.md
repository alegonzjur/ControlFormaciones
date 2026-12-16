# Jornadas y Congresos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir la sección «Jornadas y Congresos» (empleado, evento, fecha inicio, fecha fin) con el mismo funcionamiento que Estancias pero con un único catálogo, y su apartado en la ficha del empleado.

**Architecture:** Dos modelos nuevos (`Evento`, `Asistencia`) y un `AsistenciaViewSet` en `/api/asistencias/`. El serializer de escritura acepta `evento` (id) o `evento_nueva` (nombre), reutilizando `_resolver_catalogo`, dentro de `transaction.atomic` en `create`/`update`. El frontend replica `Estancias.jsx`/`EstanciaForm.jsx` con un solo `Autocompletar permitirNuevo`.

**Tech Stack:** Django 5 + DRF + PostgreSQL (`unaccent`), React 19 + Vite + react-router 7, oxlint.

**Spec:** `docs/superpowers/specs/2026-12-16-jornadas-congresos-design.md` (y, para lo que no contradice, `2026-12-16-estancias-design.md`). Patrón a copiar: todo lo de Estancias ya existente en `backend/formacion/` y `frontend/src/`.

## Global Constraints

- Todo en español: código, comentarios, textos de interfaz y mensajes de commit (prefijos `add:` / `upd:`).
- Los commits solo se hacen si el usuario lo ha autorizado en la sesión; si no, dejar los cambios sin commitear. Si se commitea, terminar el mensaje con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Trabajar en la rama `jornadas` (ya creada desde `main`); nunca en `main`.
- Validación en el modelo con `ValidacionModeloMixin`; FKs `PROTECT`; `Lower()` en unicidad; búsquedas `__unaccent`; roles en migración nueva; no tocar `0001_initial` ni `database/02_estructura.sql`.
- `fecha_inicio` obligatoria; `fecha_fin` opcional y, si existe, `>= fecha_inicio`; fechas futuras admitidas.
- Sin campo «tipo», sin fichas de evento, sin pantallas para renombrar/borrar eventos, sin Excel.
- Comandos backend desde `backend/` con el entorno conda `control-formacion` activo (el rol de BD ya tiene `CREATEDB`); frontend desde `frontend/`.
- No ejecutar `migrate` sobre la base de datos de desarrollo del usuario sin preguntar.

## Review Focus

1. Nombre de evento nuevo que solo difiere en mayúsculas, acentos o espacios de uno existente → se reutiliza (Task 2).
2. `evento` con id **y** `evento_nueva: ""` (así lo envía el formulario al elegir uno existente, también al editar) → válido, no «Escribe un nombre.» (Task 2). Fue el fallo más grave de Estancias.
3. Datos inválidos (fin anterior a inicio) con evento nuevo → 400 y no queda ningún evento creado (Task 2).
4. Nombre nuevo vacío o solo espacios, sin id → 400 en `evento` (Task 2).
5. Misma asistencia dos veces → 400, no 500; borrar un empleado con asistencias → 409 con mensaje que las menciona (Tasks 2 y 3).

---

### Task 1: Modelos, migraciones, roles y admin

**Files:**
- Modify: `backend/formacion/models.py`, `backend/formacion/admin.py`, `backend/formacion/tests.py`
- Create: `backend/formacion/migrations/0011_jornadas_congresos.py` (generada), `backend/formacion/migrations/0012_roles_jornadas_congresos.py`

**Interfaces:**
- Consumes: helpers de test existentes `crear_empleado(**campos) -> Empleado` y `usuario_con_rol(nombre_grupo) -> User` en `tests.py`.
- Produces: `Evento(nombre)` y `Asistencia(empleado, evento, fecha_inicio, fecha_fin)`, con `related_name="asistencias"` en ambas FK.

- [ ] **Step 1: Escribir tests que fallan** (clase `AsistenciaModeloTests`, `TestCase`):
  - `test_nombre_de_evento_unico_sin_distinguir_mayusculas`: `Evento(nombre="congreso seom").full_clean()` con `"Congreso SEOM"` existente lanza `ValidationError`.
  - `test_fin_anterior_a_inicio_no_valida`: `fecha_fin` anterior lanza `ValidationError`; `None` o igual, no.
  - `test_misma_asistencia_dos_veces_no_valida`: mismas `(empleado, evento, fecha_inicio)` lanza `ValidationError`; con otra `fecha_inicio`, no.
  - `test_borrar_evento_con_asistencias_esta_protegido`: `delete()` lanza `ProtectedError`.
  - `test_roles_sobre_jornadas_y_congresos`: `Administrador` tiene `add_asistencia`, `change_asistencia`, `delete_asistencia`, `view_evento`, `add_evento`; `Lector` tiene `view_asistencia` y no `add_asistencia`.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python manage.py test formacion.tests.AsistenciaModeloTests`
Expected: ERROR de importación (modelos inexistentes).

- [ ] **Step 3: Implementar los modelos** en `models.py` tras `Estancia`, con el estilo de `Servicio`/`Estancia`: `Evento` (`nombre` `CharField(max_length=100)`, `ordering=["nombre"]`, `UniqueConstraint(Lower("nombre"), name="evento_nombre_unico", violation_error_message="Ya existe un evento con ese nombre.")`, `__str__`) y `Asistencia` (FK `empleado` y `evento` `PROTECT`, `fecha_inicio` `DateField`, `fecha_fin` `DateField(null=True, blank=True)`, `ordering=["-fecha_inicio","id"]`, `CheckConstraint` `estancia`-like llamada `asistencia_fin_posterior_inicio` con el mensaje «La fecha de fin no puede ser anterior a la de inicio.», `UniqueConstraint(fields=["empleado","evento","fecha_inicio"], name="asistencia_sin_duplicados", violation_error_message="Este empleado ya tiene registrado este evento con esa fecha de inicio.")`, `verbose_name` «asistencia a evento»/plural adecuado, `__str__` «empleado – evento»).

- [ ] **Step 4: Migraciones y admin**: `python manage.py makemigrations formacion -n jornadas_congresos`; crear `0012_roles_jornadas_congresos.py` copiando `0010_roles_estancias.py` con `MODELOS = ["evento", "asistencia"]`, dependencia `("formacion", "0011_jornadas_congresos")` y docstring ajustado. En `admin.py` registrar `EventoAdmin` (`search_fields=["nombre__unaccent"]`) y `AsistenciaAdmin` (`list_display`, búsqueda `__unaccent` por empleado y evento, `autocomplete_fields=["empleado","evento"]`, `list_select_related`, `date_hierarchy="fecha_inicio"`).

- [ ] **Step 5: Ejecutar**

Run: `python manage.py test formacion && python manage.py makemigrations --check --dry-run && python manage.py check`
Expected: tests OK; «No changes detected»; sin errores.

---

### Task 2: API de escritura de asistencias

**Files:**
- Modify: `backend/formacion/serializers.py`, `backend/formacion/views.py`, `backend/formacion/urls.py`, `backend/formacion/tests.py`

**Interfaces:**
- Consumes: `_resolver_catalogo(modelo, existente, nombre, campo)` de `serializers.py`; modelos de Task 1.
- Produces: `POST/PUT/DELETE /api/asistencias/`. Cuerpo: `{empleado: id, evento: id|null, evento_nueva: str, fecha_inicio, fecha_fin|null}`. Respuesta: esos campos sin `evento_nueva`, más `evento_nombre`. `AsistenciaViewSet(BaseViewSet)` registrado como `asistencias` (basename `asistencia`).

- [ ] **Step 1: Escribir tests que fallan** (clase `AsistenciaApiEscrituraTests`, `APITestCase`, administrador con `force_login`; helper `crear(**campos)` que hace `POST /api/asistencias/` con empleado, evento «Congreso SEOM» existente, `2026-03-10` a `2026-03-12`):
  - `test_crea_asistencia_con_ids`: 201, `evento_nombre` en la respuesta.
  - `test_crea_evento_nuevo_al_guardar`: `evento=None, evento_nueva="Jornadas de Oncología"` → 201 y `Evento.objects.count()==2`.
  - `test_reutiliza_evento_ignorando_mayusculas_acentos_y_espacios` *(Review Focus 1)*: `evento_nueva="  congreso  SEÓM "` con `"Congreso SEOM"` existente → 201 y un solo evento.
  - `test_id_con_evento_nueva_vacio_es_valido` *(Review Focus 2)*: POST con `evento=<id>, evento_nueva=""` → 201; y PUT posterior con lo mismo → 200.
  - `test_nombre_nuevo_en_blanco_sin_id_da_400` *(Review Focus 4)*: `evento=None, evento_nueva="   "` → 400 con clave `evento`; un solo evento.
  - `test_error_de_validacion_no_deja_eventos_creados` *(Review Focus 3)*: evento nuevo y fin anterior a inicio → 400 con `non_field_errors` y `Evento.objects.count()==1`.
  - `test_asistencia_duplicada_da_400` *(Review Focus 5)*.
  - `test_fin_vacia_es_valida`, `test_editar_con_put_cambia_el_evento`, `test_quitar_asistencia` (204).
  - `test_lector_no_puede_escribir_y_sin_sesion_es_401`: Lector 403; sin sesión 401.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python manage.py test formacion.tests.AsistenciaApiEscrituraTests`
Expected: FAIL (404, ruta inexistente).

- [ ] **Step 3: `AsistenciaSerializer(ValidacionModeloMixin, ModelSerializer)`** en `serializers.py`: `evento` como `PrimaryKeyRelatedField(queryset=Evento.objects.all(), required=False, allow_null=True)`; `evento_nueva` `CharField(write_only=True, required=False, allow_blank=True, max_length=100)`; `evento_nombre` de solo lectura (`source="evento.nombre"`); `Meta.fields = ["id","empleado","evento","evento_nombre","evento_nueva","fecha_inicio","fecha_fin"]`. `validate`: sacar `evento_nueva` de `attrs`; **si viene vacío y `attrs.get("evento")` no es `None`, tratarlo como ausente**; resolver con `_resolver_catalogo(Evento, attrs.get("evento"), nombre, "evento")` capturando `serializers.ValidationError` como hace `EstanciaSerializer.validate`; llamar a `super().validate(attrs)`. Comentar que la creación ocurre aquí y la atomicidad la da el viewset.

- [ ] **Step 4: `AsistenciaViewSet(BaseViewSet)`** en `views.py` con `queryset = Asistencia.objects.select_related("empleado", "evento")`, `serializer_class = AsistenciaSerializer`, `create` y `update` decorados con `transaction.atomic` (mismo comentario que `EstanciaViewSet`). Registrar `router.register("asistencias", views.AsistenciaViewSet, basename="asistencia")` en `urls.py`.

- [ ] **Step 5: Ejecutar**

Run: `python manage.py test formacion`
Expected: todos PASS.

- [ ] **Step 6: Comprobar que el rollback depende de la transacción**: comentar temporalmente `@transaction.atomic` de `AsistenciaViewSet.create`, ejecutar `test_error_de_validacion_no_deja_eventos_creados` (debe FALLAR con `2 != 1`), restaurar el decorador y volver a ejecutar la suite.

---

### Task 3: API de lectura: listado, catálogo, ficha y borrado protegido

**Files:**
- Modify: `backend/formacion/serializers.py`, `backend/formacion/views.py`, `backend/formacion/urls.py`, `backend/formacion/tests.py`

**Interfaces:**
- Consumes: `AsistenciaViewSet` de Task 2; `CatalogoBuscableViewSet` y el patrón de `EstanciaViewSet.get_serializer_class/get_queryset` ya existentes.
- Produces:
  - `GET /api/asistencias/?search=&ordering=&page=` → filas `{id, empleado, empleado_nombre, empleado_activo, evento, evento_nombre, fecha_inicio, fecha_fin}`.
  - `GET /api/eventos/?search=` → `{id, nombre}`, solo lectura, paginado.
  - `GET /api/empleados/<id>/` incluye `asistencias: [{id, evento, evento_nombre, fecha_inicio, fecha_fin}]`, por `fecha_inicio` descendente.

- [ ] **Step 1: Escribir tests que fallan** (clase `AsistenciaApiLecturaTests`, `APITestCase`; 3 asistencias entre dos empleados y dos eventos, fechas distintas):
  - `test_listado_paginado_ordenado_por_inicio_descendente`: orden y presencia de todos los campos de la fila; `empleado_nombre == "Pérez Ruiz, Ana"`.
  - `test_busqueda_ignora_tildes_en_empleado_y_evento`: `?search=perez` y `?search=oncologia` (evento «Jornadas de Oncología») devuelven los ids esperados.
  - `test_lector_puede_listar`: 200.
  - `test_catalogo_de_eventos_buscable_y_de_solo_lectura`: `GET /api/eventos/?search=oncologia` devuelve el evento; `POST /api/eventos/` → 405.
  - `test_ficha_del_empleado_incluye_sus_asistencias`: orden descendente, con `evento_nombre`, sin la clave `empleado`, sin las de otros empleados.
  - `test_borrar_empleado_con_asistencias_da_409` *(Review Focus 5)*: 409 y `"asistencias"` en `detail`.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python manage.py test formacion.tests.AsistenciaApiLecturaTests`
Expected: FAIL (el de Lector puede pasar ya: es una guarda).

- [ ] **Step 3: Serializers**: `AsistenciaResumenSerializer` (campos del listado), `AsistenciaDeEmpleadoSerializer` (campos de la ficha), `EventoSerializer` (`id`, `nombre`); añadir `asistencias = AsistenciaDeEmpleadoSerializer(many=True, read_only=True)` y el campo `"asistencias"` a `EmpleadoSerializer`.

- [ ] **Step 4: Vistas**: `AsistenciaViewSet.search_fields` = nombre y apellidos del empleado, `empleado__num_empleado` y `evento__nombre__unaccent` (todos con `__unaccent` salvo el nº); `ordering_fields = ["fecha_inicio","fecha_fin","empleado__apellido1","evento__nombre"]`; `get_serializer_class` devuelve el resumen en `list`; en `list`, `order_by("-fecha_inicio","id")`. `EventoViewSet(CatalogoBuscableViewSet)` con `queryset = Evento.objects.order_by("nombre","id")`, registrado como `eventos` (basename `evento`). En la rama de detalle de `EmpleadoViewSet.get_queryset`, añadir un `Prefetch("asistencias", ...select_related("evento").order_by("-fecha_inicio","id"))`. Actualizar `EmpleadoViewSet.mensaje_borrado_protegido` para mencionar también «asistencias a jornadas y congresos» (la frase debe contener la palabra `asistencias`).

- [ ] **Step 5: Ejecutar toda la suite**

Run: `python manage.py test formacion`
Expected: todos PASS.

---

### Task 4: Pestaña, página y formulario de Jornadas y Congresos

**Files:**
- Create: `frontend/src/formularios/AsistenciaForm.jsx`, `frontend/src/paginas/Jornadas.jsx`
- Modify: `frontend/src/paginas/Estructura.jsx`, `frontend/src/App.jsx`

**Interfaces:**
- Consumes: `GET/POST/PUT/DELETE /api/asistencias/` (Tasks 2–3), `/api/eventos/`; `Autocompletar` (`permitirNuevo`), `EmpleadoForm`, `Modal`, `Campo`, `Aviso`, `BotonesFormulario`, `ConfirmarEliminar`, `Buscador`, `Paginacion`, `useApi`, `erroresDeApi`, `formatearFecha`.
- Produces: `AsistenciaForm({ empleado, asistencia, onGuardado, onCancelar })` (mismo contrato que `EstanciaForm`: `empleado` `{id, etiqueta}` fijo o ausente; `asistencia` = fila existente con `id, empleado, empleado_nombre?, evento, evento_nombre, fecha_inicio, fecha_fin`); ruta `/jornadas`; `export function Jornadas()`.

- [ ] **Step 1: `AsistenciaForm.jsx`**, copia adaptada de `EstanciaForm.jsx`: un solo `Autocompletar` de evento (`ruta="/eventos/"`, `permitirNuevo`, placeholder «Escribe para buscar o crear un evento»), Empleado con «¿No está? Crear nuevo empleado» (modal anidado **fuera** del `<form>`, `key` de recarga), fechas `medio`. `enviar` manda `empleado`, `evento: evento?.id ?? null`, `evento_nueva: evento && evento.id === null ? evento.etiqueta : ''`, `fecha_inicio`, `fecha_fin || null`; `PUT /asistencias/<id>/` si edita, `POST /asistencias/` si no. Errores en `campos.empleado/evento/fecha_inicio/fecha_fin` y `generales`. Botón «Registrar asistencia» / «Guardar cambios».

- [ ] **Step 2: `Jornadas.jsx`**, copia adaptada de `Estancias.jsx`: título «Jornadas y Congresos», botón «Añadir jornada o congreso» (solo `puede_editar`), buscador («Empleado o evento», `singular="asistencia"`), tabla Empleado (enlace a la ficha; «De baja» si no activo), Evento, Inicio, Fin («En curso» si no hay fin) y acciones Editar/Quitar con `aria-label` que nombran empleado y evento; `ConfirmarEliminar` con mensaje que nombra empleado y evento; vacío con y sin búsqueda («Todavía no hay jornadas ni congresos registrados.»).

- [ ] **Step 3: Pestaña y ruta**: `NavLink to="/jornadas" className="pestana"` «Jornadas y Congresos» tras «Estancias» en `Estructura.jsx`; `<Route path="jornadas" element={<Jornadas />} />` e importación en `App.jsx`.

- [ ] **Step 4: Verificar**

Run: `npm run lint && npm run build`
Expected: sin errores.

- [ ] **Step 5: Prueba manual (si el usuario ha migrado su BD de desarrollo; si no, indicarlo)**: pestaña a la derecha de Estancias; añadir con empleado existente y evento nuevo; repetir con el evento existente escrito sin acentos (no se duplica en `/admin/`); **editar una asistencia existente** guarda bien; fin anterior a inicio muestra error sin crear el evento; «Crear nuevo empleado» no cierra el modal de la asistencia al guardar ni con Esc; con rol Lector no hay botones de edición.

---

### Task 5: Apartado en la ficha del empleado y documentación

**Files:**
- Modify: `frontend/src/paginas/EmpleadoDetalle.jsx`, `CLAUDE.md`

**Interfaces:**
- Consumes: `empleado.asistencias` (Task 3), `AsistenciaForm` con `empleado={lado}` (Task 4), `ConfirmarEliminar`.
- Produces: sección «Jornadas y Congresos» bajo «Estancias».

- [ ] **Step 1: Sección y modales** en `EmpleadoDetalle.jsx`, siguiendo la de Estancias: ampliar el comentario de `ventana` con los tipos `'asistencia'` y `'quitarAsistencia'`; `<section className="seccion" aria-labelledby="titulo-asistencias">` tras la de Estancias (el CSS `.seccion + .seccion` ya aporta la separación), con cabecera «Jornadas y Congresos», botón «Añadir jornada o congreso» (solo `puede_editar`), tabla Evento, Inicio, Fin («En curso») y acciones Editar/Quitar, y vacío «Todavía no tiene jornadas ni congresos registrados.» (+ indicación si puede editar). Dos modales: `AsistenciaForm` (`empleado={lado}`, `asistencia={ventana?.asistencia}`) y `ConfirmarEliminar` (`ruta=/asistencias/<id>/`, `textoBoton="Quitar asistencia"`).

- [ ] **Step 2: `CLAUDE.md`**: añadir tras el párrafo de **Estancias** uno breve de **Jornadas y Congresos**: `Asistencia` enlaza `Empleado` con `Evento` (catálogo de solo lectura en `/api/eventos/`, que nace al guardar mediante `evento_nueva`, con el mismo mecanismo y la misma transacción que Estancias; un `evento_nueva` vacío junto a un id se ignora).

- [ ] **Step 3: Verificar**

Run: `npm run lint && npm run build`, y desde `backend/` `python manage.py test formacion`
Expected: lint y build sin errores; suite en verde.

- [ ] **Step 4: Prueba manual (si hay BD migrada)**: apartado visible bajo «Estancias» con separación; añadir, editar y quitar recarga la tabla; el enlace del nombre desde la pestaña lleva a la misma asistencia; empleado sin asistencias muestra el vacío; eliminar un empleado con asistencias muestra el aviso que las menciona.
