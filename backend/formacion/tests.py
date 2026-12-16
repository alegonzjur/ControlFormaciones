from datetime import date

from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase
from rest_framework.test import APITestCase

from .models import Asistencia, Empleado, Estancia, Evento, Institucion, Sede, Servicio


# --- Ayudas ---------------------------------------------------------------------

def crear_empleado(**campos):
    """Empleado mínimo válido; `campos` sobrescribe los valores por defecto."""
    sede, _ = Sede.objects.get_or_create(nombre="Bormujos")
    valores = {
        "nombre": "Ana",
        "apellido1": "Pérez",
        "apellido2": "Ruiz",
        "grupo_profesional": "PAS",
        "sede": sede,
        "fecha_antiguedad": date(2020, 1, 1),
    }
    valores.update(campos)
    return Empleado.objects.create(**valores)


def usuario_con_rol(nombre_grupo):
    """Usuario perteneciente a un grupo creado por la migración de roles."""
    usuario = User.objects.create_user(username=f"u_{nombre_grupo.lower()}", password="x")
    usuario.groups.add(Group.objects.get(name=nombre_grupo))
    return usuario


# --- Modelos de estancias -----------------------------------------------------------

class EstanciaModeloTests(TestCase):
    def setUp(self):
        self.empleado = crear_empleado()
        self.institucion = Institucion.objects.create(nombre="Hospital Clínic")
        self.servicio = Servicio.objects.create(nombre="Unidad Académica de Ginecología")

    def estancia(self, **campos):
        valores = {
            "empleado": self.empleado,
            "institucion": self.institucion,
            "servicio": self.servicio,
            "fecha_inicio": date(2026, 3, 10),
        }
        valores.update(campos)
        return Estancia(**valores)

    def test_nombre_de_institucion_unico_sin_distinguir_mayusculas(self):
        with self.assertRaises(ValidationError):
            Institucion(nombre="hospital clínic").full_clean()

    def test_nombre_de_servicio_unico_sin_distinguir_mayusculas(self):
        with self.assertRaises(ValidationError):
            Servicio(nombre="UNIDAD ACADÉMICA DE GINECOLOGÍA").full_clean()

    def test_fin_anterior_a_inicio_no_valida(self):
        with self.assertRaises(ValidationError):
            self.estancia(fecha_fin=date(2026, 3, 9)).full_clean()
        self.estancia(fecha_fin=None).full_clean()
        self.estancia(fecha_fin=date(2026, 3, 10)).full_clean()

    def test_misma_estancia_dos_veces_no_valida(self):
        self.estancia().save()
        with self.assertRaises(ValidationError):
            self.estancia().full_clean()
        self.estancia(fecha_inicio=date(2027, 1, 1)).full_clean()

    def test_borrar_institucion_con_estancias_esta_protegido(self):
        self.estancia().save()
        with self.assertRaises(ProtectedError):
            self.institucion.delete()

    def test_roles_sobre_estancias(self):
        administrador = set(
            Group.objects.get(name="Administrador").permissions.values_list("codename", flat=True)
        )
        lector = set(Group.objects.get(name="Lector").permissions.values_list("codename", flat=True))
        for permiso in ("add_estancia", "change_estancia", "delete_estancia", "view_institucion", "add_servicio"):
            self.assertIn(permiso, administrador)
        self.assertIn("view_estancia", lector)
        self.assertNotIn("add_estancia", lector)


# --- API de estancias: escritura -----------------------------------------------------

class EstanciaApiEscrituraTests(APITestCase):
    def setUp(self):
        self.client.force_login(usuario_con_rol("Administrador"))
        self.empleado = crear_empleado()
        self.institucion = Institucion.objects.create(nombre="Hospital Clínic")
        self.servicio = Servicio.objects.create(nombre="Unidad Académica de Ginecología")

    def datos(self, **campos):
        valores = {
            "empleado": self.empleado.id,
            "institucion": self.institucion.id,
            "servicio": self.servicio.id,
            "fecha_inicio": "2026-03-10",
            "fecha_fin": "2026-04-10",
        }
        valores.update(campos)
        return valores

    def crear(self, **campos):
        return self.client.post("/api/estancias/", self.datos(**campos), format="json")

    def test_crea_estancia_con_ids(self):
        r = self.crear()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["institucion_nombre"], "Hospital Clínic")
        self.assertEqual(r.data["servicio_nombre"], "Unidad Académica de Ginecología")
        self.assertEqual(Estancia.objects.count(), 1)

    def test_crea_institucion_y_servicio_nuevos_al_guardar(self):
        r = self.crear(
            institucion=None, institucion_nueva="Hospital Vall d'Hebron",
            servicio=None, servicio_nueva="Unidad de Cardiología",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["institucion_nombre"], "Hospital Vall d'Hebron")
        self.assertEqual(Institucion.objects.count(), 2)
        self.assertEqual(Servicio.objects.count(), 2)

    def test_reutiliza_existente_ignorando_mayusculas_acentos_y_espacios(self):
        r = self.crear(servicio=None, servicio_nueva="  unidad academica  de GINECOLOGIA ")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Servicio.objects.count(), 1)
        self.assertEqual(Estancia.objects.get().servicio_id, self.servicio.id)

    def test_id_con_nombres_nuevos_vacios_es_valido(self):
        # Así lo envía el formulario cuando se elige un registro existente
        r = self.crear(institucion_nueva="", servicio_nueva="")
        self.assertEqual(r.status_code, 201, r.data)
        estancia_id = r.data["id"]
        r = self.client.put(
            f"/api/estancias/{estancia_id}/",
            self.datos(institucion_nueva="", servicio_nueva="", fecha_fin=None),
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)

    def test_nombre_nuevo_en_blanco_da_400_en_su_campo(self):
        r = self.crear(institucion=None, institucion_nueva="   ")
        self.assertEqual(r.status_code, 400)
        self.assertIn("institucion", r.data)
        self.assertEqual(Institucion.objects.count(), 1)

    def test_sin_institucion_ni_nombre_da_400(self):
        r = self.crear(institucion=None)
        self.assertEqual(r.status_code, 400)
        self.assertIn("institucion", r.data)

    def test_error_de_validacion_no_deja_catalogos_creados(self):
        r = self.crear(
            institucion=None, institucion_nueva="Centro Nuevo",
            servicio=None, servicio_nueva="Servicio Nuevo",
            fecha_inicio="2026-05-10", fecha_fin="2026-05-01",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("non_field_errors", r.data)
        self.assertEqual(Institucion.objects.count(), 1)
        self.assertEqual(Servicio.objects.count(), 1)

    def test_estancia_duplicada_da_400(self):
        self.assertEqual(self.crear().status_code, 201)
        r = self.crear()
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Estancia.objects.count(), 1)

    def test_fin_vacia_es_valida(self):
        r = self.crear(fecha_fin=None)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIsNone(r.data["fecha_fin"])

    def test_editar_con_put_cambia_la_institucion(self):
        estancia_id = self.crear().data["id"]
        otra = Institucion.objects.create(nombre="Hospital La Paz")
        r = self.client.put(f"/api/estancias/{estancia_id}/", self.datos(institucion=otra.id), format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Estancia.objects.get(pk=estancia_id).institucion_id, otra.id)

    def test_quitar_estancia(self):
        estancia_id = self.crear().data["id"]
        r = self.client.delete(f"/api/estancias/{estancia_id}/")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(Estancia.objects.count(), 0)

    def test_lector_no_puede_escribir_y_sin_sesion_es_401(self):
        self.client.force_login(usuario_con_rol("Lector"))
        self.assertEqual(self.crear().status_code, 403)
        self.client.logout()
        self.assertEqual(self.crear().status_code, 401)


# --- API de estancias: lectura ----------------------------------------------------------

class EstanciaApiLecturaTests(APITestCase):
    def setUp(self):
        self.client.force_login(usuario_con_rol("Administrador"))
        self.ana = crear_empleado()
        self.luis = crear_empleado(nombre="Luis", apellido1="García", apellido2="")
        self.clinic = Institucion.objects.create(nombre="Hospital Clínic")
        self.paz = Institucion.objects.create(nombre="Hospital La Paz")
        self.gineco = Servicio.objects.create(nombre="Unidad Académica de Ginecología")
        self.cardio = Servicio.objects.create(nombre="Cardiología")
        self.antigua = Estancia.objects.create(
            empleado=self.ana, institucion=self.clinic, servicio=self.gineco,
            fecha_inicio=date(2025, 1, 10), fecha_fin=date(2025, 2, 10),
        )
        self.reciente = Estancia.objects.create(
            empleado=self.ana, institucion=self.paz, servicio=self.cardio,
            fecha_inicio=date(2026, 6, 1),
        )
        self.de_luis = Estancia.objects.create(
            empleado=self.luis, institucion=self.paz, servicio=self.gineco,
            fecha_inicio=date(2026, 1, 5), fecha_fin=date(2026, 1, 20),
        )

    def test_listado_paginado_ordenado_por_inicio_descendente(self):
        r = self.client.get("/api/estancias/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 3)
        self.assertEqual(
            [f["id"] for f in r.data["results"]],
            [self.reciente.id, self.de_luis.id, self.antigua.id],
        )
        fila = r.data["results"][0]
        for campo in (
            "empleado", "empleado_nombre", "empleado_activo", "institucion", "institucion_nombre",
            "servicio", "servicio_nombre", "fecha_inicio", "fecha_fin",
        ):
            self.assertIn(campo, fila)
        self.assertEqual(fila["empleado_nombre"], "Pérez Ruiz, Ana")
        self.assertIsNone(fila["fecha_fin"])

    def test_busqueda_ignora_tildes_en_empleado_institucion_y_servicio(self):
        def ids(texto):
            r = self.client.get("/api/estancias/", {"search": texto})
            return {f["id"] for f in r.data["results"]}

        self.assertEqual(ids("perez"), {self.antigua.id, self.reciente.id})
        self.assertEqual(ids("clinic"), {self.antigua.id})
        self.assertEqual(ids("ginecologia"), {self.antigua.id, self.de_luis.id})

    def test_lector_puede_listar(self):
        self.client.force_login(usuario_con_rol("Lector"))
        self.assertEqual(self.client.get("/api/estancias/").status_code, 200)

    def test_catalogos_buscables_y_de_solo_lectura(self):
        r = self.client.get("/api/instituciones/", {"search": "clinic"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([i["nombre"] for i in r.data["results"]], ["Hospital Clínic"])
        r = self.client.get("/api/servicios/", {"search": "cardiologia"})
        self.assertEqual([s["nombre"] for s in r.data["results"]], ["Cardiología"])
        self.assertEqual(self.client.post("/api/instituciones/", {"nombre": "X"}).status_code, 405)
        self.assertEqual(self.client.post("/api/servicios/", {"nombre": "X"}).status_code, 405)

    def test_ficha_del_empleado_incluye_sus_estancias(self):
        r = self.client.get(f"/api/empleados/{self.ana.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([e["id"] for e in r.data["estancias"]], [self.reciente.id, self.antigua.id])
        primera = r.data["estancias"][0]
        self.assertEqual(primera["institucion_nombre"], "Hospital La Paz")
        self.assertEqual(primera["servicio_nombre"], "Cardiología")
        self.assertNotIn("empleado", primera)

    def test_borrar_empleado_con_estancias_da_409(self):
        r = self.client.delete(f"/api/empleados/{self.ana.id}/")
        self.assertEqual(r.status_code, 409)
        self.assertIn("estancias", r.data["detail"])


# --- Modelos de jornadas y congresos -------------------------------------------------

class AsistenciaModeloTests(TestCase):
    def setUp(self):
        self.empleado = crear_empleado()
        self.evento = Evento.objects.create(nombre="Congreso SEOM")

    def asistencia(self, **campos):
        valores = {"empleado": self.empleado, "evento": self.evento, "fecha_inicio": date(2026, 3, 10)}
        valores.update(campos)
        return Asistencia(**valores)

    def test_nombre_de_evento_unico_sin_distinguir_mayusculas(self):
        with self.assertRaises(ValidationError):
            Evento(nombre="congreso seom").full_clean()

    def test_fin_anterior_a_inicio_no_valida(self):
        with self.assertRaises(ValidationError):
            self.asistencia(fecha_fin=date(2026, 3, 9)).full_clean()
        self.asistencia(fecha_fin=None).full_clean()
        self.asistencia(fecha_fin=date(2026, 3, 10)).full_clean()

    def test_misma_asistencia_dos_veces_no_valida(self):
        self.asistencia().save()
        with self.assertRaises(ValidationError):
            self.asistencia().full_clean()
        self.asistencia(fecha_inicio=date(2027, 1, 1)).full_clean()

    def test_borrar_evento_con_asistencias_esta_protegido(self):
        self.asistencia().save()
        with self.assertRaises(ProtectedError):
            self.evento.delete()

    def test_roles_sobre_jornadas_y_congresos(self):
        administrador = set(
            Group.objects.get(name="Administrador").permissions.values_list("codename", flat=True)
        )
        lector = set(Group.objects.get(name="Lector").permissions.values_list("codename", flat=True))
        for permiso in ("add_asistencia", "change_asistencia", "delete_asistencia", "view_evento", "add_evento"):
            self.assertIn(permiso, administrador)
        self.assertIn("view_asistencia", lector)
        self.assertNotIn("add_asistencia", lector)


# --- API de asistencias: escritura ---------------------------------------------------

class AsistenciaApiEscrituraTests(APITestCase):
    def setUp(self):
        self.client.force_login(usuario_con_rol("Administrador"))
        self.empleado = crear_empleado()
        self.evento = Evento.objects.create(nombre="Congreso SEOM")

    def datos(self, **campos):
        valores = {
            "empleado": self.empleado.id,
            "evento": self.evento.id,
            "fecha_inicio": "2026-03-10",
            "fecha_fin": "2026-03-12",
        }
        valores.update(campos)
        return valores

    def crear(self, **campos):
        return self.client.post("/api/asistencias/", self.datos(**campos), format="json")

    def test_crea_asistencia_con_ids(self):
        r = self.crear()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["evento_nombre"], "Congreso SEOM")
        self.assertEqual(Asistencia.objects.count(), 1)

    def test_crea_evento_nuevo_al_guardar(self):
        r = self.crear(evento=None, evento_nueva="Jornadas de Oncología")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["evento_nombre"], "Jornadas de Oncología")
        self.assertEqual(Evento.objects.count(), 2)

    def test_reutiliza_evento_ignorando_mayusculas_acentos_y_espacios(self):
        r = self.crear(evento=None, evento_nueva="  congreso  SEÓM ")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Evento.objects.count(), 1)
        self.assertEqual(Asistencia.objects.get().evento_id, self.evento.id)

    def test_id_con_evento_nueva_vacio_es_valido(self):
        # Así lo envía el formulario cuando se elige un evento existente
        r = self.crear(evento_nueva="")
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.put(
            f"/api/asistencias/{r.data['id']}/",
            self.datos(evento_nueva="", fecha_fin=None),
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)

    def test_nombre_nuevo_en_blanco_sin_id_da_400(self):
        r = self.crear(evento=None, evento_nueva="   ")
        self.assertEqual(r.status_code, 400)
        self.assertIn("evento", r.data)
        self.assertEqual(Evento.objects.count(), 1)

    def test_error_de_validacion_no_deja_eventos_creados(self):
        r = self.crear(
            evento=None, evento_nueva="Evento Nuevo",
            fecha_inicio="2026-05-10", fecha_fin="2026-05-01",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("non_field_errors", r.data)
        self.assertEqual(Evento.objects.count(), 1)

    def test_asistencia_duplicada_da_400(self):
        self.assertEqual(self.crear().status_code, 201)
        r = self.crear()
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Asistencia.objects.count(), 1)

    def test_fin_vacia_es_valida(self):
        r = self.crear(fecha_fin=None)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIsNone(r.data["fecha_fin"])

    def test_editar_con_put_cambia_el_evento(self):
        asistencia_id = self.crear().data["id"]
        otro = Evento.objects.create(nombre="Jornadas de Pediatría")
        r = self.client.put(f"/api/asistencias/{asistencia_id}/", self.datos(evento=otro.id), format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Asistencia.objects.get(pk=asistencia_id).evento_id, otro.id)

    def test_quitar_asistencia(self):
        asistencia_id = self.crear().data["id"]
        self.assertEqual(self.client.delete(f"/api/asistencias/{asistencia_id}/").status_code, 204)
        self.assertEqual(Asistencia.objects.count(), 0)

    def test_lector_no_puede_escribir_y_sin_sesion_es_401(self):
        self.client.force_login(usuario_con_rol("Lector"))
        self.assertEqual(self.crear().status_code, 403)
        self.client.logout()
        self.assertEqual(self.crear().status_code, 401)


# --- API de asistencias: lectura ---------------------------------------------------------

class AsistenciaApiLecturaTests(APITestCase):
    def setUp(self):
        self.client.force_login(usuario_con_rol("Administrador"))
        self.ana = crear_empleado()
        self.luis = crear_empleado(nombre="Luis", apellido1="García", apellido2="")
        self.seom = Evento.objects.create(nombre="Congreso SEOM")
        self.onco = Evento.objects.create(nombre="Jornadas de Oncología")
        self.antigua = Asistencia.objects.create(
            empleado=self.ana, evento=self.seom, fecha_inicio=date(2025, 1, 10), fecha_fin=date(2025, 1, 12)
        )
        self.reciente = Asistencia.objects.create(
            empleado=self.ana, evento=self.onco, fecha_inicio=date(2026, 6, 1)
        )
        self.de_luis = Asistencia.objects.create(
            empleado=self.luis, evento=self.seom, fecha_inicio=date(2026, 1, 5), fecha_fin=date(2026, 1, 7)
        )

    def test_listado_paginado_ordenado_por_inicio_descendente(self):
        r = self.client.get("/api/asistencias/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 3)
        self.assertEqual(
            [f["id"] for f in r.data["results"]],
            [self.reciente.id, self.de_luis.id, self.antigua.id],
        )
        fila = r.data["results"][0]
        for campo in (
            "empleado", "empleado_nombre", "empleado_activo", "evento", "evento_nombre",
            "fecha_inicio", "fecha_fin",
        ):
            self.assertIn(campo, fila)
        self.assertEqual(fila["empleado_nombre"], "Pérez Ruiz, Ana")
        self.assertIsNone(fila["fecha_fin"])

    def test_busqueda_ignora_tildes_en_empleado_y_evento(self):
        def ids(texto):
            r = self.client.get("/api/asistencias/", {"search": texto})
            return {f["id"] for f in r.data["results"]}

        self.assertEqual(ids("perez"), {self.antigua.id, self.reciente.id})
        self.assertEqual(ids("oncologia"), {self.reciente.id})

    def test_lector_puede_listar(self):
        self.client.force_login(usuario_con_rol("Lector"))
        self.assertEqual(self.client.get("/api/asistencias/").status_code, 200)

    def test_catalogo_de_eventos_buscable_y_de_solo_lectura(self):
        r = self.client.get("/api/eventos/", {"search": "oncologia"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([e["nombre"] for e in r.data["results"]], ["Jornadas de Oncología"])
        self.assertEqual(self.client.post("/api/eventos/", {"nombre": "X"}).status_code, 405)

    def test_ficha_del_empleado_incluye_sus_asistencias(self):
        r = self.client.get(f"/api/empleados/{self.ana.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([a["id"] for a in r.data["asistencias"]], [self.reciente.id, self.antigua.id])
        primera = r.data["asistencias"][0]
        self.assertEqual(primera["evento_nombre"], "Jornadas de Oncología")
        self.assertNotIn("empleado", primera)

    def test_borrar_empleado_con_asistencias_da_409(self):
        r = self.client.delete(f"/api/empleados/{self.ana.id}/")
        self.assertEqual(r.status_code, 409)
        self.assertIn("asistencias", r.data["detail"])
