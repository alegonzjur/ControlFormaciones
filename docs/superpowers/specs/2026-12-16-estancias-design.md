# Estancias: diseño

## Intención

Registrar las estancias externas de los empleados: qué empleado ha estado en qué institución, en qué servicio y entre qué fechas. Se consulta por persona (ficha del empleado) y en un listado general, igual que ya se hace con los cursos.

Es la primera de dos secciones nuevas de la cabecera. La segunda, «Jornadas y Congresos», se diseñará aparte y no entra aquí.

## Objetivos

- Pestaña «Estancias» en la cabecera, a la derecha de «Cursos».
- Listado paginado con columnas Empleado, Institución, Servicio, Fecha inicio y Fecha fin, con búsqueda y orden como en Empleados.
- Botón «Añadir estancia» que abre un formulario modal:
  1. **Empleado**: búsqueda entre los existentes. Si no está, se puede crear mostrando el formulario «Nuevo empleado» que ya existe en `/empleados`; al guardarlo queda seleccionado.
  2. **Institución**: búsqueda con creación. Si el nombre no existe, se crea **al guardar la estancia**.
  3. **Servicio**: igual que institución.
  4. **Fecha inicio** y **Fecha fin**.
- En la ficha del empleado (se abre desde Empleados o desde Estancias), un apartado «Estancias» debajo de «Cursos completados», con las mismas columnas sin Empleado.
- Editar y quitar una estancia, desde el listado y desde la ficha del empleado.

## No objetivos

- Fichas o páginas propias de Servicio o Institución, y cualquier seguimiento por servicio. No se pide ahora. (Decisión mía sobre Institución: se queda fuera igual que Servicio, porque se dijo «por ahora»; es fácil añadirla después.)
- Pantallas para renombrar o borrar instituciones y servicios. Los catálogos se alimentan solo al crear estancias; los cambios van por el admin de Django.
- «Jornadas y Congresos», exportación a Excel de estancias, importación desde Excel, filtros avanzados.

## Antiobjetivos

- Que se acumulen instituciones o servicios duplicados por diferencias de mayúsculas o acentos («Ginecologia» y «Ginecología»).
- Que una estancia se guarde a medias: la creación de institución, servicio y estancia es todo o nada.

## Restricciones del proyecto

- Todo en español: código, comentarios, textos de interfaz y commits.
- Validación en el modelo, con `ValidacionModeloMixin` en los serializers que escriben. Unicidad sin distinguir mayúsculas con `Lower()`.
- Todas las claves foráneas `PROTECT`. `BaseViewSet` convierte el error en un 409 con `mensaje_borrado_protegido`.
- Búsqueda con `__unaccent`, también en `admin.py`.
- Permisos por modelo: los modelos nuevos se añaden a `MODELOS` en una **nueva** migración de roles (`Administrador` todo, `Lector` solo ver).
- `02_estructura.sql` refleja solo `0001_initial`. Los modelos nuevos llegan por `migrate`, así que no se toca.
- Cualquier prefijo nuevo del backend debe estar en la lista del `re_path` de `config/urls.py`. Aquí se cuelga de `/api/`, así que no hace falta.

## Enfoques considerados

Para «crear si no existe» en institución y servicio:

- **A. Crear al momento**, con una opción «Crear "X"» en la lista que crea el registro al pulsarla. Simple y reutiliza el buscador, pero deja registros huérfanos si se cancela el formulario.
- **B. Crear al guardar** (elegido). El servidor crea lo que falte junto con la estancia en una única transacción. No deja huérfanos y evita que una creación a medias deje datos inconsistentes. Cuesta algo más: ampliar el buscador y el serializer.

Para el empleado se descartó crearlo escribiendo solo un nombre, porque tiene campos obligatorios (grupo, sede). Se reutiliza el formulario completo.

## Diseño

### Datos

- `Institucion(nombre)` y `Servicio(nombre)`: catálogos como `Sede`, con restricción única `Lower("nombre")`, orden por nombre y mensaje de error propio.
- `Estancia(empleado, institucion, servicio, fecha_inicio, fecha_fin)`:
  - Claves foráneas `PROTECT`, con `related_name="estancias"`.
  - `fecha_inicio` obligatoria. `fecha_fin` opcional (estancia en curso). *Decisión mía.*
  - `CheckConstraint`: `fecha_fin` nula o `>= fecha_inicio`.
  - Restricción única `(empleado, institucion, servicio, fecha_inicio)`: la misma persona puede repetir lugar y servicio en fechas distintas, pero no registrar dos veces la misma estancia.
  - Se admiten fechas futuras (estancias previstas). *Decisión mía; a diferencia de `Formacion`, que solo registra cursos completados.*

### API

- `EstanciaViewSet` en `/api/estancias/`: lista paginada de 25 con serializer resumen (incluye `empleado_nombre`, `institucion_nombre`, `servicio_nombre`), `?search=` sobre empleado (nombre, apellidos, nº), institución y servicio con `__unaccent`, y `?ordering=`. Orden por defecto: `fecha_inicio` descendente, con las fechas nulas al final.
- Las estancias de un empleado se devuelven anidadas en su detalle (`/api/empleados/<id>/`), como las formaciones.
- Institución y servicio, en solo lectura, para alimentar el buscador: `/api/instituciones/` y `/api/servicios/`, con `?search=` y paginación (pueden crecer).
- **Escritura de estancia**: el serializer acepta, para institución y servicio, o bien el `id` o bien un `institucion_nombre` / `servicio_nombre` nuevo. Dentro de `transaction.atomic` busca primero una coincidencia ignorando mayúsculas y acentos; si la hay la reutiliza y si no, la crea. Devuelve 400 con errores por campo si falta o es incorrecto.
- `EmpleadoViewSet.mensaje_borrado_protegido` pasa a mencionar también las estancias.

### Interfaz

- `Estructura.jsx`: nueva `NavLink` «Estancias». `App.jsx`: ruta `estancias`. La ruta «no encontrada» no cambia.
- `paginas/Estancias.jsx`: tabla como `Empleados.jsx` (buscador, paginación, orden). El nombre del empleado enlaza a su ficha. Botón «Añadir estancia» y acciones Editar/Quitar solo con `usuario.puede_editar`.
- `formularios/EstanciaForm.jsx`: campos en este orden: Empleado, Institución, Servicio, Fecha inicio, Fecha fin.
  - Empleado: `Autocompletar` existente más un botón «Crear nuevo empleado», que abre `EmpleadoForm` y selecciona el resultado.
  - Institución y servicio: variante del `Autocompletar` que permite texto libre. Si el texto no coincide con un registro, muestra un aviso discreto («Se creará "X"»). Al guardar se envía el `id` o el nombre.
  - Desde la ficha del empleado, el empleado va fijo, como `FormacionForm`.
- `EmpleadoDetalle.jsx`: apartado «Estancias» tras «Cursos completados», con Institución, Servicio, Inicio, Fin y las acciones. Botón «Añadir estancia» y mensaje de lista vacía, igual que en Cursos.
- El subtítulo del empleado no cambia.

### Otros

- `admin.py`: registrar los tres modelos con búsqueda `__unaccent`.
- Migraciones nuevas: una de esquema y una de roles (siguiente número tras `0003` y las que ya existan).

## Se deja al implementador

- Cómo apilar el modal «Nuevo empleado» sobre el de la estancia (o sustituirlo temporalmente) según lo que permita `Modal.jsx`.
- Texto exacto de mensajes, etiquetas y avisos.
- La suite de pruebas está vacía y el rol de la base de datos no puede crear la de test. Hay que resolverlo o verificar a mano; la solución no está decidida.
