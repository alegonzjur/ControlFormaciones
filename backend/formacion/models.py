from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.utils import timezone


# --- Catálogos auxiliares ----------------------------------------------------

class Sede(models.Model):
    nombre = models.CharField("nombre", max_length=100)

    class Meta:
        verbose_name = "sede"
        verbose_name_plural = "sedes"
        ordering = ["nombre"]
        constraints = [
            # Único sin distinguir mayúsculas: "Bormujos" == "bormujos"
            models.UniqueConstraint(
                Lower("nombre"),
                name="sede_nombre_unico",
                violation_error_message="Ya existe una sede con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class TipoContrato(models.Model):
    nombre = models.CharField("nombre", max_length=100)

    class Meta:
        verbose_name = "tipo de contrato"
        verbose_name_plural = "tipos de contrato"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="tipocontrato_nombre_unico",
                violation_error_message="Ya existe un tipo de contrato con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


# --- Entidades principales ---------------------------------------------------

class Empleado(models.Model):
    class GrupoProfesional(models.TextChoices):
        PAS = "PAS", "PAS"
        PDI = "PDI", "PDI"

    # El id autoincremental lo crea Django automáticamente.
    num_empleado = models.CharField(
        "nº de empleado",
        max_length=20,
        unique=True,
        null=True,   # NULL (no '') cuando está vacío: así varios vacíos no chocan con unique
        blank=True,
    )
    nombre = models.CharField("nombre", max_length=100)
    apellido1 = models.CharField("primer apellido", max_length=100)
    apellido2 = models.CharField("segundo apellido", max_length=100, blank=True)
    grupo_profesional = models.CharField(
        "grupo profesional",
        max_length=3,
        choices=GrupoProfesional.choices,
    )
    sede = models.ForeignKey(Sede, on_delete=models.PROTECT, related_name="empleados")
    # Opcional: en los datos de origen faltaba para parte de la plantilla.
    contrato = models.ForeignKey(
        TipoContrato,
        on_delete=models.PROTECT,
        related_name="empleados",
        verbose_name="contrato",
        null=True,
        blank=True,
    )
    # Opcional: en los datos de origen faltaba para parte de la plantilla.
    fecha_antiguedad = models.DateField("fecha de antigüedad", null=True, blank=True)
    fecha_baja = models.DateField("fecha de baja", null=True, blank=True)

    class Meta:
        verbose_name = "empleado"
        verbose_name_plural = "empleados"
        ordering = ["apellido1", "apellido2", "nombre"]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_baja__isnull=True) | Q(fecha_baja__gte=F("fecha_antiguedad")),
                name="empleado_baja_posterior_antiguedad",
                violation_error_message="La fecha de baja no puede ser anterior a la de antigüedad.",
            ),
        ]

    def __str__(self):
        return self.nombre_completo

    @property
    def nombre_completo(self):
        """Formato 'Apellido1 Apellido2, Nombre'."""
        apellidos = " ".join(p for p in (self.apellido1, self.apellido2) if p)
        return f"{apellidos}, {self.nombre}"

    @property
    def activo(self):
        """Activo = sin fecha de baja. Se calcula; no se guarda para que no pueda contradecirse."""
        return self.fecha_baja is None


class Modalidad(models.Model):
    """Cómo se imparte un curso (presencial, online...). Catálogo editable."""

    nombre = models.CharField("nombre", max_length=100)

    class Meta:
        verbose_name = "modalidad"
        verbose_name_plural = "modalidades"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="modalidad_nombre_unico",
                violation_error_message="Ya existe una modalidad con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class Curso(models.Model):
    nombre = models.CharField("nombre", max_length=200)
    # Opcional: los cursos anteriores a este campo quedan sin modalidad.
    modalidad = models.ForeignKey(
        Modalidad,
        on_delete=models.PROTECT,
        related_name="cursos",
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "curso"
        verbose_name_plural = "cursos"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="curso_nombre_unico",
                violation_error_message="Ya existe un curso con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class Formacion(models.Model):
    """Un curso completado por un empleado (tabla intermedia Empleado <-> Curso)."""

    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="formaciones")
    curso = models.ForeignKey(Curso, on_delete=models.PROTECT, related_name="formaciones")
    # Opcional: '' (no NULL) para cursos sin nivel, así la restricción de
    # duplicados también funciona en ese caso (en SQL, NULL != NULL).
    nivel = models.CharField("nivel", max_length=20, blank=True)
    # Horas y fecha son opcionales: parte de los datos de origen no las traía.
    horas = models.DecimalField(
        "horas", max_digits=6, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    fecha_realizacion = models.DateField("fecha de realización", null=True, blank=True)

    class Meta:
        verbose_name = "formación"
        verbose_name_plural = "formaciones"
        # Las formaciones sin fecha van al final (por defecto PostgreSQL las pondría primero)
        ordering = [F("fecha_realizacion").desc(nulls_last=True)]
        constraints = [
            models.UniqueConstraint(
                # Con la fecha: un curso puede repetirse (renovaciones) en fechas distintas;
                # lo que no se admite es la misma formación registrada dos veces.
                fields=["empleado", "curso", "nivel", "fecha_realizacion"],
                name="formacion_sin_duplicados",
                violation_error_message="Este empleado ya tiene registrado este curso con ese nivel en esa fecha.",
            ),
            # En SQL NULL != NULL: sin esto, la misma formación SIN fecha podría registrarse varias veces.
            models.UniqueConstraint(
                fields=["empleado", "curso", "nivel"],
                condition=Q(fecha_realizacion__isnull=True),
                name="formacion_sin_fecha_sin_duplicados",
                violation_error_message="Este empleado ya tiene registrado este curso con ese nivel sin fecha.",
            ),
        ]

    def __str__(self):
        nivel = f" (nivel {self.nivel})" if self.nivel else ""
        return f"{self.empleado} – {self.curso}{nivel}"

    def clean(self):
        # Solo se registran cursos completados: la fecha no puede ser futura.
        # Va aquí y no como CheckConstraint porque "hoy" cambia cada día.
        if self.fecha_realizacion and self.fecha_realizacion > timezone.localdate():
            raise ValidationError(
                {"fecha_realizacion": "La fecha de realización no puede ser futura."}
            )


# --- Estancias ----------------------------------------------------------------

class Institucion(models.Model):
    """Centro donde se realiza una estancia. Catálogo que crece al registrar estancias."""

    nombre = models.CharField("nombre", max_length=100)

    class Meta:
        verbose_name = "institución"
        verbose_name_plural = "instituciones"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="institucion_nombre_unico",
                violation_error_message="Ya existe una institución con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class Servicio(models.Model):
    """Servicio o unidad en la que se hace la estancia; común a todas las instituciones."""

    nombre = models.CharField("nombre", max_length=100)

    class Meta:
        verbose_name = "servicio"
        verbose_name_plural = "servicios"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="servicio_nombre_unico",
                violation_error_message="Ya existe un servicio con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class Estancia(models.Model):
    """Periodo que un empleado pasa en un servicio de una institución."""

    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="estancias")
    institucion = models.ForeignKey(
        Institucion, on_delete=models.PROTECT, related_name="estancias", verbose_name="institución"
    )
    servicio = models.ForeignKey(Servicio, on_delete=models.PROTECT, related_name="estancias")
    fecha_inicio = models.DateField("fecha de inicio")
    # Vacía mientras la estancia sigue en curso. Se admiten fechas futuras (estancias previstas).
    fecha_fin = models.DateField("fecha de fin", null=True, blank=True)

    class Meta:
        verbose_name = "estancia"
        verbose_name_plural = "estancias"
        ordering = ["-fecha_inicio", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=F("fecha_inicio")),
                name="estancia_fin_posterior_inicio",
                violation_error_message="La fecha de fin no puede ser anterior a la de inicio.",
            ),
            models.UniqueConstraint(
                fields=["empleado", "institucion", "servicio", "fecha_inicio"],
                name="estancia_sin_duplicados",
                violation_error_message="Este empleado ya tiene registrada esta estancia con esa fecha de inicio.",
            ),
        ]

    def __str__(self):
        return f"{self.empleado} – {self.institucion} ({self.servicio})"


# --- Jornadas y congresos -----------------------------------------------------

class Evento(models.Model):
    """Jornada o congreso al que se asiste. Catálogo que crece al registrar asistencias."""

    nombre = models.CharField("nombre", max_length=100)

    class Meta:
        verbose_name = "evento"
        verbose_name_plural = "eventos"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                name="evento_nombre_unico",
                violation_error_message="Ya existe un evento con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class Asistencia(models.Model):
    """Asistencia de un empleado a una jornada o congreso, con sus fechas."""

    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="asistencias")
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name="asistencias")
    fecha_inicio = models.DateField("fecha de inicio")
    # Vacía mientras el evento sigue en curso. Se admiten fechas futuras (asistencias previstas).
    fecha_fin = models.DateField("fecha de fin", null=True, blank=True)

    class Meta:
        verbose_name = "asistencia a jornada o congreso"
        verbose_name_plural = "asistencias a jornadas y congresos"
        ordering = ["-fecha_inicio", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=F("fecha_inicio")),
                name="asistencia_fin_posterior_inicio",
                violation_error_message="La fecha de fin no puede ser anterior a la de inicio.",
            ),
            models.UniqueConstraint(
                fields=["empleado", "evento", "fecha_inicio"],
                name="asistencia_sin_duplicados",
                violation_error_message="Este empleado ya tiene registrado este evento con esa fecha de inicio.",
            ),
        ]

    def __str__(self):
        return f"{self.empleado} – {self.evento}"


# --- Registro de exportaciones -----------------------------------------------

class Exportacion(models.Model):
    """Quién descargó qué Excel y cuándo (los datos de empleados son personales)."""

    class Tipo(models.TextChoices):
        FORMACIONES = "formaciones", "Formaciones"
        EMPLEADOS = "empleados", "Empleados"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="exportaciones",
    )
    # Copia del nombre de usuario: el registro sigue siendo legible si se borra el usuario.
    nombre_usuario = models.CharField("usuario", max_length=150)
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    filtros = models.JSONField("filtros aplicados", default=dict, blank=True)
    num_filas = models.PositiveIntegerField("filas exportadas")
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    fecha = models.DateTimeField("fecha", auto_now_add=True)

    class Meta:
        verbose_name = "exportación"
        verbose_name_plural = "exportaciones"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.nombre_usuario} – {self.get_tipo_display()} ({self.fecha:%d/%m/%Y %H:%M})"


class Importacion(models.Model):
    """Carga masiva desde Excel (comando importar_excel --confirmar)."""

    fichero = models.CharField("fichero", max_length=255)
    usuario_so = models.CharField("usuario del sistema", max_length=150)
    resumen = models.JSONField("resumen", default=dict)
    fecha = models.DateTimeField("fecha", auto_now_add=True)

    class Meta:
        verbose_name = "importación"
        verbose_name_plural = "importaciones"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.fichero} ({self.fecha:%d/%m/%Y %H:%M})"
