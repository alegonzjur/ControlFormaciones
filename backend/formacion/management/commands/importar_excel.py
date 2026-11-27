"""Carga el Excel «CONTROL ACTIVIDADES FORMATIVAS» en la base de datos.

    python manage.py importar_excel "../database/CONTROL ACTIVIDADES FORMATIVAS.xlsx"
    python manage.py importar_excel "<fichero>" --confirmar

Sin --confirmar es una SIMULACIÓN: hace todo el proceso dentro de una
transacción y la revierte, así que el informe muestra exactamente lo que
ocurriría, sin tocar la base de datos. Se puede repetir: lo ya importado se
reconoce y no se duplica.
"""

import getpass
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from formacion.importacion import importar
from formacion.models import Importacion

EJEMPLOS_POR_CATEGORIA = 8


class Command(BaseCommand):
    help = "Importa empleados, cursos y formaciones desde el Excel de actividades formativas."

    def add_arguments(self, parser):
        parser.add_argument("fichero", help="Ruta del .xlsx")
        parser.add_argument("--confirmar", action="store_true",
                            help="Escribe en la base de datos (sin esta opción solo se simula)")
        parser.add_argument("--todo", action="store_true",
                            help="Lista todas las filas con incidencias, no solo unos ejemplos")

    def handle(self, *args, fichero, confirmar, todo, **opciones):
        ruta = Path(fichero)
        if not ruta.is_file():
            raise CommandError(f"No existe el fichero: {ruta}")

        with transaction.atomic():
            informe = importar(ruta)
            if not confirmar:
                transaction.set_rollback(True)

        self._mostrar(informe, todo)
        if confirmar:
            Importacion.objects.create(
                fichero=ruta.name, usuario_so=getpass.getuser(), resumen=informe.resumen(),
            )
            self.stdout.write(self.style.SUCCESS("\nImportación realizada y registrada."))
        else:
            self.stdout.write(self.style.WARNING(
                "\nSIMULACIÓN: no se ha escrito nada. Añade --confirmar para importar de verdad."))

    def _mostrar(self, informe, todo):
        w = self.stdout.write
        w(self.style.MIGRATE_HEADING("\nSe crearían / se crean:"))
        for nombre, n in sorted(informe.creados.items()):
            w(f"  {nombre:<20}{n:>6}")
        if informe.existentes:
            w(self.style.MIGRATE_HEADING("Ya existían (no se tocan):"))
            for nombre, n in sorted(informe.existentes.items()):
                w(f"  {nombre:<20}{n:>6}")
        if informe.incidencias:
            w(self.style.MIGRATE_HEADING("\nNo se importa / a revisar:"))
        for categoria, filas in sorted(informe.incidencias.items()):
            por_hoja = ", ".join(f"{h}: {n}" for h, n in sorted(Counter(f[0] for f in filas).items()))
            w(self.style.WARNING(f"\n  {categoria}: {len(filas)}  ({por_hoja})"))
            for hoja_, fila, detalle in (filas if todo else filas[:EJEMPLOS_POR_CATEGORIA]):
                w(f"    [{hoja_} fila {fila}] {detalle}")
            if not todo and len(filas) > EJEMPLOS_POR_CATEGORIA:
                w(f"    … y {len(filas) - EJEMPLOS_POR_CATEGORIA} más (usa --todo)")
