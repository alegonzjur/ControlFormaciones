from datetime import date
from decimal import Decimal

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.db.models import Count, F, Prefetch, ProtectedError, Q, Sum
from django.db.models.functions import Coalesce
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .authentication import SesionConCsrfSiempre
from .exportacion import DECIMAL, ENTERO, FECHA, TEXTO, construir_xlsx, respuesta_xlsx
from .models import (
    Asistencia,
    Curso,
    Empleado,
    Estancia,
    Evento,
    Exportacion,
    Formacion,
    Institucion,
    Modalidad,
    Sede,
    Servicio,
    TipoContrato,
)
from .permissions import PermisosPorModelo
from .serializers import (
    AsistenciaResumenSerializer,
    AsistenciaSerializer,
    CursoResumenSerializer,
    CursoSerializer,
    EmpleadoResumenSerializer,
    EmpleadoSerializer,
    EstanciaResumenSerializer,
    EstanciaSerializer,
    EventoSerializer,
    FormacionSerializer,
    InstitucionSerializer,
    ModalidadSerializer,
    SedeSerializer,
    ServicioSerializer,
    TipoContratoSerializer,
)


# --- Utilidades comunes --------------------------------------------------------

class Conflicto(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "No se puede borrar porque tiene registros asociados."
    default_code = "conflicto"


PARAMS_FILTRO_EMPLEADO = ("activo", "grupo", "sede", "contrato", "antiguedad_desde")


def filtrar_por_empleado(qs, p, prefijo=""):
    """Aplica a `qs` los filtros de empleado (situación, grupo, sede, contrato, antigüedad).

    `p` son los query params. `prefijo` es la ruta hasta el empleado: "" para
    Empleado y "empleado__" para Formacion. Los valores no válidos se ignoran.
      activo=true|false · grupo=PAS|PDI · sede=<id> · contrato=<id>|sin
      antiguedad_desde=AAAA-MM-DD (incluida: fecha_antiguedad >= esa fecha;
      los empleados sin fecha de antigüedad quedan fuera)
    """
    if p.get("activo") == "true":
        qs = qs.filter(**{f"{prefijo}fecha_baja__isnull": True})
    elif p.get("activo") == "false":
        qs = qs.filter(**{f"{prefijo}fecha_baja__isnull": False})
    if p.get("grupo") in Empleado.GrupoProfesional.values:
        qs = qs.filter(**{f"{prefijo}grupo_profesional": p["grupo"]})
    if p.get("sede", "").isdigit():
        qs = qs.filter(**{f"{prefijo}sede_id": int(p["sede"])})
    if p.get("contrato") == "sin":
        qs = qs.filter(**{f"{prefijo}contrato__isnull": True})
    elif p.get("contrato", "").isdigit():
        qs = qs.filter(**{f"{prefijo}contrato_id": int(p["contrato"])})
    if p.get("antiguedad_desde"):
        try:
            desde = date.fromisoformat(p["antiguedad_desde"])
        except ValueError:
            desde = None
        if desde:
            qs = qs.filter(**{f"{prefijo}fecha_antiguedad__gte": desde})
    return qs


class BaseViewSet(viewsets.ModelViewSet):
    """Permisos por modelo + borrado protegido convertido en 409.

    Sin capturar ProtectedError, borrar un curso con alumnos daría un 500.
    """

    permission_classes = [PermisosPorModelo]
    mensaje_borrado_protegido = Conflicto.default_detail

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflicto(self.mensaje_borrado_protegido)


# --- Empleados -----------------------------------------------------------------

class EmpleadoViewSet(BaseViewSet):
    """
    list:     /api/empleados/?search=texto&activo=true|false
    retrieve: /api/empleados/{id}/  (ficha completa con sus cursos)
    """

    # "__unaccent": la búsqueda ignora tildes en ambos lados ("perez" = "Pérez").
    # Requiere la extensión unaccent (migración 0003) y django.contrib.postgres.
    search_fields = [
        "nombre__unaccent",
        "apellido1__unaccent",
        "apellido2__unaccent",
        "num_empleado",
    ]
    ordering_fields = ["apellido1", "fecha_antiguedad", "num_cursos", "total_horas"]
    mensaje_borrado_protegido = (
        "No se puede borrar un empleado con formaciones, estancias o asistencias a jornadas y "
        "congresos registradas. Borra antes esos registros o registra su fecha de baja."
    )

    def get_serializer_class(self):
        return EmpleadoResumenSerializer if self.action == "list" else EmpleadoSerializer

    def get_queryset(self):
        qs = Empleado.objects.select_related("sede", "contrato")

        # La exportación usa el mismo queryset (anotado y filtrado) que el listado
        if self.action in ("list", "exportar"):
            qs = qs.annotate(
                num_cursos=Count("formaciones"),
                total_horas=Coalesce(Sum("formaciones__horas"), Decimal("0")),
                # Orden explícito: con annotate+Count/Sum Django ignora el
                # Meta.ordering, y sin orden la paginación podría repetir o
                # saltarse empleados entre páginas. "id" desempata homónimos.
            ).order_by("apellido1", "apellido2", "nombre", "id")
            qs = filtrar_por_empleado(qs, self.request.query_params)
        else:
            qs = qs.prefetch_related(
                Prefetch(
                    "formaciones",
                    queryset=Formacion.objects.select_related("curso").order_by(
                        F("fecha_realizacion").desc(nulls_last=True)
                    ),
                ),
                Prefetch(
                    "estancias",
                    queryset=Estancia.objects.select_related("institucion", "servicio").order_by(
                        "-fecha_inicio", "id"
                    ),
                ),
                Prefetch(
                    "asistencias",
                    queryset=Asistencia.objects.select_related("evento").order_by("-fecha_inicio", "id"),
                ),
            )
        return qs

    @action(detail=False, methods=["get"], url_path="exportar")
    def exportar(self, request):
        """Excel con el listado de empleados; acepta los mismos filtros que el listado.

        /api/empleados/exportar/?search=texto&activo=true|false
        Permiso: el de lectura (view_empleado), como el listado.
        """
        empleados = list(self.filter_queryset(self.get_queryset()))
        columnas = [
            ("Nº empleado", TEXTO, 14),
            ("Nombre", TEXTO, 18),
            ("Primer apellido", TEXTO, 20),
            ("Segundo apellido", TEXTO, 20),
            ("Grupo profesional", TEXTO, 12),
            ("Sede", TEXTO, 20),
            ("Contrato", TEXTO, 20),
            ("Fecha de antigüedad", FECHA, 18),
            ("Fecha de baja", FECHA, 14),
            ("Situación", TEXTO, 11),
            ("Nº de cursos", ENTERO, 12),
            ("Total de horas", DECIMAL, 14),
        ]
        filas = (
            (
                e.num_empleado, e.nombre, e.apellido1, e.apellido2,
                e.grupo_profesional, e.sede.nombre, e.contrato.nombre if e.contrato else None,
                e.fecha_antiguedad, e.fecha_baja,
                "Activo" if e.activo else "De baja",
                e.num_cursos, e.total_horas,
            )
            for e in empleados
        )
        contenido = construir_xlsx("Empleados", columnas, filas)
        return respuesta_xlsx(
            request, Exportacion.Tipo.EMPLEADOS, "empleados", contenido,
            {k: request.query_params.get(k) for k in ("search", *PARAMS_FILTRO_EMPLEADO)},
            len(empleados),
        )


# --- Cursos --------------------------------------------------------------------

class CursoViewSet(BaseViewSet):
    """
    list:     /api/cursos/?search=texto&modalidad=<id>|sin
    retrieve: /api/cursos/{id}/  (ficha con todos sus empleados y niveles)
    """

    search_fields = ["nombre__unaccent"]
    ordering_fields = ["nombre", "num_empleados"]
    mensaje_borrado_protegido = (
        "No se puede borrar un curso que tiene empleados registrados. "
        "Borra antes esas formaciones."
    )

    def get_serializer_class(self):
        return CursoResumenSerializer if self.action == "list" else CursoSerializer

    def get_queryset(self):
        qs = Curso.objects.select_related("modalidad")
        if self.action == "list":
            qs = qs.annotate(
                num_empleados=Count("formaciones__empleado", distinct=True)
            ).order_by("nombre", "id")  # mismo motivo que en EmpleadoViewSet
            # ?modalidad=<id> filtra por modalidad; ?modalidad=sin, los cursos sin ella.
            modalidad = self.request.query_params.get("modalidad")
            if modalidad == "sin":
                qs = qs.filter(modalidad__isnull=True)
            elif modalidad and modalidad.isdigit():
                qs = qs.filter(modalidad_id=int(modalidad))
        else:
            qs = qs.prefetch_related(
                Prefetch(
                    "formaciones",
                    queryset=Formacion.objects.select_related("empleado").order_by(
                        "nivel", "empleado__apellido1", "empleado__apellido2", "empleado__nombre"
                    ),
                )
            )
        return qs


# --- Formaciones (alta/edición/borrado de un curso de un empleado) ----------

def _contiene_texto(texto, campos):
    """Q que exige que CADA palabra aparezca (sin tildes) en alguno de los campos.

    Mismo criterio que SearchFilter en los listados.
    """
    condicion = Q()
    for palabra in texto.split():
        alguno = Q()
        for campo in campos:
            alguno |= Q(**{f"{campo}__icontains": palabra})
        condicion &= alguno
    return condicion


class FormacionViewSet(BaseViewSet):
    serializer_class = FormacionSerializer
    queryset = Formacion.objects.select_related("empleado", "curso")

    @action(detail=False, methods=["get"], url_path="exportar")
    def exportar(self, request):
        """Excel plano: una fila por formación, listo para filtrar o hacer tablas dinámicas.

        /api/formaciones/exportar/?empleado=texto&curso=texto&modalidad=<id>|sin&activo=true|false
        Permiso: view_formacion (el rol Lector puede exportar).
        """
        p = request.query_params
        qs = Formacion.objects.select_related(
            "empleado__sede", "empleado__contrato", "curso__modalidad"
        ).order_by(
            "empleado__apellido1", "empleado__apellido2", "empleado__nombre",
            "curso__nombre", "nivel", "id",
        )
        if p.get("empleado"):
            qs = qs.filter(_contiene_texto(p["empleado"], [
                "empleado__nombre__unaccent", "empleado__apellido1__unaccent",
                "empleado__apellido2__unaccent", "empleado__num_empleado",
            ]))
        if p.get("curso"):
            qs = qs.filter(_contiene_texto(p["curso"], ["curso__nombre__unaccent"]))
        if p.get("modalidad") == "sin":
            qs = qs.filter(curso__modalidad__isnull=True)
        elif p.get("modalidad", "").isdigit():
            qs = qs.filter(curso__modalidad_id=int(p["modalidad"]))
        qs = filtrar_por_empleado(qs, p, prefijo="empleado__")

        formaciones = list(qs)
        columnas = [
            ("Nº empleado", TEXTO, 14),
            ("Empleado", TEXTO, 34),
            ("Grupo profesional", TEXTO, 12),
            ("Sede", TEXTO, 20),
            ("Contrato", TEXTO, 20),
            ("Situación", TEXTO, 11),
            ("Curso", TEXTO, 44),
            ("Modalidad", TEXTO, 16),
            ("Nivel", TEXTO, 10),
            ("Horas", DECIMAL, 8),
            ("Fecha de realización", FECHA, 20),
        ]
        filas = (
            (
                f.empleado.num_empleado, f.empleado.nombre_completo,
                f.empleado.grupo_profesional, f.empleado.sede.nombre,
                f.empleado.contrato.nombre if f.empleado.contrato else None,
                "Activo" if f.empleado.activo else "De baja",
                f.curso.nombre, f.curso.modalidad.nombre if f.curso.modalidad else None,
                f.nivel, f.horas, f.fecha_realizacion,
            )
            for f in formaciones
        )
        contenido = construir_xlsx("Formaciones", columnas, filas)
        return respuesta_xlsx(
            request, Exportacion.Tipo.FORMACIONES, "formaciones", contenido,
            {k: p.get(k) for k in ("empleado", "curso", "modalidad", *PARAMS_FILTRO_EMPLEADO)},
            len(formaciones),
        )


# --- Estancias ------------------------------------------------------------------

class EstanciaViewSet(BaseViewSet):
    """
    list:  /api/estancias/?search=texto  (empleado, institución o servicio)
    El alta y la edición aceptan institucion_nueva / servicio_nueva (ver EstanciaSerializer).
    """

    queryset = Estancia.objects.select_related("empleado", "institucion", "servicio")
    search_fields = [
        "empleado__nombre__unaccent",
        "empleado__apellido1__unaccent",
        "empleado__apellido2__unaccent",
        "empleado__num_empleado",
        "institucion__nombre__unaccent",
        "servicio__nombre__unaccent",
    ]
    ordering_fields = [
        "fecha_inicio",
        "fecha_fin",
        "empleado__apellido1",
        "institucion__nombre",
        "servicio__nombre",
    ]

    def get_serializer_class(self):
        return EstanciaResumenSerializer if self.action == "list" else EstanciaSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            # Orden explícito, igual que en los demás listados: la paginación no repite filas.
            qs = qs.order_by("-fecha_inicio", "id")
        return qs

    # El serializer crea la institución/servicio nuevos al validar. Con la
    # transacción, si la validación del modelo falla después se deshace todo.
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)


# --- Jornadas y congresos ---------------------------------------------------------

class AsistenciaViewSet(BaseViewSet):
    """Asistencias a jornadas y congresos. El alta y la edición aceptan evento_nueva (ver AsistenciaSerializer)."""

    queryset = Asistencia.objects.select_related("empleado", "evento")
    search_fields = [
        "empleado__nombre__unaccent",
        "empleado__apellido1__unaccent",
        "empleado__apellido2__unaccent",
        "empleado__num_empleado",
        "evento__nombre__unaccent",
    ]
    ordering_fields = ["fecha_inicio", "fecha_fin", "empleado__apellido1", "evento__nombre"]

    def get_serializer_class(self):
        return AsistenciaResumenSerializer if self.action == "list" else AsistenciaSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            # Orden explícito, igual que en los demás listados: la paginación no repite filas.
            qs = qs.order_by("-fecha_inicio", "id")
        return qs

    # El serializer crea el evento nuevo al validar. Con la transacción, si la
    # validación del modelo falla después se deshace todo.
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)


class CatalogoBuscableViewSet(viewsets.ReadOnlyModelViewSet):
    """Catálogo de solo lectura, paginado y con ?search=, para los buscadores del formulario.

    Las instituciones y servicios no se crean ni se editan aquí: nacen al guardar
    una estancia (ver EstanciaSerializer).
    """

    permission_classes = [PermisosPorModelo]
    search_fields = ["nombre__unaccent"]


class InstitucionViewSet(CatalogoBuscableViewSet):
    serializer_class = InstitucionSerializer
    queryset = Institucion.objects.order_by("nombre", "id")


class EventoViewSet(CatalogoBuscableViewSet):
    serializer_class = EventoSerializer
    queryset = Evento.objects.order_by("nombre", "id")


class ServicioViewSet(CatalogoBuscableViewSet):
    serializer_class = ServicioSerializer
    queryset = Servicio.objects.order_by("nombre", "id")


# --- Catálogos para desplegables (sin paginar) -------------------------------

class SedeViewSet(BaseViewSet):
    serializer_class = SedeSerializer
    queryset = Sede.objects.all()
    pagination_class = None
    mensaje_borrado_protegido = "No se puede borrar una sede con empleados asignados."


class ModalidadViewSet(BaseViewSet):
    serializer_class = ModalidadSerializer
    queryset = Modalidad.objects.all()
    pagination_class = None
    mensaje_borrado_protegido = "No se puede borrar una modalidad con cursos asignados."


class TipoContratoViewSet(BaseViewSet):
    serializer_class = TipoContratoSerializer
    queryset = TipoContrato.objects.all()
    pagination_class = None
    mensaje_borrado_protegido = "No se puede borrar un tipo de contrato con empleados asignados."


# --- Autenticación (sesión de Django + CSRF) ---------------------------------

def datos_usuario(user):
    return {
        "username": user.username,
        "nombre": user.get_full_name() or user.username,
        "grupos": list(user.groups.values_list("name", flat=True)),
        # El frontend lo usa para mostrar/ocultar botones de edición.
        # La seguridad real la imponen los permisos en cada endpoint.
        "puede_editar": user.has_perm("formacion.change_empleado"),
    }


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """GET: deja la cookie cf_csrftoken en el navegador antes del login."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"detail": "ok"})


class LoginView(APIView):
    """POST {username, password} con la cabecera X-CSRFToken."""

    authentication_classes = [SesionConCsrfSiempre]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        user = authenticate(
            request,
            username=request.data.get("username", ""),
            password=request.data.get("password", ""),
        )
        if user is None:
            return Response(
                {"detail": "Usuario o contraseña incorrectos."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        login(request, user)
        return Response(datos_usuario(user))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """GET: usuario actual. Devuelve 401 si no hay sesión iniciada."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(datos_usuario(request.user))