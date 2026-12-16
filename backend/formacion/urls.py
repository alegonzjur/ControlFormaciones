from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("empleados", views.EmpleadoViewSet, basename="empleado")
router.register("cursos", views.CursoViewSet, basename="curso")
router.register("formaciones", views.FormacionViewSet, basename="formacion")
router.register("estancias", views.EstanciaViewSet, basename="estancia")
router.register("instituciones", views.InstitucionViewSet, basename="institucion")
router.register("eventos", views.EventoViewSet, basename="evento")
router.register("servicios", views.ServicioViewSet, basename="servicio")
router.register("asistencias", views.AsistenciaViewSet, basename="asistencia")
router.register("sedes", views.SedeViewSet, basename="sede")
router.register("contratos", views.TipoContratoViewSet, basename="contrato")
router.register("modalidades", views.ModalidadViewSet, basename="modalidad")

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view()),
    path("auth/login/", views.LoginView.as_view()),
    path("auth/logout/", views.LogoutView.as_view()),
    path("auth/me/", views.MeView.as_view()),
    *router.urls,
]