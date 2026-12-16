"""Migración de datos: da permisos sobre Institución, Servicio y Estancia a los grupos existentes.

Los roles de 0002 y 0005 no conocían estos modelos. Administrador recibe todos los
permisos de esos modelos y Lector solo los de consulta (view_).
"""

from django.contrib.auth.management import create_permissions
from django.db import migrations

MODELOS = ["institucion", "servicio", "estancia"]


def dar_permisos(apps, schema_editor):
    # Los permisos del modelo nuevo aún no existen (los crea post_migrate,
    # que va después): se fuerzan aquí, igual que en 0002_roles.
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")

    permisos = Permission.objects.filter(
        content_type__app_label="formacion",
        content_type__model__in=MODELOS,
    )

    administrador, _ = Group.objects.get_or_create(name="Administrador")
    administrador.permissions.add(*permisos)

    lector, _ = Group.objects.get_or_create(name="Lector")
    lector.permissions.add(*permisos.filter(codename__startswith="view_"))


def quitar_permisos(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    permisos = Permission.objects.filter(
        content_type__app_label="formacion",
        content_type__model__in=MODELOS,
    )
    for grupo in Group.objects.filter(name__in=["Administrador", "Lector"]):
        grupo.permissions.remove(*permisos)


class Migration(migrations.Migration):
    dependencies = [
        ("formacion", "0009_estancias"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.RunPython(dar_permisos, quitar_permisos),
    ]
