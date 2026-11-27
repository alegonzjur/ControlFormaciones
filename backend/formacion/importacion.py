"""Carga única del Excel «CONTROL ACTIVIDADES FORMATIVAS» en la base de datos.

Estructura del libro (ver el comando `importar_excel`):
- «Técnico» es el PADRÓN: una fila por empleado con grupo, sede, contrato,
  antigüedad y baja. Es la única fuente de datos de empleado; las demás hojas
  los repiten por fórmula.
- «Formación Continuada», «ESCUELAHOSPIT» y «Ética» aportan formaciones. La
  modalidad sale de la columna «Modalidad» (Formación Continuada) o de la propia
  pestaña (Escuela de Hospitalidad, Ética).
- Estancias, Jornadas y las tablas dinámicas se ignoran.

Regla general: NUNCA se inventan datos. Una fila a la que le falta algo
obligatorio (empleado sin padrón, grupo, sede...) se salta y queda en el
informe con su hoja y su fila. Lo que es opcional en el modelo (antigüedad,
contrato, horas, fecha) se importa vacío y se avisa, para completarlo después.

Todo se ejecuta dentro de una transacción; el comando la revierte en la
simulación, así que el informe es exactamente lo que ocurriría de verdad.
"""

import re
import unicodedata
import warnings
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import openpyxl
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Curso, Empleado, Formacion, Modalidad, Sede, TipoContrato

MODALIDAD_ESCUELA = "Escuela de Hospitalidad"
MODALIDAD_ETICA = "Ética"
MODALIDAD_FC_POR_DEFECTO = "Formación Continuada"


# --- Utilidades ---------------------------------------------------------------

def clave(texto):
    """Forma comparable de un texto: sin tildes, mayúsculas, puntuación ni espacios de más.

    "BEOBIDE CONDE . MÓNICA " y "Beobide Conde, Mónica" dan la misma clave.
    """
    s = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    s = re.sub(r"[.,;]", " ", s.lower())
    return " ".join(s.split())


def limpiar(valor):
    """Texto sin espacios sobrantes; None si está vacío (o es el 0 de una fórmula)."""
    if valor is None:
        return None
    texto = " ".join(str(valor).split())
    return None if texto in ("", "0") else texto


def a_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return None


def contrato_canonico(texto):
    """Unifica las variantes con que está escrito el tipo de contrato."""
    c = clave(texto)
    if c.startswith("indef"):
        return "Indefinido"
    if c.startswith("fijo dis") or c.startswith("fijo dic"):
        return "Fijo discontinuo"
    if c.startswith("obra y servicio"):
        return "Obra y servicio"
    if c.startswith("interin"):
        return "Interinidad"
    return texto


def partir_nombre(texto):
    """'Apellidos, Nombre' -> (apellido1, apellido2, nombre), o None si no tiene coma.

    Con exactamente dos palabras de apellido se separan; con otro número (apellidos
    compuestos como "De la Torre Montero") todo va en apellido1 en vez de adivinar.
    """
    if "," not in texto:
        return None
    apellidos, nombre = (p.strip() for p in texto.split(",", 1))
    palabras = apellidos.split()
    if not palabras or not nombre:
        return None
    if len(palabras) == 2:
        return palabras[0], palabras[1], nombre
    return " ".join(palabras), "", nombre


class Informe:
    def __init__(self):
        self.creados = Counter()
        self.existentes = Counter()
        self.incidencias = defaultdict(list)  # categoría -> [(hoja, fila, detalle)]

    def anotar(self, categoria, hoja, fila, detalle):
        self.incidencias[categoria].append((hoja, fila, detalle))

    def resumen(self):
        return {
            "creados": dict(self.creados),
            "ya_existian": dict(self.existentes),
            "omitidos": {c: len(v) for c, v in self.incidencias.items()},
        }


def filas_de(ws):
    """(nº de fila de Excel, valores) de cada fila con algún dato, sin la cabecera."""
    for n, valores in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if any(v not in (None, "") for v in valores):
            yield n, valores


def hoja(libro, nombre_clave):
    for ws in libro.worksheets:
        if clave(ws.title) == nombre_clave:
            return ws
    raise ValueError(f"No encuentro la pestaña «{nombre_clave}» en el libro.")


# --- Importación --------------------------------------------------------------

def importar(ruta):
    """Lee el libro y escribe en la base de datos. Debe llamarse dentro de una transacción."""
    informe = Informe()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # aviso inofensivo de openpyxl por las validaciones de datos
        libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)

    empleados = _importar_padron(hoja(libro, "tecnico"), informe)
    filas = []
    filas += _leer_formacion_continuada(hoja(libro, "formacion continuada"))
    filas += _leer_escuela(hoja(libro, "escuelahospit"))
    filas += _leer_etica(hoja(libro, "etica"))
    _importar_formaciones(filas, empleados, informe)
    return informe


def _importar_padron(ws, informe):
    """Crea los empleados del padrón. Devuelve {clave de nombre: Empleado | None}.

    None = está en el padrón pero se omitió por datos incompletos.
    """
    existentes = {
        clave(f"{e.apellido1} {e.apellido2} {e.nombre}"): e for e in Empleado.objects.all()
    }
    sedes = {clave(s.nombre): s for s in Sede.objects.all()}
    contratos = {clave(c.nombre): c for c in TipoContrato.objects.all()}
    mapa = {}
    omitidos = {}  # clave -> incidencia anotada, por si una fila posterior lo completa

    for fila, v in filas_de(ws):
        nombre_orig = limpiar(v[0])
        if not nombre_orig:
            continue  # filas de las listas auxiliares de la derecha, sin empleado
        k = clave(nombre_orig)
        partes = partir_nombre(nombre_orig)
        grupo = (limpiar(v[1]) or "").upper()
        sede_txt, contrato_txt = limpiar(v[2]), limpiar(v[5])

        faltan = []
        if partes is None:
            faltan.append("nombre sin coma «Apellidos, Nombre»")
        if grupo not in Empleado.GrupoProfesional.values:
            faltan.append("grupo profesional")
        if not sede_txt:
            faltan.append("sede")
        if mapa.get(k) is not None:
            informe.anotar("Empleado repetido en el padrón (se usa la primera fila)", ws.title, fila, nombre_orig)
            continue
        if faltan:
            if k not in mapa:  # si ya estaba omitido, la incidencia ya consta
                mapa[k] = None
                omitidos[k] = (ws.title, fila, f"{nombre_orig}: falta {', '.join(faltan)}")
                informe.anotar("Empleado omitido del padrón por datos incompletos", *omitidos[k])
            continue
        if k in omitidos:
            # Una fila anterior del mismo empleado estaba incompleta y esta no: se usa esta.
            informe.incidencias["Empleado omitido del padrón por datos incompletos"].remove(omitidos.pop(k))

        if k in existentes:
            mapa[k] = existentes[k]
            informe.existentes["empleados"] += 1
            continue

        sede = sedes.get(clave(sede_txt))
        if sede is None:
            sede = sedes[clave(sede_txt)] = Sede.objects.create(nombre=sede_txt)
            informe.creados["sedes"] += 1
        contrato = None  # opcional: se importa vacío y se avisa
        if contrato_txt:
            nombre_contrato = contrato_canonico(contrato_txt)
            contrato = contratos.get(clave(nombre_contrato))
            if contrato is None:
                contrato = contratos[clave(nombre_contrato)] = TipoContrato.objects.create(nombre=nombre_contrato)
                informe.creados["tipos de contrato"] += 1
        else:
            informe.anotar("Empleado importado SIN contrato (completar en la aplicación)", ws.title, fila, nombre_orig)

        ap1, ap2, nombre = partes
        empleado = Empleado(
            nombre=nombre, apellido1=ap1, apellido2=ap2, grupo_profesional=grupo,
            sede=sede, contrato=contrato,
            fecha_antiguedad=a_fecha(v[3]),  # '' o texto -> None
            fecha_baja=a_fecha(v[4]),
        )
        try:
            empleado.full_clean()
        except ValidationError as exc:
            mapa[k] = None
            informe.anotar("Empleado omitido del padrón por datos no válidos", ws.title, fila,
                           f"{nombre_orig}: {'; '.join(exc.messages)}")
            continue
        empleado.save()
        mapa[k] = existentes[k] = empleado
        informe.creados["empleados"] += 1
    return mapa


# --- Lectura de las hojas de actividad -------------------------------------------
# Cada fila se normaliza a un dict con las mismas claves.

def _fila(hoja_, fila, nombre, curso, modalidad, nivel, horas, fecha, incompleta=None):
    return {"hoja": hoja_, "fila": fila, "nombre": limpiar(nombre), "curso": limpiar(curso),
            "modalidad": modalidad, "nivel": limpiar(nivel) or "", "horas": horas, "fecha": fecha,
            "incompleta": incompleta}


def _leer_formacion_continuada(ws):
    # A trabajador | G actividad | H modalidad | J inicio | K fin | L horas
    # La fecha de realización es la de FIN: solo se registran cursos completados.
    for fila, v in filas_de(ws):
        if limpiar(v[0]):
            yield _fila(ws.title.strip(), fila, v[0], v[6],
                        limpiar(v[7]) or MODALIDAD_FC_POR_DEFECTO, None, v[11], v[10])


def _leer_escuela(ws):
    # A trabajador | G nivel | H curso | I horas | J fecha. Sin curso = solo figura el empleado.
    for fila, v in filas_de(ws):
        if limpiar(v[0]) and limpiar(v[7]):
            yield _fila(ws.title.strip(), fila, v[0], v[7], MODALIDAD_ESCUELA, v[6], v[8], v[9])


def _leer_etica(ws):
    # A trabajador | E curso | F inscripción | G finalizado. Esta hoja no trae horas.
    # «Finalizado» = «NO» (o vacío) significa que el curso no está terminado: no se importa.
    for fila, v in filas_de(ws):
        if limpiar(v[0]) and limpiar(v[4]):
            fin = v[6]
            sin_terminar = a_fecha(fin) is None and clave(fin or "") in ("", "no")
            yield _fila(ws.title.strip(), fila, v[0], v[4], MODALIDAD_ETICA, None, None, fin,
                        incompleta=f"finalizado = {fin!r}" if sin_terminar else None)


# --- Escritura de formaciones ---------------------------------------------------

def _horas_validas(valor):
    """(horas | None, error | None). Vacío o 0 -> sin horas (opcional); texto raro -> error."""
    if valor in (None, "", 0):
        return None, None
    try:
        horas = Decimal(str(valor)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None, f"horas no numéricas ({valor!r})"
    if not 0 < horas < 10000:
        return None, f"horas fuera de rango ({horas})"
    return horas, None


def _importar_formaciones(filas, empleados, informe):
    modalidades = {clave(m.nombre): m for m in Modalidad.objects.all()}
    cursos = {clave(c.nombre): c for c in Curso.objects.select_related("modalidad")}
    en_base_de_datos = set(Formacion.objects.values_list("empleado_id", "curso_id", "nivel", "fecha_realizacion"))
    ya_registradas = set(en_base_de_datos)
    hoy = timezone.localdate()

    for f in filas:
        h, n = f["hoja"], f["fila"]
        k = clave(f["nombre"])
        if k not in empleados:
            informe.anotar("Empleado que no está en el padrón (Técnico)", h, n, f["nombre"])
            continue
        empleado = empleados[k]
        if empleado is None:
            informe.anotar("Empleado omitido del padrón (ver arriba)", h, n, f["nombre"])
            continue

        if f["incompleta"]:
            informe.anotar("Formación sin importar: curso no finalizado", h, n,
                           f"{f['nombre']} – {f['curso']} ({f['incompleta']})")
            continue
        horas, error_horas = _horas_validas(f["horas"])
        if error_horas:
            informe.anotar("Formación sin importar: horas no válidas", h, n, f"{f['nombre']} – {f['curso']}: {error_horas}")
            continue
        fecha = a_fecha(f["fecha"])
        if fecha is None and limpiar(f["fecha"]):
            # Texto en la columna de fecha ("Homologado"...): se importa sin fecha, avisando.
            informe.anotar("Importada sin fecha (el Excel trae un texto en vez de fecha)", h, n,
                           f"{f['nombre']} – {f['curso']} (valor: {f['fecha']!r})")
        if fecha is not None and fecha > hoy:
            informe.anotar("Formación sin importar: fecha futura", h, n, f"{f['nombre']} – {f['curso']} ({fecha.strftime('%d/%m/%Y') if fecha else 'sin fecha'})")
            continue

        # Modalidad y curso (se reutilizan los existentes; no se modifica ninguno)
        mk = clave(f["modalidad"])
        modalidad = modalidades.get(mk)
        if modalidad is None:
            modalidad = modalidades[mk] = Modalidad.objects.create(nombre=f["modalidad"])
            informe.creados["modalidades"] += 1
        ck = clave(f["curso"])
        curso = cursos.get(ck)
        if curso is None:
            curso = Curso(nombre=f["curso"], modalidad=modalidad)
            try:
                curso.full_clean()
            except ValidationError as exc:
                informe.anotar("Formación sin importar: curso no válido", h, n, f"{f['curso']}: {'; '.join(exc.messages)}")
                continue
            curso.save()
            cursos[ck] = curso
            informe.creados["cursos"] += 1
        elif curso.modalidad_id != modalidad.id:
            actual = curso.modalidad.nombre if curso.modalidad else "ninguna"
            informe.anotar("Curso ya existente con otra modalidad (no se cambia)", h, n,
                           f"{curso.nombre}: tiene «{actual}», el Excel dice «{modalidad.nombre}»")

        formacion = Formacion(empleado=empleado, curso=curso, nivel=f["nivel"], horas=horas, fecha_realizacion=fecha)
        identidad = (empleado.id, curso.id, formacion.nivel, fecha)
        if horas is None:
            informe.anotar("Importada sin horas", h, n, f"{f['nombre']} – {f['curso']}")
        if fecha is None and not limpiar(f["fecha"]):
            informe.anotar("Importada sin fecha", h, n, f"{f['nombre']} – {f['curso']}")
        if identidad in en_base_de_datos:
            informe.existentes["formaciones"] += 1
            continue
        if identidad in ya_registradas:
            informe.anotar("Fila duplicada en el Excel (misma formación; se importa una sola vez)", h, n,
                           f"{f['nombre']} – {f['curso']} ({fecha.strftime('%d/%m/%Y') if fecha else 'sin fecha'})")
            continue
        try:
            formacion.full_clean()
        except ValidationError as exc:
            informe.anotar("Formación sin importar: datos no válidos", h, n,
                           f"{f['nombre']} – {f['curso']}: {'; '.join(exc.messages)}")
            continue
        formacion.save()
        ya_registradas.add(identidad)
        informe.creados["formaciones"] += 1
