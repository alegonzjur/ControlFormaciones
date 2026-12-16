# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

"Control de formación": an internal app for tracking which training courses (`Curso`) each employee (`Empleado`) has completed (`Formacion`). It has a Django REST Framework backend (`backend/`), a React 19 + Vite SPA (`frontend/`) and PostgreSQL 18. Code, comments, identifiers, UI text and commit messages are in **Spanish**. Keep it that way.

## Commands

Backend (conda env `control-formacion`, Python 3.12; run from `backend/`):
```
conda env create -f environment.yml        # first time; `conda env update -f environment.yml` after changing requirements.txt
python manage.py runserver 8002            # dev API. Must be 8002: the Vite proxy points there (8000/8001 are used by other apps)
python manage.py makemigrations / migrate
python manage.py test formacion            # tests.py is currently empty
python manage.py test formacion.tests.SomeTestCase.test_method
```
`requirements.txt` is the single source of truth for exact versions. `environment.yml` just includes it.

Frontend (run from `frontend/`):
```
npm run dev      # Vite on 5173 (strictPort). Proxies /api to localhost:8002
npm run build    # outputs frontend/dist, which Django serves in production
npm run lint     # oxlint (there is no TypeScript and no test runner)
```

One-off Excel load: `python manage.py importar_excel "../database/<fichero>.xlsx"` simulates (rolls back) and prints a report; add `--confirmar` to write. Spreadsheets are git-ignored (confidential).

New server setup: activate the conda env, then `python desplegar.py` (creates `.env`, DB role/database, builds the frontend, migrates, collects statics, creates the first admin; `--comprobar` only checks prerequisites). It uses `migrate` directly, not `02_estructura.sql`.

Production / full-stack run (repo root): `python run.py [--port N]`. Waitress serves the API, admin and React build from one port (APP_PORT, default 8002). It runs as an NSSM Windows service. Before starting, `run.py` checks for the port being free, `frontend/dist/index.html`, `backend/staticfiles/staticfiles.json`, DB connectivity and unapplied migrations, and exits with the exact command to fix the problem. After each code update: `npm ci && npm run build`, then `migrate` and `collectstatic --noinput`.

Config comes from the root `.env` (see `.env.example`), which `config/settings.py` and `run.py` both read through django-environ. Dev and prod use identical code; only `.env` differs.

## Database setup

The `database/` SQL scripts are run with psql, not pgAdmin:
- `01_crear_bd.sql`: run as `postgres`. Creates role/DB `control_formacion` (NOSUPERUSER, NOCREATEDB).
- `02_estructura.sql`: run as `control_formacion` so that it owns the tables. It mirrors `formacion/0001_initial.py` exactly and is followed by `migrate --fake-initial`. If you change the initial schema, keep this script in sync.

Because the app role is NOCREATEDB, `manage.py test` can't create the test database unless the role gets CREATEDB or tests run as a different user.

## Architecture

**Single origin everywhere.** In dev, Vite proxies `/api` to Django. In prod, Django serves everything: WhiteNoise serves `frontend/dist` at the site root (`WHITENOISE_ROOT`) and admin statics. A catch-all `re_path` (last entry in `config/urls.py`) returns `index.html` via `config/frontend.py` for any path not under `api|api-auth|admin|static`, so React Router deep links survive a reload. Any new top-level backend prefix must be added to that negative lookahead.

**Auth = Django session + CSRF, no JWT.** Cookie names are `cf_sessionid` and `cf_csrftoken`, so they don't collide with other Django apps on the same host. `formacion/authentication.py`:
- `SesionAutenticacion` returns **401** when there is no session, which keeps it distinct from **403** (logged in but missing permission). The frontend relies on this: `api.js` calls the registered `alPerderSesion` handler on 401.
- `SesionConCsrfSiempre` enforces CSRF even for anonymous users and is used only on the login view. Login is throttled to 10/min per IP. Sessions expire after 8 h.
- `frontend/src/api.js` re-reads the CSRF cookie on every mutating request, because Django rotates it at login, and fetches `/api/auth/csrf/` first if the cookie is missing.

**Roles.** `PermisosPorModelo` (a `DjangoModelPermissions` variant) also requires `view_*` for GET/HEAD. Data migration `0002_roles` creates the groups `Administrador` (all perms) and `Lector` (view only). A user with no group sees nothing. When you add a model, add it to `MODELOS` in a new roles migration.

**Validation lives in models.** Case-insensitive unique constraints use `Lower()`, check constraints cover dates, and `Formacion.clean()` rejects future dates. DRF doesn't call `full_clean()`, so serializers that write must include `ValidacionModeloMixin`. It converts model errors into 400s and renames `__all__` to `non_field_errors`. `BaseViewSet` turns `ProtectedError` (all FKs are `PROTECT`) into a 409 with a per-viewset `mensaje_borrado_protegido`.

**API conventions.** Viewsets use a summary serializer for `list` (with annotated counts and hours) and a detailed one for retrieve/write. Lists are paginated at 25 (`?page=`) with `?search=` and `?ordering=`. `Sede` and `TipoContrato` are unpaginated catalogs. Search fields use `__unaccent` (PostgreSQL extension, migration `0003`, needs `django.contrib.postgres`) so that accents and ñ are ignored. Use it for new text search fields, in `admin.py` as well.

**Model notes.** `Empleado.activo` is derived from `fecha_baja is None` and is never stored. `num_empleado` is nullable unique, so blank values are NULL. `Formacion.nivel` uses `''` rather than NULL so the `(empleado, curso, nivel, fecha_realizacion)` unique constraint still works (a course can be repeated on another date). `Empleado.fecha_antiguedad` is optional.

**Estancias.** `Estancia` links an `Empleado` to an `Institucion` and a `Servicio` (shared catalogs, read-only in the API: `/api/instituciones/`, `/api/servicios/`). They are created when saving an estancia: the write serializer takes `institucion_nueva` / `servicio_nueva` (a name) instead of the id, reusing any existing one that matches ignoring case, accents and repeated spaces. The creation happens in `validate()`, so `EstanciaViewSet.create/update` run inside `transaction.atomic`: if model validation fails afterwards, nothing is left created. `fecha_fin` is optional (ongoing stay) and future dates are allowed.

**Jornadas y Congresos.** `Asistencia` links an `Empleado` to an `Evento` (shared catalog, read-only in the API: `/api/eventos/`). Same mechanism and transaction as Estancias: the write serializer takes `evento_nueva` (a name) instead of the id, and an empty `evento_nueva` sent next to an id is ignored. Dates follow the same rules as `Estancia`.

**Frontend layout** (`frontend/src`): `paginas/` holds route screens, `formularios/` the create/edit/delete modals, `componentes/` the shared UI pieces, `sesion/` the session context, `RequiereSesion` guard and layout. All HTTP calls go through `api()` in `api.js`, which throws `ApiError` with `status` and `data` so forms can show field errors. Routing uses `react-router` v7 (`BrowserRouter`).
