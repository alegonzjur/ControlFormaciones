"""Generación de ficheros Excel (.xlsx) y registro de cada exportación."""

from datetime import date
from io import BytesIO

import xlsxwriter
from django.http import HttpResponse
from django.utils import timezone

from .models import Exportacion

TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Tipos de columna
TEXTO, ENTERO, DECIMAL, FECHA = "texto", "entero", "decimal", "fecha"


def construir_xlsx(hoja, columnas, filas):
    """Devuelve los bytes de un .xlsx con una sola hoja.

    columnas: lista de (título, tipo, ancho). filas: iterable de secuencias
    con un valor por columna (None = celda vacía).

    Los textos se escriben siempre con write_string: un curso llamado
    "=1+1" se guarda como texto y Excel nunca lo evalúa como fórmula. Fechas y
    horas van como valores reales de Excel para que ordenen y sumen bien. El
    nº de empleado es texto, así no pierde ceros a la izquierda.
    """
    salida = BytesIO()
    libro = xlsxwriter.Workbook(salida, {"in_memory": True})
    libro.set_properties({"title": hoja, "author": "Control de formación"})
    hoja_xl = libro.add_worksheet(hoja[:31])  # Excel limita el nombre a 31 caracteres

    f_cabecera = libro.add_format({"bold": True, "bg_color": "#E8EEF2", "bottom": 1, "valign": "top"})
    f_fecha = libro.add_format({"num_format": "dd/mm/yyyy", "align": "left"})

    for c, (titulo, _tipo, ancho) in enumerate(columnas):
        hoja_xl.write_string(0, c, titulo, f_cabecera)
        hoja_xl.set_column(c, c, ancho)

    n = 0
    for n, fila in enumerate(filas, start=1):
        for c, valor in enumerate(fila):
            if valor is None or valor == "":
                continue
            tipo = columnas[c][1]
            if tipo == FECHA and isinstance(valor, date):
                hoja_xl.write_datetime(n, c, valor, f_fecha)
            elif tipo in (ENTERO, DECIMAL):
                hoja_xl.write_number(n, c, float(valor))
            else:
                hoja_xl.write_string(n, c, str(valor))

    hoja_xl.freeze_panes(1, 0)
    hoja_xl.autofilter(0, 0, max(n, 1), len(columnas) - 1)
    libro.close()
    return salida.getvalue()


def _ip_de(request):
    return request.META.get("REMOTE_ADDR") or None


def respuesta_xlsx(request, tipo, nombre_base, contenido, filtros, num_filas):
    """Registra la exportación y devuelve el fichero.

    El registro se guarda ANTES de entregar el fichero: si no se pudiera
    anotar, la descarga falla (500) en lugar de salir sin dejar rastro.
    """
    Exportacion.objects.create(
        usuario=request.user,
        nombre_usuario=request.user.get_username(),
        tipo=tipo,
        filtros={k: v for k, v in filtros.items() if v not in (None, "")},
        num_filas=num_filas,
        ip=_ip_de(request),
    )
    respuesta = HttpResponse(contenido, content_type=TIPO_XLSX)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre_base}_{timezone.localdate():%Y-%m-%d}.xlsx"'
    respuesta["Cache-Control"] = "no-store"  # datos personales: que no se queden en cachés
    return respuesta
