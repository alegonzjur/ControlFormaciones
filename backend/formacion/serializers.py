from copy import copy

from django.core.exceptions import NON_FIELD_ERRORS
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error
from rest_framework.settings import api_settings

from .models import (
    Asistencia,
    Curso,
    Empleado,
    Estancia,
    Evento,
    Formacion,
    Institucion,
    Modalidad,
    Sede,
    Servicio,
    TipoContrato,
)


class ValidacionModeloMixin:
    """Ejecuta las validaciones del modelo (full_clean) desde DRF.

    DRF NO llama a model.full_clean(). Sin este mixin:
    - Formacion.clean() (fecha no futura) nunca se ejecutaría.
    - Las restricciones con Lower() (curso "EXCEL" duplicado) solo las
      detectaría la base de datos, con un error 500 en lugar de un 400.
    """

    def validate(self, attrs):
        attrs = super().validate(attrs)
        # Copia para no modificar la instancia real si la validación falla
        instancia = copy(self.instance) if self.instance else self.Meta.model()
        for campo, valor in attrs.items():
            setattr(instancia, campo, valor)
        try:
            instancia.full_clean()
        except DjangoValidationError as exc:
            errores = as_serializer_error(exc)
            # Django usa "__all__" para errores generales y DRF usa
            # "non_field_errors": unificamos para que React maneje una sola clave.
            if NON_FIELD_ERRORS in errores:
                errores[api_settings.NON_FIELD_ERRORS_KEY] = errores.pop(NON_FIELD_ERRORS)
            raise serializers.ValidationError(errores)
        return attrs


# --- Catálogos auxiliares ----------------------------------------------------

class SedeSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = Sede
        fields = ["id", "nombre"]


class TipoContratoSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = TipoContrato
        fields = ["id", "nombre"]


class ModalidadSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = Modalidad
        fields = ["id", "nombre"]


# --- Formación vista desde cada lado (solo lectura, anidada) -----------------

class FormacionDeEmpleadoSerializer(serializers.ModelSerializer):
    """Una fila de la ficha del empleado: qué curso hizo."""

    curso_nombre = serializers.CharField(source="curso.nombre", read_only=True)

    class Meta:
        model = Formacion
        fields = ["id", "curso", "curso_nombre", "nivel", "horas", "fecha_realizacion"]


class FormacionDeCursoSerializer(serializers.ModelSerializer):
    """Una fila de la ficha del curso: quién lo hizo."""

    empleado_nombre = serializers.CharField(source="empleado.nombre_completo", read_only=True)
    empleado_activo = serializers.BooleanField(source="empleado.activo", read_only=True)

    class Meta:
        model = Formacion
        fields = [
            "id",
            "empleado",
            "empleado_nombre",
            "empleado_activo",
            "nivel",
            "horas",
            "fecha_realizacion",
        ]


# --- Formación (alta / edición) ----------------------------------------------

class FormacionSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = Formacion
        fields = ["id", "empleado", "curso", "nivel", "horas", "fecha_realizacion"]


# --- Estancias (alta / edición) ------------------------------------------------

def _resolver_catalogo(modelo, existente, nombre, campo):
    """Devuelve la institución/servicio que corresponde a una estancia.

    Si llega `nombre`, reutiliza el registro que coincida ignorando mayúsculas,
    acentos y espacios repetidos, o lo crea. Si no, devuelve `existente` (el id
    elegido), que es obligatorio.
    """
    if nombre is None:
        if existente is None:
            raise serializers.ValidationError({campo: "Este campo es obligatorio."})
        return existente
    nombre = " ".join(nombre.split())
    if not nombre:
        raise serializers.ValidationError({campo: "Escribe un nombre."})
    coincidencia = modelo.objects.filter(nombre__unaccent__iexact=nombre).first()
    return coincidencia or modelo.objects.create(nombre=nombre)


class EstanciaSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    """Alta y edición de una estancia.

    Institución y servicio se envían como id (`institucion`, `servicio`) o, si
    todavía no existen, como nombre (`institucion_nueva`, `servicio_nueva`).
    """

    institucion = serializers.PrimaryKeyRelatedField(
        queryset=Institucion.objects.all(), required=False, allow_null=True
    )
    servicio = serializers.PrimaryKeyRelatedField(
        queryset=Servicio.objects.all(), required=False, allow_null=True
    )
    institucion_nueva = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=100
    )
    servicio_nueva = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=100
    )
    institucion_nombre = serializers.CharField(source="institucion.nombre", read_only=True)
    servicio_nombre = serializers.CharField(source="servicio.nombre", read_only=True)

    class Meta:
        model = Estancia
        fields = [
            "id",
            "empleado",
            "institucion",
            "institucion_nombre",
            "institucion_nueva",
            "servicio",
            "servicio_nombre",
            "servicio_nueva",
            "fecha_inicio",
            "fecha_fin",
        ]

    def validate(self, attrs):
        # Aquí se CREAN la institución y el servicio nuevos. Si la validación del
        # modelo falla después, el viewset (create/update en transaction.atomic)
        # revierte la creación y no quedan registros huérfanos.
        errores = {}
        for campo, modelo in (("institucion", Institucion), ("servicio", Servicio)):
            nombre = attrs.pop(f"{campo}_nueva", None)
            # El formulario envía "" junto al id cuando se elige un registro existente
            if not nombre and attrs.get(campo) is not None:
                nombre = None
            try:
                attrs[campo] = _resolver_catalogo(modelo, attrs.get(campo), nombre, campo)
            except serializers.ValidationError as exc:
                errores.update(exc.detail)
        if errores:
            raise serializers.ValidationError(errores)
        return super().validate(attrs)


# --- Jornadas y congresos (alta / edición) ---------------------------------------

class AsistenciaSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    """Alta y edición de una asistencia a una jornada o congreso.

    El evento se envía como id (`evento`) o, si todavía no existe, como nombre
    (`evento_nueva`), igual que institución y servicio en EstanciaSerializer.
    """

    evento = serializers.PrimaryKeyRelatedField(
        queryset=Evento.objects.all(), required=False, allow_null=True
    )
    evento_nueva = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=100
    )
    evento_nombre = serializers.CharField(source="evento.nombre", read_only=True)

    class Meta:
        model = Asistencia
        fields = [
            "id",
            "empleado",
            "evento",
            "evento_nombre",
            "evento_nueva",
            "fecha_inicio",
            "fecha_fin",
        ]

    def validate(self, attrs):
        # Aquí se CREA el evento nuevo; la atomicidad la da el viewset (create/update
        # en transaction.atomic): si la validación del modelo falla después, se revierte.
        nombre = attrs.pop("evento_nueva", None)
        # El formulario envía "" junto al id cuando se elige un evento existente
        if not nombre and attrs.get("evento") is not None:
            nombre = None
        attrs["evento"] = _resolver_catalogo(Evento, attrs.get("evento"), nombre, "evento")
        return super().validate(attrs)


class EstanciaResumenSerializer(serializers.ModelSerializer):
    """Una fila del listado de estancias."""

    empleado_nombre = serializers.CharField(source="empleado.nombre_completo", read_only=True)
    empleado_activo = serializers.BooleanField(source="empleado.activo", read_only=True)
    institucion_nombre = serializers.CharField(source="institucion.nombre", read_only=True)
    servicio_nombre = serializers.CharField(source="servicio.nombre", read_only=True)

    class Meta:
        model = Estancia
        fields = [
            "id",
            "empleado",
            "empleado_nombre",
            "empleado_activo",
            "institucion",
            "institucion_nombre",
            "servicio",
            "servicio_nombre",
            "fecha_inicio",
            "fecha_fin",
        ]


class EstanciaDeEmpleadoSerializer(serializers.ModelSerializer):
    """Una fila de la ficha del empleado: dónde y cuándo hizo la estancia."""

    institucion_nombre = serializers.CharField(source="institucion.nombre", read_only=True)
    servicio_nombre = serializers.CharField(source="servicio.nombre", read_only=True)

    class Meta:
        model = Estancia
        fields = [
            "id",
            "institucion",
            "institucion_nombre",
            "servicio",
            "servicio_nombre",
            "fecha_inicio",
            "fecha_fin",
        ]


class AsistenciaResumenSerializer(serializers.ModelSerializer):
    """Una fila del listado de jornadas y congresos."""

    empleado_nombre = serializers.CharField(source="empleado.nombre_completo", read_only=True)
    empleado_activo = serializers.BooleanField(source="empleado.activo", read_only=True)
    evento_nombre = serializers.CharField(source="evento.nombre", read_only=True)

    class Meta:
        model = Asistencia
        fields = [
            "id",
            "empleado",
            "empleado_nombre",
            "empleado_activo",
            "evento",
            "evento_nombre",
            "fecha_inicio",
            "fecha_fin",
        ]


class AsistenciaDeEmpleadoSerializer(serializers.ModelSerializer):
    """Una fila de la ficha del empleado: a qué evento asistió y cuándo."""

    evento_nombre = serializers.CharField(source="evento.nombre", read_only=True)

    class Meta:
        model = Asistencia
        fields = ["id", "evento", "evento_nombre", "fecha_inicio", "fecha_fin"]


class EventoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evento
        fields = ["id", "nombre"]


class InstitucionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Institucion
        fields = ["id", "nombre"]


class ServicioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Servicio
        fields = ["id", "nombre"]


# --- Empleados -----------------------------------------------------------------

class EmpleadoResumenSerializer(serializers.ModelSerializer):
    """Tarjeta resumen del listado/búsqueda."""

    nombre_completo = serializers.CharField(read_only=True)
    sede = serializers.CharField(source="sede.nombre", read_only=True)
    contrato = serializers.CharField(source="contrato.nombre", read_only=True, default=None)
    activo = serializers.BooleanField(read_only=True)
    # Calculados en la consulta (annotate) de la vista
    num_cursos = serializers.IntegerField(read_only=True)
    total_horas = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Empleado
        fields = [
            "id",
            "num_empleado",
            "nombre_completo",
            "grupo_profesional",
            "sede",
            "contrato",
            "fecha_antiguedad",
            "fecha_baja",
            "activo",
            "num_cursos",
            "total_horas",
        ]


class EmpleadoSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    """Ficha completa: lectura del detalle y alta/edición del empleado.

    Para escribir, sede y contrato se envían como id. Para leer, se añaden
    sus nombres y la lista de formaciones (de solo lectura: los cursos se
    añaden o quitan con /api/formaciones/).
    """

    nombre_completo = serializers.CharField(read_only=True)
    sede_nombre = serializers.CharField(source="sede.nombre", read_only=True)
    contrato_nombre = serializers.CharField(source="contrato.nombre", read_only=True, default=None)
    activo = serializers.BooleanField(read_only=True)
    formaciones = FormacionDeEmpleadoSerializer(many=True, read_only=True)
    estancias = EstanciaDeEmpleadoSerializer(many=True, read_only=True)
    asistencias = AsistenciaDeEmpleadoSerializer(many=True, read_only=True)

    class Meta:
        model = Empleado
        fields = [
            "id",
            "num_empleado",
            "nombre",
            "apellido1",
            "apellido2",
            "nombre_completo",
            "grupo_profesional",
            "sede",
            "sede_nombre",
            "contrato",
            "contrato_nombre",
            "fecha_antiguedad",
            "fecha_baja",
            "activo",
            "formaciones",
            "estancias",
            "asistencias",
        ]


# --- Cursos --------------------------------------------------------------------

class CursoResumenSerializer(serializers.ModelSerializer):
    num_empleados = serializers.IntegerField(read_only=True)
    modalidad_nombre = serializers.CharField(source="modalidad.nombre", read_only=True, default=None)

    class Meta:
        model = Curso
        fields = ["id", "nombre", "modalidad", "modalidad_nombre", "num_empleados"]


class CursoSerializer(ValidacionModeloMixin, serializers.ModelSerializer):
    modalidad_nombre = serializers.CharField(source="modalidad.nombre", read_only=True, default=None)
    formaciones = FormacionDeCursoSerializer(many=True, read_only=True)

    class Meta:
        model = Curso
        fields = ["id", "nombre", "modalidad", "modalidad_nombre", "formaciones"]