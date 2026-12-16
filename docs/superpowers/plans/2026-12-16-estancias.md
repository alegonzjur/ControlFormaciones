# Estancias Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Añadir la sección «Estancias» (empleado, institución, servicio, fecha inicio, fecha fin): pestaña con listado, formulario con creación de institución/servicio al guardar y apartado en la ficha del empleado.

**Architecture:** Tres modelos nuevos (`Institucion`, `Servicio`, `Estancia`) y un `EstanciaViewSet` en `/api/estancias/`. El serializer de escritura acepta el `id` de institución/servicio o un nombre nuevo (`institucion_nueva`, `servicio_nueva`) y lo resuelve o crea dentro de una transacción que el viewset envuelve alrededor de `create`/`update`. El frontend reutiliza `Autocompletar` (ampliado con texto libre), `Modal`, `EmpleadoForm` y el patrón de `FormacionForm`/`EmpleadoDetalle`.

**Tech Stack:** Django 5 + DRF + PostgreSQL (`unaccent`), React 19 + Vite + react-router 7, oxlint.

**Spec:** `docs/superpowers/specs/2026-12-16-estancias-design.md`

## Global Constraints

- Todo en español: código, comentarios, textos de interfaz y mensajes de commit (prefijos `add:` / `upd:` como en el historial).
- Los commits solo se hacen si el usuario lo ha autorizado en la sesión; si no, dejar los cambios sin commitear. Si se commitea, terminar el mensaje con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Validación en el modelo; los serializers que escriben usan `ValidacionModeloMixin`. Unicidad sin distinguir mayúsculas con `Lower()`.
- Todas las claves foráneas `PROTECT`; el borrado protegido se convierte en 409 vía `BaseViewSet.mensaje_borrado_protegido`.
- Búsquedas con `__unaccent` (vistas y `admin.py`).
- Modelos nuevos → nueva migración de roles (`Administrador` todo, `Lector` solo `view_`). No tocar `0001_initial` ni `database/02_estructura.sql`.
- `fecha_inicio` obligatoria; `fecha_fin` opcional y, si existe, `>= fecha_inicio`; se admiten fechas futuras.
- Sin fichas de Institución/Servicio, sin pantallas para renombrar/borrar catálogos, sin exportar/importar Excel de estancias, sin «Jornadas y Congresos».
- Comandos backend desde `backend/` con el entorno conda `control-formacion` activo. Frontend desde `frontend/`.

## Review Focus

1. Nombre nuevo que solo difiere en mayúsculas, acentos o espacios de uno existente → se reutiliza, no se duplica (Task 2).
2. Estancia con datos inválidos (fin anterior a inicio) junto a institución/servicio nuevos → 400 y no queda ningún catálogo creado (Task 2).
3. Nombre nuevo vacío o solo espacios → 400 en el campo de la institución/servicio, no 500 ni registro vacío (Task 2).
4. Misma estancia registrada dos veces → 400 limpio, no 500 (Task 2).
5. Borrar un empleado con estancias → 409 con mensaje que las menciona (Task 3).

---

### Task 1: Modelos, migraciones, roles y admin

**Files:**
- Modify: `backend/formacion/models.py`, `backend/formacion/admin.py`, `backend/formacion/tests.py`
- Create: `backend/formacion/migrations/0009_estancias.py` (generada), `backend/formacion/migrations/0010_roles_estancias.py`

**Interfaces:**
- Produces: `Institucion(nombre)`, `Servicio(nombre)`, `Estancia(empleado, institucion, servicio, fecha_inicio, fecha_fin)` con `related_name="estancias"` en las tres claves; helpers de test en `tests.py`: `crear_empleado(**kw) -> Empleado` y `usuario_con_rol(nombre_grupo: str) -> User`.

- [ ] **Step 1: Comprobar que se pueden ejecutar tests**

Run: `python manage.py test formacion`
Expected: `Ran 0 tests ... OK`. Si falla con «permission denied to create database», PARAR y avisar al usuario: el rol `control_formacion` es NOCREATEDB y hay que darle `CREATEDB` (como `postgres`) o usar otro usuario para tests. No cambiar roles por cuenta propia.

- [ ] **Step 2: Escribir tests que fallan** en `tests.py` (clase `EstanciaModeloTests`, `TestCase`), con los helpers indicados arriba:
  - `test_nombre_de_institucion_unico_sin_distinguir_mayusculas`: crear `Institucion("Hospital Clínic")`, `Institucion("hospital clínic").full_clean()` lanza `ValidationError`.
  - `test_nombre_de_servicio_unico_sin_distinguir_mayusculas`: ídem con `Servicio`.
  - `test_fin_anterior_a_inicio_no_valida`: `Estancia(fecha_inicio=date(2026,3,10), fecha_fin=date(2026,3,9)).full_clean()` lanza `ValidationError`; con `fecha_fin=None` o igual a inicio, no.
  - `test_misma_estancia_dos_veces_no_valida`: mismas cuatro claves `(empleado, institucion, servicio, fecha_inicio)` → `full_clean()` del segundo lanza `ValidationError`; con otra `fecha_inicio` es válido.
  - `test_borrar_institucion_con_estancias_esta_protegido`: `delete()` lanza `ProtectedError`.
  - `test_roles_sobre_estancias`: `Group Administrador` tiene `add_estancia`, `change_estancia`, `delete_estancia`, `view_institucion`, `add_servicio`; `Lector` tiene `view_estancia` y no `add_estancia`.

- [ ] **Step 3: Ejecutar y ver que fallan**

Run: `python manage.py test formacion.tests.EstanciaModeloTests`
Expected: FAIL/ERROR (modelos inexistentes).

- [ ] **Step 4: Implementar los modelos** en `models.py`, tras `Formacion`, siguiendo el estilo de `Sede` y `Formacion`:
  - `Institucion` y `Servicio`: `nombre = CharField("nombre", max_length=100)`, `ordering = ["nombre"]`, `UniqueConstraint(Lower("nombre"), name="institucion_nombre_unico" / "servicio_nombre_unico", violation_error_message="Ya existe una institución con ese nombre." / "Ya existe un servicio con ese nombre.")`, `__str__` devuelve el nombre, `verbose_name(_plural)` en español.
  - `Estancia`: tres FK `PROTECT` con `related_name="estancias"`; `fecha_inicio = DateField("fecha de inicio")`; `fecha_fin = DateField("fecha de fin", null=True, blank=True)`; `ordering = ["-fecha_inicio", "id"]`; `CheckConstraint(condition=Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=F("fecha_inicio")), name="estancia_fin_posterior_inicio", violation_error_message="La fecha de fin no puede ser anterior a la de inicio.")`; `UniqueConstraint(fields=["empleado","institucion","servicio","fecha_inicio"], name="estancia_sin_duplicados", violation_error_message="Este empleado ya tiene registrada esta estancia con esa fecha de inicio.")`; `__str__` = «empleado – institución (servicio)».

- [ ] **Step 5: Generar y escribir migraciones**

Run: `python manage.py makemigrations formacion -n estancias`
Crear `0010_roles_estancias.py` copiando la estructura de `0005_roles_modalidad.py` con `MODELOS = ["institucion", "servicio", "estancia"]`, dependiendo de `("formacion", "0009_estancias")`, y docstring en español.

- [ ] **Step 6: Registrar en `admin.py`**: `InstitucionAdmin` y `ServicioAdmin` con `search_fields = ["nombre__unaccent"]`; `EstanciaAdmin` con `list_display = ["empleado", "institucion", "servicio", "fecha_inicio", "fecha_fin"]`, `search_fields` sobre apellidos/nombre del empleado, institución y servicio con `__unaccent`, `autocomplete_fields = ["empleado", "institucion", "servicio"]`, `list_select_related`, `date_hierarchy = "fecha_inicio"`. Actualizar el import de modelos.

- [ ] **Step 7: Ejecutar tests y comprobaciones**

Run: `python manage.py test formacion.tests.EstanciaModeloTests && python manage.py makemigrations --check --dry-run && python manage.py check`
Expected: tests OK; «No changes detected»; sin errores de `check`.

- [ ] **Step 8: Commit** — `git add backend/formacion docs/superpowers && git commit -m "add: modelos Institucion, Servicio y Estancia con roles y admin"`

---

### Task 2: API de escritura de estancias (creación al guardar)

**Files:**
- Modify: `backend/formacion/serializers.py`, `backend/formacion/views.py`, `backend/formacion/urls.py`, `backend/formacion/tests.py`

**Interfaces:**
- Consumes: modelos y helpers de test de Task 1.
- Produces: `POST/PUT/DELETE /api/estancias/`. Cuerpo de escritura: `{empleado: id, institucion: id|null, institucion_nueva: str, servicio: id|null, servicio_nueva: str, fecha_inicio, fecha_fin|null}`. Respuesta: esos campos (sin `*_nueva`) más `institucion_nombre`, `servicio_nombre`. `EstanciaViewSet(BaseViewSet)` registrado como `estancias` (basename `estancia`).

- [ ] **Step 1: Escribir tests que fallan** (clase `EstanciaApiEscrituraTests`, `APITestCase`; el usuario administrador entra con `self.client.force_login`). Cada test hace `POST /api/estancias/` salvo que se indique:
  - `test_crea_estancia_con_ids`: 201, `institucion_nombre`/`servicio_nombre` en la respuesta, 1 `Estancia`.
  - `test_crea_institucion_y_servicio_nuevos_al_guardar`: con `institucion_nueva="Hospital Clínic"` y `servicio_nueva="Unidad Académica de Ginecología"` → 201, `Institucion.objects.count()==1`, `Servicio.objects.count()==1`.
  - `test_reutiliza_existente_ignorando_mayusculas_acentos_y_espacios` *(Review Focus 1)*: existe `Servicio("Unidad Académica de Ginecología")`; `servicio_nueva="  unidad academica  de GINECOLOGIA "` → 201, `Servicio.objects.count()==1` y la estancia apunta al existente.
  - `test_nombre_nuevo_en_blanco_da_400_en_su_campo` *(Review Focus 3)*: `institucion_nueva="   "` → 400 con clave `institucion` en el cuerpo; 0 instituciones.
  - `test_sin_institucion_ni_nombre_da_400`: ni `institucion` ni `institucion_nueva` → 400 clave `institucion`.
  - `test_error_de_validacion_no_deja_catalogos_creados` *(Review Focus 2)*: nuevos nombres y `fecha_fin` anterior a `fecha_inicio` → 400 con `non_field_errors` y 0 instituciones y 0 servicios.
  - `test_estancia_duplicada_da_400` *(Review Focus 4)*: segundo POST idéntico → 400 (no 500).
  - `test_fin_vacia_es_valida`: `fecha_fin: null` → 201.
  - `test_editar_con_put_cambia_la_institucion`: PUT con otra `institucion` → 200 y cambia.
  - `test_quitar_estancia`: DELETE → 204.
  - `test_lector_no_puede_escribir_y_sin_sesion_es_401`: usuario con rol `Lector` → 403; cliente sin sesión → 401.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python manage.py test formacion.tests.EstanciaApiEscrituraTests`
Expected: FAIL (404, ruta inexistente).

- [ ] **Step 3: Implementar `EstanciaSerializer(ValidacionModeloMixin, ModelSerializer)`** en `serializers.py`:
  - `institucion` y `servicio` declarados como `PrimaryKeyRelatedField(queryset=..., required=False, allow_null=True)`; `institucion_nueva` y `servicio_nueva` como `CharField(write_only=True, required=False, allow_blank=True, max_length=100)`; `institucion_nombre` y `servicio_nombre` de solo lectura (`source="institucion.nombre"`).
  - Función auxiliar `_resolver_catalogo(modelo, instancia, nombre, campo) -> instancia`: si `nombre` viene (no `None`), colapsa espacios con `" ".join(nombre.split())`; si queda vacío lanza `ValidationError({campo: "Escribe un nombre."})`; busca `modelo.objects.filter(nombre__unaccent__iexact=nombre).first()` y, si no existe, crea `modelo.objects.create(nombre=nombre)`. Sin nombre: devuelve la instancia dada, o lanza `ValidationError({campo: "Este campo es obligatorio."})` si es `None`.
  - Sobrescribir `validate(self, attrs)`: sacar `institucion_nueva`/`servicio_nueva` de `attrs`, sustituir `attrs["institucion"]`/`attrs["servicio"]` con el resultado de la función auxiliar y llamar a `super().validate(attrs)`. Comentar que la creación ocurre aquí y que la atomicidad la da el viewset.
  - `Meta.fields = ["id", "empleado", "institucion", "institucion_nombre", "institucion_nueva", "servicio", "servicio_nombre", "servicio_nueva", "fecha_inicio", "fecha_fin"]`.

- [ ] **Step 4: Implementar `EstanciaViewSet(BaseViewSet)`** en `views.py`: `serializer_class = EstanciaSerializer`, `queryset = Estancia.objects.select_related("empleado", "institucion", "servicio")`, `mensaje_borrado_protegido` genérico (una estancia no tiene dependientes). Decorar `create` y `update` con `transaction.atomic` (llamando a `super()`), con comentario: si falla la validación del modelo, se revierte la creación de institución/servicio hecha en `validate`. Registrar en `urls.py`: `router.register("estancias", views.EstanciaViewSet, basename="estancia")`.

- [ ] **Step 5: Ejecutar tests**

Run: `python manage.py test formacion.tests.EstanciaApiEscrituraTests`
Expected: todos PASS.

- [ ] **Step 6: Commit** — `git add backend/formacion && git commit -m "add: API de estancias con creación de institución y servicio al guardar"`

---

### Task 3: API de lectura: listado, catálogos, ficha del empleado y borrado protegido

**Files:**
- Modify: `backend/formacion/serializers.py`, `backend/formacion/views.py`, `backend/formacion/urls.py`, `backend/formacion/tests.py`

**Interfaces:**
- Consumes: `EstanciaViewSet` de Task 2.
- Produces:
  - `GET /api/estancias/?search=&ordering=&page=` → paginado, filas con `id, empleado, empleado_nombre, empleado_activo, institucion, institucion_nombre, servicio, servicio_nombre, fecha_inicio, fecha_fin`.
  - `GET /api/instituciones/?search=` y `/api/servicios/?search=` → paginados, solo lectura, filas `{id, nombre}`.
  - `GET /api/empleados/<id>/` incluye `estancias: [{id, institucion, institucion_nombre, servicio, servicio_nombre, fecha_inicio, fecha_fin}]` ordenadas por `fecha_inicio` descendente.

- [ ] **Step 1: Escribir tests que fallan** (clase `EstanciaApiLecturaTests`, `APITestCase`):
  - `test_listado_paginado_ordenado_por_inicio_descendente`: 3 estancias; las filas traen los campos de arriba y la más reciente va primero.
  - `test_busqueda_ignora_tildes_en_empleado_institucion_y_servicio`: `?search=perez` encuentra al empleado «Pérez»; `?search=clinic` encuentra «Hospital Clínic»; `?search=ginecologia` encuentra el servicio con tilde.
  - `test_lector_puede_listar`: 200.
  - `test_catalogos_buscables_y_de_solo_lectura`: `GET /api/instituciones/?search=clinic` devuelve `results` con la institución; `POST /api/instituciones/` y `POST /api/servicios/` → 405.
  - `test_ficha_del_empleado_incluye_sus_estancias`: `GET /api/empleados/<id>/` trae `estancias` con nombres, ordenadas, y sin las de otros empleados.
  - `test_borrar_empleado_con_estancias_da_409` *(Review Focus 5)*: DELETE → 409 y el `detail` contiene «estancias».

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `python manage.py test formacion.tests.EstanciaApiLecturaTests`
Expected: FAIL.

- [ ] **Step 3: Serializers** en `serializers.py`: `InstitucionSerializer` y `ServicioSerializer` (`fields = ["id", "nombre"]`, solo lectura en uso); `EstanciaResumenSerializer` con los campos del listado (`empleado_nombre` desde `empleado.nombre_completo`, `empleado_activo` desde `empleado.activo`, nombres de institución y servicio); `EstanciaDeEmpleadoSerializer` con los campos anidados indicados; añadir `estancias = EstanciaDeEmpleadoSerializer(many=True, read_only=True)` y el campo `"estancias"` a `EmpleadoSerializer.Meta.fields`.

- [ ] **Step 4: Vistas** en `views.py`:
  - `EstanciaViewSet.get_serializer_class`: `EstanciaResumenSerializer` si `action == "list"`, `EstanciaSerializer` si no. En `list`, `get_queryset` ordena `order_by("-fecha_inicio", "id")` (mismo motivo que en los demás listados). `search_fields` = nombre, apellido1, apellido2 del empleado con `__unaccent`, `empleado__num_empleado`, `institucion__nombre__unaccent`, `servicio__nombre__unaccent`; `ordering_fields = ["fecha_inicio", "fecha_fin", "empleado__apellido1", "institucion__nombre", "servicio__nombre"]`.
  - Catálogos: `InstitucionViewSet` y `ServicioViewSet` como `viewsets.ReadOnlyModelViewSet` con `permission_classes = [PermisosPorModelo]`, `search_fields = ["nombre__unaccent"]`, queryset ordenado por nombre y desempate por id. Registrar en `urls.py` como `instituciones` (basename `institucion`) y `servicios` (basename `servicio`).
  - `EmpleadoViewSet.get_queryset` (rama de detalle): añadir un `Prefetch("estancias", queryset=Estancia.objects.select_related("institucion", "servicio").order_by("-fecha_inicio", "id"))`.
  - `EmpleadoViewSet.mensaje_borrado_protegido`: mencionar también las estancias («…con formaciones o estancias registradas. Borra antes sus formaciones y estancias o registra su fecha de baja.»).

- [ ] **Step 5: Ejecutar toda la suite**

Run: `python manage.py test formacion`
Expected: todos PASS.

- [ ] **Step 6: Commit** — `git add backend/formacion && git commit -m "add: listado, catálogos y ficha de empleado con estancias en la API"`

---

### Task 4: `Autocompletar` con texto libre

**Files:**
- Modify: `frontend/src/componentes/Autocompletar.jsx`, `frontend/src/utilidades.js`, `frontend/src/App.css` (o la hoja donde viven las clases `autocompletar__*`)

**Interfaces:**
- Produces: `normalizar(texto: string): string` en `utilidades.js` (minúsculas, sin acentos, espacios colapsados). `Autocompletar` admite la prop `permitirNuevo?: boolean`. Con ella activada, `valor` pasa a ser `{ id: number | null, etiqueta: string } | null`: al escribir, `onCambiar({ id: null, etiqueta: texto })` (o `null` si el texto está en blanco); al elegir un resultado, `onCambiar({ id, etiqueta })`. Sin la prop, el comportamiento actual no cambia.

- [ ] **Step 1: Implementar `normalizar`** con `texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().split(/\s+/).filter(Boolean).join(" ")`.

- [ ] **Step 2: Ampliar `Autocompletar`**: en `alEscribir`, si `permitirNuevo`, llamar a `onCambiar` con el valor libre en cada pulsación. Bajo el input, cuando `permitirNuevo`, hay texto y ningún resultado cargado coincide con `normalizar(texto)`, mostrar `<p className="autocompletar__aviso">Se creará «{texto}» al guardar</p>` (el aviso no aparece si el valor ya es un registro elegido). Añadir la clase `autocompletar__aviso` (texto pequeño, color secundario, margen superior corto) coherente con las demás.

- [ ] **Step 3: Verificar**

Run: `npm run lint && npm run build`
Expected: sin errores ni avisos nuevos.

- [ ] **Step 4: Commit** — `git add frontend/src && git commit -m "add: Autocompletar admite crear un registro nuevo escribiendo"`

---

### Task 5: Formulario de estancia

**Files:**
- Create: `frontend/src/formularios/EstanciaForm.jsx`

**Interfaces:**
- Consumes: `Autocompletar` (Task 4), `EmpleadoForm({ empleado, onGuardado, onCancelar })`, `Modal`, `Campo`, `Aviso`, `BotonesFormulario`, `erroresDeApi`, `api` — todos existentes.
- Produces: `EstanciaForm({ empleado, estancia, onGuardado, onCancelar })`. `empleado`: `{ id, etiqueta }` fijo (desde la ficha del empleado) o ausente (desde el listado: se elige). `estancia`: fila existente si se edita (campos de la API: `id, empleado, empleado_nombre?, institucion, institucion_nombre, servicio, servicio_nombre, fecha_inicio, fecha_fin`). `onGuardado(estanciaGuardada)`.

- [ ] **Step 1: Implementar el formulario** a imagen de `FormacionForm.jsx`:
  - Estado `empleadoElegido`, `institucion`, `servicio` (`{id, etiqueta} | null`, el empleado fijo no se elige) y `valores` con `fecha_inicio`, `fecha_fin`.
  - Campos en este orden: Empleado (solo si no viene fijo; si viene fijo, línea de contexto «Empleado: **nombre**» como en `FormacionForm`), Institución, Servicio, Fecha de inicio, Fecha de fin («Opcional: déjala vacía si la estancia sigue en curso»). Institución y servicio: `Autocompletar` con `ruta="/instituciones/"` o `"/servicios/"`, `permitirNuevo`, `etiquetaDe={(x) => x.nombre}` y placeholders «Escribe para buscar o crear una institución» / «…un servicio».
  - Empleado (cuando se elige): `Autocompletar` como en `FormacionForm` más un botón secundario «Crear nuevo empleado». Este abre un `Modal` (`ancho="ancho"`, título «Nuevo empleado») con `EmpleadoForm`; al guardarse, se cierra, `empleadoElegido = { id, etiqueta: nuevo.nombre_completo }` y se incrementa un estado `claveEmpleado` usado como `key` del `Autocompletar` del empleado para que muestre el nombre. **El `Modal` se renderiza como hermano del `<form>` (en un fragmento), nunca dentro**, para no anidar formularios.
  - `enviar`: `datos = { empleado, institucion: institucion?.id ?? null, institucion_nueva: institucion && institucion.id === null ? institucion.etiqueta : '', servicio: …idéntico…, fecha_inicio, fecha_fin: valores.fecha_fin || null }`; `PUT /estancias/<id>/` si edita, `POST /estancias/` si no. Errores con `erroresDeApi`: `campos.empleado`, `campos.institucion`, `campos.servicio`, `campos.fecha_inicio`, `campos.fecha_fin` y `generales` (donde llegan los de fin anterior a inicio y duplicada).
  - Texto del botón: «Guardar cambios» / «Registrar estancia».

- [ ] **Step 2: Verificar**

Run: `npm run lint && npm run build`
Expected: sin errores.

- [ ] **Step 3: Commit** — `git add frontend/src && git commit -m "add: formulario de estancia con creación de empleado, institución y servicio"`

---

### Task 6: Pestaña y página «Estancias»

**Files:**
- Create: `frontend/src/paginas/Estancias.jsx`
- Modify: `frontend/src/paginas/Estructura.jsx`, `frontend/src/App.jsx`

**Interfaces:**
- Consumes: `GET /api/estancias/`, `EstanciaForm` (Task 5), `ConfirmarEliminar({ ruta, mensaje, textoBoton, onEliminado, onCancelar })`, `Buscador`, `Paginacion`, `Modal`, `useApi`, `useSesion`.
- Produces: ruta `/estancias`; `export function Estancias()`.

- [ ] **Step 1: Pestaña y ruta**: en `Estructura.jsx`, un `NavLink to="/estancias" className="pestana"` con texto «Estancias» tras «Cursos»; en `App.jsx`, `<Route path="estancias" element={<Estancias />} />` y la importación. Actualizar el texto de `NoEncontrada` solo si queda natural (no es obligatorio).

- [ ] **Step 2: `Estancias.jsx`**, copiando la estructura de `Empleados.jsx` (búsqueda y página en la URL con `?q=&pagina=`, sin filtros):
  - Encabezado «Estancias» y, con `usuario.puede_editar`, botón «Añadir estancia» que abre `Modal` con `EstanciaForm` (sin `empleado` fijo); al guardar, cerrar y `recargar` del `useApi`.
  - `Buscador` con `etiqueta="Buscar estancia"`, placeholder «Empleado, institución o servicio», `singular="estancia"`.
  - Tabla (`tabla tabla--navegable`) con columnas Empleado (enlace a `/empleados/<empleado>`; si `!empleado_activo`, mostrar `Situacion` o texto «de baja» como lo hace el resto de la app), Institución, Servicio, Inicio, Fin (`formatearFecha`; sin fin → «En curso»), y una columna de acciones «Editar» / «Quitar» solo con `puede_editar`. «Quitar» abre `ConfirmarEliminar` con `ruta=/estancias/<id>/` y mensaje que nombra empleado, servicio e institución.
  - Mensajes de vacío distintos para «sin resultados para «q»» y «todavía no hay estancias».

- [ ] **Step 3: Verificar**

Run: `npm run lint && npm run build`
Expected: sin errores.

- [ ] **Step 4: Probar en el navegador** (backend `python manage.py runserver 8002` y `npm run dev`; usar la skill `run` si ayuda). Con un administrador:
  - Aparece la pestaña «Estancias» a la derecha de «Cursos» y resalta al estar activa.
  - «Añadir estancia» → elegir un empleado existente; escribir una institución y un servicio nuevos (aparece «Se creará «X» al guardar») y fechas → se guarda y aparece en la tabla; las instituciones/servicios nuevos salen luego en la búsqueda.
  - Repetir con el nombre de un servicio existente escrito sin acentos → no se duplica (comprobar en `/admin/`).
  - Fecha fin anterior a inicio → error visible en el formulario y no queda institución nueva en `/admin/`.
  - «Crear nuevo empleado» abre el formulario encima; Esc cierra solo el de arriba; al guardar, el empleado queda elegido.
  - Editar y Quitar funcionan; con un usuario `Lector` no hay botones de edición.

- [ ] **Step 5: Commit** — `git add frontend/src && git commit -m "add: pestaña y página de Estancias"`

---

### Task 7: Apartado «Estancias» en la ficha del empleado

**Files:**
- Modify: `frontend/src/paginas/EmpleadoDetalle.jsx`, `CLAUDE.md`

**Interfaces:**
- Consumes: `empleado.estancias` (Task 3), `EstanciaForm` con `empleado={lado}` (Task 5), `ConfirmarEliminar`.
- Produces: sección «Estancias» bajo «Cursos completados».

- [ ] **Step 1: Ampliar el estado `ventana`** con los tipos `'estancia'` (con `estancia?` para editar) y `'quitarEstancia'`. Añadir tras la sección de cursos otra `<section className="seccion" aria-labelledby="titulo-estancias">` con cabecera «Estancias» y, con `puede_editar`, botón primario «Añadir estancia». Tabla con Institución, Servicio, Inicio, Fin («En curso» si no hay) y acciones Editar/Quitar, reutilizando las mismas clases que la tabla de cursos. Vacío: «Todavía no tiene estancias registradas.» + la indicación «Usa «Añadir estancia»…» si puede editar.

- [ ] **Step 2: Modales**: uno con `EstanciaForm` (`empleado={lado}`, `estancia={ventana?.estancia}`, `onGuardado={guardadoYRecargar}`; título «Editar estancia» / «Añadir estancia») y otro con `ConfirmarEliminar` para quitar (`ruta=/estancias/<id>/`, `textoBoton="Quitar estancia"`, mensaje con institución y servicio). El subtítulo de la ficha no cambia.

- [ ] **Step 3: `CLAUDE.md`**: en «Model notes» (o «API conventions») añadir una o dos líneas en español: `Estancia` enlaza Empleado con Institución y Servicio (catálogos que se crean al guardar la estancia mediante `institucion_nueva`/`servicio_nueva`, reutilizando coincidencias sin distinguir mayúsculas ni acentos) y que `EstanciaViewSet.create/update` van envueltos en `transaction.atomic` por eso.

- [ ] **Step 4: Verificar**

Run: `npm run lint && npm run build`, y desde `backend/` `python manage.py test formacion`
Expected: lint y build sin errores; suite en verde.

- [ ] **Step 5: Probar en el navegador**: en la ficha de un empleado, el apartado «Estancias» queda debajo de «Cursos completados»; añadir, editar y quitar una estancia recarga la tabla; abrir la ficha desde la pestaña Estancias (enlace del nombre) muestra la misma estancia; un empleado sin estancias muestra el mensaje vacío; intentar eliminar un empleado con estancias muestra el aviso que las menciona.

- [ ] **Step 6: Commit** — `git add frontend/src CLAUDE.md && git commit -m "add: estancias en la ficha del empleado"`
