# Pendientes y mejoras

Resultado de la revisión del repositorio. Ordenado por prioridad.

## Importantes

- [ ] **Tests.** `backend/formacion/tests.py` está vacío. Además el rol `control_formacion` es NOCREATEDB, así que `manage.py test` no puede crear la base de prueba (darle CREATEDB en desarrollo o usar otro usuario para los tests). Prioridad de cobertura:
  - `ValidacionModeloMixin` (400 en vez de 500, `non_field_errors`).
  - Restricciones únicas con `Lower()` y el unique de `(empleado, curso, nivel)`.
  - Permisos por rol: `Lector` no puede escribir; un usuario sin grupo no ve nada.
  - 409 al borrar empleados, cursos, sedes y contratos con registros asociados.
- [ ] **HTTP en claro por la red.** `run.py` escucha en `0.0.0.0` por HTTP, así que las contraseñas viajan sin cifrar por la LAN. Si se pone HTTPS (por ejemplo con un proxy), añadir `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` y `SECURE_PROXY_SSL_HEADER`. Si no, documentar la decisión.
- [ ] **`/api/health/` es público** y devuelve la versión exacta de PostgreSQL (`backend/config/urls.py`). Devolver solo `{"status": "ok"}` o exigir login.

## Reglas de negocio y datos

- [ ] **`nivel` es texto libre.** "B1", "b1" y "B1 " cuentan como distintos para el unique de `(empleado, curso, nivel)`. Usar `Lower("nivel")` en la restricción o pasar a una lista de opciones.
- [ ] **Fechas de la formación.** No se valida que `fecha_realizacion` sea posterior a `fecha_antiguedad` ni anterior a `fecha_baja` del empleado. Decidir si es una regla (o si se permite formación previa a la incorporación).
- [ ] **Auditoría.** Las exportaciones ya quedan registradas (`Exportacion`, visible en /admin). Falta auditar altas y cambios: no se sabe quién registró o modificó cada formación ni cuándo. Añadir `creado_por` / `creado_en` o `django-simple-history`.

## Menores

- [ ] `LoginView` hace `request.data.get(...)`: un JSON que no sea un objeto da 500 en vez de 400.
- [ ] `puede_editar` (`views.py`, `datos_usuario`) solo mira `change_empleado`. Correcto con los roles actuales, pero no escala si aparece un rol que edite formaciones y no empleados.
- [ ] La migración `0002_roles` recorre todas las apps para crear permisos y deja `models_module = None`. Funciona, pero es frágil. Recordar ampliar `MODELOS` en una nueva migración de roles cada vez que se añada un modelo (por ejemplo `Modalidad`).
- [ ] `FormacionViewSet` no admite filtros por empleado ni por curso, ni búsqueda. Hará falta para exportaciones e informes.

## Funcionalidades que faltan

- [x] Exportar a Excel: hoja plana de formaciones y listado de empleados (con registro de exportaciones). Pendiente: listado de cursos y fichas individuales.
- [ ] Caducidad o vigencia de cursos (PRL y similares se renuevan cada X años), con aviso de próximos vencimientos.
- [x] Carga masiva desde Excel: comando `importar_excel` (simulación + `--confirmar`), solo para la carga inicial.

## En curso

- [ ] **Modalidad en los cursos.** Desplegable "Seleccione modalidad" con botón para crear una nueva desde el propio formulario. Después, filtro por modalidad en la pestaña Cursos.

## Tras la importación inicial (completar a mano en la aplicación)

- [ ] Empleados importados sin contrato (10) y sin antigüedad (los del padrón sin fecha).
- [ ] Formaciones importadas sin horas (Escuela de Hospitalidad, Ética) o sin fecha (Escuela).
- [ ] Empleados omitidos: 2 con el nombre sin coma en el padrón («Tamayo Hernández José Antonio», «Izquierdo Mª Ángeles») y 5 de Ética que no están en el padrón. Darlos de alta a mano o corregir el Excel y repetir la importación (es idempotente).
- [ ] Formaciones de diciembre de 2026 (4): no se importan por tener fecha futura.

